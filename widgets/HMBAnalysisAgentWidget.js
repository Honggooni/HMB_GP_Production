const shotColors = ["#f18bbd", "#8bb6ff", "#75e0bc", "#bf9bf9", "#edca81"];
const kindLabels = {image: "이미지", video: "동영상", audio: "오디오"};
const brokerModelLabels = {
  "gemini-4-carbon": "Gemini 4 Carbon",
  "gemini-4-argon": "Gemini 4 Argon",
  "gemini-4-neon": "Gemini 4 Neon",
  "gemini-4-hydrogen": "Gemini 4 Hydrogen",
};
const categoryLabels = {
  camera: "카메라", motion: "동작", cut_timing: "컷 타이밍",
  effect_shape: "이펙트 형태", effect_timing: "이펙트 타이밍",
  composition: "구도·프레이밍", lighting_reference: "라이팅 참고", color_look: "컬러 룩",
  character_pose: "캐릭터 포즈", appearance: "캐릭터·소품 외형",
  audio_content: "대사·발음", audio_delivery: "말투·감정", audio_rhythm: "리듬·강약",
  audio_effects: "효과음·환경음", audio_timing: "시작·종료 타이밍",
};
// Match Prompt's four text fields followed by its separate VFX section.
const defaultPromptFields = Object.freeze({
  PROJECT_STYLE_LOOK: ["프로젝트 / 시퀀스 시각 방향", "프로젝트 공통 렌더 언어, 품질 기준, 스타일과 룩 연속성만 입력합니다. 대상 정체성이나 개별 장면 사실을 여기서 재정의하지 마세요."],
  SCENE_CONTEXT: ["샷 장면 / 서사 사실", "장소, 시간대, 날씨, 사건, 관계와 실제 동작, 구도, 카메라 움직임, 컷 타이밍을 입력합니다. 룩·연기·시각 효과는 각 전용 항목에 입력하세요."],
  EMOTION_INTENT: ["대상 연기 / 감정", "대상을 명시한 뒤 감정, 연기 톤, 긴장, 관계의 서브텍스트와 서사 의도를 입력합니다. 립싱크·카메라·VFX를 자동 실행하지 않습니다."],
  PRESERVED_TEXT: ["정확히 보존할 문자열 (텍스트 전용)", "한 줄에 하나씩 [Proper Noun], [Dialogue], [Lip-sync Transcript], [Lyrics], [Chant], [On-screen Text] 뒤에 정확한 원문을 입력합니다. 철자와 문장부호만 보존하며 미디어 작업을 자동 실행하지 않습니다. 기존 [Lip-sync Speech]도 변경 없이 호환됩니다."],
  VIDEO_VFX: ["영상 작업 / 립싱크 / VFX", ""],
});
const superWingsPromptFields = Object.freeze({
  PROJECT_STYLE_LOOK: ["컬러 룩", "지정 시트의 색과 원본 장면의 조명을 따릅니다. 바꿀 색이나 조명이 있으면 입력하세요."],
  SCENE_CONTEXT: ["장면 연출", "원본의 카메라와 장면 진행을 따릅니다. 바꿀 구도나 동작이 있으면 입력하세요."],
  EMOTION_INTENT: ["캐릭터 연기·감정", "원본의 연기와 감정을 따릅니다. 새 감정이 필요하면 대상과 변화를 입력하세요."],
  PRESERVED_TEXT: ["대사·보존 문구", "원문 대사와 화면 글자를 보존합니다. 생성 참고 대사 음원은 체크 없이도 지정한 화자·구간에 립싱크합니다. 입력한 대사는 전사로 사용해 단어·발음만 보정합니다. 원음의 화자·타이밍·쉼을 살려 같은 대사는 한 번만 들립니다. 무발화 지시는 해당 화자·구간에만 적용합니다. 믹스 전용 음원·음악·효과음은 입동작에서 제외합니다."],
  VIDEO_VFX: ["VFX", "비워 두면 원본과 다른 칸·참조에서 지정한 시각 효과를 따릅니다. 새 효과는 직접 지정하세요. 효과음은 사운드 구간에서 설정합니다."],
});
// A view only. Never add this key to the Prompt field map or a delivery.
const allPromptFields = "all";
const roleLabels = {before:"Prompt", after:"Agent"};
const sendLabels = {before:"Fromft 보내기", after:"Agent 보내기"};

const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
}[char]));
const dict = value => value && typeof value === "object" && !Array.isArray(value) ? value : {};
const list = value => Array.isArray(value) ? value : [];
const disabled = value => value ? " disabled" : "";
const checked = value => value ? " checked" : "";
const finiteSeconds = value => value === "" || value == null ? null :
  Number.isFinite(Number(value)) && Number(value) >= 0 ? Number(value) : null;
const MAX_ANALYSIS_RANGES = 8;

function intervalSpec(kind, source) {
  if (kind === "video") {
    const count = Number(source.frame_count);
    return Number.isSafeInteger(count) && count > 0
      ? {kind, min: 0, max: count - 1, unit: "프레임"}
      : null;
  }
  if (kind !== "audio") return null;
  const min = finiteSeconds(source.start_seconds) ?? 0;
  const end = finiteSeconds(source.end_seconds);
  const duration = finiteSeconds(source.duration_seconds);
  const max = end !== null && end > min ? end : duration !== null && duration > min ? duration : null;
  return max !== null ? {kind, min, max, unit: "초"} : null;
}

function normalizeIntervals(rows, spec) {
  if (!spec) return [];
  const value = number => spec.kind === "video" ? Math.round(number) : Math.round(number * 1000) / 1000;
  const valid = list(rows).flatMap(row => {
    if (!row || !Number.isFinite(Number(row.start)) || !Number.isFinite(Number(row.end))) return [];
    const start = value(Math.max(spec.min, Math.min(spec.max, Number(row.start))));
    const end = value(Math.max(spec.min, Math.min(spec.max, Number(row.end))));
    return end >= start && (spec.kind === "video" || end > start) ? [{start, end}] : [];
  }).sort((a, b) => a.start - b.start || a.end - b.end);
  const merged = [];
  for (const row of valid) {
    const previous = merged.at(-1);
    if (previous && row.start <= previous.end + (spec.kind === "video" ? 1 : 0)) previous.end = Math.max(previous.end, row.end);
    else merged.push({...row});
  }
  return merged.slice(0, MAX_ANALYSIS_RANGES);
}

function intervalTotal(rows, kind) {
  return rows.reduce((total, row) => total + row.end - row.start + (kind === "video" ? 1 : 0), 0);
}

function intervalMessage(rows, kind) {
  const total = intervalTotal(rows, kind);
  const quantity = kind === "video" ? `총 ${total}프레임` : `총 ${Math.round(total * 100) / 100}초 / 최대 30초`;
  return quantity;
}

function analysisIntervalMessage(rows, kind, videoRangesEnabled) {
  return kind === "video" && (!videoRangesEnabled || !rows.length)
    ? "전체 영상 분석"
    : intervalMessage(rows, kind);
}

function renderLocked(state, shot = state.shot_uuid) {
  return Boolean(shot) && list(state.shot_edit_locks).some(
    lock => lock?.channel_uuid === state.channel_uuid && lock.shot_uuid === shot);
}

function shotStatus(state, shot) {
  if (renderLocked(state, shot.shot_uuid)) return " · 로동중... 수정불가";
  if (shot.busy) return " · 분석 중";
  if (shot.needs_resend) return " · 재전송 필요";
  return shot.applied ? " · 완료" : "";
}

function canAnalyze(state, locked, pending, spec, intervals) {
  if (locked || renderLocked(state) || pending || state.busy || state.running || !state.source?.source_id ||
      !state.shot_uuid ||
      !list(state.shots).some(shot => shot?.shot_uuid === state.shot_uuid)) return false;
  return state.slot?.kind !== "audio" || Boolean(spec && intervals.length && intervalTotal(intervals, "audio") <= 30);
}

function canSend(state) {
  const {slot, source, role} = state;
  return (role === "before" || role === "after") && !state.role_conflict &&
    (!state.available_roles || list(state.available_roles).includes(role)) &&
    !state.busy && !state.running && !renderLocked(state) &&
    state.channel_uuid && state.shot_uuid && Number.isSafeInteger(state.revision) &&
    list(state.shots).some(shot => shot?.shot_uuid === state.shot_uuid && !shot.busy) &&
    source?.source_id && source.source_id === slot?.source_id && !slot.analysis_pending &&
    slot.result?.cache_key && list(state.categories).some(key => list(slot.result.observations?.[key]).length);
}

function read(props) {
  let value = props?.value ?? props?.parameterValue ?? props?.data ?? props;
  if (typeof value === "string") {
    try { value = JSON.parse(value); } catch { value = {}; }
  }
  return dict(value);
}

function previewURL(value) {
  if (typeof value !== "string" || /[\u0000-\u001f\u007f]/.test(value)) return "";
  if (/^\/(?![\\/])/.test(value)) return value;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) &&
      ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname) &&
      !url.username && !url.password ? url.href : "";
  } catch {
    return "";
  }
}

function renderPreview(source, slot) {
  const url = source.source_id ? escape([
    slot.preview_url, source.preview_url, dict(slot.preview).url, slot.preview,
  ].map(previewURL).find(Boolean) || "") : "";
  const label = escape(source.name || "선택한 미디어");
  const kind = source.kind || slot.kind;
  const fallback = `<span data-preview-fallback>${label} · 미리보기를 열 수 없습니다.</span>`;
  if (url && kind === "image") return `<img src="${url}" alt="${label}">${fallback}`;
  if (url && kind === "video") return `<video src="${url}" controls preload="metadata" aria-label="${label}"></video>${fallback}`;
  if (url && kind === "audio") return `<audio src="${url}" controls preload="none" aria-label="${label}"></audio>${fallback}`;
  return `<span>${source.name ? label : "Prompt 또는 직접 선택한 파일의 미리보기"}</span>`;
}

