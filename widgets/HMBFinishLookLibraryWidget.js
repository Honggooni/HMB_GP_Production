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

export const HMB_FINISH_LOOK_SCHEMA_VERSION = 2;
export const HMB_FINISH_LOOK_WIDGET_SCHEMA_VERSION = 1;
export const HMB_FINISH_LOOK_ONLY_SHOT_VALUE = "__hmb_only__";
export const HMB_JEWEL_NIGHT_SHOT_PALETTE = Object.freeze({
  1: "#F472B6",
  2: "#3B82F6",
  3: "#10B981",
  4: "#8B5CF6",
  5: "#EAB308",
});
export const HMB_FINISH_LOOK_SHOT_PALETTE = HMB_JEWEL_NIGHT_SHOT_PALETTE;

export const HMB_FINISH_LOOK_NUMBER_RULES = Object.freeze({
  "beauty.soften_shadows": Object.freeze({ min: -1, max: 1, step: 0.01, precision: 2 }),
  "beauty.shadow_threshold": Object.freeze({ min: 0, max: 1, step: 0.01, precision: 2 }),
  "beauty.saturation": Object.freeze({ min: -2, max: 8, step: 0.01, precision: 2 }),
  "beauty.brightness": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.glow_brightness": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.glow_threshold": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.glow_width": Object.freeze({ min: 0, max: null, step: 0.1, precision: 2 }),
  "beauty.soft_focus": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.blur_amount": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.pore_size": Object.freeze({ min: 0, max: null, step: 0.01, precision: 2 }),
  "beauty.reduce_shine": Object.freeze({ min: 0, max: 1, step: 0.01, precision: 2 }),
});

// Discrete UI stops use representative values of the existing compiler contract.
// The transport remains numeric; arbitrary numeric editing is not exposed.
const strengthSteps = (values = [0, 0.05, 0.1, 0.2, 0.4, 0.8]) => steps(values,
  ["끔", "거의 없음", "매우 약함", "약함", "보통", "강함"],
  ["Off", "Almost none", "Very subtle", "Subtle", "Moderate", "Strong"]);
function steps(values, ko, en) {
  return Object.freeze(values.map((value, index) => Object.freeze({ value, ko: ko[index], en: en[index] })));
}
export const HMB_FINISH_LOOK_STEPS = Object.freeze({
  "beauty.soften_shadows": steps([-0.5, -0.1, 0, 0.11, 0.2, 0.5],
    ["그림자 강하게", "그림자 선명하게", "중립", "살짝 부드럽게", "보통 부드럽게", "많이 부드럽게"],
    ["Strong definition", "Moderate definition", "Neutral", "Gently softened", "Moderately softened", "Strongly softened"]),
  "beauty.shadow_threshold": steps([0.1, 0.27, 0.6], ["낮음", "보통", "넓은 범위"], ["Low", "Moderate", "Broad range"]),
  "beauty.saturation": steps([-1.5, -0.8, -0.2, 0, 0.8, 0.95, 1, 1.05, 1.2],
    ["강한 색 반전", "색 반전", "약한 색 반전", "흑백", "채도 감소", "채도 약간 감소", "중립", "채도 약간 증가", "채도 증가"],
    ["Strong inverted chroma", "Inverted chroma", "Subtle inverted chroma", "Monochrome", "Reduced saturation", "Slightly reduced", "Neutral", "Slightly increased", "Increased saturation"]),
  "beauty.brightness": steps([0.5, 0.8, 1, 1.2, 1.5], ["많이 어둡게", "어둡게", "중립", "밝게", "많이 밝게"], ["Much darker", "Darker", "Neutral", "Brighter", "Much brighter"]),
  "beauty.glow_brightness": strengthSteps(),
  "beauty.glow_threshold": steps([0, 0.2, 0.5, 0.8], ["검정 외 전체", "낮음", "보통", "높음"], ["All non-black areas", "Low", "Moderate", "High"]),
  "beauty.glow_width": steps([0, 8, 16, 32, 64], ["최소", "좁게", "기본", "넓게", "매우 넓게"], ["Minimum", "Narrow", "Default", "Wide", "Very wide"]),
  "beauty.soft_focus": strengthSteps(),
  "beauty.blur_amount": strengthSteps(),
  "beauty.pore_size": steps([0, 0.05, 0.1, 0.2, 0.4, 0.8], ["끔", "아주 작은 결", "작은 결", "보통 결", "큰 결", "아주 큰 결"], ["Off", "Very fine texture", "Fine texture", "Medium texture", "Coarse texture", "Very coarse texture"]),
  "beauty.reduce_shine": strengthSteps(),
});

export function hmbFinishLookStepIndex(path, value) {
  const options = HMB_FINISH_LOOK_STEPS[path];
  if (!options) return -1;
  return options.reduce((best, option, index) => (
    Math.abs(option.value - Number(value)) < Math.abs(options[best].value - Number(value)) ? index : best
  ), 0);
}

export function hmbFinishLookStepValue(path, index) {
  if (String(index).trim() === "") return null;
  const number = Number(index);
  return Number.isInteger(number) ? HMB_FINISH_LOOK_STEPS[path]?.[number]?.value ?? null : null;
}

const HMB_TEXT = Object.freeze({
  en: Object.freeze({
    subtitle: "Character Beauty",
    language: "Language",
    shot: "SHOT",
    shotPending: "Waiting for Shot connection",
    bound: "BOUND",
    beauty: "CHARACTER BEAUTY",
    enable: "Enable",
    primary: "PRIMARY CONTROLS",
    advanced: "ADVANCED",
    softenShadows: "Soften Shadows",
    shadowThreshold: "Shadow Threshold",
    saturation: "Saturation",
    brightness: "Brightness",
    glowBrightness: "Glow Brightness",
    glowThreshold: "Glow Threshold",
    glowWidth: "Glow Width",
    softFocus: "Soft Focus",
    blurAmount: "Blur Amount",
    poreSize: "Pore Size",
    reduceShine: "Reduce Shine",
    ready: "Ready",
  }),
  ko: Object.freeze({
    subtitle: "캐릭터 뷰티",
    language: "언어",
    shot: "SHOT",
    shotPending: "샷 연결 대기 중",
    bound: "BOUND",
    beauty: "캐릭터 뷰티",
    enable: "사용",
    primary: "기본 조절",
    advanced: "고급 조절",
    softenShadows: "그림자 부드럽게",
    shadowThreshold: "그림자 임계값",
    saturation: "채도",
    brightness: "밝기",
    glowBrightness: "글로우 밝기",
    glowThreshold: "글로우 임계값",
    glowWidth: "글로우 폭",
    softFocus: "소프트 포커스",
    blurAmount: "블러 양",
    poreSize: "모공 크기",
    reduceShine: "광택 감소",
    ready: "준비됨",
  }),
});

