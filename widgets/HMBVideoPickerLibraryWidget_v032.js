// HMB VideoPicker dashboard cache version v032.
const COLOR_RGB = {
  "Red": [255, 0, 0],
  "Green": [0, 255, 0],
  "Blue": [0, 0, 255],
  "Yellow": [255, 230, 0],
  "Orange": [255, 133, 46],
  "Purple": [145, 71, 255],
  "Pink": [232, 77, 145],
  "Cyan": [0, 217, 217],
  "Teal": [0, 128, 128],
  "Brown": [139, 69, 19],
  "Scarlet": [255, 61, 18],
  "Amber": [255, 179, 0],
  "Lime": [153, 255, 0],
  "Jade": [0, 176, 97],
  "Azure": [0, 115, 255],
  "Indigo": [82, 15, 181],
  "Fuchsia": [230, 10, 212],
  "Rose": [255, 10, 89],
  "Maroon": [133, 0, 38],
  "Navy": [13, 36, 117],
  "Sky Blue": [92, 184, 255],
  "Mint": [102, 235, 186],
  "Beige": [219, 199, 163],
  "Lavender": [184, 166, 217],
  "Olive": [128, 128, 0],
  "Dusty Plum": [147, 107, 168],
  "Sage": [120, 162, 143],
  "Powder Blue": [179, 222, 240],
  "Peach": [255, 176, 143],
  "Slate": [82, 99, 125],
};

const FALLBACK_ACTOR_MARKER_OPTIONS = [
  "Red", "Green", "Blue", "Yellow", "Orange",
  "Purple", "Pink", "Cyan", "Teal", "Brown",
  "Scarlet", "Amber", "Lime", "Jade", "Azure",
  "Indigo", "Fuchsia", "Rose", "Maroon", "Navy",
];
const FALLBACK_GHOST_MARKER_OPTIONS = [
  "Sky Blue", "Mint", "Beige", "Lavender", "Olive",
  "Dusty Plum", "Sage", "Powder Blue", "Peach", "Slate",
];
const FALLBACK_PATTERN_MARKER_OPTIONS = [
  "Direction Checker", "Sky Grid", "Floor Grid", "Position Pattern", "Contrast Checker",
];
const MARKER_CATALOG_VERSION = 8;
const MARKER_LABELS_KO = {
  "Red": "빨강",
  "Green": "초록",
  "Blue": "파랑",
  "Yellow": "노랑",
  "Orange": "주황",
  "Purple": "보라",
  "Pink": "분홍",
  "Cyan": "시안",
  "Teal": "틸",
  "Brown": "브라운",
  "Scarlet": "다홍",
  "Amber": "호박색",
  "Lime": "라임",
  "Jade": "비취",
  "Azure": "아주르",
  "Indigo": "인디고",
  "Fuchsia": "푸크시아",
  "Rose": "로즈",
  "Maroon": "적갈색",
  "Navy": "남색",
  "Sky Blue": "하늘색",
  "Mint": "민트",
  "Beige": "베이지",
  "Lavender": "라벤더",
  "Olive": "올리브",
  "Dusty Plum": "더스티 플럼",
  "Sage": "세이지",
  "Powder Blue": "파우더 블루",
  "Peach": "피치",
  "Slate": "슬레이트",
  "Direction Checker": "방향 체커",
  "Sky Grid": "하늘 그리드",
  "Floor Grid": "바닥 그리드",
  "Position Pattern": "위치 패턴",
  "Contrast Checker": "대비 체커"
};
const FALLBACK_MARKER_OPTIONS = [
  ...FALLBACK_ACTOR_MARKER_OPTIONS,
  ...FALLBACK_GHOST_MARKER_OPTIONS,
  ...FALLBACK_PATTERN_MARKER_OPTIONS,
];
const HMB_DEFAULT_NODE_WIDTH = 1600;
const HMB_DEFAULT_NODE_HEIGHT = 1200;
const HMB_MIN_NODE_WIDTH = 760;
const HMB_MIN_NODE_HEIGHT = 1151;
const HMB_EXPANDED_NODE_MIN_WIDTH = HMB_DEFAULT_NODE_WIDTH;
const HMB_EXPANDED_NODE_MIN_HEIGHT = HMB_DEFAULT_NODE_HEIGHT;
// ImageAsset parity: compact height follows Shot count only. Every Shot owns a
// complete 180px loader row before and after media import.
const HMB_VIDEO_PICKER_COMMAND_REGISTRY_KEY = "__HMB_VIDEO_PICKER_COMMAND_BRIDGES_V1__";
const HMB_VIDEO_PICKER_EMBEDDED_COMMAND_FIELD = "__hmb_picker_command__";
// Editor 0.122 allocates a custom parameter row from its visibility:hidden
// measurement copy.  Keep that copy state-aware instead of forcing the live
// adaptive-row ancestors to a widget-owned height.
const HMB_VIDEO_PICKER_COMPACT_MEASUREMENT_BASE_HEIGHT = 72;
const HMB_VIDEO_PICKER_COMPACT_FIXED_SHOT_HEIGHT = 180;
const HMB_VIDEO_PICKER_COMPACT_SHOT_GAP = 6;
const HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT = 252;
const HMB_VIDEO_PICKER_COMPACT_OUTER_MIN_HEIGHT = 360;
const HMB_VIDEO_PICKER_COMPACT_CHROME_RESERVE = 108;
// Editor 0.123 subtracts 24px before its adaptive stack allocates the state row,
// then reserves another net 8px at the bottom. Unknown Editor DOM signatures
// cannot be reclaimed safely, so retain the full 32px allocator allowance.
const HMB_VIDEO_PICKER_COMPACT_ALLOCATOR_SAFE_RESERVE = 32;
const HMB_VIDEO_PICKER_EXPANDED_MEASUREMENT_HEIGHT = HMB_EXPANDED_NODE_MIN_HEIGHT;
const HMB_PICKER_CONTENT_FALLBACK_HEIGHT = 960;
const HMB_PICKER_VIEWPORT_STAGE_MIN_HEIGHT = 360;
const HMB_PICKER_OUTLINER_BODY_MIN_HEIGHT = 300;
const HMB_PICKER_OUTLINER_PANEL_MIN_HEIGHT = 480;
const HMB_PICKER_VIEWPORT_PANEL_MIN_HEIGHT = 636;
const HMB_PLAYBLAST_RESOLUTIONS = [
  { value: "1280x720", width: 1280, height: 720, label: "1280 × 720" },
  { value: "1920x1080", width: 1920, height: 1080, label: "1920 × 1080" },
];
function hmbPlayblastDimensions(width, height) {
  const dimensions = [Number(width), Number(height)];
  if (!dimensions.every((value) => Number.isSafeInteger(value) && value >= 2 && Number.isSafeInteger(value + value % 2))) return null;
  return dimensions.map((value) => value + value % 2);
}
const HMB_RIGHT_SECTION_DEFAULT_HEIGHTS = { settings: 217, color: 628, log: 208 };
const HMB_ACTIVITY_LOG_MAX_ROWS = 80;
const HMB_ACTIVITY_LOG_MESSAGE_MAX_CHARS = 260;
const HMB_PICKER_MAX_SELECTED_VIDEOS = 10;
// Each ImageAsset-authored Shot owns an ordered, bounded video strip. Up to ten
// actual cards fit on a row; empty capacity is intentionally not rendered.
export const HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS = HMB_PICKER_MAX_SELECTED_VIDEOS;
export const HMB_PICKER_MAX_ASSETS_PER_SHOT = 10;
const HMB_PICKER_MAX_SNAPSHOTS = 10;
const HMB_SHOT_ROUTING_MAX_SHOTS = 5;
const HMB_PICKER_DEFAULT_WORKSPACE_UUID = "00000000-0000-4000-8000-000000000001";
// These identities mirror Python's UUID5("hmb-video-picker-workspace:N")
// values so a legacy browser migration and the authoritative backend echo use
// the same keyed rows without a remount or rename-input blink.
const HMB_PICKER_FIXED_WORKSPACE_UUIDS = Object.freeze([
  HMB_PICKER_DEFAULT_WORKSPACE_UUID,
  "a79ca5de-3d50-52c9-b3b7-fb88dea8fc49",
  "1a585168-2d9d-5aea-8023-bee2e9f65eac",
  "0baa7a58-f985-5157-adb9-61029a3ccdde",
  "d0d657d2-5a3d-530f-82f8-886067369fba",
]);
export const HMB_PICKER_MAX_TOTAL_ASSETS = HMB_SHOT_ROUTING_MAX_SHOTS * HMB_PICKER_MAX_ASSETS_PER_SHOT;
const HMB_SHOT_DISCOVER_EVENT = "hmb-shot-routing-discover-v1";
export const HMB_PICKER_VIDEO_PRELOAD_TIMEOUT_MS = 15000;
export const HMB_PICKER_OUTLINER_ROW_HEIGHT = 29;
export const HMB_PICKER_OUTLINER_WINDOW_ROWS = 180;
export const HMB_PICKER_OUTLINER_OVERSCAN_ROWS = 18;
export const HMB_PICKER_OUTLINER_SEARCH_RENDER_DELAY_MS = 140;
export const HMB_PICKER_COMMAND_ACK_TIMEOUT_MS = 20000;
export const HMB_PICKER_WORKSPACE_ECHO_TIMEOUT_MS = 1500;
export const HMB_PICKER_BROWSE_POLL_DELAYS_MS = Object.freeze([0, 120, 300, 700, 1500, 3000]);
export const HMB_PICKER_PAINT_FIRST_FALLBACK_MS = 120;
const HMB_PICKER_ROOT_RECOVERY_WINDOW_MS = 5000;
const HMB_PICKER_ROOT_RECOVERY_HISTORY_LIMIT = 8;
const HMB_PICKER_ROOT_RECOVERY_IMMEDIATE_LIMIT = 2;
const HMB_PICKER_ROOT_RECOVERY_BACKOFF_BASE_MS = 120;
const HMB_PICKER_ROOT_RECOVERY_BACKOFF_MAX_MS = 1920;
const HMB_PICKER_GUARDED_COMMAND_OPTIONS = Object.freeze({ ["reserveVisibility"]: true });
const hmbVideoPickerNativeResizeLocks = new WeakMap();
const hmbVideoPickerHostMeasurements = new WeakMap();
// View mode belongs to the React Flow node, not to one transient parameter-row
// container. Griptape can replace that container during adaptive measurement
// and workspace reload; retaining the mode by stable node id prevents every
// replacement from falling back to compact and changing the graph bounds.
const hmbVideoPickerViewModeRegistry = new Map();
const hmbVideoPickerViewModeFallbackRegistry = new WeakMap();
const hmbVideoPickerExpandedGeometryRegistry = new Map();
const hmbVideoPickerExpandedGeometryFallbackRegistry = new WeakMap();
// Strong keys intentionally survive a transient controller remount for the
// same Python runtime. Keep that memory bounded so deleted workflow identities
// cannot accumulate for the lifetime of the browser process.
export const HMB_VIDEO_PICKER_STRONG_REGISTRY_LIMIT = 128;
const hmbVideoPickerRegistryScopeIds = new WeakMap();
const hmbVideoPickerRegistryNodeShellIds = new WeakMap();
const hmbVideoPickerNodeInternalsSchedulers = new WeakMap();
const hmbVideoPickerCompactTailReclaims = new WeakMap();
const hmbVideoPickerCompactContainerMinimums = new WeakMap();
const hmbVideoPickerExpandedHostHeightPropagations = new WeakMap();
const hmbVideoPickerFitElementIds = new WeakMap();
let hmbVideoPickerPaintFirstSequence = 0;
let hmbVideoPickerRegistryScopeSequence = 0;
let hmbVideoPickerRegistryNodeShellSequence = 0;
let hmbVideoPickerFitElementSequence = 0;

// Jewel Night is the single Shot-routing palette shared by ImageAsset,
// Prompt, Agent, and VideoPicker. Shot 1 intentionally preserves the
// established generator-order pink.
export const HMB_PICKER_SHOT_COLOR_PALETTE = Object.freeze({
  1: Object.freeze({ accent: "#F472B6", rgb: [244, 114, 182], deep: "#BE185D", deepRgb: [190, 24, 93], secondary: "#D946EF", secondaryRgb: [217, 70, 239], text: "#F8C6DF", soft: "#F3A8CE", strong: "#FFE4F2" }),
  2: Object.freeze({ accent: "#3B82F6", rgb: [59, 130, 246], deep: "#1D4ED8", deepRgb: [29, 78, 216], secondary: "#60A5FA", secondaryRgb: [96, 165, 250], text: "#DBEAFE", soft: "#93C5FD", strong: "#EFF6FF" }),
  3: Object.freeze({ accent: "#10B981", rgb: [16, 185, 129], deep: "#047857", deepRgb: [4, 120, 87], secondary: "#34D399", secondaryRgb: [52, 211, 153], text: "#D1FAE5", soft: "#6EE7B7", strong: "#ECFDF5" }),
  4: Object.freeze({ accent: "#8B5CF6", rgb: [139, 92, 246], deep: "#6D28D9", deepRgb: [109, 40, 217], secondary: "#A78BFA", secondaryRgb: [167, 139, 250], text: "#EDE9FE", soft: "#C4B5FD", strong: "#F5F3FF" }),
  5: Object.freeze({ accent: "#EAB308", rgb: [234, 179, 8], deep: "#A16207", deepRgb: [161, 98, 7], secondary: "#FACC15", secondaryRgb: [250, 204, 21], text: "#FEF3C7", soft: "#FDE68A", strong: "#FFFBEB" }),
});

export function hmbPickerShotPalette(value) {
  const number = Number(value);
  const shotNumber = Number.isInteger(number) && number >= 1 && number <= HMB_SHOT_ROUTING_MAX_SHOTS
    ? number : 1;
  return { number: shotNumber, ...HMB_PICKER_SHOT_COLOR_PALETTE[shotNumber] };
}

export function hmbPickerShotCssVariables(value) {
  const palette = hmbPickerShotPalette(value);
  const rgb = palette.rgb.join(",");
  const deepRgb = palette.deepRgb.join(",");
  const secondaryRgb = palette.secondaryRgb.join(",");
  return {
    "--hmb-head-top": `rgba(${deepRgb},.58)`,
    "--hmb-head-mid": `rgba(${deepRgb},.27)`,
    "--hmb-hover": `rgba(${rgb},.09)`,
    "--hmb-selected": `linear-gradient(90deg,rgba(${deepRgb},.30),rgba(${secondaryRgb},.20))`,
    "--hmb-primary-top": palette.accent,
    "--hmb-primary-bottom": palette.deep,
    "--hmb-primary-line": palette.soft,
    "--hmb-secondary": palette.secondary,
    "--hmb-focus": palette.accent,
    "--hmb-accent": palette.accent,
    "--hmb-accent-2": palette.secondary,
    "--hmb-glow": `rgba(${rgb},.18)`,
    "--selection-rgb": rgb,
    "--selection-deep-rgb": deepRgb,
    "--selection-secondary-rgb": secondaryRgb,
    "--selection-text": palette.text,
    "--selection-soft": palette.soft,
    "--selection-strong": palette.strong,
    "--selection-card": `rgba(${deepRgb},.44)`,
  };
}

export function hmbPickerShotPaletteStyle(value) {
  return Object.entries(hmbPickerShotCssVariables(value))
    .map(([name, color]) => `${name}:${color}`)
    .join(";");
}

function hmbApplyPickerShotPalette(root, value) {
  if (!root?.style?.setProperty) return;
  const palette = hmbPickerShotPalette(value);
  hmbPatchPickerAttribute(root, "data-shot-number", String(palette.number));
  Object.entries(hmbPickerShotCssVariables(palette.number)).forEach(([name, color]) => {
    if (root.style.getPropertyValue?.(name) !== color) root.style.setProperty(name, color);
  });
}

export function hmbScopeWidgetCss(cssText, rootSelector) {
  const css = String(cssText || "");
  const root = String(rootSelector || "").trim();
  if (!root) return css;
  const rootToken = new RegExp(`${root.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`);
  const matchingBrace = (start) => {
    let depth = 0;
    let quote = "";
    let comment = false;
    for (let index = start; index < css.length; index += 1) {
      const char = css[index];
      const next = css[index + 1];
      if (comment) { if (char === "*" && next === "/") { comment = false; index += 1; } continue; }
      if (quote) { if (char === "\\") index += 1; else if (char === quote) quote = ""; continue; }
      if (char === "/" && next === "*") { comment = true; index += 1; continue; }
      if (char === "\"" || char === "'") { quote = char; continue; }
      if (char === "{") depth += 1;
      else if (char === "}" && --depth === 0) return index;
    }
    return css.length - 1;
  };
  const scopeRange = (start, end) => {
    let output = "";
    let cursor = start;
    while (cursor < end) {
      const open = css.indexOf("{", cursor);
      if (open < 0 || open >= end) { output += css.slice(cursor, end); break; }
      const close = matchingBrace(open);
      if (close >= end) { output += css.slice(cursor, end); break; }
      const header = css.slice(cursor, open);
      const trimmed = header.trim();
      if (trimmed.startsWith("@")) {
        const nested = /^@(media|container|supports|layer|document)\b/i.test(trimmed);
        output += `${header}{${nested ? scopeRange(open + 1, close) : css.slice(open + 1, close)}}`;
      } else {
        const leading = header.match(/^\s*/)?.[0] || "";
        const selectors = trimmed.split(",").map((selector) => {
          const cleanSelector = selector.trim();
          if (!cleanSelector) return cleanSelector;
          if (rootToken.test(cleanSelector)) return cleanSelector.replaceAll(":root", root);
          if (cleanSelector.includes(":root")) return cleanSelector.replaceAll(":root", root);
          return `${root} ${cleanSelector}`;
        }).join(",");
        output += `${leading}${selectors}{${css.slice(open + 1, close)}}`;
      }
      cursor = close + 1;
    }
    return output;
  };
  return scopeRange(0, css.length);
}

const HMB_SCOPED_STYLE_CACHE_LIMIT = 8;
const HMB_SCOPED_STYLE_CACHE = new Map();

export function hmbCachedScopeWidgetCss(cssText, rootSelector) {
  const css = String(cssText || "");
  const root = String(rootSelector || "").trim();
  const key = `${root}\u0000${css}`;
  if (HMB_SCOPED_STYLE_CACHE.has(key)) {
    const cached = HMB_SCOPED_STYLE_CACHE.get(key);
    HMB_SCOPED_STYLE_CACHE.delete(key);
    HMB_SCOPED_STYLE_CACHE.set(key, cached);
    return cached;
  }
  const scoped = hmbScopeWidgetCss(css, root);
  HMB_SCOPED_STYLE_CACHE.set(key, scoped);
  while (HMB_SCOPED_STYLE_CACHE.size > HMB_SCOPED_STYLE_CACHE_LIMIT) {
    HMB_SCOPED_STYLE_CACHE.delete(HMB_SCOPED_STYLE_CACHE.keys().next().value);
  }
  return scoped;
}

export function hmbScopeWidgetStyleMarkup(markup, rootSelector) {
  return String(markup || "").replace(/<style>([\s\S]*?)<\/style>/g, (_match, css) => (
    `<style>${hmbCachedScopeWidgetCss(css, rootSelector)}</style>`
  ));
}

function hmbNormalizeRightSectionHeights(value) {
  const source = value && typeof value === "object" ? value : {};
  return Object.fromEntries(Object.entries(HMB_RIGHT_SECTION_DEFAULT_HEIGHTS).map(([key, fallback]) => {
    const height = Number(source[key]);
    return [key, clamp(Number.isFinite(height) ? Math.round(height) : fallback, 96, 900)];
  }));
}

function hmbSectionHeightStyle(heights, key) {
  const value = Number(heights?.[key] || HMB_RIGHT_SECTION_DEFAULT_HEIGHTS[key] || 0);
  return value > 0 ? `height:${Math.round(value)}px` : "";
}

const TEXT = {
  en: {
    load: "LOAD",
    browse: "BROWSE",
    scenePath: "Maya .mb/.ma or Blender .blend absolute path",
    pickPreview: "PICK & SNAPSHOT",
    playblast: "PLAYBLAST",
    read: "READ",
    reload: "RELOAD",
    stop: "STOP",
    readRequestedMessage: "READ requested. Starting the background Maya scene read...",
    readAckTimeoutMessage: "Python did not acknowledge READ within 20 seconds. Check the connection and current READ status before retrying.",
    readPressedLog: "READ button pressed. Starting the background Maya scene read.",
    stopRequestedMessage: "STOP requested. Cancelling the active READ operation...",
    stopPressedLog: "STOP button pressed. Starting READ cancellation.",
    sceneSyncLog: "Python reader completed the Maya camera, frame, FPS, and Outliner scan without rendering video.",
    sceneDetectedLog: "Maya file detected in LOAD. Submitting the path through the widget parameter.",
    sceneScanning: "SCANNING SCENE",
    resyncRequired: "RESYNC REQUIRED",
    outliner: "OUTLINER",
    depthRange: "Depth distance",
    depthClose: "Near · current default",
    depthMiddle: "Middle",
    depthFar: "Far background · whole shot",
    depthPass: "Mesh color / visibility",
    smoothPreview: "Smooth Mesh Preview",
    filteredPolygon: "Asset Roots Only",
    search: "Search asset roots...",
    name: "Name",
    viewport: "VIEWPORT",
    preview: "Video",
    camera: "Camera",
    cameraPrefix: "CAM",
    noCamera: "No camera found",
    noPreviewTitle: "No video loaded",
    noPreviewBody: "READ loads scene data first. Choose outputs, then press Generate Playblast.",
    previousSnapshot: "Previous snapshot",
    playVideo: "Play",
    pauseVideo: "Pause",
    nextSnapshot: "Next snapshot",
    snapshot: "Snapshot",
    deleteSnapshot: "Delete Snapshot",
    originalPreview: "Original Playblast",
    mask: "Mask",
    depth: "Depth",
    motionGuide: "Motion Guide",
    frameLabel: "Frame",
    presetActor: "Color",
    presetGhost: "Ghost",
    presetGhostScope: "Available for Actor and Background",
    presetObject: "Pattern",
    resolution: "Resolution",
    frameRange: "Frame Range",
    frameStep: "Frame Step",
    fps: "FPS",
    format: "Format",
    quality: "Quality",
    high: "High",
    generate: "Generate Playblast",
    reference: "REF",
    mesh: "MESH",
    outputOn: "Included in Playblast",
    outputOff: "Excluded from Playblast",
    clearOutlinerColor: "Clear assigned color (keep object)",
    expandNode: "Expand group",
    collapseNode: "Collapse group",
    selectCamera: "Select Camera",
    singleCamera: "Fixed camera",
    fixed: "FIXED",
    registered: "Registered",
    renderable: "Renderable",
    cameraLabel: "Camera",
    viewport2: "Viewport 2.0",
    burnIn: "Burn In",
    ready: "READY",
    sceneReady: "SCENE READY",
    metadataIncomplete: "METADATA INCOMPLETE",
    readingScene: "READING",
    running: "RUNNING",
    generatingVideo: "GENERATING",
    generatingOriginal: "ORIGINAL PREVIEW",
    outlinerReady: "OUTLINER READY",
    videoReady: "VIDEO READY",
    failed: "FAILED",
    activityLog: "ACTIVITY LOG",
    clearLog: "Clear",
    noActivity: "No activity yet.",
    elapsed: "Elapsed",
    cancelling: "CANCELLING",
    cancelled: "CANCELLED",
    resizeSection: "Drag to resize this section",
    selectedVideos: "Selected",
    selectedVideoOrder: "SELECTED VIDEO / GENERATOR ORDER",
    selectVideoAsset: "Select",
    deselectVideoAsset: "Deselect",
    previewLarge: "Large Preview",
    deleteVideoAsset: "Delete from history",
    importVideoAsset: "Load",
    emptyVideoHistory: "Generate a playblast to add a video for this cut.",
    dragVideoOrder: "Drag selected cards to change @video order.",
    previewLoadFailed: "The selected video could not be loaded. The previous preview is still shown.",
    previewPlayFailed: "Video playback was blocked or failed. Retry playback after checking the codec and browser media permission.",
    retryPreview: "Retry",
  },
  ko: {
    originalPreview: "\uC6D0\uBCF8 \uD50C\uB808\uC774\uBE14\uB77C\uC2A4\uD2B8",
    generatingOriginal: "\uC6D0\uBCF8 \uD504\uB9AC\uBDF0",
    browse: "찾아보기",
    scenePath: "Maya .mb/.ma 또는 Blender .blend 절대 경로",
    load: "불러오기",
    pickPreview: "컬러 선택 및 스냅샷",
    playblast: "플레이블라스트",
    read: "읽기",
    reload: "다시 읽기",
    stop: "정지",
    readRequestedMessage: "읽기 요청. 백그라운드 Maya 씬 읽기를 시작합니다...",
    readAckTimeoutMessage: "Python이 20초 안에 읽기 요청에 응답하지 않았습니다. 연결과 현재 읽기 상태를 확인한 뒤 다시 시도하세요.",
    readPressedLog: "읽기 버튼을 눌렀습니다. 백그라운드 Maya 씬 읽기를 시작합니다.",
    stopRequestedMessage: "정지 요청. 실행 중인 읽기 작업을 취소합니다...",
    stopPressedLog: "정지 버튼을 눌렀습니다. 읽기 취소 작업을 시작합니다.",
    sceneSyncLog: "Python 리더가 영상 렌더 없이 Maya 카메라, 프레임, FPS, 아웃라이너 메타데이터 읽기를 완료했습니다.",
    sceneDetectedLog: "불러오기에서 Maya 파일을 감지했습니다. 위젯 파라미터를 통해 경로를 제출합니다.",
    sceneScanning: "씬 검사 중",
    resyncRequired: "재동기화 필요",
    outliner: "아웃라이너",
    depthRange: "Depth 거리 범위",
    depthClose: "가까운 · 현재 기본",
    depthMiddle: "중간",
    depthFar: "먼 배경 · 샷 전체",
    depthPass: "하위 메시 컬러 / 표시",
    smoothPreview: "스무스 메시 미리보기",
    filteredPolygon: "에셋 루트만 표시",
    search: "에셋 루트 검색...",
    name: "이름",
    status: "상태",
    viewport: "뷰포트",
    preview: "비디오",
    camera: "카메라",
    cameraPrefix: "카메라",
    noCamera: "카메라 없음",
    noPreviewTitle: "불러온 비디오 없음",
    noPreviewBody: "READ는 씬 메타데이터만 불러옵니다. 뷰포트 영상이 필요할 때만 원본 플레이블라스트를 켜세요.",
    previousSnapshot: "이전 스냅샷",
    playVideo: "재생",
    pauseVideo: "멈춤",
    nextSnapshot: "다음 스냅샷",
    snapshot: "스냅샷",
    deleteSnapshot: "스냅샷 삭제",
    frameLabel: "프레임",
    colorAssignment: "컬러 지정",
    presetActor: "컬러",
    presetGhost: "고스트",
    presetGhostScope: "캐릭터와 배경에 공통 적용",
    presetObject: "체크",
    target: "대상",
    color: "컬러",
    resolution: "해상도",
    frameRange: "프레임 범위",
    frameStep: "프레임 간격",
    fps: "FPS",
    format: "형식",
    quality: "품질",
    high: "높음",
    generate: "플레이블라스트 생성",
    addVideo: "비디오 슬롯 추가",
    deleteVideo: "비디오 슬롯 삭제",
    clearVideo: "현재 비디오 슬롯 지우기",
    moveVideoUp: "현재 비디오를 위로 이동",
    moveVideoDown: "현재 비디오를 아래로 이동",
    assigned: "지정",
    visible: "표시",
    hidden: "숨김",
    animVis: "가시성 애니메이션",
    drivenVis: "연결 가시성",
    parentHidden: "부모 숨김",
    layerHidden: "레이어 숨김",
    overrideHidden: "오버라이드 숨김",
    reference: "레퍼런스",
    mesh: "메시",
    outputOn: "플레이블라스트 포함",
    outputOff: "플레이블라스트 제외",
    clearOutlinerColor: "컬러 해제 (오브젝트 유지)",
    expandNode: "그룹 펼치기",
    collapseNode: "그룹 접기",
    unassignedBlack: "컬러가 지정되지 않은 오브젝트와 눈 아이콘으로 제외한 항목은 플레이블라스트 출력에서 제외됩니다.",
    selectCamera: "카메라 선택",
    singleCamera: "고정 카메라",
    currentVideo: "현재 비디오",
    fixed: "고정",
    registered: "등록됨",
    renderable: "렌더 가능",
    cameraLabel: "카메라",
    viewport2: "뷰포트 2.0",
    burnIn: "프레임 정보 표시",
    ready: "준비",
    sceneReady: "씬 준비",
    metadataIncomplete: "메타데이터 미완료",
    readingScene: "읽는 중",
    running: "실행 중",
    generatingVideo: "생성 중",
    outlinerReady: "아웃라이너 준비",
    videoReady: "비디오 준비",
    failed: "실패",
    activityLog: "작업 로그",
    clearLog: "지우기",
    noActivity: "아직 작업 기록이 없습니다.",
    elapsed: "경과",
    cancelling: "취소 중",
    cancelled: "취소됨",
    resizeSection: "드래그하여 이 영역 크기 변경",
    selectedVideos: "선택",
    selectedVideoOrder: "선택 비디오 / 생성기 순서",
    selectVideoAsset: "선택",
    deselectVideoAsset: "선택 해제",
    previewLarge: "크게 보기",
    deleteVideoAsset: "히스토리에서 삭제",
    importVideoAsset: "검색",
    emptyVideoHistory: "플레이블라스트를 생성하면 현재 컷 영상이 추가됩니다.",
    dragVideoOrder: "선택된 카드를 드래그하여 @video 순서를 변경합니다.",
  },
};

TEXT.ko.originalPreview = "\uC6D0\uBCF8 \uD50C\uB808\uC774\uBE14\uB77C\uC2A4\uD2B8";
TEXT.ko.generatingOriginal = "\uC6D0\uBCF8 \uD504\uB9AC\uBDF0";
TEXT.ko.noPreviewBody = "READ \uD6C4 \uCD9C\uB825\uC744 \uC120\uD0DD\uD558\uACE0 Generate Playblast\uB97C \uB204\uB974\uC138\uC694.";
TEXT.ko.mask = "\uB9C8\uC2A4\uD06C";
TEXT.ko.depth = "Depth";
TEXT.ko.motionGuide = "\uBAA8\uC158 \uAC00\uC774\uB4DC";
TEXT.ko.importVideoAsset = "\uAC80\uC0C9";
TEXT.ko.previewLoadFailed = "\uC120\uD0DD\uD55C \uBE44\uB514\uC624\uB97C \uBD88\uB7EC\uC624\uC9C0 \uBABB\uD574 \uC774\uC804 \uD504\uB9AC\uBDF0\uB97C \uC720\uC9C0\uD569\uB2C8\uB2E4.";
TEXT.ko.previewPlayFailed = "\uBE44\uB514\uC624 \uC7AC\uC0DD\uC774 \uCC28\uB2E8\uB418\uC5C8\uAC70\uB098 \uC2E4\uD328\uD588\uC2B5\uB2C8\uB2E4. \uCF54\uB371\uACFC \uBE0C\uB77C\uC6B0\uC800 \uBBF8\uB514\uC5B4 \uAD8C\uD55C\uC744 \uD655\uC778\uD55C \uB4A4 \uB2E4\uC2DC \uC7AC\uC0DD\uD558\uC138\uC694.";
TEXT.ko.retryPreview = "\uB2E4\uC2DC \uC2DC\uB3C4";

function clean(value) {
  return String(value == null ? "" : value).trim();
}

export function hmbPickerCommandPayload(stateValue, payload = {}) {
  const cloned = payload && typeof payload === "object" ? JSON.parse(JSON.stringify(payload)) : {};
  // A LOAD command captures its target Shot at click time.  Do not replace an
  // explicit valid target with a later active-page echo while a native file
  // browser is opening.
  cloned.picker_shot_uuid = hmbUuid(cloned.picker_shot_uuid)
    || hmbUuid(stateValue?.active_picker_shot_uuid);
  return cloned;
}

function hmbUuid(value) {
  const text = clean(value).toLowerCase();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(text)
    ? text
    : "";
}

export function hmbNewPickerShotUuid() {
  try {
    const uuid = hmbUuid(globalThis?.crypto?.randomUUID?.());
    if (uuid) return uuid;
  } catch (_error) {}
  const bytes = Array.from({ length: 16 }, () => Math.floor(Math.random() * 256));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = bytes.map((value) => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function hmbFixedPickerShotUuid(number) {
  const index = Math.max(0, Math.min(
    HMB_PICKER_FIXED_WORKSPACE_UUIDS.length - 1,
    Math.floor(Number(number || 1)) - 1,
  ));
  return HMB_PICKER_FIXED_WORKSPACE_UUIDS[index] || HMB_PICKER_DEFAULT_WORKSPACE_UUID;
}

const HMB_PICKER_SCENE_FIELDS = [
  "scene_stage", "scene_path", "scene_request_path", "scene_draft_path", "scene_engine", "mode",
  "native_read_ready", "native_read_mode", "native_source_version", "native_metadata",
  "camera", "selected_camera", "cameras", "start_frame", "end_frame", "current_frame",
  "source_fps", "output_fps", "output_width", "output_height", "has_maya_frame_range",
  "source_frame_count", "output_frame_count", "decoded_frame_count",
  "source_duration_seconds", "output_duration_seconds", "outliner_nodes", "outliner_expanded",
  "selected_outliner_path", "selected_outliner_name", "selected_outliner_uuid", "selected_outliner_paths",
  "outliner_selection_anchor", "outliner_selection_scope", "selected_color", "outliner_search",
  "slot_assignments", "slot_visibility", "smooth_preview_overrides", "depth_settings", "original_enabled", "mask_enabled",
  "depth_enabled", "motion_guide_enabled", "original_video_path", "original_video_url",
  "original_metadata", "original_preview_enabled", "snapshot_frame", "snapshot_request_video_uid",
  "static_frame_range_valid", "static_camera_metadata_valid", "static_metadata_complete",
];
const HMB_PICKER_SCENE_PATH_FIELDS = ["scene_path", "scene_request_path", "scene_draft_path"];

function hmbPickerHasScenePath(scene) {
  return HMB_PICKER_SCENE_PATH_FIELDS.some((key) => hmbNormalizeMayaScenePath(scene?.[key]));
}

function hmbPickerHasActiveScene(state) {
  const workspace = hmbUuid(hmbActivePickerWorkspace(state)?.workspace_uuid)
    || hmbUuid(state?.active_picker_shot_uuid);
  const owner = hmbUuid(state?.picker_scene_owner_uuid);
  return hmbPickerHasScenePath(state?.picker_scene_states?.[workspace])
    || ((!owner || owner === workspace) && hmbPickerHasScenePath(state));
}

function hmbPickerUsesShotScenes(state) {
  return !!hmbUuid(state?.picker_scene_owner_uuid)
    || Object.keys(state?.picker_scene_states || {}).some((key) => !!hmbUuid(key))
    || hmbPickerHasScenePath(state);
}

function hmbPickerSceneWorkspace(state) {
  // A draft belongs to its Shot even before the first scene has been selected.
  return hmbUuid(state?.picker_scene_owner_uuid) || hmbUuid(hmbActivePickerWorkspace(state)?.workspace_uuid)
    || hmbUuid(state?.active_picker_shot_uuid) || HMB_PICKER_DEFAULT_WORKSPACE_UUID;
}

function hmbCapturePickerScene(state, owner) {
  const record = {};
  for (const key of HMB_PICKER_SCENE_FIELDS) {
    if (Object.hasOwn(state, key)) record[key] = state[key];
  }
  state.picker_scene_states = { ...state.picker_scene_states, [owner]: record };
}

function hmbRestoreSavedPickerSceneProjection(state) {
  const owner = hmbUuid(state.picker_scene_owner_uuid);
  const saved = owner && state.picker_scene_states?.[owner];
  if (!saved || HMB_PICKER_SCENE_PATH_FIELDS.some((key) => clean(state[key]))
    || !hmbPickerHasScenePath(saved)) return;
  // Hydration can supply the authoritative Shot record with an empty flat
  // view. Recover that record before capturing the view over it.
  for (const key of HMB_PICKER_SCENE_FIELDS) {
    if (Object.hasOwn(saved, key)) state[key] = saved[key];
  }
  if (state.native_read_ready && ["READY", "EMPTY"].includes(state.status)) {
    state.status = state.scene_stage === "VIDEO_READY" ? "VIDEO_READY" : "OUTLINER_READY";
  }
}

function hmbProjectPickerScene(state, destination, current = destination) {
  if (!destination || !hmbPickerUsesShotScenes(state)) return state;
  const owner = hmbUuid(state.picker_scene_owner_uuid) || current;
  hmbCapturePickerScene(state, owner);
  if (owner !== destination) {
    const busy = pickerButtonAvailability(state).operationBusy;
    const defaults = defaultState();
    const target = state.picker_scene_states[destination] || {};
    for (const key of HMB_PICKER_SCENE_FIELDS) {
      if (Object.hasOwn(target, key)) state[key] = target[key];
      else if (Object.hasOwn(defaults, key)) state[key] = defaults[key];
      else delete state[key];
    }
    if (!busy) {
      state.status = state.native_read_ready ? "OUTLINER_READY" : defaults.status;
      state.message = state.native_read_ready ? "" : defaults.message;
    }
  }
  state.picker_scene_owner_uuid = destination;
  return state;
}

export function hmbPickerWorkspaceAssetUids(row) {
  const seen = new Set();
  const assets = [];
  for (const rawUid of (Array.isArray(row?.video_asset_uids) ? row.video_asset_uids : [])) {
    const uid = clean(rawUid);
    if (!uid || seen.has(uid)) continue;
    seen.add(uid);
    assets.push(uid);
    if (assets.length >= HMB_PICKER_MAX_ASSETS_PER_SHOT) break;
  }
  return assets;
}

export function hmbValidateShotRoutingUiCatalog(value) {
  const required = [
    "schema", "version", "publisher_kind", "publisher_instance_uuid",
    "channel_uuid", "generation", "shots",
  ].sort().join("\u0000");
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  if (Object.keys(value).sort().join("\u0000") !== required) return null;
  if (value.schema !== "hmb-shot-routing-ui-catalog" || value.version !== 1 || value.publisher_kind !== "image_asset") return null;
  const publisherInstanceUuid = hmbUuid(value.publisher_instance_uuid);
  const channelUuid = hmbUuid(value.channel_uuid);
  const generation = Number(value.generation);
  if (!publisherInstanceUuid || !channelUuid || !Number.isInteger(generation) || generation <= 0) return null;
  if (!Array.isArray(value.shots) || value.shots.length < 1 || value.shots.length > HMB_SHOT_ROUTING_MAX_SHOTS) return null;
  const seenIds = new Set();
  const seenNumbers = new Set();
  const shots = [];
  for (const raw of value.shots) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    if (Object.keys(raw).sort().join("\u0000") !== ["name", "number", "revision", "shot_uuid"].sort().join("\u0000")) return null;
    const shotUuid = hmbUuid(raw.shot_uuid);
    const number = raw.number;
    const revision = raw.revision;
    const name = clean(raw.name);
    if (
      !shotUuid || seenIds.has(shotUuid) || !name
      || typeof raw.name !== "string" || raw.name !== name || name.length > 128
      || !Number.isInteger(number) || number < 1 || number > HMB_SHOT_ROUTING_MAX_SHOTS || seenNumbers.has(number)
      || !Number.isInteger(revision) || revision < 0
    ) return null;
    seenIds.add(shotUuid);
    seenNumbers.add(number);
    shots.push({ shot_uuid: shotUuid, number, name, revision });
  }
  shots.sort((left, right) => left.number - right.number);
  return {
    schema: "hmb-shot-routing-ui-catalog",
    version: 1,
    publisher_kind: "image_asset",
    publisher_instance_uuid: publisherInstanceUuid,
    channel_uuid: channelUuid,
    generation,
    shots,
  };
}

export function hmbPickerShotCatalogMatchesAcceptedChannel(state, catalogValue) {
  const catalog = hmbValidateShotRoutingUiCatalog(catalogValue);
  const acceptedPublisher = hmbUuid(state?.shot_publisher_instance_uuid);
  const acceptedChannel = hmbUuid(state?.channel_uuid);
  return !!catalog
    && !!acceptedPublisher
    && !!acceptedChannel
    && catalog.publisher_instance_uuid === acceptedPublisher
    && catalog.channel_uuid === acceptedChannel;
}

function hmbNormalizePickerShotRows(state) {
  state.shot_publisher_instance_uuid = hmbUuid(state.shot_publisher_instance_uuid);
  state.channel_uuid = hmbUuid(state.channel_uuid);
  state.shot_uuid = hmbUuid(state.shot_uuid);
  state.shot_number = Number.isInteger(Number(state.shot_number))
    && Number(state.shot_number) >= 1 && Number(state.shot_number) <= HMB_SHOT_ROUTING_MAX_SHOTS
    ? Number(state.shot_number)
    : 0;
  state.shot_name = clean(state.shot_name).slice(0, 128);
  const knownVideoUids = new Set(
    (Array.isArray(state.videos) ? state.videos : []).map((item) => clean(item?.video_uid || item?.source_uid)).filter(Boolean),
  );
  const seen = new Set();
  const rows = [];
  for (const raw of (Array.isArray(state.shot_selections) ? state.shot_selections : []).slice(0, HMB_SHOT_ROUTING_MAX_SHOTS)) {
    const shotUuid = hmbUuid(raw?.shot_uuid);
    if (!shotUuid || seen.has(shotUuid)) continue;
    seen.add(shotUuid);
    const numberValue = Number(raw?.number);
    const number = Number.isInteger(numberValue) && numberValue >= 1 && numberValue <= HMB_SHOT_ROUTING_MAX_SHOTS
      ? numberValue
      : rows.length + 1;
    const selectedVideoUids = [];
    for (const rawUid of (Array.isArray(raw?.selected_video_uids) ? raw.selected_video_uids : [])) {
      const uid = clean(rawUid);
      if (uid && knownVideoUids.has(uid) && !selectedVideoUids.includes(uid)) selectedVideoUids.push(uid);
      if (selectedVideoUids.length >= HMB_PICKER_MAX_SELECTED_VIDEOS) break;
    }
    rows.push({
      shot_uuid: shotUuid,
      number,
      name: clean(raw?.name).slice(0, 128) || `Shot ${number}`,
      revision: Math.max(0, Math.floor(Number(raw?.revision || 0))),
      selected_video_uids: selectedVideoUids,
    });
  }
  if (state.shot_uuid && !seen.has(state.shot_uuid) && rows.length < HMB_SHOT_ROUTING_MAX_SHOTS) {
    rows.push({
      shot_uuid: state.shot_uuid,
      number: state.shot_number || rows.length + 1,
      name: state.shot_name || `Shot ${state.shot_number || rows.length + 1}`,
      revision: 0,
      selected_video_uids: [],
    });
  }
  const active = rows.find((row) => row.shot_uuid === state.shot_uuid);
  if (active) {
    state.shot_number = active.number;
    state.shot_name = active.name;
  }
  state.shot_selections = rows;
  return state;
}

function hmbPickerWorkspaceProjection(state) {
  const selected = hmbSelectedVideoAssets(state)
    .map((item) => clean(item.video_uid || item.source_uid))
    .filter(Boolean)
    .slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
  const activeWorkspace = hmbActivePickerWorkspace(state);
  const assets = hmbPickerWorkspaceAssetUids(activeWorkspace);
  const requestedPreview = clean(state?.preview_video_uid || state?.selected_video_uid);
  const previewUid = (assets.length ? assets : selected).includes(requestedPreview)
    ? requestedPreview
    : (selected[0] || assets[0] || "");
  return {
    selected_video_uids: selected,
    preview_video_uid: previewUid,
    preview_frame: Number.isFinite(Number(state?.preview_frame)) ? Number(state.preview_frame) : 0,
    viewport_mode: clean(state?.viewport_mode).toLowerCase() === "snapshot" ? "snapshot" : "video",
    active_snapshot_uid: clean(state?.active_snapshot_uid),
    selected_video_slot: Math.max(1, Math.floor(Number(state?.selected_video_slot || 1))),
  };
}

function hmbPickerAuthoritativeRemoteRows(state) {
  if (!hmbUuid(state?.shot_publisher_instance_uuid) || !hmbUuid(state?.channel_uuid)) return [];
  const seenUuids = new Set();
  const seenNumbers = new Set();
  const rows = [];
  for (const raw of (Array.isArray(state?.shot_selections) ? state.shot_selections : [])) {
    const shotUuid = hmbUuid(raw?.shot_uuid);
    const number = Math.floor(Number(raw?.number || 0));
    if (
      !shotUuid || seenUuids.has(shotUuid) || seenNumbers.has(number)
      || number < 1 || number > HMB_SHOT_ROUTING_MAX_SHOTS
    ) continue;
    seenUuids.add(shotUuid);
    seenNumbers.add(number);
    rows.push({
      shot_uuid: shotUuid,
      number,
      name: clean(raw?.name).slice(0, 128) || `Shot ${number}`,
      revision: Math.max(0, Math.floor(Number(raw?.revision || 0))),
    });
  }
  return rows.sort((left, right) => left.number - right.number).slice(0, HMB_SHOT_ROUTING_MAX_SHOTS);
}

function hmbPickerWorkspaceRowsForMigration(state) {
  const remoteRows = hmbPickerAuthoritativeRemoteRows(state);
  const descriptors = remoteRows.length
    ? remoteRows
    : [{ shot_uuid: "", number: 1, name: "Shot 1", revision: 0 }];
  const legacyLocalRow = Array.isArray(state?.picker_shots) && state.picker_shots.length === 1
    ? state.picker_shots[0]
    : null;
  const projection = hmbPickerWorkspaceProjection(state);
  const catalogUids = (Array.isArray(state?.videos) ? state.videos : [])
    .map((item, index) => hmbVideoAssetUid(item, index))
    .filter(Boolean)
    .slice(0, HMB_PICKER_MAX_ASSETS_PER_SHOT);
  return descriptors.map((remote, index) => {
    const number = index + 1;
    const first = index === 0;
    const videoAssetUids = first ? catalogUids : [];
    const selectedVideoUids = first
      ? projection.selected_video_uids.filter((uid) => videoAssetUids.includes(uid))
      : [];
    return {
      workspace_uuid: first
        ? (hmbUuid(legacyLocalRow?.workspace_uuid) || hmbFixedPickerShotUuid(number))
        : hmbFixedPickerShotUuid(number),
      number,
      name: first && legacyLocalRow?.custom_name === true
        ? clean(legacyLocalRow?.name)
        : (clean(remote?.name) || `Shot ${number}`),
      custom_name: first && legacyLocalRow?.custom_name === true,
      revision: first ? Math.max(0, Math.floor(Number(legacyLocalRow?.revision || 0))) : 0,
      bound_shot_uuid: hmbUuid(remote?.shot_uuid),
      video_asset_uids: videoAssetUids,
      selected_video_uids: selectedVideoUids,
      // Loader output selection and viewport preview are independent. A valid
      // owned card may remain the preview even when it is not in @video order.
      preview_video_uid: videoAssetUids.includes(projection.preview_video_uid)
        ? projection.preview_video_uid
        : (videoAssetUids[0] || ""),
    };
  });
}

export function hmbNormalizePickerWorkspaceRows(state) {
  const catalogRecords = (Array.isArray(state?.videos) ? state.videos : [])
    .map((item, index) => ({ item, uid: hmbVideoAssetUid(item, index) }))
    .filter((record) => !!record.uid);
  const knownVideoUids = new Set(catalogRecords.map((record) => record.uid));
  const remoteRows = hmbPickerAuthoritativeRemoteRows(state);
  const remoteByUuid = new Map(remoteRows.map((row) => [row.shot_uuid, row]));
  const descriptors = remoteRows.length
    ? remoteRows
    : [{ shot_uuid: "", number: 1, name: "Shot 1", revision: 0 }];
  const sourceRows = (Array.isArray(state?.picker_shots) ? state.picker_shots : [])
    .filter((row) => row && typeof row === "object")
    .slice(0, HMB_SHOT_ROUTING_MAX_SHOTS);
  const rawRows = sourceRows.length ? sourceRows : hmbPickerWorkspaceRowsForMigration(state);
  const existingMultipageState = sourceRows.length > 1;
  const rawByBoundUuid = new Map();
  const rawByNumber = new Map();
  for (const raw of rawRows) {
    const boundUuid = hmbUuid(raw?.bound_shot_uuid);
    const number = Math.max(1, Math.floor(Number(raw?.number || 1)));
    if (boundUuid && !rawByBoundUuid.has(boundUuid)) rawByBoundUuid.set(boundUuid, raw);
    if (!rawByNumber.has(number)) rawByNumber.set(number, raw);
  }

  const hasDurableBindings = rawByBoundUuid.size > 0;
  const usedRawRows = new Set();
  const seenWorkspaceUuids = new Set();
  const claimedVideoUids = new Set();
  const rows = [];
  for (const descriptor of descriptors) {
    const desiredBoundUuid = hmbUuid(descriptor?.shot_uuid);
    const number = rows.length + 1;
    let raw = desiredBoundUuid ? rawByBoundUuid.get(desiredBoundUuid) : null;
    if (!raw && (!hasDurableBindings || sourceRows.length <= 1)) raw = rawByNumber.get(number) || null;
    if (!raw && !desiredBoundUuid) raw = rawRows.find((candidate) => !usedRawRows.has(candidate)) || null;
    if (raw) usedRawRows.add(raw);

    let workspaceUuid = hmbUuid(raw?.workspace_uuid) || hmbFixedPickerShotUuid(number);
    if (seenWorkspaceUuids.has(workspaceUuid)) workspaceUuid = hmbNewPickerShotUuid();
    seenWorkspaceUuids.add(workspaceUuid);
    const rawNumber = Math.max(1, Math.floor(Number(raw?.number || number)));
    const rawName = clean(raw?.name).slice(0, 128);
    const customName = raw?.custom_name === true
      || (raw?.custom_name == null && !!rawName && rawName !== `Shot ${rawNumber}`);
    const rawAssetUids = Array.isArray(raw?.video_asset_uids)
      ? raw.video_asset_uids
      : (Array.isArray(raw?.video_uids)
        ? raw.video_uids
        : (Array.isArray(raw?.selected_video_uids) ? raw.selected_video_uids : []));
    const videoAssetUids = [];
    for (const rawUid of rawAssetUids) {
      const uid = clean(rawUid);
      if (!uid || !knownVideoUids.has(uid) || claimedVideoUids.has(uid)) continue;
      claimedVideoUids.add(uid);
      videoAssetUids.push(uid);
      if (videoAssetUids.length >= HMB_PICKER_MAX_ASSETS_PER_SHOT) break;
    }
    const selectedVideoUids = [];
    for (const rawUid of (Array.isArray(raw?.selected_video_uids) ? raw.selected_video_uids : [])) {
      const uid = clean(rawUid);
      if (uid && videoAssetUids.includes(uid) && !selectedVideoUids.includes(uid)) selectedVideoUids.push(uid);
      if (selectedVideoUids.length >= HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS) break;
    }
    let previewVideoUid = clean(raw?.preview_video_uid);
    if (!videoAssetUids.includes(previewVideoUid)) previewVideoUid = selectedVideoUids[0] || videoAssetUids[0] || "";
    rows.push({
      workspace_uuid: workspaceUuid,
      number,
      name: customName
        ? (rawName || `Shot ${number}`)
        : (clean(descriptor?.name).slice(0, 128) || `Shot ${number}`),
      custom_name: customName,
      revision: Math.max(0, Math.floor(Number(raw?.revision || 0))),
      bound_shot_uuid: desiredBoundUuid,
      video_asset_uids: videoAssetUids,
      selected_video_uids: selectedVideoUids,
      preview_video_uid: previewVideoUid,
      preview_frame: Number.isFinite(Number(raw?.preview_frame)) ? Number(raw.preview_frame) : 0,
      viewport_mode: clean(raw?.viewport_mode).toLowerCase() === "snapshot" ? "snapshot" : "video",
      active_snapshot_uid: clean(raw?.active_snapshot_uid),
      selected_video_slot: Math.max(1, Math.floor(Number(raw?.selected_video_slot || 1))),
    });
  }

  const requestedActiveUuid = hmbUuid(state?.active_picker_shot_uuid);
  let active = rows.find((row) => row.workspace_uuid === requestedActiveUuid) || null;
  if (!active) {
    const requestedBoundUuid = hmbUuid(state?.shot_uuid);
    active = rows.find((row) => row.bound_shot_uuid === requestedBoundUuid && !!requestedBoundUuid) || rows[0];
  }

  if (sourceRows.length <= 1) {
    // A legacy or independent Picker represented one page. Keep that catalog
    // on Shot 01; newly discovered ImageAsset Shots start empty.
    for (const record of catalogRecords) {
      if (claimedVideoUids.has(record.uid) || rows[0].video_asset_uids.length >= HMB_PICKER_MAX_ASSETS_PER_SHOT) continue;
      rows[0].video_asset_uids.push(record.uid);
      claimedVideoUids.add(record.uid);
    }
  } else {
    // Per-record owner tags recover missing membership only for retained
    // workspaces. A tag for a deleted ImageAsset Shot is intentionally not
    // reassigned by position.
    for (const record of catalogRecords) {
      if (claimedVideoUids.has(record.uid)) continue;
      const hintedWorkspaceUuid = hmbUuid(record.item?.picker_shot_uuid);
      const hintedRow = rows.find((row) => row.workspace_uuid === hintedWorkspaceUuid);
      if (!hintedRow || hintedRow.video_asset_uids.length >= HMB_PICKER_MAX_ASSETS_PER_SHOT) continue;
      hintedRow.video_asset_uids.push(record.uid);
      claimedVideoUids.add(record.uid);
    }
    const orphanTargets = [active, ...rows.filter((row) => row !== active)].filter(Boolean);
    for (const record of catalogRecords) {
      if (claimedVideoUids.has(record.uid) || hmbUuid(record.item?.picker_shot_uuid)) continue;
      const target = orphanTargets.find((row) => row.video_asset_uids.length < HMB_PICKER_MAX_ASSETS_PER_SHOT);
      if (!target) break;
      target.video_asset_uids.push(record.uid);
      claimedVideoUids.add(record.uid);
    }
  }

  if (requestedActiveUuid && active.workspace_uuid === requestedActiveUuid) {
    const projection = hmbPickerWorkspaceProjection(state);
    const assetSet = new Set(active.video_asset_uids);
    projection.selected_video_uids = projection.selected_video_uids
      .filter((uid) => assetSet.has(uid))
      .slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
    if (!assetSet.has(projection.preview_video_uid)) {
      projection.preview_video_uid = projection.selected_video_uids[0] || active.preview_video_uid || active.video_asset_uids[0] || "";
    }
    const workspaceChanged = [
      JSON.stringify(active.selected_video_uids) !== JSON.stringify(projection.selected_video_uids),
      active.preview_video_uid !== projection.preview_video_uid,
      Number(active.preview_frame) !== Number(projection.preview_frame),
      active.viewport_mode !== projection.viewport_mode,
      active.active_snapshot_uid !== projection.active_snapshot_uid,
      Number(active.selected_video_slot) !== Number(projection.selected_video_slot),
    ].some(Boolean);
    Object.assign(active, projection);
    if (workspaceChanged) active.revision += 1;
  }

  const ownedVideoUids = new Set(rows.flatMap((row) => row.video_asset_uids));
  const ownerByVideoUid = new Map(rows.flatMap((row) => (
    row.video_asset_uids.map((uid) => [uid, row.workspace_uuid])
  )));
  state.videos = catalogRecords
    .filter((record) => ownedVideoUids.has(record.uid))
    .map((record) => ({ ...record.item, picker_shot_uuid: ownerByVideoUid.get(record.uid) || "" }));

  const remote = remoteByUuid.get(active.bound_shot_uuid) || null;
  if (remote) {
    state.shot_uuid = remote.shot_uuid;
    state.shot_number = remote.number;
    state.shot_name = remote.name;
  } else {
    active.bound_shot_uuid = "";
    state.shot_uuid = "";
    state.shot_number = 0;
    state.shot_name = "";
  }
  state.picker_shots = rows;
  state.active_picker_shot_uuid = active.workspace_uuid;
  const representativeProjection = hmbApplyVideoAssetSelection(
    state,
    active.selected_video_uids,
    active.preview_video_uid,
  );
  state.picker_shots = representativeProjection.picker_shots;
  state.videos = representativeProjection.videos;
  state.preview_video_uid = active.preview_video_uid || "";
  state.selected_video_uid = active.preview_video_uid || "";
  state.selected_video_path = active.preview_video_uid
    ? hmbVideoAssetPath(state.videos.find((item) => clean(item.video_uid) === active.preview_video_uid))
    : "";
  state.selected_video_slot = Math.max(1, active.selected_video_uids.indexOf(active.preview_video_uid) + 1);
  return state;
}

export function hmbActivePickerWorkspace(state) {
  const rows = Array.isArray(state?.picker_shots) ? state.picker_shots : [];
  return rows.find((row) => hmbUuid(row?.workspace_uuid) === hmbUuid(state?.active_picker_shot_uuid)) || rows[0] || null;
}

function hmbProjectPickerWorkspace(state, workspace) {
  if (!workspace) return state;
  const projected = hmbApplyVideoAssetSelection(
    state,
    workspace.selected_video_uids,
    workspace.preview_video_uid,
  );
  hmbProjectPickerScene(projected, workspace.workspace_uuid);
  Object.assign(projected, {
    preview_frame: Number(workspace.preview_frame || 0),
    viewport_mode: clean(workspace.viewport_mode) === "snapshot" ? "snapshot" : "video",
    active_snapshot_uid: clean(workspace.active_snapshot_uid),
    selected_video_slot: Math.max(1, Math.floor(Number(workspace.selected_video_slot || 1))),
  });
  // Snapshot scalars are only a projection of the selected Shot's UID. Clear
  // the previous Shot's image before normalize can interpret it as legacy
  // history, including when the destination has never owned a Snapshot.
  const snapshot = (Array.isArray(projected.snapshots) ? projected.snapshots : [])
    .find((item) => clean(item?.snapshot_uid) === projected.active_snapshot_uid);
  Object.assign(projected, {
    active_snapshot_uid: clean(snapshot?.snapshot_uid),
    viewport_mode: snapshot && projected.viewport_mode === "snapshot" ? "snapshot" : "video",
    snapshot_active: !!snapshot && projected.viewport_mode === "snapshot",
    snapshot_video_slot: snapshot ? Number(snapshot.render_video_slot || snapshot.video_slot || 1) : 0,
    snapshot_data_uri: "",
    snapshot_path: clean(snapshot?.path),
    snapshot_url: clean(snapshot?.url),
    snapshot_sha256: clean(snapshot?.sha256),
  });
  if (snapshot) projected.snapshot_frame = Number(snapshot.frame || 0);
  const remote = (Array.isArray(projected.shot_selections) ? projected.shot_selections : [])
    .find((row) => hmbUuid(row?.shot_uuid) === hmbUuid(workspace.bound_shot_uuid));
  if (remote && projected.shot_publisher_instance_uuid && projected.channel_uuid) {
    projected.shot_uuid = remote.shot_uuid;
    projected.shot_number = remote.number;
    projected.shot_name = remote.name;
  } else {
    workspace.bound_shot_uuid = "";
    projected.shot_uuid = "";
    projected.shot_number = 0;
    projected.shot_name = "";
  }
  return projected;
}

export function hmbSwitchLocalPickerShot(stateValue, requestedWorkspaceUuid) {
  const state = normalize(stateValue);
  if (hmbPickerShotReadBusy(state)) return state;
  const requested = hmbUuid(requestedWorkspaceUuid);
  const target = state.picker_shots.find((row) => row.workspace_uuid === requested);
  if (!target || requested === state.active_picker_shot_uuid) return state;
  state.active_picker_shot_uuid = requested;
  return normalize(hmbProjectPickerWorkspace(state, target));
}

export function hmbPickerToolsSourceBrowseEnabled(container, state) {
  return container?.__hmbVideoPickerExpanded === true
    && ["concatenate", "crop"].includes(hmbPickerToolsEntry(state).active_tool);
}

export function hmbPickerToolsSourceDisplayState(container, stateValue) {
  const state = stateValue && typeof stateValue === "object" ? stateValue : normalize(stateValue);
  if (!hmbPickerToolsSourceBrowseEnabled(container, state)) {
    if (container) delete container.__hmbPickerToolsSourceBrowser;
    return state;
  }
  const previous = container?.__hmbPickerToolsSourceBrowser;
  const runtime = clean(state.runtime_instance_id);
  const valid = previous?.owner === state.active_picker_shot_uuid && previous?.runtime === runtime
    && state.picker_shots.some((row) => row.workspace_uuid === previous.source);
  const cursor = valid ? previous : { owner: state.active_picker_shot_uuid, source: state.active_picker_shot_uuid, runtime };
  if (container) container.__hmbPickerToolsSourceBrowser = cursor;
  // This is a view-only projection: never publish it or route jobs through it.
  return cursor.source === state.active_picker_shot_uuid ? state : hmbSwitchLocalPickerShot(state, cursor.source);
}

export function hmbPickerToolsBrowseSourceShot(container, stateValue, workspaceUuid) {
  const state = normalize(stateValue), source = hmbUuid(workspaceUuid);
  if (!hmbPickerShotReadBusy(state, container) && hmbPickerToolsSourceBrowseEnabled(container, state)
    && state.picker_shots.some((row) => row.workspace_uuid === source)) {
    container.__hmbPickerToolsSourceBrowser = { owner: state.active_picker_shot_uuid, source, runtime: clean(state.runtime_instance_id) };
  }
  return hmbPickerToolsSourceDisplayState(container, state);
}

export function hmbTogglePickerSourceVideoSelection(stateValue, workspaceUuid, uid) {
  const state = normalize(stateValue), owner = state.active_picker_shot_uuid;
  if (owner !== workspaceUuid && hmbPickerShotReadBusy(state)) return state;
  const projected = hmbSwitchLocalPickerShot(state, workspaceUuid);
  return hmbSwitchLocalPickerShot(hmbToggleVideoAssetSelection(projected, uid), owner);
}

export function hmbAddLocalPickerShot(stateValue) {
  // ImageAsset owns Shot creation. Keep this compatibility entry point inert
  // for older hosts that retained a local +Shot button.
  return normalize(stateValue);
}

export function hmbRenameLocalPickerShot(stateValue, workspaceUuid, requestedName) {
  const state = normalize(stateValue);
  if (hmbPickerShotReadBusy(state)) return state;
  const target = state.picker_shots.find((row) => row.workspace_uuid === hmbUuid(workspaceUuid));
  const name = clean(requestedName).slice(0, 128);
  if (!target || pickerShotStatus(state, target) || !name || target.name === name) return state;
  target.name = name;
  target.custom_name = true;
  target.revision += 1;
  return normalize(state);
}

export function hmbDeleteLocalPickerShot(stateValue, workspaceUuid) {
  void workspaceUuid;
  // ImageAsset owns Shot deletion. The next authoritative catalog echo removes
  // the matching UUID-bound Picker row; there is no local delete control.
  return normalize(stateValue);
}

export function hmbBindActivePickerShot(stateValue, requestedShotUuid = "") {
  void requestedShotUuid;
  // ImageAsset publishes the complete ordered Shot catalog. Manual binding
  // would let a hidden legacy selector detach a page from that authority, so
  // retain this compatibility entry point as an exact no-op.
  return normalize(stateValue);
}

export function hmbApplyPickerShotCatalog(stateValue, catalogValue, requestedShotUuid = "") {
  const catalog = hmbValidateShotRoutingUiCatalog(catalogValue);
  const state = normalize(stateValue);
  if (!catalog) return state;
  if (
    state.shot_publisher_instance_uuid
    && state.shot_publisher_instance_uuid !== catalog.publisher_instance_uuid
  ) return state;
  if (state.channel_uuid && state.channel_uuid !== catalog.channel_uuid) return state;
  const requested = hmbUuid(requestedShotUuid || state.shot_uuid);
  const target = requested
    ? catalog.shots.find((item) => item.shot_uuid === requested) || null
    : null;
  const existingRows = new Map(
    (Array.isArray(state.shot_selections) ? state.shot_selections : []).map((row) => [hmbUuid(row?.shot_uuid), row]),
  );
  const rows = catalog.shots.map((shot) => {
    const existing = existingRows.get(shot.shot_uuid);
    return {
      shot_uuid: shot.shot_uuid,
      number: shot.number,
      name: shot.name,
      revision: Math.max(0, Math.floor(Number(existing?.revision || 0))),
      selected_video_uids: existing
        ? [...(Array.isArray(existing.selected_video_uids) ? existing.selected_video_uids : [])]
        : [],
    };
  });
  const targetRow = target ? rows.find((row) => row.shot_uuid === target.shot_uuid) || null : null;
  const next = normalize({
    ...state,
    shot_publisher_instance_uuid: catalog.publisher_instance_uuid,
    channel_uuid: catalog.channel_uuid,
    shot_uuid: targetRow?.shot_uuid || "",
    shot_number: targetRow?.number || 0,
    shot_name: targetRow?.name || "",
    shot_selections: rows,
  });
  return targetRow ? hmbBindActivePickerShot(next, targetRow.shot_uuid) : next;
}

export function hmbSwitchPickerShot(stateValue, requestedShotUuid = "") {
  return hmbBindActivePickerShot(stateValue, requestedShotUuid);
}

function videoSourceUrl(value) {
  const text = clean(value);
  if (!text) return "";
  if (/^(blob:|data:|https?:|file:)/i.test(text)) return text;
  const normalized = text.replace(/\\/g, "/");
  const encoded = encodeURI(normalized).replaceAll("#", "%23").replaceAll("?", "%3F");
  if (/^[A-Za-z]:\//.test(normalized)) return `file:///${encoded}`;
  if (normalized.startsWith("//")) return `file:${encoded}`;
  return encoded;
}

export function hmbNormalizeMayaScenePath(value) {
  let text = clean(value);
  if (!text || text.length > 32767 || /[\u0000\r\n]/.test(text)) return "";
  if (
    text.length >= 2
    && ((text.startsWith('"') && text.endsWith('"')) || (text.startsWith("'") && text.endsWith("'")))
  ) {
    text = clean(text.slice(1, -1));
  }
  if (!text || /[\u0000\r\n<>"|?*]/.test(text) || /[\\/]fakepath[\\/]/i.test(text)) return "";
  if (/^file:\/\//i.test(text)) {
    text = text.replace(/^file:\/\//i, "");
    if (/^\/[A-Za-z]:\//.test(text)) text = text.slice(1);
    else if (!text.startsWith("/")) text = `//${text}`;
    try { text = decodeURIComponent(text); } catch (_error) { return ""; }
  }
  if (!text || /[\u0000\r\n<>"|?*]/.test(text)) return "";
  const absoluteWindows = /^[A-Za-z]:[\\/]/.test(text);
  const absoluteUnc = /^(?:\\\\|\/\/)[^\\/\s]+[\\/][^\\/]+/.test(text);
  const absolutePosix = /^\/(?!\/)/.test(text);
  if (!absoluteWindows && !absoluteUnc && !absolutePosix) return "";
  const pathTail = absoluteWindows
    ? text.slice(3)
    : absoluteUnc
      ? text.replace(/^(?:\\\\|\/\/)[^\\/]+[\\/][^\\/]+[\\/]?/, "")
      : text.slice(1);
  if (absoluteWindows && text.slice(2).includes(":")) return "";
  if (absoluteUnc && text.includes(":")) return "";
  if (/(?:^|[\t ])(?:[A-Za-z]:[\\/]|\\\\|\/\/|\/)/.test(pathTail)) return "";
  if (/(?:^|[\s\]])(?:SUCCESS|ERROR|WARNING|INFO)(?:\s|$)/i.test(text)) return "";
  if (/\.(?:ma|mb|blend)(?:\s|[\\/]).*\.(?:ma|mb|blend)$/i.test(text)) return "";
  return /\.(?:ma|mb|blend)$/i.test(text) ? text : "";
}

function isMayaScenePath(value) {
  return Boolean(hmbNormalizeMayaScenePath(value));
}

function videoPickerNodeRoot(container) {
  const reactFlowNode = findReactFlowNode(container);
  if (reactFlowNode) return reactFlowNode;
  let current = hmbPickerComposedParent(container);
  let fallback = null;
  let nativePickerFallback = null;
  for (let depth = 0; current && depth < 48; depth += 1, current = hmbPickerComposedParent(current)) {
    try {
      if (current.matches?.(".react-flow__node")) return current;
      const nativeSceneElements = current.querySelectorAll?.(
        '[data-parameter-name="MAYA_SCENE"], [data-parameter="MAYA_SCENE"], [data-parameter-key="MAYA_SCENE"], '
        + 'input[name="MAYA_SCENE"], textarea[name="MAYA_SCENE"], input[aria-label*="MAYA_SCENE" i], '
        + 'textarea[aria-label*="MAYA_SCENE" i], input[placeholder*=".mb" i], input[placeholder*=".ma" i], input[placeholder*=".blend" i]',
      );
      if (
        !nativePickerFallback
        && Array.from(nativeSceneElements || []).some((element) => !container.contains?.(element))
      ) nativePickerFallback = current;
      if (!fallback && (
        current.hasAttribute?.("data-node-id")
        || current.hasAttribute?.("data-nodeid")
        || current.hasAttribute?.("data-id")
      )) {
        fallback = current;
      }
    } catch (_error) {}
  }
  return fallback || nativePickerFallback || hmbPickerComposedParent(container) || container || null;
}

function hmbPickerBranchContainsVideoOutputs(branch) {
  if (!branch?.querySelector) return false;
  try {
    return Boolean(branch.querySelector(
      '[data-parameter-name="PICKER_OUT"], '
      + '[data-parameter-name="VIDEO_OUT"], '
      + '.react-flow__handle[data-handleid="PICKER_OUT"], '
      + '.react-flow__handle[data-handleid="VIDEO_OUT"]',
    ));
  } catch (_error) {
    return false;
  }
}

export function hmbMayaPathFromElement(element) {
  if (!element) return "";
  const values = [
    element.value,
    element.getAttribute?.("value"),
    element.getAttribute?.("title"),
    element.getAttribute?.("data-path"),
  ];
  for (const value of values) {
    const path = hmbNormalizeMayaScenePath(value);
    if (path) return path;
  }
  return "";
}

const HMB_NATIVE_PICKER_CACHE_TTL_MS = 350;

export function hmbInvalidateNativeMayaPickerCache(container) {
  if (container) delete container.__hmbNativeMayaPickerCache;
}

function hmbNativeMayaPickerSnapshot(container) {
  const cached = container?.__hmbNativeMayaPickerCache;
  if (
    cached
    && Date.now() - Number(cached.createdAtMs || 0) <= HMB_NATIVE_PICKER_CACHE_TTL_MS
    && cached.root?.isConnected !== false
    && Array.isArray(cached.elements)
    && Array.isArray(cached.hosts)
    && cached.elements.every((element) => element?.isConnected !== false)
    && cached.hosts.every((host) => host?.isConnected !== false)
  ) {
    return cached;
  }
  const root = videoPickerNodeRoot(container);
  if (!root?.querySelectorAll) return { root, elements: [], hosts: [], createdAtMs: Date.now() };
  const elementSelectors = [
    '[data-parameter-name="MAYA_SCENE"] input',
    '[data-parameter-name="MAYA_SCENE"] textarea',
    '[data-parameter="MAYA_SCENE"] input',
    '[data-parameter="MAYA_SCENE"] textarea',
    '[data-parameter-key="MAYA_SCENE"] input',
    '[data-parameter-key="MAYA_SCENE"] textarea',
    'input[name="MAYA_SCENE"]',
    'textarea[name="MAYA_SCENE"]',
    'input[id*="MAYA_SCENE" i]',
    'textarea[id*="MAYA_SCENE" i]',
    'input[aria-label*="MAYA_SCENE" i]',
    'textarea[aria-label*="MAYA_SCENE" i]',
    'input[placeholder*=".mb" i]',
    'input[placeholder*=".ma" i]',
    'input[placeholder*=".blend" i]',
    'input[type="file"][accept*=".mb" i]',
    'input[type="file"][accept*=".ma" i]',
    'input[type="file"][accept*=".blend" i]',
  ];
  const elements = [];
  const seen = new Set();
  for (const selector of elementSelectors) {
    for (const element of root.querySelectorAll(selector)) {
      if (container.contains?.(element) || seen.has(element)) continue;
      seen.add(element);
      elements.push(element);
    }
  }
  const hosts = [];
  const seenHosts = new Set();
  const addHost = (host) => {
    if (!host || host === root || container.contains?.(host) || host.contains?.(container) || seenHosts.has(host)) return;
    seenHosts.add(host);
    hosts.push(host);
  };
  const hostSelectors = [
    '[data-parameter-name="MAYA_SCENE"]',
    '[data-parameter="MAYA_SCENE"]',
    '[data-parameter-key="MAYA_SCENE"]',
    '[data-parameter-id*="MAYA_SCENE" i]',
    '[aria-label*="MAYA_SCENE" i]',
  ];
  for (const selector of hostSelectors) {
    for (const host of root.querySelectorAll(selector)) addHost(host);
  }
  for (const element of elements) {
    const explicitHost = element.closest?.(
      '[data-parameter-name], [data-parameter], [data-parameter-key], [data-parameter-id], [role="group"]',
    );
    if (explicitHost && explicitHost !== root && !explicitHost.contains?.(container)) {
      addHost(explicitHost);
      continue;
    }
    let candidate = element.parentElement;
    for (let depth = 0; candidate && candidate !== root && depth < 4; depth += 1, candidate = candidate.parentElement) {
      if (candidate.querySelector?.('button, [role="button"], input[type="file"]')) {
        addHost(candidate);
        break;
      }
    }
  }
  // Native-field discovery is intentionally restricted to explicit parameter
  // metadata and the exact value controls above. A broad label/span/div walk
  // is both expensive on large Griptape canvases and can adopt log text that
  // merely happens to start with "MAYA SCENE".
  const snapshot = { root, elements, hosts, createdAtMs: Date.now() };
  if (container) container.__hmbNativeMayaPickerCache = snapshot;
  return snapshot;
}

function nativeMayaPickerElements(container) {
  return hmbNativeMayaPickerSnapshot(container).elements;
}

function nativeMayaPickerHosts(container) {
  return hmbNativeMayaPickerSnapshot(container).hosts;
}

export function hmbNativeMayaScenePath(container) {
  for (const element of nativeMayaPickerElements(container)) {
    const candidate = hmbMayaPathFromElement(element);
    if (candidate) return candidate;
  }
  for (const host of nativeMayaPickerHosts(container)) {
    const direct = hmbMayaPathFromElement(host);
    if (direct) return direct;
    for (const element of host.querySelectorAll?.("input, textarea, [value], [title], [data-path]") || []) {
      const candidate = hmbMayaPathFromElement(element);
      if (candidate) return candidate;
    }
  }
  return "";
}

function hmbPickerContainsEventNode(container, target) {
  if (!container || !target) return false;
  // Window focus targets Window, not Node. Use the owner's native Node brand
  // check rather than global instanceof, which rejects valid iframe/adopted
  // Nodes. Lightweight non-DOM fixtures retain their own contains contract.
  const nodePrototype = container.ownerDocument?.defaultView?.Node?.prototype;
  if (typeof nodePrototype?.isSameNode === "function") {
    try { nodePrototype.isSameNode.call(target, target); } catch (_error) { return false; }
  }
  try { return container.contains?.(target) === true; } catch (_error) { return false; }
}

export function hmbIsExactNativeMayaPickerTarget(container, target) {
  if (!container || !target || hmbPickerContainsEventNode(container, target)) return false;
  const snapshot = hmbNativeMayaPickerSnapshot(container);
  return snapshot.elements.includes(target) || snapshot.hosts.includes(target);
}

export function hmbNativeMayaBrowseSessionActive(container, nowMs = Date.now()) {
  return Number(container?.__hmbNativePickerDeadlineMs || 0) > Number(nowMs || 0);
}

export function hmbClaimNativeMayaBrowseSession(container, actionId, previousPath = "", deadlineMs = 0) {
  const ownerActionId = clean(actionId);
  if (!container || !ownerActionId) return false;
  container.__hmbNativePickerBrowseActionId = ownerActionId;
  container.__hmbNativePickerPreviousPath = hmbNormalizeMayaScenePath(previousPath);
  container.__hmbNativePickerDeadlineMs = Math.max(Date.now() + 1, Number(deadlineMs || 0));
  return true;
}

export function hmbNativeMayaBrowseSessionOwnedBy(container, actionId) {
  const ownerActionId = clean(actionId);
  return !!ownerActionId
    && clean(container?.__hmbNativePickerBrowseActionId) === ownerActionId;
}

export function hmbClearNativeMayaBrowseSession(container, actionId = "") {
  if (!container) return false;
  const ownerActionId = clean(actionId);
  if (ownerActionId && !hmbNativeMayaBrowseSessionOwnedBy(container, ownerActionId)) return false;
  delete container.__hmbNativePickerBrowseActionId;
  delete container.__hmbNativePickerPreviousPath;
  delete container.__hmbNativePickerDeadlineMs;
  delete container.__hmbNativePickerBrowseWorkspaceUuid;
  return true;
}

export function hmbPrepareMayaSceneDraftRuntime(container, runtimeInstanceId, workspaceUuid = "") {
  if (!container) return false;
  const runtimeId = clean(runtimeInstanceId);
  const ownsRuntime = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbMayaSceneDraftRuntimeInstanceId",
  );
  const runtimeChanged = (
    !ownsRuntime
    || clean(container.__hmbMayaSceneDraftRuntimeInstanceId) !== runtimeId
    || hmbUuid(container.__hmbMayaSceneDraftWorkspaceUuid) !== hmbUuid(workspaceUuid)
  );
  if (runtimeChanged) {
    delete container.__hmbMayaSceneDraftPath;
    delete container.__hmbMayaSceneDraftBasePath;
    delete container.__hmbMayaSceneDraftOwner;
    hmbClearNativeMayaBrowseSession(container);
    delete container.__hmbOutlinerSearchDraft;
    hmbInvalidateNativeMayaPickerCache(container);
  }
  container.__hmbMayaSceneDraftRuntimeInstanceId = runtimeId;
  container.__hmbMayaSceneDraftWorkspaceUuid = hmbUuid(workspaceUuid);
  return runtimeChanged;
}

export function hmbResolveMayaSceneDraftPath(container, state) {
  const source = state && typeof state === "object" ? state : {};
  const authoritative = hmbNormalizeMayaScenePath(source.scene_draft_path)
    || hmbNormalizeMayaScenePath(source.scene_request_path)
    || hmbNormalizeMayaScenePath(source.scene_path);
  const cached = hmbNormalizeMayaScenePath(container?.__hmbMayaSceneDraftPath);
  if (cached && hmbUuid(container?.__hmbMayaSceneDraftOwner) === hmbPickerSceneWorkspace(source)
    && (mayaScenePathKey(container?.__hmbMayaSceneDraftBasePath) === mayaScenePathKey(authoritative)
    || mayaScenePathKey(cached) === mayaScenePathKey(authoritative))) return cached;
  if (container) {
    delete container.__hmbMayaSceneDraftPath;
    delete container.__hmbMayaSceneDraftBasePath;
    delete container.__hmbMayaSceneDraftOwner;
  }
  return authoritative;
}

export function hmbRememberMayaSceneDraft(container, state, draftPath) {
  if (!container) return;
  container.__hmbMayaSceneDraftBasePath = clean(state?.scene_draft_path || state?.scene_request_path || state?.scene_path);
  container.__hmbMayaSceneDraftPath = clean(draftPath);
  container.__hmbMayaSceneDraftOwner = hmbPickerSceneWorkspace(state);
}

export function hmbCollapseNativeMayaLayoutRows(container, cachedHosts = null) {
  // Python hides the durable MAYA_SCENE transport before the browser layout
  // is created. The widget never traverses or collapses host-owned rows.
  void container;
  void cachedHosts;
  return 0;
  /* legacy host-row bridge retained below only for source compatibility */
  const shell = findReactFlowNode(container);
  if (!shell) return 0;
  let collapsed = 0;
  const hosts = Array.isArray(cachedHosts) ? cachedHosts : nativeMayaPickerHosts(container);
  for (const host of hosts) {
    let parameterBranch = host;
    try {
      parameterBranch = host.closest?.(
        '[data-parameter-name="MAYA_SCENE"], [data-parameter="MAYA_SCENE"], '
        + '[data-parameter-key="MAYA_SCENE"], [data-parameter-id*="MAYA_SCENE" i]',
      ) || host;
    } catch (_error) {}
    // Griptape v119 nests the native parameter inside one or more layout
    // wrappers. Walk to the largest MAYA_SCENE-only branch, but stop before
    // the common ancestor that also owns the visible Picker widget.
    while (
      parameterBranch?.parentElement
      && parameterBranch.parentElement !== shell
      && !parameterBranch.parentElement.contains?.(container)
      && !hmbPickerIsOuterCanvasOrNode(parameterBranch.parentElement)
      && !hmbPickerBranchContainsVideoOutputs(parameterBranch.parentElement)
    ) {
      parameterBranch = parameterBranch.parentElement;
    }
    if (
      !parameterBranch?.style
      || parameterBranch === shell
      || parameterBranch.contains?.(container)
      || hmbPickerIsOuterCanvasOrNode(parameterBranch)
    ) {
      continue;
    }
    parameterBranch.dataset.hmbMayaPickerLayoutCollapsed = "1";
    parameterBranch.style.setProperty("height", "0px", "important");
    parameterBranch.style.setProperty("min-height", "0px", "important");
    parameterBranch.style.setProperty("max-height", "0px", "important");
    parameterBranch.style.setProperty("flex", "0 0 0px", "important");
    parameterBranch.style.setProperty("margin", "0", "important");
    parameterBranch.style.setProperty("padding", "0", "important");
    parameterBranch.style.setProperty("border", "0", "important");
    parameterBranch.style.setProperty("overflow", "hidden", "important");
    collapsed += 1;
  }
  return collapsed;
}

function openNativeMayaPicker(container) {
  const controls = [];
  const seen = new Set();
  const controlDescription = (control) => clean(
    `${clean(control?.textContent)} ${clean(control?.getAttribute?.("title"))} ${clean(control?.getAttribute?.("aria-label"))}`,
  );
  const opensAssociatedFile = (control) => /(?:^|\s)(?:open\s+(?:file|folder|url)|launch|associated|external|reveal|show\s+in\s+(?:folder|explorer))(?:\s|$)/i.test(
    controlDescription(control),
  );
  const addControl = (control) => {
    if (!control || container.contains?.(control) || seen.has(control) || opensAssociatedFile(control)) return;
    seen.add(control);
    controls.push(control);
  };
  for (const element of nativeMayaPickerElements(container)) {
    if (element.matches?.('input[type="file"]')) addControl(element);
  }
  for (const host of nativeMayaPickerHosts(container)) {
    for (const control of host.querySelectorAll?.('input[type="file"], button, [role="button"]') || []) {
      addControl(control);
    }
  }
  controls.sort((left, right) => {
    const score = (control) => {
      if (control.matches?.('input[type="file"]')) return 3;
      return /browse|picker|select|choose|찾아|선택/i.test(controlDescription(control)) ? 2 : 1;
    };
    return score(right) - score(left);
  });
  for (const control of controls) {
    if (control.matches?.('input[type="file"]') && typeof control.showPicker === "function") {
      try {
        control.showPicker();
        return true;
      } catch (_error) {}
    }
    if (typeof control.click === "function") {
      control.click();
      return true;
    }
  }
  return false;
}

function concealNativeMayaPicker(container) {
  // Python owns the hidden MAYA_SCENE transport. The visible Picker must not
  // traverse or restyle host rows/React Flow ancestors during mount.
  return 0;
  /* legacy host bridge retained below only for source compatibility */
  const hosts = nativeMayaPickerHosts(container);
  hmbCollapseNativeMayaLayoutRows(container, hosts);
  for (const host of hosts) {
    host.setAttribute("data-hmb-maya-picker-bridge", "true");
    host.setAttribute("aria-hidden", "true");
    host.style.setProperty("position", "absolute", "important");
    host.style.setProperty("left", "-100000px", "important");
    host.style.setProperty("top", "0", "important");
    host.style.setProperty("width", "1px", "important");
    host.style.setProperty("height", "1px", "important");
    host.style.setProperty("min-width", "0", "important");
    host.style.setProperty("min-height", "0", "important");
    host.style.setProperty("overflow", "hidden", "important");
    host.style.setProperty("opacity", "0", "important");
    host.style.setProperty("pointer-events", "none", "important");
    host.style.setProperty("clip-path", "inset(50%)", "important");
  }
}

export function hmbExtractMayaScenePath(value) {
  if (value == null) return "";
  if (Array.isArray(value)) {
    for (const item of value) {
      const path = hmbExtractMayaScenePath(item);
      if (path) return path;
    }
    return "";
  }
  if (typeof value === "object") {
    for (const key of ["path", "file_path", "filepath", "value", "uri", "url", "filename"]) {
      const path = hmbExtractMayaScenePath(value[key]);
      if (path) return path;
    }
    return "";
  }
  const text = clean(value).replace(/^['"]|['"]$/g, "");
  if (!text) return "";
  if (text[0] === "[" || text[0] === "{") {
    try { return hmbExtractMayaScenePath(JSON.parse(text)); } catch (_error) {}
  }
  return hmbNormalizeMayaScenePath(text);
}

function normalizeActivityLog(value) {
  if (!Array.isArray(value)) return [];
  return value.map((item) => {
    if (typeof item === "string") {
      const message = clean(item);
      return message ? { time: "", level: hmbActivityLevelFromStatus("", message), message } : null;
    }
    if (!item || typeof item !== "object") return null;
    const message = clean(item.message);
    if (!message) return null;
    const level = clean(item.level)
      ? hmbNormalizeActivityLevel(item.level)
      : hmbActivityLevelFromStatus("", message);
    const row = { time: clean(item.time), level, message };
    if (["start", "complete", "failed", "cancelled"].includes(item.generation_event)) {
      row.generation_event = item.generation_event;
      row.picker_shot_uuid = clean(item.picker_shot_uuid);
      row.operation_id = clean(item.operation_id);
    }
    return row;
  }).filter(Boolean).slice(-HMB_ACTIVITY_LOG_MAX_ROWS);
}

export function hmbNormalizeActivityLevel(value) {
  const level = clean(value).toUpperCase();
  if (["ERROR", "ERR", "FAILED", "FAILURE", "FATAL", "CRITICAL", "EXCEPTION"].includes(level)) return "ERROR";
  if (["WARNING", "WARN", "CAUTION", "CANCELLED", "CANCELED"].includes(level)) return "WARNING";
  if (["SUCCESS", "OK", "DONE", "COMPLETE", "COMPLETED"].includes(level)) return "SUCCESS";
  return "INFO";
}

export function hmbSummarizeActivityMessage(value, maximumCharacters = HMB_ACTIVITY_LOG_MESSAGE_MAX_CHARS) {
  const singleLine = clean(value).replace(/\s+/g, " ");
  if (!singleLine) return "";
  const maximum = clamp(Math.floor(Number(maximumCharacters) || HMB_ACTIVITY_LOG_MESSAGE_MAX_CHARS), 96, 1000);
  const dagPaths = Array.from(singleLine.matchAll(/(?:^|[\s,;:[('"=])(\|[^,;\s\]\)'"]+)/g))
    .map((match) => ({
      path: clean(match[1]),
      index: Number(match.index || 0) + Math.max(0, String(match[0] || "").indexOf(match[1])),
    }))
    .filter((item) => (item.path.match(/\|/g) || []).length >= 2);
  if (dagPaths.length > 1) {
    const prefix = singleLine.slice(0, dagPaths[0].index).replace(/[\s:;,\[(]+$/g, "");
    const summary = `${prefix || "Maya scene path details"} — ${dagPaths.length} DAG paths omitted; see the Maya log file.`;
    return summary.length <= maximum ? summary : `${summary.slice(0, maximum - 1).trimEnd()}…`;
  }
  const displayLine = dagPaths.length === 1
    ? `${singleLine.slice(0, dagPaths[0].index)}[DAG path]${singleLine.slice(dagPaths[0].index + dagPaths[0].path.length)}`
    : singleLine;
  if (displayLine.length <= maximum) return displayLine;
  const suffix = "… [details truncated; see Maya log]";
  return `${displayLine.slice(0, Math.max(1, maximum - suffix.length)).trimEnd()}${suffix}`;
}

function hmbActivityLevelFromStatus(status, message = "") {
  const statusKey = clean(status).toUpperCase();
  const messageKey = clean(message).toUpperCase();
  if (
    /(?:^|_)(?:FAILED|FAILURE|ERROR|FATAL|CRITICAL|EXCEPTION)(?:$|_)/.test(statusKey)
    || /\b(?:FAILED|FAILURE|ERROR|FATAL|CRITICAL|EXCEPTION)\b/.test(messageKey)
  ) return "ERROR";
  if (
    /(?:^|_)(?:WARNING|WARN|CANCELLED|CANCELED|METADATA_INCOMPLETE)(?:$|_)/.test(statusKey)
    || /\b(?:WARNING|WARN|CANCELLED|CANCELED|TIMED OUT|TIMEOUT)\b/.test(messageKey)
  ) return "WARNING";
  if (["SCENE_READY", "OUTLINER_READY", "VIDEO_READY", "COMPLETE", "COMPLETED", "SUCCESS"].includes(statusKey)) return "SUCCESS";
  return "INFO";
}

function hmbActivityLevelPriority(level) {
  return ({ INFO: 0, SUCCESS: 1, WARNING: 2, ERROR: 3 })[hmbNormalizeActivityLevel(level)] || 0;
}

function hmbActivityLogRowFromText(value) {
  const line = clean(value);
  if (!line) return null;
  if (/^(?:(?:[-*]|\d+[.):])\s*|\[\s*)?["']?\|[^,;\s\]\)"']+["']?\s*[,;\]]?$/.test(line)) return null;
  const structured = line.match(/^\[([^\]]*)\]\s+([A-Za-z_]+)\s+(.*)$/);
  if (structured) {
    const structuredLevel = hmbNormalizeActivityLevel(structured[2]);
    return {
      time: clean(structured[1]),
      level: structuredLevel === "INFO" && clean(structured[2]).toUpperCase() !== "INFO"
        ? hmbActivityLevelFromStatus("", structured[3])
        : structuredLevel,
      message: hmbSummarizeActivityMessage(structured[3]),
    };
  }
  const prefixed = line.match(/^(ERROR|ERR|FAILED|FAILURE|FATAL|CRITICAL|EXCEPTION|WARNING|WARN|SUCCESS|INFO)(?:\s*[:\-]\s*|\s+)(.*)$/i);
  if (prefixed) {
    return {
      time: "",
      level: hmbNormalizeActivityLevel(prefixed[1]),
      message: hmbSummarizeActivityMessage(prefixed[2]),
    };
  }
  return { time: "", level: hmbActivityLevelFromStatus("", line), message: hmbSummarizeActivityMessage(line) };
}

export function hmbActivityLogRowsForDisplay(state) {
  const source = state && typeof state === "object" ? state : {};
  const explicitText = String(source.activity_log_text == null ? "" : source.activity_log_text);
  let rows = [];
  const generationRows = source.activity_log?.some?.(row => row?.generation_event);
  if (!generationRows && (explicitText || source.activity_log_text_user_edited || source.activity_log_cleared)) {
    rows = explicitText.split(/\r?\n/).map(hmbActivityLogRowFromText).filter(Boolean);
  } else {
    rows = activityLogForDisplay(source).filter(entry => !entry.picker_shot_uuid
      || entry.picker_shot_uuid === clean(source.active_picker_shot_uuid)).map((entry) => ({
      ...entry,
      time: clean(entry.time),
      level: hmbNormalizeActivityLevel(entry.level),
      message: hmbSummarizeActivityMessage(entry.message),
    })).filter((entry) => entry.message);
  }
  const compactRows = [];
  const compactIndex = new Map();
  rows.forEach((entry) => {
    const signature = entry.operation_id && entry.generation_event
      ? entry.operation_id + ":" + entry.generation_event : clean(entry.message).toLowerCase();
    if (!signature) return;
    if (!compactIndex.has(signature)) {
      compactIndex.set(signature, compactRows.length);
      compactRows.push(entry);
      return;
    }
    const index = compactIndex.get(signature);
    const existing = compactRows[index];
    const strongestLevel = hmbActivityLevelPriority(entry.level) > hmbActivityLevelPriority(existing.level)
      ? hmbNormalizeActivityLevel(entry.level)
      : hmbNormalizeActivityLevel(existing.level);
    compactRows[index] = { ...existing, time: clean(entry.time) || clean(existing.time), level: strongestLevel };
  });
  rows = compactRows;
  if (hmbPickerGenerationOwnsLog(source)) return rows.slice(-HMB_ACTIVITY_LOG_MAX_ROWS);
  const represented = new Map();
  rows.forEach((entry, index) => {
    const signature = clean(entry.message).toLowerCase();
    if (signature) represented.set(signature, index);
  });
  const addNotification = (level, message) => {
    const summary = hmbSummarizeActivityMessage(message);
    const signature = summary.toLowerCase();
    if (!summary) return;
    const normalizedLevel = hmbNormalizeActivityLevel(level);
    if (represented.has(signature)) {
      const index = represented.get(signature);
      if (hmbActivityLevelPriority(normalizedLevel) > hmbActivityLevelPriority(rows[index]?.level)) {
        rows[index] = { ...rows[index], level: normalizedLevel };
      }
      return;
    }
    const prefixIndex = rows.findIndex((entry) => {
      const existing = clean(entry.message).toLowerCase();
      return existing.length >= 24 && (
        signature.startsWith(`${existing} —`)
        || existing.startsWith(`${signature} —`)
      );
    });
    if (prefixIndex >= 0) {
      const existing = rows[prefixIndex];
      const existingSignature = clean(existing.message).toLowerCase();
      const strongestLevel = hmbActivityLevelPriority(normalizedLevel) > hmbActivityLevelPriority(existing.level)
        ? normalizedLevel
        : hmbNormalizeActivityLevel(existing.level);
      const strongestMessage = summary.length >= clean(existing.message).length ? summary : clean(existing.message);
      rows[prefixIndex] = { ...existing, level: strongestLevel, message: strongestMessage };
      represented.delete(existingSignature);
      represented.set(strongestMessage.toLowerCase(), prefixIndex);
      return;
    }
    rows.push({ time: "", level: normalizedLevel, message: summary });
    represented.set(signature, rows.length - 1);
  };
  (Array.isArray(source.warnings) ? source.warnings : []).forEach((warning) => addNotification("WARNING", warning));
  addNotification(hmbActivityLevelFromStatus(source.status, source.message), source.message);
  return rows.slice(-HMB_ACTIVITY_LOG_MAX_ROWS);
}

export function hmbStateWithNotificationsLogged(next, previous = {}) {
  let state = next && typeof next === "object" ? { ...next } : {};
  if (hmbPickerGenerationOwnsLog(state)) return state;
  const priorMessage = clean(previous?.message);
  const nextMessage = clean(state.message);
  const priorWarnings = new Set((Array.isArray(previous?.warnings) ? previous.warnings : []).map(clean).filter(Boolean));
  const notificationsByMessage = new Map();
  const addNotification = (level, message) => {
    const summary = hmbSummarizeActivityMessage(message);
    if (!summary) return;
    const signature = summary.toLowerCase();
    const normalizedLevel = hmbNormalizeActivityLevel(level);
    const existing = notificationsByMessage.get(signature);
    if (!existing || hmbActivityLevelPriority(normalizedLevel) > hmbActivityLevelPriority(existing.level)) {
      notificationsByMessage.set(signature, { level: normalizedLevel, message: summary });
    }
  };
  (Array.isArray(state.warnings) ? state.warnings : [])
    .map(clean)
    .filter((warning) => warning && !priorWarnings.has(warning))
    .forEach((message) => addNotification("WARNING", message));
  if (nextMessage && nextMessage !== priorMessage) {
    addNotification(hmbActivityLevelFromStatus(state.status, nextMessage), nextMessage);
  }
  const loggedMessages = new Map();
  normalizeActivityLog(state.activity_log).forEach((entry) => {
    loggedMessages.set(hmbSummarizeActivityMessage(entry.message).toLowerCase(), hmbNormalizeActivityLevel(entry.level));
  });
  for (const notification of notificationsByMessage.values()) {
    const signature = notification.message.toLowerCase();
    const loggedLevel = loggedMessages.get(signature);
    if (loggedLevel && hmbActivityLevelPriority(loggedLevel) >= hmbActivityLevelPriority(notification.level)) continue;
    state = appendActivityLog(state, notification.level, notification.message);
    loggedMessages.set(signature, notification.level);
  }
  return state;
}

function currentLogTime() {
  try {
    return new Date().toLocaleTimeString("en-GB", { hour12: false });
  } catch (_error) {
    return "";
  }
}

function formatActivityLogEntry(entry) {
  if (!entry || !clean(entry.message)) return "";
  return `[${clean(entry.time) || "--:--:--"}] ${hmbNormalizeActivityLevel(entry.level)}  ${clean(entry.message)}`;
}

function structuredActivityLogText(state) {
  return activityLogForDisplay(state).map(formatActivityLogEntry).filter(Boolean).join("\n");
}

function editableActivityLogText(state) {
  const explicit = String(state?.activity_log_text == null ? "" : state.activity_log_text);
  if (explicit || state?.activity_log_text_user_edited || state?.activity_log_cleared) return explicit;
  return structuredActivityLogText(state);
}

function appendActivityLog(state, level, message) {
  const entry = { time: currentLogTime(), level: hmbNormalizeActivityLevel(level), message: hmbSummarizeActivityMessage(message) };
  if (!entry.message) return state;
  const existingText = editableActivityLogText(state);
  const line = formatActivityLogEntry(entry);
  return {
    ...state,
    activity_log: [...normalizeActivityLog(state.activity_log), entry].slice(-HMB_ACTIVITY_LOG_MAX_ROWS),
    activity_log_text: (existingText ? `${existingText.replace(/\s+$/, "")}\n${line}` : line).slice(-32000),
    activity_log_cleared: false,
  };
}

function activityLogForDisplay(state) {
  const entries = normalizeActivityLog(state.activity_log);
  if (entries.length || state.activity_log_cleared || !state.native_read_ready || !clean(state.scene_path)) return entries;
  const sceneName = clean(state.scene_path).replace(/\\/g, "/").split("/").pop() || clean(state.scene_path);
  const cameraNames = (Array.isArray(state.cameras) ? state.cameras : [])
    .map((item) => clean(item?.name || item?.full_path))
    .filter(Boolean);
  return [
    { time: "", level: "SUCCESS", message: `Maya scene loaded: ${sceneName}.` },
    { time: "", level: "INFO", message: `Frame information: start ${Number(state.start_frame || 0)}, current ${Number(state.current_frame || 0)}, end ${Number(state.end_frame || 0)}, FPS ${Number(state.source_fps || 0)}.` },
    { time: "", level: "INFO", message: `User cameras (${cameraNames.length}): ${cameraNames.join(", ") || "none"}.` },
    { time: "", level: "SUCCESS", message: "The atomic Maya READ snapshot is displayed." },
  ];
}

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function hmbActivityLogRowHtml(entry) {
  const level = hmbNormalizeActivityLevel(entry?.level);
  const message = hmbSummarizeActivityMessage(entry?.message);
  if (!message) return "";
  return `<div class="activity-log-row" data-level="${level}" role="listitem"><span class="activity-log-time">[${escapeHtml(clean(entry?.time) || "--:--:--")}]</span><span class="activity-log-level">${level}</span><span class="activity-log-message">${escapeHtml(message)}</span></div>`;
}

function hmbActivityLogHtml(rows, tr) {
  if (!rows.length) return `<div class="activity-log-empty">${escapeHtml(tr?.noActivity || "No activity yet.")}</div>`;
  return rows.map(hmbActivityLogRowHtml).filter(Boolean).join("");
}

const HMB_PICKER_STAGE_LABELS = {
  queued: ["대기 중", "Queued"],
  starting: ["작업 시작", "Starting"],
  starting_worker: ["작업 시작", "Starting worker"],
  read_scene: ["씬 읽는 중", "Reading scene"],
  run_video: ["영상 생성 중", "Generating video"],
  render_original_preview: ["원본 영상 생성 중", "Generating original video"],
  render_snapshot: ["스냅샷 생성 중", "Capturing snapshot"],
  opening_scene: ["씬 여는 중", "Opening scene"],
  loading_reference: ["참조 불러오는 중", "Loading references"],
  collecting_meshes: ["메시 수집 중", "Collecting meshes"],
  building_outliner: ["아웃라이너 구성 중", "Building outliner"],
  checking_visibility: ["가시성 확인 중", "Checking visibility"],
  scanning_cameras: ["카메라 확인 중", "Scanning cameras"],
  reading_timeline: ["타임라인 읽는 중", "Reading timeline"],
  validating_bindings: ["바인딩 확인 중", "Checking bindings"],
  applying_render_scope: ["출력 대상 적용 중", "Applying render scope"],
  preparing_scene: ["씬 준비 중", "Preparing scene"],
  preparing_full_smooth_geometry: ["스무스 메시 준비 중", "Preparing smooth meshes"],
  preparing_original_lambert_materials: ["원본 재질 준비 중", "Preparing materials"],
  preparing_depth: ["뎁스 준비 중", "Preparing depth"],
  analyzing_depth_range: ["뎁스 범위 계산 중", "Measuring depth range"],
  preparing_motion_guide: ["모션 가이드 준비 중", "Preparing motion guide"],
  rendering_frames: ["프레임 출력 중", "Rendering frames"],
  rendering_mask_frames: ["마스크 출력 중", "Rendering mask frames"],
  rendering_original_frames: ["원본 프레임 출력 중", "Rendering original frames"],
  rendering_depth: ["뎁스 프레임 출력 중", "Rendering depth frames"],
  rendering_depth_frames: ["뎁스 프레임 출력 중", "Rendering depth frames"],
  rendering_motion_guide: ["모션 가이드 출력 중", "Rendering motion guide"],
  rendering_motion_guide_frames: ["모션 가이드 출력 중", "Rendering motion guide"],
  encoding: ["영상 인코딩 중", "Encoding video"],
  checking_output: ["출력 파일 확인 중", "Checking output"],
  waiting_for_capture: ["캡처 대기 중", "Waiting for capture"],
  finishing_stage: ["단계 마무리 중", "Finishing stage"],
  finishing: ["단계 마무리 중", "Finishing stage"],
  completed: ["작업 완료", "Complete"],
  failed: ["작업 실패", "작업 실패"],
  cancelled: ["작업 취소", "Cancelled"],
};

function hmbPickerGenerationOwnsLog(state) {
  if (state?.operation_kind === "run_video") return true;
  const last = state?.activity_log?.at?.(-1);
  return !state?.operation_kind && Number(state?.operation_finished_at_ms) > 0
    && ["complete", "failed", "cancelled"].includes(last?.generation_event);
}

export function hmbPickerOperationHeadline(state, includePercent = true) {
  const active = clean(state?.active_picker_shot_uuid);
  const progress = state?.operation_progress || {};
  const owner = clean(progress.shot_uuid || state?.operation_picker_shot_uuid);
  const receipt = state?.read_requests_by_shot?.[active];
  const language = state?.language === "en" ? 1 : 0;
  const label = key => HMB_PICKER_STAGE_LABELS[key]?.[language];
  if (active && owner === active && state?.operation_kind && !state.operation_finished_at_ms) {
    const stage = clean(progress.stage).toLowerCase();
    const kind = clean(state?.operation_kind);
    const measured = progress.percent;
    if (stage === "render_complete" || stage === "scan_complete" || measured === 100) return label("finishing");
    const text = label(stage) || label(kind);
    if (text) return includePercent && Number.isFinite(measured) && measured >= 0 && measured < 100
      ? `${text} · ${Math.floor(measured)}%` : text;
  }
  if (receipt?.status === "queued") return label("queued");
  if (receipt?.status === "running") return label("read_scene");
  const last = state?.activity_log?.at?.(-1);
  if (!state?.operation_kind && last?.picker_shot_uuid === active && hmbPickerGenerationOwnsLog(state)) {
    if (last.generation_event === "complete") return label("completed");
    if (["failed", "cancelled"].includes(last.generation_event)) return label(last.generation_event);
  }
  return "";
}

// A percentage belongs to one worker stage and one Shot. At the boundary
// between passes or while encoding starts, show the stage without inventing a value.
function hmbPickerProgressPresentation(state, busy) {
  const progress = state?.operation_progress || {};
  const active = clean(state?.active_picker_shot_uuid);
  const generation = ["run_video", "render_original_preview"].includes(state?.operation_kind);
  const owner = clean(state?.operation_picker_shot_uuid);
  const visible = generation && busy && active && !state.operation_finished_at_ms
    && (owner || clean(progress.shot_uuid)) === active
    && (!clean(progress.shot_uuid) || clean(progress.shot_uuid) === active);
  if (!visible) {
    return { header: generation ? "" : hmbPickerOperationHeadline(state), stage: "", percent: "" };
  }
  if (state.status === "CANCELLING" || state.scene_stage === "CANCELLING") {
    return { header: "", stage: state.language === "en" ? "Stopping" : "중지 중", percent: "" };
  }
  const stage = hmbPickerOperationHeadline(state, false);
  const measured = progress.percent;
  const finishing = ["render_complete", "scan_complete", "finishing_stage", "finishing"].includes(clean(progress.stage).toLowerCase());
  const percent = !finishing && Number.isFinite(measured) && measured >= 0 && measured < 100
    ? `${Math.floor(measured)}%` : "";
  return { header: "", stage, percent };
}

function hmbPickerElapsedClock(state) {
  const owner = clean(state?.operation_picker_shot_uuid || state?.activity_log?.at?.(-1)?.picker_shot_uuid);
  const active = clean(state?.active_picker_shot_uuid);
  if ((owner && active !== owner) || (!owner && state?.picker_shots?.length > 1)) {
    return { start: 0, seconds: 0 };
  }
  const start = Number(state?.operation_started_at_ms || 0);
  if (start > 0 && state?.operation_kind && Number(state.operation_finished_at_ms || 0) < start) {
    return { start, seconds: Math.max(0, (Date.now() - start) / 1000) };
  }
  return { start: 0, seconds: Math.max(0, Number(state?.last_operation_seconds || 0)) };
}

function hmbPickerElapsedText(seconds) {
  return `${Math.floor(seconds / 60).toString().padStart(2, "0")}:${Math.floor(seconds % 60).toString().padStart(2, "0")}`;
}

function clamp(value, minimum, maximum) {
  return Math.max(minimum, Math.min(maximum, Number(value)));
}

function hmbVideoAssetHash(value) {
  let hash = 2166136261;
  for (const character of String(value || "")) {
    hash ^= character.charCodeAt(0);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

function hmbSnapshotUid(item, snapshotIndex = 0) {
  const explicit = clean(item?.snapshot_uid || item?.snapshot_id || item?.uid);
  if (explicit) return explicit;
  const identity = [
    clean(item?.path || item?.snapshot_path),
    clean(item?.url || item?.media_url || item?.snapshot_url),
    clean(item?.sha256 || item?.content_sha256 || item?.snapshot_sha256),
    clean(item?.video_uid),
    Number(item?.render_video_slot || item?.video_slot || 1),
    Number(item?.frame || item?.snapshot_frame || 0),
    Number(item?.created_at_ms || item?.created_at || 0),
    Number(snapshotIndex || 0),
  ].join("|");
  return `snapshot-${hmbVideoAssetHash(identity)}`;
}

export function hmbSnapshotOutputSelection(state, container = null) {
  const checked = (selector, value) => {
    const input = container?.querySelector?.(selector);
    return input && typeof input.checked === "boolean" ? input.checked : !!value;
  };
  return {
    include_original: checked("#original-preview-toggle", state?.original_enabled),
    include_mask: checked("#mask-playblast-toggle", state?.mask_enabled !== false),
    include_depth: checked("#depth-playblast-toggle", state?.depth_enabled),
  };
}

export function hmbSnapshotArtifactType(item) {
  const role = clean(item?.artifact_type).toLowerCase();
  return ["original", "mask", "depth"].includes(role) ? role : "mask";
}

export function hmbSnapshotViewportLabel(item, tr = TEXT.en) {
  const role = hmbSnapshotArtifactType(item);
  const roleLabel = role === "original" ? "Original" : role === "depth" ? (tr.depth || "Depth") : (tr.mask || "Mask");
  return `${tr.snapshot || "Snapshot"} · ${roleLabel}`;
}

function hmbSnapshotSelectionState(state, snapshot, viewportMode = "snapshot") {
  return {
    ...state,
    viewport_mode: snapshot && viewportMode === "snapshot" ? "snapshot" : "video",
    active_snapshot_uid: clean(snapshot?.snapshot_uid),
    snapshot_active: !!snapshot && viewportMode === "snapshot",
    snapshot_frame: Number(snapshot?.frame ?? state?.snapshot_frame ?? 0),
    snapshot_video_slot: snapshot ? Number(snapshot.render_video_slot || snapshot.video_slot || 1) : 0,
    snapshot_data_uri: "",
    snapshot_path: clean(snapshot?.path), snapshot_url: clean(snapshot?.url), snapshot_sha256: clean(snapshot?.sha256),
    snapshot_artifact_type: hmbSnapshotArtifactType(snapshot),
    snapshot_batch_uid: clean(snapshot?.snapshot_batch_uid),
  };
}

export function hmbDeletePickerSnapshot(state, uid) {
  const targetUid = clean(uid), history = hmbSnapshotHistory(state);
  const index = history.findIndex((item) => clean(item.snapshot_uid) === targetUid);
  const remaining = history.filter((item) => clean(item.snapshot_uid) !== targetUid);
  const next = { ...state, snapshots: remaining };
  if (clean(state?.active_snapshot_uid) !== targetUid) return next;
  const fallback = remaining[Math.max(0, Math.min(index - 1, remaining.length - 1))] || null;
  return hmbSnapshotSelectionState(next, fallback, clean(state?.viewport_mode) || "snapshot");
}

// A snapshot delete owns only one immutable history UID. Local tombstones stay
// after success so crossed backend echoes cannot restore the deleted image.
export function hmbBeginOptimisticPickerSnapshotDeletion(container, state, uid, actionId = "") {
  const snapshot = hmbSnapshotHistory(state).find((item) => clean(item.snapshot_uid) === clean(uid));
  if (!snapshot) return { state, action_id: "" };
  if (!(container.__hmbPickerSnapshotDeletions instanceof Map)) container.__hmbPickerSnapshotDeletions = new Map();
  const deleted = hmbDeletePickerSnapshot(state, snapshot.snapshot_uid);
  const record = {
    snapshot: { ...snapshot }, snapshot_uid: snapshot.snapshot_uid,
    runtime_instance_id: clean(state.runtime_instance_id),
    action_id: clean(actionId) || `delete_snapshot-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
    previous_active_uid: clean(state.active_snapshot_uid), previous_viewport_mode: clean(state.viewport_mode),
    deleted_active_uid: clean(deleted.active_snapshot_uid), deleted_viewport_mode: clean(deleted.viewport_mode),
  };
  container.__hmbPickerSnapshotDeletions.set(record.action_id, record);
  return { state: deleted, action_id: record.action_id, snapshot_uid: record.snapshot_uid };
}

function hmbRestoreRejectedPickerSnapshot(state, record, local = state) {
  const history = hmbSnapshotHistory(state);
  if (record.snapshot && !history.some((item) => clean(item.snapshot_uid) === record.snapshot_uid)) history.push({ ...record.snapshot });
  let restored = { ...state, snapshots: hmbSnapshotHistory({ snapshots: history }) };
  const unchangedSelection = clean(local?.active_snapshot_uid) === record.deleted_active_uid
    && clean(local?.viewport_mode) === record.deleted_viewport_mode;
  const selectedUid = unchangedSelection ? record.previous_active_uid : clean(local?.active_snapshot_uid);
  const selected = restored.snapshots.find((item) => clean(item.snapshot_uid) === selectedUid) || null;
  return hmbSnapshotSelectionState(restored, selected,
    unchangedSelection ? record.previous_viewport_mode : clean(local?.viewport_mode));
}

export function hmbApplyOptimisticPickerSnapshotDeletions(container, incoming) {
  const deletions = container?.__hmbPickerSnapshotDeletions;
  if (!(deletions instanceof Map) || !deletions.size) return incoming;
  let state = normalize(incoming);
  for (const [actionId, record] of deletions) {
    if (clean(state.runtime_instance_id) !== record.runtime_instance_id) {
      deletions.delete(actionId);
      continue;
    }
    const result = state.snapshot_delete_results?.[actionId];
    if (clean(state.state_writer) === "python" && result?.status === "rejected" && !record.confirmed) {
      state = hmbRestoreRejectedPickerSnapshot(state, record, container.__hmbPendingPickerState || state);
      deletions.delete(actionId);
      continue;
    }
    if (clean(state.state_writer) === "python" && ["removed", "absent"].includes(result?.status)) {
      record.confirmed = true;
      delete record.snapshot;
    }
    state = hmbDeletePickerSnapshot(state, record.snapshot_uid);
  }
  for (const [actionId, record] of deletions) {
    if (deletions.size <= 512) break;
    if (record.confirmed) deletions.delete(actionId);
  }
  return state;
}

export function hmbClearDeletedPickerSnapshotPreview(container, snapshot) {
  const url = hmbSnapshotMediaUrl(snapshot);
  const pending = container?.__hmbPendingPickerSnapshotImage;
  if (pending?.url === url) delete container.__hmbPendingPickerSnapshotImage;
  const image = container?.querySelector?.("#picker-snapshot-image");
  if (image && clean(image.getAttribute?.("src")) === url) {
    image.hidden = true;
    image.remove?.();
  }
}

export function hmbRejectOptimisticPickerSnapshotDeletion(container, state, actionId) {
  const record = container?.__hmbPickerSnapshotDeletions?.get?.(actionId);
  if (!record || record.confirmed || clean(state?.runtime_instance_id) !== record.runtime_instance_id) return state;
  container.__hmbPickerSnapshotDeletions.delete(actionId);
  return hmbApplyOptimisticPickerSnapshotDeletions(container, hmbRestoreRejectedPickerSnapshot(state, record));
}

export function hmbSnapshotHistory(state) {
  return (Array.isArray(state?.snapshots) ? state.snapshots : [])
    .map((item, snapshotIndex) => ({ item, snapshotIndex }))
    .filter(({ item }) => (
      item
      && typeof item === "object"
      && !!clean(item.url || item.media_url || item.path || item.snapshot_path)
    ))
    .map(({ item, snapshotIndex }) => ({
      ...item,
      snapshot_uid: hmbSnapshotUid(item, snapshotIndex),
      artifact_type: hmbSnapshotArtifactType(item),
      snapshot_batch_uid: clean(item?.snapshot_batch_uid),
      __snapshot_index: snapshotIndex,
    }))
    .sort((left, right) => (
      Number(left.created_at_ms || 0) - Number(right.created_at_ms || 0)
      || left.__snapshot_index - right.__snapshot_index
    ))
    .slice(-HMB_PICKER_MAX_SNAPSHOTS)
    .map((item) => {
      const next = { ...item };
      delete next.__snapshot_index;
      delete next.data_uri;
      delete next.snapshot_data_uri;
      return next;
    });
}

function hmbSnapshotMediaUrl(item) {
  const explicit = clean(item?.url || item?.media_url || item?.snapshot_url);
  return explicit && !explicit.startsWith("data:")
    ? explicit
    : videoSourceUrl(item?.path || item?.snapshot_path);
}

// Navigation swaps the decoded snapshot or reuses one video for several cards.
// Bind the gesture to the displayed media, workspace and canvas until drop.
function hmbInstallPickerSnapshotCanvasDrop(container, on, currentState, locked, dispatchCommand) {
  const win = container.ownerDocument?.defaultView;
  let active = null;

  function selection(image) {
    const video = image.id === "picker-video";
    if (!image.isConnected || image.hidden
        || container.__hmbVideoPickerExpanded !== true || container.__hmbVideoPickerDeleted
        || container.__hmbPendingPickerSnapshotImage || !image.getClientRects().length
        || image !== container.querySelector(video ? ".viewport-stage #picker-video" : ".viewport-stage #picker-snapshot-image")) return null;
    const state = currentState();
    const owner = hmbUuid(state.active_picker_shot_uuid);
    const workspace = hmbActivePickerWorkspace(state);
    if (!owner || !state.runtime_instance_id || workspace?.workspace_uuid !== owner
        || hmbPickerSceneWorkspace(state) !== owner || pickerShotStatus(state, workspace)
        || hmbPickerToolsOverride(state, container) || locked(state)
        || ["RUN_PENDING", "SNAPSHOT_PENDING"].includes(state.status)) return null;
    const common = {
      runtime: state.runtime_instance_id, channel: state.channel_uuid, bound: workspace.bound_shot_uuid,
      owner, url: image.src, scene: state.scene_path,
    };
    if (video) {
      if (state.viewport_mode !== "video" || !image.paused || image.seeking || image.error
          || image.readyState < 2 || !image.videoWidth || !image.videoHeight
          || image.currentSrc !== image.src || hmbVideoPickerRequestedPlaybackUid(container)
          || !Number.isFinite(image.duration) || !(image.duration > 0)
          || !Number.isFinite(image.currentTime) || image.currentTime < 0 || image.currentTime > image.duration) return null;
      const preview = hmbVideoPickerPreviewDescriptorNormalized(state, container);
      if (preview.kind !== "video" || image.getAttribute("src") !== preview.url
          || preview.videoUid !== clean(workspace.preview_video_uid)) return null;
      const original = state.original_preview_enabled
        && preview.url === videoSourceUrl(state.original_video_url || state.original_video_path);
      const item = original ? null : previewVideo(state);
      if (!original && (!item || item.video_uid !== preview.videoUid
          || !workspace.video_asset_uids.includes(preview.videoUid)
          || (item.picker_shot_uuid && item.picker_shot_uuid !== owner))) return null;
      const metadata = original ? state.original_metadata : item.frame_metadata;
      const version = new URL(image.src).searchParams.get("v") || "";
      const signature = version ? "" : clean(item?.thumbnail_source_signature || item?.video_metadata_source_signature);
      if (!/^\d+$/.test(version) && !/^[0-9a-f]{24}$/.test(signature)) return null;
      return {
        ...common, mime: "application/x-hmb-picker-frame", uid: preview.videoUid || owner,
        videoUid: preview.videoUid, original, version, signature,
        start: Number(metadata?.start_frame ?? 1), fps: Number(metadata?.fps || item?.video_metadata?.frame_rate || 0),
        timeUs: Math.round(image.currentTime * 1e6), durationUs: Math.round(image.duration * 1e6),
      };
    }
    if (!image.complete || !image.naturalWidth || state.viewport_mode !== "snapshot" || !state.snapshot_active) return null;
    const item = state.snapshots.find(row => row.snapshot_uid === state.active_snapshot_uid);
    if (item?.picker_shot_uuid !== owner || !/^[0-9a-f]{64}$/.test(item.sha256)
        || image.getAttribute("src") !== hmbSnapshotMediaUrl(item)) return null;
    return {
      ...common, mime: "application/x-hmb-picker-snapshot", uid: item.snapshot_uid, sha256: item.sha256,
    };
  }

  function end() {
    if (!active) return;
    active.image.removeEventListener("dragend", end, true);
    for (const type of ["play", "seeking", "emptied"]) active.image.removeEventListener(type, end, true);
    active.canvas.removeEventListener("dragover", over, true);
    active.canvas.removeEventListener("drop", drop, true);
    active = null;
  }

  function blankPane(event) {
    return active && (event.target === active.pane || event.target === active.viewport)
      && container.closest(".react-flow__viewport") === active.viewport
      && active.viewport.closest(".react-flow__pane") === active.pane
      && active.pane.closest(".react-flow") === active.canvas
      && Array.from(event.dataTransfer?.types || []).includes(active.source.mime);
  }

  function over(event) {
    if (!blankPane(event)) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "copy";
  }

  function drop(event) {
    const valid = blankPane(event);
    const { canvas, viewport, image, source } = active;
    end();
    if (!valid || event.dataTransfer.getData(source.mime) !== source.uid) return;
    event.preventDefault();
    event.stopPropagation();
    const latest = selection(image);
    if (!latest || Object.keys(source).some(key => source[key] !== latest[key])) return;
    const transform = win.getComputedStyle(viewport).transform;
    const matrix = new win.DOMMatrixReadOnly(transform === "none" ? undefined : transform);
    if (!matrix.is2D || matrix.b || matrix.c || matrix.a <= 0 || matrix.d <= 0) return;
    const bounds = viewport.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / matrix.a;
    const y = (event.clientY - bounds.top) / matrix.d;
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    const ticket = win.__hmbBeginImageCanvasDrop?.(canvas, {x, y, image})
      || "hmb-image-canvas-drop-" + Array.from(win.crypto.getRandomValues(new Uint8Array(16)),
        byte => byte.toString(16).padStart(2, "0")).join("");
    const cancel = () => win.__hmbCancelImageCanvasDrop?.(ticket);
    const location = { picker_shot_uuid: source.owner, x, y, drop_selection: ticket };
    const result = source.sha256
      ? dispatchCommand("snapshot_to_loader", { ...location, snapshot_uid: source.uid, sha256: source.sha256 })
      : dispatchCommand("preview_frame_to_loader", {
        ...location, channel_uuid: source.channel || "", bound_shot_uuid: source.bound || "",
        video_uid: source.videoUid, original: source.original, source_version: source.version,
        source_signature: source.signature, start_frame: source.start, fps: source.fps,
        time_us: source.timeUs, duration_us: source.durationUs, paused: true,
      });
    if (!result.delivered) cancel();
    result.deliveryPromise?.then(outcome => { if (!outcome.ok) cancel(); });
  }

  on(container, "dragstart", event => {
    const image = event.target;
    if (!["picker-snapshot-image", "picker-video"].includes(image?.id) || container.__hmbVideoPickerExpanded !== true) return;
    // The video reorder controller otherwise cancels any drag outside its cards.
    event.stopImmediatePropagation();
    end();
    const source = selection(image);
    const viewport = container.closest(".react-flow__viewport");
    const pane = viewport?.closest(".react-flow__pane");
    const canvas = pane?.closest(".react-flow");
    if (!source || !canvas || !win || !event.dataTransfer || event.defaultPrevented) {
      event.preventDefault();
      return;
    }
    // Remove the browser's default image URL/HTML. Only a local UID travels.
    event.dataTransfer.items.clear();
    event.dataTransfer.setData(source.mime, source.uid);
    event.dataTransfer.effectAllowed = "copy";
    win.__hmbImageDragPreview?.(event, image);
    active = { canvas, pane, viewport, image, source };
    image.addEventListener("dragend", end, true);
    for (const type of ["play", "seeking", "emptied"]) image.addEventListener(type, end, true);
    canvas.addEventListener("dragover", over, true);
    canvas.addEventListener("drop", drop, true);
  }, true);
  return end;
}

function hmbVideoAssetUid(item, catalogIndex = 0) {
  const explicit = clean(item?.video_uid || item?.source_uid || item?.asset_uid);
  if (explicit) return explicit;
  const identity = [
    clean(item?.project_video_path),
    clean(item?.video_path),
    clean(item?.video_url),
    clean(item?.run_id || item?.bundle_run_id || item?.pair_run_id),
    clean(item?.generation_role || item?.video_role || item?.media_kind),
    Number(item?.created_at_ms || item?.created_at || 0),
    Number(catalogIndex || 0),
  ].join("|");
  return `video-${hmbVideoAssetHash(identity)}`;
}

function hmbVideoAssetPath(item) {
  return clean(item?.video_url || item?.project_video_path || item?.video_path);
}

function hmbVideoAssetThumbnailUrl(item) {
  return clean(item?.thumbnail_url || item?.poster_url);
}

function hmbVideoAssetHasMedia(item) {
  return !!hmbVideoAssetPath(item);
}

export function hmbSelectedVideoAssets(state) {
  const source = Array.isArray(state?.videos) ? state.videos : [];
  const indexed = source
    .filter((item) => item && typeof item === "object" && hmbVideoAssetHasMedia(item))
    .map((item, catalogIndex) => ({
      ...item,
      video_uid: hmbVideoAssetUid(item, catalogIndex),
      __catalog_index: catalogIndex,
    }));
  const activeWorkspace = hmbActivePickerWorkspace(state);
  if (activeWorkspace && Array.isArray(activeWorkspace.selected_video_uids)) {
    const allowedAssets = Object.prototype.hasOwnProperty.call(activeWorkspace, "video_asset_uids")
      ? new Set(hmbPickerWorkspaceAssetUids(activeWorkspace))
      : null;
    const orderedUids = Array.from(new Set(activeWorkspace.selected_video_uids.map(clean).filter(Boolean)))
      .filter((uid) => !allowedAssets || allowedAssets.has(uid))
      .slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
    const byUid = new Map(indexed.map((item) => [clean(item.video_uid), item]));
    return orderedUids.map((uid, index) => {
      const item = byUid.get(uid);
      if (!item) return null;
      const next = {
        ...item,
        selected: true,
        selection_order: index + 1,
        video_slot: index + 1,
      };
      delete next.__catalog_index;
      return next;
    }).filter(Boolean);
  }
  const explicitSelection = indexed.some((item) => (
    Object.prototype.hasOwnProperty.call(item, "selected")
    || Math.floor(Number(item.selection_order || 0)) > 0
  ));
  const selected = indexed.filter((item) => (
    explicitSelection
      ? item.selected === true || (item.selected !== false && Number(item.selection_order || 0) > 0)
      : true
  ));
  selected.sort((left, right) => {
    const leftOrder = explicitSelection
      ? Number(left.selection_order || left.video_slot || left.__catalog_index + 1)
      : Number(left.video_slot || left.__catalog_index + 1);
    const rightOrder = explicitSelection
      ? Number(right.selection_order || right.video_slot || right.__catalog_index + 1)
      : Number(right.video_slot || right.__catalog_index + 1);
    return leftOrder - rightOrder || left.__catalog_index - right.__catalog_index;
  });
  // Keep the bounded ordered selection visible to workspace migration.  The
  // preview is independent from generator order and may point at any member.
  return selected.slice(0, HMB_PICKER_MAX_SELECTED_VIDEOS).map((item, index) => {
    const next = {
      ...item,
      selected: true,
      selection_order: index + 1,
      video_slot: index + 1,
    };
    delete next.__catalog_index;
    return next;
  });
}

function hmbApplyVideoAssetSelection(state, orderedUids, requestedPreviewUid = "") {
  const source = Array.isArray(state?.videos) ? state.videos : [];
  const pickerShots = Array.isArray(state?.picker_shots)
    ? state.picker_shots.map((row) => {
      const cloned = {
        ...row,
        selected_video_uids: Array.isArray(row?.selected_video_uids) ? [...row.selected_video_uids] : [],
      };
      if (Array.isArray(row?.video_asset_uids)) cloned.video_asset_uids = [...row.video_asset_uids];
      else delete cloned.video_asset_uids;
      return cloned;
    })
    : [];
  const activeWorkspaceUuid = hmbUuid(state?.active_picker_shot_uuid);
  const activeWorkspace = pickerShots.find((row) => hmbUuid(row?.workspace_uuid) === activeWorkspaceUuid)
    || pickerShots[0]
    || null;
  const sourceUids = source.map((item, catalogIndex) => hmbVideoAssetUid(item, catalogIndex));
  const knownUids = new Set(sourceUids);
  const hasOwnedAssetContract = !!activeWorkspace
    && Object.prototype.hasOwnProperty.call(activeWorkspace, "video_asset_uids");
  const ownedUids = hasOwnedAssetContract
    ? hmbPickerWorkspaceAssetUids(activeWorkspace)
    : sourceUids.filter(Boolean);
  const ownedUidSet = new Set(ownedUids);
  const candidates = Array.from(new Set(
    (Array.isArray(orderedUids) ? orderedUids : []).map(clean).filter(Boolean),
  )).filter((uid) => knownUids.has(uid) && ownedUidSet.has(uid));
  const uniqueOrder = candidates.slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
  const orderByUid = new Map(uniqueOrder.map((uid, index) => [uid, index + 1]));
  const videos = source.map((item, catalogIndex) => {
    const uid = hmbVideoAssetUid(item, catalogIndex);
    const selectionOrder = Number(orderByUid.get(uid) || 0);
    const next = {
      ...item,
      video_uid: uid,
      selected: selectionOrder > 0,
      selection_order: selectionOrder,
      video_slot: selectionOrder,
    };
    if (next.frame_metadata && typeof next.frame_metadata === "object") {
      next.frame_metadata = {
        ...next.frame_metadata,
        video_slot: selectionOrder > 0 ? `@video${selectionOrder}` : "",
      };
    }
    if (Array.isArray(next.markers)) {
      next.markers = next.markers.map((marker) => ({
        ...marker,
        video_slot: selectionOrder > 0 ? selectionOrder : Number(marker?.video_slot || 1),
      }));
    }
    return next;
  });
  const byUid = new Map(videos.map((item) => [clean(item.video_uid), item]));
  let previewUid = clean(requestedPreviewUid || state?.preview_video_uid || state?.selected_video_uid);
  if (!byUid.has(previewUid) || !ownedUidSet.has(previewUid)) {
    previewUid = uniqueOrder[0] || ownedUids.find((uid) => byUid.has(uid)) || "";
  }
  const preview = byUid.get(previewUid) || null;
  const previewOrder = Number(orderByUid.get(previewUid) || 0);
  const selectedSlot = previewOrder > 0
    ? previewOrder
    : clamp(Number(state?.selected_video_slot || 1), 1, Math.max(1, uniqueOrder.length));
  if (activeWorkspace) {
    const workspaceChanged = JSON.stringify(activeWorkspace.selected_video_uids) !== JSON.stringify(uniqueOrder)
      || clean(activeWorkspace.preview_video_uid) !== previewUid;
    activeWorkspace.selected_video_uids = [...uniqueOrder];
    activeWorkspace.preview_video_uid = previewUid;
    activeWorkspace.selected_video_slot = selectedSlot;
    if (workspaceChanged) activeWorkspace.revision = Math.max(0, Math.floor(Number(activeWorkspace.revision || 0))) + 1;
  }
  return {
    ...state,
    picker_shots: pickerShots,
    videos,
    video_library_version: 1,
    max_selected_videos: HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS,
    active_slot_count: Math.max(1, uniqueOrder.length),
    selected_video_slot: selectedSlot,
    preview_video_uid: previewUid,
    selected_video_uid: previewUid,
    selected_video_path: hmbVideoAssetPath(preview),
  };
}

// This editor-only notification carries names and source IDs. Executable media
// still comes exclusively from the SDK's verified VIDEO_OUT / Shot snapshot.
export function hmbPreviewPickerShotSelections(container, next, rollbackState = null) {
  const view = container.ownerDocument?.defaultView;
  const publisher = hmbUuid(next?.picker_publisher_instance_uuid);
  const channel = hmbUuid(next?.channel_uuid);
  if (!view?.CustomEvent || !publisher) return;
  const eventName = "hmb-shot-media-selection-preview-v1";
  const scope = publisher + "/" + channel;
  if (container.__hmbPickerSelectionPreview?.scope !== scope) {
    container.__hmbPickerSelectionPreview = { scope, shots: new Map() };
  }
  const previous = container.__hmbPickerSelectionPreview.shots;
  const workspace = next.picker_shots || [];
  const shots = channel ? workspace.filter(row => hmbUuid(row.bound_shot_uuid)).map(row =>
    ({ row, key: row.bound_shot_uuid, shotId: row.bound_shot_uuid, channel, direct: false })) : [];
  const active = workspace.find(row => row.workspace_uuid === next.active_picker_shot_uuid);
  if (active) shots.push({row: active, key: "direct", shotId: active.workspace_uuid, channel: publisher, direct: true});
  const activeKeys = new Set(shots.map(item => item.key));
  for (const key of previous.keys()) if (!activeKeys.has(key)) previous.delete(key);
  const nextRevision = () => {
    const revision = Math.max(Math.floor((view.performance.timeOrigin + view.performance.now()) * 1000),
      (container.__hmbPickerSelectionPreviewRevision || 0) + 1);
    container.__hmbPickerSelectionPreviewRevision = revision;
    return revision;
  };
  let byUid;
  for (const {row: shot, key, shotId, channel: previewChannel, direct} of shots) {
    const uids = shot.selected_video_uids || [];
    const identity = JSON.stringify([shotId, uids]);
    const rowRevision = Number(shot.revision) || 0;
    const previousShot = previous.get(key);
    if (rollbackState) {
      const restored = (rollbackState.picker_shots || []).find(row => direct
        ? row.workspace_uuid === rollbackState.active_picker_shot_uuid : row.bound_shot_uuid === shotId);
      if (restored && JSON.stringify([direct ? restored.workspace_uuid : restored.bound_shot_uuid,
        restored.selected_video_uids || []]) === identity) continue;
      if (!previousShot || previousShot.identity !== identity || previousShot.rowRevision !== rowRevision) continue;
      container.dispatchEvent(new view.CustomEvent(eventName, { bubbles: true, composed: true,
        detail: { ...previousShot.detail, revision: nextRevision(), cancelled: true } }));
      previous.delete(key);
      continue;
    }
    if (previousShot?.detail.shot_uuid === shotId && rowRevision < previousShot.rowRevision) continue;
    if (previousShot?.identity === identity) {
      previousShot.rowRevision = rowRevision;
      continue;
    }
    if (!byUid) byUid = new Map((next.videos || []).map((item, index) =>
      [hmbVideoAssetUid(item, index), hmbVideoAssetTitle(item, index)]));
    if (uids.some(uid => !byUid.has(uid))) continue;
    const rows = uids.map(source_uid => ({ source_uid, label: byUid.get(source_uid) }));
    const detail = { schema: eventName, kind: "picker", publisher_instance_uuid: publisher,
      channel_uuid: previewChannel, shot_uuid: shotId, revision: nextRevision(), rows };
    if (direct) detail.scope = "direct";
    previous.set(key, { identity, rowRevision, detail });
    container.dispatchEvent(new view.CustomEvent(eventName, { detail, bubbles: true, composed: true }));
  }
}

export function hmbToggleVideoAssetSelection(state, uid) {
  if (pickerShotStatus(state, hmbActivePickerWorkspace(state))) return state;
  const targetUid = clean(uid);
  if (!targetUid) return { ...state };
  const ordered = hmbSelectedVideoAssets(state).map((item) => clean(item.video_uid));
  const index = ordered.indexOf(targetUid);
  const replacement = [...ordered];
  if (index >= 0) replacement.splice(index, 1);
  else if (replacement.length < HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS) replacement.push(targetUid);
  const currentPreview = clean(state?.preview_video_uid || state?.selected_video_uid);
  // Generator selection and viewport playback are independent. Keep an
  // already valid preview while cards are added/removed so a lightweight
  // selection click cannot trigger video decoding, `load()`, or a viewport
  // repaint. Even deselecting the currently previewed or last selected card
  // keeps the Loader preview cursor; only explicit Play, asset deletion, or a
  // Shot switch may replace it. The first selection still supplies a fallback.
  const requestedPreview = currentPreview
    || (index < 0 ? targetUid : (replacement[0] || ""));
  return hmbApplyVideoAssetSelection(state, replacement, requestedPreview);
}

export function hmbMoveSelectedVideoAsset(state, uid, targetIndex) {
  if (pickerShotStatus(state, hmbActivePickerWorkspace(state))) return state;
  const targetUid = clean(uid);
  const ordered = hmbSelectedVideoAssets(state).map((item) => clean(item.video_uid));
  const currentIndex = ordered.indexOf(targetUid);
  if (currentIndex < 0 || !ordered.length) return { ...state };
  const destination = clamp(Math.floor(Number(targetIndex || 0)), 0, ordered.length - 1);
  ordered.splice(currentIndex, 1);
  ordered.splice(destination, 0, targetUid);
  // Generator order and preview/playback are independent state. Reordering a
  // card must not silently route the dragged clip into the shared viewport or
  // interrupt a clip that is already playing.
  const retainedPreviewUid = clean(state?.preview_video_uid || state?.selected_video_uid);
  return hmbApplyVideoAssetSelection(state, ordered, retainedPreviewUid);
}

export function hmbMoveSelectedVideoAssetInWorkspace(stateValue, workspaceUuidValue, uid, targetIndex) {
  const state = stateValue && typeof stateValue === "object" ? stateValue : {};
  const workspaceUuid = hmbUuid(workspaceUuidValue);
  const workspace = state.picker_shots.find(
    (row) => hmbUuid(row?.workspace_uuid) === workspaceUuid,
  );
  if (!workspace) return state;
  if (hmbUuid(state.active_picker_shot_uuid) !== workspaceUuid && hmbPickerShotReadBusy(state)) return state;
  const workingState = hmbUuid(state.active_picker_shot_uuid) === workspaceUuid
    ? state
    : hmbSwitchLocalPickerShot(state, workspaceUuid);
  return hmbMoveSelectedVideoAsset(workingState, uid, targetIndex);
}

function hmbPlaceVideoPickerCards(parent, cards, protectedCard = null) {
  const protectedIndex = cards.indexOf(protectedCard);
  if (protectedIndex < 0) {
    cards.forEach((card, index) => {
      const current = parent.children?.[index] || null;
      if (current === card) return;
      if (typeof parent.insertBefore === "function") parent.insertBefore(card, current);
      else parent.appendChild?.(card);
    });
    return;
  }
  // Removing even the same video element from the document can pause it.
  // Move the siblings around the retained player instead of moving its card.
  let neighbor = protectedCard;
  for (let index = protectedIndex - 1; index >= 0; index -= 1) {
    const card = cards[index];
    if (card.nextElementSibling !== neighbor) parent.insertBefore(card, neighbor);
    neighbor = card;
  }
  neighbor = protectedCard;
  for (let index = protectedIndex + 1; index < cards.length; index += 1) {
    const card = cards[index];
    const current = neighbor.nextElementSibling;
    if (current !== card) parent.insertBefore(card, current);
    neighbor = card;
  }
}

function hmbQueueVideoPickerCardOrder(container, parent, cards) {
  if (container?.__hmbQueueVideoPickerCardOrder) {
    container.__hmbQueueVideoPickerCardOrder(parent, cards);
  } else {
    const player = container?.__hmbCompactSharedVideoPlayer;
    const playerCard = player && cards.find(card => card.contains?.(player));
    hmbPlaceVideoPickerCards(parent, cards, playerCard);
  }
}

const hmbVideoPickerCardFeedbacks = new WeakMap();

function hmbApplySelectedVideoAssetOrderToDomNormalized(container, normalized, tr = null,
  locked = false, layoutOwner = container, orderedGridCards = null) {
  const compactRows = Array.from(container?.querySelectorAll?.(
    "[data-picker-shot-row][data-picker-shot-layout='compact']",
  ) || []);
  const catalogByUid = compactRows.length ? hmbVideoPickerCatalogByUid(normalized) : null;
  for (const rowElement of compactRows) {
    const workspaceUuid = hmbUuid(rowElement.getAttribute?.("data-picker-shot-row"));
    const workspace = normalized.picker_shots.find(
      (row) => hmbUuid(row?.workspace_uuid) === workspaceUuid,
    );
    if (!workspace) continue;
    const rowLocked = locked || pickerShotStatus(normalized, workspace);
    const selectedUids = Array.from(new Set(
      (Array.isArray(workspace.selected_video_uids) ? workspace.selected_video_uids : [])
        .map(clean).filter(Boolean),
    )).slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
    const selectedOrder = new Map(selectedUids.map((uid, index) => [uid, index + 1]));
    const selectionFull = selectedUids.length >= HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS;
    const cards = Array.from(rowElement.querySelectorAll?.(".compact-shot-asset[data-video-uid]") || []);
    const compactAssets = rowElement.querySelector?.("[data-compact-shot-assets]");
    const cardByUid = new Map(cards.map((card) => [clean(card.getAttribute?.("data-video-uid")), card]));
    const desiredUids = hmbVideoPickerWorkspaceVideos(normalized, workspace, catalogByUid).map((video) => video.uid);
    if (compactAssets && typeof compactAssets.insertBefore === "function") {
      hmbQueueVideoPickerCardOrder(layoutOwner, compactAssets, desiredUids.map(uid => cardByUid.get(uid)).filter(Boolean));
      desiredUids.forEach((uid, index) => {
        const card = cardByUid.get(uid) || null;
        if (!card) return;
        const slotNumber = String(index + 1);
        if (card.getAttribute?.("data-picker-shot-slot") !== slotNumber) {
          card.setAttribute?.("data-picker-shot-slot", slotNumber);
        }
        const slot = card.querySelector?.(".compact-slot-number");
        const slotText = slotNumber.padStart(2, "0");
        if (slot && slot.textContent !== slotText) slot.textContent = slotText;
        const title = clean(card.getAttribute?.("title"));
        const label = `${workspace.name} video ${slotNumber}: ${title}`;
        if (title && card.getAttribute?.("aria-label") !== label) {
          card.setAttribute?.("aria-label", label);
        }
      });
    }
    for (const card of cards) {
      const uid = clean(card.getAttribute?.("data-video-uid"));
      const order = Number(selectedOrder.get(uid) || 0);
      const selectedAsset = order > 0;
      const blocked = !selectedAsset && selectionFull;
      const draggable = selectedAsset && !rowLocked && selectedUids.length > 1;
      const fingerprint = `${order}:${blocked}:${!!rowLocked}:${draggable}:${normalized.language}:${!!tr}`;
      if (hmbVideoPickerCardFeedbacks.get(card) === fingerprint) continue;
      hmbVideoPickerCardFeedbacks.set(card, fingerprint);
      card.classList?.toggle?.("selected", selectedAsset);
      card.setAttribute?.("data-selected-video-order", String(order));
      if (selectedAsset) {
        card.setAttribute?.("data-selected-video-uid", uid);
        card.setAttribute?.("draggable", String(draggable));
      } else {
        card.removeAttribute?.("data-selected-video-uid");
        card.setAttribute?.("draggable", "false");
      }
      const selectionSurface = card.querySelector?.("[data-toggle-video-uid]");
      if (selectionSurface) {
        const disabled = !!rowLocked || blocked;
        if ("disabled" in selectionSurface) selectionSurface.disabled = disabled;
        selectionSurface.setAttribute?.("aria-disabled", disabled ? "true" : "false");
        selectionSurface.setAttribute?.("aria-pressed", selectedAsset ? "true" : "false");
        selectionSurface.setAttribute?.("tabindex", disabled ? "-1" : "0");
        const title = clean(selectionSurface.textContent);
        if (tr && title) {
          selectionSurface.setAttribute?.(
            "aria-label",
            `${title}: ${selectedAsset ? tr.deselectVideoAsset : tr.selectVideoAsset}`,
          );
        }
      }
      const deleteButton = card.querySelector?.("[data-delete-video-uid]");
      if (deleteButton) {
        deleteButton.disabled = !!rowLocked;
        deleteButton.setAttribute?.("aria-disabled", rowLocked ? "true" : "false");
      }
    }
    const status = rowElement.querySelector?.(".compact-shot-status");
    const statusText = `VIDEOS ${hmbPickerWorkspaceAssetUids(workspace).length}/10 · USE ${selectedUids.length}`;
    if (status && status.textContent !== statusText) status.textContent = statusText;
  }
  const grid = container?.querySelector?.(".video-asset-grid");
  if (!grid || typeof grid.querySelectorAll !== "function" || typeof grid.appendChild !== "function") {
    return hmbSelectedVideoAssets(normalized).map((item) => clean(item.video_uid));
  }
  const cards = Array.from(grid.querySelectorAll("[data-video-uid]") || []);
  if (!cards.length) return [];
  // Regional selection/media echoes also reconcile this grid. They must not
  // turn off independent tool-source copy drags just because a Loader card is
  // unselected or cannot participate in the Generator's selected-card order.
  const toolSourceDragEnabled = container?.__hmbVideoPickerExpanded === true
    && hmbPickerToolsEntry(normalized).active_tool !== "preview";
  const gridState = hmbPickerToolsSourceDisplayState(container, normalized);
  locked = locked || pickerShotStatus(gridState, hmbActivePickerWorkspace(gridState));
  const selectedUids = hmbSelectedVideoAssets(gridState).map((item) => clean(item.video_uid));
  const selectedOrder = new Map(selectedUids.map((uid, index) => [uid, index + 1]));
  const cardByUid = new Map(cards.map((card) => [clean(card.getAttribute?.("data-video-uid")), card]));
  const orderedCards = [
    ...selectedUids.map((uid) => cardByUid.get(uid)).filter(Boolean),
    ...(orderedGridCards || cards).filter((card) => !selectedOrder.has(clean(card.getAttribute?.("data-video-uid")))),
  ];
  hmbQueueVideoPickerCardOrder(layoutOwner, grid, orderedCards);
  for (const card of cards) {
    const uid = clean(card.getAttribute?.("data-video-uid"));
    const order = Number(selectedOrder.get(uid) || 0);
    const selectedAsset = order > 0;
    const blocked = !selectedAsset
      && selectedUids.length >= HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS;
    const draggable = toolSourceDragEnabled || (selectedAsset && !locked && selectedUids.length > 1);
    const fingerprint = `${order}:${blocked}:${!!locked}:${draggable}:${gridState.language}:${!!tr}`;
    if (hmbVideoPickerCardFeedbacks.get(card) === fingerprint) continue;
    hmbVideoPickerCardFeedbacks.set(card, fingerprint);
    card.setAttribute?.("data-selected-video-order", String(order));
    if (selectedAsset) {
      card.classList?.add?.("selected");
      card.classList?.remove?.("selection-blocked");
      card.setAttribute?.("data-selected-video-uid", uid);
      card.setAttribute?.("draggable", String(draggable));
    } else {
      card.classList?.remove?.("selected");
      if (blocked) card.classList?.add?.("selection-blocked");
      else card.classList?.remove?.("selection-blocked");
      card.removeAttribute?.("data-selected-video-uid");
      card.setAttribute?.("draggable", String(draggable));
    }
    let badge = card.querySelector?.(".selected-video-order");
    if (selectedAsset && !badge) {
      const ownerDocument = card.ownerDocument || (typeof document !== "undefined" ? document : null);
      const thumb = card.querySelector?.(".video-asset-thumb");
      if (ownerDocument?.createElement && thumb) {
        badge = ownerDocument.createElement("span");
        badge.className = "selected-video-order";
        const playButton = thumb.querySelector?.("[data-play-video-uid]");
        if (playButton && typeof thumb.insertBefore === "function") thumb.insertBefore(badge, playButton);
        else thumb.appendChild?.(badge);
      }
    }
    if (badge && selectedAsset) badge.textContent = String(order).padStart(2, "0");
    if (badge && !selectedAsset) badge.remove?.();
    const selectionSurface = card.querySelector?.("[data-toggle-video-uid]");
    if (selectionSurface) {
      const disabled = blocked || locked;
      if ("disabled" in selectionSurface) selectionSurface.disabled = disabled;
      selectionSurface.setAttribute?.("aria-disabled", disabled ? "true" : "false");
      selectionSurface.setAttribute?.("aria-pressed", selectedAsset ? "true" : "false");
      selectionSurface.setAttribute?.("tabindex", disabled ? "-1" : "0");
      const title = clean(card.querySelector?.("[data-play-video-uid]")?.getAttribute?.("data-video-title"));
      if (tr && title) {
        selectionSurface.setAttribute?.(
          "aria-label",
          `${title}: ${selectedAsset ? tr.deselectVideoAsset : tr.selectVideoAsset}`,
        );
      }
    }
    const deleteButton = card.querySelector?.("[data-delete-video-uid]");
    if (deleteButton) {
      deleteButton.disabled = !!locked;
      deleteButton.setAttribute?.("aria-disabled", locked ? "true" : "false");
    }
  }
  const count = container?.querySelector?.(".video-selected-count");
  const countText = `${Math.min(selectedUids.length, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS)}/${HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS}`;
  if (count && count.textContent !== countText) count.textContent = countText;
  return selectedUids;
}

function hmbApplySelectedVideoAssetOrderToAllViewsNormalized(
  container,
  normalized,
  tr = null,
  locked = false,
) {
  const targets = [
    container,
    container?.__hmbVideoPickerCompactFragment,
    container?.__hmbVideoPickerExpandedFragment,
  ].filter((target, index, rows) => target && rows.indexOf(target) === index);
  let selectedUids = [];
  targets.forEach((target, index) => {
    const result = hmbApplySelectedVideoAssetOrderToDomNormalized(target, normalized, tr, locked, container);
    if (index === 0) selectedUids = result;
  });
  return selectedUids;
}

export function hmbApplySelectedVideoAssetOrderToDom(container, state, tr = null, locked = false) {
  return hmbApplySelectedVideoAssetOrderToAllViewsNormalized(
    container,
    normalize(state),
    tr,
    locked,
  );
}

function hmbApplyPickerShotFeedbackNormalized(container, normalized, tr = null, locked = false) {
  const hasLocalWorkspaceRows = Array.isArray(normalized?.picker_shots) && normalized.picker_shots.length > 0;
  const activeWorkspace = hmbActivePickerWorkspace(normalized);
  hmbApplyPickerShotPalette(
    container?.querySelector?.(".hmbvp"),
    hasLocalWorkspaceRows ? (activeWorkspace?.number || 1) : (Number(normalized?.shot_number || 1)),
  );
  const selector = container?.querySelector?.("#shot-selector");
  if (selector) {
    const shotUuid = clean(normalized.shot_uuid);
    const options = Array.from(selector.options || []);
    if (options.some((option) => clean(option?.value) === shotUuid)) selector.value = shotUuid;
  }
  return hmbApplySelectedVideoAssetOrderToAllViewsNormalized(container, normalized, tr, locked);
}

export function hmbApplyPickerShotFeedback(container, state, tr = null, locked = false) {
  return hmbApplyPickerShotFeedbackNormalized(container, normalize(state), tr, locked);
}

function hmbVideoAssetCardFromDragEvent(container, event) {
  const card = event?.target?.closest?.(
    ".video-asset-card[data-video-uid], .compact-shot-asset[data-video-uid]",
  ) || null;
  if (!card) return null;
  if (typeof container?.contains === "function" && !container.contains(card)) return null;
  return card;
}

function hmbClearVideoAssetDropTargets(container) {
  Array.from(container?.querySelectorAll?.(
    ".video-asset-card.drop-target, .compact-shot-asset.drop-target",
  ) || []).forEach((card) => {
    card.classList?.remove?.("drop-target");
  });
}

export function hmbInstallVideoAssetDragReorder(container, options = {}) {
  if (!container || typeof container.addEventListener !== "function") return () => {};
  const currentState = typeof options.currentState === "function" ? options.currentState : () => ({});
  const commitState = typeof options.commitState === "function" ? options.commitState : () => {};
  const controllerEnabled = () => (
    typeof options.enabled === "function" ? options.enabled() !== false : options.enabled !== false
  );
  const interactionLocked = () => (
    typeof options.locked === "function" ? !!options.locked() : options.locked === true
  );
  const listeners = [];
  const workspaceUuidForCard = (state, card) => hmbUuid(
    card?.getAttribute?.("data-picker-shot-video-owner")
    || card?.closest?.("[data-picker-shot-row]")?.getAttribute?.("data-picker-shot-row")
    || hmbActivePickerWorkspace(state)?.workspace_uuid,
  );
  const selectedUidsForWorkspace = (state, workspaceUuid) => {
    const workspace = (Array.isArray(state?.picker_shots) ? state.picker_shots : []).find(
      (row) => hmbUuid(row?.workspace_uuid) === hmbUuid(workspaceUuid),
    );
    return Array.from(new Set(
      (Array.isArray(workspace?.selected_video_uids) ? workspace.selected_video_uids : [])
        .map(clean).filter(Boolean),
    )).slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
  };
  const listen = (eventName, handler) => {
    container.addEventListener(eventName, handler, true);
    listeners.push([eventName, handler]);
  };
  const releaseClickSuppression = () => {
    setTimeout(() => { delete container.__hmbSuppressVideoSelectionClick; }, 0);
  };
  const clearCandidate = () => {
    const session = container.__hmbVideoDragSession;
    if (session && typeof session === "object") {
      session.targetCard?.classList?.remove?.("drop-target");
      session.targetCard = null;
      session.targetUid = "";
      session.targetIndex = -1;
    }
  };
  const clearSession = () => {
    hmbClearVideoAssetDropTargets(container);
    Array.from(container.querySelectorAll?.(
      ".video-asset-card.dragging, .compact-shot-asset.dragging",
    ) || []).forEach((card) => {
      card.classList?.remove?.("dragging");
    });
    delete container.__hmbVideoDragSession;
    delete container.__hmbDraggedVideoUid;
    releaseClickSuppression();
  };
  const setCandidate = (card, event) => {
    const session = container.__hmbVideoDragSession;
    const targetUid = clean(card?.getAttribute?.("data-video-uid"));
    const liveState = currentState();
    const targetWorkspaceUuid = workspaceUuidForCard(liveState, card);
    if (
      !session
      || !session.workspaceUuid
      || targetWorkspaceUuid !== session.workspaceUuid
      || !targetUid
      || targetUid === clean(session.sourceUid)
      || !card?.hasAttribute?.("data-selected-video-uid")
    ) {
      clearCandidate();
      return false;
    }
    const selected = selectedUidsForWorkspace(liveState, session.workspaceUuid);
    const targetIndex = selected.indexOf(targetUid);
    if (targetIndex < 0) {
      clearCandidate();
      return false;
    }
    event?.preventDefault?.();
    event?.stopPropagation?.();
    try { if (event?.dataTransfer) event.dataTransfer.dropEffect = "move"; } catch (_error) {}
    if (session.targetCard !== card) {
      session.targetCard?.classList?.remove?.("drop-target");
      card.classList?.add?.("drop-target");
      session.targetCard = card;
    }
    session.targetUid = targetUid;
    session.targetIndex = targetIndex;
    return true;
  };
  const finalize = (reason) => {
    const session = container.__hmbVideoDragSession;
    if (!session || session.committed) return false;
    const liveState = currentState();
    const workspaceExists = (Array.isArray(liveState?.picker_shots) ? liveState.picker_shots : []).some(
      (row) => hmbUuid(row?.workspace_uuid) === session.workspaceUuid,
    );
    if (
      !session.workspaceUuid
      || !workspaceExists
      || hmbUuid(liveState.active_picker_shot_uuid) !== session.activeWorkspaceUuidAtStart
    ) {
      clearSession();
      return false;
    }
    const selected = selectedUidsForWorkspace(liveState, session.workspaceUuid);
    const sourceUid = clean(session.sourceUid);
    const targetUid = clean(session.targetUid);
    const sourceIndex = selected.indexOf(sourceUid);
    const targetIndex = selected.indexOf(targetUid);
    if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex) {
      clearSession();
      return false;
    }
    session.committed = true;
    const switchedWorkspace = hmbUuid(liveState.active_picker_shot_uuid) !== session.workspaceUuid;
    const nextState = hmbMoveSelectedVideoAssetInWorkspace(
      liveState,
      session.workspaceUuid,
      sourceUid,
      targetIndex,
    );
    const details = {
      reason: clean(reason),
      sourceUid,
      targetUid,
      sourceIndex,
      targetIndex,
      workspaceUuid: session.workspaceUuid,
      switchedWorkspace,
    };
    // Release the native-drag latches before a host echo can synchronously morph
    // the card grid. The optimistic DOM move keeps the new order visible even
    // when Griptape consumes an otherwise identical local state echo.
    clearSession();
    hmbApplySelectedVideoAssetOrderToDom(container, nextState);
    commitState(nextState, details);
    return true;
  };

  // A normal Griptape props update cleans up and reinstalls this controller
  // while retaining the same container. Preserve an in-flight native drag
  // across that remount and restore its visual source/target markers.
  const retainedSession = container.__hmbVideoDragSession;
  if (controllerEnabled() && interactionLocked() && retainedSession) {
    clearSession();
  } else if (controllerEnabled() && retainedSession) {
    const sourceCard = Array.from(container.querySelectorAll?.("[data-video-uid]") || [])
      .find((card) => (
        clean(card.getAttribute?.("data-video-uid")) === clean(retainedSession.sourceUid)
        && workspaceUuidForCard(currentState(), card) === retainedSession.workspaceUuid
      ));
    const targetCard = Array.from(container.querySelectorAll?.("[data-video-uid]") || [])
      .find((card) => (
        clean(card.getAttribute?.("data-video-uid")) === clean(retainedSession.targetUid)
        && workspaceUuidForCard(currentState(), card) === retainedSession.workspaceUuid
      ));
    sourceCard?.classList?.add?.("dragging");
    targetCard?.classList?.add?.("drop-target");
    retainedSession.targetCard = targetCard || null;
  }

  listen("dragstart", (event) => {
    // Expanded and compact controllers coexist on the retained hybrid tree.
    // An inactive controller must be transparent; preventDefault() here would
    // cancel the native drag before the active controller receives it.
    if (!controllerEnabled()) return;
    const card = hmbVideoAssetCardFromDragEvent(container, event);
    const liveState = currentState();
    const workspaceUuid = workspaceUuidForCard(liveState, card);
    const selectedUids = selectedUidsForWorkspace(liveState, workspaceUuid);
    // Tool-source copying owns native drag for every individual Loader card,
    // including 2+ selected cards. Reorder must not overwrite copyMove with
    // move (or prevent a child play-surface drag) before the tool's copy drop.
    // Read the active mode too so ownership does not depend on listener order.
    if (container.__hmbVideoPickerExpanded === true && card
      && hmbPickerToolsEntry(liveState).active_tool !== "preview") return;
    if (
      interactionLocked()
      || !card
      || selectedUids.length < 2
      || card.getAttribute?.("draggable") !== "true"
      || !card.hasAttribute?.("data-selected-video-uid")
      || event?.target?.closest?.("[data-play-video-uid], [data-delete-video-uid]")
    ) {
      event?.preventDefault?.();
      return;
    }
    const sourceUid = clean(card.getAttribute?.("data-video-uid"));
    if (!sourceUid || !selectedUids.includes(sourceUid)) {
      event?.preventDefault?.();
      return;
    }
    if (!workspaceUuid) {
      event?.preventDefault?.();
      return;
    }
    container.__hmbVideoDragSession = {
      sourceUid,
      workspaceUuid,
      activeWorkspaceUuidAtStart: hmbUuid(liveState.active_picker_shot_uuid),
      targetUid: "",
      targetIndex: -1,
      committed: false,
    };
    container.__hmbDraggedVideoUid = sourceUid;
    container.__hmbSuppressVideoSelectionClick = true;
    card.classList?.add?.("dragging");
    event?.stopPropagation?.();
    try {
      if (event?.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData?.("text/plain", sourceUid);
      }
    } catch (_error) {}
  });
  listen("dragover", (event) => {
    if (!controllerEnabled()) return;
    if (!container.__hmbVideoDragSession) return;
    const card = hmbVideoAssetCardFromDragEvent(container, event);
    if (!setCandidate(card, event)) clearCandidate();
  });
  listen("dragleave", (event) => {
    if (!controllerEnabled()) return;
    if (event?.target !== container) return;
    const related = event?.relatedTarget || null;
    if (!related || typeof container.contains !== "function" || !container.contains(related)) clearCandidate();
  });
  listen("drop", (event) => {
    if (!controllerEnabled()) return;
    const session = container.__hmbVideoDragSession;
    if (!session) return;
    const card = hmbVideoAssetCardFromDragEvent(container, event);
    if (card) setCandidate(card, event);
    if (!clean(session.targetUid)) {
      clearSession();
      return;
    }
    event?.preventDefault?.();
    event?.stopPropagation?.();
    finalize("drop");
  });
  listen("dragend", () => {
    if (!controllerEnabled()) return;
    // Embedded graph hosts can swallow the target's bubble-phase drop after a
    // card morph. The last valid capture-phase target is still authoritative.
    if (!finalize("dragend")) clearSession();
  });

  return () => {
    listeners.forEach(([eventName, handler]) => container.removeEventListener?.(eventName, handler, true));
    hmbClearVideoAssetDropTargets(container);
    Array.from(container.querySelectorAll?.(
      ".video-asset-card.dragging, .compact-shot-asset.dragging",
    ) || []).forEach((card) => {
      card.classList?.remove?.("dragging");
    });
    // Do not clear __hmbVideoDragSession here: this same cleanup runs before
    // every host-driven widget morph. The newly installed delegated controller
    // resumes the retained session and dragend remains able to finalize it.
  };
}

export function hmbPreviewVideoAsset(state, uid) {
  const targetUid = clean(uid);
  const source = Array.isArray(state?.videos) ? state.videos : [];
  const activeWorkspace = hmbActivePickerWorkspace(state);
  const hasOwnedAssetContract = !!activeWorkspace
    && Object.prototype.hasOwnProperty.call(activeWorkspace, "video_asset_uids");
  const activeAssets = new Set(hmbPickerWorkspaceAssetUids(activeWorkspace));
  const exists = (!hasOwnedAssetContract || activeAssets.has(targetUid))
    && source.some((item, index) => hmbVideoAssetUid(item, index) === targetUid);
  if (!targetUid || !exists) return { ...state };
  const ordered = hmbSelectedVideoAssets(state).map((item) => clean(item.video_uid));
  return hmbApplyVideoAssetSelection(state, ordered, targetUid);
}

export function hmbDeleteVideoAsset(state, uid) {
  const targetUid = clean(uid);
  if (!targetUid) return { ...state };
  const source = Array.isArray(state?.videos) ? state.videos : [];
  const target = source.find((item, index) => hmbVideoAssetUid(item, index) === targetUid);
  const owner = (Array.isArray(state?.picker_shots) ? state.picker_shots : [])
    .find((row) => hmbPickerWorkspaceAssetUids(row).includes(targetUid));
  const remaining = source.filter((item, index) => hmbVideoAssetUid(item, index) !== targetUid);
  if (remaining.length === source.length) return { ...state };
  const pickerShots = (Array.isArray(state?.picker_shots) ? state.picker_shots : []).map((row) => {
    const videoAssetUids = hmbPickerWorkspaceAssetUids(row).filter((candidate) => candidate !== targetUid);
    const selectedVideoUids = (Array.isArray(row?.selected_video_uids) ? row.selected_video_uids : [])
      .map(clean)
      .filter((candidate) => candidate && candidate !== targetUid && videoAssetUids.includes(candidate));
    const previewVideoUid = clean(row?.preview_video_uid) === targetUid
      ? (selectedVideoUids[0] || videoAssetUids[0] || "")
      : clean(row?.preview_video_uid);
    const changed = videoAssetUids.length !== hmbPickerWorkspaceAssetUids(row).length
      || selectedVideoUids.length !== (Array.isArray(row?.selected_video_uids) ? row.selected_video_uids.length : 0)
      || previewVideoUid !== clean(row?.preview_video_uid);
    return {
      ...row,
      video_asset_uids: videoAssetUids,
      selected_video_uids: selectedVideoUids,
      preview_video_uid: previewVideoUid,
      revision: Math.max(0, Math.floor(Number(row?.revision || 0))) + (changed ? 1 : 0),
    };
  });
  const nextState = hmbPruneDeletedPickerToolSource(
    { ...state, videos: remaining, picker_shots: pickerShots },
    { video_uid: targetUid, workspace_uuid: clean(owner?.workspace_uuid || target?.picker_shot_uuid), path: hmbPickerToolLocalPath(target) },
  );
  const ordered = hmbSelectedVideoAssets(nextState).map((item) => clean(item.video_uid));
  const activeWorkspace = hmbActivePickerWorkspace(nextState);
  const requestedPreview = clean(activeWorkspace?.preview_video_uid)
    || ordered[0]
    || hmbPickerWorkspaceAssetUids(activeWorkspace)[0]
    || "";
  return hmbApplyVideoAssetSelection(nextState, ordered, requestedPreview);
}

function hmbPruneDeletedPickerToolSource(state, deleted) {
  const pathKey = (path) => clean(path).replace(/\\/g, "/").toLowerCase();
  const liveSamePath = (state?.videos || []).some((item) => clean(item.video_uid) !== deleted.video_uid && pathKey(hmbPickerToolLocalPath(item)) === pathKey(deleted.path));
  let byShot = state?.video_tools_by_shot;
  for (const [workspace, source] of Object.entries(byShot || {})) {
    const tools = hmbNormalizePickerVideoTools(source), before = JSON.stringify(tools);
    const legacyPath = (path) => workspace === deleted.workspace_uuid && !liveSamePath && !!deleted.path && pathKey(path) === pathKey(deleted.path);
    const matches = (crop) => clean(crop?.source_uid) ? clean(crop.source_uid) === deleted.video_uid : legacyPath(crop?.input);
    const pairs = tools.concatenate.inputs.map((path, index) => ({ path, uid: tools.concatenate.input_uids[index] || "" }))
      .filter((item) => item.uid ? item.uid !== deleted.video_uid : !legacyPath(item.path));
    tools.concatenate.inputs = pairs.map((item) => item.path);
    tools.concatenate.input_uids = pairs.map((item) => item.uid);
    for (const [uid, crop] of Object.entries(tools.crop_by_source)) {
      if (uid === deleted.video_uid || matches(crop)) delete tools.crop_by_source[uid];
    }
    if (matches(tools.crop)) tools.crop = hmbNormalizePickerToolCrop({ ...tools.crop, input: "", source_uid: "", custom_width: 0, custom_height: 0, custom_left: 0, custom_top: 0, zoom: 1 });
    if (JSON.stringify(tools) === before) continue;
    tools.revision += 1;
    byShot = { ...byShot, [workspace]: tools };
  }
  return byShot === state.video_tools_by_shot ? state : { ...state, video_tools_by_shot: byShot };
}

// Runtime-only tombstones protect immediate Delete feedback from crossed
// imports and Python echoes. They never delete files or match another UID.
export function hmbBeginOptimisticPickerVideoDeletion(container, state, uid, actionId = "") {
  const targetUid = clean(uid);
  const asset = (state?.videos || []).find((item, index) => hmbVideoAssetUid(item, index) === targetUid);
  if (!asset) return { state, action_id: "" };
  if (!(container.__hmbPickerVideoDeletions instanceof Map)) container.__hmbPickerVideoDeletions = new Map();
  const owner = (state.picker_shots || []).find((row) => hmbPickerWorkspaceAssetUids(row).includes(targetUid));
  const deletedState = hmbDeleteVideoAsset(state, targetUid);
  const toolDrafts = {};
  for (const [workspace, tools] of Object.entries(state.video_tools_by_shot || {})) {
    const after = deletedState.video_tools_by_shot?.[workspace];
    if (Number(after?.revision || 0) !== Number(tools?.revision || 0)) toolDrafts[workspace] = { before: tools, deleted_revision: Number(after.revision || 0) };
  }
  const record = {
    video_uid: targetUid, workspace_uuid: clean(owner?.workspace_uuid || asset.picker_shot_uuid),
    runtime_instance_id: clean(state.runtime_instance_id), path: hmbPickerToolLocalPath(asset),
    action_id: clean(actionId) || `delete_video_asset-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
    asset: { ...asset }, owner: owner ? { ...owner } : null,
    tool_drafts: toolDrafts,
  };
  container.__hmbPickerVideoDeletions.set(record.action_id, record);
  return { state: deletedState, action_id: record.action_id, picker_shot_uuid: record.workspace_uuid };
}

function hmbRestoreRejectedPickerToolDrafts(state, record, local = state) {
  let byShot = state.video_tools_by_shot || {};
  for (const [workspace, draft] of Object.entries(record.tool_drafts || {})) {
    const current = local.video_tools_by_shot?.[workspace];
    if (Number(current?.revision || 0) !== draft.deleted_revision) continue;
    byShot = { ...byShot, [workspace]: { ...draft.before, revision: Math.max(draft.deleted_revision, Number(byShot[workspace]?.revision || 0)) + 1 } };
  }
  return { ...state, video_tools_by_shot: byShot };
}

export function hmbApplyOptimisticPickerVideoDeletions(container, incoming) {
  const cancelledImports = container?.__hmbCancelledVideoImports;
  if (cancelledImports?.size) {
    let candidate = incoming && typeof incoming === "object" ? incoming : normalize(incoming);
    for (const item of candidate.videos || []) {
      if (item.import_request_id && cancelledImports.has(`${candidate.runtime_instance_id}:${item.import_request_id}`)) {
        candidate = hmbDeleteVideoAsset(candidate, item.video_uid);
      }
    }
    incoming = candidate;
  }
  const deletions = container?.__hmbPickerVideoDeletions;
  if (!(deletions instanceof Map) || !deletions.size) return incoming;
  let state = incoming && typeof incoming === "object" ? incoming : normalize(incoming);
  for (const [actionId, record] of deletions) {
    if (clean(state?.runtime_instance_id) !== record.runtime_instance_id) {
      deletions.delete(actionId);
      continue;
    }
    const result = state?.video_delete_results?.[actionId];
    if (clean(state?.state_writer) === "python" && result?.status === "rejected") {
      state = hmbRestoreRejectedPickerToolDrafts(state, record, container.__hmbPendingPickerState || state);
      deletions.delete(actionId);
      const localOwner = (container.__hmbPendingPickerState?.picker_shots || []).find((row) => clean(row.workspace_uuid) === record.workspace_uuid);
      if (localOwner) state = { ...state, picker_shots: (state.picker_shots || []).map((row) => clean(row.workspace_uuid) !== record.workspace_uuid ? row : {
        ...row, selected_video_uids: [...(localOwner.selected_video_uids || [])], preview_video_uid: clean(localOwner.preview_video_uid),
        preview_frame: localOwner.preview_frame, selected_video_slot: localOwner.selected_video_slot,
        revision: Math.max(Number(row.revision || 0), Number(localOwner.revision || 0)) + 1,
      }) };
      continue;
    }
    if (clean(state?.state_writer) === "python" && ["removed", "absent"].includes(result?.status)) {
      record.confirmed = true;
      delete record.asset; delete record.owner; delete record.tool_drafts;
    }
    const owner = (state?.picker_shots || []).find((row) => hmbPickerWorkspaceAssetUids(row).includes(record.video_uid));
    const asset = (state?.videos || []).find((item, index) => hmbVideoAssetUid(item, index) === record.video_uid);
    if (asset && (!record.workspace_uuid || clean(owner?.workspace_uuid || asset.picker_shot_uuid) === record.workspace_uuid)) {
      state = hmbDeleteVideoAsset(state, record.video_uid);
    }
    state = hmbPruneDeletedPickerToolSource(state, record);
  }
  for (const [actionId, record] of deletions) {
    if (deletions.size <= 512) break;
    if (record.confirmed) deletions.delete(actionId);
  }
  return state;
}

export function hmbRejectOptimisticPickerVideoDeletion(container, state, actionId) {
  const record = container?.__hmbPickerVideoDeletions?.get?.(actionId);
  if (!record || record.confirmed) return state;
  container.__hmbPickerVideoDeletions.delete(actionId);
  if (!record.asset || clean(state.runtime_instance_id) !== record.runtime_instance_id) return state;
  const rows = (state.picker_shots || []).map((row) => {
    if (clean(row.workspace_uuid) !== record.workspace_uuid) return row;
    return { ...row, video_asset_uids: [...new Set([...hmbPickerWorkspaceAssetUids(row), record.video_uid])], revision: Number(row.revision || 0) + 1 };
  });
  let restored = { ...state, picker_shots: rows, videos: (state.videos || []).some((item) => clean(item.video_uid) === record.video_uid)
    ? state.videos : [...(state.videos || []), { ...record.asset, selected: false, selection_order: 0, video_slot: 0 }] };
  restored = hmbRestoreRejectedPickerToolDrafts(restored, record);
  return hmbApplyOptimisticPickerVideoDeletions(container, restored);
}

function defaultState() {
  return {
    schema: "maya-video-picker-state",
    state_revision: 0,
    state_writer: "",
    state_published_at_ms: 0,
    frontend_seen_revision: 0,
    scene_stage: "EMPTY",
    scene_draft_path: "",
    marker_catalog: hmbNormalizePickerMarkerCatalog(null),
    marker_catalog_version: MARKER_CATALOG_VERSION,
    scene_request_path: "",
    mode: "maya",
    status: "READY",
    message: "Browse to a Maya or Blender scene, then press READ.",
    scene_engine: "maya",
    video_path: "",
    video_url: "",
    original_video_path: "",
    original_video_url: "",
    original_enabled: false,
    mask_enabled: true,
    original_preview_enabled: false,
    depth_enabled: false,
    depth_settings: { range: "close", expanded_roots: [] },
    motion_guide_enabled: false,
    depth_video_slot: 0,
    motion_guide_video_slot: 0,
    snapshot_active: false,
    snapshot_frame: 0,
    snapshot_video_slot: 0,
    snapshot_data_uri: "",
    snapshot_path: "",
    snapshot_url: "",
    snapshot_sha256: "",
    snapshots: [],
    active_snapshot_uid: "",
    viewport_mode: "video",
    scene_path: "",
    native_read_ready: false,
    native_read_mode: "",
    native_source_version: "",
    native_metadata: {},
    camera: "",
    selected_camera: "",
    source_fps: 0,
    output_fps: 24,
    output_width: 1280,
    output_height: 720,
    source_frame_count: 0,
    output_frame_count: 0,
    decoded_frame_count: 0,
    source_duration_seconds: 0,
    output_duration_seconds: 0,
    frame_metadata: {},
    start_frame: 0,
    end_frame: 0,
    current_frame: 0,
    preview_frame: 0,
    has_maya_frame_range: false,
    markers: [],
    warnings: [],
    activity_log: [],
    activity_log_text: "",
    activity_log_text_user_edited: false,
    activity_log_cleared: false,
    maya_executable: "",
    maya_version: "",
    maya_available: false,
    blender_executable: "",
    blender_version: "",
    blender_available: false,
    active_process_pid: 0,
    active_process_kind: "",
    last_log_path: "",
    log_folder: "",
    operation_kind: "",
    operation_video_slot: 0,
    operation_started_at_ms: 0,
    operation_finished_at_ms: 0,
    last_operation_seconds: 0,
    run_id: "",
    selected_video_slot: 1,
    active_slot_count: 1,
    preview_video_uid: "",
    selected_video_uid: "",
    selected_video_path: "",
    video_library_version: 1,
    max_selected_videos: HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS,
    pending_action: "",
    pending_action_id: "",
    backend_ack_action_id: "",
    runtime_instance_id: "",
    node_width: 0,
    node_height: 0,
    expanded_node_size: {
      width: HMB_DEFAULT_NODE_WIDTH,
      height: HMB_DEFAULT_NODE_HEIGHT,
    },
    outliner_panel_height: 0,
    viewport_panel_height: 0,
    right_section_heights: { ...HMB_RIGHT_SECTION_DEFAULT_HEIGHTS },
    ui_layout_version: 6,
    ui_theme: "P",
    selected_outliner_path: "",
    selected_outliner_name: "",
    selected_outliner_uuid: "",
    selected_outliner_paths: [],
    outliner_selection_anchor: "",
    outliner_selection_scope: "",
    selected_color: "",
    outliner_nodes: [],
    outliner_expanded: [],
    outliner_search: "",
    cameras: [],
    videos: [],
    slot_assignments: [{ video_slot: 1, bindings: [] }],
    slot_visibility: [{ video_slot: 1, hidden_paths: [] }],
    smooth_preview_overrides: {},
    shot_publisher_instance_uuid: "",
    channel_uuid: "",
    shot_uuid: "",
    shot_number: 0,
    shot_name: "",
    shot_selections: [],
    picker_shots: [],
    active_picker_shot_uuid: "",
    language: "ko",
  };
}

function normalizeMarker(item, fallbackSlot = 1, order = 1) {
  if (!item || typeof item !== "object") return null;
  const color = clean(item.color);
  const assetId = clean(item.asset_id);
  if (!color || !assetId) return null;
  return {
    color,
    asset_id: assetId,
    subject_root: clean(item.subject_root || item.full_dag_path),
    group_name: clean(item.group_name) || assetId,
    full_dag_path: clean(item.full_dag_path || item.subject_root),
    maya_uuid: clean(item.maya_uuid),
    reference_node: clean(item.reference_node),
    reference_file: clean(item.reference_file),
    proxy_manager: clean(item.proxy_manager),
    proxy_tag: clean(item.proxy_tag),
    video_slot: clamp(item.video_slot || fallbackSlot, 1, HMB_PICKER_MAX_SELECTED_VIDEOS),
    picker_order: Math.max(1, Number(item.picker_order || order)),
  };
}

function normalizeBinding(item, fallbackSlot = 1, order = 1) {
  if (!item || typeof item !== "object") return null;
  const fullPath = clean(item.full_dag_path || item.subject_root);
  const groupName = clean(item.group_name || item.display_name || fullPath.split("|").pop());
  return {
    group_name: groupName,
    full_dag_path: fullPath,
    maya_uuid: clean(item.maya_uuid),
    reference_node: clean(item.reference_node),
    reference_file: clean(item.reference_file),
    proxy_manager: clean(item.proxy_manager),
    proxy_tag: clean(item.proxy_tag),
    color: clean(item.color),
    enabled: item.enabled !== false,
    video_slot: clamp(item.video_slot || fallbackSlot, 1, HMB_PICKER_MAX_SELECTED_VIDEOS),
    picker_order: Math.max(1, Number(item.picker_order || order)),
  };
}

function hmbPickerBindingIdentity(item) {
  // Referencing the same Maya file may repeat UUIDs across distinct DAG paths.
  // Keep each exact, case-sensitive scene instance independently editable.
  const fullPath = clean(item?.full_dag_path || item?.subject_root)
    .replace(/\\/g, "/");
  if (fullPath) return `path:${fullPath}`;
  const mayaUuid = clean(item?.maya_uuid).toLowerCase();
  return mayaUuid ? `uuid:${mayaUuid}` : "";
}

function hmbDedupePickerBindings(items, fallbackSlot = 1) {
  const seen = new Set();
  const result = [];
  (Array.isArray(items) ? items : []).forEach((item, index) => {
    const binding = normalizeBinding(item, fallbackSlot, index + 1);
    if (!binding) return;
    const identity = hmbPickerBindingIdentity(binding);
    if (identity && seen.has(identity)) return;
    if (identity) seen.add(identity);
    result.push({
      ...binding,
      video_slot: fallbackSlot,
      picker_order: result.length + 1,
    });
  });
  return result;
}

function normalizeVideo(item, catalogIndex = 0) {
  if (!item || typeof item !== "object") return null;
  const rawSlot = Math.floor(Number(item.video_slot || item.selection_order || 0));
  const slot = rawSlot > 0
    ? clamp(rawSlot, 1, HMB_PICKER_MAX_SELECTED_VIDEOS)
    : 0;
  const normalized = {
    ...item,
    video_slot: slot,
    video_path: clean(item.video_path),
    video_url: clean(item.video_url),
    thumbnail_url: clean(item.thumbnail_url || item.poster_url),
    camera: clean(item.camera),
    markers: Array.isArray(item.markers) ? item.markers.map((marker, index) => normalizeMarker(marker, slot || 1, index + 1)).filter(Boolean) : [],
  };
  normalized.video_uid = hmbVideoAssetUid(item, catalogIndex);
  const explicitSelection = Object.prototype.hasOwnProperty.call(item, "selected")
    || Object.prototype.hasOwnProperty.call(item, "selection_order");
  if (explicitSelection) {
    const selectionOrder = Math.max(0, Math.floor(Number(item.selection_order || 0)));
    normalized.selected = Object.prototype.hasOwnProperty.call(item, "selected")
      ? item.selected === true
      : selectionOrder > 0;
    normalized.selection_order = selectionOrder;
  } else {
    delete normalized.selected;
    delete normalized.selection_order;
  }
  normalized.created_at_ms = Math.max(0, Math.floor(Number(item.created_at_ms || item.created_at || 0)));
  normalized.source_fps = hmbPositiveVideoValue(item.source_fps);
  normalized.output_fps = hmbPositiveVideoValue(item.output_fps);
  normalized.source_frame_count = Math.max(0, Math.round(Number(item.source_frame_count || 0)));
  normalized.output_frame_count = Math.max(0, Math.round(Number(item.output_frame_count || 0)));
  normalized.decoded_frame_count = Math.max(0, Math.round(Number(item.decoded_frame_count || item.output_frame_count || item.source_frame_count || 0)));
  normalized.source_duration_seconds = Math.max(0, Number(item.source_duration_seconds || 0));
  normalized.output_duration_seconds = Math.max(0, Number(item.output_duration_seconds || 0));
  normalized.start_frame = Number(item.start_frame || 0);
  normalized.end_frame = Number(item.end_frame || 0);
  normalized.has_maya_frame_range = Boolean(item.has_maya_frame_range);
  const metadataSource = item.frame_metadata
    && typeof item.frame_metadata === "object"
    && Object.keys(item.frame_metadata).length
    ? item.frame_metadata
    : item;
  normalized.frame_metadata = {
    ...normalizeVideoFrameMetadata(metadataSource, slot || 1),
    video_slot: `@video${slot || 1}`,
  };
  return normalized;
}

function normalizeVideoFrameMetadata(value, fallbackSlot = 1) {
  const raw = value && typeof value === "object" ? value : {};
  const resolution = raw.resolution && typeof raw.resolution === "object"
    ? raw.resolution
    : {};
  const slotMatch = clean(raw.video_slot).match(/(\d+)/);
  const slot = clamp(slotMatch ? Number(slotMatch[1]) : fallbackSlot, 1, HMB_PICKER_MAX_SELECTED_VIDEOS);
  const fps = hmbPositiveVideoValue(raw.fps, raw.source_fps, raw.output_fps);
  const frameCount = Math.max(0, Math.round(Number(
    raw.frame_count
    || raw.decoded_frame_count
    || raw.output_frame_count
    || raw.source_frame_count
    || 0
  )));
  const explicitMayaRange = raw.has_maya_frame_range
    || raw.maya_start_frame != null
    || raw.maya_end_frame != null
    || (
      raw.start_frame != null
      && raw.end_frame != null
      && (Number(raw.start_frame) !== 0 || Number(raw.end_frame) !== 0)
    );
  const startFrame = Number.isFinite(Number(raw.start_frame))
    ? Math.round(Number(raw.start_frame))
    : 1;
  const rawEnd = Number(raw.end_frame);
  const endFrame = Number.isFinite(rawEnd) && (explicitMayaRange || rawEnd >= startFrame)
    ? Math.round(rawEnd)
    : frameCount > 0
      ? startFrame + frameCount - 1
      : startFrame - 1;
  const rangeCount = endFrame >= startFrame ? endFrame - startFrame + 1 : 0;
  const conflict = Boolean(raw.conflict)
    || (frameCount > 0 && rangeCount > 0 && frameCount !== rangeCount);
  const structurallyValid = fps > 0 && frameCount > 0 && endFrame >= startFrame;
  const width = Math.max(0, Math.round(Number(
    raw.width || raw.output_width || raw.source_width || resolution.width || 0
  )));
  const height = Math.max(0, Math.round(Number(
    raw.height || raw.output_height || raw.source_height || resolution.height || 0
  )));
  return {
    video_slot: `@video${slot}`,
    fps,
    start_frame: startFrame,
    end_frame: endFrame,
    frame_count: frameCount,
    duration_seconds: Math.max(0, Number(raw.duration_seconds || raw.source_duration_seconds || raw.output_duration_seconds || (fps > 0 ? frameCount / fps : 0))),
    timebase: clean(raw.timebase),
    width,
    height,
    resolution: { width, height },
    available_color_picks: Array.from(new Set(
      (Array.isArray(raw.available_color_picks) ? raw.available_color_picks : [])
        .map(clean)
        .filter(Boolean),
    )),
    conflict,
    valid: raw.valid !== false && structurallyValid && !conflict,
    warnings: (Array.isArray(raw.warnings) ? raw.warnings : []).map(clean).filter(Boolean),
  };
}

export function formatFrameTimecode(frame, startFrame, fpsValue) {
  const fps = Math.max(0.000001, Number(fpsValue || 0));
  const nominalFps = Math.max(1, Math.round(fps));
  const elapsedFrames = Math.max(0, Math.round(Number(frame) - Number(startFrame)));
  const frames = elapsedFrames % nominalFps;
  const totalSeconds = Math.floor(elapsedFrames / nominalFps);
  const seconds = totalSeconds % 60;
  const totalMinutes = Math.floor(totalSeconds / 60);
  const minutes = totalMinutes % 60;
  const hours = Math.floor(totalMinutes / 60);
  return [hours, minutes, seconds, frames].map((value) => String(value).padStart(2, "0")).join(":");
}

function normalizeAssignments(value) {
  const authoring = (Array.isArray(value) ? value : []).find((entry) => Number(entry?.video_slot || 1) === 1);
  return [{ video_slot: 1, bindings: hmbDedupePickerBindings(authoring?.bindings, 1) }];
}

export function hmbPickerAllOutlinerNodes(state) {
  const nodes = [];
  for (const root of Array.isArray(state?.outliner_nodes) ? state.outliner_nodes : []) {
    if (!root || typeof root !== "object") continue;
    nodes.push(root);
    const meshes = root.depth_meshes;
    if (!Array.isArray(meshes) || !meshes.length) continue;
    const parent = clean(root.full_path);
    for (const mesh of meshes) nodes.push({ ...mesh, parent_path: parent, node_kind: "mesh" });
  }
  return nodes;
}

export function hmbPickerSelectedOutlinerNode(stateValue, cachedNodes = null) {
  const state = stateValue && typeof stateValue === "object" ? stateValue : {};
  const nodes = (cachedNodes || hmbPickerAllOutlinerNodes(state))
    .filter(item => item && typeof item === "object" && clean(item.full_path));
  if (!nodes.length) return null;
  const requestedUuid = clean(state.selected_outliner_uuid).toLowerCase();
  const requestedPath = clean(state.selected_outliner_path);
  if (clean(state.outliner_selection_scope) === hmbPickerOutlinerSelectionScope(state)
      && Array.isArray(state.selected_outliner_paths)) {
    const paths = new Set(state.selected_outliner_paths.map(clean));
    const selected = nodes.filter(item => paths.has(clean(item.full_path)));
    return selected.find(item => clean(item.full_path) === requestedPath) || selected[0] || null;
  }
  const exact = requestedPath ? nodes.find(item => clean(item.full_path) === requestedPath) : null;
  if (exact) return exact;
  const uuidMatches = requestedUuid
    ? nodes.filter(item => clean(item.maya_uuid).toLowerCase() === requestedUuid) : [];
  if (uuidMatches.length > 1) return null;
  return (
    uuidMatches[0]
    || nodes.find((item) => !clean(item.parent_path))
    || nodes[0]
  );
}

function hmbPickerOutlinerSelectionScope(state) {
  const scene = clean(state?.scene_request_path || state?.scene_path || state?.scene_draft_path).replace(/\\/g, "/");
  return `${scene}|${clean(state?.active_picker_shot_uuid || state?.shot_uuid)}`;
}

export function hmbPickerSelectedOutlinerNodes(state, cachedNodes = null) {
  if (clean(state?.outliner_selection_scope) === hmbPickerOutlinerSelectionScope(state)
      && Array.isArray(state?.selected_outliner_paths)) {
    const paths = new Set(state.selected_outliner_paths.map(clean));
    return (cachedNodes || hmbPickerAllOutlinerNodes(state)).filter(item => paths.has(clean(item.full_path)));
  }
  const selected = hmbPickerSelectedOutlinerNode(state, cachedNodes);
  return selected ? [selected] : [];
}

export function hmbPickerSelectOutlinerPath(stateValue, pathValue, modifiers = {}) {
  // Both selection checks use the same scene for this click. Do not retain
  // a second copy of the mesh tree or reuse it after a scene/shot change.
  const nodes = hmbPickerAllOutlinerNodes(stateValue);
  const state = hmbEnsurePickerOutlinerSelection(stateValue, nodes);
  const path = clean(pathValue);
  const node = nodes.find(item => clean(item.full_path) === path);
  if (!node) return state;
  const previous = state.selected_outliner_paths;
  const additive = !!(modifiers.ctrlKey || modifiers.metaKey);
  const anchor = clean(state.outliner_selection_anchor || state.selected_outliner_path || path);
  let paths;
  if (modifiers.shiftKey) {
    const visible = filteredVisibleNodes(state).map(item => clean(item.full_path));
    const start = visible.indexOf(anchor);
    const end = visible.indexOf(path);
    const range = start >= 0 && end >= 0 ? visible.slice(Math.min(start, end), Math.max(start, end) + 1) : [path];
    paths = additive ? Array.from(new Set([...previous, ...range])) : range;
  } else if (additive) {
    paths = previous.includes(path) ? previous.filter(item => item !== path) : [...previous, path];
  } else {
    paths = [path];
  }
  const primary = paths.includes(path) ? node : nodes.find(item => clean(item.full_path) === paths.at(-1));
  return hmbEnsurePickerOutlinerSelection({
    ...state,
    selected_outliner_paths: paths,
    outliner_selection_anchor: modifiers.shiftKey ? anchor : path,
    outliner_selection_scope: hmbPickerOutlinerSelectionScope(state),
    selected_outliner_path: clean(primary?.full_path),
    selected_outliner_name: clean(primary?.name),
    selected_outliner_uuid: clean(primary?.maya_uuid),
    selected_color: "",
  }, nodes);
}

export function hmbPickerApplyColorToSelection(stateValue, colorValue) {
  const state = hmbEnsurePickerOutlinerSelection(stateValue);
  const color = clean(colorValue);
  const nodes = hmbPickerSelectedOutlinerNodes(state);
  if (!color || !nodes.length) return state;
  const bindings = selectedBindings(state, 1).map(item => ({ ...item }));
  const bindingIndices = new Map(bindings.map((item, index) => [hmbPickerBindingIdentity(item), index]));
  for (const node of nodes) {
    const identity = hmbPickerBindingIdentity({ maya_uuid: node.maya_uuid, full_dag_path: node.full_path });
    const index = bindingIndices.get(identity) ?? -1;
    const binding = {
      group_name: clean(node.name), full_dag_path: clean(node.full_path), maya_uuid: clean(node.maya_uuid),
      reference_node: clean(node.reference_node), reference_file: clean(node.reference_file),
      proxy_manager: clean(node.proxy_manager), proxy_tag: clean(node.proxy_tag),
      color, enabled: true, video_slot: 1,
      picker_order: index >= 0 ? bindings[index].picker_order : bindings.length + 1,
    };
    if (index >= 0) bindings[index] = binding;
    else {
      bindingIndices.set(identity, bindings.length);
      bindings.push(binding);
    }
  }
  return {
    ...setSlotBindings(state, 1, bindings),
    selected_color: color,
    status: "READY",
    message: `${nodes.length} selected object(s) → ${color} for the current cut.`,
  };
}

// A READ owns the workspace list, including the time before its ACK and the
// gap between two auto-loaded shots. STOP still belongs to the individual job.
function hmbPickerShotReadBusy(state, container) {
  return !!container?.__hmbReadCommandPending || !!container?.__hmbPickerReadRequests?.size
    || state.picker_read_busy === true
    || ["READ_PENDING", "READING_SCENE"].includes(state.status)
    || ["MAYA_READING", "BLENDER_READING"].includes(state.scene_stage)
    || (state.operation_kind === "read_scene" && (state.status === "CANCELLING" || state.active_process_pid > 0))
    || Object.values(state.read_requests_by_shot || {}).some(item => ["queued", "running"].includes(item?.status));
}

function hmbPickerShotReadMessage(state) {
  return state.language === "en" ? "Wait for the Picker to finish reading before changing shots."
    : "피커에서 파일을 읽는 중입니다. 읽기가 끝나면 샷을 변경할 수 있습니다.";
}

function hmbMaskCopyBusy(state, container) {
  return hmbPickerShotReadBusy(state, container) || pickerButtonAvailability(state).operationBusy
    || ["RUN_PENDING", "SNAPSHOT_PENDING"].includes(state.status)
    || !!container?.__hmbPickerOperationSubmissionPending || !!container?.__hmbOriginalCommandPending;
}

function hmbMaskCopyScene(state, row) {
  if (!row || pickerShotStatus(state, row)) return null;
  const scene = row.workspace_uuid === state.picker_scene_owner_uuid
    ? state : state.picker_scene_states?.[row.workspace_uuid];
  const receipt = state.read_requests_by_shot?.[row.workspace_uuid];
  if (receipt && (receipt.status !== "complete" ||
      (receipt.scene_path && mayaScenePathKey(receipt.scene_path) !== mayaScenePathKey(scene?.scene_path)))) return null;
  if (!scene?.native_read_ready || !["OUTLINER_READY", "VIDEO_READY"].includes(scene.scene_stage)
      || !isMayaScenePath(scene.scene_path) || !scene.outliner_nodes?.length
      || [scene.scene_draft_path, scene.scene_request_path, scene.native_metadata?.scene_path]
        .some(path => clean(path) && mayaScenePathKey(path) !== mayaScenePathKey(scene.scene_path))) return null;
  return scene;
}

function hmbMaskCopyIndex(scene) {
  const paths = new Map(), names = new Map(), bindings = new Map();
  const unique = (index, key, value) => index.set(key, index.has(key) ? null : value);
  const label = node => clean(node.name).split("|").pop().split(":").pop();
  for (const root of scene.outliner_nodes) {
    for (const node of [root, ...(root.depth_meshes || [])]) {
      const name = label(node), path = clean(node.full_path);
      if (!name || !path) continue;
      // A mesh belongs to its own asset. Never match a generic child of a different rig.
      const key = JSON.stringify([node === root ? "root" : "mesh", label(root), name]);
      const item = { node, name, key, path };
      unique(paths, path, item);
      unique(names, key, item);
    }
  }
  const slot = scene.slot_assignments?.find(entry => Number(entry.video_slot) === 1);
  for (const binding of slot?.bindings || []) unique(bindings, clean(binding.full_dag_path), binding);
  return { paths, names, bindings };
}

// Send only the reviewed matches. Python rechecks both READ snapshots and
// constructs every assignment from the target's own identity, never a JS scene.
export function hmbPickerMaskCopyPreview(state, sourceId, targetIds, overwrite = false) {
  const result = { targets: [], skipped: 0, conflicts: 0, count: 0 };
  const rowFor = id => state.picker_shots.find(row => row.workspace_uuid === id);
  const sourceRow = rowFor(sourceId);
  const source = hmbMaskCopyScene(state, sourceRow);
  if (!source || hmbMaskCopyBusy(state)) return result;
  const snapshot = (row, scene) => ({
    workspace_uuid: row.workspace_uuid, bound_shot_uuid: clean(row.bound_shot_uuid), scene_path: scene.scene_path,
  });
  const src = hmbMaskCopyIndex(source);
  const markers = new Set(hmbNormalizePickerMarkerCatalog(state.marker_catalog).options);
  result.source = snapshot(sourceRow, source);
  result.overwrite = overwrite === true;
  for (const id of new Set(targetIds)) {
    const row = rowFor(id);
    const target = hmbMaskCopyScene(state, row);
    if (!target || id === sourceId) continue;
    const dst = hmbMaskCopyIndex(target);
    const pairs = [];
    for (const [path, binding] of src.bindings) {
      const from = src.paths.get(path), to = from && dst.names.get(from.key);
      const previous = to && dst.bindings.get(to.path);
      const color = clean(binding?.color), prior = clean(previous?.color);
      if (!binding || binding.enabled === false || !markers.has(color) || !from || !to
          || src.names.get(from.key) !== from || dst.paths.get(to.path) !== to
          || clean(binding.maya_uuid) !== clean(from.node.maya_uuid)
          || previous === null || previous?.enabled === false
          || (previous && clean(previous.maya_uuid) !== clean(to.node.maya_uuid))) {
        result.skipped++;
        continue;
      }
      if (prior === color) { result.skipped++; continue; }
      if (prior) {
        result.conflicts++;
        if (!result.overwrite) continue;
      }
      pairs.push({
        name: from.name, color, previous_color: prior,
        source_path: path, source_uuid: clean(from.node.maya_uuid),
        target_path: to.path, target_uuid: clean(to.node.maya_uuid),
      });
    }
    if (pairs.length) result.targets.push({ ...snapshot(row, target), pairs });
    result.count += pairs.length;
  }
  return result;
}

function hmbPickerOutlinerActionNodes(state, path) {
  const allNodes = hmbPickerAllOutlinerNodes(state);
  const selection = hmbPickerSelectedOutlinerNodes(state, allNodes);
  if (selection.some(node => clean(node.full_path) === path)) return selection;
  return allNodes.filter(node => clean(node.full_path) === path);
}

function hmbNormalizeSmoothPreviewOverrides(value) {
  return Object.fromEntries(Object.entries(value && typeof value === "object" ? value : {})
    .filter(([path, enabled]) => path.startsWith("|") && typeof enabled === "boolean"));
}

function hmbPickerSmoothEnabled(overrides, path) {
  for (let current = path; current; current = current.slice(0, current.lastIndexOf("|"))) {
    if (Object.hasOwn(overrides, current)) return overrides[current];
  }
  return true;
}

function hmbPickerSmoothButtonState(overrides, path) {
  const enabled = hmbPickerSmoothEnabled(overrides, path);
  return Object.entries(overrides).some(([child, childEnabled]) => child.startsWith(path + "|") && childEnabled !== enabled)
    ? "mixed" : String(enabled);
}

export function hmbPickerToggleOutlinerSmooth(state, path) {
  const paths = hmbPickerOutlinerActionNodes(state, path).map(node => clean(node.full_path));
  if (!paths.length) return state;
  const overrides = hmbNormalizeSmoothPreviewOverrides(state.smooth_preview_overrides);
  const enabled = hmbPickerSmoothButtonState(overrides, path) !== "true";
  const roots = paths.filter(target => !paths.some(parent => target.startsWith(parent + "|")));
  for (const key of Object.keys(overrides)) {
    if (roots.some(root => key === root || key.startsWith(root + "|"))) delete overrides[key];
  }
  for (const root of roots) {
    if (hmbPickerSmoothEnabled(overrides, root) !== enabled) overrides[root] = enabled;
  }
  return { ...state, smooth_preview_overrides: overrides };
}

export function hmbPickerToggleOutlinerVisibility(state, path) {
  const paths = hmbPickerOutlinerActionNodes(state, path).map(node => clean(node.full_path));
  if (!paths.length) return state;
  const visibility = state.slot_visibility || [];
  const current = visibility.find(item => Number(item.video_slot) === 1);
  const hidden = new Set(current?.hidden_paths || []);
  if ([...hidden].some(root => path.startsWith(root + "|"))) return state;
  const makeVisible = hidden.has(path);
  for (const target of paths) {
    if (makeVisible) hidden.delete(target); else hidden.add(target);
  }
  return { ...state, slot_visibility: [
    { video_slot: 1, hidden_paths: [...hidden] },
    ...visibility.filter(item => Number(item.video_slot) !== 1),
  ] };
}

export function hmbPickerClearOutlinerColor(stateValue, pathValue) {
  const state = stateValue && typeof stateValue === "object" ? stateValue : {};
  const path = clean(pathValue);
  const nodes = hmbPickerOutlinerActionNodes(state, path);
  if (!nodes.length) return state;
  const paths = new Set(nodes.map(node => clean(node.full_path)));
  const identities = new Set(nodes.map(node => hmbPickerBindingIdentity({ maya_uuid: node.maya_uuid, full_dag_path: node.full_path })));
  const rows = Array.isArray(state.slot_assignments) ? state.slot_assignments : [];
  let changed = false;
  const assignments = rows.map(row => {
    if (Number(row?.video_slot || 0) !== 1 || !Array.isArray(row.bindings)) return row;
    const bindings = row.bindings.filter(binding => !(
      identities.has(hmbPickerBindingIdentity(binding))
      || paths.has(clean(binding.full_dag_path || binding.subject_root))
    ));
    if (bindings.length === row.bindings.length) return row;
    changed = true;
    // Keep an explicit empty slot so saved clip metadata cannot restore a cleared color.
    return { ...row, bindings };
  });
  if (!changed) return state;
  const primary = hmbPickerSelectedOutlinerNode(state);
  return hmbEnsurePickerOutlinerSelection({
    ...state,
    slot_assignments: assignments,
    selected_color: paths.has(clean(primary?.full_path)) ? "" : state.selected_color,
    message: state.language === "ko" ? "선택 대상의 컬러를 해제했습니다." : "Cleared color assignments for the selected objects.",
  });
}

export function hmbEnsurePickerOutlinerSelection(stateValue, nodes = hmbPickerAllOutlinerNodes(stateValue)) {
  const state = stateValue && typeof stateValue === "object" ? { ...stateValue } : {};
  const selection = hmbPickerSelectedOutlinerNodes(state, nodes);
  const selected = hmbPickerSelectedOutlinerNode(state, selection);
  state.selected_outliner_paths = selection.map(item => clean(item.full_path));
  state.outliner_selection_scope = hmbPickerOutlinerSelectionScope(state);
  if (!selection.some(item => clean(item.full_path) === clean(state.outliner_selection_anchor))) {
    state.outliner_selection_anchor = clean(selected?.full_path);
  }
  if (!selected) {
    state.selected_outliner_path = "";
    state.selected_outliner_name = "";
    state.selected_outliner_uuid = "";
    state.selected_color = "";
    return state;
  }
  const selectedPath = clean(selected.full_path);
  const selectedUuid = clean(selected.maya_uuid);
  const requestedPath = clean(state.selected_outliner_path);
  const requestedUuid = clean(state.selected_outliner_uuid);
  const retainedExactTarget = Boolean(
    requestedPath ? requestedPath === selectedPath
      : selectedUuid && requestedUuid && selectedUuid.toLowerCase() === requestedUuid.toLowerCase()
  );
  const bindings = (Array.isArray(state.slot_assignments) ? state.slot_assignments : [])
    .find((item) => Number(item?.video_slot || 0) === 1)?.bindings;
  const bindingRows = Array.isArray(bindings) ? bindings : [];
  let assigned = bindingRows.find(item => clean(item?.full_dag_path || item?.subject_root) === selectedPath);
  if (!assigned && selectedUuid) {
    const uuid = selectedUuid.toLowerCase();
    const matchingBindings = bindingRows.filter(item => clean(item?.maya_uuid).toLowerCase() === uuid);
    if (matchingBindings.length === 1 && nodes.filter(node => clean(node.maya_uuid).toLowerCase() === uuid).length === 1)
      assigned = matchingBindings[0];
  }
  state.selected_outliner_path = selectedPath;
  state.selected_outliner_name = clean(selected.name || selected.display_name)
    || selectedPath.split("|").filter(Boolean).at(-1)
    || selectedPath;
  state.selected_outliner_uuid = selectedUuid;
  state.selected_color = clean(assigned?.color)
    || (retainedExactTarget ? clean(state.selected_color) : "");
  return state;
}

// Video Tools own a separate Shot-local edit queue. Generator @video ordering
// and the Loader preview cursor are never written by these helpers.
const HMB_PICKER_TOOL_FORMATS = ["mp4", "mov", "mkv", "webm"];
const HMB_PICKER_TOOL_SPEEDS = ["fast", "balanced", "quality"];
const HMB_PICKER_TOOL_RATES = ["auto", "24", "25", "29.97", "30", "50", "59.94", "60"];
const HMB_PICKER_TOOL_AUDIO = ["aac", "mp3", "libmp3lame", "libopus", "copy"];
const HMB_PICKER_TOOL_CROP_SIZES = { "480p": [854, 480], "720p": [1280, 720], "1080p": [1920, 1080], "1440p": [2560, 1440], "2160p": [3840, 2160], Square: [1080, 1080], Portrait: [1080, 1920], "4:3": [1440, 1080], Custom: null };
const HMB_PICKER_TOOL_POSITIONS = ["center", "top-left", "top-right", "bottom-left", "bottom-right", "top-center", "bottom-center", "left-center", "right-center", "Custom"];
const hmbToolChoice = (value, choices, fallback) => choices.includes(clean(value)) ? clean(value) : fallback;
const hmbToolEven = (value, minimum = 0) => Math.max(minimum, Math.floor((Number(value) || 0) / 2) * 2);

export function hmbNormalizePickerToolCrop(value = {}) {
  const source = value && typeof value === "object" ? value : {};
  return {
    input: clean(source.input), source_uid: clean(source.source_uid), output_path: clean(source.output_path), manual_output_enabled: source.manual_output_enabled === true,
    crop_size: hmbToolChoice(source.crop_size, Object.keys(HMB_PICKER_TOOL_CROP_SIZES), "Custom"),
    crop_position: hmbToolChoice(source.crop_position, HMB_PICKER_TOOL_POSITIONS, "center"),
    custom_width: hmbToolEven(source.custom_width), custom_height: hmbToolEven(source.custom_height),
    custom_left: hmbToolEven(source.custom_left), custom_top: hmbToolEven(source.custom_top),
    processing_speed: hmbToolChoice(source.processing_speed, HMB_PICKER_TOOL_SPEEDS, "balanced"),
    zoom: Math.max(1, Math.min(3, Number(source.zoom) || 1)),
  };
}

export function hmbNormalizePickerVideoTools(value = {}) {
  const source = value && typeof value === "object" ? value : {};
  const concat = source.concatenate || {};
  const inputPairs = (Array.isArray(concat.inputs) ? concat.inputs : []).map((path, index) => ({ path: clean(path), uid: clean(concat.input_uids?.[index]) })).filter((item) => item.path).slice(0, 50);
  const cropBySource = {};
  for (const [uid, crop] of Object.entries(source.crop_by_source || {}).slice(0, 50)) {
    if (uid && !["__proto__", "constructor", "prototype"].includes(uid)) cropBySource[uid] = hmbNormalizePickerToolCrop(crop);
  }
  return {
    schema_version: 1, revision: Math.max(0, Math.floor(Number(source.revision) || 0)),
    panel_height: Math.max(160, Math.min(900, Math.round(Number(source.panel_height) || 330))),
    external_sources: [...new Map((Array.isArray(source.external_sources) ? source.external_sources : []).filter((item) => clean(item?.source_uid) && clean(item?.local_path)).map((item) => [clean(item.source_uid), { source_uid: clean(item.source_uid), local_path: clean(item.local_path), label: clean(item.label), browser_url: clean(item.browser_url), thumbnail_url: clean(item.thumbnail_url), width: Math.max(0, Math.floor(Number(item.width) || 0)), height: Math.max(0, Math.floor(Number(item.height) || 0)), duration: Math.max(0, Number(item.duration) || 0), frame_rate: Math.max(0, Number(item.frame_rate) || 0), frame_count: Math.max(0, Math.floor(Number(item.frame_count) || 0)) }])).values()].slice(0, 100),
    active_tool: hmbToolChoice(source.active_tool, ["preview", "concatenate", "crop"], "preview"),
    concatenate: {
      inputs: inputPairs.map((item) => item.path), input_uids: inputPairs.map((item) => item.uid),
      output_path: clean(concat.output_path), manual_output_enabled: concat.manual_output_enabled === true, output_format: hmbToolChoice(concat.output_format, HMB_PICKER_TOOL_FORMATS, "mp4"),
      video_codec: hmbToolChoice(concat.video_codec, ["libx264", "libx265", "libvpx-vp9", "copy"], "libx264"),
      audio_codec: hmbToolChoice(concat.audio_codec, HMB_PICKER_TOOL_AUDIO, "aac"),
      output_frame_rate: hmbToolChoice(concat.output_frame_rate, HMB_PICKER_TOOL_RATES, "auto"),
      processing_speed: hmbToolChoice(concat.processing_speed, HMB_PICKER_TOOL_SPEEDS, "balanced"),
    },
    crop: hmbNormalizePickerToolCrop(source.crop), crop_by_source: cropBySource,
  };
}

export function hmbNormalizePickerVideoToolsByShot(value = {}) {
  return Object.fromEntries(Object.entries(value && typeof value === "object" ? value : {})
    .filter(([uid]) => hmbUuid(uid)).slice(0, 5).map(([uid, tools]) => [uid, hmbNormalizePickerVideoTools(tools)]));
}

export function hmbUpdatePickerVideoTools(state, update) {
  const uid = hmbUuid(state?.active_picker_shot_uuid);
  if (!uid) return state;
  const byShot = hmbNormalizePickerVideoToolsByShot(state?.video_tools_by_shot);
  const tools = hmbNormalizePickerVideoTools(byShot[uid]);
  update(tools);
  tools.revision += 1;
  byShot[uid] = hmbNormalizePickerVideoTools(tools);
  return { ...state, video_tools_by_shot: byShot };
}

export function hmbPreservePickerToolDrafts(incoming, local) {
  if (!local || clean(incoming?.runtime_instance_id) !== clean(local.runtime_instance_id)) return incoming;
  const next = hmbNormalizePickerVideoToolsByShot(incoming?.video_tools_by_shot);
  const incomingRevision = Number(incoming?.state_revision || 0);
  const localRevision = Number(local?.state_revision || 0);
  const incomingPublished = Number(incoming?.state_published_at_ms || 0);
  const localPublished = Number(local?.state_published_at_ms || 0);
  const localStateIsNewer = localRevision > incomingRevision
    || (localRevision === incomingRevision && localPublished > incomingPublished);
  for (const [uid, tools] of Object.entries(hmbNormalizePickerVideoToolsByShot(local.video_tools_by_shot))) {
    const incomingToolRevision = Number(next[uid]?.revision || 0);
    // Two crossed host responses can carry the same per-tool revision but
    // different tab modes. A lower state revision is still stale and must not
    // paint Output/Concatenate between the click and the confirmed Crop view.
    if (tools.revision > incomingToolRevision
      || (tools.revision === incomingToolRevision && localStateIsNewer)) next[uid] = tools;
  }
  return { ...incoming, video_tools_by_shot: next };
}

export function hmbCopyPickerSelectionToToolQueue(state) {
  return hmbUpdatePickerVideoTools(state, (tools) => {
    const assets = hmbSelectedVideoAssets(state).filter(hmbPickerToolLocalPath);
    tools.concatenate.inputs = assets.map(hmbPickerToolLocalPath);
    tools.concatenate.input_uids = assets.map((asset) => clean(asset.video_uid));
  });
}

export function hmbMovePickerToolQueue(state, fromIndex, toIndex) {
  return hmbUpdatePickerVideoTools(state, (tools) => {
    const list = tools.concatenate.inputs;
    if (!Number.isInteger(fromIndex) || !Number.isInteger(toIndex) || fromIndex < 0 || fromIndex >= list.length || toIndex < 0 || toIndex >= list.length) return;
    list.splice(toIndex, 0, list.splice(fromIndex, 1)[0]);
    const uids = tools.concatenate.input_uids;
    uids.splice(toIndex, 0, uids.splice(fromIndex, 1)[0]);
  });
}

export function hmbPickerCropRectangle(crop, width, height) {
  const w = hmbToolEven(width), h = hmbToolEven(height);
  if (w < 2 || h < 2) return null;
  const preset = HMB_PICKER_TOOL_CROP_SIZES[crop.crop_size];
  const cw = Math.min(w, hmbToolEven(preset?.[0] || crop.custom_width || w, 2));
  const ch = Math.min(h, hmbToolEven(preset?.[1] || crop.custom_height || h, 2));
  const middleX = hmbToolEven((w - cw) / 2), middleY = hmbToolEven((h - ch) / 2);
  const positions = {
    center: [middleX, middleY], "top-left": [0, 0], "top-right": [w - cw, 0],
    "bottom-left": [0, h - ch], "bottom-right": [w - cw, h - ch], "top-center": [middleX, 0],
    "bottom-center": [middleX, h - ch], "left-center": [0, middleY], "right-center": [w - cw, middleY],
    Custom: [crop.custom_left, crop.custom_top],
  };
  const [x, y] = positions[crop.crop_position] || positions.center;
  return { x: Math.min(w - cw, hmbToolEven(x)), y: Math.min(h - ch, hmbToolEven(y)), width: cw, height: ch };
}

// DOM bounds include React Flow canvas zoom. Mapping in viewport CSS pixels
// against the actual contain rectangle avoids treating letterboxing as media.
export function hmbPickerCropContainGeometry(bounds, sourceWidth, sourceHeight) {
  const width = Number(sourceWidth), height = Number(sourceHeight);
  if (!(bounds?.width > 0 && bounds?.height > 0 && width > 0 && height > 0)) return null;
  const scale = Math.min(bounds.width / width, bounds.height / height);
  return { left: bounds.left + (bounds.width - width * scale) / 2, top: bounds.top + (bounds.height - height * scale) / 2, width: width * scale, height: height * scale, scale, sourceWidth: width, sourceHeight: height };
}

export function hmbPickerCropDragRectangle(start, end, geometry) {
  if (!geometry || !start || !end) return null;
  const point = (p) => ({ x: Math.max(0, Math.min(geometry.sourceWidth, (p.x - geometry.left) / geometry.scale)), y: Math.max(0, Math.min(geometry.sourceHeight, (p.y - geometry.top) / geometry.scale)) });
  const a = point(start), b = point(end);
  return hmbPickerCropRectangle({ crop_size: "Custom", crop_position: "Custom", custom_left: Math.min(a.x, b.x), custom_top: Math.min(a.y, b.y), custom_width: Math.abs(b.x - a.x), custom_height: Math.abs(b.y - a.y) }, geometry.sourceWidth, geometry.sourceHeight);
}

function hmbPickerToolsLabels(state) {
  return state?.language === "en" ? {
    preview: "Video Output", concatenate: "Concatenate", crop: "Crop", empty: "Add videos from any Shot or drag video cards here.",
    chooseShotVideo: "Choose a Shot video", addShotVideo: "Add video",
    output: "Output path", format: "Format", video: "Video codec", audio: "Audio codec", fps: "Frame rate", speed: "Speed", run: "Run", cancel: "Cancel", source: "Source video", size: "Crop size", position: "Position", zoom: "Preview zoom", reset: "Full frame", result: "Preview result", add: "Add to Picker", drag: "Drag the paused image to crop. Coordinates use source pixels.", unavailable: "Choose a source video first.", idle: "Ready", running: "Processing", succeeded: "Complete", failed: "Failed", cancelled: "Cancelled", advanced: "Encoding settings", queue: "Edit queue", pathHint: "Leave empty for an automatic output path", selectHint: "Adding a result preserves the current @video selection.", error: "Could not deliver the command.",
  } : {
    preview: "영상출력", concatenate: "이어붙이기", crop: "영상크롭", empty: "샷의 영상을 추가하거나 영상 카드를 여기에 드래그하세요.",
    chooseShotVideo: "샷 영상 선택", addShotVideo: "영상 추가",
    output: "출력 경로", format: "포맷", video: "비디오 코덱", audio: "오디오 코덱", fps: "프레임 레이트", speed: "처리 속도", run: "실행", cancel: "취소", source: "원본 영상", size: "크롭 크기", position: "위치", zoom: "미리보기 확대", reset: "전체 화면", result: "결과 미리보기", add: "Picker에 추가", drag: "정지 화면을 드래그하세요. 좌표는 원본 픽셀 기준입니다.", unavailable: "먼저 원본 영상을 선택하세요.", idle: "준비", running: "처리 중", succeeded: "완료", failed: "실패", cancelled: "취소됨", advanced: "인코딩 설정", queue: "편집 순서", pathHint: "비우면 출력 경로를 자동 생성합니다", selectHint: "결과를 추가해도 현재 @video 선택은 유지됩니다.", error: "명령을 전달하지 못했습니다.",
  };
}

function hmbPickerToolsEntry(state) {
  return hmbNormalizePickerVideoTools(state?.video_tools_by_shot?.[state?.active_picker_shot_uuid]);
}

export function hmbPickerToolLocalPath(asset) {
  return clean(asset?.project_video_path || asset?.video_path || asset?.local_path || asset?.path);
}

export function hmbPickerToolsSourceAssets(state) {
  const owners = new Map((state?.picker_shots || []).flatMap((shot) => hmbPickerWorkspaceAssetUids(shot).map((uid) => [uid, shot])));
  const videos = (state?.videos || []).flatMap((item, index) => {
    const uid = hmbVideoAssetUid(item, index);
    const owner = owners.get(uid);
    return owner && hmbPickerToolLocalPath(item)
      ? [{ ...item, video_uid: uid, tool_source_shot: owner.workspace_uuid, tool_source_label: owner.name || "Shot" }]
      : [];
  });
  const external = hmbPickerToolsEntry(state).external_sources.map((item) => ({ ...item, video_uid: item.source_uid, video_path: item.local_path, video_url: item.browser_url, tool_source_shot: "external", tool_source_label: state.language === "en" ? "External" : "외부 파일" }));
  return [...videos, ...external];
}
const hmbPickerToolsAssets = hmbPickerToolsSourceAssets;

function hmbPositiveVideoValue(...values) {
  for (const value of values) {
    const parts = typeof value === "string" ? value.split("/") : [];
    const number = parts.length === 2 ? Number(parts[0]) / Number(parts[1]) : Number(value);
    if (Number.isFinite(number) && number > 0) return number;
  }
  return 0;
}

// Display-only: use each input's own metadata, never the last Maya scene's
// timing or the duration of a different video retained in the shared player.
function hmbPickerVideoLength(asset) {
  const item = asset || {}, frame = item.frame_metadata || {}, player = item.video_metadata || {};
  const fps = hmbPositiveVideoValue(item.output_fps, frame.fps, item.source_fps, item.frame_rate, item.fps, player.frame_rate);
  const frames = hmbPositiveVideoValue(item.decoded_frame_count, item.output_frame_count, frame.frame_count,
    item.source_frame_count, item.frame_count, player.frame_count, player.nb_frames);
  const seconds = hmbPositiveVideoValue(item.output_duration_seconds, frame.duration_seconds,
    item.source_duration_seconds, item.duration_seconds, item.duration, player.duration_seconds, player.duration,
    fps && frames ? frames / fps : 0);
  return { fps, frames: frames ? Math.round(frames) : null, seconds: seconds || null };
}

export function hmbPickerOutputLength(state) {
  const tools = hmbPickerToolsEntry(state);
  const mode = tools.active_tool;
  let inputs = [], requestedFps = 0;
  if (mode !== "preview") {
    const assets = hmbPickerToolsAssets(state);
    const find = (path, uid) => assets.find((asset) => uid
      ? clean(asset.video_uid) === uid : hmbPickerToolLocalPath(asset) === path);
    if (mode === "concatenate") {
      inputs = tools.concatenate.inputs.map((path, index) => find(path, tools.concatenate.input_uids[index]));
      requestedFps = tools.concatenate.output_frame_rate === "auto"
        ? 0 : Number(tools.concatenate.output_frame_rate);
    } else if (tools.crop.input) {
      inputs = [find(tools.crop.input, tools.crop.source_uid)];
    }
  } else {
    const asset = previewVideo(state);
    if (asset) inputs = [asset];
    else if (state?.native_read_ready) {
      const start = Number(state.start_frame), end = Number(state.end_frame);
      const frames = Number.isFinite(start) && Number.isFinite(end) && end >= start ? end - start + 1 : 0;
      inputs = [{ frame_count: frames, fps: state.source_fps }];
    }
  }
  if (!inputs.length) return { frames: 0, seconds: 0, estimated: false, missing: 0, count: 0 };
  const lengths = inputs.map(hmbPickerVideoLength);
  const missing = lengths.filter((item) => !item.seconds).length;
  // An unknown input must not silently disappear from the total.
  if (missing) return { frames: null, seconds: null, estimated: true, missing, count: inputs.length };
  const seconds = lengths.reduce((sum, item) => sum + item.seconds, 0);
  const fps = requestedFps || lengths[0].fps;
  const keepsFrameCounts = lengths.every((item) => item.frames !== null)
    && (mode !== "concatenate" || (fps > 0 && lengths.every((item) => Math.abs(item.fps - fps) < 0.000001)));
  const frames = keepsFrameCounts ? lengths.reduce((sum, item) => sum + item.frames, 0)
    : fps > 0 ? lengths.reduce((sum, item) => sum + Math.round(item.seconds * fps), 0) : null;
  return { frames, seconds, estimated: mode === "concatenate" || !keepsFrameCounts, missing: 0, count: inputs.length };
}

export function hmbPickerOutputLengthText(state) {
  const total = hmbPickerOutputLength(state), ko = state?.language !== "en";
  if (total.missing) return ko ? `정보 대기 ${total.missing}/${total.count}` : `Metadata pending ${total.missing}/${total.count}`;
  const frames = total.frames === null ? "—" : String(total.frames);
  const seconds = total.seconds.toFixed(2).replace(/\.?0+$/, "");
  return `${total.estimated ? "≈ " : ""}${frames}${ko ? "프레임" : " frames"} / ${seconds}${ko ? "초" : " s"}`;
}

function hmbPatchPickerOutputLength(container, state) {
  const label = container?.querySelector?.("#frame-info-total-label");
  const value = container?.querySelector?.("#frame-info-total");
  hmbPatchPickerLabel(label, state?.language === "en" ? "TOTAL" : "총 길이");
  if (value) hmbPatchPickerLabel(value, hmbPickerOutputLengthText(state));
}

export function hmbPickerToolOutputDirectory(state, kind) {
  const tools = hmbPickerToolsEntry(state);
  const uid = kind === "crop" ? tools.crop.source_uid : tools.concatenate.input_uids[0];
  const path = kind === "crop" ? tools.crop.input : tools.concatenate.inputs[0];
  if (!path) return "";
  const asset = hmbPickerToolsAssets(state).find((item) => uid ? clean(item.video_uid) === uid : hmbPickerToolLocalPath(item) === path);
  const original = clean(asset?.import_source_path || asset?.video_path || asset?.local_path || path);
  // Project aliases must be resolved by the engine, never against browser cwd.
  if (/[{}]/.test(original)) {
    const resolved = state.video_tools_default_output_context || {};
    return resolved.picker_shot_uuid === state.active_picker_shot_uuid && resolved.tool === kind
      && clean(resolved.source_uid) === clean(uid) && clean(resolved.reference) === clean(path)
      ? clean(state.video_tools_default_output_directory) : "";
  }
  if (!/^(?:[a-z]:[\\/]|[\\/]{2}|\/)/i.test(original)) return "";
  const index = Math.max(original.lastIndexOf("/"), original.lastIndexOf("\\"));
  return index >= 0 ? original.slice(0, index + (index === 0 || /^[a-z]:$/i.test(original.slice(0, index)) ? 1 : 0)) : "";
}

// Run owns a fresh DOM snapshot. A native input change or host state echo can
// still be queued when the user immediately presses Run after editing a path.
export function hmbCapturePickerToolSettings(state, kind, panel) {
  const settings = { ...hmbPickerToolsEntry(state)[kind] };
  for (const control of panel?.querySelectorAll?.("[data-picker-tool-field]") || []) {
    const [owner, key] = clean(control.getAttribute?.("data-picker-tool-field")).split(".");
    if (owner !== kind || !Object.hasOwn(settings, key)) continue;
    if (key === "manual_output_enabled") settings[key] = control.checked === true;
    else if (!control.disabled) settings[key] = key.startsWith("custom_") ? hmbToolEven(control.value) : clean(control.value);
  }
  return settings;
}

export function hmbPickerToolsPanelHeight(requested, available = 0) {
  const maximum = Number(available) > 0 ? Math.max(160, Math.min(900, Number(available) - 120)) : 900;
  return Math.max(160, Math.min(maximum, Math.round(Number(requested) || 330)));
}

export function hmbApplyPickerToolSource(state, uid, tool = "concatenate", targetIndex = -1) {
  const asset = hmbPickerToolsSourceAssets(state).find((item) => clean(item.video_uid) === clean(uid));
  if (!asset || !["concatenate", "crop"].includes(tool)) return state;
  return hmbUpdatePickerVideoTools(state, (tools) => {
    if (tool === "concatenate") {
      if (tools.concatenate.inputs.length >= 50) return;
      const index = targetIndex >= 0 ? Math.min(targetIndex, tools.concatenate.inputs.length) : tools.concatenate.inputs.length;
      tools.concatenate.inputs.splice(index, 0, hmbPickerToolLocalPath(asset));
      tools.concatenate.input_uids.splice(index, 0, clean(asset.video_uid));
    } else {
      const output = { output_path: tools.crop.output_path, manual_output_enabled: tools.crop.manual_output_enabled };
      if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
      tools.crop = hmbNormalizePickerToolCrop(tools.crop_by_source[uid]);
      Object.assign(tools.crop, output, { source_uid: clean(uid), input: hmbPickerToolLocalPath(asset) });
      if (!tools.crop.custom_width || !tools.crop.custom_height) Object.assign(tools.crop, { custom_width: hmbToolEven(asset.width || asset.output_width), custom_height: hmbToolEven(asset.height || asset.output_height) });
      tools.crop_by_source[uid] = { ...tools.crop };
    }
  });
}

export function hmbPickerConcatenateResultShot(state) {
  const tools = hmbPickerToolsEntry(state), firstUid = clean(tools.concatenate.input_uids[0]);
  if (!firstUid) return null;
  const owners = (state.picker_shots || []).filter((row) => hmbPickerWorkspaceAssetUids(row).includes(firstUid));
  if (owners.length === 1) return owners[0];
  return null;
}

export function hmbRemovePickerToolInput(state, tool, index = 0) {
  if (!["concatenate", "crop"].includes(tool)) return state;
  return hmbUpdatePickerVideoTools(state, (tools) => {
    if (tool === "concatenate") {
      if (!Number.isInteger(index) || index < 0 || index >= tools.concatenate.inputs.length) return;
      tools.concatenate.inputs.splice(index, 1);
      tools.concatenate.input_uids.splice(index, 1);
    } else {
      if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
      tools.crop = hmbNormalizePickerToolCrop({ ...tools.crop, input: "", source_uid: "", custom_width: 0, custom_height: 0, custom_left: 0, custom_top: 0, zoom: 1 });
    }
  });
}

function hmbPickerToolsOverride(state, container) {
  if (container?.__hmbVideoPickerExpanded !== true) return null;
  const tools = hmbPickerToolsEntry(state);
  const transient = container.__hmbPickerToolsPreview;
  if (transient && transient.picker_shot_uuid === state.active_picker_shot_uuid && transient.active_tool === tools.active_tool) {
    if (transient.result || transient.source_preview || tools.active_tool === "preview" || (tools.active_tool === "concatenate" && tools.concatenate.inputs.some((path, index) => (
      transient.asset?.video_uid ? tools.concatenate.input_uids[index] === transient.asset.video_uid : path === transient.path
    )))) return transient;
  }
  if (tools.active_tool === "preview") return null;
  const empty = { empty: true, picker_shot_uuid: state.active_picker_shot_uuid, active_tool: tools.active_tool, uid: "", path: "" };
  if (tools.active_tool === "concatenate") {
    const path = tools.concatenate.inputs[0], uid = tools.concatenate.input_uids[0];
    if (!path) return empty;
    const asset = hmbPickerToolsAssets(state).find((item) => uid ? clean(item.video_uid) === uid : hmbPickerToolLocalPath(item) === path);
    return { picker_shot_uuid: state.active_picker_shot_uuid, active_tool: "concatenate", uid: uid || path, path: clean(asset?.video_url) || path, asset };
  }
  if (!tools.crop.input) return empty;
  const asset = hmbPickerToolsAssets(state).find((item) => clean(item.video_uid) === tools.crop.source_uid);
  return { picker_shot_uuid: state.active_picker_shot_uuid, active_tool: "crop", uid: tools.crop.source_uid || tools.crop.input, path: clean(asset?.video_url) || tools.crop.input, asset, crop: true };
}

function hmbPickerToolsTabsMarkup(state) {
  const t = hmbPickerToolsLabels(state), mode = hmbPickerToolsEntry(state).active_tool;
  return `<nav class="picker-tools-tabs" aria-label="Video Tools">${["preview", "concatenate", "crop"].map((key) => `<button type="button" data-picker-tool-tab="${key}" aria-pressed="${mode === key}">${escapeHtml(t[key])}</button>`).join("")}</nav>`;
}

function hmbPickerToolsQueueMarkup(state) {
  const tools = hmbPickerToolsEntry(state), t = hmbPickerToolsLabels(state), assets = hmbPickerToolsAssets(state);
  if (!tools.concatenate.inputs.length) return `<p>${escapeHtml(t.empty)}</p>`;
  return tools.concatenate.inputs.map((path, i) => {
    const inputUid = tools.concatenate.input_uids[i];
    const asset = assets.find((item) => inputUid ? clean(item.video_uid) === inputUid : hmbPickerToolLocalPath(item) === path);
    const thumbnail = hmbVideoAssetThumbnailUrl(asset);
    const title = clean(asset?.label) || path.split(/[\\/]/).at(-1);
    const remove = state.language === "en" ? `Remove clip ${i + 1}` : `${i + 1}번 영상 제거`;
    const drag = state.language === "en" ? `Drag clip ${i + 1} to reorder` : `${i + 1}번 영상을 드래그하여 순서 변경`;
    const shot = clean(asset?.tool_source_label);
    const caption = shot ? `${shot} · ${title}` : title;
    return `<article draggable="true" data-picker-tool-queue="${i}" title="${escapeHtml(`${caption}\n${path}`)}"><button class="picker-tools-input-remove" type="button" draggable="false" data-picker-tool-remove="${i}" aria-label="${escapeHtml(remove)}">×</button><div class="picker-tools-queue-thumb" data-picker-tool-drag="${i}" aria-label="${escapeHtml(drag)}">${thumbnail ? `<img draggable="false" src="${escapeHtml(thumbnail)}" alt=""/>` : `<span class="picker-tools-film-glyph" aria-hidden="true">▤</span>`}<b>${i + 1}</b><span class="picker-tools-drag-grip" aria-hidden="true">⠿</span></div><div class="picker-tools-queue-caption"><button type="button" draggable="false" data-picker-tool-preview="${i}" title="${escapeHtml(`${t.preview} · ${caption}`)}">${escapeHtml(caption)}</button></div></article>`;
  }).join("");
}

function hmbPickerConcatenateSourcesMarkup(state, full) {
  const t = hmbPickerToolsLabels(state);
  const shots = new Map((state.picker_shots || []).map((row, index) =>
    [row.workspace_uuid, { name: clean(row.name) || `Shot ${row.number || index + 1}`, options: [] }]));
  for (const asset of hmbPickerToolsSourceAssets(state)) {
    const shot = shots.get(asset.tool_source_shot);
    if (!shot || !asset.video_uid) continue;
    const title = clean(asset.label) || hmbPickerToolLocalPath(asset).split(/[\\/]/).at(-1);
    shot.options.push(`<option value="${escapeHtml(asset.video_uid)}">${escapeHtml(title)}</option>`);
  }
  const groups = [...shots.values()].filter((shot) => shot.options.length).map((shot) =>
    `<optgroup label="${escapeHtml(shot.name)}">${shot.options.join("")}</optgroup>`).join("");
  return `<div class="picker-tools-row picker-tools-add-source"><select aria-label="${escapeHtml(t.chooseShotVideo)}" data-picker-concatenate-source${groups && !full ? "" : " disabled"}><option value="">${escapeHtml(t.chooseShotVideo)}</option>${groups}</select><button type="button" data-picker-tool-action="append_concatenate_source" disabled>${escapeHtml(t.addShotVideo)}</button></div>`;
}

function hmbPickerToolsMarkup(state) {
  const tools = hmbPickerToolsEntry(state), t = hmbPickerToolsLabels(state);
  const select = (key, label, values, value) => `<label><span>${escapeHtml(label)}</span><select data-picker-tool-field="${key}">${(key === "concatenate.audio_codec" ? HMB_PICKER_TOOL_AUDIO : values).map((v) => `<option value="${escapeHtml(v)}"${v === value ? " selected" : ""}>${escapeHtml(v)}</option>`).join("")}</select></label>`;
  const output = (kind) => {
    const manual = tools[kind].manual_output_enabled;
    const label = state.language === "en" ? "Manual output path" : "출력 경로 직접 지정";
    const requirement = state.language === "en" ? "Automatic: saves beside the first input video. Manual: enter the destination file path." : "자동: 첫 번째 입력 영상의 원본 폴더에 저장합니다. 직접 지정: 저장할 파일 경로를 입력하세요.";
    return `<div class="picker-tools-output"><label class="picker-tools-manual"><input type="checkbox" data-picker-tool-field="${kind}.manual_output_enabled"${manual ? " checked" : ""}/><span>${escapeHtml(label)}</span></label><input aria-label="${escapeHtml(t.output)}" data-picker-tool-field="${kind}.output_path" value="${escapeHtml(manual ? tools[kind].output_path : hmbPickerToolOutputDirectory(state, kind))}" placeholder="${escapeHtml(requirement)}" title="${escapeHtml(requirement)}"${manual ? "" : " disabled"}/></div>`;
  };
  if (tools.active_tool === "preview") return "";
  const dropHint = state.language === "en" ? "Drag one video card here" : "영상 카드를 한 개씩 여기에 드래그하세요";
  if (tools.active_tool === "concatenate") {
    const c = tools.concatenate;
    const resultShot = hmbPickerConcatenateResultShot(state);
    const resultHint = resultShot ? `${state.language === "en" ? "Add result to" : "결과 추가"}: ${resultShot.name}` : "";
    return `<div class="picker-tools-row"><b>${escapeHtml(t.queue)} · ${c.inputs.length}</b><span data-picker-tool-destination>${escapeHtml(resultHint)}</span></div>${hmbPickerConcatenateSourcesMarkup(state, c.inputs.length >= 50)}<div class="picker-tools-queue picker-tools-dropzone" data-picker-tool-drop="concatenate" aria-label="${escapeHtml(dropHint)}">${hmbPickerToolsQueueMarkup(state)}</div>${output("concatenate")}<details class="picker-tools-advanced"><summary>${escapeHtml(t.advanced)}</summary><div class="picker-tools-fields">${select("concatenate.output_format", t.format, HMB_PICKER_TOOL_FORMATS, c.output_format)}${select("concatenate.video_codec", t.video, ["libx264", "libx265", "libvpx-vp9", "copy"], c.video_codec)}${select("concatenate.audio_codec", t.audio, ["aac", "libopus", "copy", "none"], c.audio_codec)}${select("concatenate.output_frame_rate", t.fps, HMB_PICKER_TOOL_RATES, c.output_frame_rate)}${select("concatenate.processing_speed", t.speed, HMB_PICKER_TOOL_SPEEDS, c.processing_speed)}</div></details><button class="picker-tools-run" type="button" data-picker-tool-action="concatenate"${c.inputs.length < 2 ? " disabled" : ""}>${escapeHtml(t.concatenate)} · ${escapeHtml(t.run)}</button>`;
  }
  const c = tools.crop, assets = hmbPickerToolsAssets(state);
  const sourceAsset = assets.find((item) => clean(item.video_uid) === c.source_uid);
  const thumbnail = hmbVideoAssetThumbnailUrl(sourceAsset);
  const cropCard = c.input ? `<article class="picker-tools-crop-card" data-picker-tool-crop-input="${escapeHtml(c.source_uid)}" title="${escapeHtml(c.input)}"><button class="picker-tools-input-remove" type="button" data-picker-tool-action="clear_crop" aria-label="${state.language === "en" ? "Remove crop input" : "크롭 입력 영상 제거"}">×</button><div class="picker-tools-queue-thumb">${thumbnail ? `<img draggable="false" src="${escapeHtml(thumbnail)}" alt=""/>` : `<span class="picker-tools-film-glyph" aria-hidden="true">▤</span>`}</div><b>${escapeHtml(sourceAsset?.label || c.input.split(/[\\/]/).at(-1))}</b></article>` : `<p>${escapeHtml(dropHint)}</p>`;
  return `<div class="picker-tools-row"><b>${escapeHtml(t.source)} · ${c.input ? "1 / 1" : "0 / 1"}</b></div><div class="picker-tools-crop-source picker-tools-dropzone" data-picker-tool-drop="crop" aria-label="${escapeHtml(dropHint)}">${cropCard}</div><div class="picker-tools-fields">${select("crop.crop_size", t.size, Object.keys(HMB_PICKER_TOOL_CROP_SIZES), c.crop_size)}${select("crop.crop_position", t.position, HMB_PICKER_TOOL_POSITIONS, c.crop_position)}</div><div class="picker-tools-coordinates">${[["custom_left", "X"], ["custom_top", "Y"], ["custom_width", "W"], ["custom_height", "H"]].map(([key, label]) => `<label>${label}<input type="number" min="0" step="2" data-picker-tool-field="crop.${key}" value="${c[key]}"/></label>`).join("")}<button type="button" data-picker-tool-action="reset">${escapeHtml(t.reset)}</button></div><div class="picker-tools-row"><span>${escapeHtml(t.drag)}</span><label>${escapeHtml(t.zoom)} <input type="range" data-picker-tool-zoom min="1" max="3" step="0.1" value="1"/></label></div>${output("crop")}<div class="picker-tools-row">${select("crop.processing_speed", t.speed, HMB_PICKER_TOOL_SPEEDS, c.processing_speed)}<button class="picker-tools-run" type="button" data-picker-tool-action="crop"${!c.input ? " disabled" : ""}>${escapeHtml(t.crop)} · ${escapeHtml(t.run)}</button></div>`;
}

function hmbPickerControlIcon(symbol) {
  const paths = {
    original: '<rect x="2.5" y="5" width="14" height="14" rx="4"/><path d="m16.5 10 5-3v10l-5-3M7 10v1m5-1v1m-4 3q1.5 1.5 3 0"/>',
    mask: '<path d="M3 6q9-4 18 0v6q0 5-5 5c-2 0-2-2-4-2s-2 2-4 2q-5 0-5-5Z"/><path d="M6 11q1.5-3 3 0m6 0q1.5-3 3 0"/>',
    depth: '<path d="m3 8 9-5 9 5-9 5Zm0 4 9 5 9-5M3 16l9 5 9-5"/>',
    motion: '<path d="M2 8h5m-5 4h4m-3 4h4M15 4l2.2 5.3L22 12l-4.8 2.7L15 20l-2.2-5.3L8 12l4.8-2.7Z"/>',
    previous: '<path d="M5 5v14M18 5 9 12l9 7Z" fill="currentColor"/>',
    next: '<path d="M19 5v14M6 5l9 7-9 7Z" fill="currentColor"/>',
    snapshot: '<path d="M6 7l2-3h8l2 3h1a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3Z"/><circle cx="12" cy="13" r="3.5"/>',
    remove: '<path d="M4 6h16M9 6V3h6v3M6 6l1 14h10l1-14m-8 4v6m4-6v6"/>',
  };
  return `<svg class="picker-control-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths[symbol]}</svg>`;
}

function hmbPickerOutputStyleMarkup() {
  // Keep native checked/disabled state as the single source of truth on local and echoed changes.
  return `
    .hmbvp .picker-control-icon{display:block;flex:none;pointer-events:none}
    .hmbvp .picker-bottom-row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:minmax(0,1fr);gap:8px;container:picker-bottom / inline-size}
    .hmbvp .picker-bottom-row:has([data-copy-source][aria-expanded=true]){position:relative;z-index:25}
    .hmbvp .picker-bottom-row>.mask-copy{display:flex;flex-direction:column;min-width:0;padding:9px;gap:6px;justify-content:space-between;font-size:12px;color:var(--hmb-text);background:var(--hmb-panel-top);border:1px solid var(--hmb-line);border-radius:10px}
    .hmbvp .picker-bottom-row>.activity-section{min-width:0}
    @container picker-bottom (max-width:570px){
      .hmbvp .picker-bottom-row>.mask-copy{padding:6px;gap:4px}
      .hmbvp .picker-bottom-row .mask-copy-title{padding-bottom:6px;white-space:nowrap}
      .hmbvp .picker-bottom-row .mask-copy-title strong{font-size:11px;gap:4px}
      .hmbvp .picker-bottom-row .mask-copy-title span{font-size:10px;padding-inline:4px}
      .hmbvp .picker-bottom-row .mask-copy-options>label{font-size:10px;gap:3px}
      .hmbvp .picker-bottom-row .mask-copy [data-copy-targets]{gap:3px}
      .hmbvp .picker-bottom-row .mask-copy [data-copy-number]{gap:2px;font-size:11px}
      .hmbvp .picker-bottom-row .mask-copy [data-copy-excluded]{width:12px;height:12px}
      .hmbvp .picker-bottom-row .activity-section .section-head{font-size:10px;padding-inline:6px;gap:4px}
      .hmbvp .picker-bottom-row .activity-elapsed{min-width:0;white-space:nowrap}
      .hmbvp .picker-bottom-row .activity-clear{padding-inline:5px}
    }
    @container picker-bottom (max-width:475px){
      .hmbvp .picker-bottom-row .mask-copy-title svg{display:none}
    }
    .hmbvp .mask-copy-title,.hmbvp .mask-copy-options{display:flex;align-items:center;justify-content:space-between;gap:6px}
    .hmbvp .mask-copy-title{border-bottom:1px solid var(--hmb-line-soft);padding-bottom:9px}
    .hmbvp .mask-copy-title strong{display:flex;align-items:center;gap:7px;font-weight:800;font-size:14px}
    .hmbvp .mask-copy-title svg{color:#b4a4ff}
    .hmbvp .mask-copy-title span{padding:3px 8px;border-radius:6px;background:#8975ff24;color:#c4baff;font-size:11px;font-weight:700}
    .hmbvp .mask-copy-options>label:first-child{font-weight:700}
    .hmbvp .mask-copy-options>label:last-child{display:flex;align-items:center;gap:6px;color:#b9c4d9;font-size:11px}
    .hmbvp .mask-copy-options>label:has(input:checked){color:#ffc17e}
    .hmbvp .mask-copy label{cursor:pointer;margin:0}
    .hmbvp .mask-copy label:has(input:disabled){cursor:default;color:#8793a9}
    .hmbvp .mask-copy input[type=checkbox]{flex:none;appearance:auto;accent-color:#9383ff;width:14px;height:14px;margin:0;cursor:inherit}
    .hmbvp .mask-copy-source{position:relative;min-width:0}
    .hmbvp .mask-copy [data-copy-source],.hmbvp .mask-copy [data-copy-option]{position:relative;display:block;width:100%;height:32px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:left;background:#1c2435;color:#eff4ff;border:1px solid #39465d;border-radius:7px;padding:0 28px 0 10px;font-size:12px;font-weight:650;cursor:pointer}
    .hmbvp .mask-copy [data-copy-source]::after{content:"";position:absolute;right:12px;top:11px;width:6px;height:6px;border:solid #acb7cd;border-width:0 1.5px 1.5px 0;transform:rotate(45deg)}
    .hmbvp .mask-copy [data-copy-source][aria-expanded=true]::after{transform:rotate(225deg);top:14px}
    .hmbvp .mask-copy [data-copy-source]:disabled{color:#919db1;background:#151b28;cursor:default}
    .hmbvp .mask-copy [data-copy-menu]{position:absolute;bottom:calc(100% + 4px);left:0;right:0;z-index:4;border:1px solid #45516c;background:#141c2c;padding:4px;border-radius:8px}
    .hmbvp .mask-copy [data-copy-menu][hidden]{display:none}
    .hmbvp .mask-copy [data-copy-option]{background:transparent;border:0;padding:0 9px}
    .hmbvp .mask-copy [data-copy-option][aria-current=true]{color:#d8ceff;background:#8e77ff2b}
    .hmbvp .mask-copy [data-copy-option]:hover,.hmbvp .mask-copy [data-copy-option]:focus-visible{background:#303c59}
    .hmbvp .mask-copy [data-copy-number]{gap:4px;font-size:13px;font-weight:800;font-variant-numeric:tabular-nums;background:color-mix(in srgb,var(--local-shot-deep) 16%,#0d1423);border:1px solid color-mix(in srgb,var(--local-shot-accent) 48%,#263449);color:var(--local-shot-accent);cursor:pointer}
    .hmbvp .mask-copy [data-copy-number]:not([data-source-slot])::before{content:"";height:7px;width:7px;border-radius:50%;background:currentColor}
    .hmbvp .mask-copy [data-copy-number]:enabled:hover{border-color:var(--local-shot-accent)}
    .hmbvp .mask-copy [data-copy-number][aria-pressed=true]{background:var(--local-shot-accent);border-color:var(--local-shot-accent);color:#fff}
    .hmbvp .mask-copy [data-copy-number="3"][aria-pressed=true],.hmbvp .mask-copy [data-copy-number="5"][aria-pressed=true],.hmbvp .mask-copy [data-copy-number="1"][aria-pressed=true]{color:#0d1423}
    .hmbvp .mask-copy [data-copy-number]:disabled{background:#141a24;border-color:#343e4b;color:#747e90;opacity:.72;cursor:default}
    .hmbvp .mask-copy [data-copy-number][data-source-slot]:disabled{background:#211923;border-color:#73424f;color:#ffb1ba;opacity:1;cursor:not-allowed;filter:none!important}
    .hmbvp .mask-copy [data-copy-excluded]{display:block;flex:none;width:15px;height:15px;color:#ff647a}

    .hmbvp .mask-copy [data-copy-apply]{width:100%;min-height:33px;border-radius:7px;border:1px solid #a998ff;background:#7360dc;color:#fff;font-weight:800;cursor:pointer}
    .hmbvp .mask-copy [data-copy-apply]:enabled:hover{background:#846ef0}
    .hmbvp .mask-copy [data-copy-apply]:disabled{background:#26283e;color:#969fb9;border-color:#393950;cursor:default}
    .hmbvp .mask-copy :focus-visible{outline:2px solid #c1b4ff;outline-offset:1px}

    .hmbvp[data-theme] .scene-load-bar .pass-choice{
      position:relative;display:inline-flex;align-items:center;justify-content:center;
      height:27px;gap:6px;padding:0 8px;border:1px solid var(--hmb-line-soft);border-radius:9px;
      background:var(--hmb-work);color:var(--hmb-muted);font-size:11px;font-weight:650;white-space:nowrap
    }
    .hmbvp .pass-choice input{position:absolute;z-index:1;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
    .hmbvp .pass-choice input:disabled{cursor:not-allowed}
    .hmbvp .pass-choice:has(:disabled){opacity:.48}
    .hmbvp .pass-choice:has(:focus-visible){outline:2px solid var(--hmb-focus);outline-offset:1px}
    .hmbvp[data-theme] .scene-load-bar .pass-choice:has(:checked){
      color:#fff;background:var(--hmb-accent);border-color:var(--hmb-accent);
      text-shadow:0 1px 2px rgba(26,12,40,.35)
    }
    .hmbvp[data-theme] .scene-load-bar .pass-choice:has(:enabled):hover{border-color:var(--hmb-focus);color:var(--hmb-text)}
    @container (max-width: 980px){
      .hmbvp .scene-load-bar{grid-template-columns:minmax(100px,1fr) auto auto repeat(4,auto);gap:4px}
      .hmbvp .scene-load-label{display:none}
      .hmbvp[data-theme] .scene-load-bar .pass-choice{padding:0 5px;gap:4px}
    }
    @container (max-width: 820px){
      .hmbvp .scene-load-bar{height:auto;flex-basis:auto;grid-template-columns:repeat(4,minmax(0,1fr));padding:6px 10px}
      .hmbvp .scene-path-input{grid-column:span 2}
    }
    .hmbvp .viewport-panel{container:picker-preview / inline-size;font-variant-numeric:tabular-nums}
    .hmbvp[data-theme] .viewport-panel .video-seekbar{padding-inline:10px;background:var(--hmb-field)}
    .hmbvp[data-theme] .viewport-panel .video-controls{
      display:grid;grid-template-columns:minmax(0,1fr) 34px 42px 34px minmax(0,1fr);gap:5px;
      padding:3px 10px 8px;background:var(--hmb-field)
    }
    .hmbvp #frame-info-time{font:600 13px/1.2 ui-monospace,Consolas,monospace;color:var(--hmb-text);letter-spacing:.04em}
    .hmbvp .video-controls .transport-button{width:100%;height:31px;display:grid;place-items:center;border-radius:10px}
    .hmbvp[data-theme] .video-controls #video-play-toggle{background:var(--hmb-selected);color:var(--hmb-accent-2);border-color:var(--hmb-accent)}
    .hmbvp .frame-number-label{justify-self:end;margin:0;font-size:11px}
    .hmbvp .frame-number-label input{width:76px;text-align:center;font-variant-numeric:tabular-nums}
    .hmbvp[data-theme] .viewport-panel .frame-info-strip{
      display:flex;align-items:center;justify-content:space-between;flex:0 0 36px;height:36px;
      padding-inline:10px;gap:6px;white-space:nowrap;font-size:10px;font-weight:600;
      color:var(--hmb-muted);background:var(--hmb-deep);border-block:1px solid var(--hmb-line-soft)
    }
    .hmbvp .frame-info-strip>span{overflow:hidden;text-overflow:ellipsis}
    .hmbvp .frame-info-strip b{margin-left:4px;font-size:11px;color:var(--hmb-text)}
    .hmbvp .frame-info-strip .frame-resolution{display:flex;align-items:center;gap:5px;flex:none}
    .hmbvp .frame-resolution label{margin:0;cursor:pointer}
    .hmbvp .frame-resolution .setting-select{width:112px;height:26px;padding-inline:6px;font-size:11px}
    .hmbvp .frame-resolution #playblast-custom-resolution{width:90px;cursor:text}
    .hmbvp .frame-resolution:has(input:not([hidden])) select{width:82px}
    .hmbvp .viewport-panel:is([data-picker-tool-mode="crop"],[data-picker-tool-mode="concatenate"]) .frame-info-strip :is(.frame-resolution,.frame-output-format){display:none}
    .hmbvp .snapshot-toolbar>button{display:flex;align-items:center;justify-content:center;gap:6px;padding-inline:5px}
    .hmbvp .snapshot-toolbar>button span{overflow:hidden;text-overflow:ellipsis}
    .hmbvp .snapshot-toolbar .output-camera-inline{gap:5px}
    .hmbvp .snapshot-toolbar .camera-fixed,.hmbvp .snapshot-toolbar .camera-dropdown summary{padding-inline:6px;gap:4px}
    .hmbvp .snapshot-toolbar .output-camera-label{white-space:nowrap}
    .hmbvp .snapshot-toolbar .camera-menu{top:auto;bottom:33px;border-radius:8px}
    .hmbvp .camera-menu b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .hmbvp .camera-menu span{flex:none}
    .hmbvp .snapshot-toolbar .output-camera-label{
      font-size:11px;font-weight:600;color:var(--hmb-muted);padding:0
    }
    .hmbvp[data-theme] .viewport-panel :is(#create-snapshot,#run-video[data-picker-action="generate"]):enabled{
      --hmb-primary-top:#f472b6;--hmb-primary-bottom:#be185d;--hmb-primary-line:#f3a8ce;
      --hmb-glow:rgba(244,114,182,.18);--hmb-focus:#ffe4f2;color:#fff
    }
    .hmbvp[data-theme] .viewport-panel :is(#create-snapshot,#run-video[data-picker-action="generate"]):disabled{
      --hmb-primary-top:#959595;--hmb-primary-bottom:#414141;--hmb-primary-line:#b5b5b5;
      --hmb-glow:transparent;color:#ddd
    }
    .hmbvp .viewport-panel #run-video[data-picker-action="stop"]{
      background:linear-gradient(180deg,#b53b56,#86203e);border-color:#fc7692;color:white
    }
    @container picker-preview (max-width: 660px){
      .hmbvp[data-theme] .viewport-panel .frame-info-strip{gap:4px;padding-inline:6px}
      .hmbvp .frame-info-strip b{margin-left:2px}
      .hmbvp .frame-info-strip :is(.frame-resolution label,.frame-output-format span){
        position:absolute;width:1px;height:1px;clip-path:inset(50%)
      }
      .hmbvp .frame-resolution .setting-select{width:100px;padding-inline:3px}
      .hmbvp .frame-resolution:has(input:not([hidden])) select{width:74px}
      .hmbvp .frame-resolution #playblast-custom-resolution{width:78px}
    }
    @container picker-preview (max-width: 600px){
      .hmbvp .snapshot-toolbar .output-camera-label,.hmbvp .snapshot-toolbar .camera-fixed em{display:none}
      .hmbvp .snapshot-toolbar .output-camera-inline{grid-template-columns:minmax(0,1fr)}
      .hmbvp .frame-info-strip #frame-info-total-label{display:none}
    }
    @container picker-preview (max-width: 515px){
      .hmbvp .snapshot-toolbar>button .picker-control-icon{display:none}
      .hmbvp .frame-number-label input{width:62px}
      .hmbvp .frame-info-strip .frame-caption{display:none}
      .hmbvp .frame-info-strip b,.hmbvp .frame-resolution .setting-select{font-size:10px}
    }
    }`;
}

function hmbPickerToolsResizeStyleMarkup() {
  return `.hmbvp .picker-tools-panel{box-sizing:border-box;flex:0 0 var(--hmb-picker-tools-height,330px);height:var(--hmb-picker-tools-height,330px);max-height:none;min-height:0}.hmbvp .picker-tools-resize{position:relative;flex:0 0 12px;min-height:12px;height:12px;cursor:ns-resize;border-top:1px solid var(--hmb-line-soft,#344550);background:linear-gradient(90deg,transparent,var(--hmb-line-soft,#344550),transparent);touch-action:none;user-select:none}.hmbvp .picker-tools-resize:before{content:"";position:absolute;left:50%;top:4px;width:64px;height:3px;transform:translateX(-50%);border-radius:99px;background:var(--hmb-muted,#aeb9c1);opacity:.65}.hmbvp .picker-tools-resize:hover:before,.hmbvp .picker-tools-resize:focus-visible:before,.hmbvp .picker-tools-resize.is-resizing:before{background:var(--hmb-accent,#67e8f9);opacity:1}.hmbvp .picker-tools-resize[hidden]{display:none!important}.hmbvp .picker-tools-resize:focus-visible{outline:1px solid var(--hmb-accent,#67e8f9);outline-offset:-1px}.hmbvp .viewport-panel[data-picker-tool-resizing="true"]{user-select:none}`;
}

function hmbPickerToolsStyleMarkup() {
  return `${hmbPickerToolsInputStyleMarkup()}.hmbvp .picker-tools-add-source button{flex:0 0 auto;white-space:nowrap}.hmbvp .picker-tools-queue article,.hmbvp .picker-tools-crop-card{position:relative}.hmbvp .picker-tools-panel .picker-tools-input-remove{position:absolute;top:5px;right:5px;z-index:5;width:24px;min-width:24px;height:24px;padding:0;border-color:rgba(251,113,133,.55);background:rgba(76,5,25,.9);color:#ffe4e8;line-height:22px;font-size:16px}.hmbvp .picker-tools-crop-card{flex:0 0 138px;width:138px;border:1px solid var(--hmb-line-soft,#344550);border-radius:5px;overflow:hidden}.hmbvp .picker-tools-crop-card>b{display:block;padding:5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}`;
}

function hmbPickerToolsInputStyleMarkup() {
  return `${hmbPickerToolsBaseStyleMarkup()}.hmbvp .picker-tools-output{flex-direction:row;align-items:center;gap:10px;margin:10px 0}.hmbvp .picker-tools-output>.picker-tools-manual{display:flex;flex:0 0 auto;align-items:center;gap:6px;white-space:nowrap;cursor:pointer}.hmbvp .picker-tools-output>input{flex:1;min-width:0;text-overflow:ellipsis}.hmbvp .picker-tools-panel .picker-tools-manual input{width:13px;height:13px;margin:0;accent-color:var(--hmb-accent,#318b98)}.hmbvp .picker-tools-output input:disabled{opacity:.75;cursor:default}.hmbvp .picker-tools-dropzone{box-sizing:border-box;border:2px dashed color-mix(in srgb,var(--hmb-accent,#67e8f9) 45%,var(--hmb-line-soft,#344550));border-radius:8px;padding:12px;min-height:140px;align-items:flex-start;background:color-mix(in srgb,var(--hmb-accent,#67e8f9) 4%,var(--hmb-deep,#080d14))}.hmbvp .picker-tools-dropzone>p{display:flex;flex:1;min-height:112px;align-items:center;justify-content:center;flex-direction:column;gap:8px;margin:0;text-align:center;color:var(--hmb-muted,#aeb9c1);font-size:12px;pointer-events:none}.hmbvp .picker-tools-dropzone>p:before{content:"＋";display:grid;place-items:center;width:36px;height:36px;border:1px solid var(--hmb-line-soft,#344550);border-radius:8px;color:var(--hmb-accent,#67e8f9);font-size:26px}.hmbvp .picker-tools-crop-source{display:flex;gap:8px;margin:6px 0}.hmbvp .picker-tools-dropzone.is-source-drop-target{border-style:solid;border-color:var(--hmb-accent,#67e8f9);background:color-mix(in srgb,var(--hmb-accent,#67e8f9) 12%,var(--hmb-deep,#080d14))}`;
}

function hmbPickerToolsBaseStyleMarkup() {
  return `.hmbvp .picker-tools-tabs{display:flex;gap:4px;align-items:center}.hmbvp .picker-tools-tabs button{border:0;border-radius:5px;padding:5px 10px;background:transparent;color:var(--hmb-muted,#aeb9c1);cursor:pointer;font:inherit}.hmbvp .picker-tools-tabs button[aria-pressed="true"]{background:var(--hmb-accent,#318b98);color:#fff}.hmbvp .viewport-title{flex:0 0 36px}.hmbvp .viewport-title small{font-size:9px}.hmbvp .picker-tools-panel{flex:0 0 auto;max-height:330px;overflow:auto;border-top:1px solid var(--hmb-line-soft,#344550);padding:8px;background:var(--hmb-field,#101820);font-size:10px}.hmbvp .picker-tools-panel[hidden],.hmbvp .picker-tools-status[hidden],.hmbvp .picker-crop-overlay[hidden]{display:none!important}.hmbvp .picker-tools-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}.hmbvp .picker-tools-fields label,.hmbvp .picker-tools-output{display:flex;flex-direction:column;gap:4px;min-width:0}.hmbvp .picker-tools-output{margin:6px 0}.hmbvp .picker-tools-panel input,.hmbvp .picker-tools-panel select{width:100%;min-width:0;box-sizing:border-box;border:1px solid var(--hmb-line-soft,#344550);border-radius:5px;background:var(--hmb-deep,#080d14);color:inherit;height:27px;padding:3px 6px;font:inherit}.hmbvp .picker-tools-panel button,.hmbvp .picker-tools-status button{padding:5px 8px;border:1px solid var(--hmb-line-soft,#344550);border-radius:5px;background:var(--hmb-work,#18232b);color:inherit;font:inherit;cursor:pointer}.hmbvp .picker-tools-panel button:disabled,.hmbvp .picker-tools-status button:disabled{opacity:.45;cursor:default}.hmbvp .picker-tools-panel .picker-tools-run{background:var(--hmb-accent,#318b98);color:white}.hmbvp .picker-tools-row{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:4px 0}.hmbvp .picker-tools-row>span{color:var(--hmb-muted,#aeb9c1)}.hmbvp .picker-tools-row label{display:flex;gap:5px;align-items:center;min-width:110px}.hmbvp .picker-tools-row input[type=range]{width:80px}.hmbvp .picker-tools-queue{display:flex;gap:5px;overflow-x:auto;padding:5px 0;min-height:40px}.hmbvp .picker-tools-queue article{display:flex;align-items:center;gap:4px;border:1px solid var(--hmb-line-soft,#344550);border-radius:5px;padding:4px;flex:0 0 150px;cursor:grab}.hmbvp .picker-tools-queue article.is-dragging{opacity:.45}.hmbvp .picker-tools-queue article>button:first-of-type{max-width:105px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hmbvp .picker-tools-advanced{margin:6px 0}.hmbvp .picker-tools-advanced summary{cursor:pointer;padding:3px 0}.hmbvp .picker-tools-coordinates{display:flex;gap:6px;align-items:center;margin:7px 0}.hmbvp .picker-tools-coordinates label{display:flex;align-items:center;gap:3px;min-width:0;flex:1}.hmbvp .picker-tools-coordinates input{width:100%;min-width:40px}.hmbvp .picker-tools-status{flex:0 0 auto;padding:6px 8px;display:flex;align-items:center;gap:7px;flex-wrap:wrap;border-top:1px solid var(--hmb-line-soft,#344550);font-size:10px}.hmbvp .picker-tools-status [data-picker-tool-message]{flex:1;min-width:100px;overflow-wrap:anywhere}.hmbvp .picker-tools-status progress{width:80px;height:5px}.hmbvp .picker-crop-overlay{position:absolute;inset:0;z-index:4;cursor:crosshair;touch-action:none;overflow:hidden}.hmbvp .picker-crop-box{position:absolute;border:2px solid #67e8f9;box-shadow:0 0 0 2000px rgba(0,0,0,.42);pointer-events:none;box-sizing:border-box}.hmbvp .picker-crop-box:after{content:attr(data-size);position:absolute;left:0;top:0;background:rgba(0,0,0,.7);padding:3px;color:white;font-size:10px;white-space:nowrap}.hmbvp .viewport-panel[data-picker-tool-mode="crop"]>.snapshot-toolbar,.hmbvp .viewport-panel[data-picker-tool-mode="crop"]>.generate-playblast-toolbar,.hmbvp .viewport-panel[data-picker-tool-mode="concatenate"]>.snapshot-toolbar,.hmbvp .viewport-panel[data-picker-tool-mode="concatenate"]>.generate-playblast-toolbar{display:none}.hmbvp .viewport-stage{position:relative}.hmbvp .picker-tools-queue article{display:flex;flex-direction:column;align-items:stretch;gap:0;flex:0 0 138px;padding:0;overflow:hidden}.hmbvp .picker-tools-queue-thumb{position:relative;height:76px;background:linear-gradient(145deg,#213648,#0b1620);display:grid;place-items:center;touch-action:none;cursor:grab}.hmbvp .picker-tools-queue-thumb img{width:100%;height:100%;object-fit:cover;pointer-events:none}.hmbvp .picker-tools-queue-thumb b{position:absolute;top:4px;left:5px;border-radius:3px;background:#172d3b;color:#fff;padding:2px 6px}.hmbvp .picker-tools-film-glyph{font-size:30px;color:#7796ad}.hmbvp .picker-tools-drag-grip{position:absolute;bottom:3px;right:6px;font-size:18px;color:#d5e8f3}.hmbvp .picker-tools-queue-caption{display:flex;align-items:center;min-width:0;padding:4px;gap:3px}.hmbvp .picker-tools-queue-caption>button:first-child{flex:1;min-width:0;max-width:none!important;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:left;font-size:11px}.hmbvp .picker-tools-queue article.is-drop-target{border-color:#67e8f9;box-shadow:inset 0 0 0 1px #67e8f9}`;
}

export function hmbInstallPickerToolsPanelResizer(container, options = {}) {
  const q = (selector) => container.querySelector?.(selector);
  const current = () => options.currentState?.() || {};
  const listeners = [];
  let drag = null, disposed = false, observer = null, observed = null;
  const context = (state) => `${state.runtime_instance_id}:${state.active_picker_shot_uuid}:${hmbPickerToolsEntry(state).active_tool}`;
  const available = () => Number(q(".viewport-stage")?.clientHeight || 0) + Number(q("[data-picker-tools-panel]")?.offsetHeight || 0);
  const paint = (height) => {
    const panel = q("[data-picker-tools-panel]"), handle = q("[data-picker-tools-resize]");
    if (!panel || !handle) return;
    if (panel.style?.getPropertyValue?.("--hmb-picker-tools-height") !== `${height}px`) {
      panel.style?.setProperty?.("--hmb-picker-tools-height", `${height}px`);
    }
    hmbPatchPickerAttribute(handle, "aria-valuenow", String(height));
    hmbPatchPickerAttribute(handle, "aria-valuemin", "160");
    hmbPatchPickerAttribute(handle, "aria-valuemax", String(hmbPickerToolsPanelHeight(900, available())));
  };
  const close = (save = false) => {
    if (!drag) return;
    const previous = drag; drag = null;
    container.removeEventListener?.("pointermove", move, true);
    previous.handle.classList?.remove?.("is-resizing");
    q(".viewport-panel")?.removeAttribute?.("data-picker-tool-resizing");
    try { previous.handle.releasePointerCapture?.(previous.pointerId); } catch (_error) {}
    if (save && previous.context === context(current()) && previous.height !== previous.startHeight) {
      options.save?.(previous.height);
    } else paint(hmbPickerToolsPanelHeight(hmbPickerToolsEntry(current()).panel_height, available()));
  };
  const refresh = (state = current()) => {
    if (disposed) return;
    const handle = q("[data-picker-tools-resize]"), panel = q(".viewport-panel");
    if (!handle) return;
    const active = container.__hmbVideoPickerExpanded === true && hmbPickerToolsEntry(state).active_tool !== "preview";
    if (drag && (!active || drag.context !== context(state))) close(false);
    hmbPatchPickerProperty(handle, "hidden", !active);
    const label = state.language === "en" ? "Drag upward to expand tool settings" : "위로 드래그하여 도구 설정 영역 확대";
    hmbPatchPickerAttribute(handle, "aria-label", label);
    hmbPatchPickerAttribute(handle, "title", label);
    if (active && !drag) paint(hmbPickerToolsPanelHeight(hmbPickerToolsEntry(state).panel_height, available()));
    if (typeof ResizeObserver === "function" && panel && panel !== observed) {
      observer ||= new ResizeObserver(() => { if (!disposed && !drag) refresh(); });
      observer.disconnect(); observer.observe(panel); observed = panel;
    }
  };
  const listen = (target, name, fn) => {
    target?.addEventListener?.(name, fn, true);
    listeners.push(() => target?.removeEventListener?.(name, fn, true));
  };
  listen(container, "pointerdown", (event) => {
    const handle = event.target?.closest?.("[data-picker-tools-resize]");
    if (drag || !handle || handle !== q("[data-picker-tools-resize]") || handle.hidden || (event.button !== undefined && event.button !== 0)) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.();
    const panel = q("[data-picker-tools-panel]"), bounds = panel?.getBoundingClientRect?.();
    const height = Number(panel?.offsetHeight || 0) || hmbPickerToolsEntry(current()).panel_height;
    const scale = bounds?.height > 0 ? bounds.height / height : 1;
    drag = { pointerId: event.pointerId, handle, y: Number(event.clientY), height, startHeight: height, available: available(), scale: scale > .05 ? scale : 1, context: context(current()) };
    container.addEventListener?.("pointermove", move, true);
    handle.classList?.add?.("is-resizing"); q(".viewport-panel")?.setAttribute?.("data-picker-tool-resizing", "true");
    try { handle.setPointerCapture?.(event.pointerId); } catch (_error) {}
  });
  const move = (event) => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.();
    drag.height = hmbPickerToolsPanelHeight(drag.startHeight + (drag.y - Number(event.clientY)) / drag.scale, drag.available);
    // Only local layout changes while dragging. No state serialization, command,
    // fit traversal, or backend traffic until a single pointer-up commit.
    paint(drag.height);
  };
  for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) listen(container, name, (event) => {
    if (!drag || event.pointerId !== drag.pointerId) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.(); close(name === "pointerup");
  });
  listen(container, "keydown", (event) => {
    if (!event.target?.hasAttribute?.("data-picker-tools-resize") || event.target !== q("[data-picker-tools-resize]") || event.target.hidden) return;
    if (!["ArrowUp", "ArrowDown", "Home"].includes(event.key)) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.();
    const previous = Number(event.target.getAttribute?.("aria-valuenow")) || 330;
    options.save?.(hmbPickerToolsPanelHeight(event.key === "Home" ? 330 : previous + (event.key === "ArrowUp" ? 24 : -24), available()));
  });
  listen(container.ownerDocument?.defaultView, "blur", () => close(false));
  listen(container.ownerDocument, "visibilitychange", () => { if (container.ownerDocument.visibilityState === "hidden") close(false); });
  return { refresh, cleanup() { close(false); disposed = true; listeners.forEach((remove) => remove()); observer?.disconnect?.(); } };
}

export function hmbInstallPickerVideoTools(container, options = {}) {
  const current = () => options.currentState?.() || {};
  const q = (selector) => container.querySelector?.(selector);
  const listeners = [];
  let disposed = false, renderKey = "", lastContext = "", dragIndex = -1, cropDrag = null, queueDrag = null, localError = "", sourceDrag = "";
  let resizeObserver = null, observedStage = null;
  const panelResizer = hmbInstallPickerToolsPanelResizer(container, {
    currentState: current,
    save: (height) => update((tools) => { tools.panel_height = height; }),
  });
  const releaseSourceDrag = () => {
    sourceDrag = "";
    delete container.__hmbPickerToolsSourceDrag;
    // A successful drop can replace the palette DOM before dragend fires.
    // Suppress only this task's generated click, never later Loader clicks.
    setTimeout(() => { if (!sourceDrag) delete container.__hmbSuppressVideoSelectionClick; }, 0);
  };
  const listen = (target, event, fn, capture = false) => {
    target?.addEventListener?.(event, fn, capture);
    listeners.push(() => target?.removeEventListener?.(event, fn, capture));
  };
  const pause = () => {
    const media = q("#picker-video");
    hmbCancelVideoPickerPendingPreviewStart(container);
    hmbCancelVideoPickerPlaybackIntent(container, media);
    hmbPauseVideoPickerWithDebt(media);
    delete container.__hmbAutoplayVideoUid;
  };
  const sourceDimensions = (state = current()) => {
    const media = q("#picker-video"), tools = hmbPickerToolsEntry(state);
    const asset = hmbPickerToolsAssets(state).find((item) => clean(item.video_uid) === tools.crop.source_uid);
    const expected = videoSourceUrl(clean(asset?.video_url) || tools.crop.input);
    const sameSource = !!expected && clean(media?.getAttribute?.("src")) === expected;
    return { width: Number(asset?.width || asset?.output_width || (sameSource ? media?.videoWidth : 0) || 0), height: Number(asset?.height || asset?.output_height || (sameSource ? media?.videoHeight : 0) || 0) };
  };
  const geometry = () => {
    const media = q("#picker-video"), size = sourceDimensions();
    return media && !media.hidden ? hmbPickerCropContainGeometry(media.getBoundingClientRect?.(), size.width, size.height) : null;
  };
  const paintCrop = (draft = null) => {
    const state = current(), tools = hmbPickerToolsEntry(state), media = q("#picker-video"), overlay = q("[data-picker-crop-overlay]");
    if (!overlay) return;
    const override = hmbPickerToolsOverride(state, container);
    const enabled = container.__hmbVideoPickerExpanded === true && tools.active_tool === "crop" && override?.crop === true && !!media && !media.hidden;
    hmbPatchPickerProperty(overlay, "hidden", !enabled || (!media.paused && !cropDrag));
    if (media?.style) {
      hmbPatchPickerProperty(media.style, "transform", enabled && tools.crop.zoom !== 1 ? `scale(${tools.crop.zoom})` : "");
      hmbPatchPickerProperty(media.style, "transformOrigin", "center center");
    }
    if (!enabled) return;
    const g = geometry(), stage = q(".viewport-stage"), bounds = stage?.getBoundingClientRect?.(), box = q("[data-picker-crop-box]");
    const size = sourceDimensions(), rect = draft || hmbPickerCropRectangle(tools.crop, size.width, size.height);
    if (!g || !bounds || !box || !rect) { hmbPatchPickerProperty(overlay, "hidden", true); return; }
    const canvasScaleX = bounds.width / (stage.clientWidth || bounds.width);
    const canvasScaleY = bounds.height / (stage.clientHeight || bounds.height);
    Object.assign(box.style, {
      left: `${(g.left + rect.x * g.scale - bounds.left) / canvasScaleX}px`,
      top: `${(g.top + rect.y * g.scale - bounds.top) / canvasScaleY}px`,
      width: `${rect.width * g.scale / canvasScaleX}px`, height: `${rect.height * g.scale / canvasScaleY}px`,
    });
    hmbPatchPickerAttribute(box, "data-size", `${rect.width} × ${rect.height} · ${rect.x}, ${rect.y}`);
  };
  const refresh = (state = current(), { mediaOnly = false, workspaceState, cardsState } = {}) => {
    if (disposed) return;
    hmbPatchPickerOutputLength(container, state);
    if (mediaOnly) { paintCrop(); return; }
    panelResizer.refresh(state);
    const panel = q("[data-picker-tools-panel]"), t = hmbPickerToolsLabels(state), tools = hmbPickerToolsEntry(state);
    if (!panel || container.__hmbVideoPickerExpanded !== true) { if (sourceDrag) releaseSourceDrag(); return; }
    const stage = q(".viewport-stage");
    if (typeof ResizeObserver === "function" && stage && observedStage !== stage) {
      resizeObserver ||= new ResizeObserver(() => paintCrop());
      resizeObserver.disconnect(); resizeObserver.observe(stage); observedStage = stage;
    }
    const context = `${state.active_picker_shot_uuid}:${tools.active_tool}:${tools.crop.source_uid}`;
    const contextChanged = lastContext !== context;
    if (lastContext && contextChanged) { releaseToolPointer(); releaseSourceDrag(); }
    if (contextChanged && tools.active_tool === "crop") pause();
    // These references are valid only for this synchronous refresh. A direct
    // tool click or an incomplete prior patch must update its own surfaces.
    if (contextChanged && workspaceState !== state) {
      hmbPatchVideoPickerShotWorkspace(container, state, TEXT[state.language] || TEXT.ko,
        options.workspaceLocked?.(state), options.mediaLocked?.(state));
    }
    const cardsPatched = cardsState === state || (contextChanged &&
      hmbReconcileVideoPickerCards(container, state, TEXT[state.language] || TEXT.ko, options.mediaLocked?.(state)));
    lastContext = context;
    hmbPatchPickerAttribute(q(".viewport-panel"), "data-picker-tool-mode", tools.active_tool);
    for (const selector of ["#snapshot-prev", "#snapshot-next"]) {
      const button = q(selector);
      hmbPatchPickerProperty(button, "hidden", tools.active_tool !== "preview");
    }
    for (const tab of container.querySelectorAll?.("[data-picker-tool-tab]") || []) {
      const key = tab.getAttribute("data-picker-tool-tab");
      hmbPatchPickerLabel(tab, t[key]);
      hmbPatchPickerAttribute(tab, "aria-pressed", String(tools.active_tool === key));
    }
    const visibleSettings = tools.active_tool === "crop" ? { ...tools.crop, zoom: 1 } : { ...tools.concatenate };
    // Committing the path on blur must not replace the Run button underneath
    // the user's pointer. Patch this value in place instead of remounting it.
    delete visibleSettings.output_path;
    const sourceShotOrder = tools.active_tool === "concatenate" ? state.picker_shots?.map((shot) => shot.workspace_uuid) : null;
    const key = JSON.stringify([state.active_picker_shot_uuid, state.language, tools.active_tool, visibleSettings, state.video_tools_default_output_directory, state.scene_path, state.scene_request_path, sourceShotOrder, hmbPickerToolsAssets(state).map((v) => [v.video_uid, v.label, hmbVideoAssetPath(v), v.thumbnail_url, v.tool_source_shot, v.tool_source_label])]);
    hmbPatchPickerProperty(panel, "hidden", tools.active_tool === "preview");
    if (renderKey !== key) {
      const focused = panel.ownerDocument?.activeElement;
      const focusedField = focused?.getAttribute?.("data-picker-tool-field");
      const advanceOpen = !!panel.querySelector?.("details")?.open;
      const selectedSource = contextChanged ? "" : panel.querySelector?.("[data-picker-concatenate-source]")?.value;
      if (sourceDrag) releaseSourceDrag();
      panel.innerHTML = hmbPickerToolsMarkup(state);
      if (advanceOpen && panel.querySelector("details")) panel.querySelector("details").open = true;
      if (focusedField) panel.querySelector(`[data-picker-tool-field="${focusedField}"]`)?.focus?.({ preventScroll: true });
      if (selectedSource) {
        const source = panel.querySelector?.("[data-picker-concatenate-source]");
        const add = panel.querySelector?.("[data-picker-tool-action='append_concatenate_source']");
        if (source && add) {
          source.value = selectedSource;
          add.disabled = source.disabled || !source.value;
          if (focused?.hasAttribute?.("data-picker-concatenate-source")) source.focus?.({ preventScroll: true });
          if (focused?.getAttribute?.("data-picker-tool-action") === "append_concatenate_source") add.focus?.({ preventScroll: true });
        }
      }
      const zoom = panel.querySelector?.("[data-picker-tool-zoom]");
      if (zoom) zoom.value = String(tools.crop.zoom);
      hmbMarkPickerDynamicControls(panel);
      renderKey = key;
    }
    const outputInput = panel.querySelector?.(`[data-picker-tool-field="${tools.active_tool}.output_path"]`);
    if (outputInput && panel.ownerDocument?.activeElement !== outputInput) {
      const outputValue = tools[tools.active_tool]?.manual_output_enabled ? tools[tools.active_tool].output_path : hmbPickerToolOutputDirectory(state, tools.active_tool);
      if (outputInput.value !== outputValue) outputInput.value = outputValue;
    }
    const destinationLabel = panel.querySelector?.("[data-picker-tool-destination]");
    if (destinationLabel) {
      const destination = hmbPickerConcatenateResultShot(state);
      hmbPatchPickerLabel(destinationLabel, destination ? `${state.language === "en" ? "Add result to" : "결과 추가"}: ${destination.name}` : "");
    }
    const status = state.video_tools_status || {}, owner = clean(status.picker_shot_uuid);
    const own = !owner || owner === state.active_picker_shot_uuid;
    const running = status.status === "running";
    const resultPath = own ? clean(state.video_tools_output || status.output?.output_path || status.output?.path) : "";
    const statusRoot = q("[data-picker-tools-status]");
    if (statusRoot) {
      hmbPatchPickerProperty(statusRoot, "hidden", tools.active_tool === "preview" && !running && !resultPath && !localError && !status.error);
      const ownerShot = (state.picker_shots || []).find((shot) => shot.workspace_uuid === owner);
      const prefix = !own ? `${ownerShot?.name || "Shot"} · ` : "";
      const message = localError || status.error || `${prefix}${t[status.status] || t.idle}${running ? ` ${Math.round(Math.max(0, Math.min(1, Number(status.progress) || 0)) * 100)}%` : ""}`;
      const label = statusRoot.querySelector("[data-picker-tool-message]");
      if (label) {
        const failed = localError || status.error || status.status === "failed";
        hmbPatchPickerProperty(label, "title", failed ? message : "");
        hmbPatchPickerLabel(label, failed && !/[가-힣]/.test(message)
          ? "영상 편집에 실패했습니다. 원본 영상과 출력 위치를 확인하세요." : message);
      }
      const progress = statusRoot.querySelector("progress");
      hmbPatchPickerProperty(progress, "hidden", !running);
      hmbPatchPickerProperty(progress, "value", Number(status.progress) || 0);
      const capturedResultShot = (state.picker_shots || []).find((shot) => shot.workspace_uuid === status.result_picker_shot_uuid);
      const addLabel = capturedResultShot ? (state.language === "en" ? `Add to ${capturedResultShot.name}` : `${capturedResultShot.name}에 추가`) : t.add;
      for (const [action, visible, text] of [["cancel", running, t.cancel], ["result", !!resultPath, t.result], ["add_result", !!resultPath, addLabel]]) {
        const button = statusRoot.querySelector(`[data-picker-tool-action="${action}"]`);
        hmbPatchPickerProperty(button, "hidden", !visible);
        hmbPatchPickerLabel(button, text);
        hmbPatchPickerProperty(button, "disabled", action === "add_result" && running);
        hmbPatchPickerProperty(button, "title", action === "add_result" ? t.selectHint : text);
      }
    }
    for (const button of panel.querySelectorAll?.("[data-picker-tool-action='concatenate'],[data-picker-tool-action='crop']") || []) {
      hmbPatchPickerProperty(button, "disabled", running || (button.getAttribute("data-picker-tool-action") === "crop" ? !tools.crop.input : tools.concatenate.inputs.length < 2));
    }
    // Reconciliation already set drag ownership with the live lock. Otherwise
    // only preview reordering needs to inspect the selected catalog, once.
    if (!cardsPatched) {
      const toolDrag = tools.active_tool !== "preview";
      let canReorder;
      for (const card of container.querySelectorAll?.(".video-asset-card[data-video-uid]") || []) {
        const selected = card.hasAttribute?.("data-selected-video-uid");
        if (!toolDrag && selected && canReorder === undefined) {
          canReorder = !options.mediaLocked?.(state) && !pickerShotStatus(state, hmbActivePickerWorkspace(state))
            && hmbSelectedVideoAssets(state).length > 1;
        }
        hmbPatchPickerAttribute(card, "draggable", toolDrag || (selected && canReorder) ? "true" : "false");
      }
    }
    const dropStage = q(".viewport-stage");
    if (tools.active_tool === "crop") hmbPatchPickerAttribute(dropStage, "data-picker-tool-drop", "crop");
    else if (dropStage?.hasAttribute?.("data-picker-tool-drop")) dropStage.removeAttribute?.("data-picker-tool-drop");
    paintCrop();
  };
  const publish = (next, patchMedia = false) => {
    localError = "";
    const result = options.commit?.(next, { suppressMatchingEcho: true });
    const state = result?.state || next;
    if (patchMedia) options.patchPreview?.(state);
    refresh(state);
    options.fit?.();
    return state;
  };
  const update = (mutate, patchMedia = false) => publish(hmbUpdatePickerVideoTools(current(), mutate), patchMedia);
  const selectCrop = (tools, uid, state) => {
    const output = { output_path: tools.crop.output_path, manual_output_enabled: tools.crop.manual_output_enabled };
    if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
    const asset = hmbPickerToolsAssets(state).find((item) => clean(item.video_uid) === clean(uid));
    tools.crop = hmbNormalizePickerToolCrop(tools.crop_by_source[uid]);
    Object.assign(tools.crop, output);
    tools.crop.source_uid = asset ? clean(uid) : "";
    tools.crop.input = asset ? hmbPickerToolLocalPath(asset) : "";
    if (asset && (!tools.crop.custom_width || !tools.crop.custom_height)) {
      const player = q("#picker-video");
      const sameSource = clean(player?.getAttribute?.("src")) === videoSourceUrl(clean(asset.video_url) || tools.crop.input);
      tools.crop.custom_width = hmbToolEven(asset.width || asset.output_width || asset.frame_metadata?.width || (sameSource ? player?.videoWidth : 0));
      tools.crop.custom_height = hmbToolEven(asset.height || asset.output_height || asset.frame_metadata?.height || (sameSource ? player?.videoHeight : 0));
      if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
    }
  };
  const clearOverride = () => { delete container.__hmbPickerToolsPreview; };
  const previewPath = (path, asset = null, result = false) => {
    pause();
    const state = current(), tools = hmbPickerToolsEntry(state);
    container.__hmbPickerToolsPreview = { picker_shot_uuid: state.active_picker_shot_uuid, active_tool: tools.active_tool, uid: result ? `tool-result:${state.video_tools_status?.job_id || path}` : `tool-queue:${path}`, path: clean(asset?.video_url) || path, asset, result };
    options.patchPreview?.(state);
    refresh(state);
  };
  const deliver = (op, settings = {}, capturedShot = "") => {
    const state = current(), t = hmbPickerToolsLabels(state);
    const shot = capturedShot || (op === "cancel" ? clean(state.video_tools_status?.picker_shot_uuid) || state.active_picker_shot_uuid : state.active_picker_shot_uuid);
    const delivery = options.dispatch?.("video_tools", { op, picker_shot_uuid: shot, settings });
    if (!delivery?.delivered) localError = t.error;
    delivery?.deliveryPromise?.then?.((result) => { if (result?.ok === false && !disposed) { localError = clean(result.error?.message) || t.error; refresh(); } });
    refresh();
  };
  const onClick = (event) => {
    const target = event.target?.closest?.("[data-picker-tool-tab],[data-picker-tool-action],[data-picker-tool-remove],[data-picker-tool-preview],[data-play-video-uid]");
    if (!target || container.__hmbVideoPickerExpanded !== true) return;
    if (target.hasAttribute("data-play-video-uid")) {
      if (hmbPickerToolsSourceBrowseEnabled(container, current())) {
        event.preventDefault?.(); event.stopPropagation?.(); event.stopImmediatePropagation?.();
        const state = current(), tools = hmbPickerToolsEntry(state);
        const uid = clean(target.getAttribute("data-play-video-uid"));
        const asset = hmbPickerToolsAssets(state).find((item) => clean(item.video_uid) === uid);
        if (!asset) return;
        const media = q("#picker-video"), previous = container.__hmbPickerToolsPreview;
        if (previous?.source_preview && previous.asset?.video_uid === uid && media && (
          !media.paused || hmbVideoPickerPlaybackIntentMatches(container, media, previous.uid)
        )) {
          pause();
          hmbSyncVideoPickerPlayButtonState(container, "", false, TEXT[state.language] || TEXT.ko);
          return;
        }
        pause();
        container.__hmbPickerToolsPreview = { picker_shot_uuid: state.active_picker_shot_uuid,
          active_tool: tools.active_tool, uid: `tool-source:${uid}`, source_preview: true,
          path: clean(asset.video_url) || hmbPickerToolLocalPath(asset), asset };
        options.patchPreview?.(state);
        refresh(state);
        const player = q("#picker-video");
        const preview = hmbVideoPickerPreviewDescriptor(state, container);
        if (!player || preview.kind !== "video") return;
        const pauseDebt = Math.max(0, Number(hmbVideoPickerSourceSwapPauseMarker(player)?.pauseDebt || 0));
        if (pauseDebt > 0) hmbClearVideoPickerSourceSwapPauseMarker(player);
        const intent = hmbBeginVideoPickerPlaybackIntent(container, player, preview.videoUid, "viewport", { ignoreNextPause: pauseDebt });
        hmbSyncVideoPickerPlayButtonState(container, preview.videoUid, true, TEXT[state.language] || TEXT.ko);
        const playing = player.play?.();
        playing?.catch?.((error) => {
          if (disposed || !hmbVideoPickerPlaybackIntentMatches(container, player, intent)) return;
          hmbCancelVideoPickerPlaybackIntent(container, player);
          hmbSyncVideoPickerPlayButtonState(container, "", false, TEXT[state.language] || TEXT.ko);
          localError = clean(error?.message); refresh();
        });
        return;
      }
      // Explicit Loader playback returns ownership to the normal preview.
      // Selection buttons do not enter this branch.
      if (hmbPickerToolsEntry(current()).active_tool !== "preview" || container.__hmbPickerToolsPreview) {
        clearOverride(); update((tools) => { tools.active_tool = "preview"; });
      }
      return;
    }
    if (target.disabled) return;
    event.preventDefault?.(); event.stopPropagation?.();
    const mode = target.getAttribute("data-picker-tool-tab");
    if (mode) {
      clearOverride();
      // Publish the new mode before a media pause/source swap can dispatch a
      // synchronous event. refresh() pauses on entry to Crop using that mode.
      const wasCrop = hmbPickerToolsEntry(current()).active_tool === "crop";
      update((tools) => {
        tools.active_tool = mode;
      }, true);
      // Re-clicking the already active Crop tab keeps its previous pause
      // behavior; no context transition runs refresh()'s entry pause.
      if (mode === "crop" && wasCrop) pause();
      return;
    }
    const state = current(), tools = hmbPickerToolsEntry(state);
    if (target.hasAttribute("data-picker-tool-remove")) {
      const index = Number(target.getAttribute("data-picker-tool-remove"));
      clearOverride(); pause();
      publish(hmbRemovePickerToolInput(state, "concatenate", index), true);
      return;
    }
    if (target.hasAttribute("data-picker-tool-preview")) {
      const path = tools.concatenate.inputs[Number(target.getAttribute("data-picker-tool-preview"))];
      const uid = tools.concatenate.input_uids[Number(target.getAttribute("data-picker-tool-preview"))];
      if (path) previewPath(path, hmbPickerToolsAssets(state).find((v) => uid ? v.video_uid === uid : hmbPickerToolLocalPath(v) === path));
      return;
    }
    const action = target.getAttribute("data-picker-tool-action");
    if (action === "append_concatenate_source") {
      const uid = clean(q("[data-picker-concatenate-source]")?.value);
      if (uid && tools.active_tool === "concatenate" && tools.concatenate.inputs.length < 50) {
        const next = hmbApplyPickerToolSource(state, uid, "concatenate");
        if (next !== state) publish(next, true);
      }
    } else if (action === "clear_crop") { clearOverride(); pause(); publish(hmbRemovePickerToolInput(state, "crop"), true); }
    else if (action === "reset") {
      const size = sourceDimensions();
      update((next) => {
        Object.assign(next.crop, { crop_size: "Custom", crop_position: "Custom", custom_left: 0, custom_top: 0, custom_width: hmbToolEven(size.width), custom_height: hmbToolEven(size.height), zoom: 1 });
        if (next.crop.source_uid) next.crop_by_source[next.crop.source_uid] = { ...next.crop };
      });
    } else if (action === "concatenate") {
      const settings = hmbCapturePickerToolSettings(state, action, q("[data-picker-tools-panel]"));
      if (JSON.stringify(settings) !== JSON.stringify(tools.concatenate)) update((next) => { Object.assign(next.concatenate, settings); });
      deliver(action, settings, state.active_picker_shot_uuid);
    }
    else if (action === "crop") {
      const captured = hmbCapturePickerToolSettings(state, action, q("[data-picker-tools-panel]"));
      const size = sourceDimensions(), rect = hmbPickerCropRectangle(captured, size.width, size.height);
      if (!rect) { localError = hmbPickerToolsLabels(state).unavailable; refresh(); return; }
      const settings = { ...captured, crop_size: "Custom", crop_position: "Custom", custom_left: rect.x, custom_top: rect.y, custom_width: rect.width, custom_height: rect.height };
      if (JSON.stringify(settings) !== JSON.stringify(tools.crop)) update((next) => { Object.assign(next.crop, settings); if (next.crop.source_uid) next.crop_by_source[next.crop.source_uid] = { ...next.crop }; });
      delete settings.zoom;
      deliver(action, settings, state.active_picker_shot_uuid);
    } else if (action === "result") {
      const status = state.video_tools_status || {}, metadata = status.metadata || status.output?.metadata || {};
      const path = clean(state.video_tools_output_url || status.output?.browser_url || state.video_tools_output);
      if (path) previewPath(path, { ...metadata, frame_metadata: { start_frame: 0, end_frame: Math.max(0, Math.round((metadata.duration || 0) * (metadata.frame_rate || 24)) - 1), frame_count: Math.max(1, Math.round((metadata.duration || 0) * (metadata.frame_rate || 24))), fps: metadata.frame_rate || 24 } }, true);
    } else if (["cancel", "add_result"].includes(action)) deliver(action);
  };
  listen(container, "click", onClick, true);
  listen(container, "change", (event) => {
    const target = event.target;
    if (container.__hmbVideoPickerExpanded !== true) return;
    if (target?.hasAttribute?.("data-picker-concatenate-source")) {
      const add = q("[data-picker-tool-action='append_concatenate_source']");
      if (add) add.disabled = target.disabled || !clean(target.value);
      return;
    }
    if (target?.hasAttribute?.("data-picker-tool-source")) {
      pause(); clearOverride();
      const state = current(); update((tools) => selectCrop(tools, target.value, state), true);
      return;
    }
    const field = target?.getAttribute?.("data-picker-tool-field");
    if (!field) return;
    const [kind, key] = field.split(".");
    if (key === "output_path" && !hmbPickerToolsEntry(current())[kind]?.manual_output_enabled) return;
    update((tools) => {
      tools[kind][key] = key === "manual_output_enabled" ? target.checked === true : key.startsWith("custom_") ? hmbToolEven(target.value) : clean(target.value);
      if (kind === "crop") {
        if (["custom_width", "custom_height"].includes(key)) tools.crop.crop_size = "Custom";
        if (["custom_left", "custom_top"].includes(key)) tools.crop.crop_position = "Custom";
        const size = sourceDimensions(), rect = hmbPickerCropRectangle(tools.crop, size.width, size.height);
        if (rect) Object.assign(tools.crop, { custom_width: rect.width, custom_height: rect.height, custom_left: rect.x, custom_top: rect.y });
        if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
      } else if (key === "output_format") {
        tools.concatenate.output_path = tools.concatenate.output_path.replace(/\.(mp4|mov|mkv|webm)$/i, `.${target.value}`);
        if (target.value === "webm") { tools.concatenate.video_codec = "libvpx-vp9"; tools.concatenate.audio_codec = "libopus"; }
        else if (tools.concatenate.video_codec === "libvpx-vp9") { tools.concatenate.video_codec = "libx264"; tools.concatenate.audio_codec = "aac"; }
      }
    });
  }, true);
  listen(container, "input", (event) => {
    if (!event.target?.hasAttribute?.("data-picker-tool-zoom")) return;
    update((tools) => { tools.crop.zoom = Math.max(1, Math.min(3, Number(event.target.value))); if (tools.crop.source_uid) tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop }; });
  }, true);
  listen(container, "dragstart", (event) => {
    if (container.__hmbVideoPickerExpanded !== true || hmbPickerToolsEntry(current()).active_tool === "preview") return;
    const source = event.target?.closest?.("[data-picker-tool-source-uid]");
    const loader = event.target?.closest?.(".video-asset-card[data-video-uid]");
    const uid = clean(source?.getAttribute?.("data-picker-tool-source-uid") || loader?.getAttribute?.("data-video-uid"));
    if (uid) {
      sourceDrag = uid; container.__hmbPickerToolsSourceDrag = uid;
      container.__hmbSuppressVideoSelectionClick = true;
      event.dataTransfer?.setData?.("application/x-hmb-picker-tool-source", uid);
      if (event.dataTransfer) event.dataTransfer.effectAllowed = "copyMove";
      // Exclusive copy ownership: the Loader reorder controller must not
      // change this native operation when several Loader cards are selected.
      event.stopImmediatePropagation?.();
      return;
    }
    const card = event.target?.closest?.("[data-picker-tool-queue]");
    if (!card) return;
    event.stopImmediatePropagation?.(); dragIndex = Number(card.getAttribute("data-picker-tool-queue"));
    card.classList.add("is-dragging");
    event.dataTransfer?.setData?.("application/x-hmb-video-tools", String(dragIndex));
    if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
  }, true);
  listen(container, "dragover", (event) => {
    const drop = event.target?.closest?.("[data-picker-tool-drop]");
    if (drop && sourceDrag) {
      event.preventDefault?.(); event.stopImmediatePropagation?.();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      drop.classList?.add?.("is-source-drop-target");
      return;
    }
    if (dragIndex < 0 || !event.target?.closest?.("[data-picker-tool-queue]")) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.(); if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
  }, true);
  listen(container, "drop", (event) => {
    const drop = event.target?.closest?.("[data-picker-tool-drop]");
    const sourceUid = sourceDrag || clean(event.dataTransfer?.getData?.("application/x-hmb-picker-tool-source"));
    if (drop && sourceUid) {
      event.preventDefault?.(); event.stopImmediatePropagation?.();
      const tool = clean(drop.getAttribute("data-picker-tool-drop"));
      const beforeCard = event.target?.closest?.("[data-picker-tool-queue]");
      const index = beforeCard ? Number(beforeCard.getAttribute("data-picker-tool-queue")) : -1;
      releaseSourceDrag();
      delete container.__hmbVideoDragSession; delete container.__hmbDraggedVideoUid;
      hmbClearVideoAssetDropTargets(container);
      drop.classList?.remove?.("is-source-drop-target");
      if (tool === "crop") { pause(); clearOverride(); }
      publish(hmbApplyPickerToolSource(current(), sourceUid, tool, index), true);
      return;
    }
    const card = event.target?.closest?.("[data-picker-tool-queue]");
    if (!card || dragIndex < 0) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.();
    const from = dragIndex; dragIndex = -1; publish(hmbMovePickerToolQueue(current(), from, Number(card.getAttribute("data-picker-tool-queue"))), true);
  }, true);
  listen(container, "dragend", () => { releaseSourceDrag(); dragIndex = -1; for (const card of container.querySelectorAll?.("[data-picker-tool-queue].is-dragging") || []) card.classList.remove("is-dragging"); for (const drop of container.querySelectorAll?.("[data-picker-tool-drop]") || []) drop.classList?.remove?.("is-source-drop-target"); }, true);
  const releaseToolPointer = () => {
    const drag = queueDrag || cropDrag;
    if (!drag) return;
    if (queueDrag) {
      for (const card of container.querySelectorAll?.("[data-picker-tool-queue]") || []) card.classList.remove("is-dragging", "is-drop-target");
    }
    queueDrag = cropDrag = null;
    container.removeEventListener?.("pointermove", moveToolPointer, true);
    container.ownerDocument?.defaultView?.removeEventListener?.("blur", cancelToolPointer);
    try { drag.handle.releasePointerCapture?.(drag.pointerId); } catch (_error) {}
  };
  const cancelToolPointer = () => {
    const repaint = !!cropDrag;
    releaseToolPointer();
    if (repaint) paintCrop();
  };
  const captureToolPointer = (drag) => {
    container.addEventListener?.("pointermove", moveToolPointer, true);
    container.ownerDocument?.defaultView?.addEventListener?.("blur", cancelToolPointer);
    try { drag.handle.setPointerCapture?.(drag.pointerId); } catch (_error) {}
  };
  listen(container, "pointerdown", (event) => {
    if (queueDrag || cropDrag) return;
    const queueThumb = event.target?.closest?.("[data-picker-tool-drag]");
    if (queueThumb && event.button === 0) {
      event.preventDefault?.(); event.stopImmediatePropagation?.();
      queueDrag = { handle: queueThumb, pointerId: event.pointerId, from: Number(queueThumb.getAttribute("data-picker-tool-drag")), x: event.clientX, y: event.clientY, moved: false, shot: current().active_picker_shot_uuid };
      captureToolPointer(queueDrag);
      return;
    }
    const overlay = event.target?.closest?.("[data-picker-crop-overlay]");
    if (!overlay || overlay.hidden || event.button !== 0) return;
    const g = geometry();
    if (!g || event.clientX < g.left || event.clientY < g.top || event.clientX > g.left + g.width || event.clientY > g.top + g.height) return;
    event.preventDefault?.(); event.stopImmediatePropagation?.(); pause();
    const state = current(); cropDrag = { handle: overlay, pointerId: event.pointerId, start: { x: event.clientX, y: event.clientY }, geometry: g, shot: state.active_picker_shot_uuid, source: hmbPickerToolsEntry(state).crop.source_uid };
    captureToolPointer(cropDrag);
  }, true);
  const queueCardAt = (event) => {
    // Pointer capture keeps delivering events here even over a different Picker.
    const card = container.ownerDocument?.elementFromPoint?.(event.clientX, event.clientY)?.closest?.("[data-picker-tool-queue]");
    return card && container.contains?.(card) !== false ? card : null;
  };
  const moveToolPointer = (event) => {
    if (queueDrag && event.pointerId === queueDrag.pointerId) {
      event.preventDefault?.(); event.stopPropagation?.();
      queueDrag.moved ||= Math.hypot(event.clientX - queueDrag.x, event.clientY - queueDrag.y) > 5;
      const underPointer = queueCardAt(event);
      for (const card of container.querySelectorAll?.("[data-picker-tool-queue]") || []) {
        card.classList.toggle("is-dragging", queueDrag.moved && Number(card.getAttribute("data-picker-tool-queue")) === queueDrag.from);
        card.classList.toggle("is-drop-target", queueDrag.moved && card === underPointer);
      }
      return;
    }
    if (!cropDrag || event.pointerId !== cropDrag.pointerId) return;
    event.preventDefault?.(); event.stopPropagation?.();
    cropDrag.end = { x: event.clientX, y: event.clientY };
    paintCrop(hmbPickerCropDragRectangle(cropDrag.start, cropDrag.end, cropDrag.geometry));
  };
  const endCrop = (event, cancelled = false) => {
    if (queueDrag && event.pointerId === queueDrag.pointerId) {
      const drag = queueDrag;
      event.preventDefault?.(); event.stopPropagation?.();
      const target = !cancelled && drag.moved ? queueCardAt(event) : null;
      releaseToolPointer();
      const to = target ? Number(target.getAttribute("data-picker-tool-queue")) : -1;
      if (to >= 0 && to !== drag.from && drag.shot === current().active_picker_shot_uuid) publish(hmbMovePickerToolQueue(current(), drag.from, to), true);
      return;
    }
    if (!cropDrag || event.pointerId !== cropDrag.pointerId) return;
    const drag = cropDrag;
    event.preventDefault?.(); event.stopPropagation?.();
    releaseToolPointer();
    if (cancelled || !drag.end || drag.shot !== current().active_picker_shot_uuid || drag.source !== hmbPickerToolsEntry(current()).crop.source_uid || Math.hypot(drag.end.x - drag.start.x, drag.end.y - drag.start.y) < 3) { paintCrop(); return; }
    const rect = hmbPickerCropDragRectangle(drag.start, drag.end, drag.geometry);
    update((tools) => {
      Object.assign(tools.crop, { crop_size: "Custom", crop_position: "Custom", custom_left: rect.x, custom_top: rect.y, custom_width: rect.width, custom_height: rect.height });
      tools.crop_by_source[tools.crop.source_uid] = { ...tools.crop };
    });
  };
  listen(container, "pointerup", (event) => endCrop(event), true);
  listen(container, "pointercancel", (event) => endCrop(event, true), true);
  listen(container, "lostpointercapture", (event) => {
    if (event.target === (queueDrag || cropDrag)?.handle) endCrop(event, true);
  }, true);
  for (const event of ["loadedmetadata", "pause", "play"]) listen(container, event, (e) => {
    if (e.target?.id !== "picker-video") return;
    const tools = hmbPickerToolsEntry(current());
    if (event === "loadedmetadata" && tools.active_tool === "crop" && hmbPickerToolsOverride(current(), container)?.crop && (!tools.crop.custom_width || !tools.crop.custom_height) && e.target.videoWidth > 0 && e.target.videoHeight > 0) {
      update((next) => {
        next.crop.custom_width = hmbToolEven(e.target.videoWidth);
        next.crop.custom_height = hmbToolEven(e.target.videoHeight);
        next.crop_by_source[next.crop.source_uid] = { ...next.crop };
      });
    }
    paintCrop();
  }, true);
  const controller = { refresh, cleanup() { disposed = true; panelResizer.cleanup(); releaseToolPointer(); releaseSourceDrag(); listeners.forEach((remove) => remove()); resizeObserver?.disconnect?.(); const media = q("#picker-video"); if (media?.style) media.style.transform = ""; if (container.__hmbPickerToolsController === controller) delete container.__hmbPickerToolsController; clearOverride(); } };
  container.__hmbPickerToolsController = controller;
  refresh();
  return controller;
}

function normalize(value) {
  let source = {};
  if (value && typeof value === "object") source = value;
  else if (typeof value === "string") {
    try { source = JSON.parse(value); } catch (_error) {}
  }
  const state = { ...defaultState(), ...(source && typeof source === "object" ? source : {}) };
  hmbRestoreSavedPickerSceneProjection(state);
  const activeSceneWorkspace = hmbUuid(hmbActivePickerWorkspace(state)?.workspace_uuid)
    || hmbUuid(state.active_picker_shot_uuid) || HMB_PICKER_DEFAULT_WORKSPACE_UUID;
  hmbProjectPickerScene(state, activeSceneWorkspace);
  state.video_tools_by_shot = hmbNormalizePickerVideoToolsByShot(state.video_tools_by_shot);
  state.marker_catalog = hmbNormalizePickerMarkerCatalog(state.marker_catalog);
  state.marker_catalog_version = state.marker_catalog.version;
  state.state_revision = Math.max(0, Math.floor(Number(state.state_revision || 0)));
  state.state_writer = clean(state.state_writer);
  state.state_published_at_ms = Math.max(0, Math.floor(Number(state.state_published_at_ms || 0)));
  state.frontend_seen_revision = Math.max(0, Math.floor(Number(state.frontend_seen_revision || 0)));
  ["scene_stage", "scene_draft_path", "scene_request_path"].forEach((key) => { state[key] = clean(state[key]); });
  state.active_slot_count = clamp(state.active_slot_count || 1, 1, HMB_PICKER_MAX_SELECTED_VIDEOS);
  state.selected_video_slot = clamp(state.selected_video_slot || 1, 1, state.active_slot_count);
  state.pending_action = clean(state.pending_action);
  state.pending_action_id = clean(state.pending_action_id);
  state.backend_ack_action_id = clean(state.backend_ack_action_id);
  state.runtime_instance_id = clean(state.runtime_instance_id);
  state.maya_executable = clean(state.maya_executable);
  state.maya_version = clean(state.maya_version);
  state.maya_available = Boolean(state.maya_available && state.maya_executable);
  state.blender_executable = clean(state.blender_executable);
  state.blender_version = clean(state.blender_version);
  state.blender_available = Boolean(state.blender_available && state.blender_executable);
  state.scene_engine = /\.blend$/i.test(clean(state.scene_path || state.scene_draft_path)) ? "blender" : "maya";
  state.active_process_pid = Math.max(0, Math.floor(Number(state.active_process_pid || 0)));
  state.active_process_kind = clean(state.active_process_kind);
  [state.output_width, state.output_height] = hmbPlayblastDimensions(state.output_width, state.output_height) || [1280, 720];
  state.node_width = Number(state.node_width || 0) > 0 ? clamp(Math.round(Number(state.node_width)), HMB_MIN_NODE_WIDTH, 6000) : 0;
  state.node_height = Number(state.node_height || 0) > 0 ? clamp(Math.round(Number(state.node_height)), HMB_MIN_NODE_HEIGHT, 6000) : 0;
  const rawExpandedNodeSize = state.expanded_node_size && typeof state.expanded_node_size === "object"
    ? state.expanded_node_size
    : {};
  state.expanded_node_size = {
    width: clamp(
      Math.round(Number(rawExpandedNodeSize.width || HMB_DEFAULT_NODE_WIDTH)),
      HMB_EXPANDED_NODE_MIN_WIDTH,
      6000,
    ),
    height: clamp(
      Math.round(Number(rawExpandedNodeSize.height || HMB_DEFAULT_NODE_HEIGHT)),
      HMB_EXPANDED_NODE_MIN_HEIGHT,
      6000,
    ),
  };
  state.outliner_panel_height = Number(state.outliner_panel_height || 0) > 0
    ? clamp(Math.round(Number(state.outliner_panel_height)), HMB_PICKER_OUTLINER_PANEL_MIN_HEIGHT, 6000)
    : 0;
  // v0.6.46 fixed layout: the viewport always owns the center stack's
  // remaining height. Retain the schema field for old workflows, but normalize
  // every legacy/manual value to zero so it cannot return as inline geometry.
  state.viewport_panel_height = 0;
  const sourceLayoutVersion = Math.max(1, Math.floor(Number(source?.ui_layout_version || 1)));
  // v3 repairs outer heights saved by the former Picker height propagation.
  // Internal panel sizes remain untouched; only the stale React Flow height is
  // released once so the measured bottom-edge alignment can take over.
  if (sourceLayoutVersion < 4) state.node_height = 0;
  if (sourceLayoutVersion < 2) {
    const legacyHeights = source?.right_section_heights && typeof source.right_section_heights === "object"
      ? source.right_section_heights
      : {};
    const legacySettings = clamp(Math.round(Number(legacyHeights.settings || 190)), 96, 900);
    const legacyColor = clamp(Math.round(Number(legacyHeights.color || 412)), 96, 900);
    const legacyLog = clamp(Math.round(Number(legacyHeights.log || 208)), 96, 900);
    state.right_section_heights = hmbNormalizeRightSectionHeights({
      settings: legacySettings,
      color: legacyColor + legacyLog + 8,
      log: legacyLog,
    });
  } else {
    state.right_section_heights = hmbNormalizeRightSectionHeights(state.right_section_heights);
  }
  if (sourceLayoutVersion === 5) {
    state.right_section_heights.settings = clamp(
      Number(state.right_section_heights.settings || 285) - 68,
      96,
      900,
    );
  }
  state.ui_layout_version = 6;
  // P is now the only base design. Shot routing owns the accent palette.
  state.ui_theme = "P";
  state.selected_outliner_path = clean(state.selected_outliner_path);
  state.selected_outliner_name = clean(state.selected_outliner_name);
  state.selected_outliner_uuid = clean(state.selected_outliner_uuid);
  state.selected_outliner_paths = Array.from(new Set((Array.isArray(state.selected_outliner_paths)
    ? state.selected_outliner_paths : []).map(clean).filter(Boolean)));
  state.outliner_selection_anchor = clean(state.outliner_selection_anchor);
  state.outliner_selection_scope = clean(state.outliner_selection_scope);
  state.selected_color = clean(state.selected_color);
  if (state.selected_color && !state.marker_catalog.options.includes(state.selected_color)) state.selected_color = "";
  state.selected_camera = clean(state.selected_camera);
  state.video_url = clean(state.video_url);
  state.original_video_path = clean(state.original_video_path);
  state.original_video_url = clean(state.original_video_url);
  state.original_enabled = !!state.original_enabled;
  state.mask_enabled = state.mask_enabled !== false;
  state.original_preview_enabled = !!state.original_preview_enabled;
  state.depth_enabled = !!state.depth_enabled;
  state.depth_settings = hmbNormalizeDepthSettings(state.depth_settings);
  state.motion_guide_enabled = !!state.motion_guide_enabled;
  for (const key of ["depth_video_slot", "motion_guide_video_slot"]) {
    const typedSlot = Math.floor(Number(state[key] || 0));
    state[key] = typedSlot >= 2 && typedSlot <= HMB_PICKER_MAX_SELECTED_VIDEOS ? typedSlot : 0;
  }
  state.snapshot_active = !!state.snapshot_active;
  state.snapshot_frame = Number.isFinite(Number(state.snapshot_frame))
    ? Number(state.snapshot_frame)
    : Number(state.current_frame || 0);
  state.snapshot_video_slot = clamp(
    Math.floor(Number(state.snapshot_video_slot || 0)),
    0,
    state.active_slot_count,
  );
  state.snapshot_data_uri = "";
  state.snapshot_path = clean(state.snapshot_path);
  state.snapshot_url = clean(state.snapshot_url).startsWith("data:") ? "" : clean(state.snapshot_url);
  state.snapshot_sha256 = /^[0-9a-f]{64}$/i.test(clean(state.snapshot_sha256))
    ? clean(state.snapshot_sha256).toLowerCase()
    : "";
  const snapshotByUid = new Map();
  const rawSnapshots = Array.isArray(state.snapshots) ? state.snapshots : [];
  rawSnapshots.forEach((raw, snapshotIndex) => {
    if (!raw || typeof raw !== "object") return;
    const path = clean(raw?.path || raw?.snapshot_path);
    const url = clean(raw?.url || raw?.media_url || raw?.snapshot_url);
    if (!path && (!url || url.startsWith("data:"))) return;
    const snapshotUid = hmbSnapshotUid(raw, snapshotIndex);
    if (snapshotByUid.has(snapshotUid)) return;
    const renderVideoSlot = clamp(
      Math.floor(Number(raw?.render_video_slot || raw?.video_slot || 1)),
      1,
      HMB_PICKER_MAX_SELECTED_VIDEOS,
    );
    snapshotByUid.set(snapshotUid, {
      snapshot_uid: snapshotUid,
      ...(hmbUuid(raw.picker_shot_uuid) ? { picker_shot_uuid: hmbUuid(raw.picker_shot_uuid) } : {}),
      artifact_type: hmbSnapshotArtifactType(raw),
      snapshot_batch_uid: clean(raw?.snapshot_batch_uid),
      video_uid: clean(raw?.video_uid),
      render_video_slot: renderVideoSlot,
      video_slot: renderVideoSlot,
      frame: Number(raw?.frame || raw?.snapshot_frame || 0),
      path,
      url: url.startsWith("data:") ? "" : url,
      sha256: /^[0-9a-f]{64}$/i.test(clean(raw?.sha256 || raw?.content_sha256))
        ? clean(raw?.sha256 || raw?.content_sha256).toLowerCase()
        : "",
      created_at_ms: Math.max(0, Number(raw?.created_at_ms || raw?.created_at || 0)),
    });
  });
  // Immutable history owns a selected UID. A crossed backend echo can carry
  // the protected local cursor alongside older scalar URL/frame aliases; those
  // aliases must never overwrite the selected record with the previous image.
  if (state.snapshot_active && state.snapshot_video_slot && (state.snapshot_path || state.snapshot_url)
      && !snapshotByUid.has(clean(state.active_snapshot_uid))) {
    const sceneOwner = hmbPickerSceneWorkspace(state);
    const matchingSnapshot = Array.from(snapshotByUid.values()).find((item) => (
      clean(item.path) === state.snapshot_path
      && Number(item.frame || 0) === Number(state.snapshot_frame || 0)
      && (!sceneOwner || !item.picker_shot_uuid || item.picker_shot_uuid === sceneOwner)
    ));
    const snapshotUid = clean(state.active_snapshot_uid)
      || clean(matchingSnapshot?.snapshot_uid)
      || hmbSnapshotUid({
        video_uid: clean(state.preview_video_uid || state.selected_video_uid),
        video_slot: state.snapshot_video_slot,
        frame: state.snapshot_frame,
        path: state.snapshot_path,
        url: state.snapshot_url,
        sha256: state.snapshot_sha256,
      }, rawSnapshots.length);
    snapshotByUid.set(snapshotUid, {
      snapshot_uid: snapshotUid,
      ...(sceneOwner ? { picker_shot_uuid: sceneOwner } : {}),
      artifact_type: hmbSnapshotArtifactType(matchingSnapshot || { artifact_type: state.snapshot_artifact_type }),
      snapshot_batch_uid: clean(matchingSnapshot?.snapshot_batch_uid || state.snapshot_batch_uid),
      video_uid: clean(matchingSnapshot?.video_uid || state.preview_video_uid || state.selected_video_uid),
      render_video_slot: state.snapshot_video_slot,
      video_slot: state.snapshot_video_slot,
      frame: state.snapshot_frame,
      path: state.snapshot_path,
      url: state.snapshot_url,
      sha256: state.snapshot_sha256,
      created_at_ms: Math.max(0, Number(matchingSnapshot?.created_at_ms || state.operation_finished_at_ms || 0)),
    });
  }
  state.snapshots = Array.from(snapshotByUid.values()).sort((left, right) => (
    Number(left.created_at_ms || 0) - Number(right.created_at_ms || 0)
    || clean(left.snapshot_uid).localeCompare(clean(right.snapshot_uid))
  )).slice(-HMB_PICKER_MAX_SNAPSHOTS);
  const retainedSnapshotByUid = new Map(
    state.snapshots.map((item) => [clean(item.snapshot_uid), item]),
  );
  let activeSnapshotUid = clean(state.active_snapshot_uid);
  if (!retainedSnapshotByUid.has(activeSnapshotUid) && state.snapshot_active) {
    const compatibilitySnapshot = state.snapshots.find((item) => (
      clean(item.path) === state.snapshot_path
      && Number(item.frame || 0) === Number(state.snapshot_frame || 0)
    ));
    activeSnapshotUid = clean(compatibilitySnapshot?.snapshot_uid);
  }
  const requestedViewportMode = clean(source?.viewport_mode).toLowerCase();
  let viewportMode = ["snapshot", "video"].includes(requestedViewportMode)
    ? requestedViewportMode
    : (state.snapshot_active && activeSnapshotUid ? "snapshot" : "video");
  if (viewportMode === "snapshot" && !retainedSnapshotByUid.has(activeSnapshotUid)
    && !state.picker_scene_owner_uuid) {
    activeSnapshotUid = clean(state.snapshots.at(-1)?.snapshot_uid);
  }
  const activeSnapshot = retainedSnapshotByUid.get(activeSnapshotUid) || null;
  if (activeSnapshot) {
    state.snapshot_active = viewportMode === "snapshot";
    state.active_snapshot_uid = activeSnapshotUid;
    state.snapshot_frame = Number(activeSnapshot.frame || 0);
    state.snapshot_video_slot = Number(activeSnapshot.render_video_slot || activeSnapshot.video_slot || 1);
    state.snapshot_data_uri = "";
    state.snapshot_path = clean(activeSnapshot.path);
    state.snapshot_url = clean(activeSnapshot.url);
    state.snapshot_sha256 = clean(activeSnapshot.sha256);
    state.snapshot_artifact_type = hmbSnapshotArtifactType(activeSnapshot);
    state.snapshot_batch_uid = clean(activeSnapshot.snapshot_batch_uid);
  } else {
    state.snapshot_active = false;
    state.active_snapshot_uid = "";
    state.snapshot_video_slot = 0;
    state.snapshot_data_uri = "";
    state.snapshot_path = "";
    state.snapshot_url = "";
    state.snapshot_sha256 = "";
    viewportMode = "video";
  }
  state.viewport_mode = viewportMode;
  state.native_read_ready = !!state.native_read_ready;
  state.native_read_mode = clean(state.native_read_mode);
  state.native_source_version = clean(state.native_source_version);
  state.native_metadata = state.native_metadata && typeof state.native_metadata === "object" ? { ...state.native_metadata } : {};
  state.outliner_search = clean(state.outliner_search);
  state.language = "ko";
  state.outliner_nodes = Array.isArray(state.outliner_nodes) ? state.outliner_nodes.filter((item) => item && typeof item === "object") : [];
  state.outliner_expanded = Array.isArray(state.outliner_expanded) ? state.outliner_expanded.map(clean).filter(Boolean) : [];
  state.cameras = Array.isArray(state.cameras) ? state.cameras.filter((item) => item && typeof item === "object") : [];
  state.videos = Array.isArray(state.videos)
    ? state.videos.map((item, index) => normalizeVideo(item, index)).filter(Boolean)
    : [];
  const catalogHasExplicitSelection = state.videos.some((item) => (
    Object.prototype.hasOwnProperty.call(item || {}, "selected")
    || Object.prototype.hasOwnProperty.call(item || {}, "selection_order")
  ));
  // A local interaction may update the active catalog projection immediately
  // before its workspace row is echoed back.  Preserve that live draft when
  // explicit catalog flags exist; otherwise the workspace row is authoritative.
  const selectedVideoUids = hmbSelectedVideoAssets(
    catalogHasExplicitSelection ? { videos: state.videos } : state,
  ).map((item) => clean(item.video_uid));
  Object.assign(
    state,
    hmbApplyVideoAssetSelection(
      state,
      selectedVideoUids,
      clean(state.preview_video_uid || state.selected_video_uid),
    ),
  );
  hmbNormalizePickerShotRows(state);
  hmbNormalizePickerWorkspaceRows(state);
  if (state.picker_scene_owner_uuid && state.picker_scene_owner_uuid !== state.active_picker_shot_uuid) {
    return normalize(hmbProjectPickerScene(state, state.active_picker_shot_uuid));
  }
  state.slot_assignments = normalizeAssignments(state.slot_assignments);
  // Python normally publishes one concrete target with OUTLINER_READY. A
  // delayed/stale widget echo can omit that selection even though the Maya
  // roots arrived correctly, which leaves every Color Pick disabled. Heal the
  // UI projection deterministically by UUID/path, then by the first root.
  Object.assign(state, hmbEnsurePickerOutlinerSelection(state));
  const visibilityBySlot = new Map();
  for (const raw of Array.isArray(state.slot_visibility) ? state.slot_visibility : []) {
    const slot = Math.floor(Number(raw?.video_slot || 1));
    if (slot !== 1) continue;
    const hiddenPaths = Array.isArray(raw?.hidden_paths) ? raw.hidden_paths.map(clean).filter(Boolean) : [];
    visibilityBySlot.set(slot, Array.from(new Set(hiddenPaths)));
  }
  state.slot_visibility = [{ video_slot: 1, hidden_paths: visibilityBySlot.get(1) || [] }];
  state.smooth_preview_overrides = hmbNormalizeSmoothPreviewOverrides(state.smooth_preview_overrides);
  state.markers = Array.isArray(state.markers) ? state.markers.map((marker, index) => normalizeMarker(marker, 1, index + 1)).filter(Boolean) : [];
  state.warnings = Array.isArray(state.warnings) ? state.warnings.map(clean).filter(Boolean) : [];
  state.activity_log = normalizeActivityLog(state.activity_log);
  state.activity_log_text = String(state.activity_log_text == null ? "" : state.activity_log_text).slice(-32000);
  state.activity_log_text_user_edited = !!state.activity_log_text_user_edited;
  state.activity_log_cleared = !!state.activity_log_cleared;
  ["maya_executable", "maya_version", "last_log_path", "log_folder", "operation_kind"].forEach((key) => { state[key] = clean(state[key]); });
  state.operation_video_slot = clamp(
    Math.floor(Number(state.operation_video_slot || 0)),
    0,
    HMB_PICKER_MAX_SELECTED_VIDEOS,
  );
  state.operation_started_at_ms = Math.max(0, Number(state.operation_started_at_ms || 0));
  state.operation_finished_at_ms = Math.max(0, Number(state.operation_finished_at_ms || 0));
  state.last_operation_seconds = Math.max(0, Number(state.last_operation_seconds || 0));
  if (state.picker_scene_owner_uuid) {
    state.picker_scene_states = Object.fromEntries(state.picker_shots
      .filter((row) => state.picker_scene_states?.[row.workspace_uuid])
      .map((row) => [row.workspace_uuid, state.picker_scene_states[row.workspace_uuid]]));
    hmbCapturePickerScene(state, state.picker_scene_owner_uuid);
  }
  return state;
}

function hmbPickerStateFromProps(props) {
  if (!props || typeof props !== "object") return {};
  return props.value ?? props.parameterValue ?? props.defaultValue;
}

// Media edits and Maya progress do not carry leases. Keep the latest
// same-runtime status through those updates and read retained Python UI
// options when a compact widget mounts after the status event.
function hmbPickerShotStatusProps(container, props, latestBackendRevision = 0) {
  let value = hmbPickerStateFromProps(props);
  if (typeof value === "string") {
    try { value = JSON.parse(value); } catch (_error) { return props; }
  }
  const runtime = clean(value?.runtime_instance_id);
  const channel = clean(value?.channel_uuid || value?.picker_publisher_instance_uuid);
  // Widget edits may echo after the next READ starts or ends. Only a Python
  // publication can advance the read lock and replace the per-shot receipts.
  if (runtime && value.state_writer === "python" && typeof value.picker_read_busy === "boolean"
      && Number(value.state_revision || 0) >= latestBackendRevision) {
    container.__hmbPickerReadStatus = {
      runtime, channel, busy:value.picker_read_busy, receipts:value.read_requests_by_shot || {},
    };
  }
  const read = container.__hmbPickerReadStatus;
  if (read && read.runtime === runtime && read.channel === channel && value.state_writer === "widget") {
    value = { ...value, picker_read_busy:read.busy, read_requests_by_shot:read.receipts };
    props = { ...props, value };
  }
  if (!runtime || !channel) return props;
  let current = container.__hmbPickerShotStatus;
  if (current?.runtime_instance_id !== runtime || current.channel_uuid !== channel) current = null;
  const options = props.ui_options?.picker_shot_status;
  const stateRevision = Number(value.state_revision || 0);
  const staleUnversionedStatus = runtime === clean(container.__hmbVideoPickerRuntimeInstanceId)
    && value.state_writer === "python" && stateRevision > 0 && stateRevision < latestBackendRevision
    && !(Number(value.picker_shot_status_revision || 0) > 0);
  for (const packet of [value, options]) {
    if (!Array.isArray(packet?.shot_edit_locks) || !Array.isArray(packet.verified_shots)) continue;
    if (packet === options && (packet.runtime_instance_id !== runtime || packet.channel_uuid !== channel)) continue;
    const revision = Number(packet.picker_shot_status_revision || 0);
    if (packet === value && (staleUnversionedStatus || (!revision && value.state_writer === "widget"))) continue;
    if (current && (revision < current.revision || (packet === value && revision > 0 && revision === current.revision))) continue;
    current = {runtime_instance_id:runtime, channel_uuid:channel, revision,
      shot_edit_locks:packet.shot_edit_locks, verified_shots:packet.verified_shots};
  }
  container.__hmbPickerShotStatus = current;
  if (staleUnversionedStatus && !current && Array.isArray(value.shot_edit_locks)) {
    const { shot_edit_locks, verified_shots, ...receipt } = value;
    return { ...props, value: receipt };
  }
  return current ? {...props, value:{...value, shot_edit_locks:current.shot_edit_locks,
    verified_shots:current.verified_shots, picker_shot_status_revision:current.revision}} : props;
}

// UI authoring needs its own ACK floor: navigation does not change card-row
// revisions. Backend progress, catalog membership/results and ACKs stay live.
const HMB_PICKER_INTERACTION_FIELDS = [
  "active_picker_shot_uuid", "outliner_expanded", "outliner_search", "depth_settings", "slot_visibility", "smooth_preview_overrides",
  "original_enabled", "mask_enabled", "depth_enabled", "motion_guide_enabled",
  "output_width", "output_height", "selected_camera", "language", "viewport_mode", "active_snapshot_uid",
];

export function hmbRememberPickerInteractionDraft(container, next, previous) {
  const runtime = clean(next?.runtime_instance_id);
  const scene = clean(next?.scene_request_path || next?.scene_path);
  let draft = container.__hmbPickerInteractionDraft;
  if (!draft || draft.runtime !== runtime) draft = { runtime, fields: new Map() };
  for (const key of HMB_PICKER_INTERACTION_FIELDS) {
    if (JSON.stringify(next?.[key]) === JSON.stringify(previous?.[key])) continue;
    draft.fields.set(key, { value: next[key], scene, sceneOwner: hmbPickerSceneWorkspace(next), revision: 0, publishedAtMs: 0 });
  }
  container.__hmbPickerInteractionDraft = draft;
}

export function hmbStampPickerInteractionDraft(container, state) {
  for (const entry of container.__hmbPickerInteractionDraft?.fields?.values?.() || []) {
    if (entry.revision) continue;
    entry.revision = Number(state.state_revision || 0);
    entry.publishedAtMs = Number(state.state_published_at_ms || 0);
  }
}

export function hmbProtectPickerInteractionDraft(container, incomingValue) {
  const draft = container.__hmbPickerInteractionDraft;
  if (!draft?.fields?.size) {
    delete container.__hmbPickerInteractionDraft;
    return { state: incomingValue, protected: false };
  }
  let incoming = typeof incomingValue === "string" ? normalize(incomingValue) : incomingValue;
  if (!incoming || draft.runtime !== clean(incoming.runtime_instance_id)) {
    delete container.__hmbPickerInteractionDraft;
    return { state: incomingValue, protected: false };
  }
  const patch = {};
  let revisionFloor = 0, publishedFloor = 0;
  for (const key of HMB_PICKER_INTERACTION_FIELDS) {
    const entry = draft.fields.get(key);
    if (!entry) continue;
    const globalField = key === "active_picker_shot_uuid" || key === "language";
    const activeSceneOwner = hmbPickerSceneWorkspace(incoming);
    const sceneOwner = activeSceneOwner ? (patch.active_picker_shot_uuid || activeSceneOwner) : "";
    const displayedScene = sceneOwner !== activeSceneOwner
      ? (incoming.picker_scene_states?.[sceneOwner] || {}) : incoming;
    if ((!globalField && ((entry.sceneOwner || "") !== sceneOwner
          || entry.scene !== clean(displayedScene.scene_request_path || displayedScene.scene_path)))
        || (key === "active_picker_shot_uuid" && !incoming.picker_shots?.some(row => row.workspace_uuid === entry.value))) {
      draft.fields.delete(key);
      continue;
    }
    const matches = JSON.stringify(globalField ? incoming[key] : displayedScene[key]) === JSON.stringify(entry.value);
    const currentRevision = entry.revision > 0 && Number(incoming.state_revision || 0) >= entry.revision
      && Number(incoming.state_published_at_ms || 0) >= entry.publishedAtMs;
    if (currentRevision && (matches || (incoming.state_writer === "python"
        && Number(incoming.frontend_seen_revision || 0) >= entry.revision))) {
      // A confirmed rejection/edit wins; accepted values keep their floor so
      // crossed older responses cannot resurrect a previous choice.
      if (!matches) draft.fields.delete(key);
      continue;
    }
    patch[key] = entry.value;
    revisionFloor = Math.max(revisionFloor, entry.revision);
    publishedFloor = Math.max(publishedFloor, entry.publishedAtMs);
  }
  if (!Object.keys(patch).length) return { state: incomingValue, protected: false };
  if (patch.active_picker_shot_uuid && patch.active_picker_shot_uuid !== incoming.active_picker_shot_uuid) {
    // Project the destination's own preview/cards, never another Shot's media.
    incoming = hmbSwitchLocalPickerShot(incoming, patch.active_picker_shot_uuid);
  }
  return { state: { ...incoming, ...patch,
    state_revision: Math.max(Number(incoming.state_revision || 0), revisionFloor),
    state_published_at_ms: Math.max(Number(incoming.state_published_at_ms || 0), publishedFloor),
  }, protected: true };
}

const HMB_PICKER_OUTLINER_SELECTION_FIELDS = [
  "selected_outliner_path", "selected_outliner_name", "selected_outliner_uuid",
  "selected_outliner_paths", "outliner_selection_anchor", "outliner_selection_scope", "selected_color",
];

function hmbPickerOutlinerDraftScope(state) {
  return `${clean(state?.runtime_instance_id)}|${hmbPickerOutlinerSelectionScope(state)}`;
}

export function hmbRememberPickerOutlinerDraft(container, state, includeBindings = false) {
  const previous = container.__hmbPickerOutlinerDraft;
  const scope = hmbPickerOutlinerDraftScope(state);
  const fields = [...HMB_PICKER_OUTLINER_SELECTION_FIELDS];
  if (includeBindings || (previous?.scope === scope && previous.fields.includes("slot_assignments"))) {
    fields.push("slot_assignments");
  }
  // This draft is controller-local, never saved in the workflow or sent to Maya.
  container.__hmbPickerOutlinerDraft = { scope, state, fields, revision: 0, publishedAtMs: 0 };
}

export function hmbStampPickerOutlinerDraft(container, state) {
  const draft = container?.__hmbPickerOutlinerDraft;
  if (!draft) return;
  if (draft.scope !== hmbPickerOutlinerDraftScope(state)) {
    delete container.__hmbPickerOutlinerDraft;
    return;
  }
  draft.state = state;
  draft.revision = Number(state.state_revision || 0);
  draft.publishedAtMs = Number(state.state_published_at_ms || 0);
}

export function hmbProtectPickerOutlinerDraft(container, incomingValue) {
  const draft = container?.__hmbPickerOutlinerDraft;
  if (!draft) return { state: incomingValue, protected: false };
  const incoming = typeof incomingValue === "string" ? normalize(incomingValue) : incomingValue;
  if (!incoming || draft.scope !== hmbPickerOutlinerDraftScope(incoming)) {
    delete container.__hmbPickerOutlinerDraft;
    return { state: incomingValue, protected: false };
  }
  const matches = draft.fields.every(key => JSON.stringify(incoming[key]) === JSON.stringify(draft.state[key]));
  const currentRevision = draft.revision > 0
    && Number(incoming.state_revision || 0) >= draft.revision
    && Number(incoming.state_published_at_ms || 0) >= draft.publishedAtMs;
  const acknowledged = currentRevision && (matches
    || (incoming.state_writer === "python" && Number(incoming.frontend_seen_revision || 0) >= draft.revision));
  if (acknowledged) {
    // A confirmed rejection/new backend edit wins. Keep an accepted draft's
    // revision floor so crossed older responses cannot flash its colors back.
    if (!matches) delete container.__hmbPickerOutlinerDraft;
    return { state: incomingValue, protected: false };
  }
  const state = { ...incoming };
  for (const key of draft.fields) state[key] = draft.state[key];
  // Preserve status, command ACK, errors and media from Python; protect only
  // the locally authored outliner fields until their own publication returns.
  return { state, protected: true };
}

function hmbPickerStateEchoValue(value) {
  const comparable = normalize(value);
  // Griptape's before_value_set merge legitimately rewrites transport-only
  // ownership metadata on an otherwise identical widget echo. Those fields do
  // not change visible or persisted picker content; every functional backend
  // field (status, message, ack, progress, log, media, etc.) remains part of
  // this exact signature and therefore still forces an authoritative update.
  comparable.state_writer = "";
  comparable.frontend_seen_revision = 0;
  return JSON.stringify(comparable);
}

function hmbPickerWorkspaceVisualSignature(row) {
  const source = row && typeof row === "object" ? row : {};
  return JSON.stringify([
    (Array.isArray(source.selected_video_uids) ? source.selected_video_uids : []).map(clean).filter(Boolean),
    clean(source.preview_video_uid),
    Math.max(1, Number(source.selected_video_slot || 1)),
  ]);
}

export function hmbProtectVideoPickerWorkspaceFromStaleEcho(incomingValue, localValue) {
  const rawIncoming = incomingValue && typeof incomingValue === "object" ? incomingValue : {};
  const rawLocal = localValue && typeof localValue === "object" ? localValue : {};
  const rawIncomingRows = Array.isArray(rawIncoming.picker_shots)
    ? rawIncoming.picker_shots
    : [];
  const rawLocalRows = Array.isArray(rawLocal.picker_shots)
    ? rawLocal.picker_shots
    : [];
  const rawIncomingRevisions = new Map(rawIncomingRows.map((row) => [
    clean(row?.workspace_uuid),
    Math.max(0, Number(row?.revision || 0)),
  ]));
  const rawLocalRevisions = new Map(rawLocalRows.map((row) => [
    clean(row?.workspace_uuid),
    Math.max(0, Number(row?.revision || 0)),
  ]));
  const incomingRuntime = clean(rawIncoming.runtime_instance_id);
  const localRuntime = clean(rawLocal.runtime_instance_id);
  if (incomingRuntime && localRuntime && incomingRuntime !== localRuntime) {
    return { state: incomingValue, protected: false, protectedWorkspaceUuids: [] };
  }
  const rawLocalRowsByUuid = new Map(rawLocalRows.map((row) => [clean(row?.workspace_uuid), row]));
  const candidateWorkspaceUuids = rawIncomingRows.filter((row) => {
    const workspaceUuid = clean(row?.workspace_uuid);
    const localRow = rawLocalRowsByUuid.get(workspaceUuid);
    if (!workspaceUuid || !localRow) return false;
    const incomingRevision = rawIncomingRevisions.get(workspaceUuid) || 0;
    const localRevision = rawLocalRevisions.get(workspaceUuid) || 0;
    return incomingRevision < localRevision
      || (
        incomingRevision === localRevision
        && hmbPickerWorkspaceVisualSignature(row) !== hmbPickerWorkspaceVisualSignature(localRow)
      );
  }).map((row) => clean(row?.workspace_uuid));
  if (!candidateWorkspaceUuids.length) {
    return { state: incomingValue, protected: false, protectedWorkspaceUuids: [] };
  }
  const candidateWorkspaceSet = new Set(candidateWorkspaceUuids);
  const incoming = normalize(incomingValue);
  const local = normalize(localValue);
  const localRows = new Map(local.picker_shots.map((row) => [clean(row.workspace_uuid), row]));
  const protectedWorkspaceUuids = [];
  const protectedRows = incoming.picker_shots.map((row) => {
    const workspaceUuid = clean(row.workspace_uuid);
    const localRow = localRows.get(workspaceUuid);
    if (!localRow || !candidateWorkspaceSet.has(workspaceUuid)) return row;
    const incomingRevision = rawIncomingRevisions.has(workspaceUuid)
      ? rawIncomingRevisions.get(workspaceUuid)
      : Math.max(0, Number(row.revision || 0));
    const localRevision = rawLocalRevisions.has(workspaceUuid)
      ? rawLocalRevisions.get(workspaceUuid)
      : Math.max(0, Number(localRow.revision || 0));
    if (incomingRevision > localRevision) return row;
    // Python remains authoritative for catalog membership and Shot ownership,
    // including a same-revision rejection of an optimistic Delete. Only the
    // mounted selection projection is protected from delayed/crossed echoes.
    const strictLowerRevision = incomingRevision < localRevision;
    const authoritativeAssetUids = strictLowerRevision
      ? (Array.isArray(localRow.video_asset_uids) ? localRow.video_asset_uids : [])
      : (Array.isArray(row.video_asset_uids) ? row.video_asset_uids : []);
    const incomingAssetUids = new Set(
      authoritativeAssetUids
        .map(clean)
        .filter(Boolean),
    );
    const localSelectedUids = (Array.isArray(localRow.selected_video_uids)
      ? localRow.selected_video_uids
      : [])
      .map(clean)
      .filter((uid) => uid && incomingAssetUids.has(uid));
    const localPreviewUid = clean(localRow.preview_video_uid);
    protectedWorkspaceUuids.push(workspaceUuid);
    return {
      ...row,
      video_asset_uids: [...incomingAssetUids],
      selected_video_uids: localSelectedUids,
      preview_video_uid: incomingAssetUids.has(localPreviewUid)
        ? localPreviewUid
        : (localSelectedUids[0] || ""),
      selected_video_slot: Math.max(1, Number(localRow.selected_video_slot || 1)),
      revision: localRevision,
    };
  });
  if (!protectedWorkspaceUuids.length) {
    return { state: incoming, protected: false, protectedWorkspaceUuids };
  }
  const protectedWorkspaceSet = new Set(protectedWorkspaceUuids);
  const protectedAssetUids = new Set();
  const strictLowerAssetUids = new Set();
  const authoritativeAssetUids = new Set();
  const staleRemovedAssetUids = new Set();
  const protectedSelectionOrder = new Map();
  for (const row of protectedRows) {
    for (const uidValue of row.video_asset_uids) {
      const uid = clean(uidValue);
      if (uid) authoritativeAssetUids.add(uid);
    }
  }
  for (const row of protectedRows) {
    if (!protectedWorkspaceSet.has(clean(row.workspace_uuid))) continue;
    const workspaceUuid = clean(row.workspace_uuid);
    const incomingRevision = rawIncomingRevisions.get(workspaceUuid) || 0;
    const localRevision = rawLocalRevisions.get(workspaceUuid) || 0;
    for (const uidValue of row.video_asset_uids) {
      const uid = clean(uidValue);
      protectedAssetUids.add(uid);
      if (incomingRevision < localRevision) strictLowerAssetUids.add(uid);
    }
    if (incomingRevision < localRevision) {
      const staleRow = incoming.picker_shots.find(
        (candidate) => clean(candidate.workspace_uuid) === workspaceUuid,
      );
      const localAssetUids = new Set(row.video_asset_uids.map(clean).filter(Boolean));
      for (const uidValue of staleRow?.video_asset_uids || []) {
        const uid = clean(uidValue);
        if (uid && !localAssetUids.has(uid)) staleRemovedAssetUids.add(uid);
      }
    }
    (Array.isArray(row.selected_video_uids) ? row.selected_video_uids : [])
      .map(clean)
      .filter(Boolean)
      .forEach((uid, index) => protectedSelectionOrder.set(uid, index + 1));
  }
  const localVideos = new Map(local.videos.map((item, index) => [
    hmbVideoAssetUid(item, index),
    item,
  ]));
  const staleGlobalRevision = Number(incoming.state_revision || 0)
    < Number(local.state_revision || 0);
  const canRestorePoster = !staleGlobalRevision && incoming.state_writer === "python"
    && !!incomingRuntime && incomingRuntime === localRuntime;
  const incomingVideoUids = new Set();
  const projectSelection = (item, uid) => {
    if (!protectedAssetUids.has(uid)) return item;
    const selectionOrder = Number(protectedSelectionOrder.get(uid) || 0);
    return {
      ...item,
      selected: selectionOrder > 0,
      selection_order: selectionOrder,
      video_slot: selectionOrder,
    };
  };
  const protectedVideos = [];
  incoming.videos.forEach((item, index) => {
    const uid = hmbVideoAssetUid(item, index);
    if (staleRemovedAssetUids.has(uid) && !authoritativeAssetUids.has(uid)) return;
    incomingVideoUids.add(uid);
    const retained = strictLowerAssetUids.has(uid) ? localVideos.get(uid) : null;
    let authoritativeItem = retained || item;
    // A pending Shot edit owns order and selection. A current host receipt
    // may still backfill a missing poster for the exact same retained source.
    if (retained && canRestorePoster && !hmbVideoAssetThumbnailUrl(retained)
      && item.thumbnail_url && clean(retained.picker_shot_uuid) && hmbVideoAssetPath(retained)
      && ["picker_shot_uuid", "video_url", "project_video_path", "video_path", "import_source_path"]
        .every((field) => clean(retained[field]) === clean(item[field]))) {
      authoritativeItem = { ...retained, thumbnail_url: item.thumbnail_url,
        thumbnail_runtime_id: item.thumbnail_runtime_id,
        thumbnail_source_signature: item.thumbnail_source_signature };
    }
    protectedVideos.push(projectSelection(authoritativeItem, uid));
  });
  for (const [uid, localItem] of localVideos.entries()) {
    if (!strictLowerAssetUids.has(uid) || incomingVideoUids.has(uid)) continue;
    protectedVideos.push(projectSelection(localItem, uid));
  }
  const activeWorkspaceUuid = staleGlobalRevision
    ? clean(local.active_picker_shot_uuid)
    : clean(incoming.active_picker_shot_uuid);
  const protectedActiveRow = protectedWorkspaceSet.has(activeWorkspaceUuid)
    ? protectedRows.find((row) => clean(row.workspace_uuid) === activeWorkspaceUuid)
    : null;
  return {
    state: normalize({
      ...incoming,
      videos: protectedVideos,
      picker_shots: protectedRows,
      active_picker_shot_uuid: activeWorkspaceUuid,
      // normalize() overlays the active row from these legacy preview scalars.
      // Project the protected cursor too, otherwise an old progress response
      // immediately undoes the row protection and reloads the previous clip.
      ...(protectedActiveRow ? {
        preview_video_uid: clean(protectedActiveRow.preview_video_uid),
        selected_video_uid: clean(protectedActiveRow.preview_video_uid),
        selected_video_slot: Math.max(1, Number(protectedActiveRow.selected_video_slot || 1)),
      } : {}),
      state_revision: Math.max(
        Number(incoming.state_revision || 0),
        Number(local.state_revision || 0),
      ),
      state_published_at_ms: Math.max(
        Number(incoming.state_published_at_ms || 0),
        Number(local.state_published_at_ms || 0),
      ),
      // Keep the optimistic owner alive until Python acknowledges the same or a
      // newer row revision. patchMountedPicker therefore cannot discard it.
      state_writer: clean(local.state_writer) || "widget",
    }),
    protected: true,
    protectedWorkspaceUuids,
  };
}

export function hmbReleasePickerWorkspacePublication(container, generation) {
  if (!container) return false;
  const ownedGeneration = Number(generation || 0);
  if (
    !ownedGeneration
    || Number(container.__hmbPickerWorkspacePublicationGeneration || 0) !== ownedGeneration
  ) return false;
  if (container.__hmbPickerWorkspacePublicationUnlockTimer) {
    try { clearTimeout(container.__hmbPickerWorkspacePublicationUnlockTimer); } catch (_error) {}
  }
  delete container.__hmbPickerWorkspacePublicationUnlockTimer;
  delete container.__hmbPickerWorkspacePublicationPending;
  delete container.__hmbPickerWorkspacePublicationEchoValue;
  delete container.__hmbPickerWorkspacePublicationUnlock;
  return true;
}

export function hmbBeginPickerWorkspacePublication(container, value, onUnlock = null) {
  if (!container) return 0;
  if (container.__hmbPickerWorkspacePublicationUnlockTimer) {
    try { clearTimeout(container.__hmbPickerWorkspacePublicationUnlockTimer); } catch (_error) {}
  }
  const generation = Number(container.__hmbPickerWorkspacePublicationGeneration || 0) + 1;
  container.__hmbPickerWorkspacePublicationGeneration = generation;
  container.__hmbPickerWorkspacePublicationPending = true;
  container.__hmbPickerWorkspacePublicationEchoValue = hmbPickerStateEchoValue(value);
  container.__hmbPickerWorkspacePublicationUnlock = typeof onUnlock === "function" ? onUnlock : null;
  container.__hmbPickerWorkspacePublicationUnlockTimer = setTimeout(() => {
    const callback = container.__hmbPickerWorkspacePublicationUnlock;
    if (!hmbReleasePickerWorkspacePublication(container, generation)) return;
    if (container.__hmbVideoPickerDeleted !== true && typeof callback === "function") callback(generation);
  }, HMB_PICKER_WORKSPACE_ECHO_TIMEOUT_MS);
  return generation;
}

export function hmbPickerWorkspacePublicationMatchesEcho(container, value) {
  const expected = container?.__hmbPickerWorkspacePublicationEchoValue;
  if (!expected || container?.__hmbPickerWorkspacePublicationPending !== true) return false;
  try { return expected === hmbPickerStateEchoValue(value); } catch (_error) { return false; }
}

export function hmbClearPendingPickerStateEcho(container) {
  if (!container) return;
  if (container.__hmbPendingPickerStateEchoTimer) {
    try { clearTimeout(container.__hmbPendingPickerStateEchoTimer); } catch (_error) {}
  }
  delete container.__hmbPendingPickerStateEchoes;
  delete container.__hmbPendingPickerStateEchoTimer;
}

export function hmbDeliverPickerStateIfMounted(container, onChange, value) {
  if (!container || container.__hmbVideoPickerDeleted === true) {
    return { delivered: false, result: undefined };
  }
  if (typeof onChange !== "function") {
    return { delivered: false, result: undefined };
  }
  return { delivered: true, result: onChange(value) };
}

export function hmbPickerStatePublicationIdentity(value) {
  const source = value && typeof value === "object" ? value : {};
  return [
    clean(source.runtime_instance_id),
    Number(source.state_revision || 0),
    Number(source.state_published_at_ms || 0),
    clean(source.state_writer),
  ].join("\u0000");
}

export function hmbPendingPickerStateOwnedBy(container, value) {
  const pending = container?.__hmbPendingPickerState;
  if (!pending || typeof pending !== "object") return false;
  return hmbPickerStatePublicationIdentity(pending) === hmbPickerStatePublicationIdentity(value);
}

export function hmbPickerStateRollbackFallback(container, failedState) {
  const rollback = container?.__hmbLastPickerStateRollback;
  if (
    !rollback
    || rollback.failed_identity !== hmbPickerStatePublicationIdentity(failedState)
    || !rollback.state
    || typeof rollback.state !== "object"
  ) return null;
  return normalize(rollback.state);
}

export function hmbRollbackFailedPickerStatePublication(
  container,
  failedState,
  previousPendingState = null,
  previousAuthoritativeState = null,
) {
  if (!container) return false;
  const failedIdentity = hmbPickerStatePublicationIdentity(failedState);
  if (!(container.__hmbFailedPickerStatePublications instanceof Set)) {
    container.__hmbFailedPickerStatePublications = new Set();
  }
  // A failed predecessor remains invalid even when a newer publication owns
  // the optimistic state by the time its Promise rejects. Record every
  // failure before the ownership check so a later rollback can walk past it.
  container.__hmbFailedPickerStatePublications.add(failedIdentity);
  while (container.__hmbFailedPickerStatePublications.size > 64) {
    const oldestIdentity = container.__hmbFailedPickerStatePublications.values().next().value;
    container.__hmbFailedPickerStatePublications.delete(oldestIdentity);
  }
  delete container.__hmbLastPickerStateRollback;
  if (!hmbPendingPickerStateOwnedBy(container, failedState)) return false;
  const nearestValidPredecessor = (candidate) => {
    let current = candidate && typeof candidate === "object" ? normalize(candidate) : null;
    const seen = new Set();
    while (current) {
      const identity = hmbPickerStatePublicationIdentity(current);
      if (!identity || seen.has(identity)) return null;
      seen.add(identity);
      if (!container.__hmbFailedPickerStatePublications.has(identity)) return current;
      current = container.__hmbPickerStatePublicationPredecessors?.get?.(identity) || null;
    }
    return null;
  };
  const authoritative = container.__hmbAuthoritativePickerState;
  const authoritativeStillOwnsFailure = (
    authoritative
    && hmbPickerStatePublicationIdentity(authoritative) === failedIdentity
    && hmbPickerStateEchoValue(authoritative) === hmbPickerStateEchoValue(failedState)
  );
  const pendingFallback = nearestValidPredecessor(previousPendingState);
  if (!authoritativeStillOwnsFailure && authoritative && typeof authoritative === "object") {
    // A newer backend authority supersedes the failed optimistic publication.
    // Reveal that authority instead of resurrecting an older predecessor.
    container.__hmbPendingPickerState = normalize(authoritative);
  } else if (pendingFallback) {
    container.__hmbPendingPickerState = pendingFallback;
  } else {
    delete container.__hmbPendingPickerState;
  }
  if (authoritativeStillOwnsFailure) {
    const authoritativeFallback = nearestValidPredecessor(previousAuthoritativeState);
    if (authoritativeFallback) {
      container.__hmbAuthoritativePickerState = authoritativeFallback;
    } else {
      delete container.__hmbAuthoritativePickerState;
      delete container.__hmbPickerVideoDeletions;
    }
  }
  const resolvedFallback = (
    container.__hmbAuthoritativePickerState
    && typeof container.__hmbAuthoritativePickerState === "object"
  )
    ? normalize(container.__hmbAuthoritativePickerState)
    : (
      container.__hmbPendingPickerState
      && typeof container.__hmbPendingPickerState === "object"
        ? normalize(container.__hmbPendingPickerState)
        : null
    );
  container.__hmbLastPickerStateRollback = {
    failed_identity: failedIdentity,
    state: resolvedFallback,
    visible_error_owned: authoritativeStillOwnsFailure,
  };
  hmbClearPendingPickerStateEcho(container);
  return true;
}

export function hmbRememberPendingPickerStateEcho(container, value, props = {}) {
  if (!container) return;
  const normalized = normalize(value);
  const pending = {
    value: hmbPickerStateEchoValue(normalized),
    disabled: Boolean(props && props.disabled),
    revision: Number(normalized.state_revision || 0),
    publishedAtMs: Number(normalized.state_published_at_ms || 0),
  };
  const prior = Array.isArray(container.__hmbPendingPickerStateEchoes)
    ? container.__hmbPendingPickerStateEchoes
    : [];
  const queue = prior.filter((item) => (
    item
    && (
      item.value !== pending.value
      || item.disabled !== pending.disabled
    )
  ));
  queue.push(pending);
  container.__hmbPendingPickerStateEchoes = queue.slice(-16);
  if (container.__hmbPendingPickerStateEchoTimer) {
    try { clearTimeout(container.__hmbPendingPickerStateEchoTimer); } catch (_error) {}
  }
  container.__hmbPendingPickerStateEchoTimer = setTimeout(() => {
    hmbClearPendingPickerStateEcho(container);
  }, HMB_PICKER_WORKSPACE_ECHO_TIMEOUT_MS);
}

export function hmbConsumePendingPickerStateEcho(container, nextProps = {}) {
  const pending = container && container.__hmbPendingPickerStateEchoes;
  if (!Array.isArray(pending) || !pending.length) return false;

  let incoming = null;
  let incomingValue = "";
  try {
    incoming = normalize(hmbPickerStateFromProps(nextProps));
    incomingValue = hmbPickerStateEchoValue(incoming);
  } catch (_error) {
    return false;
  }

  // Only the exact optimistic value emitted by this widget is disposable.
  // Python-owned responses, command acknowledgements, progress, and terminal
  // states change functional fields in the signature and must continue through
  // the authoritative update path. state_writer itself is transport metadata:
  // the Python merge can set it to "python" on a normal local echo.
  if (clean(incoming.pending_action) || clean(incoming.pending_action_id)) return false;

  const incomingDisabled = Boolean(nextProps && nextProps.disabled);
  const matchIndex = pending.findIndex((item) => (
    item
    && item.value === incomingValue
    && item.disabled === incomingDisabled
    && Number(item.revision || 0) === Number(incoming.state_revision || 0)
    && Number(item.publishedAtMs || 0) === Number(incoming.state_published_at_ms || 0)
  ));
  if (matchIndex < 0) return false;

  pending.splice(matchIndex, 1);
  if (!pending.length) {
    hmbClearPendingPickerStateEcho(container);
  }
  return true;
}

function selectedVideo(state, slot) {
  return hmbSelectedVideoAssets(state)[Math.max(0, Number(slot || 1) - 1)] || null;
}

function previewVideo(state) {
  const uid = clean(state?.preview_video_uid || state?.selected_video_uid);
  const source = Array.isArray(state?.videos) ? state.videos : [];
  const byUid = source.find((item, index) => hmbVideoAssetUid(item, index) === uid);
  return byUid || selectedVideo(state, state?.selected_video_slot || 1);
}

function selectedBindings(state, slot) {
  const item = state.slot_assignments.find((entry) => Number(entry.video_slot || 0) === slot);
  return item && Array.isArray(item.bindings)
    ? hmbDedupePickerBindings(item.bindings, slot)
    : [];
}

function selectedFrameMetadata(state, video, slot) {
  const nestedMetadata = video && video.frame_metadata && typeof video.frame_metadata === "object"
    && Object.keys(video.frame_metadata).length
    ? video.frame_metadata
    : video;
  const videoMetadata = normalizeVideoFrameMetadata(nestedMetadata, slot);
  if (videoMetadata.frame_count > 0 && videoMetadata.fps > 0) return videoMetadata;
  return normalizeVideoFrameMetadata({
    video_slot: slot,
    fps: state.source_fps || state.output_fps,
    start_frame: state.start_frame,
    end_frame: state.end_frame,
    frame_count: state.decoded_frame_count || state.output_frame_count || state.source_frame_count,
    duration_seconds: state.source_duration_seconds || state.output_duration_seconds,
    width: video?.output_width || state.output_width,
    height: video?.output_height || state.output_height,
    has_maya_frame_range: state.has_maya_frame_range || state.native_read_ready,
    available_color_picks: selectedBindings(state, slot).map((item) => item.color).filter(Boolean),
  }, slot);
}

function mayaScenePathKey(value) {
  return clean(value)
    .replace(/^["']|["']$/g, "")
    .replace(/\\/g, "/")
    .replace(/\/+/g, "/")
    .toLowerCase();
}

export function pickerButtonAvailability(
  rawState,
  draftPathValue = "",
  localReadPending = false,
  localOriginalPending = false,
) {
  const state = rawState && typeof rawState === "object" ? rawState : {};
  let status = clean(state.status).toUpperCase();
  let sceneStage = clean(state.scene_stage).toUpperCase();
  let operationKind = clean(state.operation_kind);
  const activeShot = clean(state.active_picker_shot_uuid);
  const readRequests = state.read_requests_by_shot && typeof state.read_requests_by_shot === "object"
    ? state.read_requests_by_shot : {};
  const ownRead = readRequests[activeShot];
  const ownReadBusy = ["queued", "running"].includes(clean(ownRead?.status));
  const readOwner = clean(state.operation_picker_shot_uuid)
    || Object.keys(readRequests).find(key => clean(readRequests[key]?.status) === "running") || "";
  const anotherShotReading = operationKind === "read_scene" && !!readOwner && readOwner !== activeShot;
  if (anotherShotReading) {
    operationKind = "";
    if (["READING_SCENE", "CANCELLING"].includes(status)) status = "READY";
    if (["MAYA_READING", "BLENDER_READING", "PYTHON_COMMAND_RECEIVED", "CANCELLING"].includes(sceneStage)) {
      sceneStage = state.native_read_ready ? "OUTLINER_READY" : "EMPTY";
    }
  }
  const draftPath = clean(
    draftPathValue
    || state.scene_draft_path
    || state.scene_request_path
    || state.scene_path,
  ).replace(/^["']|["']$/g, "");
  const validFile = isMayaScenePath(draftPath);
  const blenderScene = /\.blend$/i.test(draftPath);
  const engineAvailable = blenderScene
    ? Boolean(state.blender_available && clean(state.blender_executable))
    : Boolean(state.maya_available && clean(state.maya_executable));
  const terminalFailure = !ownReadBusy && (["FAILED", "CANCELLED"].includes(status)
    || ["FAILED", "LOAD_FAILED", "CANCELLED", "STALE_RESULT_DISCARDED"].includes(sceneStage));
  const stopping = status === "CANCELLING" || sceneStage === "CANCELLING";
  const operationStartedAt = Math.max(0, Number(state.operation_started_at_ms || 0));
  const operationFinishedAt = Math.max(0, Number(state.operation_finished_at_ms || 0));
  const operationLifecycleOpen = ["read_scene", "render_original_preview", "run_video", "render_snapshot"]
    .includes(operationKind)
    && (
      Number(state.active_process_pid || 0) > 0
      || (operationStartedAt > 0 && operationFinishedAt < operationStartedAt)
    );
  const operationBusy = !terminalFailure && (
    stopping
    || ownReadBusy
    || !!localReadPending
    || !!localOriginalPending
    || ["READING_SCENE", "RUNNING", "GENERATING_VIDEO", "GENERATING_ORIGINAL", "SNAPSHOT_RENDERING"].includes(status)
    || ["MAYA_READING", "BLENDER_READING", "PYTHON_COMMAND_RECEIVED", "ORIGINAL_RENDERING", "SNAPSHOT_RENDERING"].includes(sceneStage)
    || operationLifecycleOpen
  );
  const completedScenePath = mayaScenePathKey(state.scene_path);
  const selectedScenePath = mayaScenePathKey(draftPath);
  const sceneChanged = validFile && (!completedScenePath || selectedScenePath !== completedScenePath);
  const readSnapshotReady = !!state.native_read_ready
    && ["OUTLINER_READY", "VIDEO_READY"].includes(sceneStage)
    && !sceneChanged;
  const reload = validFile && !!state.native_read_ready && !sceneChanged;
  // A failed capture does not invalidate an already completed Maya READ.
  // Keep retrying Snapshot possible, but never enable it for a failed READ,
  // changed scene, or still-running operation.
  const snapshotReadReady = readSnapshotReady || (
    !!state.native_read_ready && validFile && !sceneChanged
    && ["FAILED", "CANCELLED"].includes(sceneStage)
  );

  const outlinerReady = Array.isArray(state.outliner_nodes) && state.outliner_nodes.length > 0;
  const cameras = Array.isArray(state.cameras) ? state.cameras : [];
  const cameraReady = cameras.length > 0 && !!clean(state.selected_camera || state.camera);
  const frameStart = Number(state.start_frame);
  const frameEnd = Number(state.end_frame);
  const frameRangeReady = Number.isFinite(frameStart)
    && Number.isFinite(frameEnd)
    && frameEnd >= frameStart
    && Number(state.source_fps || 0) > 0;
  const outputReady = frameRangeReady
    && Number(state.output_width || 0) > 0
    && Number(state.output_height || 0) > 0
    && Number(state.output_fps || state.source_fps || 0) > 0;
  const maskGenerationSelected = Object.prototype.hasOwnProperty.call(state, "mask_enabled")
    ? !!state.mask_enabled
    : true;
  const snapshotOutputSelected = !!state.original_enabled || maskGenerationSelected || !!state.depth_enabled;
  const generationOutputSelected = !!state.original_enabled
    || maskGenerationSelected
    || !!state.depth_enabled
    || !!state.motion_guide_enabled;
  const activeSnapshotUid = clean(state.active_snapshot_uid);
  const snapshotAvailable = hmbSnapshotHistory(state)
    .some((item) => clean(item.snapshot_uid) === activeSnapshotUid)
    || (
      !!state.snapshot_active
      && !!clean(state.snapshot_path || state.snapshot_url)
    );

  return {
    readEnabled: engineAvailable && validFile && !operationBusy && !localReadPending && !localOriginalPending
      && (reload || terminalFailure || !readSnapshotReady),
    reload,
    stopEnabled: (operationBusy || !!localReadPending || !!localOriginalPending) && !stopping,
    stopPlayblastEnabled: operationKind === "run_video" && operationBusy && !stopping
      && !!clean(state.operation_id) && !!activeShot && activeShot === clean(state.operation_picker_shot_uuid),
    playblastEnabled: !operationBusy && !anotherShotReading
      && !terminalFailure
      && readSnapshotReady
      && cameraReady
      && outputReady
      && generationOutputSelected,
    originalPreviewToggleEnabled: !operationBusy && !anotherShotReading
      && !terminalFailure
      && readSnapshotReady
      && outlinerReady
      && cameraReady
      && frameRangeReady,
    snapshotEnabled: !operationBusy && !anotherShotReading
      && snapshotReadReady
      && cameraReady
      && outputReady
      && snapshotOutputSelected,
    snapshotDeleteEnabled: !operationBusy && snapshotAvailable,
    operationBusy,
    sceneChanged,
    readSnapshotReady,
  };
}

export function hmbPickerGenerateCaption(state, container = null, availability = null) {
  const busy = (availability || pickerButtonAvailability(state, state?.scene_path)).operationBusy;
  const pending = container?.__hmbPickerOperationSubmissionPending === true;
  const isGenerating = clean(state?.operation_kind) === "run_video" || (pending && container?.__hmbPickerOperationAction === "run_video");
  const operationTarget = clean(pending ? container?.__hmbPickerGenerateTargetUuid : state?.operation_picker_shot_uuid);
  const targetUuid = isGenerating && (busy || pending) && operationTarget ? operationTarget : clean(state?.active_picker_shot_uuid);
  const target = (state?.picker_shots || []).find((shot) => shot.workspace_uuid === targetUuid);
  const scene = clean(state?.scene_path).split(/[\\/]/).at(-1) || (state?.language === "en" ? "Read Maya or Blender scene" : "Maya 또는 Blender 읽기 필요");
  const action = busy || pending ? (state?.language === "en" ? "Processing" : "처리 중") : ((TEXT[state?.language] || TEXT.ko).generate || "Generate");
  return `${action} · ${scene} → ${target?.name || "Shot 1"}`;
}

// A pending submission or another shot's operation must never become a cancel target.
function hmbPickerRunAction(state, container, availability) {
  const id = clean(state.operation_id);
  const cancelling = (state.status === "CANCELLING" || state.scene_stage === "CANCELLING")
    && state.operation_kind === "run_video" && id && state.active_picker_shot_uuid
    && state.active_picker_shot_uuid === state.operation_picker_shot_uuid;
  if (availability.stopPlayblastEnabled || cancelling) {
    const stopping = !!cancelling || container?.__hmbStoppingPlayblastId === id;
    const label = state.language === "en"
      ? (stopping ? "Stopping playblast…" : "Stop playblast")
      : (stopping ? "플레이블라스트 중지 중…" : "플레이블라스트 중지");
    return { action:"stop", id, label, text:"■  " + label, disabled:stopping };
  }
  const label = hmbPickerGenerateCaption(state, container, availability);
  return { action:"generate", id:"", label, text:"▶  " + label,
    disabled:!availability.playblastEnabled || !!container?.__hmbPickerOperationSubmissionPending };
}

function hmbPatchPickerRunAction(button, state, container, availability) {
  if (!button) return;
  const view = hmbPickerRunAction(state, container, availability);
  const title = view.action === "stop" ? view.label : clean(state.scene_path);
  if (button.dataset.pickerAction !== view.action) button.dataset.pickerAction = view.action;
  if (button.dataset.pickerOperation !== view.id) button.dataset.pickerOperation = view.id;
  if (button.textContent !== view.text) button.textContent = view.text;
  if (button.getAttribute("aria-label") !== view.label) button.setAttribute("aria-label", view.label);
  if (button.title !== title) button.title = title;
  if (button.disabled !== view.disabled) button.disabled = view.disabled;
}

function hmbPickerSceneRangeHint(state) {
  if (!state?.native_read_ready) return "";
  const range = [state.start_frame, state.end_frame].map(Number);
  const fps = Number(state.source_fps);
  if (!range.every(Number.isFinite)) return "";
  const label = (TEXT[state.language] || TEXT.ko).frameRange;
  return `${label} ${range[0]} – ${range[1]}${Number.isFinite(fps) && fps > 0 ? " · " + fps + " FPS" : ""}`;
}

export function hmbPatchPickerMayaSettingsMetadata(container, state) {
  const path = hmbResolveMayaSceneDraftPath(container, state);
  const engineLabel = container?.querySelector?.(".scene-load-label");
  if (engineLabel) engineLabel.textContent = /\.blend$/i.test(path) ? "BLENDER INPUT" : "MAYA INPUT";
  // The transport follows the active clip. Keep source timing on the scene it belongs to.
  const input = container?.querySelector?.("#maya-scene-path");
  if (input) input.title = hmbPickerSceneRangeHint(state);
}

export function hmbClaimPickerCommandSubmission(container, action, actionId) {
  const resolvedActionId = clean(actionId);
  if (!container || !resolvedActionId || container.__hmbPickerOperationSubmissionPending) return false;
  container.__hmbPickerOperationSubmissionPending = true;
  container.__hmbPickerOperationActionId = resolvedActionId;
  container.__hmbPickerOperationAction = clean(action);
  return true;
}

export function hmbClearPickerCommandSubmission(container, actionId) {
  const resolvedActionId = clean(actionId);
  if (
    !container
    || !resolvedActionId
    || clean(container.__hmbPickerOperationActionId) !== resolvedActionId
  ) return false;
  delete container.__hmbPickerOperationSubmissionPending;
  delete container.__hmbPickerOperationActionId;
  delete container.__hmbPickerOperationAction;
  return true;
}

function hmbPickerReadRequestKey(runtime, shot) {
  return `${clean(runtime)}:${clean(shot)}`;
}

export function hmbProjectPickerReadRequest(container, state) {
  const requests = container?.__hmbPickerReadRequests;
  if (!(requests instanceof Map)) return null;
  const request = requests.get(hmbPickerReadRequestKey(state?.runtime_instance_id, state?.active_picker_shot_uuid));
  container.__hmbReadCommandPending = !!request;
  container.__hmbReadActionId = request?.actionId || "";
  container.__hmbReadAckTimer = request?.timer || null;
  return request || null;
}

export function hmbClaimPickerReadRequest(container, state, actionId, scenePath) {
  const runtime = clean(state?.runtime_instance_id), shot = clean(state?.active_picker_shot_uuid);
  if (!container || !runtime || !shot || !clean(actionId)) return null;
  const requests = container.__hmbPickerReadRequests instanceof Map
    ? container.__hmbPickerReadRequests : new Map();
  container.__hmbPickerReadRequests = requests;
  const key = hmbPickerReadRequestKey(runtime, shot);
  if (requests.has(key)) return null;
  const request = { key, runtime, shot, actionId: clean(actionId), scenePath: clean(scenePath), timer: null };
  requests.set(key, request);
  hmbProjectPickerReadRequest(container, state);
  return request;
}

export function hmbReleasePickerReadRequest(container, request) {
  const requests = container?.__hmbPickerReadRequests;
  if (!(requests instanceof Map) || requests.get(request?.key) !== request) return false;
  if (request.timer) { try { clearTimeout(request.timer); } catch (_error) {} }
  requests.delete(request.key);
  if (clean(container.__hmbReadActionId) === request.actionId) {
    container.__hmbReadCommandPending = false;
    container.__hmbReadActionId = "";
    delete container.__hmbReadAckTimer;
  }
  return true;
}

export function hmbClearPickerReadRequests(container) {
  for (const request of container?.__hmbPickerReadRequests?.values?.() || []) hmbReleasePickerReadRequest(container, request);
  delete container.__hmbPickerReadRequests;
  delete container.__hmbPickerReadErrors;
}

export function hmbReconcilePickerCommandAcknowledgements(container, rawState) {
  const state = rawState && typeof rawState === "object" ? rawState : {};
  const result = {
    operationSubmissionReleased: false,
    readReleased: false,
    originalReleased: false,
  };
  if (!container || clean(state.state_writer) !== "python") return result;
  const acknowledgementId = clean(state.backend_ack_action_id);
  const requests = container.__hmbPickerReadRequests;
  if (requests instanceof Map) {
    for (const request of [...requests.values()]) {
      if (request.runtime !== clean(state.runtime_instance_id)) continue;
      const receipt = state.read_requests_by_shot?.[request.shot];
      const shotAcknowledged = clean(receipt?.action_id) === request.actionId
        && ["queued", "running", "complete", "failed", "cancelled"].includes(clean(receipt?.status));
      if (shotAcknowledged || acknowledgementId === request.actionId) {
        result.readReleased = hmbReleasePickerReadRequest(container, request) || result.readReleased;
      }
    }
  }
  // Delivery may finish after the watchdog released its local pending entry.
  // Retire only that exact Shot/action error; a stale receipt cannot clear a
  // later retry's timeout or an error belonging to a different runtime.
  const errors = container.__hmbPickerReadErrors;
  if (errors instanceof Map) {
    for (const [key, error] of errors) {
      if (error.runtime !== clean(state.runtime_instance_id)) continue;
      const receipt = state.read_requests_by_shot?.[error.shot];
      const shotAcknowledged = clean(receipt?.action_id) === error.actionId
        && ["queued", "running", "complete", "failed", "cancelled"].includes(clean(receipt?.status));
      if (shotAcknowledged || acknowledgementId === error.actionId) {
        errors.delete(key);
        result.readReleased = true;
      }
    }
  }
  if (!acknowledgementId) return result;

  const operationActionId = clean(container.__hmbPickerOperationActionId);
  if (operationActionId && acknowledgementId === operationActionId) {
    result.operationSubmissionReleased = hmbClearPickerCommandSubmission(container, operationActionId);
    if (container.__hmbPickerOperationGuardTimer) {
      try { clearTimeout(container.__hmbPickerOperationGuardTimer); } catch (_error) {}
      delete container.__hmbPickerOperationGuardTimer;
    }
  }

  const readActionId = clean(container.__hmbReadActionId);
  if (!(requests instanceof Map) && readActionId && acknowledgementId === readActionId) {
    container.__hmbReadCommandPending = false;
    container.__hmbReadActionId = "";
    if (container.__hmbReadAckTimer) {
      try { clearTimeout(container.__hmbReadAckTimer); } catch (_error) {}
      delete container.__hmbReadAckTimer;
    }
    result.readReleased = true;
  }

  const originalActionId = clean(container.__hmbOriginalActionId);
  if (originalActionId && acknowledgementId === originalActionId) {
    container.__hmbOriginalCommandPending = false;
    if (container.__hmbOriginalAckTimer) {
      try { clearTimeout(container.__hmbOriginalAckTimer); } catch (_error) {}
      delete container.__hmbOriginalAckTimer;
    }
    const status = clean(state.status).toUpperCase();
    const sceneStage = clean(state.scene_stage).toUpperCase();
    const originalTerminal = (
      ["FAILED", "CANCELLED"].includes(status)
      || ["FAILED", "LOAD_FAILED", "CANCELLED", "STALE_RESULT_DISCARDED"].includes(sceneStage)
      || (
        ["OUTLINER_READY", "VIDEO_READY"].includes(status)
        && ["OUTLINER_READY", "VIDEO_READY"].includes(sceneStage)
        && clean(state.operation_kind) !== "render_original_preview"
        && Number(state.active_process_pid || 0) <= 0
      )
    );
    if (originalTerminal) {
      container.__hmbOriginalActionId = "";
      delete container.__hmbOriginalRequestedEnabled;
    }
    result.originalReleased = true;
  }
  return result;
}

export function hmbApplyPickerCommandGuardToDom(container, busy, action = "") {
  if (!container?.querySelector) return false;
  const pending = !!busy;
  const pendingAction = clean(action);
  const controls = [
    "#read-scene",
    "#stop-read",
    "#run-video",
    "#create-snapshot",
    "#delete-snapshot",
    "#browse-maya-scene",
    "#maya-scene-path",
    "#playblast-resolution",
    "#playblast-custom-resolution",
    "#original-preview-toggle",
    "#mask-playblast-toggle",
    "#depth-playblast-toggle",
    "#motion-guide-toggle",
    "#shot-selector",
  ];
  if (pending) {
    for (const selector of controls) {
      const control = container.querySelector(selector);
      if (control && control.dataset?.pickerAction !== "stop") control.disabled = true;
    }
    for (const control of container.querySelectorAll?.("[data-camera-path], [data-color]") || []) {
      control.disabled = true;
    }
  }
  for (const [selector, command] of [
    ["#run-video", "run_video"],
    ["#create-snapshot", "render_snapshot"],
    ["#delete-snapshot", "delete_snapshot"],
  ]) {
    const control = container.querySelector(selector);
    if (!control) continue;
    if (pending && pendingAction === command) control.setAttribute?.("aria-busy", "true");
    else control.removeAttribute?.("aria-busy");
  }
  return true;
}

export function hmbApplyPickerCommandAvailabilityToDom(container, availability = {}) {
  if (!container?.querySelector) return false;
  const mapping = [
    ["#read-scene", "readEnabled"],
    ["#stop-read", "stopEnabled"],
    ["#create-snapshot", "snapshotEnabled"],
    ["#delete-snapshot", "snapshotDeleteEnabled"],
  ];
  for (const [selector, field] of mapping) {
    const control = container.querySelector(selector);
    if (control) control.disabled = !availability[field];
  }
  return true;
}

export function hmbApplyPickerOutputChoicesToDom(container, state, disabled = false) {
  if (!container?.querySelector) return false;
  const rangePanel = container.querySelector(".depth-range-settings");
  if (rangePanel) rangePanel.hidden = !state?.depth_enabled;
  const rangeControl = container.querySelector("#depth-distance-range");
  if (rangeControl) rangeControl.disabled = !!disabled;
  const choices = [
    ["#original-preview-toggle", !!state?.original_enabled],
    ["#mask-playblast-toggle", state?.mask_enabled !== false],
    ["#depth-playblast-toggle", !!state?.depth_enabled],
    ["#motion-guide-toggle", !!state?.motion_guide_enabled],
  ];
  let changed = false;
  for (const [selector, checked] of choices) {
    const control = container.querySelector(selector);
    if (!control) continue;
    if (!!control.checked !== checked) {
      control.checked = checked;
      changed = true;
    }
    if (!!control.disabled !== !!disabled) {
      control.disabled = !!disabled;
      changed = true;
    }
  }
  return changed;
}

function setSlotBindings(state, slot, bindings) {
  return {
    ...state,
    slot_assignments: Array.from({ length: state.active_slot_count }, (_, index) => {
      const currentSlot = index + 1;
      return {
        video_slot: currentSlot,
        bindings: hmbDedupePickerBindings(
          currentSlot === slot ? bindings : selectedBindings(state, currentSlot),
          currentSlot,
        ),
      };
    }),
  };
}

export function hmbNormalizePickerMarkerCatalog(markerCatalog) {
  const raw = markerCatalog && typeof markerCatalog === "object" ? markerCatalog : {};
  const rows = (items) => (Array.isArray(items) ? items : []).map((item) => ({
    ...item,
    name: clean(item?.name),
    kind: clean(item?.kind).toLowerCase()
      || (FALLBACK_PATTERN_MARKER_OPTIONS.includes(clean(item?.name)) ? "pattern" : "solid"),
  })).filter((item) => item.name);
  let actor = rows(raw.character);
  const background = rows(raw.background);
  let ghost = background.filter((item) => item.kind === "solid");
  let object = background.filter((item) => item.kind === "pattern");
  const supported = (object.length === 4 || object.length === FALLBACK_PATTERN_MARKER_OPTIONS.length) && (
    (actor.length === 7 && ghost.length === 3)
    || (actor.length === 8 && ghost.length === 4)
    || (actor.length === 10 && ghost.length === 5)
    || (actor.length === 10 && ghost.length === 7)
    || (actor.length === FALLBACK_ACTOR_MARKER_OPTIONS.length && ghost.length === FALLBACK_GHOST_MARKER_OPTIONS.length)
  );
  // Earlier catalogs are prefixes of each solid group. Append only the missing
  // tail, retaining old rows (including RGB and pattern IDs) and their order.
  const newActors = FALLBACK_ACTOR_MARKER_OPTIONS.slice(actor.length);
  const newGhosts = FALLBACK_GHOST_MARKER_OPTIONS.slice(ghost.length);
  const newPatterns = FALLBACK_PATTERN_MARKER_OPTIONS.slice(object.length);
  const names = [...actor, ...ghost, ...object].map((item) => item.name);
  if (!supported || new Set(names).size !== names.length
      || [...newActors, ...newGhosts, ...newPatterns].some((name) => names.includes(name))) {
    actor = FALLBACK_ACTOR_MARKER_OPTIONS.map((name) => ({ name, kind: "solid" }));
    ghost = FALLBACK_GHOST_MARKER_OPTIONS.map((name) => ({ name, kind: "solid" }));
    object = FALLBACK_PATTERN_MARKER_OPTIONS.map((name) => ({ name, kind: "pattern" }));
  } else {
    for (const name of newActors) actor.push({ name, kind: "solid" });
    for (const name of newGhosts) ghost.push({ name, kind: "solid" });
    for (const name of newPatterns) object.push({ name, kind: "pattern" });
  }
  return {
    schema: "hmb-marker-catalog",
    version: Math.max(MARKER_CATALOG_VERSION, Number(raw.version) || 0),
    character: actor,
    background: [...ghost, ...object],
    options: [...actor, ...ghost, ...object].map((item) => item.name),
  };
}

function markerCatalogRows(markerCatalog) {
  const catalog = hmbNormalizePickerMarkerCatalog(markerCatalog);
  return [
    ...(Array.isArray(catalog.character) ? catalog.character : []),
    ...(Array.isArray(catalog.background) ? catalog.background : []),
  ];
}

export function hmbPickerPaletteGroups(markerCatalog) {
  const catalog = hmbNormalizePickerMarkerCatalog(markerCatalog);
  const characterRows = Array.isArray(catalog.character) ? catalog.character : [];
  const backgroundRows = Array.isArray(catalog.background) ? catalog.background : [];
  const names = (rows) => rows.map((item) => clean(item?.name)).filter(Boolean);
  const actor = names(characterRows);
  const ghost = names(backgroundRows.filter(
    (item) => clean(item?.kind).toLowerCase() === "solid",
  ));
  const object = names(backgroundRows.filter(
    (item) => clean(item?.kind).toLowerCase() === "pattern",
  ));
  return { actor, ghost, object };
}

export function hmbPickerMarkerAllowsRepeat(name, markerCatalog) {
  const markerName = clean(name);
  const rows = markerCatalogRows(markerCatalog);
  return rows.some(item => clean(item?.name) === markerName)
    || FALLBACK_MARKER_OPTIONS.includes(markerName);
}

function markerRgb(name, markerCatalog) {
  const row = markerCatalogRows(markerCatalog).find((item) => clean(item?.name) === clean(name));
  if (row?.kind !== "solid") return null;
  const source = Array.isArray(row?.rgb) && row.rgb.length === 3 ? row.rgb : COLOR_RGB[name];
  if (!Array.isArray(source) || source.length !== 3 || !source.every(Number.isFinite)) return null;
  return source.map((channel) => {
    const numeric = Number(channel);
    const scaled = numeric >= 0 && numeric <= 1 ? numeric * 255 : numeric;
    return Math.max(0, Math.min(255, Math.round(scaled)));
  });
}

export function hmbPickerMarkerLabel(name, language) {
  return language === "ko" && Object.hasOwn(MARKER_LABELS_KO, name) ? MARKER_LABELS_KO[name] : (name || "");
}

export function hmbPickerColorStyle(name, markerCatalog) {
  if (name === "Contrast Checker") return "background:repeating-conic-gradient(#081840 0 25%,#ffd600 0 50%) 0 0/12px 12px";
  if (name === "Direction Checker") return "background-color:#000;background-image:linear-gradient(45deg,#fff 25%,transparent 25%),linear-gradient(-45deg,#fff 25%,transparent 25%),linear-gradient(45deg,transparent 75%,#fff 75%),linear-gradient(-45deg,transparent 75%,#fff 75%);background-size:10px 10px;background-position:0 0,0 5px,5px -5px,-5px 0";
  if (name === "Sky Grid") return "background-color:#5cb8ff;background-image:linear-gradient(rgba(255,255,255,.9) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.9) 1px,transparent 1px);background-size:7px 7px";
  if (name === "Floor Grid") return "background-color:#ad925f;background-image:linear-gradient(#ffe9a6 1px,transparent 1px),linear-gradient(90deg,#ffe9a6 1px,transparent 1px);background-size:7px 7px";
  if (name === "Position Pattern") return "background:conic-gradient(from 45deg,#ff4d4d 0 25%,#52d68b 0 50%,#4a74ff 0 75%,#ffe04a 0)";
  const rgb = markerRgb(name, markerCatalog) || [100, 116, 139];
  return `background:rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;
}

function hmbPickerComposedParent(element) {
  if (!element) return null;
  if (element.parentElement) return element.parentElement;
  try {
    const root = element.getRootNode?.();
    if (root?.host && root.host !== element) return root.host;
  } catch (_error) {}
  try {
    const frameElement = element.ownerDocument?.defaultView?.frameElement;
    if (frameElement && frameElement !== element) return frameElement;
  } catch (_error) {}
  return null;
}

// Read-only boundary guard used while classifying host measurement wrappers
// and Picker-owned parameter branches. It must never be used as a writable
// shell fallback: an unknown Editor DOM stops at the first known canvas/node
// boundary and all geometry mutations remain scoped to the exact node finder.
function hmbPickerIsOuterCanvasOrNode(element) {
  if (!element) return true;
  const ownerDocument = element.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (element === ownerDocument?.body || element === ownerDocument?.documentElement) return true;
  const className = String(element.className || "").toLowerCase();
  const testId = String(element.getAttribute?.("data-testid") || "").toLowerCase();
  const role = String(element.getAttribute?.("role") || "").toLowerCase();
  return Boolean(
    className.includes("react-flow__node")
    || className.includes("react-flow__pane")
    || className.includes("react-flow__viewport")
    || className.includes("react-flow__renderer")
    || className.includes("react-flow__selection")
    || testId === "node"
    || testId.includes("react-flow")
    || role === "application"
  );
}

export function hmbFindVideoPickerReactFlowNode(container) {
  if (!container) return null;
  try {
    const closest = container.closest?.(".react-flow__node");
    if (closest) return closest;
  } catch (_error) {}
  let current = hmbPickerComposedParent(container);
  for (let index = 0; current && index < 48; index += 1) {
    const className = String(current.className || "").toLowerCase();
    const testId = String(current.getAttribute?.("data-testid") || "").toLowerCase();
    if (className.includes("react-flow__node") || testId === "node") return current;
    if (className.includes("react-flow__pane") || className.includes("react-flow__viewport")) return null;
    current = hmbPickerComposedParent(current);
  }
  return null;
}

function findReactFlowNode(container) {
  return hmbFindVideoPickerReactFlowNode(container);
}

function hmbVideoPickerRegistryScope(container, shell) {
  let current = hmbPickerComposedParent(shell);
  for (let depth = 0; current && depth < 48; depth += 1) {
    try {
      const classList = current.classList;
      const className = String(current.className || "").toLowerCase();
      if (
        classList?.contains?.("react-flow")
        || (className.includes("react-flow") && !className.includes("react-flow__node"))
        || current.hasAttribute?.("data-workflow-id")
        || current.hasAttribute?.("data-flow-id")
      ) return current;
    } catch (_error) {}
    current = hmbPickerComposedParent(current);
  }
  return container?.ownerDocument
    || shell?.ownerDocument
    || (typeof document !== "undefined" ? document : globalThis);
}

function hmbVideoPickerRegistryScopeKey(container, shell) {
  const scope = hmbVideoPickerRegistryScope(container, shell);
  if (!scope || (typeof scope !== "object" && typeof scope !== "function")) return "global";
  let scopeId = hmbVideoPickerRegistryScopeIds.get(scope);
  if (!scopeId) {
    scopeId = ++hmbVideoPickerRegistryScopeSequence;
    hmbVideoPickerRegistryScopeIds.set(scope, scopeId);
  }
  return String(scopeId);
}

function hmbVideoPickerRegistryNodeShellKey(shell) {
  if (!shell || (typeof shell !== "object" && typeof shell !== "function")) return "unknown";
  let shellId = hmbVideoPickerRegistryNodeShellIds.get(shell);
  if (!shellId) {
    shellId = ++hmbVideoPickerRegistryNodeShellSequence;
    hmbVideoPickerRegistryNodeShellIds.set(shell, shellId);
  }
  return String(shellId);
}

function hmbVideoPickerStrongRegistrySet(registry, identity, value) {
  if (!identity || typeof identity !== "string") return false;
  if (registry.has(identity)) registry.delete(identity);
  registry.set(identity, value);
  while (registry.size > HMB_VIDEO_PICKER_STRONG_REGISTRY_LIMIT) {
    const oldestIdentity = registry.keys().next().value;
    if (oldestIdentity == null) break;
    registry.delete(oldestIdentity);
  }
  return true;
}

function hmbVideoPickerStrongRegistryRead(registry, identity) {
  if (!identity || typeof identity !== "string" || !registry.has(identity)) {
    return { found: false, value: null };
  }
  const value = registry.get(identity);
  // Reads refresh recency so an actively remounting node is not evicted by
  // unrelated workflow churn.
  registry.delete(identity);
  registry.set(identity, value);
  return { found: true, value };
}

function hmbDeleteVideoPickerStrongRegistryIdentity(identity) {
  if (!identity || typeof identity !== "string") return false;
  const removedView = hmbVideoPickerViewModeRegistry.delete(identity);
  const removedGeometry = hmbVideoPickerExpandedGeometryRegistry.delete(identity);
  return removedView || removedGeometry;
}

function hmbMigrateVideoPickerStrongRegistryIdentity(previousIdentity, nextIdentity) {
  if (
    !previousIdentity
    || !nextIdentity
    || previousIdentity === nextIdentity
    || typeof previousIdentity !== "string"
    || typeof nextIdentity !== "string"
  ) return false;
  let migrated = false;
  for (const registry of [
    hmbVideoPickerViewModeRegistry,
    hmbVideoPickerExpandedGeometryRegistry,
  ]) {
    if (!registry.has(previousIdentity)) continue;
    const previousValue = registry.get(previousIdentity);
    registry.delete(previousIdentity);
    if (!registry.has(nextIdentity)) {
      hmbVideoPickerStrongRegistrySet(registry, nextIdentity, previousValue);
    }
    migrated = true;
  }
  return migrated;
}

function hmbVideoPickerTempFinalNodeIdRename(previousNodeId, nextNodeId) {
  const previous = clean(previousNodeId);
  const next = clean(nextNodeId);
  return previous.endsWith("_temp") && next === previous.slice(0, -5);
}

function hmbVideoPickerIdentityDescriptor(container) {
  const shell = findReactFlowNode(container) || videoPickerNodeRoot(container);
  if (!shell) return null;
  const runtimeId = clean(container?.__hmbVideoPickerRuntimeInstanceId);
  if (!runtimeId) return null;
  const nodeId = clean(
    shell.getAttribute?.("data-id")
    || shell.getAttribute?.("data-node-id")
    || shell.getAttribute?.("data-nodeid"),
  );
  const scopeKey = hmbVideoPickerRegistryScopeKey(container, shell);
  const stableNodeId = nodeId && !nodeId.endsWith("_temp") ? nodeId : "";
  return {
    shell,
    runtimeId,
    nodeId,
    scopeKey,
    identity: stableNodeId
      ? `scope:${scopeKey}:id:${stableNodeId}:runtime:${runtimeId}`
      : `scope:${scopeKey}:shell:${hmbVideoPickerRegistryNodeShellKey(shell)}:runtime:${runtimeId}`,
  };
}

export function hmbBindVideoPickerRuntimeIdentity(container, runtimeInstanceId) {
  if (!container) return { changed: false, hydrationReset: false };
  const nextRuntimeId = clean(runtimeInstanceId);
  const previousRuntimeId = clean(container.__hmbVideoPickerRuntimeInstanceId);
  const recordedRuntimeId = clean(container.__hmbVideoPickerRegistryRuntimeId);
  // A transient host echo without runtime identity is not authority to erase a
  // live controller's choice. The initial empty value simply stays compact.
  if (!nextRuntimeId || nextRuntimeId === previousRuntimeId) {
    if (!previousRuntimeId && !nextRuntimeId) {
      container.__hmbVideoPickerRuntimeInstanceId = "";
    }
    return { changed: false, hydrationReset: false };
  }
  const effectivePreviousRuntimeId = previousRuntimeId || recordedRuntimeId;
  const hydrationReset = !!effectivePreviousRuntimeId
    && effectivePreviousRuntimeId !== nextRuntimeId;
  const migrateUnboundChoice = !effectivePreviousRuntimeId;
  const previousIdentity = container.__hmbVideoPickerRegistryIdentity
    || (previousRuntimeId ? hmbVideoPickerNodeIdentity(container) : null);
  const rememberedExpanded = typeof container.__hmbVideoPickerExpanded === "boolean"
    ? container.__hmbVideoPickerExpanded === true
    : null;
  const rememberedGeometry = container.__hmbVideoPickerExpandedGeometry || null;

  container.__hmbVideoPickerRuntimeInstanceId = nextRuntimeId;
  if (hydrationReset) {
    hmbClearPickerReadRequests(container);
    hmbClearPickerNextPoster(container);
    delete container.__hmbPickerPlaybackPositions;
    // React Flow may reuse the same data-id for a newly hydrated Python node.
    // That is a new workflow-load boundary: never copy view/geometry from the
    // previous runtime into its registry identity.
    hmbDeleteVideoPickerStrongRegistryIdentity(previousIdentity);
    delete container.__hmbVideoPickerRegistryIdentity;
    delete container.__hmbVideoPickerRegistryNodeId;
    delete container.__hmbVideoPickerRegistryScopeKey;
    delete container.__hmbVideoPickerRegistryRuntimeId;
    delete container.__hmbVideoPickerExpandedGeometry;
    delete container.__hmbVideoPickerExpandedViewState;
    hmbRememberVideoPickerViewMode(container, false);
  } else if (migrateUnboundChoice) {
    // Some hosts first mount with a blank runtime id and publish the real id in
    // the next echo. Rebind the user's already-visible choice exactly once.
    if (typeof rememberedExpanded === "boolean") {
      hmbRememberVideoPickerViewMode(container, rememberedExpanded);
    }
    if (rememberedGeometry?.properties) {
      hmbRememberVideoPickerExpandedGeometry(container, rememberedGeometry);
    }
  }
  return { changed: true, hydrationReset };
}

export function hmbVideoPickerNodeIdentity(container) {
  // View and expanded-geometry memory may survive controller remounts inside
  // one loaded Python node, but a newly hydrated runtime must always cold-mount
  // compact even when React Flow reuses the same serialized node id.
  const descriptor = hmbVideoPickerIdentityDescriptor(container);
  if (!descriptor) return null;
  const previousIdentity = container.__hmbVideoPickerRegistryIdentity;
  const previousRuntimeId = clean(container.__hmbVideoPickerRegistryRuntimeId);
  const previousNodeId = clean(container.__hmbVideoPickerRegistryNodeId);
  const previousScopeKey = clean(container.__hmbVideoPickerRegistryScopeKey);
  if (previousIdentity && previousIdentity !== descriptor.identity) {
    const safeRename = previousRuntimeId === descriptor.runtimeId
      && previousScopeKey === descriptor.scopeKey
      && hmbVideoPickerTempFinalNodeIdRename(previousNodeId, descriptor.nodeId);
    if (safeRename) {
      hmbMigrateVideoPickerStrongRegistryIdentity(previousIdentity, descriptor.identity);
    } else if (previousRuntimeId && previousRuntimeId !== descriptor.runtimeId) {
      // Defensive fallback for a host reset that replaced the runtime while
      // bypassing the normal binding path.
      hmbDeleteVideoPickerStrongRegistryIdentity(previousIdentity);
    }
  }
  container.__hmbVideoPickerRegistryIdentity = descriptor.identity;
  container.__hmbVideoPickerRegistryNodeId = descriptor.nodeId;
  container.__hmbVideoPickerRegistryScopeKey = descriptor.scopeKey;
  container.__hmbVideoPickerRegistryRuntimeId = descriptor.runtimeId;
  return descriptor.identity;
}

export function hmbVideoPickerStoredViewMode(container) {
  const identity = hmbVideoPickerNodeIdentity(container);
  if (!identity) return null;
  if (typeof identity === "string") {
    const stored = hmbVideoPickerStrongRegistryRead(hmbVideoPickerViewModeRegistry, identity);
    return stored.found ? stored.value === true : null;
  }
  return hmbVideoPickerViewModeFallbackRegistry.has(identity)
    ? hmbVideoPickerViewModeFallbackRegistry.get(identity) === true
    : null;
}

export function hmbRememberVideoPickerViewMode(container, expanded) {
  const resolved = expanded === true;
  const shell = findReactFlowNode(container);
  if (shell) hmbVideoPickerViewModeFallbackRegistry.set(shell, resolved);
  const identity = hmbVideoPickerNodeIdentity(container);
  if (identity) {
    if (typeof identity === "string") {
      hmbVideoPickerStrongRegistrySet(hmbVideoPickerViewModeRegistry, identity, resolved);
    }
    else hmbVideoPickerViewModeFallbackRegistry.set(identity, resolved);
  }
  if (container) container.__hmbVideoPickerExpanded = resolved;
  if (shell) shell.__hmbVideoPickerMeasurementExpanded = resolved;
  return resolved;
}

function hmbVideoPickerExpandedGeometryRegistryEntry(container) {
  const identity = hmbVideoPickerNodeIdentity(container);
  if (!identity) return null;
  if (typeof identity === "string") {
    const stored = hmbVideoPickerStrongRegistryRead(
      hmbVideoPickerExpandedGeometryRegistry,
      identity,
    );
    return stored.found ? stored.value || null : null;
  }
  return hmbVideoPickerExpandedGeometryFallbackRegistry.get(identity) || null;
}

export function hmbRememberVideoPickerExpandedGeometry(container, snapshot) {
  const identity = hmbVideoPickerNodeIdentity(container);
  if (!identity || !snapshot?.properties) return null;
  const stored = {
    properties: Object.fromEntries(Object.entries(snapshot.properties).map(
      ([property, saved]) => [property, {
        value: clean(saved?.value),
        priority: clean(saved?.priority),
      }],
    )),
    actualHeight: Number(snapshot.actualHeight) || 0,
    measuredHeight: Number(snapshot.measuredHeight) || HMB_DEFAULT_NODE_HEIGHT,
  };
  const shell = findReactFlowNode(container);
  if (shell) hmbVideoPickerExpandedGeometryFallbackRegistry.set(shell, stored);
  if (typeof identity === "string") {
    hmbVideoPickerStrongRegistrySet(hmbVideoPickerExpandedGeometryRegistry, identity, stored);
  }
  else hmbVideoPickerExpandedGeometryFallbackRegistry.set(identity, stored);
  return stored;
}

export function hmbVideoPickerRememberedExpandedGeometry(container) {
  const stored = hmbVideoPickerExpandedGeometryRegistryEntry(container);
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!stored?.properties || !shell) return null;
  return {
    ...stored,
    shell,
    properties: Object.fromEntries(Object.entries(stored.properties).map(
      ([property, saved]) => [property, { ...saved }],
    )),
  };
}

function hmbPickerNodeIsSelected(root) {
  if (!root) return false;
  if (root.classList?.contains("selected")) return true;
  if (String(root.getAttribute?.("aria-selected") || "").toLowerCase() === "true") return true;
  if (String(root.getAttribute?.("data-selected") || "").toLowerCase() === "true") return true;
  return Boolean(root.querySelector?.(
    ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
  ));
}

function hmbPickerDeleteEditingTarget(event) {
  return Boolean(event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (hmbPickerDeleteEditingTarget(event)) return false;
  if (!hmbPickerNodeIsSelected(findReactFlowNode(container) || videoPickerNodeRoot(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

const HMB_PICKER_INTERNAL_HEADER_INTERACTIVE_SELECTOR = [
  "button", "input", "select", "textarea", "a", "summary", "[role='button']",
  "[contenteditable='true']", "[contenteditable='']", ".nodrag",
  "video", "audio", "[data-no-picker-toggle]",
].join(",");
const HMB_PICKER_CANVAS_MOTION_INTERACTIVE_SELECTOR = [
  "button", "input", "select", "textarea", "a", "summary", "[role='button']",
  "[contenteditable='true']", "[contenteditable='']", "video", "audio",
  "[data-resize-section]",
].join(",");

function hmbVideoPickerPaintFirstJobs(container, create = false) {
  if (!container) return null;
  if (!(container.__hmbVideoPickerPaintFirstJobs instanceof Map) && create) {
    container.__hmbVideoPickerPaintFirstJobs = new Map();
  }
  return container.__hmbVideoPickerPaintFirstJobs instanceof Map
    ? container.__hmbVideoPickerPaintFirstJobs
    : null;
}

function hmbCancelVideoPickerPaintFirstJobHandles(job) {
  if (!job) return;
  if (job.fallbackTimer != null && typeof clearTimeout === "function") {
    try { clearTimeout(job.fallbackTimer); } catch (_error) {}
  }
  if (typeof cancelAnimationFrame === "function") {
    [job.firstFrame, job.secondFrame].forEach((handle) => {
      if (handle == null) return;
      try { cancelAnimationFrame(handle); } catch (_error) {}
    });
  }
  job.fallbackTimer = null;
  job.firstFrame = null;
  job.secondFrame = null;
}

function hmbSettleVideoPickerPaintFirstTask(container, channel, job, run) {
  if (!container || !job || job.settled) return false;
  const jobs = hmbVideoPickerPaintFirstJobs(container, false);
  if (jobs?.get(channel) !== job) return false;
  job.settled = true;
  hmbCancelVideoPickerPaintFirstJobHandles(job);
  jobs.delete(channel);
  if (!jobs.size) delete container.__hmbVideoPickerPaintFirstJobs;
  if (!run) return true;
  if (container.__hmbVideoPickerDeleted === true) return false;
  job.task(job.token);
  return true;
}

export function hmbVideoPickerPaintFirstTaskPending(container, channel = "default") {
  return !!hmbVideoPickerPaintFirstJobs(container, false)?.get(clean(channel) || "default");
}

export function hmbCancelVideoPickerPaintFirstTask(container, channel = "default") {
  const resolvedChannel = clean(channel) || "default";
  const job = hmbVideoPickerPaintFirstJobs(container, false)?.get(resolvedChannel);
  return hmbSettleVideoPickerPaintFirstTask(container, resolvedChannel, job, false);
}

// Paint local feedback before any normalization, host publication, media load,
// or full-view morph. Two animation frames guarantee a compositor boundary;
// the bounded timer keeps interactions reliable in a background/minimized tab.
// A repeated task on the same channel updates the pending work without moving
// the original deadline, so rapid selection changes coalesce instead of lagging.
export function hmbScheduleVideoPickerPaintFirstTask(
  container,
  channel,
  task,
  fallbackMs = HMB_PICKER_PAINT_FIRST_FALLBACK_MS,
) {
  if (!container || typeof task !== "function") return 0;
  const resolvedChannel = clean(channel) || "default";
  const jobs = hmbVideoPickerPaintFirstJobs(container, true);
  const pending = jobs.get(resolvedChannel);
  if (pending && !pending.settled) {
    pending.task = task;
    pending.token = ++hmbVideoPickerPaintFirstSequence;
    return pending.token;
  }
  const job = {
    token: ++hmbVideoPickerPaintFirstSequence,
    task,
    settled: false,
    firstFrame: null,
    secondFrame: null,
    fallbackTimer: null,
  };
  jobs.set(resolvedChannel, job);
  const run = () => hmbSettleVideoPickerPaintFirstTask(container, resolvedChannel, job, true);
  if (typeof setTimeout === "function") {
    job.fallbackTimer = setTimeout(run, Math.max(0, Number(fallbackMs) || 0));
  }
  if (typeof requestAnimationFrame === "function") {
    job.firstFrame = requestAnimationFrame(() => {
      if (job.settled || hmbVideoPickerPaintFirstJobs(container, false)?.get(resolvedChannel) !== job) return;
      job.secondFrame = requestAnimationFrame(run);
    });
  } else if (job.fallbackTimer == null) {
    run();
  }
  return job.token;
}

function hmbPickerEventPath(event) {
  try {
    const path = event?.composedPath?.();
    if (Array.isArray(path) && path.length) return path;
  } catch (_error) {}
  const path = [];
  let current = event?.target || null;
  while (current && path.length < 48) {
    path.push(current);
    current = hmbPickerComposedParent(current);
  }
  return path;
}

// The purple React Flow title bar remains entirely host-owned.  VideoPicker's
// compact/full switch is scoped to the fixed internal red header: its blank
// brand surface toggles, while every actual control and the widget body remain
// ordinary interactive/no-op double-click targets.
export function hmbVideoPickerInternalHeaderDoubleClickTarget(container, event) {
  if (!container || event?.type !== "dblclick" || Number(event?.button || 0) !== 0) return null;
  const rawTarget = event?.target || null;
  const target = rawTarget?.nodeType === 3 ? rawTarget.parentElement : rawTarget;
  if (!target || !container.contains?.(target)) return null;
  if (target.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return null;
  const header = target.closest?.(".top[data-picker-toggle-surface='header']") || null;
  if (!header || !container.contains?.(header)) return null;
  try {
    const interactive = target.closest?.(HMB_PICKER_INTERNAL_HEADER_INTERACTIVE_SELECTOR) || null;
    if (interactive && header.contains?.(interactive)) return null;
  } catch (_error) { return null; }
  return header;
}

export function hmbInstallVideoPickerInternalHeaderToggle(container, cleanupList, onToggle) {
  if (!container?.addEventListener || !Array.isArray(cleanupList) || typeof onToggle !== "function") {
    return false;
  }
  const captureInternalHeaderDoubleClick = (event) => {
    if (!hmbVideoPickerInternalHeaderDoubleClickTarget(container, event)) return;
    event.preventDefault?.();
    event.stopImmediatePropagation?.();
    event.stopPropagation?.();
    onToggle(event);
  };
  container.addEventListener("dblclick", captureInternalHeaderDoubleClick, true);
  cleanupList.push(() => {
    container.removeEventListener?.("dblclick", captureInternalHeaderDoubleClick, true);
  });
  return true;
}

const hmbHandledVideoAssetSelectionEvents = new WeakSet();

function hmbClaimVideoAssetSelectionEvent(event) {
  if (!event || (typeof event !== "object" && typeof event !== "function")) return false;
  if (hmbHandledVideoAssetSelectionEvents.has(event)) return false;
  hmbHandledVideoAssetSelectionEvents.add(event);
  return true;
}

export function hmbInstallVideoAssetRootDelegation(container, handlers = {}, cleanupList = []) {
  if (!container?.addEventListener || !Array.isArray(cleanupList)) return false;
  const delegationEnabled = () => (
    typeof handlers.enabled === "function" ? handlers.enabled() !== false : handlers.enabled !== false
  );
  const delegatedClick = (event) => {
    // Expanded and compact delegates intentionally coexist on the retained
    // hybrid subtree. An inactive delegate must not claim the physical event
    // before the active view sees it, otherwise one click appears to stall and
    // repeated clicks can look like selection flicker.
    if (!delegationEnabled()) return;
    const target = event?.target;
    if (!target || !container.contains?.(target)) return;
    const play = target.closest?.("[data-play-video-uid]");
    if (play && container.contains?.(play)) {
      handlers.play?.(event, play);
      return;
    }
    const remove = target.closest?.("[data-delete-video-uid]");
    if (remove && container.contains?.(remove)) {
      handlers.remove?.(event, remove);
      return;
    }
    const select = target.closest?.("[data-toggle-video-uid]");
    if (
      select
      && container.contains?.(select)
      && hmbClaimVideoAssetSelectionEvent(event)
    ) handlers.select?.(event, select);
  };
  const delegatedKeydown = (event) => {
    if (!delegationEnabled()) return;
    if (!["Enter", " "].includes(event?.key)) return;
    const select = event?.target?.closest?.("[data-toggle-video-uid]");
    if (!select || !container.contains?.(select) || event?.repeat === true) return;
    // A native button emits its own trusted click for Enter/Space. Handling the
    // keydown as well toggles selected -> deselected -> selected in one user
    // action. Non-button role surfaces still need the keyboard delegate.
    if (clean(select.tagName).toUpperCase() === "BUTTON") return;
    event.preventDefault?.();
    if (hmbClaimVideoAssetSelectionEvent(event)) handlers.select?.(event, select);
  };
  container.addEventListener("click", delegatedClick);
  container.addEventListener("keydown", delegatedKeydown);
  cleanupList.push(() => {
    container.removeEventListener?.("click", delegatedClick);
    container.removeEventListener?.("keydown", delegatedKeydown);
  });
  return true;
}

export function hmbInstallPickerValueControlDelegation(
  container,
  selector,
  attributeName,
  onValue,
  cleanupList = [],
) {
  if (
    !container?.addEventListener
    || !clean(selector)
    || !clean(attributeName)
    || typeof onValue !== "function"
    || !Array.isArray(cleanupList)
  ) return false;
  const delegatedClick = (event) => {
    const rawTarget = event?.target;
    const target = rawTarget?.nodeType === 3 ? rawTarget.parentElement : rawTarget;
    const control = target?.closest?.(selector);
    if (!control || !container.contains?.(control)) return;
    if (control.disabled === true || clean(control.getAttribute?.("aria-disabled")) === "true") return;
    const value = clean(control.getAttribute?.(attributeName));
    if (!value) return;
    onValue(value, event, control);
  };
  container.addEventListener("click", delegatedClick);
  cleanupList.push(() => container.removeEventListener?.("click", delegatedClick));
  return true;
}

export function hmbCancelVideoPickerFileInput(container, expectedToken = "") {
  const session = container?.__hmbVideoImportDialogSession;
  if (!session || (expectedToken && session.token !== expectedToken)) return false;
  session.cleanup();
  if (container.__hmbVideoImportDialogSession !== session) return false;
  delete container.__hmbVideoImportDialogSession;
  delete container.__hmbVideoImportDialogPending;
  delete container.__hmbVideoImportDialogToken;
  delete container.__hmbPendingImportWorkspaceUuid;
  delete container.__hmbPendingImportPreserveEditWorkspace;
  return true;
}

export function hmbOpenVideoPickerFileInput(container, workspaceUuidValue) {
  const workspaceUuid = hmbUuid(workspaceUuidValue);
  const input = container?.querySelector?.("#import-video-asset") || null;
  if (!workspaceUuid || !input?.click || container.__hmbVideoPickerDeleted === true
      || container.__hmbVideoImportDialogPending === true) return false;
  const token = `${workspaceUuid}:${Date.now()}:${Math.random().toString(16).slice(2, 8)}`;
  const view = input.ownerDocument?.defaultView || globalThis;
  let focusTimer = null, sawBlur = false;
  const cancel = () => hmbCancelVideoPickerFileInput(container, token);
  const blur = () => { sawBlur = true; };
  const focus = () => {
    if (!sawBlur || container.__hmbVideoImportDialogSession?.token !== token) return;
    if (focusTimer !== null) view.clearTimeout(focusTimer);
    // Older desktop hosts may omit input.cancel. Only a real window blur /
    // return can retire an empty chooser, after the native change event queue.
    // Time spent choosing files never expires the captured Shot owner.
    focusTimer = view.setTimeout(() => {
      focusTimer = null;
      if (container.__hmbVideoImportDialogSession?.token === token && !input.files?.length) cancel();
    }, 100);
  };
  const session = { token, input, workspaceUuid,
    preserveEditWorkspace: container.__hmbPendingImportPreserveEditWorkspace === true,
    cleanup() {
      if (focusTimer !== null) view.clearTimeout(focusTimer);
      input.removeEventListener?.("cancel", cancel);
      view.removeEventListener?.("blur", blur);
      view.removeEventListener?.("focus", focus);
    },
  };
  container.__hmbVideoImportDialogSession = session;
  container.__hmbVideoImportDialogPending = true;
  container.__hmbVideoImportDialogToken = token;
  container.__hmbPendingImportWorkspaceUuid = workspaceUuid;
  input.addEventListener?.("cancel", cancel);
  view.addEventListener?.("blur", blur);
  view.addEventListener?.("focus", focus);
  try { input.value = ""; } catch (_error) {}
  try {
    input.click();
  } catch (_error) {
    cancel();
    return false;
  }
  return true;
}

export function hmbConsumeVideoPickerFileInputTarget(container, _fallbackWorkspaceUuid = "", sourceInput = null) {
  const session = container?.__hmbVideoImportDialogSession;
  if (!session || container.__hmbVideoPickerDeleted === true
      || session.token !== container.__hmbVideoImportDialogToken
      || (sourceInput && sourceInput !== session.input)) return "";
  const workspaceUuid = hmbUuid(session.workspaceUuid);
  hmbCancelVideoPickerFileInput(container, session.token);
  return workspaceUuid;
}

export function hmbEnforceVideoPickerLoadSurfaces(
  container,
  expanded = false,
  activeWorkspaceUuid = "",
) {
  const buttons = Array.from(container?.querySelectorAll?.("#import-video-button") || []);
  const keepButton = expanded
    ? (buttons.find((button) => button.closest?.("[data-video-assets-toolbar]")) || buttons[0] || null)
    : null;
  for (const button of buttons) {
    if (button !== keepButton) button.remove?.();
  }
  if (keepButton) {
    keepButton.setAttribute?.("data-picker-shot-load", hmbUuid(activeWorkspaceUuid));
  }
  const inputs = Array.from(container?.querySelectorAll?.("#import-video-asset") || []);
  const keepInput = inputs[0] || null;
  for (const input of inputs.slice(1)) input.remove?.();
  return {
    visibleLoadButtonCount: keepButton ? 1 : 0,
    sharedInputCount: keepInput ? 1 : 0,
  };
}

// Repeated shot publications and media events can describe the same control.
// Compare live DOM values so external edits and language changes still win.
function hmbPatchPickerLabel(element, text) {
  if (!element || element.textContent === text) return;
  const node = element.firstChild;
  if (text && node?.nodeType === 3 && node === element.lastChild) node.data = text;
  else element.textContent = text;
}

function hmbPatchPickerAttribute(element, name, value) {
  if (element && element.getAttribute?.(name) !== value) element.setAttribute?.(name, value);
}

function hmbPatchPickerProperty(element, name, value) {
  if (element && element[name] !== value) element[name] = value;
}

export function hmbSyncVideoPickerPlayButtonState(
  container,
  activeUid = "",
  playing = false,
  tr = TEXT.en,
) {
  const sourcePreview = container?.__hmbPickerToolsPreview;
  const resolvedActiveUid = sourcePreview?.source_preview && clean(sourcePreview.uid) === clean(activeUid)
    ? clean(sourcePreview.asset?.video_uid) : clean(activeUid);
  const copy = tr && typeof tr === "object" ? tr : TEXT.en;
  let activeCount = 0;
  for (const button of container?.querySelectorAll?.("[data-play-video-uid]") || []) {
    const uid = clean(button.getAttribute?.("data-play-video-uid"));
    const active = !!playing && !!resolvedActiveUid && uid === resolvedActiveUid;
    const title = clean(button.getAttribute?.("data-video-title"));
    const actionLabel = active ? (copy.pauseVideo || "Pause") : (copy.playVideo || "Play");
    hmbPatchPickerLabel(button, active ? "Ⅱ" : "▶");
    hmbPatchPickerAttribute(button, "aria-pressed", String(active));
    hmbPatchPickerAttribute(button, "aria-label", `${title ? `${title}: ` : ""}${actionLabel}`);
    button.closest?.(".video-asset-thumb,.compact-shot-thumb")
      ?.classList?.toggle?.("is-playing", active);
    if (active) activeCount += 1;
  }
  return activeCount;
}

function hmbVideoPickerRequestedPlaybackUid(container) {
  return clean(container?.__hmbVideoPickerRequestedPlaybackUid);
}

function hmbSetVideoPickerPlaybackRequest(container, uidValue = "", requested = false) {
  if (!container) return "";
  const uid = requested ? clean(uidValue) : "";
  if (uid) container.__hmbVideoPickerRequestedPlaybackUid = uid;
  else delete container.__hmbVideoPickerRequestedPlaybackUid;
  return uid;
}

function hmbVideoPickerPlaybackIntent(container) {
  const intent = container?.__hmbVideoPickerPlaybackIntent;
  return intent && typeof intent === "object" ? intent : null;
}

export function hmbVideoPickerActivePlaybackUid(container) {
  const intent = hmbVideoPickerPlaybackIntent(container);
  if (intent?.media && clean(intent.uid)) return clean(intent.uid);
  const candidates = [
    container?.querySelector?.("#picker-video") || null,
    container?.__hmbCompactSharedVideoPlayer || null,
  ].filter((media, index, rows) => media && rows.indexOf(media) === index);
  const playing = candidates.find((media) => !media.paused && !media.ended) || null;
  return clean(playing?.getAttribute?.("data-video-uid"));
}

export function hmbPinVideoPickerActivePlaybackPreview(state, container) {
  const activePlaybackUid = hmbVideoPickerActivePlaybackUid(container);
  if (!activePlaybackUid) return state;
  const pinned = hmbPreviewVideoAsset(state, activePlaybackUid);
  return clean(pinned?.preview_video_uid || pinned?.selected_video_uid) === activePlaybackUid
    ? pinned
    : state;
}

function hmbVideoPickerSourceSwapPauseMarker(media) {
  const marker = media?.__hmbPickerSourceSwapPausePending;
  if (!marker || typeof marker !== "object") return null;
  return marker;
}

function hmbClearVideoPickerSourceSwapPauseMarker(media, requestToken = null) {
  const marker = media?.__hmbPickerSourceSwapPausePending;
  if (!marker || typeof marker !== "object") return false;
  if (!marker || (requestToken && marker.token !== requestToken)) return false;
  delete media.__hmbPickerSourceSwapPausePending;
  return true;
}

function hmbRecordVideoPickerPauseDebt(media, requestToken = null, sourceValue = "") {
  if (!media) return null;
  const retained = hmbVideoPickerSourceSwapPauseMarker(media);
  const marker = {
    source: clean(sourceValue || media.getAttribute?.("src") || media.src || retained?.source),
    token: requestToken || retained?.token || null,
    pauseDebt: Math.max(0, Number(retained?.pauseDebt || 0)) + 1,
  };
  media.__hmbPickerSourceSwapPausePending = marker;
  return marker;
}

export function hmbConsumeVideoPickerPauseDebt(media) {
  const marker = hmbVideoPickerSourceSwapPauseMarker(media);
  if (!marker || Number(marker.pauseDebt || 0) < 1) return false;
  marker.pauseDebt = Math.max(0, Number(marker.pauseDebt || 0) - 1);
  if (marker.pauseDebt < 1) hmbClearVideoPickerSourceSwapPauseMarker(media);
  return true;
}

function hmbPauseVideoPickerWithDebt(media, requestToken = null) {
  if (!media) return false;
  const wasPlaying = !media.paused && !media.ended;
  if (wasPlaying) hmbRecordVideoPickerPauseDebt(media, requestToken);
  media.pause?.();
  return wasPlaying;
}

export function hmbCancelVideoPickerPendingPreviewStart(container, options = {}) {
  if (!container) return false;
  const preserveSourceProbe = options?.preserveSourceProbe === true;
  const requestToken = container.__hmbPickerPreviewRequestToken || null;
  const frames = container.__hmbPickerPreviewPlaybackFrames;
  let changed = !!requestToken || !!clean(container.__hmbAutoplayVideoUid);
  if (frames instanceof Set) {
    for (const handle of frames) {
      try {
        if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(handle);
      } catch (_error) {}
    }
    changed = frames.size > 0 || changed;
    frames.clear();
  }
  if (!preserveSourceProbe) delete container.__hmbPickerPreviewRequestToken;
  delete container.__hmbAutoplayVideoUid;
  // Transport Pause cancels only the requested autoplay. The retained viewport
  // still has to finish staging the selected Loader card's source; otherwise a
  // later Play could display card B while replaying the old source A.
  if (preserveSourceProbe) {
    const stagedMedia = container.querySelector?.("#picker-video") || null;
    const pendingSource = clean(stagedMedia?.__hmbPendingPickerVideoSource);
    const requestedSource = clean(requestToken?.url);
    const liveSourceStage = !!requestToken
      && !!requestedSource
      && pendingSource === requestedSource
      && (
        typeof stagedMedia?.__hmbPickerCancelProbe === "function"
        || typeof stagedMedia?.__hmbPickerResumeProbe === "function"
        || !!stagedMedia?.__hmbPendingPickerVideoOwner
      );
    // If the probe already applied its source and only a queued autoplay RAF
    // remained, cancelling that RAF completes the request lifecycle too.
    if (requestToken && !liveSourceStage) delete container.__hmbPickerPreviewRequestToken;
    return changed;
  }
  const mediaTargets = [];
  const collect = (root) => {
    if (!root?.querySelectorAll) return;
    for (const media of root.querySelectorAll("video") || []) {
      if (!mediaTargets.includes(media)) mediaTargets.push(media);
    }
  };
  collect(container);
  collect(container.__hmbVideoPickerExpandedFragment);
  collect(container.__hmbVideoPickerCompactFragment);
  const sharedPlayer = container.__hmbCompactSharedVideoPlayer;
  if (sharedPlayer && !mediaTargets.includes(sharedPlayer)) mediaTargets.push(sharedPlayer);
  for (const media of mediaTargets) {
    const cancelProbe = media.__hmbPickerCancelProbe;
    if (typeof cancelProbe === "function") {
      cancelProbe();
      changed = true;
    }
    delete media.__hmbPendingPickerVideoSource;
    delete media.__hmbPendingPickerVideoOwner;
    // A pause already queued by a completed source swap remains media debt until
    // that exact event arrives or the next playback intent inherits it. Event
    // ownership is deterministic even when the host UI thread stalls.
    const marker = hmbVideoPickerSourceSwapPauseMarker(media);
    if (!marker || Number(marker.pauseDebt || 0) < 1) {
      changed = hmbClearVideoPickerSourceSwapPauseMarker(media) || changed;
    }
  }
  return changed;
}

// The Loader owns one card/order/selection contract in both layouts. Playback
// also has one intent, but its visible surface changes with the layout:
// compact uses the card player; expanded uses the viewport player. A generation
// prevents a delayed pause/play rejection from the previous source from
// cancelling the newly requested video on the same reusable <video> element.
export function hmbBeginVideoPickerPlaybackIntent(
  container,
  media,
  uidValue,
  surface = "viewport",
  options = {},
) {
  if (!container || !media) return null;
  const uid = clean(uidValue);
  if (!uid) return null;
  const generation = Number(container.__hmbVideoPickerPlaybackGeneration || 0) + 1;
  container.__hmbVideoPickerPlaybackGeneration = generation;
  const intent = {
    generation,
    uid,
    surface: clean(surface) || "viewport",
    media,
    ignoreNextPause: Math.max(0, Math.floor(Number(options.ignoreNextPause || 0))),
  };
  container.__hmbVideoPickerPlaybackIntent = intent;
  hmbSetVideoPickerPlaybackRequest(container, uid, true);
  return intent;
}

export function hmbConsumeVideoPickerSourceSwapPause(container, media, uidValue = "") {
  const current = hmbVideoPickerPlaybackIntent(container);
  if (
    !current
    || current.media !== media
    || (clean(uidValue) && current.uid !== clean(uidValue))
    || Number(current.ignoreNextPause || 0) < 1
  ) return false;
  current.ignoreNextPause = Math.max(0, Number(current.ignoreNextPause || 0) - 1);
  return true;
}

export function hmbConfirmVideoPickerPlaybackStarted(container, media, uidValue = "") {
  const current = hmbVideoPickerPlaybackIntent(container);
  if (
    !current
    || current.media !== media
    || (clean(uidValue) && current.uid !== clean(uidValue))
  ) return false;
  // Standards-order source-swap pause precedes the new play event. Clear any
  // unused allowance so a later OS/visibility pause remains authoritative.
  current.ignoreNextPause = 0;
  return true;
}

export function hmbVideoPickerPlaybackIntentMatches(container, media, expected = null) {
  const current = hmbVideoPickerPlaybackIntent(container);
  if (!current || current.media !== media) return false;
  if (!expected) return true;
  if (typeof expected === "string") return current.uid === clean(expected);
  return current.generation === Number(expected.generation || 0)
    && current.uid === clean(expected.uid)
    && current.surface === clean(expected.surface);
}

export function hmbCancelVideoPickerPlaybackIntent(container, media = null) {
  if (!container) return false;
  const current = hmbVideoPickerPlaybackIntent(container);
  if (media && current?.media && current.media !== media) return false;
  const changed = !!current || !!hmbVideoPickerRequestedPlaybackUid(container);
  delete container.__hmbVideoPickerPlaybackIntent;
  hmbSetVideoPickerPlaybackRequest(container);
  return changed;
}

export function hmbPauseVideoPickerMedia(container) {
  hmbCancelVideoPickerPendingPreviewStart(container);
  hmbCancelVideoPickerPlaybackIntent(container);
  hmbClearVideoPickerCompactPlaybackFailure(container);
  let paused = 0;
  for (const media of container?.querySelectorAll?.("video") || []) {
    if (!media.paused && !media.ended) paused += 1;
    hmbPauseVideoPickerWithDebt(media);
  }
  hmbSyncVideoPickerPlayButtonState(container);
  return paused;
}

export function hmbInstallVideoPickerShotWorkspaceDelegation(container, handlers = {}, cleanupList = []) {
  if (!container?.addEventListener || !Array.isArray(cleanupList)) return false;
  const inside = (element) => !!element && container.contains?.(element);
  const delegatedClick = (event) => {
    const target = event?.target;
    if (!inside(target)) return;
    const add = target.closest?.("[data-picker-shot-add]");
    if (inside(add)) return handlers.add?.(event, add);
    const load = target.closest?.("[data-picker-shot-load]");
    if (inside(load)) return handlers.load?.(event, load);
    const activate = target.closest?.("[data-picker-shot-activate]");
    if (inside(activate)) return handlers.activate?.(event, activate);
    const rename = target.closest?.("[data-picker-shot-rename]");
    if (inside(rename)) return handlers.rename?.(event, rename);
    const remove = target.closest?.("[data-picker-shot-delete]");
    if (inside(remove)) return handlers.remove?.(event, remove);
    const interactive = target.closest?.("button,input,select,textarea,a,[contenteditable='true'],[contenteditable='']");
    const row = target.closest?.("[data-picker-shot-row]");
    if (!interactive && inside(row)) return handlers.activate?.(event, row);
  };
  const delegatedChange = (event) => {
    const binding = event?.target?.closest?.("[data-picker-shot-bind]");
    if (inside(binding)) handlers.bind?.(event, binding);
  };
  const delegatedKeydown = (event) => {
    const input = event?.target?.closest?.("[data-picker-shot-rename-input]");
    if (inside(input)) handlers.renameKeydown?.(event, input);
  };
  const delegatedFocusout = (event) => {
    const input = event?.target?.closest?.("[data-picker-shot-rename-input]");
    if (inside(input)) handlers.renameBlur?.(event, input);
  };
  container.addEventListener("click", delegatedClick);
  container.addEventListener("change", delegatedChange);
  container.addEventListener("keydown", delegatedKeydown);
  container.addEventListener("focusout", delegatedFocusout);
  cleanupList.push(() => {
    container.removeEventListener?.("click", delegatedClick);
    container.removeEventListener?.("change", delegatedChange);
    container.removeEventListener?.("keydown", delegatedKeydown);
    container.removeEventListener?.("focusout", delegatedFocusout);
  });
  return true;
}

export function hmbSetVideoPickerCanvasMotion(container, active) {
  const root = container?.querySelector?.(".hmbvp");
  if (!root) return false;
  root.setAttribute?.("data-canvas-motion", active ? "true" : "false");
  for (const video of root.querySelectorAll?.("video") || []) {
    if (active) {
      video.__hmbPickerSuspendProbe?.();
      if (!video.__hmbPickerMotionPreload) {
        video.__hmbPickerMotionPreload = clean(video.getAttribute?.("preload") || "metadata");
      }
      if (!Object.prototype.hasOwnProperty.call(video, "__hmbPickerMotionWasPlaying")) {
        video.__hmbPickerMotionWasPlaying = !video.paused && !video.ended;
      }
      hmbPauseVideoPickerWithDebt(video);
      video.setAttribute?.("preload", "none");
    } else {
      const preload = clean(video.__hmbPickerMotionPreload || "none");
      video.setAttribute?.("preload", preload);
      delete video.__hmbPickerMotionPreload;
      const resume = video.__hmbPickerMotionWasPlaying === true;
      delete video.__hmbPickerMotionWasPlaying;
      const resumeProbe = video.__hmbPickerResumeProbe;
      delete video.__hmbPickerResumeProbe;
      const sourceProbePending = !!clean(video.__hmbPendingPickerVideoSource)
        || typeof resumeProbe === "function";
      if (typeof resumeProbe === "function") resumeProbe();
      if (resume && !sourceProbePending) {
        const playResult = video.play?.();
        playResult?.catch?.(() => {});
      }
    }
  }
  return true;
}

export function hmbNormalizePickerHostAncestors(container) {
  // Compatibility export only. Picker never writes adaptive host ancestors.
  return Boolean(container);
}

function hmbPickerElementScaleY(element, measuredRect) {
  if (!element) return 1;
  try {
    const rect = measuredRect === undefined ? element.getBoundingClientRect?.() : measuredRect;
    const cssHeight = Number(element.offsetHeight || 0);
    const visualHeight = Number(rect?.height || 0);
    if (cssHeight > 0 && visualHeight > 0) {
      const scale = visualHeight / cssHeight;
      if (Number.isFinite(scale) && scale > 0.05 && scale < 20) return scale;
    }
  } catch (_error) {}
  return 1;
}

function hmbPickerCssHeight(element, fallback = 0) {
  if (!element) return Math.max(0, Number(fallback) || 0);
  try {
    const value = Number(element.offsetHeight || 0);
    if (Number.isFinite(value) && value > 0) return value;
  } catch (_error) {}
  try {
    const styleHeight = parseFloat(element.style?.height || "");
    if (Number.isFinite(styleHeight) && styleHeight > 0) return styleHeight;
  } catch (_error) {}
  try {
    const rect = element.getBoundingClientRect?.();
    const visualHeight = Number(rect?.height || 0);
    const scale = hmbPickerElementScaleY(element);
    if (Number.isFinite(visualHeight) && visualHeight > 0) return visualHeight / Math.max(0.05, scale);
  } catch (_error) {}
  return Math.max(0, Number(fallback) || 0);
}

function hmbPickerComputedStyle(element) {
  try {
    const view = element?.ownerDocument?.defaultView || window;
    return element && view.getComputedStyle ? view.getComputedStyle(element) : null;
  } catch (_error) {}
  return null;
}

function hmbPickerStyleNumber(style, property, fallback = 0) {
  const value = style ? parseFloat(style[property] || "") : NaN;
  return Number.isFinite(value) ? value : Number(fallback) || 0;
}

function hmbPickerBorderHeight(element) {
  const style = hmbPickerComputedStyle(element);
  return hmbPickerStyleNumber(style, "borderTopWidth", 1)
    + hmbPickerStyleNumber(style, "borderBottomWidth", 1);
}

function hmbPickerIsVerticallyStacked(parent) {
  try {
    const style = parent && window.getComputedStyle ? window.getComputedStyle(parent) : null;
    const display = String(style?.display || "").toLowerCase();
    const direction = String(style?.flexDirection || "").toLowerCase();
    if (display.includes("flex")) return !direction.startsWith("row");
    if (display.includes("grid")) {
      const columns = String(style?.gridTemplateColumns || "").trim();
      return !columns || columns === "none" || columns.split(/\s+/).length <= 1;
    }
  } catch (_error) {}
  return true;
}

function hmbPickerPreviousSiblingHeight(parent, current) {
  if (!parent || !current || !hmbPickerIsVerticallyStacked(parent)) return 0;
  let total = 0;
  try {
    for (let sibling = parent.firstElementChild; sibling && sibling !== current; sibling = sibling.nextElementSibling) {
      if (
        sibling.getAttribute?.("data-hmb-maya-picker-bridge") === "true"
        || sibling.getAttribute?.("aria-hidden") === "true"
      ) {
        continue;
      }
      const style = window.getComputedStyle ? window.getComputedStyle(sibling) : null;
      const display = String(style?.display || "").toLowerCase();
      const position = String(style?.position || "").toLowerCase();
      if (display === "none" || position === "absolute" || position === "fixed") continue;
      total += hmbPickerCssHeight(sibling, 0);
      total += parseFloat(style?.marginTop || "0") || 0;
      total += parseFloat(style?.marginBottom || "0") || 0;
    }
  } catch (_error) {}
  return Math.max(0, total);
}

export function hmbPickerNaturalTopInset(container, shell) {
  if (!container || !shell) return 0;
  let total = 0;
  let current = container;
  for (let depth = 0; current && current !== shell && depth < 12; depth += 1) {
    const parent = current.parentElement;
    if (!parent) break;
    total += hmbPickerPreviousSiblingHeight(parent, current);
    const style = hmbPickerComputedStyle(parent);
    total += hmbPickerStyleNumber(style, "paddingTop");
    total += hmbPickerStyleNumber(style, "borderTopWidth");
    current = parent;
  }
  return current === shell ? Math.max(0, Math.ceil(total)) : 0;
}

function hmbPickerSectionRequiredHeight(section, fallback = 96) {
  if (!section) return Math.max(0, Number(fallback) || 0);
  let value = 0;
  try {
    const inlineHeight = parseFloat(section.style?.height || "");
    if (Number.isFinite(inlineHeight) && inlineHeight > 0) value = inlineHeight;
  } catch (_error) {}
  if (!(value > 0)) value = hmbPickerCssHeight(section, fallback);
  const minimum = hmbPickerStyleNumber(hmbPickerComputedStyle(section), "minHeight", fallback);
  return Math.max(Number(fallback) || 0, minimum || 0, value || 0);
}

function hmbPickerRightStackRequiredHeight(stack, style) {
  if (!stack) return 0;
  const sections = Array.from(stack.querySelectorAll?.(".side-section") || []);
  if (!sections.length) return 0;
  const display = String(style?.display || "").toLowerCase();
  const heights = sections.map((section) => {
    if (section.classList?.contains("video-assets-section")) {
      if (display === "grid") return hmbPickerSectionRequiredHeight(section, 240);
      return Math.max(240, hmbPickerStyleNumber(hmbPickerComputedStyle(section), "minHeight", 240));
    }
    return hmbPickerSectionRequiredHeight(section, 96);
  });
  const gap = parseFloat(style?.rowGap || style?.gap || "8") || 8;
  if (display === "grid") return Math.max(...heights);
  return heights.reduce((sum, value) => sum + value, 0) + gap * Math.max(0, heights.length - 1);
}

function hmbPickerViewportPanelRequiredHeight(container) {
  const panel = container?.querySelector?.(".viewport-panel");
  if (!panel) return 0;
  const toolMode = panel.getAttribute?.("data-picker-tool-mode");
  const editing = toolMode === "crop" || toolMode === "concatenate";
  const fixed = [
    [".snapshot-toolbar", 42],
    [".generate-playblast-toolbar", 42],
    [".panel-title.viewport-title", 34],
    [".video-seekbar", 28],
    [".video-controls", 44],
    [".frame-info-strip", 36],
  ].reduce((sum, entry) => sum + (editing && [".snapshot-toolbar", ".generate-playblast-toolbar"].includes(entry[0]) ? 0 : hmbPickerCssHeight(panel.querySelector?.(entry[0]), entry[1])), 0);
  const toolsPanel = panel.querySelector?.("[data-picker-tools-panel]");
  const toolsStatus = panel.querySelector?.("[data-picker-tools-status]");
  const toolsHeight = (toolsPanel && !toolsPanel.hidden ? hmbPickerCssHeight(toolsPanel, 250) + 12 : 0)
    + (toolsStatus && !toolsStatus.hidden ? hmbPickerCssHeight(toolsStatus, 38) : 0);
  const borders = hmbPickerBorderHeight(panel);
  const explicitHeight = parseFloat(panel.style?.height || "");
  return Math.max(
    HMB_PICKER_VIEWPORT_PANEL_MIN_HEIGHT,
    Number.isFinite(explicitHeight) ? explicitHeight : 0,
    Math.ceil(fixed + toolsHeight + (editing ? 120 : HMB_PICKER_VIEWPORT_STAGE_MIN_HEIGHT) + borders),
  );
}

function hmbPickerOutlinerPanelRequiredHeight(container) {
  const panels = Array.from(container?.querySelectorAll?.(".main-grid > .panel") || []);
  const panel = panels.find((item) => !item.classList?.contains("viewport-panel"));
  if (!panel) return 0;
  const fixed = [
    [".panel-title", 34],
    [".outliner-palette", 82],
    [".outliner-toolbar", 45],
    [".column-head", 28],
    [".depth-range-settings:not([hidden])", 0],
  ].reduce((sum, entry) => sum + hmbPickerCssHeight(panel.querySelector?.(entry[0]), entry[1]), 0);
  const borders = hmbPickerBorderHeight(panel);
  return Math.ceil(fixed + HMB_PICKER_OUTLINER_BODY_MIN_HEIGHT + borders);
}

function hmbPickerCenterStackRequiredHeight(container) {
  const stack = container?.querySelector?.(".center-stack");
  if (!stack) return hmbPickerViewportPanelRequiredHeight(container);
  const viewportHeight = hmbPickerViewportPanelRequiredHeight(container);
  const bottomRow = stack.querySelector?.(".picker-bottom-row");
  const bottomHeight = bottomRow
    ? hmbPickerSectionRequiredHeight(bottomRow, HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log)
    : 0;
  let gap = 8;
  try {
    const style = window.getComputedStyle ? window.getComputedStyle(stack) : null;
    gap = parseFloat(style?.rowGap || style?.gap || "8") || 8;
  } catch (_error) {}
  return viewportHeight + bottomHeight + (bottomHeight > 0 ? gap : 0);
}

function hmbPickerMainGridRequiredHeight(container) {
  const grid = container?.querySelector?.(".main-grid");
  if (!grid) return HMB_PICKER_CONTENT_FALLBACK_HEIGHT;
  const leftHeight = hmbPickerOutlinerPanelRequiredHeight(container);
  const centerHeight = hmbPickerCenterStackRequiredHeight(container);
  const rightStack = container.querySelector?.(".right-stack");
  const rightStyle = hmbPickerComputedStyle(rightStack);
  const rightHeight = hmbPickerRightStackRequiredHeight(rightStack, rightStyle);
  const gridStyle = hmbPickerComputedStyle(grid);
  const gridGap = parseFloat(gridStyle?.rowGap || gridStyle?.gap || "8") || 8;
  const gridPadding = hmbPickerStyleNumber(gridStyle, "paddingTop", gridStyle ? 0 : 8)
    + hmbPickerStyleNumber(gridStyle, "paddingBottom", gridStyle ? 0 : 8);
  const rightDisplay = String(rightStyle?.display || "flex").toLowerCase();
  const firstRowHeight = Math.max(leftHeight, centerHeight);
  const contentHeight = rightDisplay === "grid"
    ? firstRowHeight + gridGap + rightHeight
    : Math.max(firstRowHeight, rightHeight);
  return Math.ceil(gridPadding + contentHeight);
}

export function hmbPickerInnerRequiredHeight(container) {
  if (!container) return HMB_PICKER_CONTENT_FALLBACK_HEIGHT;
  const headerHeight = hmbPickerCssHeight(container.querySelector?.(".app-header"), 68);
  const sceneLoadHeight = hmbPickerCssHeight(container.querySelector?.(".scene-load-bar"), 42);
  const mainHeight = hmbPickerMainGridRequiredHeight(container);
  const picker = container.querySelector?.(".hmbvp");
  const borders = hmbPickerBorderHeight(picker);
  return Math.max(
    HMB_PICKER_CONTENT_FALLBACK_HEIGHT,
    Math.ceil(headerHeight + sceneLoadHeight + mainHeight + borders),
  );
}

function hmbSetPickerStyleIfChanged(element, property, value, priority = "") {
  if (!element?.style) return false;
  const nextValue = String(value == null ? "" : value);
  try {
    const currentValue = element.style.getPropertyValue?.(property) || "";
    const currentPriority = element.style.getPropertyPriority?.(property) || "";
    if (currentValue === nextValue && currentPriority === priority) return false;
    element.style.setProperty(property, nextValue, priority);
    return true;
  } catch (_error) {
    return false;
  }
}

function hmbApplyPickerHostSizing(container, requiredInnerHeight = null) {
  hmbRestoreVideoPickerCompactContainerMinimum(container);
  // Expanded mode stays inline. The exact HMB_PICKER_STATE allocator row is
  // allowed to follow the Picker, but React Flow workspace/canvas ancestors
  // remain immutable. The React Flow shell is repaired only at an explicit
  // view transition or native resize boundary; touching it from every fit pass
  // creates a host-render -> ResizeObserver -> fit feedback loop.
  const naturalRequired = Math.max(
    HMB_PICKER_CONTENT_FALLBACK_HEIGHT,
    Math.ceil(Number(requiredInnerHeight) || hmbPickerInnerRequiredHeight(container)),
  );
  const exactShell = hmbVideoPickerExactReactFlowNode(container);
  const availableHeight = exactShell
    ? Math.ceil(hmbPickerAvailableHeightToShell(container, exactShell))
    : 0;
  const localRequired = Math.max(
    naturalRequired,
    availableHeight,
  );
  for (const element of [
    container?.querySelector?.(".hmbvp-clip"),
    container?.querySelector?.(".hmbvp"),
  ]) {
    if (!element?.style) continue;
    hmbSetPickerStyleIfChanged(element, "width", "100%");
    hmbSetPickerStyleIfChanged(element, "height", `${localRequired}px`);
    hmbSetPickerStyleIfChanged(element, "min-height", "0px");
    hmbSetPickerStyleIfChanged(element, "max-height", "none");
    hmbSetPickerStyleIfChanged(element, "overflow", "hidden");
    hmbSetPickerStyleIfChanged(element, "box-sizing", "border-box");
  }
  hmbApplyVideoPickerExpandedHostHeightPropagation(
    container,
    localRequired,
    exactShell,
  );
  return localRequired;
}

const HMB_VIDEO_PICKER_GEOMETRY_PROPERTIES = [
  "width", "height", "min-width", "min-height", "max-width", "max-height",
  "overflow", "box-sizing",
];

const HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE = "data-hmb-video-picker-resize-locked";
const HMB_VIDEO_PICKER_NATIVE_RESIZE_CONTROL_SELECTOR = ".react-flow__resize-control";

function hmbVideoPickerExactReactFlowNode(container) {
  if (!container) return null;
  try {
    const closest = container.closest?.(".react-flow__node") || null;
    if (closest?.classList?.contains?.("react-flow__node")) return closest;
  } catch (_error) {}
  let current = hmbPickerComposedParent(container);
  for (let depth = 0; current && depth < 48; depth += 1) {
    if (current.classList?.contains?.("react-flow__node")) return current;
    if (
      current.classList?.contains?.("react-flow__pane")
      || current.classList?.contains?.("react-flow__viewport")
    ) return null;
    current = hmbPickerComposedParent(current);
  }
  return null;
}

function hmbVideoPickerExpandedShellWidth(shell) {
  if (!shell) return 0;
  try {
    const value = Number(shell.offsetWidth || 0);
    if (Number.isFinite(value) && value > 0) return Math.round(value);
  } catch (_error) {}
  try {
    const rect = shell.getBoundingClientRect?.();
    const styleWidth = parseFloat(shell.style?.getPropertyValue?.("width") || shell.style?.width || "");
    const visualWidth = Number(rect?.width || 0);
    if (Number.isFinite(styleWidth) && styleWidth > 0) return Math.round(styleWidth);
    if (Number.isFinite(visualWidth) && visualWidth > 0) return Math.round(visualWidth);
  } catch (_error) {}
  return 0;
}

function hmbVideoPickerExpandedInlineDimension(shell, property) {
  if (!shell?.style) return 0;
  try {
    const value = parseFloat(
      shell.style.getPropertyValue?.(property)
      || shell.style[property]
      || "",
    );
    return Number.isFinite(value) && value > 0 ? Math.round(value) : 0;
  } catch (_error) {
    return 0;
  }
}

export function hmbVideoPickerExpandedRenderedResizeDelta(startHeight, currentHeight) {
  const start = Math.max(
    HMB_EXPANDED_NODE_MIN_HEIGHT,
    Math.round(Number(startHeight) || HMB_EXPANDED_NODE_MIN_HEIGHT),
  );
  const current = Math.max(
    HMB_EXPANDED_NODE_MIN_HEIGHT,
    Math.round(Number(currentHeight) || HMB_EXPANDED_NODE_MIN_HEIGHT),
  );
  return current - start;
}

// Apply the expanded-only resize contract directly to the exact React Flow
// shell.  Compact owns a smaller automatic height, so it never enters here.
// The min declarations stop a native pointer resize before the authored frame
// can reflow; normal width/height values remain free to grow above the floor.
// React Flow can still write an undersized inline width/height while the CSS
// minimum keeps offsetWidth/offsetHeight visually at 1400x1200.  The host's
// adaptive rows consume that stale inline size and shrink only the widget,
// exposing a black tail.  Inspect and repair both rendered and inline geometry.
export function hmbApplyVideoPickerExpandedGeometryFloor(container, options = {}) {
  if (!container || (container.__hmbVideoPickerExpanded !== true && options.force !== true)) {
    return null;
  }
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell?.style) return null;
  const measuredWidth = hmbVideoPickerExpandedShellWidth(shell);
  const measuredHeight = hmbPickerNodeShellHeight(shell);
  const inlineWidth = hmbVideoPickerExpandedInlineDimension(shell, "width");
  const inlineHeight = hmbVideoPickerExpandedInlineDimension(shell, "height");
  const widthClamped = !(measuredWidth >= HMB_EXPANDED_NODE_MIN_WIDTH)
    || (inlineWidth > 0 && inlineWidth < HMB_EXPANDED_NODE_MIN_WIDTH);
  const heightClamped = !(measuredHeight >= HMB_EXPANDED_NODE_MIN_HEIGHT)
    || (inlineHeight > 0 && inlineHeight < HMB_EXPANDED_NODE_MIN_HEIGHT);

  hmbSetPickerStyleIfChanged(
    shell,
    "min-width",
    `${HMB_EXPANDED_NODE_MIN_WIDTH}px`,
    "important",
  );
  hmbSetPickerStyleIfChanged(
    shell,
    "min-height",
    `${HMB_EXPANDED_NODE_MIN_HEIGHT}px`,
    "important",
  );
  if (widthClamped) {
    hmbSetPickerStyleIfChanged(
      shell,
      "width",
      `${Math.max(HMB_EXPANDED_NODE_MIN_WIDTH, measuredWidth || 0)}px`,
    );
  }
  if (heightClamped) {
    hmbSetPickerStyleIfChanged(
      shell,
      "height",
      `${Math.max(HMB_EXPANDED_NODE_MIN_HEIGHT, measuredHeight || 0)}px`,
    );
  }
  return {
    shell,
    width: Math.max(HMB_EXPANDED_NODE_MIN_WIDTH, measuredWidth || 0),
    height: Math.max(HMB_EXPANDED_NODE_MIN_HEIGHT, measuredHeight || 0),
    widthClamped,
    heightClamped,
    inlineWidth,
    inlineHeight,
  };
}

export function hmbVideoPickerExpandedShellSize(container) {
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell) return { shell: null, width: 0, height: 0 };
  return {
    shell,
    width: Math.max(HMB_EXPANDED_NODE_MIN_WIDTH, hmbVideoPickerExpandedShellWidth(shell) || 0),
    height: Math.max(HMB_EXPANDED_NODE_MIN_HEIGHT, hmbPickerNodeShellHeight(shell) || 0),
  };
}

export function hmbSetVideoPickerExpandedShellHeight(container, requestedHeight) {
  const floor = hmbApplyVideoPickerExpandedGeometryFloor(container, { force: true });
  const shell = floor?.shell || null;
  if (!shell?.style) return 0;
  const nextHeight = clamp(
    Math.round(Number(requestedHeight) || HMB_EXPANDED_NODE_MIN_HEIGHT),
    HMB_EXPANDED_NODE_MIN_HEIGHT,
    6000,
  );
  shell.style.setProperty?.("height", `${nextHeight}px`);
  return nextHeight;
}

// Compact mode is an application-owned loader, not a resizable full
// dashboard.  Attribute-scoped CSS also covers controls inserted later by
// React Flow, while the capture guard prevents a pointer start from reaching
// an already-mounted NodeResizer.  Existing inline styles/attributes are never
// rewritten and are therefore restored exactly on expand/delete.
export function hmbSetVideoPickerNativeResizeLocked(container, locked) {
  const next = Boolean(locked);
  const priorRoot = container?.__hmbVideoPickerResizeLockRoot || null;
  const nodeRoot = next ? hmbVideoPickerExactReactFlowNode(container) : priorRoot;
  if (!container || !nodeRoot) return false;
  if (next && priorRoot && priorRoot !== nodeRoot) hmbSetVideoPickerNativeResizeLocked(container, false);
  if (!next) {
    const record = hmbVideoPickerNativeResizeLocks.get(nodeRoot);
    delete container.__hmbVideoPickerResizeLockRoot;
    if (!record) return false;
    record.owners.delete(container);
    if (record.owners.size) return true;
    record.listeners.forEach(([type, handler, options]) => {
      try { nodeRoot.removeEventListener?.(type, handler, options); } catch (_error) {}
    });
    record.observer?.disconnect?.();
    record.styleElement?.remove?.();
    if (record.attribute.present) nodeRoot.setAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE, record.attribute.value);
    else nodeRoot.removeAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE);
    hmbVideoPickerNativeResizeLocks.delete(nodeRoot);
    return true;
  }
  let record = hmbVideoPickerNativeResizeLocks.get(nodeRoot);
  if (!record) {
    const attribute = {
      present: !!nodeRoot.hasAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE),
      value: clean(nodeRoot.getAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE)),
    };
    const ownerDocument = nodeRoot.ownerDocument || container.ownerDocument
      || (typeof document !== "undefined" ? document : null);
    const styleElement = ownerDocument?.createElement?.("style") || null;
    if (styleElement) {
      styleElement.setAttribute?.("data-hmb-video-picker-resize-lock-style", "");
      styleElement.textContent = `[${HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE}="true"] ${HMB_VIDEO_PICKER_NATIVE_RESIZE_CONTROL_SELECTOR}{display:none!important;visibility:hidden!important;pointer-events:none!important;opacity:0!important}`;
      (ownerDocument.head || ownerDocument.querySelector?.("head") || nodeRoot).appendChild?.(styleElement);
    }
    const blockResizeStart = (event) => {
      const target = event?.target?.nodeType === 3 ? event.target.parentElement : event?.target;
      const control = target?.closest?.(HMB_VIDEO_PICKER_NATIVE_RESIZE_CONTROL_SELECTOR) || null;
      if (!control || !nodeRoot.contains?.(control)) return;
      event.preventDefault?.();
      event.stopImmediatePropagation?.();
      event.stopPropagation?.();
    };
    const options = { capture: true, passive: false };
    const listeners = ["pointerdown", "mousedown", "touchstart"].map((type) => {
      nodeRoot.addEventListener?.(type, blockResizeStart, options);
      return [type, blockResizeStart, options];
    });
    const Observer = ownerDocument?.defaultView?.MutationObserver
      || (typeof MutationObserver === "function" ? MutationObserver : null);
    let observer = null;
    if (Observer) {
      observer = new Observer(() => {
        const current = hmbVideoPickerNativeResizeLocks.get(nodeRoot);
        if (
          current?.owners?.size
          && nodeRoot.getAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE) !== "true"
        ) nodeRoot.setAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE, "true");
      });
      try {
        observer.observe(nodeRoot, {
          attributes: true,
          attributeFilter: [HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE],
        });
      } catch (_error) { observer = null; }
    }
    record = { owners: new Set(), attribute, styleElement, listeners, observer };
    hmbVideoPickerNativeResizeLocks.set(nodeRoot, record);
  }
  record.owners.add(container);
  container.__hmbVideoPickerResizeLockRoot = nodeRoot;
  nodeRoot.setAttribute?.(HMB_VIDEO_PICKER_RESIZE_LOCK_ATTRIBUTE, "true");
  return true;
}

// Native Editor controls remain React-owned. Keep each portal container alive
// across retained markup updates and controller rebuilds; never morph its children.
export function hmbInstallVideoPickerNativeHeader(container) {
  if (!container) return null;
  if (container.__hmbVideoPickerNativeHeader) return container.__hmbVideoPickerNativeHeader;
  const doc = container.ownerDocument || globalThis.document;
  const win = doc?.defaultView || globalThis;
  let active = false, disposed = false, announcedRoot = null;
  const slots = container.__hmbVideoPickerNativeHeaderSlots || {};
  container.__hmbVideoPickerNativeHeaderSlots = slots;
  const toggle = (element, name, value) => {
    if (element?.classList && element.classList.contains(name) !== value) element.classList.toggle(name, value);
  };
  const announce = phase => {
    if (typeof win.CustomEvent === "function") doc?.dispatchEvent?.(new win.CustomEvent(`hmb-color-lut-header-${phase}`, { detail: { container } }));
  };
  const apply = () => {
    const root = container.querySelector?.(".hmbvp");
    if (!root) return;
    const value = active ? "active" : "fallback";
    if (root.getAttribute?.("data-hmb-native-header") !== value) root.setAttribute?.("data-hmb-native-header", value);
    toggle(container, "nodrag", !active);
    toggle(root, "nodrag", !active);
    toggle(container.querySelector?.(".hmbvp-clip"), "nodrag", !active);
    for (const body of root.querySelectorAll?.(":scope > :not(.top):not(style)") || []) toggle(body, "nodrag", true);
    for (const control of root.querySelectorAll?.(".top > .project-switch,.top > .header-actions") || []) toggle(control, "nodrag", true);
  };
  const onState = event => {
    if (disposed || event.target !== container) return;
    active = event.detail?.active === true;
    apply();
  };
  container.addEventListener?.("hmb-color-lut-header-state", onState);
  const api = {
    sync(publish = true) {
      if (disposed) return;
      const root = container.querySelector?.(".hmbvp");
      if (!root) return;
      for (const name of ["identity", "actions"]) {
        const incoming = root.querySelector?.(`[data-hmb-native-${name}]`);
        if (!incoming) return;
        if (slots[name] && slots[name] !== incoming) incoming.replaceWith?.(slots[name]);
        else slots[name] = incoming;
      }
      if (!container.hasAttribute?.("data-hmb-color-lut-widget")) container.setAttribute?.("data-hmb-color-lut-widget", "");
      if (container.getAttribute?.("data-hmb-native-node-type") !== "HMBVideoPickerLibrary") container.setAttribute?.("data-hmb-native-node-type", "HMBVideoPickerLibrary");
      apply();
      if (publish && announcedRoot !== root) { announcedRoot = root; announce("ready"); }
    },
    cleanup() {
      if (disposed) return;
      announce("retire"); active = false; apply(); disposed = true;
      container.removeEventListener?.("hmb-color-lut-header-state", onState);
      container.removeAttribute?.("data-hmb-color-lut-widget");
      container.removeAttribute?.("data-hmb-native-node-type");
      if (container.__hmbVideoPickerNativeHeader === api) delete container.__hmbVideoPickerNativeHeader;
      // Retain the slots, including React children, until React unmounts them.
    },
  };
  container.__hmbVideoPickerNativeHeader = api;
  return api;
}

export function hmbAdoptVideoPickerFixedTop(container, publish = true) {
  if (!container) return null;
  const retained = container.__hmbVideoPickerFixedTop || null;
  const incoming = container.querySelector?.(".top[data-picker-toggle-surface='header']") || null;
  if (!retained && incoming) {
    container.__hmbVideoPickerFixedTop = incoming;
    hmbInstallVideoPickerNativeHeader(container)?.sync(publish);
    return incoming;
  }
  if (!retained) return null;
  if (incoming && incoming !== retained) incoming.replaceWith?.(retained);
  else if (!incoming) {
    const picker = container.querySelector?.(".hmbvp") || null;
    if (picker) picker.insertBefore?.(retained, picker.firstChild || null);
  }
  hmbInstallVideoPickerNativeHeader(container)?.sync(publish);
  return retained;
}

const HMB_VIDEO_PICKER_HYBRID_GEOMETRY_PROPERTIES = Object.freeze([
  "width",
  "min-width",
  "max-width",
  "height",
  "min-height",
  "max-height",
]);

function hmbVideoPickerHybridStyleValue(element, property) {
  if (!element?.style) return { value: "", priority: "" };
  return {
    value: clean(element.style.getPropertyValue?.(property) || ""),
    priority: clean(element.style.getPropertyPriority?.(property) || ""),
  };
}

export function hmbCaptureVideoPickerExpandedGeometry(container) {
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell?.style) return null;
  const properties = Object.fromEntries(HMB_VIDEO_PICKER_HYBRID_GEOMETRY_PROPERTIES.map(
    (property) => [property, hmbVideoPickerHybridStyleValue(shell, property)],
  ));
  const actualHeight = Math.round(
    Number(shell.offsetHeight) || Number(shell.getBoundingClientRect?.()?.height) || 0,
  );
  const measuredHeight = Math.max(
    HMB_EXPANDED_NODE_MIN_HEIGHT,
    actualHeight || HMB_DEFAULT_NODE_HEIGHT,
  );
  return {
    shell,
    properties,
    actualHeight,
    measuredHeight,
  };
}

export function hmbVideoPickerExpandedGeometryForCompactMount(container, stateValue = null) {
  const remembered = hmbVideoPickerRememberedExpandedGeometry(container);
  if (remembered) return remembered;
  const captured = hmbCaptureVideoPickerExpandedGeometry(container);
  if (!captured) return captured;
  const rawExpandedSize = stateValue?.expanded_node_size
    && typeof stateValue.expanded_node_size === "object"
    ? stateValue.expanded_node_size
    : {};
  const hasAuthoritativeExpandedSize = Number(rawExpandedSize.width) > 0
    && Number(rawExpandedSize.width) >= HMB_EXPANDED_NODE_MIN_WIDTH
    && Number(rawExpandedSize.height) >= HMB_EXPANDED_NODE_MIN_HEIGHT;
  if (
    !hasAuthoritativeExpandedSize
    && captured.actualHeight >= HMB_EXPANDED_NODE_MIN_HEIGHT
  ) {
    return captured;
  }
  const restoredExpandedWidth = clamp(
    Math.round(Number(rawExpandedSize.width || HMB_DEFAULT_NODE_WIDTH)),
    HMB_EXPANDED_NODE_MIN_WIDTH,
    6000,
  );
  const restoredExpandedHeight = clamp(
    Math.round(Number(rawExpandedSize.height || HMB_DEFAULT_NODE_HEIGHT)),
    HMB_EXPANDED_NODE_MIN_HEIGHT,
    6000,
  );
  return {
    ...captured,
    properties: {
      ...captured.properties,
      width: { value: `${restoredExpandedWidth}px`, priority: "" },
      "min-width": { value: `${HMB_EXPANDED_NODE_MIN_WIDTH}px`, priority: "important" },
      "max-width": { value: "", priority: "" },
      height: { value: `${restoredExpandedHeight}px`, priority: "" },
      "min-height": { value: `${HMB_EXPANDED_NODE_MIN_HEIGHT}px`, priority: "important" },
      "max-height": { value: "", priority: "" },
    },
    measuredHeight: restoredExpandedHeight,
    defaultedFromCompactMount: true,
  };
}

function hmbVideoPickerCompactShellTopInset(container, shell) {
  if (!container || !shell) return 0;
  try {
    const shellRect = shell.getBoundingClientRect?.();
    const containerRect = container.getBoundingClientRect?.();
    const renderedHeight = Number(shellRect?.height || 0);
    const layoutHeight = Number(shell.offsetHeight || 0);
    const scale = renderedHeight > 0 && layoutHeight > 0
      ? renderedHeight / layoutHeight
      : 1;
    const safeScale = Number.isFinite(scale) && scale > 0.05 ? scale : 1;
    const inset = (Number(containerRect?.top || 0) - Number(shellRect?.top || 0)) / safeScale;
    // Ignore fractional noise from the viewport transform at a whole CSS pixel.
    if (Number.isFinite(inset) && inset >= 0) return Math.ceil(inset - 0.001);
  } catch (_error) {}
  return 0;
}

const HMB_VIDEO_PICKER_COMPACT_TAIL_ROW_PROPERTIES = Object.freeze(["height", "min-height"]);
const HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_STYLE = Object.freeze({
  height: "0px",
  "min-height": "0px",
  "max-height": "0px",
  flex: "0 0 0px",
});
const HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_PROPERTIES = Object.keys(HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_STYLE);

function hmbVideoPickerInlineStyleMatches(element, property, value, priority = "") {
  return element?.style?.getPropertyValue?.(property) === value
    && element.style.getPropertyPriority?.(property) === priority;
}

function hmbVideoPickerCompactChromeSignature(container, shell) {
  const signature = [shell.getAttribute?.("class"), container.ownerDocument?.fonts?.status];
  for (let element = container; element && element !== shell; element = element.parentElement) {
    // The inset depends on the native ancestors and the chrome before this
    // widget. The Picker's own cards, titles and selection are below it.
    if (element !== container) {
      signature.push(element, element.getAttribute?.("class"), element.getAttribute?.("style"), element.hidden);
    }
    for (let sibling = element.previousElementSibling; sibling; sibling = sibling.previousElementSibling) {
      if (["SCRIPT", "STYLE", "TEMPLATE"].includes(sibling.tagName)) continue;
      signature.push(sibling, sibling.getAttribute?.("class"), sibling.getAttribute?.("style"), sibling.hidden,
        sibling.childElementCount, sibling.textContent);
    }
  }
  return signature;
}

function hmbVideoPickerCompactTailStyleSnapshot(element, properties) {
  return Object.fromEntries(properties.map((property) => [
    property,
    hmbVideoPickerHybridStyleValue(element, property),
  ]));
}

function hmbRestoreVideoPickerCompactTailStyle(element, snapshot) {
  if (!element?.style || !snapshot) return;
  for (const [property, saved] of Object.entries(snapshot)) {
    if (saved?.value) element.style.setProperty?.(property, saved.value, saved.priority || "");
    else element.style.removeProperty?.(property);
  }
}

function hmbVideoPickerCompactTailClassMatch(element, requiredTokens) {
  return !!element?.classList && requiredTokens.every(
    (token) => element.classList.contains?.(token),
  );
}

// Editor 0.123 owns one exact adaptive-row shape around HMB_PICKER_STATE. Keep
// this recognition deliberately strict: changing an arbitrary flex ancestor
// can resize the whole workspace, while declining an unknown host is safe.
function hmbVideoPickerExactStateRowTargets(container) {
  if (!container) return null;
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell) return null;
  let parameterRow = null;
  try {
    parameterRow = container.closest?.('[data-parameter-name="HMB_PICKER_STATE"]') || null;
  } catch (_error) {}
  if (!parameterRow) {
    for (let current = container.parentElement, depth = 0; current && depth < 16; depth += 1) {
      if (clean(current.getAttribute?.("data-parameter-name")) === "HMB_PICKER_STATE") {
        parameterRow = current;
        break;
      }
      if (current === shell) break;
      current = current.parentElement;
    }
  }
  if (!parameterRow || !shell.contains?.(parameterRow) || !parameterRow.contains?.(container)) return null;

  const spacerTokens = ["min-h-0", "grow", "shrink-0", "basis-0"];
  for (let layoutRow = parameterRow, depth = 0; layoutRow && depth < 12; depth += 1) {
    const stack = layoutRow.parentElement;
    if (!stack || stack === shell) break;
    const directChildren = Array.from(stack.children || []);
    if (
      directChildren.includes(layoutRow)
      && hmbVideoPickerCompactTailClassMatch(layoutRow, ["flex-shrink-0", "overflow-hidden"])
    ) {
      const spacerCandidates = directChildren.filter((element) => (
        clean(element.getAttribute?.("aria-hidden")).toLowerCase() === "true"
        && hmbVideoPickerCompactTailClassMatch(element, spacerTokens)
      ));
      const trailingSpacer = layoutRow.nextElementSibling || null;
      const measurementLayer = trailingSpacer?.nextElementSibling || null;
      const measurementVisibility = clean(
        measurementLayer?.style?.getPropertyValue?.("visibility")
        || measurementLayer?.style?.visibility,
      ).toLowerCase();
      if (
        spacerCandidates.length === 1
        && spacerCandidates[0] === trailingSpacer
        && measurementLayer?.parentElement === stack
        && hmbVideoPickerCompactTailClassMatch(
          measurementLayer,
          ["absolute", "left-0", "right-0", "pointer-events-none"],
        )
        && measurementVisibility === "hidden"
      ) {
        return { shell, stack, layoutRow, trailingSpacer };
      }
    }
    layoutRow = stack;
  }
  return null;
}

function hmbVideoPickerCompactTailTargets(container) {
  if (!container || container.__hmbVideoPickerExpanded === true) return null;
  const root = container.querySelector?.(".hmbvp") || null;
  if (clean(root?.getAttribute?.("data-picker-view")) !== "compact") return null;
  return hmbVideoPickerExactStateRowTargets(container);
}

const HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE = "data-hmb-picker-height-propagation";
const HMB_VIDEO_PICKER_EXPANDED_HOST_ROW_PROPERTIES = Object.freeze([
  "height",
  "min-height",
  "max-height",
  "flex",
  "overflow",
]);
const HMB_VIDEO_PICKER_EXPANDED_HOST_SPACER_PROPERTIES = Object.freeze([
  "height",
  "min-height",
  "max-height",
  "flex",
  "overflow",
]);
const HMB_VIDEO_PICKER_EXPANDED_HOST_CONTAINER_PROPERTIES = Object.freeze([
  "height",
  "min-height",
  "max-height",
  "flex",
  "overflow",
  "box-sizing",
]);

function hmbVideoPickerHostAttributeSnapshot(element, name) {
  const rawValue = element?.getAttribute?.(name);
  return {
    present: !!element?.hasAttribute?.(name),
    value: rawValue == null ? "" : String(rawValue),
  };
}

function hmbRestoreVideoPickerHostAttribute(element, name, snapshot) {
  if (!element || !snapshot) return;
  if (snapshot.present) element.setAttribute?.(name, snapshot.value);
  else element.removeAttribute?.(name);
}

function hmbVideoPickerExpandedHostAppliedValues(rowHeight, containerHeight = rowHeight) {
  const rowPixels = `${rowHeight}px`;
  const containerPixels = `${containerHeight}px`;
  return {
    row: {
      height: rowPixels,
      "min-height": rowPixels,
      "max-height": rowPixels,
      flex: `0 0 ${rowPixels}`,
      overflow: "hidden",
    },
    spacer: {
      height: "0px",
      "min-height": "0px",
      "max-height": "0px",
      flex: "0 0 0px",
      overflow: "hidden",
    },
    // Griptape's raw-widget host writes the allocator's current height directly
    // onto this exact widget container. The cold mount starts at 252px and the
    // React prop can remain at that stale allocation after this code grows the
    // outer row, exposing the rest of the node as a black tail. Keep this exact
    // HMB container in the same reversible transaction as its allocator row.
    container: {
      height: containerPixels,
      "min-height": containerPixels,
      "max-height": containerPixels,
      flex: `0 0 ${containerPixels}`,
      overflow: "hidden",
      "box-sizing": "border-box",
    },
  };
}

function hmbRefreshVideoPickerExpandedHostSnapshot(record) {
  if (!record?.appliedValues) return;
  for (const [element, snapshot, applied] of [
    [record.container, record.containerSnapshot, record.appliedValues.container],
    [record.layoutRow, record.rowSnapshot, record.appliedValues.row],
    [record.trailingSpacer, record.spacerSnapshot, record.appliedValues.spacer],
  ]) {
    for (const [property, appliedValue] of Object.entries(applied)) {
      const current = hmbVideoPickerHybridStyleValue(element, property);
      if (current.value !== appliedValue || current.priority !== "important") {
        snapshot[property] = current;
      }
    }
  }
  const currentRowMarker = hmbVideoPickerHostAttributeSnapshot(
    record.layoutRow,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (!currentRowMarker.present || currentRowMarker.value !== "expanded") {
    record.rowAttributeSnapshot = currentRowMarker;
  }
  const currentSpacerMarker = hmbVideoPickerHostAttributeSnapshot(
    record.trailingSpacer,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (!currentSpacerMarker.present || currentSpacerMarker.value !== "expanded-spacer") {
    record.spacerAttributeSnapshot = currentSpacerMarker;
  }
  const currentContainerMarker = hmbVideoPickerHostAttributeSnapshot(
    record.container,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (!currentContainerMarker.present || currentContainerMarker.value !== "expanded-container") {
    record.containerAttributeSnapshot = currentContainerMarker;
  }
}

function hmbRestoreVideoPickerExpandedHostElement(element, snapshot, appliedValues) {
  if (!element?.style || !snapshot || !appliedValues) return;
  for (const [property, appliedValue] of Object.entries(appliedValues)) {
    const current = hmbVideoPickerHybridStyleValue(element, property);
    // Preserve a newer host-authored declaration instead of restoring through
    // it. Only declarations still owned by this propagation transaction revert.
    if (current.value !== appliedValue || current.priority !== "important") continue;
    const saved = snapshot[property] || { value: "", priority: "" };
    if (saved.value) element.style.setProperty?.(property, saved.value, saved.priority || "");
    else element.style.removeProperty?.(property);
  }
}

export function hmbRestoreVideoPickerExpandedHostHeightPropagation(container) {
  const record = hmbVideoPickerExpandedHostHeightPropagations.get(container) || null;
  if (!record) return false;
  hmbRestoreVideoPickerExpandedHostElement(
    record.container,
    record.containerSnapshot,
    record.appliedValues?.container,
  );
  hmbRestoreVideoPickerExpandedHostElement(
    record.layoutRow,
    record.rowSnapshot,
    record.appliedValues?.row,
  );
  hmbRestoreVideoPickerExpandedHostElement(
    record.trailingSpacer,
    record.spacerSnapshot,
    record.appliedValues?.spacer,
  );
  const rowMarker = hmbVideoPickerHostAttributeSnapshot(
    record.layoutRow,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (rowMarker.present && rowMarker.value === "expanded") {
    hmbRestoreVideoPickerHostAttribute(
      record.layoutRow,
      HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      record.rowAttributeSnapshot,
    );
  }
  const spacerMarker = hmbVideoPickerHostAttributeSnapshot(
    record.trailingSpacer,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (spacerMarker.present && spacerMarker.value === "expanded-spacer") {
    hmbRestoreVideoPickerHostAttribute(
      record.trailingSpacer,
      HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      record.spacerAttributeSnapshot,
    );
  }
  const containerMarker = hmbVideoPickerHostAttributeSnapshot(
    record.container,
    HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
  );
  if (containerMarker.present && containerMarker.value === "expanded-container") {
    hmbRestoreVideoPickerHostAttribute(
      record.container,
      HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      record.containerAttributeSnapshot,
    );
  }
  hmbVideoPickerExpandedHostHeightPropagations.delete(container);
  return true;
}

export function hmbApplyVideoPickerExpandedHostHeightPropagation(
  container,
  requiredInnerHeight = null,
  preferredShell = null,
) {
  const root = container?.querySelector?.(".hmbvp") || null;
  if (
    !container
    || container.__hmbVideoPickerExpanded !== true
    || clean(root?.getAttribute?.("data-picker-view")) !== "expanded"
  ) {
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
    return 0;
  }
  const targets = hmbVideoPickerExactStateRowTargets(container);
  const shell = targets?.shell || null;
  if (!targets || (preferredShell && preferredShell !== shell)) {
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
    return 0;
  }

  // The row begins above the custom widget container in some Editor builds.
  // Preserve that exact inset while extending both to the same shell bottom.
  const shellMetrics = hmbReadPickerShellMetrics(shell);
  const containerAvailable = hmbPickerHeightFromShellMetrics(container, shell, shellMetrics);
  const rowAvailable = hmbPickerHeightFromShellMetrics(targets.layoutRow, shell, shellMetrics);
  const rowToContainerInset = Math.max(0, rowAvailable - containerAvailable);
  const innerHeight = Math.max(
    1,
    Math.ceil(Number(requiredInnerHeight) || containerAvailable || hmbPickerInnerRequiredHeight(container)),
  );
  const rowHeight = Math.max(
    1,
    Math.ceil(rowAvailable || 0),
    Math.ceil(innerHeight + rowToContainerInset),
  );

  let record = hmbVideoPickerExpandedHostHeightPropagations.get(container) || null;
  if (
    record
    && (
      record.layoutRow !== targets.layoutRow
      || record.trailingSpacer !== targets.trailingSpacer
      || record.shell !== shell
    )
  ) {
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
    record = null;
  }
  if (!record) {
    record = {
      ...targets,
      container,
      containerSnapshot: hmbVideoPickerCompactTailStyleSnapshot(
        container,
        HMB_VIDEO_PICKER_EXPANDED_HOST_CONTAINER_PROPERTIES,
      ),
      rowSnapshot: hmbVideoPickerCompactTailStyleSnapshot(
        targets.layoutRow,
        HMB_VIDEO_PICKER_EXPANDED_HOST_ROW_PROPERTIES,
      ),
      spacerSnapshot: hmbVideoPickerCompactTailStyleSnapshot(
        targets.trailingSpacer,
        HMB_VIDEO_PICKER_EXPANDED_HOST_SPACER_PROPERTIES,
      ),
      rowAttributeSnapshot: hmbVideoPickerHostAttributeSnapshot(
        targets.layoutRow,
        HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      ),
      spacerAttributeSnapshot: hmbVideoPickerHostAttributeSnapshot(
        targets.trailingSpacer,
        HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      ),
      containerAttributeSnapshot: hmbVideoPickerHostAttributeSnapshot(
        container,
        HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      ),
      appliedValues: null,
    };
    hmbVideoPickerExpandedHostHeightPropagations.set(container, record);
  } else {
    hmbRefreshVideoPickerExpandedHostSnapshot(record);
  }

  const appliedValues = hmbVideoPickerExpandedHostAppliedValues(rowHeight, innerHeight);
  for (const [property, value] of Object.entries(appliedValues.container)) {
    hmbSetPickerStyleIfChanged(record.container, property, value, "important");
  }
  for (const [property, value] of Object.entries(appliedValues.row)) {
    hmbSetPickerStyleIfChanged(record.layoutRow, property, value, "important");
  }
  for (const [property, value] of Object.entries(appliedValues.spacer)) {
    hmbSetPickerStyleIfChanged(record.trailingSpacer, property, value, "important");
  }
  if (record.container.getAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE) !== "expanded-container") {
    record.container.setAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE, "expanded-container");
  }
  if (record.layoutRow.getAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE) !== "expanded") {
    record.layoutRow.setAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE, "expanded");
  }
  if (record.trailingSpacer.getAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE) !== "expanded-spacer") {
    record.trailingSpacer.setAttribute?.(
      HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE,
      "expanded-spacer",
    );
  }
  record.appliedValues = appliedValues;
  record.rowHeight = rowHeight;
  return rowHeight;
}

export function hmbRestoreVideoPickerCompactTailReclaim(container) {
  const record = hmbVideoPickerCompactTailReclaims.get(container) || null;
  if (!record) return false;
  const rowSnapshot = { ...record.rowSnapshot };
  const currentMinimum = hmbVideoPickerHybridStyleValue(record.layoutRow, "min-height");
  if (
    currentMinimum.value !== `${record.appliedContentHeight}px`
    || currentMinimum.priority !== "important"
  ) {
    // A newer host declaration belongs to the Editor, including at cleanup.
    delete rowSnapshot["min-height"];
  }
  hmbRestoreVideoPickerCompactTailStyle(record.layoutRow, rowSnapshot);
  hmbRestoreVideoPickerCompactTailStyle(record.trailingSpacer, record.spacerSnapshot);
  hmbVideoPickerCompactTailReclaims.delete(container);
  return true;
}

export function hmbApplyVideoPickerCompactTailReclaim(
  container,
  compactContentHeight = HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT,
) {
  if (container?.__hmbVideoPickerExpanded !== true) {
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
  }
  const targets = hmbVideoPickerCompactTailTargets(container);
  if (!targets) {
    hmbRestoreVideoPickerCompactTailReclaim(container);
    return 0;
  }
  const contentHeight = Math.max(
    1,
    Math.ceil(Number(compactContentHeight) || HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT),
  );
  let record = hmbVideoPickerCompactTailReclaims.get(container) || null;
  if (
    record
    && (
      record.layoutRow !== targets.layoutRow
      || record.trailingSpacer !== targets.trailingSpacer
      || record.shell !== targets.shell
    )
  ) {
    hmbRestoreVideoPickerCompactTailReclaim(container);
    record = null;
  }
  if (!record) {
    record = {
      ...targets,
      rowSnapshot: hmbVideoPickerCompactTailStyleSnapshot(
        targets.layoutRow,
        HMB_VIDEO_PICKER_COMPACT_TAIL_ROW_PROPERTIES,
      ),
      spacerSnapshot: hmbVideoPickerCompactTailStyleSnapshot(
        targets.trailingSpacer,
        HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_PROPERTIES,
      ),
      appliedContentHeight: 0,
    };
    hmbVideoPickerCompactTailReclaims.set(container, record);
  } else if (record.appliedContentHeight > 0) {
    const previousPixels = `${record.appliedContentHeight}px`;
    for (const property of HMB_VIDEO_PICKER_COMPACT_TAIL_ROW_PROPERTIES) {
      const currentRow = hmbVideoPickerHybridStyleValue(record.layoutRow, property);
      if (currentRow.value !== previousPixels || currentRow.priority !== "important") {
        record.rowSnapshot[property] = currentRow;
      }
    }
    for (const property of HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_PROPERTIES) {
      const current = hmbVideoPickerHybridStyleValue(record.trailingSpacer, property);
      if (current.value !== HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_STYLE[property] || current.priority !== "important") {
        record.spacerSnapshot[property] = current;
      }
    }
  }

  const allocatedHeight = Math.max(
    0,
    parseFloat(record.rowSnapshot?.height?.value || "")
      || Number(record.layoutRow.offsetHeight || 0)
      || Number(record.layoutRow.getBoundingClientRect?.()?.height || 0),
  );
  const pixels = `${contentHeight}px`;
  // React can replace the allocator's inline height after our settled pass.
  // Keep the complete Shot content visible without an observer feedback loop.
  for (const property of HMB_VIDEO_PICKER_COMPACT_TAIL_ROW_PROPERTIES) {
    hmbSetPickerStyleIfChanged(record.layoutRow, property, pixels, "important");
  }
  for (const property of HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_PROPERTIES) {
    hmbSetPickerStyleIfChanged(record.trailingSpacer, property, HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_STYLE[property], "important");
  }
  record.appliedContentHeight = contentHeight;
  return Math.max(0, Math.ceil(contentHeight - allocatedHeight));
}

export function hmbApplyVideoPickerCompactGeometry(
  container,
  compactContentHeight = HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT,
) {
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell?.style) return 0;
  const contentHeight = Math.max(
    1,
    Math.ceil(Number(compactContentHeight) || HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT),
  );
  // A connected, recognized host can reclaim its allocator tail and use the
  // exact title/Flow inset. If the Editor DOM signature changes, fail closed:
  // keep the established bootstrap reserve so the widget remains fully visible
  // instead of shrinking the shell around an unreclaimed 32px allocator tail.
  const knownRow = hmbVideoPickerCompactTailTargets(container);
  const measuredTopInset = hmbVideoPickerCompactShellTopInset(container, shell);
  const compactChromeHeight = knownRow && measuredTopInset > 0
    ? measuredTopInset
    : Math.max(
      HMB_VIDEO_PICKER_COMPACT_CHROME_RESERVE,
      measuredTopInset + HMB_VIDEO_PICKER_COMPACT_ALLOCATOR_SAFE_RESERVE,
    );
  const compactShellHeight = Math.max(HMB_VIDEO_PICKER_COMPACT_OUTER_MIN_HEIGHT, compactChromeHeight + contentHeight);
  // Expand only into space reserved by our own outer minimum. Neither the
  // previous frame nor a stale allocator height can grow the next shell.
  const frameHeight = knownRow ? compactShellHeight - compactChromeHeight : contentHeight;
  hmbApplyVideoPickerCompactTailReclaim(container, frameHeight);
  const sizing = hmbVideoPickerCompactContainerMinimums.get(container);
  if (sizing && sizing.applied !== `${frameHeight}px`) {
    hmbSetVideoPickerCompactFrameHeight(container, sizing, frameHeight);
  }
  const pixels = `${compactShellHeight}px`;
  const compactProperties = {
    width: `${HMB_DEFAULT_NODE_WIDTH}px`,
    "min-width": `${HMB_DEFAULT_NODE_WIDTH}px`,
    "max-width": `${HMB_DEFAULT_NODE_WIDTH}px`,
    height: pixels,
    "min-height": pixels,
    "max-height": pixels,
  };
  for (const [property, value] of Object.entries(compactProperties)) {
    hmbSetPickerStyleIfChanged(shell, property, value, "important");
  }
  if (sizing) {
    sizing.geometry = {shell, contentHeight, frameHeight, compactProperties, chrome: hmbVideoPickerCompactChromeSignature(container, shell)};
  }
  return compactShellHeight;
}

export function hmbRestoreVideoPickerExpandedGeometry(container, snapshot, options = {}) {
  void options;
  hmbRestoreVideoPickerCompactTailReclaim(container);
  const shell = hmbVideoPickerExactReactFlowNode(container);
  if (!shell?.style || !snapshot || snapshot.shell !== shell) return false;
  for (const property of HMB_VIDEO_PICKER_HYBRID_GEOMETRY_PROPERTIES) {
    const saved = snapshot.properties?.[property] || { value: "", priority: "" };
    if (saved.value) shell.style.setProperty?.(property, saved.value, saved.priority || "");
    else shell.style.removeProperty?.(property);
  }
  const savedHeight = snapshot.properties?.height?.value || "";
  const restoredHeight = Number(shell.offsetHeight) || Number(shell.getBoundingClientRect?.()?.height) || 0;
  if (!savedHeight && restoredHeight <= 0) {
    shell.style.setProperty?.(
      "height",
      `${Math.max(HMB_EXPANDED_NODE_MIN_HEIGHT, Number(snapshot.measuredHeight) || HMB_DEFAULT_NODE_HEIGHT)}px`,
    );
  }
  hmbApplyVideoPickerExpandedGeometryFloor(container, { force: true });
  return true;
}

function hmbVideoPickerHybridDocument(container) {
  return container?.ownerDocument || (typeof document !== "undefined" ? document : null);
}

function hmbCreateVideoPickerCompactFragment(container, compactPickerMarkup) {
  const doc = hmbVideoPickerHybridDocument(container);
  if (!doc?.createElement || !doc?.createDocumentFragment) return null;
  const template = doc.createElement("template");
  // Griptape can mount a compact inspector alongside the expanded canvas node.
  // Restrict the compact stylesheet to compact roots even when it mounts last.
  template.innerHTML = compactPickerMarkup.replace(/<style>([\s\S]*?)<\/style>/, (_match, css) => {
    const scoped = hmbCachedScopeWidgetCss(css, ".hmbvp");
    return `<style>${scoped.replace(/\.hmbvp(?![\w-])/g, ".hmbvp:where(.hmbvp-compact)")}</style>`;
  });
  const compactRoot = template.content?.querySelector?.(".hmbvp.hmbvp-compact") || null;
  const compactStyle = template.content?.querySelector?.("style") || null;
  const compactSummary = compactRoot?.querySelector?.("[data-compact-current-videos]") || null;
  if (!compactStyle || !compactSummary) return null;
  compactStyle.setAttribute?.("data-picker-compact-style", "true");
  compactSummary.setAttribute?.("data-picker-compact-summary", "true");
  const fragment = doc.createDocumentFragment();
  fragment.append?.(compactStyle, compactSummary);
  return fragment;
}

function hmbVideoPickerBodyElementAttached(root, element) {
  if (!root || !element) return false;
  try {
    if (typeof root.contains === "function" && !root.contains(element)) return false;
  } catch (_error) { return false; }
  // Relative attachment is authoritative while the host builds an off-DOM
  // contentRef. Only reject document disconnection when the owning root itself
  // is already connected.
  if (root.isConnected !== false && element.isConnected === false) return false;
  if (element.hidden === true) return false;
  try {
    if (element.classList?.contains?.("hidden") || element.classList?.contains?.("invisible")) return false;
    if (clean(element.getAttribute?.("aria-hidden")).toLowerCase() === "true") return false;
    if (clean(element.style?.display).toLowerCase() === "none") return false;
    if (["hidden", "collapse"].includes(clean(element.style?.visibility).toLowerCase())) return false;
  } catch (_error) { return false; }
  return true;
}

// A mounted shell/header is not a usable Picker. Editor 0.122 can retain those
// two elements while replacing only the authored body, producing a large black
// node that the former root-only lifecycle guard mistook for a healthy mount.
// Validate the substantive body for the live mode so partial host replacement
// is recovered just like a complete root replacement.
export function hmbVideoPickerHasMountedBody(container, expandedOverride = null) {
  const clip = container?.querySelector?.(".hmbvp-clip") || null;
  const root = clip?.querySelector?.(".hmbvp") || container?.querySelector?.(".hmbvp") || null;
  if (!clip || !root) return false;
  if (!hmbVideoPickerBodyElementAttached(container, clip)) return false;
  if (!hmbVideoPickerBodyElementAttached(clip, root)) return false;
  const header = root.querySelector?.(".top[data-picker-toggle-surface='header']") || null;
  if (!hmbVideoPickerBodyElementAttached(root, header)) return false;
  const mountedView = clean(root.getAttribute?.("data-picker-view")).toLowerCase();
  const expanded = typeof expandedOverride === "boolean"
    ? expandedOverride
    : mountedView === "expanded"
      ? true
      : mountedView === "compact"
        ? false
        : container?.__hmbVideoPickerExpanded !== false;
  if (!expanded) {
    const summary = root.querySelector?.("[data-picker-compact-summary='true']") || null;
    return hmbVideoPickerBodyElementAttached(root, summary);
  }
  const sceneLoad = root.querySelector?.(":scope > .scene-load-bar")
    || root.querySelector?.(".scene-load-bar")
    || null;
  const mainGrid = root.querySelector?.(":scope > .main-grid")
    || root.querySelector?.(".main-grid")
    || null;
  return hmbVideoPickerBodyElementAttached(root, sceneLoad)
    && hmbVideoPickerBodyElementAttached(root, mainGrid);
}

function hmbVideoPickerFragmentHasExpandedBody(fragment) {
  if (!fragment?.querySelector) return false;
  return Boolean(fragment.querySelector(".scene-load-bar") && fragment.querySelector(".main-grid"));
}

export function hmbSetVideoPickerHybridView(
  container,
  expanded,
  compactPickerMarkup = "",
) {
  const clip = container?.querySelector?.(".hmbvp-clip") || null;
  const root = clip?.querySelector?.(".hmbvp") || container?.querySelector?.(".hmbvp") || null;
  const header = root?.querySelector?.(":scope > .top[data-picker-toggle-surface='header']")
    || root?.querySelector?.(".top[data-picker-toggle-surface='header']")
    || null;
  const doc = hmbVideoPickerHybridDocument(container);
  if (!container || !clip || !root || !header || !doc?.createDocumentFragment) return false;

  if (expanded) {
    // Idempotent calls must not consume or replace a healthy live body. This is
    // important when two host state echoes arrive around the same double-click.
    if (
      clean(root.getAttribute?.("data-picker-view")) === "expanded"
      && hmbVideoPickerHasMountedBody(container, true)
    ) {
      container.__hmbVideoPickerExpanded = true;
      return true;
    }
    const expandedFragment = container.__hmbVideoPickerExpandedFragment || null;
    // Do not detach the compact summary unless a complete expanded dashboard is
    // ready to replace it. A missing/stale fragment must leave the current view
    // usable while the mounted-body guard schedules a clean factory recovery.
    if (!expandedFragment || !hmbVideoPickerFragmentHasExpandedBody(expandedFragment)) return false;
    // The card catalog remains the same Loader; only its playback surface is
    // changing. Settle the compact card player before detaching that surface so
    // its late media events cannot mutate the expanded viewport controls.
    container.__hmbVideoPickerCompactThumbnailController?.suspend?.();
    hmbCancelVideoPickerPendingPreviewStart(container);
    hmbCancelVideoPickerPlaybackIntent(container);
    hmbReleaseVideoPickerCompactSharedPlayer(container);
    const compactFragment = container.__hmbVideoPickerCompactFragment
      || doc.createDocumentFragment();
    const compactStyle = container.querySelector?.("style[data-picker-compact-style='true']") || null;
    const compactSummary = root.querySelector?.("[data-picker-compact-summary='true']") || null;
    compactSummary?.querySelectorAll?.("video")?.forEach?.((media) => {
      hmbPauseVideoPickerWithDebt(media);
    });
    if (compactStyle) compactFragment.append?.(compactStyle);
    if (compactSummary) compactFragment.append?.(compactSummary);
    container.__hmbVideoPickerCompactFragment = compactFragment;
    root.append?.(expandedFragment);
    if (!hmbVideoPickerHasMountedBody(container, true)) return false;
    root.classList?.remove?.("hmbvp-compact");
    root.setAttribute?.("data-picker-view", "expanded");
    clip.setAttribute?.("data-picker-view", "expanded");
    container.__hmbVideoPickerExpanded = true;
    return true;
  }

  // A duplicate compact request is a no-op. Without this guard it can move the
  // already mounted compact summary into the expanded fragment, leaving only
  // the fixed header visible.
  if (
    clean(root.getAttribute?.("data-picker-view")) === "compact"
    && hmbVideoPickerHasMountedBody(container, false)
  ) {
    container.__hmbVideoPickerExpanded = false;
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
    return true;
  }

  let compactFragment = container.__hmbVideoPickerCompactFragment || null;
  if (!compactFragment) {
    compactFragment = hmbCreateVideoPickerCompactFragment(container, compactPickerMarkup);
    if (!compactFragment) return false;
    container.__hmbVideoPickerCompactFragment = compactFragment;
  }
  const compactStyle = compactFragment.querySelector?.("style[data-picker-compact-style='true']") || null;
  const compactSummary = compactFragment.querySelector?.("[data-picker-compact-summary='true']") || null;
  if (!compactStyle || !compactSummary) return false;

  let expandedFragment = container.__hmbVideoPickerExpandedFragment || null;
  if (!expandedFragment) {
    expandedFragment = doc.createDocumentFragment();
    container.__hmbVideoPickerExpandedFragment = expandedFragment;
  }
  // The viewport is about to become detached. Cancel its single shared
  // playback intent before pause() queues an event against the next surface.
  hmbCancelVideoPickerPendingPreviewStart(container);
  hmbCancelVideoPickerPlaybackIntent(container);
  const viewport = root.querySelector?.("#picker-video") || null;
  hmbClearPickerNextPoster(container);
  hmbRememberPickerPlaybackPosition(viewport);
  hmbPauseVideoPickerWithDebt(viewport);
  for (let node = header.nextSibling; node;) {
    const next = node.nextSibling;
    expandedFragment.append?.(node);
    node = next;
  }

  container.insertBefore?.(compactStyle, clip);
  compactSummary.classList?.add?.("nodrag");
  root.append?.(compactSummary);
  if (!hmbVideoPickerHasMountedBody(container, false)) return false;
  root.classList?.add?.("hmbvp-compact");
  root.setAttribute?.("data-picker-view", "compact");
  clip.setAttribute?.("data-picker-view", "compact");
  container.__hmbVideoPickerExpanded = false;
  hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
  return true;
}

// The embedding React Flow host can expose its useUpdateNodeInternals callback
// on props or the exact node/container.  The bubbling event is the fallback
// bridge for hosts that keep the hook inside their React boundary.
export function hmbRequestVideoPickerNodeInternalsUpdate(container, props = null) {
  return false;
}

function hmbVideoPickerInlineGeometrySignature(shell) {
  if (!shell?.style) return "";
  return HMB_VIDEO_PICKER_GEOMETRY_PROPERTIES.map((property) => {
    const camelProperty = property.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
    return clean(
      shell.style.getPropertyValue?.(property)
      || shell.style[camelProperty]
      || "",
    );
  }).join("|");
}

export function hmbVideoPickerNodeInternalsSignature(
  container,
  stateValue = undefined,
  expandedOverride = null,
) {
  const shell = findReactFlowNode(container);
  if (!shell) return "";
  const expanded = typeof expandedOverride === "boolean"
    ? expandedOverride
    : container?.__hmbVideoPickerExpanded === true;
  const state = stateValue === undefined
    ? normalize(container?.__hmbAuthoritativePickerState || {})
    : normalize(stateValue);
  const contentHeight = expanded
    ? Math.max(HMB_PICKER_CONTENT_FALLBACK_HEIGHT, hmbPickerInnerRequiredHeight(container))
    : hmbVideoPickerCompactMeasurementHeightFromNormalizedState(state);
  return [
    expanded ? "expanded" : "compact",
    contentHeight,
    hmbVideoPickerInlineGeometrySignature(shell),
  ].join("::");
}

function hmbVideoPickerAnimationFrameApi(container) {
  const ownerView = container?.ownerDocument?.defaultView
    || (typeof window !== "undefined" ? window : null);
  const request = ownerView?.requestAnimationFrame
    || (typeof requestAnimationFrame === "function" ? requestAnimationFrame : null);
  const cancel = ownerView?.cancelAnimationFrame
    || (typeof cancelAnimationFrame === "function" ? cancelAnimationFrame : null);
  return {
    request: typeof request === "function"
      ? request.bind(ownerView || globalThis)
      : (callback) => setTimeout(callback, 0),
    cancel: typeof cancel === "function"
      ? cancel.bind(ownerView || globalThis)
      : (handle) => clearTimeout(handle),
  };
}

export function hmbCancelVideoPickerNodeInternalsUpdate(container) {
  const shell = findReactFlowNode(container);
  const record = shell ? hmbVideoPickerNodeInternalsSchedulers.get(shell) : null;
  if (!record) return false;
  if (record.firstFrame) {
    try { record.cancel(record.firstFrame); } catch (_error) {}
  }
  if (record.secondFrame) {
    try { record.cancel(record.secondFrame); } catch (_error) {}
  }
  record.firstFrame = 0;
  record.secondFrame = 0;
  record.latest = null;
  record.force = false;
  container?.removeAttribute?.("data-hmb-video-picker-node-internals-pending");
  return true;
}

// Every geometry producer (cold mount, mode transition, ResizeObserver and
// regional props update) enters this one settled queue. The queue samples the
// final node-local signature after two frames and publishes at most once for a
// stable bound. It never calls a viewport, fitView, zoom or transform API.
export function hmbScheduleVideoPickerNodeInternalsUpdate(
  container,
  props = null,
  options = {},
) {
  container?.removeAttribute?.("data-hmb-video-picker-node-internals-pending");
  return false;
}

export function hmbDetachVideoPickerDom(container) {
  if (!container) return [];
  const nodes = Array.from(container.childNodes || container.children || []);
  for (const node of nodes) {
    try { container.removeChild?.(node); } catch (_error) { node.remove?.(); }
  }
  return nodes;
}

export function hmbRestoreVideoPickerDom(container, nodes) {
  if (!container || !Array.isArray(nodes)) return false;
  hmbDetachVideoPickerDom(container);
  for (const node of nodes) container.appendChild?.(node);
  return true;
}

function hmbRestoreVideoPickerCompactContainerMinimum(container) {
  const record = hmbVideoPickerCompactContainerMinimums.get(container);
  if (!record) return;
  const current = hmbVideoPickerHybridStyleValue(container, "min-height");
  if (current.value === record.applied && current.priority === "important") {
    if (record.saved.value) {
      container.style.setProperty("min-height", record.saved.value, record.saved.priority);
    } else container.style.removeProperty("min-height");
  }
  hmbVideoPickerCompactContainerMinimums.delete(container);
}

export function hmbApplyVideoPickerCompactHostSizing(container, stateValue = undefined) {
  if (
    !container?.style
    || container.__hmbVideoPickerExpanded === true
    || hmbVideoPickerIsHostMeasurementClone(container)
  ) return 0;
  hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
  const picker = container.querySelector?.(".hmbvp");
  const clip = container.querySelector?.(".hmbvp-clip");
  if (clean(picker?.getAttribute?.("data-picker-view")) !== "compact") return 0;
  const currentMinimum = hmbVideoPickerHybridStyleValue(container, "min-height");
  let minimumRecord = hmbVideoPickerCompactContainerMinimums.get(container);
  if (!minimumRecord) {
    minimumRecord = { saved: currentMinimum, applied: "" };
    hmbVideoPickerCompactContainerMinimums.set(container, minimumRecord);
  } else if (currentMinimum.value !== minimumRecord.applied || currentMinimum.priority !== "important") {
    minimumRecord.saved = currentMinimum;
  }
  // A live widget's shot count owns compact height. Only legacy callers with
  // no state must reset the inline heights to measure the rendered content.
  const modelHeight = stateValue && typeof stateValue === "object"
    ? hmbVideoPickerCompactMeasurementHeightFromNormalizedState(stateValue)
    : 0;
  for (const element of modelHeight > 0 ? [container] : [container, clip, picker]) {
    hmbSetPickerStyleIfChanged(element, "height", "auto");
    if (!modelHeight) hmbSetPickerStyleIfChanged(element, "min-height", "0px");
    hmbSetPickerStyleIfChanged(element, "max-height", "none");
  }
  for (const element of [container, clip, picker]) {
    hmbSetPickerStyleIfChanged(element, "box-sizing", "border-box");
  }
  // The authored row may size only its own container. Mutating adaptive host
  // ancestors made Editor DOM variants resize the whole workspace.
  hmbSetPickerStyleIfChanged(container, "overflow", "visible");
  hmbSetPickerStyleIfChanged(clip, "overflow", "hidden");
  hmbSetPickerStyleIfChanged(picker, "overflow-x", "hidden");
  hmbSetPickerStyleIfChanged(picker, "overflow-y", "visible");
  const layoutHeight = modelHeight > 0 ? 0 : Math.max(
    Number(picker?.offsetHeight || 0),
    Number(picker?.scrollHeight || 0),
  );
  const visualHeight = modelHeight > 0 ? 0 : Number(picker?.getBoundingClientRect?.()?.height || 0);
  const measuredVisible = modelHeight > 0
    ? modelHeight
    : layoutHeight > 0
      ? layoutHeight
      : visualHeight / Math.max(0.05, hmbPickerElementScaleY(picker));
  const measured = Math.ceil(measuredVisible > 0
    ? measuredVisible
    : HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT);
  minimumRecord.root = picker;
  minimumRecord.clip = clip;
  const prior = minimumRecord.geometry;
  hmbSetVideoPickerCompactFrameHeight(container, minimumRecord,
    prior?.contentHeight === measured ? prior.frameHeight : measured);
  // Keep the hidden allocator's fixed Shot contract independent of display slack.
  return measured;
}

function hmbSetVideoPickerCompactFrameHeight(container, minimumRecord, frameHeight) {
  const measuredPixels = `${frameHeight}px`;
  // The Editor writes its allocator height onto the raw widget container
  // again after the hidden measurement changes, without calling update().
  // Protect this innermost host too: the row alone cannot stop that stale
  // height from clipping the authored frame on expanded -> compact switches.
  hmbSetPickerStyleIfChanged(container, "min-height", measuredPixels, "important");
  minimumRecord.applied = measuredPixels;
  for (const element of [minimumRecord.clip, minimumRecord.root]) {
    if (!element?.style) continue;
    hmbSetPickerStyleIfChanged(element, "height", measuredPixels);
    hmbSetPickerStyleIfChanged(element, "min-height", measuredPixels);
    hmbSetPickerStyleIfChanged(element, "max-height", measuredPixels);
  }
  if (container.dataset && container.dataset.hmbVideoPickerCompactContentHeight !== String(frameHeight)) {
    container.dataset.hmbVideoPickerCompactContentHeight = String(frameHeight);
  }
}

function hmbReuseVideoPickerCompactGeometry(container, state) {
  if (!state || typeof state !== "object") return false;
  const sizing = hmbVideoPickerCompactContainerMinimums.get(container);
  const geometry = sizing?.geometry;
  if (!geometry || geometry.contentHeight !== hmbVideoPickerCompactMeasurementHeightFromNormalizedState(state)
    || geometry.shell !== hmbVideoPickerExactReactFlowNode(container)
    || sizing.root !== container.querySelector?.(".hmbvp") || sizing.clip !== container.querySelector?.(".hmbvp-clip")) return false;
  const pixels = `${geometry.frameHeight}px`;
  const hostHeight = hmbVideoPickerHybridStyleValue(container, "height");
  const hostHeightIsCurrent = hostHeight.value === "auto" && !hostHeight.priority;
  const hasAllocatorHeight = !hostHeight.priority && /^\d+(?:\.\d+)?px$/.test(hostHeight.value);
  if (!hostHeightIsCurrent && !hasAllocatorHeight) return false;
  if (!hmbVideoPickerInlineStyleMatches(container, "min-height", pixels, "important")
    || !hmbVideoPickerInlineStyleMatches(container, "max-height", "none")
    || !hmbVideoPickerInlineStyleMatches(container, "overflow", "visible")
    || !hmbVideoPickerInlineStyleMatches(sizing.clip, "overflow", "hidden")
    || !hmbVideoPickerInlineStyleMatches(sizing.root, "overflow-x", "hidden")
    || !hmbVideoPickerInlineStyleMatches(sizing.root, "overflow-y", "visible")
    || ![container, sizing.clip, sizing.root].every(element => hmbVideoPickerInlineStyleMatches(element, "box-sizing", "border-box"))
    || ![sizing.clip, sizing.root].every(element => ["height", "min-height", "max-height"].every(
      property => hmbVideoPickerInlineStyleMatches(element, property, pixels),
    ))
    || !Object.entries(geometry.compactProperties).every(([property, value]) => (
      hmbVideoPickerInlineStyleMatches(geometry.shell, property, value, "important")
    ))) return false;
  const chrome = hmbVideoPickerCompactChromeSignature(container, geometry.shell);
  if (chrome.length !== geometry.chrome.length || chrome.some((value, index) => value !== geometry.chrome[index])) return false;
  const targets = hmbVideoPickerCompactTailTargets(container);
  const applied = hmbVideoPickerCompactTailReclaims.get(container);
  if (!targets) return !applied && hostHeightIsCurrent;
  const tailIsCurrent = applied?.layoutRow === targets.layoutRow && applied.trailingSpacer === targets.trailingSpacer
    && HMB_VIDEO_PICKER_COMPACT_TAIL_ROW_PROPERTIES.every(property => (
      hmbVideoPickerInlineStyleMatches(targets.layoutRow, property, pixels, "important")
    ))
    && HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_PROPERTIES.every(property => (
      hmbVideoPickerInlineStyleMatches(targets.trailingSpacer, property, HMB_VIDEO_PICKER_COMPACT_TAIL_SPACER_STYLE[property], "important")
    ));
  // Griptape can rewrite the widget's raw height while the compact minimum,
  // allocator row and chrome still agree. Repair only that declaration.
  if (tailIsCurrent && hasAllocatorHeight) hmbSetPickerStyleIfChanged(container, "height", "auto");
  return tailIsCurrent;
}

function hmbReconcileVideoPickerCompactGeometry(container, state) {
  // Changing the active Shot or its videos keeps the fixed Shot rows intact.
  // Check our inline ownership without measuring rendered positions, so a
  // change to the real allocator still takes the same repair path.
  if (hmbReuseVideoPickerCompactGeometry(container, state)) return false;
  const height = hmbApplyVideoPickerCompactHostSizing(container, state);
  hmbApplyVideoPickerCompactGeometry(container, height);
  return true;
}

export function hmbInstallVideoPickerCompactHostSizing(
  container,
  cleanupList = [],
  props = null,
  initialStateValue = undefined,
) {
  if (!container) return () => {};
  let firstFrame = 0;
  let disposed = false;
  let latestStateValue = initialStateValue;
  const useAnimationFrame = typeof requestAnimationFrame === "function";
  const frame = useAnimationFrame ? requestAnimationFrame : (callback) => setTimeout(callback, 0);
  const cancel = useAnimationFrame && typeof cancelAnimationFrame === "function"
    ? cancelAnimationFrame
    : (handle) => clearTimeout(handle);
  const cancelPending = () => {
    if (firstFrame) cancel(firstFrame);
    firstFrame = 0;
  };
  const schedule = (nextStateValue = undefined) => {
    if (disposed || container.__hmbVideoPickerExpanded === true) return;
    if (nextStateValue !== undefined) latestStateValue = nextStateValue;
    cancelPending();
    container.setAttribute?.("data-hmb-video-picker-compact-sizing-pending", "true");
    firstFrame = frame(() => {
      firstFrame = 0;
      if (
        disposed
        || container.__hmbVideoPickerExpanded === true
        || hmbVideoPickerIsHostMeasurementClone(container)
      ) return;
      const compactContentHeight = hmbApplyVideoPickerCompactHostSizing(
        container,
        latestStateValue,
      );
      hmbApplyVideoPickerCompactGeometry(container, compactContentHeight);
      container.removeAttribute?.("data-hmb-video-picker-compact-sizing-pending");
    });
  };
  container.__hmbScheduleVideoPickerCompactHostSizing = schedule;
  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    cancelPending();
    container.removeAttribute?.("data-hmb-video-picker-compact-sizing-pending");
    if (container.__hmbScheduleVideoPickerCompactHostSizing === schedule) {
      delete container.__hmbScheduleVideoPickerCompactHostSizing;
    }
  };
  if (Array.isArray(cleanupList)) cleanupList.push(cleanup);
  schedule();
  return schedule;
}

function hmbApplyPickerInitialNodeSizeOnce(container) {
  return false;
}

function hmbPickerNodeVerticalMetrics(container, shell) {
  let topOffset = 0;
  let bottomInset = 8;
  try {
    const shellRect = shell?.getBoundingClientRect?.();
    const containerRect = container?.getBoundingClientRect?.();
    const scale = hmbPickerElementScaleY(shell) || 1;
    let measuredTopOffset = 0;
    if (shellRect && containerRect) {
      measuredTopOffset = Math.max(0, (containerRect.top - shellRect.top) / Math.max(0.05, scale));
    }
    const naturalTopOffset = hmbPickerNaturalTopInset(container, shell);
    // Flex/grid hosts can push a fixed-size custom widget to the bottom of a
    // resized node. That visual gap must not be treated as required chrome or
    // the picker can never grow back into it.
    topOffset = naturalTopOffset > 0
      ? (measuredTopOffset > 0 ? Math.min(measuredTopOffset, naturalTopOffset) : naturalTopOffset)
      : measuredTopOffset;
    const style = shell && window.getComputedStyle ? window.getComputedStyle(shell) : null;
    if (style) {
      bottomInset += (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.borderBottomWidth) || 0);
    }
  } catch (_error) {}
  return { topOffset, bottomInset };
}

function hmbRequiredPickerNodeHeight(container, preferredShell = null) {
  const shell = preferredShell || findReactFlowNode(container);
  if (!shell || !container) return HMB_MIN_NODE_HEIGHT;
  const innerRequired = hmbPickerInnerRequiredHeight(container);
  let topOffset = 0;
  let bottomInset = 8;
  try {
    const shellRect = shell.getBoundingClientRect?.();
    const containerRect = container.getBoundingClientRect?.();
    const scale = hmbPickerElementScaleY(shell) || 1;
    if (shellRect && containerRect) {
      topOffset = Math.max(0, (containerRect.top - shellRect.top) / Math.max(0.05, scale));
    }
    const style = window.getComputedStyle ? window.getComputedStyle(shell) : null;
    if (style) {
      bottomInset += (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.borderBottomWidth) || 0);
    }
  } catch (_error) {}
  return Math.max(HMB_MIN_NODE_HEIGHT, Math.ceil(topOffset + innerRequired + bottomInset));
}

export function hmbPickerNodeShellHeight(shell) {
  if (!shell) return 0;
  try {
    const value = Number(shell.offsetHeight || 0);
    if (Number.isFinite(value) && value > 0) return Math.round(value);
  } catch (_error) {}
  try {
    const rect = shell.getBoundingClientRect?.();
    const scale = hmbPickerElementScaleY(shell) || 1;
    if (rect && rect.height > 0) return Math.round(rect.height / Math.max(0.05, scale));
  } catch (_error) {}
  return 0;
}

function hmbReadPickerShellMetrics(shell) {
  const height = hmbPickerNodeShellHeight(shell);
  if (!(height > 0)) return null;
  let rect = null;
  try { rect = shell.getBoundingClientRect?.() || null; } catch (_error) {}
  const scale = hmbPickerElementScaleY(shell, rect);
  let bottomInset = 0;
  try {
    const style = window.getComputedStyle ? window.getComputedStyle(shell) : null;
    bottomInset = Math.max(
      0,
      (parseFloat(style?.paddingBottom || "0") || 0)
      + (parseFloat(style?.borderBottomWidth || "0") || 0),
    );
  } catch (_error) {}
  return { height, rect, scale, bottomInset };
}

function hmbPickerHeightFromShellMetrics(element, shell, metrics) {
  if (!metrics) return 0;
  let topOffset = 0;
  try {
    const elementRect = element.getBoundingClientRect?.();
    let measuredTopOffset = 0;
    if (metrics.rect && elementRect) {
      measuredTopOffset = Math.max(
        0,
        (Number(elementRect.top || 0) - Number(metrics.rect.top || 0)) / Math.max(0.05, metrics.scale),
      );
    }
    const naturalTopOffset = hmbPickerNaturalTopInset(element, shell);
    topOffset = naturalTopOffset > 0
      ? (measuredTopOffset > 0 ? Math.min(measuredTopOffset, naturalTopOffset) : naturalTopOffset)
      : measuredTopOffset;
  } catch (_error) {
    topOffset = hmbPickerNaturalTopInset(element, shell);
  }
  return Math.max(1, Math.floor(metrics.height - topOffset - metrics.bottomInset));
}

export function hmbPickerAvailableHeightToShell(element, shell) {
  if (!element || !shell) return 0;
  return hmbPickerHeightFromShellMetrics(element, shell, hmbReadPickerShellMetrics(shell));
}

function hmbPickerParameterLayoutRow(container, parameterName) {
  if (!container) return null;
  const selector = `[data-parameter-name="${parameterName}"]`;
  let parameterRow = null;
  try {
    parameterRow = container.closest?.(selector) || null;
  } catch (_error) {}
  if (!parameterRow) {
    let current = container.parentElement || null;
    for (let depth = 0; current && depth < 12; depth += 1, current = current.parentElement) {
      if (String(current.getAttribute?.("data-parameter-name") || "") === parameterName) {
        parameterRow = current;
        break;
      }
    }
  }
  const layoutRow = parameterRow?.parentElement || null;
  return layoutRow?.style ? layoutRow : null;
}

export function hmbStretchPickerAdaptiveStack(container, layoutRow, preferredShell = null) {
  void layoutRow;
  void preferredShell;
  return hmbApplyPickerHostSizing(container);
}

export function hmbApplyPickerCommandRowReclaim(container) {
  const shell = findReactFlowNode(container);
  const reclaim = Number(shell?.__hmbPickerCommandRowReclaim || 0);
  if (!(reclaim > 0)) return 0;
  const layoutRow = hmbPickerParameterLayoutRow(container, "HMB_PICKER_STATE");
  if (!layoutRow?.style) return 0;

  // The command bridge owns its own zero-height collapse. Clear the former
  // adaptive-stack overrides so the visible picker can retain its natural
  // content height without a flex/height feedback loop.
  for (const property of [
    "position", "top", "left", "right", "bottom", "width", "margin",
    "height", "min-height", "max-height", "flex", "overflow",
  ]) {
    layoutRow.style.removeProperty(property);
  }
  delete layoutRow.dataset.hmbPickerHeightPropagation;

  const stack = layoutRow.parentElement;
  const trailingSpacer = Array.from(stack?.children || []).find(
    (element) => String(element.getAttribute?.("aria-hidden") || "").toLowerCase() === "true",
  );
  if (trailingSpacer?.style) {
    trailingSpacer.style.setProperty("height", "0px", "important");
    trailingSpacer.style.setProperty("min-height", "0px", "important");
    trailingSpacer.style.setProperty("flex", "0 0 0px", "important");
    trailingSpacer.style.setProperty("overflow", "hidden", "important");
  }
  return 1;
}

function hmbFitPickerHostWithinNode(
  container,
  preferredShell = null,
  requiredInnerHeight = null,
  preferredNodeHeight = 0,
) {
  void preferredShell;
  void preferredNodeHeight;
  return hmbApplyPickerHostSizing(container, requiredInnerHeight);
}

function hmbEnsurePickerNodeFits(container, preferredShell = null, measuredInnerHeight = null) {
  return preferredShell || findReactFlowNode(container);
}

function hmbPickerFitMeasurementSignature(container, shell, measuredInnerHeight = null) {
  const dimension = (element, axis) => {
    if (!element) return 0;
    const offsetValue = axis === "width" ? element.offsetWidth : element.offsetHeight;
    if (Number(offsetValue || 0) > 0) return Math.round(Number(offsetValue));
    try {
      const rect = element.getBoundingClientRect?.();
      return Math.round(Number(rect?.[axis] || 0));
    } catch (_error) {
      return 0;
    }
  };
  const innerHeight = Math.max(
    HMB_PICKER_CONTENT_FALLBACK_HEIGHT,
    Math.ceil(Number(measuredInnerHeight) || hmbPickerInnerRequiredHeight(container)),
  );
  const rightStack = container?.querySelector?.(".right-stack");
  const centerStack = container?.querySelector?.(".center-stack");
  const hostTargets = hmbVideoPickerExactStateRowTargets(container);
  const hostStyleSignature = (element, properties) => properties.map((property) => {
    const current = hmbVideoPickerHybridStyleValue(element, property);
    return `${property}=${current.value}!${current.priority}`;
  }).join(",");
  const elementIdentity = (element) => {
    if (!element || (typeof element !== "object" && typeof element !== "function")) return 0;
    let identity = hmbVideoPickerFitElementIds.get(element) || 0;
    if (!identity) {
      identity = ++hmbVideoPickerFitElementSequence;
      hmbVideoPickerFitElementIds.set(element, identity);
    }
    return identity;
  };
  const hostMarker = (element) => clean(
    element?.getAttribute?.(HMB_VIDEO_PICKER_EXPANDED_HOST_ATTRIBUTE),
  );
  return [
    innerHeight,
    dimension(container, "width"),
    dimension(container, "height"),
    dimension(rightStack, "height"),
    dimension(centerStack, "height"),
    dimension(shell, "width"),
    hmbPickerNodeShellHeight(shell),
    dimension(hostTargets?.layoutRow, "height"),
    dimension(hostTargets?.trailingSpacer, "height"),
    elementIdentity(hostTargets?.layoutRow),
    elementIdentity(hostTargets?.trailingSpacer),
    hostMarker(container),
    hostMarker(hostTargets?.layoutRow),
    hostMarker(hostTargets?.trailingSpacer),
    hostStyleSignature(
      container,
      HMB_VIDEO_PICKER_EXPANDED_HOST_CONTAINER_PROPERTIES,
    ),
    hostStyleSignature(
      hostTargets?.layoutRow,
      HMB_VIDEO_PICKER_EXPANDED_HOST_ROW_PROPERTIES,
    ),
    hostStyleSignature(
      hostTargets?.trailingSpacer,
      HMB_VIDEO_PICKER_EXPANDED_HOST_SPACER_PROPERTIES,
    ),
  ].join(":");
}

export function hmbAlignPickerOuterBottom(container, preferredShell = null, allowShrink = true) {
  return { changed: false, height: 0, delta: 0 };
}

function nodeDepthMap(nodes) {
  const byPath = new Map(nodes.map((node) => [clean(node.full_path), node]));
  const memo = new Map();
  const depth = (path) => {
    if (memo.has(path)) return memo.get(path);
    const parent = clean(byPath.get(path)?.parent_path);
    const value = parent && byPath.has(parent) ? depth(parent) + 1 : 0;
    memo.set(path, value);
    return value;
  };
  nodes.forEach((node) => depth(clean(node.full_path)));
  return memo;
}

export function hmbNormalizeDepthSettings(value) {
  const source = value && typeof value === "object" ? value : {};
  return {
    range: ["close", "middle", "far"].includes(source.range) ? source.range : "close",
    expanded_roots: Array.from(new Set((Array.isArray(source.expanded_roots) ? source.expanded_roots : []).map(clean).filter(Boolean))),
  };
}

function filteredVisibleNodes(state) {
  const settings = hmbNormalizeDepthSettings(state.depth_settings);
  const depthExpanded = new Set(settings.expanded_roots);
  const query = clean(state.outliner_search).toLowerCase();
  const roots = Array.isArray(state?.outliner_nodes) ? state.outliner_nodes : [];
  const nodes = roots.flatMap(root => [root, ...((query || depthExpanded.has(clean(root.full_path))) && Array.isArray(root.depth_meshes)
    ? root.depth_meshes.map(mesh => ({ ...mesh, node_kind: "mesh", parent_path: clean(root.full_path) })) : [])]);
  const byPath = new Map(nodes.map((node) => [clean(node.full_path), node]));
  const expanded = new Set([...(state.outliner_expanded || []), ...settings.expanded_roots]);
  if (query) {
    const keep = new Set();
    nodes.forEach((node) => {
      const path = clean(node.full_path);
      const haystack = `${clean(node.name)} ${path} ${clean(node.namespace)}`.toLowerCase();
      if (!haystack.includes(query)) return;
      keep.add(path);
      let parent = clean(node.parent_path);
      while (parent) {
        keep.add(parent);
        parent = clean(byPath.get(parent)?.parent_path);
      }
    });
    return nodes.filter((node) => keep.has(clean(node.full_path)));
  }
  return nodes.filter((node) => {
    let parent = clean(node.parent_path);
    while (parent) {
      if (!expanded.has(parent)) return false;
      parent = clean(byPath.get(parent)?.parent_path);
    }
    return true;
  });
}

// A state revision replaces the outliner array. Scroll events within that
// revision can reuse the same tree projection and depth map.
const hmbPickerOutlinerDerivedByNodes = new WeakMap();

function hmbPickerOutlinerDerived(state) {
  const roots = Array.isArray(state?.outliner_nodes) ? state.outliner_nodes : [];
  const visibilityKey = JSON.stringify([
    state?.outliner_expanded, state?.outliner_search, state?.depth_settings,
  ]);
  const cached = hmbPickerOutlinerDerivedByNodes.get(roots);
  if (cached?.visibilityKey === visibilityKey) return cached;
  const allNodes = cached?.allNodes || hmbPickerAllOutlinerNodes(state);
  const derived = {
    visibilityKey,
    visible: filteredVisibleNodes(state),
    allNodes,
    depthMap: cached?.depthMap || nodeDepthMap(allNodes),
  };
  hmbPickerOutlinerDerivedByNodes.set(roots, derived);
  return derived;
}

export function hmbPickerOutlinerWindow(state, scrollTop = 0, viewportHeight = 0, options = {}) {
  const visible = hmbPickerOutlinerDerived(state).visible;
  const rowHeight = Math.max(1, Number(options.rowHeight || HMB_PICKER_OUTLINER_ROW_HEIGHT));
  const maximumRows = Math.max(24, Number(options.maximumRows || HMB_PICKER_OUTLINER_WINDOW_ROWS));
  const overscanRows = Math.max(2, Number(options.overscanRows || HMB_PICKER_OUTLINER_OVERSCAN_ROWS));
  const viewportRows = Math.max(1, Math.ceil(Math.max(0, Number(viewportHeight || 0)) / rowHeight));
  const renderedRows = Math.min(
    maximumRows,
    Math.max(24, viewportRows + (overscanRows * 2)),
  );
  if (visible.length <= renderedRows) {
    return {
      nodes: visible,
      total: visible.length,
      start: 0,
      end: visible.length,
      topSpacer: 0,
      bottomSpacer: 0,
      rowHeight,
      virtualized: false,
    };
  }
  let start = Math.max(0, Math.floor(Math.max(0, Number(scrollTop || 0)) / rowHeight) - overscanRows);
  start = Math.min(start, Math.max(0, visible.length - renderedRows));
  const forcePath = clean(options.forcePath);
  if (forcePath) {
    const forceIndex = visible.findIndex((node) => clean(node?.full_path) === forcePath);
    if (forceIndex >= 0 && (forceIndex < start || forceIndex >= start + renderedRows)) {
      start = Math.max(0, Math.min(
        visible.length - renderedRows,
        forceIndex - Math.floor(renderedRows / 2),
      ));
    }
  }
  const end = Math.min(visible.length, start + renderedRows);
  return {
    nodes: visible.slice(start, end),
    total: visible.length,
    start,
    end,
    topSpacer: start * rowHeight,
    bottomSpacer: Math.max(0, (visible.length - end) * rowHeight),
    rowHeight,
    virtualized: true,
  };
}

function outlinerHtml(state, bindings, tr, locked = false, options = {}) {
  if (!Array.isArray(state?.outliner_nodes) || !state.outliner_nodes.length) {
    return `<div class="empty-pane"><b>${escapeHtml(tr.noPreviewTitle)}</b><span>${escapeHtml(tr.noPreviewBody)}</span></div>`;
  }
  const derived = hmbPickerOutlinerDerived(state);
  const depthMap = derived.depthMap;
  const expanded = new Set(state.outliner_expanded);
  const assignedByPath = new Map(bindings.map((item) => [clean(item.full_dag_path), clean(item.color)]));
  const selectedPaths = clean(state.outliner_selection_scope) === hmbPickerOutlinerSelectionScope(state)
    && Array.isArray(state.selected_outliner_paths)
    ? new Set(state.selected_outliner_paths.map(clean))
    : new Set(hmbPickerSelectedOutlinerNodes(state, derived.allNodes).map(item => clean(item.full_path)));
  const selectedHasColor = [...selectedPaths].some(path => assignedByPath.has(path));
  const showSmooth = state.scene_engine !== "blender";
  const smoothOverrides = hmbNormalizeSmoothPreviewOverrides(state.smooth_preview_overrides);
  const visibilitySlot = 1;
  const selectedVisibility = state.slot_visibility.find(
    (item) => Number(item?.video_slot || 0) === visibilitySlot,
  );
  const hiddenPaths = new Set(Array.isArray(selectedVisibility?.hidden_paths) ? selectedVisibility.hidden_paths.map(clean) : []);
  const depthSettings = hmbNormalizeDepthSettings(state.depth_settings);
  const windowed = hmbPickerOutlinerWindow(
    state,
    options.scrollTop,
    options.viewportHeight,
    { forcePath: options.forcePath },
  );
  const spacer = (edge, height) => height > 0
    ? `<div class="outliner-virtual-spacer" data-outliner-spacer="${edge}" style="height:${Math.round(height)}px;flex:0 0 ${Math.round(height)}px" aria-hidden="true"></div>`
    : "";
  return `<div class="outliner-list" role="tree" aria-multiselectable="true" aria-label="${escapeHtml(tr.outliner)}" data-outliner-total="${windowed.total}" data-outliner-start="${windowed.start}" data-outliner-end="${windowed.end}" data-outliner-virtualized="${windowed.virtualized ? "true" : "false"}">${spacer("top", windowed.topSpacer)}${windowed.nodes.map((node, localIndex) => {
    const visibleIndex = windowed.start + localIndex;
    const path = clean(node.full_path);
    const name = clean(node.name) || path.split("|").pop();
    const hasDepthMeshes = Array.isArray(node.depth_meshes) && node.depth_meshes.length > 0;
    const hasChildren = Number(node.child_count || 0) > 0;
    const selected = selectedPaths.has(path);
    const assignedColor = assignedByPath.get(path) || "";
    const canClearColor = !!assignedColor || (selected && selectedHasColor);
    const smoothPressed = showSmooth ? hmbPickerSmoothButtonState(smoothOverrides, path) : "";
    const parentHidden = Array.from(hiddenPaths).some(root => path.startsWith(root + "|"));
    const outputVisible = !parentHidden && !hiddenPaths.has(path);
    const indent = Number(depthMap.get(path) || 0) * 17;
    const rowTabIndex = selected || (!clean(state.selected_outliner_path) && visibleIndex === 0) ? 0 : -1;
    const toggleLabel = expanded.has(path) ? tr.collapseNode : tr.expandNode;
    const visibilityLabel = outputVisible ? tr.outputOn : tr.outputOff;
    return `<div class="outliner-row ${selected ? "selected" : ""} ${outputVisible ? "" : "output-off"}" data-group-path="${escapeHtml(path)}" title="${escapeHtml(path)}" role="treeitem" tabindex="${rowTabIndex}" aria-level="${Number(depthMap.get(path) || 0) + 1}" aria-posinset="${visibleIndex + 1}" aria-setsize="${windowed.total}" aria-selected="${selected ? "true" : "false"}" ${hasChildren ? `aria-expanded="${expanded.has(path) ? "true" : "false"}"` : ""}>
      ${hasDepthMeshes ? `<button type="button" class="tree-toggle" data-depth-toggle-path="${escapeHtml(path)}" aria-expanded="${depthSettings.expanded_roots.includes(path)}" aria-label="${escapeHtml(name + ': ' + tr.depthPass)}">${depthSettings.expanded_roots.includes(path) ? "▾" : "▸"}</button>` : `<button type="button" class="tree-toggle ${hasChildren ? "" : "leaf"}" data-toggle-path="${escapeHtml(path)}" style="margin-left:${indent}px" aria-label="${escapeHtml(hasChildren ? toggleLabel : name)}" ${hasChildren ? "" : "disabled"}>${hasChildren ? (expanded.has(path) ? "▾" : "▸") : ""}</button>`}
      <span class="node-icon">${node.node_kind === "mesh" ? "◆" : "◇"}</span>
      <span class="group-name">${escapeHtml(name)}</span>
      ${node.referenced ? `<span class="ref-tag">${escapeHtml(tr.reference)}</span>` : ""}
      ${assignedColor ? `<span class="assigned-chip" style="${hmbPickerColorStyle(assignedColor, state.marker_catalog)}" title="${escapeHtml(assignedColor)}"></span>` : ""}
      <button type="button" class="eye-toggle ${outputVisible ? "on" : "off"}" data-visibility-path="${escapeHtml(path)}" data-inherited-hidden="${parentHidden}" title="${escapeHtml(visibilityLabel)}" aria-label="${escapeHtml(`${name}: ${visibilityLabel}`)}" aria-pressed="${outputVisible ? "true" : "false"}" aria-disabled="${locked || parentHidden ? "true" : "false"}" ${locked || parentHidden ? "disabled" : ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z"></path><circle cx="12" cy="12" r="3"></circle></svg></button>
      ${showSmooth ? `<button type="button" class="outliner-smooth" data-smooth-path="${escapeHtml(path)}" aria-pressed="${smoothPressed}" title="${escapeHtml(tr.smoothPreview)}" aria-label="${escapeHtml(`${name}: ${tr.smoothPreview}`)}" ${locked ? "disabled" : ""}>S</button>` : ""}
      <button type="button" class="outliner-color-clear" data-clear-color-path="${escapeHtml(path)}" data-has-assigned-color="${canClearColor}" title="${escapeHtml(tr.clearOutlinerColor)}" aria-label="${escapeHtml(`${name}: ${tr.clearOutlinerColor}`)}" aria-disabled="${locked || !canClearColor ? "true" : "false"}" ${locked || !canClearColor ? "disabled" : ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"></path></svg></button>
    </div>`;
  }).join("")}${spacer("bottom", windowed.bottomSpacer)}</div>`;
}

function cameraControlHtml(state, tr, locked) {
  const stateCameras = Array.isArray(state?.cameras) ? state.cameras : [];
  const cameras = stateCameras.filter((camera) => !camera.default_camera || camera.renderable || camera.registered);
  const usable = cameras.length ? cameras : stateCameras;
  if (!usable.length) return `<div class="camera-fixed disabled">${escapeHtml(tr.noCamera)}</div>`;
  if (usable.length === 1) {
    const camera = usable[0];
    return `<div class="camera-fixed"><b>${escapeHtml(clean(camera.name) || clean(camera.full_path))}</b><em>${escapeHtml(tr.fixed)}</em></div>`;
  }
  const selected = usable.find((camera) => clean(camera.full_path) === state.selected_camera) || usable[0];
  return `<details class="camera-dropdown" ${locked ? "data-locked=\"1\"" : ""}>
    <summary><b>${escapeHtml(clean(selected?.name) || clean(selected?.full_path) || tr.selectCamera)}</b><i>▾</i></summary>
    <div class="camera-menu">${usable.map((camera) => {
      const path = clean(camera.full_path);
      const active = path === clean(selected?.full_path);
      return `<button type="button" data-camera-path="${escapeHtml(path)}" class="${active ? "active" : ""}" ${locked ? "disabled" : ""}>
        <b>${escapeHtml(clean(camera.name) || path)}</b>
        <span>${camera.registered ? escapeHtml(tr.registered) : camera.renderable ? escapeHtml(tr.renderable) : escapeHtml(tr.cameraLabel)}</span>
      </button>`;
    }).join("")}</div>
  </details>`;
}

export function hmbPickerCameraControlSignature(state, tr, locked = false) {
  const stateCameras = Array.isArray(state?.cameras) ? state.cameras : [];
  const cameras = stateCameras.filter((camera) => !camera?.default_camera || camera?.renderable || camera?.registered);
  const usable = cameras.length ? cameras : stateCameras;
  return JSON.stringify([
    usable.map((camera) => [
      clean(camera?.full_path),
      clean(camera?.name),
      !!camera?.default_camera,
      !!camera?.renderable,
      !!camera?.registered,
    ]),
    clean(state?.selected_camera),
    !!locked,
    clean(tr?.noCamera),
    clean(tr?.fixed),
    clean(tr?.selectCamera),
    clean(tr?.registered),
    clean(tr?.renderable),
    clean(tr?.cameraLabel),
  ]);
}

export function hmbPatchPickerCameraControlDom(container, state, tr, locked = false) {
  const wrapper = container?.querySelector?.(".picker-camera-control");
  if (!wrapper) return false;
  const signature = hmbPickerCameraControlSignature(state, tr, locked);
  const changed = clean(wrapper.getAttribute?.("data-camera-signature")) !== signature;
  if (changed) {
    wrapper.innerHTML = cameraControlHtml(state || {}, tr || {}, !!locked);
    wrapper.setAttribute?.("data-camera-signature", signature);
    hmbMarkPickerDynamicControls(wrapper);
  }
  hmbApplyPickerCameraSelectionToDom(wrapper, state || {});
  return changed;
}

function hmbVideoAssetRole(item) {
  const role = clean(item?.generation_role || item?.video_role || item?.media_kind).toLowerCase();
  if (role.includes("motion")) return "Motion Guide";
  if (role.includes("depth")) return "Depth";
  if (role.includes("mask") || role.includes("color_assignment")) return "Mask";
  if (role.includes("original")) return "Original";
  if (role.includes("color")) return "Color";
  return "Video";
}

function hmbVideoAssetTitle(item, catalogIndex) {
  const explicit = clean(item?.display_name || item?.label || item?.name);
  if (explicit) return explicit;
  const path = hmbVideoAssetPath(item).replace(/\\/g, "/");
  return path.split("/").pop() || `${hmbVideoAssetRole(item)} ${catalogIndex + 1}`;
}

function hmbVideoAssetDetails(item) {
  const { seconds } = hmbPickerVideoLength(item);
  const hundredths = Math.round(seconds * 100);
  const duration = seconds === null ? "--:--" :
    `${String(Math.floor(hundredths / 100)).padStart(2, "0")}:${String(hundredths % 100).padStart(2, "0")}`;
  const width = Math.max(0, Number(item?.output_width || item?.frame_metadata?.width || item?.frame_metadata?.resolution?.width || 0));
  const height = Math.max(0, Number(item?.output_height || item?.frame_metadata?.height || item?.frame_metadata?.resolution?.height || 0));
  return `${duration}${width && height ? ` · ${width}×${height}` : ""}`;
}

export function hmbVideoAssetRowFingerprint(item, catalogIndex, language, _locked = false) {
  return JSON.stringify([
    hmbVideoAssetPath(item),
    hmbVideoAssetTitle(item, catalogIndex),
    hmbVideoAssetRole(item),
    hmbVideoAssetDetails(item),
    clean(language),
  ]);
}

function hmbVideoAssetCardHtml(item, catalogIndex, order, selectionFull, tr, locked, reorderEnabled = false) {
  const uid = hmbVideoAssetUid(item, catalogIndex);
  const selectedAsset = Number(order || 0) > 0;
  const role = hmbVideoAssetRole(item);
  const title = hmbVideoAssetTitle(item, catalogIndex);
  const source = videoSourceUrl(hmbVideoAssetPath(item));
  const fingerprint = hmbVideoAssetRowFingerprint(item, catalogIndex, tr === TEXT.ko ? "ko" : "en", locked);
  const blocked = !selectedAsset && selectionFull;
  const selectionLabel = selectedAsset ? tr.deselectVideoAsset : tr.selectVideoAsset;
  const media = source
    ? `<video class="video-asset-thumb-media" src="${escapeHtml(source)}" preload="none" muted playsinline draggable="false" aria-hidden="true"></video>`
    : `<span class="video-asset-thumb-fallback">VIDEO</span>`;
  return `<article class="video-asset-card${selectedAsset ? " selected" : ""}${blocked ? " selection-blocked" : ""}" data-video-asset-uid="${escapeHtml(uid)}" data-video-uid="${escapeHtml(uid)}" data-row-fingerprint="${escapeHtml(fingerprint)}" ${selectedAsset ? `data-selected-video-uid="${escapeHtml(uid)}" draggable="${locked || !reorderEnabled ? "false" : "true"}` : "draggable=\"false\""} data-selected-video-order="${Number(order || 0)}">
    <div class="video-asset-thumb">
      ${media}
      <span class="video-asset-role">${escapeHtml(role)}</span>
      ${selectedAsset ? `<span class="selected-video-order">${String(Number(order || 0)).padStart(2, "0")}</span>` : ""}
      <button type="button" class="video-asset-play" data-play-video-uid="${escapeHtml(uid)}" data-video-title="${escapeHtml(title)}" aria-label="${escapeHtml(`${title}: ${tr.playVideo}`)}" aria-pressed="false">▶</button>
    </div>
    <button type="button" class="video-asset-delete" data-delete-video-uid="${escapeHtml(uid)}" aria-label="${escapeHtml(`${title}: ${tr.deleteVideoAsset}`)}" ${locked ? "disabled" : ""}>×</button>
    <div class="video-asset-copy" data-toggle-video-uid="${escapeHtml(uid)}" role="button" tabindex="${blocked || locked ? "-1" : "0"}" aria-disabled="${blocked || locked ? "true" : "false"}" aria-label="${escapeHtml(`${title}: ${selectionLabel}`)}">
      <b class="video-asset-title" title="${escapeHtml(title)}">${escapeHtml(title)}</b>
      <div class="video-asset-details" title="${tr === TEXT.ko ? "영상 길이 (초:1/100초)" : "Duration (seconds:hundredths)"}">${escapeHtml(hmbVideoAssetDetails(item))}</div>
    </div>
  </article>`;
}

export function hmbPickerPendingImports(state, workspaceUuid, container = null) {
  const cancelled = container?.__hmbCancelledVideoImports;
  // Optimistic Shot/order drafts own navigation, not background progress. Use
  // the latest same-runtime jobs while still filtering by the VISIBLE Shot;
  // otherwise a pre-dialog draft hides cards or puts them into another Shot.
  const authoritative = container?.__hmbAuthoritativePickerState;
  const progress = state?.runtime_instance_id && authoritative?.runtime_instance_id === state.runtime_instance_id
    ? authoritative : state;
  return (Array.isArray(progress?.video_imports) ? progress.video_imports : []).filter((job) => (
    job && clean(job.import_id) && job.picker_shot_uuid === workspaceUuid
    && job.runtime_instance_id === state.runtime_instance_id
    && !cancelled?.has?.(`${state.runtime_instance_id}:${job.import_id}`)
  ));
}

export function hmbPickerImportCardHtml(job, language = "ko", compact = false) {
  const ko = language !== "en", failed = job.status === "failed";
  const status = failed ? "불러오기 실패" : (ko ? "불러오는 중…" : "Loading…");
  return `<article class="picker-import-card" data-picker-import-id="${escapeHtml(job.import_id)}" data-picker-import-fingerprint="${escapeHtml(JSON.stringify([job.label, job.status, job.error, language]))}" draggable="false" style="position:relative;box-sizing:border-box;${compact ? "width:var(--compact-card-width,112px);height:var(--compact-card-height,108px);flex:0 0 auto;" : "min-width:0;"}min-height:108px;padding:12px 8px;border:1px solid var(--local-shot-accent,#ed65b1);border-radius:9px;background:#101623;display:flex;flex-direction:column;justify-content:center;gap:8px;text-align:center;font-size:11px" title="${escapeHtml(job.error || job.label)}"><button type="button" data-picker-import-cancel="${escapeHtml(job.import_id)}" aria-label="${ko ? "불러오기 취소" : "Cancel import"}" style="position:absolute;top:5px;right:5px;width:25px;height:25px;border-radius:6px">×</button>${failed ? "<span aria-hidden=\"true\">!</span>" : `<progress aria-label="${escapeHtml(status)}" style="width:50%;height:5px;align-self:center;margin-top:10px"></progress>`}<span role="status">${escapeHtml(status)}</span><b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(job.label)}</b></article>`;
}

export function hmbPatchPickerImportCards(container, state) {
  const targets = Array.from(container?.querySelectorAll?.("[data-compact-shot-assets]") || []).map((host) => ({
    host, workspace: clean(host.getAttribute?.("data-compact-shot-assets")), compact: true,
  }));
  const grid = container?.querySelector?.(".video-asset-grid");
  if (grid) targets.push({ host: grid, workspace: hmbPickerToolsSourceDisplayState(container, state).active_picker_shot_uuid, compact: false });
  for (const { host, workspace, compact } of targets) {
    const jobs = hmbPickerPendingImports(state, workspace, container);
    const existing = new Map(Array.from(host.querySelectorAll?.("[data-picker-import-id]") || [])
      .map((card) => [card.getAttribute?.("data-picker-import-id"), card]));
    for (const job of jobs) {
      const fingerprint = JSON.stringify([job.label, job.status, job.error, state.language]);
      let card = existing.get(job.import_id);
      existing.delete(job.import_id);
      if (card?.getAttribute?.("data-picker-import-fingerprint") === fingerprint) continue;
      const template = host.ownerDocument?.createElement?.("template");
      if (!template) continue;
      template.innerHTML = hmbPickerImportCardHtml(job, state.language, compact);
      const replacement = template.content?.firstElementChild || template.firstElementChild;
      if (!replacement) continue;
      if (card) card.replaceWith?.(replacement);
      else host.appendChild?.(replacement);
    }
    existing.forEach((card) => card.remove?.());
    if (jobs.length) {
      host.querySelector?.(compact ? ".compact-shot-empty" : ".video-assets-empty")?.remove?.();
      host.classList?.remove?.("empty");
    }
  }
}

function videoAssetCardsHtml(state, tr, locked) {
  const selected = hmbSelectedVideoAssets(state);
  const orderByUid = new Map(selected.map((item, index) => [clean(item.video_uid), index + 1]));
  const assets = hmbVideoPickerWorkspaceVideos(state, hmbActivePickerWorkspace(state))
    .filter(({ item }) => item && typeof item === "object" && hmbVideoAssetHasMedia(item))
    .sort((left, right) => {
      const leftOrder = Number(orderByUid.get(hmbVideoAssetUid(left.item, left.catalogIndex)) || 0);
      const rightOrder = Number(orderByUid.get(hmbVideoAssetUid(right.item, right.catalogIndex)) || 0);
      if (leftOrder && rightOrder) return leftOrder - rightOrder;
      if (leftOrder) return -1;
      if (rightOrder) return 1;
      return left.catalogIndex - right.catalogIndex;
    });
  const loading = hmbPickerPendingImports(state, state.active_picker_shot_uuid)
    .map((job) => hmbPickerImportCardHtml(job, state.language)).join("");
  if (!assets.length && !loading) {
    return `<div class="video-assets-empty">${escapeHtml(tr.emptyVideoHistory)}</div>`;
  }
  const selectionFull = selected.length >= HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS;
  return assets.map(({ item, catalogIndex }) => hmbVideoAssetCardHtml(
    item,
    catalogIndex,
    Number(orderByUid.get(hmbVideoAssetUid(item, catalogIndex)) || 0),
    selectionFull,
    tr,
    locked,
    selected.length > 1,
  )).join("") + loading;
}

export function hmbVideoPickerCompactStructureKey(value) {
  const state = normalize(value);
  const videos = (Array.isArray(state.videos) ? state.videos : []).map((item, index) => ({
    uid: hmbVideoAssetUid(item, index),
    path: hmbVideoAssetPath(item),
    title: hmbVideoAssetTitle(item, index),
    role: hmbVideoAssetRole(item),
    owner: clean(item?.picker_shot_uuid),
  }));
  const shots = (Array.isArray(state.shot_selections) ? state.shot_selections : []).map((shot) => ({
    uuid: clean(shot?.shot_uuid), number: Number(shot?.number || 0), name: clean(shot?.name),
  }));
  const pickerShots = (Array.isArray(state.picker_shots) ? state.picker_shots : []).map((shot) => ({
    uuid: clean(shot?.workspace_uuid), number: Number(shot?.number || 0), name: clean(shot?.name),
    custom: !!shot?.custom_name, bound: clean(shot?.bound_shot_uuid),
    assets: hmbPickerWorkspaceAssetUids(shot),
    selected: Array.isArray(shot?.selected_video_uids) ? shot.selected_video_uids.map(clean).filter(Boolean) : [],
  }));
  return JSON.stringify({
    runtime: clean(state.runtime_instance_id),
    language: clean(state.language),
    status: clean(state.status),
    operation: clean(state.operation_kind),
    pid: Number(state.active_process_pid || 0),
    preview: clean(state.preview_video_uid || state.selected_video_uid),
    originalPreview: !!state.original_preview_enabled,
    viewportMode: clean(state.viewport_mode),
    snapshot: clean(state.active_snapshot_uid),
    publisher: clean(state.shot_publisher_instance_uuid),
    channel: clean(state.channel_uuid),
    videos,
    shots,
    pickerShots,
    activePickerShot: clean(state.active_picker_shot_uuid),
  });
}

export function hmbReconcileVideoPickerCards(container, stateValue, tr = TEXT.ko, locked = false, normalized = null) {
  const grid = container?.querySelector?.(".video-asset-grid");
  const ownerDocument = grid?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!grid || !ownerDocument?.createElement) return false;
  const authoredState = normalized === HMB_PICKER_NORMALIZED_PREVIEW ? stateValue : normalize(stateValue);
  const state = hmbPickerToolsSourceDisplayState(container, authoredState);
  const selected = hmbSelectedVideoAssets(state);
  const orderByUid = new Map(selected.map((item, index) => [clean(item.video_uid), index + 1]));
  const assets = hmbVideoPickerWorkspaceVideos(state, hmbActivePickerWorkspace(state))
    .filter(({ item }) => item && typeof item === "object" && hmbVideoAssetHasMedia(item))
    .sort((left, right) => {
      const leftOrder = Number(orderByUid.get(hmbVideoAssetUid(left.item, left.catalogIndex)) || 0);
      const rightOrder = Number(orderByUid.get(hmbVideoAssetUid(right.item, right.catalogIndex)) || 0);
      if (leftOrder && rightOrder) return leftOrder - rightOrder;
      if (leftOrder) return -1;
      if (rightOrder) return 1;
      return left.catalogIndex - right.catalogIndex;
    });
  const existingCards = new Map(Array.from(grid.querySelectorAll?.("[data-video-uid]") || []).map(
    (card) => [clean(card.getAttribute?.("data-video-uid")), card],
  ));
  if (!assets.length) {
    existingCards.forEach((card) => card.remove?.());
    let empty = grid.querySelector?.(".video-assets-empty");
    if (!empty) {
      empty = ownerDocument.createElement("div");
      empty.className = "video-assets-empty";
      grid.appendChild?.(empty);
    }
    empty.textContent = tr.emptyVideoHistory;
    const count = container.querySelector?.(".video-selected-count");
    if (count) count.textContent = `0/${HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS}`;
    hmbPatchPickerImportCards(container, authoredState);
    return true;
  }
  grid.querySelector?.(".video-assets-empty")?.remove?.();
  const retained = new Set();
  const orderedCards = [];
  const selectionFull = selected.length >= HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS;
  assets.forEach(({ item, catalogIndex }) => {
    const uid = hmbVideoAssetUid(item, catalogIndex);
    const fingerprint = hmbVideoAssetRowFingerprint(item, catalogIndex, state.language, locked);
    let card = existingCards.get(uid) || null;
    if (!card || clean(card.getAttribute?.("data-row-fingerprint")) !== fingerprint) {
      const template = ownerDocument.createElement("template");
      template.innerHTML = hmbVideoAssetCardHtml(
        item,
        catalogIndex,
        Number(orderByUid.get(uid) || 0),
        selectionFull,
        tr,
        locked,
        selected.length > 1,
      );
      const replacement = template.content?.firstElementChild || template.firstElementChild || null;
      if (!replacement) return;
      replacement.setAttribute?.("data-row-fingerprint", fingerprint);
      hmbMarkPickerDynamicControls(replacement);
      if (card?.parentElement === grid) grid.replaceChild?.(replacement, card);
      else grid.appendChild?.(replacement);
      card = replacement;
      container.__hmbPickerRegionalParseCount = Number(container.__hmbPickerRegionalParseCount || 0) + 1;
    }
    retained.add(uid);
    if (card.getAttribute?.("data-picker-shot-video-owner") !== state.active_picker_shot_uuid) {
      card.setAttribute?.("data-picker-shot-video-owner", state.active_picker_shot_uuid);
    }
    orderedCards.push(card);
  });
  existingCards.forEach((card, uid) => { if (!retained.has(uid)) card.remove?.(); });
  hmbApplySelectedVideoAssetOrderToDomNormalized(container, authoredState, tr, locked, container, orderedCards);
  hmbPatchPickerImportCards(container, authoredState);
  return true;
}

export function hmbPatchVideoPickerShotSelector(container, stateValue, locked = false) {
  const state = normalize(stateValue);
  const activeWorkspace = hmbActivePickerWorkspace(state);
  const shots = state.shot_publisher_instance_uuid && state.channel_uuid ? state.shot_selections : [];
  const selectors = Array.from(container?.querySelectorAll?.("[data-picker-shot-bind]") || []);
  const fallback = container?.querySelector?.("#shot-selector");
  if (!selectors.length && fallback) selectors.push(fallback);
  let patched = false;
  for (const selector of selectors) {
    const ownerDocument = selector?.ownerDocument || (typeof document !== "undefined" ? document : null);
    if (!ownerDocument?.createElement) continue;
    const requestedWorkspaceUuid = hmbUuid(selector.getAttribute?.("data-picker-shot-bind"));
    const workspace = state.picker_shots.find((row) => row.workspace_uuid === requestedWorkspaceUuid)
      || activeWorkspace;
    if (!workspace) continue;
    const usedByOtherWorkspace = new Set((state.picker_shots || [])
      .filter((row) => row.workspace_uuid !== workspace.workspace_uuid)
      .map((row) => clean(row.bound_shot_uuid)).filter(Boolean));
    const desired = [{ value: "", text: "Only", disabled: false }, ...shots.map((shot) => ({
      value: clean(shot.shot_uuid),
      text: `${String(shot.number).padStart(2, "0")} · ${shot.name}`,
      disabled: usedByOtherWorkspace.has(clean(shot.shot_uuid)),
    }))];
    const existing = new Map(Array.from(selector.options || []).map((option) => [clean(option.value), option]));
    desired.forEach((row, index) => {
      let option = existing.get(row.value) || null;
      if (!option) {
        option = ownerDocument.createElement("option");
        option.value = row.value;
      }
      if (option.textContent !== row.text) option.textContent = row.text;
      option.disabled = !!row.disabled;
      const atIndex = selector.children?.[index] || null;
      if (atIndex !== option) selector.insertBefore?.(option, atIndex);
      existing.delete(row.value);
    });
    existing.forEach((option) => option.remove?.());
    selector.value = clean(workspace.bound_shot_uuid);
    selector.disabled = !!locked || hmbPickerShotReadBusy(state, container) || workspace.workspace_uuid !== activeWorkspace?.workspace_uuid;
    selector.setAttribute?.("data-picker-shot-bind", workspace.workspace_uuid);
    selector.setAttribute?.(
      "data-picker-shot-active-bind",
      workspace.workspace_uuid === activeWorkspace?.workspace_uuid ? "true" : "false",
    );
    patched = true;
  }
  const conflict = container?.querySelector?.("#shot-selector-conflict");
  if (conflict) conflict.hidden = true;
  return patched;
}

function hmbVideoPickerRemoteOptionsHtml(state, workspace) {
  const usedByOther = new Set(state.picker_shots
    .filter((row) => row.workspace_uuid !== workspace?.workspace_uuid)
    .map((row) => row.bound_shot_uuid).filter(Boolean));
  return state.shot_publisher_instance_uuid && state.channel_uuid
    ? state.shot_selections.map((shot) => `<option value="${escapeHtml(shot.shot_uuid)}" ${shot.shot_uuid === workspace?.bound_shot_uuid ? "selected" : ""} ${usedByOther.has(shot.shot_uuid) ? "disabled" : ""}>${String(shot.number).padStart(2, "0")} · ${escapeHtml(shot.name)}</option>`).join("")
    : "";
}

function hmbVideoPickerCatalogByUid(state) {
  const catalog = Array.isArray(state?.videos) ? state.videos : [];
  return new Map(catalog.map((item, catalogIndex) => [
    hmbVideoAssetUid(item, catalogIndex),
    { item, catalogIndex },
  ]));
}

function hmbVideoPickerWorkspaceVideos(state, row, byUid = hmbVideoPickerCatalogByUid(state)) {
  const selected = Array.from(new Set(
    (Array.isArray(row?.selected_video_uids) ? row.selected_video_uids : []).map(clean).filter(Boolean),
  )).slice(0, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
  const selectedOrder = new Map(selected.map((uid, index) => [uid, index + 1]));
  return hmbPickerWorkspaceAssetUids(row).map((uid, assetIndex) => {
    const record = byUid.get(uid);
    return record ? {
      uid,
      order: Number(selectedOrder.get(uid) || 0),
      assetSlot: assetIndex + 1,
      ...record,
    } : null;
  }).filter(Boolean).sort((left, right) => {
    // Compact and expanded views read the same generator order. Selected
    // videos lead in selected_video_uids order; unselected history retains its
    // stable Shot-local ownership order behind them.
    if (left.order && right.order) return left.order - right.order;
    if (left.order) return -1;
    if (right.order) return 1;
    return left.assetSlot - right.assetSlot;
  });
}

function hmbVideoPickerCompactSlotFingerprint(state, video, locked = false, slotIndex = 1) {
  if (!video) return "";
  void locked;
  void slotIndex;
  return JSON.stringify([
    video.uid,
    hmbVideoAssetPath(video.item),
    hmbVideoAssetTitle(video.item, video.catalogIndex),
    clean(state?.language),
  ]);
}

function hmbVideoPickerCompactVideoHtml(state, row, video, tr, locked = false, slotIndex = 1) {
  if (!video) return "";
  const slot = Math.max(1, Math.min(HMB_PICKER_MAX_ASSETS_PER_SHOT, Math.floor(Number(slotIndex || 1))));
  const fingerprint = hmbVideoPickerCompactSlotFingerprint(state, video, locked, slot);
  const title = hmbVideoAssetTitle(video.item, video.catalogIndex);
  const thumbnailSource = videoSourceUrl(hmbVideoAssetPath(video.item));
  const serverPoster = videoSourceUrl(hmbVideoAssetThumbnailUrl(video.item));
  const selectedAsset = Number(video.order || 0) > 0;
  const reorderEnabled = selectedAsset
    && !locked
    && (Array.isArray(row?.selected_video_uids) ? row.selected_video_uids.length : 0) > 1;
  const selectionLabel = selectedAsset ? tr.deselectVideoAsset : tr.selectVideoAsset;
  return `<article class="compact-shot-slot compact-shot-asset${selectedAsset ? " selected" : ""}" data-compact-asset-key="${escapeHtml(`${row.workspace_uuid}:video:${video.uid}`)}" data-compact-video-fingerprint="${escapeHtml(fingerprint)}" data-picker-shot-slot="${slot}" data-video-uid="${escapeHtml(video.uid)}" data-picker-shot-video-owner="${escapeHtml(row.workspace_uuid)}" data-selected-video-order="${Number(video.order || 0)}" ${selectedAsset ? `data-selected-video-uid="${escapeHtml(video.uid)}"` : ""} draggable="${reorderEnabled ? "true" : "false"}" title="${escapeHtml(title)}" aria-label="${escapeHtml(`${row.name} video ${slot}: ${title}`)}">
      <div class="compact-shot-thumb" data-compact-thumbnail-source="${escapeHtml(thumbnailSource)}" data-compact-thumbnail-poster="${escapeHtml(serverPoster)}"><span class="compact-shot-placeholder" aria-hidden="true"><i>VIDEO</i></span><img class="compact-video-poster" alt="" loading="eager" decoding="async" draggable="false" hidden${serverPoster ? ` src="${escapeHtml(serverPoster)}"` : ""}><button type="button" class="compact-video-play" data-play-video-uid="${escapeHtml(video.uid)}" data-video-title="${escapeHtml(title)}" aria-label="${escapeHtml(`${title}: ${tr.playVideo || "Play"}`)}" aria-pressed="false">▶</button><small class="compact-slot-number">${String(slot).padStart(2, "0")}</small><button type="button" class="compact-video-delete" data-delete-video-uid="${escapeHtml(video.uid)}" aria-label="${escapeHtml(`${title}: ${tr.deleteVideoAsset}`)}" ${locked ? "disabled" : ""}>×</button></div>
      <div class="compact-video-select-label" data-toggle-video-uid="${escapeHtml(video.uid)}" role="button" tabindex="${locked ? "-1" : "0"}" aria-disabled="${locked ? "true" : "false"}" aria-pressed="${selectedAsset ? "true" : "false"}" aria-label="${escapeHtml(`${title}: ${selectionLabel}`)}">${escapeHtml(title)}</div>
    </article>`;
}

function hmbVideoPickerCompactVideosHtml(state, row, tr, locked = false) {
  const videos = hmbVideoPickerWorkspaceVideos(state, row);
  const loading = hmbPickerPendingImports(state, row.workspace_uuid)
    .map((job) => hmbPickerImportCardHtml(job, state.language, true)).join("");
  if (!videos.length && !loading) return `<span class="compact-shot-empty">${escapeHtml(tr.emptyVideoHistory || "No videos")}</span>`;
  return videos.map((video, index) => (
    hmbVideoPickerCompactVideoHtml(state, row, video, tr, locked, index + 1)
  )).join("") + loading;
}

// The two surfaces share a bounded, local cursor per Shot and card. Keep the
// complete source URL (including the file revision) separate from the key so
// replacing a file invalidates its time and never retains a history of URLs.
function hmbRememberPickerPlaybackPosition(media) {
  const cursor = media?.__hmbPickerPlaybackCursor;
  if (!cursor) return;
  delete media.__hmbPickerPlaybackCursor;
  if (media.error || media.readyState < 1 || cursor.pending != null
      || cursor.source !== clean(media.getAttribute?.("src") || media.src)
      || cursor.source.length > 32768) return;
  const time = media.ended ? 0 : Number(media.currentTime);
  if (!Number.isFinite(time) || time < 0) return;
  const { positions, key, source } = cursor;
  positions.delete(key);
  positions.set(key, { source, time });
  if (positions.size > HMB_PICKER_MAX_TOTAL_ASSETS) positions.delete(positions.keys().next().value);
}

function hmbRestorePickerPlaybackPosition(media) {
  const cursor = media?.__hmbPickerPlaybackCursor;
  if (cursor?.pending == null || media.readyState < 1 || media.error
      || cursor.source !== clean(media.getAttribute?.("src") || media.src)) return;
  const duration = Number(media.duration);
  const time = Number.isFinite(duration) && cursor.pending >= duration ? 0 : cursor.pending;
  cursor.pending = null;
  if (Math.abs(Number(media.currentTime || 0) - time) < 0.0001) return;
  try { media.currentTime = time; } catch (_error) {}
}

function hmbBindPickerPlaybackPosition(container, media, state, uid, source, fallbackTime = 0) {
  if (!media || !source || source !== clean(media.getAttribute?.("src") || media.src)) return;
  const key = JSON.stringify([clean(state.runtime_instance_id || container.__hmbVideoPickerRuntimeInstanceId),
    state.active_picker_shot_uuid, uid]);
  const old = media.__hmbPickerPlaybackCursor;
  if (old?.key === key && old.source === source) {
    hmbRestorePickerPlaybackPosition(media);
    return;
  }
  hmbRememberPickerPlaybackPosition(media);
  const positions = container.__hmbPickerPlaybackPositions ||= new Map();
  const saved = positions.get(key);
  const pending = saved?.source === source ? saved.time : Math.max(0, Number(fallbackTime) || 0);
  media.__hmbPickerPlaybackCursor = { positions, key, source, pending };
  hmbRestorePickerPlaybackPosition(media);
}

function hmbRestoreCompactPickerPosition(event) {
  hmbRestorePickerPlaybackPosition(event.currentTarget);
}

export function hmbVideoPickerCompactSharedPlayer(container, state, uidValue, card) {
  const uid = clean(uidValue);
  const targetCard = card || Array.from(container?.querySelectorAll?.("[data-video-uid]") || [])
    .find((candidate) => clean(candidate.getAttribute?.("data-video-uid")) === uid) || null;
  const thumb = targetCard?.querySelector?.(".compact-shot-thumb") || null;
  const item = (Array.isArray(state?.videos) ? state.videos : [])
    .find((candidate, index) => hmbVideoAssetUid(candidate, index) === uid);
  const source = videoSourceUrl(hmbVideoAssetPath(item));
  const ownerDocument = thumb?.ownerDocument || container?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (!uid || !thumb || !source || !ownerDocument?.createElement) return null;
  hmbClearVideoPickerCompactPlaybackFailure(container);
  let player = container.__hmbCompactSharedVideoPlayer || null;
  if (!player) {
    player = ownerDocument.createElement("video");
    player.className = "video-asset-thumb-media compact-shared-video-player";
    player.setAttribute?.("preload", "metadata");
    player.setAttribute?.("playsinline", "");
    player.playsInline = true;
    player.addEventListener?.("loadedmetadata", hmbRestoreCompactPickerPosition);
    container.__hmbCompactSharedVideoPlayer = player;
  }
  const previousCard = player.closest?.("[data-video-uid]") || null;
  if (previousCard && previousCard !== targetCard) {
    player.pause?.();
  }
  if (player.parentElement !== thumb) thumb.appendChild?.(player);
  if (clean(player.getAttribute?.("src")) !== source) {
    hmbRememberPickerPlaybackPosition(player);
    player.pause?.();
    player.setAttribute?.("src", source);
    player.load?.();
  }
  hmbBindPickerPlaybackPosition(container, player, state, uid, source);
  hmbPatchPickerAttribute(player, "data-video-uid", uid);
  return player;
}

export function hmbReleaseVideoPickerCompactSharedPlayer(container) {
  hmbClearVideoPickerCompactPlaybackFailure(container);
  const player = container?.__hmbCompactSharedVideoPlayer || null;
  if (!player) return false;
  hmbRememberPickerPlaybackPosition(player);
  player.removeEventListener?.("loadedmetadata", hmbRestoreCompactPickerPosition);
  hmbCancelVideoPickerPlaybackIntent(container, player);
  hmbClearVideoPickerSourceSwapPauseMarker(player);
  try { player.pause?.(); } catch (_error) {}
  try {
    player.removeAttribute?.("src");
    player.load?.();
    player.remove?.();
  } catch (_error) {}
  hmbSyncVideoPickerPlayButtonState(container);
  delete container.__hmbCompactSharedVideoPlayer;
  return true;
}

export function hmbPauseVideoPickerCompactPlayerNow(container, uidValue, tr = TEXT.ko) {
  if (!container || container.__hmbVideoPickerExpanded === true) return false;
  const uid = clean(uidValue);
  const player = container.__hmbCompactSharedVideoPlayer || null;
  if (
    !uid
    || !player
    || clean(player.getAttribute?.("data-video-uid")) !== uid
  ) return false;
  const requested = hmbVideoPickerRequestedPlaybackUid(container) === uid;
  const playing = !player.paused && !player.ended;
  if (!requested && !playing) return false;
  // Transport Pause is intentionally O(1): cancel the intent, paint the Play
  // glyph, and pause before touching the large Picker state or the host.
  hmbCancelVideoPickerPlaybackIntent(container, player);
  if (playing) hmbRecordVideoPickerPauseDebt(player);
  hmbSyncVideoPickerPlayButtonState(container, "", false, tr || TEXT.ko);
  player.pause?.();
  hmbCancelVideoPickerPendingPreviewStart(container, { preserveSourceProbe: true });
  return true;
}

function hmbApplyVideoPickerCompactPoster(thumb, dataUrl) {
  if (!thumb || !clean(dataUrl)) return false;
  let pending = thumb.querySelector?.("[data-pending-compact-poster]") || null;
  let poster = pending || thumb.querySelector?.(".compact-video-poster") || null;
  const placeholder = thumb.querySelector?.(".compact-shot-placeholder") || null;
  if (!poster) return false;
  if (!pending && !poster.hidden && poster.complete && Number(poster.naturalWidth || 0) > 0
    && clean(poster.getAttribute?.("src")) !== dataUrl
    && typeof poster.cloneNode === "function" && typeof thumb.appendChild === "function") {
    pending = poster.cloneNode(false);
    pending.removeAttribute?.("src");
    pending.hidden = true;
    pending.setAttribute?.("data-pending-compact-poster", "true");
    thumb.appendChild(pending);
    poster = pending;
  }
  if (clean(poster.getAttribute?.("src")) !== dataUrl) poster.setAttribute?.("src", dataUrl);
  const ready = !!poster.complete && Number(poster.naturalWidth || 0) > 0;
  if (pending && ready) {
    const previous = thumb.querySelector?.(".compact-video-poster") || null;
    if (previous && previous !== pending) previous.remove?.();
    pending.removeAttribute?.("data-pending-compact-poster");
  }
  if (pending && !ready) return true;
  if (poster.hidden !== !ready) poster.hidden = !ready;
  if (placeholder && placeholder.hidden !== ready) placeholder.hidden = ready;
  thumb.classList?.toggle?.("thumbnail-ready", ready);
  if (ready) thumb.removeAttribute?.("data-compact-thumbnail-failure");
  return true;
}

function hmbVideoPickerCompactThumbnailTargets(container, sourceValue) {
  const source = clean(sourceValue);
  if (!source) return [];
  return Array.from(container?.querySelectorAll?.("[data-compact-thumbnail-source]") || [])
    .filter((thumb) => clean(thumb.getAttribute?.("data-compact-thumbnail-source")) === source);
}

export function hmbEnsureVideoPickerCompactThumbnailController(container) {
  const retained = container?.__hmbVideoPickerCompactThumbnailController;
  if (retained && !retained.disposed) return retained;
  const ownerDocument = container?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!container || !ownerDocument?.createElement) return null;
  const cache = new Map();
  const retryAfter = new Map();
  const failedServerPosters = new Map();
  const queuedSources = new Set();
  const prioritySources = new Set();
  const shotSources = new Set();
  const observed = new WeakSet();
  const queue = [];
  let busy = false;
  let disposed = false;
  let timeoutHandle = null;
  let retryWakeHandle = null;
  let nextHandle = null;
  let observer = null;
  let viewportWake = null;
  let probe = null;
  let activeSource = "";
  let jobGeneration = 0;

  const paintSource = (source, dataUrl) => {
    if (!dataUrl) return false;
    let painted = false;
    for (const thumb of hmbVideoPickerCompactThumbnailTargets(container, source)) {
      painted = hmbApplyVideoPickerCompactPoster(thumb, dataUrl) || painted;
    }
    return painted;
  };
  const resetProbe = (target = probe) => {
    if (timeoutHandle != null && typeof clearTimeout === "function") clearTimeout(timeoutHandle);
    timeoutHandle = null;
    if (!target) return;
    target.onloadedmetadata = null;
    target.onloadeddata = null;
    target.oncanplay = null;
    target.onseeked = null;
    target.onerror = null;
    try { target.pause?.(); } catch (_error) {}
    try { target.removeAttribute?.("src"); target.load?.(); } catch (_error) {}
    if (probe === target) probe = null;
  };
  const cancelSourceProbe = (sourceValue) => {
    const source = clean(sourceValue);
    if (!source) return false;
    let cancelled = false;
    for (let index = queue.length - 1; index >= 0; index -= 1) {
      if (clean(queue[index]) !== source) continue;
      queue.splice(index, 1);
      cancelled = true;
    }
    queuedSources.delete(source);
    prioritySources.delete(source);
    if (activeSource === source) {
      jobGeneration += 1;
      activeSource = "";
      busy = false;
      resetProbe();
      cancelled = true;
    }
    return cancelled;
  };
  const clearServerPoster = (thumb) => {
    if (!thumb) return false;
    const previousPoster = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
    thumb.removeAttribute?.("data-compact-thumbnail-poster");
    if (!previousPoster) return false;
    const pending = thumb.querySelector?.("[data-pending-compact-poster]") || null;
    if (pending && clean(pending.getAttribute?.("src")) === previousPoster) {
      pending.remove?.();
      return true;
    }
    const poster = thumb.querySelector?.(".compact-video-poster") || null;
    if (poster && clean(poster.getAttribute?.("src")) === previousPoster) {
      poster.removeAttribute?.("src");
      poster.hidden = true;
      thumb.classList?.remove?.("thumbnail-ready");
      const placeholder = thumb.querySelector?.(".compact-shot-placeholder") || null;
      if (placeholder) placeholder.hidden = false;
    }
    return true;
  };
  const replaceServerPosterElement = (thumb, previousPoster, nextPoster) => {
    if (!thumb || !previousPoster || previousPoster === nextPoster) return false;
    const poster = thumb.querySelector?.(".compact-video-poster") || null;
    if (!poster || poster.parentElement !== thumb || typeof poster.cloneNode !== "function") {
      return false;
    }
    const pending = thumb.querySelector?.("[data-pending-compact-poster]") || null;
    pending?.remove?.();
    const replacement = poster.cloneNode(false);
    replacement.removeAttribute?.("src");
    replacement.hidden = true;
    if (!poster.hidden && poster.complete && Number(poster.naturalWidth || 0) > 0
      && typeof thumb.appendChild === "function") {
      replacement.setAttribute?.("data-pending-compact-poster", "true");
      thumb.appendChild(replacement);
      return true;
    }
    poster.replaceWith?.(replacement);
    thumb.classList?.remove?.("thumbnail-ready");
    const placeholder = thumb.querySelector?.(".compact-shot-placeholder") || null;
    if (placeholder) placeholder.hidden = false;
    return replacement.parentElement === thumb;
  };
  const applyServerPoster = (thumb, posterValue) => {
    const posterUrl = clean(posterValue);
    if (!thumb || !posterUrl) return false;
    const failedUntil = Number(failedServerPosters.get(posterUrl) || 0);
    if (failedUntil > Date.now()) {
      if (clean(thumb.getAttribute?.("data-compact-thumbnail-poster")) === posterUrl) {
        clearServerPoster(thumb);
      }
      return false;
    }
    if (failedUntil) failedServerPosters.delete(posterUrl);
    const source = clean(thumb.getAttribute?.("data-compact-thumbnail-source"));
    const previousPoster = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
    replaceServerPosterElement(thumb, previousPoster, posterUrl);
    const cancelled = cancelSourceProbe(source);
    thumb.setAttribute?.("data-compact-thumbnail-poster", posterUrl);
    hmbApplyVideoPickerCompactPoster(thumb, posterUrl);
    if (cancelled) scheduleNext();
    return true;
  };
  const markServerPosterFailed = (thumb, posterValue) => {
    if (!thumb) return false;
    const posterUrl = clean(
      posterValue || thumb.getAttribute?.("data-compact-thumbnail-poster"),
    );
    if (posterUrl) failedServerPosters.set(posterUrl, Date.now() + 30000);
    clearServerPoster(thumb);
    thumb.setAttribute?.("data-compact-thumbnail-failure", "poster_error");
    enqueue(thumb);
    return true;
  };
  const scheduleNext = () => {
    if (disposed) return;
    if (typeof setTimeout === "function") {
      if (nextHandle != null) return;
      nextHandle = setTimeout(() => {
        nextHandle = null;
        processNext();
      }, 0);
    }
    else processNext();
  };
  const scheduleRetryWake = () => {
    if (disposed || typeof setTimeout !== "function") return;
    if (retryWakeHandle != null) clearTimeout(retryWakeHandle);
    const now = Date.now();
    const nextRetryAt = Math.min(
      ...Array.from(retryAfter.values()).map((value) => Number(value || 0)).filter((value) => value > now),
    );
    if (!Number.isFinite(nextRetryAt)) {
      retryWakeHandle = null;
      return;
    }
    retryWakeHandle = setTimeout(() => {
      retryWakeHandle = null;
      if (disposed) return;
      const wakeNow = Date.now();
      const dueSources = [];
      for (const [source, retryAt] of retryAfter.entries()) {
        if (Number(retryAt || 0) > wakeNow) continue;
        const targets = hmbVideoPickerCompactThumbnailTargets(container, source);
        if (container.__hmbVideoPickerExpanded === true || !targets.length) {
          retryAfter.set(source, wakeNow + 1000);
          continue;
        }
        retryAfter.delete(source);
        dueSources.push([source, targets]);
      }
      for (const [_source, targets] of dueSources) {
        for (const thumb of targets) enqueue(thumb);
      }
      scheduleRetryWake();
    }, Math.max(25, nextRetryAt - now + 25));
  };
  const settle = (source, generation, jobProbe, dataUrl = "", failureStage = "") => {
    if (
      disposed
      || generation !== jobGeneration
      || probe !== jobProbe
      || activeSource !== source
    ) return;
    resetProbe(jobProbe);
    const resolvedDataUrl = clean(dataUrl);
    if (resolvedDataUrl) {
      cache.set(source, resolvedDataUrl);
      retryAfter.delete(source);
    } else {
      cache.delete(source);
      retryAfter.set(source, Date.now() + 30000);
      for (const thumb of hmbVideoPickerCompactThumbnailTargets(container, source)) {
        thumb.setAttribute?.(
          "data-compact-thumbnail-failure",
          clean(failureStage) || "capture_error",
        );
      }
      scheduleRetryWake();
    }
    queuedSources.delete(source);
    prioritySources.delete(source);
    activeSource = "";
    busy = false;
    if (resolvedDataUrl) paintSource(source, resolvedDataUrl);
    scheduleNext();
  };
  const capture = (source, generation, jobProbe) => {
    if (
      disposed
      || generation !== jobGeneration
      || probe !== jobProbe
      || activeSource !== source
    ) return;
    try {
      // Match the 16:9 preview without cropping a portrait or a wide source.
      const width = 256;
      const height = 144;
      const videoWidth = Math.max(1, Number(jobProbe.videoWidth || width));
      const videoHeight = Math.max(1, Number(jobProbe.videoHeight || height));
      const canvas = ownerDocument.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext?.("2d", { alpha: false });
      if (!context) throw new Error("Canvas 2D context is unavailable.");
      context.fillStyle = "#050910";
      context.fillRect?.(0, 0, width, height);
      const fit = Math.min(width / videoWidth, height / videoHeight);
      const drawWidth = videoWidth * fit, drawHeight = videoHeight * fit;
      context.drawImage?.(jobProbe, (width - drawWidth) / 2, (height - drawHeight) / 2, drawWidth, drawHeight);
      const dataUrl = canvas.toDataURL?.("image/webp", 0.72)
        || canvas.toDataURL?.("image/jpeg", 0.72)
        || "";
      settle(source, generation, jobProbe, dataUrl);
    } catch (_error) {
      // Cross-origin media may be playable but not canvas-readable. Keep the
      // lightweight placeholder rather than opening one decoder per card.
      settle(source, generation, jobProbe, "", "canvas_error");
    }
  };
  const clearViewportWake = () => {
    viewportWake?.observer.disconnect();
    viewportWake = null;
  };
  const waitForViewportIdle = () => {
    const canvas = container.closest?.(".react-flow[data-viewport-moving]");
    const Observer = ownerDocument.defaultView?.MutationObserver;
    if (!canvas || !Observer) return false;
    if (viewportWake?.canvas === canvas) return true;
    clearViewportWake();
    const observer = new Observer(() => {
      if (canvas.hasAttribute("data-viewport-moving")) return;
      clearViewportWake();
      if (canvas.contains(container)) scheduleNext();
    });
    viewportWake = { canvas, observer };
    observer.observe(canvas, { attributes: true, attributeFilter: ["data-viewport-moving"] });
    return true;
  };
  function processNext() {
    if (disposed || busy || container.__hmbVideoPickerExpanded === true || !queue.length) return;
    // These detached probes only generate card posters. Leave the real
    // preview player and its source, playback clock and events alone.
    if (waitForViewportIdle()) return;
    let source = "";
    while (queue.length && !source) {
      // A visible card in the current Shot gets the next free decoder.
      // Never interrupt an in-flight capture or a user's playback.
      let priorityIndex = queue.findIndex(candidate => shotSources.has(candidate) && prioritySources.has(candidate));
      if (priorityIndex < 0) priorityIndex = queue.findIndex(candidate => prioritySources.has(candidate));
      const candidate = clean(queue.splice(priorityIndex >= 0 ? priorityIndex : 0, 1)[0]);
      prioritySources.delete(candidate);
      if (!candidate || cache.has(candidate)) queuedSources.delete(candidate);
      else source = candidate;
    }
    if (!source) return;
    busy = true;
    activeSource = source;
    const generation = ++jobGeneration;
    // A fresh element per serial job prevents an old source's queued media
    // event from invoking handlers installed for the next source. There is
    // still only one decoder at a time, and settle() releases it immediately.
    const jobProbe = ownerDocument.createElement("video");
    probe = jobProbe;
    jobProbe.muted = true;
    jobProbe.playsInline = true;
    jobProbe.preload = "auto";
    try {
      const baseHref = clean(ownerDocument.defaultView?.location?.href);
      const parsed = typeof URL === "function" ? new URL(source, baseHref || undefined) : null;
      const base = baseHref && typeof URL === "function" ? new URL(baseHref) : null;
      if (parsed && base && parsed.origin !== base.origin) jobProbe.crossOrigin = "anonymous";
    } catch (_error) {}
    let seekRequested = false;
    const tryCapture = () => {
      if (
        generation !== jobGeneration
        || probe !== jobProbe
        || Number(jobProbe.readyState || 0) < 2
      ) return;
      capture(source, generation, jobProbe);
    };
    jobProbe.onloadedmetadata = () => {
      if (generation !== jobGeneration || probe !== jobProbe) return;
      const duration = Number(jobProbe.duration || 0);
      const target = Number.isFinite(duration) && duration > 0
        ? Math.min(0.12, Math.max(0.01, duration * 0.02))
        : 0;
      if (target > 0) {
        try {
          seekRequested = true;
          jobProbe.currentTime = target;
        } catch (_error) {
          seekRequested = false;
        }
      }
      if (!seekRequested) tryCapture();
    };
    // loadedmetadata commonly reports readyState=1. Even after an early seeked
    // event, loadeddata/canplay must retry capture as soon as a frame exists.
    jobProbe.onloadeddata = tryCapture;
    jobProbe.oncanplay = tryCapture;
    jobProbe.onseeked = tryCapture;
    jobProbe.onerror = () => settle(source, generation, jobProbe, "", "load_error");
    if (typeof setTimeout === "function") {
      timeoutHandle = setTimeout(() => {
        if (generation !== jobGeneration || probe !== jobProbe) return;
        if (Number(jobProbe.readyState || 0) >= 2) capture(source, generation, jobProbe);
        else settle(source, generation, jobProbe, "", "timeout");
      }, 7000);
    }
    try {
      jobProbe.setAttribute?.("src", source);
      try { jobProbe.src = source; } catch (_error) {}
      jobProbe.load?.();
    } catch (_error) {
      settle(source, generation, jobProbe, "", "load_error");
    }
  }
  const enqueue = (thumb, priority = false) => {
    if (disposed || !thumb) return false;
    const suppliedPoster = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
    if (suppliedPoster) {
      if (applyServerPoster(thumb, suppliedPoster)) return true;
    }
    const source = clean(thumb.getAttribute?.("data-compact-thumbnail-source"));
    if (!source) return false;
    const retryAt = Number(retryAfter.get(source) || 0);
    if (retryAt > Date.now()) return true;
    if (retryAt) retryAfter.delete(source);
    if (cache.has(source)) {
      const cached = cache.get(source);
      if (cached) hmbApplyVideoPickerCompactPoster(thumb, cached);
      return true;
    }
    if (!queuedSources.has(source)) {
      queuedSources.add(source);
      queue.push(source);
    }
    if (priority) prioritySources.add(source);
    processNext();
    return true;
  };
  const Observer = ownerDocument.defaultView?.IntersectionObserver
    || (typeof IntersectionObserver === "function" ? IntersectionObserver : null);
  if (Observer) {
    observer = new Observer((entries) => {
      const visible = Array.from(entries || []).filter(entry => entry?.isIntersecting);
      const rank = entry => Number(shotSources.has(clean(entry.target.getAttribute?.("data-compact-thumbnail-source"))));
      for (const entry of visible.sort((a, b) => rank(b) - rank(a))) {
        observer?.unobserve?.(entry.target);
        enqueue(entry.target, true);
      }
    }, { root: null, rootMargin: "240px" });
  }
  const sync = () => {
    if (disposed || container.__hmbVideoPickerExpanded === true) return 0;
    const thumbs = Array.from(container.querySelectorAll?.("[data-compact-thumbnail-source]") || []);
    const liveSources = new Set();
    shotSources.clear();
    for (const thumb of thumbs) {
      const source = clean(thumb.getAttribute?.("data-compact-thumbnail-source"));
      if (!source) continue;
      liveSources.add(source);
      if (thumb.closest?.(".compact-shot-row.active")) shotSources.add(source);
    }
    for (const source of cache.keys()) if (!liveSources.has(source)) cache.delete(source);
    for (const source of retryAfter.keys()) if (!liveSources.has(source)) retryAfter.delete(source);
    for (let index = queue.length - 1; index >= 0; index -= 1) {
      if (liveSources.has(queue[index])) continue;
      queuedSources.delete(queue[index]);
      prioritySources.delete(queue[index]);
      queue.splice(index, 1);
    }
    if (activeSource && !liveSources.has(activeSource)) {
      jobGeneration += 1;
      queuedSources.delete(activeSource);
      prioritySources.delete(activeSource);
      activeSource = "";
      busy = false;
      resetProbe();
    }
    for (const thumb of thumbs) {
      const source = clean(thumb.getAttribute?.("data-compact-thumbnail-source"));
      const suppliedPoster = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
      if (suppliedPoster && applyServerPoster(thumb, suppliedPoster)) continue;
      const cached = cache.get(source);
      const retryAt = Number(retryAfter.get(source) || 0);
      if (cached) {
        hmbApplyVideoPickerCompactPoster(thumb, cached);
      } else if (retryAt > Date.now()) {
        continue;
      } else if (retryAt) {
        retryAfter.delete(source);
        enqueue(thumb);
      } else if (!cache.has(source) && observer && !observed.has(thumb)) {
        observed.add(thumb);
        observer.observe?.(thumb);
      } else if (!observer && !cache.has(source)) {
        enqueue(thumb);
      }
    }
    processNext();
    return thumbs.length;
  };
  const suspend = () => {
    if (disposed || !busy || !activeSource) return false;
    const source = activeSource;
    jobGeneration += 1;
    activeSource = "";
    busy = false;
    resetProbe();
    if (!cache.has(source) && !queue.includes(source)) queue.unshift(source);
    queuedSources.add(source);
    return true;
  };
  const dispose = () => {
    if (disposed) return;
    disposed = true;
    controller.disposed = true;
    observer?.disconnect?.();
    observer = null;
    clearViewportWake();
    if (retryWakeHandle != null && typeof clearTimeout === "function") {
      clearTimeout(retryWakeHandle);
    }
    retryWakeHandle = null;
    if (nextHandle != null && typeof clearTimeout === "function") clearTimeout(nextHandle);
    nextHandle = null;
    jobGeneration += 1;
    resetProbe();
    activeSource = "";
    queue.length = 0;
    queuedSources.clear();
    prioritySources.clear();
    shotSources.clear();
    cache.clear();
    retryAfter.clear();
    failedServerPosters.clear();
    if (container.__hmbVideoPickerCompactThumbnailController === controller) {
      delete container.__hmbVideoPickerCompactThumbnailController;
    }
  };
  const controller = {
    cache,
    sync,
    enqueue,
    suspend,
    dispose,
    applyServerPoster,
    clearServerPoster,
    markServerPosterFailed,
    disposed: false,
  };
  container.__hmbVideoPickerCompactThumbnailController = controller;
  return controller;
}

export function hmbSyncVideoPickerCompactThumbnails(container) {
  return hmbEnsureVideoPickerCompactThumbnailController(container)?.sync?.() || 0;
}

export function hmbDisposeVideoPickerCompactThumbnailController(container) {
  const controller = container?.__hmbVideoPickerCompactThumbnailController || null;
  if (!controller) return false;
  controller.dispose?.();
  return true;
}

function pickerShotStatus(state, row, field = "shot_edit_locks") {
  const channel = state.channel_uuid || state.picker_publisher_instance_uuid;
  const shot = state.channel_uuid ? row?.bound_shot_uuid : row?.workspace_uuid;
  return !!shot && state[field]?.some(scope => scope.channel_uuid === channel && scope.shot_uuid === shot);
}
function pickerShotBadge(state, row) {
  return pickerShotStatus(state, row) ? '<strong class="picker-shot-lock" title="로동중... 수정불가">로동중... 수정불가</strong>' : '';
}
function pickerShotNumberAttributes(state, row) {
  const checked = pickerShotStatus(state, row, "verified_shots");
  const label = escapeHtml(hmbPickerShotReadBusy(state) ? hmbPickerShotReadMessage(state) : checked ? row.name + " · 검증 완료" : row.name);
  return `data-hmb-shot-check="${checked}" aria-label="${label}" title="${label}"`;
}
function hmbPatchPickerVerifiedBadges(container, previous, next) {
  const changed = new Map(next.picker_shots.filter(shot =>
    pickerShotStatus(previous, shot, "verified_shots") !== pickerShotStatus(next, shot, "verified_shots"))
    .map(shot => [shot.workspace_uuid, shot]));
  if (!changed.size) return;
  for (const row of container.querySelectorAll?.("[data-picker-shot-row]") || []) {
    const shot = changed.get(row.getAttribute("data-picker-shot-row"));
    if (!shot) continue;
    const checked = pickerShotStatus(next, shot, "verified_shots");
    const label = checked ? shot.name + " · 검증 완료" : shot.name;
    const number = row.querySelector(".picker-shot-number");
    number?.setAttribute("data-hmb-shot-check", String(checked));
    number?.setAttribute("title", label);
    number?.setAttribute("aria-label", label);
    row.querySelector("[data-picker-shot-activate]")?.setAttribute("aria-label", label);
  }
}
function hmbVideoPickerCompactShotPanelHtml(state, row, tr, locked = false) {
  const reading = hmbPickerShotReadBusy(state);
  locked = locked || reading || pickerShotStatus(state, row);
  const palette = hmbPickerShotPalette(row.number);
  const active = row.workspace_uuid === clean(state.active_picker_shot_uuid);
  const assetCount = hmbPickerWorkspaceAssetUids(row).length;
  const imports = hmbPickerPendingImports(state, row.workspace_uuid);
  const hasCards = assetCount > 0 || imports.length > 0;
  const reservedCount = assetCount + imports.filter((job) => job.status !== "failed").length;
  const selectedCount = Math.min(row.selected_video_uids.length, HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS);
  return `<article class="compact-shot-row ${active ? "active" : ""} ${hasCards ? "" : "empty"}" data-picker-shot-bound="${!!state.channel_uuid}" data-render-locked="${!!pickerShotStatus(state, row)}" data-picker-shot-row="${escapeHtml(row.workspace_uuid)}" data-shot-number="${row.number}" data-picker-shot-layout="compact" aria-current="${active ? "true" : "false"}" style="--local-shot-accent:${palette.accent};--local-shot-deep:${palette.deep};--shot-accent:${palette.accent};--shot-rgb:${palette.rgb.join(",")}">
      <header class="compact-shot-head"><button type="button" class="picker-shot-number" data-picker-shot-activate="${escapeHtml(row.workspace_uuid)}" ${pickerShotNumberAttributes(state, row)} aria-pressed="${active ? "true" : "false"}" ${reading ? "disabled" : ""}>${String(row.number).padStart(2, "0")}</button><b class="picker-shot-name-label" data-picker-shot-name>${escapeHtml(row.name)}</b><span data-picker-shot-badges>${pickerShotBadge(state, row)}</span><span class="compact-shot-status">VIDEOS ${assetCount}/10 · USE ${selectedCount}</span><em class="picker-shot-video-count">${assetCount}/${HMB_PICKER_MAX_ASSETS_PER_SHOT}</em><button type="button" class="picker-shot-rename compact-shot-rename" data-picker-shot-rename="${escapeHtml(row.workspace_uuid)}" aria-label="${escapeHtml(`Rename ${row.name}`)}" ${locked ? "disabled" : ""}>✎</button><button type="button" class="compact-shot-load import-video-button" data-picker-shot-load="${escapeHtml(row.workspace_uuid)}" ${locked || reservedCount >= HMB_PICKER_MAX_ASSETS_PER_SHOT ? "disabled" : ""}>${escapeHtml(tr.load || tr.importVideoAsset || "LOAD")}</button></header>
      <div class="compact-shot-assets nowheel ${hasCards ? "" : "empty"}" data-compact-shot-assets="${escapeHtml(row.workspace_uuid)}">${hmbVideoPickerCompactVideosHtml(state, row, tr, locked)}</div>
    </article>`;
}

function hmbVideoPickerExpandedShotButtonHtml(state, row, _tr, locked = false) {
  const palette = hmbPickerShotPalette(row.number);
  const active = row.workspace_uuid === clean(state.active_picker_shot_uuid);
  return `<article class="picker-shot-tab ${active ? "active" : ""}" data-picker-shot-bound="${!!state.channel_uuid}" data-render-locked="${!!pickerShotStatus(state, row)}" data-picker-shot-row="${escapeHtml(row.workspace_uuid)}" data-picker-shot-layout="expanded" style="--local-shot-accent:${palette.accent};--local-shot-deep:${palette.deep}"><button type="button" class="picker-shot-activate" data-picker-shot-activate="${escapeHtml(row.workspace_uuid)}" aria-label="${escapeHtml(row.name)}" aria-pressed="${active ? "true" : "false"}" ${hmbPickerShotReadBusy(state) ? "disabled" : ""}><span class="picker-shot-number" ${pickerShotNumberAttributes(state, row)}>${String(row.number).padStart(2, "0")}</span><span data-picker-shot-badges>${pickerShotBadge(state, row)}</span></button></article>`;
}

// Workspace normalization numbers real rows consecutively. Vacant positions are
// a visual guide only; they must never participate in routing or receive a UID.
function hmbPickerVacantTabHtml(number, language) {
  const value = String(number).padStart(2, "0");
  const label = language === "en" ? `Shot ${value} · Not in use` : `샷 ${value} · 미사용`;
  return `<button type="button" class="picker-shot-tab" data-picker-vacant="${number}" lang="${language === "en" ? "en" : "ko"}" disabled title="${label}" aria-label="${label}"><span class="picker-shot-number">${value}</span></button>`;
}

function hmbVideoPickerShotTabsHtml(stateValue, tr, locked = false, mode = "compact") {
  const state = normalize(stateValue);
  const tabs = state.picker_shots.map((row) => mode === "expanded"
    ? hmbVideoPickerExpandedShotButtonHtml(state, row, tr, locked)
    : hmbVideoPickerCompactShotPanelHtml(state, row, tr, locked));
  if (mode === "expanded") {
    while (tabs.length < HMB_SHOT_ROUTING_MAX_SHOTS) tabs.push(hmbPickerVacantTabHtml(tabs.length + 1, state.language));
  }
  return tabs.join("");
}

function hmbVideoPickerShotActionMarkup(stateValue, tr, locked = false, mode = "compact") {
  void stateValue;
  void tr;
  void locked;
  void mode;
  return "";
}

export function hmbRenderVideoPickerShotWorkspace(stateValue, tr = TEXT.ko, locked = false, mode = "compact") {
  const state = normalize(stateValue);
  const layout = mode === "expanded" ? "expanded" : "compact";
  return {
    tabs: `<div class="picker-shot-tabs${layout === "compact" ? " library-compact-summary video-picker-compact-summary" : ""}" data-picker-shot-tabs data-picker-shot-layout="${layout}">${hmbVideoPickerShotTabsHtml(state, tr, locked, layout)}</div>`,
    actions: hmbVideoPickerShotActionMarkup(state, tr, locked, layout),
  };
}

export function hmbPatchVideoPickerShotWorkspace(
  container,
  stateValue,
  tr = TEXT.ko,
  locked = false,
  loadLocked = undefined,
  normalized = null,
) {
  const state = normalized === HMB_PICKER_NORMALIZED_PREVIEW ? stateValue : normalize(stateValue);
  const reading = hmbPickerShotReadBusy(state, container);
  const sourceState = hmbPickerToolsSourceDisplayState(container, state);
  const resolvedLoadLocked = loadLocked == null
    ? pickerButtonAvailability(
      state,
      clean(state.scene_draft_path || state.scene_request_path || state.scene_path),
    ).operationBusy
    : !!loadLocked;
  const tabs = container?.querySelector?.("[data-picker-shot-tabs]");
  const mode = clean(tabs?.getAttribute?.("data-picker-shot-layout")) === "expanded" ? "expanded" : "compact";
  const ownerDocument = tabs?.ownerDocument || container?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (tabs && ownerDocument?.createElement) {
    const catalogByUid = mode === "compact" ? hmbVideoPickerCatalogByUid(state) : null;
    const existing = new Map(Array.from(tabs.querySelectorAll?.("[data-picker-shot-row]") || [])
      .map((row) => [clean(row.getAttribute?.("data-picker-shot-row")), row]));
    const orderedRows = [];
    state.picker_shots.forEach((shot) => {
      const workspaceUuid = clean(shot.workspace_uuid);
      const palette = hmbPickerShotPalette(shot.number);
      const active = workspaceUuid === (mode === "expanded" ? sourceState.active_picker_shot_uuid : state.active_picker_shot_uuid);
      let row = existing.get(workspaceUuid) || null;
      if (!row) {
        const template = ownerDocument.createElement("template");
        template.innerHTML = mode === "expanded"
          ? hmbVideoPickerExpandedShotButtonHtml(state, shot, tr, locked)
          : hmbVideoPickerCompactShotPanelHtml(state, shot, tr, locked);
        row = template.content?.firstElementChild || template.firstElementChild || null;
        if (!row) return;
        tabs.appendChild?.(row);
        container.__hmbPickerRegionalParseCount = Number(container.__hmbPickerRegionalParseCount || 0) + 1;
      }
      existing.delete(workspaceUuid);
      orderedRows.push(row);
      const rowLocked = !!pickerShotStatus(state, shot);
      hmbPatchPickerAttribute(row, "data-render-locked", String(rowLocked));
      hmbPatchPickerAttribute(row, "data-picker-shot-bound", String(!!state.channel_uuid));
      const badge = row.querySelector?.("[data-picker-shot-badges]");
      const badgeMarkup = pickerShotBadge(state, shot);
      if (badge && badge.innerHTML !== badgeMarkup) badge.innerHTML = badgeMarkup;
      row.classList?.toggle?.("active", active);
      row.style?.setProperty?.("--local-shot-accent", palette.accent);
      row.style?.setProperty?.("--local-shot-deep", palette.deep);
      row.style?.setProperty?.("--shot-accent", palette.accent);
      row.style?.setProperty?.("--shot-rgb", palette.rgb.join(","));
      hmbPatchPickerAttribute(row, "aria-current", String(active));
      const activate = row.querySelector?.("[data-picker-shot-activate]");
      hmbPatchPickerAttribute(activate, "data-picker-shot-activate", workspaceUuid);
      hmbPatchPickerAttribute(activate, "aria-pressed", String(active));
      // Page buttons are optimistic and generation-keyed. A prior page echo
      // may still be in flight, but that must not impose a 1.5s click delay.
      if (activate) activate.disabled = reading;
      const number = row.querySelector?.(".picker-shot-number");
      if (number) {
        const checked = pickerShotStatus(state, shot, "verified_shots");
        const label = reading ? hmbPickerShotReadMessage(state) : checked ? shot.name + " · 검증 완료" : shot.name;
        hmbPatchPickerLabel(number, String(shot.number).padStart(2, "0"));
        hmbPatchPickerAttribute(number, "data-hmb-shot-check", String(checked));
        hmbPatchPickerAttribute(number, "title", label);
        hmbPatchPickerAttribute(number, "aria-label", label);
        hmbPatchPickerAttribute(activate, "aria-label", label);
      }
      if (mode === "expanded") return;
      const activeRenameInput = row.querySelector?.("[data-picker-shot-rename-input]");
      const name = row.querySelector?.("[data-picker-shot-name]");
      if (!activeRenameInput && name && name.textContent !== shot.name) name.textContent = shot.name;
      const assetCount = hmbPickerWorkspaceAssetUids(shot).length;
      const imports = hmbPickerPendingImports(state, workspaceUuid, container);
      row.classList?.toggle?.("empty", assetCount === 0 && imports.length === 0);
      const selectedCount = Math.min(
        Array.isArray(shot.selected_video_uids) ? shot.selected_video_uids.length : 0,
        HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS,
      );
      const status = row.querySelector?.(".compact-shot-status");
      const statusText = `VIDEOS ${assetCount}/10 · USE ${selectedCount}`;
      if (status && status.textContent !== statusText) status.textContent = statusText;
      const count = row.querySelector?.(".picker-shot-video-count");
      const countText = `${assetCount}/${HMB_PICKER_MAX_ASSETS_PER_SHOT}`;
      if (count && count.textContent !== countText) count.textContent = countText;
      const rename = row.querySelector?.("[data-picker-shot-rename]");
      hmbPatchPickerAttribute(rename, "data-picker-shot-rename", workspaceUuid);
      hmbPatchPickerAttribute(rename, "aria-label", `Rename ${shot.name}`);
      if (rename) rename.disabled = reading || locked || rowLocked || !!activeRenameInput;
      const remove = row.querySelector?.("[data-picker-shot-delete]");
      hmbPatchPickerAttribute(remove, "data-picker-shot-delete", workspaceUuid);
      hmbPatchPickerAttribute(remove, "aria-label", `Delete ${shot.name}`);
      if (remove) remove.disabled = true;
      const desiredVideos = hmbVideoPickerWorkspaceVideos(state, shot, catalogByUid);
      const compactAssets = row.querySelector?.("[data-compact-shot-assets]");
      if (compactAssets && ownerDocument?.createElement) {
        const existingCards = new Map(Array.from(
          compactAssets.querySelectorAll?.("[data-compact-asset-key]") || [],
        ).map((card) => [clean(card.getAttribute?.("data-video-uid")), card]));
        const orderedCards = [];
        if (desiredVideos.length) compactAssets.querySelector?.(".compact-shot-empty")?.remove?.();
        desiredVideos.forEach((video, videoIndex) => {
          const slot = videoIndex + 1;
          const desiredFingerprint = hmbVideoPickerCompactSlotFingerprint(state, video, locked || rowLocked, slot);
          let card = existingCards.get(video.uid) || null;
          let compactThumb = card?.querySelector?.(".compact-shot-thumb") || null;
          const source = videoSourceUrl(hmbVideoAssetPath(video.item));
          if (card && compactThumb?.getAttribute?.("data-compact-thumbnail-source") === source
            && card.getAttribute?.("data-compact-video-fingerprint") !== desiredFingerprint) {
            const title = hmbVideoAssetTitle(video.item, video.catalogIndex);
            card.setAttribute("data-compact-video-fingerprint", desiredFingerprint);
            card.setAttribute("title", title);
            card.setAttribute("aria-label", `${shot.name} video ${slot}: ${title}`);
            const select = card.querySelector?.("[data-toggle-video-uid]");
            if (select) select.textContent = title;
            const play = card.querySelector?.("[data-play-video-uid]");
            play?.setAttribute?.("data-video-title", title);
            play?.setAttribute?.("aria-label", `${title}: ${play.getAttribute("aria-pressed") === "true"
              ? (tr.pauseVideo || "Pause") : (tr.playVideo || "Play")}`);
            card.querySelector?.("[data-delete-video-uid]")?.setAttribute?.("aria-label", `${title}: ${tr.deleteVideoAsset}`);
            hmbVideoPickerCardFeedbacks.delete(card);
          }
          if (!card || clean(card.getAttribute?.("data-compact-video-fingerprint")) !== desiredFingerprint) {
            const template = ownerDocument.createElement("template");
            template.innerHTML = hmbVideoPickerCompactVideoHtml(state, shot, video, tr, locked || rowLocked, slot);
            const replacement = template.content?.firstElementChild || template.firstElementChild || null;
            if (!replacement) return;
            if (card?.parentElement === compactAssets) {
              const player = container.__hmbCompactSharedVideoPlayer;
              if (player && card.contains(player)) hmbReleaseVideoPickerCompactSharedPlayer(container);
              compactAssets.replaceChild?.(replacement, card);
            }
            else compactAssets.appendChild?.(replacement);
            card = replacement;
            compactThumb = card.querySelector?.(".compact-shot-thumb") || null;
            container.__hmbPickerRegionalParseCount = Number(container.__hmbPickerRegionalParseCount || 0) + 1;
          }
          const serverPoster = videoSourceUrl(hmbVideoAssetThumbnailUrl(video.item));
          if (compactThumb) {
            const thumbnailController = hmbEnsureVideoPickerCompactThumbnailController(container);
            if (serverPoster) thumbnailController?.applyServerPoster?.(compactThumb, serverPoster);
            else thumbnailController?.clearServerPoster?.(compactThumb);
          }
          existingCards.delete(video.uid);
          orderedCards.push(card);
        });
        for (const card of existingCards.values()) {
          const player = container.__hmbCompactSharedVideoPlayer;
          if (player && card.contains(player)) hmbReleaseVideoPickerCompactSharedPlayer(container);
          card.remove?.();
        }
        hmbQueueVideoPickerCardOrder(container, compactAssets, orderedCards);
        if (!desiredVideos.length && !imports.length && !compactAssets.querySelector?.(".compact-shot-empty")) {
          const empty = ownerDocument.createElement("span");
          empty.className = "compact-shot-empty";
          empty.textContent = tr.emptyVideoHistory || "No videos";
          compactAssets.appendChild?.(empty);
        }
        compactAssets.classList?.toggle?.("empty", !desiredVideos.length && !imports.length);
      }
    });
    for (const row of existing.values()) {
      const player = container.__hmbCompactSharedVideoPlayer;
      if (player && row.contains(player)) hmbReleaseVideoPickerCompactSharedPlayer(container);
      row.remove?.();
    }
    if (mode === "expanded") {
      const vacant = new Map();
      for (const button of tabs.querySelectorAll?.("[data-picker-vacant]") || []) {
        const number = Number(button.getAttribute("data-picker-vacant"));
        if (number <= state.picker_shots.length || button.lang !== state.language) button.remove();
        else vacant.set(number, button);
      }
      for (let number = state.picker_shots.length + 1; number <= HMB_SHOT_ROUTING_MAX_SHOTS; number++) {
        let button = vacant.get(number);
        if (!button) {
          const template = ownerDocument.createElement("template");
          template.innerHTML = hmbPickerVacantTabHtml(number, state.language);
          button = template.content?.firstElementChild || template.firstElementChild;
          if (!button) continue;
          tabs.appendChild(button);
        }
        orderedRows.push(button);
      }
    }
    hmbQueueVideoPickerCardOrder(container, tabs, orderedRows);
  }
  const active = hmbActivePickerWorkspace(state);
  const editingLocked = !!pickerShotStatus(state, active);
  for (const section of container?.querySelectorAll?.(".scene-load-bar,.outliner-palette,.outliner-scroll,.depth-range-settings,.generate-playblast-toolbar,.snapshot-toolbar,.picker-tools-panel") || []) {
    if (editingLocked && !section.hasAttribute?.("inert")) {
      section.setAttribute?.("data-render-edit-disabled", "");
      section.setAttribute?.("inert", "");
    } else if (!editingLocked && section.hasAttribute?.("data-render-edit-disabled")) {
      section.removeAttribute?.("data-render-edit-disabled");
      section.removeAttribute?.("inert");
    }
  }
  const activeControls = container?.querySelector?.("[data-picker-active-shot-controls]");
  if (activeControls && active) {
    hmbPatchPickerAttribute(activeControls, "data-picker-active-shot-controls", active.workspace_uuid);
    const activeInput = activeControls.querySelector?.("[data-picker-shot-rename-input]");
    const activeName = activeControls.querySelector?.("[data-picker-shot-name]");
    if (!activeInput) hmbPatchPickerLabel(activeName, active.name);
    const activeRename = activeControls.querySelector?.("[data-picker-shot-rename]");
    hmbPatchPickerAttribute(activeRename, "data-picker-shot-rename", active.workspace_uuid);
    if (activeRename) activeRename.disabled = reading || locked || pickerShotStatus(state, active) || !!activeInput;
    const activeDelete = activeControls.querySelector?.("[data-picker-shot-delete]");
    hmbPatchPickerAttribute(activeDelete, "data-picker-shot-delete", active.workspace_uuid);
    if (activeDelete) activeDelete.disabled = true;
  }
  const expandedActiveName = container?.querySelector?.("[data-video-assets-toolbar] [data-picker-shot-name]");
  const sourceShot = hmbActivePickerWorkspace(sourceState);
  const sourceBrowsing = mode === "expanded" && hmbPickerToolsSourceBrowseEnabled(container, state);
  const sourceName = sourceBrowsing ? `${state.language === "en" ? "Source" : "원본"} ${sourceShot?.name || "Shot 1"}` : active?.name;
  if (expandedActiveName && sourceName && expandedActiveName.textContent !== sourceName) {
    expandedActiveName.textContent = sourceName;
  }
  const orderHint = container?.querySelector?.(".video-order-hint");
  if (orderHint) hmbPatchPickerLabel(orderHint, sourceBrowsing
    ? (state.language === "en" ? "Drag video cards into the tool one at a time. Click names to select/deselect."
      : "영상 카드를 한 개씩 도구 영역에 드래그하세요. 이름 클릭: 선택/해제.")
    : tr.dragVideoOrder);
  const add = container?.querySelector?.("[data-picker-shot-add]");
  if (add) add.disabled = true;
  for (const load of container?.querySelectorAll?.("#import-video-button,[data-picker-shot-load]") || []) {
    if (mode === "expanded" && load.closest?.("[data-video-assets-toolbar]")) {
      hmbPatchPickerAttribute(load, "data-picker-shot-load", sourceState.active_picker_shot_uuid);
    }
    const owner = hmbUuid(load.getAttribute?.("data-picker-shot-load"));
    const targetShot = owner
      ? state.picker_shots.find((row) => row.workspace_uuid === owner)
      : active;
    const targetCount = hmbPickerWorkspaceAssetUids(targetShot).length
      + hmbPickerPendingImports(state, targetShot?.workspace_uuid, container).filter((job) => job.status !== "failed").length;
    load.disabled = reading || resolvedLoadLocked || pickerShotStatus(state, targetShot)
      || !targetShot
      || targetCount >= HMB_PICKER_MAX_ASSETS_PER_SHOT;
  }
  if (mode === "compact") hmbSyncVideoPickerCompactThumbnails(container);
  hmbPatchPickerImportCards(container, state);
  return !!tabs;
}

export function hmbVideoPickerPreviewDescriptor(stateValue, container = null) {
  return hmbVideoPickerPreviewDescriptorNormalized(normalize(stateValue), container);
}

function hmbVideoPickerPreviewDescriptorNormalized(state, container) {
  const toolPreview = hmbPickerToolsOverride(state, container);
  if (toolPreview?.empty) return { kind: "empty", uid: "", url: "", videoUid: "", tool: toolPreview.active_tool };
  if (toolPreview?.path) return { kind: "video", uid: toolPreview.uid, url: videoSourceUrl(toolPreview.path), videoUid: toolPreview.uid };
  const video = previewVideo(state);
  const uid = clean(video?.video_uid || state.preview_video_uid || state.selected_video_uid);
  const cardPath = clean(video?.video_url || video?.project_video_path || video?.video_path);
  const forceCard = !!uid && clean(container?.__hmbForceVideoPreviewUid) === uid;
  const path = clean(
    (forceCard ? cardPath : "")
    || (state.original_preview_enabled ? state.original_video_url : "")
    || (state.original_preview_enabled ? state.original_video_path : "")
    || cardPath,
  );
  const snapshots = hmbSnapshotHistory(state);
  const descriptorSnapshot = snapshots.find(
    (item) => clean(item.snapshot_uid) === clean(state.active_snapshot_uid),
  ) || (clean(state.viewport_mode).toLowerCase() === "snapshot" ? snapshots.at(-1) : null) || null;
  const snapshotUrl = clean(state.viewport_mode).toLowerCase() === "snapshot"
    ? hmbSnapshotMediaUrl(descriptorSnapshot) : "";
  return snapshotUrl
    ? { kind: "snapshot", uid: clean(descriptorSnapshot?.snapshot_uid), url: snapshotUrl, videoUid: uid }
    : path
      ? { kind: "video", uid, url: videoSourceUrl(path), videoUid: uid }
      : { kind: "empty", uid: "", url: "", videoUid: uid };
}

export function hmbVideoPickerPreviewIdentity(stateValue, container = null) {
  const descriptor = hmbVideoPickerPreviewDescriptor(stateValue, container);
  return JSON.stringify([
    clean(descriptor?.kind),
    clean(descriptor?.uid),
    clean(descriptor?.videoUid),
    clean(descriptor?.url),
  ]);
}

export function hmbVideoPickerPlaybackFailureKind(error, media = null) {
  const name = clean(error?.name).toLowerCase();
  const message = clean(error?.message || error).toLowerCase();
  const interrupted = name === "aborterror" || [
    "play() request was interrupted",
    "play request was interrupted",
    "interrupted by a call to pause",
    "interrupted by a new load request",
    "media was removed",
  ].some((fragment) => message.includes(fragment));
  if (interrupted) return "interrupted";
  if (
    name === "notallowederror"
    || message.includes("user didn't interact")
    || message.includes("user did not interact")
    || message.includes("autoplay")
  ) return "playback-blocked";
  const mediaErrorCode = Math.max(0, Number(media?.error?.code || 0));
  if (mediaErrorCode > 0) return "media-error";
  if (["notsupportederror", "encodingerror", "securityerror"].includes(name)) return "media-error";
  const readyState = Math.max(0, Number(media?.readyState || 0));
  const source = clean(media?.currentSrc || media?.getAttribute?.("src") || media?.src);
  // A decoded frame proves the URL and codec already loaded. Any later play()
  // rejection is a transport/policy interruption, not a broken media file.
  if (source && readyState >= 2) return "playback-only";
  return "media-error";
}

// Keep the decoded Snapshot currently on screen until its successor is ready.
// Changing the src of the visible <img> exposes an empty decode frame, most
// noticeably when Previous/Next wraps from one end of history to the other.
export function hmbStageVideoPickerSnapshotImage(container, snapshotUrl) {
  const stage = container?.querySelector?.(".compact-preview")
    || container?.querySelector?.(".viewport-stage");
  const ownerDocument = stage?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!stage || !ownerDocument?.createElement || !clean(snapshotUrl)) return false;
  const existing = stage.querySelector?.("#picker-snapshot-image");
  const pending = container.__hmbPendingPickerSnapshotImage;
  if (pending?.stage === stage && pending.url === snapshotUrl) return true;
  delete container.__hmbPendingPickerSnapshotImage;
  const showSnapshot = (image) => {
    image.hidden = false;
    const video = stage.querySelector?.("#picker-video");
    const empty = stage.querySelector?.(".viewport-empty");
    if (video) video.hidden = true;
    if (empty) empty.hidden = true;
    hmbClearPickerPreviewLoadFailure(container);
  };
  if (existing && clean(existing.getAttribute?.("src")) === snapshotUrl) {
    // The mounted image can already be decoded (for example after returning
    // from Video mode). Never assign its src a second time.
    if (existing.complete !== false && Number(existing.naturalWidth || 0) > 0) {
      showSnapshot(existing);
    } else {
      const request = { stage, url: snapshotUrl, image: existing };
      container.__hmbPendingPickerSnapshotImage = request;
      const currentRequest = () => container.__hmbPendingPickerSnapshotImage === request
        && container.__hmbVideoPickerDeleted !== true
        && (container.querySelector?.(".compact-preview") || container.querySelector?.(".viewport-stage")) === stage;
      const showLoaded = () => {
        if (!currentRequest()) return;
        showSnapshot(existing);
        delete container.__hmbPendingPickerSnapshotImage;
      };
      const fail = () => {
        if (!currentRequest()) return;
        delete container.__hmbPendingPickerSnapshotImage;
        hmbShowPickerPreviewLoadFailure(container, "The selected snapshot could not be loaded. The previous preview is still shown.");
      };
      let decodeStarted = false;
      const onLoad = () => {
        if (decodeStarted || !currentRequest()) return;
        decodeStarted = true;
        if (typeof existing.decode !== "function") { showLoaded(); return; }
        try {
          Promise.resolve(existing.decode()).then(showLoaded, () => {
            if (existing.complete && Number(existing.naturalWidth || 0) > 0) showLoaded();
            else fail();
          });
        } catch (_error) {
          if (existing.complete && Number(existing.naturalWidth || 0) > 0) showLoaded();
          else fail();
        }
      };
      existing.addEventListener?.("load", onLoad, { once: true });
      existing.addEventListener?.("error", fail, { once: true });
      // A cache hit can complete between the readiness check and listeners.
      if (existing.complete && Number(existing.naturalWidth || 0) > 0) onLoad();
    }
    return true;
  }
  const nextImage = ownerDocument.createElement("img");
  nextImage.id = "picker-snapshot-image";
  nextImage.className = "preview-image nodrag nopan";
  nextImage.draggable = true;
  nextImage.alt = "Snapshot";
  const request = { stage, url: snapshotUrl, image: nextImage };
  container.__hmbPendingPickerSnapshotImage = request;
  const currentRequest = () => (
    container.__hmbPendingPickerSnapshotImage === request
    && container.__hmbVideoPickerDeleted !== true
    && (container.querySelector?.(".compact-preview") || container.querySelector?.(".viewport-stage")) === stage
  );
  const publish = () => {
    if (!currentRequest()) return;
    const mounted = stage.querySelector?.("#picker-snapshot-image");
    if (mounted?.replaceWith) mounted.replaceWith(nextImage);
    else {
      stage.insertBefore?.(nextImage, stage.querySelector?.("#picker-preview-load-status") || stage.firstChild || null);
      mounted?.remove?.();
    }
    showSnapshot(nextImage);
    delete container.__hmbPendingPickerSnapshotImage;
  };
  const fail = () => {
    if (!currentRequest()) return;
    delete container.__hmbPendingPickerSnapshotImage;
    hmbShowPickerPreviewLoadFailure(
      container,
      "The selected snapshot could not be loaded. The previous preview is still shown.",
    );
  };
  let decodeStarted = false;
  const onLoad = () => {
    if (decodeStarted || !currentRequest()) return;
    decodeStarted = true;
    if (typeof nextImage.decode !== "function") { publish(); return; }
    try {
      Promise.resolve(nextImage.decode()).then(publish, () => {
        if (nextImage.complete && Number(nextImage.naturalWidth || 0) > 0) publish();
        else fail();
      });
    } catch (_error) {
      if (nextImage.complete && Number(nextImage.naturalWidth || 0) > 0) publish();
      else fail();
    }
  };
  nextImage.addEventListener?.("load", onLoad, { once: true });
  nextImage.addEventListener?.("error", fail, { once: true });
  nextImage.setAttribute?.("src", snapshotUrl);
  if (nextImage.complete && Number(nextImage.naturalWidth || 0) > 0) onLoad();
  return true;
}

// Warm at most one generated poster, never a second video decoder. Reuse
// compact captures first. Only the local static manager's content-keyed
// filename is eligible for an additional low-priority image read.
function hmbClearPickerNextPoster(container) {
  const target = container.__hmbPickerNextPoster;
  if (!target) return;
  delete container.__hmbPickerNextPoster;
  if (target.timer != null) clearTimeout(target.timer);
  if (target.image && !target.image.complete) target.image.removeAttribute?.("src");
}

function hmbWarmPickerNextPoster(container, state, media) {
  const active = state.active_picker_shot_uuid;
  const index = state.picker_shots.findIndex(row => row.workspace_uuid === active);
  const next = index >= 0 && state.picker_shots[index + 1];
  const uid = next?.preview_video_uid;
  if (!uid || !media?.paused || media.hidden || media.error || media.readyState < 2
      || container.__hmbVideoPickerExpanded !== true
      || state.viewport_mode === "snapshot" || next.viewport_mode === "snapshot"
      || container.__hmbPickerToolsPreview
      || [active, next.workspace_uuid].some(id => (state.video_tools_by_shot?.[id]?.active_tool || "preview") !== "preview")) {
    hmbClearPickerNextPoster(container);
    return;
  }
  const asset = state.videos.find(item => item.video_uid === uid);
  const source = videoSourceUrl(hmbVideoAssetPath(asset));
  const poster = hmbVideoAssetThumbnailUrl(asset);
  const previous = container.__hmbPickerNextPoster;
  if (previous && previous.shot === next.workspace_uuid && previous.uid === uid
      && previous.source === source && previous.poster === poster) return;
  hmbClearPickerNextPoster(container);
  if (!poster || !source || container.__hmbVideoPickerCompactThumbnailController?.cache?.has(source)) return;
  try {
    const url = new URL(poster);
    if (!["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
        || !["http:", "https:"].includes(url.protocol) || url.username || url.password
        || url.origin !== new URL(source).origin || url.search || url.hash
        || !/\/hmb_video_thumb_[a-z0-9_-]{1,32}_[a-f0-9]{24}\.png$/i.test(url.pathname)) return;
  } catch (_error) { return; }
  const target = { shot: next.workspace_uuid, uid, source, poster };
  container.__hmbPickerNextPoster = target;
  target.timer = setTimeout(() => {
    target.timer = null;
    if (container.__hmbPickerNextPoster !== target || !media.paused || media.hidden
        || container.__hmbVideoPickerExpanded !== true || container.isConnected === false
        || container.ownerDocument?.hidden || container.closest?.(".react-flow[data-viewport-moving]")) return;
    const image = container.ownerDocument?.createElement?.("img");
    if (!image) return;
    target.image = image;
    image.fetchPriority = "low";
    image.decoding = "async";
    image.src = poster;
  }, 300);
}

function hmbPatchPickerPreviewPoster(container, state, video, descriptor) {
  const target = container.__hmbPickerNextPoster;
  const asset = state.videos?.find(item => item.video_uid === descriptor.videoUid);
  let poster = "";
  if (videoSourceUrl(hmbVideoAssetPath(asset)) === descriptor.url && !container.__hmbPickerToolsPreview) {
    poster = container.__hmbVideoPickerCompactThumbnailController?.cache?.get(descriptor.url) || "";
    if (!poster && target?.image?.complete && target.image.naturalWidth > 0
        && target.shot === state.active_picker_shot_uuid && target.uid === descriptor.videoUid
        && target.source === descriptor.url && target.poster === hmbVideoAssetThumbnailUrl(asset)) poster = target.poster;
  }
  if (poster) hmbPatchPickerAttribute(video, "poster", poster);
  else video.removeAttribute?.("poster");
}

const HMB_PICKER_NORMALIZED_PREVIEW = Symbol();

export function hmbPatchVideoPickerPreviewDom(container, stateValue, tr = TEXT.en, options = {}) {
  const stage = container?.querySelector?.(".compact-preview") || container?.querySelector?.(".viewport-stage");
  const ownerDocument = stage?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!stage || !ownerDocument?.createElement) return null;
  const descriptor = options[HMB_PICKER_NORMALIZED_PREVIEW] === true
    ? hmbVideoPickerPreviewDescriptorNormalized(stateValue, container)
    : hmbVideoPickerPreviewDescriptor(stateValue, container);
  const status = stage.querySelector?.("#picker-preview-load-status");
  let video = stage.querySelector?.("#picker-video");
  let snapshot = stage.querySelector?.("#picker-snapshot-image");
  let empty = stage.querySelector?.(".viewport-empty");
  if (descriptor.kind === "video") {
    delete container.__hmbPendingPickerSnapshotImage;
    hmbPatchPickerProperty(snapshot, "hidden", true);
    hmbPatchPickerProperty(empty, "hidden", true);
    if (!video) {
      video = ownerDocument.createElement("video");
      video.id = "picker-video";
      video.className = "preview-video nodrag nopan";
      video.setAttribute?.("draggable", "true");
      video.setAttribute?.("playsinline", "");
      video.setAttribute?.("preload", "metadata");
      stage.insertBefore?.(video, status || stage.firstChild || null);
    }
    hmbPatchPickerProperty(video, "hidden", false);
    hmbPatchPickerAttribute(video, "data-video-uid", descriptor.videoUid);
    const sourceChanged = clean(video.getAttribute?.("src")) !== descriptor.url;
    const sourceSwapWillPause = sourceChanged && !video.paused && !video.ended;
    const inheritedPauseDebt = Math.max(
      0,
      Number(hmbVideoPickerSourceSwapPauseMarker(video)?.pauseDebt || 0),
    );
    if (options.autoplay === true && inheritedPauseDebt > 0) {
      hmbClearVideoPickerSourceSwapPauseMarker(video);
    }
    const playbackIntent = options.autoplay === true
      ? hmbBeginVideoPickerPlaybackIntent(
        container,
        video,
        descriptor.videoUid,
        options.playbackSurface || "viewport",
        { ignoreNextPause: inheritedPauseDebt + (sourceSwapWillPause ? 1 : 0) },
      )
      : null;
    if (sourceChanged) {
      if (!playbackIntent) hmbCancelVideoPickerPlaybackIntent(container, video);
      if (!playbackIntent && sourceSwapWillPause) {
        hmbRecordVideoPickerPauseDebt(video, null, descriptor.url);
      }
      hmbRememberPickerPlaybackPosition(video);
      video.pause?.();
      hmbPatchPickerPreviewPoster(container, stateValue, video, descriptor);
      video.setAttribute?.("src", descriptor.url);
      video.load?.();
    }
    if (options.autoplay === true) {
      const playResult = video.play?.();
      if (playResult && typeof playResult.catch === "function") {
        playResult.catch((error) => {
          if (!hmbVideoPickerPlaybackIntentMatches(container, video, playbackIntent)) return;
          hmbCancelVideoPickerPlaybackIntent(container, video);
          options.onPlaybackError?.(
            error,
            "Preview autoplay",
            video,
            { uid: descriptor.videoUid, url: descriptor.url },
          );
        });
      }
    }
  } else if (descriptor.kind === "snapshot") {
    hmbCancelVideoPickerPlaybackIntent(container, video);
    hmbPauseVideoPickerWithDebt(video);
    hmbStageVideoPickerSnapshotImage(container, descriptor.url);
    snapshot = stage.querySelector?.("#picker-snapshot-image");
  } else {
    delete container.__hmbPendingPickerSnapshotImage;
    hmbCancelVideoPickerPlaybackIntent(container, video);
    hmbPauseVideoPickerWithDebt(video);
    hmbPatchPickerProperty(video, "hidden", true);
    hmbPatchPickerProperty(snapshot, "hidden", true);
    if (!empty) {
      empty = ownerDocument.createElement("div");
      empty.className = "viewport-empty";
      const title = ownerDocument.createElement("b");
      const body = ownerDocument.createElement("span");
      empty.appendChild?.(title);
      empty.appendChild?.(body);
      stage.insertBefore?.(empty, status || stage.firstChild || null);
    }
    hmbPatchPickerProperty(empty, "hidden", false);
    const title = empty.querySelector?.("b");
    const body = empty.querySelector?.("span");
    hmbPatchPickerLabel(title, descriptor.tool ? (stateValue?.language === "en" ? "No tool input" : "입력 영상 없음") : tr.noPreviewTitle);
    hmbPatchPickerLabel(body, descriptor.tool ? (stateValue?.language === "en" ? "Drag one video card from the right into this tool." : "오른쪽의 영상 카드를 한 개씩 이 도구에 드래그하세요.") : tr.noPreviewBody);
  }
  const isPlaying = descriptor.kind === "video"
    && !!video
    && (
      hmbVideoPickerPlaybackIntentMatches(container, video, descriptor.videoUid)
      || (!video.paused && !video.ended)
    );
  for (const button of container.querySelectorAll?.("[data-play-video-uid]") || []) {
    const active = descriptor.kind === "video"
      && clean(button.getAttribute?.("data-play-video-uid")) === (
        container.__hmbPickerToolsPreview?.source_preview
          ? clean(container.__hmbPickerToolsPreview.asset?.video_uid) : descriptor.videoUid
      )
      && isPlaying;
    hmbPatchPickerAttribute(button, "aria-pressed", String(active));
    button.closest?.(".video-asset-thumb")?.classList?.toggle?.("is-playing", active);
  }
  const viewportLabel = container.querySelector?.(".viewport-title small");
  if (viewportLabel) hmbPatchPickerLabel(viewportLabel, `(${descriptor.kind === "snapshot" ? hmbSnapshotViewportLabel(hmbSnapshotHistory(stateValue).find((item) => clean(item.snapshot_uid) === descriptor.uid), tr) : (tr.preview || "Video")})`);
  container.__hmbPickerToolsController?.refresh?.(stateValue, { mediaOnly: true });
  return descriptor.kind === "video" ? video : descriptor.kind === "snapshot" ? snapshot : empty;
}

export function hmbVideoPickerMediaFrameContext(stateValue, container = null) {
  return hmbVideoPickerMediaFrameContextNormalized(normalize(stateValue), container);
}

function hmbVideoPickerMediaFrameContextNormalized(state, container) {
  const toolPreview = hmbPickerToolsOverride(state, container);
  if (toolPreview?.empty) return { state, video: null, previewUid: "", slot: 1, metadata: normalizeVideoFrameMetadata({}), start: 0, end: 0, fps: 24, hasRange: false };
  if (toolPreview) {
    const asset = toolPreview.asset || {};
    const metadata = normalizeVideoFrameMetadata(asset.frame_metadata || asset);
    const media = container?.querySelector?.("#picker-video");
    const fps = Number(metadata.fps || asset.frame_rate || asset.source_fps || 24);
    const start = Number(metadata.start_frame || 0);
    const duration = Number(media?.duration || asset.duration || 0);
    const frames = Number(metadata.frame_count) || (Number.isFinite(duration) ? Math.round(duration * fps) : 0);
    const end = Math.max(start, start + frames - 1);
    return { state, video: asset, previewUid: toolPreview.uid, slot: 1, metadata, start, end, fps, hasRange: frames > 0 };
  }
  const video = previewVideo(state);
  const selected = hmbSelectedVideoAssets(state);
  const previewUid = clean(video?.video_uid || state.preview_video_uid || state.selected_video_uid);
  const previewOrder = selected.findIndex((item) => clean(item.video_uid) === previewUid) + 1;
  const slot = previewOrder > 0
    ? previewOrder
    : clamp(state.selected_video_slot || 1, 1, Math.max(1, selected.length));
  const metadata = selectedFrameMetadata(state, video, slot);
  const rawStart = Number(metadata.start_frame);
  const start = Number.isFinite(rawStart) ? Math.round(rawStart) : 0;
  const rawEnd = Number(metadata.end_frame);
  const end = Number.isFinite(rawEnd) && rawEnd >= start ? Math.round(rawEnd) : start;
  const fps = Math.max(0.000001, Number(metadata.fps || state.source_fps || video?.source_fps || 24));
  const hasRange = Number(metadata.frame_count || 0) > 0 && end >= start;
  return { state, video, previewUid, slot, metadata, start, end, fps, hasRange };
}

export function hmbCreateVideoPickerMediaController(container, options = {}) {
  if (!container || typeof container.querySelector !== "function") {
    return {
      refresh() { return null; },
      seek() { return false; },
      pause() { return false; },
      togglePlayback() { return false; },
      currentVideo() { return null; },
      context() { return hmbVideoPickerMediaFrameContext({}); },
      cleanup() {},
    };
  }
  const initialState = typeof options.currentState === "function" ? options.currentState() : options.state;
  let liveState = normalize(initialState);
  let boundVideo = null;
  let boundListeners = [];
  let disposed = false;

  const text = () => {
    if (typeof options.text === "function") return options.text(liveState) || TEXT.en;
    return TEXT[liveState.language] || TEXT.ko;
  };
  const context = () => hmbVideoPickerMediaFrameContextNormalized(liveState, container);
  const descriptor = () => hmbVideoPickerPreviewDescriptorNormalized(liveState, container);
  const currentVideo = () => container.querySelector?.("#picker-video") || null;
  const ownsExpandedMedia = (media) => (
    !disposed
    && container.__hmbVideoPickerExpanded === true
    && !!media
    && media === currentVideo()
  );
  const removeBoundListeners = () => {
    stopFrameClock();
    if (boundVideo) {
      boundListeners.forEach(([eventName, handler]) => {
        boundVideo.removeEventListener?.(eventName, handler);
      });
    }
    boundListeners = [];
    boundVideo = null;
  };
  const requestedFrame = (frameContext = context()) => Math.round(clamp(
    Number(container.__hmbViewportFrame ?? frameContext.state.preview_frame ?? frameContext.start),
    frameContext.start,
    frameContext.end,
  ));
  // Chromium can truncate a frame boundary to the preceding microsecond.
  // Nudge only frame-derived seeks, never zero or a stored playback cursor.
  const frameSeekTime = (media, { start, fps }, frame) => {
    const time = Math.max(0, (frame - start) / fps);
    if (time === 0) return 0;
    const duration = Number(media.duration);
    const limit = Number.isFinite(duration) && duration > 0 ? duration : Infinity;
    const target = Math.min(time, limit);
    return target + Math.min(0.0001, 0.1 / fps, (limit - target) / 2);
  };
  // Keep the existing text nodes so playback ticks do not trigger the
  // editor's subtree observers and restyle every panel on the canvas.
  const setFrameReadout = (element, text) => {
    if (!element) return;
    const child = element.firstChild;
    if (child?.nodeType === 3 && child === element.lastChild) {
      if (child.data !== text) child.data = text;
    } else if (element.textContent !== text) {
      element.textContent = text;
    }
  };
  const showFrame = (frameContext, value) => {
    const frame = Math.round(clamp(value, frameContext.start, frameContext.end));
    container.__hmbViewportFrame = frame;
    const seek = container.querySelector?.("#video-seek");
    const frameInput = container.querySelector?.("#video-frame-number");
    const number = String(frame);
    if (seek && seek.value !== number) seek.value = number;
    if (frameInput && frameInput.ownerDocument?.activeElement !== frameInput && frameInput.value !== number) {
      frameInput.value = number;
    }
    const frameInfo = container.querySelector?.("#frame-info-frame");
    const timeInfo = container.querySelector?.("#frame-info-time");
    setFrameReadout(frameInfo, `${frame} / ${frameContext.end}`);
    setFrameReadout(timeInfo, formatFrameTimecode(frame, frameContext.start, frameContext.fps));
    return frame;
  };
  const updateFrameUi = (explicitFrame = null) => {
    const frameContext = context();
    const media = currentVideo();
    if (explicitFrame != null && Number.isFinite(Number(explicitFrame))) {
      return showFrame(frameContext, Number(explicitFrame));
    }
    return showFrame(frameContext, media && descriptor().kind === "video"
      ? frameContext.start + (Number(media.__hmbPickerPlaybackCursor?.pending ?? media.currentTime ?? 0) * frameContext.fps)
      : requestedFrame(frameContext));
  };
  // Only the expanded player owns a frame callback. Keep the selected range
  // for this run so a paint never has to normalize the whole shot list.
  let frameClock = null;
  const stopFrameClock = () => {
    const old = frameClock;
    frameClock = null;
    if (old?.id != null) old.media.cancelVideoFrameCallback?.(old.id);
  };
  const startFrameClock = (media) => {
    if (frameClock || !media || media !== boundVideo || !ownsExpandedMedia(media)
      || media.paused || media.ended || media.hidden || media.seeking
      || typeof media.requestVideoFrameCallback !== "function") return;
    const preview = descriptor();
    const source = media.getAttribute?.("src") || media.src;
    if (preview.kind !== "video" || !source || (preview.url && preview.url !== source)) return;
    const range = context();
    if (!range.hasRange) return;
    const clock = { media, id: null };
    frameClock = clock;
    const tick = (_now, info) => {
      if (frameClock !== clock) return;
      clock.id = null;
      if (!ownsExpandedMedia(media) || media.paused || media.ended || media.hidden
        || media.seeking || (media.getAttribute?.("src") || media.src) !== source) {
        stopFrameClock();
        return;
      }
      if (Number.isFinite(info?.mediaTime)) {
        showFrame(range, range.start + info.mediaTime * range.fps);
      } else {
        stopFrameClock();
        return;
      }
      queue();
    };
    const queue = () => {
      try {
        clock.id = media.requestVideoFrameCallback(tick);
      } catch {
        // Older embedded players still send timeupdate.
        stopFrameClock();
      }
    };
    queue();
  };
  const updatePlayUi = () => {
    // Compact and expanded retain the same Loader cards, but only the mounted
    // playback surface may update their play glyphs. A detached viewport must
    // never overwrite a compact card player's immediate state.
    if (container.__hmbVideoPickerExpanded !== true) return false;
    const media = currentVideo();
    const preview = descriptor();
    const requested = preview.kind === "video"
      && !!preview.videoUid
      && hmbVideoPickerRequestedPlaybackUid(container) === preview.videoUid;
    const playing = preview.kind === "video"
      && !!media
      && !media.hidden
      && (requested || (!media.paused && !media.ended));
    const tr = text();
    const playToggle = container.querySelector?.("#video-play-toggle");
    if (playToggle) {
      const label = playing ? (tr.pauseVideo || "Pause") : (tr.playVideo || "Play");
      hmbPatchPickerLabel(playToggle, playing ? "Ⅱ" : "▶");
      if (playToggle.title !== label) playToggle.title = label;
      hmbPatchPickerAttribute(playToggle, "aria-label", label);
      hmbPatchPickerAttribute(playToggle, "aria-pressed", String(playing));
    }
    hmbSyncVideoPickerPlayButtonState(container, preview.videoUid, playing, tr);
    return playing;
  };
  const bindCurrentVideo = () => {
    if (container.__hmbVideoPickerExpanded !== true) {
      removeBoundListeners();
      return null;
    }
    const media = currentVideo();
    if (media === boundVideo) return media;
    removeBoundListeners();
    if (!media || disposed) return media;
    boundVideo = media;
    // Natural completion must restore every card and transport control to ▶.
    media.loop = false;
    const listen = (eventName, handler) => {
      media.addEventListener?.(eventName, handler);
      boundListeners.push([eventName, handler]);
    };
    listen("loadedmetadata", () => {
      if (!ownsExpandedMedia(media) || media.readyState < 1) return;
      const preview = descriptor();
      if (preview.kind !== "video" || preview.url !== clean(media.getAttribute?.("src") || media.src)) return;
      hmbClearPickerPreviewLoadFailure(container);
      const frameContext = context();
      const frame = requestedFrame(frameContext);
      hmbBindPickerPlaybackPosition(container, media, liveState, preview.videoUid, preview.url,
        frameSeekTime(media, frameContext, frame));
      updateFrameUi();
      updatePlayUi();
    });
    for (const eventName of ["loadeddata", "canplay"]) listen(eventName, () => {
      if (media !== currentVideo()) return;
      if (media.readyState >= 2 && !media.seeking) media.removeAttribute?.("poster");
      if (media.paused) hmbWarmPickerNextPoster(container, liveState, media);
      hmbClearPickerPreviewLoadFailure(container);
    });
    listen("timeupdate", () => {
      if (!ownsExpandedMedia(media) || (frameClock && !media.paused && !media.ended)) return;
      updateFrameUi();
    });
    listen("seeking", stopFrameClock);
    listen("emptied", stopFrameClock);
    listen("seeked", () => {
      if (!ownsExpandedMedia(media)) return;
      if (media.readyState >= 2) media.removeAttribute?.("poster");
      updateFrameUi();
      startFrameClock(media);
    });
    listen("playing", () => startFrameClock(media));
    listen("play", () => {
      if (!ownsExpandedMedia(media)) return;
      hmbClearPickerPreviewLoadFailure(container);
      const preview = descriptor();
      if (
        preview.kind !== "video"
        || !hmbVideoPickerPlaybackIntentMatches(container, media, preview.videoUid)
      ) {
        hmbPauseVideoPickerWithDebt(media);
        return;
      }
      hmbConfirmVideoPickerPlaybackStarted(container, media, preview.videoUid);
      hmbClearPickerNextPoster(container);
      startFrameClock(media);
      updatePlayUi();
    });
    listen("error", () => {
      if (media !== currentVideo()) return;
      const preview = descriptor();
      const expectedSource = clean(preview.url);
      const attributeSource = clean(media.getAttribute?.("src") || media.src);
      const resolvedSource = clean(media.currentSrc);
      const sourceMatches = !!expectedSource && (
        expectedSource === attributeSource
        || expectedSource === resolvedSource
      );
      if (preview.kind !== "video" || !sourceMatches) return;
      media.removeAttribute?.("poster");
      stopFrameClock();
      hmbClearVideoPickerSourceSwapPauseMarker(media);
      hmbCancelVideoPickerPlaybackIntent(container, media);
      updatePlayUi();
      options.onPlaybackError?.(
        media.error || new Error("The selected video could not be decoded."),
        "Viewport media loading",
        media,
        { uid: preview.videoUid, url: preview.url, mediaError: true },
      );
    });
    listen("pause", () => {
      if (media.paused && ownsExpandedMedia(media)) {
        stopFrameClock();
        if (!media.seeking) updateFrameUi();
        hmbWarmPickerNextPoster(container, liveState, media);
      }
      if (hmbConsumeVideoPickerPauseDebt(media)) {
        if (ownsExpandedMedia(media)) updatePlayUi();
        return;
      }
      if (!ownsExpandedMedia(media)) return;
      const preview = descriptor();
      if (
        preview.kind === "video"
        && hmbVideoPickerPlaybackIntentMatches(container, media, preview.videoUid)
      ) {
        // Exactly one pause may belong to the previous source on this reused
        // element. Ignore that queued event; every other pause is authoritative.
        if (hmbConsumeVideoPickerSourceSwapPause(container, media, preview.videoUid)) {
          updatePlayUi();
          return;
        }
        hmbCancelVideoPickerPlaybackIntent(container, media);
      }
      if (hmbVideoPickerPlaybackIntent(container)?.media === media) {
        hmbCancelVideoPickerPlaybackIntent(container, media);
      }
      updatePlayUi();
    });
    listen("ended", () => {
      if (!ownsExpandedMedia(media)) return;
      stopFrameClock();
      updateFrameUi();
      hmbClearVideoPickerSourceSwapPauseMarker(media);
      hmbCancelVideoPickerPlaybackIntent(container, media);
      updatePlayUi();
    });
    return media;
  };
  const refresh = (stateValue = undefined) => {
    if (disposed) return null;
    const previousShot = liveState.active_picker_shot_uuid;
    const previousRuntime = liveState.runtime_instance_id;
    const previousDescriptor = descriptor();
    if (stateValue !== undefined) {
      if (stateValue !== liveState) liveState = normalize(stateValue);
    } else if (typeof options.currentState === "function") liveState = normalize(options.currentState());
    const frameContext = context();
    const nextDescriptor = descriptor();
    stopFrameClock();
    if (container.__hmbVideoPickerExpanded !== true) {
      hmbClearPickerNextPoster(container);
      removeBoundListeners();
      return frameContext;
    }
    const requestedUid = hmbVideoPickerRequestedPlaybackUid(container);
    if (requestedUid && requestedUid !== clean(nextDescriptor.videoUid)) {
      hmbCancelVideoPickerPlaybackIntent(container);
    }
    const shotChanged = previousShot !== liveState.active_picker_shot_uuid
      || (!!previousRuntime && !!liveState.runtime_instance_id && previousRuntime !== liveState.runtime_instance_id);
    const previewIdentityChanged = (
      shotChanged || previousDescriptor.videoUid !== nextDescriptor.videoUid
      || previousDescriptor.kind !== nextDescriptor.kind
      || previousDescriptor.url !== nextDescriptor.url
    );
    if (previewIdentityChanged) {
      container.__hmbViewportFrame = Math.round(clamp(
        Number(nextDescriptor.kind === "snapshot"
          ? frameContext.state.snapshot_frame : (frameContext.state.preview_frame ?? frameContext.start)),
        frameContext.start,
        frameContext.end,
      ));
    }
    const media = bindCurrentVideo();
    const usableVideo = nextDescriptor.kind === "video"
      && !!media
      && !media.hidden
      && !!clean(media.getAttribute?.("src") || media.src);
    if (usableVideo) {
      // An authored Shot frame belongs to its selected preview. A new card
      // within the same Shot starts at zero until it has a cursor of its own.
      const initialTime = previewIdentityChanged && !shotChanged
        ? 0 : frameSeekTime(media, frameContext, requestedFrame(frameContext));
      const retainedTime = !previewIdentityChanged && media.readyState >= 1 && media.currentTime > 0
        && !media.__hmbPickerPlaybackCursor
        ? media.currentTime : initialTime;
      hmbBindPickerPlaybackPosition(container, media, liveState,
        nextDescriptor.videoUid, nextDescriptor.url, retainedTime);
    } else hmbRememberPickerPlaybackPosition(media);
    const seek = container.querySelector?.("#video-seek");
    const frameInput = container.querySelector?.("#video-frame-number");
    for (const control of [seek, frameInput]) {
      if (!control) continue;
      hmbPatchPickerProperty(control, "min", String(frameContext.start));
      hmbPatchPickerProperty(control, "max", String(frameContext.end));
      hmbPatchPickerProperty(control, "disabled", !usableVideo || !frameContext.hasRange);
      hmbPatchPickerAttribute(control, "aria-disabled", control.disabled ? "true" : "false");
    }
    const playToggle = container.querySelector?.("#video-play-toggle");
    if (playToggle) {
      hmbPatchPickerProperty(playToggle, "disabled", !usableVideo);
      hmbPatchPickerAttribute(playToggle, "aria-disabled", playToggle.disabled ? "true" : "false");
    }
    const snapshotCount = hmbSnapshotHistory(frameContext.state).length;
    for (const selector of ["#snapshot-prev", "#snapshot-next"]) {
      const button = container.querySelector?.(selector);
      hmbPatchPickerProperty(button, "disabled", snapshotCount < 1);
    }
    const fpsInfo = container.querySelector?.("#frame-info-fps");
    if (fpsInfo) hmbPatchPickerLabel(fpsInfo, Number.isInteger(frameContext.fps)
      ? String(frameContext.fps)
      : frameContext.fps.toFixed(3).replace(/0+$/, "").replace(/\.$/, ""));
    hmbPatchPickerOutputLength(container, frameContext.state);
    if (usableVideo && clean(media.getAttribute?.("src") || media.src) === nextDescriptor.url) {
      const time = media.__hmbPickerPlaybackCursor?.pending ?? media.currentTime ?? 0;
      showFrame(frameContext, frameContext.start + time * frameContext.fps);
    } else showFrame(frameContext, requestedFrame(frameContext));
    if (usableVideo) startFrameClock(media);
    hmbWarmPickerNextPoster(container, liveState, usableVideo ? media : null);
    updatePlayUi();
    return frameContext;
  };
  const seek = (requested) => {
    const frameContext = context();
    const media = bindCurrentVideo();
    if (!media || descriptor().kind !== "video" || !frameContext.hasRange) return false;
    stopFrameClock();
    const frame = Math.round(clamp(Number(requested), frameContext.start, frameContext.end));
    container.__hmbViewportFrame = frame;
    const time = frameSeekTime(media, frameContext, frame);
    const cursor = media.__hmbPickerPlaybackCursor;
    if (cursor?.pending != null) cursor.pending = time;
    media.currentTime = time;
    updateFrameUi(frame);
    return true;
  };
  const pause = () => {
    const media = currentVideo();
    if (!ownsExpandedMedia(media)) return false;
    const wasPlaying = !media.paused && !media.ended;
    hmbCancelVideoPickerPendingPreviewStart(container, { preserveSourceProbe: true });
    hmbCancelVideoPickerPlaybackIntent(container, media);
    if (wasPlaying) hmbRecordVideoPickerPauseDebt(media);
    media.pause?.();
    updatePlayUi();
    return true;
  };
  const togglePlayback = () => {
    const media = bindCurrentVideo();
    const preview = descriptor();
    if (!media || preview.kind !== "video" || media.hidden) return false;
    const pendingRequested = clean(container.__hmbAutoplayVideoUid) === clean(preview.videoUid)
      && !!container.__hmbPickerPreviewRequestToken;
    hmbCancelVideoPickerPendingPreviewStart(container, { preserveSourceProbe: true });
    const requested = pendingRequested
      || hmbVideoPickerRequestedPlaybackUid(container) === clean(preview.videoUid);
    if (requested || (!media.paused && !media.ended)) {
      const wasPlaying = !media.paused && !media.ended;
      hmbCancelVideoPickerPlaybackIntent(container, media);
      if (wasPlaying) hmbRecordVideoPickerPauseDebt(media);
      media.pause?.();
      updatePlayUi();
      return true;
    }
    const expectedSource = clean(preview.url);
    const mediaSource = clean(media.getAttribute?.("src") || media.src);
    if (expectedSource && mediaSource !== expectedSource) {
      // The user may press Play again while the selected Loader card's source
      // is still probing. Re-arm autoplay for that exact source; never replay
      // the previous card merely because its retained frame is still visible.
      container.__hmbAutoplayVideoUid = clean(preview.videoUid);
      container.__hmbForceVideoPreviewUid = clean(preview.videoUid);
      hmbSetVideoPickerPlaybackRequest(container, preview.videoUid, true);
      const requestToken = container.__hmbPickerPreviewRequestToken;
      const matchingRequest = !!requestToken
        && clean(requestToken.uid) === clean(preview.videoUid)
        && clean(requestToken.url) === expectedSource
        && clean(media.__hmbPendingPickerVideoSource) === expectedSource
        && (
          typeof media.__hmbPickerCancelProbe === "function"
          || typeof media.__hmbPickerResumeProbe === "function"
          || !!media.__hmbPendingPickerVideoOwner
        );
      if (!matchingRequest) options.onEnsureSource?.(preview);
      updatePlayUi();
      return true;
    }
    const inheritedPauseDebt = Math.max(
      0,
      Number(hmbVideoPickerSourceSwapPauseMarker(media)?.pauseDebt || 0),
    );
    if (inheritedPauseDebt > 0) hmbClearVideoPickerSourceSwapPauseMarker(media);
    const intent = hmbBeginVideoPickerPlaybackIntent(
      container,
      media,
      preview.videoUid,
      "viewport",
      { ignoreNextPause: inheritedPauseDebt },
    );
    updatePlayUi();
    const playResult = media.play?.();
    if (playResult && typeof playResult.catch === "function") {
      playResult.catch((error) => {
        if (!hmbVideoPickerPlaybackIntentMatches(container, media, intent)) return;
        hmbCancelVideoPickerPlaybackIntent(container, media);
        updatePlayUi();
        options.onPlaybackError?.(
          error,
          "Viewport playback",
          media,
          { uid: preview.videoUid, url: preview.url },
        );
      });
    }
    return true;
  };
  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    hmbCancelVideoPickerPlaybackIntent(container);
    hmbRememberPickerPlaybackPosition(boundVideo);
    hmbClearPickerNextPoster(container);
    removeBoundListeners();
  };
  refresh(liveState);
  return { refresh, seek, pause, togglePlayback, currentVideo, context, cleanup };
}


export function hmbInstallPickerInteractionIsolation(container, cleanupList) {
  if (!container || typeof container.querySelectorAll !== "function" || !Array.isArray(cleanupList)) return;
  const clip = container.querySelector?.(".hmbvp-clip");
  const picker = container.querySelector?.(".hmbvp");
  // The clip keeps `nodrag` so a drag over the widget pans Griptape instead of
  // relocating the node. Broad `nopan` / `nowheel` guards must not survive a
  // remount: open-hand background areas should use Griptape's native
  // grab-to-pan and wheel-to-zoom behavior.
  container.classList?.remove("nodrag", "nopan");
  clip?.classList?.remove("nopan", "nowheel");
  clip?.classList?.add("nodrag");
  picker?.classList?.remove("nodrag", "nopan", "nowheel");
  [
    ".camera-menu",
    ".snapshot-toolbar",
    ".right-stack",
    ".side-section > .section-body",
    ".activity-body"
  ].forEach((selector) => {
    container.querySelectorAll(selector).forEach((element) => {
      element?.classList?.remove("nopan", "nowheel");
    });
  });
  const interactionSelectors = [
    "#picker-snapshot-image",
    "input",
    "textarea",
    "select",
    "button",
    "label",
    "summary",
    "[role='button']",
    "[contenteditable='true']",
    "[data-group-path]",
    "[data-video-uid]",
    "[data-resize-section]"
  ];
  const interactionSelector = interactionSelectors.join(",");
  // Classes preserve React Flow's native nodrag/nopan/nowheel contract, while
  // four delegated listeners replace four listeners on every row/control.
  // This keeps a 1,000-row Outliner at O(1) event-listener installation cost.
  container.querySelectorAll(interactionSelector).forEach((element) => {
    if (!element.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) element.classList?.add("nodrag", "nopan");
  });
  hmbInstallVideoPickerNativeHeader(container)?.sync(false);
  const stopDelegatedInteraction = (event) => {
    if (event.button === 1) return;
    if (event?.target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return;
    let interaction = null;
    try { interaction = event?.target?.closest?.(interactionSelector) || null; } catch (_error) {}
    if (!interaction) return;
    if (typeof container.contains === "function" && !container.contains(interaction)) return;
    event.stopPropagation?.();
  };
  const scrollCardStrip = event => {
    const strip = event.target?.closest?.(".compact-shot-assets,.video-assets-body,.picker-shot-tabs");
    if (!strip || !event.deltaY || event.deltaX || event.ctrlKey || strip.scrollWidth <= strip.clientWidth
        || strip.scrollHeight > strip.clientHeight + 1) return;
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? strip.clientWidth : 1;
    strip.scrollLeft += event.deltaY * unit;
    event.preventDefault();
    event.stopPropagation();
  };
  container.addEventListener?.("wheel", scrollCardStrip, {passive:false});
  const delegatedEvents = ["pointerdown", "mousedown", "click", "dblclick"];
  delegatedEvents.forEach((eventName) => {
    container.addEventListener?.(eventName, stopDelegatedInteraction);
  });
  const stopNodeDeleteShortcut = (event) => {
    if (event?.target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return;
    if (["Backspace", "Delete"].includes(event?.key)) event.stopPropagation?.();
  };
  const stopSelectedNodeDeleteShortcut = (event) => hmbGuardSelectedNodeKeyboardDelete(container, event);
  container.addEventListener?.("keydown", stopNodeDeleteShortcut);
  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("keydown", stopSelectedNodeDeleteShortcut, true);
  }
  cleanupList.push(() => {
    container.removeEventListener?.("wheel", scrollCardStrip);
    delegatedEvents.forEach((eventName) => {
      container.removeEventListener?.(eventName, stopDelegatedInteraction);
    });
    container.removeEventListener?.("keydown", stopNodeDeleteShortcut);
    if (typeof window !== "undefined" && typeof window.removeEventListener === "function") {
      window.removeEventListener("keydown", stopSelectedNodeDeleteShortcut, true);
    }
  });
}


function hmbMorphNodeKey(node) {
  if (!node || node.nodeType !== 1) return "";
  for (const name of ["identity", "actions"]) if (node.hasAttribute?.(`data-hmb-native-${name}`)) return `native:${name}`;
  const id = clean(node.getAttribute?.("id"));
  if (id) return `id:${id}`;
  for (const name of [
    "data-group-path",
    "data-camera-path",
    "data-video-uid",
    "data-play-video-uid",
    "data-color",
    "data-outliner-spacer",
    "data-section-key",
    "data-resize-section",
  ]) {
    const value = clean(node.getAttribute?.(name));
    if (value) return `${name}:${value}`;
  }
  return "";
}

function hmbMorphNodesCompatible(current, desired) {
  if (!current || !desired || current.nodeType !== desired.nodeType) return false;
  if (current.nodeType !== 1) return true;
  if (String(current.tagName || "") !== String(desired.tagName || "")) return false;
  const currentKey = hmbMorphNodeKey(current);
  const desiredKey = hmbMorphNodeKey(desired);
  return !currentKey && !desiredKey ? true : currentKey === desiredKey;
}

export function hmbSyncPickerElementAttributes(current, desired) {
  const desiredNames = new Set(Array.from(desired.attributes || []).map((attribute) => attribute.name));
  for (const attribute of Array.from(current.attributes || [])) {
    if (!desiredNames.has(attribute.name)) current.removeAttribute?.(attribute.name);
  }
  for (const attribute of Array.from(desired.attributes || [])) {
    if (clean(current.getAttribute?.("id")) === "picker-video" && attribute.name === "src") {
      const currentSource = clean(current.getAttribute?.("src"));
      const desiredSource = clean(attribute.value);
      if (currentSource && currentSource !== desiredSource) {
        current.__hmbPendingPickerVideoSource = desiredSource;
        delete current.__hmbPendingPickerVideoOwner;
        continue;
      }
      // A rapid A -> B -> A selection can leave B in this expando while the
      // retained video already shows A. Matching desired/current source owns
      // the cancellation and must prevent the stale B probe from re-staging.
      delete current.__hmbPendingPickerVideoSource;
      delete current.__hmbPendingPickerVideoOwner;
    }
    if (current.getAttribute?.(attribute.name) !== attribute.value) {
      current.setAttribute?.(attribute.name, attribute.value);
    }
  }

  const tagName = String(current.tagName || "").toLowerCase();
  const inputType = clean(current.getAttribute?.("type")).toLowerCase();
  const focused = document?.activeElement === current;
  const textEditing = focused && (
    tagName === "textarea"
    || tagName === "select"
    || (tagName === "input" && inputType !== "checkbox" && inputType !== "radio" && inputType !== "file")
  );
  if ("disabled" in current) current.disabled = !!desired.disabled;
  if ("checked" in current) current.checked = !!desired.checked;
  if ("selected" in current) current.selected = !!desired.selected;
  if ("value" in current && inputType !== "file" && !textEditing) {
    try { current.value = desired.value; } catch (_error) {}
  }
}

function hmbMorphPickerNode(current, desired) {
  if (!hmbMorphNodesCompatible(current, desired)) return desired.cloneNode(true);
  if (current.nodeType === 3 || current.nodeType === 8) {
    if (current.nodeValue !== desired.nodeValue) current.nodeValue = desired.nodeValue;
    return current;
  }
  if (current.matches?.("[data-hmb-native-identity],[data-hmb-native-actions]")
    && desired.matches?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return current;
  hmbSyncPickerElementAttributes(current, desired);
  hmbMorphPickerChildren(current, desired);
  return current;
}

function hmbMorphPickerChildren(currentParent, desiredParent) {
  const desiredChildren = Array.from(desiredParent.childNodes || []);
  for (let index = 0; index < desiredChildren.length; index += 1) {
    const desired = desiredChildren[index];
    let current = currentParent.childNodes?.[index] || null;
    if (!hmbMorphNodesCompatible(current, desired)) {
      const desiredKey = hmbMorphNodeKey(desired);
      if (desiredKey) {
        current = Array.from(currentParent.childNodes || [])
          .slice(index + 1)
          .find((candidate) => hmbMorphNodesCompatible(candidate, desired)) || null;
      } else {
        current = null;
      }
      if (current) {
        currentParent.insertBefore(current, currentParent.childNodes?.[index] || null);
      } else {
        currentParent.insertBefore(desired.cloneNode(true), currentParent.childNodes?.[index] || null);
        current = currentParent.childNodes?.[index] || null;
      }
    }
    const morphed = hmbMorphPickerNode(current, desired);
    if (morphed !== current) currentParent.replaceChild(morphed, current);
  }
  while ((currentParent.childNodes?.length || 0) > desiredChildren.length) {
    currentParent.removeChild(currentParent.lastChild);
  }
}

function hmbMarkPickerDynamicControls(root) {
  if (!root?.querySelectorAll) return;
  for (const element of root.querySelectorAll(
    "button, input, select, textarea, [role='button'], [role='treeitem']",
  )) {
    element.classList?.add?.("nodrag", "nopan");
  }
}

function hmbPickerOutlinerStructureKey(state, locked = false) {
  return JSON.stringify([state.outliner_nodes, state.outliner_expanded, state.outliner_search,
    state.slot_visibility, state.smooth_preview_overrides, state.scene_engine, state.depth_settings, state.marker_catalog_version, locked, state.language]);
}

export function hmbRenderPickerOutlinerLocal(container, state, tr, locked = false, options = {}) {
  const scroll = container?.querySelector?.(".outliner-scroll");
  const ownerDocument = scroll?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!scroll || !ownerDocument?.createElement) return false;
  const activeElement = ownerDocument.activeElement;
  const activePath = scroll.contains?.(activeElement)
    ? clean(activeElement?.closest?.("[data-group-path]")?.getAttribute?.("data-group-path"))
    : "";
  const restoreFocusPath = clean(options.focusPath || activePath);
  const layout = options.layout?.outline?.element === scroll ? options.layout.outline : null;
  const scrollTop = layout?.top ?? Number(scroll.scrollTop || 0);
  const scrollLeft = layout?.left ?? Number(scroll.scrollLeft || 0);
  const template = ownerDocument.createElement("template");
  template.innerHTML = outlinerHtml(state, selectedBindings(state, 1), tr, locked, {
    scrollTop,
    viewportHeight: layout?.height ?? Number(scroll.clientHeight || 0),
    forcePath: clean(options.forcePath || restoreFocusPath),
  });
  if (!template.content) return false;
  if (options.replaceRows) {
    scroll.replaceChildren(template.content);
  } else {
    hmbMorphPickerChildren(scroll, template.content);
  }
  const restoreScroll = () => {
    scroll.scrollTop = scrollTop;
    scroll.scrollLeft = scrollLeft;
  };
  if (layout && !restoreFocusPath) options.layout.restore.push(restoreScroll);
  else restoreScroll();
  hmbMarkPickerDynamicControls(scroll);
  if (restoreFocusPath) {
    Array.from(scroll.querySelectorAll?.("[data-group-path]") || [])
      .find((row) => clean(row.getAttribute?.("data-group-path")) === restoreFocusPath)
      ?.focus?.({ preventScroll: true });
  }
  container.__hmbPickerOutlinerPatchKey = hmbPickerOutlinerStructureKey(state, locked);
  return true;
}

export function hmbPatchPickerOutlinerFeedback(container, state, locked = false) {
  const scroll = container?.querySelector?.(".outliner-scroll");
  if (!scroll?.querySelector?.(".outliner-list")) return false;
  const selected = new Set(state.selected_outliner_paths || []);
  const colors = new Map((state.slot_assignments?.find(item => Number(item.video_slot) === 1)?.bindings || [])
    .map(item => [clean(item.full_dag_path || item.subject_root), clean(item.color)]));
  const selectedHasColor = [...selected].some(path => colors.has(path));
  const setAttribute = (element, name, value) => {
    if (element?.getAttribute?.(name) !== value) element?.setAttribute?.(name, value);
  };
  for (const row of scroll.querySelectorAll?.("[data-group-path]") || []) {
    const path = clean(row.getAttribute("data-group-path"));
    const active = selected.has(path);
    row.classList.toggle("selected", active);
    setAttribute(row, "aria-selected", String(active));
    setAttribute(row, "tabindex", active ? "0" : "-1");
    const color = colors.get(path) || "";
    let chip = row.querySelector(".assigned-chip");
    if (color) {
      if (!chip) {
        chip = row.ownerDocument.createElement("span");
        chip.className = "assigned-chip";
        row.insertBefore(chip, row.querySelector("[data-visibility-path]"));
      }
      setAttribute(chip, "title", color);
      setAttribute(chip, "style", hmbPickerColorStyle(color, state.marker_catalog));
    } else chip?.remove?.();
    const clearButton = row.querySelector("[data-clear-color-path]");
    if (clearButton) {
      const canClearColor = !!color || (active && selectedHasColor);
      setAttribute(clearButton, "data-has-assigned-color", String(canClearColor));
      setAttribute(clearButton, "aria-disabled", String(locked || !canClearColor));
      if (clearButton.disabled !== (locked || !canClearColor)) clearButton.disabled = locked || !canClearColor;
    }
  }
  // No tree morph, focus restoration or scroll writes on selection/color input.
  return true;
}

export function hmbApplyPickerPaletteSelectionToDom(container, state, locked = false) {
  const selectedNode = hmbPickerSelectedOutlinerNode(state);
  const label = container?.querySelector?.("[data-selected-marker-label]");
  if (label) {
    const text = hmbPickerMarkerLabel(state.selected_color, state.language, state.marker_catalog);
    if (label.textContent !== text) label.textContent = text;
  }
  const color = clean(state?.selected_color);
  const disabled = locked || !selectedNode;
  for (const button of container?.querySelectorAll?.("[data-color]") || []) {
    const active = clean(button.getAttribute?.("data-color")) === color;
    if (button.getAttribute?.("aria-pressed") !== String(active)) button.setAttribute?.("aria-pressed", String(active));
    if (button.classList?.contains?.("active") !== active) {
      if (active) button.classList?.add?.("active");
      else button.classList?.remove?.("active");
    }
    if (button.disabled !== disabled) button.disabled = disabled;
  }
}

export function hmbApplyPickerCameraSelectionToDom(container, state) {
  const selectedPath = clean(state?.selected_camera);
  let selectedButton = null;
  for (const button of container?.querySelectorAll?.("[data-camera-path]") || []) {
    const active = clean(button.getAttribute?.("data-camera-path")) === selectedPath;
    if (active) {
      button.classList?.add?.("active");
      selectedButton = button;
    } else {
      button.classList?.remove?.("active");
    }
  }
  const selectedCamera = (Array.isArray(state?.cameras) ? state.cameras : [])
    .find((camera) => clean(camera?.full_path) === selectedPath);
  const label = clean(selectedButton?.querySelector?.("b")?.textContent)
    || clean(selectedCamera?.name)
    || clean(selectedCamera?.full_path);
  const summary = container?.querySelector?.(".camera-dropdown summary b");
  if (summary && label) summary.textContent = label;
  const details = container?.querySelector?.(".camera-dropdown");
  if (details && "open" in details) details.open = false;
  return !!selectedButton;
}

export function hmbApplyPickerResolutionToDom(container, width, height) {
  const select = container?.querySelector?.("#playblast-resolution");
  if (!select) return false;
  const dimensions = hmbPlayblastDimensions(width, height);
  if (!dimensions) return false;
  const requested = dimensions.join("x");
  const preset = HMB_PLAYBLAST_RESOLUTIONS.some((item) => item.value === requested);
  const custom = container?.querySelector?.("#playblast-custom-resolution");
  if (custom && custom.ownerDocument?.activeElement !== custom) custom.value = dimensions.join("×");
  if (custom) custom.hidden = preset;
  select.value = preset ? requested : "custom";
  return true;
}

export function hmbSetPickerVisibilityBusy(container, busy) {
  for (const button of container?.querySelectorAll?.("[data-smooth-path]") || []) {
    if (button.disabled !== !!busy) button.disabled = !!busy;
  }
  for (const button of container?.querySelectorAll?.("[data-visibility-path]") || []) {
    const disabled = !!busy || button.getAttribute?.("data-inherited-hidden") === "true";
    if (button.disabled !== disabled) button.disabled = disabled;
    if (button.getAttribute?.("aria-disabled") !== String(disabled)) button.setAttribute?.("aria-disabled", String(disabled));
  }
  for (const button of container?.querySelectorAll?.("[data-clear-color-path]") || []) {
    const disabled = !!busy || button.getAttribute?.("data-has-assigned-color") !== "true";
    if (button.disabled !== disabled) button.disabled = disabled;
    if (button.getAttribute?.("aria-disabled") !== String(disabled)) button.setAttribute?.("aria-disabled", String(disabled));
  }
}

export function hmbApplySnapshotNavigationFeedback(container, snapshot, tr, frameStart, fps, stateValue = null) {
  // The crop/concatenate preview owns this viewport while its tab is active.
  // Keep the selected Snapshot in state for Video Output without replacing the
  // tool's current media surface.
  if (stateValue && hmbPickerToolsOverride(stateValue, container)) return true;
  const snapshotUrl = hmbSnapshotMediaUrl(snapshot);
  const frame = Number(snapshot?.frame || frameStart || 0);
  const title = container?.querySelector?.(".viewport-title small");
  if (title) title.textContent = `(${hmbSnapshotViewportLabel(snapshot, tr)})`;
  const frameInput = container?.querySelector?.("#video-frame-number");
  const seek = container?.querySelector?.("#video-seek");
  const frameInfo = container?.querySelector?.("#frame-info-frame");
  const timeInfo = container?.querySelector?.("#frame-info-time");
  if (frameInput) frameInput.value = String(Math.round(frame));
  if (seek) seek.value = String(Math.round(frame));
  if (frameInput) frameInput.disabled = true;
  if (seek) seek.disabled = true;
  if (frameInfo) {
    const end = Math.round(Number(frameInput?.max || seek?.max || frame));
    frameInfo.textContent = `${Math.round(frame)} / ${end}`;
  }
  if (timeInfo) timeInfo.textContent = formatFrameTimecode(frame, frameStart, fps);
  return hmbStageVideoPickerSnapshotImage(container, snapshotUrl);
}

export function hmbClearVideoPickerCompactPlaybackFailure(container) {
  const failure = container?.__hmbCompactPlaybackFailure;
  if (!failure) return false;
  failure.status?.remove?.();
  delete container.__hmbCompactPlaybackFailure;
  return true;
}

export function hmbShowVideoPickerCompactPlaybackFailure(container, media, expected, messageText, tr = TEXT.en) {
  const uid = clean(expected?.uid);
  const source = clean(expected?.url);
  const card = media?.closest?.(".compact-shot-asset[data-video-uid]");
  const thumb = card?.querySelector?.(".compact-shot-thumb");
  const doc = thumb?.ownerDocument || container?.ownerDocument;
  const resolvedSource = clean(media?.currentSrc);
  let canonicalSource = source;
  try { canonicalSource = new URL(source, doc?.baseURI).href; } catch (_error) {}
  if (
    container?.__hmbVideoPickerDeleted === true
    || container?.__hmbVideoPickerExpanded !== false
    || media !== container?.__hmbCompactSharedVideoPlayer
    || !uid || !source || !thumb || !doc?.createElement
    || clean(media.getAttribute?.("data-video-uid")) !== uid
    || clean(card?.getAttribute?.("data-video-uid")) !== uid
    || clean(media.getAttribute?.("src") || media.src) !== source
    || (!!resolvedSource && resolvedSource !== source && resolvedSource !== canonicalSource)
    || (typeof container.contains === "function" && !container.contains(media))
  ) return false;
  const previous = container.__hmbCompactPlaybackFailure;
  if (previous?.media === media && previous.uid === uid && previous.source === source
      && previous.status?.parentElement === thumb) return true;
  hmbClearVideoPickerCompactPlaybackFailure(container);
  const status = doc.createElement("div");
  status.className = "preview-load-status compact-preview-load-status";
  status.setAttribute("data-compact-preview-load-status", uid);
  status.setAttribute("role", "alert");
  status.setAttribute("aria-live", "assertive");
  const message = doc.createElement("span");
  message.title = clean(messageText) || tr.previewPlayFailed || TEXT.en.previewPlayFailed;
  message.textContent = /[가-힣]/.test(message.title) ? message.title : TEXT.ko.previewPlayFailed;
  const retry = doc.createElement("button");
  retry.type = "button";
  retry.setAttribute("data-retry-compact-video-uid", uid);
  retry.textContent = tr.retryPreview || TEXT.en.retryPreview;
  status.appendChild(message);
  status.appendChild(retry);
  thumb.appendChild(status);
  container.__hmbCompactPlaybackFailure = { media, uid, source, status };
  return true;
}

export function hmbClearPickerPreviewLoadFailure(container) {
  const status = container?.querySelector?.("#picker-preview-load-status");
  if (!status) return false;
  status.hidden = true;
  status.setAttribute?.("hidden", "");
  status.removeAttribute?.("data-preview-load-failed");
  const message = status.querySelector?.("[data-preview-load-message]");
  if (message) message.textContent = "";
  return true;
}

export function hmbShowPickerPreviewLoadFailure(container, messageText) {
  const status = container?.querySelector?.("#picker-preview-load-status");
  if (!status) return false;
  const message = status.querySelector?.("[data-preview-load-message]");
  const retry = status.querySelector?.("#retry-picker-preview-load");
  if (message) {
    message.title = clean(messageText) || TEXT.en.previewLoadFailed;
    message.textContent = /[가-힣]/.test(message.title) ? message.title
      : /snapshot/i.test(message.title) ? "스냅샷을 불러오지 못해 이전 미리보기를 유지합니다." : TEXT.ko.previewLoadFailed;
  }
  if (retry) retry.disabled = false;
  status.setAttribute?.("role", "alert");
  status.setAttribute?.("aria-live", "assertive");
  status.setAttribute?.("data-preview-load-failed", "true");
  status.removeAttribute?.("hidden");
  status.hidden = false;
  return true;
}

// An explicit retry of the current URL must reset its failed decoder. Normal
// source staging intentionally leaves an unchanged URL alone.
export function hmbRetryPickerViewportVideoSource(video, cleanupList, onReady, onFailure, ownsRequest = () => true) {
  if (!video || typeof video.load !== "function") return false;
  if (video.__hmbPickerOwnedReload) return true;
  const owner = {};
  const source = clean(video.getAttribute?.("src") || video.src);
  const position = Math.max(0, Number(video.currentTime) || 0);
  let disposed = false, timer = null;
  const current = () => !disposed && video.__hmbPickerOwnedReload === owner && ownsRequest();
  const restorePosition = () => {
    if (!current()) return;
    const duration = Number(video.duration);
    try { video.currentTime = Number.isFinite(duration) && duration > 0 ? Math.min(position, duration) : position; } catch (_error) {}
  };
  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    if (timer !== null) clearTimeout(timer);
    video.removeEventListener?.("loadedmetadata", restorePosition);
    video.removeEventListener?.("loadeddata", ready);
    video.removeEventListener?.("canplay", ready);
    video.removeEventListener?.("error", failed);
    if (video.__hmbPickerOwnedReload === owner) delete video.__hmbPickerOwnedReload;
    if (video.__hmbPendingPickerVideoOwner === owner) {
      delete video.__hmbPendingPickerVideoOwner;
      if (clean(video.__hmbPendingPickerVideoSource) === source) delete video.__hmbPendingPickerVideoSource;
    }
    if (video.__hmbPickerCancelProbe === cleanup) delete video.__hmbPickerCancelProbe;
  };
  const ready = () => { const owned = current(); if (owned) restorePosition(); cleanup(); if (owned) onReady(); };
  const failed = () => { const owned = current(); cleanup(); if (owned) onFailure(); };
  video.__hmbPickerOwnedReload = owner;
  // Reuse the existing source-stage ownership contract: a native pause queued
  // by load() must not retire this request before its ready/error event.
  video.__hmbPendingPickerVideoSource = source;
  video.__hmbPendingPickerVideoOwner = owner;
  video.__hmbPickerCancelProbe = cleanup;
  video.addEventListener?.("loadedmetadata", restorePosition);
  video.addEventListener?.("loadeddata", ready);
  video.addEventListener?.("canplay", ready);
  video.addEventListener?.("error", failed);
  timer = setTimeout(failed, HMB_PICKER_VIDEO_PRELOAD_TIMEOUT_MS);
  if (Array.isArray(cleanupList)) cleanupList.push(cleanup);
  try { video.load(); } catch (_error) { failed(); }
  return true;
}

export function hmbStagePickerViewportVideoSource(
  video,
  cleanupList,
  onReady = () => {},
  onFailure = () => {},
  requestToken = null,
) {
  const desiredSource = clean(video?.__hmbPendingPickerVideoSource);
  if (!video || !desiredSource) return false;
  const retryAfterMotion = () => hmbStagePickerViewportVideoSource(
    video,
    cleanupList,
    onReady,
    onFailure,
    requestToken,
  );
  if (video.closest?.(".hmbvp")?.getAttribute?.("data-canvas-motion") === "true") {
    video.__hmbPickerResumeProbe = retryAfterMotion;
    if (Array.isArray(cleanupList)) {
      cleanupList.push(() => {
        if (video.__hmbPickerResumeProbe === retryAfterMotion) delete video.__hmbPickerResumeProbe;
      });
    }
    return true;
  }
  if (desiredSource === clean(video.getAttribute?.("src"))) {
    if (clean(video.__hmbPendingPickerVideoSource) === desiredSource) {
      delete video.__hmbPendingPickerVideoSource;
      delete video.__hmbPendingPickerVideoOwner;
    }
    return false;
  }
  const ownerToken = {};
  const sourceSwapToken = requestToken || ownerToken;
  video.__hmbPendingPickerVideoOwner = ownerToken;
  const ownerDocument = video.ownerDocument || (typeof document !== "undefined" ? document : null);
  const probe = ownerDocument?.createElement?.("video");
  let disposed = false;
  let fallbackTimer = null;
  const removeProbeListeners = () => {
    probe?.removeEventListener?.("loadeddata", applySource);
    probe?.removeEventListener?.("canplay", applySource);
    probe?.removeEventListener?.("error", abandonSource);
  };
  const releaseProbeSource = () => {
    try {
      probe?.removeAttribute?.("src");
      probe?.load?.();
    } catch (_error) {}
  };
  const ownsPendingSource = () => (
    clean(video.__hmbPendingPickerVideoSource) === desiredSource
    && video.__hmbPendingPickerVideoOwner === ownerToken
  );
  const clearOwnedPendingSource = () => {
    if (ownsPendingSource()) {
      delete video.__hmbPendingPickerVideoSource;
      delete video.__hmbPendingPickerVideoOwner;
      return true;
    }
    return false;
  };
  const clearOwnedOrSuspendedPendingSource = () => {
    const ownsSuspendedSource = (
      clean(video.__hmbPendingPickerVideoSource) === desiredSource
      && !video.__hmbPendingPickerVideoOwner
      && video.__hmbPickerResumeProbe === retryAfterMotion
    );
    if (!ownsPendingSource() && !ownsSuspendedSource) return false;
    delete video.__hmbPendingPickerVideoSource;
    delete video.__hmbPendingPickerVideoOwner;
    return true;
  };
  const clearOwnedProbeHooks = () => {
    if (video.__hmbPickerSuspendProbe === suspendProbe) delete video.__hmbPickerSuspendProbe;
    if (video.__hmbPickerResumeProbe === retryAfterMotion) delete video.__hmbPickerResumeProbe;
    if (video.__hmbPickerCancelProbe === cancelProbe) delete video.__hmbPickerCancelProbe;
  };
  const clearOwnedSourceSwapPause = () => (
    Number(hmbVideoPickerSourceSwapPauseMarker(video)?.pauseDebt || 0) < 1
      ? hmbClearVideoPickerSourceSwapPauseMarker(video, sourceSwapToken)
      : false
  );
  const suspendProbe = () => {
    if (disposed) return;
    disposed = true;
    removeProbeListeners();
    if (fallbackTimer) clearTimeout(fallbackTimer);
    fallbackTimer = null;
    if (video.__hmbPendingPickerVideoOwner === ownerToken) {
      // Keep the desired source queued, but release the decoder and owner.
      delete video.__hmbPendingPickerVideoOwner;
      video.__hmbPickerResumeProbe = retryAfterMotion;
    }
    if (video.__hmbPickerSuspendProbe === suspendProbe) delete video.__hmbPickerSuspendProbe;
    clearOwnedSourceSwapPause();
    releaseProbeSource();
  };
  const cancelProbe = () => {
    disposed = true;
    removeProbeListeners();
    if (fallbackTimer) clearTimeout(fallbackTimer);
    fallbackTimer = null;
    clearOwnedOrSuspendedPendingSource();
    clearOwnedProbeHooks();
    clearOwnedSourceSwapPause();
    releaseProbeSource();
  };
  video.__hmbPickerSuspendProbe = suspendProbe;
  video.__hmbPickerCancelProbe = cancelProbe;
  const applySource = () => {
    if (disposed) return;
    removeProbeListeners();
    if (fallbackTimer) clearTimeout(fallbackTimer);
    fallbackTimer = null;
    if (!ownsPendingSource()) {
      releaseProbeSource();
      return;
    }
    const sourceSwapWillPause = !video.paused && !video.ended;
    if (sourceSwapWillPause) {
      // pause() may dispatch after onReady() schedules the replacement play.
      // Carry one exact-source allowance into that new intent so the delayed
      // old-source pause cannot cancel playback of the replacement source.
      hmbRecordVideoPickerPauseDebt(video, sourceSwapToken, desiredSource);
    } else {
      const retainedDebt = hmbVideoPickerSourceSwapPauseMarker(video);
      if (retainedDebt && Number(retainedDebt.pauseDebt || 0) > 0) {
        retainedDebt.source = desiredSource;
        retainedDebt.token = sourceSwapToken;
      } else clearOwnedSourceSwapPause();
    }
    hmbRememberPickerPlaybackPosition(video);
    video.pause?.();
    video.setAttribute?.("src", desiredSource);
    clearOwnedPendingSource();
    clearOwnedProbeHooks();
    video.load?.();
    releaseProbeSource();
    onReady();
  };
  const abandonSource = () => {
    if (disposed) return;
    removeProbeListeners();
    if (fallbackTimer) clearTimeout(fallbackTimer);
    fallbackTimer = null;
    const owned = clearOwnedPendingSource();
    clearOwnedProbeHooks();
    clearOwnedSourceSwapPause();
    releaseProbeSource();
    if (owned) onFailure();
  };
  if (!probe) {
    abandonSource();
    return true;
  }
  probe.preload = "auto";
  probe.muted = true;
  probe.addEventListener?.("loadeddata", applySource, { once: true });
  probe.addEventListener?.("canplay", applySource, { once: true });
  probe.addEventListener?.("error", abandonSource, { once: true });
  try { probe.src = desiredSource; } catch (_error) { abandonSource(); return true; }
  // A slow or broken replacement must never blank a valid retained frame.
  // The next authoritative render may retry, but this attempt keeps current src.
  fallbackTimer = setTimeout(abandonSource, HMB_PICKER_VIDEO_PRELOAD_TIMEOUT_MS);
  if (Array.isArray(cleanupList)) {
    cleanupList.push(() => {
      disposed = true;
      removeProbeListeners();
      if (fallbackTimer) clearTimeout(fallbackTimer);
      fallbackTimer = null;
      clearOwnedOrSuspendedPendingSource();
      clearOwnedProbeHooks();
      clearOwnedSourceSwapPause();
      releaseProbeSource();
    });
  }
  return true;
}

const HMB_PICKER_PRESERVED_SCROLL_SELECTORS = [
  ".main-grid",
  ".outliner-scroll",
  ".right-stack",
  ".side-section > .section-body",
  ".activity-body",
  "#activity-log-view",
  ".camera-menu",
];

function hmbPickerScrollNearEnd(element) {
  if (!element) return true;
  const scrollHeight = Number(element.scrollHeight || 0);
  const clientHeight = Number(element.clientHeight || 0);
  const scrollTop = Number(element.scrollTop || 0);
  return scrollHeight - clientHeight - scrollTop <= 4;
}

function hmbFindPickerElementByMorphKey(container, key) {
  if (!container || !key) return null;
  return Array.from(container.querySelectorAll?.("*") || [])
    .find((element) => hmbMorphNodeKey(element) === key) || null;
}

function hmbCapturePickerViewState(container) {
  const scroll = [];
  const seen = new Set();
  HMB_PICKER_PRESERVED_SCROLL_SELECTORS.forEach((selector) => {
    Array.from(container?.querySelectorAll?.(selector) || []).forEach((element, index) => {
      if (seen.has(element)) return;
      seen.add(element);
      scroll.push({
        element,
        selector,
        index,
        key: hmbMorphNodeKey(element),
        top: Number(element.scrollTop || 0),
        left: Number(element.scrollLeft || 0),
        followEnd: hmbPickerScrollNearEnd(element),
      });
    });
  });

  const allDetails = Array.from(container?.querySelectorAll?.("details") || []);
  const openDetails = allDetails.filter((element) => element.open).map((element) => ({
    element,
    index: allDetails.indexOf(element),
    key: hmbMorphNodeKey(element),
  }));
  const activeElement = typeof document !== "undefined" ? document.activeElement : null;
  let focus = null;
  if (activeElement && container?.contains?.(activeElement)) {
    focus = {
      element: activeElement,
      key: hmbMorphNodeKey(activeElement),
      selectionStart: Number.isFinite(Number(activeElement.selectionStart)) ? Number(activeElement.selectionStart) : null,
      selectionEnd: Number.isFinite(Number(activeElement.selectionEnd)) ? Number(activeElement.selectionEnd) : null,
      selectionDirection: clean(activeElement.selectionDirection),
    };
  }
  return { scroll, openDetails, focus };
}

function hmbResolvePickerViewElement(container, snapshot) {
  if (!snapshot) return null;
  if (snapshot.element && container?.contains?.(snapshot.element)) return snapshot.element;
  if (snapshot.key) {
    const keyed = hmbFindPickerElementByMorphKey(container, snapshot.key);
    if (keyed) return keyed;
  }
  if (snapshot.selector) {
    return Array.from(container?.querySelectorAll?.(snapshot.selector) || [])[snapshot.index || 0] || null;
  }
  return null;
}

function hmbRestorePickerViewState(container, snapshot) {
  if (!container || !snapshot) return;
  for (const detailsState of snapshot.openDetails || []) {
    const details = hmbResolvePickerViewElement(container, {
      ...detailsState,
      selector: "details",
    });
    if (details) details.open = true;
  }

  const focusState = snapshot.focus;
  const focusTarget = hmbResolvePickerViewElement(container, focusState);
  if (focusTarget && typeof focusTarget.focus === "function") {
    try { focusTarget.focus({ preventScroll: true }); } catch (_error) {
      try { focusTarget.focus(); } catch (_focusError) {}
    }
    if (
      focusState.selectionStart !== null
      && focusState.selectionEnd !== null
      && typeof focusTarget.setSelectionRange === "function"
    ) {
      try {
        const length = String(focusTarget.value == null ? "" : focusTarget.value).length;
        focusTarget.setSelectionRange(
          Math.min(length, focusState.selectionStart),
          Math.min(length, focusState.selectionEnd),
          focusState.selectionDirection || undefined,
        );
      } catch (_error) {}
    }
  }

  for (const scrollState of snapshot.scroll || []) {
    const element = hmbResolvePickerViewElement(container, scrollState);
    if (!element) continue;
    element.scrollLeft = scrollState.left;
    element.scrollTop = scrollState.followEnd ? element.scrollHeight : scrollState.top;
  }
}

// Collect both existing scroll positions before patching a different shot.
// Restore in the same synchronous event after updating both panels. This
// avoids flushing style for every read and never schedules a stale write.
function hmbMeasurePickerLog(logView) {
  if (!logView) return null;
  const followEnd = hmbPickerScrollNearEnd(logView);
  const scrollTop = Number(logView.scrollTop || 0);
  const scrollLeft = Number(logView.scrollLeft || 0);
  return { element: logView, followEnd, scrollTop, scrollLeft };
}

function hmbMeasurePickerWorkspace(container) {
  const read = element => element && ({
    element, top: Number(element.scrollTop || 0), left: Number(element.scrollLeft || 0),
    height: Number(element.clientHeight || 0),
  });
  const log = hmbMeasurePickerLog(container.querySelector?.("#activity-log-view"));
  return { log, outline: read(container.querySelector?.(".outliner-scroll")), restore: [] };
}

function hmbPickerActivityLogSignature(rows, tr) {
  return JSON.stringify([tr === TEXT.ko ? "ko" : "en", rows]);
}

function hmbRenderPickerActivityLog(logView, state, tr, clearButton, layout = null) {
  if (!logView) return false;
  const rows = hmbActivityLogRowsForDisplay(state);
  if (clearButton && clearButton.disabled !== !rows.length) clearButton.disabled = !rows.length;
  const signature = hmbPickerActivityLogSignature(rows, tr);
  if (clean(logView.__hmbPickerActivityLogSignature) === signature) return false;
  const log = layout?.log?.element === logView ? layout.log : null;
  const { followEnd, scrollTop, scrollLeft } = log || hmbMeasurePickerLog(logView);
  logView.innerHTML = hmbActivityLogHtml(rows, tr);
  const restoreScroll = () => {
    logView.scrollTop = followEnd ? logView.scrollHeight : scrollTop;
    logView.scrollLeft = scrollLeft;
  };
  if (log) layout.restore.push(restoreScroll);
  else restoreScroll();
  logView.__hmbPickerActivityLogSignature = signature;
  return true;
}

function hmbAppendImmediateActivityLogRow(logView, level, message) {
  if (!logView) return;
  const entry = {
    time: currentLogTime(),
    level: hmbNormalizeActivityLevel(level),
    message: hmbSummarizeActivityMessage(message),
  };
  if (!entry.message) return;
  logView.querySelector?.(".activity-log-empty")?.remove?.();
  logView.insertAdjacentHTML?.("beforeend", hmbActivityLogRowHtml(entry));
  const rows = Array.from(logView.querySelectorAll?.(".activity-log-row") || []);
  rows.slice(0, Math.max(0, rows.length - HMB_ACTIVITY_LOG_MAX_ROWS)).forEach((row) => row.remove?.());
  logView.scrollTop = logView.scrollHeight;
  // The next authoritative state owns the complete log text. Mark this local
  // append as a draft so one settled render can reconcile it, while identical
  // host echoes after that remain a no-op instead of rewriting innerHTML.
  delete logView.__hmbPickerActivityLogSignature;
}

export function hmbRenderPickerMarkup(container, markup) {
  if (!container) return "none";
  const text = String(markup || "");
  container.__hmbPickerFullParseCount = Number(container.__hmbPickerFullParseCount || 0) + 1;
  if (!container.firstChild || !document?.createElement) {
    container.innerHTML = text;
    return "mount";
  }
  const template = document.createElement("template");
  template.innerHTML = text;
  const fragment = template.content;
  if (!fragment) {
    container.innerHTML = text;
    return "mount";
  }
  hmbMorphPickerChildren(container, fragment);
  return "morph";
}

export function hmbVideoPickerIsHostMeasurementClone(container) {
  if (!container) return false;
  let current = container;
  for (let index = 0; current && index < 48; index += 1) {
    if (current !== container && hmbPickerIsOuterCanvasOrNode(current)) break;
    const classList = current.classList;
    const exactHostMeasurementWrapper = !!(
      classList?.contains?.("absolute")
      && classList?.contains?.("left-0")
      && classList?.contains?.("right-0")
      && classList?.contains?.("pointer-events-none")
    );
    const explicitMeasurementMarker = [
      "data-hmb-host-measurement",
      "data-host-measurement",
      "data-measurement",
      "data-measurement-copy",
      "data-measurement-clone",
      "data-hidden-measurement",
    ].some((name) => {
      try {
        if (!current.hasAttribute?.(name)) return false;
        const value = String(current.getAttribute?.(name) || "").trim().toLowerCase();
        return !["false", "0", "off", "no"].includes(value);
      } catch (_error) {
        return false;
      }
    });
    let hidden = current.hidden === true || current.hasAttribute?.("hidden") === true;
    try {
      const ariaHidden = String(current.getAttribute?.("aria-hidden") || "").trim().toLowerCase();
      const inlineVisibility = String(current.style?.visibility || "").trim().toLowerCase();
      const inlineDisplay = String(current.style?.display || "").trim().toLowerCase();
      hidden = hidden
        || ariaHidden === "true"
        || ["hidden", "collapse"].includes(inlineVisibility)
        || inlineDisplay === "none";
    } catch (_error) {}
    // Visibility matters only for the exact inert measurement wrapper below.
    // Ordinary live ancestors cannot establish clone ownership; resolving
    // their computed styles on every state echo forces unrelated layout work.
    if (exactHostMeasurementWrapper && !hidden && !explicitMeasurementMarker) {
      try {
        const ownerView = current.ownerDocument?.defaultView
          || (typeof window !== "undefined" ? window : null);
        const computed = ownerView?.getComputedStyle?.(current);
        const computedVisibility = String(computed?.visibility || "").trim().toLowerCase();
        const computedDisplay = String(computed?.display || "").trim().toLowerCase();
        hidden = ["hidden", "collapse"].includes(computedVisibility) || computedDisplay === "none";
      } catch (_error) {}
    }
    // A host measurement marker is authoritative. Generic hidden state alone
    // is not: a legitimate live node can be temporarily hidden in an inactive
    // tab/offscreen branch. Require the known inert measurement wrapper when
    // visibility/hidden/aria-hidden is the only evidence.
    if (explicitMeasurementMarker || (exactHostMeasurementWrapper && hidden)) return true;
    current = hmbPickerComposedParent(current);
  }
  return false;
}

// Griptape can keep the raw-widget controller alive while replacing the
// parameter row's children after a mode/height reconciliation.  A controller
// update is not guaranteed after that replacement, so update-time recovery
// alone can leave the visible VideoPicker completely empty.  Watch only this
// widget container and rebuild on the next settled frame when its authored
// root has actually disappeared.  Intentional compact/full DOM swaps finish
// synchronously and therefore still have a root by the time this guard runs.
function hmbVideoPickerRootRecoveryPolicy(container, nowMs = Date.now()) {
  let policy = container?.__hmbVideoPickerRootRecoveryPolicy;
  if (!policy || typeof policy !== "object") {
    policy = { history: [], pendingTimer: 0, guardToken: null };
    if (container) container.__hmbVideoPickerRootRecoveryPolicy = policy;
  }
  const cutoff = Number(nowMs) - HMB_PICKER_ROOT_RECOVERY_WINDOW_MS;
  policy.history = (Array.isArray(policy.history) ? policy.history : [])
    .map(Number)
    .filter((value) => Number.isFinite(value) && value >= cutoff)
    .slice(-HMB_PICKER_ROOT_RECOVERY_HISTORY_LIMIT);
  return policy;
}

function hmbVideoPickerRootRecoveryDelay(policy, nowMs = Date.now()) {
  const history = Array.isArray(policy?.history) ? policy.history : [];
  if (history.length < HMB_PICKER_ROOT_RECOVERY_IMMEDIATE_LIMIT) return 0;
  const exponent = Math.max(0, history.length - HMB_PICKER_ROOT_RECOVERY_IMMEDIATE_LIMIT);
  const backoff = Math.min(
    HMB_PICKER_ROOT_RECOVERY_BACKOFF_MAX_MS,
    HMB_PICKER_ROOT_RECOVERY_BACKOFF_BASE_MS * (2 ** exponent),
  );
  return Math.max(0, Math.ceil(backoff - (Number(nowMs) - Number(history.at(-1) || 0))));
}

export function hmbInstallVideoPickerMountedRootGuard(
  container,
  cleanupList = [],
  recoverMountedRoot = null,
) {
  if (!container) return { schedule() {}, inspect() { return false; }, cleanup() {} };
  let disposed = false;
  let recoveryFrame = 0;
  let recovering = false;
  let lifecycleObserver = null;
  const guardToken = {};
  const ownerView = container.ownerDocument?.defaultView
    || (typeof window !== "undefined" ? window : null);
  const setDelay = typeof ownerView?.setTimeout === "function"
    ? ownerView.setTimeout.bind(ownerView)
    : (callback, delay) => setTimeout(callback, delay);
  const clearDelay = typeof ownerView?.clearTimeout === "function"
    ? ownerView.clearTimeout.bind(ownerView)
    : (handle) => clearTimeout(handle);
  const recoveryPolicy = hmbVideoPickerRootRecoveryPolicy(container);
  if (recoveryPolicy.pendingTimer) {
    try { clearDelay(recoveryPolicy.pendingTimer); } catch (_error) {}
    recoveryPolicy.pendingTimer = 0;
  }
  recoveryPolicy.guardToken = guardToken;
  const useAnimationFrame = typeof requestAnimationFrame === "function";
  const frame = useAnimationFrame
    ? requestAnimationFrame
    : (callback) => setTimeout(callback, 0);
  const cancelFrame = useAnimationFrame && typeof cancelAnimationFrame === "function"
    ? cancelAnimationFrame
    : (handle) => clearTimeout(handle);
  const hasMountedRoot = () => hmbVideoPickerHasMountedBody(container);
  const recoverNow = () => {
    if (
      disposed
      || recovering
      || container.__hmbVideoPickerDeleted === true
      || hmbVideoPickerIsHostMeasurementClone(container)
      || hasMountedRoot()
      || typeof recoverMountedRoot !== "function"
    ) return false;
    recovering = true;
    try {
      const recovered = recoverMountedRoot() === true;
      if (recovered) {
        const nowMs = Date.now();
        const policy = hmbVideoPickerRootRecoveryPolicy(container, nowMs);
        policy.history.push(nowMs);
        policy.history = policy.history.slice(-HMB_PICKER_ROOT_RECOVERY_HISTORY_LIMIT);
      }
      return recovered;
    } finally {
      recovering = false;
    }
  };
  const scheduleBackoffRecovery = (delayMs) => {
    if (disposed || recoveryPolicy.pendingTimer || recoveryPolicy.guardToken !== guardToken) return false;
    recoveryPolicy.pendingTimer = setDelay(() => {
      if (recoveryPolicy.guardToken !== guardToken) return;
      recoveryPolicy.pendingTimer = 0;
      if (container.__hmbVideoPickerViewTransition === true) {
        schedule();
        return;
      }
      recoverNow();
    }, Math.max(1, Number(delayMs) || 1));
    return true;
  };
  const inspect = () => {
    recoveryFrame = 0;
    if (
      disposed
      || recovering
      || container.__hmbVideoPickerDeleted === true
      || hmbVideoPickerIsHostMeasurementClone(container)
      || hasMountedRoot()
    ) return false;
    if (container.__hmbVideoPickerViewTransition === true) {
      schedule();
      return false;
    }
    if (typeof recoverMountedRoot !== "function") return false;
    const nowMs = Date.now();
    const policy = hmbVideoPickerRootRecoveryPolicy(container, nowMs);
    const delayMs = hmbVideoPickerRootRecoveryDelay(policy, nowMs);
    if (delayMs > 0) {
      scheduleBackoffRecovery(delayMs);
      return false;
    }
    return recoverNow();
  };
  const schedule = () => {
    if (disposed || recoveryFrame) return;
    recoveryFrame = frame(inspect);
  };
  const ownerDocument = container.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  const Observer = ownerDocument?.defaultView?.MutationObserver
    || (typeof MutationObserver === "function" ? MutationObserver : null);
  if (Observer) {
    try {
      lifecycleObserver = new Observer(schedule);
      // A host reconciliation may replace only children inside .hmbvp while
      // leaving .hmbvp and .hmbvp-clip mounted. Observe the owned subtree so a
      // header-only/black-body state is visible to the integrity check.
      lifecycleObserver.observe?.(container, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["hidden", "aria-hidden", "style", "class", "data-picker-view"],
      });
    } catch (_error) {
      lifecycleObserver?.disconnect?.();
      lifecycleObserver = null;
    }
  }
  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    if (recoveryFrame) cancelFrame(recoveryFrame);
    recoveryFrame = 0;
    if (recoveryPolicy.guardToken === guardToken) {
      if (recoveryPolicy.pendingTimer) {
        try { clearDelay(recoveryPolicy.pendingTimer); } catch (_error) {}
      }
      recoveryPolicy.pendingTimer = 0;
      recoveryPolicy.guardToken = null;
    }
    lifecycleObserver?.disconnect?.();
    lifecycleObserver = null;
    if (container.__hmbVideoPickerMountedRootGuardSchedule === schedule) {
      delete container.__hmbVideoPickerMountedRootGuardSchedule;
    }
  };
  container.__hmbVideoPickerMountedRootGuardSchedule = schedule;
  if (Array.isArray(cleanupList)) cleanupList.push(cleanup);
  return { schedule, inspect, cleanup };
}

function hmbVideoPickerCompactMeasurementHeightFromNormalizedState(state) {
  const rows = Array.isArray(state?.picker_shots) && state.picker_shots.length
    ? state.picker_shots
    : [{}];
  const gaps = Math.max(0, rows.length - 1) * HMB_VIDEO_PICKER_COMPACT_SHOT_GAP;
  return HMB_VIDEO_PICKER_COMPACT_MEASUREMENT_BASE_HEIGHT
    + rows.length * HMB_VIDEO_PICKER_COMPACT_FIXED_SHOT_HEIGHT
    + gaps;
}

export function hmbVideoPickerCompactMeasurementHeight(value) {
  const sourceRows = Array.isArray(value?.picker_shots)
    ? value.picker_shots.filter((row) => row && typeof row === "object")
    : [];
  const normalized = normalize(value);
  const normalizedRows = Array.isArray(normalized?.picker_shots) ? normalized.picker_shots : [];
  const shotCount = Math.max(1, sourceRows.length, normalizedRows.length);
  return HMB_VIDEO_PICKER_COMPACT_MEASUREMENT_BASE_HEIGHT
    + shotCount * HMB_VIDEO_PICKER_COMPACT_FIXED_SHOT_HEIGHT
    + Math.max(0, shotCount - 1) * HMB_VIDEO_PICKER_COMPACT_SHOT_GAP;
}

function hmbVideoPickerHostMeasurementRecord(shell, create = false) {
  if (!shell) return null;
  let record = hmbVideoPickerHostMeasurements.get(shell) || null;
  if (!record && create) {
    record = { controllers: new Set() };
    hmbVideoPickerHostMeasurements.set(shell, record);
  }
  return record;
}

export function hmbSyncVideoPickerHostMeasurement(container, value, expanded = false) {
  const shell = findReactFlowNode(container);
  if (!shell) return 0;
  const record = hmbVideoPickerHostMeasurementRecord(shell, false);
  if (!record?.controllers?.size) return 0;
  const measurementHeight = expanded === true
    ? HMB_VIDEO_PICKER_EXPANDED_MEASUREMENT_HEIGHT
    : hmbVideoPickerCompactMeasurementHeight(value);
  let updated = 0;
  for (const controller of record.controllers) {
    try {
      controller({ value }, expanded === true, measurementHeight);
      updated += 1;
    } catch (_error) {}
  }
  return updated;
}

export function hmbMountVideoPickerHostMeasurement(container, props = {}, options = {}) {
  if (!container) return null;
  container.__hmbVideoPickerDeleted = false;
  hmbBindVideoPickerRuntimeIdentity(
    container,
    hmbPickerStateFromProps(props || {}).runtime_instance_id,
  );
  container.setAttribute?.("data-hmb-video-picker-host-measurement", "true");
  // Measurement copies report widget-local height only. They never repair or
  // mutate the enclosing React Flow node.
  let placeholder = container.querySelector?.("[data-hmb-video-picker-measurement-box]") || null;
  if (!placeholder) {
    const doc = container.ownerDocument || (typeof document !== "undefined" ? document : null);
    placeholder = doc?.createElement?.("div") || null;
    if (placeholder) {
      placeholder.setAttribute?.("data-hmb-video-picker-measurement-box", "true");
      placeholder.setAttribute?.("aria-hidden", "true");
      placeholder.style?.setProperty?.("display", "block");
      placeholder.style?.setProperty?.("width", "100%");
      placeholder.style?.setProperty?.("pointer-events", "none");
      container.replaceChildren?.(placeholder);
    }
  }
  const shell = findReactFlowNode(container);
  let latestProps = props || {};
  let disposed = false;
  let lifecycleObserver = null;
  let promotionFrame = 0;
  const frame = typeof requestAnimationFrame === "function"
    ? requestAnimationFrame
    : (callback) => setTimeout(callback, 0);
  const cancelFrame = typeof cancelAnimationFrame === "function"
    ? cancelAnimationFrame
    : (handle) => clearTimeout(handle);
  const applyMeasurement = (nextProps = latestProps, forcedExpanded = null, measuredHeight = null) => {
    if (nextProps && typeof nextProps === "object") latestProps = nextProps;
    if (!placeholder?.style) return HMB_VIDEO_PICKER_COMPACT_ONE_SHOT_CONTENT_HEIGHT;
    const value = hmbPickerStateFromProps(latestProps);
    const nextRuntimeId = clean(value?.runtime_instance_id);
    hmbBindVideoPickerRuntimeIdentity(container, nextRuntimeId);
    const storedViewMode = hmbVideoPickerStoredViewMode(container);
    const expanded = typeof forcedExpanded === "boolean"
      ? forcedExpanded
      : storedViewMode === true;
    const measurementHeight = measuredHeight ?? (expanded
      ? HMB_VIDEO_PICKER_EXPANDED_MEASUREMENT_HEIGHT
      : hmbVideoPickerCompactMeasurementHeight(value));
    const pixels = `${measurementHeight}px`;
    hmbSetPickerStyleIfChanged(placeholder, "height", pixels);
    hmbSetPickerStyleIfChanged(placeholder, "min-height", pixels);
    hmbSetPickerStyleIfChanged(placeholder, "max-height", pixels);
    hmbSetPickerStyleIfChanged(placeholder, "overflow", "hidden");
    hmbSetPickerStyleIfChanged(placeholder, "box-sizing", "border-box");
    const heightAttribute = "data-hmb-video-picker-measurement-height";
    if (placeholder.getAttribute?.(heightAttribute) !== String(measurementHeight)) {
      placeholder.setAttribute?.(heightAttribute, String(measurementHeight));
    }
    return measurementHeight;
  };
  const measurementRecord = hmbVideoPickerHostMeasurementRecord(shell, true);
  measurementRecord?.controllers?.add?.(applyMeasurement);
  applyMeasurement(props || {});
  const promoteLive = typeof options?.promoteLive === "function"
    ? options.promoteLive
    : (nextProps) => HMBVideoPickerLibraryWidget(container, nextProps || {});
  const promoteIfVisible = () => {
    promotionFrame = 0;
    if (disposed || hmbVideoPickerIsHostMeasurementClone(container)) return false;
    const promotedProps = latestProps || {};
    cleanup();
    promoteLive(promotedProps);
    return true;
  };
  const schedulePromotionCheck = () => {
    if (disposed || promotionFrame) return;
    promotionFrame = frame(promoteIfVisible);
  };
  const ownerDocument = container.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  const Observer = ownerDocument?.defaultView?.MutationObserver
    || (typeof MutationObserver === "function" ? MutationObserver : null);
  if (Observer) {
    try {
      lifecycleObserver = new Observer(schedulePromotionCheck);
      let current = hmbPickerComposedParent(container);
      for (let depth = 0; current && depth < 48; depth += 1) {
        lifecycleObserver.observe?.(current, {
          attributes: true,
          childList: true,
          attributeFilter: ["class", "hidden", "style"],
        });
        if (hmbPickerIsOuterCanvasOrNode(current)) break;
        current = hmbPickerComposedParent(current);
      }
    } catch (_error) {
      lifecycleObserver?.disconnect?.();
      lifecycleObserver = null;
    }
  }
  // Host 0.122 can re-use the initially hidden contentRef as the visible row
  // without invoking the widget factory a second time. Check the settled
  // mount even when that transition does not mutate an observed attribute.
  schedulePromotionCheck();
  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    if (promotionFrame) cancelFrame(promotionFrame);
    promotionFrame = 0;
    lifecycleObserver?.disconnect?.();
    lifecycleObserver = null;
    measurementRecord?.controllers?.delete?.(applyMeasurement);
    if (shell && measurementRecord && !measurementRecord.controllers.size) {
      hmbVideoPickerHostMeasurements.delete(shell);
    }
    if (container.__hmbVideoPickerCleanup === cleanup) delete container.__hmbVideoPickerCleanup;
    if (container.__hmbVideoPickerCleanupProxy === cleanup) delete container.__hmbVideoPickerCleanupProxy;
    delete container.__hmbVideoPickerControllerUpdate;
    delete container.__hmbVideoPickerRuntimeInstanceId;
    container.removeAttribute?.("data-hmb-video-picker-host-measurement");
  };
  container.__hmbVideoPickerCleanup = cleanup;
  container.__hmbVideoPickerCleanupProxy = cleanup;
  container.__hmbVideoPickerControllerUpdate = (nextProps) => {
    applyMeasurement(nextProps || {});
    schedulePromotionCheck();
  };
  return container.__hmbVideoPickerControllerProxy || {
    cleanup,
    update(nextProps) { applyMeasurement(nextProps || {}); },
  };
}

function hmbNativeUiImplementation(container, props) {
  if (!container) {
    return {
      cleanup() {},
      update() {},
    };
  }
  if (!container.__hmbVideoPickerControllerProxy) {
    container.__hmbVideoPickerControllerProxy = {
      cleanup() { container.__hmbVideoPickerCleanupProxy?.(); },
      update(nextProps) { container.__hmbVideoPickerControllerUpdate?.(nextProps || {}); },
    };
  }
  // Editor 0.122 renders a second, visibility:hidden copy of every parameter
  // row solely for ResizeObserver measurement.  Mounting the live picker in
  // that copy used to shrink the shared React Flow shell before contentRef had
  // a height; the adaptive allocator then hid all three authored rows and
  // unmounted the real widget behind "Collapsed (3)".  Keep this copy inert and
  // measurable so only the visible row may own node geometry and listeners.
  if (hmbVideoPickerIsHostMeasurementClone(container)) {
    return hmbMountVideoPickerHostMeasurement(container, props || {});
  }
  let latestRawPickerValue = hmbPickerStateFromProps(props || {});
  props = hmbPickerShotStatusProps(container, props || {});
  // A new factory mount is live.  Host deletion flips this before running any
  // cleanup so late promise/timer callbacks cannot publish into a removed
  // node.
  container.__hmbVideoPickerDeleted = false;
  // Every live controller mounts the complete authoring subtree first. A
  // remembered compact view is applied only after all expanded controls own
  // their listeners, so a compact cold/remount can re-expand without a factory
  // remount or a dead dashboard.
  const pickerExpanded = true;
  // Detached fragments belong to one live controller. A true factory remount
  // starts from the complete authored subtree and must not adopt stale nodes
  // or listeners left by the preceding controller instance.
  delete container.__hmbVideoPickerExpandedCache;
  delete container.__hmbVideoPickerRestoringExpandedDom;
  delete container.__hmbVideoPickerExpandedFragment;
  delete container.__hmbVideoPickerCompactFragment;
  const retainedViewportVideo = container.querySelector?.("#picker-video") || null;
  const retainedViewportSource = clean(retainedViewportVideo?.getAttribute?.("src"));
  if (typeof container.__hmbVideoPickerCleanupProxy !== "function") {
    container.__hmbVideoPickerCleanupProxy = () => {
      const recoverCompactUnmount = (
        container.__hmbVideoPickerExpanded !== true
        && container.__hmbVideoPickerViewTransition !== true
      );
      if (recoverCompactUnmount) {
        // Compact never overwrites valid outer shell geometry, so unmounting
        // must not restore a 1200px snapshot and publish an intermediate bound.
        hmbSetVideoPickerNativeResizeLocked(container, false);
      }
      const currentCleanup = container.__hmbVideoPickerCleanup;
      if (typeof currentCleanup === "function") currentCleanup();
      container.__hmbVideoPickerDeleted = true;
      hmbCancelVideoPickerNodeInternalsUpdate(container);
      hmbClearPendingPickerStateEcho(container);
      delete container.__hmbPendingPickerState;
      delete container.__hmbPickerOutlinerDraft;
      delete container.__hmbPickerInteractionDraft;
      delete container.__hmbPickerStateRevisionFloor;
      delete container.__hmbAuthoritativePickerState;
      delete container.__hmbPickerStatePublicationPredecessors;
      delete container.__hmbFailedPickerStatePublications;
      delete container.__hmbLastPickerStateRollback;
      delete container.__hmbLatestPickerStatePublicationIdentity;
      delete container.__hmbVisiblePickerStatePublicationError;
      hmbClearPickerReadRequests(container);
      const ackTimer = container.__hmbReadAckTimer;
      if (ackTimer) {
        try { clearTimeout(ackTimer); } catch (_error) {}
        delete container.__hmbReadAckTimer;
      }
      const originalAckTimer = container.__hmbOriginalAckTimer;
      if (originalAckTimer) {
        try { clearTimeout(originalAckTimer); } catch (_error) {}
        delete container.__hmbOriginalAckTimer;
      }
      delete container.__hmbViewportFrame;
      delete container.__hmbPickerPlaybackPositions;
      delete container.__hmbAutoplayVideoUid;
      delete container.__hmbForceVideoPreviewUid;
      delete container.__hmbPendingImportWorkspaceUuid;
      delete container.__hmbReadCommandPending;
      delete container.__hmbReadActionId;
      delete container.__hmbOriginalCommandPending;
      delete container.__hmbOriginalActionId;
      delete container.__hmbOriginalRequestedEnabled;
      delete container.__hmbOutlinerSearchDraft;
      delete container.__hmbMayaSceneDraftPath;
      delete container.__hmbMayaSceneDraftBasePath;
      delete container.__hmbMayaSceneDraftRuntimeInstanceId;
      delete container.__hmbNativePickerDeadlineMs;
      delete container.__hmbNativePickerPreviousPath;
      delete container.__hmbPickerOperationSubmissionPending;
      delete container.__hmbPickerOperationActionId;
      delete container.__hmbPickerOperationAction;
      hmbReleasePickerWorkspacePublication(
        container,
        Number(container.__hmbPickerWorkspacePublicationGeneration || 0),
      );
      delete container.__hmbPickerWorkspacePublicationGeneration;
      delete container.__hmbVideoPickerExpanded;
      delete container.__hmbVideoPickerRuntimeInstanceId;
      delete container.__hmbPickerSnapshotDeletions;
      delete container.__hmbVideoPickerExpandedCache;
      delete container.__hmbVideoPickerExpandedFragment;
      delete container.__hmbVideoPickerCompactFragment;
      delete container.__hmbVideoPickerExpandedGeometry;
      delete container.__hmbVideoPickerExpandedViewState;
      delete container.__hmbVideoPickerCompactHostGeometry;
      delete container.__hmbVideoPickerCompactOuterGeometry;
      delete container.__hmbVideoPickerRestoringExpandedDom;
      hmbSetVideoPickerNativeResizeLocked(container, false);
      delete container.__hmbVideoPickerFixedTop;
      delete container.__hmbVideoPickerControllerUpdate;
      if (container.__hmbPickerOperationGuardTimer) {
        try { clearTimeout(container.__hmbPickerOperationGuardTimer); } catch (_error) {}
        delete container.__hmbPickerOperationGuardTimer;
      }
      hmbInvalidateNativeMayaPickerCache(container);
    };
  }
  const previousCleanup = container.__hmbVideoPickerCleanup;
  if (typeof previousCleanup === "function") previousCleanup();
  container.setAttribute?.("data-hmb-node-delete-protected", "true");
  const engineState = normalize(hmbApplyOptimisticPickerSnapshotDeletions(container,
    hmbApplyOptimisticPickerVideoDeletions(container,
      normalize(props?.value ?? props?.parameterValue ?? props?.defaultValue),
    ),
  ));
  hmbBindVideoPickerRuntimeIdentity(container, engineState.runtime_instance_id);
  hmbReconcilePickerCommandAcknowledgements(container, engineState);
  hmbProjectPickerReadRequest(container, engineState);
  if (typeof container.__hmbVideoPickerExpanded !== "boolean") {
    const storedViewMode = hmbVideoPickerStoredViewMode(container);
    // A workflow load starts in the compact Loader. An explicit expanded
    // choice remains remembered across controller remounts for this exact
    // Python runtime; a new runtime id intentionally has no stored selection.
    hmbRememberVideoPickerViewMode(container, storedViewMode === true);
  } else {
    hmbRememberVideoPickerViewMode(container, container.__hmbVideoPickerExpanded === true);
  }
  const desiredPickerExpanded = container.__hmbVideoPickerExpanded === true;
  let pendingState = container.__hmbPendingPickerState && typeof container.__hmbPendingPickerState === "object"
    ? normalize(container.__hmbPendingPickerState)
    : null;
  if (
    pendingState
    && clean(pendingState.runtime_instance_id) !== clean(engineState.runtime_instance_id)
  ) {
    delete container.__hmbPendingPickerState;
    pendingState = null;
  }
  const engineRevision = Number(engineState.state_revision || 0);
  let latestPickerBackendRevision = engineState.state_writer === "python" ? engineRevision : 0;
  const pendingRevision = Number(pendingState?.state_revision || 0);
  const enginePublished = Number(engineState.state_published_at_ms || 0);
  const pendingPublished = Number(pendingState?.state_published_at_ms || 0);
  const pendingActionId = clean(pendingState?.pending_action_id);
  const engineAckActionId = clean(engineState.backend_ack_action_id);
  const localReadActionId = clean(container.__hmbReadActionId);
  const localOriginalActionId = clean(container.__hmbOriginalActionId);
  const engineAcknowledgesPending = !!pendingActionId && engineAckActionId === pendingActionId;
  const engineAcknowledgesLocalRead = !!localReadActionId && engineAckActionId === localReadActionId;
  const engineAcknowledgesLocalOriginal = !!localOriginalActionId && engineAckActionId === localOriginalActionId;
  const localPickerOperationActionId = clean(container.__hmbPickerOperationActionId);
  if (
    engineState.state_writer === "python"
    && localPickerOperationActionId
    && engineAckActionId === localPickerOperationActionId
  ) {
    delete container.__hmbPickerOperationSubmissionPending;
    delete container.__hmbPickerOperationActionId;
    delete container.__hmbPickerOperationAction;
    if (container.__hmbPickerOperationGuardTimer) {
      try { clearTimeout(container.__hmbPickerOperationGuardTimer); } catch (_error) {}
      delete container.__hmbPickerOperationGuardTimer;
    }
  }
  const engineIsNewer = engineState.state_writer === "python"
    ? engineAcknowledgesPending
      || engineRevision >= pendingRevision
      || enginePublished > pendingPublished
    : engineRevision > pendingRevision || enginePublished > pendingPublished;
  if (pendingState && engineIsNewer) {
    delete container.__hmbPendingPickerState;
  }
  const engineStatusKey = clean(engineState.status).toUpperCase();
  const engineStageKey = clean(engineState.scene_stage).toUpperCase();
  if (
    engineState.state_writer === "python"
    && engineAcknowledgesLocalRead
  ) {
    container.__hmbReadCommandPending = false;
    container.__hmbReadActionId = "";
    if (container.__hmbReadAckTimer) {
      try { clearTimeout(container.__hmbReadAckTimer); } catch (_error) {}
      delete container.__hmbReadAckTimer;
    }
  }
  if (
    engineState.state_writer === "python"
    && engineAcknowledgesLocalOriginal
  ) {
    container.__hmbOriginalCommandPending = false;
    if (container.__hmbOriginalAckTimer) {
      try { clearTimeout(container.__hmbOriginalAckTimer); } catch (_error) {}
      delete container.__hmbOriginalAckTimer;
    }
    const engineOriginalTerminal = (
      ["FAILED", "CANCELLED"].includes(engineStatusKey)
      || ["FAILED", "LOAD_FAILED", "CANCELLED", "STALE_RESULT_DISCARDED"].includes(engineStageKey)
      || (
        ["OUTLINER_READY", "VIDEO_READY"].includes(engineStatusKey)
        && ["OUTLINER_READY", "VIDEO_READY"].includes(engineStageKey)
        && clean(engineState.operation_kind) !== "render_original_preview"
        && Number(engineState.active_process_pid || 0) <= 0
      )
    );
    if (engineOriginalTerminal) {
      container.__hmbOriginalActionId = "";
      delete container.__hmbOriginalRequestedEnabled;
    }
  }
  let state = pendingState && !engineIsNewer ? pendingState : engineState;
  if (state !== engineState && container.__hmbPickerShotStatus && state.runtime_instance_id === engineState.runtime_instance_id
      && (state.channel_uuid || state.picker_publisher_instance_uuid) === (engineState.channel_uuid || engineState.picker_publisher_instance_uuid)) {
    state.shot_edit_locks = engineState.shot_edit_locks;
    state.verified_shots = engineState.verified_shots;
  }
  // During a compact/full swap, publishing the hidden measurement before the
  // live DOM and shell geometry agree lets React's adaptive allocator replace
  // the visible row in the middle of our mount.  The transition commits one
  // measurement after its final geometry instead.
  if (container.__hmbVideoPickerViewTransition !== true) {
    hmbSyncVideoPickerHostMeasurement(container, state, desiredPickerExpanded);
  }
  const localSearchDraft = container.__hmbOutlinerSearchDraft;
  if (
    localSearchDraft
    && Number(localSearchDraft.expiresAtMs || 0) > Date.now()
  ) {
    state.outliner_search = clean(localSearchDraft.value);
  } else if (localSearchDraft) {
    delete container.__hmbOutlinerSearchDraft;
  }
  state.ui_theme = "P";
  const originalPreviewChecked = !!state.original_enabled;
  const maskChecked = !!state.mask_enabled;
  const depthChecked = !!state.depth_enabled;
  const motionGuideChecked = !!state.motion_guide_enabled;
  const paletteGroups = hmbPickerPaletteGroups(state.marker_catalog);
  const actorOptions = paletteGroups.actor;
  const ghostOptions = paletteGroups.ghost;
  const objectOptions = paletteGroups.object;
  hmbPrepareMayaSceneDraftRuntime(
    container,
    clean(engineState.runtime_instance_id || state.runtime_instance_id),
    hmbPickerSceneWorkspace(state),
  );
  container.__hmbAuthoritativePickerState = normalize(state);
  const pickerMountGeneration = Number(container.__hmbVideoPickerMountGeneration || 0) + 1;
  container.__hmbVideoPickerMountGeneration = pickerMountGeneration;
  const previewPlaybackFrames = new Set();
  container.__hmbPickerPreviewPlaybackFrames = previewPlaybackFrames;
  let resizeObserver = null;
  let activeCleanup = [];
  let disposed = false;
  let recoverMissingMountedPicker = () => false;
  const cleanup = () => {
    if (disposed) return;
    container.__hmbVideoPickerNativeHeader?.cleanup();
    disposed = true;
    hmbCancelVideoPickerFileInput(container);
    if (Number(container.__hmbVideoPickerMountGeneration || 0) === pickerMountGeneration) {
      hmbCancelVideoPickerPendingPreviewStart(container);
      hmbCancelVideoPickerPlaybackIntent(container);
      delete container.__hmbPickerPreviewPlaybackFrames;
      delete container.__hmbPendingPickerSnapshotImage;
    }
    hmbRestoreVideoPickerExpandedHostHeightPropagation(container);
    hmbRestoreVideoPickerCompactTailReclaim(container);
    activeCleanup.forEach((fn) => { try { fn(); } catch (_error) {} });
    hmbRestoreVideoPickerCompactContainerMinimum(container);
    activeCleanup = [];
    if (resizeObserver) {
      try { resizeObserver.disconnect(); } catch (_error) {}
      resizeObserver = null;
    }
    container.removeAttribute?.("data-hmb-video-picker-compact-sizing-pending");
    if (container.__hmbVideoPickerViewTransition !== true) {
      hmbSetVideoPickerNativeResizeLocked(container, false);
    }
    container.removeAttribute?.("data-hmb-node-delete-protected");
    if (container.__hmbVideoPickerCleanup === cleanup) delete container.__hmbVideoPickerCleanup;
  };
  container.__hmbVideoPickerCleanup = cleanup;
  hmbInstallVideoPickerMountedRootGuard(
    container,
    activeCleanup,
    () => recoverMissingMountedPicker(props || {}),
  );
  if (pickerExpanded) hmbApplyPickerInitialNodeSizeOnce(container);
  concealNativeMayaPicker(container);
  const mayaSceneDraftPath = hmbResolveMayaSceneDraftPath(container, state);
  const buttonAvailability = pickerButtonAvailability(
    state,
    mayaSceneDraftPath,
    !!container.__hmbReadCommandPending,
    !!container.__hmbOriginalCommandPending,
  );
  // Backend work is durable state. The short local transport-submission guard
  // is applied dynamically after every morph so event closures never retain a
  // stale `locked=true` after rejection or ACK timeout recovery.
  const runningOperation = buttonAvailability.operationBusy;
  const runAction = hmbPickerRunAction(state, container, buttonAvailability);
  const stopReady = buttonAvailability.stopEnabled;
  const selectedAssets = hmbSelectedVideoAssets(state);
  const snapshotHistory = hmbSnapshotHistory(state);
  const video = previewVideo(state);
  const previewUid = clean(video?.video_uid || state.preview_video_uid || state.selected_video_uid);
  const previewOrder = selectedAssets.findIndex((item) => clean(item.video_uid) === previewUid) + 1;
  const selectedSlot = previewOrder > 0
    ? previewOrder
    : clamp(state.selected_video_slot || 1, 1, Math.max(1, selectedAssets.length));
  // Initial markup may reflect the mount-time operation state, but no event
  // closure may retain it. Every post-mount interaction consults
  // pickerLocalInteractionLocked() against the current regional state.
  const initialLocked = runningOperation;
  function solidPaletteButton(name, groupLabel, scope = "") {
    const label = hmbPickerMarkerLabel(name, state.language);
    const title = scope ? `${label} · ${scope}` : label;
    return `<button type="button" class="palette-button ${state.selected_color === name ? "active" : ""}" data-color="${escapeHtml(name)}" aria-pressed="${state.selected_color === name}" title="${escapeHtml(title)}" aria-label="${escapeHtml(`${groupLabel}: ${title}`)}" style="${hmbPickerColorStyle(name, state.marker_catalog)}" ${initialLocked || !selectedNode ? "disabled" : ""}></button>`;
  }
  const bindings = selectedBindings(state, 1);
  const frameMetadata = selectedFrameMetadata(state, video, selectedSlot);
  const selectedNode = hmbPickerAllOutlinerNodes(state).find((item) => clean(item.full_path) === state.selected_outliner_path) || null;
  const tr = TEXT[state.language] || TEXT.ko;
  const uiTheme = "P";
  const activePickerWorkspace = hmbActivePickerWorkspace(state);
  const browseSceneHint = !mayaSceneDraftPath && state.channel_uuid && activePickerWorkspace?.bound_shot_uuid
    ? (state.language === "en" ? "Browse for matching shot sources. Choose a file, then press READ." : "찾아보기에서 이 샷과 이름이 같은 원본을 확인하세요. 선택 후 READ를 눌러야 읽습니다.")
    : tr.scenePath;
  const shotPalette = hmbPickerShotPalette(activePickerWorkspace?.number || 1);
  const shotPaletteStyle = hmbPickerShotPaletteStyle(shotPalette.number);
  const rightSectionHeights = hmbNormalizeRightSectionHeights(state.right_section_heights);
  const rawFrameStart = Number(frameMetadata.start_frame);
  const rawFrameEnd = Number(frameMetadata.end_frame);
  const frameStart = Number.isFinite(rawFrameStart) ? Math.round(rawFrameStart) : 0;
  const frameEnd = Number.isFinite(rawFrameEnd) ? Math.round(rawFrameEnd) : frameStart;
  const hasFrameRange = frameMetadata.frame_count > 0
    && Number.isFinite(rawFrameStart)
    && Number.isFinite(rawFrameEnd)
    && rawFrameEnd >= rawFrameStart;
  const sourceFps = Number(frameMetadata.fps);
  const viewportMode = clean(state.viewport_mode).toLowerCase() === "snapshot"
    ? "snapshot"
    : "video";
  if (viewportMode === "snapshot") {
    hmbPauseVideoPickerWithDebt(retainedViewportVideo);
    delete container.__hmbAutoplayVideoUid;
    delete container.__hmbForceVideoPreviewUid;
  }
  const forceVideoPreview = viewportMode === "video"
    && clean(container.__hmbForceVideoPreviewUid) === previewUid;
  const cardVideoPath = clean(
    video?.video_url
    || video?.project_video_path
    || video?.video_path,
  );
  const selectedVideoPath = clean(
    (forceVideoPreview ? cardVideoPath : "")
    || (state.original_preview_enabled ? state.original_video_url : "")
    || (state.original_preview_enabled ? state.original_video_path : "")
    || cardVideoPath,
  );
  const initialToolPreview = hmbPickerToolsOverride(state, container);
  const selectedVideoUrl = initialToolPreview
    ? videoSourceUrl(initialToolPreview.path || "")
    : videoSourceUrl(selectedVideoPath);
  const selectedSnapshot = snapshotHistory.find(
    (item) => clean(item.snapshot_uid) === clean(state.active_snapshot_uid),
  ) || (viewportMode === "snapshot" ? snapshotHistory.at(-1) : null) || null;
  const snapshotForViewport = !initialToolPreview && viewportMode === "snapshot"
    && !!hmbSnapshotMediaUrl(selectedSnapshot);
  const initialViewportFrame = clamp(
    Number(
      snapshotForViewport
        ? selectedSnapshot.frame
        : (container.__hmbViewportFrame ?? state.preview_frame ?? frameStart),
    ),
    frameStart,
    frameEnd,
  );
  const initialTimecode = formatFrameTimecode(initialViewportFrame, frameStart, sourceFps);
  const frameInfoFps = Number.isInteger(sourceFps) ? String(sourceFps) : sourceFps.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
  const viewportMediaHtml = snapshotForViewport
    ? `<img id="picker-snapshot-image" class="preview-image nodrag nopan" draggable="true" src="${escapeHtml(hmbSnapshotMediaUrl(selectedSnapshot))}" alt="${escapeHtml(hmbSnapshotViewportLabel(selectedSnapshot, tr))}"/>`
    : selectedVideoUrl
      ? `<video id="picker-video" class="preview-video nodrag nopan" draggable="true" src="${escapeHtml(selectedVideoUrl)}" preload="metadata" playsinline></video>`
      : `<div class="viewport-empty"><div class="camera-frame"></div><b>${escapeHtml(initialToolPreview?.empty ? (state.language === "en" ? "No tool input" : "입력 영상 없음") : tr.noPreviewTitle)}</b><span>${escapeHtml(initialToolPreview?.empty ? (state.language === "en" ? "Drag one video card from the right into this tool." : "오른쪽의 영상 카드를 한 개씩 이 도구에 드래그하세요.") : tr.noPreviewBody)}</span></div>`;
  const viewportModeLabel = snapshotForViewport ? hmbSnapshotViewportLabel(selectedSnapshot, tr) : (tr.preview || "Video");
  const snapshotDeleteEnabled = !runningOperation && !!selectedSnapshot;
  const initialProgress = hmbPickerProgressPresentation(state, runningOperation);
  const activityRows = hmbActivityLogRowsForDisplay(state);
  const priorOutlinerScroll = container.querySelector?.(".outliner-scroll");
  const priorOutlinerFocusPath = priorOutlinerScroll?.contains?.(priorOutlinerScroll.ownerDocument?.activeElement)
    ? clean(priorOutlinerScroll.ownerDocument?.activeElement?.closest?.("[data-group-path]")?.getAttribute?.("data-group-path"))
    : "";
  const outlinerRenderOptions = {
    scrollTop: Number(priorOutlinerScroll?.scrollTop || 0),
    viewportHeight: Number(priorOutlinerScroll?.clientHeight || 0),
    forcePath: priorOutlinerFocusPath,
  };
  const activityLogMarkup = hmbActivityLogHtml(activityRows, tr);
  const videoAssetMarkup = videoAssetCardsHtml(state, tr, initialLocked);
  const expandedPickerShotWorkspaceMarkup = hmbRenderVideoPickerShotWorkspace(
    state,
    tr,
    initialLocked,
    "expanded",
  );
  const compactPickerShotWorkspaceMarkup = hmbRenderVideoPickerShotWorkspace(
    state,
    tr,
    initialLocked,
    "compact",
  );
  const fixedTopActiveShot = hmbActivePickerWorkspace(state);
  const fixedTopSelectedCount = Math.min(
    Array.isArray(fixedTopActiveShot?.selected_video_uids)
      ? fixedTopActiveShot.selected_video_uids.length
      : 0,
    HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS,
  );
  const fixedTopAssetCount = hmbPickerWorkspaceAssetUids(fixedTopActiveShot).length;
  const elapsedText = hmbPickerElapsedText(hmbPickerElapsedClock(state).seconds);
  const sharedImportInputMarkup = `
          <input type="file" id="import-video-asset" data-picker-shared-import-input accept=".mp4,video/mp4" multiple hidden/>`;
  const fixedTopPaintMarkup = `<style>
    .hmbvp [data-render-locked="true"]:not(:has(.picker-shot-number[data-hmb-shot-check="true"])),.hmbvp [data-render-edit-disabled]{filter:grayscale(1)!important}
.hmbvp :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmbvp [data-picker-shot-row][data-render-locked="true"]{--shot-rgb:115,121,135!important;--shot-accent:#c7cbd2!important;--local-shot-accent:#8b929f!important;--local-shot-deep:#454b56!important}
    .hmbvp [data-render-locked="true"] .compact-shot-assets{filter:grayscale(1)}
    .hmbvp .picker-shot-lock{color:#f8dd9d;font-size:10px;white-space:nowrap}
    .hmbvp [data-picker-shot-badges]:empty{display:none}
    .hmbvp [data-render-edit-disabled]{filter:saturate(.30)}
    .hmbvp:has([data-picker-shot-bound="true"]) [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
      .hmbvp :is(button,input,select,textarea):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font-family:inherit}
      .hmbvp>.app-header.top[data-picker-toggle-surface="header"]{--hmb-primary-top:#F472B6;--hmb-primary-bottom:#BE185D;--hmb-primary-line:#F3A8CE;--hmb-focus:#22D3EE;--hmb-accent:#22D3EE;--hmb-glow:rgba(168,85,247,.16);--selection-rgb:244,114,182;--selection-deep-rgb:190,24,93;--selection-text:#F8C6DF;--selection-soft:#F3A8CE;--selection-strong:#FFE4F2;background:linear-gradient(90deg,rgba(72,35,101,.44),rgba(14,23,38,.92) 44%,rgba(6,9,18,.96))!important;background-color:#060912!important;border-bottom-color:rgba(148,163,184,.19)!important;box-shadow:none!important;filter:none!important;backdrop-filter:none!important;transition:none!important}
      .hmbvp>.app-header.top[data-picker-toggle-surface="header"] *:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){transition:none!important}.hmbvp>.app-header.top[data-picker-toggle-surface="header"] button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){box-shadow:none!important}.hmbvp>.app-header.top[data-picker-toggle-surface="header"] .brand-mark{border-color:rgba(34,211,238,.70)!important;background:rgba(8,145,178,.12)!important;color:#22D3EE!important;box-shadow:none!important}
      .hmbvp .hmb-native-identity,.hmbvp .hmb-native-actions{display:none;min-width:0;--node-header-text:#e8eef7}.hmbvp[data-hmb-native-header="active"]>.top>.brand{display:none}.hmbvp[data-hmb-native-header="active"]>.top>.hmb-native-identity{display:flex;align-items:center;flex:1;min-width:0}.hmbvp[data-hmb-native-header="active"]>.top>.hmb-native-actions{display:flex;align-items:center;flex:0 0 auto}.hmbvp .hmb-native-identity>div{min-width:0;max-width:100%}.hmbvp .hmb-native-actions svg{flex-shrink:0}.hmbvp[data-hmb-native-header="active"]>.top{cursor:grab}.hmbvp[data-hmb-native-header="active"]>.top:active{cursor:grabbing}
      .hmbvp>.app-header.top[data-picker-toggle-surface="header"][data-picker-view-transition-pending="true"]{cursor:progress!important}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"]>.picker-shot-tab.active{border-color:color-mix(in srgb,var(--local-shot-accent) 48%,#263449)!important;box-shadow:none!important}.hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-activate[aria-pressed="true"]{outline:2px solid var(--local-shot-accent)!important;outline-offset:-3px;border-radius:6px;box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--local-shot-accent) 38%,transparent)!important}
      .hmbvp.hmbvp-compact .compact-shot-row.active{border-color:rgba(var(--shot-rgb),.38)!important;box-shadow:none!important}.hmbvp.hmbvp-compact .compact-shot-row.active .compact-shot-head>.picker-shot-number{outline:2px solid var(--shot-accent)!important;outline-offset:2px;border-radius:4px;box-shadow:none!important}
    .hmbvp :is(button,select,input[type=range]):enabled:active:not([aria-disabled=true]){outline:2px solid var(--shot-accent,#8bbaff);outline-offset:-2px;transition:none!important}
    .hmbvp [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}
    .hmbvp [data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
    </style>`;
  const fixedTopMarkup = `${fixedTopPaintMarkup}<header class="app-header top group" data-picker-toggle-surface="header" aria-label="HMB VideoPicker">
        <div class="brand"><span class="brand-mark"></span><span>HMB VideoPicker</span></div><div class="hmb-native-identity" data-hmb-native-identity></div><div class="hmb-native-actions nodrag" data-hmb-native-actions></div>
        <div class="header-actions" data-no-picker-toggle>
          <span class="picker-active-shot-controls" data-picker-active-shot-controls="${escapeHtml(fixedTopActiveShot?.workspace_uuid || "")}"><b data-picker-shot-name>${escapeHtml(fixedTopActiveShot?.name || "Shot 1")}</b><button type="button" class="picker-shot-rename" data-picker-shot-rename="${escapeHtml(fixedTopActiveShot?.workspace_uuid || "")}" aria-label="Rename ${escapeHtml(fixedTopActiveShot?.name || "Shot 1")}" ${initialLocked ? "disabled" : ""}>✎</button></span>
          ${sharedImportInputMarkup}
        </div>
      </header>`;
  // Use the Shot row as the size container so a horizontal scrollbar cannot
  // resize its own contents. Its 93px non-video area includes the heading
  // (34), strip padding, separator and scrollbar (19), and card chrome (40).
  const compactPickerMarkup = `
    <style>
      .hmbvp-clip{width:100%;min-width:0;min-height:0;overflow:hidden;background:#090c16;box-sizing:border-box;display:flex;flex-direction:column}
      .hmbvp{--hmb-deep:#090c16;position:relative;width:100%;min-width:0;min-height:0;padding:0;display:flex;flex-direction:column;background:#0b1020;color:#dbe4ec;border:1px solid rgba(148,163,184,.22);border-radius:10px;overflow:hidden;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12px}
      .hmbvp *{box-sizing:border-box;min-width:0}.hmbvp button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp select:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font:inherit;color:inherit}.app-header{position:relative;z-index:30;height:58px;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 13px;background:linear-gradient(90deg,rgba(72,35,101,.44),rgba(14,23,38,.9) 44%);border-bottom:1px solid rgba(148,163,184,.22);user-select:none}.brand{display:flex;align-items:center;gap:12px;min-width:0;flex:1;font-size:15px;font-weight:850}.brand-mark{width:35px;height:35px;flex:0 0 35px;display:grid;place-items:center;border:1px solid var(--hmb-primary-line);border-radius:8px;background:rgba(var(--selection-rgb),.12)}.brand-mark:after{content:"VP";font-size:9px;font-weight:950}.header-actions{display:flex;align-items:center;gap:7px}.header-actions button,.header-actions select{height:31px;padding:0 9px;border:1px solid rgba(var(--selection-rgb),.42);border-radius:7px;background:#080d17;color:#eef2f7}.add-picker-shot-button{border-color:var(--hmb-primary-line)!important;background:linear-gradient(180deg,var(--hmb-primary-top),var(--hmb-primary-bottom))!important;color:#fff!important;font-weight:850}.shot-selector-wrap{display:flex;align-items:center;gap:5px}.shot-selector-label{font-size:9px;font-weight:900;letter-spacing:.12em;color:#8ea0b5}.shot-selector{min-width:132px;max-width:220px}.shot-selector-conflict{display:none}.compact-current-videos{margin:8px;padding:8px;min-height:0;flex:1 1 auto;display:flex;flex-direction:column;border:1px solid rgba(16,185,129,.58);border-radius:8px;background:linear-gradient(90deg,rgba(4,120,87,.22),rgba(6,78,59,.08));box-shadow:inset 0 0 0 1px rgba(52,211,153,.06)}
      .picker-shot-tabs{display:flex;align-items:stretch;gap:6px;overflow-x:auto;padding:0 0 7px}.picker-shot-tab{display:grid;grid-template-columns:30px minmax(72px,1fr) 34px 24px 26px 26px;align-items:center;gap:4px;flex:1 1 190px;min-width:190px;max-width:300px;height:36px;padding:3px;border:1px solid color-mix(in srgb,var(--local-shot-accent) 48%,#263449);border-radius:7px;background:color-mix(in srgb,var(--local-shot-deep) 16%,#0d1423)}.picker-shot-tab.active{border-color:var(--local-shot-accent);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--local-shot-accent) 38%,transparent)}.picker-shot-activate,.picker-shot-rename,.picker-shot-delete{height:28px;border:1px solid color-mix(in srgb,var(--local-shot-accent) 42%,#334155);border-radius:5px;background:#101827;color:#fff;cursor:pointer}.picker-shot-number{font-size:9px;font-weight:950}.picker-shot-name-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:10px;font-weight:800;color:#eef2f7}.picker-shot-binding-chip{height:20px;display:grid;place-items:center;border-left:3px solid var(--remote-shot-accent,#64748b);border-radius:4px;background:#111827;color:#aeb9c1;font-size:7px;font-weight:900}.picker-shot-video-count{font-size:8px;text-align:center;color:#a7f3d0}.picker-shot-actions{min-height:48px;display:flex;align-items:center;gap:9px;margin-bottom:7px}.picker-shot-actions .spacer{flex:1}.picker-shot-actions .shot-selector{background:#0b1320;border:1px solid rgba(var(--selection-rgb),.58);border-radius:6px;color:var(--selection-strong)}
      .compact-current-videos-title{color:#a7f3d0;font-size:11px;font-weight:900;letter-spacing:.08em}.video-selected-count{font-size:9px;color:#a7f3d0;font-variant-numeric:tabular-nums}.import-video-button{height:27px;padding:0 12px;border:1px solid #34d399;border-radius:6px;background:linear-gradient(180deg,#047857,#065f46);color:#ecfdf5;font-weight:850;cursor:pointer}.import-video-button:disabled{opacity:.45;cursor:not-allowed}.import-video-icon{display:none}
      @media (max-width:760px){.app-header{height:auto;min-height:58px;flex-wrap:wrap;padding:7px}.header-actions{width:100%}.shot-selector-wrap{flex:1}.shot-selector{width:100%;max-width:none}.compact-current-videos{margin:6px}}
      @media (prefers-reduced-motion:reduce){.hmbvp *{animation:none!important;transition:none!important}}
      .hmbvp .brand{font-size:15px;font-weight:800;letter-spacing:.01em;font-style:normal;line-height:normal}
      .hmbvp .shot-selector{flex:0 1 210px;width:210px;min-width:120px;max-width:210px;height:44px;font-size:13px;font-weight:800;font-style:normal;line-height:normal}
      .hmbvp.hmbvp-compact{box-sizing:border-box}.hmbvp.hmbvp-compact .compact-current-videos{margin:0;padding:0;min-height:0;flex:1 1 auto;display:flex;flex-direction:column;border:0;border-radius:0;background:#060912;box-shadow:none;overflow:visible}
      .hmbvp.hmbvp-compact .video-picker-compact-summary[data-picker-shot-layout="compact"]{position:relative;width:100%;flex:1 1 auto;min-height:0;display:flex!important;flex-direction:column!important;flex-wrap:nowrap!important;align-items:stretch!important;gap:6px;padding:6px;overflow-x:hidden!important;overflow-y:visible!important;border:0;background:#060912;cursor:default}
      .hmbvp.hmbvp-compact .compact-shot-row{position:relative;display:flex;container-type:size;flex:1 1 180px;flex-direction:column;align-items:stretch;gap:6px;width:100%;min-width:0;max-width:none;height:180px;min-height:180px;padding:6px;border:1px solid rgba(var(--shot-rgb),.38);border-radius:7px;background:linear-gradient(90deg,rgba(var(--shot-rgb),.17),rgba(8,13,23,.86))!important;color:#d9e6f3;box-shadow:none!important;overflow:hidden}.hmbvp.hmbvp-compact .compact-shot-row.empty{height:180px;min-height:180px}
      .hmbvp.hmbvp-compact .compact-shot-row.active{border-color:rgba(var(--shot-rgb),.38);box-shadow:none}
      .hmbvp.hmbvp-compact .compact-shot-head{height:28px;flex:0 0 28px;display:grid;grid-template-columns:34px minmax(90px,auto) minmax(120px,1fr) auto 28px minmax(64px,auto);align-items:center;gap:8px;padding:0 4px;cursor:pointer}.hmbvp.hmbvp-compact .compact-shot-head>.picker-shot-number{width:26px;height:22px;padding:0;display:grid;place-items:center;border:0;background:transparent;color:var(--shot-accent);font-size:9px;font-weight:950;cursor:pointer}.hmbvp.hmbvp-compact .compact-shot-head b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:10px}.hmbvp.hmbvp-compact .compact-shot-head span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8ea3b8;font-size:7px}.hmbvp.hmbvp-compact .compact-shot-head em{color:var(--shot-accent);font-size:8px;font-style:normal;text-align:center}.hmbvp.hmbvp-compact .compact-shot-head .compact-shot-rename{width:28px;min-width:28px;height:28px;padding:0;border-color:rgba(var(--shot-rgb),.52);background:rgba(var(--shot-rgb),.12);color:var(--shot-accent);font-size:12px}.hmbvp.hmbvp-compact .compact-shot-head .compact-shot-load{min-width:64px;height:28px;margin:0;padding:0 8px;border-color:rgba(var(--shot-rgb),.58);background:linear-gradient(180deg,rgba(var(--shot-rgb),.30),rgba(var(--shot-rgb),.14));color:#fff;box-shadow:none;font-size:8px}
      .hmbvp.hmbvp-compact .compact-shot-assets{--compact-thumb-height:calc(100cqh - 93px);--compact-card-width:calc(14px + var(--compact-thumb-height) * 16 / 9);--compact-card-height:calc(40px + var(--compact-thumb-height));height:132px;flex:1 1 132px;min-width:0;display:flex;align-items:center;gap:8px;padding:6px;overflow-x:auto;overflow-y:hidden;scrollbar-gutter:stable;border-top:1px solid rgba(var(--shot-rgb),.18)}.hmbvp.hmbvp-compact .compact-shot-assets.empty{height:132px;flex-basis:132px;display:grid;place-items:center;overflow:hidden}.hmbvp.hmbvp-compact .compact-shot-empty{color:#688096;font-size:8px}
      .hmbvp.hmbvp-compact .compact-shot-assets::-webkit-scrollbar{height:6px}
      .hmbvp.hmbvp-compact .compact-shot-assets::-webkit-scrollbar-thumb{background:#46556a;border-radius:3px}
      .hmbvp.hmbvp-compact .compact-shot-slot{position:relative;flex:0 0 auto;width:var(--compact-card-width);height:var(--compact-card-height);display:grid;grid-template-rows:var(--compact-thumb-height) 19px;gap:4px;padding:7px 6px 8px;border:1px solid rgba(var(--shot-rgb),.28);border-width:1px;border-radius:8px;background:rgba(5,9,16,.82);color:#74879a;overflow:hidden;transition:none}.hmbvp.hmbvp-compact .compact-shot-slot.selected{border-width:1px;border-color:var(--shot-accent);box-shadow:inset 0 0 0 1px rgba(var(--shot-rgb),.22);color:var(--shot-accent)}.hmbvp.hmbvp-compact .compact-shot-thumb{position:relative;width:100%;height:100%;display:grid;place-items:center;overflow:hidden;border-radius:6px;background:#050910}.hmbvp.hmbvp-compact .compact-shot-placeholder{width:100%;height:100%;display:grid;place-items:center;background:linear-gradient(135deg,rgba(var(--shot-rgb),.17),rgba(15,23,42,.84));color:rgba(var(--shot-rgb),.82)}.hmbvp.hmbvp-compact .compact-shot-placeholder i{font-size:8px;font-style:normal;font-weight:900;letter-spacing:.08em}.hmbvp.hmbvp-compact .compact-shot-thumb>.compact-video-poster,.hmbvp.hmbvp-compact .compact-shot-thumb>.video-asset-thumb-media{position:absolute;inset:0;z-index:1;width:100%;height:100%;display:block;object-fit:contain;background:#050910}.hmbvp.hmbvp-compact .compact-shot-thumb>.compact-video-poster[hidden]{display:none}.hmbvp.hmbvp-compact .compact-video-play{position:absolute;left:50%;top:50%;z-index:3;width:28px;height:28px;display:grid;place-items:center;transform:translate(-50%,-50%);padding:0;border:1px solid rgba(255,255,255,.34);border-radius:50%;background:rgba(5,8,18,.76);color:#fff;font-size:10px;cursor:pointer}.hmbvp.hmbvp-compact .compact-video-play[aria-pressed="true"]{border-color:var(--shot-accent);box-shadow:0 0 10px rgba(var(--shot-rgb),.34)}.hmbvp.hmbvp-compact .compact-shot-thumb>small{position:absolute;top:3px;left:3px;z-index:2;min-width:22px;padding:2px 3px;border-radius:3px;background:rgba(0,0,0,.76);color:var(--shot-accent);font-size:7px;font-weight:950;text-align:center}.hmbvp.hmbvp-compact .compact-shot-slot>b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#cbd8e5;font-size:7px;text-align:left}.hmbvp.hmbvp-compact .compact-shot-thumb>.selected-video-order{position:absolute;top:3px;right:3px;bottom:auto;left:auto;z-index:2;min-width:0;padding:2px 4px;border-radius:3px;background:var(--local-shot-deep);color:#fff;font-size:7px;font-style:normal;font-weight:950}
      .hmbvp.hmbvp-compact .compact-video-delete{position:absolute;top:3px;right:3px;z-index:4;width:22px;height:20px;padding:0;border:1px solid rgba(251,113,133,.62);border-radius:4px;background:rgba(136,19,55,.92);color:#fff1f3;font-size:12px;font-weight:900;line-height:18px;cursor:pointer}.hmbvp.hmbvp-compact .compact-video-delete:disabled{opacity:.42;cursor:not-allowed}.hmbvp.hmbvp-compact .compact-video-select-label{width:100%;height:19px;line-height:19px;padding:0 2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;border:0;background:transparent;color:#cbd8e5;font-size:10px;font-weight:800;text-align:left;cursor:pointer}.hmbvp.hmbvp-compact .compact-video-select-label[aria-pressed="true"]{color:var(--shot-accent)}.hmbvp.hmbvp-compact .compact-video-select-label:focus-visible{outline:1px solid var(--shot-accent);outline-offset:0}.hmbvp.hmbvp-compact .compact-video-select-label[aria-disabled="true"]{opacity:.45;cursor:not-allowed}
      .hmbvp.hmbvp-compact .compact-shot-slot[draggable="true"]{cursor:grab}.hmbvp.hmbvp-compact .compact-shot-slot.dragging{opacity:.5;transform:scale(.985)}.hmbvp.hmbvp-compact .compact-shot-slot.drop-target{border-color:var(--shot-accent);box-shadow:0 0 0 1px rgba(var(--shot-rgb),.42),0 0 14px rgba(var(--shot-rgb),.18)}
      .hmbvp .app-header .picker-active-shot-controls{display:flex;align-items:center;gap:5px;min-width:0;max-width:190px}.hmbvp .app-header .picker-active-shot-controls>b{max-width:112px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--selection-text);font-size:10px}.hmbvp .app-header .picker-active-shot-controls .picker-shot-rename,.hmbvp .app-header .picker-active-shot-controls .picker-shot-delete{width:29px;min-width:29px;height:29px;padding:0}.hmbvp .app-header .import-video-button{height:29px;margin:0;padding:0 10px}
      .hmbvp.hmbvp-compact>.app-header .picker-active-shot-controls,.hmbvp.hmbvp-compact>.app-header #import-video-button,.hmbvp.hmbvp-compact>.app-header .add-picker-shot-button{display:none!important}
    </style>
    <div class="hmbvp-clip nodrag"><div class="hmbvp hmbvp-compact" data-picker-view="compact" data-theme="${uiTheme}" data-shot-number="${shotPalette.number}" data-state-revision="${Number(state.state_revision || 0)}" data-canvas-motion="false" style="${shotPaletteStyle}">
      ${fixedTopMarkup}
      <section class="compact-current-videos" data-compact-current-videos aria-label="HMBVideoPickerLibrary Shots">${compactPickerShotWorkspaceMarkup.tabs}</section>
    </div></div>`;
  const pickerMarkup = `
    <style>
      .hmbvp-clip{width:100%;height:100%;min-width:0;min-height:0;max-width:none;max-height:none;overflow:hidden;background:#050812;box-sizing:border-box;display:flex;flex-direction:column;flex:1 1 auto}
      .hmbvp{--safe-x:16px;position:relative;width:100%;height:100%;min-width:0;min-height:960px;max-width:none;max-height:none;padding-left:var(--safe-x);padding-right:var(--safe-x);display:flex;flex-direction:column;flex:1 1 auto;background:#101820;color:#dbe4ec;border:1px solid rgba(148,163,184,.2);border-radius:11px;box-shadow:0 0 34px rgba(14,165,233,.12);overflow:hidden;resize:none;container-type:inline-size;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12px}
      .hmbvp *{box-sizing:border-box;min-width:0}.hmbvp button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp select:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp input:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp textarea:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font:inherit;pointer-events:auto}.hmbvp button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){color:inherit}.hmbvp .nodrag{touch-action:auto}.app-header{position:relative;z-index:30}.header-actions{position:relative;z-index:31}
      .setting-select{width:100%;height:27px;padding:0 8px;border:1px solid #2c3b46;border-radius:2px;background:#202d36;color:#d7dfe4;cursor:pointer;outline:0}.setting-select:disabled{opacity:.5;cursor:not-allowed}
      .hmbvp button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp input:not([data-hmb-native-identity] *,[data-hmb-native-actions] *),.hmbvp select:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){transition:border-color 50ms,color 50ms}
      .hmbvp .side-section,.hmbvp .viewport-panel{transition-property:background-color,border-color,opacity;transition-duration:140ms;transition-timing-function:ease}.viewport-panel.is-switching .viewport-stage{opacity:.78}.viewport-panel.is-switching .viewport-title small:after{content:" …"}
      .preview-load-status{position:absolute;z-index:8;left:12px;right:12px;bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:9px 11px;border:1px solid rgba(251,113,133,.72);border-radius:7px;background:rgba(64,14,26,.94);color:#ffe4e8;font-size:10px;line-height:1.35;box-shadow:0 8px 22px rgba(0,0,0,.36)}.preview-load-status[hidden]{display:none}.preview-load-status span{flex:1}.preview-load-status button{height:27px;flex:0 0 auto;padding:0 10px;border:1px solid rgba(255,255,255,.3);border-radius:5px;background:#71283a;color:#fff;cursor:pointer;font-weight:800}
      @media (prefers-reduced-motion:reduce){.hmbvp *{animation:none!important;transition:none!important}}
      .generate-playblast-toolbar{position:relative;z-index:22;min-height:42px;flex:0 0 42px;display:flex;align-items:center;padding:6px 10px;border-bottom:1px solid #2a353e;background:#151f27}.generate-playblast-toolbar .generate-button{height:29px;min-height:29px;line-height:27px}
      .snapshot-toolbar{position:relative;z-index:23;min-height:42px;display:grid;grid-template-columns:3fr 3fr minmax(112px,2fr);align-items:center;gap:8px;padding:6px 10px;border-bottom:1px solid #2a353e;background:#151f27}.snapshot-toolbar>button,.video-controls button{height:29px;padding:0 11px;border:1px solid #344550;border-radius:3px;background:#1a2833;color:#e4ebef;cursor:pointer}.snapshot-toolbar>button{min-width:0;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:27px}.snapshot-toolbar #create-snapshot{width:auto;min-width:0;background:#1c3c62;border-color:#2c5b8d}.snapshot-toolbar #delete-snapshot{width:auto;min-width:0;background:#4d2328;border-color:#774047}.snapshot-toolbar .output-camera-inline{width:100%;height:29px;min-width:0;min-height:29px;margin-left:0;display:grid;grid-template-columns:max-content minmax(0,1fr);align-items:center}.snapshot-toolbar .output-camera-label{white-space:nowrap;line-height:29px}.snapshot-toolbar .picker-camera-control{width:100%;height:29px;min-width:0;min-height:29px}.snapshot-toolbar .camera-fixed,.snapshot-toolbar .camera-dropdown{width:100%;height:29px;min-width:0;min-height:29px;max-height:29px;align-self:center}.snapshot-toolbar>button:disabled,.video-controls button:disabled{opacity:.4;cursor:not-allowed}.preview-video{display:block;width:100%;height:100%;object-fit:contain;background:#10161b}.video-seekbar{height:28px;flex:0 0 28px;display:flex;align-items:center;padding:4px 12px;background:#111a21;border-top:1px solid #2b363e}.video-seekbar input{width:100%;height:18px;margin:0;accent-color:#4c8fd7;cursor:pointer}.video-seekbar input:disabled{opacity:.35;cursor:not-allowed}.video-controls{height:44px;flex:0 0 44px;display:flex;align-items:center;justify-content:center;gap:6px;padding:6px 10px;background:#111a21}.video-controls .transport-button{width:38px;padding:0;font-weight:800}.frame-number-label{display:flex;align-items:center;gap:6px;margin-left:0;color:#cbd5dc;font-size:10px}.frame-number-label input{width:92px;height:29px;padding:0 7px;border:1px solid #344550;border-radius:3px;background:#0d151c;color:#fff;font-variant-numeric:tabular-nums}
      .app-header{height:68px;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 16px;background:linear-gradient(180deg,#121c25,#101820);border-bottom:1px solid #26313a}
      .brand{display:flex;align-items:center;gap:10px;min-width:0;flex:1 1 auto;font-size:19px;font-weight:700;color:#f3f6f8;white-space:nowrap;overflow:hidden}.brand>span:last-child{overflow:hidden;text-overflow:ellipsis}.brand-mark{width:30px;height:30px;flex:0 0 30px;border:2px solid #dfe7ed;transform:rotate(30deg);display:grid;place-items:center}.brand-mark:after{content:"H";transform:rotate(-30deg);font-size:13px}.header-actions{display:flex;align-items:center;justify-content:flex-end;flex:0 0 auto;gap:7px}.header-actions button,.header-actions select{height:30px;border:1px solid #33414d;background:#18232d;border-radius:3px;padding:0 10px;cursor:pointer;color:inherit}.shot-selector-wrap{display:flex;align-items:center;gap:6px}.shot-selector-label{font-size:10px;font-weight:800;letter-spacing:.12em;color:#8296a7}.shot-selector{min-width:150px;max-width:260px}.shot-selector-conflict{color:#fda4af;font-size:10px;font-weight:700}.header-actions .read-button{background:#1c3c62;border-color:#2c5b8d}.header-actions .stop-button{background:#4d2328;border-color:#774047}.header-actions button:disabled,.header-actions select:disabled{opacity:.4;cursor:not-allowed}
      .scene-load-bar{height:36px;flex:0 0 36px;display:grid;grid-template-columns:auto minmax(120px,1fr) auto auto max-content max-content max-content max-content;align-items:center;gap:6px;padding:3px 10px;background:#111a22;border-bottom:1px solid #293640}.scene-load-label{font-size:10px;font-weight:800;color:#aebbc4}.scene-path-input{height:25px;min-width:0;padding:0 9px;border:1px solid #33424e;border-radius:3px;background:#0d151c;color:#e2e8ed}.scene-path-input:focus{outline:0;border-color:#5797d1}.scene-load-bar button{height:25px;padding:0 10px;border:1px solid #3b4b57;border-radius:3px;background:#1a2833;color:#e1e8ed;cursor:pointer}.scene-load-bar .load-scene-button{background:#285b91;border-color:#346ba4;font-weight:800}.scene-load-bar button:disabled,.scene-path-input:disabled{opacity:.4;cursor:not-allowed}
      .main-grid{display:grid;grid-template-columns:minmax(230px,24%) minmax(420px,1fr) minmax(285px,26%);align-items:stretch;gap:8px;padding:8px;flex:1;min-height:0;overflow:auto;background:#0e161d}
      .center-stack{min-width:0;min-height:0;display:flex;flex-direction:column;gap:8px;overflow:hidden}.center-stack>.viewport-panel{height:auto;min-height:${HMB_PICKER_VIEWPORT_PANEL_MIN_HEIGHT}px;flex:1 1 0}.center-stack>.picker-bottom-row{height:${HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log}px;flex:0 0 ${HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log}px;min-height:${HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log}px;max-height:${HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log}px}
      .panel{min-width:0;min-height:0;background:#151f27;border:1px solid #2c3740;border-radius:10px;display:flex;flex-direction:column;overflow:hidden}.panel-title{height:34px;display:flex;align-items:center;padding:0 10px;border-bottom:1px solid #2b3740;background:#18232b;font-weight:700;color:#edf2f5}.panel-title.viewport-title{justify-content:center;text-align:center}.panel-title small{margin-left:5px;color:#aeb9c1;font-weight:500}.panel-title .grow{flex:1}
      .outliner-palette{padding:8px;border-bottom:1px solid #29343d;background:#111a21}.outliner-toolbar{display:flex;gap:6px;padding:8px;border-bottom:1px solid #29343d}.search-input{width:100%;height:29px;background:#101820;border:1px solid #2b3944;color:#dce5eb;padding:0 9px;border-radius:3px}.column-head{height:28px;display:flex;align-items:center;padding:0 8px;border-bottom:1px solid #2b353d;color:#b7c1c9;font-size:11px}.outliner-scroll{flex:1;min-height:0;overflow:auto;padding:3px}.outliner-list{display:flex;flex-direction:column}.outliner-virtual-spacer{width:1px;pointer-events:none}.outliner-row{display:flex;align-items:center;height:29px;min-height:29px;box-sizing:border-box;padding-right:5px;color:#d2d9df;border-radius:2px;cursor:pointer}.outliner-row:hover{background:#1c2a35}.outliner-row.selected{background:#25517e}.outliner-row.output-off{opacity:.48}.tree-toggle{width:19px;height:25px;border:0;background:transparent;padding:0;color:#a8b4bd;cursor:pointer}.tree-toggle.leaf{cursor:default}.eye-toggle{width:25px;height:25px;display:grid;place-items:center;border:0;background:transparent;padding:4px;cursor:pointer}.eye-toggle svg{width:17px;height:17px;fill:none;stroke:#68d26d;stroke-width:1.8}.eye-toggle.on svg circle{fill:#68d26d;stroke:none}.eye-toggle.off svg{stroke:#dd5c60}.node-icon{font-size:9px;color:#bcc6ce;margin-right:5px}.group-name{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ref-tag{font-size:9px;border:1px solid #5c6b76;border-radius:3px;padding:1px 4px;margin-right:5px;color:#adb8c0}.assigned-chip{width:14px;height:14px;border:1px solid rgba(255,255,255,.4);border-radius:2px;margin-right:6px}
      .viewport-panel{background:#131c23}.output-scope-inline{position:relative;z-index:20;min-height:38px;display:flex;align-items:center;justify-content:flex-start;gap:12px;padding:4px 10px;border-bottom:1px solid #2a353e;background:#151f27;white-space:nowrap;overflow:visible}.output-scope-title{font-size:10px;font-weight:800;color:#d7dfe5;flex:0 0 auto;text-align:center}.output-scope-options{display:flex;align-items:center;justify-content:flex-start;gap:14px;min-width:max-content}.output-scope-option{display:flex;align-items:center;gap:5px;font-size:10px;color:#d7dfe5;cursor:pointer}.output-scope-option input{margin:0;accent-color:#4c8fd7}.output-scope-option span{white-space:nowrap}.output-camera-inline{display:flex;align-items:center;gap:7px;margin-left:auto;flex:0 0 auto}.output-camera-label{font-size:10px;font-weight:800;color:#d7dfe5}.camera-fixed,.camera-dropdown{position:relative;min-width:200px}.camera-fixed{height:28px;display:flex;align-items:center;gap:7px;padding:0 9px;background:#111a21;border:1px solid #33414c;border-radius:3px}.camera-fixed b{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.camera-fixed em{font-size:9px;color:#79aee4;font-style:normal}.camera-fixed.disabled{opacity:.5}.camera-dropdown summary{list-style:none;height:29px;display:flex;align-items:center;gap:7px;padding:0 9px;background:#111a21;border:1px solid #33414c;border-radius:3px;cursor:pointer}.camera-dropdown summary::-webkit-details-marker{display:none}.camera-dropdown summary b{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.camera-menu{position:absolute;z-index:60;left:0;right:0;top:32px;max-height:240px;overflow:auto;background:#17232c;border:1px solid #3b4a56;box-shadow:0 8px 18px rgba(0,0,0,.5);padding:4px}.camera-menu button{width:100%;display:flex;justify-content:space-between;align-items:center;border:0;background:transparent;padding:8px;text-align:left;cursor:pointer}.camera-menu button:hover,.camera-menu button.active{background:#24415e}.camera-menu button span{font-size:9px;color:#9dacb6}.viewport-stage{position:relative;flex:1;min-height:0;background:radial-gradient(circle at 50% 44%,#5a5a59 0,#373b3d 36%,#20282d 80%);display:flex;align-items:center;justify-content:center;overflow:hidden}.preview-image{width:100%;height:100%;object-fit:contain;background:#232a2e}.viewport-empty{position:relative;width:82%;height:76%;border:1px solid #3fa578;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#b5c0c8;text-align:center;gap:7px;background:linear-gradient(180deg,rgba(255,255,255,.03),rgba(0,0,0,.08))}.viewport-empty .camera-frame{position:absolute;inset:5% 6%;border:1px solid rgba(65,173,124,.8)}.viewport-empty b,.viewport-empty span{position:relative;z-index:2}.viewport-empty span{max-width:420px;color:#93a0aa}.preview-nav{height:42px;flex:0 0 42px;border-top:1px solid #2b363e;background:#111a21;display:grid;grid-template-columns:38px minmax(0,1fr) 38px;align-items:center;gap:8px;padding:6px 10px}.preview-nav button{height:28px;border:1px solid #303e49;background:#1b2730;border-radius:3px;cursor:pointer;font-weight:800}.preview-nav button:disabled{opacity:.35;cursor:not-allowed}.preview-frame-label{min-width:0;text-align:center;color:#aeb9c1;font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .right-stack{display:flex;flex-direction:column;gap:8px;min-height:0;overflow:hidden;background:transparent}.side-section{position:relative;flex:0 0 auto;min-height:96px;background:#151f27;border:1px solid #2c3740;border-radius:10px;display:flex;flex-direction:column;overflow:hidden}.playblast-settings-section{min-height:150px}.video-assets-section{min-height:240px;flex:1 1 0}.section-head{height:34px;flex:0 0 34px;display:flex;align-items:center;padding:0 10px;border-bottom:1px solid #2c3740;background:#18232b;font-weight:700}.section-head .grow{flex:1}.section-head .section-tools{margin-left:auto;display:flex;align-items:center;gap:5px}.video-selected-count{margin-left:auto;color:#aeb9c1;font-size:10px;font-variant-numeric:tabular-nums}.import-video-button{height:24px;margin-left:8px;padding:0 8px;border:1px solid #35434e;border-radius:6px;background:#111a21;color:#dce5eb;cursor:pointer;font-size:9px}.activity-section{min-height:150px}.activity-section .section-head{justify-content:flex-start}.activity-clear{height:23px;border:1px solid #35434e;background:#111a21;color:#c7d0d7;border-radius:7px;padding:0 8px;cursor:pointer;font-size:9px}.activity-elapsed{min-width:74px;text-align:right;font-size:9px;color:#aeb9c1;font-variant-numeric:tabular-nums}.activity-body{flex:1;min-width:0;min-height:0;overflow:hidden;padding:0;background:#0e161d;contain:layout paint}.activity-log-view{display:block;width:100%;height:100%;min-width:0;min-height:0;max-width:100%;margin:0;padding:6px 8px;overflow-x:auto;overflow-y:auto;scrollbar-gutter:stable both-edges;color:#cbd5dc;background:transparent;font:10px/1.5 ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace;user-select:text;-webkit-user-select:text;pointer-events:auto}.activity-log-row{display:grid;grid-template-columns:68px 58px max-content;align-items:center;width:max-content;min-width:100%;height:18px;min-height:18px;max-height:18px;overflow:visible;white-space:nowrap;color:#cbd5dc}.activity-log-time{overflow:hidden;color:#7f8e99;font-variant-numeric:tabular-nums}.activity-log-level{overflow:hidden;font-weight:800}.activity-log-message{display:block;min-width:max-content;max-width:none;overflow:visible;text-overflow:clip;white-space:nowrap}.activity-log-row[data-level="ERROR"]{color:#fb7185}.activity-log-row[data-level="ERROR"] .activity-log-time{color:#fb7185}.activity-log-row[data-level="WARNING"]{color:#fbbf24}.activity-log-row[data-level="WARNING"] .activity-log-time{color:#d6a51d}.activity-log-row[data-level="SUCCESS"]{color:#4ade80}.activity-log-row[data-level="SUCCESS"] .activity-log-time{color:#3bbd6b}.activity-log-empty{padding:4px 0;color:#7f8e99;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.section-resize-handle{position:relative;left:auto;right:auto;bottom:auto;flex:0 0 10px;min-height:10px;height:10px;border-top:1px solid #2c3740;cursor:ns-resize;background:linear-gradient(90deg,transparent,rgba(148,163,184,.16),transparent);touch-action:none}.section-resize-handle:before{content:"";position:absolute;left:50%;top:3px;width:44px;height:3px;transform:translateX(-50%);border-radius:99px;background:rgba(148,163,184,.48)}.section-resize-handle:hover:before{background:#fff}.section-body{padding:9px}.side-section>.section-body{flex:1;min-height:0;overflow:auto;padding-bottom:9px}.palette-head{display:flex;flex-direction:column;align-items:stretch;gap:7px;min-width:0}.palette-group{display:grid;grid-template-columns:minmax(82px,92px) minmax(0,1fr);align-items:center;gap:6px;min-width:0}.palette-label{height:26px;min-width:0;display:flex;align-items:center;padding:0 7px;background:#26343f;border:1px solid #364652;border-radius:7px;color:#d5dde3;white-space:nowrap;font-size:10px}.palette-grid{display:flex;gap:4px;flex-wrap:wrap;min-width:0}.palette-button{width:20px;height:20px;border:2px solid transparent;border-radius:3px;cursor:pointer;padding:0}.palette-pattern-chip{position:relative;isolation:isolate;overflow:visible;width:20px;height:20px;flex:0 0 20px}.palette-pattern-chip>.palette-button{position:absolute;inset:0;z-index:1;width:20px;height:20px;background:transparent}.palette-pattern-visual{position:absolute;inset:0;z-index:0;border-radius:3px;transform:scale(1.1);transform-origin:center;pointer-events:none}.palette-pattern-chip>.palette-button:disabled+.palette-pattern-visual{opacity:.4}.palette-button.active{border-color:#f4f7f9;box-shadow:0 0 0 1px #111}.video-assets-body{flex:1;min-height:0;overflow:auto;padding:8px}.video-asset-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-content:start;gap:8px}.video-assets-empty{grid-column:1/-1;min-height:130px;display:grid;place-items:center;padding:16px;border:1px dashed #35434e;border-radius:8px;color:#8998a3;text-align:center}.video-asset-card{position:relative;overflow:hidden;border:1px solid var(--hmb-line-soft,#344550);border-radius:9px;background:linear-gradient(145deg,rgba(255,255,255,.025),rgba(255,255,255,.006)),var(--hmb-field,#101820);transition:border-color 60ms}.video-asset-card[draggable="true"]{cursor:grab}.video-asset-card.dragging{opacity:.5;transform:scale(.985)}.video-asset-card.drop-target{border-color:rgb(var(--selection-rgb));box-shadow:0 0 0 1px rgba(var(--selection-rgb),.35)}.video-asset-card.selected{border-color:rgb(var(--selection-rgb));background:linear-gradient(145deg,rgba(var(--selection-rgb),.12),var(--selection-card));box-shadow:0 0 0 1px rgba(var(--selection-rgb),.16),0 0 18px rgba(var(--selection-rgb),.12)}.video-asset-thumb{position:relative;aspect-ratio:16/9;overflow:hidden;background:#080d14}.video-asset-thumb-media{width:100%;height:100%;object-fit:cover;pointer-events:none}.video-asset-thumb-fallback{position:absolute;inset:0;display:grid;place-items:center;color:#667684;font-size:10px;font-weight:800}.video-asset-role,.selected-video-order{position:absolute;top:7px;padding:3px 6px;border-radius:5px;background:rgba(5,8,18,.82);color:#fff;font-size:9px;font-weight:800}.video-asset-role{left:7px}.selected-video-order{right:7px;color:var(--selection-strong)}.video-asset-play{position:absolute;left:50%;top:50%;width:38px;height:38px;transform:translate(-50%,-50%);display:grid;place-items:center;border:1px solid rgba(255,255,255,.30);border-radius:50%;background:rgba(5,8,18,.76);color:#fff;cursor:pointer}.video-asset-delete{position:absolute;right:7px;bottom:7px;width:26px;height:26px;border:1px solid rgba(251,113,133,.45);border-radius:6px;background:rgba(76,5,25,.80);color:#ffe4e8;cursor:pointer}.video-asset-copy{padding:8px}.video-asset-copy>b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:#edf2f5}.video-asset-footer{display:flex;align-items:center;gap:6px;margin-top:6px}.video-asset-footer>span{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8f9da7;font-size:9px}.video-asset-footer button,.video-order-actions button{height:25px;padding:0 7px;border:1px solid #35434e;border-radius:6px;background:#111a21;color:#dce5eb;cursor:pointer;font-size:9px}.video-order-actions{display:flex;justify-content:flex-end;gap:4px;margin-top:5px}.video-order-hint{flex:0 0 auto;padding:5px 8px;border-top:1px solid #2c3740;color:#7f8e99;font-size:9px;text-align:center}
      .radio-list{display:flex;flex-direction:column;gap:9px}.radio-row{display:grid;grid-template-columns:18px 1fr;align-items:start;cursor:pointer}.radio-row input{margin-top:3px;accent-color:#4c8fd7}.radio-row b{display:block;font-size:11px}.radio-row span{display:block;font-size:9px;color:#8f9ca6;margin-top:2px}.settings-action{position:sticky;top:0;z-index:4;padding:0 0 8px;background:linear-gradient(180deg,var(--hmb-panel-top,#151f27) 82%,rgba(21,31,39,0));}.settings-action .setting-checks{margin-top:7px}.settings-grid{display:grid;grid-template-columns:78px minmax(0,1fr);gap:7px 8px;align-items:center;font-size:10px}.setting-value{height:27px;display:flex;align-items:center;padding:0 8px;background:#202d36;border:1px solid #2c3b46;color:#d7dfe4;border-radius:2px}.setting-value.split{justify-content:space-between}.setting-checks{display:flex;gap:12px;margin-top:0;font-size:9px;color:#aab6bf}.setting-checks label{display:flex;align-items:center;gap:5px}.setting-checks input{accent-color:#4c8fd7}.generate-button{width:100%;height:34px;margin:0;border:1px solid #346ba4;background:#285b91;color:#fff;font-weight:700;cursor:pointer}.generate-button:disabled,.palette-button:disabled{opacity:.4;cursor:not-allowed}
      .outliner-smooth{flex:0 0 22px;width:22px;height:22px;padding:0;border:1px solid transparent;border-radius:4px;background:transparent;color:#88d4f0;font:inherit;font-weight:700;cursor:pointer}.outliner-smooth[aria-pressed="false"]{color:#837e91;text-decoration:line-through}.outliner-smooth[aria-pressed="mixed"]{color:#e1b674}.outliner-smooth:hover:not(:disabled),.outliner-smooth:focus-visible{border-color:currentColor}.outliner-smooth:disabled{opacity:.45;cursor:default}
      .outliner-color-clear{flex:0 0 22px;width:22px;height:22px;padding:3px;border:1px solid transparent;border-radius:4px;background:transparent;color:#fb7185;cursor:pointer;display:flex;align-items:center;justify-content:center}.outliner-color-clear svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;pointer-events:none}.outliner-color-clear:not(:disabled):hover{background:rgba(251,113,133,.14);border-color:rgba(251,113,133,.5)}.outliner-color-clear:disabled{color:var(--hmb-muted,#8998a3);opacity:.3;cursor:default}
      .empty-pane{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;color:#8998a3;text-align:center;padding:20px}.empty-pane b{color:#c9d2d8}
      .video-asset-grid{grid-template-columns:repeat(auto-fill,minmax(132px,1fr))}
      .video-asset-thumb{cursor:pointer;outline:0}.video-asset-thumb:focus-visible{box-shadow:inset 0 0 0 2px var(--hmb-focus),inset 0 0 18px var(--hmb-glow)}.video-asset-thumb.is-playing .video-asset-play{border-color:var(--hmb-focus);background:rgba(5,8,18,.88);box-shadow:0 0 14px var(--hmb-glow)}.video-asset-play{z-index:3;pointer-events:none;font-size:15px;font-weight:900}.video-asset-delete{top:7px;right:7px;bottom:auto;z-index:5}.selected-video-order{top:auto;right:7px;bottom:7px}.video-asset-copy{display:grid;gap:3px;padding:7px 8px 8px}.video-asset-title{display:block;width:100%;min-width:0;padding:0;border:0;background:transparent;color:#edf2f5;font:inherit;font-size:11px;font-weight:800;text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer}.video-asset-title:not(:disabled):hover{color:var(--selection-strong)}.video-asset-title:disabled{opacity:.48;cursor:not-allowed}.video-asset-details{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8f9da7;font-size:9px}.import-video-button{display:inline-flex;align-items:center;justify-content:center;gap:5px;font-weight:800}.import-video-icon{width:12px;height:12px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
      .video-asset-card.selected{border-width:2px;border-color:rgb(var(--selection-rgb));box-shadow:0 0 0 2px rgba(var(--selection-rgb),.82),0 0 28px rgba(var(--selection-rgb),.62),inset 0 0 16px rgba(var(--selection-rgb),.12)}.video-asset-copy{min-height:52px;cursor:pointer;outline:0}.video-asset-copy:not([aria-disabled="true"]):hover{background:rgba(var(--selection-rgb),.12)}.video-asset-copy:focus-visible{background:rgba(var(--selection-rgb),.14);box-shadow:inset 0 0 0 2px var(--hmb-focus)}.video-asset-copy[aria-disabled="true"]{cursor:not-allowed;opacity:.48}.video-asset-title,.video-asset-details{pointer-events:none}.video-asset-title{cursor:inherit}
      .video-asset-thumb{cursor:inherit}.video-asset-play{pointer-events:auto}.video-asset-role,.selected-video-order{pointer-events:none}
      .hmbvp .video-asset-play,.hmbvp.hmbvp-compact .compact-video-play{touch-action:manipulation;user-select:none;transition:none}.hmbvp.hmbvp-compact .compact-video-play{width:34px;height:34px;font-size:11px}
      /* Keep the card border box invariant across selection. A late 1px -> 2px
         border change shifts the thumbnail/copy content and is perceived as
         a shake even though the grid's outer track does not resize. */
      .hmbvp:not(.hmbvp-compact) .video-asset-card{border-width:2px;transition:none}
      @container(max-width:1250px){
        .main-grid{grid-template-columns:280px minmax(420px,1fr);grid-template-rows:minmax(${HMB_PICKER_VIEWPORT_PANEL_MIN_HEIGHT + HMB_RIGHT_SECTION_DEFAULT_HEIGHTS.log + 8}px,1fr) auto}
        .right-stack{grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr);min-height:min-content;overflow:visible}
      }
      @container(max-width:930px){.hmbvp{--safe-x:12px}}
      @container(max-width:620px){.hmbvp{--safe-x:6px}}


      /* Shared UI theme follower. Color-only overrides preserve the original layout and behavior. */
      .hmbvp[data-theme="P"]{--hmb-shell:#090c16;--hmb-deep:#060912;--hmb-work:#070b13;--hmb-panel-top:#101523;--hmb-panel-bottom:#090e18;--hmb-head-top:#2b173e;--hmb-head-mid:#171329;--hmb-head-bottom:#0e1422;--hmb-line:rgba(148,163,184,.20);--hmb-line-soft:rgba(148,163,184,.14);--hmb-field:#070c15;--hmb-hover:rgba(34,211,238,.09);--hmb-selected:linear-gradient(90deg,rgba(190,24,93,.30),rgba(88,28,135,.24));--hmb-primary-top:rgba(190,24,93,.68);--hmb-primary-bottom:rgba(88,28,135,.58);--hmb-primary-line:rgba(244,114,182,.72);--hmb-secondary:#a855f7;--hmb-focus:#22d3ee;--hmb-accent:#22d3ee;--hmb-accent-2:#f472b6;--hmb-text:#e6edf7;--hmb-muted:#8fa3b8;--hmb-glow:rgba(168,85,247,.16);--selection-rgb:244,114,182;--selection-deep-rgb:190,24,93;--selection-secondary-rgb:217,70,239;--selection-text:#f8c6df;--selection-soft:#f3a8ce;--selection-strong:#ffe4f2;--selection-card:rgba(61,23,49,.60)}
      .hmbvp[data-theme="T"]{--hmb-shell:#091525;--hmb-deep:#050a12;--hmb-work:#07111d;--hmb-panel-top:#0c1b2e;--hmb-panel-bottom:#07111d;--hmb-head-top:#153a63;--hmb-head-mid:#0f2947;--hmb-head-bottom:#081827;--hmb-line:rgba(96,165,250,.25);--hmb-line-soft:rgba(96,165,250,.15);--hmb-field:#07111d;--hmb-hover:rgba(56,189,248,.13);--hmb-selected:linear-gradient(90deg,rgba(37,99,235,.48),rgba(14,116,144,.28));--hmb-primary-top:#2563eb;--hmb-primary-bottom:#174ea6;--hmb-primary-line:#60a5fa;--hmb-secondary:#38bdf8;--hmb-focus:#38bdf8;--hmb-accent:#38bdf8;--hmb-accent-2:#60a5fa;--hmb-text:#e7f3ff;--hmb-muted:#89a5c2;--hmb-glow:rgba(37,99,235,.20);--selection-rgb:56,189,248;--selection-deep-rgb:3,105,161;--selection-secondary-rgb:37,99,235;--selection-text:#bae6fd;--selection-soft:#7dd3fc;--selection-strong:#e0f2fe;--selection-card:rgba(12,48,78,.62)}
      .hmbvp[data-theme]{background:radial-gradient(circle at 50% -12%,var(--hmb-glow),transparent 40%),linear-gradient(180deg,var(--hmb-shell),#070b12);color:#fff;border-color:var(--hmb-line);box-shadow:0 12px 34px rgba(0,0,0,.28),inset 0 0 0 1px rgba(255,255,255,.025)}
      .hmbvp[data-theme] .app-header{background:linear-gradient(180deg,var(--hmb-head-top) 0%,var(--hmb-head-mid) 42%,var(--hmb-head-bottom) 100%);border-bottom-color:var(--hmb-line)}
      .hmbvp[data-theme] .main-grid{background:radial-gradient(circle at 52% 0%,var(--hmb-glow),transparent 38%),linear-gradient(180deg,var(--hmb-work),#070b12)}
      .hmbvp[data-theme] .panel,.hmbvp[data-theme] .side-section,.hmbvp[data-theme] .viewport-panel{background:linear-gradient(180deg,var(--hmb-panel-top),var(--hmb-panel-bottom));border-color:var(--hmb-line);box-shadow:0 9px 24px rgba(0,0,0,.16)}
      .hmbvp[data-theme] .panel-title,.hmbvp[data-theme] .section-head,.hmbvp[data-theme] .output-scope-inline,.hmbvp[data-theme] .preview-nav{background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.012)),linear-gradient(180deg,var(--hmb-head-mid),var(--hmb-head-bottom));border-color:var(--hmb-line)}
      .hmbvp[data-theme] .brand,.hmbvp[data-theme] .brand-mark:after,.hmbvp[data-theme] .output-scope-title,.hmbvp[data-theme] .output-scope-option,.hmbvp[data-theme] .panel-title,.hmbvp[data-theme] .panel-title small,.hmbvp[data-theme] .section-head,.hmbvp[data-theme] .column-head,.hmbvp[data-theme] .outliner-row,.hmbvp[data-theme] .tree-toggle,.hmbvp[data-theme] .node-icon,.hmbvp[data-theme] .group-name,.hmbvp[data-theme] .ref-tag,.hmbvp[data-theme] .camera-fixed,.hmbvp[data-theme] .camera-fixed span,.hmbvp[data-theme] .camera-fixed b,.hmbvp[data-theme] .camera-fixed em,.hmbvp[data-theme] .camera-dropdown summary,.hmbvp[data-theme] .camera-dropdown summary span,.hmbvp[data-theme] .camera-dropdown summary b,.hmbvp[data-theme] .camera-menu button,.hmbvp[data-theme] .camera-menu button span,.hmbvp[data-theme] .viewport-empty,.hmbvp[data-theme] .viewport-empty span,.hmbvp[data-theme] .preview-frame-label,.hmbvp[data-theme] .palette-label,.hmbvp[data-theme] .radio-row,.hmbvp[data-theme] .radio-row span,.hmbvp[data-theme] .settings-grid,.hmbvp[data-theme] .setting-value,.hmbvp[data-theme] .setting-checks,.hmbvp[data-theme] .empty-pane,.hmbvp[data-theme] .empty-pane b{color:#fff}
      .hmbvp[data-theme] .panel-title small,.hmbvp[data-theme] .column-head,.hmbvp[data-theme] .camera-fixed span,.hmbvp[data-theme] .camera-dropdown summary span,.hmbvp[data-theme] .camera-menu button span,.hmbvp[data-theme] .preview-frame-label,.hmbvp[data-theme] .radio-row span,.hmbvp[data-theme] .setting-checks{opacity:.72}
      .hmbvp[data-theme] .brand-mark{border-color:rgba(255,255,255,.88)}
      .hmbvp[data-theme] .step{color:rgba(255,255,255,.72)}
      .hmbvp[data-theme] .header-actions button,.hmbvp[data-theme] .activity-clear,.hmbvp[data-theme] .import-video-button,.hmbvp[data-theme] .search-input,.hmbvp[data-theme] .camera-fixed,.hmbvp[data-theme] .camera-dropdown summary,.hmbvp[data-theme] .palette-label,.hmbvp[data-theme] .setting-value,.hmbvp[data-theme] .preview-nav button{background:linear-gradient(180deg,rgba(255,255,255,.035),rgba(255,255,255,.008)),var(--hmb-field);border-color:var(--hmb-line-soft);color:#fff}
      .hmbvp[data-theme] .header-actions .read-button,.hmbvp[data-theme] .generate-button,.hmbvp[data-theme] .import-video-button{background:linear-gradient(180deg,var(--hmb-primary-top),var(--hmb-primary-bottom));border-color:var(--hmb-primary-line);color:#fff}
      .hmbvp[data-theme] .header-actions .stop-button{background:linear-gradient(180deg,#71353c,#492329);border-color:#8d5058;color:#fff}
      .hmbvp[data-theme] .snapshot-toolbar #create-snapshot{background:linear-gradient(180deg,var(--hmb-primary-top),var(--hmb-primary-bottom));border-color:var(--hmb-primary-line);color:#fff}
      .hmbvp[data-theme] .snapshot-toolbar #delete-snapshot{background:linear-gradient(180deg,#71353c,#492329);border-color:#8d5058;color:#fff}
      .hmbvp[data-theme] .search-input::placeholder{color:rgba(255,255,255,.52)}
      .hmbvp[data-theme] .search-input:focus{border-color:var(--hmb-focus);box-shadow:0 0 0 1px var(--hmb-focus),0 0 16px var(--hmb-glow)}
      .hmbvp[data-theme] .outliner-palette,.hmbvp[data-theme] .outliner-toolbar,.hmbvp[data-theme] .column-head{border-color:var(--hmb-line-soft)}
      .hmbvp[data-theme] .outliner-row:hover{background:var(--hmb-hover)}
      .hmbvp[data-theme] .outliner-row.selected{background:var(--hmb-selected)}
      .hmbvp[data-theme] .viewport-stage{background:radial-gradient(circle at 50% 34%,rgba(255,255,255,.16),rgba(255,255,255,.04) 30%,transparent 48%),linear-gradient(180deg,var(--hmb-panel-top),var(--hmb-panel-bottom))}
      .hmbvp[data-theme] .viewport-empty{border-color:var(--hmb-focus);background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.01))}
      .hmbvp[data-theme] .viewport-empty .camera-frame{border-color:rgba(255,255,255,.36)}
      .hmbvp[data-theme] .camera-menu{background:linear-gradient(180deg,var(--hmb-panel-top),var(--hmb-panel-bottom));border-color:var(--hmb-line);box-shadow:0 8px 18px rgba(0,0,0,.5)}
      .hmbvp[data-theme] .camera-menu button:hover,.hmbvp[data-theme] .camera-menu button.active{background:var(--hmb-hover)}
      .hmbvp .palette-head{container-type:inline-size;gap:9px}
      .hmbvp .palette-group{grid-template-columns:44px minmax(0,1fr);gap:6px}
      .hmbvp .palette-head .palette-group .palette-label{border:0;background:none;box-shadow:none;color:#ced9eb;padding:0;height:auto;font-size:11px;font-weight:600}
      .hmbvp .palette-grid{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:5px}
      .hmbvp .palette-grid[data-palette-kind="object"]{grid-template-columns:repeat(5,minmax(0,1fr))}
      .hmbvp .palette-button,.hmbvp .palette-pattern-chip,.hmbvp .palette-pattern-chip>.palette-button{box-sizing:border-box;width:100%;height:23px;min-width:0;border-radius:6px}
      .hmbvp .palette-pattern-visual{transform:none;border-radius:6px}
      .hmbvp .palette-button{border:1px solid rgba(255,255,255,.17);box-shadow:inset 0 -1px 2px #0002}
      .hmbvp .palette-button:enabled:hover,.hmbvp .palette-button:focus-visible{outline:2px solid #9ddaff;outline-offset:1px}
      .hmbvp[data-theme] .palette-button.active,.hmbvp .palette-button.active{border-color:#131c2b;box-shadow:0 0 0 2px #fff}
      .hmbvp .palette-button:disabled,.hmbvp .palette-pattern-chip>.palette-button:disabled+.palette-pattern-visual{opacity:.65}
      @container (max-width: 283px){.hmbvp .palette-group{grid-template-columns:minmax(0,1fr);gap:4px}.hmbvp .palette-grid{gap:4px}}
      .hmbvp [data-selected-marker-label]{margin-left:auto;font-variant-numeric:tabular-nums}
      .hmbvp[data-theme] .radio-row input,.hmbvp[data-theme] .setting-checks input{accent-color:var(--hmb-accent)}
      .hmbvp .app-header{border-radius:10px 10px 0 0}

      /* ImageAsset-aligned visual language. These late overrides are deliberately
         paint-only: control identity, geometry, state, and interaction stay intact. */
      .hmbvp[data-theme]{background:radial-gradient(circle at 8% -10%,var(--hmb-glow),transparent 34%),linear-gradient(180deg,var(--hmb-shell),var(--hmb-deep));color:var(--hmb-text);border-color:var(--hmb-line);box-shadow:0 18px 44px rgba(0,0,0,.34),inset 0 0 0 1px rgba(255,255,255,.025)}
      .hmbvp[data-theme] .app-header{background:radial-gradient(circle at 8% -45%,var(--hmb-glow),transparent 52%),linear-gradient(90deg,var(--hmb-head-top),var(--hmb-head-mid) 42%,var(--hmb-head-bottom));border-bottom-color:var(--hmb-line);box-shadow:inset 0 -1px 0 rgba(255,255,255,.018)}
      .hmbvp[data-theme] .main-grid{background:radial-gradient(circle at 8% -8%,var(--hmb-glow),transparent 35%),linear-gradient(180deg,var(--hmb-work),var(--hmb-deep))}
      .hmbvp[data-theme] .panel,.hmbvp[data-theme] .side-section,.hmbvp[data-theme] .viewport-panel{background:linear-gradient(145deg,var(--hmb-panel-top),var(--hmb-panel-bottom));border-color:var(--hmb-line);box-shadow:0 10px 26px rgba(0,0,0,.20),inset 0 1px 0 rgba(255,255,255,.018)}
      .hmbvp[data-theme] .panel-title,.hmbvp[data-theme] .section-head,.hmbvp[data-theme] .output-scope-inline,.hmbvp[data-theme] .preview-nav{background:linear-gradient(180deg,rgba(255,255,255,.038),rgba(255,255,255,.008)),var(--hmb-panel-top);border-color:var(--hmb-line-soft)}
      .hmbvp[data-theme] .brand{color:var(--hmb-text);font-size:15px;font-weight:800;letter-spacing:.01em}
      .hmbvp[data-theme] .brand-mark{border-width:1px;border-style:solid;border-radius:8px;transform:none;box-shadow:inset 0 0 0 1px rgba(255,255,255,.025)}
      .hmbvp[data-theme] .brand-mark:after{content:"VP";transform:none;font-size:9px;font-weight:950;letter-spacing:.04em}
      .hmbvp[data-theme] .brand-mark{border-color:var(--hmb-primary-line);background:rgba(var(--selection-rgb),.12);color:var(--hmb-accent);box-shadow:inset 0 0 0 1px rgba(255,255,255,.025),0 0 13px var(--hmb-glow)}
      .hmbvp[data-theme] .shot-selector{border-color:rgba(var(--selection-rgb),.58);background:linear-gradient(180deg,rgba(var(--selection-rgb),.18),rgba(var(--selection-deep-rgb),.14)),var(--hmb-field);color:var(--selection-strong);box-shadow:0 0 12px var(--hmb-glow)}
      .hmbvp[data-theme] .shot-selector:focus{border-color:var(--hmb-focus);box-shadow:0 0 0 1px var(--hmb-focus),0 0 15px var(--hmb-glow)}
      .hmbvp[data-theme] .panel-title,.hmbvp[data-theme] .section-head{color:var(--hmb-text);font-weight:800;letter-spacing:.025em}
      .hmbvp[data-theme] .panel-title small,.hmbvp[data-theme] .column-head,.hmbvp[data-theme] .camera-fixed span,.hmbvp[data-theme] .camera-dropdown summary span,.hmbvp[data-theme] .camera-menu button span,.hmbvp[data-theme] .preview-frame-label,.hmbvp[data-theme] .radio-row span,.hmbvp[data-theme] .setting-checks,.hmbvp[data-theme] .scene-load-label,.hmbvp[data-theme] .frame-number-label,.hmbvp[data-theme] .video-selected-count,.hmbvp[data-theme] .video-order-hint{color:var(--hmb-muted)}
      .hmbvp[data-theme] .scene-load-bar,.hmbvp[data-theme] .snapshot-toolbar,.hmbvp[data-theme] .generate-playblast-toolbar,.hmbvp[data-theme] .video-seekbar,.hmbvp[data-theme] .video-controls,.hmbvp[data-theme] .frame-info-strip{background:linear-gradient(180deg,rgba(255,255,255,.022),rgba(255,255,255,.004)),var(--hmb-field);border-color:var(--hmb-line-soft)}
      .hmbvp[data-theme] .activity-body{background:var(--hmb-deep)}
      .hmbvp[data-theme] .activity-log-view{color:var(--hmb-text)}
      .activity-section .section-head>.grow{display:flex;align-items:center;gap:8px;min-width:0;white-space:nowrap}.activity-progress{min-width:0;overflow:hidden;text-overflow:ellipsis;color:var(--hmb-text);font-variant-numeric:tabular-nums}
      .generate-playblast-toolbar #run-video{flex:1 1 100%;width:100%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .hmbvp .picker-progress-overlay{
        position:absolute;inset:0;z-index:3;pointer-events:none;user-select:none;
        display:grid;place-content:center;justify-items:center;gap:10px;
        background:rgba(7,12,25,.62);text-shadow:none;filter:none;
      }
      .hmbvp .picker-progress-overlay[hidden]{display:none}
      .hmbvp .viewport-stage:has(.picker-progress-overlay:not([hidden])) .viewport-empty :is(b,span){visibility:hidden}
      .hmbvp [data-picker-progress-percent]{
        font:800 clamp(52px,12cqi,110px)/1 "Arial Rounded MT Bold",ui-rounded,"Segoe UI Black",system-ui,sans-serif;
        font-variant-numeric:tabular-nums;letter-spacing:-.025em;color:#68f5d3;
        text-shadow:none;filter:none;
      }
      .hmbvp [data-picker-progress-percent]:empty{display:none}
      .hmbvp [data-picker-progress-stage]{
        padding:5px 15px;border-radius:18px;background:rgba(8,13,27,.92);color:#fcfcff;
        border:1px solid var(--hmb-accent);font-size:clamp(12px,2cqi,16px);font-weight:700;
      }
      .hmbvp[data-theme] .scene-path-input,.hmbvp[data-theme] .scene-load-bar button,.hmbvp[data-theme] .original-preview-toggle,.hmbvp[data-theme] .mask-playblast-toggle,.hmbvp[data-theme] .depth-playblast-toggle,.hmbvp[data-theme] .motion-guide-toggle,.hmbvp[data-theme] .setting-select,.hmbvp[data-theme] .video-controls button,.hmbvp[data-theme] .frame-number-label input,.hmbvp[data-theme] .snapshot-toolbar>button,.hmbvp[data-theme] .header-actions button,.hmbvp[data-theme] .activity-clear,.hmbvp[data-theme] .import-video-button,.hmbvp[data-theme] .search-input,.hmbvp[data-theme] .camera-fixed,.hmbvp[data-theme] .camera-dropdown summary,.hmbvp[data-theme] .palette-label,.hmbvp[data-theme] .setting-value,.hmbvp[data-theme] .preview-nav button,.hmbvp[data-theme] .video-asset-footer button,.hmbvp[data-theme] .video-order-actions button{border-color:var(--hmb-line-soft);border-radius:7px;background:linear-gradient(180deg,rgba(255,255,255,.032),rgba(255,255,255,.006)),var(--hmb-field);color:var(--hmb-text);box-shadow:inset 0 1px 0 rgba(255,255,255,.018)}
      .hmbvp[data-theme] button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){letter-spacing:.01em}
      .hmbvp[data-theme] .scene-load-bar .load-scene-button,.hmbvp[data-theme] .snapshot-toolbar #create-snapshot,.hmbvp[data-theme] .generate-button,.hmbvp[data-theme] .import-video-button{border-color:var(--hmb-primary-line);border-radius:7px;background:linear-gradient(180deg,var(--hmb-primary-top),var(--hmb-primary-bottom));color:#fff;box-shadow:0 0 14px var(--hmb-glow),inset 0 1px 0 rgba(255,255,255,.10)}
      .hmbvp[data-theme] .header-actions .stop-button,.hmbvp[data-theme] .snapshot-toolbar #delete-snapshot,.hmbvp[data-theme] .video-asset-delete{border-color:rgba(251,113,133,.50);background:linear-gradient(180deg,rgba(159,18,57,.74),rgba(76,5,25,.84));color:#ffe4e8;box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
      .hmbvp[data-theme] .scene-path-input:focus,.hmbvp[data-theme] .setting-select:focus,.hmbvp[data-theme] .frame-number-label input:focus,.hmbvp[data-theme] .search-input:focus,.hmbvp[data-theme] .camera-dropdown summary:focus-visible,.hmbvp[data-theme] button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *):focus-visible{outline:0;border-color:var(--hmb-focus);box-shadow:0 0 0 1px var(--hmb-focus),0 0 14px var(--hmb-glow)}
      .hmbvp[data-theme] .scene-load-bar button:not(:disabled):hover,.hmbvp[data-theme] .generate-playblast-toolbar .generate-button:not(:disabled):hover,.hmbvp[data-theme] .video-controls button:not(:disabled):hover,.hmbvp[data-theme] .snapshot-toolbar>button:not(:disabled):hover,.hmbvp[data-theme] .header-actions button:not(:disabled):hover,.hmbvp[data-theme] .preview-nav button:not(:disabled):hover,.hmbvp[data-theme] .activity-clear:not(:disabled):hover,.hmbvp[data-theme] .import-video-button:not(:disabled):hover,.hmbvp[data-theme] .video-asset-footer button:not(:disabled):hover,.hmbvp[data-theme] .video-order-actions button:not(:disabled):hover{border-color:var(--hmb-focus);color:#fff;box-shadow:0 0 12px var(--hmb-glow)}
      .hmbvp[data-theme] .outliner-row.selected{background:var(--hmb-selected);box-shadow:inset 2px 0 0 var(--hmb-accent-2),0 0 12px var(--hmb-glow)}
      .hmbvp[data-theme] .outliner-row:hover{background:var(--hmb-hover)}
      .hmbvp[data-theme] .video-seekbar input,.hmbvp[data-theme] .output-scope-option input,.hmbvp[data-theme] .original-preview-toggle input,.hmbvp[data-theme] .mask-playblast-toggle input,.hmbvp[data-theme] .depth-playblast-toggle input,.hmbvp[data-theme] .motion-guide-toggle input,.hmbvp[data-theme] .radio-row input,.hmbvp[data-theme] .setting-checks input{accent-color:var(--hmb-accent)}
      .hmbvp[data-theme] .viewport-empty{border-color:var(--hmb-focus);box-shadow:inset 0 0 0 1px rgba(255,255,255,.018),0 0 18px var(--hmb-glow)}
      .hmbvp[data-theme] .viewport-empty .camera-frame{border-color:color-mix(in srgb,var(--hmb-focus) 58%,transparent)}
      .hmbvp[data-theme] .section-resize-handle{border-color:var(--hmb-line-soft);background:linear-gradient(90deg,transparent,var(--hmb-line-soft),transparent)}
      .hmbvp[data-theme] .section-resize-handle:before{background:var(--hmb-muted);opacity:.48}
      .hmbvp[data-theme] .video-assets-section>.section-resize-handle{border-top-color:transparent;background:transparent}.hmbvp[data-theme] .video-assets-section>.section-resize-handle:before{display:none}
      .hmbvp .brand{font-size:15px;font-weight:800;letter-spacing:.01em;font-style:normal;line-height:normal}
      .hmbvp .shot-selector{flex:0 1 210px;width:210px;min-width:120px;max-width:210px;height:44px;font-size:13px;font-weight:800;font-style:normal;line-height:normal}
      .hmbvp .add-picker-shot-button{border-color:var(--hmb-primary-line);background:linear-gradient(180deg,var(--hmb-primary-top),var(--hmb-primary-bottom));color:#fff;font-weight:850}.hmbvp .picker-shot-tabs{display:flex;align-items:stretch;gap:6px;overflow-x:auto;padding:6px 8px;border-bottom:1px solid #2c3740}.hmbvp .picker-shot-tab{display:grid;grid-template-columns:30px minmax(72px,1fr) 34px 24px 26px 26px;align-items:center;gap:4px;flex:1 1 190px;min-width:190px;max-width:300px;height:36px;padding:3px;border:1px solid color-mix(in srgb,var(--local-shot-accent) 48%,#263449);border-radius:7px;background:color-mix(in srgb,var(--local-shot-deep) 16%,#0d1423)}.hmbvp .picker-shot-tab.active{border-color:var(--local-shot-accent);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--local-shot-accent) 38%,transparent)}.hmbvp .picker-shot-activate,.hmbvp .picker-shot-rename,.hmbvp .picker-shot-delete{height:28px;border:1px solid color-mix(in srgb,var(--local-shot-accent) 42%,#334155);border-radius:5px;background:#101827;color:#fff;cursor:pointer}.hmbvp .picker-shot-number{font-size:9px;font-weight:950}.hmbvp .picker-shot-name-label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:10px;font-weight:800;color:#eef2f7}.hmbvp .picker-shot-binding-chip{height:20px;display:grid;place-items:center;border-left:3px solid var(--remote-shot-accent,#64748b);border-radius:4px;background:#111827;color:#aeb9c1;font-size:7px;font-weight:900}.hmbvp .picker-shot-video-count{font-size:8px;text-align:center;color:var(--selection-soft)}.hmbvp .picker-shot-name-input{height:24px;width:100%;border:1px solid var(--local-shot-accent);border-radius:5px;background:#060b13;color:#f8fafc;padding:0 6px;outline:none}.hmbvp .picker-shot-actions{min-height:52px;display:flex;align-items:center;gap:8px;padding:4px 8px;border-bottom:1px solid #2c3740;background:#18232b}.hmbvp .picker-shot-actions .spacer{flex:1}.hmbvp .picker-shot-actions .compact-current-videos-title{font-size:10px;color:var(--selection-text);white-space:nowrap}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"],.hmbvp [data-copy-targets]{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px;width:100%;align-items:stretch}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"]{padding:7px 8px;overflow:hidden;flex:none}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"]>.picker-shot-tab,.hmbvp [data-copy-number]{display:flex;justify-content:center;align-items:center;width:100%;min-width:0;max-width:none;height:40px;padding:0;border-radius:8px;overflow:hidden}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-activate{display:flex;align-items:center;justify-content:center;gap:4px;width:100%;height:100%;padding:0;border:0;background:transparent;color:var(--local-shot-accent);font-size:13px;font-weight:800;font-variant-numeric:tabular-nums}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-lock{display:inline-block;position:relative;width:9px;height:7px;border-radius:2px;background:currentColor;font-size:0;margin-top:5px}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-lock::before{content:"";position:absolute;top:-5px;left:1px;width:7px;height:6px;border:1.5px solid currentColor;border-bottom:none;border-radius:5px 5px 0 0}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-activate:hover{background:color-mix(in srgb,var(--local-shot-accent) 11%,transparent)}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-number{display:inline-flex;align-items:center;justify-content:center;gap:5px;font-size:13px;font-weight:800;font-variant-numeric:tabular-nums}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"] .picker-shot-number:not([data-hmb-shot-check="true"])::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--local-shot-accent,#687475)}
      .hmbvp .picker-shot-tabs[data-picker-shot-layout="expanded"]>button[data-picker-vacant]{--local-shot-accent:#687475;color:#929ca9;border-color:#343e4b;background:#141a24;opacity:.68;cursor:default}
      .hmbvp .picker-active-shot-controls{display:flex;align-items:center;gap:6px;max-width:220px}.hmbvp .picker-active-shot-controls>b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hmbvp .picker-active-shot-controls .picker-shot-rename,.hmbvp .picker-active-shot-controls .picker-shot-delete{width:28px;min-width:28px;padding:0}
      .hmbvp .video-assets-toolbar{height:42px;flex:0 0 42px;display:flex;align-items:center;gap:8px;padding:6px 8px;border-bottom:1px solid var(--hmb-line-soft,#2c3740);background:linear-gradient(180deg,rgba(255,255,255,.025),rgba(255,255,255,.004)),var(--hmb-field,#18232b)}.hmbvp .video-assets-active-shot{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--selection-text);font-size:10px}.hmbvp .video-assets-toolbar .video-selected-count{margin-left:auto}.hmbvp .video-assets-toolbar .import-video-button{height:30px;margin:0;padding:0 12px}
      ${hmbPickerToolsStyleMarkup()}
      ${hmbPickerToolsResizeStyleMarkup()}
      ${hmbPickerOutputStyleMarkup()}
      .hmbvp .compact-shot-thumb .compact-preview-load-status{inset:4px;gap:3px;padding:4px;flex-direction:column;align-items:stretch;font-size:8px;line-height:1.2}.hmbvp .compact-preview-load-status span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}.hmbvp .compact-preview-load-status button{height:21px;padding:0 6px;font-size:8px}
      .hmbvp #picker-video[hidden],.hmbvp #picker-snapshot-image[hidden],.hmbvp .viewport-empty[hidden]{display:none!important}
      </style>
    <div class="hmbvp-clip nodrag"><div class="hmbvp" data-picker-view="expanded" data-theme="${uiTheme}" data-shot-number="${shotPalette.number}" data-state-revision="${Number(state.state_revision || 0)}" data-canvas-motion="false" style="${shotPaletteStyle}">
      ${fixedTopMarkup}
      <div class="scene-load-bar">
        <span class="scene-load-label" title="${escapeHtml(state.language === "en" ? "Maya or Blender scene for the selected Shot" : "선택한 샷의 Maya 또는 Blender 파일")}">${/\.blend$/i.test(mayaSceneDraftPath) ? "BLENDER INPUT" : "MAYA INPUT"}</span>
        <input type="text" class="scene-path-input nodrag" id="maya-scene-path" title="${escapeHtml(hmbPickerSceneRangeHint(state))}" value="${escapeHtml(mayaSceneDraftPath)}" placeholder="${escapeHtml(browseSceneHint)}" ${runningOperation ? "disabled" : ""}/>
        <button type="button" id="browse-maya-scene" title="${escapeHtml(browseSceneHint)}" ${runningOperation ? "disabled" : ""}>${escapeHtml(tr.browse)}</button>
        <button type="button" class="load-scene-button read-button" id="read-scene" ${!buttonAvailability.readEnabled ? "disabled" : ""}>${escapeHtml(buttonAvailability.reload ? tr.reload : tr.read)}</button>
        <label class="original-preview-toggle pass-choice"><input type="checkbox" id="original-preview-toggle" ${originalPreviewChecked ? "checked" : ""} ${runningOperation ? "disabled" : ""}/>${hmbPickerControlIcon("original")}<span>${escapeHtml(tr.originalPreview || "Original Playblast")}</span></label>
        <label class="mask-playblast-toggle pass-choice"><input type="checkbox" id="mask-playblast-toggle" ${maskChecked ? "checked" : ""} ${runningOperation ? "disabled" : ""}/>${hmbPickerControlIcon("mask")}<span>${escapeHtml(tr.mask || "Mask")}</span></label>
        <label class="depth-playblast-toggle pass-choice"><input type="checkbox" id="depth-playblast-toggle" ${depthChecked ? "checked" : ""} ${runningOperation ? "disabled" : ""}/>${hmbPickerControlIcon("depth")}<span>${escapeHtml(tr.depth || "Depth")}</span></label>
        <label class="motion-guide-toggle pass-choice"><input type="checkbox" id="motion-guide-toggle" ${motionGuideChecked ? "checked" : ""} ${runningOperation ? "disabled" : ""}/>${hmbPickerControlIcon("motion")}<span>${escapeHtml(tr.motionGuide || "Motion Guide")}</span></label>
      </div>
      <main class="main-grid">
        <section class="panel outliner-panel">
          <div class="panel-title">${escapeHtml(tr.outliner)} <small>(${escapeHtml(tr.filteredPolygon)})</small></div>
          <div class="outliner-palette">
            <div class="palette-head">
              <div class="palette-group"><div class="palette-label">${escapeHtml(tr.presetActor)}</div><div class="palette-grid" data-palette-kind="actor">${actorOptions.map((name) => solidPaletteButton(name, tr.presetActor)).join("")}</div></div>
              <div class="palette-group"><div class="palette-label" title="${escapeHtml(tr.presetGhostScope)}">${escapeHtml(tr.presetGhost)}</div><div class="palette-grid" data-palette-kind="ghost" data-palette-scope="actor-background">${ghostOptions.map((name) => solidPaletteButton(name, tr.presetGhost, tr.presetGhostScope)).join("")}</div></div>
              <div class="palette-group"><div class="palette-label">${escapeHtml(tr.presetObject)}</div><div class="palette-grid" data-palette-kind="object">${objectOptions.map((name) => `<span class="palette-pattern-chip"><button type="button" class="palette-button ${state.selected_color === name ? "active" : ""}" data-color="${escapeHtml(name)}" aria-pressed="${state.selected_color === name}" title="${escapeHtml(hmbPickerMarkerLabel(name, state.language))}" aria-label="${escapeHtml(`${tr.presetObject}: ${hmbPickerMarkerLabel(name, state.language)}`)}" ${initialLocked || !selectedNode ? "disabled" : ""}></button><span class="palette-pattern-visual" aria-hidden="true" style="${hmbPickerColorStyle(name, state.marker_catalog)}"></span></span>`).join("")}</div></div>
            </div>
          </div>
          <div class="outliner-toolbar">
            <input id="outliner-search" class="search-input" style="min-width:0" value="${escapeHtml(state.outliner_search)}" placeholder="${escapeHtml(tr.search)}" aria-label="${escapeHtml(tr.search)}"/>
          </div>
          <style>.hmbvp .depth-range-settings{display:flex;flex-direction:column;gap:6px;padding:9px;border-top:1px solid var(--hmb-line-soft,#303947);font-size:11px;flex-shrink:0}.hmbvp .depth-range-settings[hidden]{display:none}.hmbvp .depth-range-settings select{min-height:30px;background:#0d1420;color:inherit;border:1px solid var(--hmb-line-soft,#303947);border-radius:4px;padding:4px}</style>
          <div class="column-head"><span>${escapeHtml(tr.name)}</span><span data-selected-marker-label>${escapeHtml(hmbPickerMarkerLabel(state.selected_color, state.language, state.marker_catalog))}</span></div>
          <div class="outliner-scroll nowheel">${outlinerHtml(state, bindings, tr, initialLocked, outlinerRenderOptions)}</div>
          <div class="depth-range-settings" ${depthChecked ? "" : "hidden"}><label for="depth-distance-range">${escapeHtml(tr.depthRange)}</label><select id="depth-distance-range" ${initialLocked ? "disabled" : ""}>${[["close", tr.depthClose], ["middle", tr.depthMiddle], ["far", tr.depthFar]].map(([value, label]) => `<option value="${value}" ${state.depth_settings.range === value ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select></div>
        </section>
        <div class="center-stack">
        <section class="panel viewport-panel">
          <div class="panel-title viewport-title">${hmbPickerToolsTabsMarkup(state)} <small>(${escapeHtml(viewportModeLabel)})</small></div>
          <div class="viewport-stage">${viewportMediaHtml}<span class="picker-progress-overlay" role="status" aria-atomic="true" ${initialProgress.stage ? "" : "hidden"}><b data-picker-progress-percent>${escapeHtml(initialProgress.percent)}</b><span data-picker-progress-stage>${escapeHtml(initialProgress.stage)}</span></span><div class="picker-crop-overlay nodrag nopan" data-picker-crop-overlay hidden><div class="picker-crop-box" data-picker-crop-box></div></div><div id="picker-preview-load-status" class="preview-load-status" role="alert" aria-live="assertive" hidden><span data-preview-load-message></span><button type="button" id="retry-picker-preview-load">${escapeHtml(tr.retryPreview || "Retry")}</button></div></div>
          <div class="video-seekbar"><input type="range" id="video-seek" min="${frameStart}" max="${frameEnd}" step="1" value="${Math.round(initialViewportFrame)}" aria-label="${state.language === "en" ? "Video timeline" : "영상 타임라인"}" ${!selectedVideoUrl || snapshotForViewport || !hasFrameRange ? "disabled" : ""}/></div>
          <div class="video-controls">
            <b id="frame-info-time" aria-label="${state.language === "en" ? "Timecode" : "타임코드"}">${escapeHtml(initialTimecode)}</b>
            <button type="button" class="transport-button" id="snapshot-prev" title="${escapeHtml(tr.previousSnapshot || "Previous snapshot")}" aria-label="${escapeHtml(tr.previousSnapshot || "Previous snapshot")}" ${snapshotHistory.length ? "" : "disabled"}>${hmbPickerControlIcon("previous")}</button>
            <button type="button" class="transport-button" id="video-play-toggle" title="${escapeHtml(tr.playVideo || "Play")}" aria-label="${escapeHtml(tr.playVideo || "Play")}" ${selectedVideoUrl ? "" : "disabled"}>▶</button>
            <button type="button" class="transport-button" id="snapshot-next" title="${escapeHtml(tr.nextSnapshot || "Next snapshot")}" aria-label="${escapeHtml(tr.nextSnapshot || "Next snapshot")}" ${snapshotHistory.length ? "" : "disabled"}>${hmbPickerControlIcon("next")}</button>
            <label class="frame-number-label">${escapeHtml(tr.frameLabel)} <input type="number" id="video-frame-number" min="${frameStart}" max="${frameEnd}" step="1" value="${Math.round(initialViewportFrame)}" aria-label="${escapeHtml(tr.frameLabel)}" ${!hasFrameRange || snapshotForViewport ? "disabled" : ""}/></label>
          </div>
          <div class="frame-info-strip">
            <span><span class="frame-caption">${state.language === "en" ? "FRAME" : "프레임"}</span> <b id="frame-info-frame">${Math.round(initialViewportFrame)} / ${frameEnd}</b></span>
            <div class="frame-resolution">
              <label for="playblast-resolution">${escapeHtml(tr.resolution)}</label>
              <select id="playblast-resolution" class="setting-select" ${runningOperation ? "disabled" : ""}>${HMB_PLAYBLAST_RESOLUTIONS.map((item) => `<option value="${item.value}" ${item.width === Number(state.output_width) && item.height === Number(state.output_height) ? "selected" : ""}>${item.label}</option>`).join("")}<option value="custom" ${HMB_PLAYBLAST_RESOLUTIONS.some((item) => item.width === state.output_width && item.height === state.output_height) ? "" : "selected"}>${state.language === "en" ? "Custom" : "직접 입력"}</option></select>
              <input type="text" id="playblast-custom-resolution" class="setting-select nodrag nopan" aria-label="${state.language === "en" ? "Width × height" : "너비 × 높이"}" value="${state.output_width}×${state.output_height}" ${HMB_PLAYBLAST_RESOLUTIONS.some((item) => item.width === state.output_width && item.height === state.output_height) ? "hidden" : ""} ${runningOperation ? "disabled" : ""}/>
            </div>
            <span>FPS <b id="frame-info-fps">${escapeHtml(frameInfoFps || "—")}</b></span>
            <span class="frame-output-format" title="${escapeHtml(tr.format)} · MPEG-4 / H.264"><span>${escapeHtml(tr.format)}</span> <b>H.264</b></span>
            <span><span id="frame-info-total-label">${state.language === "en" ? "TOTAL" : "총 길이"}</span> <b id="frame-info-total">${escapeHtml(hmbPickerOutputLengthText(state))}</b></span>
          </div>
          <div class="snapshot-toolbar">
            <button type="button" id="create-snapshot" ${!buttonAvailability.snapshotEnabled ? "disabled" : ""}>${hmbPickerControlIcon("snapshot")}<span>${escapeHtml(tr.snapshot || "Snapshot")}</span></button>
            <button type="button" id="delete-snapshot" ${!snapshotDeleteEnabled ? "disabled" : ""}>${hmbPickerControlIcon("remove")}<span>${escapeHtml(tr.deleteSnapshot || "Delete Snapshot")}</span></button>
            <div class="output-camera-inline"><span class="output-camera-label">${escapeHtml(tr.cameraPrefix)}</span><div class="picker-camera-control">${cameraControlHtml(state, tr, runningOperation)}</div></div>
          </div>
          <div class="generate-playblast-toolbar" role="group" aria-label="${escapeHtml(tr.generate)}">
            <button type="button" class="generate-button" id="run-video" aria-label="${escapeHtml(runAction.label)}" data-picker-action="${runAction.action}" data-picker-operation="${escapeHtml(runAction.id)}" title="${escapeHtml(runAction.action === "stop" ? runAction.label : state.scene_path)}" ${runAction.disabled ? "disabled" : ""}>${escapeHtml(runAction.text)}</button>
          </div>
          <div class="picker-tools-resize nodrag nopan" data-picker-tools-resize role="separator" aria-orientation="horizontal" tabindex="0" hidden></div>
          <section class="picker-tools-panel nodrag nopan nowheel" data-picker-tools-panel hidden></section>
          <div class="picker-tools-status" data-picker-tools-status hidden><span data-picker-tool-message role="status" aria-live="polite"></span><progress max="1" value="0" hidden></progress><button type="button" data-picker-tool-action="cancel" hidden></button><button type="button" data-picker-tool-action="result" hidden></button><button type="button" data-picker-tool-action="add_result" hidden></button></div>
        </section>
          <div class="picker-bottom-row">
            <section class="mask-copy nodrag nopan" aria-labelledby="mask-copy-title">
              <div class="mask-copy-title">
                <strong id="mask-copy-title"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="8" y="8" width="13" height="13" rx="3"/><path d="M15 5a2 2 0 0 0-2-2H6a3 3 0 0 0-3 3v7a2 2 0 0 0 2 2"/></svg>${state.language === "en" ? "Copy mask colors" : "마스크 색상 복제"}</strong>
                <span title="${state.language === "en" ? "Unique names only, ignoring namespaces" : "네임스페이스를 제외하고 이름이 하나씩 일치하는 경우만 복제합니다."}">${state.language === "en" ? "Name match" : "이름 일치"}</span>
              </div>
              <div class="mask-copy-options">
                <label for="mask-copy-source">${state.language === "en" ? "Source shot" : "기준 샷"}</label>
                <label><input type="checkbox" data-copy-overwrite/>${state.language === "en" ? "Overwrite colors" : "기존 색상 덮어쓰기"}</label>
              </div>
              <div class="mask-copy-source">
                <button type="button" id="mask-copy-source" data-copy-source aria-expanded="false" disabled></button>
                <div data-copy-menu role="group" aria-label="${state.language === "en" ? "Source shot" : "기준 샷"}" hidden></div>
              </div>
              <div data-copy-targets role="group" aria-label="${state.language === "en" ? "Target shots" : "대상 샷"}"></div>
              <button type="button" data-copy-apply disabled aria-live="polite">${state.language === "en" ? "Copy colors" : "색상 복제"}</button>
            </section>
            <section class="side-section activity-section preview-activity-section" data-section-key="log"><div class="section-head"><span class="grow">${escapeHtml(tr.activityLog)}<span class="activity-progress" id="activity-progress">${escapeHtml(initialProgress.header)}</span></span><div class="section-tools"><span class="activity-elapsed" id="activity-elapsed" data-start-ms="${Number(state.operation_started_at_ms || 0)}">${escapeHtml(tr.elapsed)} ${elapsedText}</span><button type="button" class="activity-clear" id="clear-activity-log" ${activityRows.length ? "" : "disabled"}>${escapeHtml(tr.clearLog)}</button></div></div><div class="activity-body" id="activity-log-body"><div id="activity-log-view" class="activity-log-view" role="log" aria-live="polite" aria-label="${escapeHtml(tr.activityLog)}">${activityLogMarkup}</div></div></section>
          </div>
        </div>
        <aside class="right-stack">
          <section class="side-section video-assets-section" data-section-key="color" style="${hmbSectionHeightStyle(rightSectionHeights, "color")}">
            ${expandedPickerShotWorkspaceMarkup.tabs}
            <div class="video-assets-toolbar" data-video-assets-toolbar>
              <b class="video-assets-active-shot" data-picker-shot-name>${escapeHtml(fixedTopActiveShot?.name || "Shot 1")}</b>
              <span class="video-selected-count">${fixedTopSelectedCount}/${HMB_PICKER_MAX_REPRESENTATIVE_VIDEOS}</span>
              <button type="button" class="import-video-button" id="import-video-button" data-picker-shot-load="${escapeHtml(fixedTopActiveShot?.workspace_uuid || "")}" ${initialLocked || fixedTopAssetCount >= HMB_PICKER_MAX_ASSETS_PER_SHOT ? "disabled" : ""}><svg class="import-video-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="m16 16 4 4"></path></svg><span>${escapeHtml(tr.load || tr.importVideoAsset || "LOAD")}</span></button>
            </div>
            <div class="video-assets-body nowheel"><div class="video-asset-grid">${videoAssetMarkup}</div></div>
            <div class="video-order-hint">${escapeHtml(tr.dragVideoOrder)}</div>
            <div class="section-resize-handle nodrag" data-resize-section="color" title="${escapeHtml(tr.resizeSection)}"></div>
          </section>
        </aside>
      </main>
    </div></div>`;
  const pickerViewState = hmbCapturePickerViewState(container);
  const pickerRenderMode = hmbRenderPickerMarkup(
    container,
    hmbScopeWidgetStyleMarkup(pickerMarkup, ".hmbvp"),
  );
  // A fresh mount already contains these rows. The first command sync can
  // keep them without measuring and replacing the log before the shell fit.
  const activityLogView = container.querySelector("#activity-log-view");
  if (activityLogView && pickerRenderMode === "mount") {
    activityLogView.__hmbPickerActivityLogSignature = hmbPickerActivityLogSignature(activityRows, tr);
  }
  // Keep the portal slots attached through the expanded bootstrap, but let
  // the editor measure only the final view when it receives header-ready.
  hmbAdoptVideoPickerFixedTop(container, false);
  hmbEnforceVideoPickerLoadSurfaces(
    container,
    pickerExpanded,
    fixedTopActiveShot?.workspace_uuid || "",
  );
  concealNativeMayaPicker(container);
  if (pickerExpanded) {
    hmbSetVideoPickerNativeResizeLocked(container, false);
  } else {
    // Compact mode owns one exact ImageAsset-style automatic height; the
    // native NodeResizer is hidden so manual shell geometry cannot corrupt it.
    hmbSetVideoPickerNativeResizeLocked(container, true);
    // Fit the first visible frame immediately.  The hidden host measurement
    // copy already owns the adaptive row allocation; the two settled RAFs
    // below only reconcile late font/media layout and never touch that row.
    hmbApplyVideoPickerCompactHostSizing(container, state);
  }
  // Every factory mounts the expanded subtree first, even for compact view.
  // Register outside that branch so later mode switches have a settled fit.
  hmbInstallVideoPickerCompactHostSizing(container, activeCleanup, props || {}, state);
  // Node internals publish is deferred to the single settled scheduler below;
  // never expose the pre-fit mount frame to the host allocator.
  const replacementViewportVideo = container.querySelector("#picker-video");
  if (
    retainedViewportVideo
    && replacementViewportVideo
    && replacementViewportVideo !== retainedViewportVideo
    && retainedViewportSource
    && retainedViewportSource === clean(replacementViewportVideo.getAttribute("src"))
  ) {
    replacementViewportVideo.replaceWith(retainedViewportVideo);
  }

  hmbRestorePickerViewState(container, pickerViewState);

  const settleRequestedPreviewSwitch = () => {
    const viewportPanel = container.querySelector(".viewport-panel");
    viewportPanel?.classList?.remove?.("is-switching");
    viewportPanel?.removeAttribute?.("aria-busy");
  };
  const markRequestedPreviewSwitchBusy = () => {
    const viewportPanel = container.querySelector(".viewport-panel");
    viewportPanel?.classList?.add?.("is-switching");
    viewportPanel?.setAttribute?.("aria-busy", "true");
  };
  const reportPlaybackFailure = (
    error,
    context = "Video playback",
    media = null,
    expected = null,
  ) => {
    const expectedUid = clean(expected?.uid);
    const expectedUrl = clean(expected?.url);
    const liveDescriptor = hmbVideoPickerPreviewDescriptor(currentWidgetState(), container);
    const mediaUid = clean(media?.getAttribute?.("data-video-uid"));
    const mediaAttributeSource = clean(media?.getAttribute?.("src") || media?.src);
    const mediaResolvedSource = clean(media?.currentSrc);
    const mediaSourceMatches = !expectedUrl || (
      expectedUrl === mediaAttributeSource
      || expectedUrl === mediaResolvedSource
    );
    if (
      (
        expectedUid
        && (
          (!!clean(liveDescriptor.videoUid) && expectedUid !== clean(liveDescriptor.videoUid))
          || (!!mediaUid && expectedUid !== mediaUid)
        )
      )
      || (!mediaSourceMatches && (mediaAttributeSource || mediaResolvedSource))
    ) {
      return "stale";
    }
    settleRequestedPreviewSwitch();
    delete container.__hmbAutoplayVideoUid;
    const failureKind = expected?.mediaError === true
      ? "media-error"
      : hmbVideoPickerPlaybackFailureKind(error, media);
    if (failureKind !== "media-error") {
      hmbCancelVideoPickerPlaybackIntent(container, media);
      hmbSyncVideoPickerPlayButtonState(container, "", false, tr);
      hmbClearPickerPreviewLoadFailure(container);
      if (failureKind === "playback-blocked") {
        hmbAppendImmediateActivityLogRow(
          container.querySelector("#activity-log-view"),
          "INFO",
          "The video is ready. Press Play again if the browser blocked automatic playback.",
        );
      }
      return failureKind;
    }
    if (container.__hmbVideoPickerExpanded === false) {
      const compactTr = TEXT[currentWidgetState().language] || TEXT.ko;
      hmbShowVideoPickerCompactPlaybackFailure(
        container, media, expected, compactTr.previewPlayFailed, compactTr,
      );
    } else hmbShowPickerPreviewLoadFailure(container, tr.previewLoadFailed || tr.previewPlayFailed);
    const details = clean(error?.message || error);
    hmbAppendImmediateActivityLogRow(
      container.querySelector("#activity-log-view"),
      "ERROR",
      `${context} failed${details ? `: ${details}` : "."}`,
    );
    try { console.error("[HMBVideoPickerLibrary] playback failed", error); } catch (_consoleError) {}
    return failureKind;
  };
  const startRequestedPreview = (
    requestedUidValue = previewUid,
    requestedUrlValue = selectedVideoUrl,
    requestToken = container.__hmbPickerPreviewRequestToken || null,
  ) => {
    const requestedUid = clean(requestedUidValue);
    const requestedUrl = clean(requestedUrlValue);
    const requestIsCurrent = () => (
      !disposed
      && Number(container.__hmbVideoPickerMountGeneration || 0) === pickerMountGeneration
      && !!requestToken
      && container.__hmbPickerPreviewRequestToken === requestToken
    );
    const releaseRequest = (media = null) => {
      const ownedMedia = media || container.querySelector?.("#picker-video") || null;
      const retainedDebt = hmbVideoPickerSourceSwapPauseMarker(ownedMedia);
      if (
        ownedMedia
        && !(
          retainedDebt?.token === requestToken
          && Number(retainedDebt.pauseDebt || 0) > 0
        )
      ) hmbClearVideoPickerSourceSwapPauseMarker(ownedMedia, requestToken);
      if (container.__hmbPickerPreviewRequestToken !== requestToken) return;
      delete container.__hmbPickerPreviewRequestToken;
      if (clean(container.__hmbAutoplayVideoUid) === requestedUid) {
        delete container.__hmbAutoplayVideoUid;
      }
    };
    if (!requestIsCurrent()) {
      releaseRequest();
      return;
    }
    const autoplayVideo = container.querySelector("#picker-video");
    if (
      !Object.prototype.hasOwnProperty.call(container, "__hmbAutoplayVideoUid")
      || !requestedUid
      || clean(container.__hmbAutoplayVideoUid) !== requestedUid
    ) {
      hmbCancelVideoPickerPlaybackIntent(container, autoplayVideo);
      hmbSyncVideoPickerPlayButtonState(container, "", false, tr);
      releaseRequest(autoplayVideo);
      return;
    }
    const startPreview = () => {
      if (
        !requestIsCurrent()
        || container.__hmbVideoPickerExpanded !== true
        || !autoplayVideo
        || autoplayVideo !== container.querySelector("#picker-video")
      ) {
        releaseRequest(autoplayVideo);
        return;
      }
      const liveDescriptor = hmbVideoPickerPreviewDescriptor(
        normalize(
          container.__hmbPickerPaintFirstState
          || container.__hmbPendingPickerState
          || container.__hmbAuthoritativePickerState
          || state,
        ),
        container,
      );
      const autoplaySource = clean(autoplayVideo.getAttribute?.("src") || autoplayVideo.src);
      if (
        liveDescriptor.kind !== "video"
        || clean(liveDescriptor.videoUid) !== requestedUid
        || (!!requestedUrl && clean(liveDescriptor.url) !== requestedUrl)
        || (!!clean(liveDescriptor.url) && clean(liveDescriptor.url) !== autoplaySource)
      ) {
        releaseRequest(autoplayVideo);
        return;
      }
      const sourceSwapMarker = hmbVideoPickerSourceSwapPauseMarker(autoplayVideo);
      const sourceSwapPauseDebt = Math.max(0, Number(sourceSwapMarker?.pauseDebt || 0));
      hmbClearVideoPickerSourceSwapPauseMarker(autoplayVideo);
      releaseRequest();
      const intent = hmbBeginVideoPickerPlaybackIntent(
        container,
        autoplayVideo,
        requestedUid,
        "viewport",
        { ignoreNextPause: sourceSwapPauseDebt },
      );
      hmbSyncVideoPickerPlayButtonState(container, requestedUid, true, tr);
      const playResult = autoplayVideo?.play?.();
      if (playResult && typeof playResult.catch === "function") {
        playResult.catch((error) => {
          if (!hmbVideoPickerPlaybackIntentMatches(container, autoplayVideo, intent)) return;
          hmbCancelVideoPickerPlaybackIntent(container, autoplayVideo);
          reportPlaybackFailure(
            error,
            "Requested preview playback",
            autoplayVideo,
            { uid: requestedUid, url: clean(autoplayVideo?.getAttribute?.("src") || autoplayVideo?.src) },
          );
        });
      }
    };
    if (typeof requestAnimationFrame === "function") {
      let frameHandle = null;
      let ranSynchronously = false;
      const runStartPreview = () => {
        ranSynchronously = true;
        if (frameHandle != null) previewPlaybackFrames.delete(frameHandle);
        startPreview();
      };
      frameHandle = requestAnimationFrame(runStartPreview);
      if (!ranSynchronously) previewPlaybackFrames.add(frameHandle);
    } else startPreview();
  };
  const completeRequestedPreviewSwitch = (
    requestedUid = previewUid,
    requestedUrl = selectedVideoUrl,
    requestToken = container.__hmbPickerPreviewRequestToken || null,
  ) => {
    if (
      disposed
      || Number(container.__hmbVideoPickerMountGeneration || 0) !== pickerMountGeneration
      || container.__hmbPickerPreviewRequestToken !== requestToken
    ) return;
    settleRequestedPreviewSwitch();
    hmbClearPickerPreviewLoadFailure(container);
    startRequestedPreview(requestedUid, requestedUrl, requestToken);
  };
  const failRequestedPreviewSwitch = (
    requestedUidValue = previewUid,
    requestToken = container.__hmbPickerPreviewRequestToken || null,
  ) => {
    const requestedUid = clean(requestedUidValue);
    if (
      disposed
      || Number(container.__hmbVideoPickerMountGeneration || 0) !== pickerMountGeneration
      || container.__hmbPickerPreviewRequestToken !== requestToken
    ) return;
    settleRequestedPreviewSwitch();
    const failedMedia = container.querySelector?.("#picker-video") || null;
    const failedDebt = hmbVideoPickerSourceSwapPauseMarker(failedMedia);
    if (!(failedDebt?.token === requestToken && Number(failedDebt.pauseDebt || 0) > 0)) {
      hmbClearVideoPickerSourceSwapPauseMarker(failedMedia, requestToken);
    }
    delete container.__hmbPickerPreviewRequestToken;
    if (clean(container.__hmbAutoplayVideoUid) === requestedUid) {
      delete container.__hmbAutoplayVideoUid;
    }
    if (hmbVideoPickerRequestedPlaybackUid(container) === requestedUid) {
      hmbCancelVideoPickerPlaybackIntent(container);
      hmbSyncVideoPickerPlayButtonState(container, "", false, tr);
    }
    hmbShowPickerPreviewLoadFailure(container, tr.previewLoadFailed);
  };
  const stageRequestedPreviewSource = (
    restoreDesiredSource = false,
    requestedUidValue = previewUid,
    requestedUrlValue = selectedVideoUrl,
  ) => {
    const requestedUid = clean(requestedUidValue);
    const requestedUrl = clean(requestedUrlValue);
    const stagedVideo = container.querySelector("#picker-video");
    for (const handle of previewPlaybackFrames) {
      try {
        if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(handle);
      } catch (_error) {}
    }
    previewPlaybackFrames.clear();
    const requestToken = {
      mountGeneration: pickerMountGeneration,
      sequence: Number(container.__hmbPickerPreviewRequestSequence || 0) + 1,
      uid: requestedUid,
      url: requestedUrl,
    };
    container.__hmbPickerPreviewRequestSequence = requestToken.sequence;
    const retainedMarker = hmbVideoPickerSourceSwapPauseMarker(stagedVideo);
    if (retainedMarker && Number(retainedMarker.pauseDebt || 0) > 0) {
      retainedMarker.token = requestToken;
      retainedMarker.source = requestedUrl || retainedMarker.source;
    } else if (retainedMarker) {
      hmbClearVideoPickerSourceSwapPauseMarker(stagedVideo);
    }
    container.__hmbPickerPreviewRequestToken = requestToken;
    if (restoreDesiredSource && stagedVideo && requestedUrl
      && clean(stagedVideo.getAttribute?.("src")) === requestedUrl) {
      const requestedShot = clean(currentWidgetState().active_picker_shot_uuid);
      const ownsRetry = () => {
        const live = currentWidgetState(), descriptor = hmbVideoPickerPreviewDescriptor(live, container);
        return !disposed && Number(container.__hmbVideoPickerMountGeneration || 0) === pickerMountGeneration
          && container.__hmbPickerPreviewRequestToken === requestToken
          && container.querySelector("#picker-video") === stagedVideo
          && clean(live.active_picker_shot_uuid) === requestedShot
          && descriptor.kind === "video" && clean(descriptor.videoUid) === requestedUid
          && clean(descriptor.url) === requestedUrl;
      };
      if (!stagedVideo.paused && !stagedVideo.ended) hmbRecordVideoPickerPauseDebt(stagedVideo, requestToken, requestedUrl);
      markRequestedPreviewSwitchBusy();
      return hmbRetryPickerViewportVideoSource(stagedVideo, activeCleanup,
        () => completeRequestedPreviewSwitch(requestedUid, requestedUrl, requestToken),
        () => failRequestedPreviewSwitch(requestedUid, requestToken), ownsRetry);
    }
    if (
      restoreDesiredSource
      && stagedVideo
      && requestedUrl
      && clean(stagedVideo.getAttribute?.("src")) !== requestedUrl
    ) {
      stagedVideo.__hmbPendingPickerVideoSource = requestedUrl;
      delete stagedVideo.__hmbPendingPickerVideoOwner;
    }
    if (clean(stagedVideo?.__hmbPendingPickerVideoSource)) {
      markRequestedPreviewSwitchBusy();
    }
    const stagedViewportSource = hmbStagePickerViewportVideoSource(
      stagedVideo,
      activeCleanup,
      () => completeRequestedPreviewSwitch(requestedUid, requestedUrl, requestToken),
      () => failRequestedPreviewSwitch(requestedUid, requestToken),
      requestToken,
    );
    if (!stagedViewportSource) {
      completeRequestedPreviewSwitch(requestedUid, requestedUrl, requestToken);
    }
    return stagedViewportSource;
  };
  stageRequestedPreviewSource();
  const retryPreviewLoad = container.querySelector("#retry-picker-preview-load");
  const retryRequestedPreviewLoad = (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    if (disposed || retryPreviewLoad.disabled) return;
    const liveDescriptor = hmbVideoPickerPreviewDescriptor(currentWidgetState(), container);
    const retryUid = clean(liveDescriptor.videoUid);
    const retryUrl = clean(liveDescriptor.url);
    if (liveDescriptor.kind !== "video" || !retryUrl || !retryUid) return;
    retryPreviewLoad.disabled = true;
    hmbClearPickerPreviewLoadFailure(container);
    container.__hmbAutoplayVideoUid = retryUid;
    container.__hmbForceVideoPreviewUid = retryUid;
    stageRequestedPreviewSource(true, retryUid, retryUrl);
  };
  if (retryPreviewLoad) {
    retryPreviewLoad.addEventListener?.("click", retryRequestedPreviewLoad);
    activeCleanup.push(() => {
      retryPreviewLoad.removeEventListener?.("click", retryRequestedPreviewLoad);
    });
  }

  if (activityLogView && pickerRenderMode === "mount") {
    const scrollToLatest = () => { activityLogView.scrollTop = activityLogView.scrollHeight; };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(scrollToLatest);
    else scrollToLatest();
  }
  const elapsedElement = container.querySelector("#activity-elapsed");
  let elapsedTimer = null;
  const updateElapsedClock = (next) => {
    if (!elapsedElement) return;
    const clock = hmbPickerElapsedClock(next);
    const elapsedLabel = (TEXT[next.language] || TEXT.ko).elapsed;
    const paint = () => {
      const seconds = clock.start ? Math.max(0, (Date.now() - clock.start) / 1000) : clock.seconds;
      const value = `${elapsedLabel} ${hmbPickerElapsedText(seconds)}`;
      if (elapsedElement.textContent !== value) elapsedElement.textContent = value;
    };
    paint();
    if (clock.start && elapsedTimer !== null && elapsedElement.dataset.startMs === String(clock.start)
        && elapsedElement.dataset.elapsedLabel === elapsedLabel) return;
    if (elapsedTimer !== null) window.clearInterval(elapsedTimer);
    elapsedElement.dataset.startMs = String(clock.start);
    elapsedElement.dataset.elapsedLabel = elapsedLabel;
    elapsedTimer = clock.start ? window.setInterval(paint, 1000) : null;
  };
  activeCleanup.push(() => { if (elapsedTimer !== null) window.clearInterval(elapsedTimer); });
  const updateActivityProgress = (next, busy) => {
    const progress = hmbPickerProgressPresentation(next, busy);
    const header = container.querySelector("#activity-progress");
    if (header && header.textContent !== progress.header) header.textContent = progress.header;
    const overlay = container.querySelector(".picker-progress-overlay");
    if (overlay) {
      const percent = overlay.querySelector("[data-picker-progress-percent]");
      const stage = overlay.querySelector("[data-picker-progress-stage]");
      if (percent.textContent !== progress.percent) percent.textContent = progress.percent;
      if (stage.textContent !== progress.stage) stage.textContent = progress.stage;
      if (overlay.hidden !== !progress.stage) overlay.hidden = !progress.stage;
    }
  };

  let syncMaskCopy = () => {};
  const applyImmediateCommandUi = (next, layout = null) => {
    hmbProjectPickerReadRequest(container, next);
    const readError = container.__hmbPickerReadErrors?.get(hmbPickerReadRequestKey(next?.runtime_instance_id, next?.active_picker_shot_uuid));
    const readStatus = next?.read_requests_by_shot?.[clean(next?.active_picker_shot_uuid)];
    if (readError) next = { ...next, message: readError.message };
    else if (["queued", "failed", "cancelled"].includes(clean(readStatus?.status)) && clean(readStatus.message)) {
      next = { ...next, message: readStatus.message };
    }
    const readButton = container.querySelector("#read-scene");
    const stopButton = container.querySelector("#stop-read");
    const playblastButton = container.querySelector("#run-video");
    const snapshotButton = container.querySelector("#create-snapshot");
    const deleteSnapshotButton = container.querySelector("#delete-snapshot");
    const draftInput = container.querySelector("#maya-scene-path");
    const browseButton = container.querySelector("#browse-maya-scene");
    const resolutionSelect = container.querySelector("#playblast-resolution");
    const resolutionInput = container.querySelector("#playblast-custom-resolution");
    const shotSelector = container.querySelector("#shot-selector");
    const submissionPending = !!container.__hmbPickerOperationSubmissionPending;
    const submissionAction = clean(container.__hmbPickerOperationAction);
    const draftPath = clean(draftInput?.value || next?.scene_draft_path || next?.scene_request_path || next?.scene_path);
    const availability = pickerButtonAvailability(
      next,
      draftPath,
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    hmbApplyPickerCommandAvailabilityToDom(container, availability);
    syncMaskCopy(next);
    if (readButton) {
      const labels = TEXT[next?.language] || TEXT.ko;
      readButton.textContent = availability.reload ? labels.reload : labels.read;
    }
    hmbPatchPickerMayaSettingsMetadata(container, next);
    hmbPatchPickerRunAction(playblastButton, next, container, availability);
    for (const [button, action] of [
      [playblastButton, "run_video"],
      [snapshotButton, "render_snapshot"],
      [deleteSnapshotButton, "delete_snapshot"],
    ]) {
      if (!button) continue;
      if (submissionPending && submissionAction === action) button.setAttribute("aria-busy", "true");
      else button.removeAttribute("aria-busy");
    }
    hmbApplyPickerOutputChoicesToDom(
      container,
      next,
      submissionPending || availability.operationBusy,
    );
    if (draftInput) draftInput.disabled = submissionPending || availability.operationBusy;
    if (browseButton) browseButton.disabled = submissionPending || availability.operationBusy;
    if (resolutionSelect) resolutionSelect.disabled = submissionPending || availability.operationBusy;
    if (resolutionInput) resolutionInput.disabled = submissionPending || availability.operationBusy;
    const reading = hmbPickerShotReadBusy(next, container);
    if (shotSelector) shotSelector.disabled = reading || submissionPending || availability.operationBusy;
    for (const tab of container.querySelectorAll?.("[data-picker-shot-activate]") || []) {
      tab.disabled = reading;
      if (reading) tab.title = hmbPickerShotReadMessage(next);
      else if (tab.classList?.contains("picker-shot-activate")) tab.removeAttribute("title");
    }
    for (const control of container.querySelectorAll?.("[data-picker-shot-rename]") || []) {
      const row = next.picker_shots?.find(item => item.workspace_uuid === control.dataset.pickerShotRename);
      control.disabled = reading || submissionPending || availability.operationBusy || !!pickerShotStatus(next, row)
        || !!container.__hmbPickerWorkspacePublicationPending || !!control.parentElement?.querySelector("[data-picker-shot-rename-input]");
    }
    for (const control of container.querySelectorAll?.("[data-camera-path]") || []) {
      control.disabled = submissionPending || availability.operationBusy;
    }
    hmbApplyPickerPaletteSelectionToDom(
      container,
      next,
      submissionPending || availability.operationBusy,
    );
    hmbApplyPickerCommandGuardToDom(container, submissionPending, submissionAction);
    hmbSetPickerVisibilityBusy(
      container,
      availability.operationBusy || !!container.__hmbPickerOperationSubmissionPending,
    );
    updateActivityProgress(next, availability.operationBusy);
    updateElapsedClock(next);
    hmbRenderPickerActivityLog(container.querySelector("#activity-log-view"), next, tr, container.querySelector("#clear-activity-log"), layout);
  };
  applyImmediateCommandUi(state);

  const reportTransportError = (error) => {
    const message = clean(error?.message || error) || "Widget state delivery failed.";
    hmbAppendImmediateActivityLogRow(container.querySelector("#activity-log-view"), "ERROR", message);
    try { console.error("[HMBVideoPickerLibrary]", message, error); } catch (_consoleError) {}
    return message;
  };

  const commit = (next, options = {}) => {
    if (container.__hmbVideoPickerDeleted === true) {
      return { state: normalize(next), delivered: false, deliveryPromise: null };
    }
    hmbRememberPickerInteractionDraft(container, next, container.__hmbPickerPaintFirstState || container.__hmbPendingPickerState || state);
    // Any newer synchronous action (delete, Shot switch, command setting, etc.)
    // is built from currentWidgetState(), which already includes this draft.
    // It therefore supersedes the queued publication and must cancel that job
    // before committing, otherwise the older timer could replay stale media.
    if (container.__hmbPickerPaintFirstState) {
      hmbCancelVideoPickerPaintFirstTask(container, "state-publication");
      delete container.__hmbPickerPaintFirstState;
      delete container.__hmbPickerPaintFirstPublication;
      container.removeAttribute?.("data-hmb-picker-state-publication-pending");
    }
    const previousPendingState = (
      container.__hmbPendingPickerState
      && typeof container.__hmbPendingPickerState === "object"
    ) ? normalize(container.__hmbPendingPickerState) : null;
    const previousAuthoritativeState = (
      container.__hmbAuthoritativePickerState
      && typeof container.__hmbAuthoritativePickerState === "object"
    ) ? normalize(container.__hmbAuthoritativePickerState) : null;
    const previous = normalize(container.__hmbPendingPickerState || state);
    const normalized = normalize(hmbStateWithNotificationsLogged(next, previous));
    normalized.pending_action = "";
    normalized.pending_action_id = "";
    normalized.state_revision = Math.max(
      Number(state.state_revision || 0),
      Number(container.__hmbPendingPickerState?.state_revision || 0),
      Number(container.__hmbPickerStateRevisionFloor || 0),
    ) + 1;
    container.__hmbPickerStateRevisionFloor = normalized.state_revision;
    normalized.frontend_seen_revision = Number(state.state_revision || 0);
    normalized.state_writer = "widget";
    normalized.state_published_at_ms = Date.now();
    hmbStampPickerOutlinerDraft(container, normalized);
    hmbStampPickerInteractionDraft(container, normalized);
    if (!(container.__hmbPickerStatePublicationPredecessors instanceof Map)) {
      container.__hmbPickerStatePublicationPredecessors = new Map();
    }
    const normalizedIdentity = hmbPickerStatePublicationIdentity(normalized);
    container.__hmbLatestPickerStatePublicationIdentity = normalizedIdentity;
    delete container.__hmbVisiblePickerStatePublicationError;
    container.__hmbPickerStatePublicationPredecessors.set(
      normalizedIdentity,
      previousPendingState || previousAuthoritativeState || null,
    );
    if (container.__hmbPickerStatePublicationPredecessors.size > 32) {
      const oldestIdentity = container.__hmbPickerStatePublicationPredecessors.keys().next().value;
      container.__hmbPickerStatePublicationPredecessors.delete(oldestIdentity);
      container.__hmbFailedPickerStatePublications?.delete?.(oldestIdentity);
    }
    container.__hmbAuthoritativePickerState = normalize(normalized);
    container.__hmbPendingPickerState = normalize(normalized);
    applyImmediateCommandUi(normalized);
    hmbApplyPickerShotFeedbackNormalized(
      container,
      normalized,
      tr,
      pickerWorkspaceInteractionLocked(normalized),
    );
    const rollbackFailedCommit = () => {
      const rolledBack = hmbRollbackFailedPickerStatePublication(
        container,
        normalized,
        previousPendingState,
        previousAuthoritativeState,
      );
      if (rolledBack) {
        for (const [key, entry] of container.__hmbPickerInteractionDraft?.fields || []) {
          if (entry.revision === normalized.state_revision) container.__hmbPickerInteractionDraft.fields.delete(key);
        }
        if (container.__hmbPickerOutlinerDraft?.revision === normalized.state_revision
            && !container.__hmbPickerPaintFirstState) delete container.__hmbPickerOutlinerDraft;
        const rollbackState = previousPendingState || previousAuthoritativeState || state;
        const resolvedRollbackState = hmbPickerStateRollbackFallback(container, normalized);
        hmbPreviewPickerShotSelections(container, normalized, resolvedRollbackState || rollbackState);
        const visiblePublicationError = container.__hmbVisiblePickerStatePublicationError;
        applyImmediateCommandUi(resolvedRollbackState || rollbackState);
        const visibleOutliner = container.__hmbPickerPaintFirstState || resolvedRollbackState || rollbackState;
        hmbPatchPickerOutlinerFeedback(container, visibleOutliner, pickerLocalInteractionLocked(visibleOutliner));
        hmbApplyPickerPaletteSelectionToDom(container, visibleOutliner, pickerLocalInteractionLocked(visibleOutliner));
        hmbRenderPickerOutlinerLocal(container, visibleOutliner, TEXT[visibleOutliner.language] || TEXT.ko, pickerLocalInteractionLocked(visibleOutliner));
        if (resolvedRollbackState) {
          hmbApplyPickerShotFeedbackNormalized(
            container,
            resolvedRollbackState,
            tr,
            pickerLocalInteractionLocked(resolvedRollbackState),
          );
        } else {
          hmbApplyPickerShotFeedbackNormalized(
            container,
            rollbackState,
            tr,
            pickerLocalInteractionLocked(rollbackState),
          );
        }
        if (
          visiblePublicationError
          && visiblePublicationError.publication_identity
            === container.__hmbLatestPickerStatePublicationIdentity
        ) {
          hmbAppendImmediateActivityLogRow(
            container.querySelector("#activity-log-view"),
            "ERROR",
            visiblePublicationError.message,
          );
        }
      }
      return (
        rolledBack
        && container.__hmbLatestPickerStatePublicationIdentity === normalizedIdentity
        && container.__hmbLastPickerStateRollback?.visible_error_owned === true
      );
    };
    const reportFailedCommitError = (error) => {
      const message = reportTransportError(error);
      container.__hmbVisiblePickerStatePublicationError = {
        publication_identity: normalizedIdentity,
        message,
      };
    };
    let delivered = false;
    let deliveryPromise = null;
    try {
      if (!props || typeof props.onChange !== "function") {
        throw new Error("The Griptape state widget did not provide props.onChange.");
      }
      if (options && options.suppressMatchingEcho === true) {
        hmbRememberPendingPickerStateEcho(container, normalized, props);
      } else {
        // Structural/view changes rely on the normal morph to refresh dependent
        // controls. They must also invalidate any older disposable echo.
        hmbClearPendingPickerStateEcho(container);
      }
      if (
        Number(options?.workspacePublicationGeneration || 0) > 0
        && Number(options.workspacePublicationGeneration)
          === Number(container.__hmbPickerWorkspacePublicationGeneration || 0)
        && container.__hmbPickerWorkspacePublicationPending === true
      ) {
        container.__hmbPickerWorkspacePublicationEchoValue = hmbPickerStateEchoValue(normalized);
      }
      const publication = hmbDeliverPickerStateIfMounted(
        container,
        props.onChange,
        JSON.parse(JSON.stringify(normalized)),
      );
      if (!publication.delivered) return { state: normalized, delivered: false, deliveryPromise: null };
      const deliveryResult = publication.result;
      hmbPreviewPickerShotSelections(container, normalized);
      delivered = publication.delivered;
      if (deliveryResult && typeof deliveryResult.then === "function") {
        deliveryPromise = Promise.resolve(deliveryResult)
          .then(() => ({ ok: true, error: null }))
          .catch((error) => {
            // A late rejection must not report against a newer optimistic
            // publication. Only the exact failed state can own rollback and
            // therefore the visible transport error.
            if (rollbackFailedCommit()) reportFailedCommitError(error);
            return { ok: false, error };
          });
      }
    } catch (error) {
      if (rollbackFailedCommit()) reportFailedCommitError(error);
    }
    return { state: normalized, delivered, deliveryPromise };
  };
  const currentWidgetState = (normalizeState = true) => {
    const source = (
      container.__hmbPickerPaintFirstState
      || container.__hmbPendingPickerState
      || state
    );
    // Local outliner input starts from the already-normalized live state.
    // Full media/catalog normalization belongs to the post-paint publisher.
    const current = normalizeState ? normalize(source) : { ...source };
    hmbProjectPickerReadRequest(container, current);
    const draft = container.__hmbOutlinerSearchDraft;
    if (draft && Number(draft.expiresAtMs || 0) > Date.now()) {
      current.outliner_search = clean(draft.value);
    }
    return current;
  };
  container.__hmbPickerOutlinerPatchKey = hmbPickerOutlinerStructureKey(state, pickerButtonAvailability(state).operationBusy);
  const pickerLocalInteractionLocked = (candidateState = null) => {
    const latest = candidateState && typeof candidateState === "object"
      ? candidateState
      : currentWidgetState();
    const latestAvailability = pickerButtonAvailability(
      latest,
      clean(latest.scene_request_path || latest.scene_path),
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    return (
      !!container.__hmbPickerOperationSubmissionPending
      || latestAvailability.operationBusy
    );
  };
  let installCompactModeInteractions = () => false;
  const togglePickerView = () => {
    if (
      disposed
      || hmbVideoPickerPaintFirstTaskPending(container, "view-transition")
    ) return false;
    const currentlyExpanded = container.__hmbVideoPickerExpanded === true;
    const targetExpanded = !currentlyExpanded;
    const header = container.querySelector?.(".top[data-picker-toggle-surface='header']") || null;
    const root = container.querySelector?.(".hmbvp") || null;
    container.setAttribute?.("data-hmb-video-picker-view-transition-pending", "true");
    header?.setAttribute?.("data-picker-view-transition-pending", "true");
    root?.setAttribute?.("aria-busy", "true");
    root?.setAttribute?.("data-picker-view-transition-target", targetExpanded ? "expanded" : "compact");
    const clearPickerViewTransitionFeedback = () => {
      container.removeAttribute?.("data-hmb-video-picker-view-transition-pending");
      const liveHeader = container.querySelector?.(".top[data-picker-toggle-surface='header']") || header;
      const liveRoot = container.querySelector?.(".hmbvp") || root;
      liveHeader?.removeAttribute?.("data-picker-view-transition-pending");
      liveRoot?.removeAttribute?.("aria-busy");
      liveRoot?.removeAttribute?.("data-picker-view-transition-target");
    };
    hmbScheduleVideoPickerPaintFirstTask(container, "view-transition", () => {
      if (disposed || container.__hmbVideoPickerDeleted === true) {
        clearPickerViewTransitionFeedback();
        return;
      }
      const liveProps = {
        ...((props && typeof props === "object") ? props : {}),
        value: currentWidgetState(),
      };
      container.__hmbVideoPickerViewTransition = true;
      try {
        if (!targetExpanded) {
          container.__hmbVideoPickerExpandedGeometry = hmbCaptureVideoPickerExpandedGeometry(container)
            || container.__hmbVideoPickerExpandedGeometry
            || null;
          hmbRememberVideoPickerExpandedGeometry(
            container,
            container.__hmbVideoPickerExpandedGeometry,
          );
          container.__hmbVideoPickerExpandedViewState = hmbCapturePickerViewState(container);
          hmbPauseVideoPickerMedia(container);
          hmbRememberVideoPickerViewMode(container, false);
          if (!hmbSetVideoPickerHybridView(container, false, compactPickerMarkup)) {
            hmbRememberVideoPickerViewMode(container, true);
            return;
          }
          installCompactModeInteractions();
          patchMountedPicker(liveProps);
          hmbReconcileVideoPickerCompactGeometry(container, liveProps.value);
          hmbSetVideoPickerNativeResizeLocked(container, true);
          hmbSyncVideoPickerHostMeasurement(container, liveProps.value, false);
          container.__hmbScheduleVideoPickerCompactHostSizing?.(liveProps.value);
          return;
        }

        const expandedViewState = container.__hmbVideoPickerExpandedViewState || null;
        if (!hmbSetVideoPickerHybridView(container, true, compactPickerMarkup)) return;
        hmbRememberVideoPickerViewMode(container, true);
        hmbSetVideoPickerNativeResizeLocked(container, false);
        hmbRestoreVideoPickerExpandedGeometry(
          container,
          container.__hmbVideoPickerExpandedGeometry || null,
        );
        hmbApplyPickerHostSizing(container, hmbPickerInnerRequiredHeight(container));
        patchMountedPicker(liveProps);
        hmbSyncVideoPickerHostMeasurement(container, liveProps.value, true);
        hmbRestorePickerViewState(container, expandedViewState);
      } finally {
        delete container.__hmbVideoPickerViewTransition;
        clearPickerViewTransitionFeedback();
      }
    });
    return true;
  };
  const commandBridge = () => {
    if (typeof props?.onChange === "function") {
      return {
        dispatch(command) {
          const transport = JSON.parse(JSON.stringify(currentWidgetState()));
          transport[HMB_VIDEO_PICKER_EMBEDDED_COMMAND_FIELD] = command;
          return props.onChange(transport);
        },
      };
    }
    const runtimeId = clean(currentWidgetState().runtime_instance_id);
    const registry = typeof globalThis !== "undefined"
      ? globalThis[HMB_VIDEO_PICKER_COMMAND_REGISTRY_KEY]
      : null;
    return runtimeId && registry instanceof Map
      ? registry.get(runtimeId) || null
      : null;
  };
  const releaseVisibilityOperationGuard = (actionId) => {
    const ownedActionId = clean(actionId);
    if (!ownedActionId || clean(container.__hmbPickerOperationActionId) !== ownedActionId) return false;
    hmbClearPickerCommandSubmission(container, ownedActionId);
    if (container.__hmbPickerOperationGuardTimer) {
      try { clearTimeout(container.__hmbPickerOperationGuardTimer); } catch (_error) {}
      delete container.__hmbPickerOperationGuardTimer;
    }
    const latest = currentWidgetState();
    const latestAvailability = pickerButtonAvailability(
      latest,
      clean(latest.scene_request_path || latest.scene_path),
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    applyImmediateCommandUi(latest);
    hmbSetPickerVisibilityBusy(container, latestAvailability.operationBusy);
    return true;
  };
  const reserveVisibilityOperationGuard = (actionId, action = "") => {
    const ownedActionId = clean(actionId);
    if (!ownedActionId) return false;
    if (!hmbClaimPickerCommandSubmission(container, action, ownedActionId)) return false;
    if (container.__hmbPickerOperationGuardTimer) {
      try { clearTimeout(container.__hmbPickerOperationGuardTimer); } catch (_error) {}
    }
    applyImmediateCommandUi(currentWidgetState());
    hmbSetPickerVisibilityBusy(container, true);
    container.__hmbPickerOperationGuardTimer = setTimeout(() => {
      const latest = currentWidgetState();
      const acknowledgement = hmbReconcilePickerCommandAcknowledgements(container, latest);
      if (acknowledgement.operationSubmissionReleased) {
        applyImmediateCommandUi(latest);
        return;
      }
      if (!releaseVisibilityOperationGuard(ownedActionId)) return;
      appendImmediateLogLine(
        "ERROR",
        `${clean(action) || "Picker command"} timed out before Python acknowledgement (${HMB_PICKER_COMMAND_ACK_TIMEOUT_MS / 1000} seconds). Controls were restored for retry.`,
      );
    }, HMB_PICKER_COMMAND_ACK_TIMEOUT_MS);
    return true;
  };
  const dispatchCommand = (action, payload = {}, actionId = "", options = {}) => {
    if (container.__hmbVideoPickerDeleted === true) {
      return { command: null, delivered: false, deliveryPromise: null };
    }
    const liveState = ["read_scene", "render_original_preview", "run_video", "render_snapshot", "snapshot_to_loader", "preview_frame_to_loader", "video_tools", "copy_mask_colors"].includes(clean(action))
      ? flushPickerStatePublicationBeforeCommand()
      : currentWidgetState();
    const resolvedActionId = clean(actionId)
      || `${clean(action) || "command"}-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
    const commandPayload = hmbPickerCommandPayload(liveState, payload);
    const target = liveState.picker_shots.find(row => row.workspace_uuid === (commandPayload.picker_shot_uuid || liveState.active_picker_shot_uuid));
    if (pickerShotStatus(liveState, target) && !["cancel_generate","cancel_pending","cancel_operation","stop_read","open_log_folder"].includes(action)) {
      return {command:null, delivered:false, duplicate:true, deliveryPromise:null};
    }
    const command = {
      schema: "hmb-picker-command",
      version: 1,
      runtime_instance_id: clean(liveState.runtime_instance_id),
      action: clean(action),
      action_id: resolvedActionId,
      issued_at_ms: Date.now(),
      payload: commandPayload,
    };
    const reserveVisibility = options?.reserveVisibility === true;
    // Reserve before bridge.dispatch(): a local bridge may synchronously ack
    // and remount this widget before dispatch returns. Installing the guard
    // afterwards would miss that ack and leave visibility locked for 20s.
    if (reserveVisibility && !reserveVisibilityOperationGuard(resolvedActionId, action)) {
      return { command: null, delivered: false, deliveryPromise: null, duplicate: true };
    }
    let delivered = false;
    let deliveryPromise = null;
    try {
      const bridge = commandBridge();
      if (!bridge || typeof bridge.dispatch !== "function") {
        throw new Error("The independent HMB_PICKER_COMMAND bridge is not mounted.");
      }
      const deliveryResult = bridge.dispatch(command);
      delivered = true;
      if (deliveryResult && typeof deliveryResult.then === "function") {
        deliveryPromise = Promise.resolve(deliveryResult)
          .then(() => ({ ok: true, error: null }))
          .catch((error) => {
            if (reserveVisibility) releaseVisibilityOperationGuard(resolvedActionId) && reportTransportError(error);
            else reportTransportError(error);
            return { ok: false, error };
          });
      }
    } catch (error) {
      if (reserveVisibility) releaseVisibilityOperationGuard(resolvedActionId) && reportTransportError(error);
      else reportTransportError(error);
    }
    return { command, delivered, deliveryPromise };
  };
  const scheduleReadAckTimeout = (request) => {
    if (!request || container.__hmbPickerReadRequests?.get(request.key) !== request) return;
    if (request.timer) { try { clearTimeout(request.timer); } catch (_error) {} }
    request.timer = setTimeout(() => {
      const latest = currentWidgetState();
      hmbReconcilePickerCommandAcknowledgements(container, latest);
      if (container.__hmbPickerReadRequests?.get(request.key) !== request) {
        applyImmediateCommandUi(latest);
        return;
      }
      if (!hmbReleasePickerReadRequest(container, request)) return;
      const errors = container.__hmbPickerReadErrors instanceof Map ? container.__hmbPickerReadErrors : new Map();
      container.__hmbPickerReadErrors = errors;
      errors.set(request.key, {
        runtime: request.runtime, shot: request.shot, actionId: request.actionId,
        message: (TEXT[latest.language] || TEXT.ko).readAckTimeoutMessage,
      });
      // A delayed request from Shot 1 cannot paint an error over Shot 2.
      if (clean(latest.runtime_instance_id) !== request.runtime || clean(latest.active_picker_shot_uuid) !== request.shot) return;
      const failed = normalize({
        ...latest,
        message: (TEXT[latest.language] || TEXT.ko).readAckTimeoutMessage,
      });
      reportTransportError("READ transport timed out before Python acknowledgement (20 seconds).");
      applyImmediateCommandUi(failed);
    }, 20000);
    hmbProjectPickerReadRequest(container, currentWidgetState(false));
  };
  const scheduleOriginalAckTimeout = (actionId, previousEnabled) => {
    if (container.__hmbOriginalAckTimer) {
      try { clearTimeout(container.__hmbOriginalAckTimer); } catch (_error) {}
    }
    container.__hmbOriginalAckTimer = setTimeout(() => {
      delete container.__hmbOriginalAckTimer;
      const latest = currentWidgetState();
      const acknowledgement = hmbReconcilePickerCommandAcknowledgements(container, latest);
      if (acknowledgement.originalReleased) {
        applyImmediateCommandUi(latest);
        return;
      }
      if (clean(container.__hmbOriginalActionId) !== actionId) return;
      container.__hmbOriginalCommandPending = false;
      container.__hmbOriginalActionId = "";
      delete container.__hmbOriginalRequestedEnabled;
      const toggle = container.querySelector("#original-preview-toggle");
      if (toggle) {
        toggle.checked = !!previousEnabled;
        toggle.disabled = false;
      }
      const failed = normalize({
        ...latest,
        original_preview_enabled: !!previousEnabled,
        message: "Python did not acknowledge the Original Playblast request within 20 seconds.",
      });
      reportTransportError("Original Playblast transport timed out before Python acknowledgement (20 seconds).");
      applyImmediateCommandUi(failed);
    }, 20000);
  };

  const on = (element, eventName, handler, options = undefined) => {
    if (!element) return;
    element.addEventListener(eventName, handler, options);
    activeCleanup.push(() => element.removeEventListener(eventName, handler, options));
  };
  // Register only after the listener helper is initialized (cold factory mount).
  on(container, "click", (event) => {
    const button = event.target?.closest?.("[data-picker-import-cancel]");
    if (!button) return;
    event.preventDefault?.(); event.stopPropagation?.();
    const live = currentWidgetState(), importId = clean(button.getAttribute("data-picker-import-cancel"));
    const key = `${live.runtime_instance_id}:${importId}`;
    const cancelled = container.__hmbCancelledVideoImports || new Set();
    container.__hmbCancelledVideoImports = cancelled;
    if (cancelled.size >= 128) cancelled.delete(cancelled.values().next().value);
    cancelled.add(key);
    button.closest?.("[data-picker-import-id]")?.remove?.();
    const result = dispatchCommand("cancel_video_import", { import_id: importId });
    const rollback = () => {
      cancelled.delete(key);
      if (currentWidgetState().runtime_instance_id === live.runtime_instance_id) hmbPatchPickerImportCards(container, currentWidgetState());
    };
    if (!result.delivered) rollback();
    result.deliveryPromise?.then?.((delivery) => { if (delivery?.ok === false) rollback(); });
  });
  hmbInstallPickerInteractionIsolation(container, activeCleanup);
  // Media suspension is owned by this widget's own transition/cleanup lifecycle.
  hmbInstallVideoPickerInternalHeaderToggle(container, activeCleanup, togglePickerView);

  let mediaController = null;
  const pickerWorkspaceInteractionLocked = (candidateState = null) => (
    pickerLocalInteractionLocked(candidateState)
    || hmbPickerShotReadBusy(candidateState || currentWidgetState(false), container)
    || container.__hmbPickerWorkspacePublicationPending === true
  );
  const pickerStateWithLiveWorkspaceDraft = () => {
    const liveState = currentWidgetState();
    const sceneInput = container.querySelector?.("#maya-scene-path");
    const sceneDraftPath = sceneInput
      ? clean(sceneInput.value).replace(/^["']|["']$/g, "")
      : clean(liveState.scene_draft_path);
    const currentFrame = Number.isFinite(Number(container.__hmbViewportFrame))
      ? Number(container.__hmbViewportFrame)
      : Number(liveState.preview_frame || 0);
    return normalize({ ...liveState, scene_draft_path: sceneDraftPath, preview_frame: currentFrame });
  };
  const patchSceneInput = (nextState, force = false) => {
    const changed = hmbPrepareMayaSceneDraftRuntime(
      container, nextState.runtime_instance_id, hmbPickerSceneWorkspace(nextState),
    );
    const input = container.querySelector?.("#maya-scene-path");
    if (input && (changed || force || input.ownerDocument?.activeElement !== input)) {
      input.value = hmbResolveMayaSceneDraftPath(container, nextState);
    }
    const resolutionInput = container.querySelector?.("#playblast-custom-resolution");
    if (changed || !resolutionInput || resolutionInput.ownerDocument?.activeElement !== resolutionInput) {
      hmbApplyPickerResolutionToDom(container, nextState.output_width, nextState.output_height);
    }
    if (changed) {
      const search = container.querySelector?.("#outliner-search");
      if (search) search.value = clean(nextState.outliner_search);
    }
    return changed;
  };
  const patchPickerWorkspaceAndCards = (visibleState, nextTr, locked, mediaLocked) => {
    const workspacePatched = hmbPatchVideoPickerShotWorkspace(
      container, visibleState, nextTr, locked, mediaLocked, HMB_PICKER_NORMALIZED_PREVIEW,
    );
    hmbApplyPickerShotFeedbackNormalized(container, visibleState, nextTr, locked);
    const cardsPatched = hmbReconcileVideoPickerCards(
      container, visibleState, nextTr, mediaLocked, HMB_PICKER_NORMALIZED_PREVIEW,
    );
    return {
      workspaceState: workspacePatched ? visibleState : null,
      cardsState: cardsPatched ? visibleState : null,
    };
  };
  const patchPickerWorkspaceExperience = (nextStateValue) => {
    const nextState = normalize(nextStateValue);
    const liveExpanded = container.__hmbVideoPickerExpanded === true;
    const nextTr = TEXT[nextState.language] || TEXT.ko;
    const locked = pickerWorkspaceInteractionLocked(nextState);
    const immediateMediaLocked = pickerLocalInteractionLocked(nextState);
    const layout = liveExpanded && hmbUuid(container.__hmbMayaSceneDraftWorkspaceUuid) !== hmbUuid(hmbPickerSceneWorkspace(nextState))
      ? hmbMeasurePickerWorkspace(container) : null;
    container.__hmbViewportFrame = Number(nextState.viewport_mode === "snapshot" && !hmbPickerToolsOverride(nextState, container)
      ? nextState.snapshot_frame : (nextState.preview_frame || 0));
    const patched = patchPickerWorkspaceAndCards(nextState, nextTr, locked, immediateMediaLocked);
    hmbPatchVideoPickerPreviewDom(container, nextState, nextTr, { [HMB_PICKER_NORMALIZED_PREVIEW]: true });
    const sceneChanged = patchSceneInput(nextState, true);
    if (liveExpanded && sceneChanged) {
      applyImmediateCommandUi(nextState, layout);
      hmbRenderPickerOutlinerLocal(container, nextState, nextTr, immediateMediaLocked, { replaceRows: true, layout });
      hmbPatchPickerCameraControlDom(container, nextState, nextTr, immediateMediaLocked);
      const depthRange = container.querySelector?.("#depth-distance-range");
      if (depthRange) depthRange.value = hmbNormalizeDepthSettings(nextState.depth_settings).range;
    } else if (liveExpanded) syncMaskCopy(nextState);
    mediaController?.refresh?.(nextState);
    container.__hmbPickerToolsController?.refresh?.(nextState, patched);
    if (layout) for (const restore of layout.restore) restore();
    if (liveExpanded) schedulePickerFit();
    else if (hmbReconcileVideoPickerCompactGeometry(container, nextState)) {
      hmbSyncVideoPickerHostMeasurement(container, nextState, false);
    }
    return nextState;
  };
  const publishPickerWorkspaceMutation = (nextStateValue) => {
    const optimisticState = normalize(nextStateValue);
    const generation = hmbBeginPickerWorkspacePublication(container, optimisticState, () => {
      patchPickerWorkspaceExperience(currentWidgetState());
    });
    const nextState = patchPickerWorkspaceExperience(optimisticState);
    const publication = commit(nextState, {
      suppressMatchingEcho: true,
      workspacePublicationGeneration: generation,
    });
    if (!publication?.delivered) {
      if (hmbReleasePickerWorkspacePublication(container, generation)) {
        patchPickerWorkspaceExperience(currentWidgetState());
      }
    } else if (publication.deliveryPromise?.then) {
      publication.deliveryPromise.then((result) => {
        if (result?.ok !== false) return;
        if (hmbReleasePickerWorkspacePublication(container, generation)) {
          patchPickerWorkspaceExperience(currentWidgetState());
        }
      });
    }
    return publication;
  };
  const schedulePickerStatePublicationAfterPaint = (
    nextState,
    options = {},
    deferredVisualUpdate = null,
  ) => {
    hmbPreviewPickerShotSelections(container, nextState);
    hmbRememberPickerInteractionDraft(container, nextState, container.__hmbPickerPaintFirstState || container.__hmbPendingPickerState || state);
    container.__hmbPickerPaintFirstState = nextState;
    container.__hmbPickerPaintFirstPublication = { options, deferredVisualUpdate };
    container.setAttribute?.("data-hmb-picker-state-publication-pending", "true");
    return hmbScheduleVideoPickerPaintFirstTask(container, "state-publication", () => {
      const finalState = container.__hmbPickerPaintFirstState || nextState;
      const publication = container.__hmbPickerPaintFirstPublication || { options, deferredVisualUpdate };
      delete container.__hmbPickerPaintFirstState;
      delete container.__hmbPickerPaintFirstPublication;
      container.removeAttribute?.("data-hmb-picker-state-publication-pending");
      try {
        publication.deferredVisualUpdate?.(finalState);
      } finally {
        if (publication.options?.workspacePublication === true) publishPickerWorkspaceMutation(finalState);
        else commit(finalState, publication.options?.commitOptions || { suppressMatchingEcho: true });
      }
    });
  };
  const flushPickerStatePublicationBeforeCommand = () => {
    const queuedState = container.__hmbPickerPaintFirstState;
    if (!queuedState) return currentWidgetState();
    const publication = container.__hmbPickerPaintFirstPublication || {};
    hmbCancelVideoPickerPaintFirstTask(container, "state-publication");
    delete container.__hmbPickerPaintFirstState;
    delete container.__hmbPickerPaintFirstPublication;
    container.removeAttribute?.("data-hmb-picker-state-publication-pending");
    publication.deferredVisualUpdate?.(queuedState);
    if (publication.options?.workspacePublication === true) {
      publishPickerWorkspaceMutation(queuedState);
    } else {
      commit(queuedState, publication.options?.commitOptions || { suppressMatchingEcho: true });
    }
    return currentWidgetState();
  };
  const schedulePickerWorkspaceMutation = (nextState) => {
    // Keep the newest workspace available immediately to every local control.
    // Host persistence/normalization coalesces with the next edit after paint.
    schedulePickerStatePublicationAfterPaint(nextState, { workspacePublication: true });
    return patchPickerWorkspaceExperience(nextState);
  };
  const toggleSharedLoaderVideoSelection = (event, selectionSurface) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    if (
      pickerLocalInteractionLocked()
      || selectionSurface?.getAttribute?.("aria-disabled") === "true"
      || container.__hmbSuppressVideoSelectionClick
    ) return false;
    const uid = clean(selectionSurface?.getAttribute?.("data-toggle-video-uid"));
    if (!uid) return false;
    const card = selectionSurface.closest?.("[data-video-uid]") || null;
    const ownerWorkspaceUuid = hmbUuid(
      card?.getAttribute?.("data-picker-shot-video-owner")
      || card?.closest?.("[data-picker-shot-row]")?.getAttribute?.("data-picker-shot-row"),
    );
    let liveState = currentWidgetState();
    if (ownerWorkspaceUuid && ownerWorkspaceUuid !== liveState.active_picker_shot_uuid
        && hmbPickerShotReadBusy(liveState, container)) return false;
    if (hmbPickerToolsSourceBrowseEnabled(container, liveState) && ownerWorkspaceUuid) {
      const nextState = hmbTogglePickerSourceVideoSelection(liveState, ownerWorkspaceUuid, uid);
      hmbApplySelectedVideoAssetOrderToDom(container, nextState, TEXT[nextState.language] || TEXT.ko,
        pickerLocalInteractionLocked(nextState));
      schedulePickerStatePublicationAfterPaint(nextState, { commitOptions: { suppressMatchingEcho: true } });
      return true;
    }
    const switchingWorkspace = !!ownerWorkspaceUuid
      && ownerWorkspaceUuid !== liveState.active_picker_shot_uuid;
    if (switchingWorkspace) {
      hmbPauseVideoPickerMedia(container);
      liveState = hmbSwitchLocalPickerShot(liveState, ownerWorkspaceUuid);
    } else {
      // A fast host echo can briefly expose an older preview cursor while the
      // retained media and playback intent already belong to another card.
      // Pin the state to the actual playing card before changing @video order.
      liveState = hmbPinVideoPickerActivePlaybackPreview(liveState, container);
    }
    const liveTr = TEXT[liveState.language] || TEXT.ko;
    const wasSelected = hmbSelectedVideoAssets(liveState)
      .some((item) => clean(item.video_uid) === uid);
    const nextState = hmbToggleVideoAssetSelection(liveState, uid);
    const previewIdentityChanged = hmbVideoPickerPreviewIdentity(liveState, container)
      !== hmbVideoPickerPreviewIdentity(nextState, container);
    const nextSelected = hmbSelectedVideoAssets(nextState);
    const isSelected = nextSelected.some((item) => clean(item.video_uid) === uid);
    // This updater writes the mounted view and both retained fragments. Naming
    // click, check state, and @video order therefore cannot diverge by layout.
    hmbApplySelectedVideoAssetOrderToDom(
      container,
      nextState,
      liveTr,
      pickerLocalInteractionLocked(nextState),
    );
    const loggedState = appendActivityLog(
      nextState,
      wasSelected && !isSelected ? "INFO" : "SUCCESS",
      isSelected
        ? `Video selected as @video${nextSelected.findIndex((item) => clean(item.video_uid) === uid) + 1}.`
        : "Video removed from the active @video order; its history asset remains available.",
    );
    schedulePickerStatePublicationAfterPaint(
      loggedState,
      {
        workspacePublication: switchingWorkspace,
        commitOptions: { suppressMatchingEcho: true },
      },
      (paintedState) => {
        if (container.__hmbVideoPickerExpanded !== true) return;
        if (previewIdentityChanged) {
          hmbPatchVideoPickerPreviewDom(container, paintedState, liveTr);
        }
        mediaController?.refresh?.(paintedState);
      },
    );
    return true;
  };
  const commitSharedLoaderVideoDrag = (nextState, details = {}) => {
    const loggedState = appendActivityLog(
      nextState,
      "SUCCESS",
      `Video order changed by drag-and-drop; ${details.sourceUid} is now @video${Number(details.targetIndex || 0) + 1}.`,
    );
    schedulePickerStatePublicationAfterPaint(loggedState, {
      workspacePublication: !!details.switchedWorkspace,
      commitOptions: { suppressMatchingEcho: true },
    });
  };
  const finishPickerShotRename = (input, save) => {
    if (!input || input.__hmbPickerRenameSettled) return;
    input.__hmbPickerRenameSettled = true;
    const workspaceUuid = hmbUuid(input.getAttribute?.("data-picker-shot-rename-input"));
    const liveState = pickerStateWithLiveWorkspaceDraft();
    const shot = liveState.picker_shots.find((row) => row.workspace_uuid === workspaceUuid);
    const ownerDocument = input.ownerDocument || container.ownerDocument
      || (typeof document !== "undefined" ? document : null);
    if (!shot || !ownerDocument?.createElement) return;
    const requestedName = clean(input.value).slice(0, 128);
    const label = ownerDocument.createElement("b");
    label.className = "picker-shot-name-label";
    label.setAttribute("data-picker-shot-name", "");
    label.textContent = save && requestedName ? requestedName : shot.name;
    input.replaceWith?.(label);
    if (save && requestedName && requestedName !== shot.name && !pickerWorkspaceInteractionLocked(liveState)) {
      schedulePickerWorkspaceMutation(hmbRenameLocalPickerShot(liveState, workspaceUuid, requestedName));
    } else {
      hmbPatchVideoPickerShotWorkspace(
        container,
        liveState,
        TEXT[liveState.language] || TEXT.ko,
        pickerWorkspaceInteractionLocked(liveState),
        pickerLocalInteractionLocked(liveState),
      );
    }
  };
  // The local engine owns both file dialogs. Keep failures visible in the
  // compact view too, without replacing the row or moving any controls.
  let browseAttempt = 0, browseNotice = null;
  const clearBrowseNotice = () => {
    browseNotice?.remove();
    browseNotice = null;
  };
  const beginBrowse = (button) => {
    clearBrowseNotice();
    const attempt = ++browseAttempt;
    const shot = button.getAttribute("data-picker-shot-load");
    return () => {
      if (disposed || attempt !== browseAttempt || !button.isConnected
          || container.__hmbVideoPickerDeleted || button.getAttribute("data-picker-shot-load") !== shot) return;
      const root = button.closest(".hmbvp");
      if (!root) return;
      const notice = button.ownerDocument.createElement("div");
      notice.setAttribute("role", "alert");
      notice.className = "picker-browse-error";
      notice.style.cssText = "position:absolute;z-index:50;top:6px;left:50%;transform:translateX(-50%);max-width:80%;padding:6px 12px;border:1px solid #fb7185;border-radius:6px;background:#291929;color:#ffe4e6;font-size:12px;pointer-events:none";
      notice.textContent = "파일 선택 창을 열지 못했습니다. 엔진 연결을 확인하고 다시 시도하세요.";
      root.append(notice);
      browseNotice = notice;
    };
  };
  on(container, "pointerdown", clearBrowseNotice, true);
  on(container, "keydown", clearBrowseNotice, true);
  activeCleanup.push(clearBrowseNotice);
  hmbInstallVideoPickerShotWorkspaceDelegation(container, {
    add: (event) => {
      event?.preventDefault?.(); event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (pickerWorkspaceInteractionLocked(liveState) || liveState.picker_shots.length >= HMB_SHOT_ROUTING_MAX_SHOTS) return;
      hmbPauseVideoPickerMedia(container);
      publishPickerWorkspaceMutation(hmbAddLocalPickerShot(liveState));
    },
    load: (event, button) => {
      event?.preventDefault?.(); event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (pickerLocalInteractionLocked(liveState) || hmbPickerShotReadBusy(liveState, container)) return;
      const workspaceUuid = hmbUuid(button.getAttribute?.("data-picker-shot-load"));
      const targetShot = liveState.picker_shots.find((row) => row.workspace_uuid === workspaceUuid);
      if (!targetShot || hmbPickerWorkspaceAssetUids(targetShot).length >= HMB_PICKER_MAX_ASSETS_PER_SHOT) return;
      const sourceBrowsing = hmbPickerToolsSourceBrowseEnabled(container, liveState);
      if (!sourceBrowsing) hmbPauseVideoPickerMedia(container);
      if (!sourceBrowsing && workspaceUuid !== liveState.active_picker_shot_uuid) {
        publishPickerWorkspaceMutation(hmbSwitchLocalPickerShot(liveState, workspaceUuid));
      }
      const failed = beginBrowse(button);
      const result = dispatchCommand("browse_video_asset", {
        select_if_capacity: true,
        picker_shot_uuid: workspaceUuid,
        preserve_edit_workspace: sourceBrowsing,
      });
      if (!result.delivered && !result.duplicate) {
        // Only legacy desktop File objects can supply absolute local paths.
        // A normal browser input would close without any importable files.
        const filePrototype = button.ownerDocument?.defaultView?.File?.prototype;
        if (filePrototype && "path" in filePrototype) {
          container.__hmbPendingImportPreserveEditWorkspace = sourceBrowsing;
          if (hmbOpenVideoPickerFileInput(container, workspaceUuid)) return;
        }
        failed();
      } else result.deliveryPromise?.then(outcome => { if (!outcome.ok) failed(); });
    },
    activate: (event, button) => {
      event?.preventDefault?.(); event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (container.__hmbVideoPickerDeleted === true || hmbPickerShotReadBusy(liveState, container)) return;
      const workspaceUuid = hmbUuid(
        button.getAttribute?.("data-picker-shot-activate")
        || button.getAttribute?.("data-picker-shot-row"),
      );
      if (!workspaceUuid) return;
      if (hmbPickerToolsSourceBrowseEnabled(container, liveState)) {
        hmbPickerToolsBrowseSourceShot(container, liveState, workspaceUuid);
        hmbPatchVideoPickerShotWorkspace(container, liveState, TEXT[liveState.language] || TEXT.ko,
          pickerWorkspaceInteractionLocked(liveState), pickerLocalInteractionLocked(liveState));
        hmbReconcileVideoPickerCards(container, liveState, TEXT[liveState.language] || TEXT.ko,
          pickerLocalInteractionLocked(liveState));
        return;
      }
      if (workspaceUuid === liveState.active_picker_shot_uuid) return;
      hmbPauseVideoPickerMedia(container);
      delete container.__hmbAutoplayVideoUid;
      delete container.__hmbForceVideoPreviewUid;
      schedulePickerWorkspaceMutation(hmbSwitchLocalPickerShot(liveState, workspaceUuid));
    },
    rename: (event, button) => {
      event?.preventDefault?.(); event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (pickerWorkspaceInteractionLocked(liveState)) return;
      const workspaceUuid = hmbUuid(button.getAttribute?.("data-picker-shot-rename"));
      const shot = liveState.picker_shots.find((row) => row.workspace_uuid === workspaceUuid);
      const row = button.closest?.("[data-picker-shot-row]")
        || button.closest?.("[data-picker-active-shot-controls]");
      const label = row?.querySelector?.("[data-picker-shot-name]");
      const ownerDocument = label?.ownerDocument || container.ownerDocument
        || (typeof document !== "undefined" ? document : null);
      if (!shot || !label || !ownerDocument?.createElement) return;
      const input = ownerDocument.createElement("input");
      input.type = "text";
      input.className = "picker-shot-name-input nodrag";
      input.maxLength = 128;
      input.value = shot.name;
      input.setAttribute("data-picker-shot-rename-input", workspaceUuid);
      input.setAttribute("aria-label", `Rename ${shot.name}`);
      label.replaceWith?.(input);
      button.disabled = true;
      try { input.focus?.({ preventScroll: true }); } catch (_error) { input.focus?.(); }
      input.select?.();
    },
    renameKeydown: (event, input) => {
      event?.stopPropagation?.();
      if (event?.isComposing || Number(event?.keyCode) === 229) return;
      if (event?.key === "Enter") { event.preventDefault?.(); finishPickerShotRename(input, true); }
      else if (event?.key === "Escape") { event.preventDefault?.(); finishPickerShotRename(input, false); }
    },
    renameBlur: (_event, input) => finishPickerShotRename(input, true),
    remove: (event, button) => {
      event?.preventDefault?.(); event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (pickerWorkspaceInteractionLocked(liveState) || liveState.picker_shots.length <= 1) return;
      const workspaceUuid = hmbUuid(button.getAttribute?.("data-picker-shot-delete"));
      if (!workspaceUuid) return;
      hmbPauseVideoPickerMedia(container);
      publishPickerWorkspaceMutation(hmbDeleteLocalPickerShot(liveState, workspaceUuid));
    },
    bind: (event, selector) => {
      event?.stopPropagation?.();
      const liveState = pickerStateWithLiveWorkspaceDraft();
      if (pickerWorkspaceInteractionLocked(liveState)) {
        hmbPatchVideoPickerShotSelector(container, liveState, true);
        return;
      }
      const requested = hmbUuid(selector.value);
      const previousBinding = clean(hmbActivePickerWorkspace(liveState)?.bound_shot_uuid);
      const nextState = hmbBindActivePickerShot(liveState, requested);
      const acceptedBinding = clean(hmbActivePickerWorkspace(nextState)?.bound_shot_uuid);
      if (acceptedBinding !== requested) {
        hmbPatchVideoPickerShotSelector(container, liveState, false);
        const conflict = container.querySelector?.("#shot-selector-conflict");
        if (conflict) { conflict.hidden = false; conflict.textContent = "Already bound to another local Shot"; }
        return;
      }
      if (acceptedBinding !== previousBinding) publishPickerWorkspaceMutation(nextState);
      else hmbPatchVideoPickerShotSelector(container, liveState, false);
    },
  }, activeCleanup);

  const patchInitialPickerShotWorkspace = () => {
    const liveState = currentWidgetState();
    hmbPatchVideoPickerShotWorkspace(
      container,
      liveState,
      TEXT[liveState.language] || TEXT.ko,
      pickerWorkspaceInteractionLocked(liveState),
      pickerLocalInteractionLocked(liveState),
    );
  };
  if (typeof window !== "undefined") {
    // Discovery is a notification only. The corresponding process-global
    // catalog event is intentionally not observed by this widget.
    try {
      window.dispatchEvent(new CustomEvent(HMB_SHOT_DISCOVER_EVENT, {
        detail: { schema: "hmb-shot-routing-discover", version: 1, participant_kind: "video_picker" },
      }));
    } catch (_error) {}
  }
  patchInitialPickerShotWorkspace();

  recoverMissingMountedPicker = (nextProps = {}) => {
    if (
      container.__hmbVideoPickerDeleted === true
      || container.__hmbVideoPickerViewTransition === true
    ) return false;
    if (hmbVideoPickerHasMountedBody(container)) return false;

    // Griptape 0.122 can retain the widget controller while replacing the
    // visible parameter-row children during a value/size reconciliation.  A
    // regional patch cannot repair a root that React has already removed, so
    // remount the same view from the newest authoritative props.  Expanded
    // recovery deliberately discards a stale transition cache; the fixed top
    // is adopted into the fresh full dashboard by the normal factory path.
    const liveExpanded = container.__hmbVideoPickerExpanded === true;
    hmbRememberVideoPickerViewMode(container, liveExpanded);
    delete container.__hmbVideoPickerRestoringExpandedDom;
    if (liveExpanded) delete container.__hmbVideoPickerExpandedCache;
    container.__hmbVideoPickerRootRecoveryCount = Number(
      container.__hmbVideoPickerRootRecoveryCount || 0,
    ) + 1;
    HMBVideoPickerLibraryWidget(container, nextProps || {});
    return true;
  };

  const patchMountedPicker = (nextProps = {}) => {
    if (recoverMissingMountedPicker(nextProps || {})) return true;
    const nextState = normalize(hmbPreservePickerToolDrafts(
      normalize(nextProps?.value ?? nextProps?.parameterValue ?? nextProps?.defaultValue),
      container.__hmbPendingPickerState || state,
    ));
    const runtimeBinding = hmbBindVideoPickerRuntimeIdentity(
      container,
      nextState.runtime_instance_id,
    );
    if (runtimeBinding.hydrationReset) {
      // Rebuild once under the new runtime-scoped compact identity. Keeping the
      // previous expanded subtree would visually contradict the load boundary.
      HMBVideoPickerLibraryWidget(container, nextProps || {});
      return true;
    }
    hmbReconcilePickerCommandAcknowledgements(container, nextState);
    const nextTr = TEXT[nextState.language] || TEXT.ko;
    const liveExpanded = container.__hmbVideoPickerExpanded === true;
    props = nextProps || {};
    state = nextState;
    hmbPreviewPickerShotSelections(container, nextState);
    container.__hmbAuthoritativePickerState = normalize(nextState);
    if (
      nextState.state_writer === "python"
      && container.__hmbPickerWorkspacePublicationPending !== true
    ) delete container.__hmbPendingPickerState;
    // A host echo may arrive between local feedback and the second-frame
    // publication. Keep the visible draft authoritative for media/order only
    // during that bounded window so the card cannot flash back and reselect.
    let visibleState = container.__hmbPickerPaintFirstState
      ? normalize(container.__hmbPickerPaintFirstState)
      : nextState;
    // Playback remains a local view choice when the host locks authored values.
    if (props.disabled && container.__hmbForceVideoPreviewUid) {
      visibleState = hmbPreviewVideoAsset(visibleState, container.__hmbForceVideoPreviewUid);
    }
    const nextLocked = pickerWorkspaceInteractionLocked(nextState);
    const immediateMediaLocked = pickerLocalInteractionLocked(nextState);
    const patched = patchPickerWorkspaceAndCards(visibleState, nextTr, nextLocked, immediateMediaLocked);
    hmbPatchVideoPickerPreviewDom(container, visibleState, nextTr, { [HMB_PICKER_NORMALIZED_PREVIEW]: true });
    patchSceneInput(visibleState);
    applyImmediateCommandUi(visibleState);
    const root = container.querySelector?.(".hmbvp");
    hmbPatchPickerAttribute(root, "data-state-revision", String(Number(nextState.state_revision || 0)));
    hmbPatchPickerAttribute(root, "data-picker-update-mode", "regional");
    const nextVideo = previewVideo(visibleState);
    const nextSelected = hmbSelectedVideoAssets(visibleState);
    const nextPreviewUid = clean(nextVideo?.video_uid || visibleState.preview_video_uid || visibleState.selected_video_uid);
    const nextOrder = nextSelected.findIndex((item) => clean(item.video_uid) === nextPreviewUid) + 1;
    const nextSlot = nextOrder > 0 ? nextOrder : clamp(visibleState.selected_video_slot || 1, 1, Math.max(1, nextSelected.length));
    const nextMetadata = selectedFrameMetadata(visibleState, nextVideo, nextSlot);
    const nextStart = Number.isFinite(Number(nextMetadata.start_frame)) ? Math.round(Number(nextMetadata.start_frame)) : 0;
    const nextEnd = Number.isFinite(Number(nextMetadata.end_frame)) ? Math.round(Number(nextMetadata.end_frame)) : nextStart;
    const nextFrame = Math.round(clamp(Number(container.__hmbViewportFrame ?? visibleState.preview_frame ?? nextStart), nextStart, nextEnd));
    const nextFps = Math.max(0.000001, Number(nextMetadata.fps || visibleState.source_fps || 24));
    const seek = container.querySelector?.("#video-seek");
    const frameInput = container.querySelector?.("#video-frame-number");
    for (const control of [seek, frameInput]) {
      if (!control) continue;
      if (control.min !== String(nextStart)) control.min = String(nextStart);
      if (control.max !== String(nextEnd)) control.max = String(nextEnd);
      if (control.ownerDocument?.activeElement !== control && control.value !== String(nextFrame)) control.value = String(nextFrame);
    }
    const frameInfo = container.querySelector?.("#frame-info-frame");
    const timeInfo = container.querySelector?.("#frame-info-time");
    hmbPatchPickerLabel(frameInfo, `${nextFrame} / ${nextEnd}`);
    hmbPatchPickerLabel(timeInfo, formatFrameTimecode(nextFrame, nextStart, nextFps));
    mediaController?.refresh(visibleState);
    container.__hmbPickerToolsController?.refresh?.(visibleState, patched);
    if (liveExpanded) {
      const outlinerKey = hmbPickerOutlinerStructureKey(visibleState, immediateMediaLocked);
      if (container.__hmbPickerOutlinerPatchKey !== outlinerKey) {
        hmbRenderPickerOutlinerLocal(container, visibleState, nextTr, immediateMediaLocked);
        container.__hmbPickerOutlinerPatchKey = outlinerKey;
      } else hmbPatchPickerOutlinerFeedback(container, visibleState, immediateMediaLocked);
      hmbPatchPickerCameraControlDom(container, nextState, nextTr, immediateMediaLocked);
      const depthRange = container.querySelector("#depth-distance-range");
      if (depthRange) {
        depthRange.value = hmbNormalizeDepthSettings(nextState.depth_settings).range;
        depthRange.disabled = !!nextLocked;
      }
      hmbApplyPickerPaletteSelectionToDom(container, visibleState, immediateMediaLocked);
    }
    if (liveExpanded) schedulePickerFit();
    else if (hmbReconcileVideoPickerCompactGeometry(container, visibleState)) {
      hmbSyncVideoPickerHostMeasurement(container, visibleState, false);
    }
    container.__hmbPickerRegionalUpdateCount = Number(container.__hmbPickerRegionalUpdateCount || 0) + 1;
    return true;
  };

  const acceptMatchingPickerStateEchoWithoutDom = (nextProps = {}) => {
    const incoming = normalize(
      nextProps?.value ?? nextProps?.parameterValue ?? nextProps?.defaultValue,
    );
    // An exact echo is a receipt for one local publication, not new backend
    // authority. Older receipts may arrive after a newer preview/tab was ACKed
    // (and its pending draft cleared). Never let that no-DOM shortcut silently
    // roll the controller back and replay the old media on its next refresh.
    if (
      hmbPickerStateEchoValue(incoming) !== hmbPickerStateEchoValue(currentWidgetState(false))
      || Boolean(nextProps?.disabled) !== Boolean(props?.disabled)
    ) {
      hmbPatchPickerAttribute(container.querySelector?.(".hmbvp"), "data-picker-update-mode", "echo-noop");
      container.__hmbPickerEchoNoopCount = Number(container.__hmbPickerEchoNoopCount || 0) + 1;
      return true;
    }
    hmbReconcilePickerCommandAcknowledgements(container, incoming);
    props = nextProps || {};
    state = incoming;
    container.__hmbAuthoritativePickerState = normalize(incoming);
    const pending = container.__hmbPendingPickerState
      && typeof container.__hmbPendingPickerState === "object"
      ? normalize(container.__hmbPendingPickerState)
      : null;
    const pendingIsNewer = !!pending && (
      Number(pending.state_revision || 0) > Number(incoming.state_revision || 0)
      || Number(pending.state_published_at_ms || 0) > Number(incoming.state_published_at_ms || 0)
    );
    if (
      incoming.state_writer === "python"
      && container.__hmbPickerWorkspacePublicationPending !== true
      && !pendingIsNewer
    ) delete container.__hmbPendingPickerState;
    const root = container.querySelector?.(".hmbvp");
    hmbPatchPickerAttribute(root, "data-state-revision", String(Number(incoming.state_revision || 0)));
    hmbPatchPickerAttribute(root, "data-picker-update-mode", "echo-noop");
    container.__hmbPickerEchoNoopCount = Number(container.__hmbPickerEchoNoopCount || 0) + 1;
    return true;
  };

  let compactModeInteractionsInstalled = false;
  const optimisticallyRemoveLoadedVideo = (liveState, uid) => {
    const deletion = hmbBeginOptimisticPickerVideoDeletion(container, liveState, uid);
    if (!deletion.action_id) return deletion;
    const transient = container.__hmbPickerToolsPreview;
    const asset = (liveState.videos || []).find((item) => clean(item.video_uid) === uid);
    if (transient && !transient.result && (
      clean(transient.asset?.video_uid) === uid || clean(transient.uid) === `tool-queue:${hmbPickerToolLocalPath(asset)}`
    )) {
      hmbCancelVideoPickerPendingPreviewStart(container);
      hmbCancelVideoPickerPlaybackIntent(container, container.querySelector("#picker-video"));
      hmbPauseVideoPickerWithDebt(container.querySelector("#picker-video"));
      delete container.__hmbPickerToolsPreview;
    }
    // Publish the visible draft locally before crossing the command bridge.
    // The backend command owns persistence; no catalog-wide onChange waits
    // or operation-submission guard are needed for a metadata-only Delete.
    container.__hmbPendingPickerState = normalize(deletion.state);
    if (container.__hmbPickerPaintFirstState) {
      hmbCancelVideoPickerPaintFirstTask(container, "state-publication");
      delete container.__hmbPickerPaintFirstState;
      delete container.__hmbPickerPaintFirstPublication;
    }
    patchPickerWorkspaceExperience(deletion.state);
    applyImmediateCommandUi(deletion.state);
    return deletion;
  };
  const watchLoadedVideoDeleteDelivery = (deletion, delivery) => {
    const rollback = () => {
      const restored = hmbRejectOptimisticPickerVideoDeletion(container, currentWidgetState(), deletion.action_id);
      container.__hmbPendingPickerState = normalize(restored);
      patchPickerWorkspaceExperience(restored);
      applyImmediateCommandUi(restored);
    };
    if (!delivery.delivered) rollback();
    delivery.deliveryPromise?.then?.((result) => { if (result?.ok === false && container.__hmbVideoPickerDeleted !== true) rollback(); });
  };
  const compactPlaybackTranslation = () => {
    const language = clean(
      container.__hmbPickerPaintFirstState?.language
      || container.__hmbPendingPickerState?.language
      || container.__hmbAuthoritativePickerState?.language
      || state?.language,
    );
    return TEXT[language] || TEXT.ko;
  };
  const playCompactVideo = (event, button) => {
      event.preventDefault?.();
      event.stopPropagation?.();
      if (container.__hmbVideoPickerExpanded === true) return;
      const uid = clean(button?.getAttribute?.("data-play-video-uid"));
      if (!uid) return;
      if (hmbPauseVideoPickerCompactPlayerNow(
        container,
        uid,
        compactPlaybackTranslation(),
      )) return;
      hmbCancelVideoPickerPendingPreviewStart(container);
      const card = button.closest?.("[data-video-uid]") || null;
      const ownerWorkspaceUuid = hmbUuid(
        card?.getAttribute?.("data-picker-shot-video-owner")
        || card?.closest?.("[data-picker-shot-row]")?.getAttribute?.("data-picker-shot-row"),
      );
      let liveState = pickerStateWithLiveWorkspaceDraft();
      const switchingWorkspace = !!ownerWorkspaceUuid
        && ownerWorkspaceUuid !== liveState.active_picker_shot_uuid;
      if (switchingWorkspace) {
        if (hmbPickerShotReadBusy(liveState, container)) return;
        hmbPauseVideoPickerMedia(container);
        liveState = hmbSwitchLocalPickerShot(liveState, ownerWorkspaceUuid);
      }
      const liveTr = TEXT[liveState.language] || TEXT.ko;
      const existingPlayer = container.__hmbCompactSharedVideoPlayer || null;
      const sourceSwapWillPause = !!existingPlayer
        && !existingPlayer.paused
        && !existingPlayer.ended;
      const player = hmbVideoPickerCompactSharedPlayer(container, liveState, uid, card);
      if (!player) return;
      const livePreviewUid = clean(liveState.preview_video_uid || liveState.selected_video_uid);
      container.__hmbAutoplayVideoUid = uid;
      container.__hmbForceVideoPreviewUid = uid;
      const nextState = livePreviewUid === uid
        ? { ...liveState, viewport_mode: "video" }
        : { ...hmbPreviewVideoAsset(liveState, uid), viewport_mode: "video" };
      const inheritedPauseDebt = Math.max(
        0,
        Number(hmbVideoPickerSourceSwapPauseMarker(player)?.pauseDebt || 0),
      );
      if (inheritedPauseDebt > 0) hmbClearVideoPickerSourceSwapPauseMarker(player);
      const intent = hmbBeginVideoPickerPlaybackIntent(
        container,
        player,
        uid,
        "card",
        { ignoreNextPause: inheritedPauseDebt + (sourceSwapWillPause ? 1 : 0) },
      );
      hmbSyncVideoPickerPlayButtonState(container, uid, true, liveTr);
      const playResult = player.play?.();
      if (playResult && typeof playResult.catch === "function") {
        playResult.catch((error) => {
          if (!hmbVideoPickerPlaybackIntentMatches(container, player, intent)) return;
          hmbCancelVideoPickerPlaybackIntent(container, player);
          hmbSyncVideoPickerPlayButtonState(container, "", false, liveTr);
          reportPlaybackFailure(
            error,
            "Video-card playback",
            player,
            { uid, url: clean(player.currentSrc || player.getAttribute?.("src") || player.src) },
          );
        });
      }
      delete container.__hmbAutoplayVideoUid;
      if (!props?.disabled && (
        switchingWorkspace
        || livePreviewUid !== uid
        || clean(liveState.viewport_mode).toLowerCase() !== "video"
      )) {
        // Keep play/pause immediate. The large shared Picker state is published
        // only after the browser has painted the card playback feedback.
        schedulePickerStatePublicationAfterPaint(nextState, {
          workspacePublication: switchingWorkspace,
          commitOptions: { suppressMatchingEcho: true },
        });
      }
    };
  const selectCompactVideo = (event, selectionSurface) => {
      if (container.__hmbVideoPickerExpanded === true) return;
      hmbClearVideoPickerCompactPlaybackFailure(container);
      toggleSharedLoaderVideoSelection(event, selectionSurface);
    };
  const deleteCompactVideo = (event, button) => {
      event.preventDefault?.();
      event.stopPropagation?.();
      if (container.__hmbVideoPickerExpanded === true || pickerLocalInteractionLocked()) return;
      const uid = clean(button?.getAttribute?.("data-delete-video-uid"));
      if (!uid) return;
      const liveState = currentWidgetState();
      const target = (Array.isArray(liveState.videos) ? liveState.videos : [])
        .find((item, index) => hmbVideoAssetUid(item, index) === uid);
      const sharedPlayer = container.__hmbCompactSharedVideoPlayer || null;
      if (clean(sharedPlayer?.getAttribute?.("data-video-uid")) === uid) {
        hmbReleaseVideoPickerCompactSharedPlayer(container);
      }
      const deletion = optimisticallyRemoveLoadedVideo(liveState, uid);
      if (!deletion.action_id) return;
      const result = dispatchCommand("delete_video_asset", { video_uid: uid, picker_shot_uuid: deletion.picker_shot_uuid }, deletion.action_id);
      watchLoadedVideoDeleteDelivery(deletion, result);
    };
  installCompactModeInteractions = () => {
    if (compactModeInteractionsInstalled) return false;
    compactModeInteractionsInstalled = true;
    hmbInstallVideoAssetRootDelegation(
      container,
      {
        enabled: () => container.__hmbVideoPickerExpanded !== true,
        play: playCompactVideo,
        select: selectCompactVideo,
        remove: deleteCompactVideo,
      },
      activeCleanup,
    );
    activeCleanup.push(() => hmbReleaseVideoPickerCompactSharedPlayer(container));
    activeCleanup.push(() => hmbDisposeVideoPickerCompactThumbnailController(container));
    on(container, "click", (event) => {
      const retry = event.target?.closest?.("[data-retry-compact-video-uid]");
      const failure = container.__hmbCompactPlaybackFailure;
      if (!retry || !failure || container.__hmbVideoPickerExpanded !== false
          || clean(retry.getAttribute?.("data-retry-compact-video-uid")) !== failure.uid
          || failure.media !== container.__hmbCompactSharedVideoPlayer
          || clean(failure.media.getAttribute?.("src")) !== failure.source) return;
      const playButton = failure.status.closest?.("[data-video-uid]")
        ?.querySelector?.("[data-play-video-uid]");
      if (!playButton) return;
      event.preventDefault?.();
      event.stopPropagation?.();
      hmbClearVideoPickerCompactPlaybackFailure(container);
      // A failed decoder will reject play() again unless the same source is
      // explicitly reloaded. Retry owns exactly this current Loader card.
      failure.media.load?.();
      playCompactVideo(event, playButton);
    });
    on(container, "load", (event) => {
      if (container.__hmbVideoPickerExpanded === true) return;
      const poster = event?.target;
      if (!poster?.classList?.contains?.("compact-video-poster")) return;
      const thumb = poster.closest?.("[data-compact-thumbnail-source]") || null;
      if (!thumb || (
        poster !== thumb.querySelector?.(".compact-video-poster")
        && poster !== thumb.querySelector?.("[data-pending-compact-poster]")
      )) return;
      const source = clean(poster.getAttribute?.("src"));
      if (!source) return;
      const supplied = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
      if (supplied && supplied !== source) return;
      hmbApplyVideoPickerCompactPoster(thumb, source);
    }, true);
    const recoverFailedCompactPoster = (event) => {
      if (container.__hmbVideoPickerExpanded === true) return;
      const poster = event?.target;
      if (!poster?.classList?.contains?.("compact-video-poster")) return;
      const thumb = poster.closest?.("[data-compact-thumbnail-source]") || null;
      if (!thumb) return;
      const currentPosterUrl = clean(thumb.getAttribute?.("data-compact-thumbnail-poster"));
      if (!currentPosterUrl) return;
      if (currentPosterUrl && clean(poster.getAttribute?.("src")) !== currentPosterUrl) return;
      const failedPosterUrl = clean(
        currentPosterUrl
        || poster.getAttribute?.("src")
        || poster.currentSrc,
      );
      hmbEnsureVideoPickerCompactThumbnailController(container)
        ?.markServerPosterFailed?.(thumb, failedPosterUrl);
    };
    on(container, "error", recoverFailedCompactPoster, true);
    const syncCompactPlaybackState = (event) => {
      const media = event?.target;
      if (
        container.__hmbVideoPickerExpanded === true
        || media !== container.__hmbCompactSharedVideoPlayer
        || !media?.classList?.contains?.("compact-shared-video-player")
      ) return;
      const uid = clean(media.getAttribute?.("data-video-uid"));
      const liveTr = compactPlaybackTranslation();
      if (event.type === "error") {
        if (!(Number(media.error?.code || 0) > 0)) return;
        hmbCancelVideoPickerPlaybackIntent(container, media);
        hmbSyncVideoPickerPlayButtonState(container, "", false, liveTr);
        reportPlaybackFailure(media.error, "Video-card media loading", media, {
          uid, url: clean(media.getAttribute?.("src") || media.src), mediaError: true,
        });
        return;
      }
      if (event.type === "loadeddata" || event.type === "canplay") {
        if (media.readyState >= 2 && !media.error
            && clean(media.currentSrc) === clean(media.getAttribute?.("src") || media.src)) {
          hmbClearVideoPickerCompactPlaybackFailure(container);
        }
        return;
      }
      if (event.type === "pause" && hmbConsumeVideoPickerPauseDebt(media)) {
        if (hmbVideoPickerPlaybackIntentMatches(container, media, uid)) {
          hmbSyncVideoPickerPlayButtonState(container, uid, true, liveTr);
        }
        return;
      }
      if (event.type === "ended") {
        hmbClearVideoPickerSourceSwapPauseMarker(media);
        hmbCancelVideoPickerPlaybackIntent(container, media);
        hmbSyncVideoPickerPlayButtonState(container, "", false, liveTr);
        return;
      }
      if (event.type === "play") {
        if (!hmbVideoPickerPlaybackIntentMatches(container, media, uid)) {
          hmbPauseVideoPickerWithDebt(media);
          return;
        }
        hmbConfirmVideoPickerPlaybackStarted(container, media, uid);
        hmbSyncVideoPickerPlayButtonState(container, uid, true, liveTr);
        return;
      }
      if (event.type === "pause" && hmbVideoPickerPlaybackIntentMatches(container, media, uid)) {
        if (hmbConsumeVideoPickerSourceSwapPause(container, media, uid)) {
          hmbSyncVideoPickerPlayButtonState(container, uid, true, liveTr);
          return;
        }
        hmbCancelVideoPickerPlaybackIntent(container, media);
      }
      if (hmbVideoPickerPlaybackIntent(container)?.media === media) {
        hmbCancelVideoPickerPlaybackIntent(container, media);
      }
      hmbSyncVideoPickerPlayButtonState(container, "", false, liveTr);
    };
    on(container, "play", syncCompactPlaybackState, true);
    on(container, "pause", syncCompactPlaybackState, true);
    on(container, "ended", syncCompactPlaybackState, true);
    on(container, "error", syncCompactPlaybackState, true);
    on(container, "loadeddata", syncCompactPlaybackState, true);
    on(container, "canplay", syncCompactPlaybackState, true);
    activeCleanup.push(hmbInstallVideoAssetDragReorder(container, {
      enabled: () => container.__hmbVideoPickerExpanded !== true,
      locked: () => pickerLocalInteractionLocked(),
      currentState: currentWidgetState,
      commitState: commitSharedLoaderVideoDrag,
    }));
    container.querySelectorAll?.(
      "[data-picker-compact-summary] button,[data-picker-compact-summary] input,[data-picker-compact-summary] [data-video-uid]",
    )?.forEach?.((element) => element.classList?.add?.("nodrag", "nopan"));
    hmbSyncVideoPickerCompactThumbnails(container);
    return true;
  };

  const frameNumberInput = container.querySelector("#video-frame-number");
  const videoSeekInput = container.querySelector("#video-seek");
  const playToggleButton = container.querySelector("#video-play-toggle");
  mediaController = hmbCreateVideoPickerMediaController(container, {
    currentState: currentWidgetState,
    text: (liveState) => TEXT[liveState.language] || TEXT.ko,
    onEnsureSource: (preview) => stageRequestedPreviewSource(
      true,
      clean(preview?.videoUid),
      clean(preview?.url),
    ),
    onPlaybackError: (error, context, media, expected) => (
      reportPlaybackFailure(error, context, media, expected)
    ),
  });
  activeCleanup.push(() => mediaController?.cleanup());
  const pickerToolsController = hmbInstallPickerVideoTools(container, {
    currentState: currentWidgetState,
    workspaceLocked: pickerWorkspaceInteractionLocked,
    mediaLocked: pickerLocalInteractionLocked,
    commit: (next, options) => {
      schedulePickerStatePublicationAfterPaint(next, { commitOptions: options });
      return { state: next, deferred: true };
    },
    dispatch: dispatchCommand,
    patchPreview: (nextState) => {
      hmbPatchVideoPickerPreviewDom(container, nextState, TEXT[nextState.language] || TEXT.ko);
      mediaController?.refresh(nextState);
    },
    fit: () => schedulePickerFit(false),
  });
  activeCleanup.push(() => pickerToolsController.cleanup());
  if (pickerExpanded && hmbPickerToolsEntry(currentWidgetState()).active_tool !== "preview") {
    hmbPatchVideoPickerPreviewDom(container, currentWidgetState(), tr);
    mediaController.refresh(currentWidgetState());
  }
  const showAdjacentSnapshot = (direction) => {
    const liveState = currentWidgetState();
    const frameContext = mediaController.context();
    const liveTr = TEXT[liveState.language] || TEXT.ko;
    const liveHistory = hmbSnapshotHistory(liveState);
    if (!liveHistory.length) return;
    const activeUid = clean(liveState.active_snapshot_uid);
    const activeIndex = liveHistory.findIndex(
      (item) => clean(item.snapshot_uid) === activeUid,
    );
    const step = Number(direction) < 0 ? -1 : 1;
    const targetIndex = activeIndex < 0
      ? (step < 0 ? liveHistory.length - 1 : 0)
      : (activeIndex + step + liveHistory.length) % liveHistory.length;
    const target = liveHistory[targetIndex];
    if (!target) return;
    mediaController.pause();
    delete container.__hmbAutoplayVideoUid;
    delete container.__hmbForceVideoPreviewUid;
    container.__hmbViewportFrame = Number(target.frame || frameContext.start);
    const next = {
      ...liveState,
      viewport_mode: "snapshot",
      active_snapshot_uid: clean(target.snapshot_uid),
      snapshot_active: true,
      snapshot_frame: Number(target.frame || 0),
      snapshot_video_slot: Number(target.render_video_slot || target.video_slot || 1),
      snapshot_data_uri: "",
      snapshot_path: clean(target.path),
      snapshot_url: clean(target.url),
      snapshot_sha256: clean(target.sha256),
    };
    const snapshotUpdated = hmbApplySnapshotNavigationFeedback(
      container,
      target,
      liveTr,
      frameContext.start,
      frameContext.fps,
      next,
    );
    commit(next, { suppressMatchingEcho: snapshotUpdated });
  };
  on(container.querySelector("#snapshot-prev"), "click", () => showAdjacentSnapshot(-1));
  on(container.querySelector("#snapshot-next"), "click", () => showAdjacentSnapshot(1));
  on(playToggleButton, "click", () => {
    const liveState = currentWidgetState();
    if (clean(liveState.viewport_mode).toLowerCase() !== "video") {
      const nextState = { ...liveState, viewport_mode: "video", snapshot_active: false };
      if (hmbVideoPickerPreviewDescriptor(nextState, container).kind !== "video") return;
      delete container.__hmbForceVideoPreviewUid;
      hmbPatchVideoPickerPreviewDom(container, nextState, TEXT[nextState.language] || TEXT.ko);
      mediaController.refresh(nextState);
      mediaController.togglePlayback();
      commit(nextState, { suppressMatchingEcho: true });
      return;
    }
    mediaController.togglePlayback();
  });
  on(videoSeekInput, "input", (event) => {
    mediaController.seek(event.target.value);
  });
  on(frameNumberInput, "change", (event) => {
    mediaController.pause();
    if (mediaController.seek(event.target.value)) {
      const committed = String(container.__hmbViewportFrame);
      if (event.target.value !== committed) event.target.value = committed;
    }
  });

  const appendImmediateLogLine = (level, message) => {
    hmbAppendImmediateActivityLogRow(container.querySelector("#activity-log-view"), level, message);
  };

  const maskCopy = container.querySelector(".mask-copy");
  if (maskCopy) {
    const source = maskCopy.querySelector("[data-copy-source]");
    const targets = maskCopy.querySelector("[data-copy-targets]");
    const overwrite = maskCopy.querySelector("[data-copy-overwrite]");
    const apply = maskCopy.querySelector("[data-copy-apply]");
    const en = state.language === "en";
    const menu = maskCopy.querySelector("[data-copy-menu]");
    let layoutKey, reviewed;
    const choices = () => Array.from(targets.querySelectorAll("button[aria-pressed=true]:enabled"), el => el.value);
    const plan = live => hmbPickerMaskCopyPreview(live, source.value, choices(), overwrite.checked);
    const number = value => String(value).padStart(2, "0");
    const label = row => number(row.number) + " · " + row.name;
    const closeMenu = (focus = false) => {
      menu.hidden = true;
      source.setAttribute("aria-expanded", "false");
      if (focus) source.focus({ preventScroll:true });
    };
    const showMenu = () => {
      if (source.disabled) return;
      menu.hidden = false;
      source.setAttribute("aria-expanded", "true");
      menu.querySelector("[aria-current=true]")?.focus({ preventScroll:true });
    };
    const drawTargets = (live, busy) => {
      targets.innerHTML = Array.from({ length:HMB_SHOT_ROUTING_MAX_SHOTS }, (_, index) => {
        const slot = index + 1;
        const row = live.picker_shots[index];
        const palette = hmbPickerShotPalette(slot);
        const excluded = row && row.workspace_uuid === source.value;
        const enabled = !busy && source.value && !excluded && hmbMaskCopyScene(live, row);
        const hint = !row ? (en ? "Not in use" : "미사용")
          : excluded ? (en ? "Source shot · cannot select" : "기준 샷 · 선택 불가")
          : pickerShotStatus(live, row) ? (en ? "Locked" : "잠김")
          : busy ? (en ? "Unavailable" : "작업 중")
          : !enabled ? (en ? "Read first" : "읽기 필요") : "";
        const title = escapeHtml([row ? label(row) : number(slot), hint].filter(Boolean).join(" · "));
        const sign = '<svg data-copy-excluded viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M4.4 4.4 15.6 15.6"/></svg>';
        return `<button type="button" data-copy-number="${slot}" value="${escapeHtml(row?.workspace_uuid || "")}"
          aria-pressed="false" aria-label="${title}" title="${title}" ${enabled ? "" : "disabled"} ${excluded ? "data-source-slot" : ""}
          style="--local-shot-accent:${palette.accent};--local-shot-deep:${palette.deep}">${excluded ? sign : ""}${number(slot)}</button>`;
      }).join("");
    };
    const draftChanged = live => {
      const field = container.querySelector("#maya-scene-path");
      return field && live.native_read_ready && mayaScenePathKey(clean(field.value).replace(/^["']|["']$/g, "")) !== mayaScenePathKey(live.scene_path);
    };
    // Compare only the five shot identities on echoes. Scan the selected READ
    // snapshots on edits and again immediately before publishing the command.
    syncMaskCopy = (live, { reset = false, edited = false, sourceId = "" } = {}) => {
      const busy = !!(props.disabled || hmbMaskCopyBusy(live, container) || draftChanged(live));
      const rows = live.picker_shots;
      const key = JSON.stringify([busy, live.active_picker_shot_uuid, live.channel_uuid, rows.map(row =>
        [row.workspace_uuid, row.bound_shot_uuid, row.number, row.name, pickerShotStatus(live, row),
         hmbMaskCopyScene(live, row)?.scene_path])]);
      if (key !== layoutKey || reset) {
        const ready = rows.filter(row => hmbMaskCopyScene(live, row));
        const selected = ready.find(row => row.workspace_uuid === sourceId)
          || ready.find(row => row.workspace_uuid === live.active_picker_shot_uuid) || ready[0];
        layoutKey = key;
        closeMenu();
        overwrite.checked = false;
        overwrite.disabled = busy || ready.length < 2;
        source.disabled = busy || ready.length < 2;
        source.value = selected?.workspace_uuid || "";
        source.textContent = selected ? label(selected) : (en ? "Read a shot first" : "먼저 샷을 읽어 주세요");
        menu.innerHTML = ready.map(row => `<button type="button" data-copy-option="${escapeHtml(row.workspace_uuid)}"
          aria-current="${row === selected}">${escapeHtml(label(row))}</button>`).join("");
        drawTargets(live, busy);
      } else if (!edited) return;
      reviewed = choices().length ? plan(live) : null;
      for (const button of targets.querySelectorAll("button:enabled")) {
        const count = reviewed?.targets.find(row => row.workspace_uuid === button.value)?.pairs.length || 0;
        const pressed = button.getAttribute("aria-pressed") === "true";
        button.dataset.copyCount = String(count);
        button.title = button.getAttribute("aria-label") + (pressed ? (en ? ` · ${count} colors` : ` · ${count}개`) : "");
      }
      const n = reviewed?.targets.length || 0;
      apply.disabled = !n;
      apply.textContent = n ? (en ? `Copy colors to ${n} shot${n === 1 ? "" : "s"}` : `${n}개 샷에 색상 복제`)
        : reviewed ? (en ? "No colors to copy" : "복제할 색상 없음") : (en ? "Copy colors" : "색상 복제");
    };
    syncMaskCopy(state);
    // Commit every explicit choice, including the current source. Dismissing
    // the list without choosing a shot leaves the user's targets alone.
    on(source, "click", () => menu.hidden ? showMenu() : closeMenu());
    on(menu, "click", event => {
      const option = event.target.closest("[data-copy-option]");
      if (!option || menu.hidden || source.disabled) return;
      const sourceId = option.dataset.copyOption;
      closeMenu(true);
      syncMaskCopy(currentWidgetState(false), { reset:true, sourceId });
    });
    on(maskCopy, "focusout", event => {
      if (!menu.hidden && !source.parentElement.contains(event.relatedTarget)) closeMenu();
    });
    on(maskCopy, "keydown", event => {
      event.stopPropagation();
      if (event.key === "Escape" && !menu.hidden) {
        event.preventDefault();
        closeMenu(true);
      } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key) && source.parentElement.contains(event.target)) {
        event.preventDefault();
        if (menu.hidden) return showMenu();
        const items = Array.from(menu.children);
        const offset = event.key === "ArrowDown" ? 1 : -1;
        const index = event.key === "Home" ? 0 : event.key === "End" ? items.length - 1
          : (items.indexOf(event.target) + offset + items.length) % items.length;
        items[index]?.focus({ preventScroll:true });
      }
    });
    on(targets, "click", event => {
      const button = event.target.closest("[data-copy-number]");
      if (!button || button.disabled) return;
      button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
      syncMaskCopy(currentWidgetState(false), { edited:true });
    });
    on(overwrite, "change", () => syncMaskCopy(currentWidgetState(false), { edited:true }));
    on(apply, "click", () => {
      const live = currentWidgetState();
      if (props.disabled || hmbMaskCopyBusy(live, container) || draftChanged(live) || !reviewed?.count) return;
      if (JSON.stringify(plan(live)) !== JSON.stringify(reviewed)) {
        syncMaskCopy(live, { reset:true });
        appendImmediateLogLine("WARNING", en ? "Inputs changed. Select target shots again." : "입력이 변경되었습니다. 대상 샷을 다시 선택하세요.");
        return;
      }
      dispatchCommand("copy_mask_colors", {
        picker_shot_uuid: reviewed.source.workspace_uuid, source: reviewed.source,
        targets: reviewed.targets, overwrite: reviewed.overwrite,
      }, "", HMB_PICKER_GUARDED_COMMAND_OPTIONS);
    });
  }


  const applyColor = (color) => {
    const liveState = currentWidgetState(false);
    if (!color || pickerLocalInteractionLocked(liveState)) return;
    const next = hmbPickerApplyColorToSelection(liveState, color);
    if (!next.selected_outliner_paths?.length) return;
    const interactionLocked = pickerLocalInteractionLocked(next);
    const outlinerUpdated = hmbPatchPickerOutlinerFeedback(container, next, interactionLocked);
    hmbApplyPickerPaletteSelectionToDom(container, next, interactionLocked);
    hmbRememberPickerOutlinerDraft(container, next, true);
    syncMaskCopy(next, { edited:true });
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: outlinerUpdated },
    });
  };

  const scenePathInput = container.querySelector("#maya-scene-path");
  const updateSceneDraftUi = () => {
    const draftPath = clean(scenePathInput?.value).replace(/^["']|["']$/g, "");
    const liveState = currentWidgetState();
    hmbRememberMayaSceneDraft(container, liveState, draftPath);
    const availability = pickerButtonAvailability(
      liveState,
      draftPath,
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    const readButton = container.querySelector("#read-scene");
    const stopButton = container.querySelector("#stop-read");
    const playblastButton = container.querySelector("#run-video");
    if (readButton) {
      readButton.disabled = !availability.readEnabled;
      const labels = TEXT[liveState.language] || TEXT.ko;
      readButton.textContent = availability.reload ? labels.reload : labels.read;
    }
    if (stopButton) stopButton.disabled = !availability.stopEnabled;
    hmbPatchPickerRunAction(playblastButton, liveState, container, availability);
    syncMaskCopy(liveState);
    return draftPath;
  };
  const publishSceneDraft = () => {
    const draftPath = updateSceneDraftUi();
    const liveState = currentWidgetState();
    if (mayaScenePathKey(draftPath) === mayaScenePathKey(liveState.scene_draft_path)) return;
    commit({ ...liveState, scene_draft_path: draftPath }, { suppressMatchingEcho: true });
  };
  on(scenePathInput, "input", updateSceneDraftUi);
  on(scenePathInput, "change", publishSceneDraft);
  on(scenePathInput, "blur", publishSceneDraft);
  const nativeRefreshTimers = new Set();
  const syncNativeMayaPath = ({ explicitBrowseResult = false } = {}) => {
    if (!hmbNativeMayaBrowseSessionActive(container)) return false;
    const browseOwner = hmbUuid(container.__hmbNativePickerBrowseWorkspaceUuid);
    if (browseOwner && browseOwner !== currentWidgetState().active_picker_shot_uuid) return false;
    concealNativeMayaPicker(container);
    const nativePath = hmbNativeMayaScenePath(container);
    if (!nativePath) return false;
    if (
      !explicitBrowseResult
      && mayaScenePathKey(nativePath) === mayaScenePathKey(container.__hmbNativePickerPreviousPath)
    ) {
      return false;
    }
    if (scenePathInput) scenePathInput.value = nativePath;
    container.__hmbMayaSceneDraftPath = nativePath;
    publishSceneDraft();
    return true;
  };
  const scheduleNativeMayaPathSync = (event = null) => {
    if (disposed || container.__hmbVideoPickerDeleted === true) return;
    if (hmbPickerContainsEventNode(container, event?.target)) return;
    if (!hmbNativeMayaBrowseSessionActive(container)) return;
    const browseActionId = clean(container.__hmbNativePickerBrowseActionId);
    const focusReturnedFromBrowse = event?.type === "focus";
    for (const timer of nativeRefreshTimers) window.clearTimeout(timer);
    nativeRefreshTimers.clear();
    hmbInvalidateNativeMayaPickerCache(container);
    for (const delay of [0, 500]) {
      const timer = window.setTimeout(() => {
        nativeRefreshTimers.delete(timer);
        if (delay > 0) hmbInvalidateNativeMayaPickerCache(container);
        if (!hmbNativeMayaBrowseSessionOwnedBy(container, browseActionId)) return;
        const changed = syncNativeMayaPath();
        if (changed && hmbNativeMayaBrowseSessionActive(container)) {
          const selectedPath = hmbNativeMayaScenePath(container);
          stopNativeSelectionPolling(true, browseActionId);
          for (const pendingTimer of nativeRefreshTimers) window.clearTimeout(pendingTimer);
          nativeRefreshTimers.clear();
          if (selectedPath) appendImmediateLogLine("SUCCESS", `Scene selected: ${selectedPath}`);
          return;
        }
        if (focusReturnedFromBrowse && delay > 0 && hmbNativeMayaBrowseSessionActive(container)) {
          stopNativeSelectionPolling(true, browseActionId);
          appendImmediateLogLine("INFO", "Maya scene browse closed without changing the current path.");
        }
      }, delay);
      nativeRefreshTimers.add(timer);
    }
  };
  let nativeSelectionPollTimer = null;
  const stopNativeSelectionPolling = (clearSession = false, actionId = "") => {
    const ownerActionId = clean(actionId);
    if (ownerActionId && !hmbNativeMayaBrowseSessionOwnedBy(container, ownerActionId)) return false;
    if (nativeSelectionPollTimer != null) {
      window.clearTimeout(nativeSelectionPollTimer);
      nativeSelectionPollTimer = null;
    }
    if (clearSession) {
      hmbClearNativeMayaBrowseSession(container, ownerActionId);
    }
    return true;
  };
  const beginNativeSelectionPolling = (previousPath, actionId, preserveDeadline = false) => {
    stopNativeSelectionPolling(false);
    const ownerActionId = clean(actionId);
    const retainedDeadline = Number(container.__hmbNativePickerDeadlineMs || 0);
    const deadlineMs = preserveDeadline && retainedDeadline > 0
      ? retainedDeadline
      : Date.now()
        + HMB_PICKER_BROWSE_POLL_DELAYS_MS.reduce((total, delay) => total + delay, 0)
        + 1000;
    if (!hmbClaimNativeMayaBrowseSession(container, ownerActionId, previousPath, deadlineMs)) return false;
    if (!preserveDeadline) {
      container.__hmbNativePickerBrowseWorkspaceUuid = hmbUuid(currentWidgetState().active_picker_shot_uuid);
    }
    let attempt = 0;
    const checkSelectionResult = () => {
      if (!hmbNativeMayaBrowseSessionOwnedBy(container, ownerActionId)) return;
      if (Date.now() >= Number(container.__hmbNativePickerDeadlineMs || 0)) {
        stopNativeSelectionPolling(true, ownerActionId);
        return;
      }
      const selectedPath = hmbNativeMayaScenePath(container);
      const pathBeforeBrowse = hmbNormalizeMayaScenePath(container.__hmbNativePickerPreviousPath);
      if (!selectedPath || mayaScenePathKey(selectedPath) === mayaScenePathKey(pathBeforeBrowse)) return;
      const changed = syncNativeMayaPath({ explicitBrowseResult: true });
      stopNativeSelectionPolling(true, ownerActionId);
      if (changed) appendImmediateLogLine("SUCCESS", `Scene selected: ${selectedPath}`);
    };
    const scheduleNextCheck = () => {
      if (!hmbNativeMayaBrowseSessionOwnedBy(container, ownerActionId)) return;
      if (!hmbNativeMayaBrowseSessionActive(container)) return;
      if (attempt >= HMB_PICKER_BROWSE_POLL_DELAYS_MS.length) {
        stopNativeSelectionPolling(true, ownerActionId);
        return;
      }
      const delay = HMB_PICKER_BROWSE_POLL_DELAYS_MS[attempt];
      attempt += 1;
      nativeSelectionPollTimer = window.setTimeout(() => {
        nativeSelectionPollTimer = null;
        if (!hmbNativeMayaBrowseSessionOwnedBy(container, ownerActionId)) return;
        const selectedBefore = hmbNativeMayaScenePath(container);
        checkSelectionResult();
        if (!hmbNativeMayaBrowseSessionActive(container)) return;
        if (
          selectedBefore
          && mayaScenePathKey(selectedBefore)
            !== mayaScenePathKey(container.__hmbNativePickerPreviousPath)
        ) return;
        scheduleNextCheck();
      }, delay);
    };
    scheduleNextCheck();
    return true;
  };
  on(container.querySelector("#browse-maya-scene"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    const failed = beginBrowse(event.currentTarget);
    const currentLocal = currentWidgetState();
    const actionId = `browse-maya-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
    beginNativeSelectionPolling(hmbNativeMayaScenePath(container), actionId);
    const result = dispatchCommand("browse_maya_scene", {
      scene_path: hmbResolveMayaSceneDraftPath(container, currentLocal),
    }, actionId);
    if (!result.delivered) {
      if (stopNativeSelectionPolling(true, actionId)) {
        if (!result.duplicate) failed();
        appendImmediateLogLine("ERROR", "Maya / Blender 파일 선택 요청을 전달하지 못했습니다.");
      }
    } else {
      appendImmediateLogLine("INFO", currentLocal.language === "en" ? "Opening the Maya / Blender scene browser." : "Maya / Blender 파일 찾아보기를 엽니다.");
      if (result.deliveryPromise) {
        result.deliveryPromise.then((outcome) => {
          if (outcome?.ok) return;
          if (stopNativeSelectionPolling(true, actionId)) {
            failed();
            appendImmediateLogLine("ERROR", "Maya / Blender 파일 선택 요청이 거부되었습니다.");
          }
        });
      }
    }
  });
  const nodeRoot = videoPickerNodeRoot(container);
  on(nodeRoot, "change", scheduleNativeMayaPathSync);
  on(nodeRoot, "input", scheduleNativeMayaPathSync);
  if (typeof window !== "undefined") {
    on(window, "focus", scheduleNativeMayaPathSync);
  }
  activeCleanup.push(() => {
    stopNativeSelectionPolling(false);
    for (const timer of nativeRefreshTimers) window.clearTimeout(timer);
    nativeRefreshTimers.clear();
  });
  if (Number(container.__hmbNativePickerDeadlineMs || 0) > Date.now()) {
    beginNativeSelectionPolling(
      container.__hmbNativePickerPreviousPath,
      clean(container.__hmbNativePickerBrowseActionId) || `browse-resume-${Date.now()}`,
      true,
    );
  }

  const submitSceneRead = (requestedPath, sourceLabel = "READ") => {
    const currentLocal = currentWidgetState();
    const liveScenePath = clean(
      requestedPath
      || hmbResolveMayaSceneDraftPath(container, currentLocal),
    ).replace(/^["']|["']$/g, "");
    const currentAvailability = pickerButtonAvailability(
      currentLocal,
      liveScenePath,
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    if (!isMayaScenePath(liveScenePath)) {
      appendImmediateLogLine("ERROR", `${sourceLabel} requires a Maya .mb/.ma or Blender .blend absolute path.`);
      return false;
    }
    if (!currentAvailability.readEnabled) {
      appendImmediateLogLine(
        "WARNING",
        ((/\.blend$/i.test(liveScenePath) ? currentLocal.blender_available : currentLocal.maya_available))
          ? "READ is already pending, running, or complete for this scene."
          : `READ is disabled because no ${/\.blend$/i.test(liveScenePath) ? "Blender" : "Maya mayabatch"} executable is available.`,
      );
      return false;
    }
    const actionId = `read-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
    delete container.__hmbPickerOutlinerDraft;
    delete container.__hmbOutlinerSearchDraft;
    const fields = container.__hmbPickerInteractionDraft?.fields;
    for (const key of HMB_PICKER_SCENE_FIELDS) fields?.delete(key);
    fields?.delete("active_snapshot_uid");
    fields?.delete("viewport_mode");
    const readRequest = hmbClaimPickerReadRequest(container, currentLocal, actionId, liveScenePath);
    if (!readRequest) return false;
    container.__hmbPickerReadErrors?.delete(readRequest.key);
    const pendingDisplay = appendActivityLog({
      ...currentLocal,
      scene_draft_path: liveScenePath,
      scene_request_path: liveScenePath,
      message: "READ command is waiting for Python acknowledgement. Other controls remain available.",
    }, "INFO", `${sourceLabel}: ${liveScenePath}`);
    applyImmediateCommandUi(pendingDisplay);
    const result = dispatchCommand("read_scene", {
      scene_path: liveScenePath,
      picker_shot_uuid: currentLocal.active_picker_shot_uuid,
      output_width: Number(currentLocal.output_width || 1280),
      output_height: Number(currentLocal.output_height || 720),
    }, actionId);
    if (!result.delivered) {
      hmbReleasePickerReadRequest(container, readRequest);
      applyImmediateCommandUi({
        ...currentLocal,
        message: "READ was not submitted because HMB_PICKER_COMMAND is unavailable.",
      });
      return false;
    }
    appendImmediateLogLine("INFO", "READ request submitted through HMB_PICKER_COMMAND. Waiting for Python acknowledgement.");
    scheduleReadAckTimeout(readRequest);
    if (result.deliveryPromise) {
      result.deliveryPromise.then((outcome) => {
        if (outcome?.ok) return;
        const latest = currentWidgetState();
        if (clean(latest.backend_ack_action_id) === actionId) return;
        if (!hmbReleasePickerReadRequest(container, readRequest)) return;
        if (clean(latest.runtime_instance_id) !== readRequest.runtime || clean(latest.active_picker_shot_uuid) !== readRequest.shot) return;
        applyImmediateCommandUi({
          ...latest,
          message: "READ transport was rejected before Python could acknowledge it.",
        });
      });
    }
    return true;
  };
  on(container.querySelector("#read-scene"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    submitSceneRead("", "READ");
  });
  const queueOutputChoice = (event, field, enabledMessage, disabledMessage) => {
    event?.stopPropagation?.();
    const currentLocal = currentWidgetState();
    const enabled = !!event?.target?.checked;
    const message = enabled ? enabledMessage : disabledMessage;
    const next = appendActivityLog({
      ...currentLocal,
      [field]: enabled,
      message,
    }, "INFO", message);
    // The native checkbox has already painted its new value. Mirror the other
    // three controls only if needed, append one local log row, then coalesce
    // the large HMB_PICKER_STATE publication after the second paint.
    hmbApplyPickerOutputChoicesToDom(
      container,
      next,
      pickerLocalInteractionLocked(next),
    );
    const liveDraftPath = clean(
      hmbResolveMayaSceneDraftPath(container, next),
    );
    const outputAvailability = pickerButtonAvailability(
      next,
      liveDraftPath,
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    const playblastButton = container.querySelector("#run-video");
    hmbPatchPickerRunAction(playblastButton, next, container, outputAvailability);
    if (playblastButton?.dataset.pickerAction === "generate" && pickerLocalInteractionLocked(next)) playblastButton.disabled = true;
    appendImmediateLogLine("INFO", message);
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: true },
    });
  };
  on(container.querySelector("#original-preview-toggle"), "change", (event) => queueOutputChoice(
    event,
    "original_enabled",
    "Original selected. It will run only when Generate Playblast is pressed.",
    "Original deselected. The next Generate Playblast will omit it.",
  ));
  on(container.querySelector("#mask-playblast-toggle"), "change", (event) => queueOutputChoice(
    event,
    "mask_enabled",
    "Mask selected. It will run only when Generate Playblast is pressed.",
    "Mask deselected. The next Generate Playblast will omit it.",
  ));
  on(container.querySelector("#depth-playblast-toggle"), "change", (event) => queueOutputChoice(
    event,
    "depth_enabled",
    "Depth selected. It will run only when Generate Playblast is pressed.",
    "Depth deselected. The next Generate Playblast will omit it.",
  ));
  on(container.querySelector("#motion-guide-toggle"), "change", (event) => queueOutputChoice(
    event,
    "motion_guide_enabled",
    "Motion Guide selected. It will run only when Generate Playblast is pressed.",
    "Motion Guide deselected. The next Generate Playblast will omit it.",
  ));
  on(container.querySelector("#stop-read"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    const currentLocal = currentWidgetState();
    const localReadPending = !!container.__hmbReadCommandPending;
    const localOriginalPending = !!container.__hmbOriginalCommandPending;
    const shotRead = currentLocal.read_requests_by_shot?.[clean(currentLocal.active_picker_shot_uuid)];
    const processPid = clean(shotRead?.status) === "queued" ? 0 : Math.max(0, Number(currentLocal.active_process_pid || 0));
    const activeNow = pickerButtonAvailability(currentLocal, "", localReadPending, localOriginalPending).stopEnabled;
    if (!activeNow) {
      appendImmediateLogLine("INFO", "STOP ignored because no active or pending operation is visible.");
      return;
    }
    const actionId = `stop-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
    const action = processPid > 0 ? "stop_read" : "cancel_pending";
    const activeOperationKind = clean(currentLocal.operation_kind);
    const targetOriginal = (
      localOriginalPending
      || activeOperationKind === "render_original_preview"
      || clean(currentLocal.status).toUpperCase() === "GENERATING_ORIGINAL"
      || clean(currentLocal.scene_stage).toUpperCase() === "ORIGINAL_RENDERING"
    );
    const readActionId = clean(container.__hmbReadActionId);
    const originalActionId = clean(container.__hmbOriginalActionId);
    const targetActionId = clean(
      (["queued", "running"].includes(clean(shotRead?.status)) ? shotRead.action_id : "")
      ||
      (targetOriginal ? originalActionId : readActionId)
      || (targetOriginal ? readActionId : originalActionId)
      || currentLocal.backend_ack_action_id,
    );
    const result = dispatchCommand(action, {
      target_action_id: targetActionId,
      active_process_pid: processPid,
    }, actionId);
    if (!result.delivered) {
      appendImmediateLogLine("ERROR", "STOP could not be delivered to HMB_PICKER_COMMAND.");
      return;
    }
    const clearStoppedLocalPending = () => {
      if (targetActionId && targetActionId === readActionId) {
        const requests = container.__hmbPickerReadRequests;
        const ownedRead = requests?.get(hmbPickerReadRequestKey(currentLocal.runtime_instance_id, currentLocal.active_picker_shot_uuid));
        if (ownedRead?.actionId === targetActionId) hmbReleasePickerReadRequest(container, ownedRead);
        if (requests instanceof Map) {
          hmbProjectPickerReadRequest(container, currentWidgetState(false));
        } else if (clean(container.__hmbReadActionId) === targetActionId) {
          container.__hmbReadCommandPending = false;
          container.__hmbReadActionId = "";
          if (container.__hmbReadAckTimer) {
            try { clearTimeout(container.__hmbReadAckTimer); } catch (_error) {}
            delete container.__hmbReadAckTimer;
          }
        }
      }
      if (targetActionId && targetActionId === originalActionId) {
        container.__hmbOriginalCommandPending = false;
        container.__hmbOriginalActionId = "";
        delete container.__hmbOriginalRequestedEnabled;
        if (container.__hmbOriginalAckTimer) {
          try { clearTimeout(container.__hmbOriginalAckTimer); } catch (_error) {}
          delete container.__hmbOriginalAckTimer;
        }
      }
    };
    if (result.deliveryPromise) {
      result.deliveryPromise.then((outcome) => {
        if (outcome?.ok) {
          clearStoppedLocalPending();
          return;
        }
        appendImmediateLogLine("ERROR", "STOP transport was rejected; the pending guard remains active.");
      });
    } else {
      clearStoppedLocalPending();
    }
    if (processPid > 0) {
      appendImmediateLogLine("WARNING", `STOP requested termination of PID ${processPid}.`);
      applyImmediateCommandUi({ ...currentLocal, message: `Stopping active process PID ${processPid}.` });
    } else {
      appendImmediateLogLine("WARNING", "Pending operation cancelled before an external process PID existed.");
      applyImmediateCommandUi({ ...currentLocal, message: "Pending operation cancelled before Maya or FFmpeg started." });
    }
  });
  on(container.querySelector("#create-snapshot"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    const currentLocal = currentWidgetState();
    const outputSelection = hmbSnapshotOutputSelection(currentLocal, container);
    const selectedRoles = ["original", "mask", "depth"].filter((role) => outputSelection[`include_${role}`]);
    if (!selectedRoles.length) {
      appendImmediateLogLine("WARNING", "Select at least one Snapshot output: Original, Mask, or Depth.");
      return;
    }
    const currentAvailability = pickerButtonAvailability(
      { ...currentLocal, original_enabled: outputSelection.include_original,
        mask_enabled: outputSelection.include_mask, depth_enabled: outputSelection.include_depth },
      clean(currentLocal.scene_request_path || currentLocal.scene_path),
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    if (!currentAvailability.snapshotEnabled) {
      appendImmediateLogLine(
        "WARNING",
        "SNAPSHOT requires a completed READ, a paused viewport frame, a camera, and valid output timing.",
      );
      return;
    }
    mediaController.pause();
    const liveSlot = 1;
    const frame = clamp(
      Number(container.querySelector("#video-frame-number")?.value || container.__hmbViewportFrame || currentLocal.current_frame),
      Number(currentLocal.start_frame || 0),
      Number(currentLocal.end_frame || currentLocal.start_frame || 0),
    );
    const result = dispatchCommand("render_snapshot", {
      scene_path: clean(currentLocal.scene_request_path || currentLocal.scene_path),
      selected_video_slot: liveSlot,
      video_uid: clean(currentLocal.preview_video_uid || currentLocal.selected_video_uid),
      snapshot_frame: frame,
      ...outputSelection,
      output_width: Number(currentLocal.output_width || 1280),
      output_height: Number(currentLocal.output_height || 720),
      authoring_state: {
        original_enabled: outputSelection.include_original,
        mask_enabled: outputSelection.include_mask,
        depth_enabled: outputSelection.include_depth,
        depth_settings: hmbNormalizeDepthSettings(currentLocal.depth_settings),
        state_revision: Number(currentLocal.state_revision || 0),
        selected_camera: clean(currentLocal.selected_camera || currentLocal.camera),
        slot_assignments: Array.isArray(currentLocal.slot_assignments) ? currentLocal.slot_assignments : [],
        slot_visibility: Array.isArray(currentLocal.slot_visibility) ? currentLocal.slot_visibility : [],
        smooth_preview_overrides: currentLocal.smooth_preview_overrides,
        output_width: Number(currentLocal.output_width || 1280),
        output_height: Number(currentLocal.output_height || 720),
      },
    }, "", { reserveVisibility: true });
    if (result.duplicate) return;
    if (!result.delivered) {
      appendImmediateLogLine("ERROR", "SNAPSHOT could not be delivered to HMB_PICKER_COMMAND.");
    } else {
      appendImmediateLogLine("INFO", `Snapshot requested at Maya frame ${frame}: ${selectedRoles.join(", ")}.`);
    }
  });
  on(container.querySelector("#delete-snapshot"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    const currentLocal = currentWidgetState();
    const activeSnapshot = hmbSnapshotHistory(currentLocal).find(
      (item) => clean(item.snapshot_uid) === clean(currentLocal.active_snapshot_uid),
    ) || null;
    if (!activeSnapshot) {
      appendImmediateLogLine("WARNING", "No active snapshot is available to delete.");
      return;
    }
    const liveSlot = Number(activeSnapshot.render_video_slot || activeSnapshot.video_slot || 1);
    const deletion = hmbBeginOptimisticPickerSnapshotDeletion(container, currentLocal, activeSnapshot.snapshot_uid);
    if (!deletion.action_id) return;
    hmbClearDeletedPickerSnapshotPreview(container, activeSnapshot);
    container.__hmbPendingPickerState = normalize(deletion.state);
    if (container.__hmbPickerPaintFirstState) {
      hmbCancelVideoPickerPaintFirstTask(container, "state-publication");
      delete container.__hmbPickerPaintFirstState;
      delete container.__hmbPickerPaintFirstPublication;
    }
    patchPickerWorkspaceExperience(deletion.state);
    applyImmediateCommandUi(deletion.state);
    const rollback = () => {
      if (container.__hmbVideoPickerDeleted === true) return;
      const restored = hmbRejectOptimisticPickerSnapshotDeletion(container, currentWidgetState(), deletion.action_id);
      container.__hmbPendingPickerState = normalize(restored);
      patchPickerWorkspaceExperience(restored);
      applyImmediateCommandUi(restored);
    };
    const result = dispatchCommand("delete_snapshot", {
      scene_path: clean(currentLocal.scene_request_path || currentLocal.scene_path),
      selected_video_slot: liveSlot,
      snapshot_uid: clean(activeSnapshot.snapshot_uid),
    }, deletion.action_id);
    if (!result.delivered) {
      rollback();
      appendImmediateLogLine("ERROR", "Snapshot delete command could not be delivered.");
    }
    result.deliveryPromise?.then?.((outcome) => { if (outcome?.ok === false) rollback(); });
  });
  const stopCurrentPlayblast = (button, live, availability) => {
    const operationId = clean(live.operation_id);
    if (!availability.stopPlayblastEnabled || button.dataset.pickerOperation !== operationId
      || container.__hmbStoppingPlayblastId === operationId) return;
    container.__hmbStoppingPlayblastId = operationId;
    hmbPatchPickerRunAction(button, live, container, availability);
    const result = dispatchCommand("cancel_generate", {
      operation_id: operationId,
      picker_shot_uuid: live.active_picker_shot_uuid,
    });
    const restoreOnFailure = () => {
      if (container.__hmbStoppingPlayblastId !== operationId) return;
      delete container.__hmbStoppingPlayblastId;
      applyImmediateCommandUi(currentWidgetState());
    };
    if (!result.delivered) restoreOnFailure();
    else result.deliveryPromise?.then(outcome => { if (!outcome.ok) restoreOnFailure(); });
  };
  on(container.querySelector("#run-video"), "click", (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
    const currentLocal = currentWidgetState();
    const liveDraftPath = clean(
      hmbResolveMayaSceneDraftPath(container, currentLocal),
    );
    const currentAvailability = pickerButtonAvailability(
      currentLocal,
      liveDraftPath,
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    if (event.currentTarget?.dataset.pickerAction === "stop") {
      stopCurrentPlayblast(event.currentTarget, currentLocal, currentAvailability);
      return;
    }
    if (!currentAvailability.playblastEnabled) {
      appendImmediateLogLine(
        "WARNING",
        "PLAYBLAST requires a completed READ snapshot, a camera, and a valid output frame range.",
      );
      return;
    }
    const originalEnabled = !!currentLocal.original_enabled;
    const maskEnabled = !!currentLocal.mask_enabled;
    const depthEnabled = !!currentLocal.depth_enabled;
    const motionGuideEnabled = !!currentLocal.motion_guide_enabled;
    const selectedOutputs = [
      ["Original", originalEnabled],
      ["Mask", maskEnabled],
      ["Depth", depthEnabled],
      ["Motion Guide", motionGuideEnabled],
    ].filter(([, enabled]) => enabled).map(([label]) => label);
    if (!selectedOutputs.length) {
      appendImmediateLogLine(
        "WARNING",
        "Select at least one output: Original, Mask, Depth, or Motion Guide.",
      );
      return;
    }
    const liveSlot = 1;
    container.__hmbPickerGenerateTargetUuid = clean(currentLocal.active_picker_shot_uuid);
    const result = dispatchCommand("run_video", {
      scene_path: clean(currentLocal.scene_request_path || currentLocal.scene_path),
      selected_video_slot: liveSlot,
      output_width: Number(currentLocal.output_width || 1280),
      output_height: Number(currentLocal.output_height || 720),
      include_original: originalEnabled,
      include_mask: maskEnabled,
      include_depth: depthEnabled,
      include_motion_guide: motionGuideEnabled,
      authoring_state: {
        depth_settings: hmbNormalizeDepthSettings(currentLocal.depth_settings),
        state_revision: Number(currentLocal.state_revision || 0),
        selected_camera: clean(currentLocal.selected_camera || currentLocal.camera),
        slot_assignments: Array.isArray(currentLocal.slot_assignments)
          ? currentLocal.slot_assignments
          : [],
        slot_visibility: Array.isArray(currentLocal.slot_visibility)
          ? currentLocal.slot_visibility
          : [],
        smooth_preview_overrides: currentLocal.smooth_preview_overrides,
        original_enabled: originalEnabled,
        mask_enabled: maskEnabled,
        depth_enabled: depthEnabled,
        motion_guide_enabled: motionGuideEnabled,
        output_width: Number(currentLocal.output_width || 1280),
        output_height: Number(currentLocal.output_height || 720),
      },
    }, "", { reserveVisibility: true });
    if (result.duplicate) return;
    if (!result.delivered) {
      appendImmediateLogLine("ERROR", "PLAYBLAST could not be delivered to HMB_PICKER_COMMAND.");
    }
  });
  const applyPlayblastSize = (width, height) => {
    const liveState = currentWidgetState();
    const label = `${width} × ${height}`;
    const next = appendActivityLog({
      ...liveState,
      output_width: width,
      output_height: height,
      message: `Playblast resolution set to ${label}.`,
    }, "INFO", `Playblast resolution set to ${label}.`);
    hmbApplyPickerResolutionToDom(container, width, height);
    schedulePickerStatePublicationAfterPaint(next, { commitOptions: {} });
  };
  const customPlayblastSize = container.querySelector("#playblast-custom-resolution");
  on(container.querySelector("#playblast-resolution"), "change", (event) => {
    const selected = HMB_PLAYBLAST_RESOLUTIONS.find((item) => item.value === event.target.value);
    if (selected) {
      applyPlayblastSize(selected.width, selected.height);
    } else if (customPlayblastSize) {
      customPlayblastSize.hidden = false;
      customPlayblastSize.focus();
      customPlayblastSize.select();
    }
  });
  on(customPlayblastSize, "change", () => {
    const match = /^(\d+)\s*[x×]\s*(\d+)$/i.exec(customPlayblastSize.value.trim());
    const dimensions = match && hmbPlayblastDimensions(match[1], match[2]);
    if (dimensions) {
      customPlayblastSize.value = dimensions.join("×");
      applyPlayblastSize(...dimensions);
    } else {
      const current = currentWidgetState();
      customPlayblastSize.value = `${current.output_width}×${current.output_height}`;
    }
  });
  on(customPlayblastSize, "keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      customPlayblastSize.blur();
    }
  });
  on(container.querySelector("#clear-activity-log"), "click", () => {
    commit({
      ...currentWidgetState(),
      activity_log: [],
      activity_log_text: "",
      activity_log_text_user_edited: true,
      activity_log_cleared: true,
      message: "",
    });
  });
  const outlinerSearchInput = container.querySelector("#outliner-search");
  let outlinerSearchPublishTimer = null;
  let outlinerSearchRenderTimer = null;
  const renderOutlinerSearchDraft = (resetScroll = false) => {
    if (outlinerSearchRenderTimer) clearTimeout(outlinerSearchRenderTimer);
    outlinerSearchRenderTimer = null;
    const draft = container.__hmbOutlinerSearchDraft;
    if (!draft) return false;
    const scroll = container.querySelector(".outliner-scroll");
    if (resetScroll && scroll) scroll.scrollTop = 0;
    const localState = { ...currentWidgetState(), outliner_search: clean(draft.value) };
    return hmbRenderPickerOutlinerLocal(
      container,
      localState,
      tr,
      pickerLocalInteractionLocked(localState),
    );
  };
  const scheduleOutlinerSearchRender = () => {
    if (outlinerSearchRenderTimer) clearTimeout(outlinerSearchRenderTimer);
    outlinerSearchRenderTimer = setTimeout(
      () => renderOutlinerSearchDraft(true),
      HMB_PICKER_OUTLINER_SEARCH_RENDER_DELAY_MS,
    );
  };
  const publishOutlinerSearchDraft = () => {
    if (outlinerSearchPublishTimer) clearTimeout(outlinerSearchPublishTimer);
    outlinerSearchPublishTimer = null;
    const draft = container.__hmbOutlinerSearchDraft;
    if (!draft) return;
    renderOutlinerSearchDraft(true);
    const value = clean(draft.value);
    delete container.__hmbOutlinerSearchDraft;
    commit(
      { ...currentWidgetState(), outliner_search: value },
      { suppressMatchingEcho: true },
    );
  };
  const scheduleOutlinerSearchPublish = () => {
    if (outlinerSearchPublishTimer) clearTimeout(outlinerSearchPublishTimer);
    const dueAtMs = Number(container.__hmbOutlinerSearchDraft?.dueAtMs || Date.now());
    outlinerSearchPublishTimer = setTimeout(
      publishOutlinerSearchDraft,
      Math.max(0, dueAtMs - Date.now()),
    );
  };
  on(outlinerSearchInput, "input", (event) => {
    const value = clean(event?.target?.value);
    container.__hmbOutlinerSearchDraft = {
      value,
      dueAtMs: Date.now() + 180,
      expiresAtMs: Date.now() + 3000,
    };
    scheduleOutlinerSearchRender();
    scheduleOutlinerSearchPublish();
  });
  on(outlinerSearchInput, "change", publishOutlinerSearchDraft);
  on(outlinerSearchInput, "blur", publishOutlinerSearchDraft);
  on(outlinerSearchInput, "keydown", (event) => {
    if (event.key === "Enter") publishOutlinerSearchDraft();
  });
  if (container.__hmbOutlinerSearchDraft) scheduleOutlinerSearchPublish();
  activeCleanup.push(() => {
    if (outlinerSearchPublishTimer) clearTimeout(outlinerSearchPublishTimer);
    outlinerSearchPublishTimer = null;
    if (outlinerSearchRenderTimer) clearTimeout(outlinerSearchRenderTimer);
    outlinerSearchRenderTimer = null;
  });

  const outlinerScroll = container.querySelector(".outliner-scroll");
  let outlinerVirtualScrollFrame = 0;
  const renderVirtualOutlinerWindow = () => {
    outlinerVirtualScrollFrame = 0;
    if (!outlinerScroll) return;
    const liveState = currentWidgetState(false);
    const desired = hmbPickerOutlinerWindow(
      liveState,
      Number(outlinerScroll.scrollTop || 0),
      Number(outlinerScroll.clientHeight || 0),
    );
    const list = outlinerScroll.querySelector?.(".outliner-list");
    if (
      list
      && Number(list.getAttribute?.("data-outliner-start") || 0) === desired.start
      && Number(list.getAttribute?.("data-outliner-end") || 0) === desired.end
    ) return;
    hmbRenderPickerOutlinerLocal(
      container,
      liveState,
      tr,
      pickerLocalInteractionLocked(liveState),
    );
  };
  on(outlinerScroll, "scroll", () => {
    if (outlinerVirtualScrollFrame) return;
    const raf = typeof requestAnimationFrame === "function"
      ? requestAnimationFrame
      : (callback) => setTimeout(callback, 0);
    outlinerVirtualScrollFrame = raf(renderVirtualOutlinerWindow);
  }, { passive: true });
  activeCleanup.push(() => {
    if (!outlinerVirtualScrollFrame) return;
    if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(outlinerVirtualScrollFrame);
    else clearTimeout(outlinerVirtualScrollFrame);
    outlinerVirtualScrollFrame = 0;
  });
  const selectOutlinerPath = (path, modifiers = {}) => {
    const next = hmbPickerSelectOutlinerPath(currentWidgetState(false), path, modifiers);
    const interactionLocked = pickerLocalInteractionLocked(next);
    const outlinerUpdated = hmbPatchPickerOutlinerFeedback(container, next, interactionLocked);
    hmbApplyPickerPaletteSelectionToDom(container, next, interactionLocked);
    hmbRememberPickerOutlinerDraft(container, next);
    if (modifiers.type === "keydown") {
      const row = Array.from(outlinerScroll?.querySelectorAll?.("[data-group-path]") || [])
        .find(item => clean(item.getAttribute("data-group-path")) === path);
      if (row) row.focus?.({ preventScroll: true });
      else hmbRenderPickerOutlinerLocal(container, next, tr, interactionLocked, { forcePath: path, focusPath: path });
    }
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: outlinerUpdated },
    });
  };
  const toggleOutlinerPath = (path) => {
    const liveState = currentWidgetState();
    const expanded = new Set(liveState.outliner_expanded);
    if (expanded.has(path)) expanded.delete(path); else expanded.add(path);
    const next = { ...liveState, outliner_expanded: Array.from(expanded) };
    const outlinerUpdated = hmbRenderPickerOutlinerLocal(
      container,
      next,
      tr,
      pickerLocalInteractionLocked(next),
    );
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: outlinerUpdated },
    });
  };
  const publishDepthSettings = (next) => {
    const updated = hmbRenderPickerOutlinerLocal(container, next, tr, pickerLocalInteractionLocked(next));
    schedulePickerStatePublicationAfterPaint(next, { commitOptions: { suppressMatchingEcho: updated } });
  };
  on(container.querySelector("#depth-distance-range"), "change", event => {
    const live = currentWidgetState();
    if (pickerLocalInteractionLocked(live) || container.__hmbPickerOperationSubmissionPending) return;
    publishDepthSettings({ ...live, depth_settings: { ...hmbNormalizeDepthSettings(live.depth_settings), range: event.target.value } });
  });
  const toggleOutlinerVisibility = (path) => {
    const liveState = currentWidgetState();
    const availability = pickerButtonAvailability(
      liveState,
      clean(liveState.scene_request_path || liveState.scene_path),
      !!container.__hmbReadCommandPending,
      !!container.__hmbOriginalCommandPending,
    );
    if (availability.operationBusy || container.__hmbPickerOperationSubmissionPending) {
      hmbSetPickerVisibilityBusy(container, true);
      appendImmediateLogLine("WARNING", "Visibility is locked until the active Maya operation finishes.");
      return;
    }
    const next = hmbPickerToggleOutlinerVisibility(liveState, path);
    if (next === liveState) return;
    const outlinerUpdated = hmbRenderPickerOutlinerLocal(
      container,
      next,
      tr,
      pickerLocalInteractionLocked(next),
    );
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: outlinerUpdated },
    });
  };
  const clearOutlinerColor = (path) => {
    const liveState = currentWidgetState(false);
    if (pickerLocalInteractionLocked(liveState)) return;
    const next = hmbPickerClearOutlinerColor(liveState, path);
    if (next === liveState) return;
    const outlinerUpdated = hmbPatchPickerOutlinerFeedback(container, next, false);
    hmbApplyPickerPaletteSelectionToDom(container, next, false);
    hmbRememberPickerOutlinerDraft(container, next, true);
    syncMaskCopy(next, { edited:true });
    schedulePickerStatePublicationAfterPaint(next, {
      commitOptions: { suppressMatchingEcho: outlinerUpdated },
    });
  };
  on(outlinerScroll, "pointerdown", (event) => event.stopPropagation?.());
  on(outlinerScroll, "click", (event) => {
    event.stopPropagation?.();
    const smooth = event.target?.closest?.("[data-smooth-path]");
    if (smooth) {
      event.preventDefault?.();
      const live = currentWidgetState();
      if (!smooth.disabled && !pickerLocalInteractionLocked(live) && !container.__hmbPickerOperationSubmissionPending) {
        const next = hmbPickerToggleOutlinerSmooth(live, clean(smooth.getAttribute("data-smooth-path")));
        if (next !== live) publishDepthSettings(next);
      }
      return;
    }
    const clearColor = event.target?.closest?.("[data-clear-color-path]");
    if (clearColor) {
      event.preventDefault?.();
      if (!clearColor.disabled) clearOutlinerColor(clean(clearColor.getAttribute?.("data-clear-color-path")));
      return;
    }
    const depthToggle = event.target?.closest?.("[data-depth-toggle-path]");
    if (depthToggle) {
      event.preventDefault?.();
      const live = currentWidgetState();
      const settings = hmbNormalizeDepthSettings(live.depth_settings);
      const expanded = new Set(settings.expanded_roots);
      const path = clean(depthToggle.getAttribute("data-depth-toggle-path"));
      if (expanded.has(path)) expanded.delete(path); else expanded.add(path);
      publishDepthSettings({ ...live, depth_settings: { ...settings, expanded_roots: Array.from(expanded) } });
      return;
    }
    const visibility = event.target?.closest?.("[data-visibility-path]");
    if (visibility) {
      event.preventDefault?.();
      toggleOutlinerVisibility(clean(visibility.getAttribute?.("data-visibility-path")));
      return;
    }
    const toggle = event.target?.closest?.("[data-toggle-path]");
    if (toggle) {
      event.preventDefault?.();
      toggleOutlinerPath(clean(toggle.getAttribute?.("data-toggle-path")));
      return;
    }
    const row = event.target?.closest?.("[data-group-path]");
    if (row) {
      event.preventDefault?.();
      selectOutlinerPath(clean(row.getAttribute?.("data-group-path")), event);
    }
  });
  on(outlinerScroll, "keydown", (event) => {
    const row = event.target?.closest?.("[data-group-path]");
    if (!row || event.target !== row) return;
    if (["Enter", " "].includes(event.key)) {
      event.preventDefault();
      event.stopPropagation();
      selectOutlinerPath(clean(row.getAttribute?.("data-group-path")), event);
      return;
    }
    if (["ArrowUp", "ArrowDown"].includes(event.key)) {
      const liveState = currentWidgetState();
      const visibleNodes = filteredVisibleNodes(liveState);
      const path = clean(row.getAttribute?.("data-group-path"));
      const currentIndex = visibleNodes.findIndex((item) => clean(item?.full_path) === path);
      const nextIndex = Math.max(0, Math.min(
        visibleNodes.length - 1,
        currentIndex + (event.key === "ArrowUp" ? -1 : 1),
      ));
      const targetPath = clean(visibleNodes[nextIndex]?.full_path);
      if (!targetPath || targetPath === path) return;
      event.preventDefault();
      if (event.shiftKey) selectOutlinerPath(targetPath, event);
      let target = Array.from(outlinerScroll.querySelectorAll?.("[data-group-path]") || [])
        .find((item) => clean(item.getAttribute?.("data-group-path")) === targetPath);
      if (!target) {
        const viewportRows = Math.max(1, Math.floor(
          Number(outlinerScroll.clientHeight || HMB_PICKER_OUTLINER_ROW_HEIGHT)
            / HMB_PICKER_OUTLINER_ROW_HEIGHT,
        ));
        outlinerScroll.scrollTop = Math.max(
          0,
          (nextIndex - Math.floor(viewportRows / 2)) * HMB_PICKER_OUTLINER_ROW_HEIGHT,
        );
        hmbRenderPickerOutlinerLocal(
          container,
          liveState,
          tr,
          pickerLocalInteractionLocked(liveState),
          { forcePath: targetPath, focusPath: targetPath },
        );
        target = Array.from(outlinerScroll.querySelectorAll?.("[data-group-path]") || [])
          .find((item) => clean(item.getAttribute?.("data-group-path")) === targetPath);
      }
      for (const item of outlinerScroll.querySelectorAll?.("[data-group-path]") || []) {
        item.setAttribute("tabindex", item === target ? "0" : "-1");
      }
      target?.focus?.({ preventScroll: true });
      return;
    }
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    const path = clean(row.getAttribute?.("data-group-path"));
    const liveState = currentWidgetState();
    const node = hmbPickerAllOutlinerNodes(liveState).find((item) => clean(item.full_path) === path);
    if (!node) return;
    if (Array.isArray(node.depth_meshes) && node.depth_meshes.length) {
      const settings = hmbNormalizeDepthSettings(liveState.depth_settings);
      const expanded = new Set(settings.expanded_roots);
      const shouldExpand = event.key === "ArrowRight";
      if (expanded.has(path) !== shouldExpand) {
        event.preventDefault();
        if (shouldExpand) expanded.add(path); else expanded.delete(path);
        publishDepthSettings({ ...liveState, depth_settings: { ...settings, expanded_roots: Array.from(expanded) } });
      }
      return;
    }
    const expanded = new Set(liveState.outliner_expanded);
    if (event.key === "ArrowRight" && Number(node.child_count || 0) > 0 && !expanded.has(path)) {
      event.preventDefault();
      toggleOutlinerPath(path);
    } else if (event.key === "ArrowLeft" && expanded.has(path)) {
      event.preventDefault();
      toggleOutlinerPath(path);
    } else if (event.key === "ArrowLeft" && clean(node.parent_path)) {
      event.preventDefault();
      const parentPath = clean(node.parent_path);
      let parentRow = Array.from(outlinerScroll.querySelectorAll?.("[data-group-path]") || [])
        .find((item) => clean(item.getAttribute?.("data-group-path")) === parentPath);
      if (!parentRow) {
        const visibleNodes = filteredVisibleNodes(liveState);
        const parentIndex = visibleNodes.findIndex((item) => clean(item?.full_path) === parentPath);
        if (parentIndex >= 0) {
          outlinerScroll.scrollTop = Math.max(0, parentIndex * HMB_PICKER_OUTLINER_ROW_HEIGHT);
          hmbRenderPickerOutlinerLocal(
            container,
            liveState,
            tr,
            pickerLocalInteractionLocked(liveState),
            { forcePath: parentPath, focusPath: parentPath },
          );
          parentRow = Array.from(outlinerScroll.querySelectorAll?.("[data-group-path]") || [])
            .find((item) => clean(item.getAttribute?.("data-group-path")) === parentPath);
        }
      }
      parentRow?.focus?.({ preventScroll: true });
    }
  });
  hmbInstallPickerValueControlDelegation(
    container.querySelector(".picker-camera-control"),
    "[data-camera-path]",
    "data-camera-path",
    (cameraPath) => {
      const next = { ...currentWidgetState(), selected_camera: cameraPath };
      hmbApplyPickerCameraSelectionToDom(container, next);
      schedulePickerStatePublicationAfterPaint(next);
    },
    activeCleanup,
  );
  hmbInstallPickerValueControlDelegation(
    container.querySelector(".palette-head"),
    "[data-color]",
    "data-color",
    (color) => applyColor(color),
    activeCleanup,
  );
  on(container.querySelector("#import-video-asset"), "change", (event) => {
    const files = Array.from(event.target?.files || []);
    const preserveEditWorkspace = container.__hmbVideoImportDialogSession?.preserveEditWorkspace === true;
    const liveState = currentWidgetState();
    const pickerShotUuid = hmbConsumeVideoPickerFileInputTarget(
      container,
      liveState.active_picker_shot_uuid,
      event.target,
    );
    // A cancelled/deleted/remounted chooser has no owner. Never import its
    // late files into whichever Shot happens to be active now.
    if (!pickerShotUuid || !liveState.picker_shots.some(row => row.workspace_uuid === pickerShotUuid)
        || container.__hmbVideoPickerDeleted === true || disposed) {
      event.target.value = "";
      return;
    }
    if (!files.length) {
      event.target.value = "";
      return;
    }
    const sources = files.map((file) => ({
      source_path: clean(file.path || file.webkitRelativePath),
      label: clean(file.name),
    })).filter((item) => item.source_path);
    if (sources.length !== files.length) {
      appendImmediateLogLine(
        "WARNING",
        `${files.length - sources.length} selected MP4 file(s) did not expose a local path and were skipped.`,
      );
    }
    if (!sources.length) {
      appendImmediateLogLine("ERROR", "The selected MP4 files did not expose local paths; no second file browser was opened.");
      event.target.value = "";
      return;
    }
    const result = dispatchCommand("import_video_assets", {
        sources,
        select_if_capacity: true,
        picker_shot_uuid: pickerShotUuid,
        preserve_edit_workspace: preserveEditWorkspace,
      });
    appendImmediateLogLine(
      result.delivered ? "INFO" : "ERROR",
      result.delivered
        ? `Batch import requested for ${sources.length} MP4 file(s).`
        : "The MP4 import request could not be delivered.",
    );
    event.target.value = "";
  });
  const playInPreview = (event, button) => {
    event.preventDefault?.();
    event.stopPropagation?.();
    if (container.__hmbVideoPickerExpanded !== true) return;
    const uid = clean(button?.getAttribute?.("data-play-video-uid"));
    if (!uid) return;
    hmbCancelVideoPickerPendingPreviewStart(container);
    const liveState = currentWidgetState();
    const previewPlayer = container.querySelector("#picker-video");
    const livePreviewUid = clean((props?.disabled && previewPlayer?.getAttribute?.("data-video-uid"))
      || liveState.preview_video_uid || liveState.selected_video_uid);
    const alreadyForced = clean(container.__hmbForceVideoPreviewUid) === uid;
    const requested = hmbVideoPickerRequestedPlaybackUid(container) === uid;
    if (
      previewPlayer
      && livePreviewUid === uid
      && alreadyForced
      && (requested || (!previewPlayer.paused && !previewPlayer.ended))
    ) {
      hmbCancelVideoPickerPlaybackIntent(container, previewPlayer);
      hmbSyncVideoPickerPlayButtonState(container, "", false, tr);
      hmbPauseVideoPickerWithDebt(previewPlayer);
      hmbPatchVideoPickerPreviewDom(container, liveState, tr);
      mediaController.refresh(liveState);
      return;
    }
    container.__hmbAutoplayVideoUid = uid;
    container.__hmbForceVideoPreviewUid = uid;
    hmbSyncVideoPickerPlayButtonState(container, uid, true, tr);
    const nextState = livePreviewUid === uid
      ? { ...liveState, viewport_mode: "video" }
      : { ...hmbPreviewVideoAsset(liveState, uid), viewport_mode: "video" };
    hmbPatchVideoPickerPreviewDom(container, nextState, tr, {
      autoplay: true,
      playbackSurface: "viewport",
      onPlaybackError: (error, context, media, expected) => {
        hmbCancelVideoPickerPlaybackIntent(container, media);
        hmbSyncVideoPickerPlayButtonState(container, "", false, tr);
        reportPlaybackFailure(error, context || "Video-card playback", media, expected);
      },
    });
    mediaController.refresh(nextState);
    delete container.__hmbAutoplayVideoUid;
    if (!props?.disabled && (livePreviewUid !== uid || clean(liveState.viewport_mode).toLowerCase() !== "video")) {
      commit(nextState, { suppressMatchingEcho: true });
    }
  };
  const toggleVideoSelection = (event, selectionSurface) => {
    if (container.__hmbVideoPickerExpanded !== true) return;
    toggleSharedLoaderVideoSelection(event, selectionSurface);
  };
  const deleteVideoAsset = (event, button) => {
    event.preventDefault?.();
    event.stopPropagation?.();
    if (container.__hmbVideoPickerExpanded !== true || pickerLocalInteractionLocked()) return;
    const uid = clean(button?.getAttribute?.("data-delete-video-uid"));
    if (!uid) return;
    const liveState = currentWidgetState();
    const target = (Array.isArray(liveState.videos) ? liveState.videos : [])
      .find((item, index) => hmbVideoAssetUid(item, index) === uid);
    if (
      clean(liveState.preview_video_uid || liveState.selected_video_uid) === uid
      || clean(container.__hmbForceVideoPreviewUid) === uid
    ) {
      hmbPauseVideoPickerWithDebt(container.querySelector("#picker-video"));
      delete container.__hmbForceVideoPreviewUid;
      delete container.__hmbAutoplayVideoUid;
    }
    const deletion = optimisticallyRemoveLoadedVideo(liveState, uid);
    if (!deletion.action_id) return;
    const result = dispatchCommand("delete_video_asset", { video_uid: uid, picker_shot_uuid: deletion.picker_shot_uuid,
      preserve_edit_workspace: hmbPickerToolsSourceBrowseEnabled(container, liveState) }, deletion.action_id);
    watchLoadedVideoDeleteDelivery(deletion, result);
  };
  hmbInstallVideoAssetRootDelegation(
    container,
    {
      enabled: () => container.__hmbVideoPickerExpanded === true,
      play: playInPreview,
      select: toggleVideoSelection,
      remove: deleteVideoAsset,
    },
    activeCleanup,
  );
  activeCleanup.push(hmbInstallPickerSnapshotCanvasDrop(
    container, on, currentWidgetState,
    live => (container.__hmbNativeUiContract?.props?.disabled ?? props?.disabled)
      || pickerWorkspaceInteractionLocked(live),
    dispatchCommand,
  ));
  activeCleanup.push(hmbInstallVideoAssetDragReorder(container, {
    enabled: () => container.__hmbVideoPickerExpanded === true,
    locked: () => pickerLocalInteractionLocked(),
    currentState: currentWidgetState,
    commitState: commitSharedLoaderVideoDrag,
  }));
  let pointerInteractionActive = false;
  container.querySelectorAll("[data-resize-section]").forEach((handle) => {
    // One stable teardown slot owns the currently active drag for this handle.
    // Pointerdown may run many times during one mount, so registering a new
    // factory cleanup for every gesture would retain already-finished closures.
    let cancelActiveSectionResize = null;
    const cancelOwnedSectionResize = () => {
      const cancel = cancelActiveSectionResize;
      cancelActiveSectionResize = null;
      if (typeof cancel === "function") cancel();
    };
    activeCleanup.push(cancelOwnedSectionResize);
    on(handle, "pointerdown", (event) => {
      if (disposed || pointerInteractionActive || nativeNodeResizeActive
        || container.__hmbVideoPickerExpanded !== true || !container.contains(handle)
        || event.target?.closest?.("[data-resize-section]") !== handle
        || (event.button !== undefined && event.button !== 0)) return;
      event.preventDefault();
      event.stopPropagation();
      const key = clean(handle.getAttribute("data-resize-section"));
      const section = handle.closest(".side-section");
      if (!key || !section) return;
      cancelOwnedSectionResize();
      pointerInteractionActive = true;
      const startY = Number(event.clientY || 0);
      const pointerId = event.pointerId;
      const sectionRect = section.getBoundingClientRect?.();
      const offsetHeight = Number(section.offsetHeight || 0);
      const rectHeight = Number(sectionRect?.height || 0);
      const startHeight = offsetHeight > 0 ? offsetHeight : (rectHeight > 0 ? rectHeight : 120);
      const renderScale = offsetHeight > 0 && rectHeight > 0 ? rectHeight / offsetHeight : 1;
      const safeScale = Number.isFinite(renderScale) && renderScale > 0.05 ? renderScale : 1;
      let latestHeight = startHeight;
      let dragClosed = false;
      let sectionResizeFrame = 0;
      const requestSectionFrame = typeof window.requestAnimationFrame === "function"
        ? window.requestAnimationFrame.bind(window)
        : (callback) => window.setTimeout(callback, 0);
      const cancelSectionFrame = typeof window.cancelAnimationFrame === "function"
        ? window.cancelAnimationFrame.bind(window)
        : window.clearTimeout.bind(window);
      const applySectionHeight = () => {
        sectionResizeFrame = 0;
        if (dragClosed) return;
        section.style.height = `${latestHeight}px`;
        section.style.flexBasis = `${latestHeight}px`;
        hmbApplyPickerHostSizing(container, hmbPickerInnerRequiredHeight(container));
      };
      const originalInlineHeight = {
        value: clean(section.style?.getPropertyValue?.("height") || section.style?.height),
        priority: clean(section.style?.getPropertyPriority?.("height")),
      };
      const originalInlineFlexBasis = {
        value: clean(section.style?.getPropertyValue?.("flex-basis") || section.style?.flexBasis),
        priority: clean(section.style?.getPropertyPriority?.("flex-basis")),
      };
      const restoreInlineProperty = (cssName, fieldName, snapshot) => {
        if (!section.style) return;
        if (snapshot.value) {
          if (typeof section.style.setProperty === "function") {
            section.style.setProperty(cssName, snapshot.value, snapshot.priority);
          } else {
            section.style[fieldName] = snapshot.value;
          }
          return;
        }
        section.style.removeProperty?.(cssName);
        try { section.style[fieldName] = ""; } catch (_error) {}
      };
      const restoreSectionInlineSize = () => {
        restoreInlineProperty("height", "height", originalInlineHeight);
        restoreInlineProperty("flex-basis", "flexBasis", originalInlineFlexBasis);
      };
      try { handle.setPointerCapture?.(pointerId); } catch (_error) {}
      const move = (moveEvent) => {
        if (moveEvent.pointerId !== pointerId) return;
        moveEvent.preventDefault();
        const screenDelta = Number(moveEvent.clientY ?? startY) - startY;
        latestHeight = clamp(Math.round(startHeight + screenDelta / safeScale), 96, 900);
        if (!sectionResizeFrame) sectionResizeFrame = requestSectionFrame(applySectionHeight);
      };
      const cleanupGesture = () => {
        if (dragClosed) return false;
        if (sectionResizeFrame) cancelSectionFrame(sectionResizeFrame);
        sectionResizeFrame = 0;
        dragClosed = true;
        window.removeEventListener("pointermove", move, true);
        window.removeEventListener("pointerup", end, true);
        window.removeEventListener("pointercancel", cancelPointer, true);
        window.removeEventListener("blur", cancel, true);
        document.removeEventListener?.("visibilitychange", visibilityHandler);
        handle.removeEventListener?.("lostpointercapture", cancel);
        try { handle.releasePointerCapture?.(pointerId); } catch (_error) {}
        if (cancelActiveSectionResize === cancel) cancelActiveSectionResize = null;
        return true;
      };
      const cancel = () => {
        if (!cleanupGesture()) return;
        pointerInteractionActive = false;
        restoreSectionInlineSize();
        schedulePickerFit(true, true);
      };
      const cancelPointer = (event) => {
        if (event.pointerId === pointerId) cancel();
      };
      const visibilityHandler = () => {
        if (document.visibilityState === "hidden") cancel();
      };
      const end = (event) => {
        if (event.pointerId !== pointerId) return;
        if (!cleanupGesture()) return;
        section.style.height = `${latestHeight}px`;
        section.style.flexBasis = `${latestHeight}px`;
        hmbApplyPickerHostSizing(container, hmbPickerInnerRequiredHeight(container));
        pointerInteractionActive = false;
        const currentLocal = normalize(container.__hmbPendingPickerState || state);
        const heights = hmbNormalizeRightSectionHeights(currentLocal.right_section_heights);
        heights[key] = latestHeight;
        commit({
          ...currentLocal,
          right_section_heights: heights,
        }, { suppressMatchingEcho: true });
        schedulePickerFit();
      };
      window.addEventListener("pointermove", move, true);
      window.addEventListener("pointerup", end, true);
      window.addEventListener("pointercancel", cancelPointer, true);
      window.addEventListener("blur", cancel, true);
      document.addEventListener?.("visibilitychange", visibilityHandler);
      handle.addEventListener?.("lostpointercapture", cancel);
      cancelActiveSectionResize = cancel;
    });
  });

  let resizeFrame = 0;
  let resizeApplying = false;
  let pickerFitRequested = false;
  let forcePickerFit = false;
  const pendingCardOrders = new Map();
  const usePickerAnimationFrame = typeof requestAnimationFrame === "function";
  const requestPickerLayoutFrame = usePickerAnimationFrame ? requestAnimationFrame : (fn) => setTimeout(fn, 0);
  const cancelPickerLayoutFrame = usePickerAnimationFrame && typeof cancelAnimationFrame === "function"
    ? cancelAnimationFrame : clearTimeout;
  let nativeNodeResizeActive = false;
  let nativeNodeResizeFrame = 0;
  let nativeNodeResizeFinalize = false;
  let nativeNodeResizeSession = null;
  const nativeResizeOwnsFit = () => container.__hmbVideoPickerExpanded === true
    && (nativeNodeResizeActive || nativeNodeResizeFinalize);
  const applyPickerFitNow = (forceHostReconcile = false) => {
    if (disposed || resizeApplying || pointerInteractionActive) return false;
    if (
      !container.querySelector?.(".hmbvp")
      || !container.querySelector?.(".hmbvp-clip")
    ) {
      container.__hmbVideoPickerMountedRootGuardSchedule?.();
      return false;
    }
    const fittedState = currentWidgetState(false);
    const expanded = container.__hmbVideoPickerExpanded === true;
    hmbSyncVideoPickerHostMeasurement(container, fittedState, expanded);
    if (!expanded) {
      return hmbReconcileVideoPickerCompactGeometry(container, fittedState);
    }
    // Automatic fit passes own only Picker/recognized allocator geometry. The
    // React Flow shell is repaired at explicit transition/resize boundaries.
    const measuredInnerHeight = hmbPickerInnerRequiredHeight(container);
    const shell = hmbVideoPickerExactReactFlowNode(container);
    const beforeSignature = hmbPickerFitMeasurementSignature(
      container,
      shell,
      measuredInnerHeight,
    );
    if (!forceHostReconcile && beforeSignature === container.__hmbPickerFitSignature) return false;
    resizeApplying = true;
    try {
      concealNativeMayaPicker(container);
      hmbApplyPickerHostSizing(container, measuredInnerHeight);
      container.__hmbPickerFitSignature = hmbPickerFitMeasurementSignature(
        container,
        shell,
        measuredInnerHeight,
      );
    } finally {
      resizeApplying = false;
    }
    return true;
  };
  const schedulePickerLayout = (settle = false) => {
    if (resizeFrame && !settle) return;
    if (resizeFrame) cancelPickerLayoutFrame(resizeFrame);
    const apply = () => {
      resizeFrame = 0;
      if (disposed) return;
      const player = container.__hmbCompactSharedVideoPlayer;
      for (const [parent, order] of pendingCardOrders) {
        if (!container.contains(parent)
          && !container.__hmbVideoPickerCompactFragment?.contains(parent)
          && !container.__hmbVideoPickerExpandedFragment?.contains(parent)) continue;
        const cards = order.filter(card => card.parentElement === parent);
        const protectedCard = player && cards.find(card => card.contains(player));
        hmbPlaceVideoPickerCards(parent, cards, protectedCard);
      }
      pendingCardOrders.clear();
      if (pickerFitRequested && !nativeResizeOwnsFit()) {
        const force = forcePickerFit;
        pickerFitRequested = forcePickerFit = false;
        applyPickerFitNow(force);
      }
    };
    resizeFrame = requestPickerLayoutFrame(settle ? () => {
      resizeFrame = requestPickerLayoutFrame(apply);
    } : apply);
  };
  const schedulePickerFit = (settle = false, forceHostReconcile = false) => {
    forcePickerFit ||= forceHostReconcile;
    if (nativeResizeOwnsFit()) {
      // Native resize already measures and repairs the Picker. Keep any
      // forced allocator reconciliation for the settled fit after release.
      if (!nativeNodeResizeFrame) scheduleNativeNodeResizeRepair();
      return;
    }
    pickerFitRequested = true;
    schedulePickerLayout(settle);
  };
  const queuePickerCardOrder = (parent, cards) => {
    if (cards.every((card, index) => parent.children?.[index] === card)) {
      pendingCardOrders.delete(parent);
      return;
    }
    pendingCardOrders.set(parent, cards);
    schedulePickerLayout();
  };
  container.__hmbQueueVideoPickerCardOrder = queuePickerCardOrder;

  const scheduleNativeNodeResizeRepair = (finalize = false) => {
    nativeNodeResizeFinalize = nativeNodeResizeFinalize || finalize;
    if (nativeNodeResizeFrame) cancelPickerLayoutFrame(nativeNodeResizeFrame);
    nativeNodeResizeFrame = requestPickerLayoutFrame(() => {
      nativeNodeResizeFrame = 0;
      const shouldFinalize = nativeNodeResizeFinalize;
      nativeNodeResizeFinalize = false;
      if (
        disposed
        || container.__hmbVideoPickerExpanded !== true
        || (!nativeNodeResizeActive && !shouldFinalize)
      ) return;

      const floor = hmbApplyVideoPickerExpandedGeometryFloor(container);
      const shellSize = hmbVideoPickerExpandedShellSize(container);
      const session = nativeNodeResizeSession || {
        shell: floor?.shell || shellSize.shell || null,
        renderedHeight: shellSize.height || HMB_EXPANDED_NODE_MIN_HEIGHT,
        availableHeight: hmbPickerAvailableHeightToShell(
          container,
          floor?.shell || shellSize.shell || null,
        ),
      };
      const renderedDelta = hmbVideoPickerExpandedRenderedResizeDelta(
        session.renderedHeight,
        shellSize.height,
      );
      // The Picker-owned root follows the exact rendered outer delta. At the
      // 1200px floor, another inward native drag yields delta 0 even when React
      // Flow temporarily writes a smaller inline/model height.
      const synchronizedAvailableHeight = Math.max(
        1,
        Math.round(Number(session.availableHeight || 0) + renderedDelta),
      );
      const measuredInnerHeight = Math.max(
        hmbPickerInnerRequiredHeight(container),
        synchronizedAvailableHeight,
      );
      resizeApplying = true;
      try {
        concealNativeMayaPicker(container);
        hmbApplyPickerHostSizing(container, measuredInnerHeight);
        container.__hmbPickerFitSignature = hmbPickerFitMeasurementSignature(
          container,
          floor?.shell || shellSize.shell,
          measuredInnerHeight,
        );
      } finally {
        resizeApplying = false;
      }

      if (shouldFinalize) {
        const liveState = currentWidgetState();
        const priorSize = liveState.expanded_node_size || {};
        if (
          Number(priorSize.width || 0) !== shellSize.width
          || Number(priorSize.height || 0) !== shellSize.height
        ) {
          commit({
            ...liveState,
            expanded_node_size: {
              width: shellSize.width,
              height: shellSize.height,
            },
          }, { suppressMatchingEcho: true });
        }
        nativeNodeResizeSession = null;
        schedulePickerFit(true);
      }
    });
  };

  const fitInitialExpandedView = () => {
    // Building the controls for a future expansion does not require growing
    // a compact node to the expanded floor and immediately shrinking it.
    hmbApplyVideoPickerExpandedGeometryFloor(container, { force: true });
    const measuredInnerHeight = hmbPickerInnerRequiredHeight(container);
    hmbApplyPickerHostSizing(container, measuredInnerHeight);
    container.__hmbPickerFitSignature = hmbPickerFitMeasurementSignature(
      container,
      hmbVideoPickerExactReactFlowNode(container),
      measuredInnerHeight,
    );
  };
  if (desiredPickerExpanded) fitInitialExpandedView();
  else delete container.__hmbPickerFitSignature;
  try {
    const ResizeObserverClass = window?.ResizeObserver;
    if (typeof ResizeObserverClass === "function") {
      resizeObserver = new ResizeObserverClass(() => schedulePickerFit(false));
      const rightStackForResizeSync = container.querySelector?.(".right-stack");
      if (rightStackForResizeSync) {
        try { resizeObserver.observe(rightStackForResizeSync); } catch (_error) {}
      }
      const centerStackForResizeSync = container.querySelector?.(".center-stack");
      if (centerStackForResizeSync) {
        try { resizeObserver.observe(centerStackForResizeSync); } catch (_error) {}
      }
    }
  } catch (_error) {}

  // Local sections already own their drags on the handle. Only a native
  // control belonging to this exact expanded node needs window tracking.
  const beginNativeResize = (event) => {
    if (disposed || nativeNodeResizeActive || pointerInteractionActive
      || container.__hmbVideoPickerExpanded !== true || event.button !== 0) return;
    const control = event.target?.closest?.(
      ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
    );
    if (!control) return;
    const shell = hmbVideoPickerExactReactFlowNode(container);
    if (!shell || hmbVideoPickerExactReactFlowNode(control) !== shell) return;
    const shellSize = hmbVideoPickerExpandedShellSize(container);
    nativeNodeResizeActive = true;
    nativeNodeResizeFinalize = false;
    nativeNodeResizeSession = {
      pointerId: event.pointerId,
      pointerType: event.pointerType,
      shell,
      renderedHeight: shellSize.height || HMB_EXPANDED_NODE_MIN_HEIGHT,
      availableHeight: hmbPickerAvailableHeightToShell(container, shell),
    };
    window.addEventListener("pointermove", repairDuringNativePointer, true);
    window.addEventListener("pointerup", settleAfterPointer, true);
    window.addEventListener("pointercancel", settleAfterPointer, true);
    window.addEventListener("lostpointercapture", settleAfterPointer, true);
    window.addEventListener("mouseup", settleAfterPointer, true);
    window.addEventListener("blur", settleAfterPointer);
    document.addEventListener?.("visibilitychange", settleAfterVisibilityLoss);
    scheduleNativeNodeResizeRepair(false);
  };
  const releaseNativeResize = () => {
    nativeNodeResizeActive = false;
    window.removeEventListener("pointermove", repairDuringNativePointer, true);
    window.removeEventListener("pointerup", settleAfterPointer, true);
    window.removeEventListener("pointercancel", settleAfterPointer, true);
    window.removeEventListener("lostpointercapture", settleAfterPointer, true);
    window.removeEventListener("mouseup", settleAfterPointer, true);
    window.removeEventListener("blur", settleAfterPointer);
    document.removeEventListener?.("visibilitychange", settleAfterVisibilityLoss);
  };
  const repairDuringNativePointer = (event) => {
    if (event.pointerId === nativeNodeResizeSession?.pointerId) scheduleNativeNodeResizeRepair(false);
  };
  const settleAfterPointer = (event) => {
    if (!nativeNodeResizeActive) return;
    if (event?.pointerId != null && event.pointerId !== nativeNodeResizeSession.pointerId) return;
    if (event?.type === "mouseup" && (event.button !== 0 || (nativeNodeResizeSession.pointerType
      && nativeNodeResizeSession.pointerType !== "mouse"))) return;
    releaseNativeResize();
    if (container.__hmbVideoPickerExpanded === true) {
      // This listener runs in capture phase. Defer the final repair until the
      // host's pointerup handler has written its last inline dimensions.
      scheduleNativeNodeResizeRepair(true);
      return;
    }
    nativeNodeResizeSession = null;
    schedulePickerFit(true);
  };
  const settleAfterVisibilityLoss = () => {
    if (document.visibilityState === "hidden") settleAfterPointer();
  };
  window.addEventListener("pointerdown", beginNativeResize, true);
  activeCleanup.push(() => {
    window.removeEventListener("pointerdown", beginNativeResize, true);
    if (nativeNodeResizeActive) releaseNativeResize();
    nativeNodeResizeSession = null;
    if (resizeFrame) cancelPickerLayoutFrame(resizeFrame);
    pendingCardOrders.clear();
    if (container.__hmbQueueVideoPickerCardOrder === queuePickerCardOrder) {
      delete container.__hmbQueueVideoPickerCardOrder;
    }
    if (nativeNodeResizeFrame) cancelPickerLayoutFrame(nativeNodeResizeFrame);
    resizeFrame = 0;
    nativeNodeResizeFrame = 0;
    nativeNodeResizeFinalize = false;
  });
  // Late native rows share the settled fit with Picker updates. Observing
  // allocator styles would cause React/HMB to repeatedly overwrite each other.
  schedulePickerFit(true, true);
  let renderedPickerReceipt = null;
  container.__hmbVideoPickerControllerUpdate = (nextProps) => {
    const nextRawValue = hmbPickerStateFromProps(nextProps || {});
    const sameValue = nextRawValue === latestRawPickerValue;
    latestRawPickerValue = nextRawValue;
    const previousStatus = container.__hmbPickerShotStatus;
    nextProps = hmbPickerShotStatusProps(container, nextProps || {}, latestPickerBackendRevision);
    let paintPendingShotLocks;
    // Compare the effective receipt after the scoped status overlay. A
    // repeated host publication can refresh callbacks without reprojecting
    // cards, but a local edit, a new ACK or missing host body still wins.
    const receivedValue = hmbPickerStateFromProps(nextProps);
    let receiptKey = null;
    if (typeof receivedValue === "string") receiptKey = receivedValue;
    else if (receivedValue && typeof receivedValue === "object") {
      try { receiptKey = JSON.stringify(receivedValue); } catch (_error) {}
    }
    if (typeof receiptKey === "string" && renderedPickerReceipt?.key === receiptKey
      && renderedPickerReceipt.state === state
      && Boolean(props.disabled) === Boolean(nextProps.disabled)
      && !container.__hmbPendingPickerState && !container.__hmbPickerPaintFirstState
      && !container.__hmbPickerWorkspacePublicationPending
      && !container.__hmbPickerInteractionDraft?.fields?.size && !container.__hmbPickerOutlinerDraft
      && hmbVideoPickerHasMountedBody(container)) {
      const previousReceipt = typeof receivedValue === "string" ? JSON.parse(receivedValue) : receivedValue;
      const ack = hmbReconcilePickerCommandAcknowledgements(container, previousReceipt);
      if (!ack.operationSubmissionReleased && !ack.readReleased && !ack.originalReleased) {
        props = { ...nextProps, value: props.value };
        return;
      }
    }
    renderedPickerReceipt = null;
    // An ACK belongs to the raw backend receipt, not the protected media
    // projection below (which may keep state_writer="widget" for a newer
    // selection in another Shot). Consume only this runtime's receipt.
    let receipt = hmbPickerStateFromProps(nextProps || {});
    if (typeof receipt === "string") {
      try { receipt = JSON.parse(receipt); } catch (_error) { receipt = null; }
    }
    const receiptRuntime = clean(receipt?.runtime_instance_id);
    if (receiptRuntime && receiptRuntime === clean(state.runtime_instance_id)) {
      if (Array.isArray(receipt.shot_edit_locks) && Array.isArray(receipt.verified_shots)) {
        const live = currentWidgetState(false);
        const view = {shot_edit_locks:receipt.shot_edit_locks, verified_shots:receipt.verified_shots};
        if (JSON.stringify([live.shot_edit_locks,live.verified_shots]) !== JSON.stringify([view.shot_edit_locks,view.verified_shots])) {
          if (JSON.stringify(live.shot_edit_locks) !== JSON.stringify(view.shot_edit_locks)) syncMaskCopy({...live,...view});
          for (const current of [state,container.__hmbPendingPickerState,container.__hmbPickerPaintFirstState]) {
            if (current) Object.assign(current, view);
          }
          const currentStatus = container.__hmbPickerShotStatus;
          const statusOnly = sameValue && previousStatus?.revision !== currentStatus?.revision
            && props.disabled === nextProps.disabled;
          if (statusOnly && JSON.stringify(live.shot_edit_locks) === JSON.stringify(view.shot_edit_locks)) {
            if (container.__hmbAuthoritativePickerState) Object.assign(container.__hmbAuthoritativePickerState, view);
            hmbPatchPickerVerifiedBadges(container, live, {...live,...view});
            props = nextProps;
            return;
          }
          const paintLocks = () => hmbPatchVideoPickerShotWorkspace(container,{...live,...view},TEXT[live.language] || TEXT.ko);
          // The ordinary regional update applies the new locks with the current
          // interaction state. Paint here only if that update is bypassed.
          if (statusOnly) paintPendingShotLocks = paintLocks;
          else paintLocks();
        }
      }
      hmbReconcilePickerCommandAcknowledgements(container, receipt);
    }
    // Backend publishes monotonically inside each runtime. Keep crossed
    // progress live, but discard an older empty snapshot that erases a scene.
    if (receiptRuntime && receiptRuntime === clean(state.runtime_instance_id) && receipt.state_writer === "python") {
      const revision = Number(receipt.state_revision || 0);
      if (Number.isFinite(revision) && revision > 0) {
        const blankScene = !receipt.native_read_ready && ["", "EMPTY"].includes(clean(receipt.scene_stage))
          && ["", "READY", "EMPTY"].includes(clean(receipt.status)) && !clean(receipt.operation_kind)
          && !hmbPickerHasActiveScene(receipt);
        if (revision < latestPickerBackendRevision &&
            (typeof receipt.picker_read_busy === "boolean" || (blankScene && hmbPickerHasActiveScene(currentWidgetState(false))))) {
          paintPendingShotLocks?.();
          return;
        }
        latestPickerBackendRevision = Math.max(latestPickerBackendRevision, revision);
      }
      // The read lock is owned by Python, even when a local draft has priority
      // over an incoming publication for the visible shot.
      if (typeof receipt.picker_read_busy === "boolean") {
        for (const draft of [container.__hmbPendingPickerState, container.__hmbPickerPaintFirstState]) {
          if (draft && draft.runtime_instance_id === receiptRuntime) {
            draft.picker_read_busy = receipt.picker_read_busy;
            draft.read_requests_by_shot = receipt.read_requests_by_shot || {};
          }
        }
      }
    }
    nextProps = { ...(nextProps || {}), value: hmbApplyOptimisticPickerSnapshotDeletions(container,
      hmbApplyOptimisticPickerVideoDeletions(container, hmbPickerStateFromProps(nextProps || {})),
    ) };
    const interactionEcho = hmbProtectPickerInteractionDraft(container, hmbPickerStateFromProps(nextProps));
    if (interactionEcho.protected) nextProps = { ...nextProps, value: interactionEcho.state };
    const outlinerEcho = hmbProtectPickerOutlinerDraft(container, hmbPickerStateFromProps(nextProps));
    if (outlinerEcho.protected) {
      nextProps = { ...nextProps, value: outlinerEcho.state };
      // Keep every local control on the same projected state, including the
      // latest backend locks/status, instead of retaining an obsolete snapshot.
      container.__hmbPendingPickerState = normalize(outlinerEcho.state);
    }
    const workspaceEchoMatches = hmbPickerWorkspacePublicationMatchesEcho(
      container,
      hmbPickerStateFromProps(nextProps || {}),
    );
    if (hmbConsumePendingPickerStateEcho(container, nextProps || {})) {
      if (workspaceEchoMatches) {
        hmbReleasePickerWorkspacePublication(
          container,
          Number(container.__hmbPickerWorkspacePublicationGeneration || 0),
        );
      }
      // suppressMatchingEcho means the optimistic DOM already represents this
      // exact functional value. Accept transport metadata/revision only; a
      // second cards/log/media patch is redundant and causes visible blinking.
      paintPendingShotLocks?.();
      acceptMatchingPickerStateEchoWithoutDom(nextProps || {});
      return;
    }
    const stabilizedEcho = hmbProtectVideoPickerWorkspaceFromStaleEcho(
      hmbPickerStateFromProps(nextProps || {}),
      container.__hmbPickerPaintFirstState
        || container.__hmbPendingPickerState
        || state,
    );
    if (stabilizedEcho.protected) {
      // Retain only the protected media choices, together with the incoming
      // operation status/metadata. Controls must not read the old pending
      // EMPTY/READING_SCENE snapshot after the completed READ is displayed.
      container.__hmbPendingPickerState = normalize(stabilizedEcho.state);
      patchMountedPicker({ ...(nextProps || {}), value: stabilizedEcho.state });
      return;
    }
    hmbClearPendingPickerStateEcho(container);
    if (patchMountedPicker(nextProps || {}) && typeof receiptKey === "string"
      && receiptRuntime && receiptRuntime === clean(state.runtime_instance_id)) {
      renderedPickerReceipt = { key: receiptKey, state };
    }
  };
  if (!desiredPickerExpanded) {
    container.__hmbVideoPickerExpandedGeometry = container.__hmbVideoPickerExpandedGeometry
      || hmbVideoPickerExpandedGeometryForCompactMount(container, state)
      || null;
    if (hmbSetVideoPickerHybridView(container, false, compactPickerMarkup)) {
      hmbRememberVideoPickerViewMode(container, false);
      installCompactModeInteractions();
      delete container.__hmbPickerFitSignature;
      const compactContentHeight = hmbApplyVideoPickerCompactHostSizing(container, state);
      hmbApplyVideoPickerCompactGeometry(container, compactContentHeight);
      hmbSetVideoPickerNativeResizeLocked(container, true);
      hmbSyncVideoPickerHostMeasurement(container, state, false);
    } else {
      hmbRememberVideoPickerViewMode(container, true);
      fitInitialExpandedView();
    }
  }
  hmbInstallVideoPickerNativeHeader(container)?.sync();
  return container.__hmbVideoPickerControllerProxy;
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
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "picker", allowControl: target => Boolean(target?.closest?.("[data-play-video-uid],#video-play-toggle,#video-seek,#video-frame-number,#snapshot-prev,#snapshot-next,#stop-read,#run-video[data-picker-action='stop'],[data-picker-import-cancel],[data-picker-tool-action='cancel'],[data-hmb-native-identity],[data-hmb-native-actions]")) });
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
  return attachHmbPanel(HMBVideoPickerLibraryWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBVideoPickerLibraryWidget(container, props) {
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