const style = `
  .hmb-analysis button:enabled:active{outline:2px solid #89d5ff;outline-offset:-3px}
  .react-flow__node:has(.hmb-analysis .ha-content[data-locked-shot="true"]) [data-parameter-name="HMB_ANALYSIS_FILE"]{filter:grayscale(1);pointer-events:none;interactivity:inert}
  .hmb-analysis [data-locked-shot="true"]{filter:grayscale(1)!important}
.hmb-analysis :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmb-analysis .ha-content[data-locked-shot="true"]{filter:grayscale(1);color:#edf0f4}
  .hmb-analysis .ha-tabs button[data-locked-shot="true"]{--shot:#94a3b8!important;color:#edf0f4}
  .hmb-analysis [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}.hmb-analysis [data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
  .hmb-analysis [data-locked-shot="true"] .ha-check{color:#e2e8f0}
  .hmb-analysis [data-verified-shot="true"]:not([data-locked-shot="true"]) .ha-check{color:#86efac}
  .hmb-analysis:has([data-shot]) [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
  .hmb-analysis {
    --line: #41485f; --muted: #aab8d1;
    color: #e8edf8; background: #101724; border: 1px solid #505773;
    border-radius: 10px; overflow: hidden; font: 12px/1.5 "Segoe UI", sans-serif;
    display: flex; flex-direction: column; height: 100%; min-height: 0; container-type: inline-size;
  }
  .hmb-analysis *, .hmb-analysis { box-sizing: border-box; }
  .hmb-analysis :is(button, input, select, textarea):not([data-hmb-native-identity] *,[data-hmb-native-actions] *) {
    color: inherit; font: inherit; min-width: 0; border-radius: 5px;
    border: 1px solid var(--line); background: #131b2c; padding: 4px 7px;
  }
  .hmb-analysis button { cursor: pointer; }
  .hmb-analysis button:disabled { opacity: .5; cursor: default; }
  .hmb-analysis :is(button, input, select, textarea):focus-visible { outline: 2px solid #c497ec; outline-offset: 1px; }
  .hmb-analysis [data-primary] { background: #53376a; border-color: #8b65a6; font-weight: 700; }
  .hmb-analysis .ha-header {
    display: flex; gap: 8px; align-items: center; padding: 8px 10px;
    background: linear-gradient(105deg, #442e55, #211e33 58%, #171e2d);
    border-bottom: 1px solid #584767; flex-shrink: 0;
  }
  .hmb-analysis .ha-mark {
    display: grid; place-items: center; width: 22px; height: 22px; border-radius: 5px;
    color: #eed0ff; border: 1px solid #8d72a1;
  }
  .hmb-analysis .ha-header > b { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
  .hmb-analysis .ha-role { margin-inline: auto 14px; display: flex; flex: 0 0 auto; gap: 4px; padding: 2px; border: 1px solid #4b4b65; border-radius: 7px; background: #1b2030; }
  .hmb-analysis .ha-role button { width: 76px; padding: 2px 5px; white-space: nowrap; color: var(--role-ink); background: #131b2c; border-color: var(--role-line); }
  .hmb-analysis .ha-role [data-role=before], .hmb-analysis [data-destination=before] { --role-ink: #ffc7e5; --role-line: #9c5d85; --role-on: #633655; }
  .hmb-analysis .ha-role [data-role=after], .hmb-analysis [data-destination=after] { --role-ink: #b3f1ee; --role-line: #3d8c94; --role-on: #214d58; }
  .hmb-analysis .ha-role [aria-pressed=true] { background: var(--role-on); box-shadow: inset 0 0 0 1px var(--role-line); }
  .hmb-analysis .ha-role-conflict { margin: 6px 8px 0; color: #fda7bd; }
  .hmb-analysis .ha-tabs { padding: 7px 8px 0; display: flex; gap: 5px; }
  .hmb-analysis .ha-tabs button {
    flex: 1 1 0; text-align: left; color: var(--shot); font-weight: 700; overflow: hidden;
    white-space: nowrap; text-overflow: ellipsis; min-height: 29px;
    background: linear-gradient(108deg, color-mix(in srgb, var(--shot) 15%, #171a2b), #161d2d);
    border-color: color-mix(in srgb, var(--shot) 42%, #252a38);
  }
  .hmb-analysis .ha-tabs [aria-selected=true] {
    border-color: var(--shot); background: color-mix(in srgb, var(--shot) 25%, #202036);
  }
  .hmb-analysis .ha-content { display: flex; flex-direction: column; flex: 1 1 auto; min-height: 0; overflow: auto; padding: 8px; }
  .hmb-analysis .ha-panel {
    display: flex; flex-direction: column; flex: 1 0 auto; gap: 7px; min-height: 100%; padding: 8px; border: 1px solid #424861;
    border-radius: 7px; background: #152031;
  }
  .hmb-analysis .ha-workspace { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .hmb-analysis .ha-workspace > * { min-width: 0; }
  .hmb-analysis .ha-guidance { position: relative; width: 100%; aspect-ratio: 16 / 9; }
  .hmb-analysis .ha-guidance textarea { position: absolute; inset: 0; height: 100%; min-height: 0; resize: none; overflow: auto; }
  @container (max-width: 560px) {
    .hmb-analysis .ha-workspace { grid-template-columns: minmax(0, 1fr); }
    .hmb-analysis .ha-guidance { aspect-ratio: 32 / 9; min-height: 82px; }
    .hmb-analysis .ha-header { gap: 4px; padding-inline: 6px; }
    .hmb-analysis .ha-role { margin-inline-end: 3px; }
    .hmb-analysis .ha-role button { width: 64px; }
  }
  .hmb-analysis .ha-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .hmb-analysis .ha-source-heading { justify-content: space-between; }
  .hmb-analysis .ha-source-heading button { margin-inline-start: auto; }
  .hmb-analysis .ha-source-row {
    display: grid; grid-template-columns: minmax(0, 22%) minmax(0, 1fr) minmax(82px, 13%);
    gap: 7px; align-items: stretch; width: 100%;
  }
  .hmb-analysis .ha-source-row select { width: 100%; text-overflow: ellipsis; }
  .hmb-analysis .ha-source-row [data-action=clear] { width: 100%; white-space: nowrap; }
  @container (max-width: 420px) {
    .hmb-analysis .ha-source-row { grid-template-columns: minmax(66px, 24%) minmax(0, 1fr) 76px; gap: 4px; }
  }
  .hmb-analysis .ha-subtle { color: var(--muted); }
  .hmb-analysis .ha-preview {
    display: grid; place-items: center; width: 100%; aspect-ratio: 16 / 9; align-self: start; min-height: 0;
    border: 1px solid #3d4860; background: #0b1322; border-radius: 6px;
    color: var(--muted); overflow: hidden; text-align: center;
  }
  .hmb-analysis .ha-preview :is(img, video) { width: 100%; height: 100%; min-width: 0; min-height: 0; object-fit: contain; }
  .hmb-analysis .ha-preview audio { width: min(100%, 350px); }
  .hmb-analysis .ha-preview [data-preview-fallback],
  .hmb-analysis .ha-preview[data-preview-failed] :is(img, video, audio) { display: none; }
  .hmb-analysis .ha-preview[data-preview-failed] [data-preview-fallback] { display: block; }
  .hmb-analysis .ha-tabs[hidden] { display: none; }
  .hmb-analysis .ha-range { display: grid; grid-template-columns: 79px minmax(0,1fr) 79px; gap: 6px; }
  .hmb-analysis .ha-range label { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .hmb-analysis .ha-range input { width: 100%; font-variant-numeric: tabular-nums; }
  .hmb-analysis .ha-range .ha-subtle { grid-column: 1 / -1; }
  .hmb-analysis .ha-range-track { position: relative; align-self: end; height: 28px; min-width: 0; border: 1px solid #527c85;
    border-radius: 6px; background: #091421; cursor: crosshair; touch-action: none; user-select: none; overflow: hidden; }
  .hmb-analysis .ha-range-track:focus-visible { outline: 2px solid #22d3ee; }
  .hmb-analysis .ha-range-track[aria-disabled=true] { opacity: .5; cursor: default; }
  .hmb-analysis .ha-range-grid { position: absolute; inset: 0; pointer-events: none;
    background: repeating-linear-gradient(90deg, transparent 0, transparent calc(10% - 1px), rgba(148,163,184,.13) calc(10% - 1px), rgba(148,163,184,.13) 10%); }
  .hmb-analysis .ha-range-bar { position: absolute; top: 3px; height: 20px; min-width: 2px; border: 1px solid #22d3ee;
    border-radius: 5px; background: rgba(8,145,178,.7); cursor: grab; }
  .hmb-analysis .ha-range-bar b { display: block; overflow: hidden; text-align: center; white-space: nowrap; font-size: 9px; line-height: 18px; pointer-events: none; }
  .hmb-analysis .ha-range-handle { position: absolute; top: -1px; bottom: -1px; width: 9px; background: rgba(255,255,255,.5); cursor: ew-resize; }
  .hmb-analysis .ha-range-handle[data-range-handle=start] { left: -1px; border-radius: 4px 0 0 4px; }
  .hmb-analysis .ha-range-handle[data-range-handle=end] { right: -1px; border-radius: 0 4px 4px 0; }
  .hmb-analysis .ha-intervals { display: grid; gap: 5px; }
  .hmb-analysis .ha-interval-header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .hmb-analysis .ha-interval-header b { font-size: 11px; }
  .hmb-analysis .ha-interval-header button { margin-left: auto; }
  .hmb-analysis .ha-interval-header .ha-range-toggle { display: inline-flex; align-items: center; gap: 8px; margin-left: 0; }
  .hmb-analysis .ha-range-toggle em { font-style: normal; font-size: 10px; font-weight: 700; color: #aab8d1; }
  .hmb-analysis .ha-range-toggle[aria-expanded=true] { background: #214657; border-color: #4e9dad; }
  .hmb-analysis .ha-range-toggle[aria-expanded=true] em { color: #a7f3f5; }
  .hmb-analysis .ha-interval-track { position: relative; height: 32px; border: 1px solid #527c85; border-radius: 6px;
    background: #091421; cursor: crosshair; touch-action: none; user-select: none; overflow: hidden; }
  .hmb-analysis .ha-interval-track[aria-disabled=true] { cursor: default; opacity: .55; }
  .hmb-analysis .ha-interval-track:focus-visible { outline: 2px solid #22d3ee; }
  .hmb-analysis .ha-interval-placeholder { display: grid; place-items: center; min-height: 32px; border: 1px solid #364b61;
    border-radius: 6px; color: var(--muted); background: #101927; font-size: 11px; }
  .hmb-analysis .ha-interval-bar { position: absolute; top: 4px; height: 23px; min-width: 3px; border: 1px solid #22d3ee;
    border-radius: 5px; background: rgba(8,145,178,.7); cursor: grab; }
  .hmb-analysis .ha-interval-bar.selected { border-color: #f8fafc; box-shadow: 0 0 0 1px #22d3ee; }
  .hmb-analysis .ha-interval-bar b { display: block; overflow: hidden; text-align: center; white-space: nowrap; font-size: 9px; line-height: 21px; pointer-events: none; }
  .hmb-analysis .ha-interval-handle { position: absolute; top: -1px; bottom: -1px; width: 9px; background: rgba(255,255,255,.5); cursor: ew-resize; }
  .hmb-analysis .ha-interval-handle[data-interval-handle=start] { left: -1px; border-radius: 4px 0 0 4px; }
  .hmb-analysis .ha-interval-handle[data-interval-handle=end] { right: -1px; border-radius: 0 4px 4px 0; }
  .hmb-analysis .ha-interval-message { color: #aab8d1; font-size: 10px; }
  .hmb-analysis .ha-interval-message[data-error=true] { color: #fda7bd; }
  .hmb-analysis textarea { display: block; width: 100%; resize: vertical; min-height: 40px; }
  .hmb-analysis fieldset { margin: 0; min-inline-size: 0; min-height: 180px; flex: 1 1 auto; display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 6px; padding: 4px 7px 7px; }
  .hmb-analysis legend { color: #d3c3e8; padding: 0 4px; }
  .hmb-analysis input[type=checkbox] { accent-color: #bd8edd; }
  .hmb-analysis .ha-choice { display: inline-flex; align-items: center; gap: 3px; }
  .hmb-analysis .ha-model-route { column-gap: 14px; }
  .hmb-analysis .ha-model-route [data-model] { max-width: 172px; }
  .hmb-analysis .ha-delivery { display: flex; flex-wrap: wrap; gap: 4px 11px; }
  .hmb-analysis .ha-delivery .ha-choice { white-space: nowrap; }
  .hmb-analysis .ha-results-toggle-wrap { position: relative; display: inline-flex; align-items: center; min-width: 178px; cursor: pointer; }
  .hmb-analysis .ha-results-toggle-wrap input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; z-index: 2; cursor: pointer; }
  .hmb-analysis .ha-results-toggle-ui { display: inline-flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; min-height: 27px;
    padding: 3px 7px; border: 1px solid #456079; border-radius: 6px; background: #091421; color: #b9c8da; font-size: 10px; }
  .hmb-analysis .ha-results-toggle-ui em { font-style: normal; font-weight: 800; color: #7c91a8; }
  .hmb-analysis .ha-results-toggle-wrap input:checked + .ha-results-toggle-ui { border-color: #22d3ee; color: #dcfaff; background: rgba(8,145,178,.22); }
  .hmb-analysis .ha-results-toggle-wrap input:checked + .ha-results-toggle-ui em { color: #67e8f9; }
  .hmb-analysis .ha-results-toggle-wrap input:focus-visible + .ha-results-toggle-ui { outline: 2px solid #c497ec; outline-offset: 1px; }
  .hmb-analysis .ha-results-toggle-wrap input:disabled + .ha-results-toggle-ui { opacity: .5; }
  .hmb-analysis :is(.ha-field-tabs, .ha-categories) { display: grid; grid-template-columns: repeat(5, minmax(74px, 1fr));
    width: 100%; max-width: 520px; gap: 4px; overflow-x: auto; padding: 2px 1px 4px; }
  .hmb-analysis .ha-categories .ha-choice { position: relative; justify-content: center; min-height: 28px; padding: 3px;
    border: 1px solid var(--line); border-radius: 5px; background: #131b2c; white-space: nowrap; }
  .hmb-analysis .ha-categories .ha-choice:has(input:checked) { background: #214657; border-color: #59aab7; color: #dcfaff; }
  .hmb-analysis .ha-categories .ha-choice:has(input:disabled) { opacity: .55; }
  .hmb-analysis .ha-categories .ha-choice:focus-within { outline: 2px solid #c497ec; outline-offset: -2px; }
  .hmb-analysis .ha-categories .ha-choice input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
  .hmb-analysis .ha-categories .ha-choice input:disabled { cursor: default; }
  .hmb-analysis .ha-categories .ha-subtle { grid-column: 1 / -1; }
  .hmb-analysis .ha-result { max-height: 136px; overflow: auto; color: #c5d4ec; padding: 0 3px; }
  .hmb-analysis .ha-result p { margin: 3px 0; overflow-wrap: anywhere; }
  .hmb-analysis .ha-result small { color: #a9c8e7; }
  .hmb-analysis .ha-result-text { flex: 1 1 auto; min-height: 104px; height: 100%; max-height: none; resize: vertical; white-space: pre-wrap; }
  .hmb-analysis .ha-result-help { display: block; margin: 4px 0; color: var(--muted); }
  .hmb-analysis .ha-field-tabs { display: flex; max-width: 632px; margin: 3px 0 6px; flex: none; }
  .hmb-analysis .ha-field-tabs button[data-field-tab] { flex: 1 0 74px; min-height: 28px; white-space: normal; padding: 4px 3px;
    word-break: keep-all; overflow-wrap: anywhere; line-height: 1.3; }
  .hmb-analysis .ha-field-tabs button:first-child { margin-right: 8px; }
  .hmb-analysis .ha-field-tabs [aria-selected=true] { background: #53376a; border-color: #a581bb; color: #f4dbff; }
  .hmb-analysis .ha-overview { flex: 1 1 auto; min-height: 127px; contain: size; overflow: auto; user-select: text;
    cursor: text; border: 1px solid var(--line); border-radius: 5px; background: #131b2c; padding: 7px 9px; }
  .hmb-analysis .ha-overview section + section { border-top: 1px solid var(--line); margin-top: 9px; padding-top: 8px; }
  .hmb-analysis .ha-overview b { color: #d3c3e8; }
  .hmb-analysis .ha-overview section div { white-space: pre-wrap; overflow-wrap: anywhere; margin-top: 3px; }
  .hmb-analysis .ha-overview section div:empty::before { content: "—"; color: var(--muted); }
  .hmb-analysis .ha-field-editor { display: flex; flex: 1 1 auto; flex-direction: column; gap: 5px; }
  .hmb-analysis .ha-field-editor textarea { flex: 1 1 auto; min-height: 104px; }
  .hmb-analysis .ha-bottom { display: flex; justify-content: flex-end; align-items: center; gap: 6px; flex-wrap: wrap; }
  .hmb-analysis .ha-bottom button[data-action=analyze][data-primary] { min-height: 42px; padding: 6px 11px; font-size: 18px; }
  .hmb-analysis .ha-bottom button[data-action=send] { min-height: 42px; padding: 6px 10px; white-space: nowrap; font-weight: 700;
    color: var(--role-ink); border-color: var(--role-line); background: var(--role-on); }
  .hmb-analysis .ha-status { flex: 1 1 110px; min-width: 0; color: #9ae2c7; overflow-wrap: anywhere; }
  @container (max-width: 430px) {
    .hmb-analysis .ha-status { flex-basis: 100%; }
    .hmb-analysis .ha-bottom button[data-action=analyze][data-primary] { font-size: 14px; padding-inline: 6px; }
    .hmb-analysis .ha-bottom button[data-action=send] { padding-inline: 6px; }
  }
  .hmb-analysis .ha-status[data-error=true] { color: #fda7bd; }
  .hmb-analysis [data-hmb-native-identity], .hmb-analysis [data-hmb-native-actions] { display: none; }
  .hmb-analysis[data-hmb-native-header=active] [data-hmb-native-identity],
  .hmb-analysis[data-hmb-native-header=active] [data-hmb-native-actions] { display: flex; align-items: center; }
  .hmb-analysis[data-hmb-native-header=active] [data-hmb-native-identity] { flex: 1 1 auto; min-width: 0; }
  .hmb-analysis[data-hmb-native-header=active] [data-hmb-native-actions] { flex: 0 0 auto; }
  .hmb-analysis[data-hmb-native-header=active] .ha-brand { display: none; }
`;

