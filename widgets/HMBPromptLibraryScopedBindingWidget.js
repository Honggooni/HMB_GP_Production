const MAX_IMAGES = 50;
const MAX_SHOT_IMAGES = MAX_IMAGES;
const MAX_VIDEOS = 10;
const MAX_SHOTS = 5;
const HMB_EAGER_PROMPT_IMAGE_LIMIT = 24;
const HMB_EAGER_PROMPT_TARGET_OPTIONS_LIMIT = 24;
const HMB_PROMPT_NAVIGATION_FRAME_MS = 16;
const MAX_COLOR_PICKS = 3;
const MAX_IDENTIFIER_CHARS = 256;
const MAX_DESCRIPTION_CHARS = 6000;
const MAX_VIDEO_VFX_CHARS = 20000;
const MAX_KEEP_OUT_CHARS = 4000;
const MAX_FRAME_RANGES_PER_BINDING = 100;
const MIN_MANUAL_FRAME_NUMBER = -2147483648;
const MAX_MANUAL_FRAME_NUMBER = 2147483647;
const FRAME_RANGE_INTENT_VERSION = 1;
const MAX_SOURCE_SYNC_REVISION = Number.MAX_SAFE_INTEGER;
const UI_EDIT_REVISION_KEY = "ui_edit_revision";
const DEFAULT_ACTOR_COLOR_PICK_CHOICES = Object.freeze([
  "Red", "Green", "Blue", "Yellow", "Orange",
  "Purple", "Pink", "Cyan", "Teal", "Brown",
  "Scarlet", "Amber", "Lime", "Jade", "Azure",
  "Indigo", "Fuchsia", "Rose", "Maroon", "Navy",
]);
const DEFAULT_OBJECT_COLOR_PICK_CHOICES = Object.freeze([
  "Sky Blue", "Mint", "Beige", "Lavender", "Olive",
  "Dusty Plum", "Sage", "Powder Blue", "Peach", "Slate",
  "Direction Checker", "Sky Grid", "Floor Grid", "Position Pattern", "Contrast Checker",
]);
let ACTOR_COLOR_PICK_CHOICES = [...DEFAULT_ACTOR_COLOR_PICK_CHOICES];
let OBJECT_COLOR_PICK_CHOICES = [...DEFAULT_OBJECT_COLOR_PICK_CHOICES];
let COLOR_PICK_CHOICES = [
  ...new Set([...ACTOR_COLOR_PICK_CHOICES, ...OBJECT_COLOR_PICK_CHOICES]),
];
const HMB_DEFAULT_NODE_WIDTH = 1600;
const HMB_MIN_NODE_WIDTH = 760;
const HMB_HEADER_LAYOUT_VERSION = 2;
const HMB_LEGACY_IMAGE_SOURCES_DEFAULT_HEIGHT = 542;
const HMB_GROUP_START_HEIGHTS = Object.freeze({
  imageSources: 500,
  imageText: 230,
  videoSources: 200,
  soundSources: 260,
  videoText: 210,
});
const HMB_GROUP_MIN_HEIGHTS = Object.freeze({
  // The new minimum applies to fresh nodes; saved shells may remain smaller.
  imageSources: 347,
  imageText: 158,
  videoSources: 150,
  soundSources: 150,
  videoText: 150,
});
const HMB_GROUP_DEFAULT_HEIGHTS = HMB_GROUP_START_HEIGHTS;
const HMB_START_LAYOUT_CHROME_HEIGHT = 133;
// Native compatibility/dependency ports are hidden one-pixel host rows.
const HMB_NATIVE_ASSET_INPUT_ROW_HEIGHT = 0;
const HMB_DEFAULT_NODE_HEIGHT =
  Object.values(HMB_GROUP_START_HEIGHTS).reduce((total, height) => total + height, 0) +
  HMB_START_LAYOUT_CHROME_HEIGHT +
  HMB_NATIVE_ASSET_INPUT_ROW_HEIGHT;
const HMB_MIN_NODE_HEIGHT =
  Object.values(HMB_GROUP_MIN_HEIGHTS).reduce((total, height) => total + height, 0) +
  HMB_START_LAYOUT_CHROME_HEIGHT + HMB_NATIVE_ASSET_INPUT_ROW_HEIGHT;
// Match the native 1600 x 1750 shell without changing saved card heights.
const HMB_START_SHELL_EXTRA_HEIGHT = 217;
const HMB_MANAGER_DEFAULT_NODE_HEIGHT = HMB_DEFAULT_NODE_HEIGHT + HMB_START_SHELL_EXTRA_HEIGHT;
const HMB_RESIZE_MODE = "stacked_outer_1000";
const HMB_GROUP_MAX_HEIGHT = 6000;
const HMB_GROUP_KEYS = Object.keys(HMB_GROUP_MIN_HEIGHTS);
const HMB_KEEP_OUT_MIN_HEIGHT = 34;
const HMB_KEEP_OUT_DEFAULT_HEIGHT = 34;
const HMB_KEEP_OUT_MAX_HEIGHT = 1200;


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

const HMB_SCOPED_WIDGET_CSS_CACHE_LIMIT = 4;
const HMB_SCOPED_WIDGET_CSS_CACHE = new Map();

function hmbCachedScopedWidgetCss(cssText, rootSelector) {
  const css = String(cssText || "");
  const root = String(rootSelector || "").trim();
  const cacheKey = `${root}\u0000${css}`;
  if (HMB_SCOPED_WIDGET_CSS_CACHE.has(cacheKey)) {
    const cached = HMB_SCOPED_WIDGET_CSS_CACHE.get(cacheKey);
    // Refresh recency without changing the returned CSS bytes.
    HMB_SCOPED_WIDGET_CSS_CACHE.delete(cacheKey);
    HMB_SCOPED_WIDGET_CSS_CACHE.set(cacheKey, cached);
    return cached;
  }
  const scoped = hmbScopeWidgetCss(css, root);
  HMB_SCOPED_WIDGET_CSS_CACHE.set(cacheKey, scoped);
  while (HMB_SCOPED_WIDGET_CSS_CACHE.size > HMB_SCOPED_WIDGET_CSS_CACHE_LIMIT) {
    const oldestKey = HMB_SCOPED_WIDGET_CSS_CACHE.keys().next().value;
    HMB_SCOPED_WIDGET_CSS_CACHE.delete(oldestKey);
  }
  return scoped;
}

export function hmbScopeWidgetStyleMarkup(markup, rootSelector) {
  return String(markup || "").replace(/<style>([\s\S]*?)<\/style>/g, (_match, css) => (
    `<style>${hmbCachedScopedWidgetCss(css, rootSelector)}</style>`
  ));
}

const IMAGE_TAXONOMY_SCHEMA = "hmb-image-taxonomy";
const IMAGE_TAXONOMY_VERSION = 3;
let IMAGE_MAIN_TYPES = [
  "Select Image Main Type",
  "Character",
  "Character Prop",
  "Environment / Background",
  "Background Prop",
  "Look Reference",
  "Custom / Context",
];
let IMAGE_SUB_TYPES = {
  Character: [
    "Full Appearance", "Head / Face", "Eyes / Expression", "Body Part",
    "Hair / Fur", "Costume Detail", "Full Costume",
  ],
  "Character Prop": [
    "Handheld Prop", "Attached Accessory", "Character Interactive Prop",
  ],
  "Environment / Background": [
    "Main Background", "Sky / Exterior", "Ground / Floor", "Foreground",
  ],
  "Background Prop": [
    "Independent Scene Prop", "Interactive Scene Prop", "Set / Structure",
  ],
  "Look Reference": [
    "Color Mood", "Lighting / Atmosphere", "Render Style",
    "Color / Look / Lighting", "Camera / Composition",
    "ch_Scale", "bg_Scale", "ch_Scale / bg_Scale",
  ],
  "Custom / Context": ["Context", "Custom"],
};
let IMAGE_TAXONOMY_LABELS = { en: {}, ko: {} };

let IMAGE_TAXONOMY_WIRE_MAP = Object.freeze({
  "Character\u0000Full Appearance": ["Character Appearance", "Full body / full appearance"],
  "Character\u0000Head / Face": ["Partial Character Detail", "Head / face only"],
  "Character\u0000Eyes / Expression": ["Partial Character Detail", "Eye / expression detail"],
  "Character\u0000Body Part": ["Partial Character Detail", "Hand / foot / body part detail"],
  "Character\u0000Hair / Fur": ["Partial Character Detail", "Hair / fur detail"],
  "Character\u0000Costume Detail": ["Costume / Clothing", "Costume detail"],
  "Character\u0000Full Costume": ["Costume / Clothing", "Full outfit / complete costume"],
  "Character Prop\u0000Handheld Prop": ["Prop / Accessory", "Handheld prop"],
  "Character Prop\u0000Attached Accessory": ["Prop / Accessory", "Attached accessory"],
  "Character Prop\u0000Character Interactive Prop": ["Prop / Accessory", "Interactive scene prop"],
  "Environment / Background\u0000Main Background": ["Environment / Background", "Main background"],
  "Environment / Background\u0000Sky / Exterior": ["Sky / Exterior Background", "Sky / exterior area"],
  "Environment / Background\u0000Ground / Floor": ["Foreground / Ground", "Ground / floor"],
  "Environment / Background\u0000Foreground": ["Foreground / Ground", "Foreground element"],
  "Background Prop\u0000Independent Scene Prop": ["Prop / Accessory", "Independent scene prop"],
  "Background Prop\u0000Interactive Scene Prop": ["Prop / Accessory", "Interactive scene prop"],
  "Background Prop\u0000Set / Structure": ["Set / Structure", "Set geometry / structure only"],
  "Look Reference\u0000Color Mood": ["Color / Look Reference", "Color mood only"],
  "Look Reference\u0000Lighting / Atmosphere": ["Lighting / Atmosphere Reference", "Lighting mood only"],
  "Look Reference\u0000Render Style": ["Color / Look Reference", "Render style only"],
  "Look Reference\u0000Color / Look / Lighting": ["Color + Look + Lighting Mood Reference", "All color + look + lighting functions"],
  "Look Reference\u0000Camera / Composition": ["Camera / Composition Reference", "Camera framing / composition only"],
  "Look Reference\u0000ch_Scale": ["Relative Size Reference", "Character Relative Size Only"],
  "Look Reference\u0000bg_Scale": ["Relative Size Reference", "Background Relative Size / Placement Only"],
  "Look Reference\u0000ch_Scale / bg_Scale": ["Relative Size Reference", "Character / Background Relative Size / Placement Only"],
  "Custom / Context\u0000Context": ["Custom", "Context only"],
  "Custom / Context\u0000Custom": ["Custom", "Custom scope"],
});

const IMAGE_GLOBAL_LOOK_TARGET = "Global Look";
const IMAGE_CUSTOM_LOOK_TARGET = "Custom";
const IMAGE_CAMERA_COMPOSITION_SUB_TYPE = "Camera / Composition";
const imageTargetKey = (value) => clean(value).normalize("NFKC").toLowerCase();
const IMAGE_NON_TARGET_KEYS = new Set([
  IMAGE_GLOBAL_LOOK_TARGET,
  IMAGE_CUSTOM_LOOK_TARGET,
  IMAGE_CAMERA_COMPOSITION_SUB_TYPE,
].map(imageTargetKey));

function isLookReferenceImage(item) {
  return clean(item && item.image_main_type) === "Look Reference";
}

function isImageTargetModeToken(value) {
  return IMAGE_NON_TARGET_KEYS.has(imageTargetKey(value));
}

function normalizeImageTargetAuthority(item) {
  if (!item || typeof item !== "object") return item;
  const lookReference = isLookReferenceImage(item);
  const ownerKey = imageTargetKey(item.owner);
  const globalLookKey = imageTargetKey(IMAGE_GLOBAL_LOOK_TARGET);
  const customLookKey = imageTargetKey(IMAGE_CUSTOM_LOOK_TARGET);
  const cameraCompositionKey = imageTargetKey(IMAGE_CAMERA_COMPOSITION_SUB_TYPE);
  if (
    ownerKey === cameraCompositionKey
    || (!lookReference && (ownerKey === globalLookKey || ownerKey === customLookKey))
  ) {
    item.owner = "";
  }
  if (!lookReference) item.look_custom_instruction = "";
  return item;
}

export function hmbImageCustomTargetInstructionVisible(item) {
  return Boolean(
    isLookReferenceImage(item)
    && clean(item.image_sub_type) !== "Analysis"
    && imageTargetKey(item && item.owner) === imageTargetKey(IMAGE_CUSTOM_LOOK_TARGET)
  );
}

// Compact authoring taxonomy.  These values are saved by Prompt only; the
// established source_type/control_role pair remains the signed Agent wire
// contract and is populated through VIDEO_TAXONOMY_WIRE_MAP. Main/Sub values
// outside an exact current pair remain authored values and are never migrated.
const VIDEO_MAIN_TYPES = [
  "Select Video Main Type",
  "Maya Preview / Playblast",
  "Blender Preview / Render",
  "Motion Reference",
  "Scene / Look Reference",
  "FX Reference",
  "Custom / Context",
];

const VIDEO_SUB_TYPES = Object.freeze({
  "Maya Preview / Playblast": ["Original Preview", "Mask", "Depth", "Motion Guide", "Timing / Edit"],
  "Blender Preview / Render": ["Original Preview", "Mask", "Depth", "Motion Guide", "Timing / Edit"],
  "Motion Reference": ["Local Motion", "Secondary Motion", "Layout Reference"],
  "Scene / Look Reference": ["Camera / Layout", "Lighting / Look", "Composition"],
  "FX Reference": ["FX Effect Only"],
  "Custom / Context": ["Context", "Custom"],
});

const VIDEO_TAXONOMY_WIRE_MAP = Object.freeze({
  "Maya Preview / Playblast\u0000Original Preview": ["Unified Shot-Control Video", "Primary Unified Shot Control"],
  "Maya Preview / Playblast\u0000Mask": ["Maya Preview / Playblast", "Mask / Guide Only"],
  "Maya Preview / Playblast\u0000Depth": ["Depth / Spatial Reference", "Spatial Alignment Verification Only"],
  "Maya Preview / Playblast\u0000Motion Guide": ["Motion Guide / Retargeting Reference", "Derived Motion Decoding Only"],
  "Maya Preview / Playblast\u0000Timing / Edit": ["Timing / Edit Reference", "Timing Only"],
  "Blender Preview / Render\u0000Original Preview": ["Unified Shot-Control Video", "Primary Unified Shot Control"],
  "Blender Preview / Render\u0000Mask": ["Mask / Control Reference", "Mask / Guide Only"],
  "Blender Preview / Render\u0000Depth": ["Depth / Spatial Reference", "Spatial Alignment Verification Only"],
  "Blender Preview / Render\u0000Motion Guide": ["Motion Guide / Retargeting Reference", "Derived Motion Decoding Only"],
  "Blender Preview / Render\u0000Timing / Edit": ["Timing / Edit Reference", "Timing Only"],
  "Motion Reference\u0000Local Motion": ["Motion Reference", "Local Motion Detail Only"],
  "Motion Reference\u0000Secondary Motion": ["Motion Reference", "Secondary Motion Only"],
  "Motion Reference\u0000Layout Reference": ["Motion Reference", "Camera / Layout Preserved; Free Character Motion"],
  "Scene / Look Reference\u0000Camera / Layout": ["Camera / Layout Reference", "Spatial Alignment Verification Only"],
  "Scene / Look Reference\u0000Lighting / Look": ["Lighting / Look Reference", "Lighting / Look Only"],
  "Scene / Look Reference\u0000Composition": ["Camera / Layout Reference", "Local Composition Check Only"],
  "FX Reference\u0000FX Effect Only": ["FX Reference", "FX Effect Only"],
  "Custom / Context\u0000Context": ["Custom", "Context Only"],
  "Custom / Context\u0000Custom": ["Custom", "Custom Role"],
});

const TEXT_FIELDS = [
  ["PROJECT_STYLE_LOOK", "PROJECT / SEQUENCE VISUAL DIRECTION", "project-wide render language, quality bar, style and look continuity only; do not redefine subject identity or shot facts here", "image"],
  ["SCENE_CONTEXT", "SHOT SCENE / NARRATIVE FACTS", "place, time, weather, events, relationships, physical action, framing, camera movement and cut timing. Use the dedicated fields for look, performance and visual effects.", "image"],
  ["EMOTION_INTENT", "TARGETED PERFORMANCE / EMOTION", "name the target, then describe emotion, performance tone, tension, relationship subtext, and narrative intent; this does not activate lip-sync, camera, or VFX", "image"],
  ["VIDEO_VFX", "VIDEO ACTION / LIP-SYNC / VFX", "", "video"],
  ["PRESERVED_TEXT", "EXACT LITERALS (TEXT ONLY)", "one exact item per line: [Proper Noun], [Dialogue], [Lip-sync Transcript], [Lyrics], [Chant], or [On-screen Text]. This preserves spelling and punctuation; it does not activate a media operation. Existing [Lip-sync Speech] entries remain compatible and unchanged", "image"],
];

const LOOK_REFERENCE_AUTHORITY_HINTS = Object.freeze({
  "Color Mood": Object.freeze({
    en: "Environmental palette, grade, color spill and value/saturation response apply only to the selected Target; intrinsic albedo, hue family, markings, pattern and material class stay unchanged. Choose Global Look for scene-wide use. Reference content is never copied.",
    ko: "환경 팔레트·그레이드·색 번짐·명도/채도 반응만 선택한 대상에 적용하며 고유 색상군·마킹·패턴·재질 종류는 유지합니다. 장면 전체는 전체 룩을 선택하세요. 참조 내용은 절대 복제하지 않습니다.",
  }),
  "Render Style": Object.freeze({
    en: "Shading response, detail and finish harmonize only within the selected Target's approved stylization, rendering medium and material class. Choose Global Look for scene-wide use; medium/material family stays unchanged and reference content is never copied.",
    ko: "선택한 대상의 승인된 스타일화·렌더링 매체·재질 종류 안에서 셰이딩 반응·디테일·마감만 조화시킵니다. 장면 전체는 전체 룩을 선택하며 매체·재질 계열 변경이나 참조 내용 복제를 금지합니다.",
  }),
  "Color / Look / Lighting": Object.freeze({
    en: "Palette, render language, lighting, exposure, white balance, atmosphere and grade use Global Look by default. A named Target or Custom instruction may narrow the affected properties and local scope; blank Target is also preserved. Reference content is never copied.",
    ko: "팔레트·룩·라이팅·노출·화이트밸런스·대기는 기본적으로 전체 룩으로 적용할 수 있습니다. 개별 대상 또는 사용자 지정 지시로 영향 속성과 로컬 범위를 좁힐 수 있으며 빈 대상도 그대로 유지합니다. 참조 내용은 복제하지 않습니다.",
  }),
  "Lighting / Atmosphere": Object.freeze({
    en: "Light direction and quality, exposure, white balance and atmosphere use Global Look by default. A named Target or Custom instruction may narrow the affected properties and local scope; blank Target is also preserved. Identity and content stay unchanged and reference scenery is never copied.",
    ko: "광원 방향·광질·노출·화이트밸런스·대기는 기본적으로 전체 룩으로 적용할 수 있습니다. 개별 대상 또는 사용자 지정 지시로 영향 속성과 로컬 범위를 좁힐 수 있으며 빈 대상도 그대로 유지합니다. 정체성과 실제 내용은 유지하고 참조 배경은 복제하지 않습니다.",
  }),
  "Camera / Composition": Object.freeze({
    en: "Camera framing, layout and composition evidence only. It does not transfer depicted objects, identity, color, material, lighting, motion or FX from the reference.",
    ko: "카메라 프레이밍·레이아웃·구도 참고만 제공합니다. 참조 이미지의 오브젝트·정체성·색·재질·조명·모션·FX는 전달하지 않습니다.",
  }),
  ch_Scale: Object.freeze({
    en: "Measurement-only character/Character Prop size against the actual background. Use an individual character target or ch_all. Never copy color, lighting, objects, pixels, or pictorial content from the sheet.",
    ko: "실제 배경 대비 캐릭터·캐릭터 프랍의 상대 크기만 측정합니다. 개별 대상 또는 ch_all을 사용합니다. 시트의 색·조명·오브젝트·픽셀·그림 내용은 절대 복제하지 않습니다.",
  }),
  bg_Scale: Object.freeze({
    en: "Measurement-only background size and placement against the actual character/Character Prop. Use an individual background target or bg_all. Never copy color, lighting, objects, pixels, or pictorial content from the sheet.",
    ko: "실제 캐릭터·캐릭터 프랍 대비 배경 크기와 배치만 측정합니다. 개별 대상 또는 bg_all을 사용합니다. 시트의 색·조명·오브젝트·픽셀·그림 내용은 절대 복제하지 않습니다.",
  }),
  "ch_Scale / bg_Scale": Object.freeze({
    en: "Measurement-only character/background relative size and background placement. Use an eligible individual target or ch_all / bg_all. The sheet itself is never renderable content.",
    ko: "캐릭터와 배경의 상대 크기 및 배경 배치만 측정합니다. 허용된 개별 대상 또는 ch_all / bg_all을 사용합니다. 시트 자체는 절대 렌더 콘텐츠가 아닙니다.",
  }),
});

const MANUAL_VIDEO_CONTEXT_VERSION = 1;
const MANUAL_VIDEO_CONTEXT_TEXT_FIELDS = Object.freeze(
  TEXT_FIELDS.map(([key]) => key).filter((key) => key !== "PRESERVED_TEXT"),
);
const MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS = Object.freeze([
  "image_main_type",
  "image_sub_type",
  "custom_source_type",
  "look_custom_instruction",
  "surface_2d",
  "color_picks",
  "binding_scopes",
  "binding_custom_scopes",
  "binding_video_slots",
  "marker_video",
  "preview_marker",
  "picker_auto_video",
  "picker_auto_color",
  "picker_auto_source",
]);

const HMB_UI_KO = {
  "Editor save connection unavailable": "에디터 저장 연결을 사용할 수 없습니다",
  "Save failed · retrying…": "저장 실패 · 다시 시도 중…",
  "Save failed": "저장 실패",
  "Save failed · previous state restored": "저장 실패 · 이전 상태를 복원했습니다",
  surface_2d: "2D표현",
  surface_2d_hint: "캐릭터 입 전용: 그래픽 형태는 유지하고 얼굴 곡면·원근·조명에 통합합니다. 구강의 입체 깊이는 만들지 않습니다. 해제하면 기존 시트 기준을 따릅니다.",
  image_source_binding: "이미지 소스 연결",
  image_text_context: "장면 지시 · 정확 문자열",
  scene_level_notes: "장면 단위 메모",
  video_source_binding: "비디오 소스 연결",
  video_vfx: "VFX",
  name: "이름",
  main_type: "주요 유형",
  target: "대상",
  sub_type: "세부 유형",
  color_pick: "컬러 픽",
  video_color_pick: "비디오 / 컬러 픽",
  keep_out: "제외 항목",
  custom_main_type: "사용자 지정 주요 유형 입력",
  custom_scope: "사용자 지정 범위 입력",
  custom_look_instruction: "영향 속성과 적용 범위를 직접 작성: 대상 이름(예: Hero 조명만) 또는 장면 전체를 명시하세요.",
  custom_video_type: "사용자 지정 비디오 유형 입력",
  custom_video_role: "사용자 지정 비디오 세부 유형 입력",
  blank_target: "— 빈칸 / 대상 없음 —",
  blank_subtype: "— 빈칸 / 세부 유형 없음 —",
  blank_control_role: "— 빈칸 / 제어 역할 선택 —",
  keep_out_placeholder: "최종 출력에서 제외할 더미 FX, 타이밍 가이드 영역, 마커 전용 가이드 영역, 프리뷰 아티팩트, 프록시 이펙트 및 기타 금지 요소",
  video_marker_source: "비디오 마커 소스",
  resize_group: "위아래로 드래그하여 중앙 그룹 크기 조절",
  resize_keep_out: "위아래로 드래그하여 제외 항목 창 크기 조절",
  move_image_up: "이미지를 위로 이동",
  move_image_down: "이미지를 아래로 이동",
  drag_image_row: "\uC774\uBBF8\uC9C0 \uC18C\uC2A4 \uD589\uC744 \uB4DC\uB798\uADF8\uD558\uC5EC \uC21C\uC11C \uBCC0\uACBD",
  delete_image_row: "\uC774\uBBF8\uC9C0 \uC18C\uC2A4 \uD589 \uC0AD\uC81C",
  delete_video_row: "비디오 소스 행 삭제",
  add_image_row: "이미지 소스 행 추가",
  add_image_row_asset_locked: "이미지 어셋 라이브러리 연결 중에는 이미지 행을 추가할 수 없습니다",
  add_video_row: "비디오 소스 행 추가",
  add_color_pick: "컬러 픽 추가",
  remove_color_pick: "컬러 픽 삭제",
  no_color_pick: "컬러 픽 없음",
  use_frame_range: "Range",
  frame_range_disabled: "연결 없이도 Range를 편집할 수 있으며 소스 연결 시 자동으로 활성화됩니다.",
  frame_in: "인",
  frame_out: "아웃",
  delete_range: "선택 구간 삭제",
};

const HMB_OPTION_KO = {
  "Select Image Main Type": "이미지 주요 유형 선택",
  "Character": "캐릭터",
  "Character Prop": "캐릭터 프랍",
  "Background Prop": "배경 프랍",
  "Look Reference": "룩 레퍼런스",
  "Full Appearance": "전체 외형",
  "Head / Face": "머리 / 얼굴",
  "Eyes / Expression": "눈 / 표정",
  "Body Part": "신체 부위",
  "Hair / Fur": "머리카락 / 털",
  "Costume Detail": "의상 세부",
  "Full Costume": "전체 의상",
  "Handheld Prop": "손에 드는 프랍",
  "Attached Accessory": "부착 액세서리",
  "Character Interactive Prop": "캐릭터 상호작용 프랍",
  "Main Background": "메인 배경",
  "Sky / Exterior": "하늘 / 외부",
  "Ground / Floor": "지면 / 바닥",
  "Foreground": "전경",
  "Independent Scene Prop": "독립 장면 프랍",
  "Interactive Scene Prop": "상호작용 장면 프랍",
  "Set / Structure": "세트 / 구조물",
  "Color Mood": "색감 분위기",
  "Lighting / Atmosphere": "조명 / 분위기",
  "Render Style": "렌더 스타일",
  "Color / Look / Lighting": "색감 / 룩 / 조명",
  "ch_Scale": "캐릭터 상대 크기",
  "bg_Scale": "배경 상대 크기 / 배치",
  "ch_Scale / bg_Scale": "캐릭터 / 배경 상대 크기 / 배치",
  "Role Required / Select Source Type": "소스 유형 선택 (선택 사항)",
  "Ignore / Unused": "무시 / 사용 안 함",
  "Character Appearance": "캐릭터 외형",
  "Partial Character Detail": "캐릭터 부분 세부",
  "Prop / Accessory": "소품 / 액세서리",
  "Costume / Clothing": "의상 / 복장",
  "Environment / Background": "환경 / 배경",
  "Sky / Exterior Background": "하늘 / 외부 배경",
  "Set / Structure": "세트 / 구조물",
  "Foreground / Ground": "전경 / 지면",
  "Color / Look Reference": "색감 / 룩 참조",
  "Color + Look + Lighting Mood Reference": "색감 + 룩 + 조명 분위기 참조",
  "Lighting / Atmosphere Reference": "조명 / 분위기 참조",
  "Camera / Composition Reference": "카메라 / 구도 참조",
  "Relative Size Reference": "상대 크기 참조",
  "Custom": "사용자 지정",
  "Camera / Composition": "카메라 / 구도",
  "Global Look": "전체 룩",
  "Current shot": "현재 샷",
  "None": "없음",
  "Full body / full appearance": "전신 / 전체 외형",
  "Full outfit / complete costume": "전체 의상 / 완전한 복장",
  "Head / face only": "머리 / 얼굴만",
  "Eye / expression detail": "눈 / 표정 세부",
  "Eyes / iris / pupil detail": "눈 / 홍채 / 동공 세부",
  "Hand / foot / body part detail": "손 / 발 / 신체 부위 세부",
  "Hair / fur detail": "머리카락 / 털 세부",
  "Costume detail": "의상 세부",
  "Handheld prop": "손에 드는 소품",
  "Attached accessory": "부착 액세서리",
  "Interactive scene prop": "상호작용 씬 소품",
  "Independent scene prop": "독립 씬 소품",
  "Main background": "메인 배경",
  "Set geometry / structure only": "세트 지오메트리 / 구조물만",
  "Sky / exterior area": "하늘 / 외부 영역",
  "Ground / floor": "지면 / 바닥",
  "Foreground element": "전경 요소",
  "Color mood only": "색감 분위기만",
  "Lighting mood only": "조명 분위기만",
  "Render style only": "렌더 스타일만",
  "All color + look + lighting functions": "색감 + 룩 + 조명 전체",
  "Camera framing / composition only": "카메라 프레이밍 / 구도만",
  "Character Relative Size Only": "캐릭터 상대 크기만",
  "Background Relative Size / Placement Only": "배경 상대 크기 / 배치만",
  "Character / Background Relative Size / Placement Only": "캐릭터 / 배경 상대 크기 / 배치만",
  "Custom scope": "사용자 지정 범위",
  "Role Required / Select Video Type": "비디오 유형 선택 (선택 사항)",
  "Maya Preview / Playblast": "Maya 프리뷰 / 플레이블라스트",
  "Blender Preview / Render": "Blender 프리뷰 / 렌더",
  "Unified Shot-Control Video": "통합 샷 제어 비디오",
  "Motion Reference": "모션 참조",
  "Camera / Layout Reference": "카메라 / 레이아웃 참조",
  "Depth / Spatial Reference": "깊이 / 공간 참조",
  "Motion Guide / Retargeting Reference": "모션 가이드 / 리타게팅 참조",
  "FX Reference": "FX 참조",
  "Timing / Edit Reference": "타이밍 / 편집 참조",
  "Lighting / Look Reference": "조명 / 룩 참조",
  "Simulation Reference": "시뮬레이션 참조",
  "Mask / Control Reference": "마스크 / 제어 참조",
  "Primary Unified Shot Control": "기본 통합 샷 제어",
  "Timing Only": "타이밍만",
  "Local Motion Detail Only": "지정 모션 세부",
  "Secondary Motion Only": "유기적 모션 세부",
  "Camera / Layout Preserved; Free Character Motion": "카메라 / 레이아웃 유지 · 캐릭터 자유 동작",
  "Spatial Alignment Verification Only": "공간 정렬 검증만",
  "Derived Motion Decoding Only": "파생 모션 디코딩만",
  "FX Effect Only": "FX 효과만",
  Analysis: "분석",
  "Lighting / Look Only": "조명 / 룩만",
  "Local Composition Check Only": "부분 구도 확인만",
  "Mask / Guide Only": "마스크 / 가이드만",
  "Context Only": "맥락 참조만",
  "Custom Role": "사용자 지정 역할",
  "Select Video Main Type": "비디오 메인 타입 선택",
  "Scene / Look Reference": "장면 / 룩 레퍼런스",
  "FX / Simulation Reference": "FX / 시뮬레이션 레퍼런스",
  "Custom / Context": "사용자 지정 / 참고",
  "Original Preview": "원본 프리뷰",
  "Mask": "마스크",
  "Depth": "뎁스",
  "Motion Guide": "모션 가이드",
  "Timing / Edit": "타이밍 / 편집",
  "Local Motion": "로컬 모션",
  "Secondary Motion": "보조 모션",
  "Layout Reference": "레이아웃 참조",
  "Retargeting Guide": "리타게팅 가이드",
  "Camera / Layout": "카메라 / 레이아웃",
  "Depth / Spatial": "뎁스 / 공간",
  "Lighting / Look": "라이팅 / 룩",
  "Composition": "구도",
  "Context": "참고 전용",
  "Custom": "사용자 지정",
  "Red": "빨강",
  "Yellow": "노랑",
  "Green": "초록",
  "Blue": "파랑",
  "Purple": "보라",
  "Orange": "주황",
  "Pink": "분홍",
  "Cyan": "시안",
  "Teal": "틸",
  "Brown": "브라운",
  "Sky Blue": "하늘색",
  "Mint": "민트",
  "Beige": "베이지",
  "Lavender": "라벤더",
  "Olive": "올리브",
  "Dusty Plum": "더스티 플럼",
  "Sage": "세이지",
  "Direction Checker": "방향 체커",
  "Sky Grid": "하늘 그리드",
  "Floor Grid": "바닥 그리드",
  "Position Pattern": "위치 패턴",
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
  "Powder Blue": "파우더 블루",
  "Peach": "피치",
  "Slate": "슬레이트",
  "Contrast Checker": "대비 체커",
};

const HMB_TEXT_KO = {
  PROJECT_STYLE_LOOK: ["프로젝트 / 시퀀스 시각 방향", "프로젝트 공통 렌더 언어, 품질 기준, 스타일과 룩 연속성만 입력합니다. 대상 정체성이나 개별 장면 사실을 여기서 재정의하지 마세요."],
  SCENE_CONTEXT: ["샷 장면 / 서사 사실", "장소, 시간대, 날씨, 사건, 관계와 실제 동작, 구도, 카메라 움직임, 컷 타이밍을 입력합니다. 룩·연기·시각 효과는 각 전용 항목에 입력하세요."],
  EMOTION_INTENT: ["대상 연기 / 감정", "대상을 명시한 뒤 감정, 연기 톤, 긴장, 관계의 서브텍스트와 서사 의도를 입력합니다. 립싱크·카메라·VFX를 자동 실행하지 않습니다."],
  VIDEO_VFX: ["영상 작업 / 립싱크 / VFX", ""],
  PRESERVED_TEXT: ["정확히 보존할 문자열 (텍스트 전용)", "한 줄에 하나씩 [Proper Noun], [Dialogue], [Lip-sync Transcript], [Lyrics], [Chant], [On-screen Text] 뒤에 정확한 원문을 입력합니다. 철자와 문장부호만 보존하며 미디어 작업을 자동 실행하지 않습니다. 기존 [Lip-sync Speech]도 변경 없이 호환됩니다."],
};

// Older saves may request English. Display labels use Korean without changing authored text.
function uiLanguage() {
  return "ko";
}

function uiText(state, key, english) {
  return HMB_UI_KO[key] || english || key;
}

function optionLabel(value, state) {
  const text = String(value == null ? "" : value);
  const language = uiLanguage(state);
  const taxonomyLabel = clean(IMAGE_TAXONOMY_LABELS?.[language]?.[text]);
  if (taxonomyLabel) return taxonomyLabel;
  const imageMatch = text.match(/^image\s+(\d+)$/i);
  if (imageMatch) return `이미지 ${imageMatch[1]}`;
  return HMB_OPTION_KO[text] || text;
}

function localizedTextField(key, label, placeholder, state) {
  return HMB_TEXT_KO[key] || [label, placeholder];
}

// Display hints for a bound Super Wings shot. These never enter the authored text.
const SUPER_WINGS_FIELD_HELP = {
  PROJECT_STYLE_LOOK: {
    ko: ["컬러 룩", "지정 시트의 색과 원본 장면의 조명을 따릅니다. 바꿀 색이나 조명이 있으면 입력하세요."],
    en: ["Color Look", "Follow the assigned sheets’ colors and the original scene lighting. Enter any intended changes."],
  },
  SCENE_CONTEXT: {
    ko: ["장면 연출", "원본의 카메라와 장면 진행을 따릅니다. 바꿀 구도나 동작이 있으면 입력하세요."],
    en: ["Scene Direction", "Follow the original camera and sequence of events. Enter any intended framing or action changes."],
  },
  EMOTION_INTENT: {
    ko: ["캐릭터 연기·감정", "원본의 연기와 감정을 따릅니다. 새 감정이 필요하면 대상과 변화를 입력하세요."],
    en: ["Character Performance & Emotion", "Follow the original performance and emotion. For a new emotion, specify the character and change."],
  },
  PRESERVED_TEXT: {
    ko: ["대사·보존 문구", "원문 대사와 화면 글자를 보존합니다. 생성 참고 대사 음원은 체크 없이도 지정한 화자·구간에 립싱크합니다. 입력한 대사는 전사로 사용해 단어·발음만 보정합니다. 원음의 화자·타이밍·쉼을 살려 같은 대사는 한 번만 들립니다. 무발화 지시는 해당 화자·구간에만 적용합니다. 믹스 전용 음원·음악·효과음은 입동작에서 제외합니다."],
    en: ["Dialogue & Preserved Text", "Preserve the original dialogue and on-screen text. Generation-reference speech drives lip-sync for its assigned speaker and range, automatically. Enter a transcript to correct words or pronunciation. Keep the original speaker, timing and pauses without doubling the line. A silence cue applies only to its named speaker and range. Mix-only audio, music and sound effects do not drive lip-sync."],
  },
  VIDEO_VFX: {
    ko: ["VFX", "비워 두면 원본과 다른 칸·참조에서 지정한 시각 효과를 따릅니다. 새 효과는 직접 지정하세요. 효과음은 사운드 구간에서 설정합니다."],
    en: ["VFX", "When blank, follow the original and visual effects specified in other fields or references. Specify new effects here and sound effects in the sound ranges."],
  },
};

function hasSuperWingsProject(state) {
  return state.image_asset?.enabled && state.image_asset.project_id === "superwings12"
    && !state.manual_rebind?.required;
}

function superWingsFieldHelpApplies(state) {
  return hasSuperWingsProject(state) && hmbPromptVerifiedShotCatalog(state).some(shot =>
      shot.shot_uuid === state.shot?.shot_uuid && shot.channel_uuid === state.shot.channel_uuid);
}

function fieldSourceLabel(state, key, value) {
  if (!value) return "";
  const generated = state.analysis_generated_text?.[key];
  const korean = uiLanguage(state) === "ko";
  if (value === generated) return korean ? "자동 분석" : "Automatic analysis";
  if (generated && value.endsWith("\n\n" + generated)) {
    return korean ? "사용자 입력 뒤에 자동 분석" : "Artist input followed by analysis";
  }
  return korean ? "사용자 입력" : "Artist input";
}

function defaultImage(slot) {
  return {
    slot,
    token: `@image${slot}`,
    name: `IMAGE_${String(slot).padStart(2, "0")}`,
    present: false,
    label: "",
    asset_id: "",
    asset_path: "",
    asset_library_id: "",
    asset_source_uid: "",
    asset_project_uid: "",
    asset_selection_order: 0,
    asset_image_main_type_candidate: "",
    asset_image_sub_type_candidate: "",
    asset_source_type_candidate: "",
    asset_scope_candidate: "",
    asset_color_pick_candidates: [],
    asset_default_target: "",
    asset_managed: false,
    asset_verified: false,
    asset_source_kind: "",
    image_main_type: "Select Image Main Type",
    image_sub_type: "",
    source_type: "Role Required / Select Source Type",
    custom_source_type: "",
    owner: "",
    look_custom_instruction: "",
    surface_2d: false,
    scope: "",
    binding_scopes: [""],
    binding_custom_scopes: [""],
    binding_video_slots: [1],
    color_picks: [""],
    marker_video: 1,
    preview_marker: "",
    picker_auto_color: "",
    picker_auto_video: 0,
    picker_auto_source: "",
    frame_range_intent: {
      version: FRAME_RANGE_INTENT_VERSION,
      enabled: false,
      start_frame: null,
      end_frame: null,
      ranges: [],
      selected_index: -1,
    },
    frame_range_enabled: false,
    frame_range_color_index: 0,
    frame_range_bindings: {},
    frame_range_binding: null,
    frame_range_selected_index: -1,
    manual: true,
  };
}

// A source row needs an identity that survives local reorder/renumber without
// leaking an implementation key into the persisted prompt payload.  Symbols
// are copied by the normalizers below, but JSON.stringify intentionally omits
// them.
const HMB_PROMPT_SOURCE_IDENTITY = Symbol("hmbPromptSourceIdentity");
let hmbPromptSourceIdentitySequence = 0;

function hmbPromptSourceIdentityHash(value) {
  let hash = 0x811c9dc5;
  for (const char of String(value || "")) {
    hash ^= char.codePointAt(0);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return hash.toString(36);
}

function hmbPromptNaturalSourceIdentity(source, kind) {
  if (!source || typeof source !== "object") return "";
  const authority = kind === "image"
    ? clean(source.asset_source_uid)
      || [clean(source.asset_library_id), clean(source.asset_id)].filter(Boolean).join("\u001f")
      || clean(source.asset_path)
    : clean(source.video_uid || source.source_uid);
  return authority ? `${kind}-authority-${hmbPromptSourceIdentityHash(authority)}` : "";
}

function hmbPromptCarrySourceIdentity(source, target, kind) {
  if (!target || typeof target !== "object") return target;
  let identity = source && typeof source === "object"
    ? source[HMB_PROMPT_SOURCE_IDENTITY]
    : "";
  if (!identity) identity = hmbPromptNaturalSourceIdentity(source, kind);
  if (!identity) {
    hmbPromptSourceIdentitySequence += 1;
    identity = `${kind}-${hmbPromptSourceIdentitySequence}`;
  }
  try {
    Object.defineProperty(target, HMB_PROMPT_SOURCE_IDENTITY, {
      configurable: true,
      enumerable: false,
      writable: false,
      value: identity,
    });
  } catch (_error) {}
  return target;
}

export function hmbPromptSourceIdentity(item, kind = "source") {
  if (!item || typeof item !== "object") return `${kind}-missing`;
  if (!item[HMB_PROMPT_SOURCE_IDENTITY]) hmbPromptCarrySourceIdentity(item, item, kind);
  return String(item[HMB_PROMPT_SOURCE_IDENTITY] || `${kind}-missing`);
}

function hmbPromptStableSerializable(value) {
  if (Array.isArray(value)) return value.map(hmbPromptStableSerializable);
  if (!value || typeof value !== "object") return value;
  return Object.fromEntries(Object.keys(value).sort().map((key) => [
    key,
    hmbPromptStableSerializable(value[key]),
  ]));
}

function hmbPromptManualSourceFingerprint(item, kind, coarse = false) {
  if (!item || typeof item !== "object") return "";
  if (coarse) {
    const keys = kind === "image" ? [
      "label", "present", "asset_id", "asset_path", "asset_library_id",
      "image_main_type", "image_sub_type",
      "source_type", "custom_source_type", "scope", "owner", "manual",
    ] : [
      "label", "present", "video_uid", "source_uid", "video_main_type",
      "video_sub_type", "source_type",
      "custom_source_type", "control_role", "custom_control_role", "manual",
    ];
    return JSON.stringify(keys.map((key) => hmbPromptStableSerializable(item[key])));
  }
  // Slot/order fields are presentation coordinates. Excluding them lets a
  // JSON-round-tripped reorder follow the source rather than its old row.
  const positional = new Set([
    "slot", "token", "name", "selection_order", "asset_selection_order",
    "order_key", "frame_range_selected_index",
  ]);
  const semantic = {};
  Object.keys(item).sort().forEach((key) => {
    if (!positional.has(key)) semantic[key] = hmbPromptStableSerializable(item[key]);
  });
  return JSON.stringify(semantic);
}

function hmbPromptReconcileSourceRows(previousRows, nextRows, kind) {
  const previous = Array.isArray(previousRows) ? previousRows : [];
  const next = Array.isArray(nextRows) ? nextRows : [];
  const unused = new Set(previous.map((_item, index) => index));
  const manualRows = previous.map((item) => !hmbPromptNaturalSourceIdentity(item, kind));
  // Reconciliation can test 50 previous rows against each incoming row.
  // Compute each serialized identity at most once for this comparison. The
  // rows themselves can be edited in place, so the cache ends with this call.
  const exactFingerprints = new Map();
  const coarseFingerprints = new Map();
  const previousFingerprint = (index, coarse) => {
    const fingerprints = coarse ? coarseFingerprints : exactFingerprints;
    if (!fingerprints.has(index)) {
      fingerprints.set(index, hmbPromptManualSourceFingerprint(previous[index], kind, coarse));
    }
    return fingerprints.get(index);
  };
  let reconciled = 0;
  const candidates = (predicate) => Array.from(unused).filter((index) => (
    manualRows[index] && predicate(index)
  ));
  const choose = (matches, nextItem, nextIndex) => {
    if (!matches.length) return -1;
    const sameSlot = matches.find((index) => Number(previous[index]?.slot) === Number(nextItem?.slot));
    if (sameSlot != null) return sameSlot;
    if (matches.length === 1) return matches[0];
    return matches.includes(nextIndex) ? nextIndex : matches[0];
  };

  next.forEach((nextItem, nextIndex) => {
    if (!nextItem || typeof nextItem !== "object") return;
    // Authority-backed rows already derive the same deterministic identity
    // after deserialization and must never borrow a manual row's identity.
    if (hmbPromptNaturalSourceIdentity(nextItem, kind)) return;
    const exact = hmbPromptManualSourceFingerprint(nextItem, kind, false);
    let match = choose(candidates((index) => previousFingerprint(index, false) === exact), nextItem, nextIndex);
    if (match < 0) {
      const coarse = hmbPromptManualSourceFingerprint(nextItem, kind, true);
      match = choose(candidates((index) => previousFingerprint(index, true) === coarse), nextItem, nextIndex);
    }
    if (match < 0) {
      match = choose(candidates((index) => (
        Number(previous[index]?.slot) === Number(nextItem?.slot)
      )), nextItem, nextIndex);
    }
    if (match < 0 && unused.has(nextIndex)) match = nextIndex;
    if (match < 0) return;
    hmbPromptCarrySourceIdentity(previous[match], nextItem, kind);
    unused.delete(match);
    reconciled += 1;
  });
  return reconciled;
}

// Reattach non-serializable row identities when a host sends a canonical JSON
// echo. The persisted/public payload remains unchanged, while keyed DOM rows,
// focus, selection and IME ownership survive unrelated authoritative updates.
export function hmbReconcilePromptSourceIdentities(previousState, nextState) {
  if (!nextState || typeof nextState !== "object") return 0;
  return hmbPromptReconcileSourceRows(previousState?.images, nextState.images, "image")
    + hmbPromptReconcileSourceRows(previousState?.videos, nextState.videos, "video");
}

const PICKER_AUTO_DEPTH_FIELDS = Object.freeze([
  "label",
  "present",
  "video_main_type",
  "video_sub_type",
  "source_type",
  "custom_source_type",
  "control_role",
  "custom_control_role",
  "picker_auto_label",
]);

function pickerAutoDepthFieldValue(field, value) {
  if (field !== "present") return clean(value);
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return Number.isFinite(value) && value !== 0;
  return ["1", "true", "yes", "on"].includes(clean(value).toLowerCase());
}

function normalizePickerAutoDepth(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const rawFields = value.fields;
  if (!rawFields || typeof rawFields !== "object" || Array.isArray(rawFields)) return {};
  const fields = {};
  PICKER_AUTO_DEPTH_FIELDS.forEach((field) => {
    const entry = rawFields[field];
    if (
      !entry
      || typeof entry !== "object"
      || Array.isArray(entry)
      || !Object.prototype.hasOwnProperty.call(entry, "assigned")
      || !Object.prototype.hasOwnProperty.call(entry, "previous")
    ) return;
    fields[field] = {
      assigned: pickerAutoDepthFieldValue(field, entry.assigned),
      previous: pickerAutoDepthFieldValue(field, entry.previous),
    };
  });
  if (!Object.keys(fields).length) return {};
  return {
    pair_run_id: clean(value.pair_run_id),
    fields,
  };
}

function normalizePickerAutoMotionGuide(value) {
  const normalized = normalizePickerAutoDepth(value);
  if (!Object.keys(normalized).length) return {};
  return {
    bundle_run_id: clean(value.bundle_run_id || value.pair_run_id),
    fields: normalized.fields,
  };
}

function normalizePickerMotionGuideSummary(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const profile = clean(value.profile);
  if (!["hmb_target_neutral_motion_guide_v5", "hmb_blender_motion_guide_v1"].includes(profile)) return {};
  const blenderGuide = profile === "hmb_blender_motion_guide_v1";
  const count = (field) => Math.max(0, Math.floor(Number(value[field]) || 0));
  const allowedGroups = new Set(["brow", "eyelid", "mouth", "jaw"]);
  return {
    profile,
    semantic_face: !blenderGuide && Boolean(value.semantic_face),
    target_count: blenderGuide ? 0 : count("target_count"),
    channel_count: blenderGuide ? 0 : count("channel_count"),
    driver_count: blenderGuide ? 0 : count("driver_count"),
    landmark_count: blenderGuide ? 0 : count("landmark_count"),
    rasterized_sample_count: blenderGuide ? 0 : count("rasterized_sample_count"),
    hidden_or_occluded_sample_count: blenderGuide ? 0 : count("hidden_or_occluded_sample_count"),
    semantic_groups: blenderGuide ? [] : uniqueList(
      (Array.isArray(value.semantic_groups) ? value.semantic_groups : [])
        .map(clean)
        .filter((group) => allowedGroups.has(group)),
    ).sort(),
    final_blendshape_values_in_sidecar: !blenderGuide && Boolean(
      value.final_blendshape_values_in_sidecar,
    ),
    raw_curve_geometry_rendered: false,
  };
}

function normalizePickerCompanionSourceSlot(item) {
  if (!item || typeof item !== "object") return -1;
  let value = item.picker_companion_source_slot;
  if (value == null || value === "") value = item.source_video_slot;
  if (value == null || value === "") value = item.companion_of_video_slot;
  const match = clean(value).match(/^(?:@?video)?\s*(-?\d+)$/i);
  const slot = Number(match ? match[1] : value);
  return Number.isInteger(slot) && slot >= 0 && slot <= MAX_VIDEOS ? slot : -1;
}

function defaultVideo(slot) {
  return {
    slot,
    token: `@video${slot}`,
    name: `VIDEO_${String(slot).padStart(2, "0")}`,
    video_uid: "",
    source_uid: "",
    selection_order: 0,
    order_key: "",
    picker_managed: false,
    present: false,
    label: "",
    video_main_type: "Select Video Main Type",
    video_sub_type: "",
    source_type: "Role Required / Select Video Type",
    custom_source_type: "",
    control_role: "",
    custom_control_role: "",
    keep_out: "",
    picker_auto_label: "",
    picker_auto_video_main_type: "",
    picker_auto_video_sub_type: "",
    picker_auto_depth: {},
    picker_auto_motion_guide: {},
    picker_motion_guide_summary: {},
    picker_companion_kind: "",
    picker_companion_source_slot: -1,
    picker_companion_source_uid: "",
    picker_companion_validated: false,
    manual: slot === 1,
  };
}

function defaultUi() {
  return {
    group_heights: {},
    textarea_heights: {},
    resize_mode: HMB_RESIZE_MODE,
    header_layout_version: HMB_HEADER_LAYOUT_VERSION,
    language: "ko",
  };
}

function defaultState() {
  return normalizeState({
    schema: "prompt-library-state",
    mode: "prompt_only_role_dashboard",
    source_sync_revision: 0,
    [UI_EDIT_REVISION_KEY]: 0,
    shot: {
      shot_uuid: "",
      channel_uuid: "",
      name: "Only",
      number: 1,
      selected_source_uids: [],
    },
    images: [defaultImage(1), defaultImage(2), defaultImage(3), defaultImage(4)],
    videos: [defaultVideo(1)],
    text: Object.fromEntries(TEXT_FIELDS.map(([key]) => [key, ""])),
    source_intent_fallbacks: [],
    ui: defaultUi(),
    picker: {
      enabled: false,
      awaiting_data: false,
      run_id: "",
      selection_id: "",
      selected_video_count: 0,
      ordered_video_uids: [],
      order_managed: false,
      dormant_video_rows: [],
      dormant_manual_rows: [],
      manual_video_context: {},
      slot_suppressions: {},
      scene: "",
      video_path: "",
      camera: "",
      markers: [],
      frame_metadata: [],
      contract_errors: [],
      matched_images: 0,
      shot_catalog: [],
      shot_routing: {},
    },
    image_asset: {
      enabled: false,
      project_id: "",
      project_uid: "",
      project_root: "",
      selection_id: "",
      selected_assets: 0,
      ordered_source_uids: [],
      order_managed: false,
      dormant_manual_rows: [],
      dormant_asset_rows: [],
      shot_catalog: [],
      shot_routing: {},
    },
  });
}

const HMB_SOUND_SUBTYPES = ["Apply", "Ignore", "Analysis"];
const HMB_SOUND_ROLES = ["Dialogue", "SFX", "Ambience", "Music"];
const HMB_SOUND_MAX_TARGETS = 9;
const HMB_SOUND_SAVED_MAX_TARGETS = 64;
const HMB_SOUND_MAX_NEW_RANGES = 9;
const HMB_SOUND_PROMPT_CHARS = 20000;
const HMB_SOUND_FIELDS = ["role", "purpose", "audio_sub_type", "transcript", "prompt", "target", "in_seconds", "out_seconds", "start_seconds", "gain_db", "enabled", "loop", "lipsync", "speaker_binding", "speaker_bindings", "pending_range_speaker_bindings", "ranges", "range_enabled"];
const HMB_SOUND_NUMBERS = new Set(["in_seconds", "out_seconds", "start_seconds", "gain_db"]);
const HMB_SOUND_BOOLEANS = new Set(["enabled", "loop", "lipsync", "range_enabled"]);
const HMB_SOUND_BINDING_LISTS = new Set(["speaker_bindings", "pending_range_speaker_bindings"]);

function hmbSoundClips(row) {
  if (Array.isArray(row.ranges)) return row.ranges.filter(clip => clip && typeof clip === "object").map(clip => {
    const {start_seconds, in_seconds, out_seconds} = clip;
    return {start_seconds, in_seconds, out_seconds,
      ...(typeof clip.prompt === "string" ? {prompt: clip.prompt.slice(0, HMB_SOUND_PROMPT_CHARS)} : {}),
      ...(Object.hasOwn(clip, "speaker_binding") ? {speaker_binding: hmbNormalizeSoundSpeakerBinding(clip.speaker_binding)} : {}),
      ...(Object.hasOwn(clip, "speaker_bindings") ? {speaker_bindings: hmbNormalizeSoundSpeakerBindings(clip.speaker_bindings)} : {})};
  });
  if (!row.start_seconds && !row.in_seconds && row.out_seconds == null) return [];
  // A legacy single trim used the track's targets. Preserve them when an edit
  // first materializes that trim as a clip, without seeding new or explicit ranges.
  const inherited = row.range_enabled == null ? hmbSoundSpeakerBindingsForScope(row) : [];
  return [{start_seconds: row.start_seconds ?? 0, in_seconds: row.in_seconds ?? 0, out_seconds: row.out_seconds ?? row.duration_seconds ?? 0,
    ...(inherited.length ? {speaker_bindings: inherited} : {})}];
}

function hmbSoundRangeEnabled(row) {
  return row.range_enabled ?? Boolean(row.ranges?.length || row.start_seconds || row.in_seconds || row.out_seconds != null);
}

function hmbNormalizeSoundSpeakerBinding(value) {
  if (!value || !["image", "video"].includes(value.kind) || typeof value.source_id !== "string") return null;
  const sourceId = value.source_id.trim();
  if (!sourceId || sourceId.length > 512) return null;
  return {kind: value.kind, source_id: sourceId,
    color: value.kind === "video" && typeof value.color === "string" ? value.color.trim().slice(0, 64) : ""};
}

function hmbNormalizeSoundSpeakerBindings(value) {
  const seen = new Set();
  return (Array.isArray(value) ? value : []).slice(0, HMB_SOUND_SAVED_MAX_TARGETS)
    .map(hmbNormalizeSoundSpeakerBinding).filter(binding => {
      if (!binding) return true;
      const key = hmbSoundSpeakerBindingKey(binding);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

function hmbSoundSpeakerBindingsForScope(row, clip) {
  const source = clip ?? row;
  if (Object.hasOwn(source, "speaker_bindings")) return hmbNormalizeSoundSpeakerBindings(source.speaker_bindings);
  const binding = hmbNormalizeSoundSpeakerBinding(source.speaker_binding);
  return binding ? [binding] : [];
}

function hmbSoundLegacyPromptOwner(rows) {
  return rows.reduce((owner, row) => !owner || row.instance_id < owner ? row.instance_id : owner, "");
}

function hmbAuthoredSoundPrompt(state, instance) {
  if (!instance) return state.sound_prompt;
  return state.sound_overlays?.[instance]?.prompt ?? state.sound_sources?.find(row => row.instance_id === instance)?.prompt;
}

function hmbSoundPromptText(state, instance, legacyOwner = hmbSoundLegacyPromptOwner(state.sound_sources || [])) {
  const common = typeof state.sound_prompt === "string" ? state.sound_prompt : verbatimText(state.sound_direction);
  if (!instance) return common;
  const source = state.sound_sources?.find(row => row.instance_id === instance);
  const row = {...source, ...state.sound_overlays?.[instance]};
  if (typeof row.prompt === "string") return row.prompt;
  const transcript = verbatimText(row.transcript);
  if (instance !== legacyOwner || !common.trim() || `\n${transcript}\n`.includes(`\n${common}\n`)) return transcript;
  return transcript ? `${transcript}\n\n${common}` : common;
}

function hmbSoundSpeakerSourceKey(source) {
  return source ? `${source.kind}:${source.source_id}` : "";
}

function hmbSoundSpeakerBindingKey(source, color = source.color || "") {
  return JSON.stringify([source.kind, source.source_id, color]);
}

function hmbSoundSpeakerUsedBindings(targets, currentIndex) {
  return new Set(targets.flatMap((target, index) => (
    target && index !== currentIndex ? [hmbSoundSpeakerBindingKey(target)] : []
  )));
}

function hmbSoundSpeakerSourceTaken(source, used) {
  return used.has(hmbSoundSpeakerBindingKey(source))
    || (source.colors.length > 0 && source.colors.every(color => used.has(hmbSoundSpeakerBindingKey(source, color))));
}

function hmbSoundSpeakerTargetLimit(sources) {
  const available = sources.reduce((count, source) => count + Math.max(1, source.colors.length), 0);
  return Math.min(HMB_SOUND_MAX_TARGETS, available);
}

function hmbSoundSpeakerScopeTargets(bindings, limit) {
  // Keep saved selections, including unavailable references. Extra empty slots
  // from a previous catalog must not hide the current scope's remaining capacity.
  let emptySlots = Math.max(0, limit - bindings.filter(Boolean).length);
  return bindings.filter(binding => binding || emptySlots-- > 0);
}

function hmbNormalizeSoundSpeakerSources(value) {
  if (!Array.isArray(value)) return [];
  const sources = [];
  const seen = new Set();
  for (const row of value.slice(0, MAX_IMAGES + MAX_VIDEOS)) {
    const binding = hmbNormalizeSoundSpeakerBinding(row);
    if (!binding) continue;
    const key = hmbSoundSpeakerSourceKey(binding);
    if (seen.has(key)) continue;
    seen.add(key);
    const isMask = binding.kind === "video" && row.is_mask === true;
    sources.push({kind: binding.kind, source_id: binding.source_id,
      label: typeof row.label === "string" ? row.label.trim().slice(0, 256) : "",
      is_mask: isMask,
      colors: isMask && Array.isArray(row.colors)
        ? [...new Set(row.colors.slice(0, 64).filter(color => typeof color === "string")
          .map(color => color.trim()).filter(color => color && color.length <= 64))] : []});
  }
  return sources;
}

function hmbPromptAudioSubtype(row) {
  if (HMB_SOUND_SUBTYPES.includes(row.audio_sub_type)) return row.audio_sub_type;
  return row.enabled === false ? "Ignore" : "Apply";
}

// Mirrors _hmb_sound.effective_sound_lipsync. Keep the legacy saved switch
// untouched, including when a user changes the output or the track role.
function hmbSoundLipsyncActive(row) {
  return row.enabled !== false && hmbPromptAudioSubtype(row) === "Apply"
    && (row.role ?? "Dialogue") === "Dialogue" && ["reference", "both"].includes(row.purpose ?? "both")
    && !/^@mix/i.test(row.audio || "");
}

export function hmbNormalizePromptSoundOverlays(value) {
  const result = Object.create(null);
  if (!value || typeof value !== "object" || Array.isArray(value)) return result;
  for (const [instance, raw] of Object.entries(value).slice(0, 64)) {
    if (!instance || instance.length > 128 || !raw || typeof raw !== "object" || Array.isArray(raw)) continue;
    const row = {};
    for (const field of HMB_SOUND_FIELDS) {
      if (!Object.prototype.hasOwnProperty.call(raw, field)) continue;
      const item = raw[field];
      if (field === "audio_sub_type") { if (HMB_SOUND_SUBTYPES.includes(item)) row[field] = item; }
      else if (field === "ranges") {
        if (Array.isArray(item) && item.length <= 64 && item.every(clip => clip &&
          [clip.start_seconds, clip.in_seconds, clip.out_seconds].every(v => Number.isFinite(v) && v >= 0 && v <= 86400) &&
          clip.out_seconds > clip.in_seconds)) row.ranges = hmbSoundClips({ranges: item});
      }
      else if (field === "speaker_binding") {
        const binding = hmbNormalizeSoundSpeakerBinding(item);
        if (item === null || binding) row[field] = binding;
      }
      else if (HMB_SOUND_BINDING_LISTS.has(field)) row[field] = hmbNormalizeSoundSpeakerBindings(item);
      else if (HMB_SOUND_BOOLEANS.has(field)) { if (typeof item === "boolean") row[field] = item; }
      else if (HMB_SOUND_NUMBERS.has(field)) {
        if (field === "out_seconds" && item === null) row[field] = null;
        else if (typeof item === "number" && Number.isFinite(item)) row[field] = item;
      } else if (typeof item === "string") row[field] = item.slice(0, ["transcript", "prompt"].includes(field) ? HMB_SOUND_PROMPT_CHARS : 512);
    }
    if (Object.keys(row).length) result[instance] = row;
  }
  return result;
}

function normalizePromptSoundSources(value) {
  const allowed = ["instance_id", "source_uid", "name", "audio", "duration_seconds", ...HMB_SOUND_FIELDS];
  return (Array.isArray(value) ? value : []).slice(0, 64).filter(row => row && typeof row.instance_id === "string")
    .map(row => ({
      ...Object.fromEntries(allowed.filter(key => Object.prototype.hasOwnProperty.call(row, key))
        .map(key => [key, key === "speaker_binding" ? hmbNormalizeSoundSpeakerBinding(row[key])
          : HMB_SOUND_BINDING_LISTS.has(key) ? hmbNormalizeSoundSpeakerBindings(row[key])
          : key === "ranges" ? hmbSoundClips(row) : row[key]])),
      role: HMB_SOUND_ROLES.includes(row.role) ? row.role : "Dialogue",
      audio_sub_type: hmbPromptAudioSubtype(row),
    }));
}

export function hmbSetPromptSoundField(state, instance, field, value, allowDormant = false) {
  if (field === "sound_direction" || field === "sound_prompt") {
    state[field] = verbatimText(value).slice(0, HMB_SOUND_PROMPT_CHARS);
    return true;
  }
  if (!HMB_SOUND_FIELDS.includes(field) || (!allowDormant && !state.sound_sources?.some(row => row.instance_id === instance))) return false;
  let item = value;
  if (field === "audio_sub_type") {
    if (!HMB_SOUND_SUBTYPES.includes(value)) return false;
  } else if (field === "ranges") {
    item = hmbNormalizePromptSoundOverlays({track: {ranges: value}}).track?.ranges;
    if (!item) return false;
  } else if (field === "speaker_binding") {
    item = hmbNormalizeSoundSpeakerBinding(value);
    if (value !== null && !item) return false;
  } else if (HMB_SOUND_BINDING_LISTS.has(field)) {
    if (!Array.isArray(value)) return false;
    item = hmbNormalizeSoundSpeakerBindings(value);
  } else if (HMB_SOUND_BOOLEANS.has(field)) item = value === true;
  else if (HMB_SOUND_NUMBERS.has(field)) {
    if (field === "out_seconds" && (value === "" || value === null)) item = null;
    else { item = Number(value); if (!Number.isFinite(item)) return false; }
  } else item = verbatimText(value).slice(0, ["transcript", "prompt"].includes(field) ? HMB_SOUND_PROMPT_CHARS : 512);
  state.sound_overlays = hmbNormalizePromptSoundOverlays(state.sound_overlays);
  state.sound_overlays[instance] = { ...state.sound_overlays[instance], [field]: item };
  state.sound_sources = state.sound_sources.map(row => row.instance_id === instance ? { ...row, [field]: item } : row);
  return true;
}

function parseValue(value) {
  if (!value) return defaultState();
  if (typeof value === "object") return normalizeState(value);
  if (typeof value === "string") {
    try { return normalizeState(JSON.parse(value)); } catch (_e) { return defaultState(); }
  }
  return defaultState();
}

function clean(value) {
  return String(value || "").trim();
}

function verbatimText(value) {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : String(value);
}

function normalizeSourceSyncRevision(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.min(MAX_SOURCE_SYNC_REVISION, Math.floor(parsed)));
}

function normalizeUiEditRevision(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.min(MAX_SOURCE_SYNC_REVISION, Math.floor(parsed)));
}

const SOURCE_PARSE_DIAGNOSTIC_KIND = "parse_diagnostic";
const SOURCE_PARSE_DIAGNOSTIC_REASON = "invalid JSON connected input";
const SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE = "invalid_json";
const LEGACY_NON_JSON_REASON = "readable non-JSON connected input";
const LEGACY_MACHINE_PREFIX_CHARS = 4096;
const SOURCE_MACHINE_SIGNATURES = Object.freeze({
  PICKER_IN: Object.freeze({
    schema: "hmb-prompt-library-picker-binding",
    modes: ["maya", "blender"],
  }),
  IMAGE_ASSET_IN: Object.freeze({
    schema: "hmb-image-asset-library-binding",
    mode: "image_asset",
  }),
});

function hmbUtf8Bytes(value) {
  const text = String(value == null ? "" : value);
  if (typeof TextEncoder === "function") return new TextEncoder().encode(text);
  // The widget host normally provides TextEncoder. This portable fallback is
  // kept for retained-mode test/host isolates and deliberately replaces lone
  // UTF-16 surrogates exactly as the standard UTF-8 encoder does.
  const bytes = [];
  for (let index = 0; index < text.length; index += 1) {
    let point = text.charCodeAt(index);
    if (point >= 0xd800 && point <= 0xdbff) {
      const low = text.charCodeAt(index + 1);
      if (low >= 0xdc00 && low <= 0xdfff) {
        point = 0x10000 + ((point - 0xd800) << 10) + (low - 0xdc00);
        index += 1;
      } else point = 0xfffd;
    } else if (point >= 0xdc00 && point <= 0xdfff) point = 0xfffd;
    if (point <= 0x7f) bytes.push(point);
    else if (point <= 0x7ff) {
      bytes.push(0xc0 | (point >>> 6), 0x80 | (point & 0x3f));
    } else if (point <= 0xffff) {
      bytes.push(
        0xe0 | (point >>> 12),
        0x80 | ((point >>> 6) & 0x3f),
        0x80 | (point & 0x3f),
      );
    } else {
      bytes.push(
        0xf0 | (point >>> 18),
        0x80 | ((point >>> 12) & 0x3f),
        0x80 | ((point >>> 6) & 0x3f),
        0x80 | (point & 0x3f),
      );
    }
  }
  return Uint8Array.from(bytes);
}

function hmbRotateRight32(value, count) {
  return (value >>> count) | (value << (32 - count));
}

// Synchronous SHA-256 is required here because normalizeState is synchronous
// and legacy workflow state must migrate identically in browser and backend.
function hmbSha256Hex(value) {
  const input = hmbUtf8Bytes(value);
  const bitLength = input.length * 8;
  const paddedLength = Math.ceil((input.length + 9) / 64) * 64;
  const bytes = new Uint8Array(paddedLength);
  bytes.set(input);
  bytes[input.length] = 0x80;
  const high = Math.floor(bitLength / 0x100000000);
  const low = bitLength >>> 0;
  const view = new DataView(bytes.buffer);
  view.setUint32(paddedLength - 8, high >>> 0, false);
  view.setUint32(paddedLength - 4, low, false);
  const constants = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,
    0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
    0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ];
  const hash = [
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ];
  const words = new Uint32Array(64);
  for (let offset = 0; offset < bytes.length; offset += 64) {
    for (let index = 0; index < 16; index += 1) {
      words[index] = view.getUint32(offset + (index * 4), false);
    }
    for (let index = 16; index < 64; index += 1) {
      const a = words[index - 15];
      const b = words[index - 2];
      const sigma0 = hmbRotateRight32(a, 7) ^ hmbRotateRight32(a, 18) ^ (a >>> 3);
      const sigma1 = hmbRotateRight32(b, 17) ^ hmbRotateRight32(b, 19) ^ (b >>> 10);
      words[index] = (words[index - 16] + sigma0 + words[index - 7] + sigma1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = hash;
    for (let index = 0; index < 64; index += 1) {
      const sum1 = hmbRotateRight32(e, 6) ^ hmbRotateRight32(e, 11) ^ hmbRotateRight32(e, 25);
      const choice = (e & f) ^ ((~e) & g);
      const temporary1 = (h + sum1 + choice + constants[index] + words[index]) >>> 0;
      const sum0 = hmbRotateRight32(a, 2) ^ hmbRotateRight32(a, 13) ^ hmbRotateRight32(a, 22);
      const majority = (a & b) ^ (a & c) ^ (b & c);
      const temporary2 = (sum0 + majority) >>> 0;
      h = g; g = f; f = e; e = (d + temporary1) >>> 0;
      d = c; c = b; b = a; a = (temporary1 + temporary2) >>> 0;
    }
    hash[0] = (hash[0] + a) >>> 0;
    hash[1] = (hash[1] + b) >>> 0;
    hash[2] = (hash[2] + c) >>> 0;
    hash[3] = (hash[3] + d) >>> 0;
    hash[4] = (hash[4] + e) >>> 0;
    hash[5] = (hash[5] + f) >>> 0;
    hash[6] = (hash[6] + g) >>> 0;
    hash[7] = (hash[7] + h) >>> 0;
  }
  return hash.map((word) => word.toString(16).padStart(8, "0")).join("");
}

function hmbJsonErrorOffset(text) {
  let firstInvalidEscape = -1;
  let inString = false;
  for (let index = 0; index < text.length; index += 1) {
    const code = text.charCodeAt(index);
    if (!inString) {
      if (code === 0x22) inString = true;
      continue;
    }
    if (code === 0x22) {
      inString = false;
      continue;
    }
    if (code !== 0x5c) continue;
    const escape = text[index + 1] || "";
    if ('"\\/bfnrt'.includes(escape)) {
      index += 1;
      continue;
    }
    if (escape === "u" && /^[0-9a-fA-F]{4}$/.test(text.slice(index + 2, index + 6))) {
      index += 5;
      continue;
    }
    firstInvalidEscape = Array.from(text.slice(0, index)).length;
    break;
  }
  try {
    JSON.parse(text);
    return -1;
  } catch (error) {
    const message = String(error && error.message || "");
    const match = message.match(/(?:position|at position)\s+(\d+)/i)
      || message.match(/at line\s+(\d+)\s+column\s+(\d+)/i);
    if (!match) return firstInvalidEscape;
    if (match.length === 2) {
      const utf16Offset = Math.max(0, Number(match[1]) || 0);
      const engineOffset = Array.from(text.slice(0, utf16Offset)).length;
      return firstInvalidEscape >= 0 && firstInvalidEscape <= engineOffset
        ? firstInvalidEscape
        : engineOffset;
    }
    const line = Math.max(1, Number(match[1]) || 1);
    const column = Math.max(1, Number(match[2]) || 1);
    const lines = text.split("\n");
    let offset = 0;
    for (let index = 0; index < line - 1 && index < lines.length; index += 1) {
      offset += lines[index].length + 1;
    }
    const engineOffset = Array.from(text.slice(0, offset + column - 1)).length;
    return firstInvalidEscape >= 0 && firstInvalidEscape <= engineOffset
      ? firstInvalidEscape
      : engineOffset;
  }
}

function hmbLegacyMachineRaw(source, reason, text) {
  const signature = SOURCE_MACHINE_SIGNATURES[source];
  if (!signature || reason !== LEGACY_NON_JSON_REASON) return false;
  const prefix = text.slice(0, LEGACY_MACHINE_PREFIX_CHARS);
  if (!prefix.startsWith("{")) return false;
  const quoted = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?:^|[,{])\\s*"schema"\\s*:\\s*"${quoted(signature.schema)}"`).test(prefix)
    && (signature.modes || [signature.mode]).some((mode) =>
      new RegExp(`(?:^|[,{])\\s*"mode"\\s*:\\s*"${quoted(mode)}"`).test(prefix));
}

function hmbPythonInteger(value) {
  if (typeof value === "boolean") return value ? 1 : 0;
  if (typeof value === "number") {
    return Number.isFinite(value) && Number.isSafeInteger(Math.trunc(value))
      ? Math.trunc(value)
      : null;
  }
  if (typeof value === "string" && /^[+-]?\d+$/.test(value.trim())) {
    const parsed = Number(value.trim());
    return Number.isSafeInteger(parsed) ? parsed : null;
  }
  return null;
}

function hmbParseDiagnosticFromRaw(source, text, suppliedErrorOffset = null) {
  const normalizedOffset = hmbPythonInteger(suppliedErrorOffset);
  return {
    kind: SOURCE_PARSE_DIAGNOSTIC_KIND,
    source,
    reason: SOURCE_PARSE_DIAGNOSTIC_REASON,
    error_code: SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE,
    byte_length: hmbUtf8Bytes(text).length,
    sha256: hmbSha256Hex(text),
    error_offset: Math.max(
      -1,
      normalizedOffset == null ? hmbJsonErrorOffset(text) : normalizedOffset,
    ),
  };
}

function hmbNormalizeParseDiagnostic(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  if (raw.kind !== SOURCE_PARSE_DIAGNOSTIC_KIND) return null;
  const source = clean(raw.source);
  if (!SOURCE_MACHINE_SIGNATURES[source]) return null;
  const byteLength = hmbPythonInteger(raw.byte_length);
  const errorOffset = hmbPythonInteger(raw.error_offset);
  const sha256 = clean(raw.sha256).toLowerCase();
  if (
    clean(raw.error_code) !== SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE
    || byteLength == null
    || !/^[0-9a-f]{64}$/.test(sha256)
    || errorOffset == null
  ) return null;
  return {
    kind: SOURCE_PARSE_DIAGNOSTIC_KIND,
    source,
    reason: SOURCE_PARSE_DIAGNOSTIC_REASON,
    error_code: SOURCE_PARSE_DIAGNOSTIC_ERROR_CODE,
    byte_length: Math.max(0, byteLength),
    sha256,
    error_offset: Math.max(-1, errorOffset),
  };
}

function hmbReadableOriginal(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  const canonicalize = (item, ancestors) => {
    if (item == null || typeof item !== "object") return item;
    if (ancestors.has(item)) throw new TypeError("circular value");
    ancestors.add(item);
    let result;
    if (Array.isArray(item)) {
      result = item.map((child) => canonicalize(child, ancestors));
    } else {
      result = {};
      Object.keys(item).sort().forEach((key) => {
        result[key] = canonicalize(item[key], ancestors);
      });
    }
    ancestors.delete(item);
    return result;
  };
  try {
    const encoded = JSON.stringify(canonicalize(value, new Set()));
    return typeof encoded === "string" ? encoded : "";
  } catch (_error) {
    try { return String(value).trim(); } catch (_ignored) { return ""; }
  }
}

function normalizeSourceIntentFallbacks(value) {
  const source = Array.isArray(value) ? value : (value == null ? [] : [value]);
  const out = [];
  const seen = new Set();
  const diagnosticIndexes = new Map();
  source.forEach((raw) => {
    const existingDiagnostic = hmbNormalizeParseDiagnostic(raw);
    const rawSource = raw && typeof raw === "object" && !Array.isArray(raw)
      ? clean(raw.source) || "CONNECTED_SOURCE"
      : "CONNECTED_SOURCE";
    const rawReason = raw && typeof raw === "object" && !Array.isArray(raw)
      ? clean(raw.reason) || "readable unstructured input"
      : "readable unstructured input";
    const rawText = raw && typeof raw === "object" && !Array.isArray(raw)
      ? hmbReadableOriginal(raw.text)
      : hmbReadableOriginal(raw);
    let diagnostic = existingDiagnostic;
    if (!diagnostic && raw && typeof raw === "object" && !Array.isArray(raw)
      && raw.kind === SOURCE_PARSE_DIAGNOSTIC_KIND) {
      diagnostic = rawText && hmbLegacyMachineRaw(
        rawSource,
        LEGACY_NON_JSON_REASON,
        rawText,
      )
        ? hmbParseDiagnosticFromRaw(rawSource, rawText, raw.error_offset)
        : null;
    }
    if (!diagnostic && rawText && hmbLegacyMachineRaw(rawSource, rawReason, rawText)) {
      diagnostic = hmbParseDiagnosticFromRaw(rawSource, rawText);
    }
    if (diagnostic) {
      if (diagnosticIndexes.has(diagnostic.source)) {
        out[diagnosticIndexes.get(diagnostic.source)] = diagnostic;
      } else {
        diagnosticIndexes.set(diagnostic.source, out.length);
        out.push(diagnostic);
      }
      return;
    }
    const entry = raw && typeof raw === "object" && !Array.isArray(raw)
      ? {
        source: rawSource,
        reason: rawReason,
        text: rawText,
      }
      : {
        source: "CONNECTED_SOURCE",
        reason: "readable unstructured input",
        text: rawText,
      };
    if (!entry.text || !entry.text.trim()) return;
    const signature = `${entry.source}\u0000${entry.reason}\u0000${entry.text}`;
    if (seen.has(signature)) return;
    seen.add(signature);
    out.push(entry);
  });
  return out;
}

function applyImageTaxonomy(input) {
  const candidateTaxonomy = input && typeof input.image_taxonomy === "object"
    ? input.image_taxonomy
    : {};
  let taxonomy = (
    candidateTaxonomy.schema === IMAGE_TAXONOMY_SCHEMA
    && Number(candidateTaxonomy.version) === IMAGE_TAXONOMY_VERSION
  ) ? candidateTaxonomy : {};
  const uniqueStrings = (value) => Array.isArray(value)
    ? [...new Set(value.map((item) => String(item == null ? "" : item)).filter((item, index) => item || index === 0))]
    : [];
  const mainTypes = uniqueStrings(taxonomy.image_main_type_choices);
  const rawSubTypes = taxonomy.image_sub_type_choices;
  const semanticPairs = Array.isArray(taxonomy.semantic_pairs)
    ? taxonomy.semantic_pairs
    : [];
  const mappedSubTypes = {};
  if (rawSubTypes && typeof rawSubTypes === "object" && !Array.isArray(rawSubTypes)) {
    Object.entries(rawSubTypes).forEach(([key, values]) => {
      const choices = uniqueStrings(values).filter(Boolean);
      if (choices.length) mappedSubTypes[clean(key)] = choices;
    });
  }
  const selectableMainCount = Math.max(0, mainTypes.length - 1);
  const subTypeCount = Object.values(mappedSubTypes)
    .reduce((total, values) => total + values.length, 0);
  const pairMap = {};
  semanticPairs.forEach((pair) => {
    if (!pair || typeof pair !== "object") return;
    const mainType = clean(pair.main_type);
    const subType = clean(pair.sub_type);
    const sourceType = clean(pair.source_type);
    const scope = clean(pair.scope);
    if (!mainType || !subType || !sourceType) return;
    pairMap[`${mainType}\u0000${subType}`] = [sourceType, scope];
  });
  const pairKeys = Object.entries(mappedSubTypes)
    .flatMap(([mainType, values]) => values.map((subType) => `${mainType}\u0000${subType}`));
  const contractValid = (
    mainTypes[0] === "Select Image Main Type"
    && Number(taxonomy.main_type_count) === selectableMainCount
    && Number(taxonomy.sub_type_count) === subTypeCount
    && Number(taxonomy.pair_count) === pairKeys.length
    && Object.keys(pairMap).length === pairKeys.length
    && pairKeys.every((key) => Array.isArray(pairMap[key]))
  );
  if (!contractValid) taxonomy = {};
  else {
    IMAGE_MAIN_TYPES = mainTypes;
    IMAGE_SUB_TYPES = mappedSubTypes;
    IMAGE_TAXONOMY_WIRE_MAP = Object.freeze(pairMap);
    const rawLabels = taxonomy.labels;
    IMAGE_TAXONOMY_LABELS = rawLabels && typeof rawLabels === "object"
      ? {
          en: { ...(rawLabels.en && typeof rawLabels.en === "object" ? rawLabels.en : {}) },
          ko: { ...(rawLabels.ko && typeof rawLabels.ko === "object" ? rawLabels.ko : {}) },
        }
      : { en: {}, ko: {} };
  }

  // Palettes are display data within the same versioned Main/Sub contract.
  // A valid saved taxonomy may predate catalog additions. Keep its custom
  // names available while ensuring every current standard marker is offered.
  const actorColors = uniqueStrings(taxonomy.actor_color_pick_choices);
  const objectColors = uniqueStrings(taxonomy.object_color_pick_choices);
  if (actorColors.length) ACTOR_COLOR_PICK_CHOICES = [...new Set([
    ...DEFAULT_ACTOR_COLOR_PICK_CHOICES, ...actorColors,
  ])];
  if (objectColors.length) OBJECT_COLOR_PICK_CHOICES = [...new Set([
    ...DEFAULT_OBJECT_COLOR_PICK_CHOICES, ...objectColors,
  ])];
  COLOR_PICK_CHOICES = [...new Set([
    ...ACTOR_COLOR_PICK_CHOICES,
    ...OBJECT_COLOR_PICK_CHOICES,
  ])];

  return {
    schema: IMAGE_TAXONOMY_SCHEMA,
    version: IMAGE_TAXONOMY_VERSION,
    main_type_count: Math.max(0, IMAGE_MAIN_TYPES.length - 1),
    sub_type_count: Object.values(IMAGE_SUB_TYPES).reduce((sum, values) => sum + values.length, 0),
    pair_count: Object.keys(IMAGE_TAXONOMY_WIRE_MAP).length,
    image_main_type_choices: [...IMAGE_MAIN_TYPES],
    image_sub_type_choices: Object.fromEntries(
      Object.entries(IMAGE_SUB_TYPES).map(([key, values]) => [key, [...values]]),
    ),
    semantic_pairs: Object.entries(IMAGE_TAXONOMY_WIRE_MAP).map(([key, value]) => {
      const [mainType, subType] = key.split("\u0000");
      return { main_type: mainType, sub_type: subType, source_type: value[0], scope: value[1] };
    }),
    labels: {
      en: { ...IMAGE_TAXONOMY_LABELS.en },
      ko: { ...IMAGE_TAXONOMY_LABELS.ko },
    },
    actor_color_pick_choices: [...ACTOR_COLOR_PICK_CHOICES],
    object_color_pick_choices: [...OBJECT_COLOR_PICK_CHOICES],
  };
}

export function colorPickChoicesForImageTaxonomy(mainType, subType = "") {
  void mainType;
  void subType;
  return [...COLOR_PICK_CHOICES];
}

export function normalizeImageTaxonomy(item) {
  if (!item || typeof item !== "object") return ["Select Image Main Type", ""];
  const mainType = clean(item.image_main_type) || "Select Image Main Type";
  const subType = clean(item.image_sub_type);
  item.image_main_type = mainType;
  item.image_sub_type = subType;
  item.surface_2d = mainType === "Character" && item.surface_2d === true;
  const candidateMainType = clean(item.asset_image_main_type_candidate);
  const candidateSubType = clean(item.asset_image_sub_type_candidate);
  if (candidateMainType || candidateSubType) {
    const candidateWirePair = IMAGE_TAXONOMY_WIRE_MAP[`${candidateMainType}\u0000${candidateSubType}`] || null;
    item.asset_image_main_type_candidate = candidateMainType;
    item.asset_image_sub_type_candidate = candidateSubType;
    if (candidateWirePair) {
      item.asset_source_type_candidate = candidateWirePair[0];
      item.asset_scope_candidate = candidateWirePair[1];
    } else {
      item.asset_source_type_candidate = clean(item.asset_source_type_candidate);
      item.asset_scope_candidate = clean(item.asset_scope_candidate);
    }
  }
  const wirePair = IMAGE_TAXONOMY_WIRE_MAP[`${mainType}\u0000${subType}`] || null;
  if (wirePair) {
    const [sourceType, sourceScope] = wirePair;
    item.source_type = sourceType;
    item.scope = sourceScope;
  } else {
    // These are derived wire fields, not authored fields. An unmatched pair
    // must not leak metadata derived from an older Main/Sub selection.
    item.source_type = "Role Required / Select Source Type";
    item.scope = "";
  }
  item.owner = clean(item.owner);
  item.look_custom_instruction = clean(item.look_custom_instruction).slice(0, MAX_DESCRIPTION_CHARS);
  normalizeImageTargetAuthority(item);
  item.custom_source_type = clean(item.custom_source_type);
  item.color_picks = normalizeColorPicks(item.color_picks);
  return [mainType, subType];
}

export function hmbImageSubtypeAuthorityHint(item, state) {
  if (clean(item?.image_main_type) !== "Look Reference") return "";
  const hint = LOOK_REFERENCE_AUTHORITY_HINTS[clean(item?.image_sub_type)];
  if (!hint) return "";
  return uiLanguage(state) === "ko" ? hint.ko : hint.en;
}

function videoTaxonomyWirePair(mainType, subType) {
  return VIDEO_TAXONOMY_WIRE_MAP[`${clean(mainType)}\u0000${clean(subType)}`] || null;
}

export function normalizeVideoTaxonomy(item) {
  if (!item || typeof item !== "object") return ["Select Video Main Type", ""];
  const mainType = clean(item.video_main_type) || "Select Video Main Type";
  const subType = clean(item.video_sub_type);
  item.video_main_type = mainType;
  item.video_sub_type = subType;
  const wirePair = videoTaxonomyWirePair(mainType, subType);
  if (wirePair) {
    [item.source_type, item.control_role] = wirePair;
  } else {
    // Preserve Main/Sub/custom exactly, while clearing only stale derived wire
    // metadata when the authored pair has no current mapping.
    item.source_type = "Role Required / Select Video Type";
    item.control_role = "";
  }
  return [mainType, subType];
}

export function applyVideoRoleDefaultForSourceType(item) {
  if (!item || typeof item !== "object") return "";
  normalizeVideoTaxonomy(item);
  return item.video_sub_type;
}

export function primaryVideoTypeChoices(current) {
  return uniqueList([...VIDEO_MAIN_TYPES, clean(current)].filter(Boolean));
}

function normalizeColorPicks(value) {
  let raw = [];
  if (Array.isArray(value)) {
    raw = value.slice(0, MAX_COLOR_PICKS).map((item) => item && typeof item === "object" ? (item.color || item.value || item.name || "") : item);
  } else if (typeof value === "string") {
    raw = value.split(/[,+/]/).slice(0, MAX_COLOR_PICKS);
  }
  const out = raw.map((item) => {
    const color = clean(item);
    // The predefined palette is a convenience, not an authority boundary.
    // Preserve readable custom markers across every state round trip.
    return color;
  });
  if (!out.length) out.push("");
  return out.slice(0, MAX_COLOR_PICKS);
}

function normalizeBindingScopes(value, fallbackScope, count) {
  let raw = [];
  if (Array.isArray(value)) raw = value.slice(0, MAX_COLOR_PICKS);
  else if (typeof value === "string" && clean(value)) raw = [value];
  const fallback = clean(fallbackScope);
  const targetCount = Math.max(1, Math.min(MAX_COLOR_PICKS, Number(count) || raw.length || 1));
  if (!raw.length && fallback) raw = [fallback];
  const out = raw.slice(0, targetCount).map((item) => clean(item));
  while (out.length < targetCount) out.push("");
  return out.slice(0, MAX_COLOR_PICKS);
}


function normalizeParallelTextList(value, count, maxCount) {
  let raw = [];
  if (Array.isArray(value)) raw = value.slice(0, maxCount);
  else if (typeof value === "string" && clean(value)) raw = [value];
  const targetCount = Math.max(1, Math.min(maxCount, Number(count) || raw.length || 1));
  const out = raw.slice(0, targetCount).map((item) => clean(item));
  while (out.length < targetCount) out.push("");
  return out.slice(0, maxCount);
}

function normalizeBindingVideoSlots(value, fallback, count, videoCount) {
  let raw = [];
  if (Array.isArray(value)) raw = value.slice(0, MAX_COLOR_PICKS);
  else if (value != null && value !== "") raw = [value];
  const targetCount = Math.max(1, Math.min(MAX_COLOR_PICKS, Number(count) || raw.length || 1));
  const fallbackSlot = normalizeMarkerVideo(fallback, videoCount);
  const out = raw.slice(0, targetCount).map((item) => normalizeMarkerVideo(item, videoCount));
  while (out.length < targetCount) out.push(out.length ? out[out.length - 1] : fallbackSlot);
  return out.slice(0, MAX_COLOR_PICKS);
}

function imageBindingRowCount(item) {
  const source = item && typeof item === "object" ? item : {};
  const lengths = [
    Array.isArray(source.color_picks) ? source.color_picks.length : 0,
    Array.isArray(source.binding_scopes) ? source.binding_scopes.length : 0,
    Array.isArray(source.binding_custom_scopes) ? source.binding_custom_scopes.length : 0,
    Array.isArray(source.binding_video_slots) ? source.binding_video_slots.length : 0,
  ];
  return Math.max(1, Math.min(MAX_COLOR_PICKS, Math.max(...lengths)));
}

function videoSlotNumber(value, videoCount = MAX_VIDEOS) {
  const match = clean(value).match(/(?:@?video)?\s*(\d+)/i);
  return normalizeMarkerVideo(match ? match[1] : value, videoCount);
}

function frameBindingKey(videoSlot, colorPick) {
  return `@video${videoSlotNumber(videoSlot, MAX_VIDEOS)}::${clean(colorPick)}`;
}

export function normalizeFrameRanges(value) {
  const source = Array.isArray(value) ? value.slice(0, MAX_FRAME_RANGES_PER_BINDING) : [];
  return source.map((raw) => {
    if (!raw || typeof raw !== "object") return null;
    const start = normalizeFrameDomainEndpoint(raw.start);
    const end = normalizeFrameDomainEndpoint(raw.end);
    return start !== null && end !== null ? { start, end } : null;
  }).filter(Boolean);
}

// Only the Prompt image track combines inclusive frame intervals. The generic
// normalizer also reads literal drafts and video context, which must stay intact.
function mergePromptFrameTrack(ranges, selectedIndex) {
  if (ranges.length < 2 || ranges.some(r => r.start > r.end)) return { ranges, selectedIndex };
  const ordered = ranges.map(({start, end}, index) => ({
    start, end, index, selected: index === selectedIndex,
  })).sort((a, b) => a.start - b.start);
  const groups = [];
  for (const next of ordered) {
    const last = groups[groups.length - 1];
    if (!last || next.start > last.end) {
      groups.push(next);
      continue;
    }
    last.end = Math.max(last.end, next.end);
    last.index = Math.min(last.index, next.index);
    last.selected ||= next.selected;
  }
  if (groups.length === ranges.length) return { ranges, selectedIndex };
  // Keep independent ranges in authored order, even on a backwards drag.
  groups.sort((a, b) => a.index - b.index);
  return {
    ranges: groups.map(({start, end}) => ({start, end})),
    selectedIndex: groups.findIndex(group => group.selected),
  };
}

function normalizeFrameDomainEndpoint(value) {
  if (
    value === null
    || value === undefined
    || typeof value === "boolean"
    || !["number", "string"].includes(typeof value)
    || String(value).trim() === ""
  ) return null;
  const number = Number(value);
  if (
    !Number.isFinite(number)
    || number < MIN_MANUAL_FRAME_NUMBER
    || number > MAX_MANUAL_FRAME_NUMBER
  ) return null;
  const frame = Math.round(number);
  if (
    !Number.isSafeInteger(frame)
    || frame < MIN_MANUAL_FRAME_NUMBER
    || frame > MAX_MANUAL_FRAME_NUMBER
  ) return null;
  return frame;
}

export function normalizeFrameRangeBindings(value, legacyBinding = null) {
  const out = {};
  const candidates = [];
  if (legacyBinding && typeof legacyBinding === "object") candidates.push(["", legacyBinding]);
  if (value && typeof value === "object" && !Array.isArray(value)) {
    candidates.push(...Object.entries(value));
  }
  candidates.forEach(([rawKey, raw]) => {
    if (!raw || typeof raw !== "object") return;
    const keyParts = String(rawKey || "").split("::");
    const slot = videoSlotNumber(raw.video_slot || raw.video || keyParts[0], MAX_VIDEOS);
    const color = clean(raw.color_pick || raw.color || keyParts[1]);
    const key = frameBindingKey(slot, color);
    const previous = out[key] && typeof out[key] === "object" ? out[key] : {};
    const hasEnabled = Object.prototype.hasOwnProperty.call(raw, "enabled");
    const hasStart = Object.prototype.hasOwnProperty.call(raw, "start_frame")
      || Object.prototype.hasOwnProperty.call(raw, "manual_start_frame");
    const hasEnd = Object.prototype.hasOwnProperty.call(raw, "end_frame")
      || Object.prototype.hasOwnProperty.call(raw, "manual_end_frame");
    out[key] = {
      video_slot: `@video${slot}`,
      color_pick: color,
      enabled: hasEnabled
        ? Boolean(raw.enabled)
        : Object.prototype.hasOwnProperty.call(previous, "enabled")
          ? Boolean(previous.enabled)
          : true,
      origin: clean(raw.origin) || "manual",
      ...(Number.isInteger(raw.picker_binding_index)
          && raw.picker_binding_index >= 0 && raw.picker_binding_index < MAX_COLOR_PICKS
        ? { picker_binding_index: raw.picker_binding_index } : {}),
      ranges: normalizeFrameRanges(raw.ranges),
      start_frame: hasStart
        ? normalizeFrameDomainEndpoint(
          Object.prototype.hasOwnProperty.call(raw, "start_frame")
            ? raw.start_frame
            : raw.manual_start_frame,
        )
        : normalizeFrameDomainEndpoint(previous.start_frame),
      end_frame: hasEnd
        ? normalizeFrameDomainEndpoint(
          Object.prototype.hasOwnProperty.call(raw, "end_frame")
            ? raw.end_frame
            : raw.manual_end_frame,
        )
        : normalizeFrameDomainEndpoint(previous.end_frame),
    };
  });
  return out;
}

function defaultFrameRangeIntent() {
  return {
    version: FRAME_RANGE_INTENT_VERSION,
    enabled: false,
    start_frame: null,
    end_frame: null,
    ranges: [],
    selected_index: -1,
  };
}

function isManualLegacyFrameBinding(binding) {
  if (!binding || typeof binding !== "object") return false;
  return !["picker", "picker_auto", "picker-authored"].includes(
    clean(binding.origin).toLowerCase(),
  );
}

function legacyFrameBindingForIntent(item) {
  if (!item || typeof item !== "object") return null;
  const direct = Object.values(normalizeFrameRangeBindings({}, item.frame_range_binding))
    .find(isManualLegacyFrameBinding) || null;
  if (direct) return direct;

  const bindings = normalizeFrameRangeBindings(item.frame_range_bindings);
  const picks = normalizeColorPicks(item.color_picks);
  let colorIndex = Math.max(
    0,
    Math.min(picks.length - 1, Math.floor(Number(item.frame_range_color_index) || 0)),
  );
  if (!clean(picks[colorIndex])) {
    const firstNonEmpty = picks.findIndex((color) => clean(color));
    if (firstNonEmpty >= 0) colorIndex = firstNonEmpty;
  }
  const slots = normalizeBindingVideoSlots(
    item.binding_video_slots,
    item.marker_video,
    picks.length,
    MAX_VIDEOS,
  );
  const current = bindings[frameBindingKey(slots[colorIndex], clean(picks[colorIndex]))];
  if (isManualLegacyFrameBinding(current)) return current;
  return Object.values(bindings).find(isManualLegacyFrameBinding) || null;
}

export function normalizeFrameRangeIntent(value, legacyItem = null) {
  const canonical = value && typeof value === "object" && !Array.isArray(value)
    ? value
    : null;
  const legacy = canonical ? null : legacyFrameBindingForIntent(legacyItem);
  const source = canonical || legacy || {};
  const ranges = normalizeFrameRanges(source.ranges);
  let startFrame = normalizeFrameDomainEndpoint(source.start_frame);
  let endFrame = normalizeFrameDomainEndpoint(source.end_frame);
  const validRanges = ranges.filter((range) => range.start <= range.end);
  if (!canonical && validRanges.length) {
    if (startFrame === null) startFrame = Math.min(...validRanges.map((range) => range.start));
    if (endFrame === null) endFrame = Math.max(...validRanges.map((range) => range.end));
  }
  const enabled = canonical
    ? source.enabled === true
    : Boolean(
      legacyItem
      && Object.prototype.hasOwnProperty.call(legacyItem, "frame_range_enabled")
        ? legacyItem.frame_range_enabled
        : legacy && legacy.enabled,
    );
  const rawSelected = canonical
    ? source.selected_index
    : legacyItem && legacyItem.frame_range_selected_index;
  const parsedSelected = rawSelected === null
    || rawSelected === undefined
    || (typeof rawSelected === "string" && !rawSelected.trim())
    ? Number.NaN
    : Number(rawSelected);
  const truncatedSelected = Number.isFinite(parsedSelected) ? Math.trunc(parsedSelected) : -1;
  const selectedIndex = ranges.length && truncatedSelected >= 0
    ? Math.min(ranges.length - 1, truncatedSelected)
    : -1;
  return {
    version: FRAME_RANGE_INTENT_VERSION,
    enabled,
    start_frame: startFrame,
    end_frame: endFrame,
    ranges,
    selected_index: selectedIndex,
  };
}

function syncFrameRangeIntent(item) {
  if (!item || typeof item !== "object") return item;
  const intent = normalizeFrameRangeIntent(item.frame_range_intent, item);
  item.frame_range_intent = intent;
  return item;
}

function normalizeFrameMetadata(value) {
  const bySlot = new Map();
  (Array.isArray(value) ? value : []).forEach((raw) => {
    if (!raw || typeof raw !== "object") return;
    const slot = videoSlotNumber(raw.video_slot || raw.video, MAX_VIDEOS);
    const fps = Number(raw.fps || 0);
    const startFrame = Math.round(Number(raw.start_frame));
    const endFrame = Math.round(Number(raw.end_frame));
    const frameCount = Math.round(Number(raw.frame_count || 0));
    const resolution = raw.resolution && typeof raw.resolution === "object"
      ? raw.resolution
      : {};
    const width = Math.max(0, Math.round(Number(raw.width || resolution.width || 0)));
    const height = Math.max(0, Math.round(Number(raw.height || resolution.height || 0)));
    const rangeCount = endFrame >= startFrame ? endFrame - startFrame + 1 : 0;
    const conflict = Boolean(raw.conflict)
      || (frameCount > 0 && rangeCount > 0 && frameCount !== rangeCount);
    const structurallyValid = Number.isFinite(fps) && fps > 0
      && Number.isFinite(startFrame)
      && Number.isFinite(endFrame)
      && endFrame >= startFrame
      && Number.isFinite(frameCount)
      && frameCount > 0;
    const colors = Array.from(new Set(
      (Array.isArray(raw.available_color_picks) ? raw.available_color_picks : [])
        .map(clean)
        .filter(Boolean),
    ));
    bySlot.set(slot, {
      video_slot: `@video${slot}`,
      video_uid: clean(raw.video_uid || raw.source_uid),
      source_uid: clean(raw.video_uid || raw.source_uid),
      selection_order: Math.max(0, Math.floor(Number(raw.selection_order) || 0)),
      order_key: clean(raw.order_key || raw.video_uid || raw.source_uid),
      fps: Number.isFinite(fps) ? fps : 0,
      start_frame: Number.isFinite(startFrame) ? startFrame : 0,
      end_frame: Number.isFinite(endFrame) ? endFrame : -1,
      frame_count: Number.isFinite(frameCount) ? frameCount : 0,
      duration_seconds: Math.max(0, Number(raw.duration_seconds || 0)),
      timebase: clean(raw.timebase),
      width,
      height,
      resolution: { width, height },
      available_color_picks: colors,
      origin: clean(raw.origin),
      conflict,
      valid: raw.valid !== false && structurallyValid && !conflict,
      warnings: (
        (Array.isArray(raw.warnings) ? raw.warnings : []).map(clean).filter(Boolean).length
          ? (Array.isArray(raw.warnings) ? raw.warnings : []).map(clean).filter(Boolean)
          : conflict
            ? [`Frame count ${frameCount} does not match display range ${startFrame}–${endFrame} (${rangeCount} frames).`]
            : []
      ),
    });
  });
  return Array.from(bySlot.values()).sort((a, b) => videoSlotNumber(a.video_slot) - videoSlotNumber(b.video_slot));
}

function currentFrameRangeSelection(item) {
  const intent = normalizeFrameRangeIntent(item && item.frame_range_intent, item);
  return { intent };
}

function syncCurrentFrameRangeBinding(item) {
  if (!item || typeof item !== "object") return item;
  return syncFrameRangeIntent(item);
}

export function frameRangeUiStatus(state, item) {
  const korean = uiLanguage(state) === "ko";
  const selection = currentFrameRangeSelection(item || {});
  const intent = selection.intent;
  const manualStart = normalizeFrameDomainEndpoint(intent.start_frame);
  const manualEnd = normalizeFrameDomainEndpoint(intent.end_frame);
  const manualDomainComplete = manualStart !== null && manualEnd !== null && manualEnd >= manualStart;
  const manualDomainInvalid = manualStart !== null && manualEnd !== null && manualEnd < manualStart;
  const metadata = manualDomainComplete
    ? {
      fps: 0,
      start_frame: manualStart,
      end_frame: manualEnd,
      frame_count: manualEnd - manualStart + 1,
      duration_seconds: 0,
      timebase: "",
      origin: "manual",
      conflict: false,
      valid: true,
      warnings: [],
    }
    : null;
  let reason = manualDomainInvalid
    ? `Manual START ${manualStart} is after END ${manualEnd}.`
    : "";
  const canEnable = true;
  let ranges = intent.ranges;
  let status = intent.enabled
    ? (korean ? "범위 선택 (선택 사항)" : "SELECT RANGE · OPTIONAL")
    : (korean ? "전체 샷 · 범위 끔" : "FULL SHOT · RANGE OFF");
  if (intent.enabled && !metadata) {
    status = manualDomainInvalid
      ? (korean ? "범위 값 확인 (선택 사항)" : "CHECK OPTIONAL RANGE")
      : (korean ? "시작 / 끝 입력 (선택 사항)" : "SET START / END · OPTIONAL");
  }
  else if (intent.enabled && ranges.length) {
    const outside = ranges.some((range) => range.start < metadata.start_frame || range.end > metadata.end_frame || range.start > range.end);
    if (!outside) {
      // Project older overlapping saves as editable bars without changing the
      // source draft on read. The next track edit writes the merged selection.
      const merged = mergePromptFrameTrack(ranges, intent.selected_index);
      ranges = merged.ranges;
      intent.ranges = ranges;
      intent.selected_index = merged.selectedIndex;
    }
    status = outside
      ? (korean ? "선택 범위 무시됨" : "OPTIONAL RANGE IGNORED")
      : (korean ? `${ranges.length}개 범위` : `${ranges.length} RANGE${ranges.length === 1 ? "" : "S"}`);
    if (outside) reason = `Optional range is outside Frames ${metadata.start_frame}–${metadata.end_frame} and will be ignored.`;
  }
  return {
    ...selection,
    metadata,
    pickerMetadata: null,
    canEnable,
    reason,
    status,
    ranges,
    domainStart: manualStart,
    domainEnd: manualEnd,
    domainReadonly: false,
    domainComplete: Boolean(metadata),
    domainInvalid: manualDomainInvalid,
    suggestedDomain: null,
  };
}

function normalizeImageBindingFields(item, videoCount = MAX_VIDEOS) {
  if (!item || typeof item !== "object") return item;
  normalizeImageTaxonomy(item);
  const picks = normalizeColorPicks(item.color_picks);
  const rawScopes = item.binding_scopes;
  const count = imageBindingRowCount({ ...item, color_picks: picks });
  let scopes = normalizeBindingScopes(rawScopes, item.scope, count);
  while (picks.length < count) picks.push("");
  while (scopes.length < count) scopes.push("");
  const customScopes = normalizeParallelTextList(item.binding_custom_scopes, count, MAX_COLOR_PICKS);
  const legacySlots = normalizeBindingVideoSlots(item.binding_video_slots, item.marker_video || item.color_video || item.video_slot || 1, count, MAX_VIDEOS);
  item.color_picks = picks.slice(0, count);
  item.binding_scopes = scopes.slice(0, count);
  item.binding_custom_scopes = customScopes.slice(0, count);
  item.binding_video_slots = legacySlots.slice(0, count);
  item.marker_video = item.binding_video_slots[0];
  item.scope = clean(item.scope);
  item.frame_range_enabled = Boolean(item.frame_range_enabled);
  item.frame_range_color_index = Math.max(0, Math.min(
    count - 1,
    Math.floor(Number(item.frame_range_color_index) || 0),
  ));
  item.frame_range_bindings = normalizeFrameRangeBindings(item.frame_range_bindings, item.frame_range_binding);
  item.frame_range_selected_index = Number.isFinite(Number(item.frame_range_selected_index))
    ? Math.max(-1, Math.floor(Number(item.frame_range_selected_index)))
    : -1;
  item.frame_range_intent = normalizeFrameRangeIntent(item.frame_range_intent, item);
  syncCurrentFrameRangeBinding(item);
  return item;
}

function normalizeMarkerVideo(value, videoCount) {
  const max = Math.max(1, Math.min(MAX_VIDEOS, Number(videoCount) || 1));
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 1;
  return Math.max(1, Math.min(max, Math.round(parsed)));
}

function videoSlotCount(state) {
  const count = state && Array.isArray(state.videos) ? state.videos.length : 1;
  return Math.max(1, Math.min(MAX_VIDEOS, Number(count) || 1));
}

function activeVideoSlotChoices(state) {
  const videos = state && Array.isArray(state.videos) ? state.videos : [];
  const out = [];
  videos.forEach((item, index) => {
    const slot = String(Number(item && item.slot) || index + 1);
    if (isActiveVideo(item) && !out.includes(slot)) out.push(slot);
  });
  return out;
}

export function hmbImagePickerEnabled(state) {
  const videos = state && Array.isArray(state.videos) ? state.videos : [];
  return videos.some(isActiveVideo);
}

export function hmbImagePickerActionAvailability(state, item) {
  const enabled = hmbImagePickerEnabled(state);
  const pickCount = normalizeColorPicks(item && item.color_picks).length;
  return {
    enabled,
    canAdd: pickCount < MAX_COLOR_PICKS,
    canRemove: pickCount > 1,
  };
}

export function hmbPromptVideoBindingSlotSelection(state, current) {
  const choices = activeVideoSlotChoices(state);
  const savedValue = String(normalizeMarkerVideo(current, MAX_VIDEOS));
  const value = choices.includes(savedValue) ? savedValue : "";
  return {
    choices: value ? choices : ["", ...choices],
    value,
  };
}

function resetImagesBoundToInactiveVideos(images, videos) {
  // Inactive-slot bindings are dormant, not disposable. Keep their exact
  // address so they can resume if that independent source returns.
  (images || []).forEach((item) => {
    if (!item || typeof item !== "object") return;
    normalizeImageBindingFields(item, MAX_VIDEOS);
  });
  return { images, changed: false };
}

function normalizePickerSlotSuppressions(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const out = {};
  Object.entries(value).forEach(([rawSlot, rawPayloadId]) => {
    const slot = Number(rawSlot);
    const payloadId = clean(rawPayloadId);
    if (Number.isInteger(slot) && slot >= 1 && slot <= MAX_VIDEOS && payloadId) {
      out[String(slot)] = payloadId;
    }
  });
  return out;
}

export function hmbSuppressPickerVideoSlot(state, rawSlot) {
  if (!state || typeof state !== "object") return false;
  const slot = Number(rawSlot);
  if (!Number.isInteger(slot) || slot < 1 || slot > MAX_VIDEOS) return false;
  const picker = state.picker && typeof state.picker === "object" ? state.picker : {};
  const payloadId = clean(picker.run_id);
  if (!payloadId) return false;
  picker.slot_suppressions = normalizePickerSlotSuppressions(picker.slot_suppressions);
  picker.slot_suppressions[String(slot)] = payloadId;
  state.picker = picker;
  return true;
}

export function hmbReleasePickerVideoSlotSuppression(state, rawSlot) {
  if (!state || typeof state !== "object") return false;
  const slot = Number(rawSlot);
  if (!Number.isInteger(slot) || slot < 1 || slot > MAX_VIDEOS) return false;
  const picker = state.picker && typeof state.picker === "object" ? state.picker : {};
  const suppressions = normalizePickerSlotSuppressions(picker.slot_suppressions);
  const key = String(slot);
  if (!Object.prototype.hasOwnProperty.call(suppressions, key)) return false;
  delete suppressions[key];
  picker.slot_suppressions = suppressions;
  state.picker = picker;
  return true;
}

function normalizeAssetRegistration(value) {
  if (!value || typeof value !== "object" || !clean(value.image_name)) return null;
  const registration = {};
  for (const key of ["image_name", "image_main_type", "image_sub_type", "source_type",
    "custom_source_type", "scope_candidate"]) {
    registration[key] = clean(value[key]);
  }
  const colors = Array.isArray(value.color_pick_candidates) ? value.color_pick_candidates : [];
  registration.color_pick_candidates = [...new Set(colors.map(clean).filter(Boolean))];
  for (const axis of ["width", "height"]) {
    if (Number.isInteger(value[axis]) && value[axis] > 0) registration[axis] = value[axis];
  }
  return registration;
}

function normalizeImage(item, slot) {
  const out = defaultImage(slot);
  if (!item || typeof item !== "object") return hmbPromptCarrySourceIdentity(null, out, "image");
  out.label = clean(item.label || item.name_override || item.description);
  out.present = Boolean(item.present) || Boolean(out.label);
  out.asset_id = clean(item.asset_id);
  out.asset_path = clean(item.asset_path);
  out.asset_library_id = clean(item.asset_library_id);
  out.asset_source_uid = clean(item.asset_source_uid || item.source_uid);
  if (out.asset_source_uid) {
    const importedUid = clean(item.asset_import_source_uid);
    if (importedUid.startsWith("import:") && importedUid.length <= MAX_IDENTIFIER_CHARS
      && item.asset_verified === true && item.asset_source_kind === "project"
      && out.asset_library_id && out.asset_source_uid === `project:${out.asset_library_id}`) {
      out.asset_import_source_uid = importedUid;
    }
    const lastPath = clean(item.asset_last_source_path);
    if (lastPath) out.asset_last_source_path = lastPath.slice(0, 4096);
    if (item.asset_source_unavailable === true) out.asset_source_unavailable = true;
  }
  out.asset_project_uid = clean(item.asset_project_uid);
  out.asset_selection_order = Math.max(
    0,
    Math.floor(Number(item.asset_selection_order || item.selection_order) || 0),
  );
  out.asset_image_main_type_candidate = clean(item.asset_image_main_type_candidate);
  out.asset_image_sub_type_candidate = clean(item.asset_image_sub_type_candidate);
  out.asset_source_type_candidate = clean(item.asset_source_type_candidate);
  out.asset_scope_candidate = clean(item.asset_scope_candidate);
  out.asset_color_pick_candidates = Array.isArray(item.asset_color_pick_candidates)
    ? item.asset_color_pick_candidates.map(clean).filter(Boolean)
    : [];
  out.asset_default_target = clean(item.asset_default_target);
  out.asset_managed = Boolean(item.asset_managed);
  out.asset_source_kind = ["project", "user"].includes(clean(item.asset_source_kind).toLowerCase())
    ? clean(item.asset_source_kind).toLowerCase()
    : "";
  out.asset_verified = Boolean(item.asset_verified && out.asset_source_kind === "project");
  if (out.asset_verified && out.asset_managed) {
    const registration = normalizeAssetRegistration(item.asset_registration);
    if (registration) out.asset_registration = registration;
  }
  out.image_main_type = clean(item.image_main_type);
  out.image_sub_type = clean(item.image_sub_type);
  out.source_type = clean(item.source_type) || out.source_type;
  out.custom_source_type = clean(item.custom_source_type);
  out.look_custom_instruction = clean(item.look_custom_instruction).slice(0, MAX_DESCRIPTION_CHARS);
  out.surface_2d = item.surface_2d === true;
  out.scope = clean(item.scope);
  out.color_picks = normalizeColorPicks(item.color_picks || item.colorPick || item.color_pick || item.color || item.preview_color);
  const rawBindingScopes = item.binding_scopes;
  const rawCustomScopes = item.binding_custom_scopes || item.custom_scopes;
  const rawVideoSlots = item.binding_video_slots;
  const bindingCount = imageBindingRowCount({
    color_picks: out.color_picks,
    binding_scopes: rawBindingScopes,
    binding_custom_scopes: rawCustomScopes,
    binding_video_slots: rawVideoSlots,
  });
  while (out.color_picks.length < bindingCount) out.color_picks.push("");
  out.binding_custom_scopes = normalizeParallelTextList(rawCustomScopes, bindingCount, MAX_COLOR_PICKS);
  const legacyVideoSlots = normalizeBindingVideoSlots(rawVideoSlots, item.marker_video || item.color_video || item.video_slot || item.video_number || item.video_pick, bindingCount, MAX_VIDEOS);
  out.binding_video_slots = legacyVideoSlots;
  out.marker_video = legacyVideoSlots[0];
  out.owner = clean(item.owner);
  out.preview_marker = clean(item.preview_marker || item.target_marker || item.replacement_target);
  out.picker_auto_color = clean(item.picker_auto_color);
  out.picker_auto_video = Number(item.picker_auto_video) || 0;
  out.picker_auto_source = clean(item.picker_auto_source);
  out.frame_range_enabled = Boolean(item.frame_range_enabled);
  out.frame_range_color_index = Math.floor(Number(item.frame_range_color_index) || 0);
  out.frame_range_bindings = normalizeFrameRangeBindings(item.frame_range_bindings, item.frame_range_binding);
  out.frame_range_selected_index = Number.isFinite(Number(item.frame_range_selected_index))
    ? Math.floor(Number(item.frame_range_selected_index))
    : -1;
  out.frame_range_intent = normalizeFrameRangeIntent(
    Object.prototype.hasOwnProperty.call(item, "frame_range_intent")
      ? item.frame_range_intent
      : null,
    item,
  );
  out.manual = item.manual !== false;

  out.binding_scopes = normalizeBindingScopes(rawBindingScopes, out.scope, bindingCount);
  normalizeImageBindingFields(out, MAX_VIDEOS);
  return hmbPromptCarrySourceIdentity(item, out, "image");
}

function migrateVideo(item, slot) {
  const out = defaultVideo(slot);
  if (!item || typeof item !== "object") return hmbPromptCarrySourceIdentity(null, out, "video");
  out.video_uid = clean(item.video_uid || item.source_uid);
  out.source_uid = out.video_uid;
  out.selection_order = Math.max(
    0,
    Math.floor(Number(item.selection_order || item.video_selection_order) || 0),
  );
  out.order_key = clean(item.order_key) || out.video_uid;
  out.picker_managed = Boolean(item.picker_managed || out.video_uid);
  out.label = clean(item.label || item.name_override || item.description);
  out.present = Boolean(item.present) || Boolean(out.label);
  out.video_main_type = clean(item.video_main_type);
  out.video_sub_type = clean(item.video_sub_type);
  out.source_type = clean(item.source_type) || out.source_type;
  out.custom_source_type = clean(item.custom_source_type || item.custom_video_type);
  out.control_role = clean(item.control_role);
  out.custom_control_role = clean(item.custom_control_role || item.custom_video_role);
  out.keep_out = typeof item.keep_out === "string"
    ? item.keep_out.slice(0, MAX_KEEP_OUT_CHARS)
    : "";
  out.picker_auto_label = clean(item.picker_auto_label);
  out.picker_auto_video_main_type = clean(item.picker_auto_video_main_type);
  out.picker_auto_video_sub_type = clean(item.picker_auto_video_sub_type);
  if (item.picker_speaker_mask === true) out.picker_speaker_mask = true;
  out.picker_auto_depth = normalizePickerAutoDepth(item.picker_auto_depth);
  out.picker_auto_motion_guide = normalizePickerAutoMotionGuide(
    item.picker_auto_motion_guide,
  );
  out.picker_motion_guide_summary = normalizePickerMotionGuideSummary(
    item.picker_motion_guide_summary,
  );
  let companionKind = clean(item.picker_companion_kind).toLowerCase();
  if (!["depth", "motion_guide"].includes(companionKind)) {
    const mediaKind = clean(item.media_kind)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
    if (["maya_depth_playblast", "blender_depth_render"].includes(mediaKind)
      || Object.keys(out.picker_auto_depth).length) {
      companionKind = "depth";
    } else if (
      ["maya_motion_guide", "blender_motion_guide"].includes(mediaKind)
      || Object.keys(out.picker_auto_motion_guide).length
    ) {
      companionKind = "motion_guide";
    }
  }
  out.picker_companion_kind = ["depth", "motion_guide"].includes(companionKind)
    ? companionKind
    : "";
  out.picker_companion_source_slot = normalizePickerCompanionSourceSlot(item);
  out.picker_companion_source_uid = clean(
    item.picker_companion_source_uid
    || item.source_video_uid
    || item.companion_of_video_uid
    || item.companion_video_uid,
  );
  out.picker_companion_validated = Boolean(
    item.picker_companion_validated
    || Object.keys(out.picker_auto_depth).length
    || Object.keys(out.picker_auto_motion_guide).length,
  );
  out.manual = Boolean(item.manual) || slot === 1;

  normalizeVideoTaxonomy(out);
  return hmbPromptCarrySourceIdentity(item, out, "video");
}

function hasVideoMeaning(item) {
  if (!item) return false;
  return Boolean(item.present) || Boolean(clean(item.video_uid || item.source_uid)) || Boolean(clean(item.label)) || Boolean(clean(item.keep_out)) || Boolean(clean(item.control_role)) || Boolean(clean(item.custom_source_type)) || Boolean(clean(item.custom_control_role)) || clean(item.source_type) !== "Role Required / Select Video Type";
}

function hasImageMeaning(item) {
  if (!item) return false;
  return Boolean(
    item.present
    || clean(item.label)
    || clean(item.asset_id)
    || clean(item.asset_path)
    || clean(item.asset_source_uid)
    || clean(item.asset_library_id)
    || item.asset_managed
    || item.asset_verified
    || !["", "Role Required / Select Source Type"].includes(clean(item.source_type))
    || clean(item.custom_source_type)
    || clean(item.owner)
    || (item.binding_scopes || []).some((value) => clean(value))
    || (item.binding_custom_scopes || []).some((value) => clean(value))
    || (item.color_picks || []).some((value) => clean(value))
    || clean(item.preview_marker)
    || item.frame_range_enabled
  );
}

function normalizeRows(rows, kind, maxCount) {
  const source = Array.isArray(rows) ? rows.slice(0, maxCount) : [];
  const migrated = source.map((item, idx) => kind === "image" ? normalizeImage(item, idx + 1) : migrateVideo(item, idx + 1));
  if (!migrated.length) {
    if (kind === "image") migrated.push(defaultImage(1), defaultImage(2), defaultImage(3), defaultImage(4));
    else migrated.push(defaultVideo(1));
  }

  if (kind === "video") {
    let lastVisible = 0;
    migrated.forEach((item, idx) => {
      if (idx === 0 || item.manual || hasVideoMeaning(item)) lastVisible = idx;
    });
    const visibleCount = Math.max(1, Math.min(maxCount, lastVisible + 1));
    const out = [];
    for (let i = 1; i <= visibleCount; i += 1) {
      const row = migrateVideo(migrated[i - 1] || {}, i);
      row.slot = i;
      row.token = `@video${i}`;
      row.name = `VIDEO_${String(i).padStart(2, "0")}`;
      row.present = hasVideoMeaning(row);
      row.manual = row.manual || i === 1;
      out.push(row);
    }
    return out;
  }

  // Image rows are user-managed. New nodes start with four rows, X deletes any
  // selected row and promotes the following rows, and + adds rows up to
  // MAX_IMAGES. Field edits never create another image row automatically.
  const visibleCount = Math.max(1, Math.min(maxCount, migrated.length));
  const out = [];
  for (let i = 1; i <= visibleCount; i += 1) {
    const row = normalizeImage(migrated[i - 1] || {}, i);
    row.slot = i;
    row.token = `@image${i}`;
    row.name = `IMAGE_${String(i).padStart(2, "0")}`;
    row.present = hasImageMeaning(row);
    row.manual = true;
    out.push(row);
  }
  return out;
}

function normalizeDormantVideoRows(value, managed) {
  if (!Array.isArray(value)) return [];
  const rows = [];
  const seenUids = new Set();
  value.forEach((raw) => {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return;
    const row = migrateVideo(raw, rows.length + 1);
    const uid = clean(row.video_uid || row.source_uid);
    if (managed) {
      if (!uid || seenUids.has(uid)) return;
      seenUids.add(uid);
      row.video_uid = uid;
      row.source_uid = uid;
      row.picker_managed = true;
    } else {
      if (uid || row.picker_managed) return;
      row.picker_managed = false;
      row.selection_order = 0;
      row.order_key = "";
    }
    row.slot = 0;
    row.token = "";
    row.name = "";
    rows.push(row);
  });
  return rows;
}

function isActiveImage(item) {
  return !item.asset_source_unavailable && hasImageMeaning(item) && item.source_type !== "Ignore / Unused";
}

function isActiveImageForState(item, state) {
  const connectionOwned = Boolean(state?.image_asset?.enabled);
  return isActiveImage(item) && (!connectionOwned || Boolean(item?.asset_managed));
}

function normalizeDormantImageRows(value, assetRows = false) {
  if (!Array.isArray(value)) return [];
  const limit = assetRows ? MAX_IMAGES * 4 : MAX_IMAGES;
  return value.slice(0, limit).flatMap((raw, index) => {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
    const row = normalizeImage(raw, index + 1);
    row.manual = true;
    if (assetRows) {
      if (!clean(row.asset_source_uid || row.asset_library_id)) return [];
      row.asset_managed = true;
    } else {
      row.asset_managed = false;
      row.asset_verified = false;
      row.asset_source_kind = "";
      row.asset_selection_order = 0;
    }
    return [row];
  });
}

function isActiveVideo(item) {
  return hasVideoMeaning(item) && item.source_type !== "Ignore / Unused";
}

function normalizeUi(input) {
  const source = input && typeof input === "object" ? input : {};
  const compatible = clean(source.resize_mode) === HMB_RESIZE_MODE;
  const rawHeights = compatible && source.group_heights && typeof source.group_heights === "object" ? source.group_heights : {};
  const headerLayoutVersion = Math.max(0, Math.floor(Number(source.header_layout_version) || 0));
  const legacyDefaultLayout = compatible
    && headerLayoutVersion < HMB_HEADER_LAYOUT_VERSION
    && Math.round(Number(rawHeights.imageSources)) === HMB_LEGACY_IMAGE_SOURCES_DEFAULT_HEIGHT
    && Object.entries({imageText: 200, videoSources: 200, videoText: 150}).every(([key, legacyDefault]) => (
      rawHeights[key] == null
      || Math.round(Number(rawHeights[key])) === legacyDefault
    ));
  const group_heights = {};
  Object.keys(HMB_GROUP_MIN_HEIGHTS).forEach((key) => {
    const value = key === "imageSources" && legacyDefaultLayout
      ? 514
      : Number(rawHeights[key]);
    const minHeight = HMB_GROUP_MIN_HEIGHTS[key];
    if (Number.isFinite(value) && value >= minHeight && value <= HMB_GROUP_MAX_HEIGHT) {
      group_heights[key] = Math.round(value);
    }
  });

  const rawTextareaHeights = compatible && source.textarea_heights && typeof source.textarea_heights === "object" ? source.textarea_heights : {};
  const textarea_heights = {};
  Object.entries(rawTextareaHeights).forEach(([key, rawValue]) => {
    if (!/^video:(?:10|[1-9]):keep_out$/.test(clean(key))) return;
    const value = Number(rawValue);
    if (Number.isFinite(value) && value >= HMB_KEEP_OUT_MIN_HEIGHT && value <= HMB_KEEP_OUT_MAX_HEIGHT) {
      textarea_heights[key] = Math.round(value);
    }
  });

  return {
    group_heights,
    textarea_heights,
    resize_mode: HMB_RESIZE_MODE,
    header_layout_version: HMB_HEADER_LAYOUT_VERSION,
    language: "ko",
    // Keep the legacy save field round-trippable. Tabs always display the
    // active document, including documents saved with the old accordion shut.
    shot_editor_expanded: source.shot_editor_expanded !== false,
  };
}

function boundedClean(value, maxChars = MAX_IDENTIFIER_CHARS) {
  return clean(value).slice(0, Math.max(0, Number(maxChars) || 0));
}

function normalizeManualVideoContextFrameRanges(value) {
  const bounded = (Array.isArray(value) ? value : [])
    .slice(0, MAX_FRAME_RANGES_PER_BINDING)
    .flatMap((raw) => {
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
      const start = normalizeFrameDomainEndpoint(raw.start);
      const end = normalizeFrameDomainEndpoint(raw.end);
      return start === null || end === null ? [] : [{ start, end }];
    });
  return normalizeFrameRanges(bounded);
}

function normalizeManualVideoContextSelectedRange(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return -1;
  return Math.max(
    -1,
    Math.min(MAX_FRAME_RANGES_PER_BINDING - 1, Math.floor(parsed)),
  );
}

function manualVideoContextFrameBindingInput(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const out = {
    video_slot: boundedClean(value.video_slot || value.video),
    color_pick: boundedClean(value.color_pick || value.color),
    origin: boundedClean(value.origin) || "manual",
    ranges: normalizeManualVideoContextFrameRanges(value.ranges),
  };
  if (Object.prototype.hasOwnProperty.call(value, "enabled")) {
    out.enabled = Boolean(value.enabled);
  }
  if (
    Object.prototype.hasOwnProperty.call(value, "start_frame")
    || Object.prototype.hasOwnProperty.call(value, "manual_start_frame")
  ) {
    out.start_frame = normalizeFrameDomainEndpoint(
      Object.prototype.hasOwnProperty.call(value, "start_frame")
        ? value.start_frame
        : value.manual_start_frame,
    );
  }
  if (
    Object.prototype.hasOwnProperty.call(value, "end_frame")
    || Object.prototype.hasOwnProperty.call(value, "manual_end_frame")
  ) {
    out.end_frame = normalizeFrameDomainEndpoint(
      Object.prototype.hasOwnProperty.call(value, "end_frame")
        ? value.end_frame
        : value.manual_end_frame,
    );
  }
  return out;
}

function normalizeManualVideoContextFrameBindings(value, legacyBinding = null) {
  const limited = {};
  if (value && typeof value === "object" && !Array.isArray(value)) {
    let inspected = 0;
    for (const rawKey in value) {
      if (!Object.prototype.hasOwnProperty.call(value, rawKey)) continue;
      if (inspected >= MAX_COLOR_PICKS) break;
      inspected += 1;
      const binding = manualVideoContextFrameBindingInput(value[rawKey]);
      if (!binding) continue;
      limited[boundedClean(rawKey, (MAX_IDENTIFIER_CHARS * 2) + 32)] = binding;
    }
  }
  const normalized = normalizeFrameRangeBindings(
    limited,
    manualVideoContextFrameBindingInput(legacyBinding),
  );
  const out = {};
  for (const [key, binding] of Object.entries(normalized)) {
    if (Object.keys(out).length >= MAX_COLOR_PICKS) break;
    out[key] = {
      video_slot: boundedClean(binding.video_slot),
      color_pick: boundedClean(binding.color_pick),
      enabled: Boolean(binding.enabled),
      origin: boundedClean(binding.origin) || "manual",
      ranges: normalizeManualVideoContextFrameRanges(binding.ranges),
      start_frame: normalizeFrameDomainEndpoint(binding.start_frame),
      end_frame: normalizeFrameDomainEndpoint(binding.end_frame),
    };
  }
  return out;
}

function normalizeManualVideoContextImageFields(value, index) {
  const source = value && typeof value === "object" && !Array.isArray(value) ? value : {};
  const bindingCount = imageBindingRowCount(source);
  const colorPicks = normalizeColorPicks(source.color_picks)
    .map((item) => boundedClean(item));
  while (colorPicks.length < bindingCount) colorPicks.push("");
  const bindingScopes = normalizeBindingScopes(source.binding_scopes, "", bindingCount)
    .map((item) => boundedClean(item));
  const bindingCustomScopes = normalizeParallelTextList(
    source.binding_custom_scopes,
    bindingCount,
    MAX_COLOR_PICKS,
  ).map((item) => boundedClean(item));
  const bindingVideoSlots = normalizeBindingVideoSlots(
    source.binding_video_slots,
    source.marker_video,
    bindingCount,
    MAX_VIDEOS,
  );
  const boundedBindings = normalizeManualVideoContextFrameBindings(
    source.frame_range_bindings,
    source.frame_range_binding,
  );
  const normalizedItem = normalizeImage({
    image_main_type: boundedClean(source.image_main_type),
    image_sub_type: boundedClean(source.image_sub_type),
    surface_2d: source.surface_2d === true,
    custom_source_type: boundedClean(source.custom_source_type),
    look_custom_instruction: boundedClean(
      source.look_custom_instruction,
      MAX_DESCRIPTION_CHARS,
    ),
    color_picks: colorPicks,
    binding_scopes: bindingScopes,
    binding_custom_scopes: bindingCustomScopes,
    binding_video_slots: bindingVideoSlots,
    marker_video: normalizeMarkerVideo(source.marker_video, MAX_VIDEOS),
    preview_marker: boundedClean(source.preview_marker),
    picker_auto_video: Math.max(
      0,
      Math.min(MAX_VIDEOS, Math.floor(Number(source.picker_auto_video) || 0)),
    ),
    picker_auto_color: boundedClean(source.picker_auto_color),
    picker_auto_source: boundedClean(source.picker_auto_source),
    frame_range_enabled: Boolean(source.frame_range_enabled),
    frame_range_color_index: Math.max(
      0,
      Math.min(MAX_COLOR_PICKS - 1, Math.floor(Number(source.frame_range_color_index) || 0)),
    ),
    frame_range_bindings: boundedBindings,
    frame_range_binding: null,
    frame_range_selected_index: normalizeManualVideoContextSelectedRange(
      source.frame_range_selected_index,
    ),
  }, index + 1);
  const normalizedBindings = normalizeManualVideoContextFrameBindings(
    normalizedItem.frame_range_bindings,
  );
  const normalizedCurrentBinding = Object.values(
    normalizeManualVideoContextFrameBindings({}, normalizedItem.frame_range_binding),
  )[0] || null;
  const fields = {
    image_main_type: boundedClean(normalizedItem.image_main_type),
    image_sub_type: boundedClean(normalizedItem.image_sub_type),
    surface_2d: normalizedItem.surface_2d === true,
    custom_source_type: boundedClean(normalizedItem.custom_source_type),
    look_custom_instruction: boundedClean(
      normalizedItem.look_custom_instruction,
      MAX_DESCRIPTION_CHARS,
    ),
    color_picks: normalizedItem.color_picks.map((item) => boundedClean(item)).slice(0, MAX_COLOR_PICKS),
    binding_scopes: normalizedItem.binding_scopes.map((item) => boundedClean(item)).slice(0, MAX_COLOR_PICKS),
    binding_custom_scopes: normalizedItem.binding_custom_scopes.map((item) => boundedClean(item)).slice(0, MAX_COLOR_PICKS),
    binding_video_slots: normalizedItem.binding_video_slots.slice(0, MAX_COLOR_PICKS),
    marker_video: normalizeMarkerVideo(normalizedItem.marker_video, MAX_VIDEOS),
    preview_marker: boundedClean(normalizedItem.preview_marker),
    picker_auto_video: Math.max(
      0,
      Math.min(MAX_VIDEOS, Math.floor(Number(normalizedItem.picker_auto_video) || 0)),
    ),
    picker_auto_color: boundedClean(normalizedItem.picker_auto_color),
    picker_auto_source: boundedClean(normalizedItem.picker_auto_source),
    frame_range_enabled: Boolean(normalizedItem.frame_range_enabled),
    frame_range_color_index: Math.max(
      0,
      Math.min(MAX_COLOR_PICKS - 1, Math.floor(Number(normalizedItem.frame_range_color_index) || 0)),
    ),
    frame_range_bindings: normalizedBindings,
    frame_range_binding: normalizedCurrentBinding,
    frame_range_selected_index: normalizeManualVideoContextSelectedRange(
      normalizedItem.frame_range_selected_index,
    ),
  };
  return Object.fromEntries(
    MANUAL_VIDEO_CONTEXT_IMAGE_FIELDS.map((field) => [field, fields[field]]),
  );
}

function normalizeManualVideoContextSnapshot(value) {
  const source = value && typeof value === "object" && !Array.isArray(value) ? value : {};
  const textSource = source.text && typeof source.text === "object" && !Array.isArray(source.text)
    ? source.text
    : {};
  const text = Object.fromEntries(MANUAL_VIDEO_CONTEXT_TEXT_FIELDS.map((key) => [
    key,
    boundedClean(
      textSource[key],
      key === "VIDEO_VFX" ? MAX_VIDEO_VFX_CHARS : MAX_DESCRIPTION_CHARS,
    ),
  ]));
  const images = [];
  const rawImages = Array.isArray(source.images) ? source.images.slice(0, MAX_IMAGES) : [];
  rawImages.forEach((raw, fallbackIndex) => {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return;
    const parsedIndex = Number(raw.index);
    const index = Number.isInteger(parsedIndex)
      ? Math.max(0, Math.min(MAX_IMAGES - 1, parsedIndex))
      : fallbackIndex;
    images.push({
      identity: boundedClean(raw.identity) || `slot:${index + 1}`,
      index,
      fields: normalizeManualVideoContextImageFields(raw.fields, index),
    });
  });
  const textareaHeights = normalizeUi({
    resize_mode: HMB_RESIZE_MODE,
    textarea_heights: source.textarea_heights && typeof source.textarea_heights === "object"
      ? source.textarea_heights
      : {},
  }).textarea_heights;
  return { text, images, textarea_heights: textareaHeights };
}

function normalizeManualVideoContext(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  if (
    value.version !== MANUAL_VIDEO_CONTEXT_VERSION
    || !value.before
    || typeof value.before !== "object"
    || Array.isArray(value.before)
    || !value.after
    || typeof value.after !== "object"
    || Array.isArray(value.after)
  ) return {};
  return {
    version: MANUAL_VIDEO_CONTEXT_VERSION,
    before: normalizeManualVideoContextSnapshot(value.before),
    after: normalizeManualVideoContextSnapshot(value.after),
  };
}

function hmbTextareaKey(kind, indexOrKey, field) {
  return `${String(kind || "text")}:${String(indexOrKey || "0")}:${String(field || "value")}`;
}

function hmbIsKeepOutTextareaKey(key) {
  return /^video:(?:10|[1-9]):keep_out$/.test(clean(key));
}

function hmbTextareaHeight(state, key) {
  if (!hmbIsKeepOutTextareaKey(key)) return null;
  const source = state && state.ui && state.ui.textarea_heights ? state.ui.textarea_heights : {};
  const stored = Number(source[key]);
  const value = Number.isFinite(stored) ? stored : HMB_KEEP_OUT_DEFAULT_HEIGHT;
  return Math.max(HMB_KEEP_OUT_MIN_HEIGHT, Math.min(HMB_KEEP_OUT_MAX_HEIGHT, Math.round(value)));
}

function hmbTextareaHeightStyle(state, key) {
  const height = hmbTextareaHeight(state, key);
  if (!Number.isFinite(height)) return "";
  return `style="height:${height}px;min-height:${height}px;max-height:${height}px"`;
}

function hmbTextareaAttrs(state, key) {
  return `data-textarea-key="${escapeHtml(key)}" ${hmbTextareaHeightStyle(state, key)}`;
}

function groupHeightStyle(state, key) {
  const heights = state && state.ui && state.ui.group_heights ? state.ui.group_heights : {};
  const stored = Number(heights[key]);
  const fallback = Number(HMB_GROUP_DEFAULT_HEIGHTS[key]);
  const value = Number.isFinite(stored) ? stored : fallback;
  const minHeight = HMB_GROUP_MIN_HEIGHTS[key] || 120;
  const height = Math.max(minHeight, Math.min(HMB_GROUP_MAX_HEIGHT, Math.round(value || minHeight)));
  return `style="flex:0 0 ${height}px;flex-basis:${height}px;min-height:${minHeight}px"`;
}

function migrateText(input) {
  const textInput = input && typeof input === "object" ? input : {};
  return Object.fromEntries(TEXT_FIELDS.map(([key]) => [key, verbatimText(textInput[key])]));
}

function normalizeShotSelection(value) {
  const source = value && typeof value === "object" ? value : {};
  const shotUuid = clean(source.shot_uuid).slice(0, 128);
  const channelUuid = clean(source.channel_uuid).slice(0, 128);
  const bound = Boolean(shotUuid && channelUuid);
  const number = bound
    ? Math.max(1, Math.min(MAX_SHOTS, Math.floor(Number(source.number) || 1)))
    : 1;
  return {
    shot_uuid: bound ? shotUuid : "",
    channel_uuid: bound ? channelUuid : "",
    name: bound ? (clean(source.name).slice(0, 128) || `Shot ${number}`) : "Only",
    number,
    selected_source_uids: bound ? uniqueList(
      Array.isArray(source.selected_source_uids)
        ? source.selected_source_uids.map(clean).filter(Boolean)
        : [],
    ).slice(0, MAX_SHOT_IMAGES) : [],
  };
}

function normalizeShotCatalog(value) {
  const source = Array.isArray(value) ? value : [];
  const result = [];
  const uuids = new Set();
  const numbers = new Set();
  source.forEach((raw) => {
    if (!raw || typeof raw !== "object" || result.length >= MAX_SHOTS) return;
    const shot = normalizeShotSelection(raw);
    if (!shot.shot_uuid || uuids.has(shot.shot_uuid) || numbers.has(shot.number)) return;
    uuids.add(shot.shot_uuid);
    numbers.add(shot.number);
    result.push(shot);
  });
  return result.sort((left, right) => left.number - right.number || left.shot_uuid.localeCompare(right.shot_uuid));
}

function normalizeShotRouting(value) {
  const source = value && typeof value === "object" ? value : {};
  const result = {
    publisher_instance_uuid: clean(source.publisher_instance_uuid),
    channel_uuid: clean(source.channel_uuid),
    generation: normalizeSourceSyncRevision(source.generation),
    metadata_sha256: clean(source.metadata_sha256),
    media_sha256: clean(source.media_sha256),
    media_count: Math.max(0, Math.floor(Number(source.media_count) || 0)),
    media_order_sha256: clean(source.media_order_sha256),
  };
  return Object.values(result).some(Boolean) ? result : {};
}

function normalizeShotCatalogRouting(value) {
  const source = value && typeof value === "object" ? value : {};
  const result = {
    publisher_instance_uuid: clean(source.publisher_instance_uuid),
    channel_uuid: clean(source.channel_uuid),
    generation: normalizeSourceSyncRevision(source.generation),
    metadata_sha256: clean(source.metadata_sha256),
  };
  return Object.values(result).some(Boolean) ? result : {};
}

export function hmbApplyRemoteShotCatalog(state, detail) {
  if (!state || typeof state !== "object" || !detail || typeof detail !== "object") {
    return { changed: false, state };
  }
  if (
    detail.schema !== "hmb-shot-routing-ui-catalog"
    || detail.version !== 1
    || detail.publisher_kind !== "image_asset"
  ) return { changed: false, state };
  const detailKeys = Object.keys(detail).sort().join(",");
  if (detailKeys !== [
    "channel_uuid",
    "generation",
    "publisher_instance_uuid",
    "publisher_kind",
    "schema",
    "shots",
    "version",
  ].sort().join(",")) return { changed: false, state };
  const channelUuid = clean(detail.channel_uuid);
  const publisherUuid = clean(detail.publisher_instance_uuid);
  if (
    !channelUuid
    || channelUuid.length > 128
    || !publisherUuid
    || publisherUuid.length > 128
    || !Array.isArray(detail.shots)
  ) {
    return { changed: false, state };
  }
  if (
    !Number.isSafeInteger(detail.generation)
    || detail.generation < 0
    || detail.shots.length < 1
    || detail.shots.length > MAX_SHOTS
    || detail.shots.some((item) => (
      !item
      || typeof item !== "object"
      || Object.keys(item).sort().join(",") !== ["name", "number", "revision", "shot_uuid"].join(",")
      || !clean(item.shot_uuid)
      || !clean(item.name)
      || clean(item.name).length > 128
      || !Number.isSafeInteger(item.number)
      || item.number < 1
      || item.number > MAX_SHOTS
      || !Number.isSafeInteger(item.revision)
      || item.revision < 0
    ))
  ) return { changed: false, state };
  const detailShotUuids = detail.shots.map((item) => clean(item.shot_uuid));
  const detailShotNumbers = detail.shots.map((item) => item.number);
  if (
    new Set(detailShotUuids).size !== detailShotUuids.length
    || new Set(detailShotNumbers).size !== detailShotNumbers.length
  ) return { changed: false, state };
  const currentShot = normalizeShotSelection(state.shot);
  const currentRouting = normalizeShotCatalogRouting(
    state?.image_asset?.shot_catalog_routing,
  );
  // Window events are process-global and carry no flow identity. They may
  // refresh an already backend-verified subscription, but they must never
  // create durable Shot identity for a blank Prompt. The Python graph helper
  // performs same-flow publisher discovery and adopts Shot 1 authoritatively.
  if (
    !currentShot.channel_uuid
    || !currentShot.shot_uuid
    || !currentRouting.publisher_instance_uuid
  ) return { changed: false, state };
  if (currentShot.channel_uuid !== channelUuid) {
    return { changed: false, state };
  }
  if (currentRouting.publisher_instance_uuid !== publisherUuid) {
    return { changed: false, state };
  }
  if (detail.generation !== currentRouting.generation) {
    return { changed: false, state };
  }
  const previousCatalog = normalizeShotCatalog(state?.image_asset?.shot_catalog);
  const publishedIdentity = detail.shots.map((item) => (
    `${clean(item.shot_uuid)}\u0000${item.number}\u0000${clean(item.name)}`
  ));
  const verifiedIdentity = previousCatalog.map((item) => (
    `${item.shot_uuid}\u0000${item.number}\u0000${item.name}`
  ));
  if (JSON.stringify(publishedIdentity) !== JSON.stringify(verifiedIdentity)) {
    return { changed: false, state };
  }
  // The browser catalog is discovery/paint notification only. Backend props
  // already contain the same-flow validated catalog and remain the sole
  // durable authority, so this event never emits another state transaction.
  return { changed: false, state };
}

export function normalizeState(input) {
  const imageTaxonomy = applyImageTaxonomy(input || {});
  const videos = normalizeRows(input && input.videos, "video", MAX_VIDEOS);

  const imageReset = resetImagesBoundToInactiveVideos(normalizeRows(input && input.images, "image", MAX_IMAGES), videos);
  const images = hmbReconcileImageTargetContract(imageReset.images);
  const imageAssetConnected = Boolean(input?.image_asset?.enabled);
  const activeImageCount = images.filter(
    (item) => isActiveImage(item) && (!imageAssetConnected || Boolean(item?.asset_managed)),
  ).length;
  const activeVideoCount = videos.filter(isActiveVideo).length;
  const textInput = input && typeof input.text === "object" ? input.text : {};
  const text = migrateText(textInput);
  const generated = input?.analysis_generated_text;
  const generatedText = Object.fromEntries(TEXT_FIELDS
    .map(([key]) => [key, generated?.[key]])
    .filter(([, value]) => typeof value === "string" && value.length > 0 && value.length <= 20000));
  const pickerInput = input && typeof input.picker === "object" ? input.picker : {};
  const pickerMarkers = Array.isArray(pickerInput.markers) ? pickerInput.markers.filter((item) => item && typeof item === "object") : [];
  const picker = {
    enabled: Boolean(pickerInput.enabled),
    awaiting_data: Boolean(pickerInput.awaiting_data),
    run_id: clean(pickerInput.run_id),
    selection_id: clean(pickerInput.selection_id),
    selected_video_count: Math.max(
      0,
      Math.min(MAX_VIDEOS, Math.floor(Number(pickerInput.selected_video_count) || 0)),
    ),
    ordered_video_uids: uniqueList(
      (Array.isArray(pickerInput.ordered_video_uids)
        ? pickerInput.ordered_video_uids
        : [])
        .map(clean)
        .filter(Boolean),
    ).slice(0, MAX_VIDEOS),
    order_managed: Boolean(pickerInput.order_managed),
    dormant_video_rows: normalizeDormantVideoRows(
      pickerInput.dormant_video_rows,
      true,
    ),
    dormant_manual_rows: normalizeDormantVideoRows(
      pickerInput.dormant_manual_rows,
      false,
    ),
    manual_video_context: normalizeManualVideoContext(pickerInput.manual_video_context),
    slot_suppressions: normalizePickerSlotSuppressions(pickerInput.slot_suppressions),
    scene: clean(pickerInput.scene),
    video_path: clean(pickerInput.video_path),
    camera: clean(pickerInput.camera),
    markers: pickerMarkers,
    frame_metadata: normalizeFrameMetadata(pickerInput.frame_metadata),
    contract_errors: (Array.isArray(pickerInput.contract_errors)
      ? pickerInput.contract_errors
      : []).map(clean).filter(Boolean),
    matched_images: Number(pickerInput.matched_images) || 0,
    shot_catalog: normalizeShotCatalog(pickerInput.shot_catalog),
    shot_routing: normalizeShotRouting(pickerInput.shot_routing),
  };
  const imageAssetInput = input && typeof input.image_asset === "object"
    ? input.image_asset
    : {};
  const imageAsset = {
    enabled: Boolean(imageAssetInput.enabled),
    project_id: clean(imageAssetInput.project_id),
    project_uid: clean(imageAssetInput.project_uid),
    project_root: clean(imageAssetInput.project_root),
    selection_id: clean(imageAssetInput.selection_id),
    selected_assets: Math.max(0, Math.floor(Number(imageAssetInput.selected_assets) || 0)),
    verified_assets: Math.max(0, Math.floor(Number(imageAssetInput.verified_assets) || 0)),
    imported_images: Math.max(0, Math.floor(Number(imageAssetInput.imported_images) || 0)),
    ordered_source_uids: uniqueList(
      Array.isArray(imageAssetInput.ordered_source_uids)
        ? imageAssetInput.ordered_source_uids
        : [],
    ).slice(0, MAX_IMAGES),
    order_managed: Boolean(imageAssetInput.order_managed),
    dormant_manual_rows: normalizeDormantImageRows(
      imageAssetInput.dormant_manual_rows,
      false,
    ),
    dormant_asset_rows: normalizeDormantImageRows(
      imageAssetInput.dormant_asset_rows,
      true,
    ),
    shot_catalog: normalizeShotCatalog(imageAssetInput.shot_catalog),
    shot_catalog_routing: normalizeShotCatalogRouting(
      imageAssetInput.shot_catalog_routing,
    ),
    shot_routing: normalizeShotRouting(imageAssetInput.shot_routing),
  };
  return {
    schema: "prompt-library-state",
    mode: "prompt_only_role_dashboard",
    ...(normalizeManualRebindNotice(input?.manual_rebind) ? {manual_rebind:normalizeManualRebindNotice(input.manual_rebind)} : {}),
    multi_shot_enabled: input?.multi_shot_enabled === true,
    ...(Array.isArray(input?.image_link_notices) && input.image_link_notices.length ? {
      image_link_notices: input.image_link_notices.filter(item => typeof item?.uid === "string" && item.uid)
        .slice(-MAX_IMAGES).map(item => ({uid: clean(item.uid).slice(0, 512),
          label: clean(item.label).slice(0, 256), path: clean(item.path).slice(0, 4096)})),
    } : {}),
    shot_documents: hmbNormalizePromptShotDocuments(input?.shot_documents),
    source_sync_revision: normalizeSourceSyncRevision(input?.source_sync_revision),
    [UI_EDIT_REVISION_KEY]: normalizeUiEditRevision(input?.[UI_EDIT_REVISION_KEY]),
    image_taxonomy: imageTaxonomy,
    shot: normalizeShotSelection(input && input.shot),
    images,
    videos,
    text,
    ...(Object.keys(generatedText).length ? { analysis_generated_text: generatedText } : {}),
    sound_sources: normalizePromptSoundSources(input?.sound_sources),
    speaker_sources: hmbNormalizeSoundSpeakerSources(input?.speaker_sources),
    sound_overlays: hmbNormalizePromptSoundOverlays(input?.sound_overlays),
    sound_direction: verbatimText(input?.sound_direction).slice(0, HMB_SOUND_PROMPT_CHARS),
    ...(typeof input?.sound_prompt === "string" ? {sound_prompt: input.sound_prompt.slice(0, HMB_SOUND_PROMPT_CHARS)} : {}),
    sound_connection: input?.sound_connection && typeof input.sound_connection === "object"
      ? Object.fromEntries(["enabled", "project_id", "revision", "error"].filter(key => key in input.sound_connection).map(key => [key, input.sound_connection[key]])) : {},
    source_intent_fallbacks: normalizeSourceIntentFallbacks(
      input && input.source_intent_fallbacks,
    ),
    ui: normalizeUi(input && input.ui),
    picker,
    image_asset: imageAsset,
    status: {
      active_images: activeImageCount,
      active_videos: activeVideoCount,
      visible_image_slots: images.length,
      visible_video_slots: videos.length,
      max_images: MAX_IMAGES,
      max_videos: MAX_VIDEOS,
    },
  };
}

function normalizeManualRebindNotice(value) {
  if (!value || value.required !== true || !/^[0-9a-f]{64}$/.test(String(value.expected_source_digest || ""))) return null;
  const result = {required:true,source_node_name:clean(value.source_node_name).slice(0,256),
    expected_source_digest:value.expected_source_digest,message:clean(value.message).slice(0,512)};
  if (value.confirmation && typeof value.confirmation === "object") result.confirmation = {
    channel_uuid:clean(value.confirmation.channel_uuid).slice(0,128),shot_uuid:clean(value.confirmation.shot_uuid).slice(0,128)};
  return result;
}

export function hmbPromptDocumentKey(shot) {
  const selected = normalizeShotSelection(shot);
  return selected.channel_uuid && selected.shot_uuid
    ? `${selected.channel_uuid}/${selected.shot_uuid}` : "__unbound__";
}

function hmbNormalizePromptShotDocuments(value) {
  const result = Object.create(null);
  if (!value || typeof value !== "object" || Array.isArray(value)) return result;
  for (const [key, document] of Object.entries(value)) {
    if (key.length > 300 || key.includes("\u0000") || (key !== "__unbound__" && key.split("/").length !== 2)) continue;
    if (typeof document === "string" && document) result[key] = document;
    else if (document && typeof document === "object" && !Array.isArray(document)) {
      const { shot_documents: _nested, ...body } = document;
      result[key] = JSON.stringify(body);
    }
  }
  return result;
}

// Normalized authoring documents are prepared once per received source state.
// Paging only changes which prepared document is presented; it must not run
// taxonomy/range migration again. This is runtime-only and never persisted.
const HMB_PROMPT_PREPARED_DOCUMENTS = new WeakMap();

function hmbPreparedPromptDocuments(state) {
  let prepared = HMB_PROMPT_PREPARED_DOCUMENTS.get(state);
  if (!prepared) {
    prepared = new Map();
    HMB_PROMPT_PREPARED_DOCUMENTS.set(state, prepared);
  }
  return prepared;
}

export function hmbStorePromptShotDocument(state) {
  if (state?.multi_shot_enabled !== true) return state;
  const { shot_documents: documentsValue, disabled: _disabled, manual_rebind: _manualRebind, ...body } = state;
  const documents = hmbNormalizePromptShotDocuments(documentsValue);
  const key = hmbPromptDocumentKey(state.shot);
  documents[key] = JSON.stringify(body);
  state.shot_documents = documents;
  hmbPreparedPromptDocuments(state).set(key, { value: documents[key], body });
  return state;
}

export function hmbSwitchPromptShot(state, shotUuid) {
  const selected = hmbPromptVerifiedShotCatalog(state).find((item) => item.shot_uuid === clean(shotUuid));
  if (!selected) return false;
  if (state.multi_shot_enabled !== true) { state.shot = selected; return true; }
  const currentKey = hmbPromptDocumentKey(state.shot);
  const key = hmbPromptDocumentKey(selected);
  if (key === currentKey) { state.shot = selected; return true; }
  hmbStorePromptShotDocument(state);
  const documents = state.shot_documents;
  const prepared = hmbPreparedPromptDocuments(state);
  const cached = prepared.get(key);
  let saved = null;
  if (!cached || cached.value !== documents[key]) {
    try { if (documents[key]) saved = JSON.parse(documents[key]); } catch (_error) {}
  }
  if (!saved && currentKey === "__unbound__" && Object.keys(documents).length === 1) saved = state;
  const target = cached && cached.value === documents[key]
    ? { ...cached.body }
    : normalizeState(saved || defaultState());
  prepared.set(key, { value: documents[key], body: target });
  target.multi_shot_enabled = true;
  target.shot_documents = documents;
  target.shot = selected;
  target.source_sync_revision = state.source_sync_revision;
  target[UI_EDIT_REVISION_KEY] = state[UI_EDIT_REVISION_KEY];
  target.disabled = state.disabled;
  for (const [owner, fields] of [["image_asset", ["shot_catalog", "shot_catalog_routing"]], ["picker", ["shot_catalog"]]]) {
    for (const field of fields) target[owner][field] = state[owner]?.[field];
  }
  Object.keys(state).forEach((field) => delete state[field]);
  Object.assign(state, target);
  return true;
}

function emit(props, state, container = null) {
  return hmbEmitLocalPromptState(container, props, state);
}

export function hmbEmitPromptState(container, props, state) {
  return emit(props, state, container);
}

function hmbClearImmediateStateCommit(container) {
  if (!container) return false;
  const timer = container.__hmbPromptLibraryCommitTimer;
  try { if (timer) clearTimeout(timer); } catch (_e) {}
  try { container.__hmbPromptLibraryCommitTimer = null; } catch (_e) {}
  delete container.__hmbPromptLibraryCommitDraft;
  try { delete container.__hmbPromptLibraryCommitIsReconciliation; } catch (_e) {}
  const pending = Boolean(container.__hmbPromptLibraryCommitPending);
  try { container.__hmbPromptLibraryCommitPending = false; } catch (_e) {}
  return pending;
}

const hmbPromptLastAuthoredPublication = new WeakMap();

export function hmbScheduleImmediateStateCommit(container, props, state, publicationOptions = null) {
  if (!container) return;
  delete container.__hmbPromptNavigationOnlyState;
  // Any newly edited draft supersedes an exact-payload transport retry that
  // may still be waiting from the preceding publication.
  hmbInvalidatePromptPublication(container);
  hmbCaptureTextEditingState(container);
  const active = typeof document !== "undefined" ? document.activeElement : null;
  if (!publicationOptions?.reconcileOnly && active && container.contains?.(active)) {
    hmbRememberPromptDirtyTextControl(container, active, state);
  }
  const reconciliation = publicationOptions?.reconcileOnly === true;
  // A new keystroke replaces the pending payload, not its dispatch deadline.
  // Backend-only reconciliation can yield to a newly authored draft.
  if (!reconciliation && container.__hmbPromptLibraryCommitIsReconciliation) {
    hmbClearImmediateStateCommit(container);
  }
  container.__hmbPromptLibraryCommitDraft = { props, state, publicationOptions };
  container.__hmbPromptLibraryCommitPending = true;
  container.__hmbPromptLibraryCommitIsReconciliation = reconciliation;
  if (container.__hmbPromptLibraryCommitTimer != null || hmbShouldDeferPromptTextCommit(container)) return;
  const timer = setTimeout(() => {
    if (container.__hmbPromptLibraryCommitTimer !== timer) return;
    container.__hmbPromptLibraryCommitTimer = null;
    // compositionend schedules the completed text. Focus alone never blocks it.
    if (hmbShouldDeferPromptTextCommit(container)) return;
    // A text timer can beat the two-frame Picker update. Merge while the
    // dirty controls still identify the draft and respect a replacement timer.
    if (hmbFlushPromptSourcePropsApply(container)
      && (!container.__hmbPromptLibraryCommitPending || container.__hmbPromptLibraryCommitTimer != null)) return;
    const draft = container.__hmbPromptLibraryCommitDraft;
    hmbClearImmediateStateCommit(container);
    hmbCaptureUiBeforeStateEmit(container, draft.state);
    // Register the exact local value before calling the host. A synchronous
    // props echo can then be consumed without replacing the focused control.
    hmbEmitLocalPromptState(container, draft.props, draft.state, null, draft.publicationOptions);
  }, reconciliation ? 260 : Math.max(0, 16 - (
    performance.now() - (hmbPromptLastAuthoredPublication.get(container) ?? -Infinity)
  )));
  container.__hmbPromptLibraryCommitTimer = timer;
}

export function hmbFlushImmediateStateCommit(container, props, state) {
  const textInput = container?.__hmbPromptLibraryCommitDraft?.publicationOptions?.textInput;
  if (!hmbClearImmediateStateCommit(container)) return false;
  hmbCaptureUiBeforeStateEmit(container, state);
  hmbEmitLocalPromptState(container, props, state, null, textInput ? {textInput} : null);
  return true;
}

// Select and Range controls already own their live DOM value. Publishing in
// the same browser task blocks that first paint and lets every rapid change
// create another retained-mode echo. Keep only the newest state and publish it
// after two paint opportunities; a subsequent direct publication cancels this
// batch and carries the same in-memory state immediately.
export function hmbClearPromptInteractionCommit(container) {
  if (!container) return false;
  const job = container.__hmbPromptLibraryInteractionCommit;
  if (!job) return false;
  job.cancelled = true;
  if (job.fallbackTimer != null) clearTimeout(job.fallbackTimer);
  try { delete container.__hmbPromptLibraryInteractionCommit; } catch (_error) {
    container.__hmbPromptLibraryInteractionCommit = null;
  }
  return true;
}

export function hmbSchedulePromptInteractionCommit(
  container,
  props,
  state,
  onFinalFailure = null,
) {
  if (!container) {
    hmbEmitLocalPromptState(container, props, state, onFinalFailure);
    return true;
  }
  hmbClearImmediateStateCommit(container);
  hmbInvalidatePromptPublication(container);
  // The owned pending job is the live draft for revision arbitration. Avoid
  // normalizing/serializing every intermediate dropdown or drag value here;
  // canonicalization belongs to the eventual publication (or an incoming echo).
  const pending = container.__hmbPromptLibraryInteractionCommit;
  if (pending && !pending.cancelled) {
    pending.props = props;
    pending.state = state;
    // One burst is one transaction. Keep the first rollback boundary while
    // replacing only the pending payload with the newest visible order.
    if (!pending.onFinalFailure && typeof onFinalFailure === "function") {
      pending.onFinalFailure = onFinalFailure;
    }
    if (pending.fallbackTimer != null) return false;
    // A later interaction may supersede an IME-deferred text timer. Rearm
    // this batch without dropping the original rollback boundary.
    onFinalFailure = pending.onFinalFailure;
  }
  const job = {
    cancelled: false,
    props,
    state,
    onFinalFailure,
    // A pure Shot switch is already painted in the navigation frame. A
    // second queued switch or an edit must keep the normal coalescing path.
    navigationPaint: container.__hmbPromptShotSwitchInProgress && container.__hmbPromptNavigationOnlyState === state,
    phase: 0,
    fallbackTimer: null,
  };
  container.__hmbPromptLibraryInteractionCommit = job;
  const publish = () => {
    if (
      job.cancelled
      || container.__hmbPromptLibraryInteractionCommit !== job
    ) return;
    if (job.fallbackTimer != null) clearTimeout(job.fallbackTimer);
    job.fallbackTimer = null;
    // The live draft also contains any text entered since the gesture.
    // Leave the job attached so compositionend/blur can publish the final
    // value with its rollback, even when both RAF and the fallback ran.
    if (hmbShouldDeferPromptTextCommit(container)
      || (container.__hmbPromptLibraryCommitDraft && !container.__hmbPromptLibraryCommitIsReconciliation)) return;
    delete container.__hmbPromptLibraryInteractionCommit;
    hmbCaptureUiBeforeStateEmit(container, job.state);
    hmbEmitLocalPromptState(
      container,
      job.props,
      job.state,
      job.onFinalFailure,
    );
  };
  const afterFirstPaint = () => {
    if (
      job.cancelled
      || container.__hmbPromptLibraryInteractionCommit !== job
    ) return;
    job.phase = 1;
    if (job.navigationPaint && container.__hmbPromptNavigationOnlyState === job.state) publish();
    else hmbPromptLifecycleFrame(container, publish);
  };
  // A cold GPU can block the next frame for several hundred milliseconds.
  // Save the already attached Shot after one frame interval even then. If an
  // edit or a newer selection took ownership, retain the normal batching delay.
  const publishNavigation = () => {
    if (job.cancelled || container.__hmbPromptLibraryInteractionCommit !== job) return;
    if (job.navigationPaint && container.__hmbPromptNavigationOnlyState === job.state) publish();
    else job.fallbackTimer = setTimeout(publish, 120 - HMB_PROMPT_NAVIGATION_FRAME_MS);
  };
  job.fallbackTimer = job.navigationPaint
    ? setTimeout(publishNavigation, HMB_PROMPT_NAVIGATION_FRAME_MS)
    : setTimeout(publish, 120);
  hmbPromptLifecycleFrame(container, afterFirstPaint);
  return true;
}

export function hmbFlushPromptInteractionCommit(container) {
  if (!container || hmbShouldDeferPromptTextCommit(container)) return false;
  const job = container.__hmbPromptLibraryInteractionCommit;
  if (!job || job.cancelled) return false;
  if (job.fallbackTimer != null) clearTimeout(job.fallbackTimer);
  delete container.__hmbPromptLibraryInteractionCommit;
  job.cancelled = true;
  hmbCaptureUiBeforeStateEmit(container, job.state);
  hmbEmitLocalPromptState(
    container,
    job.props,
    job.state,
    job.onFinalFailure,
  );
  return true;
}

// Native node/flow Run controls live outside this widget. Drain only this
// widget's pending draft during capture, before the host's click/shortcut
// handler. Never consume the gesture or publish an unfinished IME composition.
export function hmbInstallPromptExternalCommitBoundary(container, getContext, flushNavigation) {
  const ownerDocument = container?.ownerDocument;
  if (!ownerDocument?.addEventListener) return () => {};
  const flush = (event) => {
    if (event?.isComposing || hmbShouldDeferPromptTextCommit(container)) return;
    const shortcut = event?.type === "keydown"
      && event.key === "Enter" && (event.ctrlKey || event.metaKey);
    const outsideClick = event?.type === "click" && !container.contains?.(event.target);
    if (!shortcut && !outsideClick) return;
    flushNavigation?.(event);
    // A merged draft already contains the pending Range/role edit.
    // Direct publication retains the interaction rollback and cancels its timer.
    if (container.__hmbPromptLibraryCommitPending) {
      const context = getContext();
      hmbFlushImmediateStateCommit(container, context.props, context.state);
    } else hmbFlushPromptInteractionCommit(container);
  };
  ownerDocument.addEventListener("click", flush, true);
  ownerDocument.addEventListener("keydown", flush, true);
  return () => {
    ownerDocument.removeEventListener("click", flush, true);
    ownerDocument.removeEventListener("keydown", flush, true);
  };
}

function hmbPromptSerializedRevisionHint(value, key) {
  if (value && typeof value === "object") {
    return key === UI_EDIT_REVISION_KEY
      ? normalizeUiEditRevision(value[key])
      : normalizeSourceSyncRevision(value[key]);
  }
  if (typeof value !== "string" || !value) return 0;
  const escapedKey = String(key).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = value.match(new RegExp(`"${escapedKey}"\\s*:\\s*(\\d+)`));
  return key === UI_EDIT_REVISION_KEY
    ? normalizeUiEditRevision(match ? match[1] : 0)
    : normalizeSourceSyncRevision(match ? match[1] : 0);
}

export function hmbShouldDeferPromptSourceProps(container, nextProps, state) {
  if (!container || !nextProps) return false;
  if (Boolean(nextProps.disabled) !== Boolean(state?.disabled)) return false;
  if (
    container.__hmbPromptLibraryCommitPending && !container.__hmbPromptLibraryCommitIsReconciliation
    || container.__hmbPromptLibraryCompositionActive
    || container.__hmbPromptLibraryDirtyText instanceof Map
    || (
      container.__hmbPromptLibraryInteractionCommit
      && !container.__hmbPromptLibraryInteractionCommit.cancelled
    )
  ) return false;
  const incomingSourceRevision = hmbPromptSerializedRevisionHint(
    nextProps.value,
    "source_sync_revision",
  );
  const currentSourceRevision = Math.max(
    normalizeSourceSyncRevision(state?.source_sync_revision),
    normalizeSourceSyncRevision(container.__hmbPromptCurrentSourceSyncRevision),
  );
  return incomingSourceRevision > currentSourceRevision
    || hmbPromptPublisherChanged(container.__hmbPromptCurrentShotCatalogRouting, hmbPromptPropsRouting(nextProps.value));
}

export function hmbClearPromptSourcePropsApply(container) {
  if (!container) return false;
  const job = container.__hmbPromptLibrarySourcePropsApply;
  if (!job) return false;
  job.cancelled = true;
  try { delete container.__hmbPromptLibrarySourcePropsApply; } catch (_error) {
    container.__hmbPromptLibrarySourcePropsApply = null;
  }
  return true;
}

function hmbFlushPromptSourcePropsApply(container) {
  const incoming = container?.__hmbPromptLibrarySourcePropsApply;
  if (!incoming || incoming.cancelled) return false;
  hmbClearPromptSourcePropsApply(container);
  incoming.applyNow(hmbPendingPromptProps(incoming));
  return true;
}

function hmbPromptPropsRouting(value) {
  if (typeof value !== "string") return value?.image_asset?.shot_catalog_routing;
  // Canonical catalog routing contains only scalar fields. Avoid parsing all
  // image rows and archived Shot documents in the source widget's input task.
  const key = '"shot_catalog_routing"';
  const index = value.lastIndexOf(key);
  if (index < 0) return null;
  const routing = /^\s*:\s*(\{[^{}]*\})/.exec(value.slice(index + key.length, index + key.length + 1024));
  try { return routing ? JSON.parse(routing[1]) : null; } catch { return null; }
}

function hmbPromptPublisherChanged(previous, incoming) {
  return Boolean(previous?.channel_uuid && previous.publisher_instance_uuid
    && incoming?.channel_uuid && incoming.publisher_instance_uuid
    && (previous.channel_uuid !== incoming.channel_uuid
      || previous.publisher_instance_uuid !== incoming.publisher_instance_uuid));
}

function hmbCoalescePromptProps(job, nextProps, currentRouting) {
  const previous = job.nextProps.value;
  const incoming = nextProps.value;
  const priorRouting = hmbPromptPropsRouting(previous);
  const nextRouting = hmbPromptPropsRouting(incoming);
  if (hmbPromptPublisherChanged(priorRouting, nextRouting)) {
    // A late echo from the workflow being replaced owns neither the incoming
    // workflow's source nor its callback.
    if (!hmbPromptPublisherChanged(currentRouting, priorRouting)
      || hmbPromptPublisherChanged(currentRouting, nextRouting)) {
      job.nextProps = nextProps;
      job.uiValue = undefined;
    }
    return;
  }
  // Apply catalog ordering before source/UI clocks. A stale or contradictory
  // echo can otherwise evict the only verified selection before its first paint.
  const priorIsStale = hmbPromptShotCatalogRoutingIsStale(currentRouting, priorRouting);
  if (hmbPromptShotCatalogRoutingIsStale(currentRouting, nextRouting)
    || (!priorIsStale && hmbPromptShotCatalogRoutingIsStale(priorRouting, nextRouting))) {
    job.nextProps = { ...nextProps, value: previous };
    return;
  }
  if (priorIsStale || hmbPromptShotCatalogRoutingIsStale(nextRouting, priorRouting)) {
    job.nextProps = nextProps;
    job.uiValue = undefined;
    return;
  }
  // The first body for a source revision owns its rows even before paint,
  // just as it does after paint. A newer UI edit is merged independently below.
  const newestSource = hmbPromptSerializedRevisionHint(previous, "source_sync_revision")
    >= hmbPromptSerializedRevisionHint(incoming, "source_sync_revision") ? previous : incoming;
  const priorUi = job.uiValue ?? previous;
  const priorUiRevision = hmbPromptSerializedRevisionHint(priorUi, UI_EDIT_REVISION_KEY);
  const incomingUiRevision = hmbPromptSerializedRevisionHint(incoming, UI_EDIT_REVISION_KEY);
  const sourceUiRevision = newestSource === incoming ? incomingUiRevision
    : hmbPromptSerializedRevisionHint(previous, UI_EDIT_REVISION_KEY);
  job.uiValue = undefined;
  if (Math.max(priorUiRevision, incomingUiRevision) > sourceUiRevision) {
    job.uiValue = priorUiRevision > incomingUiRevision ? priorUi : incoming;
  }
  // The host's last envelope owns the current callback and disabled flag.
  job.nextProps = newestSource === incoming ? nextProps : { ...nextProps, value: newestSource };
}

function hmbPendingPromptProps(job) {
  if (!job.uiValue) return job.nextProps;
  // A new source order and an independent, newer author edit can arrive in
  // opposite orders. Reuse the normal revision merge after the paint boundary.
  const source = parseValue(job.nextProps.value);
  const ui = parseValue(job.uiValue);
  const sourceRouting = source.image_asset.shot_catalog_routing;
  const uiRouting = ui.image_asset.shot_catalog_routing;
  if (sourceRouting.channel_uuid !== uiRouting.channel_uuid
    || sourceRouting.publisher_instance_uuid !== uiRouting.publisher_instance_uuid
    || hmbPromptShotCatalogRoutingIsStale(sourceRouting, uiRouting)) return job.nextProps;
  const value = hmbMergePromptRevisionAxes(source, ui);
  return { ...job.nextProps, value: typeof job.nextProps.value === "string" ? JSON.stringify(value) : value };
}

// Upstream Picker/ImageAsset generations are authoritative, but their full
// Prompt projection must not sit inside the source widget's pointer/drop task.
// Retain only the newest props generation, allow one browser paint, then apply
// it on the following frame. This keeps the external full-state contract while
// removing Prompt normalization/rendering from the user's drag critical path.
export function hmbSchedulePromptSourcePropsApply(
  container,
  nextProps,
  applyNow,
) {
  if (!container || typeof applyNow !== "function") return false;
  const schedule = container.__hmbPromptLibraryScheduleFrame;
  if (typeof schedule !== "function") {
    applyNow(nextProps || {});
    return false;
  }
  const pending = container.__hmbPromptLibrarySourcePropsApply;
  if (pending && !pending.cancelled) {
    hmbCoalescePromptProps(pending, nextProps || {}, container.__hmbPromptCurrentShotCatalogRouting);
    pending.applyNow = applyNow;
    return false;
  }
  const job = {
    cancelled: false,
    phase: 0,
    nextProps: nextProps || {},
    applyNow,
  };
  container.__hmbPromptLibrarySourcePropsApply = job;
  const advance = () => {
    if (
      job.cancelled
      || container.__hmbPromptLibrarySourcePropsApply !== job
    ) return;
    if (job.phase === 0) {
      job.phase = 1;
      schedule(advance);
      return;
    }
    delete container.__hmbPromptLibrarySourcePropsApply;
    job.applyNow(hmbPendingPromptProps(job));
  };
  schedule(advance);
  return true;
}

export function hmbPreparePromptDirectPropsApply(container, nextProps, applyNow) {
  if (!container) return false;
  const pending = container.__hmbPromptLibrarySourcePropsApply;
  if (!pending || pending.cancelled) return false;
  const pendingSourceRevision = hmbPromptSerializedRevisionHint(
    pending.nextProps?.value,
    "source_sync_revision",
  );
  const directSourceRevision = hmbPromptSerializedRevisionHint(
    nextProps?.value,
    "source_sync_revision",
  );
  const publisherChanged = hmbPromptPublisherChanged(
    hmbPromptPropsRouting(pending.nextProps?.value), hmbPromptPropsRouting(nextProps?.value),
  );
  if (publisherChanged || directSourceRevision >= pendingSourceRevision) {
    // The direct payload already owns an equal/newer source generation.
    // Cancel the delayed owner so it cannot repaint an older envelope later.
    hmbClearPromptSourcePropsApply(container);
    if (applyNow) {
      hmbCoalescePromptProps(pending, nextProps, container.__hmbPromptCurrentShotCatalogRouting);
      applyNow(hmbPendingPromptProps(pending));
    }
    return true;
  }
  // A local echo/disabled update may need immediate handling while a newer
  // Picker generation is waiting for its paint boundary. Keep the newer source
  // value, but refresh callbacks and disabled state from the direct envelope so
  // its later apply cannot restore stale widget props.
  pending.nextProps = {
    ...(pending.nextProps || {}),
    ...(nextProps || {}),
    value: pending.nextProps?.value,
  };
  return false;
}

function hmbIsEditableTextControl(element) {
  if (!element || typeof element.matches !== "function") return false;
  return element.matches('textarea, input:not([type]), input[type="text"], input[type="search"]');
}


export function hmbShouldDeferPromptTextCommit(container) {
  return Boolean(container && container.__hmbPromptLibraryCompositionActive);
}

export function hmbReleasePromptCompositionLatch(container) {
  if (!container) return false;
  const wasActive = Boolean(container.__hmbPromptLibraryCompositionActive);
  try { container.__hmbPromptLibraryCompositionActive = false; } catch (_e) {}
  return wasActive;
}

function hmbTextControlIdentity(element) {
  if (!hmbIsEditableTextControl(element)) return "";
  const soundField = element.getAttribute("data-sound-field");
  if (soundField) return `sound:${element.getAttribute("data-sound-instance") || ""}:${soundField}`;
  const textKey = element.getAttribute("data-text-key");
  if (textKey) return `text:${textKey}`;
  const row = element.closest(".source-row");
  const kind = row ? (row.getAttribute("data-kind") || "") : "";
  const index = row ? (row.getAttribute("data-index") || "") : "";
  const arrayField = element.getAttribute("data-custom-array") || "";
  const arrayIndex = element.getAttribute("data-custom-index") || "";
  const field = element.getAttribute("data-field") || "";
  const frameDomain = element.getAttribute("data-frame-domain-number") || "";
  if (kind || field || arrayField || frameDomain) {
    return `row:${kind}:${index}:${field}:${arrayField}:${arrayIndex}:domain:${frameDomain}`;
  }
  return "";
}

function hmbPromptSourceDirtyKey(item, kind) {
  if (!item || typeof item !== "object") return "";
  if (kind === "image") {
    const sourceUid = clean(item.asset_source_uid);
    if (sourceUid) return `asset-source:${sourceUid}`;
    const libraryId = clean(item.asset_library_id);
    if (libraryId) return `asset-library:${libraryId}`;
    return "";
  }
  const sourceUid = clean(item.video_uid || item.source_uid);
  return sourceUid ? `video-source:${sourceUid}` : "";
}

function hmbPromptSourceAuthority(item, kind) {
  if (!item || typeof item !== "object") return "unknown";
  if (hmbPromptSourceDirtyKey(item, kind)) return "managed";
  if (kind === "image" && (item.asset_managed || item.asset_verified)) return "managed";
  if (kind === "video" && item.picker_managed) return "managed";
  return "manual";
}

function hmbPromptDirtyTextEntries(container) {
  const dirty = container && container.__hmbPromptLibraryDirtyText;
  return dirty instanceof Map ? [...dirty.values()] : [];
}

function hmbClearPromptDirtyText(container) {
  if (!container) return;
  try { delete container.__hmbPromptLibraryDirtyText; } catch (_e) {}
}

export function hmbRememberPromptDirtyTextControl(container, element, state) {
  if (!container || !hmbIsEditableTextControl(element)) return false;
  const textKey = clean(element.getAttribute?.("data-text-key"));
  let entry = null;
  const soundField = clean(element.getAttribute?.("data-sound-field"));
  if (soundField) {
    entry = { kind: "sound", instance: clean(element.getAttribute?.("data-sound-instance")),
      field: soundField, value: String(element.value ?? "") };
  } else if (textKey) {
    entry = {
      kind: "text",
      key: textKey,
      value: String(element.value ?? ""),
    };
  } else {
    const row = element.closest?.(".source-row");
    const sourceKind = clean(row?.getAttribute?.("data-kind"));
    const index = Number(row?.getAttribute?.("data-index"));
    const rows = sourceKind === "image"
      ? state?.images
      : sourceKind === "video"
        ? state?.videos
        : null;
    const source = Array.isArray(rows) && Number.isInteger(index) ? rows[index] : null;
    const field = clean(element.getAttribute?.("data-field"));
    const arrayField = clean(element.getAttribute?.("data-custom-array"));
    const frameDomain = clean(element.getAttribute?.("data-frame-domain-number"));
    if (source && sourceKind === "image" && ["start", "end"].includes(frameDomain)) {
      const sourceAuthority = hmbPromptSourceAuthority(source, sourceKind);
      const manualIndex = sourceAuthority === "manual"
        ? rows.slice(0, index + 1).filter((item) => (
            hmbPromptSourceAuthority(item, sourceKind) === "manual"
          )).length - 1
        : -1;
      entry = {
        kind: "frame-domain",
        sourceKind,
        sourceKey: hmbPromptSourceDirtyKey(source, sourceKind),
        sourceAuthority,
        manualIndex,
        index,
        slot: Math.max(1, Number(source.slot) || index + 1),
        field: frameDomain,
        value: String(element.value ?? ""),
      };
    } else if (source && (field || arrayField)) {
      const sourceAuthority = hmbPromptSourceAuthority(source, sourceKind);
      const manualIndex = sourceAuthority === "manual"
        ? rows.slice(0, index + 1).filter((item) => (
            hmbPromptSourceAuthority(item, sourceKind) === "manual"
          )).length - 1
        : -1;
      entry = {
        kind: "source",
        sourceKind,
        sourceKey: hmbPromptSourceDirtyKey(source, sourceKind),
        sourceAuthority,
        manualIndex,
        index,
        slot: Math.max(1, Number(source.slot) || index + 1),
        field,
        arrayField,
        arrayIndex: Math.max(0, Number(element.getAttribute?.("data-custom-index")) || 0),
        replicateArray: false,
        value: String(element.value ?? ""),
      };
    }
  }
  if (!entry) return false;
  if(state?.multi_shot_enabled){
    entry.documentKey=hmbPromptDocumentKey(state.shot);
    entry.documentShot=normalizeShotSelection(state.shot);
  }
  const dirty = container.__hmbPromptLibraryDirtyText instanceof Map
    ? container.__hmbPromptLibraryDirtyText
    : new Map();
  const identity = entry.kind === "text"
    ? `text:${entry.key}`
    : entry.kind === "sound" ? `sound:${entry.instance}:${entry.field}`
    : [
        "source",
        entry.sourceKind,
        entry.sourceKey || `slot:${entry.slot}:index:${entry.index}`,
        entry.kind,
        entry.field,
        entry.arrayField,
        entry.arrayIndex,
      ].join(":");
  dirty.set(entry.documentKey ? `${entry.documentKey}|${identity}` : identity, entry);
  container.__hmbPromptLibraryDirtyText = dirty;
  return true;
}

function hmbFindPromptDirtySource(state, entry) {
  const rows = entry?.sourceKind === "image" ? state?.images : state?.videos;
  if (!Array.isArray(rows)) return null;
  const authority = clean(entry.sourceAuthority)
    || (entry.sourceKey ? "managed" : "manual");
  if (authority === "managed") {
    if (!entry.sourceKey) return null;
    const active = rows.find((item) => (
      hmbPromptSourceDirtyKey(item, entry.sourceKind) === entry.sourceKey
    ));
    if (active) return active;
    const dormant = entry.sourceKind === "image"
      ? state?.image_asset?.dormant_asset_rows
      : state?.picker?.dormant_video_rows;
    return (Array.isArray(dormant) ? dormant : []).find((item) => (
      hmbPromptSourceDirtyKey(item, entry.sourceKind) === entry.sourceKey
    )) || null;
  }
  if (authority !== "manual") return null;
  const slot = Math.max(1, Number(entry.slot) || Number(entry.index) + 1);
  const sameAuthority = (item) => (
    hmbPromptSourceAuthority(item, entry.sourceKind) === "manual"
  );
  const activeBySlot = rows.find((item) => (
    Number(item?.slot) === slot && sameAuthority(item)
  ));
  if (activeBySlot) return activeBySlot;
  const activeByIndex = rows[Math.max(0, Number(entry.index) || 0)];
  if (sameAuthority(activeByIndex)) return activeByIndex;
  const dormant = entry.sourceKind === "image"
    ? state?.image_asset?.dormant_manual_rows
    : state?.picker?.dormant_manual_rows;
  if (!Array.isArray(dormant)) return null;
  const manualIndex = Math.max(0, Number(entry.manualIndex) || 0);
  const dormantBySlot = entry.sourceKind === "image"
    ? dormant.find((item) => Number(item?.slot) === slot && sameAuthority(item))
    : null;
  if (dormantBySlot) return dormantBySlot;
  const dormantByIndex = dormant[manualIndex];
  return sameAuthority(dormantByIndex) ? dormantByIndex : null;
}

export function hmbMergePromptDirtyTextState(authoritativeValue, dirtyEntries) {
  const next = normalizeState(authoritativeValue);
  const entries = dirtyEntries instanceof Map
    ? [...dirtyEntries.values()]
    : Array.isArray(dirtyEntries)
      ? dirtyEntries
      : [];
  entries.forEach((entry) => {
    if (!entry || typeof entry !== "object") return;
    if(next.multi_shot_enabled && entry.documentKey && entry.documentKey!==hmbPromptDocumentKey(next.shot)){
      // A source restore can change the visible UUID during an unfinished edit.
      // Preserve that draft in its original authoring document, never another
      // Shot that happens to share text keys or the same asset UID.
      let archived=null;
      try{archived=JSON.parse(next.shot_documents[entry.documentKey]||"null");}catch(_error){}
      if(!archived || typeof archived!=="object")archived={...defaultState(),multi_shot_enabled:true,shot:entry.documentShot};
      const restored=hmbMergePromptDirtyTextState(archived,[{...entry,documentKey:""}]);
      const {shot_documents:_nested,disabled:_disabled,...body}=restored;
      next.shot_documents[entry.documentKey]=JSON.stringify(body);
      return;
    }
    const value = String(entry.value ?? "");
    if (entry.kind === "sound") {
      hmbSetPromptSoundField(next, entry.instance, entry.field, value, true);
      return;
    }
    if (entry.kind === "text") {
      const key = clean(entry.key);
      if (key && next.text && Object.prototype.hasOwnProperty.call(next.text, key)) {
        next.text[key] = value;
      }
      return;
    }
    if (entry.kind === "frame-domain") {
      const source = hmbFindPromptDirtySource(next, entry);
      if (!source) return;
      const intent = normalizeFrameRangeIntent(source.frame_range_intent, source);
      source.frame_range_intent = normalizeFrameRangeIntent({
        ...intent,
        [entry.field === "start" ? "start_frame" : "end_frame"]:
          normalizeFrameDomainEndpoint(value),
      });
      return;
    }
    if (entry.kind !== "source") return;
    const source = hmbFindPromptDirtySource(next, entry);
    if (!source) return;
    const arrayField = clean(entry.arrayField);
    if (arrayField) {
      if (!Array.isArray(source[arrayField])) return;
      if (entry.replicateArray) {
        source[arrayField] = source[arrayField].map(() => value);
      } else {
        const index = Math.max(0, Number(entry.arrayIndex) || 0);
        if (index < source[arrayField].length) source[arrayField][index] = value;
      }
      return;
    }
    const field = clean(entry.field);
    if (!field || !Object.prototype.hasOwnProperty.call(source, field)) return;
    source[field] = value;
    if (field === "label" && entry.sourceKind === "video") {
      source.picker_auto_label = "";
    }
  });
  return normalizeState(next);
}

function hmbCaptureTextEditingState(container) {
  if (!container) return;
  const active = typeof document !== "undefined" ? document.activeElement : null;
  if (!active || !container.contains(active) || !hmbIsEditableTextControl(active)) {
    hmbClearTextEditingState(container);
    return;
  }
  const key = hmbTextControlIdentity(active);
  if (!key) return;
  let start = null;
  let end = null;
  let direction = "none";
  try {
    start = Number(active.selectionStart);
    end = Number(active.selectionEnd);
    direction = active.selectionDirection || "none";
  } catch (_e) {}
  container.__hmbPromptLibraryTextFocus = {
    key,
    start: Number.isFinite(start) ? start : null,
    end: Number.isFinite(end) ? end : null,
    direction,
    scrollTop: Number(active.scrollTop) || 0,
    scrollLeft: Number(active.scrollLeft) || 0,
  };
}

function hmbClearTextEditingState(container) {
  if (!container) return;
  try { container.__hmbPromptLibraryTextFocus = null; } catch (_e) {}
}

export function hmbRememberPromptTextPointerTarget(container, event) {
  if (!container) return;
  const target = event && event.target;
  try {
    container.__hmbPromptLibraryPointerTextTarget =
      target && container.contains?.(target) && hmbIsEditableTextControl(target)
        ? target
        : null;
  } catch (_e) {
    try { container.__hmbPromptLibraryPointerTextTarget = null; } catch (__e) {}
  }
}

export function hmbPromptBlurStaysInsideEditable(container, event) {
  if (!container) return false;
  const current = event && event.currentTarget;
  const related = event && event.relatedTarget;
  const pending = container.__hmbPromptLibraryPointerTextTarget;
  const isInternalTarget = (target) => Boolean(
    target &&
    target !== current &&
    container.contains?.(target) &&
    hmbIsEditableTextControl(target)
  );
  return isInternalTarget(related) || isInternalTarget(pending);
}

export function hmbFinalizePromptTextBlur(container, event, finalize) {
  if (hmbShouldDeferPromptTextCommit(container) || hmbPromptBlurStaysInsideEditable(container, event)) return false;
  // Blur can publish before the outer click handler. A replacement publisher
  // already finalized the departing draft using its own callback.
  const routing = container?.__hmbPromptCurrentShotCatalogRouting;
  if (hmbFlushPromptSourcePropsApply(container)
    && hmbPromptPublisherChanged(routing, container.__hmbPromptCurrentShotCatalogRouting)) return true;
  hmbClearImmediateStateCommit(container);
  hmbClearTextEditingState(container);
  if (typeof finalize === "function") finalize();
  return true;
}

function hmbFindTextControlByIdentity(container, key) {
  if (!container || !key) return null;
  const candidates = container.querySelectorAll('textarea, input:not([type]), input[type="text"], input[type="search"]');
  for (const element of candidates) {
    if (hmbTextControlIdentity(element) === key) return element;
  }
  return null;
}

function hmbRestoreTextEditingState(container) {
  if (!container) return;
  const memory = container.__hmbPromptLibraryTextFocus;
  if (!memory || !memory.key) return;
  const target = hmbFindTextControlByIdentity(container, memory.key);
  if (!target || target.disabled) return;
  try { target.focus({ preventScroll: true }); } catch (_e) { try { target.focus(); } catch (__e) {} }
  if (Number.isFinite(memory.start) && Number.isFinite(memory.end) && typeof target.setSelectionRange === "function") {
    const max = String(target.value || "").length;
    try {
      target.setSelectionRange(
        Math.max(0, Math.min(max, memory.start)),
        Math.max(0, Math.min(max, memory.end)),
        memory.direction || "none",
      );
    } catch (_e) {}
  }
  try { target.scrollTop = Number(memory.scrollTop) || 0; } catch (_e) {}
  try { target.scrollLeft = Number(memory.scrollLeft) || 0; } catch (_e) {}
}

function hmbPromptLifecycleFrame(container, callback) {
  const ownedScheduler = container?.__hmbPromptLibraryScheduleFrame;
  if (typeof ownedScheduler === "function") return ownedScheduler(callback);
  const raf = typeof requestAnimationFrame === "function" ? requestAnimationFrame : (fn) => setTimeout(fn, 0);
  try { return raf(callback); } catch (_e) {
    try { return setTimeout(callback, 0); } catch (__e) { return 0; }
  }
}

function hmbRestoreTextEditingStateDeferred(container) {
  const memory = container.__hmbPromptLibraryTextFocus;
  const ownerDocument = container.ownerDocument;
  const initialFocus = ownerDocument?.activeElement;
  if (!memory?.key || (initialFocus && initialFocus !== ownerDocument.body && !container.contains(initialFocus))) return;
  const stillOwnsFocus = expected => (
    container.__hmbPromptLibraryTextFocus === memory && ownerDocument?.activeElement === expected
  );
  hmbPromptLifecycleFrame(container, () => {
    if (!stillOwnsFocus(initialFocus)) return;
    hmbRestoreTextEditingState(container);
    const restoredFocus = ownerDocument?.activeElement;
    hmbPromptLifecycleFrame(container, () => {
      if (stillOwnsFocus(restoredFocus)) hmbRestoreTextEditingState(container);
    });
  });
}

const HMB_PROMPT_FOCUSABLE_SELECTOR = "input,textarea,select,button,[tabindex]";
const HMB_PROMPT_STRUCTURAL_FOCUS_CLASSES = [
  "add-image-source",
  "add-video-source",
  "clear-source",
  "add-color-pick",
  "remove-color-pick",
  "move-image-up",
  "move-image-down",
];

function hmbPromptControlFocusDescriptor(container) {
  const active = typeof document !== "undefined" ? document.activeElement : null;
  if (!active || !container?.contains?.(active) || hmbIsEditableTextControl(active)) return null;
  if (active.hasAttribute?.("data-shot-selector")) return { kind: "shot" };
  const structuralAction = HMB_PROMPT_STRUCTURAL_FOCUS_CLASSES.find((className) => (
    active.classList?.contains?.(className)
  ));
  if (structuralAction) {
    const sourceRow = active.closest?.(".source-row");
    return {
      kind: "structure",
      action: structuralAction,
      rowKind: sourceRow?.getAttribute?.("data-kind") || "",
      rowIndex: sourceRow?.getAttribute?.("data-index") || "",
      sourceKey: sourceRow?.getAttribute?.("data-source-key") || "",
    };
  }
  const row = active.closest?.(".source-row[data-kind][data-index]");
  if (row) {
    const controls = [...row.querySelectorAll(HMB_PROMPT_FOCUSABLE_SELECTOR)];
    return {
      kind: "row",
      rowKind: row.getAttribute("data-kind") || "",
      rowIndex: row.getAttribute("data-index") || "",
      sourceKey: row.getAttribute("data-source-key") || "",
      index: Math.max(0, controls.indexOf(active)),
    };
  }
  const group = active.closest?.("[data-group-id]");
  if (group) {
    const controls = [...group.querySelectorAll(HMB_PROMPT_FOCUSABLE_SELECTOR)];
    return {
      kind: "group",
      groupId: group.getAttribute("data-group-id") || "",
      index: Math.max(0, controls.indexOf(active)),
    };
  }
  return null;
}

function hmbCapturePromptControlFocus(container) {
  if (!container) return;
  try { container.__hmbPromptLibraryControlFocus = hmbPromptControlFocusDescriptor(container); }
  catch (_error) { try { container.__hmbPromptLibraryControlFocus = null; } catch (__error) {} }
}

function hmbRestorePromptControlFocus(container) {
  if (!container?.querySelector) return;
  const memory = container.__hmbPromptLibraryControlFocus;
  if (!memory) return;
  let target = null;
  if (memory.kind === "shot") {
    target = container.querySelector("[data-shot-selector]");
  } else if (memory.kind === "structure") {
    const rows = [...container.querySelectorAll(".source-row[data-kind]")];
    const row = rows.find((element) => (
      (element.getAttribute("data-kind") || "") === memory.rowKind
      && (
        (memory.sourceKey && (element.getAttribute("data-source-key") || "") === memory.sourceKey)
        || (!memory.sourceKey && memory.rowIndex !== ""
          && (element.getAttribute("data-index") || "") === memory.rowIndex)
      )
    ));
    target = row?.querySelector?.(`.${memory.action}`)
      || container.querySelector(`.${memory.action}`);
  } else if (memory.kind === "row") {
    const row = [...container.querySelectorAll(".source-row[data-kind][data-index]")].find((element) => (
      (element.getAttribute("data-kind") || "") === memory.rowKind
      && (
        (memory.sourceKey && (element.getAttribute("data-source-key") || "") === memory.sourceKey)
        || (!memory.sourceKey && (element.getAttribute("data-index") || "") === memory.rowIndex)
      )
    ));
    target = row ? [...row.querySelectorAll(HMB_PROMPT_FOCUSABLE_SELECTOR)][memory.index] || null : null;
  } else if (memory.kind === "group") {
    const group = [...container.querySelectorAll("[data-group-id]")]
      .find((element) => (element.getAttribute("data-group-id") || "") === memory.groupId);
    target = group ? [...group.querySelectorAll(HMB_PROMPT_FOCUSABLE_SELECTOR)][memory.index] || null : null;
  }
  if (!target || target.disabled || target.hidden) return;
  // A retained select may still have its native option popup open. Focusing
  // that same node again can dismiss the popup before the user picks an item.
  if (target.ownerDocument?.activeElement === target) return;
  try { target.focus({ preventScroll: true }); } catch (_error) { try { target.focus(); } catch (__error) {} }
}

const HMB_SOURCE_SCROLL_KEYS = ["imageSources", "videoSources", "soundSources", "managerBody"];
const hmbInteractedScrollHosts = new WeakSet();

function hmbScrollMemory(container) {
  if (!container) return {};
  if (!container.__hmbPromptLibraryScrollMemory || typeof container.__hmbPromptLibraryScrollMemory !== "object") {
    // Missing values may still be restored from an older host dataset. A saved
    // zero is distinct: that page was explicitly left at its top position.
    container.__hmbPromptLibraryScrollMemory = {};
  }
  return container.__hmbPromptLibraryScrollMemory;
}

function hmbScrollDatasetKey(key) {
  if (key === "managerBody") return "hmbManagerBodyScrollTop";
  return key === "videoSources" ? "hmbVideoSourceScrollTop" : key === "soundSources" ? "hmbSoundSourceScrollTop" : "hmbImageSourceScrollTop";
}

function hmbSourceScrollbox(container, key) {
  try {
    if (key === "managerBody") return container?.querySelector?.(".hmb-dashboard .center") || null;
    return container ? container.querySelector(`.group-card[data-group-id="${key}"] .source-scrollbox`) : null;
  } catch (_e) {
    return null;
  }
}

function hmbStoreSourceScroll(container, key, value) {
  if (!container || !key) return;
  const top = Math.max(0, Math.round(Number(value) || 0));
  if (top) hmbInteractedScrollHosts.add(container);
  const memory = hmbScrollMemory(container);
  memory[key] = top;
  try { const name=hmbScrollDatasetKey(key),next=String(top);if(container.dataset[name]!==next)container.dataset[name]=next; } catch (_e) {}
}

function hmbReadStoredSourceScroll(container, key) {
  const memory = hmbScrollMemory(container);
  const own = Number(memory[key]);
  if (Number.isFinite(own) && own >= 0) return own;
  try {
    const data = Number(container && container.dataset ? container.dataset[hmbScrollDatasetKey(key)] : 0);
    if (Number.isFinite(data) && data > 0) return data;
  } catch (_e) {}
  return 0;
}

function hmbCaptureSourceScroll(container) {
  HMB_SOURCE_SCROLL_KEYS.forEach((key) => {
    const box = hmbSourceScrollbox(container, key);
    if (box) hmbStoreSourceScroll(container, key, box.scrollTop || 0);
  });
}

function hmbRestoreSourceScrollNow(container) {
  HMB_SOURCE_SCROLL_KEYS.forEach((key) => {
    const box = hmbSourceScrollbox(container, key);
    if (!box) return;
    const requested = hmbReadStoredSourceScroll(container, key);
    if (requested) hmbInteractedScrollHosts.add(container);
    const current = box.scrollTop || 0;
    // Most page changes retain the existing scroll position. Avoid measuring
    // every hidden/prepared source group when no restoration is necessary.
    if (Math.abs(current - requested) <= 1) return;
    const maxTop = Math.max(0, (box.scrollHeight || 0) - (box.clientHeight || 0));
    const target = Math.max(0, Math.min(maxTop, requested));
    if (Math.abs(current - target) > 1) {
      try { box.scrollTop = target; } catch (_e) {}
    }
  });
}

function hmbRestoreSourceScroll(container, deferInitial = false) {
  if (!container || hmbIsGroupResizeDragging(container)) return;
  const restore = {};
  container.__hmbPromptScrollRestore = restore;
  // An untouched shot editor opens at the top. During tab navigation, avoid
  // forcing layout of its newly attached controls just to verify zero again.
  // Once a viewport is touched, preserve every saved position, including zero.
  if (deferInitial) {
    // A reattached editor starts at zero in Chromium. Navigation already runs
    // in the next animation frame, so waiting another frame flashes the top
    // of the page. Let the browser clamp saved offsets in this paint without
    // reading the new editor's scroll geometry on the switch path.
    let restored = false;
    for (const key of HMB_SOURCE_SCROLL_KEYS) {
      const top = hmbReadStoredSourceScroll(container, key);
      if (!top) continue;
      const box = hmbSourceScrollbox(container, key);
      if (box) {
        box.scrollTop = top;
        restored = true;
      }
    }
    if (!restored && !hmbInteractedScrollHosts.has(container)) return;
  }
  const stillCurrent = () => (
    container.__hmbPromptScrollRestore === restore && !hmbIsGroupResizeDragging(container)
  );
  if (!deferInitial) hmbRestoreSourceScrollNow(container);
  hmbPromptLifecycleFrame(container, () => {
    if (!stillCurrent()) return;
    hmbRestoreSourceScrollNow(container);
    hmbPromptLifecycleFrame(container, () => {
      if (stillCurrent()) hmbRestoreSourceScrollNow(container);
    });
  });
}


export function hmbInstallPromptInteractionIsolation(container, listeners, installGlobal = true) {
  if (!container || typeof container.querySelectorAll !== "function" || !Array.isArray(listeners)) return;
  const canvasPanRoots = [
    container.querySelector?.(".hmb-dashboard-clip"),
    container.querySelector?.(".hmb-dashboard"),
  ].filter(Boolean);
  // Keep nodrag on the widget host so an interior gesture cannot move the
  // node itself. Node selection and resize activation belong to the native
  // purple title bar only.
  container.classList?.remove("nopan");
  canvasPanRoots.forEach((element) => element.classList?.remove("nopan", "nowheel"));
  const interactionSelector = [
    "input",
    "textarea",
    "select",
    "button",
    "label",
    "summary",
    "[role='button']",
    "[contenteditable='true']",
    "[data-resize-group]",
    "[data-resize-textarea]"
  ].join(",");
  const isolatePointer = (element) => {
    if (hmbPromptNativeHeaderTarget(element)) return;
    // A concrete control keeps its native pointer and wheel behavior. The
    // surrounding open-hand background remains free for Griptape pan/zoom.
    const missing = ["nodrag", "nopan"].filter(name => !element.classList?.contains?.(name));
    if (missing.length) element.classList?.add(...missing);
  };

  // IMAGE SOURCE BINDING now follows the same Griptape canvas behavior as the
  // rest of the dashboard. Only concrete controls below are isolated.
  const imageSourceBinding = container.querySelector?.(".image-card");
  imageSourceBinding?.classList?.remove("nodrag", "nopan", "nowheel");
  container.querySelectorAll(interactionSelector).forEach(isolatePointer);
  container.querySelectorAll("textarea,[contenteditable=true],.source-scrollbox").forEach(element => element.classList?.add("nowheel"));
  if (!installGlobal) return;
  // A resized manager may need its outer viewport to reach the lower cards.
  // At its normal size the same background should send wheel events to the canvas.
  const stopOverflowingManagerWheel = (event) => {
    const textBody = event.target?.closest?.(".imgtext .group-body");
    const viewport = textBody && textBody.scrollHeight > textBody.clientHeight + 1
      ? textBody : event.target?.closest?.(".hmb-dashboard .center");
    if (viewport && container.contains(viewport) && viewport.scrollHeight > viewport.clientHeight + 1) {
      event.stopPropagation();
    }
  };
  container.addEventListener("wheel", stopOverflowingManagerWheel, { passive: true });
  listeners.push([container, "wheel", stopOverflowingManagerWheel]);
  // A control's own handler and native browser behavior run before the event
  // reaches the widget boundary. One guard per event keeps it off the canvas
  // without installing and wrapping listeners on every heavy source row.
  const stopControlPointer = (event) => {
    if (event.button === 1) return;
    const control = event.target?.closest?.(interactionSelector);
    if (control && container.contains(control) && !hmbPromptNativeHeaderTarget(control)) {
      event.stopPropagation();
    }
  };
  for (const event of ["pointerdown", "mousedown", "click", "dblclick"]) {
    container.addEventListener(event, stopControlPointer);
    listeners.push([container, event, stopControlPointer]);
  }
  const stopNodeDeleteShortcut = (event) => {
    if (hmbPromptNativeHeaderTarget(event.target)) return;
    if (["Backspace", "Delete"].includes(event?.key)) event.stopPropagation?.();
  };
  const stopSelectedNodeDeleteShortcut = (event) => {
    // Tab may enter from a control outside the widget. Restore the whole
    // document before the browser resolves the next focus or search target.
    if (event.key === "Tab" || event.key === "F3" || ((event.ctrlKey || event.metaKey) && event.key?.toLowerCase() === "f")) {
      container.__hmbPromptRevealImageRows?.();
    }
    return hmbGuardSelectedNodeKeyboardDelete(container, event);
  };
  const stopInteriorNodeSelection = (event) => {
    if (hmbPromptNativeHeaderTarget(event.target)
      || container.__hmbPromptNativeHeaderActive && event.target?.closest?.(".topbar")
        && !event.target?.closest?.("button,input,select,textarea,label,a")) return;
    if (Number(event?.button) !== 1) event.stopPropagation?.();
  };
  container.addEventListener?.("keydown", stopNodeDeleteShortcut);
  container.addEventListener?.("pointerdown", stopInteriorNodeSelection);
  listeners.push([container, "keydown", stopNodeDeleteShortcut]);
  listeners.push([container, "pointerdown", stopInteriorNodeSelection]);
  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("keydown", stopSelectedNodeDeleteShortcut, true);
    listeners.push([window, "keydown", stopSelectedNodeDeleteShortcut, true]);
  }
}

function hmbInstallSourceScrollPositionLock(container, listeners) {
  HMB_SOURCE_SCROLL_KEYS.forEach((key) => {
    const box = hmbSourceScrollbox(container, key);
    if (!box) return;
    const save = (event) => {
      hmbInteractedScrollHosts.add(container);
      const top = box.scrollTop || 0;
      if (key === "imageSources" && container.__hmbPromptRevealImageRows && container.contains(box)
        && (event?.type !== "scroll" || Math.abs(top - hmbReadStoredSourceScroll(container, key)) > 1)) {
        container.__hmbPromptRevealImageRows();
      }
      hmbStoreSourceScroll(container, key, top);
    };
    box.addEventListener("scroll", save, { passive: true });
    box.addEventListener("wheel", save, { passive: true });
    box.addEventListener("pointerdown", save);
    box.addEventListener("focusin", save);
    listeners.push([box, "scroll", save]);
    listeners.push([box, "wheel", save]);
    listeners.push([box, "pointerdown", save]);
    listeners.push([box, "focusin", save]);
  });
}

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function options(list, value, blankLabel, state) {
  return list.map((item) => {
    const text = item === "" ? blankLabel : optionLabel(item, state);
    return `<option value="${escapeHtml(item)}" ${item === value ? "selected" : ""}>${escapeHtml(text)}</option>`;
  }).join("");
}

export function hmbSyncSelectOptions(select, list, value, blankLabel, state) {
  if (!select) return false;
  const items = Array.isArray(list) ? list : [];
  const current = select.options || [];
  // Compare lazily to avoid building the full label list twice when it changes.
  const optionsChanged = current.length !== items.length || items.some((item, index) => {
    const option = current[index];
    if (!option || String(option.value) !== String(item ?? "")) return true;
    const label = option.textContent ?? option.text ?? "";
    return String(label) !== String(item === "" ? blankLabel : optionLabel(item, state));
  });
  if (optionsChanged) {
    select.innerHTML = options(items.map(item => String(item ?? "")), String(value ?? ""), blankLabel, state);
  }
  const nextValue = String(value == null ? "" : value);
  if (String(select.value == null ? "" : select.value) !== nextValue) {
    select.value = nextValue;
  }
  return optionsChanged;
}


function colorPickChoices(current) {
  return uniqueList(["", current, ...COLOR_PICK_CHOICES]);
}

function hmbRenderColorPickOptions(state, deferredMarkup = null) {
  const markup = new Map();
  return current => {
    if (!markup.has(current)) {
      const full = options(colorPickChoices(current), current, "—", state);
      if (deferredMarkup) deferredMarkup.set(current, full);
      markup.set(current, deferredMarkup ? options([current], current, "—", state) : full);
    }
    return markup.get(current);
  };
}

function renderSubtypeControls(item, state) {
  const subType = clean(item.image_sub_type);
  const knownChoices = Array.isArray(IMAGE_SUB_TYPES[clean(item.image_main_type)])
    ? IMAGE_SUB_TYPES[clean(item.image_main_type)]
    : [];
  const choices = uniqueList([...knownChoices, "Analysis", subType].filter(Boolean));
  const authorityHint = hmbImageSubtypeAuthorityHint(item, state);
  return `<div class="binding-scope-stack"><div class="binding-scope-entry"><select class="source-select binding-scope-select" data-field="image_sub_type" title="${escapeHtml(authorityHint)}">${options(["", ...choices], subType, uiText(state, "blank_subtype", "— blank / no subtype —"), state)}</select></div></div>`;
}

function frameRangeBarsHtml(ranges, metadata, selectedIndex) {
  if (!metadata || metadata.end_frame < metadata.start_frame) return "";
  const total = Math.max(1, metadata.end_frame - metadata.start_frame + 1);
  return normalizeFrameRanges(ranges).map((range, index) => {
    const left = ((range.start - metadata.start_frame) / total) * 100;
    const width = ((range.end - range.start + 1) / total) * 100;
    return `<span class="frame-range-bar ${index === selectedIndex ? "selected" : ""}" data-frame-range-index="${index}" style="left:${Math.max(0, left)}%;width:${Math.max(0, width)}%" title="${range.start}–${range.end}"><i class="frame-range-handle left" data-frame-range-handle="start"></i><b>${range.start}–${range.end}</b><i class="frame-range-handle right" data-frame-range-handle="end"></i></span>`;
  }).join("");
}

function hmbFrameRangeAriaValueText(ranges, selectedIndex) {
  const normalized = normalizeFrameRanges(ranges);
  const selected = normalized[selectedIndex] || null;
  if (!selected) {
    return "No range selected. Enter creates the first range; Alt+Enter adds another; PageUp and PageDown select ranges.";
  }
  return `Range ${selectedIndex + 1} of ${normalized.length} selected, frames ${selected.start} to ${selected.end}. Alt+Enter adds a range; PageUp and PageDown select ranges.`;
}

export function frameDomainInputValue(value) {
  const frame = normalizeFrameDomainEndpoint(value);
  if (frame === null) return "";
  if (frame < 0) return `-${String(Math.abs(frame)).padStart(3, "0")}`;
  return String(frame).padStart(4, "0");
}

function renderFrameRangeRow(item, index, state) {
  const frameStatus = frameRangeUiStatus(state, item);
  const enabled = Boolean(frameStatus.intent.enabled);
  const editable = enabled;
  const trackEditable = editable && frameStatus.domainComplete;
  const visibleError = enabled && Boolean(frameStatus.reason || frameStatus.domainInvalid);
  const selectedIndex = Math.max(
    -1,
    Math.min(
      frameStatus.ranges.length - 1,
      Number.isFinite(Number(frameStatus.intent.selected_index))
        ? Number(frameStatus.intent.selected_index)
        : -1,
    ),
  );
  const metadata = frameStatus.metadata;
  const minimum = metadata ? metadata.start_frame : 0;
  const maximum = metadata ? metadata.end_frame : MAX_MANUAL_FRAME_NUMBER;
  const tooltip = frameStatus.reason
    || (!frameStatus.domainComplete && enabled
      ? "Enter the manual start and end frames."
      : `Manual Frames ${minimum}-${maximum}`);
  const domainHidden = enabled ? "" : "is-hidden";
  const startDomain = frameDomainInputValue(frameStatus.domainStart);
  const endDomain = frameDomainInputValue(frameStatus.domainEnd);
  const selectedRange = frameStatus.ranges[selectedIndex] || null;
  const ariaNow = selectedRange ? selectedRange.start : minimum;
  const ariaText = hmbFrameRangeAriaValueText(frameStatus.ranges, selectedIndex);
  return `<div class="frame-binding-row ${enabled ? "enabled" : "disabled"} ${visibleError ? "invalid" : ""}" data-frame-binding-row data-index="${index}">
    <label class="frame-range-toggle-wrap" title="${escapeHtml(tooltip)}"><input type="checkbox" class="frame-range-toggle" data-frame-range-toggle data-hmb-base-disabled="0" ${enabled ? "checked" : ""}/><span class="frame-range-toggle-ui"><b>Range</b><em>${enabled ? "ON" : "OFF"}</em></span></label>
    <div class="frame-track-shell" title="${escapeHtml(tooltip)}">
      <input class="frame-domain-number frame-domain-start ${domainHidden}" data-frame-domain-number="start" type="text" inputmode="text" pattern="-?[0-9]+" value="${startDomain}" placeholder="0001" aria-label="Range start frame"/>
      <div class="frame-track-stage"><div class="frame-track ${trackEditable ? "editable" : ""}" data-frame-track data-index="${index}" data-frame-min="${minimum}" data-frame-max="${maximum}" tabindex="${trackEditable ? "0" : "-1"}" role="slider" aria-roledescription="multi-range frame editor" aria-label="Frame range editor" aria-valuemin="${minimum}" aria-valuemax="${maximum}" aria-valuenow="${ariaNow}" aria-valuetext="${escapeHtml(ariaText)}" aria-keyshortcuts="Enter Space Alt+Enter PageUp PageDown ArrowLeft ArrowRight Shift+ArrowLeft Shift+ArrowRight Control+ArrowLeft Control+ArrowRight Home End Delete Backspace"><span class="frame-track-grid"></span>${frameRangeBarsHtml(frameStatus.ranges, metadata, selectedIndex)}<em>${escapeHtml(frameStatus.status)}</em></div></div>
      <input class="frame-domain-number frame-domain-end ${domainHidden}" data-frame-domain-number="end" type="text" inputmode="text" pattern="-?[0-9]+" value="${endDomain}" placeholder="0100" aria-label="Range end frame"/>
    </div>
  </div>`;
}

export function storeCurrentFrameRanges(item, ranges, selectedIndex = -1) {
  if (!item || typeof item !== "object") return [];
  normalizeImageBindingFields(item, MAX_VIDEOS);
  const intent = normalizeFrameRangeIntent({
    ...item.frame_range_intent,
    ranges,
    selected_index: selectedIndex,
  });
  const merged = mergePromptFrameTrack(intent.ranges, intent.selected_index);
  item.frame_range_intent = { ...intent, ranges: merged.ranges, selected_index: merged.selectedIndex };
  return merged.ranges;
}

export function storeCurrentFrameDomain(item, startFrame, endFrame) {
  if (!item || typeof item !== "object") return null;
  normalizeImageBindingFields(item, MAX_VIDEOS);
  const current = normalizeFrameRangeIntent(item.frame_range_intent, item);
  item.frame_range_intent = normalizeFrameRangeIntent({
    ...current,
    start_frame: normalizeFrameDomainEndpoint(startFrame),
    end_frame: normalizeFrameDomainEndpoint(endFrame),
  });
  return {
    start_frame: item.frame_range_intent.start_frame,
    end_frame: item.frame_range_intent.end_frame,
  };
}

export function setFrameRangeEnabled(item, enabled) {
  if (!item || typeof item !== "object") return false;
  normalizeImageBindingFields(item, MAX_VIDEOS);
  const current = normalizeFrameRangeIntent(item.frame_range_intent, item);
  item.frame_range_intent = normalizeFrameRangeIntent({
    ...current,
    enabled: Boolean(enabled),
  });
  return item.frame_range_intent.enabled;
}

function frameFromPointer(event, track, minimum, maximum, rectOverride = null) {
  const rect = rectOverride || track.getBoundingClientRect();
  const width = Math.max(1, Number(rect.width || 1));
  const min = normalizeFrameDomainEndpoint(minimum);
  const max = normalizeFrameDomainEndpoint(maximum);
  if (min === null || max === null || max < min) return 0;
  const ratio = Math.max(0, Math.min(1, (Number(event.clientX || 0) - Number(rect.left || 0)) / width));
  return Math.max(min, Math.min(max, min + Math.round(ratio * (max - min))));
}

function hmbSetPromptDomAttribute(element, name, value) {
  if (!element) return false;
  const next = String(value == null ? "" : value);
  let current = null;
  try { current = element.getAttribute?.(name); } catch (_error) {}
  if (current == null && name in element) {
    try { current = String(element[name] == null ? "" : element[name]); } catch (_error) {}
  }
  if (String(current == null ? "" : current) === next) return false;
  try { element.setAttribute?.(name, next); } catch (_error) {}
  return true;
}

function hmbSetPromptText(element, value) {
  if (!element) return false;
  const next = String(value == null ? "" : value);
  if (String(element.textContent == null ? "" : element.textContent) === next) return false;
  element.textContent = next;
  return true;
}

export function updateFrameTrackPreview(track, ranges, metadata, selectedIndex, statusText) {
  if (!track) return;
  const validMetadata = Boolean(metadata && metadata.end_frame >= metadata.start_frame);
  const normalized = validMetadata ? normalizeFrameRanges(ranges) : [];
  const total = validMetadata
    ? Math.max(1, metadata.end_frame - metadata.start_frame + 1)
    : 0;
  const documentRef = track.ownerDocument || (typeof document !== "undefined" ? document : null);
  const status = track.querySelector?.("em");
  const existing = Array.from(track.querySelectorAll?.(".frame-range-bar") || []);
  normalized.forEach((range, index) => {
    let bar = existing[index] || null;
    if (!bar && documentRef && typeof documentRef.createElement === "function") {
      bar = documentRef.createElement("span");
      const leftHandle = documentRef.createElement("i");
      const label = documentRef.createElement("b");
      const rightHandle = documentRef.createElement("i");
      leftHandle.className = "frame-range-handle left";
      leftHandle.setAttribute("data-frame-range-handle", "start");
      rightHandle.className = "frame-range-handle right";
      rightHandle.setAttribute("data-frame-range-handle", "end");
      bar.append(leftHandle, label, rightHandle);
      if (status && status.parentNode === track) track.insertBefore(bar, status);
      else track.appendChild(bar);
    }
    if (!bar) return;
    const className = `frame-range-bar ${index === selectedIndex ? "selected" : ""}`.trim();
    if (String(bar.className || "") !== className) bar.className = className;
    hmbSetPromptDomAttribute(bar, "data-frame-range-index", index);
    hmbSetPromptDomAttribute(bar, "title", `${range.start}–${range.end}`);
    const left = total ? ((range.start - metadata.start_frame) / total) * 100 : 0;
    const width = total ? ((range.end - range.start + 1) / total) * 100 : 0;
    const nextLeft = `${Math.max(0, left)}%`;
    const nextWidth = `${Math.max(0, width)}%`;
    if (bar.style && bar.style.left !== nextLeft) bar.style.left = nextLeft;
    if (bar.style && bar.style.width !== nextWidth) bar.style.width = nextWidth;
    const label = bar.querySelector?.("b");
    hmbSetPromptText(label, `${range.start}–${range.end}`);
  });
  existing.slice(normalized.length).forEach((bar) => bar.remove?.());
  hmbSetPromptText(status, statusText || "");
  if (validMetadata) {
    const selected = normalized[selectedIndex] || null;
    hmbSetPromptDomAttribute(track, "aria-valuemin", metadata.start_frame);
    hmbSetPromptDomAttribute(track, "aria-valuemax", metadata.end_frame);
    hmbSetPromptDomAttribute(track, "aria-valuenow", selected ? selected.start : metadata.start_frame);
    hmbSetPromptDomAttribute(
      track,
      "aria-valuetext",
      hmbFrameRangeAriaValueText(normalized, selectedIndex),
    );
  }
}

export function hmbClearScheduledFrameTrackPreview(container) {
  if (!container) return false;
  const job = container.__hmbFrameRangePreviewJob;
  if (!job) return false;
  job.cancelled = true;
  try { delete container.__hmbFrameRangePreviewJob; } catch (_error) {
    container.__hmbFrameRangePreviewJob = null;
  }
  return true;
}

// Pointer events can greatly outnumber display frames. Calculate the newest
// range synchronously, but patch bars at most once per animation frame.
export function hmbScheduleFrameTrackPreview(
  container,
  track,
  ranges,
  metadata,
  selectedIndex,
  statusText,
) {
  if (!container || !track) return false;
  const snapshot = normalizeFrameRanges(ranges).map((range) => ({ ...range }));
  const current = container.__hmbFrameRangePreviewJob;
  if (current && !current.cancelled) {
    current.track = track;
    current.ranges = snapshot;
    current.metadata = metadata ? { ...metadata } : null;
    current.selectedIndex = Number(selectedIndex);
    current.statusText = String(statusText || "");
    return false;
  }
  const job = {
    cancelled: false,
    track,
    ranges: snapshot,
    metadata: metadata ? { ...metadata } : null,
    selectedIndex: Number(selectedIndex),
    statusText: String(statusText || ""),
  };
  container.__hmbFrameRangePreviewJob = job;
  hmbPromptLifecycleFrame(container, () => {
    if (job.cancelled || container.__hmbFrameRangePreviewJob !== job) return;
    delete container.__hmbFrameRangePreviewJob;
    updateFrameTrackPreview(
      job.track,
      job.ranges,
      job.metadata,
      job.selectedIndex,
      job.statusText,
    );
  });
  return true;
}

function hmbSyncFrameRangeRowDom(row, item, state) {
  if (!row || !item) return null;
  const frameStatus = frameRangeUiStatus(state, item);
  const enabled = Boolean(frameStatus.intent.enabled);
  const trackEditable = enabled && frameStatus.domainComplete;
  const visibleError = enabled && Boolean(frameStatus.reason || frameStatus.domainInvalid);
  const metadata = frameStatus.metadata;
  const minimum = metadata ? metadata.start_frame : 0;
  const maximum = metadata ? metadata.end_frame : MAX_MANUAL_FRAME_NUMBER;
  const selectedIndex = Math.max(
    -1,
    Math.min(
      frameStatus.ranges.length - 1,
      Number.isFinite(Number(frameStatus.intent.selected_index))
        ? Number(frameStatus.intent.selected_index)
        : -1,
    ),
  );
  const tooltip = frameStatus.reason
    || (!frameStatus.domainComplete && enabled
      ? "Enter the manual start and end frames."
      : `Manual Frames ${minimum}-${maximum}`);

  row.classList?.toggle("enabled", enabled);
  row.classList?.toggle("disabled", !enabled);
  row.classList?.toggle("invalid", visibleError);
  const toggle = row.querySelector?.("[data-frame-range-toggle]");
  if (toggle) {
    if (Boolean(toggle.checked) !== enabled) toggle.checked = enabled;
    if (toggle.disabled) toggle.disabled = false;
    hmbSetPromptDomAttribute(toggle, "data-hmb-base-disabled", "0");
    hmbSetPromptDomAttribute(toggle.closest?.(".frame-range-toggle-wrap"), "title", tooltip);
  }
  const toggleState = row.querySelector?.(".frame-range-toggle-ui em");
  hmbSetPromptText(toggleState, enabled ? "ON" : "OFF");

  [
    ["start", frameStatus.domainStart],
    ["end", frameStatus.domainEnd],
  ].forEach(([field, value]) => {
    const input = row.querySelector?.(`[data-frame-domain-number="${field}"]`);
    if (!input) return;
    input.classList?.toggle("is-hidden", !enabled);
    if (input.ownerDocument?.activeElement !== input) {
      const nextValue = frameDomainInputValue(value);
      if (String(input.value || "") !== nextValue) input.value = nextValue;
    }
    if (input.readOnly) input.readOnly = false;
    if (input.hasAttribute?.("readonly")) input.removeAttribute("readonly");
  });

  const shell = row.querySelector?.(".frame-track-shell");
  hmbSetPromptDomAttribute(shell, "title", tooltip);
  const track = row.querySelector?.("[data-frame-track]");
  if (track) {
    track.classList?.toggle("editable", trackEditable);
    hmbSetPromptDomAttribute(track, "data-frame-min", minimum);
    hmbSetPromptDomAttribute(track, "data-frame-max", maximum);
    hmbSetPromptDomAttribute(track, "tabindex", trackEditable ? "0" : "-1");
    updateFrameTrackPreview(track, frameStatus.ranges, metadata, selectedIndex, frameStatus.status);
  }
  return frameStatus;
}

const HMB_PROMPT_LOCAL_ECHO_TTL_MS = 750;
const HMB_PROMPT_LOCAL_ECHO_MAX_CONSUMES = 3;
const HMB_PROMPT_LOCAL_ECHO_QUEUE_LIMIT = 12;
const HMB_PROMPT_TRANSPORT_RETRY_MS = 32;
let hmbPromptPublicationSequence = 0;

export function hmbInvalidatePromptPublication(container) {
  hmbClearPromptTransportRetry(container);
  const publicationToken = ++hmbPromptPublicationSequence;
  if (container) container.__hmbPromptLibraryPublicationOwner = publicationToken;
  return publicationToken;
}

function hmbClearPromptTransportRetry(container) {
  if (!container) return false;
  const timer = container.__hmbPromptLibraryTransportRetryTimer;
  const hadTimer = timer !== null && timer !== undefined;
  try { if (hadTimer) clearTimeout(timer); } catch (_error) {}
  try { container.__hmbPromptLibraryTransportRetryTimer = null; } catch (_error) {}
  return hadTimer;
}

function hmbClearPendingPromptStateEchoes(container) {
  if (!container) return;
  try {
    if (container.__hmbPromptPendingLocalTimer) {
      clearTimeout(container.__hmbPromptPendingLocalTimer);
    }
  } catch (_error) {}
  try {
    delete container.__hmbPromptPendingLocalValues;
    delete container.__hmbPromptSupersededLocalValues;
    delete container.__hmbPromptPendingLocalTimer;
  } catch (_error) {}
}

function hmbPendingPromptEchoIsLive(item, now) {
  if (!item || typeof item.value !== "string") return false;
  const expiresAt = Number(item.expiresAt);
  return !Number.isFinite(expiresAt) || expiresAt > now;
}

function hmbRememberPromptRevisionState(container, state, disabled, local = false) {
  if (!container) return;
  const uiEditRevision = normalizeUiEditRevision(state?.[UI_EDIT_REVISION_KEY]);
  const sourceSyncRevision = normalizeSourceSyncRevision(state?.source_sync_revision);
  container.__hmbPromptCurrentUiEditRevision = uiEditRevision;
  container.__hmbPromptCurrentSourceSyncRevision = sourceSyncRevision;
  container.__hmbPromptCurrentDisabled = Boolean(disabled);
  container.__hmbPromptCurrentShotCatalogRouting = normalizeShotCatalogRouting(
    state?.image_asset?.shot_catalog_routing,
  );
  if (local) {
    container.__hmbPromptLatestLocalUiEditRevision = Math.max(
      normalizeUiEditRevision(container.__hmbPromptLatestLocalUiEditRevision),
      uiEditRevision,
    );
  }
}

export function hmbPromptShotCatalogRoutingIsStale(currentValue, incomingValue) {
  const current = normalizeShotCatalogRouting(currentValue);
  const incoming = normalizeShotCatalogRouting(incomingValue);
  if (
    !current.publisher_instance_uuid
    || !current.channel_uuid
    || !incoming.publisher_instance_uuid
    || !incoming.channel_uuid
    || current.publisher_instance_uuid !== incoming.publisher_instance_uuid
    || current.channel_uuid !== incoming.channel_uuid
  ) return false;
  if (incoming.generation < current.generation) return true;
  return Boolean(
    incoming.generation === current.generation
    && current.generation > 0
    && current.metadata_sha256
    && incoming.metadata_sha256
    && current.metadata_sha256 !== incoming.metadata_sha256
  );
}

function hmbNextPromptUiEditRevision(container, state) {
  const current = normalizeUiEditRevision(state?.[UI_EDIT_REVISION_KEY]);
  const latestLocal = normalizeUiEditRevision(
    container?.__hmbPromptLatestLocalUiEditRevision,
  );
  return Math.min(MAX_SOURCE_SYNC_REVISION, Math.max(current, latestLocal) + 1);
}

function hmbPromptHasPendingAuthoredEdit(container) {
  return Boolean(container && (
    container.__hmbPromptLibraryCommitPending
    || container.__hmbPromptLibraryCompositionActive
    || container.__hmbPromptLibraryDirtyText instanceof Map && container.__hmbPromptLibraryDirtyText.size
    || container.__hmbPromptLibraryInteractionCommit && !container.__hmbPromptLibraryInteractionCommit.cancelled
  ));
}

const HMB_PROMPT_IMAGE_UI_FIELDS = Object.freeze([
  "owner",
  "look_custom_instruction",
  "surface_2d",
  "color_picks",
  "binding_scopes",
  "binding_custom_scopes",
  "binding_video_slots",
  "marker_video",
  "preview_marker",
  "frame_range_intent",
]);

const HMB_PROMPT_MANUAL_IMAGE_UI_FIELDS = Object.freeze([
  "image_main_type",
]);

const HMB_PROMPT_VIDEO_UI_FIELDS = Object.freeze([
  "keep_out",
  "video_main_type",
  "video_sub_type",
  "custom_source_type",
  "custom_control_role",
]);

// Retain the canonical Range contract name for release-audit consumers while
// the UI axis now also protects the neighboring Prompt-owned selections.
const HMB_FRAME_RANGE_UI_FIELDS = Object.freeze(["frame_range_intent"]);

function hmbPromptFrameRangeIdentity(item, index) {
  const sourceUid = clean(item?.asset_source_uid || item?.source_uid);
  if (sourceUid) return `image-uid:${sourceUid}`;
  const libraryId = clean(item?.asset_library_id);
  const assetId = clean(item?.asset_id);
  if (libraryId || assetId) return `image-asset:${libraryId}:${assetId}`;
  const assetPath = clean(item?.asset_path);
  if (assetPath) return `image-path:${assetPath}`;
  return `image-slot:${Math.max(1, Number(item?.slot) || index + 1)}`;
}

function hmbPromptVideoRevisionIdentity(item, index) {
  const sourceUid = clean(item?.video_uid || item?.source_uid);
  if (sourceUid) return `video-uid:${sourceUid}`;
  return `video-slot:${Math.max(1, Number(item?.slot) || index + 1)}`;
}

function hmbMovedSourceSlots(previous, current, uidOf, importSlots) {
  const currentSlots = new Map();
  current.forEach((row, i) => {
    const uid = uidOf(row);
    if (uid) currentSlots.set(uid, i + 1);
  });
  if (importSlots) current.forEach((row, i) => {
    const alias = row.asset_import_source_uid;
    if (alias && !currentSlots.has(alias)) importSlots.set(alias, importSlots.has(alias) ? 0 : i + 1);
  });
  const moved = new Map();
  previous.forEach((row, i) => {
    const uid = uidOf(row);
    if (!uid) return;
    const next = currentSlots.get(uid) || importSlots?.get(uid) || 0;
    if (next !== i + 1) moved.set(i + 1, next);
  });
  return moved;
}

function hmbProjectAuthoredSourceSlots(ui, source, importSlots) {
  if (source.image_asset.order_managed) {
    const imageSlots = hmbMovedSourceSlots(ui.images, source.images,
      row => clean(row.asset_source_uid || row.source_uid || row.asset_library_id),
      importSlots);
    remapSourceReferencesInTextFields(ui, imageSlots, "image");
  }
  if (!source.picker.order_managed) return;
  const slots = hmbMovedSourceSlots(ui.videos, source.videos, row => clean(row.video_uid || row.source_uid));
  if (!slots.size) return;
  remapSourceReferencesInTextFields(ui, slots, "video");
  // Only these authored fields cross the revision boundary. Measured frame
  // bindings and automatic Picker metadata already belong to the source.
  ui.images.forEach(image => {
    image.binding_video_slots = image.binding_video_slots.map((slot, index) => {
      if (!slots.has(slot)) return slot;
      const next = slots.get(slot);
      if (next) return next;
      image.color_picks[index] = "";
      return 1;
    });
    image.marker_video = image.binding_video_slots[0] || 1;
    image.preview_marker = remapSourceReferences(image.preview_marker, slots, "video");
  });
  const heights = {};
  for (const [key, height] of Object.entries(ui.ui.textarea_heights)) {
    const match = /^video:(\d+):keep_out$/.exec(key);
    const oldSlot = match && Number(match[1]);
    if (!slots.has(oldSlot)) heights[key] = height;
    else if (slots.get(oldSlot)) heights[`video:${slots.get(oldSlot)}:keep_out`] = height;
  }
  ui.ui.textarea_heights = heights;
}

function hmbPromptCloneRangeField(value) {
  if (value === undefined) return undefined;
  try { return JSON.parse(JSON.stringify(value)); } catch (_error) { return value; }
}

function hmbPromptCopyUiFields(target, source, fields) {
  if (!target || !source) return;
  fields.forEach((field) => {
    if (!Object.prototype.hasOwnProperty.call(source, field)) return;
    target[field] = hmbPromptCloneRangeField(source[field]);
  });
}

function hmbPromptImageHasAuthority(item) {
  return Boolean(
    item?.asset_managed
    || clean(item?.asset_source_uid)
    || clean(item?.asset_library_id)
    || clean(item?.asset_id)
    || clean(item?.asset_path)
  );
}

function hmbPromptImageTaxonomyIsVerified(item) {
  return Boolean(
    item?.asset_verified
    && clean(item?.asset_source_kind).toLowerCase() === "project"
  );
}

function hmbPromptUsesRegisteredImageDefault(item, field) {
  if (!item?.asset_managed || !hmbPromptImageTaxonomyIsVerified(item)) return false;
  const registration = item.asset_registration;
  let defaultValue;
  if (field === "image_sub_type") {
    if (!registration && !clean(item.asset_image_main_type_candidate)) return false;
    const candidate = registration?.image_sub_type ?? item.asset_image_sub_type_candidate;
    defaultValue = candidate === "Analysis" ? "" : clean(candidate);
  } else if (field === "custom_source_type") {
    if (!registration) return false;
    defaultValue = clean(registration.custom_source_type);
  } else {
    defaultValue = clean(item.asset_default_target);
    if (!defaultValue) return false;
  }
  return clean(item[field]) === defaultValue;
}

function hmbPromptVideoHasAuthority(item) {
  return Boolean(
    item?.picker_managed
    || clean(item?.video_uid)
    || clean(item?.source_uid)
  );
}

function hmbPromptOnlyIntentMatchesSourceAuthority(uiState, sourceState) {
  if (!hmbPromptVerifiedShotCatalog(uiState).length) return false;
  const uiRouting = normalizeShotCatalogRouting(uiState?.image_asset?.shot_catalog_routing);
  const sourceRouting = normalizeShotCatalogRouting(sourceState?.image_asset?.shot_catalog_routing);
  return Boolean(
    uiRouting.publisher_instance_uuid
    && uiRouting.publisher_instance_uuid === sourceRouting.publisher_instance_uuid
    && uiRouting.channel_uuid
    && uiRouting.channel_uuid === sourceRouting.channel_uuid
  );
}

function hmbMergePromptShotDocumentRevisions(sourceDocuments, uiDocuments) {
  const merged = { ...sourceDocuments };
  const parse = raw => { try { const value = JSON.parse(raw); return value && typeof value === "object" && !Array.isArray(value) ? value : null; } catch { return null; } };
  const revision = (document, key) => { const value = Number(document?.[key] || 0); return Number.isFinite(value) ? Math.max(0, Math.min(MAX_SOURCE_SYNC_REVISION, Math.trunc(value))) : 0; };
  Object.entries(uiDocuments).forEach(([key, incoming]) => {
    const existing = merged[key];
    if (existing === undefined) { merged[key] = incoming; return; }
    if (existing === incoming) return;
    const source = parse(existing), ui = parse(incoming);
    if (!ui) return;
    const sourceUi = revision(source, UI_EDIT_REVISION_KEY), incomingUi = revision(ui, UI_EDIT_REVISION_KEY);
    if (!source || incomingUi > sourceUi || (incomingUi === sourceUi
      && revision(ui, "source_sync_revision") > revision(source, "source_sync_revision"))) merged[key] = incoming;
  });
  return merged;
}

export function hmbMergePromptRevisionAxes(sourceState, uiState) {
  const source = normalizeState(sourceState || {});
  const ui = normalizeState(uiState || {});
  if (source.multi_shot_enabled && ui.multi_shot_enabled) {
    const documents = hmbMergePromptShotDocumentRevisions(source.shot_documents, ui.shot_documents);
    source.shot_documents = documents;
    if (hmbPromptDocumentKey(source.shot) !== hmbPromptDocumentKey(ui.shot)
      && hmbPromptVerifiedShotCatalog(source).some(shot => shot.shot_uuid === ui.shot.shot_uuid
        && shot.channel_uuid === ui.shot.channel_uuid)) {
      hmbSwitchPromptShot(source, ui.shot.shot_uuid);
    }
    source.shot_documents = documents;
  }
  // A source-only restore may choose an archived UUID while the previous UI
  // body is unbound/deleted. Authoring follows its exact document identity;
  // valid concurrent UI Shot switches were materialized above before merging.
  const authoredUi = source.multi_shot_enabled && ui.multi_shot_enabled
    && hmbPromptDocumentKey(source.shot) !== hmbPromptDocumentKey(ui.shot) ? source : ui;
  const importSlots = new Map();
  if (authoredUi !== source && hmbPromptDocumentKey(authoredUi.shot) === hmbPromptDocumentKey(source.shot)) {
    hmbProjectAuthoredSourceSlots(authoredUi, source, importSlots);
  }
  hmbReconcilePromptSourceIdentities(authoredUi, source);
  const uiImages = new Map();
  authoredUi.images.forEach((item, index) => {
    const identity = hmbPromptFrameRangeIdentity(item, index);
    if (!uiImages.has(identity)) uiImages.set(identity, item);
  });
  source.images.forEach((item, index) => {
    let uiItem = uiImages.get(hmbPromptFrameRangeIdentity(item, index));
    if (!uiItem && importSlots.get(item.asset_import_source_uid) === index + 1) {
      uiItem = uiImages.get(`image-uid:${item.asset_import_source_uid}`);
    }
    if (!uiItem) return;
    const registrationChanged = item.asset_registration &&
      JSON.stringify(item.asset_registration) !== JSON.stringify(uiItem.asset_registration);
    const fields = [...HMB_PROMPT_IMAGE_UI_FIELDS, "image_sub_type", "custom_source_type"];
    hmbPromptCopyUiFields(item, uiItem, registrationChanged ? fields.filter(field =>
      !["owner", "image_sub_type", "custom_source_type"].includes(field) ||
      !hmbPromptUsesRegisteredImageDefault(uiItem, field)) : fields);
    if (!hmbPromptImageHasAuthority(item)) {
      item.label = hmbPromptCloneRangeField(uiItem.label);
    }
    if (!hmbPromptImageTaxonomyIsVerified(item)) {
      hmbPromptCopyUiFields(item, uiItem, HMB_PROMPT_MANUAL_IMAGE_UI_FIELDS);
    }
  });
  const uiVideos = new Map();
  authoredUi.videos.forEach((item, index) => {
    const identity = hmbPromptVideoRevisionIdentity(item, index);
    if (!uiVideos.has(identity)) uiVideos.set(identity, item);
  });
  source.videos.forEach((item, index) => {
    const identity = hmbPromptVideoRevisionIdentity(item, index);
    const uiItem = uiVideos.get(identity);
    if (!uiItem) return;
    hmbPromptCopyUiFields(item, uiItem, HMB_PROMPT_VIDEO_UI_FIELDS);
    if (!hmbPromptVideoHasAuthority(item)) {
      item.label = hmbPromptCloneRangeField(uiItem.label);
    }
  });
  source.text = hmbPromptCloneRangeField(authoredUi.text) || source.text;
  if (authoredUi.analysis_generated_text) {
    source.analysis_generated_text = { ...authoredUi.analysis_generated_text };
  }
  source.sound_overlays = hmbPromptCloneRangeField(authoredUi.sound_overlays) || {};
  source.sound_direction = authoredUi.sound_direction || "";
  if (typeof authoredUi.sound_prompt === "string") source.sound_prompt = authoredUi.sound_prompt;
  else delete source.sound_prompt;
  source.ui = hmbPromptCloneRangeField(authoredUi.ui) || source.ui;
  // Connected-source parsing owns these diagnostics. Keep the newest source
  // generation instead of replacing it with an older dashboard snapshot.
  source.picker = source.picker && typeof source.picker === "object" ? source.picker : {};
  source.picker.slot_suppressions = hmbPromptCloneRangeField(
    authoredUi?.picker?.slot_suppressions,
  ) || {};
  const selectedShotUuid = clean(ui?.shot?.shot_uuid);
  if (!selectedShotUuid) {
    if (hmbPromptOnlyIntentMatchesSourceAuthority(ui, source)) {
      source.shot = normalizeShotSelection({});
    }
  } else {
    const selectedShot = hmbPromptVerifiedShotCatalog(source)
      .find((shot) => clean(shot.shot_uuid) === selectedShotUuid
        && clean(shot.channel_uuid) === clean(ui?.shot?.channel_uuid));
    if (selectedShot) {
      // A retained catalog may be ahead of or behind the verified media rows.
      // Keep the source's selections when the authored edit stays on that Shot.
      const sameShot = source.shot.shot_uuid === selectedShot.shot_uuid
        && source.shot.channel_uuid === selectedShot.channel_uuid;
      source.shot = normalizeShotSelection(sameShot
        ? {...selectedShot, selected_source_uids:source.shot.selected_source_uids}
        : selectedShot);
    }
  }
  source.source_sync_revision = Math.max(
    normalizeSourceSyncRevision(source.source_sync_revision),
    normalizeSourceSyncRevision(ui.source_sync_revision),
  );
  source[UI_EDIT_REVISION_KEY] = Math.max(
    normalizeUiEditRevision(source[UI_EDIT_REVISION_KEY]),
    normalizeUiEditRevision(ui[UI_EDIT_REVISION_KEY]),
  );
  return normalizeState(source);
}

function hmbPromptArchivedDocumentsEqual(left, right) {
  const leftKeys = Object.keys(left);
  const rightKeys = Object.keys(right);
  // Archived documents are already serialized. Compare their immutable bytes
  // without quoting the entire archive again, including canonical key order.
  return leftKeys.length === rightKeys.length
    && leftKeys.every((key, index) => key === rightKeys[index] && left[key] === right[key]);
}

function hmbPromptCanonicalStatesEqual(left, right) {
  const { shot_documents: leftDocuments, disabled: _leftDisabled, ...leftBody } = left;
  const { shot_documents: rightDocuments, disabled: _rightDisabled, ...rightBody } = right;
  return hmbPromptArchivedDocumentsEqual(leftDocuments, rightDocuments)
    && JSON.stringify(leftBody) === JSON.stringify(rightBody);
}

const HMB_PROMPT_SNAPSHOT_COMPARISONS = new WeakMap();

function hmbPromptSerializedSnapshotMatches(container, snapshot, incoming) {
  const taxonomy = JSON.stringify(incoming.image_taxonomy);
  let comparison = HMB_PROMPT_SNAPSHOT_COMPARISONS.get(container);
  if (comparison?.snapshot !== snapshot || comparison.taxonomy !== taxonomy) {
    const { shot_documents: documents, disabled: _disabled, ...body } = hmbReadPromptPaintedValue(snapshot);
    comparison = { snapshot, taxonomy: JSON.stringify(body.image_taxonomy), documents, body: JSON.stringify(body) };
    HMB_PROMPT_SNAPSHOT_COMPARISONS.set(container, comparison);
  }
  // The incoming state was just normalized. Reuse the immutable comparison
  // only when it would leave the same taxonomy and palettes active.
  const { shot_documents: documents, disabled: _disabled, ...body } = incoming;
  return hmbPromptArchivedDocumentsEqual(comparison.documents, documents)
    && comparison.body === JSON.stringify(body);
}

function hmbPromptRevisionDisposition(container, nextProps, incomingState) {
  if (!container || !incomingState) return "unknown";
  const currentRouting = container.__hmbPromptCurrentShotCatalogRouting;
  const incomingRouting = incomingState?.image_asset?.shot_catalog_routing;
  if (hmbPromptPublisherChanged(currentRouting, incomingRouting)) {
    // Native props identified a different publisher. Its source/UI revisions
    // restart independently. An echo from the just-replaced owner can arrive
    // in the same browser turn before its old host callbacks have drained.
    container.__hmbPromptPreviousPublisher = currentRouting;
    hmbPromptLifecycleFrame(container, () => {
      if (container.__hmbPromptPreviousPublisher === currentRouting) delete container.__hmbPromptPreviousPublisher;
    });
    return "authoritative";
  }
  if (hmbPromptShotCatalogRoutingIsStale(
    container.__hmbPromptCurrentShotCatalogRouting,
    incomingState?.image_asset?.shot_catalog_routing,
  )) return "stale";
  const hasCurrentSourceRevision = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbPromptCurrentSourceSyncRevision",
  );
  const incomingSourceRevision = normalizeSourceSyncRevision(
    incomingState.source_sync_revision,
  );
  const currentSourceRevision = normalizeSourceSyncRevision(
    container.__hmbPromptCurrentSourceSyncRevision,
  );
  const hasCurrentUiRevision = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbPromptCurrentUiEditRevision",
  );
  const hasLatestLocalUiRevision = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbPromptLatestLocalUiEditRevision",
  );
  const hasUiRevision = hasCurrentUiRevision || hasLatestLocalUiRevision;
  const latestUiRevision = Math.max(
    normalizeUiEditRevision(container.__hmbPromptCurrentUiEditRevision),
    normalizeUiEditRevision(container.__hmbPromptLatestLocalUiEditRevision),
  );
  const incomingUiRevision = normalizeUiEditRevision(
    incomingState[UI_EDIT_REVISION_KEY],
  );
  const sourceDirection = hasCurrentSourceRevision
    ? Math.sign(incomingSourceRevision - currentSourceRevision)
    : 0;
  const uiDirection = hasUiRevision
    ? Math.sign(incomingUiRevision - latestUiRevision)
    : 0;
  if (sourceDirection > 0) {
    // Merge the UI-owned Range/text fields even at equal UI clocks. Whether
    // that merge needs transport is decided from its canonical result below;
    // an unchanged ACK is never another authored edit.
    return hasUiRevision && uiDirection <= 0 ? "merge" : "authoritative";
  }
  if (sourceDirection < 0) return uiDirection > 0 ? "merge" : "stale";
  if (uiDirection > 0) return "authoritative";
  if (uiDirection < 0) return "stale";

  // Revision equality is an acknowledgement contract, not permission to
  // replace a newer optimistic control value. A semantically different
  // payload at the same two clocks is necessarily a delayed/stale echo.
  if (hasCurrentSourceRevision && hasUiRevision) {
    const pending = container.__hmbPromptLibraryInteractionCommit;
    const snapshot = container.__hmbPromptLatestLocalStateValue || container.__hmbPromptLastPaintedValue;
    const pendingEdit = pending && !pending.cancelled;
    try {
      if (pendingEdit || typeof snapshot !== "string" || snapshot !== nextProps.value) {
        // A navigation checkpoint owns its serialized body and archived document
        // strings. Its identity is stable until the next checkpoint is created.
        const currentMatches = !pendingEdit && (typeof snapshot === "string" || typeof snapshot?.body === "string")
          ? hmbPromptSerializedSnapshotMatches(container, snapshot, incomingState)
          : hmbPromptCanonicalStatesEqual(
            pendingEdit ? normalizeState(pending.state) : hmbReadPromptPaintedValue(snapshot),
            incomingState,
          );
        if (!currentMatches) return "stale";
      }
    } catch (_error) {}
  }

  // Disabled is host-owned, but an old source/UI payload must never roll back
  // live selections just because it carries a newer disabled flag. The caller
  // applies that flag without replacing the serialized state.
  const hasCurrentDisabled = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbPromptCurrentDisabled",
  );
  if (
    hasCurrentDisabled
    && Boolean(nextProps?.disabled) !== Boolean(container.__hmbPromptCurrentDisabled)
  ) return "disabled-only";
  return hasUiRevision ? "current" : "unknown";
}

function hmbPromptStateEchoMatches(item, incoming, disabled) {
  return Boolean(
    item
    && incoming === item.value
    && Boolean(disabled) === Boolean(item.disabled)
  );
}

function hmbPromptDirtySnapshot(container) {
  const dirty = container && container.__hmbPromptLibraryDirtyText;
  return dirty instanceof Map
    ? new Map([...dirty.entries()].map(([key, entry]) => [key, { ...entry }]))
    : new Map();
}

function hmbRegisterPendingPromptStateEcho(container, value, disabled, publicationToken) {
  if (!container) return;
  const now = Date.now();
  const pending = {
    value,
    disabled: Boolean(disabled),
    publicationToken,
    expiresAt: now + HMB_PROMPT_LOCAL_ECHO_TTL_MS,
    remainingEchoes: HMB_PROMPT_LOCAL_ECHO_MAX_CONSUMES,
  };
  try {
    const prior = Array.isArray(container.__hmbPromptPendingLocalValues)
      ? container.__hmbPromptPendingLocalValues
      : [];
    const queue = prior.filter((item) => hmbPendingPromptEchoIsLive(item, now));
    const tail = queue[queue.length - 1];
    if (tail && tail.value === pending.value && Boolean(tail.disabled) === pending.disabled) {
      queue[queue.length - 1] = pending;
    } else {
      queue.push(pending);
    }
    container.__hmbPromptPendingLocalValues = queue.slice(-HMB_PROMPT_LOCAL_ECHO_QUEUE_LIMIT);
    if (container.__hmbPromptPendingLocalTimer) {
      clearTimeout(container.__hmbPromptPendingLocalTimer);
    }
    container.__hmbPromptPendingLocalTimer = setTimeout(() => {
      hmbClearPendingPromptStateEchoes(container);
    }, HMB_PROMPT_LOCAL_ECHO_TTL_MS);
  } catch (_error) {}
}

function hmbRemovePendingPromptStateEcho(container, publicationToken) {
  if (!container) return;
  const queue = (Array.isArray(container.__hmbPromptPendingLocalValues)
    ? container.__hmbPromptPendingLocalValues
    : []).filter((item) => item?.publicationToken !== publicationToken);
  try {
    if (container.__hmbPromptPendingLocalTimer) {
      clearTimeout(container.__hmbPromptPendingLocalTimer);
    }
  } catch (_error) {}
  if (!queue.length) {
    hmbClearPendingPromptStateEchoes(container);
    return;
  }
  container.__hmbPromptPendingLocalValues = queue;
  container.__hmbPromptPendingLocalTimer = setTimeout(() => {
    hmbClearPendingPromptStateEchoes(container);
  }, HMB_PROMPT_LOCAL_ECHO_TTL_MS);
}

function hmbRestorePromptDirtySnapshot(container, dirtySnapshot) {
  if (!container) return;
  const restored = dirtySnapshot instanceof Map ? new Map(dirtySnapshot) : new Map();
  const current = container.__hmbPromptLibraryDirtyText;
  if (current instanceof Map) {
    current.forEach((entry, key) => restored.set(key, entry));
  }
  if (restored.size) container.__hmbPromptLibraryDirtyText = restored;
  container.__hmbPromptLibraryCommitPending = true;
}

function hmbSetPromptPublicationStatus(container, message = "", detail = "") {
  const status = container?.querySelector?.("[data-prompt-publication-status]");
  if (!status) return false;
  const raw = String(message || "");
  const text = Object.hasOwn(HMB_UI_KO, raw) ? HMB_UI_KO[raw] : raw;
  status.textContent = text;
  status.setAttribute?.("data-state", text ? "error" : "idle");
  status.setAttribute?.("title", text ? String(detail?.message || detail || text) : "");
  return true;
}

function hmbReportPromptPublicationFailure(container, error, publicationToken, status) {
  const message = String(error?.message || error || "Prompt state publication failed");
  if (container) {
    container.__hmbPromptLibraryLastPublishError = {
      message,
      publicationToken,
      at: Date.now(),
    };
  }
  hmbSetPromptPublicationStatus(container, status, error);
  try { console?.error?.("[HMBPromptLibrary] state publication failed", error); } catch (_e) {}
}

const hmbPublishedPromptInputs = new WeakMap();

// Compare against the actual normalized value. A trimmed label or a change
// to its presence flag can still require the existing change/blur handler.
function hmbPromptInputValue(state, field) {
  const {textKey, soundField, soundInstance, field: name} = field.dataset;
  if (textKey) return state.text?.[textKey];
  if (soundField === "prompt") return hmbAuthoredSoundPrompt(state, soundInstance || "");
  if (name !== "label" && name !== "keep_out") return;
  const row = field.closest(".source-row")?.dataset;
  const source = (row?.kind === "image" ? state.images : state.videos)?.[row?.index];
  if (name === "label" && source?.present !== Boolean(field.value.trim())) return;
  return source?.[name];
}

function hmbPublishPromptStateValue(
  container,
  props,
  state,
  value,
  registerEcho = false,
  retryBudget = 1,
  onFinalFailure = null,
  transportValue = value,
  textInput = null,
) {
  hmbClearPromptTransportRetry(container);
  const publicationToken = ++hmbPromptPublicationSequence;
  const dirtySnapshot = hmbPromptDirtySnapshot(container);
  const receipt = textInput && textInput.ownerDocument?.activeElement === textInput
    && container?.contains?.(textInput) && hmbPromptInputValue(state, textInput) === textInput.value
    ? {publicationToken, identity: hmbTextControlIdentity(textInput), value: textInput.value,
      shot: hmbPromptDocumentKey(state.shot), ui: state[UI_EDIT_REVISION_KEY], source: state.source_sync_revision}
    : null;
  const canPublish = typeof props?.onChange === "function";
  if (container) container.__hmbPromptLibraryPublicationOwner = publicationToken;
  hmbClearPromptDirtyText(container);
  if (canPublish && registerEcho) {
    hmbRegisterPendingPromptStateEcho(
      container,
      value,
      Boolean(props?.disabled),
      publicationToken,
    );
  }
  const fail = (error) => {
    // Even a superseded failure owns its exact echo entry. Removing that token
    // cannot disturb a newer publication and prevents a failed stale payload
    // from being mistaken for a later authoritative host echo.
    if (canPublish && registerEcho) hmbRemovePendingPromptStateEcho(container, publicationToken);
    if (!container || container.__hmbPromptLibraryPublicationOwner !== publicationToken) {
      return false;
    }
    hmbRestorePromptDirtySnapshot(container, dirtySnapshot);
    const willRetry = canPublish && retryBudget > 0 && typeof setTimeout === "function";
    const status = canPublish
      ? uiText(state, willRetry ? "Save failed · retrying…" : "Save failed")
      : uiText(state, "Editor save connection unavailable");
    hmbReportPromptPublicationFailure(container, error, publicationToken, status);
    if (willRetry) {
      const timer = setTimeout(() => {
        if (container.__hmbPromptLibraryTransportRetryTimer !== timer) return;
        container.__hmbPromptLibraryTransportRetryTimer = null;
        if (container.__hmbPromptLibraryPublicationOwner !== publicationToken) return;
        // This exact retry now owns the pending dirty snapshot. Clear the
        // failure marker before publishing; another failure restores it.
        container.__hmbPromptLibraryCommitPending = false;
        hmbPublishPromptStateValue(
          container,
          props,
          state,
          value,
          registerEcho,
          retryBudget - 1,
          onFinalFailure,
          transportValue,
          textInput,
        );
      }, HMB_PROMPT_TRANSPORT_RETRY_MS);
      container.__hmbPromptLibraryTransportRetryTimer = timer;
    } else if (typeof onFinalFailure === "function") {
      try { onFinalFailure(error, publicationToken); } catch (_error) {}
    }
    return false;
  };
  const succeed = result => {
    if (container?.__hmbPromptLibraryPublicationOwner === publicationToken) {
      // The host's void callback completes by returning or resolving. Do not
      // infer success from an opaque result when deciding to skip a blur.
      if (receipt && (result === undefined || result === true || (Number.isSafeInteger(result) && result > 0))) {
        hmbPublishedPromptInputs.set(textInput, receipt);
      }
      delete container.__hmbPromptLibraryLastPublishError;
      hmbSetPromptPublicationStatus(container, "");
    }
    return true;
  };
  if (!canPublish) return fail(new Error(uiText(state, "Editor save connection unavailable")));
  try {
    const result = props.onChange(transportValue);
    if (result && typeof result.then === "function") {
      Promise.resolve(result).then(succeed, fail);
    } else {
      succeed(result);
    }
  } catch (error) {
    fail(error);
  }
  return publicationToken;
}

export function hmbEmitLocalPromptState(container, props, state, onFinalFailure = null, publicationOptions = null) {
  // A direct publication supersedes any paint-first interaction batch. The
  // live state object already includes those edits, so a second delayed echo
  // would only add latency and a possible stale repaint.
  const pendingInteraction = container?.__hmbPromptLibraryInteractionCommit;
  const pendingFinalFailure = (
    pendingInteraction
    && !pendingInteraction.cancelled
    && typeof pendingInteraction.onFinalFailure === "function"
  ) ? pendingInteraction.onFinalFailure : null;
  const finalFailureHandlers = [pendingFinalFailure, onFinalFailure]
    .filter((handler, index, handlers) => (
      typeof handler === "function" && handlers.indexOf(handler) === index
    ));
  hmbClearPromptInteractionCommit(container);
  const revisionBaseline = {
    stateUiEditRevision: state?.[UI_EDIT_REVISION_KEY],
    latestLocalValue: container?.__hmbPromptLatestLocalStateValue,
    currentUiEditRevision: container?.__hmbPromptCurrentUiEditRevision,
    latestLocalUiEditRevision: container?.__hmbPromptLatestLocalUiEditRevision,
    currentSourceSyncRevision: container?.__hmbPromptCurrentSourceSyncRevision,
    currentDisabled: container?.__hmbPromptCurrentDisabled,
  };
  const reconcileOnly = publicationOptions?.reconcileOnly === true;
  if (container && !reconcileOnly) hmbPromptLastAuthoredPublication.set(container, performance.now());
  const nextUiEditRevision = reconcileOnly ? Math.max(
    normalizeUiEditRevision(state?.[UI_EDIT_REVISION_KEY]),
    normalizeUiEditRevision(container?.__hmbPromptCurrentUiEditRevision),
    normalizeUiEditRevision(container?.__hmbPromptLatestLocalUiEditRevision),
  ) : hmbNextPromptUiEditRevision(container, state);
  if (state && typeof state === "object") {
    state[UI_EDIT_REVISION_KEY] = nextUiEditRevision;
  }
  const navigationOnly = container?.__hmbPromptNavigationOnlyState === state;
  delete container?.__hmbPromptNavigationOnlyState;
  const { disabled: _navigationDisabled, ...navigationState } = navigationOnly ? state : {};
  const normalized = navigationOnly ? navigationState : normalizeState(state);
  normalized[UI_EDIT_REVISION_KEY] = nextUiEditRevision;
  hmbStorePromptShotDocument(normalized);
  if (state?.multi_shot_enabled) state.shot_documents = normalized.shot_documents;
  const serialized = JSON.stringify(normalized);
  const transportValue = publicationOptions?.nativeNodeResize
    ? JSON.stringify({...normalized, __hmb_prompt_node_resize__: publicationOptions.nativeNodeResize}) : serialized;
  let reconciliations = null;
  if (reconcileOnly && container) {
    reconciliations = container.__hmbPromptReconciledPublications;
    if (!(reconciliations instanceof Set)) container.__hmbPromptReconciledPublications = reconciliations = new Set();
    // Exact retries remain owned by hmbPublishPromptStateValue. A second
    // retained-mode ACK must not independently submit the same reconciliation.
    if (reconciliations.has(serialized)) return true;
    reconciliations.add(serialized);
    // Older clocks are already rejected by the durable revision guards; only
    // the two in-flight/recent exact snapshots need a strong string reference.
    while (reconciliations.size > 2) reconciliations.delete(reconciliations.values().next().value);
  }
  if (container) {
    if (navigationOnly) container.__hmbPromptNavigationEcho = {
      value: serialized, state, uiRevision: nextUiEditRevision,
      sourceRevision: state.source_sync_revision,
    };
    else delete container.__hmbPromptNavigationEcho;
  }
  if (container) {
    try {
      container.__hmbPromptLatestLocalStateValue = serialized;
    } catch (_error) {}
  }
  hmbRememberPromptRevisionState(
    container,
    normalized,
    Boolean(props?.disabled),
    true,
  );
  const restoreRejectedRevision = (error, publicationToken) => {
    reconciliations?.delete(serialized);
    // A transport rejection is not host authority. Re-admit the exact
    // pre-edit backend revision so its next retained-mode props update can
    // repaint the optimistic control instead of being discarded as stale.
    if (state && typeof state === "object") {
      state[UI_EDIT_REVISION_KEY] = normalizeUiEditRevision(
        revisionBaseline.currentUiEditRevision
          ?? revisionBaseline.stateUiEditRevision,
      );
    }
    if (container) {
      container.__hmbPromptLatestLocalStateValue = revisionBaseline.latestLocalValue;
      delete container.__hmbPromptNavigationEcho;
      container.__hmbPromptCurrentUiEditRevision = normalizeUiEditRevision(
        revisionBaseline.currentUiEditRevision,
      );
      container.__hmbPromptLatestLocalUiEditRevision = normalizeUiEditRevision(
        revisionBaseline.latestLocalUiEditRevision,
      );
      container.__hmbPromptCurrentSourceSyncRevision = normalizeSourceSyncRevision(
        revisionBaseline.currentSourceSyncRevision,
      );
      container.__hmbPromptCurrentDisabled = Boolean(
        revisionBaseline.currentDisabled,
      );
    }
    for (const handler of finalFailureHandlers) {
      try { handler(error, publicationToken); } catch (_error) {}
    }
  };
  return hmbPublishPromptStateValue(
    container,
    props,
    normalized,
    serialized,
    true,
    1,
    restoreRejectedRevision,
    transportValue,
    publicationOptions?.textInput,
  );
}

function hmbReadPromptPaintedValue(value) {
  if (value && typeof value.body === "string") {
    try {
      return parseValue({ ...JSON.parse(value.body), shot_documents: value.documents });
    } catch (_error) {}
  }
  return parseValue(value);
}

// Structural source edits must repaint from their own local state. Griptape
// does not guarantee an immediate props echo when PromptLibrary is used by
// itself, so waiting for a Picker/Asset update makes added rows appear queued.
// Paint first, then register/persist the canonical local echo. A synchronous
// host echo is still consumed, while the user sees the structural result before
// any retained-mode transaction can delay the feedback.
export function hmbCommitLocalPromptStructure(container, props, state, remount, paint = null) {
  if (!container?.__hmbPromptShotSwitchInProgress) delete container?.__hmbPromptNavigationOnlyState;
  hmbClearImmediateStateCommit(container);
  if (!container?.__hmbPromptShotSwitchInProgress) hmbCaptureUiBeforeStateEmit(container, state);
  const rollbackValue = container?.__hmbPromptLastPaintedValue;
  const navigationOnly = container?.__hmbPromptNavigationOnlyState === state;
  const rollbackRevisionState = {
    currentUiEditRevision: container?.__hmbPromptCurrentUiEditRevision,
    latestLocalUiEditRevision: container?.__hmbPromptLatestLocalUiEditRevision,
    currentSourceSyncRevision: container?.__hmbPromptCurrentSourceSyncRevision,
    currentDisabled: container?.__hmbPromptCurrentDisabled,
  };
  let committedState = state;
  if (typeof paint === "function") {
    paint(state);
    try {
      if (navigationOnly) {
        // The inactive documents are already immutable strings. Keep the
        // rollback checkpoint independent of later edits without escaping
        // every archived document again, including before a first visit.
        const { shot_documents: documents, ...body } = state;
        container.__hmbPromptLastPaintedValue = { body: JSON.stringify(body), documents: { ...documents } };
      } else container.__hmbPromptLastPaintedValue = JSON.stringify(state);
    } catch (_e) {}
  } else if (typeof remount === "function") {
    // Only this synchronous repaint owns the capture above. Publication and
    // rollback must take a fresh snapshot of the editor that is mounted then.
    committedState = remount(null, false, false, { capturedUiFor: state }) || state;
  } else hmbRestoreSourceScroll(container);
  hmbSchedulePromptInteractionCommit(container, props, committedState, () => {
    if (!rollbackValue) return;
    const rollbackState = normalizeState(hmbReadPromptPaintedValue(rollbackValue));
    // The failed publication never became host authority. Restore the exact
    // pre-edit revision watermarks as well as the visible state; otherwise a
    // legitimate backend echo at the old revision is misclassified as stale
    // and its fresh callback is ignored after rollback.
    rollbackState[UI_EDIT_REVISION_KEY] = normalizeUiEditRevision(
      rollbackRevisionState.currentUiEditRevision
        ?? rollbackState[UI_EDIT_REVISION_KEY],
    );
    if (typeof remount === "function") {
      if (navigationOnly) {
        hmbRestorePromptShotInteraction(container, rollbackState);
        remount(rollbackState, false, true);
      } else remount(rollbackState);
    }
    hmbSetPromptPublicationStatus(
      container,
      uiText(rollbackState, "Save failed · previous state restored"),
      container.__hmbPromptLibraryLastPublishError?.message || "Prompt state publication failed",
    );
    container.__hmbPromptCurrentUiEditRevision = normalizeUiEditRevision(
      rollbackRevisionState.currentUiEditRevision
        ?? rollbackState[UI_EDIT_REVISION_KEY],
    );
    container.__hmbPromptLatestLocalUiEditRevision = normalizeUiEditRevision(
      rollbackRevisionState.latestLocalUiEditRevision
        ?? rollbackState[UI_EDIT_REVISION_KEY],
    );
    container.__hmbPromptCurrentSourceSyncRevision = normalizeSourceSyncRevision(
      rollbackRevisionState.currentSourceSyncRevision
        ?? rollbackState.source_sync_revision,
    );
    container.__hmbPromptCurrentDisabled = Boolean(
      rollbackRevisionState.currentDisabled ?? props?.disabled,
    );
  });
  return committedState;
}

export function hmbTakePromptRevisionMerge(container) {
  if (!container) return null;
  const merged = container.__hmbPromptPendingRevisionMerge;
  try { delete container.__hmbPromptPendingRevisionMerge; } catch (_error) {}
  return merged && typeof merged === "object" ? merged : null;
}

export function hmbConsumePendingPromptStateEcho(container, nextProps, currentState = null, parsedIncoming = null) {
  if (!container || !nextProps) return false;
  container.__hmbPromptLastConsumedEchoWasStale = false;
  try { delete container.__hmbPromptPendingRevisionMerge; } catch (_error) {}
  try { delete container.__hmbPromptPendingRevisionMergeNeedsPublication; } catch (_error) {}
  let incomingState = null;
  try {
    // parseValue already returns a canonical state. A second normalization
    // walks every image/video row again on each retained-mode props update.
    incomingState = parseValue(nextProps.value);
    if (parsedIncoming) parsedIncoming.state = incomingState;
  } catch (_error) {
    return false;
  }

  // Retained-mode hosts may echo two rapid local edits out of order, and may
  // do so after the short exact-echo queue has expired. The serialized UI edit
  // revision is the durable ordering contract: a lower revision at the same
  // source revision is stale regardless of callback latency. Source and UI are
  // independent writers: crossed clocks merge the newer source catalog with
  // the newer user-authored Range state instead of repainting stale Range OFF.
  const revisionDisposition = hmbPromptRevisionDisposition(
    container,
    nextProps,
    incomingState,
  );
  if (revisionDisposition === "disabled-only") return true;
  if (revisionDisposition === "stale") {
    container.__hmbPromptLastConsumedEchoWasStale = true;
    return true;
  }
  if (revisionDisposition === "merge") {
    let current = currentState && typeof currentState === "object"
      ? normalizeState(currentState)
      : null;
    if (!current) {
      const pending = container.__hmbPromptLibraryInteractionCommit;
      current = pending && !pending.cancelled ? pending.state : hmbReadPromptPaintedValue(
        container.__hmbPromptLatestLocalStateValue
          || container.__hmbPromptLastPaintedValue,
      );
    }
    const currentSourceRevision = normalizeSourceSyncRevision(
      current?.source_sync_revision,
    );
    const incomingSourceRevision = normalizeSourceSyncRevision(
      incomingState.source_sync_revision,
    );
    const currentUiRevision = normalizeUiEditRevision(
      current?.[UI_EDIT_REVISION_KEY],
    );
    const incomingUiRevision = normalizeUiEditRevision(
      incomingState[UI_EDIT_REVISION_KEY],
    );
    const sourceState = incomingSourceRevision > currentSourceRevision
      ? incomingState
      : current;
    const uiState = incomingUiRevision > currentUiRevision
      ? incomingState
      : current;
    container.__hmbPromptPendingRevisionMerge = hmbMergePromptRevisionAxes(
      sourceState,
      uiState,
    );
    container.__hmbPromptPendingRevisionMergeNeedsPublication = !hmbPromptCanonicalStatesEqual(
      container.__hmbPromptPendingRevisionMerge, incomingState,
    );
    hmbClearPendingPromptStateEchoes(container);
    return false;
  }
  if (revisionDisposition === "authoritative") {
    hmbClearPendingPromptStateEchoes(container);
    return false;
  }

  const pending = Array.isArray(container.__hmbPromptPendingLocalValues)
    ? container.__hmbPromptPendingLocalValues
    : [];
  if (!pending.length) return false;
  const incomingDisabled = Boolean(nextProps.disabled);
  const now = Date.now();
  const livePending = pending.filter((item) => hmbPendingPromptEchoIsLive(item, now));
  let matchIndex = livePending.findIndex((item) => hmbPromptStateEchoMatches(item, nextProps.value, incomingDisabled));
  if (matchIndex < 0 && livePending.length) {
    let incoming;
    try { incoming = JSON.stringify(incomingState); } catch (_error) { return false; }
    matchIndex = livePending.findIndex((item) => hmbPromptStateEchoMatches(item, incoming, incomingDisabled));
  }
  if (matchIndex < 0) {
    hmbClearPendingPromptStateEchoes(container);
    return false;
  }
  try {
    // A host may publish the same exact local value more than once. Keep only
    // a short counted allowance. Older queued values may be discarded here:
    // their lower serialized UI revisions identify them after any queue expiry.
    const matched = livePending[matchIndex];
    const configuredRemaining = Number(matched.remainingEchoes);
    const remaining = (Number.isFinite(configuredRemaining)
      ? Math.max(1, Math.trunc(configuredRemaining))
      : 1) - 1;
    const queue = livePending.slice(matchIndex);
    if (remaining > 0) {
      queue[0] = { ...matched, remainingEchoes: remaining };
    } else {
      queue.shift();
    }
    if (queue.length) {
      container.__hmbPromptPendingLocalValues = queue;
    } else {
      hmbClearPendingPromptStateEchoes(container);
    }
  } catch (_error) {}
  return true;
}

export function hmbConsumePendingFrameRangeEcho(container, nextProps) {
  return hmbConsumePendingPromptStateEcho(container, nextProps);
}

export function hmbApplyFrameRangeKeyboard(
  ranges,
  selectedIndex,
  key,
  modifiers = {},
  minimum = MIN_MANUAL_FRAME_NUMBER,
  maximum = MAX_MANUAL_FRAME_NUMBER,
) {
  const normalizedMinimum = normalizeFrameDomainEndpoint(minimum);
  const normalizedMaximum = normalizeFrameDomainEndpoint(maximum);
  const min = normalizedMinimum === null ? MIN_MANUAL_FRAME_NUMBER : normalizedMinimum;
  const max = normalizedMaximum === null ? MAX_MANUAL_FRAME_NUMBER : Math.max(min, normalizedMaximum);
  const current = normalizeFrameRanges(ranges)
    .map((range) => ({
      start: Math.max(min, Math.min(max, range.start)),
      end: Math.max(min, Math.min(max, range.end)),
    }))
    .filter((range) => range.end >= range.start);
  let selected = Number.isInteger(Number(selectedIndex)) ? Number(selectedIndex) : -1;
  if (selected < 0 || selected >= current.length) selected = current.length ? 0 : -1;
  const normalizedKey = key === "Spacebar" ? " " : String(key || "");
  const handledKeys = new Set([
    "Enter", " ", "Delete", "Backspace", "ArrowLeft", "ArrowRight", "Home", "End",
    "PageUp", "PageDown",
  ]);
  if (!handledKeys.has(normalizedKey)) {
    return { handled: false, changed: false, ranges: current, selectedIndex: selected };
  }
  if (normalizedKey === "Enter" && modifiers.altKey) {
    if (current.length >= MAX_FRAME_RANGES_PER_BINDING) {
      return { handled: true, changed: false, ranges: current, selectedIndex: selected };
    }
    const ordered = normalizeFrameRanges(current);
    const firstCandidate = selected >= 0
      ? Math.min(max, current[selected].end + (current[selected].end <= max - 2 ? 2 : 0))
      : min;
    const candidates = [firstCandidate, min];
    ordered.forEach((range) => {
      if (range.end <= max - 2) candidates.push(range.end + 2);
      if (range.start >= min + 2) candidates.push(range.start - 2);
    });
    const frame = candidates.find((candidate) => (
      candidate >= min
      && candidate <= max
      && current.every((range) => (
        candidate < range.start - 1 || candidate > range.end + 1
      ))
    ));
    if (frame == null) {
      return { handled: true, changed: false, ranges: current, selectedIndex: selected };
    }
    const next = normalizeFrameRanges([...current, { start: frame, end: frame }]);
    const nextSelected = next.findIndex((range) => range.start === frame && range.end === frame);
    return {
      handled: true,
      changed: next.length > current.length,
      ranges: next,
      selectedIndex: nextSelected >= 0 ? nextSelected : selected,
    };
  }
  if (["Enter", " "].includes(normalizedKey)) {
    if (selected >= 0) return { handled: true, changed: false, ranges: current, selectedIndex: selected };
    return {
      handled: true,
      changed: true,
      ranges: [{ start: min, end: min }],
      selectedIndex: 0,
    };
  }
  if (["PageUp", "PageDown"].includes(normalizedKey)) {
    if (!current.length) {
      return { handled: true, changed: false, ranges: current, selectedIndex: -1 };
    }
    const direction = normalizedKey === "PageUp" ? -1 : 1;
    return {
      handled: true,
      changed: false,
      ranges: current,
      selectedIndex: (selected + direction + current.length) % current.length,
    };
  }
  if (selected < 0) {
    return { handled: true, changed: false, ranges: current, selectedIndex: -1 };
  }
  if (["Delete", "Backspace"].includes(normalizedKey)) {
    const next = current.filter((_range, index) => index !== selected);
    return {
      handled: true,
      changed: true,
      ranges: next,
      selectedIndex: next.length ? Math.min(selected, next.length - 1) : -1,
    };
  }

  const next = current.map((range) => ({ ...range }));
  const range = next[selected];
  if (normalizedKey === "Home" || normalizedKey === "End") {
    const length = range.end - range.start;
    const start = normalizedKey === "Home" ? min : Math.max(min, max - length);
    next[selected] = { start, end: Math.min(max, start + length) };
  } else {
    const direction = normalizedKey === "ArrowLeft" ? -1 : 1;
    const amount = modifiers.shiftKey ? 10 : 1;
    if (modifiers.ctrlKey || modifiers.metaKey) {
      range.start = Math.max(min, Math.min(range.end, range.start + direction * amount));
    } else if (modifiers.shiftKey) {
      range.end = Math.min(max, Math.max(range.start, range.end + direction * amount));
    } else {
      const length = range.end - range.start;
      const start = Math.max(min, Math.min(max - length, range.start + direction * amount));
      range.start = start;
      range.end = start + length;
    }
  }
  const changed = JSON.stringify(next) !== JSON.stringify(current);
  return { handled: true, changed, ...mergePromptFrameTrack(next, selected) };
}

function hmbInstallFrameRangeInteractions(container, state, props, listeners) {
  const commitFrameState = (row, item) => {
    hmbClearImmediateStateCommit(container);
    hmbSyncFrameRangeRowDom(row, item, state);
    hmbRestoreSourceScroll(container);
    hmbSchedulePromptInteractionCommit(container, props, state);
  };
  const itemForElement = (element) => {
    const row = element && element.closest ? element.closest("[data-frame-binding-row]") : null;
    const index = row ? Number(row.getAttribute("data-index")) : -1;
    return { row, index, item: index >= 0 ? state.images[index] : null };
  };

  const changeHandler = (event) => {
    const target = event.target;
    if (!target || !target.closest) return;
    if (target.matches("[data-frame-range-toggle]")) {
      const { row, item } = itemForElement(target);
      if (!item) return;
      setFrameRangeEnabled(item, Boolean(target.checked));
      commitFrameState(row, item);
      return;
    }
    if (target.matches("[data-frame-domain-number]")) {
      const { row, item } = itemForElement(target);
      if (!item) return;
      const status = frameRangeUiStatus(state, item);
      const field = target.getAttribute("data-frame-domain-number");
      const nextValue = normalizeFrameDomainEndpoint(target.value);
      const startFrame = field === "start" ? nextValue : status.domainStart;
      const endFrame = field === "end" ? nextValue : status.domainEnd;
      storeCurrentFrameDomain(item, startFrame, endFrame);
      commitFrameState(row, item);
    }
  };

  const inputHandler = (event) => {
    const target = event.target;
    if (!target?.matches?.("[data-frame-domain-number]")) return;
    const { item } = itemForElement(target);
    if (!item) return;
    const intent = normalizeFrameRangeIntent(item.frame_range_intent, item);
    const field = target.getAttribute("data-frame-domain-number");
    const nextValue = normalizeFrameDomainEndpoint(target.value);
    storeCurrentFrameDomain(
      item,
      field === "start" ? nextValue : intent.start_frame,
      field === "end" ? nextValue : intent.end_frame,
    );
    hmbCaptureUiBeforeStateEmit(container, state);
    hmbScheduleImmediateStateCommit(container, props, state);
  };

  const blurHandler = (event) => {
    const target = event.target;
    if (!target?.matches?.("[data-frame-domain-number]")) return;
    const { row, item } = itemForElement(target);
    if (item) hmbSyncFrameRangeRowDom(row, item, state);
  };

  const keydownHandler = (event) => {
    const track = event.target && event.target.closest ? event.target.closest("[data-frame-track]") : null;
    if (!track || !container.contains(track)) return;
    const { row, item } = itemForElement(track);
    if (!item) return;
    const status = frameRangeUiStatus(state, item);
    if (!status.intent.enabled || !status.metadata) return;
    const result = hmbApplyFrameRangeKeyboard(
      status.ranges,
      Number(status.intent.selected_index),
      event.key,
      event,
      status.metadata.start_frame,
      status.metadata.end_frame,
    );
    if (!result.handled) return;
    event.preventDefault();
    event.stopPropagation();
    if (!result.changed && Number(status.intent.selected_index) === result.selectedIndex) return;
    storeCurrentFrameRanges(item, result.ranges, result.selectedIndex);
    commitFrameState(row, item);
  };

  const pointerDownHandler = (event) => {
    if (event.button != null && event.button !== 0) return;
    const track = event.target && event.target.closest ? event.target.closest("[data-frame-track]") : null;
    if (!track || !container.contains(track) || !track.classList.contains("editable")) return;
    const { row, item } = itemForElement(track);
    if (!item) return;
    const status = frameRangeUiStatus(state, item);
    if (!status.intent.enabled || !status.metadata) return;

    event.preventDefault();
    event.stopPropagation();
    container.__hmbPromptRangeDragCleanup?.();
    const metadata = status.metadata;
    const minimum = metadata.start_frame;
    const maximum = metadata.end_frame;
    const originalRanges = status.ranges.map((range) => ({ ...range }));
    const bar = event.target.closest(".frame-range-bar");
    const handle = event.target.closest("[data-frame-range-handle]");
    const rangeIndex = bar ? Number(bar.getAttribute("data-frame-range-index")) : -1;
    const mode = handle
      ? (handle.getAttribute("data-frame-range-handle") === "start" ? "resize-start" : "resize-end")
      : bar
        ? "move"
        : "create";
    // The track does not move during its gesture. Cache this layout read so a
    // burst of pointermove events cannot alternate layout reads and style
    // writes on the whole Prompt dashboard.
    const trackRect = track.getBoundingClientRect();
    const anchorFrame = frameFromPointer(event, track, minimum, maximum, trackRect);
    const anchorClientX = Number(event.clientX || 0);
    const pointerId = event.pointerId;
    let previewRanges = originalRanges.map((range) => ({ ...range }));
    let previewSelected = rangeIndex;
    let movedPixels = 0;
    let dragClosed = false;

    const moveHandler = (moveEvent) => {
      moveEvent.preventDefault();
      movedPixels = Math.max(movedPixels, Math.abs(Number(moveEvent.clientX || 0) - anchorClientX));
      const frame = frameFromPointer(moveEvent, track, minimum, maximum, trackRect);
      // Recompute from pointer-down each time so crossing a range and moving
      // away before release does not permanently consume that range.
      previewRanges = originalRanges.map((range) => ({ ...range }));
      previewSelected = rangeIndex;
      if (mode === "create") {
        previewRanges.push({ start: Math.min(anchorFrame, frame), end: Math.max(anchorFrame, frame) });
        previewSelected = previewRanges.length - 1;
      } else if (previewRanges[rangeIndex]) {
        const original = originalRanges[rangeIndex];
        if (mode === "move") {
          const length = original.end - original.start;
          const requestedStart = original.start + (frame - anchorFrame);
          const nextStart = Math.max(minimum, Math.min(maximum - length, requestedStart));
          previewRanges[rangeIndex] = { start: nextStart, end: nextStart + length };
        } else if (mode === "resize-start") {
          previewRanges[rangeIndex].start = Math.max(minimum, Math.min(original.end, frame));
        } else {
          previewRanges[rangeIndex].end = Math.min(maximum, Math.max(original.start, frame));
        }
      }
      const merged = mergePromptFrameTrack(previewRanges, previewSelected);
      if (merged.ranges.length > MAX_FRAME_RANGES_PER_BINDING) {
        previewRanges = originalRanges;
        previewSelected = status.intent.selected_index;
      } else {
        previewRanges = merged.ranges;
        previewSelected = merged.selectedIndex;
      }
      hmbScheduleFrameTrackPreview(
        container,
        track,
        previewRanges,
        metadata,
        previewSelected,
        `${previewRanges[previewSelected]?.start ?? anchorFrame}–${previewRanges[previewSelected]?.end ?? frame}`,
      );
    };

    const removeDocumentListeners = () => {
      if (dragClosed) return false;
      dragClosed = true;
      hmbClearScheduledFrameTrackPreview(container);
      document.removeEventListener("pointermove", moveHandler, true);
      document.removeEventListener("pointerup", upHandler, true);
      document.removeEventListener("pointercancel", cancelHandler, true);
      track.removeEventListener?.("lostpointercapture", cancelHandler);
      window.removeEventListener?.("blur", cancelHandler, true);
      document.removeEventListener?.("visibilitychange", visibilityHandler);
      try { track.releasePointerCapture?.(pointerId); } catch (_error) {}
      if (container.__hmbPromptRangeDragCleanup === cancelHandler) {
        delete container.__hmbPromptRangeDragCleanup;
      }
      return true;
    };
    const cancelHandler = () => {
      if (!removeDocumentListeners()) return;
      updateFrameTrackPreview(track, originalRanges, metadata, Number(status.intent.selected_index), status.status);
    };
    const visibilityHandler = () => {
      if (document.visibilityState === "hidden") cancelHandler();
    };
    const upHandler = (upEvent) => {
      if (!removeDocumentListeners()) return;
      if (mode === "create" && movedPixels < 6) {
        updateFrameTrackPreview(track, originalRanges, metadata, Number(status.intent.selected_index), status.status);
        return;
      }
      if (mode !== "create" && movedPixels < 3) {
        if (Number(status.intent.selected_index) === rangeIndex) {
          updateFrameTrackPreview(track, originalRanges, metadata, rangeIndex, status.status);
          return;
        }
        storeCurrentFrameRanges(item, originalRanges, rangeIndex);
        commitFrameState(row, item);
        return;
      }
      if (previewRanges === originalRanges) {
        updateFrameTrackPreview(track, originalRanges, metadata, previewSelected, status.status);
        return;
      }
      storeCurrentFrameRanges(item, previewRanges, previewSelected);
      commitFrameState(row, item);
    };

    container.__hmbPromptRangeDragCleanup = cancelHandler;
    try { track.setPointerCapture?.(event.pointerId); } catch (_error) {}
    document.addEventListener("pointermove", moveHandler, true);
    document.addEventListener("pointerup", upHandler, true);
    document.addEventListener("pointercancel", cancelHandler, true);
    track.addEventListener?.("lostpointercapture", cancelHandler);
    window.addEventListener?.("blur", cancelHandler, true);
    document.addEventListener?.("visibilitychange", visibilityHandler);
  };

  const bind = (element, eventName, handler) => {
    if (!element) return;
    element.addEventListener(eventName, handler);
    listeners.push([element, eventName, handler]);
  };
  // Bind Range behavior directly on its controls; the surrounding IMAGE
  // SOURCE BINDING background remains available to Griptape canvas gestures.
  container.querySelectorAll(
    "[data-frame-range-toggle], [data-frame-domain-number]",
  ).forEach((element) => bind(element, "change", changeHandler));
  container.querySelectorAll("[data-frame-domain-number]")
    .forEach((element) => {
      bind(element, "input", inputHandler);
      bind(element, "blur", blurHandler);
    });
  container.querySelectorAll("[data-frame-track]").forEach((track) => {
    bind(track, "keydown", keydownHandler);
    bind(track, "pointerdown", pointerDownHandler);
  });
}

function renderColorPickControls(item, state, renderColorOptions, deferColors, deferVideos) {
  const title = escapeHtml(uiText(state, "video_marker_source", "video marker source"));
  return `<div class="video-color-pick-wrap"><div class="color-pick-stack">${item.color_picks.map((pick, pickIndex) => `<div class="color-binding-entry"><select class="source-select image-video-index binding-video-index" data-field="binding_video_slots" data-binding-index="${pickIndex}"${deferVideos ? " data-hmb-video-options-pending" : ""} title="${title}" aria-label="${title}">${videoNumberOptions(state, item.binding_video_slots[pickIndex], deferVideos)}</select><select class="source-select color-pick-select" data-field="color_picks" data-color-index="${pickIndex}"${deferColors ? " data-hmb-color-options-pending" : ""} aria-label="${escapeHtml(uiText(state, "video_color_pick", "Video / Color Pick"))}">${renderColorOptions(pick)}</select></div>`).join("")}</div></div>`;
}

function videoNumberOptions(state, current, deferred) {
  const selection = hmbPromptVideoBindingSlotSelection(state, current);
  return options(deferred ? [selection.value] : selection.choices, selection.value, "—", state);
}

function promptImageOrderOwner(state) {
  const route = state.image_asset?.shot_routing?.publisher_instance_uuid
    ? state.image_asset.shot_routing : state.image_asset?.shot_catalog_routing;
  return state.shot?.shot_uuid && route?.channel_uuid === state.shot.channel_uuid
    && route.publisher_instance_uuid && !state.manual_rebind?.required ? route : null;
}

function renderImageActions(item, state, index, imageCount) {
  if (item.asset_source_unavailable) {
    const label = escapeHtml(uiText(state, "delete_image_row", "Delete image source row"));
    return `<div class="source-actions"><button type="button" class="clear-source" title="${label}" aria-label="${label}">×</button></div>`;
  }
  const pickerActions = hmbImagePickerActionAvailability(state, item);
  const canRemove = pickerActions.canRemove;
  const canAdd = pickerActions.canAdd;
  const orderManaged = Boolean(state?.image_asset?.enabled && state?.image_asset?.order_managed);
  const rowManaged = Boolean(orderManaged && item?.asset_managed);
  const mayMove = !orderManaged || (rowManaged && promptImageOrderOwner(state));
  const canMoveUp = mayMove && index > 0;
  const canMoveDown = mayMove && index < Math.max(0, Number(imageCount || 0) - 1)
    && !state.images[index + 1]?.asset_source_unavailable;
  const orderTitle = !mayMove
    ? "Order is controlled by HMBImageAssetLibrary"
    : uiText(state, "move_image_up", "Move image up");
  const deleteLabel = rowManaged ? "Deselect this source in HMBImageAssetLibrary" : uiText(state, "delete_image_row", "Delete image source row");
  const downLabel = !mayMove ? "Order is controlled by HMBImageAssetLibrary" : uiText(state, "move_image_down", "Move image down");
  return `<div class="source-actions image-actions"><button class="clear-source" ${rowManaged ? "disabled" : ""} title="${escapeHtml(deleteLabel)}" aria-label="${escapeHtml(deleteLabel)}">X</button><span class="image-order-controls"><button class="move-image-up" ${canMoveUp ? "" : "disabled"} title="${escapeHtml(orderTitle)}" aria-label="${escapeHtml(orderTitle)}">▲</button><button class="move-image-down" ${canMoveDown ? "" : "disabled"} title="${escapeHtml(downLabel)}" aria-label="${escapeHtml(downLabel)}">▼</button></span><button class="remove-color-pick" ${canRemove ? "" : "disabled"} title="${escapeHtml(uiText(state, "remove_color_pick", "Remove Color Pick"))}" aria-label="${escapeHtml(uiText(state, "remove_color_pick", "Remove Color Pick"))}">-</button><button class="add-color-pick" ${canAdd ? "" : "disabled"} title="${escapeHtml(uiText(state, "add_color_pick", "Add Color Pick"))}" aria-label="${escapeHtml(uiText(state, "add_color_pick", "Add Color Pick"))}">+</button></div>`;
}

// Keep in sync with _hmb_common._PROMPT_LITERAL_SPANS.
const HMB_PROMPT_LITERAL_SPANS = /(^[ \t]*\[On-screen Text\][^\r\n]*|“[^“”]*”|‘(?:[a-z]’(?=[a-z])|[^‘’])*’|「[^「」]*」|『[^『』]*』|«[^«»]*»|"(?:\\.|[^"\\\r\n])*"|(?<![a-z0-9_])'(?:\\.|[a-z]'(?=[a-z])|[^'\\\r\n])*')/gim;

function remapSourceReferences(value, slotMap, kind) {
  const source = String(value == null ? "" : value);
  if (!source.includes("@") || !(slotMap instanceof Map) || !slotMap.size) return source;
  const references = kind === "video" ? /@video(\d+)(?!\d)/gi : /@image(\d+)(?!\d)/gi;
  const replace = (token, rawSlot) => {
    const slot = Number(rawSlot);
    if (!slotMap.has(slot)) return token;
    const nextSlot = Number(slotMap.get(slot) || 0);
    // Preserve a removed reference without allowing it to bind to a promoted
    // row that later inherits the old slot number.
    return nextSlot > 0 ? `@${kind}${nextSlot}` : `[deselected ${kind} source #${slot}]`;
  };
  return source.split(HMB_PROMPT_LITERAL_SPANS)
    .map((part, index) => index % 2 ? part : part.replace(references, replace)).join("");
}

function remapSourceReferencesInTextFields(state, slotMap, kind) {
  if (!state || !(slotMap instanceof Map) || !slotMap.size) return;
  for (const text of [state.text, state.analysis_generated_text]) {
    if (!text || typeof text !== "object") continue;
    Object.keys(text).forEach((key) => {
      if (key === "PRESERVED_TEXT") return;
      text[key] = remapSourceReferences(text[key], slotMap, kind);
    });
  }
  if (kind === "image") {
    const seenClips = new Set();
    for (const row of [...Object.values(state.sound_overlays || {}), ...(state.sound_sources || [])]) {
      for (const clip of row.ranges || []) {
        if (typeof clip.prompt !== "string" || seenClips.has(clip)) continue;
        clip.prompt = remapSourceReferences(clip.prompt, slotMap, kind);
        seenClips.add(clip);
      }
    }
  }
  (Array.isArray(state.videos) ? state.videos : []).forEach((item) => {
    if (!item || typeof item !== "object") return;
    item.keep_out = remapSourceReferences(item.keep_out, slotMap, kind);
  });
}

function renumberImageRows(images) {
  (Array.isArray(images) ? images : []).forEach((item, index) => {
    if (!item || typeof item !== "object") return;
    const slot = index + 1;
    item.slot = slot;
    item.token = `@image${slot}`;
    item.name = `IMAGE_${String(slot).padStart(2, "0")}`;
  });
}

export function swapImageRowsWithoutReset(state, firstIndex, secondIndex) {
  if (!state || !Array.isArray(state.images)) return false;
  if (firstIndex < 0 || secondIndex < 0 || firstIndex >= state.images.length || secondIndex >= state.images.length || firstIndex === secondIndex) return false;
  const firstSlot = firstIndex + 1;
  const secondSlot = secondIndex + 1;
  const temporary = state.images[firstIndex];
  state.images[firstIndex] = state.images[secondIndex];
  state.images[secondIndex] = temporary;
  renumberImageRows(state.images);
  remapSourceReferencesInTextFields(state, new Map([
    [firstSlot, secondSlot],
    [secondSlot, firstSlot],
  ]), "image");
  return true;
}

export function moveImageRowWithoutReset(state, sourceIndex, targetIndex) {
  if (!state || !Array.isArray(state.images)) return false;
  const count = state.images.length;
  const source = Math.trunc(Number(sourceIndex));
  const target = Math.trunc(Number(targetIndex));
  if (source < 0 || target < 0 || source >= count || target >= count || source === target) return false;
  let current = source;
  const direction = target > source ? 1 : -1;
  while (current !== target) {
    if (!swapImageRowsWithoutReset(state, current, current + direction)) return false;
    current += direction;
  }
  return true;
}

export function removeImageRowAndPromote(state, sourceIndex) {
  if (!state || !Array.isArray(state.images) || !state.images.length) {
    return { changed: false, removedSlot: 0, remaining: 0 };
  }
  const index = Math.trunc(Number(sourceIndex));
  if (index < 0 || index >= state.images.length) {
    return { changed: false, removedSlot: 0, remaining: state.images.length };
  }
  const originalCount = state.images.length;
  const removedSlot = index + 1;
  const removedItem = state.images[index];
  const slotMap = new Map();
  for (let slot = 1; slot <= originalCount; slot += 1) {
    if (slot === removedSlot) slotMap.set(slot, 0);
    else if (slot > removedSlot) slotMap.set(slot, slot - 1);
  }
  if (originalCount === 1) {
    state.images[0] = defaultImage(1);
  } else {
    state.images.splice(index, 1);
    renumberImageRows(state.images);
  }
  if (
    state.picker
    && typeof state.picker === "object"
    && (
      clean(removedItem?.picker_auto_color)
      || Number(removedItem?.picker_auto_video || 0) > 0
      || clean(removedItem?.picker_auto_source)
    )
  ) {
    state.picker.matched_images = Math.max(0, Number(state.picker.matched_images || 0) - 1);
  }
  remapSourceReferencesInTextFields(state, slotMap, "image");
  return { changed: true, removedSlot, remaining: state.images.length };
}

function renderVideoActions(state) {
  const pickerLocked = hmbPromptVideoRowsLocked(state);
  const label = pickerLocked
    ? uiText(
      state,
      "delete_video_row_picker_locked",
      "Video rows cannot be deleted while Picker is connected",
    )
    : uiText(state, "delete_video_row", "Delete video source row");
  return `<div class="source-actions"><button class="clear-source" data-picker-locked="${pickerLocked ? "true" : "false"}" ${pickerLocked ? "disabled" : ""} title="${escapeHtml(label)}" aria-label="${escapeHtml(label)}">X</button></div>`;
}

export function hmbCanAddPromptImageRow(state, images = state?.images) {
  return !Boolean(state?.image_asset?.enabled) && (images || []).length < MAX_IMAGES;
}

export function hmbPromptVideoRowsLocked(state) {
  return Boolean(state?.picker?.enabled);
}

export function hmbCanAddPromptVideoRow(state, videos = state?.videos) {
  return !hmbPromptVideoRowsLocked(state) && (videos || []).length < MAX_VIDEOS;
}

function renderImageAddRow(images, state) {
  const assetLocked = Boolean(state?.image_asset?.enabled);
  const canAdd = hmbCanAddPromptImageRow(state, images);
  const label = assetLocked
    ? uiText(
      state,
      "add_image_row_asset_locked",
      "Image rows cannot be added while Image Asset Library is connected",
    )
    : uiText(state, "add_image_row", "Add image source row");
  return `<div class="source-row image image-add-row" data-kind="image-add"><div></div><div></div><div></div><div></div><div></div><div></div><div class="source-status"><div class="source-actions"><button class="add-image-source" data-asset-locked="${assetLocked ? "true" : "false"}" ${canAdd ? "" : "disabled"} title="${escapeHtml(label)}" aria-label="${escapeHtml(label)}">+</button></div></div></div>`;
}

function renderVideoAddRow(videos, state) {
  const canAdd = hmbCanAddPromptVideoRow(state, videos);
  const label = uiText(state, "add_video_row", "Add video source row");
  return `<div class="source-row video video-add-row" data-kind="video-add"><div></div><div></div><div></div><div></div><div></div><div class="source-status"><div class="source-actions"><button class="add-video-source" ${canAdd ? "" : "disabled"} title="${escapeHtml(label)}" aria-label="${escapeHtml(label)}">+</button></div></div></div>`;
}

function uniqueList(items) {
  const out = [];
  items.forEach((item) => {
    if (item == null) return;
    const value = String(item);
    if (!out.includes(value)) out.push(value);
  });
  return out;
}

function uniqueTargetList(items) {
  const out = [];
  const seen = new Set();
  (items || []).forEach((item) => {
    const value = clean(item);
    const key = imageTargetKey(value);
    if (seen.has(key)) return;
    seen.add(key);
    out.push(value);
  });
  return out;
}

function imageTargetLabel(item, _index) {
  return clean(item && item.owner) || clean(item && item.label);
}

function targetCandidateRows(images) {
  return (images || []).filter((row) => isActiveImage(row));
}

function nonLookTargetCandidateRows(images) {
  return targetCandidateRows(images).filter((row) => !isLookReferenceImage(row));
}

function lookReferenceTargetKeys(images) {
  return new Set(
    targetCandidateRows(images)
      .filter((row) => isLookReferenceImage(row))
      .flatMap((row, idx) => [clean(row?.owner), clean(row?.label), imageTargetLabel(row, idx)])
      .filter((value) => Boolean(value) && !isImageTargetModeToken(value))
      .map(imageTargetKey),
  );
}

export function hmbReconcileImageTargetContract(images) {
  const rows = Array.isArray(images) ? images : [];
  rows.forEach(normalizeImageTargetAuthority);
  const activeRows = targetCandidateRows(rows);
  const lookKeys = lookReferenceTargetKeys(activeRows);
  activeRows.forEach((item) => {
    if (isLookReferenceImage(item)) return;
    const ownerKey = imageTargetKey(item.owner);
    if (!ownerKey || !lookKeys.has(ownerKey)) return;
    const nonLookCandidateKeys = new Set();
    activeRows.forEach((candidate) => {
      if (isLookReferenceImage(candidate)) return;
      const values = candidate === item
        ? [clean(candidate?.label)]
        : [clean(candidate?.owner), clean(candidate?.label), imageTargetLabel(candidate)];
      values
        .filter((value) => Boolean(value) && !isImageTargetModeToken(value))
        .forEach((value) => nonLookCandidateKeys.add(imageTargetKey(value)));
    });
    if (!nonLookCandidateKeys.has(ownerKey)) item.owner = "";
  });
  return rows;
}

function hmbImageTargetChoicesContext(images) {
  const dynamicTargets = uniqueTargetList(
    nonLookTargetCandidateRows(images)
      .flatMap((row, idx) => [clean(row?.owner), clean(row?.label), imageTargetLabel(row, idx)])
      .filter((value) => Boolean(value) && !isImageTargetModeToken(value)),
  );
  return {
    dynamicTargets,
    dynamicTargetKeys: new Set(dynamicTargets.map(imageTargetKey)),
    lookDerivedTargetKeys: lookReferenceTargetKeys(images),
  };
}

function hmbImageTargetChoices(item, { dynamicTargets, dynamicTargetKeys, lookDerivedTargetKeys }) {
  const lookReference = isLookReferenceImage(item);
  const currentTarget = clean(item && item.owner);
  const currentKey = imageTargetKey(currentTarget);
  const currentAllowed = Boolean(
    currentTarget
    && !isImageTargetModeToken(currentTarget)
    && (
      lookReference
      || !lookDerivedTargetKeys.has(currentKey)
      || dynamicTargetKeys.has(currentKey)
    )
  );
  const choices = [
    "",
    ...dynamicTargets,
  ];
  if (lookReference) {
    choices.push(IMAGE_GLOBAL_LOOK_TARGET, IMAGE_CUSTOM_LOOK_TARGET);
  }
  if (currentAllowed && !dynamicTargetKeys.has(currentKey)) choices.push(currentTarget);
  return choices;
}

export function imageTargetChoicesForRow(item, images) {
  return hmbImageTargetChoices(item, hmbImageTargetChoicesContext(images));
}

function hmbRenderImageTargetOptions(images, state, deferred) {
  const context = hmbImageTargetChoicesContext(images);
  const blankLabel = uiText(state, "blank_target", "— blank / no target —");
  const sharedMarkup = new Map();
  return (item) => {
    const current = clean(item?.owner);
    const choices = hmbImageTargetChoices(item, context);
    if (deferred) {
      const shown = choices.includes(current) ? current : "";
      return options([shown], shown, blankLabel, state);
    }
    return choices.map((choice) => {
      if (choice === current) return options([choice], current, blankLabel, state);
      if (!sharedMarkup.has(choice)) sharedMarkup.set(choice, options([choice], null, blankLabel, state));
      return sharedMarkup.get(choice);
    }).join("");
  };
}

function renderImageTargetControls(item, renderTargetOptions, state, deferredTargets) {
  const customVisible = hmbImageCustomTargetInstructionVisible(item);
  return `<select class="source-select source-target-select" data-field="owner" data-hmb-base-disabled="0"${deferredTargets ? " data-hmb-target-options-pending" : ""}>${renderTargetOptions(item)}</select><textarea class="source-target-input custom-field-input look-custom-instruction ${customVisible ? "" : "is-hidden"}" data-field="look_custom_instruction" maxlength="${MAX_DESCRIPTION_CHARS}" rows="2" aria-hidden="${customVisible ? "false" : "true"}" placeholder="${escapeHtml(uiText(state, "custom_look_instruction", "Specify affected properties and scope: name a target (for example, Hero lighting only) or state scene-wide."))}">${escapeHtml(item.look_custom_instruction || "")}</textarea>`;
}

function hmbFillPromptTargetOptions(select, state, context = null) {
  if (!select?.hasAttribute("data-hmb-target-options-pending")) return;
  const index = Number(select.closest(".source-row.image")?.getAttribute("data-index") ?? -1);
  const item = state.images?.[index];
  if (!item) return;
  const choices = hmbImageTargetChoices(item, context || hmbImageTargetChoicesContext(state.images));
  const current = clean(item.owner);
  hmbSyncSelectOptions(select, choices, choices.includes(current) ? current : "",
    uiText(state, "blank_target", "— blank / no target —"), state);
  select.removeAttribute("data-hmb-target-options-pending");
}

function refreshImageTargetControls(container, state) {
  try {
    const images = state && Array.isArray(state.images) ? state.images : [];
    const targetContext = hmbImageTargetChoicesContext(images);
    container.querySelectorAll('.source-row.image').forEach((row) => {
      const index = Number(row.getAttribute('data-index') || -1);
      const item = images[index];
      const select = row.querySelector('select[data-field="owner"]');
      if (!item || !select) return;
      const current = clean(item.owner);
      const choices = hmbImageTargetChoices(item, targetContext);
      const pending = select.hasAttribute("data-hmb-target-options-pending");
      const shown = pending && !choices.includes(current) ? "" : current;
      hmbSyncSelectOptions(
        select,
        pending ? [shown] : choices,
        shown,
        uiText(state, "blank_target", "— blank / no target —"),
        state,
      );
      if (select.disabled) select.disabled = false;
      if (select.getAttribute("data-hmb-base-disabled") !== "0") select.setAttribute?.("data-hmb-base-disabled", "0");
      const customInstruction = row.querySelector?.('[data-field="look_custom_instruction"]');
      if (customInstruction) {
        const customVisible = hmbImageCustomTargetInstructionVisible(item);
        hmbSetVisible(customInstruction, customVisible);
        const instruction = clean(item.look_custom_instruction);
        if (customInstruction.value !== instruction) customInstruction.value = instruction;
      }
    });
  } catch (_e) {}
}

function reconcileImageBindingAfterTypeChange(item, images) {
  if (!item) return;
  normalizeImageTaxonomy(item);
  normalizeImageBindingFields(item, MAX_VIDEOS);
  hmbReconcileImageTargetContract(images);
}

function renderImageCustomPanel(item, state) {
  const visible = item.image_main_type === "Custom / Context" && item.image_sub_type === "Custom";
  return `<div class="custom-fields-panel image-custom-panel ${visible ? "" : "is-hidden"}" aria-hidden="${visible ? "false" : "true"}"><label><span>${escapeHtml(uiText(state, "main_type", "MAIN TYPE"))}</span><input class="custom-field-input" data-field="custom_source_type" maxlength="${MAX_IDENTIFIER_CHARS}" value="${escapeHtml(item.custom_source_type || "")}" placeholder="${escapeHtml(uiText(state, "custom_main_type", "Custom main type input"))}"/></label></div>`;
}

function compatibleVideoSourceTypeChoices(item, primaryVideo) {
  return primaryVideoTypeChoices(item && item.video_main_type);
}

export function compatibleVideoRoleChoices(item, _primaryVideo = false) {
  const mainType = clean(item?.video_main_type);
  return uniqueList([...(VIDEO_SUB_TYPES[mainType] || []), "Analysis", clean(item?.video_sub_type)].filter(Boolean));
}

// Match the exact video fields published to both Agent job data and FX timing.
export function hmbVideoCustomFieldsVisibility(item) {
  const sourceVisible = item.video_main_type === "Custom / Context"
    && Boolean(videoTaxonomyWirePair(item.video_main_type, item.video_sub_type));
  return { sourceVisible, roleVisible: sourceVisible && item.video_sub_type === "Custom" };
}

function renderVideoCustomPanel(item, state) {
  const { sourceVisible, roleVisible } = hmbVideoCustomFieldsVisibility(item);
  return `<div class="custom-fields-panel video-custom-panel ${sourceVisible || roleVisible ? "" : "is-hidden"}" aria-hidden="${sourceVisible || roleVisible ? "false" : "true"}"><label class="video-custom-source ${sourceVisible ? "" : "is-hidden"}"><span>${escapeHtml(uiText(state, "main_type", "MAIN TYPE"))}</span><input class="custom-field-input" data-field="custom_source_type" maxlength="${MAX_IDENTIFIER_CHARS}" value="${escapeHtml(item.custom_source_type || "")}" placeholder="${escapeHtml(uiText(state, "custom_video_type", "Custom video type input"))}"/></label><label class="video-custom-role ${roleVisible ? "" : "is-hidden"}"><span>${escapeHtml(uiText(state, "sub_type", "SUB TYPE"))}</span><input class="custom-field-input" data-field="custom_control_role" maxlength="${MAX_IDENTIFIER_CHARS}" value="${escapeHtml(item.custom_control_role || "")}" placeholder="${escapeHtml(uiText(state, "custom_video_role", "Custom video role input"))}"/></label></div>`;
}

function hmbSetVisible(element, visible) {
  if (!element) return;
  element.classList?.toggle("is-hidden", !visible);
  const hidden = visible ? "false" : "true";
  if (element.getAttribute?.("aria-hidden") !== hidden) element.setAttribute?.("aria-hidden", hidden);
}

export function hmbImageRowHasExpandedLeftFields(item) {
  return clean(item?.image_main_type) === "Custom / Context"
    && clean(item?.image_sub_type) === "Custom";
}

function hmbRefreshImageSubtypeControls(row, item, state) {
  if (!row || !item) return;
  normalizeImageBindingFields(item, videoSlotCount(state));
  row.classList?.toggle(
    "image-expanded-left-fields",
    hmbImageRowHasExpandedLeftFields(item),
  );
  row.querySelectorAll?.('select[data-field="image_sub_type"]').forEach((select) => {
    const subType = clean(item.image_sub_type);
    hmbSyncSelectOptions(
      select,
      uniqueList(["", ...(IMAGE_SUB_TYPES[clean(item.image_main_type)] || []), "Analysis", subType]),
      subType,
      uiText(state, "blank_subtype", "— blank / no subtype —"),
      state,
    );
    select.title = hmbImageSubtypeAuthorityHint(item, state);
  });
}

function hmbRefreshImageCustomPanel(row, item) {
  if (!row || !item) return;
  const panel = row.querySelector?.(".image-custom-panel");
  const visible = item.image_main_type === "Custom / Context" && item.image_sub_type === "Custom";
  hmbSetVisible(panel, visible);
  const input = panel?.querySelector?.('[data-field="custom_source_type"]');
  if (input) input.value = clean(item.custom_source_type);
}

function hmbRefreshVideoDependentControls(row, item, index, state) {
  if (!row || !item) return;
  const primaryVideo = index === 0;
  const typeSelect = row.querySelector?.('select[data-field="video_main_type"]');
  if (typeSelect) typeSelect.value = clean(item.video_main_type);
  const roleSelect = row.querySelector?.('select[data-field="video_sub_type"]');
  if (roleSelect) {
    const blankRole = uiText(state, "blank_control_role", "— optional / choose role —");
    hmbSyncSelectOptions(
      roleSelect,
      compatibleVideoRoleChoices(item, primaryVideo),
      item.video_sub_type,
      blankRole,
      state,
    );
  }
  const panel = row.querySelector?.(".video-custom-panel");
  const { sourceVisible, roleVisible } = hmbVideoCustomFieldsVisibility(item);
  hmbSetVisible(panel, sourceVisible || roleVisible);
  hmbSetVisible(panel?.querySelector?.(".video-custom-source"), sourceVisible);
  hmbSetVisible(panel?.querySelector?.(".video-custom-role"), roleVisible);
  const sourceInput = panel?.querySelector?.('[data-field="custom_source_type"]');
  const roleInput = panel?.querySelector?.('[data-field="custom_control_role"]');
  if (sourceInput) sourceInput.value = clean(item.custom_source_type);
  if (roleInput) roleInput.value = clean(item.custom_control_role);
  hmbSyncSourceRowActivation(row);
}

function hmbRefreshImageColorControls(container, state, changedRow = null) {
  const images = Array.isArray(state && state.images) ? state.images : [];
  // Video activation can affect every row. A single image edit only changes
  // that image's bindings. Target lists are reconciled separately across rows.
  const rows = changedRow ? [changedRow] : container.querySelectorAll('.source-row.image[data-index]');
  rows.forEach((row) => {
    const item = images[Number(row.getAttribute("data-index"))];
    if (!item) return;
    normalizeImageBindingFields(item, MAX_VIDEOS);
    const sourceType = row.querySelector?.('select[data-field="source_type"]');
    if (sourceType) sourceType.value = clean(item.source_type);
    row.querySelectorAll?.('select[data-field="binding_video_slots"]').forEach((select) => {
      const bindingIndex = Number(select.getAttribute("data-binding-index") || 0);
      const videoSlot = item.binding_video_slots[bindingIndex];
      const selection = hmbPromptVideoBindingSlotSelection(state, videoSlot);
      hmbSyncSelectOptions(
        select,
        select.hasAttribute?.("data-hmb-video-options-pending") ? [selection.value] : selection.choices,
        selection.value,
        "—",
        state,
      );
      select.disabled = false;
      select.setAttribute?.("data-hmb-base-disabled", "0");
    });
    row.querySelectorAll?.('select[data-field="color_picks"]').forEach((select) => {
      const pickIndex = Number(select.getAttribute("data-color-index") || 0);
      const pick = clean(item.color_picks[pickIndex]);
      // Keep cold palettes dormant until activation, unless their value changed.
      if (!select.hasAttribute?.("data-hmb-color-options-pending") || select.value !== pick) {
        hmbSyncSelectOptions(
          select,
          colorPickChoices(pick),
          pick,
          "—",
          state,
        );
        select.removeAttribute?.("data-hmb-color-options-pending");
      }
      select.disabled = false;
      select.setAttribute?.("data-hmb-base-disabled", "0");
    });
    const pickerActions = hmbImagePickerActionAvailability(state, item);
    const removePick = row.querySelector?.(".remove-color-pick");
    const addPick = row.querySelector?.(".add-color-pick");
    if (removePick) {
      removePick.disabled = !pickerActions.canRemove;
      removePick.setAttribute?.("data-hmb-base-disabled", removePick.disabled ? "1" : "0");
    }
    if (addPick) {
      addPick.disabled = !pickerActions.canAdd;
      addPick.setAttribute?.("data-hmb-base-disabled", addPick.disabled ? "1" : "0");
    }
    hmbRefreshImageSubtypeControls(row, item, state);
    hmbRefreshImageCustomPanel(row, item);
    hmbRefreshImageSurfaceControl(row, item);
    const frameRow = row.querySelector?.("[data-frame-binding-row]");
    if (frameRow) hmbSyncFrameRangeRowDom(frameRow, item, state);
    hmbSyncSourceRowActivation(row);
  });
}

function hmbRefreshSourceSummaries(container, state) {
  const images = Array.isArray(state && state.images) ? state.images : [];
  const videos = Array.isArray(state && state.videos) ? state.videos : [];
  const activeImages = images.filter((item) => isActiveImageForState(item, state)).length;
  const activeVideos = videos.filter(isActiveVideo).length;
  const imageCount = container.querySelector?.('[data-group-id="imageSources"] h3 b');
  const videoCount = container.querySelector?.('[data-group-id="videoSources"] h3 b');
  if (imageCount) imageCount.textContent = `${activeImages} / ${MAX_IMAGES}`;
  if (videoCount) videoCount.textContent = `${activeVideos} / ${MAX_VIDEOS}`;
}

function hmbSyncSourceSelectDom(container, state, row, kind, index, field) {
  const target = kind === "image" ? state.images : state.videos;
  const item = target && target[index];
  if (!row || !item) return;
  if (kind === "image") {
    const sourceType = row.querySelector?.('select[data-field="image_main_type"]');
    if (sourceType) sourceType.value = clean(item.image_main_type);
    if (field === "image_main_type" || field === "image_sub_type" || field === "owner") {
      refreshImageTargetControls(container, state);
    }
    if (field === "image_main_type" || field === "image_sub_type" || field === "color_picks" || field === "binding_video_slots") {
      hmbRefreshImageColorControls(container, state, row);
    } else {
      hmbRefreshImageSurfaceControl(row, item);
    }
  } else {
    hmbRefreshVideoDependentControls(row, item, index, state);
    if (field === "video_main_type" || field === "video_sub_type") {
      hmbRefreshImageColorControls(container, state);
    }
  }
  hmbRefreshSourceSummaries(container, state);
}

export function hmbSetImageSurface2D(item, enabled) {
  if (!item || typeof item !== "object") return false;
  const next = item.image_main_type === "Character" && enabled === true;
  const changed = item.surface_2d !== next;
  item.surface_2d = next;
  return changed;
}

function renderImageSurfaceControl(item, state) {
  const eligible = item.image_main_type === "Character";
  const title = uiText(state, "surface_2d_hint", "Character mouth only: preserve graphic shapes while integrating with facial curvature, perspective and scene lighting, without creating oral depth. Unchecked follows the existing reference.");
  return `<label class="image-surface-control nodrag" title="${escapeHtml(title)}"><input type="checkbox" class="image-surface-checkbox nodrag" data-field="surface_2d" data-hmb-base-disabled="${eligible ? "0" : "1"}" aria-label="${escapeHtml(uiText(state, "surface_2d", "2DSurface"))}" ${eligible && item.surface_2d === true ? "checked" : ""} ${eligible ? "" : "disabled"}/></label>`;
}

function hmbRefreshImageSurfaceControl(row, item) {
  const checkbox = row.querySelector?.('.image-surface-checkbox');
  if (!checkbox) return;
  checkbox.checked = item.image_main_type === "Character" && item.surface_2d === true;
  checkbox.disabled = item.image_main_type !== "Character";
  checkbox.setAttribute?.("data-hmb-base-disabled", checkbox.disabled ? "1" : "0");
}

function renderImageRow(item, index, images, state, renderTargetOptions, deferredTargets, renderColorOptions, deferColors = false, deferVideos = false) {
  // All child controls consume this one normalized binding, including legacy rows.
  normalizeImageBindingFields(item, videoSlotCount(state));
  const sourceTypeChoices = uniqueList([...IMAGE_MAIN_TYPES, clean(item.image_main_type)].filter(Boolean));
  const orderManaged = Boolean(state?.image_asset?.enabled && state?.image_asset?.order_managed);
  const rowManaged = Boolean(orderManaged && item.asset_managed);
  const verifiedAsset = Boolean(
    rowManaged
    && item.asset_verified
    && clean(item.asset_source_kind).toLowerCase() === "project"
  );
  const unavailable = item.asset_source_unavailable === true;
  const dragEnabled = !unavailable && (!orderManaged || (rowManaged && promptImageOrderOwner(state))) && images.length > 1;
  const identityTitle = verifiedAsset
    ? "Image Name, Asset ID, Main Type, and @image order are controlled by HMBImageAssetLibrary; Sub Type and Target are editable per-shot choices"
    : (rowManaged
      ? "Generator order is controlled by HMBImageAssetLibrary; Name and Prompt fields remain editable"
      : (item.asset_id ? `Asset ID: ${item.asset_id}` : ""));
  const expandedLeftFields = hmbImageRowHasExpandedLeftFields(item);
  const korean = uiLanguage(state) === "ko";
  const missingBadge = unavailable ? `<span class="image-source-missing-label"><span class="image-source-missing-icon" aria-hidden="true"></span>${korean ? "소스 끊김" : "Source disconnected"}</span>` : "";
  const missingPath = unavailable && item.asset_last_source_path
    ? `<div class="image-source-missing-path" title="${escapeHtml(item.asset_last_source_path)}">${korean ? "마지막 저장 경로" : "Last saved path"} ${escapeHtml(item.asset_last_source_path)}</div>` : "";
  return `<div class="source-row image ${item.present ? "active" : "next"} ${rowManaged ? "asset-order-managed" : ""} ${verifiedAsset ? "asset-authority-managed" : ""} ${expandedLeftFields ? "image-expanded-left-fields" : ""} ${unavailable ? "image-source-missing" : ""}" data-kind="image" data-index="${index}" data-source-key="${escapeHtml(hmbPromptSourceIdentity(item, "image"))}" ${rowManaged && !unavailable ? `data-hmb-image-selection-uid="${escapeHtml(item.asset_source_uid)}"` : ""}>
    <div class="source-num image-index-cell image-drag-handle nodrag" data-image-drag-handle draggable="${dragEnabled ? "true" : "false"}" role="button" tabindex="${dragEnabled ? "0" : "-1"}" aria-label="${escapeHtml(dragEnabled ? uiText(state, "drag_image_row", "Drag or use arrow keys to reorder image source") : (orderManaged ? "Order is controlled by HMBImageAssetLibrary" : ""))}" title="${escapeHtml(dragEnabled ? uiText(state, "drag_image_row", "Drag to reorder image source") : (orderManaged ? "Order is controlled by HMBImageAssetLibrary" : ""))}">${String(item.slot).padStart(2, "0")}</div>
    <div class="source-label image-name-cell"><input class="source-label-input" data-field="label" maxlength="${MAX_IDENTIFIER_CHARS}" value="${escapeHtml(item.label)}" placeholder="${escapeHtml(uiText(state, "name", "Name"))}" title="${escapeHtml(identityTitle)}" ${verifiedAsset ? "readonly" : ""}/>${missingBadge}</div>
    <div class="source-role image-main-type-cell"><select class="source-select" data-field="image_main_type" ${verifiedAsset ? "disabled" : ""}>${options(sourceTypeChoices, item.image_main_type, "", state)}</select></div>
    <div class="source-role binding-scope-cell">${renderSubtypeControls(item, state)}</div>
    <div class="source-role image-target-cell">${renderImageTargetControls(item, renderTargetOptions, state, deferredTargets)}</div>
    <div class="source-role color-pick-cell image-video-surface-columns"><div class="image-video-color-controls">${renderColorPickControls(item, state, renderColorOptions, deferColors, deferVideos)}</div>${renderImageSurfaceControl(item, state)}</div>
    <div class="source-status image-actions-cell">${renderImageActions(item, state, index, images.length)}</div>
    ${renderFrameRangeRow(item, index, state)}
    ${renderImageCustomPanel(item, state)}
    ${missingPath}
  </div>`;
}

function renderImageLinkNotices(state) {
  const ko = uiLanguage(state) === "ko";
  return (state.image_link_notices || []).map(item =>
    `<div class="source-row image-link-notice" data-kind="image-link-notice" data-source-key="notice:${escapeHtml(item.uid)}" style="display:flex;align-items:center;gap:8px;padding:6px;color:#ffa5b7">
      <span aria-hidden="true">🔗</span><span>${ko ? "이전 연결" : "Previous link"} · ${escapeHtml(item.label)}</span>
      <small style="overflow-wrap:anywhere;flex:1">${escapeHtml(item.path)}</small>
      <button type="button" data-dismiss-image-link="${escapeHtml(item.uid)}" aria-label="${ko ? "연결 안내 지우기" : "Dismiss link notice"}">×</button></div>`
  ).join("");
}

function renderVideoRow(item, index, images, state) {
  const primaryVideo = index === 0;
  const roleChoices = compatibleVideoRoleChoices(item, primaryVideo);
  const blankRole = uiText(state, "blank_control_role", "— optional / choose role —");
  const keepOutKey = hmbTextareaKey("video", index + 1, "keep_out");
  return `<div class="source-row video ${item.present ? "active" : "next"}" data-kind="video" data-index="${index}" data-source-key="${escapeHtml(hmbPromptSourceIdentity(item, "video"))}">
    <div class="source-num">${String(item.slot).padStart(2, "0")}<br/><b>${escapeHtml(item.token)}</b></div>
    <div class="source-label"><input class="source-label-input" data-field="label" maxlength="${MAX_IDENTIFIER_CHARS}" value="${escapeHtml(item.label)}" placeholder="${escapeHtml(uiText(state, "name", "Name"))}"/></div>
    <div class="source-role"><select class="source-select" data-field="video_main_type">${options(compatibleVideoSourceTypeChoices(item, primaryVideo), item.video_main_type, "", state)}</select></div>
    <div class="source-role"><select class="source-select" data-field="video_sub_type">${options(roleChoices, item.video_sub_type, blankRole, state)}</select></div>
    <div class="source-label source-textarea keep-out-field"><div class="keep-out-resize-shell"><textarea class="source-label-input source-note-input" data-field="keep_out" maxlength="${MAX_KEEP_OUT_CHARS}" ${hmbTextareaAttrs(state, keepOutKey)} placeholder="${escapeHtml(uiText(state, "keep_out_placeholder", "Keep Out: dummy FX, timing-guide regions, marker-only guide areas, preview artifacts, proxy effects, and anything not allowed in final output"))}">${escapeHtml(item.keep_out)}</textarea><div class="keep-out-resize-bar nodrag" data-resize-textarea="${escapeHtml(keepOutKey)}" title="${escapeHtml(uiText(state, "resize_keep_out", "Drag down/up to resize this Keep Out field"))}"></div></div></div>
    <div class="source-status">${renderVideoActions(state)}</div>
    ${renderVideoCustomPanel(item, state)}
  </div>`;
}

function hmbPromptPencilMarkup(key, title, state) {
  const expand = escapeHtml(uiLanguage(state) === "ko" ? `${title} 크게 편집` : `Expand ${title}`);
  return `<button type="button" class="prompt-expand-text nodrag nopan" data-prompt-expand-text="${escapeHtml(key)}" aria-label="${expand}" title="${expand}" aria-haspopup="dialog" aria-expanded="false">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M13.5 6.5l4 4M4 20l4.5-1 11-11a2.8 2.8 0 0 0-4-4l-11 11L4 20z"/></svg>
    </button>`;
}

function textField(key, label, value, placeholder, state, showProjectHelp) {
  const localized = showProjectHelp ? SUPER_WINGS_FIELD_HELP[key][uiLanguage(state)]
    : localizedTextField(key, label, placeholder, state);
  // A native textarea above maxlength deletes a selection without inserting
  // its replacement. Permit edits up to the saved length for this field only.
  const limit = key === "VIDEO_VFX" ? MAX_VIDEO_VFX_CHARS : MAX_DESCRIPTION_CHARS;
  const maxChars = Math.max(limit, verbatimText(value).length);
  // HTML consumes the first newline immediately following a textarea start tag.
  const content = escapeHtml(value).replace(/^\n/, "\n\n");
  const title = escapeHtml(localized[0]);
  const origin = showProjectHelp ? `<small data-prompt-field-source>${fieldSourceLabel(state, key, value)}</small>` : "";
  return `<div class="text-field"><div class="text-field-heading"><span${showProjectHelp ? ` title="${escapeHtml(localized[1])}"` : ""}>${title}</span>${origin}
    ${hmbPromptPencilMarkup(key, localized[0], state)}</div>
    <textarea data-text-key="${key}" aria-label="${title}" maxlength="${maxChars}" ${hmbTextareaAttrs(state, hmbTextareaKey("text", key, "value"))} rows="2" placeholder="${escapeHtml(localized[1])}">${content}</textarea></div>`;
}

const HMB_PROMPT_EXPANDED_EDITOR_OWNERS = new WeakMap();
const HMB_PROMPT_WINDOW_ICONS = {
  windowSize: "M9 5h10v10M5 9h10v10H5z",
  close: "m6 6 12 12M18 6 6 18",
};
const HMB_PROMPT_EXPANDED_EDITOR_STYLE = `
  .hmb-prompt-expanded{position:fixed;inset:0;z-index:90;pointer-events:none;
    font:14px/1.45 system-ui,"Malgun Gothic",sans-serif;color:#e6ecf7}
  .hmb-prompt-expanded *{box-sizing:border-box}
  .hmb-prompt-expanded-space{position:absolute;inset:0;z-index:0}
  .hmb-prompt-expanded-panel{position:absolute;pointer-events:auto;display:flex;flex-direction:column;overflow:hidden;
    background:#101522;border:1px solid #465879;border-radius:12px;
    box-shadow:0 12px 36px #030712b0;color-scheme:dark}
  .hmb-prompt-expanded-panel[data-active]{border-color:#85a8ef;box-shadow:0 0 0 1px #526b9f,0 12px 36px #030712b0}
  .hmb-prompt-expanded-panel header{flex:0 0 auto;min-height:49px;display:flex;align-items:center;gap:8px;
    padding:5px 10px 5px 15px;box-shadow:inset 0 -1px #2d3b54;background:#1a2436;cursor:grab;touch-action:none;user-select:none}
  .hmb-prompt-expanded-panel[data-maximized] header{cursor:default}
  .hmb-prompt-expanded-panel h2{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
    font-size:14px;font-weight:650;margin:0}
  .hmb-prompt-expanded-panel header button{display:grid;place-items:center;width:38px;height:38px;flex:0 0 38px;padding:0;
    border:1px solid #384963;border-radius:7px;background:#131d2e;color:#c2d6f4;cursor:pointer}
  .hmb-prompt-expanded-panel header button svg{display:block;width:22px;height:22px;pointer-events:none}
  .hmb-prompt-expanded-panel header button:hover,.hmb-prompt-expanded-panel header button:focus-visible{color:white;border-color:#8ba9e7;outline:none}
  .hmb-prompt-expanded-panel textarea{flex:1 1 auto;width:calc(100% - 22px);min-height:0;margin:11px;padding:13px;
    border:1px solid #303d56;border-radius:8px;background:#0c111b;color:#e6ecf7;resize:none;outline:none;
    font:15px/1.65 system-ui,"Malgun Gothic",sans-serif;overscroll-behavior:contain}
  .hmb-prompt-expanded-panel textarea:focus{border-color:#6491de}
  .hmb-prompt-expanded-panel textarea::placeholder{color:#94a4be}
  .hmb-prompt-expanded-panel textarea[readonly]{color:#aab5c6}
  .hmb-prompt-expanded-panel [data-prompt-expanded-resize]{position:absolute;right:2px;bottom:2px;width:21px;height:21px;
    border:0;border-radius:4px;background:linear-gradient(135deg,transparent 54%,#526889 55% 59%,transparent 60% 67%,#526889 68% 72%,transparent 73%);
    cursor:nwse-resize;touch-action:none}
  .hmb-prompt-expanded-panel [data-prompt-expanded-resize]:hover,.hmb-prompt-expanded-panel [data-prompt-expanded-resize]:focus-visible{outline:1px solid #8ba9e7}
  .hmb-prompt-expanded-panel[data-maximized] [data-prompt-expanded-resize]{display:none}
`;

function hmbPromptWindowIcon(button, name) {
  const doc = button.ownerDocument;
  const svg = doc.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  const path = doc.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", HMB_PROMPT_WINDOW_ICONS[name]);
  svg.append(path);
  button.append(svg);
}

function hmbInstallPromptExpandedEditors(container, context, flush) {
  const doc = container.ownerDocument;
  const panels = new Map();
  let layer, space, activeKey, ownerScope;
  let zIndex = 0;
  const isSound = key => key.startsWith("sound:");
  const escaped = key => doc.defaultView.CSS.escape(key);
  const inline = key => container.querySelector(isSound(key)
    ? `textarea[data-prompt-sound-editor="${escaped(key)}"]` : `textarea[data-text-key="${key}"]`);
  const pencil = key => container.querySelector(`[data-prompt-expand-text="${isSound(key) ? escaped(key) : key}"]`);
  const authoredValue = (state, key, field) => isSound(key)
    ? hmbSoundPromptText(state, field?.dataset.soundInstance || "") : state.text[key];
  const canEdit = (state, field) => Boolean(field && !state.disabled && !field.disabled && !field.readOnly
    && !field.inert && !field.closest("[inert],[data-render-locked]"));
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  function desktopBounds() {
    const margin = 14;
    return {x:margin, y:margin, width:Math.max(1, space.clientWidth - margin * 2),
      height:Math.max(1, space.clientHeight - margin * 2)};
  }
  function fitBounds(bounds, desktop) {
    const width = clamp(bounds.width, Math.min(310, desktop.width), desktop.width);
    const height = clamp(bounds.height, Math.min(178, desktop.height), desktop.height);
    const x = clamp(bounds.x, desktop.x, desktop.x + desktop.width - width);
    const y = clamp(bounds.y, desktop.y, desktop.y + desktop.height - height);
    return {x, y, width, height};
  }
  function place(panel, desktop = desktopBounds()) {
    const {x, y, width, height} = panel.maximized ? desktop : panel.bounds;
    Object.assign(panel.root.style, {left:`${x}px`, top:`${y}px`, width:`${width}px`, height:`${height}px`});
  }
  function initialBounds(height, desktop) {
    const width = Math.min(1160, desktop.width * .82);
    const vertical = Math.min(height, desktop.height);
    const stepX = Math.min(66, (desktop.width - width) / 4);
    const stepY = Math.min(54, (desktop.height - vertical) / 4);
    const used = new Set(Array.from(panels.values(), panel => panel.slot));
    let slot = 0;
    while (used.has(slot)) slot++;
    const offset = Math.ceil(slot / 2) * (slot % 2 === 0 ? -1 : 1);
    return {
      slot,
      bounds:fitBounds({
        x:desktop.x + (desktop.width - width) / 2 + offset * stepX,
        y:desktop.y + (desktop.height - vertical) / 2 + offset * stepY,
        width, height:vertical,
      }, desktop),
    };
  }
  function fitViewport() {
    const desktop = desktopBounds();
    for (const panel of panels.values()) {
      panel.bounds = fitBounds(panel.bounds, desktop);
      place(panel, desktop);
    }
  }
  function indicateActive() {
    for (const [key, panel] of panels) panel.root.toggleAttribute("data-active", key === activeKey);
  }
  function activate(key) {
    const panel = panels.get(key);
    if (!panel || activeKey === key) return;
    activeKey = key;
    panel.level = ++zIndex;
    panel.root.style.zIndex = String(panel.level);
    indicateActive();
  }
  function sendBehindPeers(key) {
    const others = [...panels.keys()].filter(other => other !== key)
      .sort((a, b) => panels.get(a).level - panels.get(b).level);
    [key, ...others].forEach((item, index) => {
      const panel = panels.get(item);
      panel.level = index + 1;
      panel.root.style.zIndex = String(panel.level);
    });
    zIndex = panels.size;
    activeKey = others.at(-1);
    indicateActive();
    panels.get(activeKey).editor.focus({preventScroll:true});
  }
  function updateWindowControls(panel) {
    const title = panel.heading.textContent;
    const sizeLabel = panel.ko
      ? (panel.maximized ? "이전 크기로 복원" : "최대화")
      : (panel.maximized ? "Restore window size" : "Maximize");
    panel.maximize.setAttribute("aria-label", sizeLabel);
    panel.maximize.title = sizeLabel;
    panel.maximize.setAttribute("aria-pressed", String(panel.maximized));
    panel.dismiss.setAttribute("aria-label", panel.ko ? `${title} 닫기` : `Close ${title}`);
    panel.dismiss.title = panel.ko ? "닫기" : "Close";
    panel.grip.setAttribute("aria-label", panel.ko ? "창 크기 조절" : "Resize window");
    panel.grip.title = panel.ko ? "모서리를 끌어 창 크기 조절" : "Drag to resize window";
  }
  function attachWindowGesture(panel, handle, resize) {
    let drag;
    const adjust = (start, dx, dy, desktop) => {
      const {x, y, width, height} = start;
      if (resize) {
        panel.bounds = {
          x, y,
          width:clamp(width + dx, Math.min(310, desktop.width), desktop.x + desktop.width - x),
          height:clamp(height + dy, Math.min(178, desktop.height), desktop.y + desktop.height - y),
        };
      } else panel.bounds = fitBounds({...start, x:x + dx, y:y + dy}, desktop);
      place(panel, desktop);
    };
    handle.addEventListener("pointerdown", event => {
      if (event.button !== 0 || panel.maximized || (!resize && event.target.closest("button"))) return;
      drag = {id:event.pointerId, x:event.clientX, y:event.clientY, start:panel.bounds, desktop:desktopBounds()};
      handle.setPointerCapture(event.pointerId);
      panel.editor.focus({preventScroll:true});
      event.preventDefault();
    });
    handle.addEventListener("pointermove", event => {
      if (event.pointerId !== drag?.id) return;
      adjust(drag.start, event.clientX - drag.x, event.clientY - drag.y, drag.desktop);
    });
    const end = event => { if (event.pointerId === drag?.id) drag = undefined; };
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) handle.addEventListener(event, end);
    if (resize) handle.addEventListener("keydown", event => {
      const direction = {ArrowLeft:[-1,0], ArrowRight:[1,0], ArrowUp:[0,-1], ArrowDown:[0,1]}[event.key];
      if (!direction || panel.maximized) return;
      event.preventDefault();
      const step = event.shiftKey ? 40 : 10;
      adjust(panel.bounds, direction[0] * step, direction[1] * step, desktopBounds());
    });
  }
  function closeAll() {
    for (const key of panels.keys()) pencil(key)?.setAttribute("aria-expanded", "false");
    panels.clear();
    if (layer) {
      doc.defaultView.removeEventListener("resize", fitViewport);
      layer.remove();
    }
    layer = space = activeKey = ownerScope = undefined;
    zIndex = 0;
    if (doc && HMB_PROMPT_EXPANDED_EDITOR_OWNERS.get(doc) === closeAll) HMB_PROMPT_EXPANDED_EDITOR_OWNERS.delete(doc);
  }
  function close(key) {
    const panel = panels.get(key);
    if (!panel) return;
    const {state} = context();
    const field = inline(key);
    if (panel.composing && field && ownerScope === hmbPromptDocumentKey(state.shot)) {
      field.value = authoredValue(state, key, field);
    }
    const button = pencil(key);
    panel.root.remove();
    panels.delete(key);
    button?.setAttribute("aria-expanded", "false");
    if (panels.size) {
      activeKey = [...panels.keys()].reduce((top, candidate) => panels.get(candidate).level > panels.get(top).level ? candidate : top);
      indicateActive();
      panels.get(activeKey).editor.focus({preventScroll:true});
    } else {
      closeAll();
      if (button?.isConnected && button.getClientRects().length) button.focus({preventScroll:true});
    }
    flush();
  }
  function refresh() {
    if (!panels.size) return;
    const {state, active} = context();
    if (!active) return;
    if (ownerScope !== hmbPromptDocumentKey(state.shot)) {
      closeAll();
      return;
    }
    for (const [key, panel] of panels) {
      const field = inline(key);
      if (!field && isSound(key)) { close(key); continue; }
      panel.editor.readOnly = !canEdit(state, field);
      const title = field?.getAttribute("aria-label");
      if (panel.editor.readOnly && panel.composing) {
        panel.composing = false;
        if (field) field.value = authoredValue(state, key, field);
      }
      if (title && panel.heading.textContent !== title) {
        panel.heading.textContent = title;
        panel.root.setAttribute("aria-label", title);
        panel.editor.setAttribute("aria-label", title);
        panel.ko = uiLanguage(state) === "ko";
        updateWindowControls(panel);
      }
      if (field && panel.editor.placeholder !== field.placeholder) panel.editor.placeholder = field.placeholder;
      if (!panel.composing && field && panel.editor.value !== field.value) panel.editor.value = field.value;
      pencil(key)?.setAttribute("aria-expanded", "true");
    }
  }
  function open(key) {
    const {state, active} = context();
    const field = inline(key);
    if (!active || !doc?.body) return;
    refresh();
    const existing = panels.get(key);
    if (existing) {
      if (activeKey === key && panels.size > 1) sendBehindPeers(key);
      else {
        activate(key);
        existing.editor.focus({preventScroll:true});
      }
      return;
    }
    if (!canEdit(state, field)) return;
    if (!layer) {
      HMB_PROMPT_EXPANDED_EDITOR_OWNERS.get(doc)?.();
      HMB_PROMPT_EXPANDED_EDITOR_OWNERS.set(doc, closeAll);
      ownerScope = hmbPromptDocumentKey(state.shot);
      layer = doc.createElement("div");
      layer.className = "hmb-prompt-expanded nodrag nopan nowheel";
      const style = doc.createElement("style");
      style.textContent = HMB_PROMPT_EXPANDED_EDITOR_STYLE;
      space = doc.createElement("div");
      space.className = "hmb-prompt-expanded-space";
      for (const name of ["pointerdown", "mousedown", "click", "dblclick", "wheel", "keydown", "keyup"]) {
        layer.addEventListener(name, event => event.stopPropagation());
      }
      layer.append(style, space);
      doc.body.append(layer);
      doc.defaultView.addEventListener("resize", fitViewport);
    }
    const root = doc.createElement("section");
    root.className = "hmb-prompt-expanded-panel";
    root.dataset.promptExpandedEditor = key;
    root.setAttribute("role", "dialog");
    const title = field.getAttribute("aria-label");
    root.setAttribute("aria-label", title);
    const header = doc.createElement("header");
    header.dataset.promptExpandedMove = "";
    const heading = doc.createElement("h2");
    heading.textContent = title;
    const maximize = doc.createElement("button");
    maximize.type = "button";
    maximize.dataset.promptExpandedSize = "";
    hmbPromptWindowIcon(maximize, "windowSize");
    const dismiss = doc.createElement("button");
    dismiss.type = "button";
    dismiss.dataset.promptExpandedClose = "";
    const ko = uiLanguage(state) === "ko";
    hmbPromptWindowIcon(dismiss, "close");
    const grip = doc.createElement("button");
    grip.type = "button";
    grip.dataset.promptExpandedResize = "";
    const editor = doc.createElement("textarea");
    editor.setAttribute("aria-label", title);
    editor.maxLength = field.maxLength;
    editor.placeholder = field.placeholder;
    editor.value = field.value;
    const desktop = desktopBounds();
    const height = Math.max(300, Math.ceil(field.getBoundingClientRect().height * 5) + 73);
    const {slot, bounds} = initialBounds(height, desktop);
    const panel = {root, editor, heading, maximize, dismiss, grip, ko, slot, bounds,
      level:0, maximized:false, composing:false};
    const synchronize = composing => {
      const current = context();
      const input = inline(key);
      if (!current.active || panels.get(key) !== panel
          || ownerScope !== hmbPromptDocumentKey(current.state.shot) || !canEdit(current.state, input)) {
        refresh();
        return;
      }
      input.value = editor.value;
      const saved = isSound(key) ? hmbAuthoredSoundPrompt(current.state, input.dataset.soundInstance || "") : current.state.text[key];
      if (!composing && saved !== input.value) {
        input.dispatchEvent(new doc.defaultView.Event("input", {bubbles:true}));
      }
    };
    editor.addEventListener("compositionstart", () => { panel.composing = true; });
    editor.addEventListener("compositionend", () => { panel.composing = false; synchronize(false); });
    editor.addEventListener("input", event => synchronize(panel.composing || event.isComposing));
    root.addEventListener("keydown", event => {
      if (event.key === "Escape" && !event.isComposing && !panel.composing) {
        event.preventDefault();
        close(key);
      }
    });
    const toggleSize = () => {
      activate(key);
      panel.maximized = !panel.maximized;
      root.toggleAttribute("data-maximized", panel.maximized);
      place(panel);
      updateWindowControls(panel);
      editor.focus({preventScroll:true});
    };
    maximize.addEventListener("click", toggleSize);
    header.addEventListener("dblclick", event => { if (!event.target.closest("button")) toggleSize(); });
    root.addEventListener("pointerdown", () => activate(key), true);
    root.addEventListener("focusin", () => activate(key));
    attachWindowGesture(panel, header, false);
    attachWindowGesture(panel, grip, true);
    dismiss.addEventListener("click", () => close(key));
    header.append(heading, maximize, dismiss);
    root.append(header, editor, grip);
    panels.set(key, panel);
    space.append(root);
    place(panel, desktop);
    updateWindowControls(panel);
    pencil(key)?.setAttribute("aria-expanded", "true");
    activate(key);
    editor.focus({preventScroll:true});
  }
  const click = event => {
    const button = event.target?.closest?.("[data-prompt-expand-text]");
    if (!button || !container.contains(button) || button.disabled) return;
    open(button.dataset.promptExpandText);
  };
  container.addEventListener("click", click, true);
  return {
    refresh, closeAll,
    syncInput(key, value) {
      const panel = panels.get(key);
      if (panel && !panel.composing && panel.editor.value !== value) panel.editor.value = value;
    },
    cleanup() {
      container.removeEventListener("click", click, true);
      closeAll();
    },
  };
}

export const HMB_JEWEL_NIGHT_SHOT_PALETTE = Object.freeze({
  1: "#F472B6",
  2: "#3B82F6",
  3: "#10B981",
  4: "#8B5CF6",
  5: "#EAB308",
});

export function hmbPromptShotAccent(state) {
  return HMB_JEWEL_NIGHT_SHOT_PALETTE[hmbPromptPaletteShotNumber(state)];
}

export function hmbPromptPaletteShotNumber(state) {
  const current = normalizeShotSelection(state?.shot);
  if (!current.shot_uuid || !current.channel_uuid) return 1;
  const routing = normalizeShotCatalogRouting(state?.image_asset?.shot_catalog_routing);
  if (
    !routing.publisher_instance_uuid
    || routing.channel_uuid !== current.channel_uuid
    || routing.generation < 1
    || !/^[0-9a-f]{64}$/i.test(routing.metadata_sha256)
  ) return 1;
  const exact = normalizeShotCatalog(state?.image_asset?.shot_catalog).find((item) => (
    item.shot_uuid === current.shot_uuid
    && item.channel_uuid === current.channel_uuid
    && item.number === current.number
  ));
  return exact ? exact.number : 1;
}

export function hmbApplyPromptShotFeedback(container, state) {
  if (!container || !state) return false;
  container.__hmbSyncMediaPreview?.();
  const selectorPatched = hmbPatchPromptShotSelector(container, state);
  const dashboard = container.querySelector?.(".hmb-dashboard");
  dashboard?.setAttribute?.(
    "data-shot-number",
    String(hmbPromptPaletteShotNumber(state)),
  );
  return Boolean(selectorPatched || dashboard);
}

function hmbApplyPromptDisabledFeedback(container, disabled) {
  const locked = Boolean(disabled);
  if (locked) container.__hmbPromptRangeDragCleanup?.();
  container.querySelector?.(".hmb-dashboard")?.classList?.toggle("disabled", locked);
  for (const tab of container.querySelectorAll?.("[data-prompt-shot]") || []) {
    if (tab.disabled !== locked) tab.disabled = locked;
  }
  for (const field of container.querySelectorAll?.("[data-sound-speaker],[data-sound-speaker-action]") || []) {
    const unavailable = locked || field.hasAttribute("data-speaker-unavailable");
    if (field.disabled !== unavailable) field.disabled = unavailable;
  }
}

export function hmbPromptVerifiedShotCatalog(state) {
  const routing = normalizeShotCatalogRouting(state?.image_asset?.shot_catalog_routing);
  if (
    !routing.publisher_instance_uuid
    || !routing.channel_uuid
    || routing.generation < 1
    || !/^[0-9a-f]{64}$/i.test(routing.metadata_sha256)
  ) return [];
  const catalog = normalizeShotCatalog(state?.image_asset?.shot_catalog).filter((item) => (
    item.channel_uuid === routing.channel_uuid
  ));
  if (!catalog.length) return [];
  if (catalog.some((item, index) => (
    item.number < 1
    || item.number > 5
    || (index > 0 && item.number <= catalog[index - 1].number)
  ))) return [];
  return catalog;
}

export function hmbPromptShotOptions(state) {
  const current = normalizeShotSelection(state?.shot);
  const catalog = hmbPromptVerifiedShotCatalog(state);
  const exact = catalog.find((item) => (
    item.shot_uuid === current.shot_uuid && item.channel_uuid === current.channel_uuid
  ));
  return [
    ...(state?.multi_shot_enabled || exact ? [] : [
    {
      value: "",
      shot_uuid: "",
      channel_uuid: "",
      number: 0,
      name: catalog.length
        ? (uiLanguage(state) === "ko" ? "샷 선택" : "Select Shot")
        : (uiLanguage(state) === "ko" ? "ImageAsset 샷 연결 필요" : "Connect an ImageAsset Shot"),
      selected: true,
      placeholder: true,
    }]),
    ...catalog.map((item) => ({
      ...item,
      value: item.shot_uuid,
      selected: item.shot_uuid === exact?.shot_uuid,
    })),
  ];
}

function hmbPromptShotOptionNodes(selector) {
  const direct = Array.from(selector?.options || []);
  return direct.length
    ? direct
    : Array.from(selector?.querySelectorAll?.("option") || []);
}

function hmbPromptShotOptionLabel(item) {
  return item.placeholder
    ? item.name
    : `${String(item.number).padStart(2, "0")} · ${item.name}`;
}

// Patch only the Shot selector for backend catalog churn.  The select element
// and its change listener remain stable while option nodes are keyed by the
// publisher-owned Shot UUID, so add/rename/delete does not rebuild the topbar
// or disturb an editor elsewhere in the Prompt dashboard.
export function hmbPatchPromptShotSelector(container, state) {
  if (state?.multi_shot_enabled) {
    const list = container?.querySelector?.(".prompt-shot-list");
    if (!list) return false;
    const markup = renderPromptShotRows(state);
    const staging = list.ownerDocument.createElement("div");
    staging.innerHTML = markup;
    hmbPatchPromptShotSections(list, staging.firstElementChild, true);
    const scheduleLayout = container.__hmbPromptScheduleFluidLayout;
    if (typeof scheduleLayout === "function") scheduleLayout();
    else hmbApplyDashboardHostSizing(container, state);
    return true;
  }
  const selector = container?.querySelector?.("[data-shot-selector]");
  if (!selector) return false;
  const desired = hmbPromptShotOptions(state);
  const existing = new Map(
    hmbPromptShotOptionNodes(selector).map((option) => [clean(option?.value), option]),
  );
  const ownerDocument = selector.ownerDocument
    || container?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  const retained = new Set();
  desired.forEach((item, desiredIndex) => {
    let option = existing.get(item.value) || null;
    if (!option && ownerDocument?.createElement) option = ownerDocument.createElement("option");
    if (!option) return;
    retained.add(item.value);
    const label = hmbPromptShotOptionLabel(item);
    if (option.value !== item.value) option.value = item.value;
    if (option.textContent !== label) option.textContent = label;
    if (option.selected !== Boolean(item.selected)) option.selected = Boolean(item.selected);
    if (option.disabled !== Boolean(item.placeholder)) option.disabled = Boolean(item.placeholder);
    if (option.getAttribute?.("value") !== item.value) option.setAttribute?.("value", item.value);
    if (item.placeholder) {
      if (option.hasAttribute?.("data-shot-number")) option.removeAttribute?.("data-shot-number");
    } else if (option.getAttribute?.("data-shot-number") !== String(item.number)) {
      option.setAttribute?.("data-shot-number", String(item.number));
    }
    const ordered = hmbPromptShotOptionNodes(selector);
    const currentAtIndex = ordered[desiredIndex] || null;
    if (currentAtIndex !== option) {
      if (typeof selector.insertBefore === "function") {
        selector.insertBefore(option, currentAtIndex);
      } else if (typeof selector.appendChild === "function") {
        selector.appendChild(option);
      }
    }
  });
  existing.forEach((option, value) => {
    if (!retained.has(value)) option.remove?.();
  });

  const selected = desired.find((item) => item.selected) || desired[0];
  const selectedValue = selected?.value || "";
  if (selector.value !== selectedValue) selector.value = selectedValue;
  const hasRemote = desired.some((item) => !item.placeholder);
  const shouldDisable = !hasRemote || Boolean(state?.disabled);
  if (selector.disabled !== shouldDisable) selector.disabled = shouldDisable;
  if (shouldDisable) {
    if (!selector.hasAttribute?.("disabled")) selector.setAttribute?.("disabled", "");
  } else if (selector.hasAttribute?.("disabled")) selector.removeAttribute?.("disabled");

  const shell = selector.closest?.(".shot-selector-shell")
    || container?.querySelector?.(".shot-selector-shell");
  let remoteStatus = shell?.querySelector?.("i") || null;
  if (hasRemote) {
    if (!remoteStatus && ownerDocument?.createElement) {
      remoteStatus = ownerDocument.createElement("i");
      shell?.appendChild?.(remoteStatus);
    }
    if (remoteStatus && remoteStatus.textContent !== "REMOTE") remoteStatus.textContent = "REMOTE";
  } else {
    remoteStatus?.remove?.();
  }
  return true;
}

function hmbPromptNonShotNormalizedFingerprint(normalizedState) {
  const normalized = normalizedState || normalizeState({});
  const {
    source_sync_revision: _sourceSyncRevision,
    [UI_EDIT_REVISION_KEY]: _uiEditRevision,
    shot: _shot,
    shot_documents: _shotDocuments,
    disabled: _disabled,
    image_asset: imageAssetValue,
    picker: pickerValue,
    ...rest
  } = normalized;
  const imageAsset = { ...(imageAssetValue || {}) };
  delete imageAsset.shot_catalog;
  delete imageAsset.shot_catalog_routing;
  delete imageAsset.shot_routing;
  const picker = { ...(pickerValue || {}) };
  delete picker.shot_catalog;
  delete picker.shot_routing;
  return JSON.stringify({ ...rest, image_asset: imageAsset, picker });
}

export function hmbPromptNonShotStateFingerprint(stateValue) {
  return hmbPromptNonShotNormalizedFingerprint(normalizeState(stateValue || {}));
}

function renderShotSelector(state) {
  if (state.multi_shot_enabled) return "";
  const options = hmbPromptShotOptions(state);
  const hasRemote = options.some((item) => !item.placeholder);
  const remoteStatus = hasRemote ? "<i>REMOTE</i>" : "";
  const markup = options.map((item) => {
    return `<option value="${escapeHtml(item.value)}"${item.placeholder ? " disabled" : ` data-shot-number="${item.number}"`}${item.selected ? " selected" : ""}>${escapeHtml(hmbPromptShotOptionLabel(item))}</option>`;
  }).join("");
  return `<label class="shot-selector-shell"><span>SHOT</span><select class="shot-selector" data-shot-selector aria-label="Active Shot"${hasRemote && !state.disabled ? "" : " disabled"}>${markup}</select>${remoteStatus}</label>`;
}

function renderPromptShotRows(state, editorMarkup = "") {
  if (!state.multi_shot_enabled) return "";
  const catalog = hmbPromptVerifiedShotCatalog(state);
  const selected = normalizeShotSelection(state.shot);
  const hasActiveShot = catalog.some((shot) => (
    shot.shot_uuid === selected.shot_uuid && shot.channel_uuid === selected.channel_uuid
  ));
  const emptyMessage = uiLanguage(state) === "ko"
    ? "ImageAsset 연결 대기 중 · 같은 워크플로의 HMB ImageAsset Library에서 사용할 샷을 확인하세요."
    : "Waiting for an ImageAsset connection. Check the Shot in this workflow’s HMB ImageAsset Library.";
  const fallback = hasActiveShot ? "" : `<section class="prompt-shot-section" data-shot-uuid="" data-prompt-editor-fallback="${escapeHtml(selected.shot_uuid)}">${!catalog.length ? `<div class="prompt-shot-empty" role="status">${escapeHtml(emptyMessage)}</div>` : ""}${editorMarkup ? `<div class="prompt-shot-content" data-shot-editor="${escapeHtml(selected.shot_uuid)}">${editorMarkup}</div>` : ""}</section>`;
  return `<div class="prompt-shot-list nodrag"${catalog.length ? ' role="tablist" aria-label="Prompt Shots"' : ""}>${catalog.map((shot) => {
    const active = hasActiveShot && shot.shot_uuid === selected.shot_uuid;
    const expanded = active;
    return `<section class="prompt-shot-section" data-shot-uuid="${escapeHtml(shot.shot_uuid)}"><button type="button" role="tab" title="${escapeHtml(hmbPromptShotOptionLabel(shot))}" class="prompt-shot-row nodrag nopan${active ? " active" : ""}" data-prompt-shot="${escapeHtml(shot.shot_uuid)}" data-prompt-shot-number="${shot.number}" aria-expanded="${expanded}" aria-selected="${active}"${state.disabled ? " disabled" : ""}><span class="prompt-shot-number">${String(shot.number).padStart(2, "0")}</span><b>${escapeHtml(shot.name)}</b></button>${expanded && editorMarkup ? `<div role="tabpanel" class="prompt-shot-content" data-shot-editor="${escapeHtml(shot.shot_uuid)}">${editorMarkup}</div>` : ""}</section>`;
  }).join("")}${fallback}</div>`;
}

const shotStatusPrefix = '{"schema":"hmb-prompt-shot-status","status":';

function readPromptShotStatus(value, includeDocument = false) {
  if (typeof value !== "string" || !value.startsWith(shotStatusPrefix)) return null;
  const delimiter = ',"document":';
  const end = value.indexOf(delimiter, shotStatusPrefix.length);
  if (end < 0) return null;
  try {
    const options = JSON.parse(value.slice(shotStatusPrefix.length, end));
    if (!Number.isSafeInteger(options.shot_status_revision) ||
        !Array.isArray(options.shot_edit_locks) || !Array.isArray(options.completed_prompt_shots)) return null;
    return {options, document: includeDocument ? value.slice(end + delimiter.length, -1) : null};
  } catch { return null; }
}

function hmbPromptShotStatusChanged(previous, next) {
  const same = (before, after, equal) => {
    before = Array.isArray(before) ? before : [];
    after = Array.isArray(after) ? after : [];
    return before === after || (before.length === after.length && before.every((entry, index) => equal(entry, after[index])));
  };
  return !same(previous.shot_edit_locks, next.shot_edit_locks, (before, after) =>
    before?.channel_uuid === after?.channel_uuid && before?.shot_uuid === after?.shot_uuid)
    || !same(previous.completed_prompt_shots, next.completed_prompt_shots, (before, after) => before === after);
}

export function hmbApplyPromptShotRunState(container, channel, options = {}, previousStatus = null) {
  const locks = new Set((options.shot_edit_locks || []).filter(item => item.channel_uuid === channel).map(item => item.shot_uuid));
  const complete = new Set(options.completed_prompt_shots || []);
  for (const tab of container.querySelectorAll("[data-prompt-shot]")) {
    const shot = tab.getAttribute("data-prompt-shot");
    const locked = locks.has(shot);
    tab.toggleAttribute("data-render-locked", locked);
    const checked = complete.has(channel + "/" + shot);
    tab.toggleAttribute("data-stage-completed", checked);
    const number = tab.querySelector(".prompt-shot-number");
    if (number) {
      const mark = String(checked), title = checked ? "완료" : "";
      if (number.dataset.hmbShotCheck !== mark) number.dataset.hmbShotCheck = mark;
      if (number.title !== title) number.title = title;
    }
    let label = tab.querySelector(".prompt-shot-lock");
    if (locked) {
      if (!label) {
        label = tab.ownerDocument.createElement("span");
        label.className = "prompt-shot-lock";
        tab.appendChild(label);
      }
      const text = "로동중... 수정불가";
      if (label.textContent !== text) label.textContent = text;
    } else label?.remove();
  }
  for (const editor of container.querySelectorAll(".prompt-shot-content")) {
    const shot = editor.getAttribute("data-shot-editor");
    const locked = locks.has(shot);
    if (previousStatus) {
      // A status-only receipt reuses the same editor. A new or reattached
      // editor goes through the full control pass even if its lock is unchanged.
      const wasLocked = (previousStatus.shot_edit_locks || []).some(item => item.channel_uuid === channel && item.shot_uuid === shot);
      if (wasLocked === locked && editor.hasAttribute("data-render-locked") === locked) continue;
    }
    // Pointer capture survives an inert control. Discard the pending range
    // before locking the active editor, including a short lock between moves.
    if (locked) container.__hmbPromptRangeDragCleanup?.();
    editor.toggleAttribute("data-render-locked", locked);
    const controls = "input,select,textarea,button,[contenteditable=true],[data-frame-track],[data-image-drag-handle],.ruler";
    for (const el of editor.querySelectorAll(locked ? controls : "[data-hmb-shot-inert]")) {
      if (locked && !el.inert) {
        el.setAttribute("data-hmb-shot-inert", "");
        el.inert = true;
      } else if (!locked) {
        el.inert = false;
        el.removeAttribute("data-hmb-shot-inert");
      }
    }
  }
}

function hmbSoundTimelineLayout(clips, ko) {
  const stamp = time => Number(time.toFixed(9));
  const format = time => Number(time.toFixed(3));
  const unit = ko ? "초" : "s";
  const bars = clips.map((clip, index) => {
    const start = stamp(clip.start_seconds);
    const end = stamp(clip.start_seconds + (clip.out_seconds - clip.in_seconds));
    const label = `${index + 1}${ko ? "번" : ""} · ${format(start)}–${format(end)}${unit}`;
    return {index, start, end, label};
  });
  const overlaps = [];
  // Adjacent start/end pairs partition the timeline into spans with a constant
  // set of clips. Touching endpoints have zero duration and stay unmarked.
  const times = [...new Set(bars.flatMap(bar => [bar.start, bar.end]))].sort((a, b) => a - b);
  for (let i = 1; i < times.length; i++) {
    const start = times[i - 1], end = times[i];
    const active = bars.filter(bar => bar.start <= start && bar.end >= end);
    if (active.length < 2) continue;
    const title = `${ko ? "겹침" : "Overlap"} ${format(start)}–${format(end)}${unit}`;
    overlaps.push({start, end, title, bars:active});
  }
  return {bars, overlaps};
}

function hmbSoundOverlapMarkup(overlaps, span) {
  return overlaps.map(({start, end, title, bars}) => {
    const description = [title, ...bars.map(bar => bar.label)].join("\n");
    return `<button type="button" class="sound-clip-overlap" data-overlap-start="${start}" data-overlap-end="${end}" data-overlap-clips="${bars.map(bar => bar.index).join(",")}" title="${description}" aria-label="${description}" aria-haspopup="dialog" style="left:${100 * start / span}%;width:${100 * (end - start) / span}%"><span aria-hidden="true">${bars.map(bar => bar.index + 1).join("·")}</span></button>`;
  }).join("");
}

function hmbSoundTimeline(row, ko) {
  const enabled = hmbSoundRangeEnabled(row);
  const clips = enabled ? hmbSoundClips(row) : [];
  const seconds = ko ? "초" : "s";
  const format = value => Number(value.toFixed(3));
  const end = clip => clip.start_seconds + clip.out_seconds - clip.in_seconds;
  const span = Math.max(.01, row.duration_seconds || 0, ...clips.map(end));
  const layout = hmbSoundTimelineLayout(clips, ko);
  const buttons = layout.bars.map(bar =>
    `<button type="button" class="clip" data-sound-clip="${bar.index}" title="${bar.label}" style="left:${100 * bar.start / span}%;width:${100 * (bar.end - bar.start) / span}%">${bar.label}</button>`
  ).join("");
  return `<label class="range-check"><input type="checkbox" data-sound-range-toggle ${enabled ? "checked" : ""} ${row.duration_seconds > 0 ? "" : "disabled"}>${ko ? "샷 구간" : "Shot range"}</label>
    <div class="shot-time"><span class="time-mark">0${seconds}</span><div class="ruler" data-span="${span}" data-editable="${enabled}" title="${ko ? "빈 곳을 드래그해 구간 추가 · 구간을 더블클릭해 수정" : "Drag empty space to add a range. Double-click a range to edit it."}">${buttons}<span data-sound-overlaps>${hmbSoundOverlapMarkup(layout.overlaps, span)}</span></div><span class="time-mark">${format(span)}${seconds}</span></div>`;
}

function hmbChooseOverlappingSoundClip(host, opener, row, ko, save) {
  const dialog = host.ownerDocument.createElement("dialog");
  dialog.className = "sound-range-editor sound-range-picker";
  const labels = opener.title.split("\n");
  const indexes = opener.dataset.overlapClips.split(",").map(Number);
  const closeLabel = ko ? "닫기" : "Close";
  dialog.setAttribute("aria-label", labels[0]);
  dialog.innerHTML = `<header><b>${escapeHtml(labels[0])}</b><button type="button" data-cancel aria-label="${closeLabel}">×</button></header>`
    + indexes.map((index, i) => `<button type="button" data-overlap-option="${index}">${escapeHtml(labels[i + 1])}</button>`).join("");
  host.append(dialog);
  dialog.addEventListener("close", () => {
    if (!dialog.isConnected) return;
    dialog.remove();
    if (opener.isConnected) opener.focus({preventScroll:true});
  }, {once:true});
  dialog.querySelector("[data-cancel]").onclick = () => dialog.close();
  dialog.querySelectorAll("[data-overlap-option]").forEach(choice => {
    choice.onclick = () => {
      dialog.close();
      dialog.remove();
      hmbEditSoundClip(host, opener, row, Number(choice.dataset.overlapOption), ko, save);
    };
  });
  dialog.showModal();
  dialog.querySelector("[data-overlap-option]").focus({preventScroll:true});
}

function hmbEditSoundClip(host, opener, row, index, ko, commit) {
  const clips = hmbSoundClips(row);
  const duration = row.duration_seconds;
  const initial = clips[index];
  if (!initial) return;
  const dialog = host.ownerDocument.createElement("dialog");
  dialog.className = "sound-range-editor nodrag nopan";
  const title = `${ko ? "샷 구간" : "Shot range"} ${index + 1}`;
  dialog.setAttribute("aria-label", title);
  const input = (key, label, max) => `<label>${label}<input name="${key}" type="number" required min="0" max="${max}" step="any" value="${initial[key]}"${key === "start_seconds" ? " autofocus" : ""}></label>`;
  const closeLabel = ko ? "닫기" : "Close";
  dialog.innerHTML = `<form><header><b>${title}</b><button type="button" data-cancel title="${closeLabel}" aria-label="${closeLabel}">×</button></header>
    ${input("start_seconds", ko ? "샷에서 시작할 위치 (초)" : "Start in shot (s)", 86400)}
    ${input("in_seconds", ko ? "원본 시작 (초)" : "Source in (s)", duration)}
    ${input("out_seconds", ko ? "원본 끝 (초)" : "Source out (s)", duration)}
    <label>${ko ? "이 구간의 사운드 프롬프트" : "Sound prompt for this range"}<textarea name="prompt" rows="3" maxlength="${HMB_SOUND_PROMPT_CHARS}">${escapeHtml(initial.prompt ?? "")}</textarea></label>
    <footer><button type="button" data-remove>${ko ? "구간 삭제" : "Delete range"}</button>
    <button type="submit">${ko ? "수정" : "Save changes"}</button></footer></form>`;
  host.append(dialog);
  const form = dialog.querySelector("form");
  const restoreFocus = () => {
    if (opener.isConnected) opener.focus({preventScroll:true});
  };
  dialog.addEventListener("close", () => {
    if (!dialog.isConnected) return;
    dialog.remove();
    restoreFocus();
  }, {once:true});
  dialog.querySelector("[data-cancel]").onclick = () => dialog.close();
  const finish = () => { dialog.close(); dialog.remove(); restoreFocus(); commit(clips); };
  const remove = dialog.querySelector("[data-remove]");
  if (remove) remove.onclick = () => {clips.splice(index, 1); finish();};
  form.oninput = () => form.elements.out_seconds.setCustomValidity("");
  form.onsubmit = event => {
    event.preventDefault();
    const clip = {...initial, start_seconds: form.elements.start_seconds.valueAsNumber,
      in_seconds: form.elements.in_seconds.valueAsNumber, out_seconds: form.elements.out_seconds.valueAsNumber};
    const direction = form.elements.prompt.value;
    if (direction || Object.hasOwn(initial, "prompt")) clip.prompt = direction;
    if (clip.out_seconds <= clip.in_seconds) {
      form.elements.out_seconds.setCustomValidity(ko ? "원본 끝은 시작보다 뒤여야 합니다." : "Source out must follow source in.");
      form.reportValidity();
      return;
    }
    clips[index] = clip;
    finish();
  };
  dialog.showModal();
}

export function hmbRenderPromptSoundSources(state) {
  const korean = uiLanguage(state) === "ko";
  const rows = normalizePromptSoundSources(state.sound_sources);
  const legacyOwner = hmbSoundLegacyPromptOwner(rows);
  const promptControl = (row, index, clips = []) => {
    const instance = row?.instance_id || "";
    const key = instance ? `sound:track:${instance}` : "sound:shot";
    const title = instance && clips.length
      ? (korean ? "음원 공통 프롬프트" : "Track-wide sound prompt")
      : (korean ? "사운드 프롬프트 지시" : "Sound prompt instructions");
    const label = row ? `${title} · ${index + 1} ${row.name || row.audio || ""}`.trim() : title;
    const rangeLabel = korean ? "구간별 프롬프트 편집" : "Edit a range prompt";
    const rangeOptions = clips.map((clip, i) => `<option value="${i}">${korean ? `${i + 1}번 구간` : `Range ${i + 1}`}${clip.prompt?.trim() ? " ✓" : ""}</option>`).join("");
    const rangePicker = clips.length ? `<select data-sound-range-prompt aria-label="${rangeLabel}"${state.disabled ? " disabled" : ""}><option value="">${rangeLabel}</option>${rangeOptions}</select>` : "";
    return `<div class="sound-prompt-control"><div class="sound-prompt-heading"><span>${title}</span>${rangePicker}${hmbPromptPencilMarkup(key, label, state)}</div>
      <textarea rows="2" maxlength="${HMB_SOUND_PROMPT_CHARS}" data-sound-field="${instance ? "prompt" : "sound_prompt"}" data-sound-instance="${escapeHtml(instance)}" data-prompt-sound-editor="${escapeHtml(key)}" aria-label="${escapeHtml(label)}">${escapeHtml(hmbSoundPromptText(state, instance, legacyOwner))}</textarea></div>`;
  };
  const speakerSources = hmbNormalizeSoundSpeakerSources(state.speaker_sources);
  const targetLimit = hmbSoundSpeakerTargetLimit(speakerSources);
  const speakerByKey = new Map(speakerSources.map(source => [hmbSoundSpeakerSourceKey(source), source]));
  const speakerGroups = [
    [korean ? "이미지 시트" : "Image sheets", speakerSources.filter(source => source.kind === "image")],
    [korean ? "일반 영상" : "Videos", speakerSources.filter(source => source.kind === "video" && !source.is_mask)],
    [korean ? "마스크 영상" : "Mask videos", speakerSources.filter(source => source.is_mask)],
  ].filter(([, candidates]) => candidates.length);
  const shortLabel = source => source.label.replace(/^@(?:image|video)\d+\s*·\s*/i, "");
  const labelCounts = new Map();
  for (const source of speakerSources) {
    const name = shortLabel(source);
    labelCounts.set(name, (labelCounts.get(name) || 0) + 1);
  }
  const speakerOptionGroups = speakerGroups.map(([label, candidates]) => [
    label,
    candidates.map(candidate => {
      const key = hmbSoundSpeakerSourceKey(candidate);
      const name = shortLabel(candidate);
      const displayName = labelCounts.get(name) > 1 ? candidate.label : name;
      return {
        key,
        uncoloredKey: hmbSoundSpeakerBindingKey(candidate),
        colorKeys: candidate.colors.map(color => hmbSoundSpeakerBindingKey(candidate, color)),
        prefix: `<option value="${escapeHtml(key)}"`,
        suffix: `>${escapeHtml(displayName || label)}</option>`,
      };
    }),
  ]);
  const renderSpeakerOptions = (speakerKey, used) => speakerOptionGroups.map(([label, candidates]) => {
    const options = candidates.map(({ key, uncoloredKey, colorKeys, prefix, suffix }) => {
      const attribute = key === speakerKey ? " selected"
        : used.has(uncoloredKey) || (colorKeys.length > 0 && colorKeys.every(colorKey => used.has(colorKey)))
          ? " disabled" : "";
      return prefix + attribute + suffix;
    }).join("");
    return `<optgroup label="${label}">${options}</optgroup>`;
  }).join("");
  let unselectedSpeakerOptions;
  const speakerOptions = (speakerKey, used) => !speakerKey && used.size === 0
    ? (unselectedSpeakerOptions ??= renderSpeakerOptions("", used))
    : renderSpeakerOptions(speakerKey, used);
  const optionList = (values, current, labels) => values.map(value => `<option value="${escapeHtml(value)}"${value === current ? " selected" : ""}>${escapeHtml(labels?.[value] || value)}</option>`).join("");
  const markup = rows.map((source, index) => {
    const row = { ...source, ...state.sound_overlays?.[source.instance_id] };
    const rangeEnabled = hmbSoundRangeEnabled(row);
    const targetClips = hmbSoundClips(row);
    const commonTargets = rangeEnabled ? [] : hmbSoundSpeakerScopeTargets(hmbSoundSpeakerBindingsForScope(row), targetLimit);
    const targetColumns = Math.min(5, Math.max(1, rangeEnabled ? targetClips.length : commonTargets.length));
    const subtype = hmbPromptAudioSubtype(row);
    const applies = subtype === "Apply";
    const attrs = field => `data-sound-instance="${escapeHtml(row.instance_id)}" data-sound-field="${field}"`;
    const numeric = (field, label, minimum = 0, maximum = 86400) => `<label>${label}<input type="number" step="0.01" min="${minimum}" max="${maximum}" ${attrs(field)} value="${row[field] == null ? "" : escapeHtml(row[field])}"/></label>`;
    const toggle = (field, label) => `<label class="sound-toggle"><input type="checkbox" ${attrs(field)}${row[field] === true ? " checked" : ""}/><span>${label}</span></label>`;
    const speakerFields = (binding, rangeIndex, targetIndex, targets) => {
      const speakerKey = hmbSoundSpeakerSourceKey(binding);
      const speakerSource = speakerByKey.get(speakerKey);
      const used = hmbSoundSpeakerUsedBindings(targets, targetIndex);
      const rangeAttr = rangeIndex === null ? "" : ` data-sound-range-index="${rangeIndex}"`;
      const scope = `data-sound-instance="${escapeHtml(row.instance_id)}" data-sound-target-index="${targetIndex}"${rangeAttr}`;
      const speakerAttrs = (field, unavailable) => `${scope} data-sound-speaker="${field}"${unavailable ? " data-speaker-unavailable" : ""}${unavailable || state.disabled ? " disabled" : ""}`;
      const baseLabel = rangeIndex === null ? (korean ? "대상" : "Target")
        : (korean ? `${rangeIndex + 1}번 구간 대상` : `Range ${rangeIndex + 1} target`);
      const targetLabel = targetIndex === 0 ? baseLabel : `${baseLabel} ${targetIndex + 1}`;
      const number = (rangeIndex ?? targetIndex) + 1;
      const visibleLabel = korean ? `${number}번` : `No. ${number}`;
      const action = targetIndex === 0 ? "add" : "remove";
      const actionLabel = action === "add" ? (korean ? `${baseLabel} 추가` : `Add ${baseLabel}`)
        : (korean ? `${targetLabel} 삭제` : `Remove ${targetLabel}`);
      const atLimit = action === "add" && targets.length >= targetLimit;
      const actionDisabled = state.disabled || atLimit;
      const speakerPlaceholder = speakerSources.length || binding
        ? (korean ? "선택 안 함" : "None")
        : (korean ? "현재 샷에 선택된 참조 없음" : "No references selected in this Shot");
      const colors = speakerSource?.colors || [];
      const color = binding?.color || "";
      const missingColor = Boolean(color && !colors.includes(color));
      const colorPlaceholder = !colors.length
        ? (korean ? "선택 가능한 마스크 컬러 없음" : "No mask colors available")
        : missingColor
        ? (korean ? "컬러 다시 선택" : "Reselect color")
        : (korean ? "컬러 선택" : "Select color");
      return `<div class="sound-target-choice"><div class="sound-target-line">
        <label>${rangeIndex === null || targetIndex === 0 ? `<span class="sound-target-caption">${visibleLabel}</span>` : ""}<select aria-label="${escapeHtml(targetLabel)}" ${speakerAttrs("source", !speakerSources.length && !binding)}>
          <option value="">${speakerPlaceholder}</option>
          ${binding && !speakerSource ? `<option value="unavailable" selected disabled>${korean ? "참조 다시 선택" : "Reselect missing reference"}</option>` : ""}
          ${speakerOptions(speakerKey, used)}
        </select></label>
        <button type="button" ${scope} data-sound-speaker-action="${action}" aria-label="${escapeHtml(actionLabel)}" title="${escapeHtml(actionLabel)}"${atLimit ? " data-speaker-unavailable" : ""}${actionDisabled ? " disabled" : ""}>${action === "add" ? "+" : "×"}</button>
      </div>
        ${speakerSource?.is_mask ? `<label class="sound-target-color">${targetIndex === 0 ? (korean ? "마스크 컬러" : "Mask color") : ""}<select aria-label="${escapeHtml(targetLabel)} ${korean ? "마스크 컬러" : "Mask color"}" ${speakerAttrs("color", !colors.length)}>
          <option value=""${!color || missingColor ? " selected" : ""}${color && used.has(hmbSoundSpeakerBindingKey(speakerSource)) ? " disabled" : ""}>${colorPlaceholder}</option>${colors.map(value =>
            `<option value="${escapeHtml(value)}"${value === color ? " selected" : used.has(hmbSoundSpeakerBindingKey(speakerSource, value)) ? " disabled" : ""}>${escapeHtml(value)}</option>`).join("")}
        </select></label>` : ""}
      </div>`;
    };
    const speakerScope = (targets, rangeIndex, draft = false) => {
      const fields = (targets.length ? targets : [null]).map((binding, targetIndex) =>
        speakerFields(binding, rangeIndex, targetIndex, targets));
      if (rangeIndex === null) {
        return fields.map(target => `<div class="sound-range-speaker sound-speaker-reference">${target}</div>`).join("");
      }
      return `<div class="sound-range-speaker"${draft ? " data-sound-range-draft" : ""}>${fields.join("")}</div>`;
    };
    const targetMarkup = !rangeEnabled ? speakerScope(commonTargets, null) : targetClips.length
      ? targetClips.map((clip, index) => speakerScope(
        hmbSoundSpeakerScopeTargets(hmbSoundSpeakerBindingsForScope(row, clip), targetLimit), index)).join("")
      : speakerScope(hmbSoundSpeakerScopeTargets(
        hmbNormalizeSoundSpeakerBindings(row.pending_range_speaker_bindings), targetLimit), 0, true);
    return `<div class="sound-binding-row" data-sound-row="${escapeHtml(row.instance_id)}">
      <div class="sound-header-scroll"><div class="sound-binding-main">
        <b>${String(index + 1).padStart(2, "0")} · <span data-sound-token>${escapeHtml(applies && row.audio || "OFF")}</span> ${escapeHtml(row.name || "")}</b>
        <label class="sound-type">${korean ? "유형" : "Type"}<select ${attrs("role")}>${optionList(HMB_SOUND_ROLES, HMB_SOUND_ROLES.includes(row.role) ? row.role : "Dialogue", korean && {Dialogue:"대사", SFX:"효과음", Ambience:"환경음", Music:"음악"})}</select></label>
        <div class="sound-output" role="group" aria-label="${korean ? "출력" : "Output"}">
          <span class="sound-output-caption">${korean ? "출력" : "Output"}</span>
          ${[["reference", korean ? "제네레이터 사용" : "Use in Generator"], ["mix", korean ? "Color LUT 사용" : "Use in Color LUT"]].map(([output, label]) => {
            const checked = applies && (row.purpose === output || row.purpose === "both");
            const required = applies && row.purpose === output;
            return `<label class="sound-toggle"><input type="checkbox" data-sound-output="${output}"${checked ? " checked" : ""}${required || state.disabled ? " disabled" : ""}/><span>${label}</span></label>`;
          }).join("")}
          <label class="sound-toggle" title="${korean ? "제네레이터에 사용하는 대사에만 립싱크가 자동 적용됩니다." : "Lip-sync applies automatically to dialogue used in Generator."}"><input type="checkbox" data-sound-lipsync disabled${hmbSoundLipsyncActive(row) ? " checked" : ""}/><span>${korean ? "자동 립싱크" : "Auto lip-sync"}</span></label>
        </div>
      </div></div>
      <div class="sound-binding-detail">
        <div class="range-line">${hmbSoundTimeline(row, korean)}<div class="gain">${numeric("gain_db", "dB", -60, 12)}</div>${toggle("loop", korean ? "반복" : "Loop")}</div>
        <div class="sound-range-targets" style="--target-columns:${targetColumns}">${targetMarkup}</div>
        ${promptControl(row, index, rangeEnabled ? targetClips : [])}

      </div>
    </div>`;
  }).join("");
  const empty = `<div class="sound-binding-empty">${korean ? "Sound Library에서 음원을 선택해 연결하세요. 파일과 타임라인은 Sound Library에서 관리합니다." : "Connect selected Sound Library tracks. Files and the timeline stay in Sound Library."}</div>`;
  return markup || `${empty}${promptControl()}`;
}

function render(state, includeStyle = true, deferredColorMarkup = null, deferVideos = false) {
  const paletteShotNumber = hmbPromptPaletteShotNumber(state);
  const images = state.images || [];
  const deferredTargets = images.length >= HMB_EAGER_PROMPT_TARGET_OPTIONS_LIMIT;
  const renderTargetOptions = hmbRenderImageTargetOptions(images, state, deferredTargets);
  const renderColorOptions = hmbRenderColorPickOptions(state, deferredColorMarkup);
  const videos = state.videos || [];
  const showProjectHelp = superWingsFieldHelpApplies(state);
  const groupBFields = TEXT_FIELDS.filter((x) => x[3] === "image").map(([key, label, ph]) => textField(key, label, state.text[key], ph, state, showProjectHelp)).join("");
  const groupDFields = TEXT_FIELDS.filter((x) => x[3] === "video").map(([key, label, ph]) => textField(key, label, state.text[key], ph, state, showProjectHelp)).join("");
  const hImageSources = groupHeightStyle(state, "imageSources");
  const hImageText = groupHeightStyle(state, "imageText");
  const hVideoSources = groupHeightStyle(state, "videoSources");
  const hSoundSources = groupHeightStyle(state, "soundSources");
  const hVideoText = groupHeightStyle(state, "videoText");
  const editorMarkup = `<div class="layout nodrag"${state.manual_rebind?.required ? ' inert aria-disabled="true"' : ""}>
      <main class="center">
        <section class="group-card image-card" data-group-id="imageSources" ${hImageSources}><h3>${escapeHtml(uiText(state, "image_source_binding", "IMAGE SOURCE BINDING"))} <b>${state.status.active_images} / ${state.status.max_images}</b></h3><div class="group-body source-scrollbox" data-scroll-id="imageSources" data-hmb-scroll-viewport ${state.shot?.shot_uuid ? `data-hmb-wheel-key="${escapeHtml(JSON.stringify(["prompt-images", state.shot.channel_uuid, state.shot.shot_uuid]))}"` : ""}><div class="source-header image-header"><span>#</span><span>${escapeHtml(uiText(state, "name", "NAME"))}</span><span>${escapeHtml(uiText(state, "main_type", "MAIN TYPE"))}</span><span>${escapeHtml(uiText(state, "sub_type", "SUB TYPE"))}</span><span>${escapeHtml(uiText(state, "target", "TARGET"))}</span><span class="image-video-surface-columns"><span>${escapeHtml(uiText(state, "video_color_pick", "VIDEO / COLOR PICK"))}</span><span class="image-surface-heading">${escapeHtml(uiText(state, "surface_2d", "2DSurface"))}</span></span><span></span></div>${images.map((item, idx) => renderImageRow(item, idx, images, state, renderTargetOptions, deferredTargets, renderColorOptions, Boolean(deferredColorMarkup), deferVideos)).join("")}${renderImageAddRow(images, state)}${renderImageLinkNotices(state)}</div><div class="group-resize-bar nodrag" data-resize-group="imageSources" title="${escapeHtml(uiText(state, "resize_group", "Drag down/up to resize this center group"))}"></div></section>
        <section class="group-card video-card" data-group-id="videoSources" ${hVideoSources}><h3>${escapeHtml(uiText(state, "video_source_binding", "VIDEO SOURCE BINDING"))} <b>${state.status.active_videos} / ${state.status.max_videos}</b></h3><div class="group-body source-scrollbox" data-scroll-id="videoSources"><div class="source-header video-header"><span>#</span><span>${escapeHtml(uiText(state, "name", "NAME"))}</span><span>${escapeHtml(uiText(state, "main_type", "MAIN TYPE"))}</span><span>${escapeHtml(uiText(state, "sub_type", "SUB TYPE"))}</span><span>${escapeHtml(uiText(state, "keep_out", "KEEP OUT"))}</span><span></span></div>${videos.map((item, idx) => renderVideoRow(item, idx, images, state)).join("")}${renderVideoAddRow(videos, state)}</div><div class="group-resize-bar nodrag" data-resize-group="videoSources" title="${escapeHtml(uiText(state, "resize_group", "Drag down/up to resize this center group"))}"></div></section>
        <section class="group-card sound-card" data-group-id="soundSources" ${hSoundSources}><h3>${escapeHtml(uiLanguage(state) === "ko" ? "사운드 / 발화 / 립싱크 바인딩" : "SOUND / SPEECH / LIP-SYNC BINDING")} <b>${state.sound_sources?.length || 0} / 64</b></h3><div class="group-body source-scrollbox" data-scroll-id="soundSources">${hmbRenderPromptSoundSources(state)}</div><div class="group-resize-bar nodrag" data-resize-group="soundSources" title="Resize sound binding"></div></section>
        <section class="group-card imgtext" data-group-id="imageText" ${hImageText}><h3>${escapeHtml(uiText(state, "image_text_context", "SHOT TEXT DIRECTION / EXACT LITERALS"))} <b>${escapeHtml(uiText(state, "scene_level_notes", "scene-level notes"))}</b></h3><div class="group-body"><div class="text-grid">${groupBFields}</div></div><div class="group-resize-bar nodrag" data-resize-group="imageText" title="${escapeHtml(uiText(state, "resize_group", "Drag down/up to resize this center group"))}"></div></section>
        <section class="group-card vtext" data-group-id="videoText" ${hVideoText}><h3>${escapeHtml(uiText(state, "video_vfx", "VFX"))}</h3><div class="group-body"><div class="text-grid">${groupDFields}</div></div><div class="group-resize-bar nodrag" data-resize-group="videoText" title="${escapeHtml(uiText(state, "resize_group", "Drag down/up to resize this center group"))}"></div></section>
      </main>
    </div>`;
  return `${includeStyle ? `<style>
      .text-field-heading{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px}
      .text-field .text-field-heading>span{margin:0}
      .text-field-heading [data-prompt-field-source]{margin-left:auto;color:#b5c2d7;font-size:.76em;font-weight:normal}
      .text-field-heading [data-prompt-field-source]:empty{display:none}
      .prompt-expand-text{display:grid;place-items:center;width:24px;height:24px;flex:0 0 24px;padding:0;box-sizing:border-box;
        border:1px solid #34455f;border-radius:6px;background:#141e30;color:#a9c7fa;cursor:pointer}
      .prompt-expand-text:hover,.prompt-expand-text:focus-visible,.prompt-expand-text[aria-expanded="true"]{color:#e1efff;border-color:#7aa2e9;outline:none}
      .prompt-expand-text:disabled{opacity:.45;cursor:default}
      .sound-card .group-body{padding:8px;display:flex;flex-direction:column;gap:8px}
      .sound-binding-row{border:1px solid rgba(148,163,184,.25);border-radius:6px;padding:2px 7px;background:#101827}
      .sound-header-scroll{min-width:0;overflow-x:auto}
      .sound-card .sound-binding-main{display:grid;grid-template-areas:"name type output";grid-template-columns:minmax(105px,1fr) minmax(95px,.8fr) minmax(max-content,3fr);align-items:start;gap:8px}
      .sound-binding-main>b{grid-area:name;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;line-height:30px}
      .sound-card .sound-type{grid-area:type;flex-direction:row;align-items:center;gap:5px}
      .sound-range-targets{display:grid;grid-template-columns:repeat(var(--target-columns),clamp(180px,calc((100% - 24px) / 5),320px));min-width:0;overflow-x:auto;align-items:start;gap:6px;overscroll-behavior-x:contain}
      .sound-range-speaker{display:grid;align-content:start;gap:3px;padding:1px 6px;border:1px solid #334155;border-radius:5px}
      .sound-target-choice{display:grid;align-items:end;gap:6px}
      .sound-range-speaker .sound-target-choice{grid-template-columns:minmax(0,1fr)}
      .sound-target-line{display:flex;align-items:end;gap:4px;min-width:0}
      .sound-card .sound-target-line label{display:grid;grid-template-columns:3.1em minmax(0,1fr);align-items:center;flex:1;min-width:0}
      .sound-target-caption{white-space:nowrap}
      .sound-target-line select{grid-column:2}
      .sound-target-line button{flex:0 0 27px;height:30px;border:1px solid #3f5b79;border-radius:5px;background:#10203a;color:#c3dbf7;font-size:15px;cursor:pointer}
      .sound-target-line button:disabled{opacity:.45;cursor:default}
      .sound-card label{display:flex;flex-direction:column;gap:3px;font-size:10px;line-height:16px;color:#a8b8cf}
      .sound-card input,.sound-card select,.sound-card textarea{min-width:0;width:100%;box-sizing:border-box;background:#0a1120;color:#e2e8f0;border:1px solid #334155;border-radius:4px;padding:5px;font-size:11px}
      .sound-card .sound-binding-main label{white-space:nowrap}
      .sound-card :is(.sound-binding-main,.sound-range-targets) select{min-height:30px;padding-block:4px;line-height:18px;white-space:nowrap;text-overflow:ellipsis}
      .sound-card .sound-output{grid-area:output;min-width:max-content;margin:0;padding:0;border:0;display:flex;align-items:center;gap:10px}
      .sound-card .sound-output .sound-toggle{min-height:30px}
      .sound-output-caption{font-size:10px;line-height:16px;color:#a8b8cf;white-space:nowrap}
      .sound-card .sound-toggle{display:inline-flex;flex-direction:row;align-items:center;gap:5px;min-height:20px;white-space:nowrap}
      .sound-card .sound-toggle input{flex:0 0 14px;width:14px;height:14px;margin:0;padding:0}
      .sound-card .sound-toggle>span{flex:none}
      .sound-card .sound-binding-detail{display:grid;grid-template-columns:minmax(0,1fr);gap:2px;margin-top:3px}
      .sound-prompt-heading{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:3px;color:#a8b8cf;font-size:10px;line-height:16px}
      .sound-prompt-heading .prompt-expand-text{flex-basis:21px;width:21px;height:21px}
      .sound-prompt-control textarea{display:block;resize:vertical;min-height:34px;height:36px;line-height:16px}
      .sound-binding-empty{flex:none;min-height:34px;color:#94a3b8;padding:8px;border:1px dashed #334155;font-size:11px;line-height:16px;overflow-wrap:anywhere}
      .sound-card .range-line{display:flex;align-items:center;gap:7px;min-height:30px}
      .sound-card .range-line label{flex-direction:row;align-items:center;white-space:nowrap}
      .sound-card .range-check{display:inline-flex;align-items:center;gap:6px;border:1px solid #20768a;background:#102d37;border-radius:5px;color:#bbf6fa;padding:5px 7px;font-weight:700}
      .sound-card .range-check input{width:13px;height:13px;accent-color:#1694a7;margin:0}
      .sound-card .shot-time{flex:1;min-width:0;display:flex;align-items:center;gap:7px}
      .sound-card .ruler{position:relative;height:29px;flex:1;border:1px solid #245969;border-radius:5px;background:repeating-linear-gradient(90deg,#0b131e 0 calc(12.5% - 1px),#203441 calc(12.5% - 1px) 12.5%);overflow:hidden}
      .sound-card .clip{position:absolute;top:3px;height:21px;background:linear-gradient(#147483,#125366);border:1px solid #39a6b4;border-radius:5px;color:#f0fdff;font-size:10px;font-weight:650}
      .sound-card .clip[aria-pressed=true]{border-color:#8fe3e9;box-shadow:inset 0 0 0 1px #68b8c3}
      .sound-card .sound-clip-overlap{position:absolute;top:3px;height:21px;z-index:1;min-width:0;padding:0;border:0;border-radius:3px;background:#f5b9a4;box-shadow:inset 0 0 0 1px #dda08a;cursor:pointer;container-type:inline-size;overflow:hidden;white-space:nowrap;font-size:10px;font-weight:700;color:#482e27}
      @container (max-width:23px){.sound-clip-overlap span{visibility:hidden}}
      .sound-card .ruler button:focus-visible{outline:2px solid white;outline-offset:0}
      .sound-card .clip:before,.sound-card .clip:after{content:"";position:absolute;top:4px;bottom:4px;width:2px;background:#8bd2d9}.sound-card .clip:before{left:4px}.sound-card .clip:after{right:4px}
      .sound-card .time-mark{color:#acbfce;font:10px monospace}
      .sound-card .ruler[data-editable=true]{cursor:crosshair;touch-action:none}
      .sound-card .gain input{width:39px;height:25px}

      .sound-card .clip{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;min-width:3px;padding:0;touch-action:none;cursor:grab}
      .sound-range-editor{position:fixed;inset:12px;margin:auto;width:300px;max-width:calc(100% - 24px);height:fit-content;max-height:calc(100% - 24px);
        overflow:auto;overscroll-behavior:contain;box-sizing:border-box;background:#101827;color:#e2e8f0;border:1px solid #377080;border-radius:8px;padding:14px}
      .sound-range-editor form{display:grid;gap:10px}
      .sound-range-editor header{display:flex;align-items:center;justify-content:space-between;gap:10px}
      .sound-range-editor [data-cancel]{display:grid;place-items:center;width:28px;height:28px;padding:0;font-size:19px;line-height:1}
      .sound-range-editor footer{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px}
      .sound-range-picker[open]{display:grid;gap:6px}
      .sound-range-picker [data-overlap-option]{text-align:left;padding:7px 10px;border:1px solid #7e625e;border-radius:5px;background:#242028;color:#f6dfd7;cursor:pointer}
      .sound-range-editor::backdrop{background:#07102077}
      @container (max-width:850px){
        .sound-card .sound-binding-main{grid-template-areas:"name name" "type output";grid-template-columns:minmax(92px,.7fr) minmax(max-content,1.45fr);gap:3px 6px}
        .sound-binding-main>b{line-height:16px}
        .sound-card .sound-output{gap:5px}
      }
      @container (max-width:600px){
        .sound-card .sound-binding-main{column-gap:4px}
        .sound-card .sound-output,.sound-card .sound-output .sound-toggle{gap:2px}
        .sound-target-line button{flex-basis:24px}
        .sound-card .range-line{gap:3px}.sound-card .time-mark{display:none}
      }
      .hmb-dashboard :is(button,input,select,textarea):not([data-hmb-native-identity] *):not([data-hmb-native-actions] *){font-family:inherit}
      .image-video-surface-columns{display:grid;grid-template-columns:minmax(0,1fr) 4.5rem;gap:8px;align-items:start;min-width:0}
      .image-surface-heading{text-align:center;white-space:nowrap}
      .image-surface-control{display:flex;align-items:center;justify-content:center;min-height:30px;cursor:pointer}
      .image-surface-control .image-surface-checkbox{width:16px;height:16px;margin:0;accent-color:#ec4899;cursor:pointer}
      .image-surface-control .image-surface-checkbox:disabled{opacity:.35;cursor:default}
    .hmb-dashboard-clip{width:100%;height:100%;min-width:0;min-height:0;max-width:none;max-height:none;overflow:hidden;background:#050812;box-sizing:border-box;display:flex;flex-direction:column;flex:1 1 auto}
    .hmb-dashboard{--bg:#0b0f19;--panel:#0f172a;--muted:#94a3b8;--line:rgba(148,163,184,.18);--pink:#ec4899;--orange:#f97316;--cyan:#06b6d4;--green:#22c55e;--purple:#a855f7;--safe-x:16px;width:100%;height:100%;min-width:0;min-height:0;max-width:none;max-height:none;padding-left:var(--safe-x);padding-right:var(--safe-x);overflow:hidden;display:flex;flex-direction:column;flex:1 1 auto;background:radial-gradient(circle at 15% 0%,rgba(14,165,233,.16),transparent 34%),linear-gradient(180deg,#0b1120,#050812);color:#e2e8f0;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;border:1px solid rgba(148,163,184,.2);border-radius:11px;box-shadow:0 0 34px rgba(14,165,233,.12);box-sizing:border-box;resize:none;container-type:inline-size}
    .hmb-dashboard *{box-sizing:border-box;min-width:0}.topbar{height:58px;flex:0 0 58px;padding:8px 13px;border-bottom:1px solid rgba(148,163,184,.14);background:linear-gradient(90deg,rgba(30,41,59,.92),rgba(15,23,42,.78))}.title{flex:1 1 auto;display:flex;align-items:center;gap:12px;overflow:hidden;color:#f8fafc;font-size:15px;font-weight:850;letter-spacing:.01em;white-space:nowrap;text-overflow:ellipsis}.title>span:last-child{overflow:hidden;text-overflow:ellipsis}.title-mark{flex:0 0 35px;width:35px;height:35px;display:grid;place-items:center;border:1px solid rgba(244,114,182,.5);border-radius:8px;background:linear-gradient(145deg,rgba(190,24,93,.28),rgba(88,28,135,.22));color:#f9a8d4;font-size:10px;font-weight:950;letter-spacing:.04em;box-shadow:inset 0 0 0 1px rgba(255,255,255,.035),0 0 10px rgba(168,85,247,.13)}.topbar{display:flex;align-items:center;gap:12px}.prompt-publish-status{flex:0 1 230px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--hmb-status-error);font-size:9px;font-weight:800;text-align:right}.prompt-publish-status:empty{display:none}.layout{display:grid;grid-template-columns:minmax(0,1fr);gap:0;flex:1 1 auto;min-height:0;height:100%;overflow:hidden;padding:8px}.center{min-height:0;border:1px solid var(--line);border-radius:10px;background:linear-gradient(180deg,rgba(15,23,42,.74),rgba(2,6,23,.72));padding:8px;overflow:hidden;scrollbar-gutter:auto;display:flex;flex-direction:column;gap:8px;align-content:stretch}.group-card{margin:0;border:1px solid var(--line);border-radius:10px;background:rgba(2,6,23,.54);overflow:hidden;display:flex;flex-direction:column;min-height:0;max-height:none;flex:0 0 auto}.group-card h3{margin:0;padding:8px 12px;font-size:12px;letter-spacing:.04em;border-bottom:1px solid rgba(148,163,184,.14);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:0 0 auto}.group-card h3 b{font-size:10px;color:#94a3b8;font-weight:600}.group-body{flex:1 1 auto;min-height:0;overflow:hidden}.source-scrollbox{overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain}.source-scrollbox .source-header{position:sticky;top:0;z-index:5;background:linear-gradient(180deg,#080d1a,#090e1b)}.source-scrollbox .source-row:last-child{border-bottom:1px solid rgba(148,163,184,.1)}.group-resize-bar{flex:0 0 10px;min-height:10px;border-top:1px solid rgba(148,163,184,.16);background:linear-gradient(90deg,transparent,rgba(148,163,184,.18),transparent);cursor:ns-resize;touch-action:none;user-select:none;position:relative}.group-resize-bar::before{content:"";position:absolute;left:50%;top:3px;width:38px;height:3px;transform:translateX(-50%);border-radius:99px;background:rgba(148,163,184,.52)}.group-resize-bar:hover::before{background:#67e8f9}.keep-out-resize-shell{display:flex;flex-direction:column;width:100%;min-height:0}.keep-out-field .source-note-input{height:34px;min-height:34px;max-height:34px;resize:none;border-radius:7px 7px 0 0}.keep-out-resize-bar{height:9px;min-height:9px;border:1px solid rgba(148,163,184,.24);border-top:0;border-radius:0 0 7px 7px;background:linear-gradient(90deg,transparent,rgba(148,163,184,.18),transparent);cursor:ns-resize;touch-action:none;user-select:none;position:relative}.keep-out-resize-bar::before{content:"";position:absolute;left:50%;top:3px;width:28px;height:2px;transform:translateX(-50%);border-radius:99px;background:rgba(148,163,184,.52)}.keep-out-resize-bar:hover::before{background:#67e8f9}.image-card{border-color:rgba(236,72,153,.58)}.image-card h3{color:#fb7185}.imgtext{border-color:rgba(168,85,247,.55)}.imgtext h3{color:#c084fc}.video-card{border-color:rgba(249,115,22,.7)}.video-card h3{color:#fb923c}.vtext{border-color:rgba(59,130,246,.55)}.vtext h3{color:#60a5fa}.source-header,.source-row{display:grid;gap:8px;align-items:start}.image-header,.source-row.image{grid-template-columns:2.75rem minmax(0,.78fr) minmax(0,.95fr) minmax(0,.82fr) minmax(0,.82fr) minmax(0,.92fr) 3.6rem}.video-header,.source-row.video{grid-template-columns:2.75rem minmax(0,.84fr) minmax(0,.95fr) minmax(0,.95fr) minmax(0,1.36fr) 3rem}.source-header{min-height:22px;padding:5px 10px;color:#b6c5d2;font-size:10px;font-weight:800;border-bottom:1px solid rgba(148,163,184,.11)}.source-header span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.source-row{padding:6px 10px;border-bottom:1px solid rgba(148,163,184,.1)}.source-row:last-child{border-bottom:none}.source-num{font-weight:800;color:#f8fafc;font-size:11px;line-height:1.3;overflow:hidden;text-overflow:ellipsis}.source-num b{font-size:9px;color:#94a3b8}.source-label,.source-role,.text-field{min-width:0}.source-label input,.source-label textarea,.source-select,.source-target-input,.text-field textarea,.text-field input{width:100%;min-width:0;border-radius:7px;border:1px solid rgba(148,163,184,.24);background:#090d16;color:#e2e8f0;padding:8px;font-size:11px;outline:none}.source-label input,.source-label textarea,.text-field textarea,.text-field input,.custom-inline-input,.custom-fields-panel input{caret-color:#67e8f9}.source-label input::selection,.source-label textarea::selection,.text-field textarea::selection,.text-field input::selection,.custom-inline-input::selection,.custom-fields-panel input::selection{background:rgba(34,211,238,.34);color:#f8fafc}.source-label input:focus,.source-label textarea:focus,.source-select:focus,.source-target-input:focus,.text-field textarea:focus,.text-field input:focus{border-color:#22d3ee;box-shadow:0 0 0 1px rgba(34,211,238,.38),inset 0 0 0 1px rgba(34,211,238,.08);background:#07111b}.source-label small,.source-role small{display:block;margin-top:5px;color:#94a3b8;font-size:9px;line-height:1.25;overflow:hidden;text-overflow:ellipsis}.source-label textarea{resize:none;min-height:34px;line-height:1.35}.source-note-input{height:34px;min-height:34px;max-height:34px;resize:none}.source-status{display:flex;gap:6px;align-items:center;justify-content:flex-end}.source-actions{display:flex;gap:4px;align-items:center;justify-content:flex-end}.source-actions.image-actions{display:grid;grid-template-columns:24px 24px;grid-template-rows:28px 28px;gap:4px;align-items:center;justify-content:flex-end}.image-order-controls{display:grid;width:24px;height:28px;grid-template-rows:1fr 1fr;gap:2px}.source-actions.image-actions .image-order-controls button{width:24px;height:13px;min-height:0;padding:0;border-radius:5px;font-size:8px;line-height:1}.binding-scope-stack,.color-pick-stack{display:flex;flex-direction:column;gap:4px}.binding-scope-entry,.color-binding-entry{display:flex;flex-direction:column;gap:4px}.color-binding-entry{display:block}.binding-scope-cell select,.color-pick-cell select{height:30px;padding:5px 6px}.video-color-pick-wrap{display:grid;grid-template-columns:2rem minmax(0,1fr);gap:4px;align-items:start}.video-color-pick-wrap .image-video-index{height:30px;padding:0 2px;text-align:center;text-align-last:center;font-weight:800}.video-color-pick-wrap .image-video-index:disabled{opacity:.55;cursor:not-allowed}.binding-video-index{padding:0 2px!important;text-align:center;text-align-last:center;font-weight:800}.custom-inline-input,.custom-fields-panel input{width:100%;border-radius:7px;border:1px solid rgba(34,211,238,.28);background:#07111b;color:#dbeafe;padding:7px;font-size:10px;outline:none}.custom-inline-input:focus,.custom-fields-panel input:focus{border-color:#22d3ee}.custom-fields-panel{grid-column:2 / 7;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding:6px 8px;border:1px solid rgba(34,211,238,.22);border-radius:8px;background:rgba(8,47,73,.12)}.custom-fields-panel label{display:flex;flex-direction:column;gap:4px}.custom-fields-panel span{font-size:9px;font-weight:800;color:#67e8f9}.video-custom-panel{grid-column:2 / 6}.source-row.image-add-row,.source-row.video-add-row{border-bottom:1px solid rgba(148,163,184,.1);padding-top:6px;padding-bottom:6px}.source-actions button{flex:0 0 24px;width:24px;height:28px;border-radius:7px;border:1px solid rgba(148,163,184,.22);background:#0b1220;color:#94a3b8;cursor:pointer;font-weight:800;line-height:1}.source-actions button:hover{border-color:#67e8f9;color:#67e8f9}.source-actions button.clear-source:hover{border-color:#fb7185;color:#fb7185}.source-actions button:disabled{opacity:.35;cursor:not-allowed}.clear-source{}.add-note{margin:10px;border:1px dashed rgba(148,163,184,.25);border-radius:8px;padding:9px;text-align:center;color:#94a3b8;font-size:11px}.notes{margin:0 10px 10px;color:#cbd5e1;font-size:10px;line-height:1.45}.text-grid{display:grid;grid-template-columns:1fr;align-items:stretch;align-content:stretch;gap:7px;padding:7px;height:100%;min-height:0}.imgtext .text-grid{grid-template-columns:repeat(4,minmax(0,1fr))}.vtext .text-grid{grid-template-columns:1fr}.imgtext .group-body,.vtext .group-body{overflow:hidden;min-height:0}.text-field{display:flex;flex-direction:column;min-width:0;min-height:0}.text-field span{display:block;font-size:10px;color:#cbd5e1;margin-bottom:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.text-field textarea{resize:none;display:block;flex:1 1 auto;height:100%;min-height:0;max-height:none}.warning{margin:10px 0 0;padding:8px;border:1px solid rgba(249,115,22,.35);border-radius:8px;color:#fed7aa;background:rgba(124,45,18,.16);font-size:10px;line-height:1.4}
    .video-color-pick-wrap{display:block}.color-binding-entry{display:grid;grid-template-columns:2rem minmax(0,1fr);gap:4px;align-items:start}
    .shot-selector-shell{flex:0 1 290px;width:290px;max-width:290px;height:30px;display:flex;align-items:center;gap:6px;padding:3px 7px;border:1px solid var(--hmb-shot-line);border-radius:8px;background:linear-gradient(180deg,rgba(var(--hmb-shot-rgb),.24),rgba(15,23,42,.88));box-shadow:0 0 12px var(--hmb-shot-glow)}.shot-selector-shell>span,.shot-selector-shell>i{flex:0 0 auto;color:var(--hmb-shot-soft);font-size:8px;font-style:normal;font-weight:900;letter-spacing:.08em}.shot-selector-shell>i{color:var(--hmb-shot-accent)}.shot-selector{flex:1 1 auto;width:100%;height:22px;padding:0 7px;border:0;border-radius:5px;background:#07101f;color:#dbeafe;font-size:10px;font-weight:800;outline:none}.shot-selector:focus-visible{box-shadow:0 0 0 1px var(--hmb-shot-accent),0 0 10px var(--hmb-shot-glow)}.shot-selector:disabled{opacity:.72}
    .source-row{transition:none}
    .image-card [data-hmb-image-selection-hidden]{display:none}
    .frame-binding-row{grid-column:1/-1;display:grid;grid-template-columns:3.55rem minmax(0,.78fr) minmax(0,.95fr) minmax(0,.82fr) minmax(0,.82fr) minmax(0,.92fr) 3.6rem;gap:8px;align-items:center;min-height:36px;margin-top:-2px}.frame-range-toggle-wrap{grid-column:1;position:relative;display:flex;align-items:center;min-width:0;color:#cbd5e1;font-size:8px;font-weight:800;line-height:1;cursor:pointer}.frame-range-toggle{position:absolute;inset:0;inline-size:100%;block-size:100%;margin:0;opacity:0;pointer-events:auto;cursor:pointer;z-index:2}.frame-range-toggle-ui{width:100%;min-width:52px;height:24px;display:inline-flex;align-items:center;justify-content:space-between;gap:3px;padding:0 5px;border:1px solid rgba(148,163,184,.28);border-radius:7px;background:#090d16;color:#94a3b8;white-space:nowrap;overflow:hidden}.frame-range-toggle:hover+.frame-range-toggle-ui,.frame-range-toggle:focus-visible+.frame-range-toggle-ui{border-color:rgba(34,211,238,.62);color:#cbd5e1;box-shadow:0 0 0 1px rgba(34,211,238,.2)}.frame-range-toggle-ui b,.frame-range-toggle-ui em{font-size:7px;font-style:normal;font-weight:900;letter-spacing:.02em}.frame-range-toggle-ui em{min-width:17px;text-align:center;color:#64748b}.frame-range-toggle:checked+.frame-range-toggle-ui{border-color:rgba(34,211,238,.52);background:rgba(8,145,178,.18);color:#e0f2fe}.frame-range-toggle:checked+.frame-range-toggle-ui em{color:#67e8f9}.frame-range-toggle:disabled+.frame-range-toggle-ui{opacity:.42;cursor:not-allowed}.frame-track-shell{grid-column:2/5;display:grid;grid-template-columns:3.25rem minmax(0,1fr) 3.25rem;align-items:center;gap:5px;min-width:0}.frame-track-stage{position:relative;min-width:0}.frame-domain-number{width:100%;height:26px;border:1px solid rgba(148,163,184,.28);border-radius:7px;background:#090d16;color:#e2e8f0;padding:2px 4px;font-size:9px;font-weight:800;font-variant-numeric:tabular-nums;text-align:center;outline:none}.frame-domain-number:focus{border-color:#22d3ee;box-shadow:0 0 0 1px rgba(34,211,238,.3)}.frame-domain-number[readonly]{border-color:rgba(34,211,238,.25);background:rgba(8,47,73,.18);color:#bae6fd;cursor:default}.frame-domain-number.is-hidden{visibility:hidden;pointer-events:none}.frame-track{position:relative;height:26px;border:1px solid rgba(148,163,184,.26);border-radius:7px;background:#070d17;overflow:hidden;touch-action:none;user-select:none}.frame-track.editable{cursor:crosshair;border-color:rgba(34,211,238,.42)}.frame-track:focus{outline:1px solid #22d3ee;outline-offset:1px}.frame-track-grid{position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0,transparent calc(10% - 1px),rgba(148,163,184,.09) calc(10% - 1px),rgba(148,163,184,.09) 10%)}.frame-track>em{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#718096;font-size:8px;font-style:normal;font-weight:800;letter-spacing:.05em;pointer-events:none}.frame-binding-row.enabled .frame-track>em{justify-content:flex-end;padding-right:7px;color:#fbbf24}.frame-binding-row.invalid .frame-track{border-color:rgba(248,113,113,.65)}.frame-binding-row.invalid .frame-track>em{color:#fca5a5}.frame-range-bar{position:absolute;z-index:2;top:3px;height:18px;min-width:2px;border:1px solid #22d3ee;border-radius:5px;background:linear-gradient(180deg,rgba(34,211,238,.78),rgba(8,145,178,.72));cursor:grab;overflow:visible}.frame-range-bar.selected{border-color:#f8fafc;box-shadow:0 0 0 1px rgba(34,211,238,.85),0 0 8px rgba(34,211,238,.5)}.frame-range-bar>b{display:block;padding:1px 8px;color:#fff;font-size:8px;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none}.frame-range-handle{position:absolute;z-index:3;top:-1px;bottom:-1px;width:7px;background:rgba(255,255,255,.45);cursor:ew-resize}.frame-range-handle.left{left:-1px;border-radius:5px 0 0 5px}.frame-range-handle.right{right:-1px;border-radius:0 5px 5px 0}.frame-binding-row.disabled .frame-track{opacity:.72}.frame-binding-row.disabled .frame-range-bar{filter:saturate(.35)}.frame-custom-scope{grid-column:5;display:flex;flex-direction:column;gap:4px;min-width:0}.frame-custom-scope:empty{min-height:1px}.frame-binding-context{grid-column:6;display:flex;align-items:center;gap:5px;min-width:0;color:#94a3b8;font-size:8px;white-space:nowrap;overflow:hidden}.frame-binding-context b,.frame-binding-context span{overflow:hidden;text-overflow:ellipsis}.frame-binding-context.error{color:#fca5a5}.frame-range-editor{position:absolute;z-index:30;left:50%;top:30px;transform:translateX(-50%);display:flex;align-items:center;gap:5px;padding:5px;border:1px solid rgba(34,211,238,.52);border-radius:7px;background:#07111b;box-shadow:0 8px 18px rgba(0,0,0,.55)}.frame-range-editor label{display:flex;align-items:center;gap:3px;color:#cbd5e1;font-size:8px;font-weight:800}.frame-range-number{width:58px;height:24px;border:1px solid rgba(148,163,184,.28);border-radius:5px;background:#090d16;color:#fff;padding:2px 4px;font-size:9px}.frame-range-delete{width:24px;height:24px;border:1px solid rgba(248,113,113,.45);border-radius:5px;background:#3f1720;color:#fecaca;cursor:pointer}
    .image-drag-handle{padding:5px 4px;border:1px solid transparent;border-radius:7px;cursor:grab;user-select:none;-webkit-user-select:none;touch-action:none}
    .image-drag-handle:hover{border-color:rgba(103,232,249,.5);background:rgba(34,211,238,.08)}
    .image-drag-handle:active{cursor:grabbing}
    .source-row.asset-order-managed .image-drag-handle{cursor:default;color:#f9a8d4;border-color:rgba(236,72,153,.2);background:rgba(131,24,67,.08)}
    .source-row.asset-authority-managed .image-name-cell input[readonly],.source-row.asset-authority-managed .image-main-type-cell select:disabled,.source-row.asset-authority-managed .binding-scope-cell select:disabled{border-color:rgba(236,72,153,.28);background:rgba(46,16,35,.28);color:#fbcfe8;opacity:1;cursor:default}
    .source-row.image-row-dragging{opacity:.42}
    .source-row.image-drop-before{box-shadow:inset 0 3px 0 #67e8f9}
    .source-row.image-drop-after{box-shadow:inset 0 -3px 0 #67e8f9}
    @container (max-width: 1250px){.layout{grid-template-columns:minmax(0,1fr);gap:0;padding:7px}.center{padding:7px;gap:7px}.image-header,.source-row.image{grid-template-columns:2.5rem minmax(0,.7fr) minmax(0,.9fr) minmax(0,.75fr) minmax(0,.75fr) minmax(0,.84fr) 3.6rem}.video-header,.source-row.video{grid-template-columns:2.5rem minmax(0,.76fr) minmax(0,.9fr) minmax(0,.9fr) minmax(0,1.25fr) 3rem}.source-label textarea{min-height:34px}.source-note-input{height:34px;min-height:34px;max-height:34px}}
    @container (max-width: 930px){.hmb-dashboard{--safe-x:12px}.topbar{height:58px;flex-basis:58px;padding:8px 12px}.title{font-size:17px}.layout{grid-template-columns:minmax(0,1fr);gap:0;padding:8px}.source-header{display:none}.source-row.image,.source-row.video{grid-template-columns:2.4rem minmax(0,1fr) minmax(0,1fr);gap:7px}.source-row.image .source-textarea,.source-row.video .source-textarea{grid-column:span 3}.source-status{grid-column:span 3}.custom-fields-panel,.imgtext .text-grid,.vtext .text-grid{grid-template-columns:1fr}.group-card h3{white-space:normal}.notes{display:none}}
    @container (max-width: 930px){
      .imgtext .group-body{overflow-y:auto}
      .imgtext .text-grid{grid-auto-rows:minmax(68px,1fr)}
    }
    @container (max-width: 620px){.hmb-dashboard{--safe-x:6px}.source-row.image,.source-row.video{grid-template-columns:1fr}.source-num,.source-row.image .source-textarea,.source-row.video .source-textarea,.source-status{display:flex;grid-column:1}.custom-fields-panel{display:grid;grid-column:1}.source-actions button{flex-basis:30px}.source-label small,.source-role small,.add-note,.warning{display:block}.group-card h3{font-size:11px}.source-row{padding:7px}.text-grid{padding:7px}}
    @container (max-width: 1250px){.frame-binding-row{grid-template-columns:3.4rem minmax(0,.7fr) minmax(0,.9fr) minmax(0,.75fr) minmax(0,.75fr) minmax(0,.84fr) 3.6rem}.frame-track-shell{grid-template-columns:3rem minmax(0,1fr) 3rem}}
    @container (max-width: 930px){.frame-binding-row{grid-template-columns:3.4rem repeat(5,minmax(0,1fr)) 3.6rem}.frame-track-shell{grid-column:2/5}}
    @container (max-width: 620px){.frame-binding-row{display:grid!important;grid-template-columns:3.35rem minmax(0,1fr);gap:6px}.frame-range-toggle-wrap{grid-column:1;display:flex!important;justify-content:center}.frame-track-shell{grid-column:2;grid-template-columns:2.65rem minmax(3.5rem,1fr) 2.65rem}.frame-custom-scope,.frame-binding-context,.frame-binding-row>div:last-child{display:none}.frame-range-editor{left:auto;right:0;transform:none}}
    .custom-inline-input.is-hidden,.look-custom-instruction.is-hidden,.custom-fields-panel.is-hidden,.custom-fields-panel label.is-hidden{display:none!important}.look-custom-instruction{display:block;margin-top:4px;min-height:54px;resize:vertical;line-height:1.35}
    /* Compact Range row: reuse the open area below # / NAME / MAIN TYPE / SUB TYPE. */
    .frame-binding-row{grid-column:1/-1;display:grid;grid-template-columns:3.55rem minmax(0,1fr);gap:8px;align-items:center;min-height:28px;margin-top:0}
    .frame-binding-row .frame-range-toggle-wrap{grid-column:1}
    .frame-binding-row .frame-track-shell{grid-column:2}
    @container (min-width:931px){
      .source-row.image>.image-index-cell{grid-column:1;grid-row:1}
      .source-row.image>.image-name-cell{grid-column:2;grid-row:1}
      .source-row.image>.image-main-type-cell{grid-column:3;grid-row:1}
      .source-row.image>.binding-scope-cell{grid-column:4;grid-row:1}
      .source-row.image>.image-target-cell{grid-column:5;grid-row:1}
      .source-row.image>.color-pick-cell{grid-column:6;grid-row:1}
      .source-row.image>.image-actions-cell{grid-column:7;grid-row:1}
      .source-row.image>.frame-binding-row{grid-column:1/5;grid-row:1;align-self:start;margin-top:38px}
      .source-row.image.image-expanded-left-fields>.frame-binding-row{margin-top:72px}
      /* Range takes 66px. Three 30px bindings with two 4px gaps take
         98px. Preserve the actual track when layout is skipped. */
      .prompt-shot-content .source-row.image[data-index]:nth-child(n+8):not(.image-expanded-left-fields):not(.image-source-missing):not(:has(.look-custom-instruction:not(.is-hidden))):not(:has(.custom-fields-panel:not(.is-hidden))){
        content-visibility:auto;contain-intrinsic-block-size:var(--hmb-image-track,66px)
      }
      .prompt-shot-content .source-row.image:has([data-color-index="2"]){--hmb-image-track:98px}
      .prompt-shot-content .source-row.image[data-hmb-offscreen]:not(:focus-within){
        content-visibility:hidden!important;contain-intrinsic-block-size:var(--hmb-image-track,66px)
      }
    }
    @container (max-width:1250px) and (min-width:931px){
      .frame-binding-row{grid-template-columns:3.4rem minmax(0,1fr)}
      .frame-track-shell{grid-template-columns:3rem minmax(0,1fr) 3rem}
    }
    @container (max-width:930px){
      .frame-binding-row{grid-column:1/-1;grid-row:auto;grid-template-columns:3.4rem minmax(0,1fr);margin-top:0}
      .frame-track-shell{grid-column:2}
    }
    @container (max-width:620px){
      .frame-binding-row{grid-template-columns:3.35rem minmax(0,1fr)}
      .frame-track-shell{grid-template-columns:2.65rem minmax(3.5rem,1fr) 2.65rem}
    }

    /* VideoPicker header geometry/typography, with Prompt-specific controls. */
    .topbar{position:relative;z-index:30;height:68px;flex:0 0 68px;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 16px;border-radius:10px 10px 0 0;user-select:none}
    .title{flex:1 1 auto;gap:10px;min-width:0;font-size:15px;font-weight:800;letter-spacing:.01em}
    .title-mark{flex:0 0 30px;width:30px;height:30px;border-width:1px;border-style:solid;border-radius:8px;background:rgba(var(--hmb-shot-rgb),.12);font-size:9px;font-weight:950;letter-spacing:.04em}
    .topbar-controls{position:relative;z-index:31;display:flex;align-items:center;justify-content:flex-end;flex:0 0 auto;gap:7px;margin-left:auto}
    .hmb-dashboard .topbar-controls:empty{display:none}
    .shot-selector-shell{flex:0 0 auto;width:auto;max-width:none;height:auto;display:flex;align-items:center;gap:6px;padding:0;border:0;border-radius:0;background:transparent;box-shadow:none}
    .shot-selector-shell>span,.shot-selector-shell>i{color:#8296a7;font-size:10px;font-weight:800;letter-spacing:.12em}
    .shot-selector{min-width:150px;max-width:260px;height:30px;padding:0 10px;border:1px solid #33414d;border-radius:3px;background:#18232d;font-size:12px}
    .hmb-dashboard{--hmb-shot-accent:#F472B6;--hmb-shot-rgb:244,114,182;--hmb-shot-deep:#BE185D;--hmb-shot-soft:#FBCFE8;--hmb-shot-line:rgba(244,114,182,.48);--hmb-shot-glow:rgba(244,114,182,.2);--hmb-bg-top:#0b1020;--hmb-bg-bottom:#060912;--hmb-panel-top:#101523;--hmb-panel-bottom:#080d17;--hmb-head-top:rgba(var(--hmb-shot-rgb),.2);--hmb-head-mid:#17192b;--hmb-head-bottom:#0d1625;--hmb-line:rgba(148,163,184,.19);--hmb-line-strong:var(--hmb-shot-line);--hmb-field:#070c15;--hmb-focus:var(--hmb-shot-accent);--hmb-hover:rgba(var(--hmb-shot-rgb),.055);--hmb-primary-top:var(--hmb-shot-accent);--hmb-primary-bottom:var(--hmb-shot-deep);--hmb-glow:var(--hmb-shot-glow);--hmb-text:#e6edf7;--hmb-muted:#8fa3b8;--hmb-subtle:#667e94;--hmb-utility:var(--hmb-shot-accent);--hmb-selection:var(--hmb-shot-accent);--hmb-group-image:var(--hmb-shot-accent);--hmb-group-context:var(--hmb-shot-soft);--hmb-group-video:var(--hmb-shot-accent);--hmb-group-vfx:var(--hmb-shot-soft);--hmb-status-error:#FB7185;--hmb-status-warning:#FBBF24;--hmb-status-success:#34D399}
    .hmb-dashboard[data-shot-number="2"]{--hmb-shot-accent:#3B82F6;--hmb-shot-rgb:59,130,246;--hmb-shot-deep:#1D4ED8;--hmb-shot-soft:#DBEAFE;--hmb-shot-line:rgba(59,130,246,.5);--hmb-shot-glow:rgba(59,130,246,.2)}
    .hmb-dashboard[data-shot-number="3"]{--hmb-shot-accent:#10B981;--hmb-shot-rgb:16,185,129;--hmb-shot-deep:#047857;--hmb-shot-soft:#D1FAE5;--hmb-shot-line:rgba(16,185,129,.5);--hmb-shot-glow:rgba(16,185,129,.2)}
    .hmb-dashboard[data-shot-number="4"]{--hmb-shot-accent:#8B5CF6;--hmb-shot-rgb:139,92,246;--hmb-shot-deep:#6D28D9;--hmb-shot-soft:#EDE9FE;--hmb-shot-line:rgba(139,92,246,.5);--hmb-shot-glow:rgba(139,92,246,.2)}
    .hmb-dashboard[data-shot-number="5"]{--hmb-shot-accent:#EAB308;--hmb-shot-rgb:234,179,8;--hmb-shot-deep:#A16207;--hmb-shot-soft:#FEF3C7;--hmb-shot-line:rgba(234,179,8,.5);--hmb-shot-glow:rgba(234,179,8,.2)}
    .hmb-dashboard{background:radial-gradient(circle at 8% -10%,var(--hmb-glow),transparent 34%),radial-gradient(circle at 88% 0%,var(--hmb-glow),transparent 30%),linear-gradient(180deg,var(--hmb-bg-top),var(--hmb-bg-bottom));color:var(--hmb-text);border-color:var(--hmb-shot-line);box-shadow:0 12px 36px rgba(0,0,0,.28),0 0 30px var(--hmb-glow)}
    .hmb-dashboard .topbar{background:radial-gradient(circle at 8% -45%,var(--hmb-glow),transparent 52%),linear-gradient(90deg,var(--hmb-head-top),var(--hmb-head-mid) 42%,var(--hmb-head-bottom));border-bottom-color:var(--hmb-line);box-shadow:inset 0 -1px 0 rgba(255,255,255,.018)}
    .hmb-dashboard .center{background:radial-gradient(circle at 50% 0%,var(--hmb-glow),transparent 35%),linear-gradient(180deg,var(--hmb-panel-top),var(--hmb-panel-bottom));border-color:var(--hmb-line);box-shadow:0 9px 24px rgba(0,0,0,.14)}
    .hmb-dashboard .group-card,.hmb-dashboard .custom-fields-panel{background:linear-gradient(145deg,rgba(255,255,255,.026),rgba(255,255,255,.006)),linear-gradient(180deg,var(--hmb-panel-top),var(--hmb-panel-bottom));border-color:var(--hmb-line)}
    .hmb-dashboard .group-card h3,.hmb-dashboard .source-scrollbox .source-header{background:linear-gradient(180deg,rgba(255,255,255,.025),rgba(255,255,255,.005)),linear-gradient(180deg,var(--hmb-head-mid),var(--hmb-head-bottom));border-bottom-color:var(--hmb-line)}
    .hmb-dashboard .title,.hmb-dashboard .group-card h3,.hmb-dashboard .source-num,.hmb-dashboard .text-field span{color:var(--hmb-text)}
    .hmb-dashboard .group-card h3 b,.hmb-dashboard .source-header,.hmb-dashboard .source-num b,.hmb-dashboard .source-label small,.hmb-dashboard .source-role small,.hmb-dashboard .notes,.hmb-dashboard .add-note{color:var(--hmb-muted)}
    .hmb-dashboard .custom-fields-panel span{color:var(--hmb-utility)}
    .hmb-dashboard .source-label input,.hmb-dashboard .source-label textarea,.hmb-dashboard .source-select,.hmb-dashboard .source-target-input,.hmb-dashboard .text-field textarea,.hmb-dashboard .text-field input,.hmb-dashboard .custom-inline-input,.hmb-dashboard .custom-fields-panel input,.hmb-dashboard .source-actions button{background:linear-gradient(180deg,rgba(255,255,255,.025),rgba(255,255,255,.004)),var(--hmb-field);border-color:rgba(148,163,184,.2);color:var(--hmb-text)}
    .hmb-dashboard .source-label input::placeholder,.hmb-dashboard .source-label textarea::placeholder,.hmb-dashboard .text-field textarea::placeholder,.hmb-dashboard .text-field input::placeholder,.hmb-dashboard .custom-inline-input::placeholder,.hmb-dashboard .custom-fields-panel input::placeholder{color:rgba(255,255,255,.50)}
    .hmb-dashboard .source-label input:focus,.hmb-dashboard .source-label textarea:focus,.hmb-dashboard .source-select:focus,.hmb-dashboard .source-target-input:focus,.hmb-dashboard .text-field textarea:focus,.hmb-dashboard .text-field input:focus,.hmb-dashboard .custom-inline-input:focus,.hmb-dashboard .custom-fields-panel input:focus{border-color:var(--hmb-focus);box-shadow:0 0 0 1px var(--hmb-focus),0 0 18px var(--hmb-glow);background:var(--hmb-field)}
    .hmb-dashboard:not(.disabled) button:enabled:not([aria-disabled="true"]):active{outline:2px solid var(--hmb-focus,#93c5fd);outline-offset:-2px;transition:none}
    .hmb-dashboard .shot-selector{border-color:rgba(var(--hmb-shot-rgb),.58);background:linear-gradient(180deg,rgba(var(--hmb-shot-rgb),.18),rgba(var(--hmb-shot-rgb),.14)),var(--hmb-field);color:var(--hmb-shot-soft);box-shadow:0 0 12px var(--hmb-glow)}
    .hmb-dashboard .source-row,.hmb-dashboard .source-scrollbox .source-row:last-child{border-color:rgba(255,255,255,.08)}
    .hmb-dashboard .source-row:hover{background:var(--hmb-hover)}
    .hmb-dashboard .group-resize-bar{border-top-color:var(--hmb-line);background:linear-gradient(90deg,transparent,rgba(255,255,255,.16),transparent)}
    .hmb-dashboard .group-resize-bar::before{background:rgba(255,255,255,.44)}
    .hmb-dashboard .group-resize-bar:hover::before{background:var(--hmb-focus)}
    .hmb-dashboard .keep-out-resize-bar{border-color:rgba(255,255,255,.16);background:linear-gradient(90deg,transparent,rgba(255,255,255,.16),transparent)}
    .hmb-dashboard .keep-out-resize-bar::before{background:rgba(255,255,255,.44)}
    .hmb-dashboard .keep-out-resize-bar:hover::before{background:var(--hmb-focus)}
    .hmb-dashboard .image-card{border-color:var(--hmb-line-strong)}.hmb-dashboard .image-card h3{color:var(--hmb-group-image)}
    .hmb-dashboard .imgtext{border-color:var(--hmb-line-strong)}.hmb-dashboard .imgtext h3{color:var(--hmb-group-context)}
    .hmb-dashboard .video-card{border-color:var(--hmb-line-strong)}.hmb-dashboard .video-card h3{color:var(--hmb-group-video)}
    .hmb-dashboard .vtext{border-color:var(--hmb-line-strong)}.hmb-dashboard .vtext h3{color:var(--hmb-group-vfx)}
    .hmb-dashboard .source-actions button:hover{border-color:var(--hmb-focus);color:var(--hmb-text);box-shadow:0 0 12px var(--hmb-glow)}
    .hmb-dashboard .source-actions button.clear-source:hover{border-color:var(--hmb-selection);color:var(--hmb-text)}
    .hmb-dashboard .source-row.image.image-source-missing{background:rgba(118,27,42,.23);border-radius:7px;outline:1px solid #d85468;outline-offset:-1px}
    .hmb-dashboard .image-source-missing-label{display:inline-flex;align-items:center;gap:4px;margin-top:4px;padding:2px 5px;border-radius:4px;background:#86273a;color:#ffe2e7;font-size:10px;font-weight:750}
    .hmb-dashboard .image-source-missing-icon{display:inline-flex;gap:2px;transform:rotate(-38deg)}
    .hmb-dashboard .image-source-missing-icon::before,.hmb-dashboard .image-source-missing-icon::after{content:"";width:5px;height:4px;border:1px solid currentColor;border-radius:4px}
    .hmb-dashboard .image-source-missing-icon::before{border-right-color:transparent}
    .hmb-dashboard .image-source-missing-icon::after{border-left-color:transparent}
    .hmb-dashboard .image-source-missing-path{grid-column:2 / -1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#f1a8b3;font-size:10px}
    .hmb-dashboard .warning{color:var(--hmb-status-warning);background:rgba(120,53,15,.1);border-color:rgba(251,191,36,.22)}
    .hmb-dashboard .title-mark{border-color:var(--hmb-shot-line);background:rgba(var(--hmb-shot-rgb),.12);color:var(--hmb-shot-accent);box-shadow:inset 0 0 0 1px rgba(255,255,255,.025),0 0 13px var(--hmb-glow)}
    /* Shared HMB header typography and Shot selector sizing. */
    .hmb-dashboard .title{font-size:15px;font-weight:800;letter-spacing:.01em;line-height:normal}
    .hmb-dashboard .shot-selector{flex:0 1 210px;width:210px;min-width:120px;max-width:210px;height:44px;padding:0 10px;font-size:13px;font-weight:800;line-height:normal}
    .prompt-shot-section{display:contents}.prompt-shot-content{display:flex;flex-direction:column;grid-row:2;grid-column:1/-1;min-width:0;min-height:0;overflow:hidden}.prompt-shot-content>.layout{height:0;min-height:0;flex:1 1 auto;padding:0}.prompt-shot-content .center{min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-gutter:stable}.prompt-shot-list{display:grid!important;grid-template-columns:repeat(5,minmax(0,1fr));grid-template-rows:44px minmax(0,1fr);gap:8px!important;flex:1 1 auto!important;min-height:0;min-width:0;padding:8px!important;overflow:hidden}.prompt-shot-section>.prompt-shot-row{grid-row:1;grid-template-columns:30px minmax(0,1fr);gap:7px;min-width:0;max-width:100%;padding:5px 7px}.prompt-shot-section>.prompt-shot-row b{min-width:0;max-width:100%}.prompt-shot-empty{grid-column:1/-1}.hmb-dashboard[data-prompt-manager="true"] .topbar{min-width:0;flex-shrink:0}.hmb-dashboard[data-prompt-manager="true"] .topbar-controls{min-width:0;flex-shrink:1}.hmb-dashboard[data-prompt-manager="true"] .title{min-width:0}
    .prompt-shot-list{display:flex;flex-direction:column;gap:6px;flex:0 0 auto;padding:8px 8px 0}.prompt-shot-row{--row-accent:#F472B6;--row-rgb:244,114,182;display:grid;grid-template-columns:34px minmax(90px,1fr) auto 20px;gap:10px;align-items:center;width:100%;height:44px;padding:5px 10px;border:1px solid rgba(var(--row-rgb),.4);border-radius:7px;background:linear-gradient(90deg,rgba(var(--row-rgb),.18),rgba(8,13,23,.86));color:#d9e6f3;text-align:left;cursor:pointer}.prompt-shot-row[data-prompt-shot-number="2"]{--row-accent:#3B82F6;--row-rgb:59,130,246}.prompt-shot-row[data-prompt-shot-number="3"]{--row-accent:#10B981;--row-rgb:16,185,129}.prompt-shot-row[data-prompt-shot-number="4"]{--row-accent:#8B5CF6;--row-rgb:139,92,246}.prompt-shot-row[data-prompt-shot-number="5"]{--row-accent:#EAB308;--row-rgb:234,179,8}.prompt-shot-row.active,.prompt-shot-row:focus-visible{border-color:var(--row-accent);outline:none;box-shadow:inset 0 0 0 1px rgba(var(--row-rgb),.2)}.prompt-shot-number{display:grid;place-items:center;height:30px;border:1px solid rgba(var(--row-rgb),.6);border-radius:7px;color:var(--row-accent);font-size:11px;font-weight:950}.prompt-shot-row b{font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.prompt-shot-state{font-size:10px;color:var(--row-accent)}.prompt-shot-empty{height:44px;display:flex;align-items:center;padding:0 10px;color:#8fa3b8;font-size:12px}
    .hmb-dashboard[data-prompt-manager="true"] .topbar{background:linear-gradient(90deg,rgba(var(--hmb-shot-rgb),.32),rgba(var(--hmb-shot-rgb),.12) 58%,#0d1625);border-bottom:1px solid rgba(var(--hmb-shot-rgb),.7);box-shadow:inset 4px 0 var(--hmb-shot-accent)}
    .hmb-dashboard[data-prompt-manager="true"] .title-mark{background:rgba(var(--hmb-shot-rgb),.2);border-color:var(--hmb-shot-accent)}
    /* Keep row widths stable while resizing through the vertical overflow threshold. */
    .hmb-dashboard .center,.hmb-dashboard .prompt-shot-content .center{overflow-y:auto;scrollbar-width:thin;scrollbar-color:#66758f #101725;scrollbar-gutter:stable;overscroll-behavior-y:contain}
    .hmb-dashboard .center::-webkit-scrollbar{width:9px}
    .hmb-dashboard .center::-webkit-scrollbar-thumb{background:#66758f;border-radius:6px}
    .prompt-shot-row{background:linear-gradient(90deg,rgba(var(--row-rgb),.08),rgba(8,13,23,.92));touch-action:manipulation}
    .prompt-shot-row:hover:not(:disabled){border-color:var(--row-accent);background:linear-gradient(90deg,rgba(var(--row-rgb),.22),rgba(8,13,23,.9))}
    .prompt-shot-row.active{border:2px solid var(--row-accent);padding:4px 6px;background:linear-gradient(105deg,rgba(var(--row-rgb),.42),rgba(var(--row-rgb),.16));color:#f8fafc;box-shadow:inset 3px 0 var(--row-accent),0 0 12px rgba(var(--row-rgb),.2)}
    .prompt-shot-row.active .prompt-shot-number{border-color:var(--row-accent);background:var(--row-accent);color:#07111e;box-shadow:0 0 10px rgba(var(--row-rgb),.24)}
    .prompt-shot-row:focus-visible{outline:2px solid var(--row-accent);outline-offset:2px}.prompt-shot-row:active:not(:disabled){filter:brightness(1.15)}
    @media (prefers-reduced-motion: reduce){.hmb-dashboard,.hmb-dashboard *,.hmb-dashboard *::before,.hmb-dashboard *::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
    .hmb-dashboard .prompt-native-identity,.hmb-dashboard .prompt-native-actions{display:none;min-width:0;--node-header-text:var(--hmb-text)}
    .hmb-dashboard [data-hmb-native-actions] button:has(svg:is(.lucide-square-play,.lucide-play-square,.lucide-fast-forward)){display:none!important}
      .hmb-dashboard[data-hmb-native-header="active"] .topbar>.title{display:none}
    .hmb-dashboard[data-hmb-native-header="active"] .prompt-native-identity{display:flex;align-items:center;flex:1;min-width:0}
    .hmb-dashboard[data-hmb-native-header="active"] .prompt-native-actions{display:flex;align-items:center;flex:0 0 auto}
    .hmb-dashboard .prompt-native-identity>div{min-width:0;max-width:100%}.hmb-dashboard .prompt-native-actions svg{flex-shrink:0}
    .hmb-dashboard[data-hmb-native-header="active"] .topbar{cursor:grab}.hmb-dashboard[data-hmb-native-header="active"] .topbar:active{cursor:grabbing}
    .hmb-dashboard[data-prompt-manager=true] [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
    .prompt-shot-section>.prompt-shot-row:is([data-render-locked],[data-stage-completed]){grid-template-columns:auto minmax(0,1fr) auto}
    .prompt-shot-lock{color:#f1eddc;font-weight:600;font-size:10px}
    .prompt-shot-row[data-render-locked]:not([data-stage-completed]),.prompt-shot-content[data-render-locked]{filter:grayscale(1)!important}
.prompt-shot-content :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.prompt-shot-row[data-render-locked]{background:#232630;color:#c1c4cb;border-color:#555d68;box-shadow:none}
    .prompt-shot-row[data-render-locked] .prompt-shot-number:not([data-hmb-shot-check=true]),.prompt-shot-content[data-render-locked]{filter:saturate(.2)}
    [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}
    [data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
  </style>` : ""}<div class="hmb-dashboard-clip nodrag"><div class="hmb-dashboard ${state.disabled ? "disabled" : ""}" data-shot-number="${paletteShotNumber}" data-prompt-manager="${Boolean(state.multi_shot_enabled)}">
    <div class="topbar group"><div class="title"><span class="title-mark" aria-hidden="true">PL</span><span>HMBPrompt</span></div><div class="prompt-native-identity" data-hmb-native-identity></div><div class="prompt-native-actions nodrag" data-hmb-native-actions></div><div class="prompt-publish-status" data-prompt-publication-status role="status" aria-live="polite" aria-atomic="true"></div><div class="topbar-controls nodrag">${renderShotSelector(state)}</div></div>
    ${state.manual_rebind?.required ? `<div class="warning nodrag" data-manual-rebind-notice role="status" style="flex:0 0 auto;margin:6px 8px 0">${escapeHtml(state.manual_rebind.message || "기존 입력과 결과를 보존했습니다. 상단 샷 선택에서 연결할 샷을 직접 선택하세요.")}</div>` : ""}
    ${state.multi_shot_enabled ? renderPromptShotRows(state, editorMarkup) : editorMarkup}
  </div></div>`;
}


function hmbFindSafeReactFlowNode(container) {
  let current = container ? container.parentElement : null;
  const doc = typeof document !== "undefined" ? document : null;
  for (let i = 0; current && i < 10; i += 1) {
    if (doc && (current === doc.body || current === doc.documentElement)) return null;
    const cls = String(current.className || "").toLowerCase();
    const testId = String(current.getAttribute?.("data-testid") || "").toLowerCase();
    if (cls.includes("react-flow__pane") || cls.includes("react-flow__viewport") || cls.includes("react-flow__renderer")) return null;
    if (cls.includes("react-flow__node") || testId === "node") return current;
    current = current.parentElement;
  }
  return null;
}

export function hmbRequestPromptHostResize(container, shell = null) {
  if (!container) return false;
  const wasPending = Boolean(container.__hmbPromptHostResizeTimer);
  if (container.__hmbPromptHostResizeTimer) {
    clearTimeout(container.__hmbPromptHostResizeTimer);
  }
  container.__hmbPromptHostResizeTimer = setTimeout(() => {
    container.__hmbPromptHostResizeTimer = null;
    try {
      // Force layout before notifying ReactFlow/host listeners. ResizeObserver
      // remains the primary geometry signal; the standard window resize event
      // safely invalidates hosts that cache node bounds outside that observer.
      // A short trailing delay keeps pointer-resize and structural edits from
      // broadcasting one global resize event per animation frame.
      const target = shell || hmbFindSafeReactFlowNode(container);
      if (target) void target.offsetHeight;
      if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof Event === "function") {
        window.dispatchEvent(new Event("resize"));
      }
    } catch (_e) {}
  }, 80);
  return !wasPending;
}

function hmbPromptNodeIsSelected(root) {
  if (!root) return false;
  if (root.classList?.contains("selected")) return true;
  if (String(root.getAttribute?.("aria-selected") || "").toLowerCase() === "true") return true;
  if (String(root.getAttribute?.("data-selected") || "").toLowerCase() === "true") return true;
  return Boolean(root.querySelector?.(
    ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
  ));
}

function hmbPromptDeleteEditingTarget(event) {
  return Boolean(event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (hmbPromptDeleteEditingTarget(event)) return false;
  if (!hmbPromptNodeIsSelected(hmbFindSafeReactFlowNode(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

function hmbApplyInitialNodeSizeOnce(container, state = null) {
  const shell = hmbFindSafeReactFlowNode(container);
  if (!shell || !shell.style) return;
  container.__hmbPromptLibraryFixedStartupSize = true;
  if (shell.dataset && shell.dataset.hmbPromptLibraryInitialSizeApplied === "1") return;
  try {
    // Normalize each newly mounted workflow shell before rendering, including
    // saved legacy nodes hydrated into managers later. Use CSS pixels directly:
    // getBoundingClientRect includes canvas zoom and is not a node size.
    // The shell-owned one-shot marker keeps later edits, tab changes and resize
    // observer updates from restoring this startup size during the session.
    const manager = Boolean(state?.multi_shot_enabled);
    // A saved user shell is independent from the new default card height.
    const savedWidth = parseFloat(shell.style.width);
    const savedHeight = parseFloat(shell.style.height);
    const width = `${Number.isFinite(savedWidth) && savedWidth > 0 ? savedWidth : HMB_DEFAULT_NODE_WIDTH}px`;
    const height = `${Number.isFinite(savedHeight) && savedHeight > 0 ? savedHeight : HMB_MANAGER_DEFAULT_NODE_HEIGHT}px`;
    const needsWidth = shell.style.width !== width;
    const needsHeight = shell.style.height !== height;
    if (needsWidth) shell.style.width = width;
    if (needsHeight) shell.style.height = height;
    shell.style.minWidth = `${Number.isFinite(savedWidth) && savedWidth > 0 ? Math.min(savedWidth, HMB_MIN_NODE_WIDTH) : HMB_MIN_NODE_WIDTH}px`;
    shell.style.minHeight = `${manager ? 240 : Number.isFinite(savedHeight) && savedHeight > 0 ? Math.min(savedHeight, HMB_MIN_NODE_HEIGHT) : HMB_MIN_NODE_HEIGHT}px`;
    shell.style.maxHeight = "none";
    shell.style.overflow = "visible";
    shell.style.boxSizing = "border-box";
    if (shell.dataset) shell.dataset.hmbPromptLibraryInitialSizeApplied = "1";
    if (needsWidth || needsHeight) hmbRequestPromptHostResize(container, shell);
  } catch (_e) {}
}

function hmbIsOuterCanvasOrNode(el) {
  if (!el || el === document.body || el === document.documentElement) return true;
  const cls = String(el.className || "").toLowerCase();
  const testId = String(el.getAttribute?.("data-testid") || "").toLowerCase();
  const role = String(el.getAttribute?.("role") || "").toLowerCase();
  return Boolean(
    cls.includes("react-flow__node") ||
    cls.includes("react-flow__pane") ||
    cls.includes("react-flow__viewport") ||
    cls.includes("react-flow__renderer") ||
    cls.includes("react-flow__selection") ||
    cls.includes("canvas") ||
    cls.includes("viewport") ||
    testId === "node" ||
    testId.includes("react-flow") ||
    role === "application"
  );
}

function hmbLocalHostAncestors(container) {
  const out = [];
  let current = container ? container.parentElement : null;
  for (let i = 0; current && i < 5; i += 1) {
    if (hmbIsOuterCanvasOrNode(current)) break;
    out.push(current);
    current = current.parentElement;
  }
  return out;
}

function hmbPromptInnerRequiredHeight(container, state) {
  let groupTotal = 0;
  HMB_GROUP_KEYS.forEach((key) => {
    const minHeight = HMB_GROUP_MIN_HEIGHTS[key] || 120;
    const saved = state && state.ui && state.ui.group_heights ? Number(state.ui.group_heights[key]) : NaN;
    const fallback = Number(HMB_GROUP_DEFAULT_HEIGHTS[key]) || minHeight;
    groupTotal += Math.max(minHeight, Number.isFinite(saved) ? saved : fallback);
  });
  let chrome = 96;
  try {
    const topbar = container?.querySelector?.(".topbar");
    const layout = container?.querySelector?.(".layout");
    const center = container?.querySelector?.(".center");
    const centerStyle = center && window.getComputedStyle ? window.getComputedStyle(center) : null;
    const layoutStyle = layout && window.getComputedStyle ? window.getComputedStyle(layout) : null;
    const gap = centerStyle ? (parseFloat(centerStyle.rowGap || centerStyle.gap) || 0) : 7;
    const centerPadding = centerStyle ? (parseFloat(centerStyle.paddingTop) || 0) + (parseFloat(centerStyle.paddingBottom) || 0) : 16;
    const layoutPadding = layoutStyle ? (parseFloat(layoutStyle.paddingTop) || 0) + (parseFloat(layoutStyle.paddingBottom) || 0) : 16;
    const topbarHeight = topbar ? Number(topbar.offsetHeight || 68) : 68;
    const shotsHeight = state?.multi_shot_enabled ? Math.max(1, hmbPromptVerifiedShotCatalog(state).length) * 50 + 2 : 0;
    chrome = topbarHeight + shotsHeight + layoutPadding + centerPadding + gap * Math.max(0, HMB_GROUP_KEYS.length - 1) + 8;
  } catch (_e) {}
  return Math.max(HMB_DEFAULT_NODE_HEIGHT, Math.round(groupTotal + chrome));
}

function hmbPromptUsesFluidLayout(container, state) {
  // Legacy hydration can precede manager state. A normalized startup shell
  // still needs a bounded editor; presentation never changes authored mode.
  return Boolean(state?.multi_shot_enabled || container?.__hmbPromptLibraryFixedStartupSize);
}

function hmbMeasurePromptHostHeights(container) {
  const ancestors = hmbLocalHostAncestors(container);
  const geometry = hmbReadPromptHostGeometry(container);
  const heights = new Map([container, ...ancestors].map(element => (
    [element, hmbPromptAvailableHeightFromGeometry(element, geometry)]
  )));
  return {ancestors, heights};
}

function hmbSetPromptLayoutStyles(element, values) {
  if (!element?.style) return false;
  let changed = false;
  for (const [key, value] of Object.entries(values)) {
    if (element.style[key] === value) continue;
    element.style[key] = value;
    changed = true;
  }
  return changed;
}

function hmbApplyDashboardHostSizing(container, state, measuredHosts = null) {
  if (!container || !container.style) return false;
  if (hmbPromptUsesFluidLayout(container, state)) {
    // Read the shared node geometry and every local host before writing any
    // height. Interleaving a parent write with the next parent's rect read
    // otherwise forces a full layout of the 50-row editor per wrapper.
    const {ancestors, heights} = measuredHosts || hmbMeasurePromptHostHeights(container);
    const available = heights.get(container);
    // The visible allocator can restore its stale pre-integration height
    // after the header moves. Use the same measured lower and upper bound
    // for that row only. Both are recomputed on every outer resize.
    const integrated = container.__hmbPromptNativeHeaderActive === true;
    let changed = false;
    // Serialized widget ui_options may retain an older fixed-height SDK
    // wrapper. Resize only this widget's local host chain, never the node or
    // canvas, so it cannot clip the bounded editor after a workflow restore.
    for (const ancestor of ancestors) {
      const ancestorHeight = heights.get(ancestor);
      const bound = integrated && ancestor.classList?.contains("flex-shrink-0");
      changed = hmbSetPromptLayoutStyles(ancestor,{height:`${ancestorHeight}px`,minHeight:bound ? `${ancestorHeight}px` : "0px",maxHeight:`${ancestorHeight}px`,overflow:"hidden",boxSizing:"border-box"}) || changed;
    }
    changed = hmbSetPromptLayoutStyles(container, {width:"100%",minWidth:"0px",maxWidth:"100%",height:`${available}px`,minHeight:integrated ? `${available}px` : "0px",maxHeight:`${available}px`,overflow:"hidden",boxSizing:"border-box"}) || changed;
    const noDrag = container.__hmbPromptNativeHeaderActive !== true;
    if (container.classList?.contains?.("nodrag") !== noDrag) changed = true;
    container.classList?.toggle("nodrag", noDrag);
    for (const element of [container.querySelector?.(".hmb-dashboard-clip"),container.querySelector?.(".hmb-dashboard")]) {
      changed = hmbSetPromptLayoutStyles(element,{width:"100%",height:"100%",minWidth:"0px",minHeight:"0px",maxWidth:"100%",maxHeight:"100%",overflow:"hidden",boxSizing:"border-box"}) || changed;
    }
    return changed;
  }
  const required = hmbPromptInnerRequiredHeight(container, state);
  const applyMinimum = (element) => {
    if (!element || !element.style) return;
    try {
      element.style.minHeight = `${required}px`;
      element.style.maxHeight = "none";
      element.style.overflow = "visible";
      element.style.boxSizing = "border-box";
    } catch (_e) {}
  };
  try {
    container.style.width = "100%";
    container.style.minWidth = "0";
    container.style.maxWidth = "none";
    applyMinimum(container);
    container.classList.toggle("nodrag", container.__hmbPromptNativeHeaderActive !== true);
    hmbLocalHostAncestors(container).forEach(applyMinimum);
    const clip = container.querySelector(".hmb-dashboard-clip");
    if (clip && clip.style) {
      clip.style.width = "100%";
      clip.style.height = `${required}px`;
      clip.style.minHeight = `${required}px`;
      clip.style.maxHeight = "none";
      clip.style.overflow = "visible";
      clip.style.boxSizing = "border-box";
    }
    const dashboard = container.querySelector(".hmb-dashboard");
    if (dashboard && dashboard.style) {
      dashboard.style.width = "100%";
      dashboard.style.height = `${required}px`;
      dashboard.style.minHeight = `${required}px`;
      dashboard.style.maxHeight = "none";
      dashboard.style.resize = "none";
      dashboard.style.overflow = "hidden";
      dashboard.style.boxSizing = "border-box";
      if (!dashboard.style.paddingLeft) dashboard.style.paddingLeft = "var(--safe-x)";
      if (!dashboard.style.paddingRight) dashboard.style.paddingRight = "var(--safe-x)";
    }
  } catch (_e) {}
  // The legacy layout can change its outer height after these minimums apply.
  return true;
}

function hmbReadPromptHostGeometry(container) {
  const shell = hmbFindSafeReactFlowNode(container);
  if (shell) {
    try {
      const shellRect = shell.getBoundingClientRect();
      const scale = hmbElementVisualScaleY(shell, shellRect) || 1;
      const shellHeight = Number(shell.clientHeight) || shellRect.height / Math.max(.05,scale);
      const style = window.getComputedStyle(shell);
      const bottom = 8+(parseFloat(style.paddingBottom)||0)+(parseFloat(style.borderBottomWidth)||0);
      return {shellRect, scale, shellHeight, bottom};
    } catch (_error) {}
  }
  return null;
}

function hmbPromptAvailableHeightFromGeometry(container, geometry) {
  if (geometry) {
    try {
      const ownRect = container.getBoundingClientRect();
      const top = Math.max(0,(ownRect.top-geometry.shellRect.top)/Math.max(.05,geometry.scale));
      return Math.max(120,Math.floor(geometry.shellHeight-top-geometry.bottom));
    } catch (_error) {}
  }
  return Math.max(120,Number(container?.parentElement?.clientHeight)||Number(container?.clientHeight)||HMB_DEFAULT_NODE_HEIGHT);
}

export function hmbPromptResponsiveAvailableHeight(container) {
  return hmbPromptAvailableHeightFromGeometry(container, hmbReadPromptHostGeometry(container));
}

function hmbInstallFluidLayoutSync(container, getState) {
  let observer = null;
  let frame = 0;
  let headerPending = false;
  let applying = false;
  let stopped = false;
  // The native row animates *all* properties for 300 ms. Its overflow clips
  // the already resized dashboard on every frame of a shell resize. Preserve
  // the row's colour feedback, but let geometry follow the current paint.
  const hostRow = hmbLocalHostAncestors(container).find(el =>
    el.classList?.contains("transition-all") && el.getAttribute?.("data-parameter-name") === "HMB_UI_STATE");
  const feedback = "color, background-color, border-color, box-shadow, opacity";
  const previousTransition = hostRow?.style.getPropertyValue("transition-property");
  const previousPriority = hostRow?.style.getPropertyPriority("transition-property");
  hostRow?.style.setProperty("transition-property", feedback);
  const sync = () => {
    if (stopped || applying || hmbIsGroupResizeDragging(container)) return;
    delete container.__hmbPromptInitialLayoutPending;
    applying = true;
    try {
      container.__hmbPromptRevealImageRows?.();
      hmbCaptureSourceScroll(container);
      const state = typeof getState === "function" ? getState() : null;
      if (hmbFitGroupHeightsToCenter(container, state)) hmbRestoreSourceScroll(container);
    } finally {
      applying = false;
    }
  };
  const apply = (beforePaint = false) => {
    if (stopped || headerPending) return;
    if (beforePaint === true && typeof queueMicrotask === "function") {
      // Portal placement changes the top inset without resizing the node.
      // Measure after the other layout effects, before the next frame.
      headerPending = true;
      queueMicrotask(() => {
        headerPending = false;
        sync();
      });
      return;
    }
    if (frame) return;
    frame = hmbPromptLifecycleFrame(container, () => {
      frame = 0;
      sync();
    });
  };
  try {
    if (typeof ResizeObserver !== "undefined") {
      const shell = hmbFindSafeReactFlowNode(container);
      // Fit a native drag before paint. Independent rows above the widget
      // can change its inset without changing the shell. Batch those updates
      // outside observer delivery and never observe the wrappers we resize.
      observer = new ResizeObserver(entries => {
        if (shell && entries.some(entry => entry.target === shell)) sync();
        else apply();
      });
      observer.observe(shell || container);
      if (shell) {
        for (let branch = container; branch && branch !== shell; branch = branch.parentElement) {
          for (let row = branch.previousElementSibling; row; row = row.previousElementSibling) {
            if (!row.matches(".absolute,.react-flow__handle,.react-flow__resize-control,script,style")) {
              observer.observe(row, {box:"border-box"});
            }
          }
        }
      }
    }
  } catch (_e) { observer = null; }
  container.__hmbPromptScheduleFluidLayout = apply;
  // The initial ResizeObserver notification already covers the first paint.
  // Schedule a fallback only when the host has no observer.
  if (!observer) apply();
  else if (hostRow && hmbFindSafeReactFlowNode(container)) {
    // The native allocator knows the shell height. Read it after the browser's
    // initial layout instead of flushing sibling widgets during each mount.
    container.__hmbPromptInitialLayoutPending = true;
  }
  return () => {
    stopped = true;
    delete container.__hmbPromptInitialLayoutPending;
    if (container.__hmbPromptScheduleFluidLayout === apply) delete container.__hmbPromptScheduleFluidLayout;
    try { observer && observer.disconnect(); } catch (_e) {}
    if (hostRow?.style.getPropertyValue("transition-property") === feedback) {
      if (previousTransition) hostRow.style.setProperty("transition-property", previousTransition, previousPriority);
      else hostRow.style.removeProperty("transition-property");
    }
    if (frame && typeof cancelAnimationFrame === "function") cancelAnimationFrame(frame);
    frame = 0;
    applying = false;
  };
}

function hmbCurrentGroupHeight(card) {
  if (!card) return 0;
  // React Flow can scale nodes with CSS transform. getBoundingClientRect() returns
  // the scaled visual size, while flex-basis expects the unscaled CSS size.
  // Prefer offsetHeight to prevent the group from snapping to a smaller/larger
  // value the moment the resize handle is pressed.
  try {
    const value = Number(card.offsetHeight || 0);
    if (Number.isFinite(value) && value > 0) return Math.round(value);
  } catch (_e) {}
  try {
    const rect = card.getBoundingClientRect ? card.getBoundingClientRect() : null;
    if (rect && rect.height && rect.height > 0) return Math.round(rect.height);
  } catch (_e) {}
  return 0;
}

function hmbElementVisualScaleY(el, measuredRect = null) {
  if (!el) return 1;
  try {
    const rect = measuredRect || (el.getBoundingClientRect ? el.getBoundingClientRect() : null);
    const cssHeight = Number(el.offsetHeight || 0);
    const visualHeight = rect && Number(rect.height || 0);
    if (Number.isFinite(cssHeight) && cssHeight > 0 && Number.isFinite(visualHeight) && visualHeight > 0) {
      const scale = visualHeight / cssHeight;
      if (Number.isFinite(scale) && scale > 0.05 && scale < 20) return scale;
    }
  } catch (_e) {}
  return 1;
}

function hmbGroupHeightMemory(container) {
  if (!container) return {};
  if (!container.__hmbPromptLibraryGroupHeightMemory || typeof container.__hmbPromptLibraryGroupHeightMemory !== "object") {
    container.__hmbPromptLibraryGroupHeightMemory = {};
  }
  return container.__hmbPromptLibraryGroupHeightMemory;
}

function hmbGroupDatasetKey(key) {
  return `hmbGroupHeight${String(key || "").replace(/[^a-zA-Z0-9]/g, "")}`;
}

function hmbStoreGroupHeight(container, key, value) {
  if (!container || !key || !(key in HMB_GROUP_MIN_HEIGHTS)) return;
  const minHeight = HMB_GROUP_MIN_HEIGHTS[key] || 120;
  const height = Math.max(minHeight, Math.min(HMB_GROUP_MAX_HEIGHT, Math.round(Number(value) || minHeight)));
  const memory = hmbGroupHeightMemory(container);
  memory[key] = height;
  try {
    const name = hmbGroupDatasetKey(key), value = String(height);
    if (container.dataset[name] !== value) container.dataset[name] = value;
  } catch (_e) {}
}

function hmbReadStoredGroupHeight(container, key) {
  if (!container || !key || !(key in HMB_GROUP_MIN_HEIGHTS)) return null;
  const minHeight = HMB_GROUP_MIN_HEIGHTS[key] || 120;
  const memory = hmbGroupHeightMemory(container);
  const value = Number(memory[key]);
  if (Number.isFinite(value) && value >= minHeight && value <= HMB_GROUP_MAX_HEIGHT) return Math.round(value);
  try {
    const data = Number(container.dataset ? container.dataset[hmbGroupDatasetKey(key)] : NaN);
    if (Number.isFinite(data) && data >= minHeight && data <= HMB_GROUP_MAX_HEIGHT) return Math.round(data);
  } catch (_e) {}
  return null;
}

function hmbSnapshotPromptObjectEntry(owner, key) {
  const object = owner && typeof owner === "object" ? owner : null;
  return {
    existed: Boolean(object),
    had_key: Boolean(object && Object.prototype.hasOwnProperty.call(object, key)),
    value: object ? object[key] : undefined,
  };
}

function hmbRestorePromptObjectEntry(owner, key, snapshot) {
  if (!owner || typeof owner !== "object" || !snapshot) return;
  if (snapshot.had_key) owner[key] = snapshot.value;
  else delete owner[key];
}

function hmbSnapshotPromptGroupHeightStorage(container, key) {
  const memory = container?.__hmbPromptLibraryGroupHeightMemory;
  const memoryObject = memory && typeof memory === "object" ? memory : null;
  const datasetKey = hmbGroupDatasetKey(key);
  const dataset = container?.dataset;
  return {
    memory_existed: Boolean(memoryObject),
    memory_entry: hmbSnapshotPromptObjectEntry(memoryObject, key),
    dataset_key: datasetKey,
    dataset_entry: hmbSnapshotPromptObjectEntry(dataset, datasetKey),
  };
}

function hmbRestorePromptGroupHeightStorage(container, key, snapshot) {
  if (!container || !snapshot) return;
  let memory = container.__hmbPromptLibraryGroupHeightMemory;
  if (!memory || typeof memory !== "object") {
    if (snapshot.memory_existed || snapshot.memory_entry?.had_key) {
      memory = {};
      container.__hmbPromptLibraryGroupHeightMemory = memory;
    }
  }
  if (memory && typeof memory === "object") {
    hmbRestorePromptObjectEntry(memory, key, snapshot.memory_entry);
    if (!snapshot.memory_existed && Object.keys(memory).length === 0) {
      delete container.__hmbPromptLibraryGroupHeightMemory;
    }
  }
  if (container.dataset) {
    hmbRestorePromptObjectEntry(
      container.dataset,
      snapshot.dataset_key || hmbGroupDatasetKey(key),
      snapshot.dataset_entry,
    );
  }
}

function hmbSnapshotPromptInlineStyles(element, names) {
  const values = {};
  (Array.isArray(names) ? names : []).forEach((name) => {
    values[name] = element?.style ? element.style[name] : "";
  });
  return values;
}

function hmbRestorePromptInlineStyles(element, snapshot) {
  if (!element?.style || !snapshot || typeof snapshot !== "object") return;
  Object.entries(snapshot).forEach(([name, value]) => {
    try { element.style[name] = value == null ? "" : String(value); } catch (_error) {}
  });
}

function hmbSnapshotPromptGroupLayout(container, state) {
  const groupHeightsEntry = hmbSnapshotPromptObjectEntry(state?.ui, "group_heights");
  if (groupHeightsEntry.had_key && groupHeightsEntry.value && typeof groupHeightsEntry.value === "object") {
    groupHeightsEntry.value = { ...groupHeightsEntry.value };
  }
  return {
    group_heights_entry: groupHeightsEntry,
    storage: Object.fromEntries(HMB_GROUP_KEYS.map((key) => [
      key,
      hmbSnapshotPromptGroupHeightStorage(container, key),
    ])),
    cards: HMB_GROUP_KEYS.map((key) => {
      const card = container?.querySelector?.(`.group-card[data-group-id="${key}"]`) || null;
      return {
        key,
        card,
        styles: hmbSnapshotPromptInlineStyles(card, [
          "flex",
          "flexBasis",
          "minHeight",
          "height",
        ]),
      };
    }),
  };
}

function hmbRestorePromptGroupLayout(container, state, snapshot) {
  if (!state || !snapshot) return;
  state.ui = state.ui && typeof state.ui === "object" ? state.ui : {};
  const groupHeightsEntry = snapshot.group_heights_entry;
  if (groupHeightsEntry?.had_key) {
    const original = groupHeightsEntry.value;
    state.ui.group_heights = original && typeof original === "object"
      ? { ...original }
      : original;
  } else {
    delete state.ui.group_heights;
  }
  HMB_GROUP_KEYS.forEach((key) => {
    hmbRestorePromptGroupHeightStorage(container, key, snapshot.storage?.[key]);
  });
  (Array.isArray(snapshot.cards) ? snapshot.cards : []).forEach((entry) => {
    hmbRestorePromptInlineStyles(entry?.card, entry?.styles);
  });
}

function hmbMergeStoredGroupHeights(container, state) {
  if (!state) return state;
  state.ui = normalizeUi(state.ui);
  HMB_GROUP_KEYS.forEach((key) => {
    const stored = hmbReadStoredGroupHeight(container, key);
    if (Number.isFinite(stored)) state.ui.group_heights[key] = stored;
  });
  return state;
}

function hmbPreserveManualGroupHeights(container, state) {
  if (!container || !state) return;
  state.ui = normalizeUi(state.ui);
  HMB_GROUP_KEYS.forEach((key) => {
    const stored = hmbReadStoredGroupHeight(container, key);
    if (Number.isFinite(stored)) state.ui.group_heights[key] = stored;
  });
}

function hmbRestorePromptShotInteraction(container, state) {
  const memory = container.__hmbPromptShotInteractionStates?.get(hmbPromptDocumentKey(state.shot));
  container.__hmbPromptLibraryTextFocus = memory?.text || null;
  container.__hmbPromptLibraryControlFocus = null;
  container.__hmbPromptLibraryScrollMemory = Object.fromEntries(
    HMB_SOURCE_SCROLL_KEYS.map((key) => [key, memory?.scroll?.[key] ?? 0]),
  );
  HMB_GROUP_KEYS.forEach((key) => hmbStoreGroupHeight(container, key, state.ui?.group_heights?.[key] || HMB_GROUP_START_HEIGHTS[key]));
}

function hmbApplyExactGroupFlex(card, height) {
  if (!card || !card.style) return false;
  const groupId = card.getAttribute ? (card.getAttribute("data-group-id") || "") : "";
  const minHeight = HMB_GROUP_MIN_HEIGHTS[groupId] || 120;
  const finalHeight = Math.max(minHeight, Math.min(HMB_GROUP_MAX_HEIGHT, Math.round(Number(height) || minHeight)));
  try {
    const values = {flex:`0 0 ${finalHeight}px`,flexBasis:`${finalHeight}px`,minHeight:`${minHeight}px`,height:""};
    return hmbSetPromptLayoutStyles(card, values);
  } catch (_e) { return true; }
}

function hmbNodeShellHeight(shell) {
  if (!shell) return 0;
  try {
    const value = Number(shell.offsetHeight || 0);
    if (Number.isFinite(value) && value > 0) return Math.round(value);
  } catch (_e) {}
  try {
    const rect = shell.getBoundingClientRect ? shell.getBoundingClientRect() : null;
    const scale = hmbElementVisualScaleY(shell) || 1;
    if (rect && rect.height > 0) return Math.round(rect.height / Math.max(0.05, scale));
  } catch (_e) {}
  return 0;
}

function hmbApplyOuterNodeHeight(container, height, minimumHeight = HMB_MIN_NODE_HEIGHT) {
  const shell = hmbFindSafeReactFlowNode(container);
  if (!shell || !shell.style) return null;
  const nextHeight = Math.max(minimumHeight, Math.min(6000, Math.round(Number(height) || HMB_DEFAULT_NODE_HEIGHT)));
  const previousHeight = hmbNodeShellHeight(shell);
  try {
    shell.style.height = `${nextHeight}px`;
    shell.style.minHeight = `${minimumHeight}px`;
    shell.style.maxHeight = "none";
    shell.style.overflow = "visible";
    shell.style.boxSizing = "border-box";
  } catch (_e) {}
  if (!previousHeight || Math.abs(nextHeight - previousHeight) > 1) {
    hmbRequestPromptHostResize(container, shell);
  }
  return { shell, height: nextHeight };
}

function hmbRequiredOuterNodeHeight(container, state) {
  if (!container) return HMB_DEFAULT_NODE_HEIGHT;
  const innerRequired = hmbPromptInnerRequiredHeight(container, state);
  const shell = hmbFindSafeReactFlowNode(container);
  let topOffset = 0;
  let bottomInset = 8;
  try {
    const shellRect = shell?.getBoundingClientRect?.();
    const containerRect = container.getBoundingClientRect?.();
    const scale = hmbElementVisualScaleY(shell) || 1;
    if (shellRect && containerRect) topOffset = Math.max(0, (containerRect.top - shellRect.top) / Math.max(0.05, scale));
    const style = shell && window.getComputedStyle ? window.getComputedStyle(shell) : null;
    if (style) bottomInset += (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.borderBottomWidth) || 0);
  } catch (_e) {}
  return Math.max(state?.multi_shot_enabled ? 80 : HMB_MIN_NODE_HEIGHT, Math.ceil(topOffset + innerRequired + bottomInset));
}

function hmbDominoContainerDelta(startSize, startRequiredSize, requiredDelta) {
  const size = Math.max(0, Math.round(Number(startSize) || 0));
  const required = Math.max(0, Math.round(Number(startRequiredSize) || 0));
  const delta = Math.round(Number(requiredDelta) || 0);
  const startingGap = size - required;

  if (delta > 0) {
    return Math.max(0, delta - Math.max(0, startingGap));
  }
  if (delta < 0) {
    if (startingGap > 1) return 0;
    return -Math.max(0, -delta - Math.max(0, -startingGap));
  }
  return 0;
}

function hmbDominoOuterHeight(startNodeHeight, startRequiredHeight, nextRequiredHeight) {
  const startNode = Math.max(HMB_MIN_NODE_HEIGHT, Math.round(Number(startNodeHeight) || HMB_DEFAULT_NODE_HEIGHT));
  const startRequired = Math.max(HMB_MIN_NODE_HEIGHT, Math.round(Number(startRequiredHeight) || HMB_DEFAULT_NODE_HEIGHT));
  const nextRequired = Math.max(HMB_MIN_NODE_HEIGHT, Math.round(Number(nextRequiredHeight) || HMB_DEFAULT_NODE_HEIGHT));
  const sizeDelta = hmbDominoContainerDelta(startNode, startRequired, nextRequired - startRequired);
  return Math.max(HMB_MIN_NODE_HEIGHT, Math.min(6000, startNode + sizeDelta));
}

function hmbApplyDominoGroupFrame(container, state, card, groupId, nextHeight, resizeContext) {
  const minHeight = HMB_GROUP_MIN_HEIGHTS[groupId] || 120;
  const height = Math.max(minHeight, Math.min(HMB_GROUP_MAX_HEIGHT, Math.round(Number(nextHeight) || minHeight)));
  state.ui = normalizeUi(state.ui);
  state.ui.group_heights[groupId] = height;
  hmbStoreGroupHeight(container, groupId, height);
  hmbApplyExactGroupFlex(card, height);
  hmbApplyDashboardHostSizing(container, state);
  if (hmbPromptUsesFluidLayout(container,state)) return {groupHeight:height,nodeHeight:hmbNodeShellHeight(hmbFindSafeReactFlowNode(container)),requiredHeight:hmbPromptResponsiveAvailableHeight(container)};

  const nextRequiredHeight = hmbRequiredOuterNodeHeight(container, state);
  const nextNodeHeight = hmbDominoOuterHeight(
    resizeContext.startNodeHeight,
    resizeContext.startRequiredHeight,
    nextRequiredHeight
  );
  const applied = hmbApplyOuterNodeHeight(container, nextNodeHeight);
  try {
    const shell = applied && applied.shell ? applied.shell : hmbFindSafeReactFlowNode(container);
    if (shell && shell.style) shell.style.minHeight = `${nextRequiredHeight}px`;
  } catch (_e) {}
  return { groupHeight: height, nodeHeight: nextNodeHeight, requiredHeight: nextRequiredHeight };
}

function hmbEnsureOuterNodeFitsGroups(container, state, allowShrink, sizingAlreadyApplied = false) {
  if (!container || !state || hmbIsGroupResizeDragging(container)) return;
  if (hmbPromptUsesFluidLayout(container,state)) { if (!sizingAlreadyApplied) hmbApplyDashboardHostSizing(container,state); return; }
  if (container.__hmbEnsuringOuterHeight) return;
  const shell = hmbFindSafeReactFlowNode(container);
  if (!shell) return;
  if (!sizingAlreadyApplied) hmbApplyDashboardHostSizing(container, state);
  const required = hmbRequiredOuterNodeHeight(container, state);
  try { shell.style.minHeight = `${required}px`; shell.style.overflow = "visible"; } catch (_e) {}
  const current = hmbNodeShellHeight(shell);
  const next = allowShrink ? required : Math.max(required, current || 0);
  if (Math.abs(next - current) <= 1) return;
  try {
    container.__hmbEnsuringOuterHeight = true;
    hmbApplyOuterNodeHeight(container, next, state?.multi_shot_enabled ? 80 : HMB_MIN_NODE_HEIGHT);
    try { shell.style.minHeight = `${required}px`; } catch (_e) {}
  } finally {
    hmbPromptLifecycleFrame(container, () => {
      try { container.__hmbEnsuringOuterHeight = false; } catch (_e) {}
    });
  }
}

function hmbFitGroupHeightsToCenter(container, state, measuredHosts = null) {
  if (!container || !state || hmbIsGroupResizeDragging(container)) return false;
  state.ui = normalizeUi(state.ui);
  const center = container.querySelector ? container.querySelector(".center") : null;
  const overflowY = hmbPromptUsesFluidLayout(container,state) ? "auto" : "hidden";
  let changed = hmbSetPromptLayoutStyles(center, {overflowY});
  HMB_GROUP_KEYS.forEach((key) => {
    const minHeight = HMB_GROUP_MIN_HEIGHTS[key] || 120;
    const stored = Number(state.ui.group_heights[key]);
    const fallback = Number(HMB_GROUP_DEFAULT_HEIGHTS[key]) || minHeight;
    const value = Math.max(minHeight, Math.min(HMB_GROUP_MAX_HEIGHT, Math.round(Number.isFinite(stored) ? stored : fallback)));
    state.ui.group_heights[key] = value;
    hmbStoreGroupHeight(container, key, value);
    const card = container.querySelector(`.group-card[data-group-id="${key}"]`);
    changed = hmbApplyExactGroupFlex(card, value) || changed;
  });
  if (!container.__hmbPromptInitialLayoutPending) {
    changed = hmbApplyDashboardHostSizing(container, state, measuredHosts) || changed;
    hmbEnsureOuterNodeFitsGroups(container, state, false, true);
  }
  return changed;
}

function hmbApplyStoredGroupHeightsToDom(container, state) {
  if (!container) return;
  try {
    HMB_GROUP_KEYS.forEach((key) => {
      const card = container.querySelector(`.group-card[data-group-id="${key}"]`);
      if (!card) return;
      const value = state && state.ui && state.ui.group_heights ? Number(state.ui.group_heights[key]) : hmbReadStoredGroupHeight(container, key);
      if (Number.isFinite(value)) hmbApplyExactGroupFlex(card, value);
    });
  } catch (_e) {}
}

function hmbSetGroupResizeDragging(container, value) {
  if (!container) return;
  try { container.__hmbPromptLibraryGroupResizeDragging = Boolean(value); } catch (_e) {}
}

function hmbIsGroupResizeDragging(container) {
  try { return Boolean(container && container.__hmbPromptLibraryGroupResizeDragging); } catch (_e) { return false; }
}

function hmbClearActivePromptResize(container) {
  if (!container) return;
  const cleanup = container.__hmbPromptLibraryResizeCleanup;
  if (typeof cleanup === "function") {
    try { cleanup(); } catch (_error) {}
  }
  delete container.__hmbPromptLibraryResizeCleanup;
  hmbSetGroupResizeDragging(container, false);
  try { document.body?.classList?.remove("hmb-group-resizing"); } catch (_error) {}
}

function hmbMeasureAttachedPromptHeight(container, shell) {
  const lastCard = container.querySelector('[data-group-id="videoText"]');
  const geometry = hmbReadPromptHostGeometry(container);
  if (!lastCard || !geometry) return hmbNodeShellHeight(shell);
  const view = container.ownerDocument?.defaultView || window;
  let footer = geometry.bottom + Math.max(0, shell.offsetHeight - shell.clientHeight);
  let scroll = 0;
  // A scrolled card is painted above its natural position. Measure the full
  // stack once at pointerdown, independent of spare space in the outer shell.
  for (let parent = lastCard.parentElement; parent && parent !== shell; parent = parent.parentElement) {
    scroll += Number(parent.scrollTop) || 0;
    if (parent === container) break;
    const style = view.getComputedStyle(parent);
    footer += (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.borderBottomWidth) || 0);
  }
  const bottom = (lastCard.getBoundingClientRect().bottom - geometry.shellRect.top) / geometry.scale;
  return Math.ceil(bottom + scroll + footer);
}

function hmbPromptDragPreview(container) {
  // Capture the chrome once, before changing the card. The host's React
  // measurement branch is a sibling and must never receive preview styles.
  const {heights} = hmbMeasurePromptHostHeights(container);
  // React writes a stale height to the visible row until its measurement
  // clone catches up. A temporary minimum also defeats the native maximum.
  const saved = new Map();
  return (growth) => {
    if (growth <= 0) {
      for (const [host, props] of saved) {
        for (const [name, value, priority] of props) {
          if (value) host.style.setProperty(name, value, priority);
          else host.style.removeProperty(name);
        }
      }
      saved.clear();
      return;
    }
    for (const [host, start] of heights) {
      if (!saved.has(host)) {
        saved.set(host, ["min-height","transition-property"].map(name =>
          [name, host.style.getPropertyValue(name), host.style.getPropertyPriority(name)]));
        host.style.setProperty("transition-property", "none", "important");
      }
      host.style.setProperty("min-height", (start + growth) + "px", "important");
    }
  };
}

function hmbInstallGroupResizers(container, state, props, listeners) {
  container.querySelectorAll(".group-resize-bar").forEach((handle) => {
    const groupId = handle.getAttribute("data-resize-group") || "";
    const card = handle.closest(".group-card");
    if (!groupId || !card || !(groupId in HMB_GROUP_MIN_HEIGHTS)) return;

    const pointerDown = (event) => {
      if (props?.disabled || state.disabled || event.button !== 0 || event.isPrimary === false
          || handle.closest("[inert],[data-render-locked]")) return;
      event.preventDefault();
      event.stopPropagation();

      hmbClearActivePromptResize(container);

      hmbCaptureSourceScroll(container);
      const nodeShell = hmbFindSafeReactFlowNode(container);
      if (!nodeShell || !nodeShell.style) {
        hmbSetGroupResizeDragging(container, false);
        return;
      }
      const groupLayoutBefore = hmbSnapshotPromptGroupLayout(container, state);
      const outerNodeHeightBefore = hmbNodeShellHeight(nodeShell);
      const outerNodeStylesBefore = hmbSnapshotPromptInlineStyles(nodeShell, [
        "height",
        "minHeight",
        "maxHeight",
        "overflow",
        "boxSizing",
      ]);
      hmbSetGroupResizeDragging(container, true);

      const minHeight = HMB_GROUP_MIN_HEIGHTS[groupId] || 120;
      const startY = Number(event.clientY) || 0;
      const pointerId = event.pointerId;
      const scaleY = hmbElementVisualScaleY(card) || 1;
      const startHeight = Math.max(minHeight, hmbCurrentGroupHeight(card) || minHeight);
      const {maxHeight: maxCssHeight} = window.getComputedStyle(nodeShell);
      const nativeMax = maxCssHeight.endsWith("px")
        ? Math.min(HMB_GROUP_MAX_HEIGHT, Math.floor(parseFloat(maxCssHeight))) : HMB_GROUP_MAX_HEIGHT;
      const attachedHeight = hmbMeasureAttachedPromptHeight(container, nodeShell);
      const preview = hmbPromptDragPreview(container);
      const center = card.closest(".center");
      const scrollBefore = center?.scrollTop || 0;
      const nodeWidth = Math.round(nodeShell.offsetWidth);
      const minDelta = minHeight - startHeight;
      const maxDelta = HMB_GROUP_MAX_HEIGHT - startHeight;
      let lastHeight = startHeight;
      let lastNodeHeight = outerNodeHeightBefore;
      let dragClosed = false;

      try { document.body && document.body.classList && document.body.classList.add("hmb-group-resizing"); } catch (_e) {}

      const applyResize = (rawDelta) => {
        const delta = Math.max(minDelta, Math.min(maxDelta, Math.round(rawDelta)));
        const nextHeight = startHeight + delta;
        if (nextHeight === lastHeight) return;
        lastHeight = nextHeight;
        hmbApplyExactGroupFlex(card, lastHeight);
        // The user's outer size is the floor for this gesture. Consume spare
        // room first. A smaller native viewport scrolls until an explicit grow.
        const nextNodeHeight = delta > 0
          ? Math.max(outerNodeHeightBefore, Math.min(nativeMax, attachedHeight + delta))
          : outerNodeHeightBefore;
        if (nextNodeHeight === lastNodeHeight) return;
        lastNodeHeight = nextNodeHeight;
        if (lastNodeHeight === outerNodeHeightBefore) hmbRestorePromptInlineStyles(nodeShell, outerNodeStylesBefore);
        else nodeShell.style.height = `${lastNodeHeight}px`;
        preview(lastNodeHeight - outerNodeHeightBefore);
        if (center && lastNodeHeight === outerNodeHeightBefore) center.scrollTop = scrollBefore;
      };

      const move = (moveEvent) => {
        if (moveEvent.pointerId !== pointerId) return;
        moveEvent.preventDefault();
        const currentY = Number.isFinite(moveEvent.clientY) ? moveEvent.clientY : startY;
        const cssDelta = (currentY - startY) / Math.max(0.05, scaleY);
        applyResize(cssDelta);
      };

      const cleanupDrag = () => {
        if (dragClosed) return false;
        dragClosed = true;
        preview(0);
        document.removeEventListener("pointermove", move, true);
        document.removeEventListener("pointerup", up, true);
        document.removeEventListener("pointercancel", cancelDrag, true);
        handle.removeEventListener?.("lostpointercapture", cancelDrag);
        window.removeEventListener?.("blur", cancelDrag, true);
        document.removeEventListener?.("visibilitychange", visibilityHandler);
        try { document.body?.classList?.remove("hmb-group-resizing"); } catch (_e) {}
        try { handle.releasePointerCapture?.(pointerId); } catch (_e) {}
        if (container.__hmbPromptLibraryResizeCleanup === cancelDrag) {
          delete container.__hmbPromptLibraryResizeCleanup;
        }
        hmbSetGroupResizeDragging(container, false);
        return true;
      };

      const restore = () => {
        hmbRestorePromptGroupLayout(container, state, groupLayoutBefore);
        hmbRestorePromptInlineStyles(nodeShell, outerNodeStylesBefore);
        hmbApplyDashboardHostSizing(container, state);
        if (center) hmbStoreSourceScroll(container, "managerBody", scrollBefore);
        hmbRestoreSourceScroll(container);
      };
      const cancelDrag = (cancelEvent) => {
        if (Number.isFinite(cancelEvent?.pointerId) && cancelEvent.pointerId !== pointerId) return;
        if (!cleanupDrag()) return;
        restore();
        if (outerNodeHeightBefore > 0) hmbRequestPromptHostResize(container, nodeShell);
      };
      const visibilityHandler = () => {
        if (document.visibilityState === "hidden") cancelDrag();
      };

      const up = (upEvent) => {
        if (upEvent.pointerId !== pointerId) return;
        move(upEvent);
        if (!cleanupDrag()) return;
        if (lastHeight === startHeight) {
          restore();
          return;
        }

        state.ui = normalizeUi(state.ui);
        state.ui.group_heights[groupId] = lastHeight;
        hmbStoreGroupHeight(container, groupId, lastHeight);

        if (lastNodeHeight > outerNodeHeightBefore) hmbApplyDashboardHostSizing(container, state);
        hmbCaptureUiBeforeStateEmit(container, state);
        const grew = lastNodeHeight > outerNodeHeightBefore;
        if (grew) hmbRequestPromptHostResize(container, nodeShell);
        hmbEmitLocalPromptState(container, props, state, restore, nodeWidth > 0 && grew
          ? {nativeNodeResize: {width: nodeWidth, height: lastNodeHeight}} : null);

        hmbPromptLifecycleFrame(container, () => {
          hmbApplyStoredGroupHeightsToDom(container, state);
          hmbEnsureOuterNodeFitsGroups(container, state, false);
          hmbRestoreSourceScroll(container);
        });
      };

      try { handle.setPointerCapture?.(pointerId); } catch (_e) {}
      container.__hmbPromptLibraryResizeCleanup = cancelDrag;
      document.addEventListener("pointermove", move, true);
      document.addEventListener("pointerup", up, true);
      document.addEventListener("pointercancel", cancelDrag, true);
      handle.addEventListener?.("lostpointercapture", cancelDrag);
      window.addEventListener?.("blur", cancelDrag, true);
      document.addEventListener?.("visibilitychange", visibilityHandler);
    };

    handle.addEventListener("pointerdown", pointerDown);
    listeners.push([handle, "pointerdown", pointerDown]);
  });
}

function hmbCaptureCurrentTextareaHeights(container, state) {
  if (!container || !state) return;
  state.ui = normalizeUi(state.ui);
  try {
    container.querySelectorAll('.source-note-input[data-textarea-key]').forEach((textarea) => {
      const key = clean(textarea.getAttribute("data-textarea-key"));
      if (!hmbIsKeepOutTextareaKey(key)) return;
      const height = Math.max(
        HMB_KEEP_OUT_MIN_HEIGHT,
        Math.min(HMB_KEEP_OUT_MAX_HEIGHT, Math.round(Number(textarea.offsetHeight) || HMB_KEEP_OUT_DEFAULT_HEIGHT))
      );
      state.ui.textarea_heights[key] = height;
    });
  } catch (_e) {}
}

function hmbDirectContentHeight(element) {
  if (!element || !element.children) return 0;
  let total = 0;
  try {
    Array.from(element.children).forEach((child) => {
      total += Math.max(0, Math.round(Number(child.offsetHeight) || 0));
    });
  } catch (_e) {}
  return total;
}

function hmbInstallKeepOutResizers(container, state, props, listeners) {
  container.querySelectorAll(".keep-out-resize-bar").forEach((handle) => {
    const key = clean(handle.getAttribute("data-resize-textarea"));
    const row = handle.closest(".source-row.video");
    const textarea = row ? row.querySelector(`.source-note-input[data-textarea-key="${key}"]`) : null;
    const card = handle.closest('.group-card[data-group-id="videoSources"]');
    if (!hmbIsKeepOutTextareaKey(key) || !row || !textarea || !card) return;

    const pointerDown = (event) => {
      if ((props && props.disabled) || textarea.disabled) return;
      event.preventDefault();
      event.stopPropagation();

      hmbClearActivePromptResize(container);

      hmbCaptureSourceScroll(container);
      const nodeShell = hmbFindSafeReactFlowNode(container);
      if (!nodeShell || !nodeShell.style) {
        hmbSetGroupResizeDragging(container, false);
        return;
      }
      const groupId = "videoSources";
      const groupLayoutBefore = hmbSnapshotPromptGroupLayout(container, state);
      const textareaStateBefore = hmbSnapshotPromptObjectEntry(
        state?.ui?.textarea_heights,
        key,
      );
      const textareaStylesBefore = hmbSnapshotPromptInlineStyles(textarea, [
        "height",
        "minHeight",
        "maxHeight",
      ]);
      const outerNodeHeightBefore = hmbNodeShellHeight(nodeShell);
      const outerNodeStylesBefore = hmbSnapshotPromptInlineStyles(nodeShell, [
        "height",
        "minHeight",
        "maxHeight",
        "overflow",
        "boxSizing",
      ]);
      const center = container.querySelector?.(".center") || null;
      const centerStylesBefore = hmbSnapshotPromptInlineStyles(center, ["overflowY"]);
      hmbFitGroupHeightsToCenter(container, state);
      hmbSetGroupResizeDragging(container, true);

      state.ui = normalizeUi(state.ui);
      const groupMinHeight = HMB_GROUP_MIN_HEIGHTS[groupId] || 130;
      const startY = Number(event.clientY) || 0;
      const pointerId = event.pointerId;
      const scaleY = hmbElementVisualScaleY(textarea) || 1;
      const startTextareaHeight = Math.max(
        HMB_KEEP_OUT_MIN_HEIGHT,
        Math.min(HMB_KEEP_OUT_MAX_HEIGHT, Math.round(Number(textarea.offsetHeight) || hmbTextareaHeight(state, key) || HMB_KEEP_OUT_DEFAULT_HEIGHT))
      );
      const startGroupHeight = Math.max(groupMinHeight, hmbCurrentGroupHeight(card) || groupMinHeight);
      const sourceScrollbox = card.querySelector(".source-scrollbox");
      const startGroupViewportHeight = Math.max(0, Math.round(Number(sourceScrollbox && sourceScrollbox.clientHeight) || 0));
      const startGroupContentHeight = Math.max(0, hmbDirectContentHeight(sourceScrollbox));
      const startingInternalSlack = Math.max(0, startGroupViewportHeight - startGroupContentHeight);
      const startNodeHeight = Math.max(HMB_MIN_NODE_HEIGHT, hmbNodeShellHeight(nodeShell) || hmbRequiredOuterNodeHeight(container, state));
      const startRequiredHeight = hmbRequiredOuterNodeHeight(container, state);
      const startingSlack = Math.max(0, startNodeHeight - startRequiredHeight);
      let lastTextareaHeight = startTextareaHeight;
      let lastGroupHeight = startGroupHeight;
      let lastNodeHeight = startNodeHeight;
      let dragClosed = false;

      try { document.body && document.body.classList && document.body.classList.add("hmb-group-resizing"); } catch (_e) {}

      const applyResize = (rawDelta) => {
        const minDelta = HMB_KEEP_OUT_MIN_HEIGHT - startTextareaHeight;
        const maxDelta = Math.min(
          HMB_KEEP_OUT_MAX_HEIGHT - startTextareaHeight,
          startingInternalSlack + HMB_GROUP_MAX_HEIGHT - startGroupHeight,
          startingInternalSlack + startingSlack + 6000 - startNodeHeight
        );
        const delta = Math.max(minDelta, Math.min(maxDelta, Math.round(rawDelta)));
        const nextTextareaHeight = Math.max(HMB_KEEP_OUT_MIN_HEIGHT, Math.round(startTextareaHeight + delta));
        const groupDelta = hmbDominoContainerDelta(
          startGroupViewportHeight,
          startGroupContentHeight,
          delta
        );
        const nextGroupHeight = Math.max(groupMinHeight, Math.round(startGroupHeight + groupDelta));
        if (nextTextareaHeight === lastTextareaHeight && nextGroupHeight === lastGroupHeight) return;

        try {
          textarea.style.height = `${nextTextareaHeight}px`;
          textarea.style.minHeight = `${nextTextareaHeight}px`;
          textarea.style.maxHeight = `${nextTextareaHeight}px`;
        } catch (_e) {}
        state.ui.textarea_heights[key] = nextTextareaHeight;
        const frame = hmbApplyDominoGroupFrame(container, state, card, groupId, nextGroupHeight, {
          startNodeHeight,
          startRequiredHeight,
        });
        lastTextareaHeight = nextTextareaHeight;
        lastGroupHeight = frame.groupHeight;
        lastNodeHeight = frame.nodeHeight;
      };

      const move = (moveEvent) => {
        moveEvent.preventDefault();
        const currentY = Number(moveEvent.clientY) || startY;
        const cssDelta = (currentY - startY) / Math.max(0.05, scaleY);
        applyResize(cssDelta);
      };

      const cleanupDrag = () => {
        if (dragClosed) return false;
        dragClosed = true;
        document.removeEventListener("pointermove", move, true);
        document.removeEventListener("pointerup", up, true);
        document.removeEventListener("pointercancel", cancelDrag, true);
        handle.removeEventListener?.("lostpointercapture", cancelDrag);
        window.removeEventListener?.("blur", cancelDrag, true);
        document.removeEventListener?.("visibilitychange", visibilityHandler);
        try { document.body?.classList?.remove("hmb-group-resizing"); } catch (_e) {}
        try { handle.releasePointerCapture?.(pointerId); } catch (_e) {}
        if (container.__hmbPromptLibraryResizeCleanup === cancelDrag) {
          delete container.__hmbPromptLibraryResizeCleanup;
        }
        hmbSetGroupResizeDragging(container, false);
        return true;
      };

      const cancelDrag = () => {
        if (!cleanupDrag()) return;
        hmbRestorePromptGroupLayout(container, state, groupLayoutBefore);
        state.ui = state.ui && typeof state.ui === "object" ? state.ui : {};
        state.ui.textarea_heights = state.ui.textarea_heights && typeof state.ui.textarea_heights === "object"
          ? state.ui.textarea_heights
          : {};
        hmbRestorePromptObjectEntry(state.ui.textarea_heights, key, textareaStateBefore);
        hmbApplyDashboardHostSizing(container, state);
        hmbRestorePromptInlineStyles(textarea, textareaStylesBefore);
        hmbRestorePromptInlineStyles(center, centerStylesBefore);
        hmbRestorePromptInlineStyles(nodeShell, outerNodeStylesBefore);
        if (outerNodeHeightBefore > 0) hmbRequestPromptHostResize(container, nodeShell);
        hmbRestoreSourceScroll(container);
      };
      const visibilityHandler = () => {
        if (document.visibilityState === "hidden") cancelDrag();
      };

      const up = (upEvent) => {
        upEvent.preventDefault();
        if (!cleanupDrag()) return;

        state.ui = normalizeUi(state.ui);
        state.ui.textarea_heights[key] = lastTextareaHeight;
        state.ui.group_heights[groupId] = lastGroupHeight;
        hmbStoreGroupHeight(container, groupId, lastGroupHeight);
        if (!hmbPromptUsesFluidLayout(container,state)) hmbApplyOuterNodeHeight(container, lastNodeHeight);

        hmbCaptureUiBeforeStateEmit(container, state);
        emit(props, state, container);

        hmbPromptLifecycleFrame(container, () => {
          hmbApplyStoredGroupHeightsToDom(container, state);
          hmbEnsureOuterNodeFitsGroups(container, state, false);
          hmbRestoreSourceScroll(container);
        });
      };

      try { handle.setPointerCapture?.(pointerId); } catch (_e) {}
      container.__hmbPromptLibraryResizeCleanup = cancelDrag;
      document.addEventListener("pointermove", move, true);
      document.addEventListener("pointerup", up, true);
      document.addEventListener("pointercancel", cancelDrag, true);
      handle.addEventListener?.("lostpointercapture", cancelDrag);
      window.addEventListener?.("blur", cancelDrag, true);
      document.addEventListener?.("visibilitychange", visibilityHandler);
    };

    handle.addEventListener("pointerdown", pointerDown);
    listeners.push([handle, "pointerdown", pointerDown]);
  });
}

function hmbCaptureUiBeforeStateEmit(container, state) {
  // Navigation already saved the previous editor's scroll and resize state.
  // A timer or external Run can flush before the next shot has been painted.
  if (container?.__hmbPromptNavigationOnlyState === state) return;
  try { hmbCaptureSourceScroll(container); } catch (_e) {}
  try { hmbPreserveManualGroupHeights(container, state); } catch (_e) {}
  try { hmbCaptureCurrentTextareaHeights(container, state); } catch (_e) {}
}

export function hmbImageDropTargetIndex(sourceIndex, hoverIndex, placeAfter, imageCount) {
  const count = Math.max(0, Math.trunc(Number(imageCount) || 0));
  const source = Math.trunc(Number(sourceIndex));
  const hover = Math.trunc(Number(hoverIndex));
  if (count < 1 || source < 0 || source >= count || hover < 0 || hover >= count) return -1;
  const insertionIndex = hover + (placeAfter ? 1 : 0);
  const target = source < insertionIndex ? insertionIndex - 1 : insertionIndex;
  return Math.max(0, Math.min(count - 1, target));
}

export function hmbClearImageDragIndicators(container) {
  if (!container) return;
  const active = container.__hmbPromptImageDragIndicators;
  active?.source?.classList?.remove("image-row-dragging");
  active?.hover?.classList?.remove("image-drop-before", "image-drop-after");
  delete container.__hmbPromptImageDragIndicators;
}

export function hmbUpdateImageDragIndicators(container, row, sourceIndex, after) {
  let indicator = container?.__hmbPromptImageDragIndicators;
  if (!indicator || indicator.sourceIndex !== sourceIndex) {
    hmbClearImageDragIndicators(container);
    const sourceRow = container?.querySelector?.(`.source-row.image[data-index="${sourceIndex}"]`);
    sourceRow?.classList?.add("image-row-dragging");
    indicator = { source: sourceRow, hover: null, after: false, sourceIndex };
    container.__hmbPromptImageDragIndicators = indicator;
  }
  if (indicator.hover === row && indicator.after === after) return false;
  indicator.hover?.classList?.remove("image-drop-before", "image-drop-after");
  row?.classList?.add(after ? "image-drop-after" : "image-drop-before");
  indicator.hover = row;
  indicator.after = after;
  return true;
}

function hmbSyncSourceRowActivation(row) {
  if (!row || row.classList.contains("image-add-row") || row.classList.contains("video-add-row")) return;
  const nameInput = row.querySelector('.source-label-input[data-field="label"]');
  if (row.classList.contains("name-missing")) row.classList.remove("name-missing");
  row.querySelectorAll('.source-select, .source-target-input, .custom-field-input, .custom-inline-input, .source-note-input, .remove-color-pick, .add-color-pick, .frame-range-toggle, .frame-domain-number').forEach((control) => {
    if (control === nameInput) return;
    if (!control.hasAttribute("data-hmb-base-disabled")) control.setAttribute("data-hmb-base-disabled", control.disabled ? "1" : "0");
    const baseDisabled = control.getAttribute("data-hmb-base-disabled") === "1";
    if (control.disabled !== baseDisabled) control.disabled = baseDisabled;
  });
}

function hmbSyncAllSourceRowActivation(container) {
  container.querySelectorAll('.source-row[data-index]').forEach(hmbSyncSourceRowActivation);
}

function hmbCopyPromptElementAttributes(target, source, retainRuntimeSizing = false) {
  if (!target || !source) return;
  const nextNames = new Set(Array.from(source.attributes || []).map((attribute) => attribute.name));
  const isolatedControl = target.matches?.("input,textarea,select,button,label,summary,[role='button'],[contenteditable='true'],[data-resize-group],[data-resize-textarea]");
  const runtimeClasses = isolatedControl ? ["nodrag", "nopan", "nowheel"].filter(name => target.classList?.contains(name)) : [];
  const baseDisabled = target.hasAttribute?.("data-hmb-base-disabled") && !nextNames.has("data-hmb-base-disabled")
    ? (source.disabled ? "1" : "0") : null;
  Array.from(target.attributes || []).forEach((attribute) => {
    if (!nextNames.has(attribute.name)
      && !(retainRuntimeSizing && attribute.name === "style")
      && !(runtimeClasses.length && attribute.name === "class")
      && !(baseDisabled !== null && attribute.name === "data-hmb-base-disabled")) target.removeAttribute(attribute.name);
  });
  Array.from(source.attributes || []).forEach((attribute) => {
    const value = attribute.name === "class" && runtimeClasses.length
      ? Array.from(new Set([...attribute.value.split(/\s+/).filter(Boolean), ...runtimeClasses])).join(" ") : attribute.value;
    if (target.getAttribute(attribute.name) !== value) {
      target.setAttribute(attribute.name, value);
    }
  });
  if (runtimeClasses.length && !nextNames.has("class") && target.getAttribute("class") !== runtimeClasses.join(" ")) target.setAttribute("class", runtimeClasses.join(" "));
  if (baseDisabled !== null && target.getAttribute("data-hmb-base-disabled") !== baseDisabled) target.setAttribute("data-hmb-base-disabled", baseDisabled);
}

// Retain only the active control path while adopting every authoritative
// sibling. This keeps a focused label/textarea (or active IME session) and an
// open native select mounted without making its whole row or group stale.
function hmbIsRetainedPromptControl(element) {
  return hmbIsEditableTextControl(element)
    || Boolean(element?.matches?.("select"));
}

function hmbPromptEditablePatchKey(element) {
  if (!hmbIsRetainedPromptControl(element)) return "";
  if (element.matches?.("[data-shot-selector]")) return "shot-selector";
  const textKey = element.getAttribute?.("data-text-key") || "";
  if (textKey) return `text:${textKey}`;
  const row = element.closest?.(".source-row") || null;
  const sourceKey = row?.getAttribute?.("data-source-key") || "";
  if (element.matches?.("select")) {
    return [
      "select", sourceKey || row?.getAttribute?.("data-index") || "",
      row?.getAttribute?.("data-kind") || "",
      element.getAttribute?.("data-field") || "",
      element.getAttribute?.("data-binding-index") || "",
      element.getAttribute?.("data-color-index") || "",
    ].join(":");
  }
  return [
    "source", sourceKey,
    row?.getAttribute?.("data-kind") || "",
    element.getAttribute?.("data-field") || "",
    element.getAttribute?.("data-custom-array") || "",
    element.getAttribute?.("data-custom-index") || "",
    element.getAttribute?.("data-frame-domain-number") || "",
  ].join(":");
}

function hmbPromptEditableDescendants(root) {
  const found = [];
  const visit = (node) => {
    if (!node) return;
    if (hmbIsRetainedPromptControl(node)) found.push(node);
    Array.from(node.childNodes || []).forEach(visit);
  };
  visit(root);
  return found;
}

function hmbPromptDirectChildOnPath(root, descendant) {
  if (!root || !descendant || root === descendant) return descendant === root ? root : null;
  let current = descendant;
  while (current) {
    const parent = current.parentNode || current.parentElement || null;
    if (parent === root) return current;
    current = parent;
  }
  return null;
}

export function hmbPatchPromptElementTree(current, next, activeEditor = null) {
  if (!current || !next) return false;
  const currentEditors = hmbPromptEditableDescendants(current);
  const nextEditors = hmbPromptEditableDescendants(next);
  const activeKey = hmbPromptEditablePatchKey(activeEditor);
  const activeOrdinal = currentEditors.indexOf(activeEditor);
  const nextEditor = nextEditors.find((editor) => (
    activeKey && hmbPromptEditablePatchKey(editor) === activeKey
  )) || (activeOrdinal >= 0 ? nextEditors[activeOrdinal] : null);
  if (!activeEditor || !current.contains?.(activeEditor) || !nextEditor) return false;

  const patchAnchored = (currentNode, nextNode) => {
    const protectsActiveEditor = currentNode === activeEditor;
    const protectsOpenSelect = protectsActiveEditor && currentNode.matches?.("select");
    const value = protectsActiveEditor && "value" in currentNode ? currentNode.value : undefined;
    const selectionStart = protectsActiveEditor && Number.isFinite(Number(currentNode.selectionStart))
      ? Number(currentNode.selectionStart) : null;
    const selectionEnd = protectsActiveEditor && Number.isFinite(Number(currentNode.selectionEnd))
      ? Number(currentNode.selectionEnd) : null;
    const selectionDirection = protectsActiveEditor
      ? (currentNode.selectionDirection || "none") : "none";
    // Keep a native select and its options untouched until the pending choice
    // completes. Replacing option nodes or writing unchanged attributes can
    // close Chromium's native popup even when the select itself stays mounted.
    if (!protectsOpenSelect || Boolean(currentNode.disabled) !== Boolean(nextNode.disabled)) {
      hmbCopyPromptElementAttributes(currentNode, nextNode);
    }
    if (protectsActiveEditor) {
      if (value !== undefined && currentNode.value !== value) currentNode.value = value;
      if (
        selectionStart != null
        && selectionEnd != null
        && (
          Number(currentNode.selectionStart) !== selectionStart
          || Number(currentNode.selectionEnd) !== selectionEnd
          || String(currentNode.selectionDirection || "none") !== selectionDirection
        )
      ) {
        try { currentNode.setSelectionRange?.(selectionStart, selectionEnd, selectionDirection); } catch (_error) {}
      }
      return;
    }
    const currentAnchor = hmbPromptDirectChildOnPath(currentNode, activeEditor);
    const nextAnchor = hmbPromptDirectChildOnPath(nextNode, nextEditor);
    if (!currentAnchor || !nextAnchor) return;
    const desired = Array.from(nextNode.childNodes || []).map((child) => (
      child === nextAnchor ? currentAnchor : child
    ));
    const anchorIndex = desired.indexOf(currentAnchor);
    desired.slice(0, anchorIndex).forEach((child) => {
      currentNode.insertBefore?.(child, currentAnchor);
    });
    const liveChildren = Array.from(currentNode.childNodes || []);
    const liveAnchorIndex = liveChildren.indexOf(currentAnchor);
    const trailingReference = liveAnchorIndex >= 0 ? liveChildren[liveAnchorIndex + 1] || null : null;
    desired.slice(anchorIndex + 1).forEach((child) => {
      currentNode.insertBefore?.(child, trailingReference);
    });
    const retained = new Set(desired);
    Array.from(currentNode.childNodes || []).forEach((child) => {
      if (!retained.has(child)) child.remove?.();
    });
    patchAnchored(currentAnchor, nextAnchor);
  };
  patchAnchored(current, next);
  return true;
}

function hmbPromptDirectSourceRows(scrollbox) {
  return Array.from(scrollbox?.children || []).filter((element) => (
    element?.classList?.contains?.("source-row")
  ));
}

function hmbPromptRowPatchKey(row) {
  const stable = row?.getAttribute?.("data-source-key") || "";
  if (stable) return `source:${stable}`;
  return `utility:${row?.getAttribute?.("data-kind") || ""}`;
}

function hmbPromptSourceCellMatches(current, desired) {
  if (current.isEqualNode(desired)) return true;
  if (current.nodeType !== 1 || desired.nodeType !== 1 || current.nodeName !== desired.nodeName
    || current.childNodes.length !== desired.childNodes.length) return false;
  // The live widget decorates controls for canvas gestures and temporary
  // disabling. Compare the underlying template, including its real disabled
  // state, instead of rebuilding every cell because of the decoration.
  for (const name of current.getAttributeNames()) {
    if (name === "class") {
      if (Array.from(current.classList).some((token) => !desired.classList.contains(token)
        && token !== "nodrag" && token !== "nopan" && token !== "nowheel")) return false;
    } else if (name === "data-hmb-base-disabled") {
      if (current.getAttribute(name) !== (desired.disabled ? "1" : "0")) return false;
    } else if (!desired.hasAttribute(name)) return false;
  }
  for (const { name, value } of desired.attributes) {
    if (name === "class") {
      if (Array.from(desired.classList).some((token) => !current.classList.contains(token))) return false;
    } else if (current.getAttribute(name) !== value) return false;
  }
  return Array.from(current.childNodes).every((node, index) => (
    hmbPromptSourceCellMatches(node, desired.childNodes[index])
  ));
}

function hmbPromptSourceCellValuesMatch(current, desired) {
  const fields = "input, select, textarea";
  const currentFields = current.matches(fields) ? [current] : current.querySelectorAll(fields);
  const desiredFields = desired.matches(fields) ? [desired] : desired.querySelectorAll(fields);
  for (let index = 0; index < currentFields.length; index += 1) {
    const live = currentFields[index];
    const next = desiredFields[index];
    // Dirty DOM properties are not represented in the markup, including a
    // value edited to another option while waiting on an authoritative update.
    if (live.value !== next.value || live.checked !== next.checked) return false;
  }
  return true;
}

function hmbPatchPromptSourceRowChildren(row, desired) {
  const currentCells = Array.from(row.childNodes);
  const desiredCells = Array.from(desired.childNodes);
  if (currentCells.length !== desiredCells.length
    || currentCells.some((node, index) => node.nodeName !== desiredCells[index].nodeName)) {
    row.replaceChildren(...desiredCells);
    return;
  }
  currentCells.forEach((cell, index) => {
    const next = desiredCells[index];
    if (!hmbPromptSourceCellMatches(cell, next)
      || (cell.nodeType === 1 && !hmbPromptSourceCellValuesMatch(cell, next))) cell.replaceWith(next);
  });
}

export function hmbPatchPromptSourceSection(currentSection, nextSection) {
  if (!currentSection || !nextSection) return false;
  hmbCopyPromptElementAttributes(currentSection, nextSection);
  const currentHeading = currentSection.querySelector?.("h3");
  const nextHeading = nextSection.querySelector?.("h3");
  if (currentHeading && nextHeading && currentHeading.innerHTML !== nextHeading.innerHTML) {
    currentHeading.innerHTML = nextHeading.innerHTML;
  }
  const currentScrollbox = currentSection.querySelector?.(".source-scrollbox");
  const nextScrollbox = nextSection.querySelector?.(".source-scrollbox");
  if (!currentScrollbox || !nextScrollbox) return false;
  hmbCopyPromptElementAttributes(currentScrollbox, nextScrollbox);
  const currentHeader = currentScrollbox.querySelector?.(".source-header");
  const nextHeader = nextScrollbox.querySelector?.(".source-header");
  if (currentHeader && nextHeader && currentHeader.innerHTML !== nextHeader.innerHTML) {
    currentHeader.innerHTML = nextHeader.innerHTML;
  }
  const existing = new Map(
    hmbPromptDirectSourceRows(currentScrollbox).map((row) => [hmbPromptRowPatchKey(row), row]),
  );
  const retained = new Set();
  let previousRow = currentHeader || null;
  for (const nextRow of hmbPromptDirectSourceRows(nextScrollbox)) {
    const key = hmbPromptRowPatchKey(nextRow);
    let row = existing.get(key);
    if (!row) {
      row = nextRow;
    } else {
      const preserveActiveEditor = Boolean(
        hmbIsRetainedPromptControl(row.ownerDocument?.activeElement)
        && row.contains?.(row.ownerDocument.activeElement)
      );
      const contentChanged = typeof row.isEqualNode === "function"
        ? !row.isEqualNode(nextRow)
        : row.outerHTML !== nextRow.outerHTML;
      hmbCopyPromptElementAttributes(row, nextRow);
      if (contentChanged) {
        if (preserveActiveEditor) {
          hmbPatchPromptElementTree(row, nextRow, row.ownerDocument.activeElement);
        } else if (typeof row.replaceChildren === "function") {
          hmbPatchPromptSourceRowChildren(row, nextRow);
        } else row.innerHTML = nextRow.innerHTML;
      }
    }
    retained.add(row);
    const desiredPosition = previousRow
      ? previousRow.nextSibling
      : currentScrollbox.firstChild;
    if (row !== desiredPosition) {
      if (typeof currentScrollbox.insertBefore === "function") {
        currentScrollbox.insertBefore(row, desiredPosition || null);
      } else {
        currentScrollbox.appendChild(row);
      }
    }
    previousRow = row;
  }
  hmbPromptDirectSourceRows(currentScrollbox).forEach((row) => {
    if (!retained.has(row)) row.remove?.();
  });
  const currentResize = currentSection.querySelector?.("[data-resize-group]");
  const nextResize = nextSection.querySelector?.("[data-resize-group]");
  if (currentResize && nextResize) hmbCopyPromptElementAttributes(currentResize, nextResize);
  return true;
}

function hmbPatchPromptShotSections(currentList, nextList, keepExistingEditor = false) {
  if (!currentList || !nextList) return false;
  const sections = new Map(Array.from(currentList.children).filter((node) => node.matches?.(".prompt-shot-section"))
    .map((node) => [node.getAttribute("data-shot-uuid"), node]));
  let currentEditor = currentList.querySelector(".prompt-shot-content");
  const requestedEditor = nextList.querySelector('.prompt-shot-row[aria-expanded="true"]')?.getAttribute("data-prompt-shot")
    ?? nextList.querySelector("[data-prompt-editor-fallback]")?.getAttribute("data-prompt-editor-fallback");
  hmbCopyPromptElementAttributes(currentList, nextList);
  if (currentEditor && currentEditor.getAttribute("data-shot-editor") !== requestedEditor) {
    currentEditor.remove();
    currentEditor = null;
  }
  let retainedEditor = null;
  const retained = new Set();
  let previousSection = null;
  for (const nextSection of Array.from(nextList.children)) {
    const uuid = nextSection.getAttribute("data-shot-uuid");
    let section = sections.get(uuid);
    if (!section || (nextSection.hasAttribute("data-prompt-editor-fallback") && (
      section.getAttribute("data-prompt-editor-fallback") !== nextSection.getAttribute("data-prompt-editor-fallback")
      || Boolean(section.querySelector(".prompt-shot-empty")) !== Boolean(nextSection.querySelector(".prompt-shot-empty"))
      || section.querySelector(".prompt-shot-empty")?.textContent !== nextSection.querySelector(".prompt-shot-empty")?.textContent
    ))) section = nextSection;
    else {
      const header = section.querySelector(".prompt-shot-row");
      const nextHeader = nextSection.querySelector(".prompt-shot-row");
      if (header && nextHeader) {
        hmbCopyPromptElementAttributes(header, nextHeader);
        if (header.innerHTML !== nextHeader.innerHTML) header.innerHTML = nextHeader.innerHTML;
      }
    }
    retained.add(section);
    const header = nextSection.querySelector(".prompt-shot-row");
    const nextEditor = nextSection.querySelector(".prompt-shot-content");
    if (nextEditor || (keepExistingEditor && (header?.getAttribute("aria-expanded") === "true"
      || nextSection.hasAttribute("data-prompt-editor-fallback")))) {
      retainedEditor = currentEditor || nextEditor;
      if (retainedEditor) {
        if (nextEditor && nextEditor !== retainedEditor) nextEditor.remove();
        retainedEditor.setAttribute("data-shot-editor", requestedEditor);
        if (retainedEditor.parentElement !== section) section.appendChild(retainedEditor);
      }
    }
    const expectedPosition = retained.size === 1 ? currentList.firstElementChild : previousSection.nextElementSibling;
    if (section !== expectedPosition) currentList.insertBefore(section, expectedPosition || null);
    previousSection = section;
  }
  if (currentEditor && currentEditor !== retainedEditor) currentEditor.remove();
  for (const old of Array.from(currentList.children)) if (!retained.has(old)) old.remove();
  return true;
}

let HMB_PROMPT_SCOPED_STYLE_MARKUP = "";

function hmbPromptNativeHeaderTarget(target) {
  return Boolean(target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]"));
}

function hmbSyncPromptNativeHeaderSurface(container) {
  const active = container.__hmbPromptNativeHeaderActive === true;
  const root = container.querySelector?.(".hmb-dashboard");
  const mode = active ? "active" : "fallback";
  if (root && root.getAttribute("data-hmb-native-header") !== mode) root.setAttribute("data-hmb-native-header", mode);
  container.classList?.toggle("nodrag", !active);
  container.querySelector?.(".hmb-dashboard-clip")?.classList?.toggle("nodrag", !active);
}

function hmbAnnouncePromptNativeHeader(container, phase) {
  const documentRef = container.ownerDocument || (typeof document !== "undefined" ? document : null);
  const Event = documentRef?.defaultView?.CustomEvent || (typeof CustomEvent !== "undefined" ? CustomEvent : null);
  if (Event) documentRef?.dispatchEvent?.(new Event(`hmb-color-lut-header-${phase}`, {detail:{container}}));
}

function hmbReplacePromptDashboardMarkup(container, markup) {
  // Even the structural fallback retains the exact native portal targets.
  // Normal page/authority updates use the retained patch below instead.
  const slots = ["[data-hmb-native-identity]", "[data-hmb-native-actions]"].map(selector => [selector, container.querySelector?.(selector)]);
  container.innerHTML = markup;
  for (const [selector, slot] of slots) {
    const placeholder = container.querySelector?.(selector);
    if (slot && placeholder) placeholder.parentNode?.replaceChild(slot, placeholder);
  }
  hmbSyncPromptNativeHeaderSurface(container);
}

function hmbPromptFullDashboardMarkup(state, deferredColorMarkup = null) {
  if (HMB_PROMPT_SCOPED_STYLE_MARKUP) {
    return HMB_PROMPT_SCOPED_STYLE_MARKUP + render(state, false, deferredColorMarkup);
  }
  const dashboard = hmbScopeWidgetStyleMarkup(
    render(state, true, deferredColorMarkup),
    ".hmb-dashboard",
  );
  // The SDK owns the fallback button row. Hide it only on a node whose managed
  // header already exposes the original Flow button; CSS follows React remounts.
  // Isolate the form from the host's inherited grab/grabbing cursor. Recomputing
  // thousands of option styles on each drag edge can stall an otherwise idle form.
  const markup = dashboard.replace("</style>",
    '.react-flow__node:has([data-hmb-flow-map-button]) [data-parameter-name="hmb_prompt_flow_view"]{display:none!important}' +
    '.react-flow__node.draggable [data-hmb-native-node-type="HMBPromptLibrary"] .layout{cursor:grab}</style>');
  const style = markup.match(/^<style>[\s\S]*?<\/style>/)?.[0] || "";
  if (style) HMB_PROMPT_SCOPED_STYLE_MARKUP = style;
  return markup;
}

// Retained-mode structural paint.  The dashboard and stable source-row nodes
// survive add/remove/reorder/language/authority updates, so there is no blank
// frame and the browser can restore focus to the same source identity.
function retainSoundRowScroll(section) {
  const positions = new Map();
  for (const row of section.querySelectorAll("[data-sound-row]")) {
    const header = row.querySelector(".sound-header-scroll")?.scrollLeft || 0;
    const ranges = row.querySelector(".sound-range-targets")?.scrollLeft || 0;
    if (header || ranges) positions.set(row.dataset.soundRow, {header, ranges});
  }
  return () => {
    if (!positions.size) return;
    for (const row of section.querySelectorAll("[data-sound-row]")) {
      const saved = positions.get(row.dataset.soundRow);
      if (!saved) continue;
      const header = row.querySelector(".sound-header-scroll");
      const ranges = row.querySelector(".sound-range-targets");
      if (header && saved.header) header.scrollLeft = saved.header;
      if (ranges && saved.ranges) ranges.scrollLeft = saved.ranges;
    }
  };
}

export function hmbPatchPromptDashboard(container, markup, replaceEditor = false) {
  const currentClip = container?.querySelector?.(".hmb-dashboard-clip");
  const currentRoot = currentClip?.querySelector?.(".hmb-dashboard")
    || container?.querySelector?.(".hmb-dashboard");
  const documentRef = currentRoot?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (!currentRoot || !documentRef?.createElement) return false;
  const staging = documentRef.createElement("div");
  // The retained dashboard already owns the byte-identical scoped stylesheet.
  // Excluding it from the temporary tree avoids reparsing the large CSS block
  // on every state patch; the original markup remains available to the caller
  // for the full-mount fallback.
  staging.innerHTML = String(markup || "").replace(
    /<style>[\s\S]*?<\/style>/g,
    "",
  );
  const nextClip = staging.querySelector?.(".hmb-dashboard-clip");
  const nextRoot = nextClip?.querySelector?.(".hmb-dashboard")
    || staging.querySelector?.(".hmb-dashboard");
  if (!nextRoot) return false;
  // The native header owns this presentation flag, not a saved Prompt page.
  const nativeMode = currentRoot.getAttribute("data-hmb-native-header");
  if (nativeMode) nextRoot.setAttribute("data-hmb-native-header", nativeMode);
  if (container.__hmbPromptNativeHeaderActive === true) nextClip?.classList?.remove("nodrag");
  if (currentClip && nextClip) hmbCopyPromptElementAttributes(currentClip, nextClip, true);
  hmbCopyPromptElementAttributes(currentRoot, nextRoot, true);

  const currentTopbar = currentRoot.querySelector?.(".topbar");
  const nextTopbar = nextRoot.querySelector?.(".topbar");
  if (currentTopbar && nextTopbar) {
    const active = currentTopbar.ownerDocument?.activeElement;
    // Empty staged slots must never reconcile the native React subtree.
    // Only Prompt-owned siblings are patched; the title and Lock/Reset/Run
    // retain their original DOM, callbacks, focus and editable title state.
    for (const selector of [".title", ".prompt-publish-status", ".topbar-controls"]) {
      const currentPart = currentTopbar.querySelector(selector), nextPart = nextTopbar.querySelector(selector);
      if (!currentPart || !nextPart || currentPart.isEqualNode(nextPart)) continue;
      if (active?.matches?.("select") && currentPart.contains?.(active)
        && hmbPatchPromptElementTree(currentPart, nextPart, active)) continue;
      hmbCopyPromptElementAttributes(currentPart, nextPart);
      currentPart.replaceChildren(...nextPart.childNodes);
    }
  }
  const currentShots = currentRoot.querySelector?.(".prompt-shot-list");
  const nextShots = nextRoot.querySelector?.(".prompt-shot-list");
  if (replaceEditor || Boolean(currentShots) !== Boolean(nextShots)) {
    // Two workflows may use the same Shot UUID. Keep the native header, but
    // install the incoming document's controls and values as a single unit.
    const currentEditor = currentShots || currentRoot.querySelector(":scope > .layout");
    const nextEditor = nextShots || nextRoot.querySelector(":scope > .layout");
    if (!nextEditor) return false;
    if (currentEditor) currentEditor.replaceWith(nextEditor);
    else currentTopbar?.after?.(nextEditor);
    return true;
  }
  // A first visit detaches the old editor for reuse and installs the staged
  // editor intact. Its group children are already current.
  if (currentShots && nextShots && !currentShots.querySelector(".prompt-shot-content")) {
    return hmbPatchPromptShotSections(currentShots, nextShots);
  }
  // Capture staged sections while the editor is still attached. Same-Shot
  // reconciliation retains the live editor and detaches its staged counterpart.
  const nextSections = Array.from(nextRoot.querySelectorAll?.("[data-group-id]") || []);
  if (currentShots && nextShots) hmbPatchPromptShotSections(currentShots, nextShots);

  const currentSections = new Map(
    Array.from(currentRoot.querySelectorAll?.("[data-group-id]") || []).map((section) => (
      [section.getAttribute("data-group-id"), section]
    )),
  );
  for (const nextSection of nextSections) {
    const groupId = nextSection.getAttribute("data-group-id");
    const currentSection = currentSections.get(groupId);
    // Switching UUID installs the already-staged editor itself. Its sections
    // are now the live sections; patching a node against itself would walk
    // every new source row and form control without changing a single value.
    if (!currentSection || currentSection === nextSection) continue;
    if (["imageSources", "videoSources"].includes(groupId)) {
      hmbPatchPromptSourceSection(currentSection, nextSection);
    } else if (currentSection.innerHTML !== nextSection.innerHTML) {
      const restoreRowScroll = groupId === "soundSources" ? retainSoundRowScroll(currentSection) : null;
      const active = currentSection.ownerDocument?.activeElement;
      const preserveActiveEditor = Boolean(
        hmbIsEditableTextControl(active) && currentSection.contains?.(active)
      );
      if (preserveActiveEditor) hmbPatchPromptElementTree(currentSection, nextSection, active);
      else {
        hmbCopyPromptElementAttributes(currentSection, nextSection);
        currentSection.innerHTML = nextSection.innerHTML;
      }
      restoreRowScroll?.();
    }
  }
  return true;
}

function hmbNativeUiImplementation(container, props) {
  if (!container) {
    return {
      cleanup() {},
      update() {},
    };
  }
  props = props || {};
  if (typeof container.__hmbPromptLibraryCleanupProxy !== "function") {
    container.__hmbPromptLibraryCleanupProxy = () => {
      const currentCleanup = container.__hmbPromptLibraryCleanup;
      if (typeof currentCleanup === "function") currentCleanup();
    };
  }
  if (typeof container.__hmbPromptLibraryApplyProps === "function") {
    container.__hmbPromptLibraryApplyProps(props || {});
    return {
      cleanup: container.__hmbPromptLibraryCleanupProxy,
      update(nextProps) {
        container.__hmbPromptLibraryApplyProps?.(nextProps || {});
      },
    };
  }
  const previousCleanup = container.__hmbPromptLibraryCleanup;
  if (typeof previousCleanup === "function") previousCleanup();
  const lifecycle = { disposed: false, tasks: new Set() };
  const lifecycleCurrent = () => (
    !lifecycle.disposed && container.__hmbPromptLibraryLifecycle === lifecycle
  );
  const scheduleLifecycleFrame = (callback) => {
    if (!lifecycleCurrent() || typeof callback !== "function") return 0;
    const task = { kind: "raf", handle: 0, cancelled: false };
    const run = () => {
      lifecycle.tasks.delete(task);
      if (!task.cancelled && lifecycleCurrent()) callback();
    };
    lifecycle.tasks.add(task);
    try {
      if (typeof requestAnimationFrame === "function") {
        task.handle = requestAnimationFrame(run);
      } else {
        task.kind = "timeout";
        task.handle = setTimeout(run, 0);
      }
    } catch (_error) {
      try {
        task.kind = "timeout";
        task.handle = setTimeout(run, 0);
      } catch (__error) {
        lifecycle.tasks.delete(task);
      }
    }
    return task.handle;
  };
  const scheduleLifecycleMicrotask = (callback) => {
    if (!lifecycleCurrent() || typeof callback !== "function") return;
    const task = { kind: "microtask", handle: 0, cancelled: false };
    const run = () => {
      lifecycle.tasks.delete(task);
      if (!task.cancelled && lifecycleCurrent()) callback();
    };
    lifecycle.tasks.add(task);
    try {
      if (typeof queueMicrotask === "function") queueMicrotask(run);
      else {
        task.kind = "timeout";
        task.handle = setTimeout(run, 0);
      }
    } catch (_error) {
      try {
        task.kind = "timeout";
        task.handle = setTimeout(run, 0);
      } catch (__error) {
        lifecycle.tasks.delete(task);
      }
    }
  };
  const scheduleLifecycleIdle = (callback) => {
    if (!lifecycleCurrent() || typeof requestIdleCallback !== "function") return;
    const task = { kind: "idle", handle: 0, cancelled: false };
    lifecycle.tasks.add(task);
    task.handle = requestIdleCallback((deadline) => {
      lifecycle.tasks.delete(task);
      if (!task.cancelled && lifecycleCurrent()) callback(deadline);
    });
  };
  const disposeLifecycle = () => {
    lifecycle.disposed = true;
    for (const task of lifecycle.tasks) {
      task.cancelled = true;
      try {
        if (task.kind === "raf" && typeof cancelAnimationFrame === "function") {
          cancelAnimationFrame(task.handle);
        } else if (task.kind === "idle" && typeof cancelIdleCallback === "function") {
          cancelIdleCallback(task.handle);
        } else if (task.kind === "timeout") {
          clearTimeout(task.handle);
        }
      } catch (_error) {}
    }
    lifecycle.tasks.clear();
  };
  container.__hmbPromptLibraryLifecycle = lifecycle;
  container.__hmbPromptLibraryScheduleFrame = scheduleLifecycleFrame;
  const hadContainerNoDrag = container.classList?.contains("nodrag");
  container.setAttribute?.("data-hmb-node-delete-protected", "true");
  container.setAttribute?.("data-hmb-color-lut-widget", "");
  container.setAttribute?.("data-hmb-native-node-type", "HMBPromptLibrary");
  const nativeHeaderState = (event) => {
    if (!lifecycleCurrent() || event.target !== container) return;
    container.__hmbPromptNativeHeaderActive = event.detail?.active === true;
    hmbSyncPromptNativeHeaderSurface(container);
    // Moving the header into the widget frees a row without resizing the
    // node. Its ResizeObserver therefore won't report the new top inset.
    container.__hmbPromptScheduleFluidLayout?.(true);
  };
  container.addEventListener?.("hmb-color-lut-header-state", nativeHeaderState);
  let directSources = props.ui_options?.media_preview_sources;
  const initialStatus = readPromptShotStatus(props.value, true);
  if (initialStatus) props = {...props, value: initialStatus.document};
  let shotRunOptions = props.ui_options || {};
  let pendingShotRun = null;
  if (initialStatus && initialStatus.options.shot_status_revision >= (shotRunOptions.shot_status_revision || 0)) {
    shotRunOptions = initialStatus.options;
  }
  let state = hmbMergeStoredGroupHeights(container, parseValue(props.value));
  state.disabled = Boolean(props.disabled);
  const expandedEditors = hmbInstallPromptExpandedEditors(container,
    () => ({state, active:lifecycleCurrent()}),
    () => {
      if (lifecycleCurrent() && !state.disabled && !hmbShouldDeferPromptTextCommit(container)) {
        hmbFlushImmediateStateCommit(container, props, state);
      }
    });
  const applyShotRunState = (previousStatus = null) => {
    hmbApplyPromptShotRunState(container, state.shot?.channel_uuid, shotRunOptions, previousStatus);
    expandedEditors.refresh();
  };
  hmbRememberPromptRevisionState(container, state, state.disabled, false);
  state.ui = state.ui && typeof state.ui === "object" ? state.ui : defaultUi();
  let listeners = [];
  const sharedListeners = [];
  const preparedViews = new Map();
  const sharedControls = new WeakSet();
  const controlValues = new WeakMap();
  let sharedListenersInstalled = false;
  // Update the existing rows and counts while the SDK verifies the selection.
  // Only confirmed media can reach saved Shot documents and model inputs.
  const pendingMedia = new Map();
  const hasMediaEdge = (source, output, input) => {
    const graph = container.closest?.(".react-flow");
    const from = source?.closest?.(".react-flow__node")?.getAttribute("data-id");
    const to = container.closest?.(".react-flow__node")?.getAttribute("data-id");
    if (!graph || !from || !to || source.closest(".react-flow") !== graph) return false;
    const prefix = from + "-" + output + "-" + to + "-" + input + "-";
    const xyEdge = "xy-edge__" + from + output + "-" + to + input;
    for (const edge of graph.querySelectorAll(".react-flow__edge[data-id][aria-label]")) {
      const id = edge.getAttribute("data-id");
      if (edge.getAttribute("aria-label") === "Edge from " + from + " to " + to
        && ((id.startsWith(prefix) && id.length > prefix.length) || id === xyEdge)) return true;
    }
    return false;
  };
  const sameShot = detail => {
    if (state.manual_rebind?.required) return false;
    const image = detail.kind === "image_asset";
    if (detail.scope === "direct") {
      if (!detail.publisher_instance_uuid || detail.channel_uuid !== detail.publisher_instance_uuid
        || (image && state.shot?.channel_uuid && state.shot.shot_uuid)
        || (!image && state.picker?.shot_routing?.publisher_instance_uuid)) return false;
      if (directSources?.[detail.kind]) return directSources[detail.kind] === detail.publisher_instance_uuid;
      return hasMediaEdge(detail.source, image ? "IMAGE_ASSET_OUT" : "PICKER_OUT", image ? "IMAGE_ASSET_IN" : "PICKER_IN");
    }
    const routing = state[detail.kind]?.shot_routing;
    if (!detail.shot_uuid || !detail.channel_uuid || state.shot?.channel_uuid !== detail.channel_uuid
      || state.shot.shot_uuid !== detail.shot_uuid) return false;
    if (routing?.publisher_instance_uuid) return routing.generation > 0
      && routing.publisher_instance_uuid === detail.publisher_instance_uuid && routing.channel_uuid === detail.channel_uuid;
    return hasMediaEdge(detail.source, image ? "SHOT_ASSET_OUT" : "SHOT_PICKER_OUT", image ? "SHOT_ASSET_IN" : "SHOT_PICKER_IN")
      || (image && hasMediaEdge(detail.source, "IMAGE_ASSET_OUT", "IMAGE_ASSET_IN"));
  };
  const projectionEdits = new Map();
  const captureProjection = (row, uid) => {
    const remember = event => {
      const preview = pendingMedia.get("image_asset");
      if (!preview || preview.cancelled || !sameShot(preview) || state.disabled
        || !container.contains(row) || !preview.rows.some(item => item.source_uid === uid)) return;
      const field = event.target.closest("input,select,textarea,button");
      if (!field || field.disabled || field.readOnly) return;
      let selector, type = event.type;
      if (type === "click") {
        const action = ["add-color-pick", "remove-color-pick"].find(name => field.classList.contains(name));
        if (!action) return;
        selector = "." + action;
      } else if (field.dataset.field || field.hasAttribute("data-frame-range-toggle")) {
        selector = field.dataset.field ? '[data-field="' + CSS.escape(field.dataset.field) + '"]' : "[data-frame-range-toggle]";
        for (const name of ["data-binding-index", "data-color-index"]) {
          if (field.hasAttribute(name)) selector += '[' + name + '="' + CSS.escape(field.getAttribute(name)) + '"]';
        }
        type = field.matches("select,[type=checkbox]") ? "change" : "input";
      } else return;
      event.stopImmediatePropagation();
      const edits = projectionEdits.get(uid) || [];
      const edit = {selector, type, value:field.value, checked:field.checked};
      if (type !== "click" && edits.at(-1)?.selector === selector) edits[edits.length - 1] = edit;
      else edits.push(edit);
      projectionEdits.set(uid, edits);
    };
    for (const event of ["click", "input", "change"]) row.addEventListener(event, remember, true);
  };
  const deliverProjectionEdits = preview => {
    if (!projectionEdits.size) return;
    // The normal handlers have been rebound when this paint completes.
    // Re-resolve the UID and permissions for every edit: a preceding control
    // can rebuild the row, and a later picker selection can supersede this one.
    queueMicrotask(() => {
      if (pendingMedia.get("image_asset") !== preview || !preview.source.isConnected || !sameShot(preview)) return;
      for (const [uid, edits] of projectionEdits) {
        projectionEdits.delete(uid);
        const descriptor = preview.rows.find(entry => entry.source_uid === uid);
        if (!descriptor) continue;
        for (const edit of edits) {
          const row = container.querySelector('.image-card [data-hmb-image-selection-uid="' + CSS.escape(uid) + '"]:not([data-hmb-image-selection-pending])');
          const item = state.images[Number(row?.dataset.index)];
          const field = row?.querySelector(edit.selector);
          if (!item?.present || !item.asset_managed || item.asset_source_uid !== uid
            || (descriptor.source_kind && descriptor.source_kind !== item.asset_source_kind)
            || (descriptor.registered && !item.asset_verified)
            || item.asset_source_unavailable || state.disabled || !field || field.disabled || field.readOnly) continue;
          if (edit.type === "click") { field.click(); continue; }
          if (field.matches("select")) {
            fillPendingOptions(field);
            if (![...field.options].some(option => option.value === edit.value && !option.disabled)) continue;
          }
          if (field.type === "checkbox") field.checked = edit.checked;
          else field.value = edit.value;
          field.dispatchEvent(new Event(edit.type, {bubbles:true}));
        }
      }
    });
  };
  const syncMediaPreview = () => {
    let imagePreview = null;
    let videoPreview = null;
    for (const [kind, preview] of pendingMedia) {
      if (preview.cancelled) continue;
      const image = kind === "image_asset";
      if (!sameShot(preview)) {
        clearTimeout(preview.timer);
        pendingMedia.delete(kind);
        if (image) projectionEdits.clear();
        continue;
      }
      const ready = image ? state.image_asset.ordered_source_uids : state.picker.ordered_video_uids;
      const confirmedImages = image ? state.images
        .filter(row => row.asset_managed && row.present && !row.asset_source_unavailable)
        .map(row => row.asset_source_uid) : null;
      const complete = !image || (confirmedImages.length === ready.length
        && confirmedImages.every((uid, index) => uid === ready[index]));
      if (ready.length === preview.rows.length &&
        ready.every((uid, index) => uid === preview.rows[index].source_uid)
        && complete) {
        clearTimeout(preview.timer);
        preview.cancelled = true;
        if (image) deliverProjectionEdits(preview);
        continue;
      }
      // An acknowledgement for a later selection can supersede a still-mounted
      // publisher's preview. A pending or older route must keep the current edit.
      const catalog = image && state.image_asset.shot_catalog_routing;
      const catalogShot = catalog?.generation > preview.sourceGeneration && preview.catalogOrder
        && state.image_asset.shot_catalog.find(shot => shot.shot_uuid === preview.shot_uuid && shot.channel_uuid === preview.channel_uuid);
      if (complete && catalogShot && catalog.publisher_instance_uuid === preview.publisher_instance_uuid
        && catalog.channel_uuid === preview.channel_uuid && catalogShot.selected_source_uids.length === ready.length
        && catalogShot.selected_source_uids.every((uid, index) => uid === ready[index])
        && (preview.catalogOrder.length !== ready.length || preview.catalogOrder.some((uid, index) => uid !== ready[index]))) {
        clearTimeout(preview.timer);
        preview.cancelled = true;
        projectionEdits.clear();
        continue;
      }
      if (image) imagePreview = preview;
      else videoPreview = preview;
    }
    const videoCount = container.querySelector(videoPreview ? ".video-card h3 b" : ".video-card h3 b[data-hmb-preview-count]");
    if (videoCount) {
      const active = state.status.active_videos;
      const selected = videoPreview
        ? Math.max(0, active - state.videos.filter(row => row.present && row.picker_managed).length) + videoPreview.rows.length
        : active;
      const text = `${selected} / ${state.status.max_videos}`;
      if (videoCount.textContent !== text) videoCount.textContent = text;
      videoCount.toggleAttribute("data-hmb-preview-count", Boolean(videoPreview));
    }
    const body = container.querySelector(imagePreview ? ".image-card .group-body" : ".image-card .group-body[data-hmb-preview-order]");
    if (!body) return;
    const count = body.closest(".image-card").querySelector("h3 b");
    // Only the display follows click intent. Saved rows and model inputs stay
    // on the confirmed Shot until the engine acknowledges its source list.
    const desired = imagePreview ? new Map(imagePreview.rows.map(row => [row.source_uid, row])) : null;
    const shown = new Set();
    let verifiedCount = 0;
    for (const row of body.querySelectorAll(".source-row.image[data-index]:not([data-hmb-image-selection-pending])")) {
      const uid = row.dataset.hmbImageSelectionUid;
      if (!uid) {
        // Clearing the last disconnected source leaves an empty input. A new
        // selection occupies that slot while its verified rows are in transit.
        const item = state.images[Number(row.dataset.index)];
        row.toggleAttribute("data-hmb-image-selection-hidden",
          Boolean(desired?.size && item && !hasImageMeaning(item)));
        continue;
      }
      if (row.classList.contains("active")) verifiedCount++;
      row.toggleAttribute("data-hmb-image-selection-hidden", Boolean(desired && !desired.has(uid)));
      shown.add(uid);
    }
    const displayedCount = desired ? Math.max(0, state.status.active_images - verifiedCount) + desired.size : state.status.active_images;
    const countText = `${displayedCount} / ${state.status.max_images}`;
    if (count && count.textContent !== countText) count.textContent = countText;
    for (const row of body.querySelectorAll("[data-hmb-image-selection-pending]")) {
      const uid = row.dataset.hmbImageSelectionPending;
      if (!desired?.has(uid) || shown.has(uid)) row.remove();
      else shown.add(uid);
    }
    if (imagePreview?.rows.some(entry => !shown.has(entry.source_uid))) {
      const existingRows = new Map([...state.image_asset.dormant_asset_rows, ...state.images]
        .filter(item => item.asset_source_uid && !item.asset_source_unavailable)
        .map(item => [item.asset_source_uid, item]));
      const images = imagePreview.rows.map((entry, index) => {
        const existing = existingRows.get(entry.source_uid);
        if (existing) return shown.has(entry.source_uid) ? existing : normalizeImage(existing, index + 1);
        const registered = entry.source_kind === "project" && entry.registered;
        return normalizeImage({present:true, label:entry.label, asset_managed:true,
          asset_source_uid:entry.source_uid, asset_source_kind:entry.source_kind, asset_verified:registered,
          image_main_type:registered ? entry.image_main_type : "", image_sub_type:registered ? entry.image_sub_type : "",
          source_type:registered ? entry.source_type : ""}, index + 1);
      });
      const displayState = {...state, images, image_asset:{...state.image_asset, enabled:true, order_managed:true}};
      const targetOptions = hmbRenderImageTargetOptions(images, displayState, false);
      const colorOptions = hmbRenderColorPickOptions(displayState);
      for (const [index, item] of images.entries()) {
        const uid = item.asset_source_uid;
        if (shown.has(uid)) continue;
        const template = container.ownerDocument.createElement("template");
        template.innerHTML = renderImageRow(item, index, images, displayState, targetOptions, false, colorOptions);
        const row = template.content.firstElementChild;
        // No index in the authoritative document exists yet. In particular a
        // shared frame-range/blur handler must not bind to the previous occupant.
        row.dataset.index = "-1";
        row.querySelectorAll("[data-index]").forEach(child => { child.dataset.index = "-1"; });
        row.dataset.sourceKey = "projected:" + uid;
        row.dataset.hmbImageSelectionPending = uid;
        captureProjection(row, uid);
        body.insertBefore(row, body.querySelector(".image-add-row"));
      }
    }
    body.toggleAttribute("data-hmb-preview-order", Boolean(desired));
    const uids = desired ? [...desired.keys()] : state.images.map(item => item.asset_source_uid).filter(Boolean);
    const rows = new Map([...body.querySelectorAll("[data-hmb-image-selection-uid],[data-hmb-image-selection-pending]")]
      .map(row => [row.dataset.hmbImageSelectionUid || row.dataset.hmbImageSelectionPending, row]));
    let after = body.querySelector(".source-header");
    for (const [index, uid] of uids.entries()) {
      const row = rows.get(uid);
      if (!row) continue;
      if (after && after.nextElementSibling !== row) {
        if (typeof body.moveBefore === "function" && body.isConnected) body.moveBefore(row, after.nextSibling);
        else body.insertBefore(row, after.nextSibling);
      }
      after = row;
      const slot = row.querySelector("[data-image-drag-handle]") || row.firstElementChild;
      const label = String(index + 1).padStart(2, "0");
      if (slot && slot.textContent !== label) slot.textContent = label;
      if (promptImageOrderOwner(state) && !state.disabled) {
        const up = row.querySelector(".move-image-up"), down = row.querySelector(".move-image-down");
        if (up) up.disabled = index === 0;
        if (down) down.disabled = index === uids.length - 1;
      }
    }
  };
  container.__hmbSyncMediaPreview = syncMediaPreview;
  const receiveMediaPreview = event => {
    const detail = event.detail;
    if (detail?.schema !== "hmb-shot-media-selection-preview-v1"
        || !["image_asset", "picker"].includes(detail.kind) || !sameShot({...detail, source:event.target})
        || event.target?.ownerDocument !== container.ownerDocument
        || event.target.closest?.(".react-flow") !== container.closest?.(".react-flow")
        || !Number.isSafeInteger(detail.revision) || detail.revision <= 0 || !Array.isArray(detail.rows)
        || detail.rows.length > (detail.kind === "image_asset" ? MAX_IMAGES : MAX_VIDEOS)) return;
    const previous = pendingMedia.get(detail.kind);
    if (previous?.source === event.target && sameShot(previous) && previous.revision >= detail.revision) return;
    const rows = detail.rows.map(row => ({source_uid:clean(row?.source_uid), label:clean(row?.label).slice(0,256),
      source_kind:["project", "user"].includes(row?.source_kind) ? row.source_kind : "", registered:row?.registered === true,
      image_main_type:clean(row?.image_main_type).slice(0,256), image_sub_type:clean(row?.image_sub_type).slice(0,256),
      source_type:clean(row?.source_type).slice(0,256)}));
    if (rows.some(row => !row.source_uid || !row.label) || new Set(rows.map(row => row.source_uid)).size !== rows.length) return;
    clearTimeout(previous?.timer);
    if (detail.kind === "image_asset") {
      const surviving = new Set(rows.map(row => row.source_uid));
      if (detail.cancelled || previous?.source !== event.target || !sameShot(previous)
        || previous.publisher_instance_uuid !== detail.publisher_instance_uuid || previous.scope !== detail.scope
        || previous.channel_uuid !== detail.channel_uuid || previous.shot_uuid !== detail.shot_uuid) projectionEdits.clear();
      else for (const uid of projectionEdits.keys()) if (!surviving.has(uid)) projectionEdits.delete(uid);
    }
    const preview = {kind:detail.kind, scope:detail.scope, publisher_instance_uuid:detail.publisher_instance_uuid,
      channel_uuid:detail.channel_uuid, shot_uuid:detail.shot_uuid, revision:detail.revision,
      sourceGeneration:Number.isSafeInteger(detail.source_generation) ? detail.source_generation : 0,
      rows, source:event.target, cancelled:detail.cancelled === true};
    if (detail.kind === "image_asset" && detail.scope === "shot" && preview.sourceGeneration > 0) {
      // Only the compact catalog shares the ImageAsset editor's clock. A
      // verified media read for another Shot can independently advance its own.
      preview.catalogOrder = state.image_asset.shot_catalog.find(shot =>
        shot.shot_uuid === detail.shot_uuid && shot.channel_uuid === detail.channel_uuid)?.selected_source_uids.slice();
    }
    pendingMedia.set(detail.kind, preview);
    // Unmounts normally send a cancellation. A lost renderer may not, while
    // a healthy renderer reading a slow share can legitimately take minutes.
    const checkOwner = () => {
      if (pendingMedia.get(detail.kind) !== preview || preview.cancelled) return;
      if (!preview.source.isConnected || !sameShot(preview)) {
        preview.cancelled = true;
        if (detail.kind === "image_asset") projectionEdits.clear();
        syncMediaPreview();
      }
      else preview.timer = setTimeout(checkOwner, 30000);
    };
    if (!preview.cancelled) preview.timer = setTimeout(checkOwner, 30000);
    syncMediaPreview();
  };
  let sourceOptionWarmup = null;
  const pendingTargetSelector = "select[data-hmb-target-options-pending]";
  const pendingColorSelector = "select[data-hmb-color-options-pending]";
  const pendingVideoSelector = "select[data-hmb-video-options-pending]";
  const pendingOptionSelector = [pendingTargetSelector, pendingColorSelector, pendingVideoSelector].join(", ");
  // Retain the exact rendered palette/translation with the cold editor. A
  // different Prompt can load another taxonomy before this menu receives focus.
  const colorMarkupByEditor = new WeakMap();
  const fillPendingOptions = (select, context = null) => {
    if (select.hasAttribute("data-hmb-color-options-pending")) {
      const markup = colorMarkupByEditor.get(select.closest(".layout"))?.get(select.value);
      if (markup !== undefined) select.innerHTML = markup;
      else hmbSyncSelectOptions(select, colorPickChoices(select.value), select.value, "—", state);
      select.removeAttribute("data-hmb-color-options-pending");
    } else if (select.hasAttribute("data-hmb-video-options-pending")) {
      // The displayed value may be blank when its saved video slot is inactive.
      // Build the active choices from this shot and its exact binding address.
      const image = state.images[Number(select.closest(".source-row.image").dataset.index)];
      const slot = image.binding_video_slots[Number(select.dataset.bindingIndex)];
      select.innerHTML = videoNumberOptions(state, slot, false);
      select.removeAttribute("data-hmb-video-options-pending");
    } else hmbFillPromptTargetOptions(select, state, context);
  };
  const warmCurrentSourceOptions = () => {
    const editor = container.querySelector(".layout");
    sourceOptionWarmup = editor ? { editor } : null;
    if (!editor?.querySelector(pendingOptionSelector)) return;
    const warmup = sourceOptionWarmup;
    let pending, index = 0;
    const step = (deadline) => {
      if (warmup !== sourceOptionWarmup || !container.contains(editor)) return;
      if (deadline.timeRemaining() >= 3) {
        // Query a dense Shot once per editor generation. Skip controls that
        // have since been activated, replaced, or detached by a shot switch.
        pending ??= [...editor.querySelectorAll(pendingTargetSelector), ...editor.querySelectorAll(pendingColorSelector), ...editor.querySelectorAll(pendingVideoSelector)];
        let context = null;
        for (let remaining = 2; remaining > 0 && deadline.timeRemaining() >= 2; remaining--) {
          if (index >= pending.length) return;
          const select = pending[index++];
          if (!editor.contains(select) || !select.matches(pendingOptionSelector)) continue;
          if (!context && select.matches(pendingTargetSelector)) context = hmbImageTargetChoicesContext(state.images);
          fillPendingOptions(select, context);
        }
      }
      if (!pending || index < pending.length) scheduleLifecycleIdle(step);
    };
    // Densely populated select menus invalidate the entire canvas layout.
    // On the flow canvas use the delegated focus, pointer and keyboard handlers
    // to build only the requested menu, even after the graph has gone idle.
    if (container.closest?.(".react-flow")) return;
    scheduleLifecycleFrame(() => scheduleLifecycleFrame(() => scheduleLifecycleIdle(step)));
  };
  // Native range/resize handlers live as long as their prepared controls.
  // Resolve current props/state at the instant of an interaction so a later
  // source generation never leaves those handlers holding an old document.
  const liveState = new Proxy({}, {
    get: (_target, key) => state[key],
    set: (_target, key, value) => { state[key] = value; return true; },
    has: (_target, key) => key in state,
    ownKeys: () => Reflect.ownKeys(state),
    getOwnPropertyDescriptor: (_target, key) => key in state
      ? { configurable: true, enumerable: true, writable: true, value: state[key] } : undefined,
  });
  const liveProps = new Proxy({}, { get: (_target, key) => props?.[key] });
  const releaseListeners = (entries) => {
    for (const [el, event, handler, options] of entries.splice(0)) {
      try { el.removeEventListener(event, handler, options); } catch (_e) {}
    }
  };
  const retainCurrentView = () => {
    container.__hmbPromptRangeDragCleanup?.();
    const editor = container.querySelector?.('.prompt-shot-content');
    if (!editor) return;
    const key = editor.getAttribute('data-shot-editor');
    const prior = preparedViews.get(key);
    if (prior && prior.editor !== editor) releaseListeners(prior.listeners);
    const documentKey = `${state.shot?.channel_uuid || ''}/${key}`;
    preparedViews.set(key, { editor, listeners, documentKey,
      value: state.shot_documents?.[documentKey] });
    listeners = [];
    editor.remove();
    container.__hmbPromptRevealImageRows?.();
  };
  const clearPreparedViews = () => {
    for (const entry of preparedViews.values()) releaseListeners(entry.listeners);
    preparedViews.clear();
  };
  const invalidateChangedPreparedViews = (nextState) => {
    if (Boolean(hasSuperWingsProject(state)) !== Boolean(hasSuperWingsProject(nextState))) {
      clearPreparedViews();
      return;
    }
    const currentUuids = new Set(hmbPromptVerifiedShotCatalog(nextState).map((shot) => shot.shot_uuid));
    for (const [uuid, entry] of preparedViews) {
      if (entry.value !== nextState.shot_documents?.[entry.documentKey]
        || !nextState.multi_shot_enabled || !currentUuids.has(uuid)
        || nextState.shot?.channel_uuid !== entry.documentKey.split('/')[0]) {
        releaseListeners(entry.listeners);
        preparedViews.delete(uuid);
      }
    }
  };
  // Chromium expands content-visibility:auto well beyond the inner scrollbox.
  // During pointer navigation, stage only known-height rows outside that scrollbox.
  // Keyboard/assistive activation and restored editors with focus stay complete.
  const stageImageRows = (editor) => {
    if (state.images.length < HMB_EAGER_PROMPT_IMAGE_LIMIT || container.__hmbPromptLibraryTextFocus
      || container.__hmbPromptLibraryCompositionActive) return;
    const box = editor.querySelector(".image-card .source-scrollbox");
    if (!box || box.querySelector('.image-expanded-left-fields,.image-source-missing,.look-custom-instruction:not(.is-hidden),'
      + '[data-hmb-image-selection-hidden],[data-hmb-image-selection-pending],.custom-fields-panel:not(.is-hidden)')) return;
    const rows = box.querySelectorAll(".source-row.image[data-index]");
    const top = hmbReadStoredSourceScroll(container, "imageSources");
    const height = Math.max(HMB_GROUP_MIN_HEIGHTS.imageSources, parseFloat(box.parentElement.style.flexBasis) || 0,
      Number(state.ui?.group_heights?.imageSources) || HMB_GROUP_START_HEIGHTS.imageSources);
    // One or two bindings fit the 66px Range track. Three need 98px.
    // Include 12px padding and 1px border, without reading the new DOM's layout.
    const offsets = [0];
    for (const row of rows) {
      offsets.push(offsets.at(-1) + (row.querySelector('[data-color-index="2"]') ? 111 : 79));
    }
    // Clamp a position restored from the taller narrow layout, with a buffer
    // for the sticky header and for wheel events arriving on the same frame.
    const start = Math.min(top, Math.max(0, offsets.at(-1) - height));
    const pending = [];
    rows.forEach((row, index) => {
      if (offsets[index + 1] > start - 237 && offsets[index] < start + height + 158) return;
      row.setAttribute("data-hmb-offscreen", "");
      pending.push(row);
    });
    if (!pending.length) return;
    const reveal = () => {
      clearTimeout(timer);
      while (pending.length) pending.pop().removeAttribute("data-hmb-offscreen");
      if (container.__hmbPromptRevealImageRows === reveal) delete container.__hmbPromptRevealImageRows;
    };
    const step = () => {
      if (container.__hmbPromptRevealImageRows !== reveal) return;
      if (!lifecycleCurrent() || !container.contains(box)) return reveal();
      for (let i = 0; i < 16 && pending.length; i++) pending.pop().removeAttribute("data-hmb-offscreen");
      if (!pending.length || !scheduleLifecycleFrame(step)) reveal();
    };
    // A quick switch cancels this timer on detach. Limit each subsequent
    // frame to one batch, including the frame that follows the deadline.
    const timer = setTimeout(() => {
      if (container.__hmbPromptRevealImageRows === reveal && !scheduleLifecycleFrame(step)) reveal();
    }, 95);
    container.__hmbPromptRevealImageRows = reveal;
  };
  const showPreparedView = (pointer = false) => {
    const key = state.shot?.shot_uuid;
    const entry = preparedViews.get(key);
    const section = Array.from(container.querySelectorAll('.prompt-shot-section'))
      .find((node) => node.getAttribute('data-shot-uuid') === key);
    if (!entry || !section) return false;
    retainCurrentView();
    preparedViews.delete(key);
    if (pointer) stageImageRows(entry.editor);
    section.appendChild(entry.editor);
    listeners = entry.listeners;
    // Retained editors keep their DOM, including a hint from the previous Shot.
    syncMediaPreview();
    for (const tab of container.querySelectorAll('[data-prompt-shot]')) {
      const active = tab.getAttribute('data-prompt-shot') === key;
      tab.classList.toggle('active', active);
      const selected = String(active);
      if (tab.getAttribute('aria-expanded') !== selected) tab.setAttribute('aria-expanded', selected);
      if (tab.getAttribute('aria-selected') !== selected) tab.setAttribute('aria-selected', selected);
    }
    container.querySelector('.hmb-dashboard')?.setAttribute('data-shot-number', String(hmbPromptPaletteShotNumber(state)));
    applyShotRunState();
    // Restore the selected page after attachment and before its first paint.
    hmbRestoreSourceScroll(container, true);
    hmbRestoreTextEditingStateDeferred(container);
    warmCurrentSourceOptions();
    return true;
  };
  hmbApplyInitialNodeSizeOnce(container, state);
  const stopFluidSync = hmbInstallFluidLayoutSync(container, () => state);
  const completedCompositions = new WeakMap();
  // Native change/blur may follow a completed input publication much later.
  // Never turn that same value back into a new draft or cancel a pending edit.
  const inputAlreadySent = event => {
    const field = event.currentTarget;
    const unchanged = completedCompositions.get(field) === field.value;
    const receipt = hmbPublishedPromptInputs.get(field);
    if (event.type === "blur") {
      completedCompositions.delete(field);
      hmbPublishedPromptInputs.delete(field);
    }
    if (container.__hmbPromptLibraryCommitPending
      || container.__hmbPromptLibraryDirtyText || container.__hmbPromptLibraryInteractionCommit
      || container.__hmbPromptLibrarySourcePropsApply) return false;
    if (!unchanged && (!receipt || receipt.publicationToken !== container.__hmbPromptLibraryPublicationOwner
      || state.disabled || field.disabled || field.inert || field.readOnly || hmbShouldDeferPromptTextCommit(container)
      || receipt.ui !== state[UI_EDIT_REVISION_KEY] || receipt.source !== state.source_sync_revision
      || receipt.shot !== hmbPromptDocumentKey(state.shot) || receipt.identity !== hmbTextControlIdentity(field)
      || receipt.value !== field.value || receipt.value !== hmbPromptInputValue(state, field))) return false;
    if (event.type === "blur") hmbClearTextEditingState(container);
    return true;
  };
  let discoveryRequested = false;
  let renderRevision = 0;
  let identicalPropsEcho = null;
  let pendingShotNavigation = null;
  const cancelShotNavigation = () => {
    const job = pendingShotNavigation;
    pendingShotNavigation = null;
    if (job) clearTimeout(job.timer);
    return job;
  };
  const hasPendingShotText = () => Boolean(
    container.__hmbPromptLibraryCommitPending
    || container.__hmbPromptLibraryCompositionActive
    || container.__hmbPromptLibraryDirtyText instanceof Map,
  );
  const selectPromptShot = (uuid, pointerTextFocus, pointer = false) => {
    if (uuid === state.shot?.shot_uuid) return;
    const navigationOnly = !hasPendingShotText();
    // Scroll and resize listeners already own these values. Snapshot the
    // mounted Shot just once before activating the requested editor.
    hmbPreserveManualGroupHeights(container, state);
    const memories = container.__hmbPromptShotInteractionStates || new Map();
    memories.set(hmbPromptDocumentKey(state.shot), {
      text: pointerTextFocus || container.__hmbPromptLibraryTextFocus,
      scroll: { ...(container.__hmbPromptLibraryScrollMemory || {}) },
    });
    container.__hmbPromptShotInteractionStates = memories;
    if (!hmbSwitchPromptShot(state, uuid)) return;
    // Reset the outgoing Shot's pencil controls while they are still attached.
    // Neither a cold visit nor reuse of a cached page may inherit its panels.
    expandedEditors.closeAll();
    if (navigationOnly) container.__hmbPromptNavigationOnlyState = state;
    else delete container.__hmbPromptNavigationOnlyState;
    state.ui.shot_editor_expanded = true;
    hmbClearImmediateStateCommit(container);
    hmbReleasePromptCompositionLatch(container);
    hmbClearPromptDirtyText(container);
    hmbRestorePromptShotInteraction(container, state);
    container.__hmbPromptShotSwitchInProgress = true;
    try {
      hmbCommitLocalPromptStructure(container, props, state, remount, () => {
        if (showPreparedView(pointer && navigationOnly)) return;
        remount(null, true, false, { coldShotVisit: true });
        // A first pointer visit benefits from the same offscreen layout
        // budget as a retained Shot. Keep focused and keyboard pages intact.
        if (pointer && navigationOnly) {
          const editor = container.querySelector(".prompt-shot-content");
          if (editor) stageImageRows(editor);
        }
      });
    } finally {
      container.__hmbPromptShotSwitchInProgress = false;
    }
  };
  const flushShotNavigation = () => {
    const job = cancelShotNavigation();
    if (!lifecycleCurrent()) return;
    const mayNavigate = job && !hasPendingShotText();
    // An execution boundary consumes staged sources even without a tab change.
    hmbFlushPromptSourcePropsApply(container);
    if (!mayNavigate || !state.multi_shot_enabled || state.disabled
      || state.shot?.channel_uuid !== job.channel
      || state.image_asset?.shot_catalog_routing?.publisher_instance_uuid !== job.publisher) return;
    const tab = Array.from(container.querySelectorAll("[data-prompt-shot]"))
      .find((button) => button.getAttribute("data-prompt-shot") === job.uuid);
    // A fresh click may open an already-locked Shot in read-only mode.
    // A new lock invalidates an earlier uncommitted navigation request.
    if (tab && !tab.disabled && (job.locked || !tab.hasAttribute("data-render-locked"))) {
      selectPromptShot(job.uuid, job.focus, job.pointer);
    }
  };
  const queueShotNavigation = (uuid, focus, locked, pointer) => {
    if (pendingShotNavigation) {
      pendingShotNavigation.uuid = uuid;
      pendingShotNavigation.locked = locked;
      pendingShotNavigation.pointer = pointer;
      if (focus) pendingShotNavigation.focus = focus;
      return;
    }
    if (uuid === state.shot?.shot_uuid) return;
    const previous = container.__hmbPromptLibraryInteractionCommit;
    if (previous) previous.navigationPaint = false;
    const job = {
      uuid,
      focus,
      locked,
      pointer,
      channel: state.shot?.channel_uuid,
      publisher: state.image_asset?.shot_catalog_routing?.publisher_instance_uuid,
      timer: null,
    };
    pendingShotNavigation = job;
    const run = () => {
      if (pendingShotNavigation === job) flushShotNavigation();
    };
    // Coalesce a burst until the next frame, with a bounded wait when the
    // compositor is busy. Retain the longer grace period for pending text.
    job.timer = setTimeout(run, hasPendingShotText() ? 120 : HMB_PROMPT_NAVIGATION_FRAME_MS);
    scheduleLifecycleFrame(run);
  };
  const remount = (nextState = null, stateIsNormalized = false, replaceEditor = false, {coldShotVisit = false, capturedUiFor = null} = {}) => {
    container.__hmbPromptRevealImageRows?.();
    const ownRenderRevision = ++renderRevision;
    if (nextState && typeof nextState === "object") {
      const normalizedNextState = hmbMergeStoredGroupHeights(container, normalizeState(nextState));
      hmbReconcilePromptSourceIdentities(state, normalizedNextState);
      state = normalizedNextState;
    }
    invalidateChangedPreparedViews(state);
    // The bounded host depends on its outer SDK shell, not on the source rows
    // being patched. Measure it before mutating those rows and consume this
    // snapshot only in this synchronous paint; resize callbacks read afresh.
    const measuredHosts = hmbPromptUsesFluidLayout(container, state) && !container.__hmbPromptInitialLayoutPending
      ? hmbMeasurePromptHostHeights(container) : null;
    hmbClearActivePromptResize(container);
    try { container.__hmbPromptRangeDragCleanup?.(); } catch (_e) {}
    const preserveActiveText = Boolean(
      container.__hmbPromptLibraryCommitPending
      || container.__hmbPromptLibraryCompositionActive
    );
    const activeText = typeof document !== "undefined" ? document.activeElement : null;
    if (preserveActiveText && activeText && container.contains?.(activeText)) {
      hmbRememberPromptDirtyTextControl(container, activeText, state);
    }
    const compositionWasActive = Boolean(container.__hmbPromptLibraryCompositionActive);
    if (!replaceEditor && !container.__hmbPromptShotSwitchInProgress) {
      hmbCaptureTextEditingState(container);
      hmbCapturePromptControlFocus(container);
      if (capturedUiFor !== state) hmbCaptureUiBeforeStateEmit(container, state);
    }
    if (coldShotVisit && state.multi_shot_enabled) retainCurrentView();
    else {
      const editor = container.querySelector?.('.prompt-shot-content');
      const key = editor?.getAttribute('data-shot-editor');
      const prior = preparedViews.get(key);
      if (prior && prior.listeners !== listeners) releaseListeners(prior.listeners);
      preparedViews.delete(key);
      releaseListeners(listeners);
    }
    state = hmbMergeStoredGroupHeights(
      container,
      stateIsNormalized ? state : normalizeState(state),
    );
    const dashboardMounted = Boolean(
      container.querySelector?.(".hmb-dashboard-clip .hmb-dashboard")
      || container.querySelector?.(".hmb-dashboard"),
    );
    // Keep dense source updates on the same selected-value rendering path
    // as a first Shot visit. Reordering rows should not parse every unused
    // menu again. Focus, pointer and keyboard activation fill the exact list.
    const colorMarkup = state.images.length >= HMB_EAGER_PROMPT_TARGET_OPTIONS_LIMIT ? new Map() : null;
    // First visits with 50 images and three bindings otherwise create up to
    // 1,500 video options. Populate each menu on focus, just like Color Pick.
    // A full workflow open or replacement still restores all video options.
    const deferVideos = coldShotVisit && Boolean(colorMarkup) && activeVideoSlotChoices(state).length > 1;
    if (!dashboardMounted || !hmbPatchPromptDashboard(container, render(state, false, colorMarkup, deferVideos), replaceEditor)) {
      hmbReplacePromptDashboardMarkup(container, hmbPromptFullDashboardMarkup(state, colorMarkup));
    }
    if (colorMarkup) {
      const editor = container.querySelector(".layout");
      if (editor) colorMarkupByEditor.set(editor, colorMarkup);
      // A newly opened or replaced workflow must still restore bound menus
      // synchronously, even when idle callbacks are unavailable.
      if (editor && !coldShotVisit && (!dashboardMounted || replaceEditor)) {
        for (const select of editor.querySelectorAll(pendingColorSelector)) {
          if (select.value) fillPendingOptions(select);
        }
      }
    }
    if (
      compositionWasActive
      && (!activeText || !container.contains?.(activeText))
    ) hmbReleasePromptCompositionLatch(container);
    hmbSyncAllSourceRowActivation(container);
    syncMediaPreview();
    applyShotRunState();
    hmbFitGroupHeightsToCenter(container, state, measuredHosts);
    hmbInstallPromptInteractionIsolation(container, listeners, !sharedListenersInstalled);
    hmbInstallSourceScrollPositionLock(container, listeners);
    hmbInstallGroupResizers(container, liveState, liveProps, listeners);
    hmbInstallKeepOutResizers(container, liveState, liveProps, listeners);
    hmbInstallFrameRangeInteractions(container, liveState, liveProps, listeners);
    // A fresh editor has no layout to restore unless its host remembers scroll.
    hmbRestoreSourceScroll(container, !dashboardMounted || Boolean(container.__hmbPromptShotSwitchInProgress));
    hmbRestorePromptControlFocus(container);
    hmbRestoreTextEditingStateDeferred(container);
    if (!sharedListenersInstalled) {
    const activateTargetOptions = (event) => {
      if (event.type === "keydown" || (event.type === "focusin" && !event.target?.closest?.("[data-prompt-shot]"))) {
        container.__hmbPromptRevealImageRows?.();
        if (pendingShotNavigation) pendingShotNavigation.pointer = false;
      }
      // A gesture on the visible editor belongs to that Shot. Do not detach its
      // target in between the pointer/keyboard gesture and the input handler.
      if (pendingShotNavigation && (event.type === "pointerdown" || event.type === "keydown")
        && event.target?.closest?.(".prompt-shot-content")) cancelShotNavigation();
      const select = event.target?.closest?.(pendingOptionSelector);
      if (select && container.contains(select) && !select.disabled && !state.disabled) {
        fillPendingOptions(select);
      }
    };
    for (const event of ["focusin", "pointerdown", "mousedown", "keydown", "click"]) {
      container.addEventListener(event, activateTargetOptions, true);
      listeners.push([container, event, activateTargetOptions, true]);
    }
    const contentChanged = () => {
      cancelShotNavigation();
      delete container.__hmbPromptNavigationOnlyState;
    };
    container.addEventListener('input', contentChanged, true);
    container.addEventListener('change', contentChanged, true);
    listeners.push([container, 'input', contentChanged, true]);
    listeners.push([container, 'change', contentChanged, true]);
    const clearTextFocusOnPointerDown = (event) => {
      if (event?.target?.closest?.("[data-prompt-shot]")) {
        hmbCaptureTextEditingState(container);
        container.__hmbPromptShotPointerFocus = container.__hmbPromptLibraryTextFocus;
        return;
      }
      delete container.__hmbPromptShotPointerFocus;
      hmbRememberPromptTextPointerTarget(container, event);
      if (!hmbIsEditableTextControl(event && event.target)) hmbClearTextEditingState(container);
    };
    container.addEventListener("pointerdown", clearTextFocusOnPointerDown, true);
    listeners.push([container, "pointerdown", clearTextFocusOnPointerDown, true]);
    const clearPendingTextTargetOnFocusIn = (event) => {
      if (!hmbIsEditableTextControl(event && event.target)) return;
      const remembered = container.__hmbPromptLibraryTextFocus;
      if (remembered && hmbTextControlIdentity(event.target) !== remembered.key) {
        hmbClearTextEditingState(container);
      }
      container.__hmbPromptLibraryControlFocus = null;
      try { container.__hmbPromptLibraryPointerTextTarget = null; } catch (_e) {}
    };
    container.addEventListener("focusin", clearPendingTextTargetOnFocusIn);
    listeners.push([container, "focusin", clearPendingTextTargetOnFocusIn]);
    const compositionStart = (event) => {
      if (!hmbIsEditableTextControl(event && event.target)) return;
      completedCompositions.delete(event.target);
      container.__hmbPromptRevealImageRows?.();
      cancelShotNavigation();
      container.__hmbPromptLibraryCompositionActive = true;
      hmbRememberPromptDirtyTextControl(container, event.target, state);
    };
    const compositionEnd = (event) => {
      if (!hmbIsEditableTextControl(event && event.target)) return;
      completedCompositions.set(event.target, event.target.value);
      hmbRememberPromptDirtyTextControl(container, event.target, state);
      hmbReleasePromptCompositionLatch(container);
      hmbScheduleImmediateStateCommit(container, props, state);
    };
    container.addEventListener("compositionstart", compositionStart);
    container.addEventListener("compositionend", compositionEnd);
    listeners.push([container, "compositionstart", compositionStart]);
    listeners.push([container, "compositionend", compositionEnd]);
    if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
      const shotCatalogHandler = (event) => {
        const result = hmbApplyRemoteShotCatalog(state, event?.detail);
        state = result.state || state;
        if (result.changed) hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      window.addEventListener("hmb-shot-routing-catalog-v1", shotCatalogHandler);
      listeners.push([window, "hmb-shot-routing-catalog-v1", shotCatalogHandler]);
      window.addEventListener("hmb-shot-media-selection-preview-v1", receiveMediaPreview);
      listeners.push([window, "hmb-shot-media-selection-preview-v1", receiveMediaPreview]);
      const discover = () => {
        try {
          window.dispatchEvent(new CustomEvent("hmb-shot-routing-discover-v1", {
            detail: { schema: "hmb-shot-routing-discover", version: 1, participant_kind: "prompt" },
          }));
        } catch (_e) {}
      };
      if (!discoveryRequested) {
        discoveryRequested = true;
        scheduleLifecycleMicrotask(discover);
      }
    }
    }
    scheduleLifecycleFrame(() => {
      if (ownRenderRevision !== renderRevision) return;
      hmbApplyStoredGroupHeightsToDom(container, state);
      hmbEnsureOuterNodeFitsGroups(container, state, false, hmbPromptUsesFluidLayout(container, state));
      // A fresh editor already restored explicit offsets before its first
      // paint. Skip the repeat layout read for untouched zero-scroll pages.
      if (dashboardMounted && (!coldShotVisit || hmbInteractedScrollHosts.has(container))) {
        hmbRestoreSourceScroll(container);
      }
      hmbRestorePromptControlFocus(container);
      hmbRestoreTextEditingState(container);
    });

    container.querySelectorAll(".source-label-input").forEach((input) => {
      const row = input.closest(".source-row");
      const kind = row ? row.getAttribute("data-kind") : "";
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const field = input.getAttribute("data-field") || "label";
      const liveHandler = () => {
        const target = kind === "image" ? state.images : state.videos;
        if (target[index]) {
          const wasActive = kind === "video" && field === "label" && isActiveVideo(target[index]);
          target[index][field] = input.value;
          if (field === "label") {
            if (kind === "video") target[index].picker_auto_label = "";
            target[index].present = false;
            target[index].present = kind === "image"
              ? hasImageMeaning(target[index])
              : hasVideoMeaning(target[index]);
            hmbSyncSourceRowActivation(row);
            // The pickers display slot numbers, not the video label. Refresh
            // every image row immediately only when a slot appears/disappears.
            if (kind === "video" && wasActive !== isActiveVideo(target[index])) hmbRefreshImageColorControls(container, state);
            if (kind === "image") refreshImageTargetControls(container, state);
          }
          hmbRememberPromptDirtyTextControl(container, input, state);
          hmbScheduleImmediateStateCommit(container, props, state, {textInput: input});
        }
      };
      const handler = (event) => {
        if (inputAlreadySent(event)) return;
        const target = kind === "image" ? state.images : state.videos;
        if (target[index]) {
          target[index][field] = input.value;
          if (field === "label") {
            if (kind === "video") target[index].picker_auto_label = "";
            target[index].present = Boolean(input.value.trim());
            if (kind === "video") hmbRefreshImageColorControls(container, state);
          }
          hmbRememberPromptDirtyTextControl(container, input, state);
          if (event && event.type === "blur") {
            hmbFinalizePromptTextBlur(container, event, () => {
              hmbCaptureUiBeforeStateEmit(container, state);
              emit(props, state, container);
              hmbRestoreSourceScroll(container);
            });
          } else {
            hmbScheduleImmediateStateCommit(container, props, state);
          }
        }
      };
      input.addEventListener("input", liveHandler);
      input.addEventListener("blur", handler);
      input.addEventListener("change", handler);
      listeners.push([input, "input", liveHandler]);
      listeners.push([input, "blur", handler]);
      listeners.push([input, "change", handler]);
    });

    container.querySelectorAll(".custom-field-input, .custom-inline-input").forEach((input) => {
      const row = input.closest(".source-row");
      const kind = row ? row.getAttribute("data-kind") : "";
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const commit = (emitAfter, event = null) => {
        if (event && inputAlreadySent(event)) return;
        const target = kind === "image" ? state.images : state.videos;
        if (!target[index]) return;
        const arrayField = input.getAttribute("data-custom-array");
        if (arrayField) {
          const customIndex = Number(input.getAttribute("data-custom-index") || 0);
          const maxCount = MAX_COLOR_PICKS;
          const baseCount = normalizeColorPicks(target[index].color_picks).length;
          if (kind === "image" && arrayField === "binding_custom_scopes") {
            normalizeImageBindingFields(target[index], videoSlotCount(state));
            target[index][arrayField] = Array.from(
              { length: target[index].binding_scopes.length },
              () => input.value,
            );
          } else {
            target[index][arrayField] = normalizeParallelTextList(target[index][arrayField], baseCount, maxCount);
            target[index][arrayField][customIndex] = input.value;
          }
        } else {
          target[index][input.getAttribute("data-field")] = input.value;
        }
        hmbRememberPromptDirtyTextControl(container, input, state);
        hmbScheduleImmediateStateCommit(container, props, state);
        if (emitAfter) {
          hmbFinalizePromptTextBlur(container, event, () => {
            hmbCaptureUiBeforeStateEmit(container, state);
            emit(props, state, container);
            hmbRestoreSourceScroll(container);
          });
        }
      };
      const inputHandler = () => commit(false);
      const blurHandler = (event) => commit(true, event);
      const changeHandler = (event) => commit(false, event);
      input.addEventListener("input", inputHandler);
      input.addEventListener("blur", blurHandler);
      input.addEventListener("change", changeHandler);
      listeners.push([input, "input", inputHandler]);
      listeners.push([input, "blur", blurHandler]);
      listeners.push([input, "change", changeHandler]);
    });

    container.querySelectorAll(".source-select").forEach((select) => {
      const row = select.closest(".source-row");
      const kind = row ? row.getAttribute("data-kind") : "";
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const field = select.getAttribute("data-field") || "source_type";
      const handler = () => {
        const target = kind === "image" ? state.images : state.videos;
        if (target[index]) {
          if (kind === "image" && field === "color_picks") {
            const colorIndex = Number(select.getAttribute("data-color-index") || 0);
            normalizeImageBindingFields(target[index]);
            const picks = normalizeColorPicks(target[index].color_picks);
            picks[colorIndex] = select.value;
            target[index].color_picks = normalizeColorPicks(picks);
            normalizeImageBindingFields(target[index], videoSlotCount(state));
          } else if (kind === "image" && field === "binding_scopes") {
            normalizeImageBindingFields(target[index]);
            const bindingCount = target[index].binding_scopes.length;
            const bindingIndex = Math.max(0, Math.min(
              bindingCount - 1,
              Number(select.getAttribute("data-binding-index") || 0),
            ));
            target[index].binding_scopes[bindingIndex] = select.value;
            // Custom text is dormant authored state when another scope is
            // selected. Keep it available if the user returns to Custom.
            if (bindingIndex === 0) target[index].scope = select.value;
          } else if (kind === "image" && field === "binding_video_slots") {
            const count = MAX_VIDEOS;
            normalizeImageBindingFields(target[index], count);
            const bindingIndex = Math.max(0, Math.min(
              target[index].binding_video_slots.length - 1,
              Number(select.getAttribute("data-binding-index") || 0),
            ));
            const previousVideo = target[index].binding_video_slots[bindingIndex];
            const previousColor = clean(target[index].color_picks[bindingIndex]);
            const nextVideo = normalizeMarkerVideo(select.value, MAX_VIDEOS);
            target[index].binding_video_slots[bindingIndex] = nextVideo;
            target[index].marker_video = target[index].binding_video_slots[0];
            if (
              nextVideo !== previousVideo
              && clean(target[index].picker_auto_color) === previousColor
              && normalizeMarkerVideo(target[index].picker_auto_video || 1, MAX_VIDEOS) === previousVideo
            ) {
              target[index].picker_auto_color = "";
              target[index].picker_auto_video = 0;
              target[index].picker_auto_source = "";
            }
          } else {
            target[index][field] = select.value;
            if (kind === "image" && field === "image_main_type") {
              reconcileImageBindingAfterTypeChange(target[index], target);
            }
            if (kind === "image" && field === "image_sub_type") {
              normalizeImageTaxonomy(target[index]);
              normalizeImageBindingFields(target[index], videoSlotCount(state));
            }
            if (kind === "video" && field === "video_main_type") {
              applyVideoRoleDefaultForSourceType(target[index]);
              hmbReleasePickerVideoSlotSuppression(state, target[index].slot || index + 1);
            }
            if (kind === "video" && field === "video_sub_type") {
              normalizeVideoTaxonomy(target[index]);
            }
          }
          if (kind === "image") syncCurrentFrameRangeBinding(target[index]);
          hmbSyncSourceSelectDom(container, state, row, kind, index, field);
          hmbRestoreSourceScroll(container);
          hmbSchedulePromptInteractionCommit(container, props, state);
        }
      };
      select.addEventListener("change", handler);
      listeners.push([select, "change", handler]);
    });

    container.querySelectorAll(".image-surface-checkbox").forEach((checkbox) => {
      const row = checkbox.closest(".source-row.image");
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const handler = () => {
        const item = state.images[index];
        if (!item || checkbox.disabled || state.disabled) return;
        if (!hmbSetImageSurface2D(item, checkbox.checked)) return;
        hmbRefreshImageSurfaceControl(row, item);
        hmbSchedulePromptInteractionCommit(container, props, state);
      };
      checkbox.addEventListener("change", handler);
      listeners.push([checkbox, "change", handler]);
    });

    const managedImageOrder = () => Boolean(state.image_asset?.enabled && state.image_asset.order_managed);
    const displayedImageOrder = () => [...container.querySelectorAll(
      ".image-card [data-hmb-image-selection-uid]:not([data-hmb-image-selection-hidden])",
    )].map(row => row.dataset.hmbImageSelectionUid);
    const requestManagedMove = (order, from, to) => {
      const owner = promptImageOrderOwner(state);
      if (state.disabled || !owner || from === to || !order[from] || !order[to]) return false;
      const detail = {publisher:owner.publisher_instance_uuid, channel:owner.channel_uuid,
        shot:state.shot.shot_uuid, order, source:order[from], target:order[to]};
      const event = new container.ownerDocument.defaultView.CustomEvent("hmb-prompt-image-order-v1",
        {detail, bubbles:true, composed:true, cancelable:true});
      const failed = error => hmbSetPromptPublicationStatus(container,
        "현재 샷의 이미지 순서를 확인하세요.", error);
      if (container.dispatchEvent(event)) {
        // The publisher widget may be outside the mounted editor viewport.
        // Forward the same checked operation to the owning engine node.
        try {
          Promise.resolve(props.onChange(JSON.stringify({schema:"hmb-prompt-image-order-v1", ...detail}))).catch(failed);
        } catch (error) { failed(error); }
      } else if (!detail.applied) {
        failed();
        return false;
      }
      return true;
    };
    if (!sharedListenersInstalled) {
      // Delegation gives a newly selected row the very same ordering controls
      // before and after the verified Shot envelope arrives.
      const orderInteraction = event => {
        const row = event.target.closest?.(".source-row.image:not(.image-add-row)");
        const ownerShot = row?.closest(".prompt-shot-content")?.getAttribute("data-shot-editor");
        if (!row || state.disabled || row.closest("[data-render-locked]")
            || (ownerShot && ownerShot !== state.shot?.shot_uuid)) return;
        const projected = row.hasAttribute("data-hmb-image-selection-pending");
        const managed = managedImageOrder() || projected;
        if (managed && (!promptImageOrderOwner(state) || !row.dataset.hmbImageSelectionUid)) return;
        const handle = event.target.closest("[data-image-drag-handle]");
        const hoverIndex = Number(row.dataset.index);
        const move = direction => {
          if (managed) {
            const order = displayedImageOrder(), from = order.indexOf(row.dataset.hmbImageSelectionUid);
            requestManagedMove(order, from, from + direction);
          } else if (swapImageRowsWithoutReset(state, hoverIndex, hoverIndex + direction)) {
            hmbCommitLocalPromptStructure(container, props, state, remount);
          }
        };
        if (event.type === "click") {
          const button = event.target.closest(".move-image-up,.move-image-down");
          if (button && !button.disabled) move(button.classList.contains("move-image-up") ? -1 : 1);
          return;
        }
        if (event.type === "keydown") {
          if (!handle || handle.draggable !== true || !["ArrowUp","ArrowDown"].includes(event.key)) return;
          event.preventDefault(); event.stopPropagation(); move(event.key === "ArrowUp" ? -1 : 1);
          return;
        }
        if (event.type === "pointerdown") { if (handle) event.stopPropagation(); return; }
        const clearDrag = () => {
          hmbClearImageDragIndicators(container);
          delete container.__hmbPromptImageDragIndex;
          delete container.__hmbPromptImageDragUid;
        };
        if (event.type === "dragend") { clearDrag(); return; }
        if (event.type === "dragstart") {
          if (!handle) return;
          event.stopPropagation();
          const index = managed ? displayedImageOrder().indexOf(row.dataset.hmbImageSelectionUid) : hoverIndex;
          if (!handle.draggable || index < 0) { event.preventDefault(); return; }
          hmbCaptureSourceScroll(container); clearDrag();
          container.__hmbPromptImageDragIndex = index;
          container.__hmbPromptImageDragUid = row.dataset.hmbImageSelectionUid;
          row.classList.add("image-row-dragging");
          container.__hmbPromptImageDragIndicators = {source:row, hover:null, after:false, sourceIndex:index};
          if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", String(index));
          }
          return;
        }
        const from = container.__hmbPromptImageDragIndex;
        if (!Number.isInteger(from) || (managed && !container.__hmbPromptImageDragUid)) return;
        event.preventDefault(); event.stopPropagation();
        const rect = row.getBoundingClientRect(), after = event.clientY >= rect.top + rect.height / 2;
        if (event.type === "dragover") {
          if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
          hmbUpdateImageDragIndicators(container, row, from, after);
          return;
        }
        if (managed) {
          const order = displayedImageOrder(), source = order.indexOf(container.__hmbPromptImageDragUid);
          const to = hmbImageDropTargetIndex(source, order.indexOf(row.dataset.hmbImageSelectionUid), after, order.length);
          clearDrag(); requestManagedMove(order, source, to);
        } else {
          const to = hmbImageDropTargetIndex(from, hoverIndex, after, state.images.length);
          clearDrag();
          if (to >= 0 && moveImageRowWithoutReset(state, from, to)) hmbCommitLocalPromptStructure(container, props, state, remount);
        }
      };
      for (const type of ["click","keydown","pointerdown","dragstart","dragend","dragover","drop"]) {
        container.addEventListener(type, orderInteraction, true);
        listeners.push([container,type,orderInteraction,true]);
      }
    }

    container.querySelectorAll("[data-dismiss-image-link]").forEach(button => {
      const dismiss = () => {
        const notice = state.image_link_notices?.find(item => item.uid === button.dataset.dismissImageLink);
        if (state.disabled || !notice) return;
        const owner = state.image_asset?.enabled && promptImageOrderOwner(state);
        if (!owner) {
          state.image_link_notices = state.image_link_notices.filter(item => item !== notice);
          hmbCommitLocalPromptStructure(container, props, state, remount);
          return;
        }
        // Keep the document's source revision intact. A simultaneous ImageAsset
        // update must not turn this explicit click into an older snapshot.
        const row = button.closest(".image-link-notice");
        const display = row.style.display;
        row.style.display = "none";
        const failed = error => {
          row.style.display = display;
          hmbSetPromptPublicationStatus(container,
            "이전 연결을 지우지 못했습니다.", error);
        };
        const request = {schema:"hmb-prompt-image-link-dismiss-v1", publisher:owner.publisher_instance_uuid,
          channel:owner.channel_uuid, shot:state.shot.shot_uuid, uid:notice.uid, label:notice.label, path:notice.path};
        try {
          Promise.resolve(props.onChange(JSON.stringify(request))).catch(failed);
        } catch (error) { failed(error); }
      };
      button.addEventListener("click", dismiss);
      listeners.push([button, "click", dismiss]);
    });
    container.querySelectorAll(".clear-source").forEach((button) => {
      const row = button.closest(".source-row");
      const kind = row ? row.getAttribute("data-kind") : "";
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const handler = () => {
        if (kind === "video" && hmbPromptVideoRowsLocked(state)) return;
        const target = kind === "image" ? state.images : state.videos;
        if (target[index]) {
          if (kind === "image") {
            if (
              !target[index].asset_source_unavailable && target[index].asset_managed
              && state?.image_asset?.enabled
              && state?.image_asset?.order_managed
            ) return;
            const result = removeImageRowAndPromote(state, index);
            if (!result.changed) return;
            hmbCommitLocalPromptStructure(container, props, state, remount);
            return;
          }
          const isLast = index === target.length - 1;
          const minimum = 1;
          const removedSlot = Number(target[index].slot || index + 1);
          hmbSuppressPickerVideoSlot(state, removedSlot);
          if (isLast && target.length > minimum) {
            target.pop();
          } else {
            const slot = removedSlot;
            target[index] = defaultVideo(slot);
            if (kind === "video" && slot === 1) target[index].manual = true;
          }
          if (kind === "video") {
            state.ui = normalizeUi(state.ui);
            delete state.ui.textarea_heights[hmbTextareaKey("video", removedSlot, "keep_out")];
          }
          hmbCommitLocalPromptStructure(container, props, state, remount);
        }
      };
      button.addEventListener("click", handler);
      listeners.push([button, "click", handler]);
    });


    container.querySelectorAll(".remove-color-pick").forEach((button) => {
      const row = button.closest(".source-row");
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const handler = () => {
        if (!state.images[index]) return;
        normalizeImageBindingFields(state.images[index]);
        const picks = normalizeColorPicks(state.images[index].color_picks);
        const scopes = normalizeBindingScopes(state.images[index].binding_scopes, state.images[index].scope, picks.length);
        const videoSlots = normalizeBindingVideoSlots(
          state.images[index].binding_video_slots,
          state.images[index].marker_video,
          picks.length,
          videoSlotCount(state),
        );
        if (picks.length > 1) {
          const removedColor = clean(picks[picks.length - 1]);
          const removedVideo = videoSlots[videoSlots.length - 1];
          picks.pop();
          scopes.pop();
          videoSlots.pop();
          const customScopes = normalizeParallelTextList(state.images[index].binding_custom_scopes, picks.length + 1, MAX_COLOR_PICKS);
          customScopes.pop();
          state.images[index].color_picks = picks;
          state.images[index].binding_scopes = scopes;
          state.images[index].binding_custom_scopes = customScopes;
          state.images[index].binding_video_slots = videoSlots;
          state.images[index].marker_video = videoSlots[0];
          if (
            clean(state.images[index].picker_auto_color) === removedColor
            && normalizeMarkerVideo(state.images[index].picker_auto_video || 1, MAX_VIDEOS) === removedVideo
          ) {
            state.images[index].picker_auto_color = "";
            state.images[index].picker_auto_video = 0;
            state.images[index].picker_auto_source = "";
          }
          state.images[index].scope = scopes[0] || "";
          syncCurrentFrameRangeBinding(state.images[index]);
          hmbCommitLocalPromptStructure(container, props, state, remount);
        }
      };
      button.addEventListener("click", handler);
      listeners.push([button, "click", handler]);
    });


    container.querySelectorAll(".add-color-pick").forEach((button) => {
      const row = button.closest(".source-row");
      const index = row ? Number(row.getAttribute("data-index")) : -1;
      const handler = () => {
        if (!state.images[index]) return;
        normalizeImageBindingFields(state.images[index]);
        const picks = normalizeColorPicks(state.images[index].color_picks);
        const scopes = normalizeBindingScopes(state.images[index].binding_scopes, state.images[index].scope, picks.length);
        const videoSlots = normalizeBindingVideoSlots(
          state.images[index].binding_video_slots,
          state.images[index].marker_video,
          picks.length,
          videoSlotCount(state),
        );
        if (picks.length < MAX_COLOR_PICKS) {
          picks.push("");
          scopes.push("");
          videoSlots.push(videoSlots[videoSlots.length - 1] || 1);
          const customScopes = normalizeParallelTextList(state.images[index].binding_custom_scopes, picks.length - 1, MAX_COLOR_PICKS);
          customScopes.push("");
          state.images[index].color_picks = picks;
          state.images[index].binding_scopes = scopes;
          state.images[index].binding_custom_scopes = customScopes;
          state.images[index].binding_video_slots = videoSlots;
          state.images[index].marker_video = videoSlots[0];
          state.images[index].scope = scopes[0] || "";
          hmbCommitLocalPromptStructure(container, props, state, remount);
        }
      };
      button.addEventListener("click", handler);
      listeners.push([button, "click", handler]);
    });

    container.querySelectorAll(".add-image-source").forEach((button) => {
      const handler = () => {
        if (!hmbCanAddPromptImageRow(state)) return;
        const next = defaultImage((state.images || []).length + 1);
        next.manual = true;
        state.images.push(next);
        hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      button.addEventListener("click", handler);
      listeners.push([button, "click", handler]);
    });

    if (!sharedListenersInstalled) {
      const handler = (event) => {
        const button = event.target?.closest?.("[data-prompt-shot]");
        if (!button) {
          if (pendingShotNavigation && event.target?.closest?.(".prompt-shot-content")) cancelShotNavigation();
          return;
        }
        if (!state.multi_shot_enabled || !container.contains(button) || state.disabled || button.disabled) return;
        event.preventDefault();
        event.stopPropagation();
        const nextUuid = clean(button.getAttribute("data-prompt-shot"));
        const pointerTextFocus = container.__hmbPromptShotPointerFocus || container.__hmbPromptLibraryTextFocus;
        delete container.__hmbPromptShotPointerFocus;
        if (!hasPendingShotText() && (!container.__hmbPromptLibraryInteractionCommit
          || container.__hmbPromptNavigationOnlyState === state)) {
          queueShotNavigation(nextUuid, pointerTextFocus, button.hasAttribute("data-render-locked"), event.detail > 0);
        } else {
          cancelShotNavigation();
          selectPromptShot(nextUuid, pointerTextFocus);
        }
      };
      container.addEventListener("click", handler, true);
      listeners.push([container, "click", handler, true]);
    }

    const shotSelector = container.querySelector("[data-shot-selector]");
    if (shotSelector && !sharedControls.has(shotSelector)) {
      sharedControls.add(shotSelector);
      const handler = () => {
        const shotUuid = clean(shotSelector.value);
        if (!shotUuid) return;
        const catalog = hmbPromptVerifiedShotCatalog(state);
        const selected = catalog.find((item) => item.shot_uuid === shotUuid);
        if (!selected) return;
        state.shot = selected;
        if (state.manual_rebind?.required) state.manual_rebind.confirmation = {
          channel_uuid:selected.channel_uuid,shot_uuid:selected.shot_uuid};
        hmbCommitLocalPromptStructure(
          container,
          props,
          state,
          remount,
          () => hmbApplyPromptShotFeedback(container, state),
        );
      };
      shotSelector.addEventListener("change", handler);
      listeners.push([shotSelector, "change", handler]);
    }

    container.querySelectorAll(".add-video-source").forEach((button) => {
      const handler = () => {
        if (!hmbCanAddPromptVideoRow(state)) return;
        const next = defaultVideo((state.videos || []).length + 1);
        next.manual = true;
        state.videos.push(next);
        hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      button.addEventListener("click", handler);
      listeners.push([button, "click", handler]);
    });

    container.querySelectorAll("[data-sound-row]").forEach(card => {
      const instance = card.dataset.soundRow;
      const source = state.sound_sources.find(row => row.instance_id === instance);
      if (!source) return;
      const row = {...source, ...state.sound_overlays?.[instance]};
      const toggle = card.querySelector("[data-sound-range-toggle]");
      const toggleRange = () => {
        if (state.disabled) return;
        // Capture inherited or legacy trim before switching it off.
        if (!hmbSetPromptSoundField(state, instance, "ranges", hmbSoundClips(row))) return;
        hmbSetPromptSoundField(state, instance, "range_enabled", toggle.checked);
        hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      toggle.addEventListener("change", toggleRange);
      listeners.push([toggle, "change", toggleRange]);
      const clips = hmbSoundClips(row);
      const ruler = card.querySelector(".ruler");
      const overlapLayer = ruler.querySelector("[data-sound-overlaps]");
      const ko = uiLanguage(state) === "ko";
      const save = (updated, consumeDraft = false) => {
        if (!hmbSetPromptSoundField(state, instance, "ranges", updated)) return;
        if (consumeDraft) hmbSetPromptSoundField(state, instance, "pending_range_speaker_bindings", []);
        hmbSetPromptSoundField(state, instance, "range_enabled", true);
        hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      const rangePrompt = card.querySelector("[data-sound-range-prompt]");
      if (rangePrompt) {
        const editRangePrompt = () => {
          const index = rangePrompt.value;
          rangePrompt.value = "";
          if (index !== "" && !state.disabled && toggle.checked) {
            hmbEditSoundClip(card, rangePrompt, row, Number(index), ko, save);
            card.querySelector('.sound-range-editor textarea[name="prompt"]')?.focus();
          }
        };
        rangePrompt.addEventListener("change", editRangePrompt);
        listeners.push([rangePrompt, "change", editRangePrompt]);
      }
      let dragged = false;
      const choose = event => {
        const overlap = event.target.closest(".sound-clip-overlap");
        if (!overlap || state.disabled || !toggle.checked) return;
        event.stopPropagation();
        hmbChooseOverlappingSoundClip(card, overlap, row, ko, save);
      };
      ruler.addEventListener("click", choose);
      listeners.push([ruler, "click", choose]);
      const beginDrag = event => {
        if (state.disabled || !toggle.checked || event.button !== 0 || !event.isPrimary) return;
        if (event.target.closest(".sound-clip-overlap")) {event.stopPropagation(); return;}
        const button = event.target.closest("[data-sound-clip]");
        const creating = !button;
        if (creating && clips.length >= HMB_SOUND_MAX_NEW_RANGES) return;
        const index = creating ? clips.length : Number(button.dataset.soundClip);
        const original = clips[index];
        const trackBox = ruler.getBoundingClientRect();
        const span = Number(ruler.dataset.span);
        const x = event.clientX;
        const timeAt = pixel => Math.max(0, Math.min(span, Math.round((pixel - trackBox.left) / trackBox.width * span * 100) / 100));
        const anchor = timeAt(x);
        const bounds = button?.getBoundingClientRect();
        const edge = bounds ? Math.min(8, bounds.width / 4) : 0;
        const left = bounds && x - bounds.left <= edge;
        const right = bounds && bounds.right - x <= edge;
        const capture = button || ruler;
        const buttons = Array.from(ruler.querySelectorAll("[data-sound-clip]"));
        let overlapMarkup = hmbSoundOverlapMarkup(hmbSoundTimelineLayout(clips, ko).overlaps, span);
        let preview = null, nextClip = null, previousTime;
        const paint = values => {
          const layout = hmbSoundTimelineLayout(values, ko);
          for (const bar of layout.bars) {
            const element = buttons[bar.index] || preview;
            element.style.left = (100 * bar.start / span) + "%";
            element.style.width = (100 * (bar.end - bar.start) / span) + "%";
            if (element.title !== bar.label) {
              element.title = bar.label;
              element.textContent = bar.label;
            }
          }
          const nextMarkup = hmbSoundOverlapMarkup(layout.overlaps, span);
          if (nextMarkup !== overlapMarkup) {
            overlapLayer.innerHTML = nextMarkup;
            overlapMarkup = nextMarkup;
          }
        };
        container.__hmbPromptRangeDragCleanup?.();
        dragged = false;
        event.stopPropagation();
        capture.setPointerCapture(event.pointerId);
        const move = next => {
          if (next.pointerId !== event.pointerId || (!dragged && Math.abs(next.clientX - x) < 3)) return;
          dragged = true;
          const time = timeAt(next.clientX);
          if (time === previousTime) return;
          previousTime = time;
          if (creating) {
            let start = Math.min(anchor, time), end = Math.max(anchor, time);
            // Stop at an occupied interval when drawing through it.
            for (const existing of clips) {
              const finish = existing.start_seconds + existing.out_seconds - existing.in_seconds;
              if (finish <= anchor) start = Math.max(start, finish);
              if (existing.start_seconds >= anchor) end = Math.min(end, existing.start_seconds);
            }
            const length = Math.min(end - start, row.duration_seconds);
            if (length <= 0) {nextClip = null; preview?.remove(); preview = null; paint(clips); return;}
            const sourceIn = Math.min(start, row.duration_seconds - length);
            nextClip = {start_seconds:start, in_seconds:sourceIn, out_seconds:sourceIn + length};
            if (!preview) {
              preview = document.createElement("span");
              preview.className = "clip";
              ruler.append(preview);
            }
          } else {
            const delta = time - anchor;
            const length = original.out_seconds - original.in_seconds;
            const step = Math.min(.01, length);
            nextClip = {...original};
            if (left) {
              const amount = Math.min(length - step, Math.max(-original.start_seconds, -original.in_seconds, delta));
              nextClip.in_seconds += amount;
              nextClip.start_seconds += amount;
            } else if (right) {
              nextClip.out_seconds = Math.min(row.duration_seconds, Math.max(original.in_seconds + step, original.out_seconds + delta));
            } else nextClip.start_seconds = Math.max(0, Math.min(86400, original.start_seconds + delta));
          }
          const proposed = clips.slice();
          proposed[index] = nextClip;
          paint(proposed);
        };
        const cancelDrag = () => finish();
        const finish = next => {
          if (next && next.pointerId !== event.pointerId) return;
          if (container.__hmbPromptRangeDragCleanup === cancelDrag) delete container.__hmbPromptRangeDragCleanup;
          capture.removeEventListener("pointermove", move);
          capture.removeEventListener("pointerup", finish);
          capture.removeEventListener("lostpointercapture", finish);
          capture.removeEventListener("pointercancel", finish);
          if (!next && capture.hasPointerCapture(event.pointerId)) capture.releasePointerCapture(event.pointerId);
          preview?.remove();
          if (next?.type === "pointerup" && dragged && nextClip) {
            const updated = clips.slice();
            const first = creating && !clips.length;
            const draft = first ? hmbNormalizeSoundSpeakerBindings(row.pending_range_speaker_bindings) : [];
            updated[index] = creating ? {...nextClip, speaker_bindings: draft.length ? draft : [null]} : nextClip;
            save(updated, first);
          } else if (dragged) paint(clips);
        };
        container.__hmbPromptRangeDragCleanup = cancelDrag;
        capture.addEventListener("pointermove", move);
        capture.addEventListener("pointerup", finish);
        capture.addEventListener("pointercancel", finish);
        capture.addEventListener("lostpointercapture", finish);
      };
      ruler.addEventListener("pointerdown", beginDrag);
      listeners.push([ruler, "pointerdown", beginDrag]);
      ruler.querySelectorAll("[data-sound-clip]").forEach(button => {
        const edit = () => {
          if (state.disabled || dragged) { dragged = false; return; }
          hmbEditSoundClip(card, button, row, Number(button.dataset.soundClip), uiLanguage(state) === "ko", save);
        };
        const keyboardActivate = event => { if (event.detail === 0) edit(); };
        button.addEventListener("dblclick", edit);
        button.addEventListener("click", keyboardActivate);
        listeners.push([button, "dblclick", edit], [button, "click", keyboardActivate]);
      });
    });

    container.querySelectorAll("[data-sound-field]").forEach((field) => {
      const instance = field.getAttribute("data-sound-instance") || "";
      const key = field.getAttribute("data-sound-field");
      const editorKey = field.dataset.promptSoundEditor;
      const discrete = field.type === "checkbox" || field.tagName === "SELECT";
      const apply = () => {
        if (state.disabled || field.disabled || field.inert) return false;
        if (editorKey && field.value === hmbAuthoredSoundPrompt(state, instance)) return false;
        if (!hmbSetPromptSoundField(state, instance, key, field.type === "checkbox" ? field.checked : field.value)) return false;
        if (key === "role") {
          const track = state.sound_sources.find(row => row.instance_id === instance);
          field.closest("[data-sound-row]").querySelector("[data-sound-lipsync]").checked = hmbSoundLipsyncActive(track);
        }
        if (editorKey) expandedEditors.syncInput(editorKey, field.value);
        hmbRememberPromptDirtyTextControl(container, field, state);
        return true;
      };
      const inputHandler = () => {
        if (!apply()) return;
        hmbScheduleImmediateStateCommit(container, props, state, editorKey ? {textInput: field} : null);
      };
      const blurHandler = event => {
        if (inputAlreadySent(event)) return;
        if (editorKey ? state.disabled || field.disabled || field.inert : !apply()) return;
        hmbFinalizePromptTextBlur(container, event, () => {
          hmbCaptureUiBeforeStateEmit(container, state);
          emit(props, state, container);
          hmbRestoreSourceScroll(container);
        });
      };
      field.addEventListener(discrete ? "change" : "input", inputHandler);
      listeners.push([field, discrete ? "change" : "input", inputHandler]);
      if (!discrete) { field.addEventListener("blur", blurHandler); listeners.push([field, "blur", blurHandler]); }
    });

    container.querySelectorAll("[data-sound-output]").forEach((field) => {
      const handler = () => {
        if (state.disabled || field.disabled) return;
        const row = field.closest("[data-sound-row]");
        const instance = row.getAttribute("data-sound-row");
        const generator = row.querySelector('[data-sound-output="reference"]');
        const colorLut = row.querySelector('[data-sound-output="mix"]');
        if (!generator.checked && !colorLut.checked) { field.checked = true; return; }
        const purpose = generator.checked ? (colorLut.checked ? "both" : "reference") : "mix";
        if (!hmbSetPromptSoundField(state, instance, "purpose", purpose)) return;
        hmbSetPromptSoundField(state, instance, "audio_sub_type", "Apply");
        generator.disabled = purpose === "reference";
        colorLut.disabled = purpose === "mix";
        let audioIndex = 0, mixIndex = 0;
        state.sound_sources = state.sound_sources.map(source => {
          const enabled = hmbPromptAudioSubtype(source) === "Apply";
          const audio = !enabled ? "" : source.purpose === "mix" ? `@mix${++mixIndex}` : `@audio${++audioIndex}`;
          return { ...source, enabled, audio };
        });
        const displayed = new Map(state.sound_sources.map(source => [source.instance_id, source]));
        for (const current of container.querySelectorAll("[data-sound-row]")) {
          const track = displayed.get(current.getAttribute("data-sound-row"));
          current.querySelector("[data-sound-token]").textContent = track?.audio || "OFF";
          current.querySelector("[data-sound-lipsync]").checked = Boolean(track && hmbSoundLipsyncActive(track));
        }
        hmbSchedulePromptInteractionCommit(container, props, state);
      };
      field.addEventListener("change", handler);
      listeners.push([field, "change", handler]);
    });

    container.querySelectorAll("[data-sound-speaker],[data-sound-speaker-action]").forEach(field => {
      const action = field.dataset.soundSpeakerAction;
      const control = field.dataset.soundSpeaker;
      const instance = field.dataset.soundInstance;
      const targetIndex = Number(field.dataset.soundTargetIndex);
      const rangeIndex = field.hasAttribute("data-sound-range-index") ? Number(field.dataset.soundRangeIndex) : null;
      const draft = Boolean(field.closest("[data-sound-range-draft]"));
      const handler = () => {
        if (state.disabled || field.disabled) return;
        const sourceTrack = state.sound_sources.find(row => row.instance_id === instance);
        if (!sourceTrack) return;
        const track = {...sourceTrack, ...state.sound_overlays?.[instance]};
        const clips = hmbSoundClips(track);
        const clip = rangeIndex === null ? undefined : clips[rangeIndex];
        if (hmbSoundRangeEnabled(track) !== (rangeIndex !== null)
            || (rangeIndex !== null && (draft ? clips.length || rangeIndex !== 0 : !clip))) return;
        const sources = state.speaker_sources;
        const limit = hmbSoundSpeakerTargetLimit(sources);
        const targets = hmbSoundSpeakerScopeTargets(
          draft ? hmbNormalizeSoundSpeakerBindings(track.pending_range_speaker_bindings)
            : hmbSoundSpeakerBindingsForScope(track, clip), limit);
        if (!targets.length) targets.push(null);
        if (!Number.isInteger(targetIndex) || targetIndex < 0 || targetIndex >= targets.length) return;
        if (action === "add") {
          if (targets.length >= limit) return;
          targets.push(null);
        } else if (action === "remove") {
          if (targetIndex === 0) return;
          targets.splice(targetIndex, 1);
        } else {
          const previous = targets[targetIndex];
          const previousKey = hmbSoundSpeakerSourceKey(previous);
          const key = control === "source" ? field.value : previousKey;
          const source = sources.find(row => hmbSoundSpeakerSourceKey(row) === key);
          const used = hmbSoundSpeakerUsedBindings(targets, targetIndex);
          const restore = () => {
            field.value = control === "source"
              ? (previous && !sources.some(row => hmbSoundSpeakerSourceKey(row) === previousKey) ? "unavailable" : previousKey)
              : previous?.color || "";
          };
          let binding = null;
          if (key) {
            if (!source || (control === "color" && (!source.is_mask || !source.colors.length))) {
              restore();
              return;
            }
            if (control === "source" && key !== previousKey && hmbSoundSpeakerSourceTaken(source, used)) {
              restore();
              return;
            }
            const color = control === "color" ? field.value : key === previousKey ? previous?.color || "" : "";
            if (color && !source.colors.includes(color)) {
              restore();
              return;
            }
            binding = {kind: source.kind, source_id: source.source_id, color};
          }
          if (binding && used.has(hmbSoundSpeakerBindingKey(binding))) {
            restore();
            return;
          }
          targets[targetIndex] = binding;
        }
        if (clip) clips[rangeIndex] = {...clip, speaker_bindings: targets};
        const targetField = draft ? "pending_range_speaker_bindings" : clip ? "ranges" : "speaker_bindings";
        if (!hmbSetPromptSoundField(state, instance, targetField, clip ? clips : targets)) return;
        hmbCommitLocalPromptStructure(container, props, state, remount);
      };
      const event = action ? "click" : "change";
      field.addEventListener(event, handler);
      listeners.push([field, event, handler]);
    });

    container.querySelectorAll("[data-text-key]").forEach((field) => {
      const key = field.getAttribute("data-text-key");
      const sourceLabel = field.closest(".text-field")?.querySelector("[data-prompt-field-source]");
      const inputHandler = () => {
        state.text[key] = field.value;
        if (sourceLabel) {
          const label = fieldSourceLabel(state, key, field.value);
          if (sourceLabel.textContent !== label) sourceLabel.textContent = label;
        }
        expandedEditors.syncInput(key, field.value);
        hmbRememberPromptDirtyTextControl(container, field, state);
        hmbScheduleImmediateStateCommit(container, props, state, {textInput: field});
      };
      const blurHandler = (event) => {
        if (inputAlreadySent(event)) return;
        state.text[key] = field.value;
        hmbRememberPromptDirtyTextControl(container, field, state);
        hmbFinalizePromptTextBlur(container, event, () => {
          hmbCaptureUiBeforeStateEmit(container, state);
          emit(props, state, container);
          hmbRestoreSourceScroll(container);
        });
      };
      field.addEventListener("input", inputHandler);
      field.addEventListener("blur", blurHandler);
      listeners.push([field, "input", inputHandler]);
      listeners.push([field, "blur", blurHandler]);
    });
    // Dashboard controls and global guards belong to the widget lifecycle;
    // source controls belong to their cached page. Neither is re-registered
    // by a plain page selection.
    const pageListeners = [];
    for (let index = sharedListeners.length - 1; index >= 0; index--) {
      const [element, event, handler, options] = sharedListeners[index];
      if (element === container || element === globalThis.window || container.contains(element)) continue;
      try { element.removeEventListener(event, handler, options); } catch (_e) {}
      sharedListeners.splice(index, 1);
    }
    for (const binding of listeners) {
      const element = binding[0];
      if (element === container || element === globalThis.window
        || element?.closest?.('.topbar,.prompt-shot-row')) sharedListeners.push(binding);
      else {
        const [, event, handler, options] = binding;
        const owner = element?.closest?.('.prompt-shot-content')?.getAttribute('data-shot-editor');
        if ('value' in element && !controlValues.has(element)) controlValues.set(element, {
          value: element.value, checked: element.checked,
        });
        const guarded = function (eventValue) {
          if (!container.contains(element) || (owner && owner !== state.shot?.shot_uuid)
              || element.closest?.('.prompt-shot-content[data-render-locked]')) {
            const previous = controlValues.get(element);
            if (previous) {
              element.value = previous.value;
              if ('checked' in element) element.checked = previous.checked;
            }
            return;
          }
          try { return handler.call(this, eventValue); }
          finally {
            if ('value' in element) controlValues.set(element, {value: element.value, checked: element.checked});
          }
        };
        element.removeEventListener(event, handler, options);
        element.addEventListener(event, guarded, options);
        pageListeners.push([element, event, guarded, options]);
      }
    }
    listeners = pageListeners;
    sharedListenersInstalled = true;
    warmCurrentSourceOptions();
    // A first visit records its checkpoint in the owning structural commit.
    if (!coldShotVisit) {
      try { container.__hmbPromptLastPaintedValue = JSON.stringify(state); } catch (_e) {}
    }
    return state;
  };
  // Never cycle through other Shots in the live editor during startup or a
  // host update. selectPromptShot builds each page on first use and retains it.
  // parseValue already normalized the initial document. Reuse it, including
  // the host's disabled flag, without capturing empty controls on first mount.
  remount(null, true, false, { capturedUiFor: state });
  const refreshEchoDisabled = (nextProps) => {
    const disabled = Boolean(nextProps?.disabled);
    const changed = state.disabled !== disabled;
    state.disabled = disabled;
    hmbRememberPromptRevisionState(container, state, disabled, false);
    if (changed) {
      hmbApplyPromptDisabledFeedback(container, disabled);
      expandedEditors.refresh();
    }
  };
  const applyPropsNow = (nextProps = {}) => {
    const hadPendingAuthoredEdit = hmbPromptHasPendingAuthoredEdit(container);
    // The editor may reattach its writer with the same saved value while the
    // widget still holds unpublished text. This specific replay restores the
    // transport, even though revision arbitration would discard its old text.
    if (typeof props?.onChange !== "function" && typeof nextProps.onChange === "function"
      && !nextProps.disabled && !props?.disabled && typeof nextProps.value === "string"
      && nextProps.value === props?.value && container.__hmbPromptLibraryDirtyText?.size) {
      props = nextProps;
      hmbScheduleImmediateStateCommit(container, props, state);
      return;
    }
    const navigationEcho = container.__hmbPromptNavigationEcho;
    if (navigationEcho && nextProps.value === navigationEcho.value
      && state === navigationEcho.state
      && state[UI_EDIT_REVISION_KEY] === navigationEcho.uiRevision
      && state.source_sync_revision === navigationEcho.sourceRevision
      && !container.__hmbPromptLibraryCommitPending
      && !container.__hmbPromptLibraryCompositionActive
      && !(container.__hmbPromptLibraryDirtyText instanceof Map)
      && !container.__hmbPromptLibraryInteractionCommit
      && !container.__hmbPromptLibrarySourcePropsApply
      && !container.__hmbPromptPendingRevisionMerge) {
      // Exact bytes generated by this current prepared-page selection are an
      // acknowledgement, not a source payload requiring normalization.
      props = nextProps;
      refreshEchoDisabled(nextProps);
      return;
    }
    const parsedIncoming = {};
    if (hmbConsumePendingPromptStateEcho(container, nextProps || {}, state, parsedIncoming)) {
      // Do not replace the live callbacks/state with an older retained-mode
      // payload. Exact current echoes may refresh host callbacks, while stale
      // lower-revision echoes are acknowledgements only.
      if (!container.__hmbPromptLastConsumedEchoWasStale) {
        props = nextProps || {};
      } else {
        props = { ...props, disabled: Boolean(nextProps?.disabled) };
      }
      refreshEchoDisabled(nextProps);
      return;
    }
    const revisionMergedState = hmbTakePromptRevisionMerge(container);
    delete container.__hmbPromptNavigationOnlyState;
    delete container.__hmbPromptNavigationEcho;
    const shouldRepublishRevisionMerge = Boolean(revisionMergedState && container.__hmbPromptPendingRevisionMergeNeedsPublication);
    delete container.__hmbPromptPendingRevisionMergeNeedsPublication;
    hmbInvalidatePromptPublication(container);
    if (container.__hmbPromptLibraryCommitIsReconciliation) hmbClearImmediateStateCommit(container);
    const publisherChanged = hmbPromptPublisherChanged(state.image_asset.shot_catalog_routing,
      parsedIncoming.state?.image_asset?.shot_catalog_routing);
    if (publisherChanged) {
      cancelShotNavigation();
      expandedEditors.closeAll();
      // Finish any draft through its original callback before adopting the
      // replacement workflow. Never archive that draft in the incoming file.
      hmbReleasePromptCompositionLatch(container);
      hmbFlushPromptInteractionCommit(container);
      hmbFlushImmediateStateCommit(container, props, state);
      // A rejected flush belongs to the departing workflow. Its pending
      // draft, async completion and retry cannot use the replacement writer.
      hmbInvalidatePromptPublication(container);
      hmbClearImmediateStateCommit(container);
      hmbClearPendingPromptStateEchoes(container);
      delete container.__hmbPromptLibraryLastPublishError;
      hmbSetPromptPublicationStatus(container);
      hmbClearPromptDirtyText(container);
      hmbClearTextEditingState(container);
      container.__hmbPromptLibraryControlFocus = null;
      delete container.__hmbPromptShotPointerFocus;
      delete container.__hmbPromptShotInteractionStates;
      clearPreparedViews();
      delete container.__hmbPromptLatestLocalUiEditRevision;
      // A reopened workflow may keep the same channel and Shot IDs while
      // starting a new status clock. Only adopt it with the accepted document.
      shotRunOptions = pendingShotRun && !hmbPromptPublisherChanged(
        pendingShotRun.routing, parsedIncoming.state.image_asset.shot_catalog_routing,
      ) ? pendingShotRun.options : nextProps.ui_options || {};
      pendingShotRun = null;
    }
    const hadUncommittedText = Boolean(
      container.__hmbPromptLibraryCommitPending
      || container.__hmbPromptLibraryCompositionActive
      || container.__hmbPromptLibraryDirtyText instanceof Map
    );
    if (hadUncommittedText) {
      const activeText = typeof document !== "undefined" ? document.activeElement : null;
      if (activeText && container.contains?.(activeText)) {
        hmbRememberPromptDirtyTextControl(container, activeText, state);
      }
    }
    const dirtyText = hmbPromptDirtyTextEntries(container);
    // Retain composition while the editing control survives the source update.
    // remount releases the latch if it removes that control.
    if (hadUncommittedText) hmbClearImmediateStateCommit(container);
    let nextState = hmbMergeStoredGroupHeights(
      container,
      revisionMergedState || parsedIncoming.state || parseValue(nextProps?.value),
    );
    if (dirtyText.length) {
      nextState = hmbMergePromptDirtyTextState(nextState, dirtyText);
    }
    nextState.disabled = Boolean(nextProps?.disabled);
    nextState.ui = nextState.ui && typeof nextState.ui === "object" ? nextState.ui : defaultUi();
    if (!publisherChanged) hmbReconcilePromptSourceIdentities(state, nextState);
    // parseValue, revision merging, and dirty-text merging each return a
    // canonical state; the two UI helpers above only adjust normalized UI
    // heights and non-serializable row identities. Reuse that state for both
    // equality and Shot-region classification.
    const normalizedCurrentState = normalizeState(state);
    const normalizedNextState = nextState;
    const disabledChanged = Boolean(state.disabled) !== Boolean(nextState.disabled);
    props = nextProps || {};
    if (!disabledChanged && hmbPromptCanonicalStatesEqual(normalizedCurrentState, normalizedNextState)) {
      if (dirtyText.length || shouldRepublishRevisionMerge) {
        hmbScheduleImmediateStateCommit(container, props, state,
          {reconcileOnly: !hadPendingAuthoredEdit && !dirtyText.length});
      } else if (typeof nextProps?.value === "string") {
        // Repeated retained-mode status echoes are identical bytes. Cache only
        // after canonical equality; revisions and pending edits guard reuse.
        identicalPropsEcho = {value:nextProps.value,disabled:state.disabled,renderRevision,
          uiRevision:state[UI_EDIT_REVISION_KEY],sourceRevision:state.source_sync_revision};
      }
      return;
    }
    const shotRegionOnly = Boolean(
      !publisherChanged && !disabledChanged
      && Boolean(superWingsFieldHelpApplies(state)) === Boolean(superWingsFieldHelpApplies(nextState))
      && (!state.multi_shot_enabled || hmbPromptDocumentKey(state.shot) === hmbPromptDocumentKey(nextState.shot))
      && hmbPromptNonShotNormalizedFingerprint(normalizedCurrentState)
        === hmbPromptNonShotNormalizedFingerprint(normalizedNextState)
    );
    // Only authoritative document/content changes invalidate their prepared
    // controls. A metadata rename or an acknowledgement keeps all five pages.
    invalidateChangedPreparedViews(normalizedNextState);
    HMB_PROMPT_PREPARED_DOCUMENTS.delete(state);
    state = normalizedNextState;
    state.disabled = Boolean(nextProps?.disabled);
    const pendingInteraction = container.__hmbPromptLibraryInteractionCommit;
    if (pendingInteraction && !pendingInteraction.cancelled) {
      if (revisionMergedState) {
        // A newer source catalog crossed the paint-first local edit. Publish
        // the already-merged object, never the pre-merge snapshot.
        pendingInteraction.state = state;
        pendingInteraction.props = props;
      } else {
        // A genuinely newer UI authority supersedes the queued local draft.
        hmbClearPromptInteractionCommit(container);
      }
    }
    try {
      container.__hmbPromptLatestLocalStateValue = JSON.stringify(state);
    } catch (_error) {}
    hmbRememberPromptRevisionState(container, state, state.disabled, false);
    if (shotRegionOnly) {
      hmbApplyPromptShotFeedback(container, state);
      hmbApplyPromptDisabledFeedback(container, state.disabled);
      applyShotRunState();
      try { container.__hmbPromptLastPaintedValue = JSON.stringify(state); } catch (_e) {}
    } else {
      remount(null, !hadUncommittedText, publisherChanged);
    }
    if (dirtyText.length || shouldRepublishRevisionMerge) {
      hmbScheduleImmediateStateCommit(container, props, state,
        {reconcileOnly: !hadPendingAuthoredEdit && !dirtyText.length});
    }
  };
  const acceptsStatusPermission = (status, routing) => {
    const current = state.image_asset.shot_catalog_routing;
    return !!(current?.channel_uuid && current.publisher_instance_uuid
      && current.channel_uuid === routing?.channel_uuid
      && current.publisher_instance_uuid === routing.publisher_instance_uuid
      && current.generation > 0 && current.generation === routing.generation
      && current.metadata_sha256 && current.metadata_sha256 === routing.metadata_sha256
      && status.options.shot_status_revision >= (shotRunOptions.shot_status_revision || 0));
  };
  const applyProps = (nextProps = {}) => {
    const status = readPromptShotStatus(nextProps.value);
    const nextOptions = status?.options || nextProps.ui_options || {};
    const routing = hmbPromptPropsRouting(nextProps.value);
    const currentRouting = state.image_asset.shot_catalog_routing;
    if (status && currentRouting?.channel_uuid && currentRouting.publisher_instance_uuid
        && (!(routing?.channel_uuid && routing.publisher_instance_uuid)
          || hmbPromptShotCatalogRoutingIsStale(currentRouting, routing))) return;
    if (container.__hmbPromptPreviousPublisher && routing?.channel_uuid && routing.publisher_instance_uuid
      && !hmbPromptPublisherChanged(container.__hmbPromptPreviousPublisher, routing)) return;
    if (hmbPromptPublisherChanged(currentRouting, routing)) {
      // A status packet cannot introduce a publisher. It may advance a
      // replacement already queued for paint, but must not touch the live one.
      const queued = pendingShotRun && !hmbPromptPublisherChanged(pendingShotRun.routing, routing);
      if ((!status || queued) && (!queued ||
        (nextOptions.shot_status_revision || 0) >= (pendingShotRun.options.shot_status_revision || 0))) {
        pendingShotRun = {routing, options: nextOptions};
      }
    } else if ((nextOptions.shot_status_revision || 0) >= (shotRunOptions.shot_status_revision || 0)) {
      const previousOptions = shotRunOptions;
      const statusChanged = hmbPromptShotStatusChanged(previousOptions, nextOptions);
      shotRunOptions = nextOptions;
      // Host replays frequently allocate fresh arrays with the same lock and
      // completion state. Retain the newer watermark without touching controls.
      if (statusChanged) applyShotRunState(status ? previousOptions : null);
      // The first enabled update after loading can be a status packet alone.
      // Keep the live document and writer, and leave render locks on their own Shot.
      if (status && typeof nextProps.disabled === "boolean" && acceptsStatusPermission(status, routing)
          && (state.disabled !== nextProps.disabled || props.disabled !== nextProps.disabled)) {
        props = {...props, disabled: nextProps.disabled};
        refreshEchoDisabled(nextProps);
      }
    }
    if (status) return;
    const value = nextProps.value;
    if (["hmb-prompt-image-order-v1", "hmb-prompt-image-link-dismiss-v1"].some(schema =>
      value?.schema === schema || (typeof value === "string" && value.startsWith(`{"schema":"${schema}",`)))) return;
    const nextSources = nextProps.ui_options?.media_preview_sources;
    if (directSources?.image_asset !== nextSources?.image_asset || directSources?.picker !== nextSources?.picker) {
      directSources = nextSources;
      syncMediaPreview();
    }
    if (identicalPropsEcho && typeof nextProps.value === "string"
      && nextProps.value === identicalPropsEcho.value
      && Boolean(nextProps.disabled) === identicalPropsEcho.disabled
      && renderRevision === identicalPropsEcho.renderRevision
      && state[UI_EDIT_REVISION_KEY] === identicalPropsEcho.uiRevision
      && state.source_sync_revision === identicalPropsEcho.sourceRevision
      && !container.__hmbPromptLibraryCommitPending
      && !container.__hmbPromptLibraryCompositionActive
      && !(container.__hmbPromptLibraryDirtyText instanceof Map)
      && !container.__hmbPromptLibraryInteractionCommit
      && !container.__hmbPromptLibrarySourcePropsApply
      && !container.__hmbPromptPendingRevisionMerge
      && !(container.__hmbPromptPendingLocalValues?.length)) {
      props = nextProps;
      return;
    }
    identicalPropsEcho = null;
    if (hmbShouldDeferPromptSourceProps(container, nextProps, state)) {
      // A passive acknowledgement may still be waiting on its 260 ms timer.
      // Once a newer catalog owns the next paint, publishing the old rows
      // can rewind the host and make the next deselection appear stale.
      if (container.__hmbPromptLibraryCommitIsReconciliation
        && !hmbPromptShotCatalogRoutingIsStale(container.__hmbPromptCurrentShotCatalogRouting,
          hmbPromptPropsRouting(nextProps.value))) {
        hmbClearImmediateStateCommit(container);
      }
      hmbSchedulePromptSourcePropsApply(container, nextProps, applyPropsNow);
      return;
    }
    if (!hmbPreparePromptDirectPropsApply(container, nextProps, applyPropsNow)) applyPropsNow(nextProps);
  };
  applyProps.rejectStatusUnlock = next => {
    const status = readPromptShotStatus(next?.value);
    return !!status && (next.disabled !== false
      || !acceptsStatusPermission(status, hmbPromptPropsRouting(next.value)));
  };
  container.__hmbPromptLibraryApplyProps = applyProps;
  const stopExternalCommitBoundary = hmbInstallPromptExternalCommitBoundary(
    container, () => ({ props, state }), (event) => {
      if (!pendingShotNavigation && !container.__hmbPromptLibrarySourcePropsApply) return;
      // These controls only select a Shot in their own widget. Keep Prompt's
      // queued paint batched while clicking through the Shot tabs in a flow.
      // Unknown controls and execution shortcuts still drain before the host.
      if (event.type === "click" && event.target?.closest?.(
        "button[data-prompt-shot],button[data-picker-shot-activate],button[data-compact-shot-tab],"
        + "button.hs-shot-head[data-shot],button.agent-shot-tab[data-agent-shot],button[data-finish-shot]",
      )) return;
      flushShotNavigation();
    },
  );
  const cleanup = () => {
    hmbAnnouncePromptNativeHeader(container, "retire");
    cancelShotNavigation();
    container.__hmbPromptRevealImageRows?.();
    disposeLifecycle();
    expandedEditors.cleanup();
    delete container.__hmbSyncMediaPreview;
    for (const preview of pendingMedia.values()) clearTimeout(preview.timer);
    pendingMedia.clear();
    container.removeEventListener?.("hmb-color-lut-header-state", nativeHeaderState);
    delete container.__hmbPromptShotPointerFocus;
    delete container.__hmbPromptShotInteractionStates;
    delete container.__hmbPromptScrollRestore;
    delete container.__hmbPromptNavigationOnlyState;
    delete container.__hmbPromptNavigationEcho;
    stopExternalCommitBoundary();
    hmbInvalidatePromptPublication(container);
    try { hmbClearActivePromptResize(container); } catch (_e) {}
    // A real library unload must never publish an in-progress draft. Publishing
    // from cleanup can synchronously re-enter a disposed widget and is the
    // delete/reload freeze that this cancellation path prevents.
    try { hmbClearImmediateStateCommit(container); } catch (_e) {}
    try { hmbClearPromptInteractionCommit(container); } catch (_e) {}
    try { hmbClearPromptSourcePropsApply(container); } catch (_e) {}
    hmbInvalidatePromptPublication(container);
    try { hmbClearPendingPromptStateEchoes(container); } catch (_e) {}
    try { hmbClearPromptDirtyText(container); } catch (_e) {}
    try { container.__hmbPromptLibraryPointerTextTarget = null; } catch (_e) {}
    try { hmbReleasePromptCompositionLatch(container); } catch (_e) {}
    try {
      if (container.__hmbPromptHostResizeTimer) {
        clearTimeout(container.__hmbPromptHostResizeTimer);
      }
      container.__hmbPromptHostResizeTimer = null;
    } catch (_e) {}
    try { container.__hmbPromptRangeDragCleanup?.(); } catch (_e) {}
    try { hmbClearScheduledFrameTrackPreview(container); } catch (_e) {}
    try { stopFluidSync && stopFluidSync(); } catch (_e) {}
    releaseListeners(listeners);
    clearPreparedViews();
    releaseListeners(sharedListeners);
    HMB_PROMPT_PREPARED_DOCUMENTS.delete(state);
    delete container.__hmbPromptReconciledPublications;
    delete container.__hmbPromptPendingRevisionMergeNeedsPublication;
    if (container.__hmbPromptLibraryApplyProps === applyProps) {
      delete container.__hmbPromptLibraryApplyProps;
    }
    if (container.__hmbPromptLibraryCleanup === cleanup) {
      delete container.__hmbPromptLibraryCleanup;
    }
    if (container.__hmbPromptLibraryLifecycle === lifecycle) {
      delete container.__hmbPromptLibraryLifecycle;
    }
    if (container.__hmbPromptLibraryScheduleFrame === scheduleLifecycleFrame) {
      delete container.__hmbPromptLibraryScheduleFrame;
    }
    try {
      delete container.__hmbPromptCurrentUiEditRevision;
      delete container.__hmbPromptLatestLocalUiEditRevision;
      delete container.__hmbPromptCurrentSourceSyncRevision;
      delete container.__hmbPromptCurrentDisabled;
      delete container.__hmbPromptCurrentShotCatalogRouting;
      delete container.__hmbPromptPreviousPublisher;
      delete container.__hmbPromptLastPaintedValue;
      delete container.__hmbPromptLatestLocalStateValue;
      HMB_PROMPT_SNAPSHOT_COMPARISONS.delete(container);
      delete container.__hmbPromptPendingRevisionMerge;
      delete container.__hmbPromptLastConsumedEchoWasStale;
      delete container.__hmbPromptLibraryInteractionCommit;
      delete container.__hmbPromptLibrarySourcePropsApply;
      delete container.__hmbFrameRangePreviewJob;
    } catch (_e) {}
    container.removeAttribute?.("data-hmb-node-delete-protected");
    container.removeAttribute?.("data-hmb-color-lut-widget");
    container.removeAttribute?.("data-hmb-native-node-type");
    delete container.__hmbPromptNativeHeaderActive;
    container.classList?.toggle("nodrag", Boolean(hadContainerNoDrag));
    container.innerHTML = "";
  };
  container.__hmbPromptLibraryCleanup = cleanup;
  hmbAnnouncePromptNativeHeader(container, "ready");
  return {
    cleanup: container.__hmbPromptLibraryCleanupProxy,
    update(nextProps) {
      applyProps(nextProps || {});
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

const HMB_PROMPT_HOST_HANDLES = new WeakMap();
function hmbNativeStockSafetyImplementation(container, props) {
  // The native adapter restores controls before calling the widget. Reject an
  // unrelated status-only unlock before that can release the textarea or writer.
  const previous = HMB_PROMPT_HOST_HANDLES.get(container);
  if (previous?.reject(props)) return previous;
  const handle = hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "prompt", allowControl: hmbPromptNativeHeaderTarget });
  if (!container || !handle?.update) return handle;
  if (previous?.handle === handle) return previous;
  const guarded = {
    handle,
    reject(next) {
      return !next?.disabled && container.__hmbNativeUiContract?.props?.disabled
        && container.__hmbPromptLibraryApplyProps?.rejectStatusUnlock?.(next);
    },
    update(next) { if (!guarded.reject(next)) handle.update(next); },
    cleanup() {
      if (HMB_PROMPT_HOST_HANDLES.get(container) === guarded) HMB_PROMPT_HOST_HANDLES.delete(container);
      handle.cleanup();
    },
  };
  HMB_PROMPT_HOST_HANDLES.set(container, guarded);
  return guarded;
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
  return attachHmbPanel(HMBPromptLibraryScopedBindingWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

const HMB_PROMPT_NATIVE_MEASUREMENTS = new WeakMap();

function hmbFindPromptNativeMeasurement(container) {
  if (!container?.matches?.(".widget-container")) return null;
  const measurement = container.closest(".absolute.left-0.right-0.pointer-events-none");
  if (measurement?.style?.visibility !== "hidden") return null;
  const parameter = container.closest('[data-parameter-name="HMB_UI_STATE"]');
  const shell = hmbFindSafeReactFlowNode(container);
  if (!shell || !parameter || !measurement.contains(parameter)
    || measurement.closest(".react-flow__node") !== shell) return null;
  const hosts = [container];
  while (hosts.at(-1) !== measurement && hosts.length <= 6) {
    hosts.push(hosts.at(-1).parentElement);
  }
  if (hosts.at(-1) !== measurement) return null;
  return { measurement, row:hosts.at(-2), shell, hosts };
}

function hmbMountPromptNativeMeasurement(container, props, geometryHost) {
  const { measurement, row, shell } = geometryHost;
  const document = container.ownerDocument;
  const view = document.defaultView;
  const marker = "data-hmb-prompt-host-measurement";
  const ruler = document.createElement("div");
  ruler.setAttribute(marker, "true");
  ruler.setAttribute("aria-hidden", "true");
  ruler.style.cssText = "display:block;box-sizing:border-box;width:100%;height:100%;overflow:hidden;pointer-events:none";
  container.replaceChildren(ruler);
  container.setAttribute(marker, "true");
  let latestProps = props || {};
  const ownedStyles = new Map();
  let frame = null;
  let disposed = false;
  let live = null;

  const assign = (element, values) => {
    let properties = ownedStyles.get(element);
    if (!properties) ownedStyles.set(element, properties = new Map());
    for (const [property, value] of Object.entries(values)) {
      const before = element.style.getPropertyValue(property);
      const priority = element.style.getPropertyPriority(property);
      if (before === value && !priority) continue;
      let record = properties.get(property);
      if (!record || before !== record.applied || priority !== record.appliedPriority) {
        record = { before, priority };
      }
      element.style.setProperty(property, value);
      record.applied = element.style.getPropertyValue(property);
      record.appliedPriority = element.style.getPropertyPriority(property);
      properties.set(property, record);
    }
  };
  const restore = (element, properties) => {
    for (const [property, record] of properties) {
      if (element.style.getPropertyValue(property) !== record.applied
        || element.style.getPropertyPriority(property) !== record.appliedPriority) continue;
      if (record.before) element.style.setProperty(property, record.before, record.priority);
      else element.style.removeProperty(property);
    }
    ownedStyles.delete(element);
  };

  const resize = () => {
    frame = null;
    if (disposed || live || !container.isConnected) return;
    const current = hmbFindPromptNativeMeasurement(container);
    if (!current) {
      releaseMeasurement();
      live = hmbNativeStockSafetyContract(container, latestProps, hmbNativeStockSafetyImplementation);
      return;
    }
    const geometry = hmbReadPromptHostGeometry(container);
    if (!geometry || geometry.shellHeight <= 0) return;
    // The stock allocator reads the absolute branch's direct child (row),
    // while the legacy clone bounded every parent through that hidden branch.
    // Take the same rect snapshot before writing any styles. Never pass the
    // measurement boundary into the shared visible stack or native shell.
    const measured = current.hosts.map(element => [element,
      hmbPromptAvailableHeightFromGeometry(element, geometry) + "px"]);
    for (const [element, properties] of ownedStyles) {
      if (!current.hosts.includes(element)) restore(element, properties);
    }
    for (const [element, height] of measured) {
      assign(element, {height, "min-height":"0px", "max-height":height, overflow:"hidden", "box-sizing":"border-box"});
    }
    assign(container, {width:"100%", "min-width":"0px", "max-width":"100%"});
  };
  const schedule = () => {
    if (frame === null && !disposed && !live) frame = view.requestAnimationFrame(resize);
  };
  const resizeObserver = new view.ResizeObserver(schedule);
  resizeObserver.observe(shell);
  resizeObserver.observe(row);
  const roles = new view.MutationObserver(schedule);
  roles.observe(measurement, { attributes:true, attributeFilter:["style","class","hidden"], childList:true });
  const releaseMeasurement = () => {
    resizeObserver.disconnect();
    roles.disconnect();
    if (frame !== null) view.cancelAnimationFrame(frame);
    frame = null;
    for (const [element, properties] of ownedStyles) restore(element, properties);
    container.removeAttribute(marker);
    ruler.remove();
  };
  const controller = {
    update(nextProps) {
      if (disposed) return;
      latestProps = nextProps || {};
      if (live) live.update(latestProps);
      else schedule();
    },
    cleanup() {
      if (disposed) return;
      disposed = true;
      if (live) live.cleanup();
      else releaseMeasurement();
      if (HMB_PROMPT_NATIVE_MEASUREMENTS.get(container) === controller) HMB_PROMPT_NATIVE_MEASUREMENTS.delete(container);
    },
  };
  HMB_PROMPT_NATIVE_MEASUREMENTS.set(container, controller);
  // A hidden copy does not need a synchronous layout in every native node's
  // mount. Coalesce its initial measurement with updates before painting.
  schedule();
  return controller;
}

export default function HMBPromptLibraryScopedBindingWidget(container, props) {
  const existingMeasurement = HMB_PROMPT_NATIVE_MEASUREMENTS.get(container);
  if (existingMeasurement) {
    existingMeasurement.update(props);
    return existingMeasurement;
  }
  const geometryHost = hmbFindPromptNativeMeasurement(container);
  if (geometryHost && !container.__hmbNativeStockSafety?.active) {
    return hmbMountPromptNativeMeasurement(container, props, geometryHost);
  }
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