export function hmbScopeWidgetCss(cssText, rootSelector) {
  const css = String(cssText || "");
  const root = String(rootSelector || "").trim();
  if (!root) return css;
  const rootToken = new RegExp(`${root.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`);
  const matchingBrace = (start) => {
    let depth = 0; let quote = ""; let comment = false;
    for (let index = start; index < css.length; index += 1) {
      const char = css[index]; const next = css[index + 1];
      if (comment) { if (char === "*" && next === "/") { comment = false; index += 1; } continue; }
      if (quote) { if (char === "\\") index += 1; else if (char === quote) quote = ""; continue; }
      if (char === "/" && next === "*") { comment = true; index += 1; continue; }
      if (char === "\"" || char === "'") { quote = char; continue; }
      if (char === "{") depth += 1; else if (char === "}" && --depth === 0) return index;
    }
    return css.length - 1;
  };
  const scopeRange = (start, end) => {
    let output = ""; let cursor = start;
    while (cursor < end) {
      const open = css.indexOf("{", cursor);
      if (open < 0 || open >= end) { output += css.slice(cursor, end); break; }
      const close = matchingBrace(open);
      if (close >= end) { output += css.slice(cursor, end); break; }
      const header = css.slice(cursor, open); const trimmed = header.trim();
      if (trimmed.startsWith("@")) {
        const nested = /^@(media|container|supports|layer|document)\b/i.test(trimmed);
        output += `${header}{${nested ? scopeRange(open + 1, close) : css.slice(open + 1, close)}}`;
      } else {
        const leading = header.match(/^\s*/)?.[0] || "";
        const selectors = trimmed.split(",").map((selector) => {
          const cleanSelector = selector.trim();
          if (!cleanSelector) return cleanSelector;
          if (rootToken.test(cleanSelector) || cleanSelector.includes(":root")) {
            return cleanSelector.replaceAll(":root", root);
          }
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

export function hmbScopeWidgetStyleMarkup(markup, rootSelector) {
  return String(markup || "").replace(
    /<style>([\s\S]*?)<\/style>/g,
    (_match, css) => `<style>${hmbScopeWidgetCss(css, rootSelector)}</style>`,
  );
}

function hmbRecord(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function hmbRawWidgetValue(input) {
  const wrapper = hmbRecord(input);
  const wrapperShotCatalog = hmbRecord(wrapper.shot_catalog);
  const wrapperShot = hmbRecord(wrapper.shot);
  let value = input;
  if (wrapper === input && (
    Object.prototype.hasOwnProperty.call(wrapper, "value")
    || Object.prototype.hasOwnProperty.call(wrapper, "parameterValue")
    || Object.prototype.hasOwnProperty.call(wrapper, "defaultValue")
  )) value = wrapper.value ?? wrapper.parameterValue ?? wrapper.defaultValue;
  if (typeof value === "string") {
    try { value = JSON.parse(value); } catch (_error) { value = {}; }
  }
  const unwrapped = hmbRecord(value);
  let merged = unwrapped;
  if (
    !Object.keys(hmbRecord(unwrapped.shot_catalog)).length
    && Object.keys(wrapperShotCatalog).length
  ) merged = { ...merged, shot_catalog: wrapperShotCatalog };
  if (
    !Object.keys(hmbRecord(unwrapped.shot)).length
    && Object.keys(wrapperShot).length
  ) merged = { ...merged, shot: wrapperShot };
  if (
    typeof unwrapped.remote_connected !== "boolean"
    && typeof wrapper.remote_connected === "boolean"
  ) merged = { ...merged, remote_connected: wrapper.remote_connected };
  return merged;
}

function hmbFinishLookOnlyShot() {
  return { channel_uuid: "", shot_uuid: "", number: 1, name: "Only" };
}

export function hmbNormalizeFinishLookShotCatalog(value) {
  const source = hmbRecord(value);
  const publisher = String(source.publisher_instance_uuid || "").trim().slice(0, 128);
  const channel = String(source.channel_uuid || "").trim().slice(0, 128);
  const generation = Number(source.generation);
  const metadataSha256 = String(source.metadata_sha256 || "").trim().toLowerCase();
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
  const shotNumbers = new Set();
  const shots = [];
  for (const rawValue of source.shots) {
    const raw = hmbRecord(rawValue);
    const shotUuid = String(raw.shot_uuid || "").trim().slice(0, 128);
    const number = Number(raw.number);
    const name = String(raw.name || "").trim().replace(/\s+/g, " ").slice(0, 128);
    const revision = Number(raw.revision);
    if (
      !shotUuid
      || shotIds.has(shotUuid)
      || !Number.isInteger(number)
      || number < 1
      || number > 5
      || shotNumbers.has(number)
      || !name
      || !Number.isSafeInteger(revision)
      || revision < 0
    ) return {};
    shotIds.add(shotUuid);
    shotNumbers.add(number);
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

export function hmbNormalizeFinishLookShotSelection(value, catalogValue = {}) {
  const source = hmbRecord(value);
  const channelUuid = String(source.channel_uuid || "").trim().slice(0, 128);
  const shotUuid = String(source.shot_uuid || "").trim().slice(0, 128);
  if (!channelUuid || !shotUuid) return hmbFinishLookOnlyShot();
  const catalog = hmbNormalizeFinishLookShotCatalog(catalogValue);
  if (catalog.channel_uuid && catalog.channel_uuid !== channelUuid) return hmbFinishLookOnlyShot();
  const selected = (catalog.shots || []).find((shot) => shot.shot_uuid === shotUuid) || null;
  if (catalog.channel_uuid && !selected) return hmbFinishLookOnlyShot();
  const numericNumber = Number(source.number);
  const number = selected?.number
    || (Number.isInteger(numericNumber) ? Math.max(1, Math.min(5, numericNumber)) : 1);
  const fallbackName = `Shot ${number}`;
  const name = selected?.name
    || String(source.name || fallbackName).trim().replace(/\s+/g, " ").slice(0, 128)
    || fallbackName;
  return { channel_uuid: channelUuid, shot_uuid: shotUuid, number, name };
}

function hmbFinishLookBoundShot(state) {
  if (state?.shot_catalog_live === false) return null;
  const catalog = hmbNormalizeFinishLookShotCatalog(state?.shot_catalog);
  const current = hmbNormalizeFinishLookShotSelection(state?.shot, catalog);
  if (!catalog.channel_uuid || current.channel_uuid !== catalog.channel_uuid) return null;
  return (catalog.shots || []).find((shot) => (
    shot.shot_uuid === current.shot_uuid && shot.number === current.number
  )) || null;
}

export function hmbFinishLookShotOptions(state) {
  if (state?.shot_catalog_live === false) return [];
  const catalog = hmbNormalizeFinishLookShotCatalog(state?.shot_catalog);
  const selected = hmbFinishLookBoundShot(state);
  return (catalog.shots || []).map(shot => ({
    key: `${catalog.channel_uuid}\u001f${shot.shot_uuid}`,
    channel_uuid: catalog.channel_uuid,
    ...shot,
    selected: shot.shot_uuid === selected?.shot_uuid,
  }));
}

export function hmbFinishLookPaletteShotNumber(state) {
  return hmbFinishLookBoundShot(state)?.number || 0;
}

export function hmbFinishLookShotAccent(state) {
  return HMB_JEWEL_NIGHT_SHOT_PALETTE[hmbFinishLookPaletteShotNumber(state)] || "#64748B";
}

function hmbBoolean(value, fallback) {
  return typeof value === "boolean" ? value : fallback;
}

function hmbFiniteNumber(value, fallback, min = null, max = null) {
  if (typeof value === "boolean" || value === null || value === "") return fallback;
  const number = Number(value);
  if (!Number.isFinite(number)) return fallback;
  if (min !== null && number < min) return fallback;
  if (max !== null && number > max) return fallback;
  return number;
}

function hmbInteger(value, fallback, min = 0, max = null) {
  const number = hmbFiniteNumber(value, fallback, min, max);
  return Number.isInteger(number) ? number : fallback;
}

function hmbPath(value) {
  return String(value ?? "").slice(0, 4096);
}

function hmbLanguage(value) {
  return String(value ?? "").trim().toLowerCase() === "en" ? "en" : "ko";
}

function hmbDefaultFinishLook() {
  return {
    schema_version: HMB_FINISH_LOOK_SCHEMA_VERSION,
    beauty: {
      enabled: false,
      soften_shadows: 0.11,
      shadow_threshold: 0.27,
      saturation: 1,
      brightness: 1,
      glow_brightness: 0,
      glow_threshold: 0.2,
      glow_width: 16,
      soft_focus: 0,
      blur_amount: 0,
      pore_size: 0,
      reduce_shine: 0,
    },
  };
}

function hmbNormalizeFinishNumber(group, key, value, fallback) {
  const rule = HMB_FINISH_LOOK_NUMBER_RULES[`${group}.${key}`];
  if (rule?.integer) return hmbInteger(value, fallback, rule.min ?? 0, rule.max ?? null);
  return hmbFiniteNumber(value, fallback, rule?.min ?? null, rule?.max ?? null);
}

export function hmbNormalizeFinishLookWidgetValue(input = {}) {
  const source = hmbRawWidgetValue(input);
  const shotCatalog = hmbNormalizeFinishLookShotCatalog(source.shot_catalog);
  const shot = hmbNormalizeFinishLookShotSelection(source.shot, shotCatalog);
  const rawFinish = Object.keys(hmbRecord(source.finish_look)).length
    ? hmbRecord(source.finish_look)
    : (source.beauty ? source : {});
  const defaults = hmbDefaultFinishLook();
  const rawBeauty = hmbRecord(rawFinish.beauty);
  const beauty = { enabled: hmbBoolean(rawBeauty.enabled, defaults.beauty.enabled) };
  for (const [key, fallback] of Object.entries(defaults.beauty)) {
    if (key !== "enabled") beauty[key] = hmbNormalizeFinishNumber("beauty", key, rawBeauty[key], fallback);
  }
  const normalized = {
    schema_version: HMB_FINISH_LOOK_WIDGET_SCHEMA_VERSION,
    language: "ko",
    remote_connected: hmbBoolean(source.remote_connected, false),
    ...(source.ui_transport?.shot_catalog_live === false || source.shot_catalog_live === false ? { shot_catalog_live: false } : {}),
    shot_catalog: shotCatalog,
    shot,
    finish_look: {
      schema_version: HMB_FINISH_LOOK_SCHEMA_VERSION,
      beauty,
    },
    shot_manager: source.shot_manager !== false,
    shot_editor_expanded: source.shot_editor_expanded !== false,
    shot_documents: Object.fromEntries(Object.entries(hmbRecord(source.shot_documents)).slice(0,5).map(([key,value])=>[key,hmbNormalizeFinishLookWidgetValue({finish_look:value}).finish_look])),
  };
  for (const field of ["shot_edit_locks", "verified_shots"]) {
    const known = Array.isArray(source[field]) && source[field].filter(item =>
      shotCatalog.channel_uuid && item?.channel_uuid === shotCatalog.channel_uuid &&
      shotCatalog.shots.some(row => row.shot_uuid === item.shot_uuid));
    if (known?.length) normalized[field] = known;
  }
  return normalized;
}

function shotHasStatus(state, field, shot = state.shot?.shot_uuid) {
  return state[field]?.some(row => row.channel_uuid === state.shot_catalog.channel_uuid && row.shot_uuid === shot) === true;
}

function finishShotStatus(state, shot = state.shot?.shot_uuid) {
  if (shotHasStatus(state, "shot_edit_locks", shot)) return state.language === "ko" ? "로동중... 수정불가" : "Rendering · read only";
  if (shotHasStatus(state, "verified_shots", shot)) return state.language === "ko" ? "완료" : "Complete";
  return "";
}

function copyShotStatus(target, source) {
  for (const field of ["shot_edit_locks", "verified_shots"]) {
    if (source[field]) target[field] = source[field];
    else delete target[field];
  }
}

export function hmbFinishLookPublication(input) {
  return hmbNormalizeFinishLookWidgetValue(input);
}

export function hmbFinishLookUITransport(input) {
  const value=hmbRecord(hmbRawWidgetValue(input).ui_transport);
  const statuses=new Set(["state","accepted","refreshed","duplicate","conflict","stale_session","stale_client","stale_sequence","target_unavailable","remote_locked","render_locked","invalid_command"]);
  if(value.schema!=="hmb-finish-ui-transport" || value.version!==1 || typeof value.session_id!=="string" || !value.session_id || value.session_id.length>128
    || !Number.isSafeInteger(value.revision) || value.revision<1 || !statuses.has(value.status)
    || !Number.isSafeInteger(value.sequence) || value.sequence<0
    || ["client_id","client_epoch","request_id"].some(key=>typeof value[key]!=="string" || value[key].length>128))return null;
  const targets=hmbRecord(value.target_revisions);
  if(Object.keys(targets).length>6 || Object.entries(targets).some(([key,revision])=>!key || key.length>257 || !Number.isSafeInteger(revision) || revision<0 || revision>value.revision))return null;
  return {...value,target_revisions:{...targets}};
}

export function hmbFinishLookTransportFailureMessage(status, language = "ko") {
  const messages = {
    render_locked: ["로동중... 수정불가", "Rendering · read only"],
    conflict: ["최신 상태와 변경이 충돌해 적용하지 않았습니다. 현재 값을 확인해 주세요.", "The state changed before this edit was applied. Check the current values."],
    target_unavailable: ["선택한 샷이 삭제되었거나 사용할 수 없어 적용하지 않았습니다. 샷을 다시 선택하세요.", "The selected Shot is unavailable. Select a Shot again; the edit was not applied."],
    remote_locked: ["REMOTE 연결 중에는 Finish Look 값을 수정할 수 없습니다. 연결을 해제한 뒤 다시 수정하세요.", "Finish Look is locked by REMOTE. Disconnect it before editing."],
    stale_session: ["Finish Look 세션이 변경되어 적용하지 않았습니다. 현재 상태를 다시 확인합니다.", "The Finish Look session changed. The edit was not applied; checking the current state."],
    stale_client: ["편집 연결이 만료되어 적용하지 않았습니다. 현재 상태를 다시 확인합니다.", "The editor connection expired. The edit was not applied; checking the current state."],
    stale_sequence: ["이미 처리된 요청보다 이전 요청이어서 적용하지 않았습니다. 현재 값을 확인해 주세요.", "This request is older than one already processed. Check the current values; the edit was not applied."],
    invalid_command: ["Finish Look 편집 요청의 형식이 올바르지 않아 적용하지 않았습니다. 연결 상태를 다시 확인하세요.", "The Finish Look edit request is invalid. Check the connection; the edit was not applied."],
  };
  const message = messages[status] || ["Finish Look 변경을 적용하지 못했습니다. 현재 상태를 확인해 주세요.", "The Finish Look edit could not be applied. Check the current state."];
  return message[hmbLanguage(language) === "en" ? 1 : 0];
}

export function hmbFinishLookLabels(language) {
  return HMB_TEXT[hmbLanguage(language)];
}

export function hmbValidateFinishLookNumber(path, rawValue) {
  const rule = HMB_FINISH_LOOK_NUMBER_RULES[path];
  if (!rule) return { ok: false, error: `Unknown numeric field: ${path}` };
  if (typeof rawValue === "boolean" || String(rawValue ?? "").trim() === "") {
    return { ok: false, error: "A numeric value is required." };
  }
  const value = Number(rawValue);
  if (!Number.isFinite(value)) return { ok: false, error: "The value must be finite." };
  if (rule.integer && !Number.isInteger(value)) {
    return { ok: false, error: "The value must be an integer." };
  }
  if (rule.min !== null && value < rule.min) {
    return { ok: false, error: `The value must be at least ${rule.min}.` };
  }
  if (rule.max !== null && value > rule.max) {
    return { ok: false, error: `The value must be at most ${rule.max}.` };
  }
  return { ok: true, value };
}

function hmbEscape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

function hmbUiNumber(value, precision) {
  return Number(value).toFixed(precision);
}

function hmbSelectOptions(options, current, labels = {}) {
  return options.map((value) => (
    `<option value="${hmbEscape(value)}"${value === current ? " selected" : ""}>`
    + `${hmbEscape(labels[value] || value)}</option>`
  )).join("");
}

export function hmbFinishLookShotOptionLabel(item) {
  return item.label ?? `${String(item.number).padStart(2, "0")} · ${item.name}`;
}

function hmbFinishLookShotPickerRows(state) {
  const shots = hmbFinishLookShotOptions(state);
  if (shots.some(shot => shot.selected)) return shots;
  const pending = {key: "", label: hmbFinishLookLabels(state.language).shotPending, disabled: true, selected: true};
  return [pending, ...shots];
}

function hmbFinishLookShotOptionsMarkup(state) {
  return hmbFinishLookShotPickerRows(state).map((item) => (
    `<option value="${hmbEscape(item.key)}"${item.disabled ? " disabled" : ` data-shot-number="${item.number}"`}${item.selected ? " selected" : ""}>${hmbEscape(hmbFinishLookShotOptionLabel(item))}</option>`
  )).join("");
}

function hmbFinishLookShotOptionNodes(select) {
  const direct = Array.from(select?.options || []);
  return direct.length ? direct : Array.from(select?.querySelectorAll?.("option") || []);
}

export function hmbSyncFinishLookShotSelect(select, state) {
  if (!select) return false;
  const desired = hmbFinishLookShotPickerRows(state);
  const existingNodes = hmbFinishLookShotOptionNodes(select);
  const existing = new Map(existingNodes.map((option) => [String(option?.value || ""), option]));
  const ownerDocument = select.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  let changed = existingNodes.length !== desired.length;
  const retained = new Set();
  for (const [desiredIndex, item] of desired.entries()) {
    const label = hmbFinishLookShotOptionLabel(item);
    let option = existing.get(item.key) || null;
    if (!option && ownerDocument?.createElement) {
      option = ownerDocument.createElement("option");
      changed = true;
    }
    if (!option) {
      select.innerHTML = hmbFinishLookShotOptionsMarkup(state);
      option = null;
      changed = true;
      break;
    }
    retained.add(item.key);
    if (String(option.value || "") !== item.key) { option.value = item.key; changed = true; }
    if (String(option.textContent ?? option.text ?? "") !== label) {
      option.textContent = label;
      changed = true;
    }
    option.selected = Boolean(item.selected);
    option.setAttribute?.("value", item.key);
    option.disabled = Boolean(item.disabled);
    if (item.disabled) option.removeAttribute?.("data-shot-number");
    else option.setAttribute?.("data-shot-number", String(item.number));
    const ordered = hmbFinishLookShotOptionNodes(select);
    const currentAtIndex = ordered[desiredIndex] || null;
    if (currentAtIndex !== option) {
      if (typeof select.insertBefore === "function") select.insertBefore(option, currentAtIndex);
      else if (typeof select.appendChild === "function") select.appendChild(option);
      changed = true;
    }
  }
  existing.forEach((option, value) => {
    if (!retained.has(value)) { option.remove?.(); changed = true; }
  });
  const selected = desired.find((item) => item.selected) || desired[0];
  const selectedValue = selected?.key ?? "";
  if (String(select.value || "") !== selectedValue) {
    select.value = selectedValue;
    changed = true;
  }
  const disabled = !desired.some(item => !item.disabled);
  if (Boolean(select.disabled) !== disabled) changed = true;
  select.disabled = disabled;
  if (disabled) select.setAttribute?.("disabled", "");
  else select.removeAttribute?.("disabled");
  return changed;
}

function hmbSetFinishLookAttribute(element, name, value) {
  const text = String(value);
  if (element?.getAttribute?.(name) !== text) element?.setAttribute?.(name, text);
}

function hmbUpdateFinishLookShotPresentation(root, state, syncOptions = false) {
  const shotNumber = hmbFinishLookPaletteShotNumber(state);
  const bound = shotNumber > 0;
  hmbSetFinishLookAttribute(root, "data-shot-number", shotNumber);
  hmbSetFinishLookAttribute(root, "data-shot-bound", bound);
  hmbSetFinishLookAttribute(root, "data-render-locked", shotHasStatus(state, "shot_edit_locks"));
  const label = root.querySelector?.("[data-finish-selection-status]");
  const status = finishShotStatus(state);
  if (label && label.textContent !== status) label.textContent = status;
  const select = root.querySelector?.("[data-shot-selector]");
  if (select && (syncOptions || select.value !== (bound ? hmbFinishLookShotKey(state) : ""))) {
    hmbSyncFinishLookShotSelect(select, state);
  }
  const badge = root.querySelector?.("[data-shot-bound-badge]");
  if (badge && badge.hasAttribute?.("hidden") !== !bound) {
    if (bound) badge.removeAttribute?.("hidden");
    else badge.setAttribute?.("hidden", "");
  }
}

export function hmbApplyFinishLookShotFeedback(container, state) {
  const root = container?.querySelector?.(".hmb-finish-look");
  if (!root) return false;
  hmbUpdateFinishLookShotPresentation(root, state, true);
  hmbApplyFinishLookControlAvailability(container, state);
  return true;
}

export function hmbFinishLookNonShotStateFingerprint(input) {
  const normalized = hmbNormalizeFinishLookWidgetValue(input || {});
  const { shot_catalog: _shotCatalog, shot: _shot, ...rest } = normalized;
  return JSON.stringify(rest);
}

export function hmbFinishLookStepLabel(path, value, language = "ko") {
  const option = HMB_FINISH_LOOK_STEPS[path][hmbFinishLookStepIndex(path, value)];
  const text = option[language === "ko" ? "ko" : "en"];
  // Do not silently quantize an existing saved/remote setting just by viewing it.
  return option.value === Number(value) ? text : `${language === "ko" ? "기존 설정 ≈" : "Existing setting ≈"} ${text}`;
}

export function hmbFinishLookFieldEnabled(state, path) {
  return hmbFinishLookCanEdit(state) && hmbBeautyStepEnabled(state.finish_look?.beauty, path);
}

function hmbBeautyStepEnabled(beauty, path) {
  if (!Object.hasOwn(HMB_FINISH_LOOK_STEPS, path)) return false;
  if (!beauty?.enabled) return false;
  if (["beauty.glow_threshold", "beauty.glow_width"].includes(path)) {
    return Number(beauty.glow_brightness) > 0;
  }
  if (path === "beauty.shadow_threshold") return Number(beauty.soften_shadows) !== 0;
  return true;
}

function hmbFinishLookCanEdit(state) {
  return Boolean(hmbFinishLookBoundShot(state) && !state.remote_connected && !shotHasStatus(state, "shot_edit_locks"));
}

export function hmbApplyFinishLookControlAvailability(container, state) {
  hmbSyncFinishLookAvailability(container.querySelector?.('[data-enable="beauty"]'),
    container.querySelectorAll?.("[data-finish-step]") || [], state);
}

function hmbSyncFinishLookAvailability(beauty, inputs, state) {
  // Validate the current Shot once per refresh, never cache locks across edits.
  const locked = !hmbFinishLookCanEdit(state);
  if (beauty && beauty.disabled !== locked) beauty.disabled = locked;
  for (const input of inputs) {
    const disabled = locked || !hmbBeautyStepEnabled(state.finish_look?.beauty, input.getAttribute("data-finish-step"));
    if (input.disabled !== disabled) input.disabled = disabled;
  }
}

function hmbFinishLookChromeKey(state) {
  return JSON.stringify([
    state.language, state.remote_connected, state.shot_manager, state.shot_catalog_live,
    state.shot_catalog.channel_uuid,
    state.shot_catalog.shots?.map(({ shot_uuid, number, name }) => [shot_uuid, number, name]),
    state.shot_edit_locks?.map(({ shot_uuid }) => shot_uuid),
    state.verified_shots?.map(({ shot_uuid }) => shot_uuid),
  ]);
}

function hmbApplyFinishLookActiveEditor(container, state, drag = null) {
  const root = container.querySelector?.(".hmb-finish-look");
  if (!root) return false;
  hmbUpdateFinishLookShotPresentation(root, state);
  for (const button of container.querySelectorAll?.("[data-finish-shot]") || []) {
    const selected = button.getAttribute("data-finish-shot") === state.shot.shot_uuid;
    hmbSetFinishLookAttribute(button, "aria-pressed", selected);
    hmbSetFinishLookAttribute(button, "aria-expanded", selected);
  }
  const toggle = container.querySelector?.('[data-enable="beauty"]');
  const enabled = state.finish_look.beauty.enabled;
  if (toggle && toggle.checked !== enabled) toggle.checked = enabled;
  const inputs = container.querySelectorAll?.("[data-finish-step]") || [];
  for (const input of inputs) {
    if (input === drag?.input) continue;
    const path = input.getAttribute("data-finish-step");
    const value = hmbGetPath(state.finish_look, path);
    const index = String(hmbFinishLookStepIndex(path, value));
    if (input.value !== index) input.value = index;
    const text = hmbFinishLookStepLabel(path, value, state.language);
    hmbSetFinishLookAttribute(input, "aria-valuetext", text);
    const output = container.querySelector?.(`[data-step-label="${path}"]`);
    if (output && output.textContent !== text) output.textContent = text;
  }
  hmbSyncFinishLookAvailability(toggle, inputs, state);
  return true;
}

function hmbStepField(path, label, value, disabled, language) {
  const options = HMB_FINISH_LOOK_STEPS[path];
  const index = hmbFinishLookStepIndex(path, value);
  const text = hmbFinishLookStepLabel(path, value, language);
  const lang = language === "ko" ? "ko" : "en";
  return `<label class="hmb-finish-look__field"><span>${hmbEscape(label)}</span><output data-step-label="${hmbEscape(path)}">${hmbEscape(text)}</output><input type="range" data-finish-step="${hmbEscape(path)}" value="${index}" min="0" max="${options.length - 1}" step="1" aria-label="${hmbEscape(label)}" aria-valuetext="${hmbEscape(text)}"${disabled ? " disabled" : ""}><span class="hmb-finish-look__step-ends" aria-hidden="true"><small>${hmbEscape(options[0][lang])}</small><small>${hmbEscape(options.at(-1)[lang])}</small></span></label>`;
}

function hmbRenderFinishLook(state) {
  const t = hmbFinishLookLabels(state.language);
  const beauty = state.finish_look.beauty;
  const remoteLocked = state.remote_connected;
  const paletteShotNumber = hmbFinishLookPaletteShotNumber(state);
  const shotBound = paletteShotNumber > 0;
  const shotOptions = hmbFinishLookShotOptions(state);
  const managed = state.shot_manager && shotOptions.length > 0;
  const renderLocked = shotHasStatus(state, "shot_edit_locks");
  const tabs = managed ? state.shot_catalog.shots.map(shot => {
    const locked = shotHasStatus(state, "shot_edit_locks", shot.shot_uuid);
    const checked = shotHasStatus(state, "verified_shots", shot.shot_uuid);
    const selected = state.shot.shot_uuid === shot.shot_uuid;
    const label = finishShotStatus(state, shot.shot_uuid);
    return `<div class="hmb-finish-look__shot-tab" data-finish-shot-row="${hmbEscape(shot.shot_uuid)}" data-shot-number="${shot.number}" data-render-locked="${locked}" data-checked="${checked}"><button type="button" data-finish-shot="${hmbEscape(shot.shot_uuid)}" aria-pressed="${selected}" aria-expanded="${selected}" title="${hmbEscape(shot.name)}"><span data-hmb-shot-check="${checked}" title="${checked ? (state.language === "ko" ? "완료" : "Complete") : ""}">${String(shot.number).padStart(2,"0")}</span><b>${hmbEscape(shot.name)}</b>${label ? `<small>${label}</small>` : ""}</button></div>`;
  }).join("") : "";
  const beautyDisabled = !beauty.enabled || remoteLocked || !shotBound || renderLocked;
  const hmbNumericField = (path, label, value, disabled) => hmbStepField(
    path, label, value, disabled || !hmbBeautyStepEnabled(beauty, path), state.language,
  );
  const headerMark = "FL";
  const headerTitle = "HMB Finish Look";
  const headerSubtitle = t.subtitle;
  return `
    <style>
      .hmb-finish-look :is(button,input,select,textarea):not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){font-family:inherit}
      .hmb-finish-look__field output{color:var(--hmb-shot-soft);font-size:11px;font-weight:750;min-height:16px;overflow-wrap:anywhere}.hmb-finish-look__field input[type="range"]{width:100%;height:26px;margin:0;cursor:ew-resize;accent-color:var(--hmb-shot-accent);touch-action:pan-y}.hmb-finish-look__field .hmb-finish-look__step-ends{display:flex;justify-content:space-between;gap:8px;color:var(--hmb-muted);font-size:8px}.hmb-finish-look__step-ends small:last-child{text-align:right}.hmb-finish-look__field:has(input:disabled) output{opacity:.42}
      .hmb-finish-look{--jewel-pink:#F472B6;--jewel-blue:#3B82F6;--jewel-green:#10B981;--jewel-purple:#8B5CF6;--jewel-yellow:#EAB308;--hmb-bg:#090c16;--hmb-panel:#0f1726;--hmb-panel-2:#111c2d;--hmb-line:#263b58;--hmb-text:#e8eef7;--hmb-muted:#91a2b7;--hmb-accent:#3B82F6;--hmb-soft:#DBEAFE;position:relative;width:100%;height:100%;min-height:720px;overflow:hidden;container-type:inline-size;border:1px solid rgba(59,130,246,.52);border-radius:11px;background:radial-gradient(circle at 8% -24%,rgba(59,130,246,.2),transparent 42%),linear-gradient(180deg,#0b1020,var(--hmb-bg));color:var(--hmb-text);box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 8px 24px rgba(0,0,0,.24);font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;box-sizing:border-box;user-select:none}
      .hmb-finish-look *:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){box-sizing:border-box;min-width:0}.hmb-finish-look [hidden]{display:none!important}.hmb-finish-look__scroll{height:100%;min-height:720px;overflow:auto;overscroll-behavior:contain;scrollbar-gutter:stable;padding-bottom:12px}.hmb-finish-look[data-dropdown-open="true"] .hmb-finish-look__scroll{padding-bottom:230px}
      .hmb-finish-look__topbar{position:sticky;z-index:30;top:0;display:flex;align-items:center;height:68px;min-height:68px;gap:16px;padding:0 16px;border-bottom:1px solid rgba(59,130,246,.35);background:linear-gradient(90deg,rgba(30,58,96,.98),rgba(9,12,22,.98))}.hmb-finish-look__mark{flex:0 0 30px;width:30px;height:30px;display:grid;place-items:center;border:1px solid rgba(59,130,246,.65);border-radius:8px;background:rgba(59,130,246,.13);color:#93c5fd;font-size:9px;font-weight:950;letter-spacing:.06em}.hmb-finish-look__heading{display:flex;flex:1 1 auto;flex-direction:column;gap:2px;overflow:hidden}.hmb-finish-look__heading b,.hmb-finish-look__heading span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hmb-finish-look__heading b{font-size:15px}.hmb-finish-look__heading span{color:var(--hmb-muted);font-size:9px}.hmb-finish-look__remote-badge{padding:4px 7px;border:1px solid rgba(244,114,182,.65);border-radius:999px;background:rgba(190,24,93,.25);color:#fbcfe8;font-size:8px;font-weight:950;letter-spacing:.12em}
      .hmb-finish-look__content{display:grid;grid-template-columns:minmax(0,1fr);gap:9px;padding:10px}.hmb-finish-look__section{border:1px solid rgba(59,130,246,.28);border-radius:9px;background:rgba(15,23,38,.9);overflow:visible}.hmb-finish-look__section-header{display:flex;align-items:center;gap:8px;min-height:39px;padding:7px 10px;border-bottom:1px solid rgba(148,163,184,.13);background:linear-gradient(90deg,rgba(59,130,246,.13),transparent)}.hmb-finish-look__section-header h2{flex:1;margin:0;color:#dbeafe;font-size:12px;letter-spacing:.055em}.hmb-finish-look__enable{display:flex;align-items:center;gap:6px;color:#cbd5e1;font-size:10px;cursor:pointer}.hmb-finish-look__enable input{accent-color:var(--hmb-accent)}.hmb-finish-look__section-body{padding:9px}.hmb-finish-look__subhead{margin:8px 0 6px;color:#7fb4f0;font-size:9px;font-weight:900;letter-spacing:.1em}.hmb-finish-look__subhead:first-child{margin-top:0}.hmb-finish-look__grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.hmb-finish-look__field{display:flex;flex-direction:column;gap:4px}.hmb-finish-look__field--wide{grid-column:1/-1}.hmb-finish-look__field>span{color:#b7c5d6;font-size:9px;font-weight:750}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)),.hmb-finish-look select:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)),.hmb-finish-look button:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){font:inherit}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *))[type="number"],.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *))[type="text"],.hmb-finish-look select:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)){width:100%;height:30px;padding:0 8px;border:1px solid rgba(148,163,184,.28);border-radius:6px;outline:none;background:#080f1b;color:#e5edf7;font-size:10px}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus,.hmb-finish-look select:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus,.hmb-finish-look button:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus-visible{border-color:#60a5fa;outline:none;box-shadow:0 0 0 1px rgba(96,165,250,.5)}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):disabled,.hmb-finish-look select:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):disabled,.hmb-finish-look button:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):disabled{opacity:.42;cursor:not-allowed}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *))[aria-invalid="true"]{border-color:#fb7185}
      .hmb-finish-look__status{min-height:28px;margin:8px 10px 10px;padding:6px 9px;border:1px solid rgba(148,163,184,.16);border-radius:7px;background:#0a111d;color:#93a4b8;font-size:9px}.hmb-finish-look__status[data-tone="error"]{border-color:rgba(251,113,133,.48);color:#fda4af}.hmb-finish-look__status[data-tone="success"]{border-color:rgba(52,211,153,.4);color:#6ee7b7}
      .hmb-finish-look{--hmb-shot-accent:#64748B;--hmb-shot-rgb:100,116,139;--hmb-shot-deep:#334155;--hmb-shot-soft:#CBD5E1;--hmb-shot-line:rgba(100,116,139,.4);--hmb-shot-glow:rgba(100,116,139,.08);--hmb-accent:var(--hmb-shot-accent);--hmb-soft:var(--hmb-shot-soft);border-color:var(--hmb-shot-line);background:radial-gradient(circle at 8% -24%,var(--hmb-shot-glow),transparent 42%),linear-gradient(180deg,#0b1020,var(--hmb-bg));box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 8px 24px rgba(0,0,0,.24),0 0 18px var(--hmb-shot-glow)}.hmb-finish-look[data-shot-number="1"]{--hmb-shot-accent:#F472B6;--hmb-shot-rgb:244,114,182;--hmb-shot-deep:#BE185D;--hmb-shot-soft:#FBCFE8;--hmb-shot-line:rgba(244,114,182,.5);--hmb-shot-glow:rgba(244,114,182,.2)}.hmb-finish-look[data-shot-number="2"]{--hmb-shot-accent:#3B82F6;--hmb-shot-rgb:59,130,246;--hmb-shot-deep:#1D4ED8;--hmb-shot-soft:#DBEAFE;--hmb-shot-line:rgba(59,130,246,.5);--hmb-shot-glow:rgba(59,130,246,.2)}.hmb-finish-look[data-shot-number="3"]{--hmb-shot-accent:#10B981;--hmb-shot-rgb:16,185,129;--hmb-shot-deep:#047857;--hmb-shot-soft:#D1FAE5;--hmb-shot-line:rgba(16,185,129,.5);--hmb-shot-glow:rgba(16,185,129,.2)}.hmb-finish-look[data-shot-number="4"]{--hmb-shot-accent:#8B5CF6;--hmb-shot-rgb:139,92,246;--hmb-shot-deep:#6D28D9;--hmb-shot-soft:#EDE9FE;--hmb-shot-line:rgba(139,92,246,.5);--hmb-shot-glow:rgba(139,92,246,.2)}.hmb-finish-look[data-shot-number="5"]{--hmb-shot-accent:#EAB308;--hmb-shot-rgb:234,179,8;--hmb-shot-deep:#A16207;--hmb-shot-soft:#FEF3C7;--hmb-shot-line:rgba(234,179,8,.5);--hmb-shot-glow:rgba(234,179,8,.2)}
      .hmb-finish-look__topbar{border-bottom-color:var(--hmb-shot-line);background:linear-gradient(90deg,rgba(var(--hmb-shot-rgb),.2),rgba(9,12,22,.98))}.hmb-finish-look__mark{border-color:var(--hmb-shot-line);background:rgba(var(--hmb-shot-rgb),.13);color:var(--hmb-shot-soft);box-shadow:0 0 12px var(--hmb-shot-glow)}.hmb-finish-look__section{border-color:rgba(var(--hmb-shot-rgb),.28)}.hmb-finish-look__section-header{background:linear-gradient(90deg,rgba(var(--hmb-shot-rgb),.13),transparent)}.hmb-finish-look__section-header h2,.hmb-finish-look__subhead{color:var(--hmb-shot-soft)}.hmb-finish-look input:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus,.hmb-finish-look select:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus,.hmb-finish-look button:not(:where([data-hmb-native-identity] *,[data-hmb-native-actions] *)):focus-visible{border-color:var(--hmb-shot-accent);box-shadow:0 0 0 1px var(--hmb-shot-line)}.hmb-finish-look__tab.is-active{border-color:var(--hmb-shot-accent);background:rgba(var(--hmb-shot-rgb),.2);color:var(--hmb-shot-soft)}.hmb-finish-look__actions .is-primary{border-color:var(--hmb-shot-accent);background:rgba(var(--hmb-shot-rgb),.22)}
      .hmb-finish-look__shot-shell{flex:0 1 210px;width:210px;min-width:120px;max-width:210px;display:flex;align-items:center;gap:7px}.hmb-finish-look__shot-select{width:100%;height:44px;padding:0 10px;border:1px solid var(--hmb-shot-line);border-radius:7px;outline:none;background:linear-gradient(180deg,rgba(var(--hmb-shot-rgb),.14),rgba(8,15,27,.96));color:var(--hmb-shot-soft);box-shadow:0 0 10px var(--hmb-shot-glow);font-size:13px;font-weight:800;line-height:normal}.hmb-finish-look__shot-select option{background:#0b1020;color:#e8eef7}.hmb-finish-look__shot-select:disabled{border-color:rgba(100,116,139,.28);background:#0b111c;color:#7c8a9d;box-shadow:none;opacity:.78}.hmb-finish-look__bound-badge,.hmb-finish-look__remote-badge{padding:4px 7px;border-radius:999px;font-size:8px;font-weight:950;letter-spacing:.12em;white-space:nowrap}.hmb-finish-look__bound-badge{border:1px solid var(--hmb-shot-line);background:rgba(var(--hmb-shot-rgb),.2);color:var(--hmb-shot-soft);box-shadow:0 0 10px var(--hmb-shot-glow)}
      .hmb-finish-look{--hmb-mode-rgb:var(--hmb-shot-rgb);--hmb-mode-soft:var(--hmb-shot-soft);border-color:rgba(var(--hmb-mode-rgb),.5)}.hmb-finish-look__topbar{border-bottom-color:rgba(var(--hmb-mode-rgb),.48);background:linear-gradient(90deg,rgba(var(--hmb-mode-rgb),.24),rgba(9,12,22,.98));cursor:default}.hmb-finish-look__mark{border-color:rgba(var(--hmb-mode-rgb),.62);background:rgba(var(--hmb-mode-rgb),.15);color:var(--hmb-mode-soft)}.hmb-finish-look__heading b{font-weight:800}.hmb-finish-look__heading em{margin-top:1px;color:rgba(var(--hmb-mode-rgb),.82);font-size:8px;font-style:normal;font-weight:750}
      @container(max-width:780px){.hmb-finish-look__heading span{display:none}.hmb-finish-look__shot-shell{flex-basis:210px;width:210px}.hmb-finish-look__bound-badge,.hmb-finish-look__remote-badge{padding-inline:5px;font-size:7px}}@container(max-width:680px){.hmb-finish-look__content{grid-template-columns:1fr}.hmb-finish-look__topbar{gap:9px;padding-inline:10px}.hmb-finish-look__shot-shell{flex:1 1 auto;width:auto;max-width:none}.hmb-finish-look__bound-badge{display:none}}@container(max-width:500px){.hmb-finish-look__heading{display:flex}.hmb-finish-look__heading span,.hmb-finish-look__heading em,.hmb-finish-look__bound-badge{display:none}.hmb-finish-look__mark{display:none}.hmb-finish-look__shot-shell{min-width:0}}@container(max-width:400px){.hmb-finish-look__grid{grid-template-columns:repeat(3,minmax(0,1fr))}.hmb-finish-look__remote-badge{display:none}}
      .hmb-finish-look{display:flex;flex-direction:column;min-width:0;min-height:0;max-height:100%}.hmb-finish-look__topbar{position:relative;top:auto;flex:0 0 68px}.hmb-finish-look__scroll{flex:1 1 0;min-width:0;min-height:0;height:auto;max-height:none;overflow:auto}.hmb-finish-look__content{min-width:0;min-height:0}
      .hmb-finish-look__shot-tabs{flex:0 0 auto;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;padding:9px 10px 0;min-width:0}.hmb-finish-look__shot-tab{min-width:0;--tab:#F472B6}.hmb-finish-look__shot-tab[data-shot-number="2"]{--tab:#3B82F6}.hmb-finish-look__shot-tab[data-shot-number="3"]{--tab:#10B981}.hmb-finish-look__shot-tab[data-shot-number="4"]{--tab:#8B5CF6}.hmb-finish-look__shot-tab[data-shot-number="5"]{--tab:#EAB308}
      .hmb-finish-look__shot-tab button{display:flex;align-items:center;gap:7px;min-width:0;width:100%;height:42px;padding:6px 8px;border:1px solid color-mix(in srgb,var(--tab) 34%,transparent);border-radius:7px;background:color-mix(in srgb,var(--tab) 6%,#080f1b);color:#aebed0;font-size:10px;font-weight:750;text-align:left}.hmb-finish-look__shot-tab button[aria-pressed="true"]{border-color:var(--tab);background:color-mix(in srgb,var(--tab) 23%,#080f1b);color:var(--hmb-text);box-shadow:inset 3px 0 var(--tab),0 0 10px color-mix(in srgb,var(--tab) 18%,transparent)}.hmb-finish-look__shot-tab span{flex:0 0 auto;color:var(--tab);font-size:10px}.hmb-finish-look__shot-tab b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
      @container(max-width:460px){.hmb-finish-look__shot-tabs{grid-template-columns:repeat(3,minmax(0,1fr))}.hmb-finish-look__shot-tab button{padding:5px;gap:4px}}
      .hmb-finish-look__native-identity,.hmb-finish-look__native-actions{display:none;min-width:0;--node-header-text:#e8eef7}
      .hmb-finish-look[data-hmb-native-header=active]{border:0;border-radius:0;box-shadow:none}
      .hmb-finish-look[data-hmb-native-header=active] .hmb-finish-look__mark,.hmb-finish-look[data-hmb-native-header=active] .hmb-finish-look__heading{display:none}
      .hmb-finish-look[data-hmb-native-header=active] .hmb-finish-look__native-identity{display:flex;align-items:center;flex:1 1 auto}
      .hmb-finish-look[data-hmb-native-header=active] .hmb-finish-look__native-actions{display:flex;align-items:center;flex:0 0 auto}
      .hmb-finish-look__native-identity>div{min-width:0;max-width:100%}
      .hmb-finish-look__shot-tab[data-render-locked="true"]{filter:grayscale(1)!important}
.hmb-finish-look :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmb-finish-look__shot-tab[data-render-locked="true"] button{--tab:#94a3b8;color:#e2e8f0}.hmb-finish-look__shot-tab[data-render-locked="true"] small{color:#e2e8f0}.hmb-finish-look[data-render-locked="true"] .hmb-finish-look__content{filter:grayscale(1)}
      .hmb-finish-look [data-finish-selection-status]{color:#86efac;white-space:nowrap}.hmb-finish-look[data-render-locked="true"] [data-finish-selection-status]{color:#e2e8f0}.hmb-finish-look [data-finish-selection-status]:empty{display:none}
      .hmb-finish-look :is([data-finish-shot],select,input):enabled:active{outline:2px solid var(--hmb-shot-line,#8bbaff);outline-offset:-2px;transition:none}
      .hmb-finish-look__shot-tab small{color:#e2e8f0;font-weight:750;line-height:1.2;min-width:2em}
      .hmb-finish-look__shot-tab[data-render-locked="true"] small{min-width:4em;overflow-wrap:anywhere}
      @container(max-width:640px){.hmb-finish-look__shot-tab[data-checked="true"] button{padding-inline:2px;gap:2px}.hmb-finish-look__shot-tab[data-render-locked="true"] small{min-width:3.2em}}
      .hmb-finish-look__shot-tab[data-checked="true"]:not([data-render-locked="true"]) small{color:#86efac}
      .hmb-finish-look[data-shot-bound="true"] [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
      [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}[data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
    </style>
    <div class="hmb-finish-look nodrag" data-render-locked="${renderLocked}" data-language="${state.language}" data-remote-connected="${remoteLocked ? "true" : "false"}" data-shot-number="${paletteShotNumber}" data-shot-bound="${shotBound ? "true" : "false"}" data-workspace-mode="finish" tabindex="0">
        <header class="hmb-finish-look__topbar group"><div class="hmb-finish-look__mark" aria-hidden="true">${headerMark}</div><div class="hmb-finish-look__heading"><b>${hmbEscape(headerTitle)}</b><span>${hmbEscape(headerSubtitle)}</span></div><div class="hmb-finish-look__native-identity" data-hmb-native-identity></div><div class="hmb-finish-look__native-actions nodrag" data-hmb-native-actions></div><label class="hmb-finish-look__shot-shell nodrag" data-no-finish-toggle${managed ? " hidden" : ""}><select class="hmb-finish-look__shot-select nodrag" data-shot-selector aria-label="샷"${shotOptions.length ? "" : " disabled"}>${hmbFinishLookShotOptionsMarkup(state)}</select><small data-finish-selection-status>${finishShotStatus(state)}</small></label><span class="hmb-finish-look__bound-badge" data-shot-bound-badge${shotBound ? "" : " hidden"}>${hmbEscape(t.bound)}</span><span class="hmb-finish-look__remote-badge"${remoteLocked ? "" : " hidden"}>REMOTE</span></header>
        <nav class="hmb-finish-look__shot-tabs nodrag" aria-label="샷 목록"${managed ? "" : " hidden"}>${tabs}</nav>
      <div class="hmb-finish-look__scroll nodrag">
        <main class="hmb-finish-look__content">
          <section class="hmb-finish-look__section" data-finish-section="beauty"><header class="hmb-finish-look__section-header"><h2>${hmbEscape(t.beauty)}</h2><label class="hmb-finish-look__enable"><input type="checkbox" data-enable="beauty"${beauty.enabled ? " checked" : ""}${!hmbFinishLookCanEdit(state) ? " disabled" : ""}><span>${hmbEscape(t.enable)}</span></label></header><div class="hmb-finish-look__section-body"><div class="hmb-finish-look__subhead">${hmbEscape(t.primary)}</div><div class="hmb-finish-look__grid">${hmbNumericField("beauty.soften_shadows", t.softenShadows, beauty.soften_shadows, beautyDisabled)}${hmbNumericField("beauty.shadow_threshold", t.shadowThreshold, beauty.shadow_threshold, beautyDisabled)}${hmbNumericField("beauty.saturation", t.saturation, beauty.saturation, beautyDisabled)}${hmbNumericField("beauty.brightness", t.brightness, beauty.brightness, beautyDisabled)}</div><div class="hmb-finish-look__subhead">${hmbEscape(t.advanced)}</div><div class="hmb-finish-look__grid">${hmbNumericField("beauty.glow_brightness", t.glowBrightness, beauty.glow_brightness, beautyDisabled)}${hmbNumericField("beauty.glow_threshold", t.glowThreshold, beauty.glow_threshold, beautyDisabled)}${hmbNumericField("beauty.glow_width", t.glowWidth, beauty.glow_width, beautyDisabled)}${hmbNumericField("beauty.soft_focus", t.softFocus, beauty.soft_focus, beautyDisabled)}${hmbNumericField("beauty.blur_amount", t.blurAmount, beauty.blur_amount, beautyDisabled)}${hmbNumericField("beauty.pore_size", t.poreSize, beauty.pore_size, beautyDisabled)}${hmbNumericField("beauty.reduce_shine", t.reduceShine, beauty.reduce_shine, beautyDisabled)}</div></div></section>
        </main>
        <div class="hmb-finish-look__status" data-status role="status" aria-live="polite" data-tone="neutral">${hmbEscape(t.ready)}</div>
      </div>
    </div>`;
}

export function hmbRenderFinishLookWidget(input = {}) {
  const state = hmbNormalizeFinishLookWidgetValue(input);
  return hmbScopeWidgetStyleMarkup(hmbRenderFinishLook(state), ".hmb-finish-look");
}

function hmbNodeRoot(container) {
  let current = container?.parentElement || null;
  for (let depth = 0; current && depth < 16; depth += 1, current = current.parentElement) {
    const className = String(current.className || "").toLowerCase();
    const testId = String(current.getAttribute?.("data-testid") || "").toLowerCase();
    if (className.includes("react-flow__node") || testId === "node") return current;
    if (className.includes("react-flow__pane") || className.includes("react-flow__viewport")) return null;
  }
  return null;
}

function hmbFitFinishLookHost(container, header) {
  const node = hmbNodeRoot(container);
  const view = container.ownerDocument?.defaultView;
  if (!node || !view?.ResizeObserver) return;
  const style = container.style;
  const before = style.getPropertyValue("max-height");
  const priority = style.getPropertyPriority("max-height");
  let applied = null, queued = false, closed = false;
  let active = Boolean(header?.active);
  function fit() {
    queued = false;
    if (closed || !node.offsetHeight || !container.isConnected) return;
    const bounds = node.getBoundingClientRect();
    if (!bounds.height) return;
    const rect = container.getBoundingClientRect();
    // A content-sized shell follows its child. Capping the child in response
    // to that shell would make both shrink another 16px on every resize.
    if (rect.bottom <= bounds.bottom && node.computedStyleMap?.().get("height")?.value === "auto") return;
    const scale = bounds.height / node.offsetHeight;
    const next = Math.max(120, Math.round((bounds.bottom - rect.top) / scale) - 16) + "px";
    if (style.getPropertyValue("max-height") === next) return;
    style.setProperty("max-height", next);
    applied = next;
  }
  function schedule() {
    if (closed || queued) return;
    queued = true;
    view.queueMicrotask(fit);
  }
  function headerChanged(event) {
    const next = event.detail?.active === true;
    if (event.target !== container || active === next) return;
    active = next;
    schedule();
  }
  // Portalling moves the top edge without necessarily resizing the node.
  // Measure after the commit, before paint, and never observe our own cap.
  const observer = new view.ResizeObserver(fit);
  observer.observe(node);
  // A sibling can take space from the allocated stack row while the outer
  // node stays the same size. Auto rows follow this widget, so skip those.
  const row = container.closest?.("[data-stack-row]");
  if (row?.style.height && row.style.height !== "auto" && node.contains(row)) observer.observe(row);
  container.addEventListener("hmb-color-lut-header-state", headerChanged);
  schedule();
  return () => {
    closed = true;
    observer.disconnect();
    container.removeEventListener("hmb-color-lut-header-state", headerChanged);
    if (applied !== null && style.getPropertyValue("max-height") === applied) {
      if (before) style.setProperty("max-height", before, priority);
      else style.removeProperty("max-height");
    }
  };
}

function hmbNodeSelected(root) {
  if (!root) return false;
  if (root.classList?.contains("selected")) return true;
  if (String(root.getAttribute?.("aria-selected") || "").toLowerCase() === "true") return true;
  if (String(root.getAttribute?.("data-selected") || "").toLowerCase() === "true") return true;
  return Boolean(root.querySelector?.(
    ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
  ));
}

function hmbEditingTarget(event) {
  return Boolean(event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (hmbEditingTarget(event)) return false;
  if (!hmbNodeSelected(hmbNodeRoot(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

function hmbGetPath(root, path) {
  return String(path || "").split(".").reduce((value, key) => value?.[key], root);
}

function hmbSetPath(root, path, value) {
  const keys = String(path || "").split(".");
  let target = root;
  for (const key of keys.slice(0, -1)) target = target[key];
  target[keys.at(-1)] = value;
}

function hmbSetStatus(container, message, tone = "neutral", detail = message) {
  const status = container?.querySelector?.("[data-status]");
  if (!status) return false;
  const text = tone === "error" && !/[가-힣]/.test(message)
    ? "Finish Look 변경을 적용하지 못했습니다. 연결 상태를 확인하세요." : String(message || "");
  const title = tone === "error" ? String(detail || "") : "";
  if (status.title !== title) status.title = title;
  if (status.textContent !== text) status.textContent = text;
  hmbSetFinishLookAttribute(status, "data-tone", tone);
  return true;
}

const HMB_FINISH_LOOK_FOCUS_KEYS = [
  "data-finish-step", "data-enable", "data-finish-shot", "data-shot-selector",
];
const HMB_FINISH_LOOK_FOCUS_SELECTOR = HMB_FINISH_LOOK_FOCUS_KEYS.map((key) => `[${key}]`).join(",");

function hmbHasFinishLookControl(element) {
  return element?.matches?.(HMB_FINISH_LOOK_FOCUS_SELECTOR)
    || Boolean(element?.querySelector?.(HMB_FINISH_LOOK_FOCUS_SELECTOR));
}

export function hmbCaptureFinishLookView(container, replaced = container, view = {}) {
  const scroll = container?.querySelector?.(".hmb-finish-look__scroll");
  if (scroll && view.top === undefined
    && (replaced === container || replaced === scroll || replaced?.contains?.(scroll))) {
    view.top = scroll.scrollTop;
    view.left = scroll.scrollLeft;
  }
  if (view.focus || (replaced !== container && !hmbHasFinishLookControl(replaced))) return view;
  const active = container?.ownerDocument?.activeElement
    || (typeof document !== "undefined" ? document.activeElement : null);
  if (active && (replaced === active || replaced?.contains?.(active))) {
    for (const key of HMB_FINISH_LOOK_FOCUS_KEYS) {
      if (active.hasAttribute?.(key)) {
        view.focus = { key, value: active.getAttribute(key) };
        break;
      }
    }
  }
  return view;
}

export function hmbRestoreFinishLookView(container, view) {
  if (!container || !view) return;
  if (view.focus) {
    const { key, value } = view.focus;
    const candidate = Array.from(container.querySelectorAll?.(`[${key}]`) || [])
      .find((control) => control.getAttribute?.(key) === value);
    if (candidate && !candidate.disabled) {
      try { candidate.focus?.({ preventScroll: true }); }
      catch (_error) { candidate.focus?.(); }
    }
  }
  if (Number.isFinite(view.top) && Number.isFinite(view.left)) {
    const scroll = container.querySelector?.(".hmb-finish-look__scroll");
    if (scroll) {
      scroll.scrollTop = view.top;
      scroll.scrollLeft = view.left;
    }
  }
}

function hmbFinishLookShotKey(state) {
  return state?.shot?.shot_uuid
    ? `${state.shot.channel_uuid}\u001f${state.shot.shot_uuid}` : HMB_FINISH_LOOK_ONLY_SHOT_VALUE;
}

function hmbFinishLookTransportTargetKey(state) {
  return state?.shot?.shot_uuid ? hmbFinishLookShotKey(state) : "__standalone__";
}

function hmbMorphFinishLook(current, desired, beforeRemove, drag) {
  if (!current || !desired) return;
  if (current.nodeType !== desired.nodeType || current.nodeName !== desired.nodeName) {
    if (current.nodeType === 1) beforeRemove(current);
    current.replaceWith(desired.cloneNode(true));return;
  }
  if (current.nodeType === 3) {if(current.nodeValue!==desired.nodeValue)current.nodeValue=desired.nodeValue;return;}
  if (current.nodeType !== 1) return;
  if (drag && (current === drag.input || current === drag.output)) return;
  // React owns the portal children; morphology must retain their slot and subtree.
  if (current.hasAttribute("data-hmb-native-identity") || current.hasAttribute("data-hmb-native-actions")) return;
  for(const attribute of Array.from(current.attributes))if(!desired.hasAttribute(attribute.name))current.removeAttribute(attribute.name);
  for(const attribute of Array.from(desired.attributes))if(current.getAttribute(attribute.name)!==attribute.value)current.setAttribute(attribute.name,attribute.value);
  if (current.tagName === "INPUT") {
    if(current.type === "checkbox" && current.checked!==desired.checked)current.checked=desired.checked;
    if(current.type !== "checkbox" && current.value!==desired.value)current.value=desired.value;
  }
  const wanted=Array.from(desired.childNodes);
  for(let index=0;index<wanted.length;index++){
    if(current.childNodes[index])hmbMorphFinishLook(current.childNodes[index],wanted[index],beforeRemove,drag);
    else current.appendChild(wanted[index].cloneNode(true));
  }
  while(current.childNodes.length>wanted.length){
    const removed = current.lastChild;
    if (removed.nodeType === 1) beforeRemove(removed);
    removed.remove();
  }
}

function hmbNativeUiImplementation(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  const incoming = props || container.__hmbFinishLookLatestProps || {};
  if (typeof container.__hmbFinishLookCleanupProxy !== "function") {
    container.__hmbFinishLookCleanupProxy = () => container.__hmbFinishLookCleanup?.();
  }
  if (typeof container.__hmbFinishLookCleanup === "function") {
    container.__hmbFinishLookApplyProps?.(incoming);
    return {
      cleanup: container.__hmbFinishLookCleanupProxy,
      update(nextProps) { container.__hmbFinishLookApplyProps?.(nextProps || {}); },
    };
  }

  let state = hmbNormalizeFinishLookWidgetValue(incoming);
  let disposed = false;
  let nativeHeader = null;
  let renderedRoot = null;
  let renderedScroll = null;
  let renderedChrome = "";
  let listenerCleanups = [];
  let publicationOwner = 0;
  let pendingShot = null;
  let releaseFit;
  let queuedTab = null;
  let tabFrame = 0;
  let tabTimer = 0;
  let uiClock=hmbFinishLookUITransport(incoming);
  let sliderDrag = null;
  let releaseTimer = 0;
  // The same native range is reused for every Shot. Invalidate a gesture
  // permanently if its owner changes, even when that owner later returns.
  const currentDrag = () => {
    const drag = sliderDrag;
    if (!drag || drag.cancelled) return null;
    if (drag.key !== hmbFinishLookTransportTargetKey(state)
        || drag.session !== uiClock?.session_id
        || drag.revision !== uiClock?.target_revisions[drag.key]
        || drag.original !== hmbGetPath(state.finish_look, drag.path)
        || !hmbFinishLookFieldEnabled(state, drag.path)) {
      drag.cancelled = true;
      return null;
    }
    return drag;
  };
  let transportEnabled=Boolean(uiClock),transportEpoch="",transportSequence=0,transportFlight=null;
  let transportQueue=[],transportFrames=[],transportTimer=0,transportFallback=0;
  let transportFailureNotice="", transportFailureDetail="";
  const retiredSessions=new Set();
  const transportId=()=>globalThis.crypto?.randomUUID?.() || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  const transportClient=transportId();
  container.__hmbFinishLookLatestProps = incoming;

  const clearListeners = () => {
    for (const cleanup of listenerCleanups.splice(0)) {
      try { cleanup(); } catch (_error) {}
    }
  };
  const bind = (target, eventName, handler, options) => {
    if (!target?.addEventListener) return;
    target.addEventListener(eventName, handler, options);
    listenerCleanups.push(() => target.removeEventListener?.(eventName, handler, options));
  };
  const cloneState = () => hmbNormalizeFinishLookWidgetValue(hmbFinishLookPublication(state));
  let confirmedState=cloneState();
  const tabWindow=container.ownerDocument?.defaultView;
  const cancelQueuedTab=()=>{queuedTab=null;if(tabFrame){tabWindow?.cancelAnimationFrame?.(tabFrame);tabFrame=0;}clearTimeout(tabTimer);tabTimer=0;};
  const flushQueuedTab=()=>{
    const queued=queuedTab;cancelQueuedTab();return queued && !disposed ? queued.send() : true;
  };
  const clearTransportSchedule=()=>{
    for(const frame of transportFrames)tabWindow?.cancelAnimationFrame?.(frame);transportFrames=[];
    clearTimeout(transportFallback);transportFallback=0;
  };
  const retainTransportProps=(nextProps)=>{
    const value={...hmbFinishLookPublication(state),...(uiClock?{ui_transport:uiClock}:{})};
    container.__hmbFinishLookLatestProps={...nextProps,value,parameterValue:value,defaultValue:value};
  };
  const rejectTransportDraft=(message, detail=message)=>{
    if(message){transportFailureNotice=String(message); transportFailureDetail=String(detail);}
    if(transportQueue.some(command=>command.operation==="edit"))container.__hmbFinishLookUnappliedDraft=transportQueue.filter(command=>command.operation==="edit").map(command=>structuredClone(command.payload));
    transportQueue=[];clearTransportSchedule();pendingShot=null;state=hmbNormalizeFinishLookWidgetValue(confirmedState);
    retainTransportProps(container.__hmbFinishLookLatestProps || {});remount();
    if(message)hmbSetStatus(container,message,"error",detail);
  };
  const queueTransportRefresh=()=>{
    if(disposed || transportFlight?.operation==="refresh" || transportQueue.some(command=>command.operation==="refresh"))return;
    transportQueue.unshift({operation:"refresh",payload:cloneState(),request_id:transportId()});
    scheduleTransport(false);
  };
  const dispatchTransport=()=>{
    clearTransportSchedule();if(disposed || transportFlight || !transportQueue.length)return;
    if(!transportEpoch && transportQueue[0].operation!=="refresh")transportQueue.unshift({operation:"refresh",payload:cloneState(),request_id:transportId()});
    const command=transportQueue.shift(),key=hmbFinishLookTransportTargetKey(command.payload);
    if(command.operation!=="refresh" && (!uiClock || !Object.hasOwn(uiClock.target_revisions,key))){rejectTransportDraft("선택한 샷이 삭제되었거나 사용할 수 없습니다.");queueTransportRefresh();return;}
    command.sequence=++transportSequence;
    const envelope={schema:"hmb-finish-ui-transport",version:1,operation:command.operation,session_id:uiClock?.session_id || "",base_revision:uiClock?.revision || 0,
      base_target_revision:command.baseTarget ?? uiClock?.target_revisions[key] ?? 0,client_id:transportClient,client_epoch:transportEpoch,request_id:command.request_id,sequence:command.sequence};
    command.envelope=envelope;transportFlight=command;
    const failed=error=>{
      if(disposed || transportFlight!==command)return;
      if(command.operation==="edit")container.__hmbFinishLookUnappliedDraft=[structuredClone(command.payload)];
      clearTimeout(transportTimer);transportFlight=null;rejectTransportDraft(String(error?.message || "Finish Look 상태 확인에 실패했습니다."));
      if(command.operation!=="refresh")queueTransportRefresh();
    };
    transportTimer=setTimeout(()=>failed(new Error("Finish Look 응답을 확인하지 못했습니다. 현재 상태를 다시 조회합니다.")),15000);
    try{
      const onChange=container.__hmbFinishLookLatestProps?.onChange;
      if(typeof onChange!=="function")throw new Error("Finish Look state transport is unavailable.");
      const result=onChange({...hmbFinishLookPublication(command.payload),ui_transport:envelope});
      if(result && typeof result.then==="function")Promise.resolve(result).catch(failed);
    }catch(error){failed(error);}
  };
  function scheduleTransport(deferred){
    if(disposed || transportFlight)return;
    if(!deferred){dispatchTransport();return;}
    clearTransportSchedule();
    // Keep the prepared editor's first paint ahead of host serialization,
    // without waiting for a second display frame. Hidden tabs use the fallback.
    if(tabWindow?.requestAnimationFrame)transportFrames.push(tabWindow.requestAnimationFrame(()=>{
      clearTimeout(transportFallback);transportFallback=setTimeout(dispatchTransport,0);
    }));
    transportFallback=setTimeout(dispatchTransport,120);
  }
  const enqueueTransport=(payload,tabOnly)=>{
    const command={operation:tabOnly?"select":"edit",payload:hmbFinishLookPublication(payload),request_id:transportId(),baseTarget:uiClock?.target_revisions[hmbFinishLookTransportTargetKey(payload)] ?? 0};
    if(tabOnly && transportQueue.at(-1)?.operation==="select")transportQueue.pop();
    transportQueue.push(command);scheduleTransport(tabOnly);return true;
  };
  const receiveTransport=(nextProps,nextState)=>{
    const meta=hmbFinishLookUITransport(nextProps),raw=hmbRecord(hmbRawWidgetValue(nextProps).ui_transport);
    if(!transportEnabled && !meta)return false;
    transportEnabled=true;
    const matches=Boolean(meta && transportFlight && meta.client_id===transportClient && meta.request_id===transportFlight.request_id && meta.sequence===transportFlight.sequence);
    if(!meta){
      retainTransportProps(nextProps);
      // The host may briefly echo its outgoing command before Python publishes
      // the authoritative reply. Delivery alone never acknowledges the editor.
      if(raw.client_id===transportClient && raw.request_id===transportFlight?.request_id)return true;
      queueTransportRefresh();return true;
    }
    const sessionChanged = uiClock && meta.session_id !== uiClock.session_id;
    if(sessionChanged){
      if(retiredSessions.has(meta.session_id)){retainTransportProps(nextProps);return true;}
      if(!(matches && transportFlight.operation==="refresh" && ["refreshed","duplicate"].includes(meta.status))){
        retainTransportProps(nextProps);
        if(matches){clearTimeout(transportTimer);transportFlight=null;transportEpoch="";rejectTransportDraft("Finish Look 세션이 변경되어 현재 상태를 확인합니다.");}
        queueTransportRefresh();return true;
      }
      retiredSessions.add(uiClock.session_id);transportEpoch="";
    }
    if(uiClock && meta.session_id===uiClock.session_id && meta.revision<uiClock.revision){
      retainTransportProps(nextProps);
      if(matches){clearTimeout(transportTimer);transportFlight=null;rejectTransportDraft();queueTransportRefresh();}
      return true;
    }
    const sameRevision=uiClock && meta.session_id===uiClock.session_id && meta.revision===uiClock.revision;
    // Render status changes independently of authored Finish Look revisions.
    const statusChanged = sameRevision && (
      JSON.stringify(nextState.shot_edit_locks) !== JSON.stringify(confirmedState.shot_edit_locks)
      || JSON.stringify(nextState.verified_shots) !== JSON.stringify(confirmedState.verified_shots));
    if (statusChanged) {
      copyShotStatus(confirmedState, nextState);
      copyShotStatus(state, nextState);
    }
    if(sameRevision && JSON.stringify(nextState)!==JSON.stringify(confirmedState)
      && !(matches && transportFlight.operation==="refresh" && ["refreshed","duplicate"].includes(meta.status))){
      if (statusChanged) remount();
      retainTransportProps(nextProps);queueTransportRefresh();return true;
    }
    if(sameRevision && !matches && JSON.stringify(nextState)===JSON.stringify(confirmedState)){
      if (statusChanged) remount();
      uiClock=meta;retainTransportProps(nextProps);return true;
    }
    const completed=matches?transportFlight:null;
    if(completed){clearTimeout(transportTimer);transportFlight=null;transportEpoch=meta.client_epoch || transportEpoch;}
    uiClock=meta;confirmedState=hmbNormalizeFinishLookWidgetValue(nextState);
    // A release may have been queued behind the refresh confirming a new
    // instance. Its shot IDs and revision numbers can match the old instance.
    if (sessionChanged && transportQueue.some(command => command.operation === "edit")) {
      rejectTransportDraft(hmbFinishLookTransportFailureMessage("stale_session", "ko"));
      return true;
    }
    const failed=completed && !["accepted","refreshed","duplicate"].includes(meta.status);
    if(failed){
      if(completed.operation==="edit")container.__hmbFinishLookUnappliedDraft=[structuredClone(completed.payload)];
      if(["stale_client","stale_session"].includes(meta.status))transportEpoch="";
      rejectTransportDraft(hmbFinishLookTransportFailureMessage(meta.status, "ko"),
        hmbFinishLookTransportFailureMessage(meta.status, nextState.language));
      retainTransportProps(nextProps);
      if(["stale_client","stale_session"].includes(meta.status))queueTransportRefresh();
      return true;
    }
    // The legacy selector rebinds the same authored document. Preserve a
    // queued edit or drag only when that exact document and UUID come back.
    const legacyRebound = completed?.operation === "select" && !completed.payload.shot_manager
      && !nextState.shot_manager && hmbFinishLookTransportTargetKey(completed.payload) === hmbFinishLookTransportTargetKey(nextState)
      && JSON.stringify(completed.payload.finish_look) === JSON.stringify(nextState.finish_look);
    if (completed?.operation === "edit" || legacyRebound) {
      if (!legacyRebound) transportFailureNotice="";
      const key=hmbFinishLookTransportTargetKey(completed.payload);
      // A previous local edit may finish while the next gesture is in progress.
      if (sliderDrag?.key === key && sliderDrag.revision === completed.envelope.base_target_revision
          && sliderDrag.original === hmbGetPath(completed.payload.finish_look, sliderDrag.path)) {
        sliderDrag.revision = meta.target_revisions[key];
      }
      for(const queued of transportQueue)if(queued.operation==="edit" && hmbFinishLookTransportTargetKey(queued.payload)===key && queued.baseTarget===completed.envelope.base_target_revision)queued.baseTarget=meta.target_revisions[key];
    }
    if(transportQueue.some(command=>command.operation!=="refresh" && !Object.hasOwn(meta.target_revisions,hmbFinishLookTransportTargetKey(command.payload)))){
      rejectTransportDraft("선택한 샷이 삭제되었거나 사용할 수 없습니다.");
    }
    const draft=transportQueue.filter(command=>command.operation!=="refresh").at(-1)
      || (transportFlight?.operation!=="refresh" ? transportFlight : null);
    state=draft?hmbNormalizeFinishLookWidgetValue(draft.payload):hmbNormalizeFinishLookWidgetValue(nextState);
    state.remote_connected=nextState.remote_connected;
    copyShotStatus(state,nextState);
    if(nextState.remote_connected && transportQueue.some(command=>command.operation==="edit"
      && JSON.stringify(command.payload.finish_look)!==JSON.stringify(
        hmbFinishLookTransportTargetKey(command.payload)===hmbFinishLookTransportTargetKey(nextState)
          ? nextState.finish_look : nextState.shot_documents[hmbFinishLookTransportTargetKey(command.payload)] || hmbDefaultFinishLook())))rejectTransportDraft("REMOTE 연결 중에는 Finish Look 값을 수정할 수 없습니다.");
    pendingShot=null;cancelQueuedTab();publicationOwner+=1;retainTransportProps(nextProps);remount();
    if(!transportFlight)scheduleTransport(false);
    return true;
  };

  const remount = () => {
    if (disposed) return;
    const root = container.querySelector?.(".hmb-finish-look");
    const document = container.ownerDocument;
    const canMorph = root && document?.createElement && root.childNodes;
    const scroll = root?.querySelector?.(".hmb-finish-look__scroll");
    const chrome = hmbFinishLookChromeKey(state);
    const drag = currentDrag();
    if (!(canMorph && root === renderedRoot && scroll && scroll === renderedScroll && chrome === renderedChrome
      && hmbApplyFinishLookActiveEditor(container, state, drag))) {
      const markup = hmbRenderFinishLookWidget(state);
      const view = {};
      if (canMorph) {
        const template = document.createElement("template");
        template.innerHTML = markup;
        let controlsRemoved = false;
        hmbMorphFinishLook(root, template.content.querySelector(".hmb-finish-look"), (removed) => {
          hmbCaptureFinishLookView(container, removed, view);
          controlsRemoved ||= hmbHasFinishLookControl(removed);
        }, drag);
        if (controlsRemoved) {
          clearListeners();
          installInteractions();
        }
      } else {
        hmbCaptureFinishLookView(container, container, view);
        clearListeners();
        container.innerHTML = markup;
        container.classList?.add("nodrag");
        container.setAttribute?.("data-hmb-node-delete-protected", "true");
        installInteractions();
      }
      renderedRoot = container.querySelector?.(".hmb-finish-look");
      renderedScroll = renderedRoot?.querySelector?.(".hmb-finish-look__scroll");
      renderedChrome = chrome;
      nativeHeader = hmbInstallNativeHeaderBridge(container, "HMBFinishLookLibrary", ".hmb-finish-look");
      hmbRestoreFinishLookView(container, view);
    }
    // A read-only recovery reply must not erase why an edit was rejected.
    hmbSetStatus(container, transportFailureNotice || hmbFinishLookLabels(state.language).ready,
      transportFailureNotice ? "error" : "neutral", transportFailureDetail);
  };

  const rollback = (previous, owner, error) => {
    if (disposed || owner !== publicationOwner) return;
    cancelQueuedTab();
    pendingShot = null;
    state = previous;
    const retained = hmbFinishLookPublication(state);
    container.__hmbFinishLookLatestProps = {
      ...container.__hmbFinishLookLatestProps,
      value: retained, parameterValue: retained, defaultValue: retained,
    };
    remount();
    hmbSetStatus(container, String(error?.message || error || "Publication failed."), "error");
  };

  const publish = (repaint = true, tabOnly = false) => {
    const liveProps = container.__hmbFinishLookLatestProps || {};
    if (typeof liveProps.onChange !== "function") {
      rollback(hmbNormalizeFinishLookWidgetValue(confirmedState), publicationOwner, new Error("Finish Look state transport is unavailable."));
      return false;
    }
    const owner = ++publicationOwner;
    const payload = hmbFinishLookPublication(state);
    // A queued selection or earlier edit is not authoritative until echoed by
    // the host. If several publications fail, never restore an unconfirmed view.
    // The sequenced transport restores confirmedState itself on rejection.
    const rollbackState = transportEnabled ? null : hmbNormalizeFinishLookWidgetValue(confirmedState);
    const persisted = hmbFinishLookPublication(state);
    container.__hmbFinishLookLatestProps = {
      ...liveProps,
      value: persisted,
      parameterValue: persisted,
      defaultValue: persisted,
    };
    // Paint the local selection before the host bridge can serialize or wake
    // the graph. Ordinary authoring transport remains unchanged.
    if (repaint) {if(!tabOnly || !hmbApplyFinishLookActiveEditor(container,state,currentDrag()))remount();}
    if(transportEnabled)return enqueueTransport(payload,tabOnly);
    const send=()=>{
      if(disposed || owner !== publicationOwner)return false;
      const onChange=container.__hmbFinishLookLatestProps?.onChange;
      if(typeof onChange!=="function"){
        rollback(rollbackState,owner,new Error("Finish Look state transport is unavailable."));return false;
      }
      let result;
      try{result=onChange(payload);}catch(error){rollback(rollbackState,owner,error);return false;}
      if(result && typeof result.then==="function")Promise.resolve(result).catch(error=>rollback(rollbackState,owner,error));
      return true;
    };
    if(tabOnly && tabWindow?.requestAnimationFrame){
      cancelQueuedTab();queuedTab={send};
      tabFrame=tabWindow.requestAnimationFrame(()=>{
        tabFrame=0;tabTimer=setTimeout(()=>{tabTimer=0;const queued=queuedTab;queuedTab=null;if(!disposed)queued?.send();},0);
      });
    }else send();
    return true;
  };

  const mutate = (mutator, repaint = true) => {
    if(!flushQueuedTab())return false;
    mutator(state);
    return publish(repaint);
  };

  function installInteractions() {
    const root = container.querySelector?.(".hmb-finish-look");
    if (!root) return;
    const ownerDocument = container.ownerDocument || (typeof document !== "undefined" ? document : null);
    bind(container,"click",event=>{
      const button=event.target?.closest?.("[data-finish-shot]");
      if(!button || !state.shot_manager)return;
      const shot=state.shot_catalog.shots.find(row=>row.shot_uuid===button.getAttribute("data-finish-shot"));
      if(!shot || state.shot.shot_uuid===shot.shot_uuid)return;
      const previousKey=hmbFinishLookShotKey(state);
      state.shot_documents[previousKey]=JSON.parse(JSON.stringify(state.finish_look));
      state.shot={channel_uuid:state.shot_catalog.channel_uuid,...shot};
      state.finish_look=JSON.parse(JSON.stringify(state.shot_documents[hmbFinishLookShotKey(state)] || hmbDefaultFinishLook()));
      state.shot_editor_expanded=true;
      const blockedKeys=new Set(pendingShot?.blockedKeys||[]);blockedKeys.add(previousKey);
      pendingShot={targetKey:hmbFinishLookShotKey(state),blockedKeys};publish(true,true);
    });
    // No workspace double-click handler: Finish Look remains the finish editor.
    const shotSelect = container.querySelector?.("[data-shot-selector]");
    bind(shotSelect, "change", () => {
      const option = hmbFinishLookShotOptions(state).find((item) => item.key === shotSelect?.value);
      if (!option) {
        hmbApplyFinishLookShotFeedback(container, state);
        return;
      }
      const previousKey = hmbFinishLookShotKey(state);
      state.shot = {
        channel_uuid: option.channel_uuid,
        shot_uuid: option.shot_uuid,
        number: option.number,
        name: option.name,
      };
      const blockedKeys = new Set(pendingShot?.blockedKeys || []);
      blockedKeys.add(previousKey);
      pendingShot = { targetKey: hmbFinishLookShotKey(state), blockedKeys };
      if (sliderDrag) remount();
      else hmbApplyFinishLookShotFeedback(container, state);
      // The pre-manager dropdown changes the binding, never a hidden Shot's Beauty.
      publish(false, transportEnabled);
    });
    for (const toggle of container.querySelectorAll?.("[data-enable]") || []) {
      bind(toggle, "change", () => {
        if (!hmbFinishLookCanEdit(state)) return;
        const group = toggle.getAttribute("data-enable");
        if (group !== "beauty") return;
        const enabled = Boolean(toggle.checked);
        mutate((next) => { next.finish_look[group].enabled = enabled; }, true);
      });
    }
    for (const input of container.querySelectorAll?.("[data-finish-step]") || []) {
      const path = input.getAttribute("data-finish-step");
      if (!Object.hasOwn(HMB_FINISH_LOOK_STEPS, path)) continue;
      bind(input, "pointerdown", event => {
        if (event.button !== 0 || input.disabled || !hmbFinishLookFieldEnabled(state, path)) return;
        const key = hmbFinishLookTransportTargetKey(state);
        sliderDrag = {
          input, path, key, pointerId: event.pointerId, original: hmbGetPath(state.finish_look, path),
          session: uiClock?.session_id, revision: uiClock?.target_revisions[key],
          output: container.querySelector?.(`[data-step-label="${path}"]`),
        };
      });
      const preview = () => {
        if (sliderDrag?.input === input && !currentDrag()) {
          input.value = String(hmbFinishLookStepIndex(path, hmbGetPath(state.finish_look, path)));
          return null;
        }
        if (input.disabled || !hmbFinishLookFieldEnabled(state, path)) return null;
        const value = hmbFinishLookStepValue(path, input.value);
        if (value === null) return null;
        const text = hmbFinishLookStepLabel(path, value, state.language);
        hmbSetFinishLookAttribute(input, "aria-valuetext", text);
        const activeOutput = sliderDrag?.input === input ? sliderDrag.output : null;
        const output = activeOutput?.isConnected ? activeOutput : container.querySelector?.(`[data-step-label="${path}"]`);
        if (output && output.textContent !== text) output.textContent = text;
        return value;
      };
      // Dragging is local-only. Commit once on release/keyboard change, without remounting.
      bind(input, "input", preview);
      bind(input, "change", () => {
        const requestedValue = input.value;
        if(!flushQueuedTab())return;
        input.value = requestedValue;
        const value = preview();
        if (sliderDrag?.input === input) sliderDrag = null;
        if (value === null || hmbGetPath(state.finish_look, path) === value) return;
        hmbSetPath(state.finish_look, path, value);
        hmbApplyFinishLookControlAvailability(container, state);
        publish(false);
      });
    }
    const stopInteriorInteraction = (event) => {
      if (hmbNativeHeaderTarget(event.target)) return;
      if (event.target?.closest?.("button,input,select,textarea,[role='option']")) event.stopPropagation?.();
    };
    const stopInteriorDelete = (event) => {
      if (hmbNativeHeaderTarget(event.target)) return;
      if (["Backspace", "Delete"].includes(event.key)) event.stopPropagation?.();
    };
    bind(container, "pointerdown", stopInteriorInteraction);
    bind(container, "keydown", stopInteriorDelete);
    const guardDelete = (event) => { if (!hmbNativeHeaderTarget(event.target)) hmbGuardSelectedNodeKeyboardDelete(container, event); };
    const ownerWindow = ownerDocument?.defaultView || (typeof window !== "undefined" ? window : null);
    const releaseDrag = event => {
      const drag = sliderDrag;
      if (!drag || drag.pointerId !== event.pointerId) return;
      if (event.type === "pointercancel") drag.cancelled = true;
      // Native change follows pointerup. A stationary thumb may emit no change.
      clearTimeout(releaseTimer);
      releaseTimer = setTimeout(() => {
        if (sliderDrag !== drag || disposed) return;
        sliderDrag = null;
        hmbApplyFinishLookActiveEditor(container, state);
      }, 0);
    };
    bind(ownerWindow, "pointerup", releaseDrag, true);
    bind(ownerWindow, "pointercancel", releaseDrag, true);
    bind(ownerWindow, "keydown", guardDelete, true);
  }

  container.__hmbFinishLookApplyProps = (nextProps = {}) => {
    if (disposed) return;
    if (sliderDrag && nextProps.disabled) {
      sliderDrag.cancelled = true;
      hmbApplyFinishLookActiveEditor(container, state);
    }
    const nextState = hmbNormalizeFinishLookWidgetValue(nextProps);
    if(receiveTransport(nextProps,nextState))return;
    if(JSON.stringify(nextState)===JSON.stringify(state)){
      pendingShot=null;publicationOwner+=1;cancelQueuedTab();confirmedState=hmbNormalizeFinishLookWidgetValue(nextState);
      container.__hmbFinishLookLatestProps=nextProps;return;
    }
    if (pendingShot && nextProps !== container.__hmbFinishLookLatestProps) {
      const incomingKey = hmbFinishLookShotKey(nextState);
      if (incomingKey === pendingShot.targetKey) pendingShot = null;
      else {
        const catalogOlder = nextState.shot_catalog.channel_uuid === state.shot_catalog.channel_uuid
          && Number(nextState.shot_catalog.generation || 0) < Number(state.shot_catalog.generation || 0);
        const catalog = catalogOlder ? state.shot_catalog : nextState.shot_catalog;
        const targetAvailable = (catalog.shots || []).some(
          (shot) => `${catalog.channel_uuid}\u001f${shot.shot_uuid}` === pendingShot.targetKey,
        );
        if (targetAvailable && pendingShot.blockedKeys.has(incomingKey)) {
          const statusChanged = JSON.stringify(state.shot_edit_locks) !== JSON.stringify(nextState.shot_edit_locks)
            || JSON.stringify(state.verified_shots) !== JSON.stringify(nextState.verified_shots);
          copyShotStatus(state,nextState);
          const remoteChanged = nextState.remote_connected && !state.remote_connected;
          if (remoteChanged) state.remote_connected = true;
          if (statusChanged || remoteChanged) remount();
          else hmbApplyFinishLookActiveEditor(container, state, currentDrag());
          const retained = hmbFinishLookPublication(state);
          container.__hmbFinishLookLatestProps = {
            ...nextProps, value: retained, parameterValue: retained, defaultValue: retained,
          };
          return;
        }
        pendingShot = null;cancelQueuedTab();
      }
    }
    cancelQueuedTab();
    publicationOwner += 1;
    const standaloneFeedback = !nextState.shot_manager
      && hmbFinishLookNonShotStateFingerprint(state) === hmbFinishLookNonShotStateFingerprint(nextState);
    container.__hmbFinishLookLatestProps = nextProps;
    state = nextState;
    confirmedState=hmbNormalizeFinishLookWidgetValue(nextState);
    if (!sliderDrag && standaloneFeedback && hmbApplyFinishLookShotFeedback(container, nextState)) return;
    remount();
  };
  const cleanup = () => {
    releaseFit?.();
    nativeHeader?.cleanup();
    disposed = true;
    clearTimeout(releaseTimer);
    sliderDrag = null;
    clearTransportSchedule();clearTimeout(transportTimer);transportQueue=[];transportFlight=null;
    cancelQueuedTab();
    publicationOwner += 1;
    pendingShot = null;
    clearListeners();
    container.removeAttribute?.("data-hmb-node-delete-protected");
    container.classList?.remove("nodrag");
    container.innerHTML = "";
    if (container.__hmbFinishLookCleanup === cleanup) delete container.__hmbFinishLookCleanup;
    delete container.__hmbFinishLookApplyProps;
    delete container.__hmbFinishLookLatestProps;
  };
  container.__hmbFinishLookCleanup = cleanup;
  remount();
  if (!disposed) releaseFit = hmbFitFinishLookHost(container, nativeHeader);
  return {
    cleanup: container.__hmbFinishLookCleanupProxy,
    update(nextProps) { container.__hmbFinishLookApplyProps?.(nextProps || {}); },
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
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "finish", allowControl: hmbNativeHeaderTarget });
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
  return attachHmbPanel(HMBFinishLookLibraryWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBFinishLookLibraryWidget(container, props) {
  // Stock owns the fixed height of its hidden ruler and footer handles.
  // Only the live row should start a preview or claim the header portals.
  const copy = container?.matches?.(".widget-container") && !container.closest?.("[data-stack-row]")
    && container.closest?.('[data-parameter-name="HMB_FINISH_LOOK_UI_STATE"]')
      ?.closest?.(".react-flow__node .absolute.pointer-events-none");
  if (copy && ((copy.matches(".left-0.right-0") && copy.style.visibility === "hidden")
      || copy.matches('.opacity-0[data-handle-param="HMB_FINISH_LOOK_UI_STATE"]'))) {
    return { update() {}, cleanup() {} };
  }
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