function analysisStatus(state) {
  if (!state.error && !state.busy) {
    if (state.role === "before" && state.slot?.prompt_feedback) return state.slot.prompt_feedback;
    if (state.slot?.needs_resend) {
      const target = roleLabels[state.role] || "연결 대상";
      return state.slot.analysis_pending || !state.slot.result?.cache_key
        ? `원본이 변경됐습니다. 다시 분석한 후 ${target}에 보내세요.`
        : `변경된 원본의 분석 결과를 확인한 후 ${target}에 다시 보내세요.`;
    }
    if (!state.status && state.slot?.sent) return "선택한 샷에 전송 완료";
  }
  if (!state.error) return state.status || (state.slot?.result?.cache_hit ? "저장 결과 재사용" : "");
  const detail = state.status || state.error;
  return /[가-힣]/.test(detail) ? detail : "분석을 완료하지 못했습니다. 입력과 연결 상태를 확인하세요.";
}

// Until a shot arrives, two missing UUIDs must not make a null draft look current.
function matchesDraft(draft, state) {
  return draft != null && draft.shot_uuid === state.shot_uuid;
}

function render(state, view, locked, pending, notice) {
  const shots = list(state.shots).filter(shot => shot?.shot_uuid && Number.isInteger(shot.number) &&
    shot.number >= 1 && shot.number <= shotColors.length);
  const active = shots.find(shot => shot.shot_uuid === state.shot_uuid);
  const slot = dict(state.slot);
  const deliveryDraft = matchesDraft(view.deliveryDraft, state) ? view.deliveryDraft : null;
  const source = dict(state.source);
  const intervalDraft = matchesDraft(view.intervalDraft, state) &&
    view.intervalDraft.source_id === (slot.source_id || "") ? view.intervalDraft : null;
  const result = dict(slot.result);
  const observations = dict(result.observations);
  const usable = Boolean(source.source_id);
  const kind = slot.kind || view.kind;
  const busy = state.busy === true;
  const role = state.role === "before" ? "before" : "after";
  const availableRoles = Array.isArray(state.available_roles) ? state.available_roles : ["before", "after"];
  const editDisabled = locked || renderLocked(state) || pending || busy || !active;
  const sourceLabel = role === "before" ? "샷 참고 소스" : "Prompt 참고 소스";
  const sourceCount = list(state.sources).length;
  const roles = Object.entries(roleLabels).map(([key, label]) => {
    const available = availableRoles.includes(key) && !shots.some(shot => renderLocked(state, shot.shot_uuid));
    return `<button type="button" data-role="${key}" aria-pressed="${role === key}"${disabled(locked || pending || busy || state.running === true || !available)}${available ? "" : ' title="이 위치에 연결된 Analysis Agent가 있습니다."'}>${label}</button>`;
  }).join("");
  const tabs = shots.map(shot => {
    const name = shot.name || `샷 ${shot.number}`;
    const status = shotStatus(state, shot);
    return `<button type="button" role="tab" aria-selected="${shot === active}" data-shot="${escape(shot.shot_uuid)}"
      data-locked-shot="${renderLocked(state, shot.shot_uuid)}" data-verified-shot="${Boolean(shot.applied && !shot.busy)}"
      style="--shot:${shotColors[shot.number - 1]}" title="${escape(name + status)}"${disabled(locked || pending)}><span data-hmb-shot-check="${Boolean(shot.applied && !shot.busy)}" title="${shot.applied && !shot.busy ? "분석 완료" : ""}">${String(shot.number).padStart(2, "0")}</span> ${escape(name)}<span class="ha-check">${escape(status)}</span></button>`;
  }).join("");
  const kinds = Object.entries(kindLabels).map(([key, label]) =>
    `<option value="${key}"${view.kind === key ? " selected" : ""}>${label}</option>`).join("");
  const choices = list(state.sources).filter(row => row.kind === view.kind).map(row => {
    const selected = slot.origin === "prompt" && slot.source_id === row.source_id;
    return `<option value="${escape(row.source_id)}"${selected ? " selected" : ""}>${escape(row.name)}</option>`;
  }).join("");
  const model = Object.hasOwn(slot, "model") ? slot.model : "gemini-4-carbon";
  const models = Object.entries(brokerModelLabels).map(([id, label]) =>
    `<option value="${id}" title="운영 Broker 분석 모델"${model === id ? " selected" : ""}>${label}</option>`).join("");
  const spec = intervalSpec(kind, source);
  const intervals = normalizeIntervals(intervalDraft ? intervalDraft.ranges :
    kind === "video" ? slot.frame_ranges : slot.time_ranges, spec);
  const timedSource = kind === "video" || kind === "audio";
  const rangeExpanded = kind === "video" ? view.videoRangesEnabled : kind === "audio" ? !view.audioRangesCollapsed : true;
  const rangeLabel = kind === "audio" ? "분석 오디오 구간" : "분석 프레임 구간";
  const selectedInterval = Math.max(0, Math.min(intervals.length - 1, view.selectedInterval || 0));
  const overLimit = kind === "audio" && intervalTotal(intervals, kind) > 30;
  const span = spec ? Math.max(spec.kind === "video" ? 1 : .001, spec.max - spec.min + (spec.kind === "video" ? 1 : 0)) : 1;
  const bars = intervals.map((row, index) => {
    const left = (row.start - spec.min) / span * 100;
    const width = (row.end - row.start + (spec.kind === "video" ? 1 : 0)) / span * 100;
    const label = `${row.start}–${row.end}${spec.unit}`;
    return `<span class="ha-interval-bar${index === selectedInterval ? " selected" : ""}" data-interval-index="${index}" style="left:${left}%;width:${width}%" title="${label}"><i class="ha-interval-handle" data-interval-handle="start"></i><b>${label}</b><i class="ha-interval-handle" data-interval-handle="end"></i></span>`;
  }).join("");
  const range = `<div class="ha-intervals">
    <div class="ha-interval-header">
      <button type="button" class="ha-range-toggle" data-action="toggle-range" aria-expanded="${timedSource && rangeExpanded}"
        title="${kind === "video" ? "OFF에서 전체 영상 분석 · 선택한 구간 유지" : "구간 편집 열기 또는 닫기 · 선택한 구간 유지"}"${disabled(!timedSource)}><b>${rangeLabel}</b><em>${timedSource && rangeExpanded ? "ON" : "OFF"}</em></button>
      ${timedSource ? `<span class="ha-subtle" data-interval-count>${intervals.length}/${MAX_ANALYSIS_RANGES} 구간</span>
      <span class="ha-interval-message" data-interval-message data-error="${overLimit}">${analysisIntervalMessage(intervals, kind, view.videoRangesEnabled)}</span>` : ""}
      <button type="button" data-action="remove-interval"${disabled(editDisabled || !rangeExpanded || !intervals.length)}>선택 구간 삭제</button>
    </div>
    <div data-ha-key="range-track-area"${rangeExpanded ? "" : " hidden"}>
      ${spec ? `<div class="ha-interval-track" data-interval-track data-interval-min="${spec.min}" data-interval-max="${spec.max}" data-interval-kind="${kind}" role="slider" tabindex="${editDisabled || !usable ? -1 : 0}" aria-label="${rangeLabel} 편집" aria-valuemin="${spec.min}" aria-valuemax="${spec.max}" aria-valuenow="${intervals[selectedInterval]?.start ?? spec.min}" aria-valuetext="${intervals.length ? `${intervals.length}개 분리 구간` : "선택 구간 없음"}" aria-disabled="${editDisabled || !usable}"><span class="ha-range-grid"></span>${bars}</div>`
        : `<div class="ha-interval-placeholder">${kind === "audio" ? "오디오 길이를 확인 중입니다." : kind === "video" && usable ? "영상 프레임 수를 확인 중입니다." : "동영상 소스를 선택하면 프레임 구간을 설정할 수 있습니다."}</div>`}
    </div>
  </div>`;
  const reviewCategories = list(state.categories).slice(0, 5);
  const promptFields = slot.prompt_profile === "superwings12" ? superWingsPromptFields : defaultPromptFields;
  const chosenCategories = deliveryDraft ? list(deliveryDraft.categories) : list(slot.categories);
  const hasResults = reviewCategories.some(key => list(observations[key]).length > 0);
  const categories = reviewCategories.map(key => {
    const available = list(observations[key]).length > 0;
    const destination = role === "before" && promptFields[slot.category_fields?.[key]]?.[0];
    const hint = [destination && `Prompt → ${destination}`, !available && hasResults && "이 항목의 분석 결과가 없습니다."].filter(Boolean).join(" · ");
    return `<label class="ha-choice"${hint ? ` title="${escape(hint)}"` : ""}><input type="checkbox" data-category="${escape(key)}"${hint ? ` aria-description="${escape(hint)}"` : ""}
      ${checked(chosenCategories.includes(key))}${disabled(editDisabled || !available)}>${escape(categoryLabels[key] || key)}</label>`;
  }).join("");
  const details = reviewCategories.flatMap(key => list(observations[key]).map(row =>
    `<p><b>${escape(categoryLabels[key] || key)}</b> ${row.start != null ? `<small>${escape(row.start)}초${row.end != null ? `–${escape(row.end)}초` : ""}</small> ` : ""}
      ${escape(row.observation)}${row.interpretation ? ` <small>· 해석 ${escape(row.interpretation)}</small>` : ""}</p>`)).join("");
  const resultsOnly = deliveryDraft ? deliveryDraft.results_only : slot.results_only === true;
  const resultText = matchesDraft(view.resultTextDraft, state)
    ? view.resultTextDraft.value : String(state.result_text ?? "");
  const field = view.promptField;
  const [fieldLabel, fieldHelp] = promptFields[field] || [];
  const fieldText = key => matchesDraft(view.fieldDraft, state) && view.fieldDraft.field === key
    ? view.fieldDraft.value : String(dict(slot.fields)[key] ?? "");
  const entries = Object.entries(promptFields);
  const fieldTabs = [[allPromptFields, ["전체", "다섯 항목을 한 번에 봅니다."]], ...entries].map(([key, [label, help]]) =>
    `<button type="button" role="tab" aria-selected="${key === field}" data-field-tab="${key}" title="${escape(help || label)}"${disabled(locked || pending)}>${escape(label)}</button>`).join("");
  const fieldPanel = role !== "before" ? "" : field === allPromptFields ?
    `<div class="ha-overview nowheel" data-ha-key="overview" role="tabpanel" aria-label="전체" tabindex="0">${entries.map(([key, [label]]) =>
      `<section><b>${escape(label)}</b><div>${escape(fieldText(key))}</div></section>`).join("")}</div>` :
    `<label class="ha-field-editor" role="tabpanel" aria-label="${escape(fieldLabel)}"><b title="${escape(fieldHelp)}">${escape(fieldLabel)}</b>
      <textarea class="nowheel" data-field-text="${field}" maxlength="${field === "VIDEO_VFX" ? 20000 : 6000}" aria-label="${escape(fieldLabel)}" aria-description="${escape(fieldHelp)}" placeholder="${escape(fieldHelp)}"${disabled(editDisabled || !details)}>
${escape(fieldText(field))}</textarea></label>`;
  const categoryGroup = `<div class="ha-categories"${categories ? ' role="group" tabindex="0" aria-label="분석 항목 5개"' : ""}>${categories || '<span class="ha-subtle">소스를 선택하면 항목이 표시됩니다.</span>'}</div>`;
  const review = role === "before" ? `<fieldset class="ha-review" data-ha-key="review"><legend>Prompt 입력 미리보기</legend>
    <div class="ha-field-tabs" role="tablist" aria-label="Prompt 입력 항목">${fieldTabs}</div>
    ${fieldPanel}
    <small class="ha-result-help">‘${sendLabels.before}’를 눌러야 이 샷의 Prompt에 반영됩니다. 정확한 문자열은 확인된 원문만 입력하세요.</small>
    ${categoryGroup}</fieldset>` : `<fieldset class="ha-review" data-ha-key="review"><legend>이 샷에 가져올 결과</legend>${categoryGroup}
    ${usable && !details ? '<div class="ha-subtle" data-analysis-result-hint>분석이 완료되면 결과가 있는 항목을 선택할 수 있습니다.</div>' : ""}
    <small class="ha-result-help">‘${sendLabels.after}’를 눌러야 전달됩니다. 선택 항목이 없으면 전체 결과를 사용합니다. 내용을 비우면 분석 문구로 복원됩니다.</small>
    <textarea class="nowheel ha-result-text" data-result-text maxlength="26000" aria-label="분석 결과 편집" placeholder="분석이 완료되면 결과가 표시됩니다."${disabled(editDisabled || !details)}>${escape(resultText)}</textarea>
  </fieldset>`;
  // Replace the send target if another Shot or result arrives mid-gesture.
  const sendKey = JSON.stringify([state.channel_uuid, state.shot_uuid, role, slot.source_id, result.cache_key, result.manual_run_id,
    role === "before" && (slot.prompt_profile || "default")]);
  const actions = `<div class="ha-bottom" data-ha-key="actions"><span class="ha-status" role="status" data-error="${Boolean(notice || state.error || (!busy && (slot.needs_resend || slot.prompt_feedback)))}" title="${escape(state.error ? [state.status,state.error].filter(Boolean).join(" · ") : "")}">${escape(notice || analysisStatus(state))}</span>
    ${busy ? `<button type="button" data-action="cancel"${disabled(locked || pending)}>분석 취소</button>` : ""}
    <button type="button" data-action="send" data-ha-key="send:${escape(sendKey)}" data-destination="${role}"${disabled(editDisabled || !canSend(state))}
      title="선택한 샷의 ${roleLabels[role]}에 현재 분석 결과를 ${slot.sent ? "다시 " : ""}보냅니다.">${sendLabels[role]}</button>
    <button type="button" data-action="analyze" data-primary${disabled(!canAnalyze(state, locked, pending, spec, intervals))}>${roleLabels[role]} ${result.cache_key ? "재분석" : "실행"}</button></div>`;
  return `<style>${style}</style><div class="hmb-analysis nodrag nopan" data-hmb-analysis-widget data-hmb-color-lut-widget
    data-hmb-node-type="HMBAnalysisAgent" data-hmb-native-node-type="HMBAnalysisAgent"${view.nativeHeader ? ' data-hmb-native-header="active"' : ""}>
    <header class="ha-header group"><span class="ha-mark ha-brand">◈</span><b class="ha-brand">HMB Analysis Agent</b>
      <div data-hmb-native-identity></div><div class="ha-role" role="group" aria-label="Analysis Agent 위치">${roles}</div><div data-hmb-native-actions></div>
    </header>
    <span class="ha-role-conflict" role="status"${state.role_conflict ? "" : " hidden"}>같은 위치에 Analysis Agent가 연결되어 있습니다.</span>
    <div class="ha-tabs" role="tablist" aria-label="분석 샷"${tabs ? "" : " hidden"}>${tabs}</div>
    <div class="ha-content" role="tabpanel" data-locked-shot="${renderLocked(state)}"><div class="ha-panel">
      <div class="ha-row ha-source-heading" data-ha-key="source-heading"><b>${escape(active?.name || "Prompt 샷 연결 대기")}</b>
        <span class="ha-subtle">${slot.origin === "direct" ? "직접 선택 파일" : `${sourceLabel} ${sourceCount}개`}</span>
        <button type="button" data-action="refresh" aria-label="샷 및 소스 새로고침" title="샷 및 소스 새로고침"${disabled(locked || pending)}>↻</button></div>
      <div class="ha-source-row" data-ha-key="source-row">
        <select data-kind aria-label="미디어 유형"${disabled(editDisabled)}>${kinds}</select>
        <select data-source aria-label="${sourceLabel}" title="${escape(source.name || "참고 파일 1개 선택")}"${disabled(editDisabled)}><option value="">파일 1개 선택</option>${choices}</select>
        <button type="button" data-action="clear"${disabled(editDisabled || !usable)}>소스 해제</button>
      </div>
      <div class="ha-workspace" data-ha-key="workspace">
        <div class="ha-preview">${renderPreview(source, slot)}</div>
        <div class="ha-guidance"><textarea class="nowheel" data-guidance maxlength="500" aria-label="참고 지시 (선택)"${disabled(editDisabled || !usable)}
          placeholder="참고 지시 (선택) · 예시 이펙트의 모양과 시작 시점을 봐 주세요.">${escape(slot.guidance)}</textarea></div>
      </div>
      <div data-ha-key="range">${range}</div>
      <div class="ha-row ha-model-route" data-ha-key="settings">
        <label>분석 모델 <select data-model${disabled(editDisabled || !usable)}><option value="">${escape(state.default_model || "None")}</option>${models}</select></label>
        ${role === "after" ? `<div class="ha-delivery" role="group" aria-label="전달 방식">
          <label class="ha-results-toggle-wrap" title="체크하면 Generator에 분석용 원본을 보내지 않습니다. Agent에는 분석 텍스트를 전달합니다."><input type="checkbox" data-results-only aria-label="Generator에서 분석 원본 제외"${checked(resultsOnly)}${disabled(editDisabled)}><span class="ha-results-toggle-ui"><b>Generator에서 분석 원본 제외</b><em>${resultsOnly ? "ON" : "OFF"}</em></span></label>
        </div>` : ""}
      </div>
      ${review}
      ${actions}
    </div></div>
  </div>`;
}

const stableControlKeys = ["data-ha-key", "data-hmb-native-identity", "data-hmb-native-actions",
  "data-shot", "data-role", "data-action", "data-field-tab", "data-field-text",
  "data-category", "data-interval-index", "data-preview-fallback", "value"];

function paintKey(node) {
  if (node.nodeType !== 1) return node.nodeName;
  const name = stableControlKeys.find(key => node.hasAttribute(key));
  return name ? `${node.nodeName}:${name}:${node.getAttribute(name)}` : node.nodeName;
}

function patchPaintNode(current, next, scopeChanged) {
  if (current.nodeType !== 1) {
    if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
    return;
  }
  // The host owns these two live portal destinations.
  if (current.matches("[data-hmb-native-identity],[data-hmb-native-actions]")) return;
  const textarea = current.tagName === "TEXTAREA";
  const select = current.tagName === "SELECT";
  const selectedDefault = select ? [...current.options].find(option => option.defaultSelected)?.value ?? current.options[0]?.value : "";
  const nextSelected = select ? next.value : "";
  if (current.hasAttribute("data-preview-failed")) {
    const media = node => node.querySelector(":is(img,video,audio)");
    const previous = media(current);
    const incoming = media(next);
    if (scopeChanged || previous?.tagName !== incoming?.tagName ||
        previous?.getAttribute("src") !== incoming?.getAttribute("src")) current.removeAttribute("data-preview-failed");
  }
  for (const name of current.getAttributeNames()) {
    if (name === "data-preview-failed" || (textarea && name === "style")) continue;
    if (!next.hasAttribute(name)) current.removeAttribute(name);
  }
  for (const attr of next.attributes) {
    if (current.getAttribute(attr.name) !== attr.value) current.setAttribute(attr.name, attr.value);
  }
  if (textarea) {
    // Result editors render their active draft explicitly. Even when the
    // generated text is identical, a new result must retire the old draft.
    if (scopeChanged || current.defaultValue !== next.defaultValue ||
        current.matches("[data-field-text],[data-result-text]")) {
      if (current.defaultValue !== next.defaultValue) current.defaultValue = next.defaultValue;
      if (current.value !== next.value) current.value = next.value;
    }
    return;
  }
  if (current.matches('input[type="checkbox"]') && current.checked !== next.checked) current.checked = next.checked;

  const available = new Map();
  for (const child of current.childNodes) {
    const key = paintKey(child);
    if (!available.has(key)) available.set(key, []);
    available.get(key).push(child);
  }
  const pairs = [...next.childNodes].map(child => [available.get(paintKey(child))?.shift(), child]);
  for (const unused of available.values()) for (const child of unused) child.remove();
  let cursor = current.firstChild;
  for (const [existing, candidate] of pairs) {
    const child = existing || candidate;
    if (child !== cursor) current.insertBefore(child, cursor);
    if (existing) patchPaintNode(existing, candidate, scopeChanged);
    cursor = child.nextSibling;
  }
  if (select && (scopeChanged || !current.hasAttribute("data-model") ||
      selectedDefault !== nextSelected) && current.value !== nextSelected) current.value = nextSelected;
}

function hmbNativeStockSafetyImplementation(container, props = {}) {
  if (container.__hmbAnalysisController) {
    container.__hmbAnalysisController.update(props);
    return container.__hmbAnalysisController;
  }
  const doc = container.ownerDocument;
  const initial = read(props);
  let lastPayload = props?.value ?? props?.parameterValue ?? props?.data;
  // A host can mutate its slot in place. Keep command and draft ownership on
  // our accepted JSON snapshot, reusing it when only the revision advances.
  const paintShape = value => JSON.stringify({...value, revision: 0});
  function snapshot(value, payload, shape, reusable) {
    if (typeof payload === "string") return value; // read() already parsed a private copy.
    return {...(reusable ?? JSON.parse(shape)), revision: value.revision};
  }
  let lastShape = paintShape(initial), lastDisabled = Boolean(props.disabled);
  let state = snapshot(initial, lastPayload, lastShape);
  let latest = props;
  let pending = null;
  let displayPage = null;
  let timer;
  let deliveryTimer;
  let queuedNavigation = null;
  let rangeDragCleanup;
  let lastPaintScope = "";
  let lastMediaScope = "";
  const resultHeights = new Map();
  let disposed = false;
  let notice = "";
  const view = {kind: state.slot?.kind || "image", nativeHeader: false,
    deliveryDraft: null, resultTextDraft: null, promptField: allPromptFields, fieldDraft: null,
    intervalDraft: null, selectedInterval: 0, videoRangesEnabled: false, audioRangesCollapsed: false};
  const frame = doc.createElement("div");
  frame.style.cssText = "height:100%;min-height:0";
  container.replaceChildren(frame);

  function paint() {
    if (disposed) return;
    // Canonical state continues to own all commands. A prepared page changes
    // only what is painted while its exact select request is in flight.
    const shown = displayPage ? {...displayPage, shot_edit_locks: state.shot_edit_locks, shots: state.shots}
      : pending?.routeOnly && view.deliveryDraft ? {...state, status: "전달 설정 저장 중…", error: ""} : state;
    const scroll = frame.querySelector(".ha-content")?.scrollTop || 0;
    const fieldTabScroll = frame.querySelector(".ha-field-tabs")?.scrollLeft || 0;
    const currentEditor = frame.querySelector("[data-result-text],[data-field-text]");
    const scope = JSON.stringify([shown.channel_uuid, shown.shot_uuid, shown.slot?.source_id,
      shown.role === "before" ? view.promptField : "result"]);
    const mediaScope = JSON.stringify([shown.channel_uuid, shown.shot_uuid, shown.slot?.source_id]);
    if (currentEditor?.style.height && lastPaintScope) resultHeights.set(lastPaintScope, currentEditor.style.height);
    const editingResult = Boolean(currentEditor && doc.activeElement === currentEditor);
    const resultSelection = editingResult ? {
      start: doc.activeElement.selectionStart, end: doc.activeElement.selectionEnd,
    } : null;
    const template = doc.createElement("template");
    template.innerHTML = render(shown, view, latest.disabled === true, Boolean(pending), notice);
    const currentRoot = frame.querySelector(".hmb-analysis");
    const nextRoot = template.content.querySelector(".hmb-analysis");
    if (currentRoot && nextRoot) {
      patchPaintNode(currentRoot, nextRoot, mediaScope !== lastMediaScope);
    } else {
      frame.replaceChildren(template.content);
    }
    const content = frame.querySelector(".ha-content");
    if (content && scroll) content.scrollTop = scroll;
    const fieldTabs = frame.querySelector(".ha-field-tabs");
    if (fieldTabs && fieldTabScroll) fieldTabs.scrollLeft = fieldTabScroll;
    const editor = frame.querySelector("[data-result-text],[data-field-text]");
    if (editor && lastPaintScope !== scope) editor.style.height = resultHeights.get(scope) || "";
    if (resultSelection && lastPaintScope === scope &&
        (matchesDraft(view.resultTextDraft, state) || matchesDraft(view.fieldDraft, state))) {
      if (editor && !editor.disabled) {
        editor.focus({preventScroll: true});
        editor.setSelectionRange(resultSelection.start, resultSelection.end);
      }
    }
    lastPaintScope = scope;
    lastMediaScope = mediaScope;
  }

  function command(action, fields = {}) {
    if (disposed || pending || latest.disabled || typeof latest.onChange !== "function") return;
    if (renderLocked(state) && !["select_shot", "refresh", "cancel"].includes(action)) return;
    const id = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`;
    const fail = () => {
      if (pending?.id !== id) return;
      pending = null;
      displayPage = null;
      view.kind = state.slot?.kind || "image";
      clearTimeout(timer);
      notice = "요청 확인 응답을 받지 못했습니다. 분석 상태를 새로고침하세요.";
      view.deliveryDraft = null;
      queuedNavigation = null;
      paint();
    };
    const routeOnly = action === "delivery" && typeof fields.results_only === "boolean" && fields.result_text === undefined &&
      JSON.stringify(fields.categories) === JSON.stringify(list(state.slot?.categories)) &&
      fields.results_only !== (state.slot?.results_only === true);
    pending = {id, action, routeOnly, channel_uuid: state.channel_uuid, shot_uuid: state.shot_uuid};
    if(action === "select_shot" && state.shots?.some(row=>row.shot_uuid===fields.shot_uuid)){
      const page = state.display_pages?.[fields.shot_uuid];
      if(page && typeof page === "object"){
        displayPage = {...state, slot:{}, result_text:"", source:{}, sources:[], default_model:null,
          ...page, channel_uuid:state.channel_uuid, shot_uuid:fields.shot_uuid, status:"", error:""};
        view.kind = displayPage.slot?.kind || "image";
        view.intervalDraft = null; view.selectedInterval = 0; view.videoRangesEnabled = false;
      }
    }
    notice = "";
    // A revision can repaint the whole form before the ACK. Reconcile the
    // same keyed controls at both ends, including editors and Shot tabs.
    paint();
    timer = setTimeout(fail, 12000);
    try {
      Promise.resolve(latest.onChange({__hmb_analysis_command: {id, action,
        channel_uuid: state.channel_uuid, shot_uuid: state.shot_uuid, revision: state.revision, ...fields}})).catch(fail);
    } catch {
      fail();
    }
  }

  function configuration() {
    const value = selector => frame.querySelector(selector)?.value ?? "";
    const kind = state.slot?.kind;
    const spec = intervalSpec(kind, dict(state.source));
    const ranges = currentIntervals(spec);
    const fields = {model: value("[data-model]"), guidance: value("[data-guidance]")};
    if (kind === "video") {
      fields.full_video = !view.videoRangesEnabled || !ranges.length;
      if (spec) fields.frame_ranges = ranges;
    } else if (kind === "audio") {
      fields.time_ranges = ranges;
    }
    return fields;
  }

  function selectedCategories() {
    return [...frame.querySelectorAll("[data-category]:checked")].map(input => input.dataset.category);
  }

  function destinations() {
    if (state.role === "before") return {};
    return {results_only: frame.querySelector("[data-results-only]")?.checked === true};
  }

  function currentIntervals(spec = intervalSpec(state.slot?.kind, dict(state.source))) {
    if (!spec) return [];
    const draft = matchesDraft(view.intervalDraft, state) &&
      view.intervalDraft.source_id === (state.slot?.source_id || "") ? view.intervalDraft : null;
    return normalizeIntervals(draft ? draft.ranges : spec.kind === "video" ? state.slot?.frame_ranges : state.slot?.time_ranges, spec);
  }

  function paintIntervalTrack(spec, ranges) {
    const track = frame.querySelector("[data-interval-track]");
    if (!track || !spec) return;
    const selected = Math.max(0, Math.min(ranges.length - 1, view.selectedInterval || 0));
    const span = Math.max(spec.kind === "video" ? 1 : .001, spec.max - spec.min + (spec.kind === "video" ? 1 : 0));
    track.querySelectorAll(".ha-interval-bar").forEach(bar => bar.remove());
    for (const [index, row] of ranges.entries()) {
      const bar = doc.createElement("span");
      bar.className = `ha-interval-bar${index === selected ? " selected" : ""}`;
      bar.dataset.intervalIndex = String(index);
      bar.style.left = `${(row.start - spec.min) / span * 100}%`;
      bar.style.width = `${(row.end - row.start + (spec.kind === "video" ? 1 : 0)) / span * 100}%`;
      const label = `${row.start}–${row.end}${spec.unit}`;
      bar.title = label;
      bar.innerHTML = '<i class="ha-interval-handle" data-interval-handle="start"></i><b></b><i class="ha-interval-handle" data-interval-handle="end"></i>';
      bar.querySelector("b").textContent = label;
      track.append(bar);
    }
    track.setAttribute("aria-valuenow", String(ranges[selected]?.start ?? spec.min));
    track.setAttribute("aria-valuetext", ranges.length ? `${ranges.length}개 분리 구간` : "선택 구간 없음");
    const count = frame.querySelector("[data-interval-count]");
    if (count) count.textContent = `${ranges.length}/${MAX_ANALYSIS_RANGES} 구간`;
    const overLimit = spec.kind === "audio" && intervalTotal(ranges, spec.kind) > 30;
    const message = frame.querySelector("[data-interval-message]");
    if (message) {
      message.dataset.error = String(overLimit);
      message.textContent = analysisIntervalMessage(ranges, spec.kind, view.videoRangesEnabled);
    }
    const remove = frame.querySelector("[data-action=remove-interval]");
    if (remove) remove.disabled = !ranges.length || Boolean(pending || latest.disabled || state.busy);
    const run = frame.querySelector("[data-action=analyze]");
    if (run) run.disabled = !canAnalyze(state, latest.disabled, pending, spec, ranges);
  }

  function setIntervals(rows, selected) {
    const spec = intervalSpec(state.slot?.kind, dict(state.source));
    if (!spec) return;
    const ranges = normalizeIntervals(rows, spec);
    view.intervalDraft = {shot_uuid: state.shot_uuid, source_id: state.slot?.source_id || "", ranges};
    view.selectedInterval = Math.max(0, Math.min(ranges.length - 1, selected));
    paintIntervalTrack(spec, ranges);
  }

  function intervalPointerDown(event) {
    const track = event.target.closest?.("[data-interval-track]");
    if (!track || track.getAttribute("aria-disabled") === "true" || (event.button != null && event.button !== 0)) return;
    event.preventDefault();
    event.stopPropagation();
    rangeDragCleanup?.();
    const spec = intervalSpec(state.slot?.kind, dict(state.source));
    if (!spec) return;
    const original = currentIntervals(spec);
    const rect = track.getBoundingClientRect();
    const extent = spec.max - spec.min + (spec.kind === "video" ? 1 : 0);
    const at = pointer => {
      const raw = spec.min + (pointer.clientX - rect.left) / Math.max(1, rect.width) * extent;
      const value = Math.max(spec.min, Math.min(spec.max, raw));
      return spec.kind === "video" ? Math.floor(value) : Math.round(value * 1000) / 1000;
    };
    const bar = event.target.closest?.("[data-interval-index]");
    const index = bar ? Number(bar.dataset.intervalIndex) : -1;
    const handle = event.target.closest?.("[data-interval-handle]")?.dataset.intervalHandle;
    const mode = handle || (bar ? "move" : "create");
    if (mode === "create" && original.length >= MAX_ANALYSIS_RANGES) return;
    const anchor = at(event);
    const anchorX = event.clientX;
    view.selectedInterval = index < 0 ? original.length : index;
    const sample = pointer => {
      const current = at(pointer);
      const next = original.map(row => ({...row}));
      const row = next[index];
      if (mode === "create") {
        const start = Math.min(anchor, current);
        let end = Math.max(anchor, current);
        if (spec.kind === "audio" && end === start) end = Math.min(spec.max, start + .001);
        next.push({start, end});
      } else if (row && mode === "move") {
        const length = row.end - row.start;
        const start = Math.max(spec.min, Math.min(spec.max - length, row.start + current - anchor));
        row.start = start; row.end = start + length;
      } else if (row && mode === "start") {
        row.start = Math.max(spec.min, Math.min(row.end - (spec.kind === "video" ? 0 : .001), current));
      } else if (row && mode === "end") {
        row.end = Math.min(spec.max, Math.max(row.start + (spec.kind === "video" ? 0 : .001), current));
      }
      setIntervals(next, mode === "create" ? next.length - 1 : index);
    };
    const move = pointer => { pointer.preventDefault(); sample(pointer); };
    const finish = pointer => { pointer.preventDefault(); if (mode === "create" || Math.abs(pointer.clientX - anchorX) > 2) sample(pointer); rangeDragCleanup?.(); };
    rangeDragCleanup = () => {
      doc.removeEventListener("pointermove", move, true);
      doc.removeEventListener("pointerup", finish, true);
      doc.removeEventListener("pointercancel", rangeDragCleanup, true);
      rangeDragCleanup = null;
    };
    doc.addEventListener("pointermove", move, true);
    doc.addEventListener("pointerup", finish, true);
    doc.addEventListener("pointercancel", rangeDragCleanup, true);
  }

  function intervalKeydown(event) {
    const track = event.target.closest?.("[data-interval-track]");
    if (!track || track.getAttribute("aria-disabled") === "true") return;
    const spec = intervalSpec(state.slot?.kind, dict(state.source));
    if (!spec) return;
    const rows = currentIntervals(spec);
    const index = Math.max(0, Math.min(rows.length - 1, view.selectedInterval || 0));
    if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault(); rows.splice(index, 1); setIntervals(rows, Math.max(0, index - 1)); return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (rows.length >= MAX_ANALYSIS_RANGES) return;
      const start = spec.min;
      const end = spec.kind === "video" ? start : Math.min(spec.max, start + .1);
      setIntervals([...rows, {start, end}], rows.length); return;
    }
    if (rows.length && (event.key === "PageDown" || event.key === "PageUp")) {
      event.preventDefault(); view.selectedInterval = (index + (event.key === "PageDown" ? 1 : rows.length - 1)) % rows.length;
      paintIntervalTrack(spec, rows); return;
    }
    if (!rows.length) return;
    const row = {...rows[index]};
    const step = spec.kind === "video" ? (event.shiftKey ? 10 : 1) : (event.shiftKey ? 1 : .1);
    const delta = event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0;
    if (delta) {
      const start = Math.max(spec.min, Math.min(spec.max - (row.end - row.start), row.start + delta));
      row.end += start - row.start; row.start = start;
    } else if (event.key === "Home") { row.end -= row.start - spec.min; row.start = spec.min; }
    else if (event.key === "End") { row.start += spec.max - row.end; row.end = spec.max; }
    else return;
    event.preventDefault(); rows[index] = row; setIntervals(rows, index);
  }

  function previewFields(includeText = false) {
    const fields = {categories: selectedCategories(), ...destinations()};
    const textChanged = matchesDraft(view.resultTextDraft, state) &&
      view.resultTextDraft.value !== String(state.result_text ?? "");
    if (includeText || textChanged) {
      fields.result_text = frame.querySelector("[data-result-text]")?.value ?? "";
      fields.result_text_categories = list(view.resultTextDraft?.categories);
    }
    return fields;
  }

  function savePreview(includeText = false) {
    clearTimeout(deliveryTimer);
    const fields = previewFields(includeText);
    view.deliveryDraft = {shot_uuid: state.shot_uuid, ...fields};
    command("delivery", fields);
  }

  function sendPreview() {
    if (!canSend(state)) return;
    clearTimeout(deliveryTimer);
    const draft = dirtyPromptField();
    command("send", {role: state.role, source_id: state.slot.source_id, cache_key: state.slot.result.cache_key,
      ...previewFields(), ...(draft ? {field: draft.field, text: draft.value} : {})});
  }

  function dirtyPromptField() {
    const draft = view.fieldDraft;
    return state.role === "before" && matchesDraft(draft, state) &&
      draft.value !== String(dict(state.slot?.fields)[draft.field] ?? "") ? draft : null;
  }

  function savePromptField() {
    clearTimeout(deliveryTimer);
    const draft = dirtyPromptField();
    if (draft) command("set_field", {field: draft.field, text: draft.value});
  }

  function finishNavigation(next) {
    if (next.action === "field_tab") {
      view.promptField = next.fields.field;
      paint();
      frame.querySelector(`[data-field-tab="${view.promptField}"]`)?.focus({preventScroll: true});
    } else {
      command(next.action, next.fields);
    }
  }

  function navigate(action, fields) {
    const next = {action, fields};
    if (renderLocked(state) && action === "select_shot") finishNavigation(next);
    else if (dirtyPromptField()) {
      queuedNavigation = next;
      savePromptField();
    } else if (matchesDraft(view.resultTextDraft, state) &&
        view.resultTextDraft.value !== String(state.result_text ?? "")) {
      queuedNavigation = next;
      savePreview(true);
    } else {
      finishNavigation(next);
    }
  }

  function click(event) {
    const button = event.target.closest?.("button");
    if (!button || button.disabled || button.closest("[data-hmb-native-actions],[data-hmb-native-identity]")) return;
    event.stopPropagation();
    if (button.dataset.shot) {
      if (button.dataset.shot !== state.shot_uuid) navigate("select_shot", {shot_uuid: button.dataset.shot});
      return;
    }
    if (button.dataset.role) {
      if (button.dataset.role !== (state.role || "after")) navigate("set_role", {role: button.dataset.role});
      return;
    }
    if (button.dataset.fieldTab) {
      if (button.dataset.fieldTab !== view.promptField) navigate("field_tab", {field: button.dataset.fieldTab});
      return;
    }
    const action = button.dataset.action;
    if (action === "analyze") {
      command(action, {...configuration(), confirmed_paid: true, reanalyze: Boolean(state.slot?.result?.cache_key)});
    } else if (action === "send") {
      sendPreview();
    } else if (action === "toggle-range") {
      rangeDragCleanup?.();
      if (state.slot?.kind === "video") view.videoRangesEnabled = !view.videoRangesEnabled;
      else view.audioRangesCollapsed = !view.audioRangesCollapsed;
      paint();
    } else if (action === "remove-interval") {
      const spec = intervalSpec(state.slot?.kind, dict(state.source));
      const rows = currentIntervals(spec);
      const index = Math.max(0, Math.min(rows.length - 1, view.selectedInterval || 0));
      rows.splice(index, 1);
      setIntervals(rows, Math.max(0, index - 1));
    } else if (action) {
      command(action);
    }
  }

  function change(event) {
    const control = event.target;
    if (pending?.action === "send") return;
    if (control.matches("[data-kind]")) {
      view.kind = control.value;
      paint();
    } else if (control.matches("[data-source]") && control.value) {
      command("select_source", {kind: view.kind, source_id: control.value});
    } else if (control.matches("[data-category],[data-results-only]")) {
      savePreview();
    } else if (control.matches("[data-result-text]")) {
      if (control.value !== String(state.result_text ?? "")) {
        clearTimeout(deliveryTimer);
        deliveryTimer = setTimeout(() => { if (!pending) savePreview(true); }, 0);
      } else view.resultTextDraft = null;
    } else if (control.matches("[data-field-text]")) {
      clearTimeout(deliveryTimer);
      if (dirtyPromptField()) deliveryTimer = setTimeout(() => { if (!pending) savePromptField(); }, 0);
      else view.fieldDraft = null;
    }
  }

  function input(event) {
    if (event.target.matches("[data-result-text]")) {
      const prior = matchesDraft(view.resultTextDraft, state) ? view.resultTextDraft : null;
      view.resultTextDraft = {shot_uuid: state.shot_uuid, value: event.target.value,
        categories: prior ? prior.categories : selectedCategories()};
    } else if (event.target.matches("[data-field-text]")) {
      view.fieldDraft = {shot_uuid: state.shot_uuid, field: event.target.dataset.fieldText, value: event.target.value};
    }
  }

  function holdCanvasInput(event) {
    if (event.button === 1) return;
    const target = event.target;
    // Let click save the active draft. A blur-save on a slow press would
    // disable the destination tab or Send before the pointer is released.
    if (event.type === "mousedown" && event.button === 0 && target.closest?.("[data-action=send],[data-field-tab]") &&
        frame.contains(doc.activeElement) && doc.activeElement.matches("[data-field-text],[data-result-text]")) {
      event.preventDefault();
    }
    if (target.closest?.("button,input,select,textarea,video,audio,.ha-overview") &&
        !target.closest("[data-hmb-native-actions],[data-hmb-native-identity]")) event.stopPropagation();
  }

  function nativeHeader(event) {
    const active = event.detail?.active === true;
    if (disposed || event.target !== root || view.nativeHeader === active) return;
    view.nativeHeader = active;
    if (view.nativeHeader) root.setAttribute("data-hmb-native-header", "active");
    else root.removeAttribute("data-hmb-native-header");
  }

  function previewError(event) {
    const media = event.target;
    if (!media.matches?.(".ha-preview :is(img,video,audio)")) return;
    media.parentElement.setAttribute("data-preview-failed", "");
  }

  frame.addEventListener("click", click);
  frame.addEventListener("change", change);
  frame.addEventListener("input", input);
  frame.addEventListener("pointerdown", intervalPointerDown);
  frame.addEventListener("keydown", intervalKeydown);
  frame.addEventListener("error", previewError, true);
  for (const name of ["pointerdown", "mousedown", "keydown", "keyup"]) frame.addEventListener(name, holdCanvasInput);
  const controller = {
    update(next = {}) {
      if (disposed) return;
      const previous = state;
      const payload = next.value ?? next.parameterValue ?? next.data;
      // An identical serialized host echo can still carry new callbacks.
      // Do not skip acknowledgements, lock changes or mutable objects.
      if (!pending && typeof payload === "string" && payload === lastPayload &&
          Boolean(next.disabled) === lastDisabled) {
        latest = next;
        return;
      }
      const incoming = read(next);
      if (incoming.__hmb_analysis_command || (pending && !Number.isSafeInteger(incoming.revision))) return;
      if (Number.isSafeInteger(incoming.revision) && incoming.revision < previous.revision) return;
      const shape = paintShape(incoming);
      const disabledChanged = Boolean(next.disabled) !== lastDisabled;
      // A new revision is needed for the next command, but is never displayed.
      const revisionOnly = !pending && !notice && !displayPage && !disabledChanged && shape === lastShape &&
        Number.isSafeInteger(previous.revision) && Number.isSafeInteger(incoming.revision) && incoming.revision > previous.revision;
      const changed = disabledChanged || shape !== lastShape || incoming.revision !== previous.revision;
      state = snapshot(incoming, payload, shape, shape === lastShape ? previous : null);
      lastPayload = payload;
      lastShape = shape;
      lastDisabled = Boolean(next.disabled);
      latest = next;
      if(displayPage && (state.channel_uuid !== previous.channel_uuid || state.role !== previous.role ||
          !list(state.shots).some(row=>row.shot_uuid===displayPage.shot_uuid))) displayPage=null;
      const contextChanged = state.channel_uuid !== previous.channel_uuid || state.shot_uuid !== previous.shot_uuid ||
        state.role !== previous.role || state.slot?.kind !== previous.slot?.kind;
      const sourceChanged = contextChanged || state.slot?.source_id !== previous.slot?.source_id;
      const resultChanged = sourceChanged || state.slot?.result?.cache_key !== previous.slot?.result?.cache_key ||
        state.slot?.result?.manual_run_id !== previous.slot?.result?.manual_run_id;
      if (resultChanged) queuedNavigation = null;
      if (pending && state.ack === pending.id && (!["delivery","send"].includes(pending.action) ||
          (state.channel_uuid === pending.channel_uuid && state.shot_uuid === pending.shot_uuid))) {
        displayPage = null;
        const completedAction = pending.action;
        pending = null;
        clearTimeout(timer);
        if (!state.error && completedAction === "analyze") view.intervalDraft = null;
        view.deliveryDraft = null;
        if (state.error) {
          queuedNavigation = null;
        } else {
          view.resultTextDraft = null;
          if (completedAction === "set_field" || completedAction === "send") view.fieldDraft = null;
          if (queuedNavigation) {
            const next = queuedNavigation;
            // A host update in this turn can still replace the Shot or source.
            queueMicrotask(() => {
              if (queuedNavigation !== next) return;
              queuedNavigation = null;
              if (!disposed && !pending) finishNavigation(next);
            });
          } else if (completedAction === "delivery" && dirtyPromptField()) {
            queueMicrotask(() => { if (!disposed && !pending) savePromptField(); });
          }
        }
      }
      if (resultChanged) {
        // Late blur and pointer events belong to the previous result.
        clearTimeout(deliveryTimer);
        view.deliveryDraft = null;
        view.resultTextDraft = null;
        view.fieldDraft = null;
      }
      if (sourceChanged) {
        if (state.role !== previous.role) view.promptField = allPromptFields;
        rangeDragCleanup?.();
        if (contextChanged) view.kind = state.slot?.kind || "image";
        view.intervalDraft = null;
        view.selectedInterval = 0;
        view.videoRangesEnabled = false;
      }
      if (changed && !revisionOnly) {
        notice = "";
        const modelOption = frame.querySelector('[data-model] option[value=""]');
        if (modelOption && !disabledChanged &&
            state.default_model !== previous.default_model &&
            JSON.stringify({...state, default_model: previous.default_model}) === JSON.stringify(previous)) {
          modelOption.textContent = state.default_model || "None";
        } else paint();
      }
    },
    cleanup() {
      if (disposed) return;
      disposed = true;
      clearTimeout(timer);
      clearTimeout(deliveryTimer);
      rangeDragCleanup?.();
      frame.removeEventListener("click", click);
      frame.removeEventListener("change", change);
      frame.removeEventListener("input", input);
      frame.removeEventListener("pointerdown", intervalPointerDown);
      frame.removeEventListener("keydown", intervalKeydown);
      frame.removeEventListener("error", previewError, true);
      for (const name of ["pointerdown", "mousedown", "keydown", "keyup"]) frame.removeEventListener(name, holdCanvasInput);
      root.removeEventListener("hmb-color-lut-header-state", nativeHeader);
      doc.dispatchEvent(new doc.defaultView.CustomEvent("hmb-color-lut-header-retire", {detail: {container: root}}));
      frame.remove();
      delete container.__hmbAnalysisController;
    },
  };
  container.__hmbAnalysisController = controller;
  paint();
  const root = frame.querySelector(".hmb-analysis");
  root.addEventListener("hmb-color-lut-header-state", nativeHeader);
  doc.dispatchEvent(new doc.defaultView.CustomEvent("hmb-color-lut-header-ready", {detail: {container: root}}));
  return controller;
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
  return attachHmbPanel(HMBAnalysisAgentWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBAnalysisAgentWidget(container, props) {
  // Stock owns the fixed height of its hidden ruler and footer handles.
  // Only the live row should start a preview or claim the header portals.
  const copy = container?.matches?.(".widget-container") && !container.closest?.("[data-stack-row]")
    && container.closest?.('[data-parameter-name="HMB_ANALYSIS_UI_STATE"]')
      ?.closest?.(".react-flow__node .absolute.pointer-events-none");
  if (copy && ((copy.matches(".left-0.right-0") && copy.style.visibility === "hidden")
      || copy.matches('.opacity-0[data-handle-param="HMB_ANALYSIS_UI_STATE"]'))) {
    return { update() {}, cleanup() {} };
  }
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
