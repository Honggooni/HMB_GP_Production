// Standalone Griptape widget: one persistent mount, local LUT preview and captured commands.
export const HMB_COLOR_LUT_SCHEMA_VERSION = 1;
export const HMB_COLOR_LUT_CUBE_SIZE = 33;
export const HMB_COLOR_LUT_PRECISION_VERSION = 2;
export const HMB_COLOR_LUT_MAX_STEP = 12;
export const HMB_COLOR_LUT_ONLY_SHOT_VALUE = "__hmb_only__";
export const HMB_COLOR_LUT_COMMAND_FIELD = "__hmb_color_lut_command__";
export const HMB_COLOR_LUT_SHOT_PALETTE = Object.freeze({ 1: "#F472B6", 2: "#3B82F6", 3: "#10B981", 4: "#8B5CF6", 5: "#EAB308" });
export const HMB_COLOR_LUT_CONTROLS = Object.freeze(["exposure", "temperature", "contrast", "saturation", "shadows", "highlights"]);
const record = (v) => v && typeof v === "object" && !Array.isArray(v) ? v : {};
const clean = (v, max = 4096) => String(v ?? "").trim().slice(0, max);
const finite = (v, fallback = 0) => Number.isFinite(Number(v)) ? Number(v) : fallback;
const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
const escape = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const copy = (v) => JSON.parse(JSON.stringify(v));

export function hmbColorLUTSettings(value = {}) {
  const raw = record(value), result = { enabled: raw.enabled === true, precision_version: HMB_COLOR_LUT_PRECISION_VERSION };
  // Strengths keep their original [-3, 3] domain. Only the slider granularity
  // changes; loading an old preset must not round or weaken its actual look.
  for (const key of HMB_COLOR_LUT_CONTROLS) result[key] = raw.precision_version === HMB_COLOR_LUT_PRECISION_VERSION
    ? Math.round(clamp(finite(raw[key]), -3, 3) * 4) / 4 : clamp(Math.trunc(finite(raw[key])), -3, 3);
  return result;
}
export const hmbColorLUTStrengthFromStep = (step) => Math.round(clamp(finite(step), -HMB_COLOR_LUT_MAX_STEP, HMB_COLOR_LUT_MAX_STEP)) * 3 / HMB_COLOR_LUT_MAX_STEP;
const sliderStep = (strength) => Math.round(strength * HMB_COLOR_LUT_MAX_STEP / 3);
export function hmbColorLUTShotCatalog(value) {
  const s = record(value);
  if (s.schema !== "hmb-shot-routing-catalog" || s.version !== 1 || !clean(s.publisher_instance_uuid, 128) || !clean(s.channel_uuid, 128)
    || !Number.isSafeInteger(s.generation) || s.generation < 1 || !/^[a-f0-9]{64}$/i.test(s.metadata_sha256 || "")
    || !Array.isArray(s.shots) || !s.shots.length || s.shots.length > 5) return {};
  const ids = new Set(), nums = new Set(), shots = [];
  for (const raw of s.shots) {
    const shot = record(raw), id = clean(shot.shot_uuid, 128), n = shot.number;
    if (!id || ids.has(id) || !Number.isInteger(n) || n < 1 || n > 5 || nums.has(n) || !clean(shot.name, 128)
      || !Number.isSafeInteger(shot.revision) || shot.revision < 0) return {};
    ids.add(id); nums.add(n);
    shots.push({ shot_uuid: id, number: n, name: clean(shot.name, 128), revision: shot.revision });
  }
  return { schema: s.schema, version: 1, publisher_instance_uuid: clean(s.publisher_instance_uuid, 128), channel_uuid: clean(s.channel_uuid, 128),
    generation: s.generation, metadata_sha256: s.metadata_sha256.toLowerCase(), shots: shots.sort((a, b) => a.number - b.number) };
}
const onlyShot = () => ({ channel_uuid: "", shot_uuid: "", number: 1, name: "Only" });
const uploadProject = (value) => {
  const p = record(value), id = clean(p.id, 128), name = clean(p.name, 256);
  const displayName = clean(p.display_name, 256);
  return /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(id) && name
    ? { id, name, ...(displayName ? { display_name: displayName } : {}) } : null;
};
function projectOptions(state) {
  if (state.shot.shot_uuid) {
    return `<option value="${escape(state.project_id)}">${escape(state.project_display_name || state.project.name || "—")}</option>`;
  }
  const manual = state.manual_project;
  const option = (id, label, disabled = false) =>
    `<option value="${escape(id)}"${disabled ? " disabled" : ""}>${escape(label)}</option>`;
  const t = TEXT[state.language];
  const notice = { login: t.projectLogin, empty: t.projectEmpty, unavailable: t.projectRetry }[state.upload_projects_notice];
  const options = [option("", notice || t.projectSelect)];
  if (manual.id && !state.upload_projects.some(project => project.id === manual.id)) {
    options.push(option(manual.id, state.manual_project_display_name || manual.name, true));
  }
  for (const project of state.upload_projects) options.push(option(project.id, project.display_name || project.name));
  return options.join("");
}
export function hmbColorLUTShotOptions(value) {
  const state = record(value), catalog = hmbColorLUTShotCatalog(state.shot_catalog);
  const selected = catalog.channel_uuid === state.shot?.channel_uuid && catalog.shots?.find((s) => s.shot_uuid === state.shot?.shot_uuid);
  return [{ key: HMB_COLOR_LUT_ONLY_SHOT_VALUE, ...onlyShot(), number: 0, only: true, selected: !selected }, ...(catalog.shots || []).filter(shot =>
    shot.shot_uuid === selected?.shot_uuid || !(state.claimed_lut_shots || []).includes(shot.shot_uuid)).map((shot) => ({
    ...shot, channel_uuid: catalog.channel_uuid, key: `${catalog.channel_uuid}\u001f${shot.shot_uuid}`, only: false, selected: shot.shot_uuid === selected?.shot_uuid,
  }))];
}
export function hmbColorLUTShotAccent(state) {
  const selected = hmbColorLUTShotOptions(state).find((option) => option.selected);
  return HMB_COLOR_LUT_SHOT_PALETTE[selected?.number] || "#64748B";
}
export function hmbColorLUTState(input = {}) {
  const wrapper = record(input);
  let value = wrapper.value ?? wrapper.parameterValue ?? wrapper.defaultValue ?? input;
  if (typeof value === "string") { try { value = JSON.parse(value); } catch { value = {}; } }
  const s = record(value), catalog = hmbColorLUTShotCatalog(s.shot_catalog ?? wrapper.shot_catalog);
  const rawShot = record(s.shot ?? wrapper.shot);
  const selected = catalog.channel_uuid === rawShot.channel_uuid && catalog.shots?.find((shot) => shot.shot_uuid === rawShot.shot_uuid);
  const shot = selected ? { channel_uuid: catalog.channel_uuid, shot_uuid: selected.shot_uuid, number: selected.number, name: selected.name } : onlyShot();
  const source = record(s.source), output = record(s.output), status = record(s.status), result = record(s.result), upload = record(s.web_upload);
  const profiles = (Array.isArray(s.profiles) ? s.profiles : []).filter((p) => p && p.name).map((p) => ({
    id: clean(p.id, 128), name: clean(p.name, 80), project_id: clean(p.project_id), settings: hmbColorLUTSettings(p.settings),
    deletable: p.deletable === true, read_only: p.read_only === true,
  }));
  const sourceMatches = shot.shot_uuid ? source.shot_uuid === shot.shot_uuid && source.channel_uuid === shot.channel_uuid : !source.shot_uuid;
  const manualProject = uploadProject(s.manual_project) || {};
  const projects = (Array.isArray(s.upload_projects) ? s.upload_projects : []).slice(0, 100).map(uploadProject).filter(Boolean);
  const manualReady = manualProject.id && projects.some(p => p.id === manualProject.id && p.name === manualProject.name) && source.path;
  return { schema_version: 1, revision: Math.max(0, Math.trunc(finite(s.revision))), language: s.language === "en" ? "en" : "ko",
    shot_edit_locks: Array.isArray(s.shot_edit_locks) ? s.shot_edit_locks : [],
    claimed_lut_shots: Array.isArray(s.claimed_lut_shots) ? s.claimed_lut_shots : [],
    shot, shot_catalog: catalog, project_id: clean(s.project_id), project: record(s.project), preset_name: clean(s.preset_name, 80), preset_id: clean(s.preset_id, 128), profiles,
    project_display_name: clean(s.project_display_name, 256),
    manual_project_display_name: clean(s.manual_project_display_name, 256),
    manual_project: manualProject, upload_projects: projects,
    upload_group: { id: clean(record(s.upload_group).id, 128), name: clean(record(s.upload_group).name, 256) },
    upload_group_status: clean(s.upload_group_status, 32),
    upload_groups: (Array.isArray(s.upload_groups) ? s.upload_groups : []).map(g => ({ id: clean(record(g).id, 128), name: clean(record(g).name, 256) })).filter(g => g.id),
    manual_group_id: clean(s.manual_group_id, 128), manual_group_owner: clean(s.manual_group_owner, 64),
    upload_group_selectable: s.upload_group_selectable === true,
    upload_destination_readonly: s.upload_destination_readonly === true,
    upload_projects_notice: clean(s.upload_projects_notice, 32), manual_episode: clean(s.manual_episode, 4), upload_episodes_status: clean(s.upload_episodes_status, 32),
    upload_episodes: Array.isArray(s.upload_episodes) ? s.upload_episodes.filter(e => typeof e === "string" && /^e[0-9]{3}$/.test(e)) : [],
    settings: hmbColorLUTSettings(s.settings), source: sourceMatches ? { path: clean(source.path), url: clean(source.url), name: clean(source.name, 256),
      revision: clean(source.revision, 128), grade_unavailable: clean(source.grade_unavailable, 512), shot_uuid: clean(source.shot_uuid, 128), channel_uuid: clean(source.channel_uuid, 128),
      width: Math.max(0, finite(source.width)), height: Math.max(0, finite(source.height)), fps: Math.max(0, finite(source.fps)), duration: Math.max(0, finite(source.duration)) } : {},
    audio_mix: { enabled: record(s.audio_mix).enabled === true, original_audio: record(s.audio_mix).original_audio === "mute" ? "mute" : "preserve", source: record(s.audio_mix).source === "rendered" ? "rendered" : "current" },
    sound: { connected: record(s.sound).connected === true, revision: clean(record(s.sound).revision, 128) },
    output: { codec: ["hevc10", "prores", "ffv1"].includes(output.codec) ? output.codec : "hevc10", manual_output_enabled: output.manual_output_enabled === true, path: clean(output.path) },
    status: { phase: clean(status.phase, 40) || "idle", message: clean(status.message), progress: clamp(finite(status.progress)) },
    web_upload: { enabled: upload.enabled === true && Boolean(shot.shot_uuid || manualReady), phase: clean(upload.phase, 32), reason: clean(upload.reason, 512),
      ...(shot.shot_uuid && upload.published_shot?.channel_uuid === shot.channel_uuid
        && upload.published_shot?.shot_uuid === shot.shot_uuid && ["complete", "media_retry", "ready"].includes(upload.phase)
        ? {published_shot:{channel_uuid:shot.channel_uuid,shot_uuid:shot.shot_uuid}} : {}) },
    result: { ...result, path: clean(result.path), url: clean(result.url) } };
}
export const hmbNormalizeColorLUTWidgetValue = hmbColorLUTState;

export function hmbColorLUTSelectedProfile(state) {
  if (!state?.preset_id) return null;
  const matches = (state.profiles || []).filter((profile) => profile.id === state.preset_id
    && profile.project_id === state.project_id && profile.name === state.preset_name);
  return matches.length === 1 ? matches[0] : null;
}
export function hmbColorLUTCanDeleteProfile(state) {
  const profile = hmbColorLUTSelectedProfile(state);
  return Boolean(profile?.deletable === true && profile.read_only !== true);
}

// Same display-domain transform as hmb_color_lut_engine.py; cube vertices are
// rounded to the exported .cube precision before float32 preview storage.
export function hmbColorLUTTransform(rgb, settings) {
  return transformNormalized(rgb, hmbColorLUTSettings(settings));
}
function transformNormalized(rgb, s) {
  let [r, g, b] = rgb.map((v) => clamp(finite(v)));
  if (!s.enabled) return [r, g, b];
  const exposure = 2 ** (0.22 * s.exposure);
  r = r * exposure + 7 / 255 * s.temperature; g *= exposure; b = b * exposure - 7 / 255 * s.temperature;
  let y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const lum = clamp(y), offset = 0.04 * s.shadows * (1 - lum) ** 2 + 0.04 * s.highlights * lum ** 2;
  const contrast = 1 + 0.13 * s.contrast;
  r = (r + offset - 0.5) * contrast + 0.5; g = (g + offset - 0.5) * contrast + 0.5; b = (b + offset - 0.5) * contrast + 0.5;
  y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const sat = 1 + 0.16 * s.saturation;
  return [r, g, b].map((v) => clamp(y + (v - y) * sat));
}
export function hmbColorLUTCube(settings, size = HMB_COLOR_LUT_CUBE_SIZE) {
  if (!Number.isInteger(size) || size < 2 || size > 65) throw new Error("Unsupported cube size.");
  const normalized = hmbColorLUTSettings(settings);
  const cube = new Float32Array(size ** 3 * 3);
  fillCube(cube, normalized, size, 0, size ** 3);
  return cube;
}
function fillCube(cube, normalized, size, start, end) {
  const plane = size * size;
  for (let cell = start; cell < end; cell++) {
    const r = cell % size, g = Math.floor(cell / size) % size, b = Math.floor(cell / plane);
    const rgb = transformNormalized([r / (size - 1), g / (size - 1), b / (size - 1)], normalized);
    for (let channel = 0; channel < 3; channel++) cube[cell * 3 + channel] = Math.floor(rgb[channel] * 1e9 + .5) / 1e9;
  }
}
// One slider movement must not occupy an entire animation frame. The same
// vertex math and order as the exported cube are spread across short tasks.
export function hmbColorLUTCubeChunked(settings, schedule, cancelScheduled, complete, size = HMB_COLOR_LUT_CUBE_SIZE, chunkSize = 4096) {
  if (!Number.isInteger(size) || size < 2 || size > 65) throw new Error("Unsupported cube size.");
  const normalized = hmbColorLUTSettings(settings), cube = new Float32Array(size ** 3 * 3);
  const total = size ** 3;
  let next = 0, ticket = 0, cancelled = false;
  const step = () => {
    ticket = 0;
    if (cancelled) return;
    const end = Math.min(total, next + Math.max(1, Math.trunc(chunkSize)));
    fillCube(cube, normalized, size, next, end);
    next = end;
    if (next < total) ticket = schedule(step);
    else complete(cube);
  };
  ticket = schedule(step);
  return () => { cancelled = true; if (ticket) cancelScheduled(ticket); };
}
export function hmbColorLUTSample(cube, rgb, size = HMB_COLOR_LUT_CUBE_SIZE) {
  const p = rgb.map((v) => clamp(v) * (size - 1)), lo = p.map(Math.floor), hi = lo.map((v) => Math.min(size - 1, v + 1)), f = p.map((v, i) => v - lo[i]);
  const out = [0, 0, 0];
  for (let z = 0; z < 2; z++) for (let y = 0; y < 2; y++) for (let x = 0; x < 2; x++) {
    const index = (((z ? hi[2] : lo[2]) * size + (y ? hi[1] : lo[1])) * size + (x ? hi[0] : lo[0])) * 3;
    const weight = (x ? f[0] : 1 - f[0]) * (y ? f[1] : 1 - f[1]) * (z ? f[2] : 1 - f[2]);
    for (let c = 0; c < 3; c++) out[c] += cube[index + c] * weight;
  }
  return out;
}
// The 2D fallback avoids allocating several arrays for every video pixel.
// Keep the same eight samples and summation order as hmbColorLUTSample.
export function hmbColorLUTGradePixels(data, width, cube, mode, wipe, size = HMB_COLOR_LUT_CUBE_SIZE) {
  const scale = size - 1, compareEdge = wipe * width;
  for (let i = 0; i < data.length; i += 4) {
    if (mode === 1 && (i / 4) % width < compareEdge) continue;
    const rp = data[i] / 255 * scale, gp = data[i + 1] / 255 * scale, bp = data[i + 2] / 255 * scale;
    const r0 = Math.floor(rp), g0 = Math.floor(gp), b0 = Math.floor(bp);
    const r1 = Math.min(scale, r0 + 1), g1 = Math.min(scale, g0 + 1), b1 = Math.min(scale, b0 + 1);
    const rf = rp - r0, gf = gp - g0, bf = bp - b0;
    let red = 0, green = 0, blue = 0;
    for (let z = 0; z < 2; z++) for (let y = 0; y < 2; y++) for (let x = 0; x < 2; x++) {
      const index = (((z ? b1 : b0) * size + (y ? g1 : g0)) * size + (x ? r1 : r0)) * 3;
      const weight = (x ? rf : 1 - rf) * (y ? gf : 1 - gf) * (z ? bf : 1 - bf);
      red += cube[index] * weight; green += cube[index + 1] * weight; blue += cube[index + 2] * weight;
    }
    data[i] = Math.round(red * 255); data[i + 1] = Math.round(green * 255); data[i + 2] = Math.round(blue * 255);
  }
  return data;
}
// Preview-only budget. Export/codec/source FPS never consume this state.
export function hmbColorLUTFallbackBudget() {
  const widths = [640, 480, 320], rates = [30, 24, 18];
  let level = 0, slow = 0, fast = 0, average = 0, lastFrame = -Infinity;
  return {
    get width() { return widths[level]; },
    get fps() { return level === 2 && average > 20 ? 12 : rates[level]; },
    due(now) { return now - lastFrame >= 1000 / this.fps - 0.5; },
    mark(now) { lastFrame = now; },
    observe(ms) {
      if (!Number.isFinite(ms) || ms < 0) return;
      average = average ? average * 0.7 + ms * 0.3 : ms;
      slow = average > 12 ? slow + 1 : 0;
      fast = average < 6 ? fast + 1 : 0;
      if (slow >= 3 && level < widths.length - 1) { level++; slow = 0; fast = 0; average = 0; }
      else if (fast >= 60 && level > 0 && average * (widths[level - 1] / widths[level]) ** 2 < 9) {
        level--; slow = 0; fast = 0; average = 0;
      }
    },
    reset() { level = 0; slow = 0; fast = 0; average = 0; lastFrame = -Infinity; },
  };
}
export function hmbColorLUTCommand(action, state, id = `cl-${Date.now()}-${Math.random().toString(36).slice(2)}`) {
  if (!["browse_video", "export", "export_upload", "cancel", "save_profile", "delete_profile", "upload_web", "select_upload_group", "select_upload_project", "refresh_upload_projects", "select_upload_episode", "refresh_upload_episodes"].includes(action)) throw new Error("Unsupported Color LUT action.");
  const captured = hmbColorLUTState(state);
  if (action === "delete_profile") {
    if (!hmbColorLUTCanDeleteProfile(captured)) throw new Error("Select a saved personal preset before deleting.");
    return { id, action, state: captured, preset_id: captured.preset_id, project_id: captured.project_id, preset_name: captured.preset_name };
  }
  return { id, action, state: captured };
}

const TEXT = {
  ko: { subtitle: "최종 영상 컬러 마감", language: "언어", shot: "바인딩 샷", preview: "미리보기", original: "원본", compare: "비교", graded: "보정", wipe: "비교 위치",
    browse: "영상 불러오기", standalone: "Only · 독립 영상 입력", empty: "완료 영상을 연결하거나 영상 불러오기로 시작하세요", loading: "영상을 불러오는 중", ready: "준비됨", sourceError: "영상을 읽을 수 없습니다", previewError: "컬러 미리보기를 표시할 수 없습니다", transportError: "상태 전송을 사용할 수 없습니다", commandError: "요청을 전달할 수 없습니다",
    play: "▶ 재생", pause: "Ⅱ 일시정지", step: "한 프레임", seek: "프레임 탐색", frame: "프레임", enable: "사용", grade: "프로젝트 룩 · 샷 보정", group: "그룹", groupUnassigned: "미분류", groupNamePending: "소속 그룹 · 이름 확인 중", groupBrowseOnly: "이 그룹은 조회 전용입니다. 업로드하려면 내 소속 그룹 또는 My Box를 선택하세요.", groupAutomatic: "서버 자동 배정", groupUnavailable: "그룹 조회 불가", privateGroup: "개인", project: "프로젝트", episode: "에피소드", filenameEpisode: "파일명 기준", projectSelect: "프로젝트 선택", projectLogin: "Generator 로그인 후 다시 조회", projectEmpty: "업로드 가능한 프로젝트 없음", projectRetry: "클릭하여 다시 조회", reset: "원본 값", upload: "웹 업로드", uploadCheck: "업로드 상태 확인", uploadRetry: "다시 업로드", uploaded: "웹 업로드 완료", uploading: "웹 업로드 중…", neutral: "기본", stage: "단계",
    exposure: "노출", temperature: "색온도", contrast: "대비", saturation: "채도", shadows: "그림자", highlights: "하이라이트", low: ["어둡게", "차갑게", "부드럽게", "낮게", "깊게", "억제"], high: ["밝게", "따뜻하게", "선명하게", "높게", "밝게", "강조"],
    enabled: "샷별 보정 적용 중", disabled: "원본 유지 · 보정 사용 안함", live: "조절 중 미리보기", output: "최종 영상 출력", outputUpload: "최종출력 & 웹 업로드", outputSource: "영상을 연결하거나 불러온 뒤 출력하세요.", outputUploadProject: "업로드할 프로젝트 또는 My Box를 선택하세요.", outputLocalFormat: "FFV1은 웹 업로드 없이 로컬에 무손실 영상으로 출력합니다.", outputNote: "원본 해상도 · FPS 유지 / 원본에서 1회 인코딩", manual: "출력 경로 직접 지정", path: "출력 경로", autoPath: "자동 · 입력 영상 폴더 / 새 버전 파일", customPath: "저장할 전체 파일 경로", codec: "출력 형식", hevc: "HEVC 10-bit · 고품질", prores: "ProRes 422 HQ · 마스터", ffv1: "FFV1 · 무손실", cancel: "출력 취소", result: "출력 영상 열기", pending: "요청을 처리하는 중", bound: "샷 연결", unbound: "샷 바인딩 없음" },
  en: { subtitle: "Final video color finishing", language: "Language", shot: "Bound shot", preview: "Preview", original: "Original", compare: "Compare", graded: "Graded", wipe: "Compare position",
    browse: "Import video", standalone: "Only · Standalone video", empty: "Connect a completed video or import a video to begin", loading: "Loading video", ready: "Ready", sourceError: "Unable to load video", previewError: "Unable to display color preview", transportError: "State transport is unavailable", commandError: "Unable to deliver request",
    play: "▶ Play", pause: "Ⅱ Pause", step: "One frame", seek: "Seek frame", frame: "Frame", enable: "Enable", grade: "Project look · Shot grade", group: "Group", groupUnassigned: "Unclassified", groupNamePending: "Group name pending", groupBrowseOnly: "This group is view-only. To upload, select your assigned group or My Box.", groupAutomatic: "Server assigned", groupUnavailable: "Group unavailable", privateGroup: "Private", project: "Project", episode: "Episode", filenameEpisode: "From filename", projectSelect: "Select project", projectLogin: "Sign in to Generator, then retry", projectEmpty: "No upload projects available", projectRetry: "Click to retry", reset: "Original values", upload: "Upload to web", uploadCheck: "Check upload", uploadRetry: "Retry upload", uploaded: "Uploaded", uploading: "Uploading…", neutral: "Neutral", stage: "stage",
    exposure: "Exposure", temperature: "Temperature", contrast: "Contrast", saturation: "Saturation", shadows: "Shadows", highlights: "Highlights", low: ["Darker", "Cooler", "Softer", "Lower", "Deeper", "Suppress"], high: ["Brighter", "Warmer", "Sharper", "Higher", "Brighter", "Emphasize"],
    enabled: "Shot grade enabled", disabled: "Original · Grading disabled", live: "Live preview while adjusting", output: "Export final video", outputUpload: "Final export & web upload", outputSource: "Connect or import a video before exporting.", outputUploadProject: "Select an upload project or My Box.", outputLocalFormat: "FFV1 exports lossless video locally without web upload.", outputNote: "Original resolution · FPS / Encode once from source", manual: "Set output path", path: "Output path", autoPath: "Automatic · Source folder / New version file", customPath: "Full output file path", codec: "Output format", hevc: "HEVC 10-bit · High quality", prores: "ProRes 422 HQ · Master", ffv1: "FFV1 · Lossless", cancel: "Cancel export", result: "Open output video", pending: "Processing request", bound: "Shot linked", unbound: "No shot binding" },
};
Object.assign(TEXT.ko, { audioSource: "사운드 소스", currentSound: "현재 샷 사운드", renderedSound: "생성 당시 사운드", audioMix: "Audio Mix", soundConnected: "Sound Library 연결됨", soundMissing: "Sound Library를 연결하세요", originalAudio: "원본 오디오", preserveAudio: "유지하며 믹스", muteAudio: "음소거 / 선택 음원만", soundNote: "선택 음원은 새 영상 저장 · 최종출력 & 웹 업로드에 적용됩니다. 색상 보정 OFF 시 가능한 원본 영상은 재인코딩 없이 저장합니다.", saveLocal: "새 영상 저장", uploadSource: "원본 웹 업로드" });
Object.assign(TEXT.en, { audioSource: "Sound source", currentSound: "Current Shot sound", renderedSound: "Sound captured at generation", audioMix: "Audio Mix", soundConnected: "Sound Library connected", soundMissing: "Connect a Sound Library", originalAudio: "Original audio", preserveAudio: "Preserve in mix", muteAudio: "Mute / Selected sounds only", soundNote: "Selected sounds apply to Save new video and Final export & web upload. With grading off, compatible video is copied without re-encoding.", saveLocal: "Save new video", uploadSource: "Upload original" });
const textFor = (s) => TEXT[s.language] || TEXT.ko;
const privateDestination = (s) => (s.shot.shot_uuid ? s.project_id : s.manual_project.id) === "my-box";
const groupLabel = (state) => {
  const t = textFor(state);
  if (privateDestination(state)) return t.privateGroup;
  if (state.upload_group_status === "confirmed") return state.upload_group.name || t.groupNamePending;
  if (state.upload_group_status === "unassigned") return t.groupUnassigned;
  if (state.upload_group_status === "legacy") return t.groupAutomatic;
  if (state.upload_group_status === "unavailable") return t.groupUnavailable;
  return "—";
};
const groupSelectable = state => !state.shot.shot_uuid && !privateDestination(state) && state.upload_group_selectable && state.upload_groups.length > 0;
const groupReadOnlyDestination = state => state.upload_destination_readonly && !privateDestination(state);
const groupOptions = state => {
  const choose = state.upload_groups.length && !state.upload_group.id
    ? `<option value="" disabled>${state.language === "ko" ? "그룹 선택" : "Select group"}</option>` : "";
  return choose + state.upload_groups.map(group =>
    `<option value="${escape(group.id)}">${escape(group.id === "ungrouped" ? textFor(state).groupUnassigned : group.name)}</option>`).join("");
};
const hasUploadDestination = (state) => Boolean(state.shot.shot_uuid
  || (state.manual_project.id && (state.manual_project.id === "my-box" || /^e(?!000)[0-9]{3}$/.test(state.manual_episode))));
const uploadDestinationHint = (state) => state.manual_project.id
  ? (state.language === "ko" ? "업로드할 에피소드를 선택하세요." : "Select an episode to upload.")
  : textFor(state).outputUploadProject;
const exportAction = (state) => {
  const text = textFor(state);
  const local = state.output.codec === "ffv1";
  const label = local ? text.output : text.outputUpload;
  let reason = !state.source.path && !state.source.url ? text.outputSource : "";
  if (!reason && state.source.grade_unavailable) reason = state.source.grade_unavailable;
  if (!reason && state.audio_mix.enabled && !state.sound.connected) reason = text.soundMissing;
  if (!reason && !local && state.web_upload.phase === "offline") reason = state.web_upload.reason || text.transportError;
  if (!reason && !local && !state.shot.shot_uuid && !state.upload_projects.some(project => project.id === state.manual_project.id
    && project.name === state.manual_project.name)) reason = text.outputUploadProject;
  if (!local && !hasUploadDestination(state)) reason = uploadDestinationHint(state);
  if (!local && groupReadOnlyDestination(state)) reason = text.groupBrowseOnly;
  return { action: local ? "export" : "export_upload", label, reason,
    title: reason ? `${reason}${local ? ` ${text.outputLocalFormat}` : ""}` : local ? text.outputLocalFormat : label };
};
const stageLabel = (s, key) => {
  const step = sliderStep(s.settings[key]);
  if (!step) return textFor(s).neutral;
  return `${step > 0 ? "+" : "−"}${Math.abs(step)} ${textFor(s).stage}`;
};
const shotMarkup = (s) => hmbColorLUTShotOptions(s).map((option) => `<option value="${escape(option.key)}"${option.selected ? " selected" : ""}>${escape(option.only ? "Only" : `${String(option.number).padStart(2, "0")} · ${option.name}`)}</option>`).join("");

export function hmbRenderColorLUTWidget(input = {}) {
  const s = hmbColorLUTState(input), t = textFor(s), accent = hmbColorLUTShotAccent(s);
  const groupFields = `<label data-group-fixed${groupSelectable(s) ? " hidden" : ""}><span data-text="group">${escape(t.group)}</span><input data-group type="text" readonly value="${escape(groupLabel(s))}" title="${escape(groupLabel(s))}"></label><label data-group-choice${groupSelectable(s) ? "" : " hidden"}><span data-text="group">${escape(t.group)}</span><select data-group-select>${groupOptions(s)}</select></label>`;
  const label = (key) => `<span data-text="${key}">${escape(t[key])}</span>`;
  const audioDetails = `<div class="cl-audio-mix" data-audio-details${s.audio_mix.enabled ? "" : " hidden"}>
    <label>${label("audioSource")}<select data-audio-source aria-label="${t.audioSource}"><option value="current" data-text="currentSound"${s.audio_mix.source === "current" ? " selected" : ""}>${t.currentSound}</option><option value="rendered" data-text="renderedSound"${s.audio_mix.source === "rendered" ? " selected" : ""}${s.shot.shot_uuid ? "" : " disabled"}>${t.renderedSound}</option></select></label>
    <label>${label("originalAudio")}<select data-original-audio aria-label="${t.originalAudio}"><option value="preserve" data-text="preserveAudio"${s.audio_mix.original_audio === "preserve" ? " selected" : ""}>${t.preserveAudio}</option><option value="mute" data-text="muteAudio"${s.audio_mix.original_audio === "mute" ? " selected" : ""}>${t.muteAudio}</option></select></label>
    <small data-sound-status>${s.sound.connected ? t.soundConnected : t.soundMissing}</small>
    <small data-text="soundNote">${t.soundNote}</small>
  </div>`;
  return `<style>
.hmb-color-lut[data-render-locked="true"] .cl-grade,.hmb-color-lut[data-render-locked="true"] .cl-output,.hmb-color-lut[data-render-locked="true"] [data-lut-shot-number]{filter:grayscale(1)!important}
.hmb-color-lut :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmb-color-lut{--cl-accent:${accent};--cl-rgb:${accent.slice(1).match(/../g).map((x) => parseInt(x, 16)).join(",")};--cl-bg:#090c16;--cl-panel:#0f1726;--cl-line:#283347;--cl-muted:#a7b3c6;color:#e8eef7;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12px;line-height:1.45;background:var(--cl-bg);border:1px solid rgba(var(--cl-rgb),.5);border-radius:11px;overflow:auto;width:100%;height:100%;min-height:640px;container-type:inline-size;color-scheme:dark;box-shadow:0 8px 24px #0004}
.hmb-color-lut *{box-sizing:border-box}.hmb-color-lut [hidden]{display:none!important}.hmb-color-lut :is(button,input,select):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font:inherit}.hmb-color-lut :is(button,select,input[type=text]):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){min-height:32px;border:1px solid #344057;border-radius:6px;background:#0b111d;color:#edf2fa;padding:5px 9px}.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){cursor:pointer}.hmb-color-lut :disabled:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){opacity:.5;cursor:default}.hmb-color-lut :focus-visible:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){outline:2px solid var(--cl-accent);outline-offset:2px}.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *)[aria-pressed=true]{border-color:var(--cl-accent);background:rgba(var(--cl-rgb),.19)}.hmb-color-lut label{min-width:0}
.hmb-color-lut .cl-head{display:flex;align-items:center;gap:12px;padding:0 16px;height:68px;background:linear-gradient(90deg,rgba(var(--cl-rgb),.2),#090c16fa);border-bottom:1px solid rgba(var(--cl-rgb),.4)}.hmb-color-lut .cl-mark{flex:0 0 30px;width:30px;height:30px;display:grid;place-items:center;border:1px solid var(--cl-accent);border-radius:8px;color:var(--cl-accent);font-size:9px;font-weight:950;letter-spacing:.06em}.hmb-color-lut .cl-brand{flex:1;min-width:0;overflow:hidden}.hmb-color-lut .cl-brand strong{display:block;font-size:15px;font-weight:800;white-space:nowrap}.hmb-color-lut .cl-brand small{display:block;color:var(--cl-muted);font-size:9px;white-space:nowrap}.hmb-color-lut .cl-shot-shell{display:flex;gap:7px;align-items:center;flex:0 1 210px;width:210px;min-width:120px}.hmb-color-lut .cl-shot-shell>span{font-size:8px;color:var(--cl-muted);font-weight:900}.hmb-color-lut .cl-shot-shell select{width:100%;height:44px;font-size:13px;font-weight:800;border-color:rgba(var(--cl-rgb),.6);background:rgba(var(--cl-rgb),.1)}.hmb-color-lut option{background:#0b111d}.hmb-color-lut .cl-lang{height:30px;min-width:58px;font-size:12px;font-weight:800;border-color:rgba(var(--cl-rgb),.6)}
.hmb-color-lut .cl-input{display:flex;align-items:center;gap:9px;padding:10px 14px;border-bottom:1px solid var(--cl-line);flex-wrap:wrap}.hmb-color-lut .cl-dot{width:7px;height:7px;border-radius:50%;background:var(--cl-accent)}.hmb-color-lut .cl-source{flex:1;min-width:120px;overflow-wrap:anywhere}.hmb-color-lut .cl-input small{color:var(--cl-muted);font-size:10px}.hmb-color-lut .cl-input button{font-size:11px}.hmb-color-lut .cl-work{display:grid;grid-template-columns:minmax(0,1.85fr) minmax(250px,1fr);gap:12px;padding:12px}.hmb-color-lut :is(.cl-preview,.cl-grade){min-width:0;border:1px solid var(--cl-line);border-radius:8px;background:var(--cl-panel);overflow:hidden}.hmb-color-lut .cl-panel-head{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid var(--cl-line);min-height:46px}.hmb-color-lut .cl-panel-head>span:first-child{flex:1}.hmb-color-lut .cl-mode{display:flex;gap:4px}.hmb-color-lut .cl-mode button{font-size:11px;min-height:28px;padding:4px 8px}
.hmb-color-lut .cl-screen{position:relative;background:#05070c;aspect-ratio:16/10;overflow:hidden}.hmb-color-lut canvas{position:absolute;width:100%;height:100%;object-fit:contain;inset:0}.hmb-color-lut .cl-seam{position:absolute;inset:0 auto 0 50%;width:1px;background:#fff;pointer-events:none}.hmb-color-lut .cl-seam button{position:absolute;top:45%;left:-20px;width:40px;height:40px;min-width:40px;min-height:40px;padding:0;border-radius:50%;background:#142033;border:1px solid #b8c9e1;display:grid;place-items:center;pointer-events:auto;touch-action:none;cursor:ew-resize}.hmb-color-lut .cl-label{position:absolute;top:12px;font-size:11px;padding:4px 8px;border-radius:4px;background:#090e18dc;pointer-events:none}.hmb-color-lut .cl-before{left:12px}.hmb-color-lut .cl-after{right:12px;color:var(--cl-accent)}.hmb-color-lut .cl-empty{position:absolute;inset:0;background:#0a101b;display:grid;place-items:center;padding:20px;text-align:center;color:var(--cl-muted)}.hmb-color-lut input[type=range]{width:100%;accent-color:var(--cl-accent);cursor:pointer;margin:0;min-height:23px;touch-action:pan-y}.hmb-color-lut .cl-transport{padding:12px;border-top:1px solid var(--cl-line)}.hmb-color-lut .cl-player-row{display:flex;align-items:center;gap:8px;margin-top:7px}.hmb-color-lut .cl-player-row small{margin-left:auto;color:var(--cl-muted);font-size:10px;font-variant-numeric:tabular-nums}.hmb-color-lut .cl-player-row button{font-size:11px;min-height:29px}.hmb-color-lut .cl-note{display:flex;justify-content:space-between;gap:8px;padding:10px 12px;border-top:1px solid var(--cl-line);color:var(--cl-muted);font-size:10px}
.hmb-color-lut .cl-grade-body{padding:12px}.hmb-color-lut .cl-project{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr) minmax(0,1fr);gap:8px;margin-bottom:12px}.hmb-color-lut .cl-project label{display:flex;flex-direction:column;gap:5px;color:var(--cl-muted);font-size:11px}.hmb-color-lut .cl-project :is(select,input){width:100%;min-width:0;font-size:12px;text-overflow:ellipsis}.hmb-color-lut .cl-enable{display:flex;align-items:center;gap:6px;font-size:11px}.hmb-color-lut input[type=checkbox]{accent-color:var(--cl-accent);width:14px;height:14px}.hmb-color-lut .cl-control{margin:0 0 9px}.hmb-color-lut .cl-control label{display:flex;flex-direction:column;gap:2px;font-size:12px}.hmb-color-lut .cl-control label>span:first-child{display:flex;justify-content:space-between;gap:6px}.hmb-color-lut .cl-value{color:var(--cl-accent);font-size:11px}.hmb-color-lut .cl-endpoints{display:flex;justify-content:space-between;color:#8795aa;font-size:10px;margin-top:-3px}.hmb-color-lut .cl-grade-actions{display:flex;gap:6px;padding-top:8px;border-top:1px solid var(--cl-line)}.hmb-color-lut .cl-grade-actions button{flex:1;font-size:11px}
.hmb-color-lut .cl-web-upload{display:flex;flex-direction:column;gap:3px;margin-top:4px}.hmb-color-lut .cl-web-upload button{width:100%;font-weight:700;border-color:rgba(var(--cl-rgb),.65)}.hmb-color-lut .cl-web-upload small{color:var(--cl-muted);font-size:10px;line-height:1.4;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;max-height:2.8em}.hmb-color-lut .cl-output{padding:12px;border-top:1px solid var(--cl-line);background:#0c1220}.hmb-color-lut .cl-output-top{display:flex;gap:10px;align-items:center;margin-bottom:9px}.hmb-color-lut .cl-output-top>span{flex:1}.hmb-color-lut .cl-output-top small{color:var(--cl-muted);font-size:10px}.hmb-color-lut .cl-output-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.hmb-color-lut .cl-output-controls label{display:flex;gap:6px;align-items:center;font-size:11px;white-space:nowrap}.hmb-color-lut .cl-output-controls input[type=text]{flex:1;min-width:120px;font-size:11px}.hmb-color-lut .cl-output-controls :is(select,button){font-size:11px}.hmb-color-lut .cl-export{flex:0 0 auto;width:auto;min-width:max-content;white-space:nowrap;padding-inline:20px;background:rgba(var(--cl-rgb),.85);border-color:var(--cl-accent);color:#090d17;font-weight:700}.hmb-color-lut .cl-status{padding:10px 14px;border-top:1px solid var(--cl-line);display:flex;align-items:center;gap:8px;color:#b5c0d0;font-size:11px;min-height:38px;overflow-wrap:anywhere}.hmb-color-lut .cl-status progress{width:80px;accent-color:var(--cl-accent)}.hmb-color-lut .cl-status a{color:var(--cl-accent)}
@container(min-width:721px) and (max-width:950px){.hmb-color-lut .cl-project :is(select,input[type=text]){padding-inline:4px}}
@container(max-width:720px){.hmb-color-lut .cl-head{gap:9px;padding:0 12px}.hmb-color-lut .cl-brand small{display:none}.hmb-color-lut .cl-shot-shell{flex:1;width:auto}.hmb-color-lut .cl-work{grid-template-columns:1fr}.hmb-color-lut .cl-control-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px 16px}.hmb-color-lut .cl-output-controls input[type=text]{min-width:50%;flex-basis:60%}.hmb-color-lut .cl-output-top{flex-wrap:wrap}}
@container(max-width:430px){.hmb-color-lut .cl-mark,.hmb-color-lut .cl-shot-shell>span{display:none}.hmb-color-lut .cl-brand strong{font-size:12px}.hmb-color-lut .cl-lang{min-width:46px;padding-inline:5px}.hmb-color-lut .cl-work{padding:7px}.hmb-color-lut .cl-panel-head{flex-wrap:wrap}.hmb-color-lut .cl-note{flex-wrap:wrap}.hmb-color-lut .cl-output-controls>*{max-width:100%}}
/* Mini Studio 04 visual prototype. Existing geometry, text and behavior remain native. */
.hmb-color-lut{--cl-bg:#0b0f18;--cl-panel:#101725;--cl-line:#202936;--cl-muted:#9caabd;background:linear-gradient(155deg,#101521,#0b0f18 72%);border-color:rgba(var(--cl-rgb),.24);border-radius:22px;box-shadow:0 12px 30px #0003}
.hmb-color-lut :is(button,select,input[type=text]):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){background:#080d15;border-color:#242d3b;border-radius:12px}
.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){background:#1b2533;border-radius:999px;box-shadow:inset 0 1px 0 #ffffff05}
.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *)[aria-pressed=true]{background:rgba(var(--cl-rgb),.18);border-color:rgba(var(--cl-rgb),.5);color:var(--cl-accent)}
.hmb-color-lut .cl-head{background:linear-gradient(100deg,rgba(var(--cl-rgb),.1),#101521 68%);border-bottom-color:#202936}
.hmb-color-lut .cl-mark{background:rgba(var(--cl-rgb),.09);border-color:rgba(var(--cl-rgb),.2);border-radius:999px}
.hmb-color-lut .cl-shot-shell select{background:rgba(var(--cl-rgb),.08);border-color:rgba(var(--cl-rgb),.32)}
.hmb-color-lut option{background:#0b111b}
.hmb-color-lut :is(.cl-preview,.cl-grade){background:#101725;border-color:#202936}
.hmb-color-lut .cl-grade{border-radius:18px}
.hmb-color-lut .cl-panel-head{background:linear-gradient(105deg,#121b28,#101725)}
.hmb-color-lut .cl-empty{background:#0a101b}
.hmb-color-lut .cl-seam button{background:#1b2838;border-color:#6f8198}
.hmb-color-lut .cl-grade-actions button:last-child,.hmb-color-lut .cl-web-upload button{background:rgba(var(--cl-rgb),.1);border-color:rgba(var(--cl-rgb),.32)}
.hmb-color-lut .cl-output{background:#0e1520}
.hmb-color-lut .cl-export{background:var(--cl-accent);border-color:var(--cl-accent);color:#080e16;box-shadow:none}
.hmb-color-lut .cl-output-controls button.cl-export{flex:0 0 auto;width:max-content;min-width:180px;padding-inline:20px;white-space:nowrap}
/* End Mini Studio 04 visual prototype. */
.hmb-color-lut .cl-native-identity,.hmb-color-lut .cl-native-actions{display:none;min-width:0;--node-header-text:#e8eef7}
.hmb-color-lut[data-hmb-native-header=active] .cl-mark,.hmb-color-lut[data-hmb-native-header=active] .cl-brand{display:none}
.hmb-color-lut[data-hmb-native-header=active] .cl-native-identity{display:flex;align-items:center;flex:1;min-width:0}
.hmb-color-lut[data-hmb-native-header=active] .cl-native-actions{display:flex;align-items:center;flex:0 0 auto}
.hmb-color-lut .cl-native-identity>div{min-width:0;max-width:100%}.hmb-color-lut .cl-native-actions svg{flex-shrink:0}
.hmb-color-lut .cl-audio-toggle,.hmb-color-lut .cl-audio-mix label{display:flex;align-items:center;gap:6px;font-size:11px}.hmb-color-lut .cl-audio-toggle{white-space:nowrap}
.hmb-color-lut .cl-audio-mix{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;margin-top:8px;max-height:112px;overflow:auto}.hmb-color-lut .cl-audio-mix select{min-width:0;max-width:100%;font-size:11px}.hmb-color-lut .cl-audio-mix small{color:var(--cl-muted);font-size:10px;line-height:1.4}.hmb-color-lut .cl-audio-mix [data-text="soundNote"]{flex-basis:100%}
.hmb-color-lut[data-hmb-native-header=active] .cl-head{cursor:grab}.hmb-color-lut[data-hmb-native-header=active] .cl-head:active{cursor:grabbing}
.hmb-color-lut [data-lut-shot-number][hidden]{display:none!important}
.hmb-color-lut:not([data-shot-number="0"]) [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
.hmb-color-lut [data-lut-shot-number]{min-width:24px;height:24px;display:grid;place-items:center;border:1px solid var(--cl-accent);border-radius:5px;font-weight:850}
.hmb-color-lut [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}
.hmb-color-lut [data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
</style><div class="hmb-color-lut nodrag" data-language="${s.language}" data-shot-number="${hmbColorLUTShotOptions(s).find((x) => x.selected)?.number || 0}" tabindex="0">
<header class="cl-head group"><div class="cl-mark" aria-hidden="true">CL</div><div class="cl-brand"><strong>HMB Color LUT</strong><small data-text="subtitle">${t.subtitle}</small></div><div class="cl-native-identity" data-hmb-native-identity></div><div class="cl-native-actions nodrag" data-hmb-native-actions></div><label class="cl-shot-shell nodrag"><span data-lut-shot-number hidden></span><span>SHOT</span><select data-shot-selector aria-label="${t.shot}">${shotMarkup(s)}</select></label><button class="cl-lang nodrag" data-language-toggle type="button" aria-label="${t.language}">${s.language === "ko" ? "한국어" : "EN"}</button></header>
<div class="cl-input nodrag"><span class="cl-dot"></span><span class="cl-source" data-source></span><small data-source-revision></small><button data-action="browse_video" type="button">${label("browse")}</button></div>
<main class="cl-work nodrag"><section class="cl-preview"><div class="cl-panel-head">${label("preview")}<div class="cl-mode">${["original", "compare", "graded"].map((view) => `<button type="button" data-view="${view}" aria-pressed="${view === "compare"}">${label(view)}</button>`).join("")}</div></div><div class="cl-screen"><canvas data-preview width="960" height="540" role="img" aria-label="${t.preview}"></canvas><span class="cl-label cl-before" data-text="original">${t.original}</span><span class="cl-label cl-after" data-text="graded">${t.graded}</span><div class="cl-seam"><button type="button" data-wipe-handle role="slider" aria-label="${t.wipe}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">↔</button></div><div class="cl-empty" data-empty>${t.empty}</div></div><div class="cl-transport"><input data-seek type="range" min="0" max="0" value="0" step="1" aria-label="${t.seek}" disabled><div class="cl-player-row"><button data-play type="button" disabled>${t.play}</button><button data-step type="button" disabled>${label("step")}</button><small data-frame></small></div></div><div class="cl-note"><span data-preview-note></span>${label("live")}</div></section>
<section class="cl-grade"><div class="cl-panel-head">${label("grade")}<label class="cl-enable"><input data-enable type="checkbox"${s.settings.enabled ? " checked" : ""}>${label("enable")}</label></div><div class="cl-grade-body"><div class="cl-project">${groupFields}<label>${label("project")}<select data-project disabled>${projectOptions(s)}</select></label><label>${label("episode")}<select data-episode disabled></select></label></div><div class="cl-control-grid">${HMB_COLOR_LUT_CONTROLS.map((key, i) => `<div class="cl-control"><label><span>${label(key)}<output class="cl-value" data-value="${key}">${escape(stageLabel(s, key))}</output></span><input data-adjust="${key}" type="range" min="-${HMB_COLOR_LUT_MAX_STEP}" max="${HMB_COLOR_LUT_MAX_STEP}" step="1" value="${sliderStep(s.settings[key])}" aria-label="${t[key]}" aria-valuetext="${escape(stageLabel(s, key))}"><span class="cl-endpoints"><span data-low="${i}">${t.low[i]}</span><span data-high="${i}">${t.high[i]}</span></span></label></div>`).join("")}</div><div class="cl-grade-actions"><button data-reset type="button">${label("reset")}</button></div><div class="cl-web-upload"><button data-action="upload_web" type="button" disabled>${label("upload")}</button><small data-upload-reason aria-live="polite"></small></div></div></section></main>
<section class="cl-output nodrag"><div class="cl-output-top">${label("output")}<label class="cl-audio-toggle"><input data-audio-enable type="checkbox"${s.audio_mix.enabled ? " checked" : ""}>${label("audioMix")}</label><small data-text="outputNote">${t.outputNote}</small></div><div class="cl-output-controls"><label><input data-manual-output type="checkbox"${s.output.manual_output_enabled ? " checked" : ""}>${label("manual")}</label><input data-output-path type="text" value="${escape(s.output.path)}" aria-label="${t.path}" placeholder="${s.output.manual_output_enabled ? t.customPath : t.autoPath}"${s.output.manual_output_enabled ? "" : " disabled"}><select data-codec aria-label="${t.codec}">${[["hevc10", "hevc"], ["prores", "prores"], ["ffv1", "ffv1"]].map(([v, k]) => `<option value="${v}" data-text="${k}"${s.output.codec === v ? " selected" : ""}>${t[k]}</option>`).join("")}</select><button data-export-local type="button">${label("saveLocal")}</button><button class="cl-export" data-action="export" type="button" ${exportAction(s).reason ? "disabled" : ""} title="${escape(exportAction(s).title)}" aria-label="${escape(exportAction(s).label)}">${escape(exportAction(s).label)}</button><button data-action="cancel" type="button" hidden>${label("cancel")}</button></div>${audioDetails}</section><div class="cl-status nodrag" role="status" aria-live="polite"><span data-status>${t.ready}</span><progress data-progress max="1" value="0" hidden></progress><a data-result target="_blank" rel="noopener noreferrer" hidden>${t.result}</a></div></div>`;
}

// Manual texel fetch provides trilinear RGB32F on WebGL2 even without the float
// linear filtering extension. This samples the exact exported 33^3 LUT.
export const HMB_COLOR_LUT_FRAGMENT_SHADER = `#version 300 es
precision highp float;
precision highp sampler3D;
uniform sampler2D sourceVideo;
uniform sampler3D colorCube;
uniform int compareMode;
uniform float wipe;
in vec2 uv;
out vec4 result;
vec3 lookup(vec3 color){
  vec3 p=clamp(color,0.,1.)*32.; ivec3 lo=ivec3(floor(p)); ivec3 hi=min(lo+ivec3(1),ivec3(32)); vec3 f=fract(p);
  vec3 a=mix(texelFetch(colorCube,ivec3(lo.x,lo.y,lo.z),0).rgb,texelFetch(colorCube,ivec3(hi.x,lo.y,lo.z),0).rgb,f.x);
  vec3 b=mix(texelFetch(colorCube,ivec3(lo.x,hi.y,lo.z),0).rgb,texelFetch(colorCube,ivec3(hi.x,hi.y,lo.z),0).rgb,f.x);
  vec3 c=mix(texelFetch(colorCube,ivec3(lo.x,lo.y,hi.z),0).rgb,texelFetch(colorCube,ivec3(hi.x,lo.y,hi.z),0).rgb,f.x);
  vec3 d=mix(texelFetch(colorCube,ivec3(lo.x,hi.y,hi.z),0).rgb,texelFetch(colorCube,ivec3(hi.x,hi.y,hi.z),0).rgb,f.x);
  return mix(mix(a,b,f.y),mix(c,d,f.y),f.z);
}
void main(){vec3 color=texture(sourceVideo,uv).rgb;result=vec4(compareMode==0||(compareMode==1&&uv.x<wipe)?color:lookup(color),1.);}`;

function createRenderer(canvas) {
  const gl = canvas.getContext?.("webgl2", { alpha: false, antialias: false, preserveDrawingBuffer: false });
  if (gl) {
    const shaders = [], textures = []; let program;
    try {
      const compile = (kind, source) => {
        const shader = gl.createShader(kind); shaders.push(shader); gl.shaderSource(shader, source); gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader)); return shader;
      };
      program = gl.createProgram();
      gl.attachShader(program, compile(gl.VERTEX_SHADER, `#version 300 es\nout vec2 uv;void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}`));
      gl.attachShader(program, compile(gl.FRAGMENT_SHADER, HMB_COLOR_LUT_FRAGMENT_SHADER)); gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      const videoTexture = gl.createTexture(), cubeTexture = gl.createTexture(); textures.push(videoTexture, cubeTexture);
      gl.useProgram(program); gl.uniform1i(gl.getUniformLocation(program, "sourceVideo"), 0); gl.uniform1i(gl.getUniformLocation(program, "colorCube"), 1);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, videoTexture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_3D, cubeTexture);
      for (const field of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_3D, field, gl.NEAREST);
      for (const field of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T, gl.TEXTURE_WRAP_R]) gl.texParameteri(gl.TEXTURE_3D, field, gl.CLAMP_TO_EDGE);
      const modeLocation = gl.getUniformLocation(program, "compareMode"), wipeLocation = gl.getUniformLocation(program, "wipe");
      if ("drawingBufferColorSpace" in gl) gl.drawingBufferColorSpace = "srgb";
      if ("unpackColorSpace" in gl) gl.unpackColorSpace = "srgb";
      return { maxWidth: 1280, setCube(cube) { gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_3D, cubeTexture); gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGB32F, 33, 33, 33, 0, gl.RGB, gl.FLOAT, cube); },
        clear() { gl.clearColor(0.02, 0.03, 0.05, 1); gl.clear(gl.COLOR_BUFFER_BIT); },
        draw(video, mode, wipe) { gl.viewport(0, 0, canvas.width, canvas.height); gl.useProgram(program); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, videoTexture); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, video); gl.uniform1i(modeLocation, mode); gl.uniform1f(wipeLocation, wipe); gl.drawArrays(gl.TRIANGLES, 0, 3); },
        dispose() { for (const texture of textures) gl.deleteTexture(texture); for (const shader of shaders) gl.deleteShader(shader); gl.deleteProgram(program); } };
    } catch (error) { for (const texture of textures) gl.deleteTexture(texture); for (const shader of shaders) gl.deleteShader(shader); if (program) gl.deleteProgram(program); throw error; }
  }
  const ctx = canvas.getContext?.("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("No canvas renderer available.");
  let cube;
  return { maxWidth: 640, fallback: true, setCube(value) { cube = value; }, clear() { ctx.clearRect(0, 0, canvas.width, canvas.height); },
    draw(video, mode, wipe) {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      if (mode === 0 || !cube) return;
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height), d = pixels.data;
      hmbColorLUTGradePixels(d, canvas.width, cube, mode, wipe);
      ctx.putImageData(pixels, 0, 0);
    }, dispose() { cube = null; } };
}

function hmbNativeUiImplementation(container, props = {}) {
  if (!container) return { cleanup() {}, update() {} };
  if (container.__hmbColorLUTController) { container.__hmbColorLUTController.update(props); return container.__hmbColorLUTController; }
  let latestProps = props, state = hmbColorLUTState(props), disposed = false, visible = true, sourceRevision = 0;
  let renderer = null, video = null, sourceKey = "", drawFrame = 0, playbackFrame = 0, videoFrame = 0, commitTimer = 0;
  let mode = "compare", wipe = 0.5, cubeKey = "", pendingCube = null, pendingShot = null, localMessage = "", pendingEdit = false, lastSeek = 0, responseRevision = 0;
  const fallbackBudget = hmbColorLUTFallbackBudget();
  let previewSettleTimer = 0, interactiveUntil = 0;
  let lastHostRevision = state.revision;
  const cleanups = [], videoCleanups = [], settingsCache = new Map(), audioMixCache = new Map(), cubeCache = new Map();
  const doc = container.ownerDocument || globalThis.document, win = doc?.defaultView || globalThis;
  const raf = (fn) => win.requestAnimationFrame(fn), caf = (id) => { if (id) win.cancelAnimationFrame(id); };
  const bind = (target, type, fn, options, list = cleanups) => { target?.addEventListener?.(type, fn, options); list.push(() => target?.removeEventListener?.(type, fn, options)); };
  const cacheKey = (s = state) => `${s.project_id}\u001f${s.shot.channel_uuid}\u001f${s.shot.shot_uuid}`;
  const shotKey = (s) => s.shot.shot_uuid
    ? `${s.shot.channel_uuid}\u001f${s.shot.shot_uuid}` : HMB_COLOR_LUT_ONLY_SHOT_VALUE;
  // Transport completions belong to the intent that created them, not merely
  // to a matching Project/Shot (which can leave and return before completion).
  const responseStateKey = () => JSON.stringify([state.revision, cacheKey(), state.settings, state.audio_mix, state.sound, state.source, state.output, state.preset_name, state.preset_id, state.profiles, state.status, state.result, state.web_upload]);
  const acceptResponseState = (previousKey) => { if (responseStateKey() !== previousKey) responseRevision++; };
  const q = (selector) => container.querySelector?.(selector), all = (selector) => Array.from(container.querySelectorAll?.(selector) || []);
  const hadContainerNoDrag = container.classList?.contains?.("nodrag");
  container.innerHTML = hmbRenderColorLUTWidget(state); // The only mount: updates patch existing controls and preserve the canvas.
  container.classList?.add("nodrag"); container.setAttribute?.("data-hmb-node-delete-protected", "true");
  container.setAttribute?.("data-hmb-color-lut-widget", "");
  const root = q(".hmb-color-lut"), canvas = q("[data-preview]");
  const nativeHeaderTarget = target => Boolean(target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]"));
  const announceNativeHeader = phase => {
    if (typeof win.CustomEvent === "function") doc?.dispatchEvent?.(new win.CustomEvent(`hmb-color-lut-header-${phase}`, { detail: { container } }));
  };
  bind(container, "hmb-color-lut-header-state", event => {
    if (disposed || event.target !== container) return;
    const active = event.detail?.active === true;
    root?.setAttribute("data-hmb-native-header", active ? "active" : "fallback");
    root?.classList.toggle("nodrag", !active);
    container.classList?.toggle("nodrag", !active);
  });
  const canDraw = () => !disposed && visible && !doc?.hidden;
  const say = (message) => { localMessage = String(message || ""); if (q("[data-status]")) q("[data-status]").textContent = localMessage || state.status.message || textFor(state).ready; };
  const updateFrameLabel = () => {
    const fps = state.source.fps || 24, duration = Number.isFinite(video?.duration) ? video.duration : state.source.duration || 0;
    const total = Math.max(1, Math.ceil(duration * fps)), frame = Math.min(total - 1, Math.max(0, Math.round((video?.currentTime || 0) * fps)));
    const seek = q("[data-seek]"); if (seek) { seek.max = String(total - 1); seek.value = String(frame); seek.disabled = !video || video.readyState < 2; }
    if (q("[data-frame]")) q("[data-frame]").textContent = `${textFor(state).frame} ${frame + 1} / ${total} · ${Math.round(fps * 1000) / 1000} FPS`;
    if (q("[data-play]")) { q("[data-play]").textContent = video && !video.paused ? textFor(state).pause : textFor(state).play; q("[data-play]").disabled = !video || video.readyState < 2; }
    if (q("[data-step]")) q("[data-step]").disabled = !video || video.readyState < 2;
  };
  const stopLoop = () => { caf(playbackFrame); playbackFrame = 0; if (videoFrame && video?.cancelVideoFrameCallback) video.cancelVideoFrameCallback(videoFrame); videoFrame = 0; };
  const cancelPreviewSettle = () => { if (previewSettleTimer) win.clearTimeout(previewSettleTimer); previewSettleTimer = 0; };
  const pause = () => { stopLoop(); cancelPreviewSettle(); interactiveUntil = 0; video?.pause?.(); updateFrameLabel(); };
  const cancelPendingCube = () => { pendingCube?.cancel(); pendingCube = null; };
  const installCube = (key, cube) => {
    cancelPendingCube(); renderer.setCube(cube); cubeKey = key;
    cubeCache.delete(key); cubeCache.set(key, cube);
    if (cubeCache.size > 4) cubeCache.delete(cubeCache.keys().next().value);
  };
  const draw = () => {
    drawFrame = 0;
    if (!canDraw() || !renderer || !video || video.readyState < 2) return;
    try {
      const now = renderer.fallback ? (win.performance?.now?.() ?? Date.now()) : 0;
      const adaptive = renderer.fallback && mode !== "original" && ((!video.paused && !video.ended) || now < interactiveUntil);
      if (adaptive && !fallbackBudget.due(now)) return;
      const key = JSON.stringify(state.settings);
      if (key === cubeKey && pendingCube) cancelPendingCube();
      if (key !== cubeKey) {
        if (cubeCache.has(key)) installCube(key, cubeCache.get(key));
        else if (!cubeKey) installCube(key, hmbColorLUTCube(state.settings));
        else if (pendingCube?.key !== key) {
          cancelPendingCube();
          const requested = { key, cancel: null };
          requested.cancel = hmbColorLUTCubeChunked(state.settings,
            (fn) => win.setTimeout(fn, 0), (ticket) => win.clearTimeout(ticket),
            (cube) => {
              if (disposed || pendingCube !== requested || key !== JSON.stringify(state.settings) || !renderer) return;
              installCube(key, cube); queueDraw();
            });
          pendingCube = requested;
        }
      }
      const started = adaptive ? (win.performance?.now?.() ?? Date.now()) : 0;
      const maxWidth = adaptive ? fallbackBudget.width : renderer.maxWidth;
      const ratio = Math.min(1, maxWidth / Math.max(1, video.videoWidth)), width = Math.max(1, Math.round(video.videoWidth * ratio)), height = Math.max(1, Math.round(video.videoHeight * ratio));
      if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
      renderer.draw(video, mode === "original" ? 0 : mode === "compare" ? 1 : 2, wipe); updateFrameLabel();
      if (adaptive) { fallbackBudget.mark(now); fallbackBudget.observe((win.performance?.now?.() ?? Date.now()) - started); }
    } catch (error) { pause(); say(`${textFor(state).previewError}: ${error.message || error}`); }
  };
  const queueDraw = (interactive = false, scheduleSettle = true) => {
    if (interactive === true && renderer?.fallback) {
      const owned = video, token = sourceRevision;
      interactiveUntil = (win.performance?.now?.() ?? Date.now()) + 160;
      cancelPreviewSettle();
      if (scheduleSettle) previewSettleTimer = win.setTimeout(() => {
        previewSettleTimer = 0;
        if (disposed || token !== sourceRevision || video !== owned) return;
        interactiveUntil = 0; queueDraw();
      }, 180);
    }
    if (canDraw() && !drawFrame) drawFrame = raf(draw);
  };
  const playLoop = () => {
    if (!canDraw() || !video || video.paused || video.ended || videoFrame || playbackFrame) return;
    const ownedVideo = video, token = sourceRevision;
    if (video.requestVideoFrameCallback) videoFrame = video.requestVideoFrameCallback(() => {
      videoFrame = 0; if (disposed || token !== sourceRevision || video !== ownedVideo) return; queueDraw(); playLoop();
    });
    else playbackFrame = raf(() => { playbackFrame = 0; if (disposed || token !== sourceRevision || video !== ownedVideo) return; queueDraw(); playLoop(); });
  };
  const clearVideo = () => {
    sourceRevision++; stopLoop(); caf(drawFrame); drawFrame = 0; cancelPendingCube(); cancelPreviewSettle(); interactiveUntil = 0; fallbackBudget.reset();
    for (const cleanup of videoCleanups.splice(0)) cleanup();
    if (video) { video.pause(); video.removeAttribute("src"); video.load(); video = null; }
    renderer?.clear(); updateFrameLabel();
  };
  const loadSource = () => {
    const s = state.source, nextKey = JSON.stringify([state.shot.channel_uuid, state.shot.shot_uuid, s.path || "", s.url || "", s.revision || ""]);
    if (nextKey === sourceKey) return;
    sourceKey = nextKey; clearVideo(); const url = clean(s.url);
    q("[data-empty]").hidden = false; q("[data-empty]").textContent = url ? textFor(state).loading : textFor(state).empty;
    if (!url) return; // Local filesystem paths must be served by the backend's media URL transport.
    const candidate = doc.createElement("video"), token = sourceRevision;
    video = candidate; candidate.preload = "auto"; candidate.muted = true; candidate.playsInline = true; candidate.crossOrigin = "anonymous";
    const current = () => !disposed && token === sourceRevision && candidate === video;
    bind(candidate, "loadeddata", () => { if (!current()) return; q("[data-empty]").hidden = true; localMessage = ""; updateFrameLabel(); queueDraw(); }, undefined, videoCleanups);
    bind(candidate, "loadedmetadata", () => { if (current()) updateFrameLabel(); }, undefined, videoCleanups);
    bind(candidate, "seeked", () => { if (current()) { updateFrameLabel(); queueDraw(); } }, undefined, videoCleanups);
    bind(candidate, "play", () => { if (current()) { updateFrameLabel(); playLoop(); } }, undefined, videoCleanups);
    bind(candidate, "pause", () => { if (current()) { stopLoop(); updateFrameLabel(); queueDraw(); } }, undefined, videoCleanups);
    bind(candidate, "ended", () => { if (current()) { stopLoop(); updateFrameLabel(); queueDraw(); } }, undefined, videoCleanups);
    bind(candidate, "error", () => { if (current()) { pause(); q("[data-empty]").hidden = false; q("[data-empty]").textContent = textFor(state).sourceError; say(textFor(state).sourceError); } }, undefined, videoCleanups);
    candidate.src = url; candidate.load();
  };
  const sync = () => {
    if (disposed) return;
    audioMixCache.set(cacheKey(), copy(state.audio_mix));
    const t = textFor(state), accent = hmbColorLUTShotAccent(state), busy = state.web_upload.phase === "uploading" || ["working", "busy", "exporting", "running", "probing", "encoding", "cancelling"].includes(state.status.phase);
    root.style.setProperty("--cl-accent", accent); root.style.setProperty("--cl-rgb", accent.slice(1).match(/../g).map((x) => parseInt(x, 16)).join(","));
    root.setAttribute("data-language", state.language); root.setAttribute("data-shot-number", String(hmbColorLUTShotOptions(state).find((s) => s.selected)?.number || 0));
    for (const el of all("[data-text]")) el.textContent = t[el.getAttribute("data-text")] || "";
    for (const el of all("[data-low]")) el.textContent = t.low[Number(el.getAttribute("data-low"))];
    for (const el of all("[data-high]")) el.textContent = t.high[Number(el.getAttribute("data-high"))];
    const renderLocked = state.shot_edit_locks.some(lock =>
      lock.channel_uuid === state.shot.channel_uuid && lock.shot_uuid === state.shot.shot_uuid);
    root.setAttribute("data-render-locked", String(renderLocked));
    for (const el of all(".cl-grade,.cl-sourcebar [data-action=browse_video],.cl-output input,.cl-output select,.cl-output button:not([data-action=cancel]),[data-action=browse_video]")) {
      el.inert = renderLocked;
    }
    const shot = q("[data-shot-selector]"), options = shotMarkup(state); if (shot.innerHTML !== options) shot.innerHTML = options;
    shot.value = hmbColorLUTShotOptions(state).find((s) => s.selected)?.key || HMB_COLOR_LUT_ONLY_SHOT_VALUE; shot.setAttribute("aria-label", t.shot);
    const badge = q("[data-lut-shot-number]");
    const published = Boolean(state.web_upload.published_shot && ["idle","complete"].includes(state.status.phase) && !busy);
    badge.hidden = !state.shot.shot_uuid;
    badge.textContent = badge.hidden ? "" : String(state.shot.number).padStart(2, "0");
    badge.setAttribute("data-hmb-shot-check", String(published));
    badge.title = published ? (state.language === "ko" ? "웹 게시 완료" : "Published to web") : "";
    q("[data-language-toggle]").textContent = state.language === "ko" ? "한국어" : "EN"; q("[data-language-toggle]").setAttribute("aria-label", t.language);
    q("[data-source]").textContent = state.source.name || (state.shot.shot_uuid ? `${state.shot.name}` : t.standalone);
    q("[data-source-revision]").textContent = `${state.source.revision ? `r${state.source.revision} · ` : ""}${state.shot.shot_uuid ? t.bound : t.unbound}`;
    q('[data-action="browse_video"]').hidden = Boolean(state.shot.shot_uuid);
    q("[data-enable]").checked = state.settings.enabled;
    q("[data-audio-enable]").checked = state.audio_mix.enabled; q("[data-audio-enable]").disabled = busy;
    q("[data-audio-details]").hidden = !state.audio_mix.enabled;
    q("[data-original-audio]").value = state.audio_mix.original_audio; q("[data-original-audio]").disabled = busy || !state.audio_mix.enabled;
    q("[data-original-audio]").setAttribute("aria-label", t.originalAudio);
    q("[data-audio-source]").value = state.audio_mix.source; q("[data-audio-source]").disabled = busy || !state.audio_mix.enabled;
    q("[data-audio-source]").setAttribute("aria-label", t.audioSource); const renderedAudioOption = q("[data-audio-source] option[value=rendered]"); if (renderedAudioOption) renderedAudioOption.disabled = !state.shot.shot_uuid;
    q("[data-sound-status]").textContent = state.sound.connected ? t.soundConnected : t.soundMissing;
    q("[data-export-local]").disabled = busy || !state.source.path || (state.audio_mix.enabled && !state.sound.connected);
    q("[data-export-local]").hidden = state.output.codec === "ffv1";
    for (const key of HMB_COLOR_LUT_CONTROLS) { const el = q(`[data-adjust="${key}"]`); el.value = String(sliderStep(state.settings[key])); el.setAttribute("aria-valuetext", stageLabel(state, key)); el.setAttribute("aria-label", t[key]); q(`[data-value="${key}"]`).textContent = stageLabel(state, key); }
    const group = q("[data-group]");
    group.value = groupLabel(state);
    group.title = group.value;
    const chooseGroup = groupSelectable(state);
    q("[data-group-fixed]").hidden = chooseGroup;
    q("[data-group-choice]").hidden = !chooseGroup;
    const groupSelect = q("[data-group-select]");
    const groupMarkup = groupOptions(state);
    if (groupSelect.innerHTML !== groupMarkup) groupSelect.innerHTML = groupMarkup;
    groupSelect.value = state.upload_group.id;
    groupSelect.disabled = !chooseGroup || busy;
    groupSelect.title = groupSelect.selectedOptions?.[0]?.textContent || group.value;
    const project = q("[data-project]");
    const boundProject = Boolean(state.shot.shot_uuid);
    const manual = state.manual_project;
    const projectMarkup = projectOptions(state);
    if (project.innerHTML !== projectMarkup) project.innerHTML = projectMarkup;
    project.value = boundProject ? state.project_id : manual.id || "";
    project.disabled = boundProject || busy || state.web_upload.phase === "uploading";
    const episode = q("[data-episode]");
    episode.disabled = project.disabled || !manual.id || manual.id === "my-box";
    const episodeStatus = state.upload_episodes_status;
    const episodeNotice = state.language === "ko"
      ? {loading: "에피소드 목록 확인 중", partial: "목록 일부 확인 · 다시 선택창을 열어 조회", unavailable: "목록 조회 실패 · 다시 선택창을 열어 조회"}
      : {loading: "Loading episodes", partial: "Partial list · reopen to try again", unavailable: "Episode lookup failed · reopen to retry"};
    episode.title = episodeNotice[episodeStatus] || t.episode;
    const selectedEpisode = boundProject
      ? (/^e[0-9]{3}(?![0-9])/i.exec(state.shot.name || "")?.[0].toLowerCase() || "")
      : state.manual_episode;
    const codes = boundProject ? [] : state.upload_episodes;
    const choices = [...new Set([...codes, ...(selectedEpisode ? [selectedEpisode] : [])])].sort();
    const placeholder = privateDestination(state) ? "—" : episodeNotice[episodeStatus] && !choices.length
      ? episodeNotice[episodeStatus] : (state.language === "ko" ? "에피소드 선택" : "Select episode");
    const listMarkup = '<option value="">' + escape(placeholder) + '</option>'
      + choices.map(code => '<option value="' + escape(code) + '">' + escape(code) + '</option>').join("");
    if (episode.innerHTML !== listMarkup) episode.innerHTML = listMarkup;
    episode.value = selectedEpisode;
    q("[data-preview-note]").textContent = state.settings.enabled ? t.enabled : t.disabled;
    q("[data-manual-output]").checked = state.output.manual_output_enabled;
    const path = q("[data-output-path]"); path.disabled = !state.output.manual_output_enabled; path.placeholder = state.output.manual_output_enabled ? t.customPath : t.autoPath; path.setAttribute("aria-label", t.path); if (doc.activeElement !== path) path.value = state.output.path;
    q("[data-codec]").value = state.output.codec; q("[data-codec]").setAttribute("aria-label", t.codec);
    const exportMode = exportAction(state);
    const exportButton = q('[data-action="export"]'); exportButton.disabled = busy || Boolean(exportMode.reason);
    exportButton.hidden = exportMode.action === "export_upload" && !hasUploadDestination(state);
    exportButton.textContent = exportMode.label;
    exportButton.title = exportMode.title; exportButton.setAttribute("aria-label", exportMode.label); q('[data-action="cancel"]').hidden = !busy;
    const upload = q('[data-action="upload_web"]');
    upload.hidden = !hasUploadDestination(state);
    upload.disabled = upload.hidden || busy || !state.web_upload.enabled || groupReadOnlyDestination(state);
    upload.title = groupReadOnlyDestination(state) ? t.groupBrowseOnly : state.web_upload.reason;
    const uploadLabels = { uploading: t.uploading, complete: t.uploaded, unknown: t.uploadCheck, absent: t.uploadRetry,
      media_retry: state.language === "ko" ? "미리보기 확인 · 복구" : "Check and recover preview" };
    upload.textContent = uploadLabels[state.web_upload.phase] || (state.audio_mix.enabled ? t.uploadSource : t.upload);
    q("[data-upload-reason]").textContent = groupReadOnlyDestination(state) ? t.groupBrowseOnly : (upload.hidden ? uploadDestinationHint(state) : state.web_upload.reason);
    q("[data-progress]").hidden = !busy; q("[data-progress]").value = state.status.progress;
    q("[data-status]").textContent = renderLocked
      ? (state.language === "ko" ? "렌더 중 · 읽기 전용" : "Rendering · read only")
      : localMessage || state.status.message || t.ready;
    const result = q("[data-result]"); result.textContent = t.result; result.hidden = !state.result.url; if (state.result.url && /^(https?:|blob:|\/)/i.test(state.result.url)) result.href = state.result.url; else { result.removeAttribute("href"); result.hidden = true; }
    for (const key of ["seek"]) q(`[data-${key}]`).setAttribute("aria-label", t[key]); canvas.setAttribute("aria-label", t.preview);
    q(".cl-before").hidden = mode === "graded"; q(".cl-after").hidden = mode === "original"; q(".cl-seam").hidden = mode !== "compare"; q(".cl-seam").style.left = `${wipe * 100}%`;
    for (const button of all("[data-view]")) button.setAttribute("aria-pressed", String(button.getAttribute("data-view") === mode));
    loadSource(); if (!video) q("[data-empty]").textContent = t.empty; else if (video.readyState < 2 && !video.error) q("[data-empty]").textContent = t.loading;
    updateFrameLabel(); queueDraw();
  };
  const publish = (shotSelection = false) => {
    const settledInteraction = interactiveUntil > 0 || previewSettleTimer;
    cancelPreviewSettle(); interactiveUntil = 0;
    if (renderer?.fallback && settledInteraction) queueDraw();
    if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; }
    if (disposed) return false;
    pendingEdit = false; if (!shotSelection) invalidateUpload(); state.revision++; settingsCache.set(cacheKey(), copy(state.settings));
    const token = ++responseRevision, current = () => !disposed && token === responseRevision;
    if (typeof latestProps.onChange !== "function") { if (shotSelection) pendingShot = null; say(textFor(state).transportError); return false; }
    const captured = copy(state);
    const shotRequest = shotSelection ? pendingShot : null;
    try { Promise.resolve(latestProps.onChange(captured)).catch((error) => { if (current()) { if (shotRequest && pendingShot === shotRequest) pendingShot = null; say(`${textFor(state).transportError}: ${error.message || error}`); } }); return true; }
    catch (error) { if (current()) { if (shotRequest && pendingShot === shotRequest) pendingShot = null; say(`${textFor(state).transportError}: ${error.message || error}`); } return false; }
  };
  const invalidateUpload = () => {
    state.web_upload.enabled = false;
    delete state.web_upload.published_shot;
    const badge=q("[data-lut-shot-number]");
    badge.setAttribute("data-hmb-shot-check","false");badge.title="";
    const button = q('[data-action="upload_web"]'); if (button) button.disabled = true;
  };
  const scheduleCommit = () => { invalidateUpload(); responseRevision++; pendingEdit = true; if (commitTimer) win.clearTimeout(commitTimer); commitTimer = win.setTimeout(publish, 180); };
  const command = (action, extra = {}) => {
    if (action === "export" && !extra.local_only) {
      const mode = exportAction(state);
      if (mode.reason) { say(mode.reason); return; }
      action = mode.action;
    }
    if (action === "export" && extra.local_only && (!state.source.path || (state.audio_mix.enabled && !state.sound.connected))) { say(state.source.path ? textFor(state).soundMissing : textFor(state).outputSource); return; }
    if (action === "upload_web" && (!hasUploadDestination(state) || !state.web_upload.enabled || groupReadOnlyDestination(state))) return;
    if (action === "upload_web") { extra = { ...extra, check_only: state.web_upload.phase === "unknown" }; state.web_upload.enabled = false; state.web_upload.phase = "uploading"; }
    if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; } pendingEdit = false;
    state.output.path = clean(q("[data-output-path]").value);
    const quiet = ["refresh_upload_projects", "refresh_upload_episodes"].includes(action);
    if (!quiet) state.revision++; settingsCache.set(cacheKey(), copy(state.settings)); const captured = copy(state), request = { ...hmbColorLUTCommand(action, captured), ...extra };
    const token = ++responseRevision, current = () => !disposed && token === responseRevision;
    try {
      let result;
      if (typeof latestProps.onCommand === "function") result = latestProps.onCommand(JSON.stringify(request));
      else if (typeof latestProps.onChange === "function") result = latestProps.onChange({ ...captured, [HMB_COLOR_LUT_COMMAND_FIELD]: request });
      else throw new Error(textFor(state).transportError);
      if (current()) { if (!quiet) say(textFor(state).pending); sync(); }
      Promise.resolve(result).catch((error) => { if (current()) say(`${textFor(state).commandError}: ${error.message || error}`); });
    } catch (error) { if (current()) say(`${textFor(state).commandError}: ${error.message || error}`); }
  };
  const switchContext = (mutate) => {
    if (pendingEdit) publish(); settingsCache.set(cacheKey(), copy(state.settings)); pause();
    const previousKey = shotKey(state);
    mutate();
    const blockedKeys = new Set(pendingShot?.blockedKeys || []);
    blockedKeys.add(previousKey);
    pendingShot = { targetKey: shotKey(state), blockedKeys };
    state.settings = copy(settingsCache.get(cacheKey()) || hmbColorLUTSettings()); state.audio_mix = copy(audioMixCache.get(cacheKey()) || {enabled:false,original_audio:"preserve",source:"current"}); state.source = {}; state.result = {}; state.web_upload = { enabled: false, phase: "unavailable", reason: "" }; localMessage = ""; publish(true); sync();
  };
  bind(q("[data-shot-selector]"), "change", (event) => { const option = hmbColorLUTShotOptions(state).find((s) => s.key === event.target.value); if (option) switchContext(() => { state.shot = option.only ? onlyShot() : { channel_uuid: option.channel_uuid, shot_uuid: option.shot_uuid, number: option.number, name: option.name }; }); });
  bind(q("[data-group-select]"), "change", (event) => {
    const selection = state.upload_groups.find(g => g.id === event.target.value);
    if (event.target.disabled || !groupSelectable(state) || !selection || selection.id === state.upload_group.id) return;
    state.manual_project = {}; state.manual_episode = ""; state.upload_projects = []; state.upload_episodes = [];
    invalidateUpload();
    command("select_upload_group", { group_id: selection.id });
  });
  bind(q("[data-project]"), "change", (event) => {
    if (!state.shot.shot_uuid && event.target.value !== (state.manual_project.id || "")) {
      state.manual_episode = "";
      invalidateUpload();
      command("select_upload_project", { group_id: state.upload_group.id, project_id: clean(event.target.value, 128) });
    }
  });
  const retryEpisodeList = () => {
    if (["partial", "unavailable"].includes(state.upload_episodes_status)) command("refresh_upload_episodes");
  };
  bind(q("[data-episode]"), "focus", retryEpisodeList);
  bind(q("[data-episode]"), "pointerdown", (event) => {
    if (event.button === 0 && doc.activeElement === event.currentTarget) retryEpisodeList();
  });
  bind(q("[data-episode]"), "change", (event) => {
    const episode = event.target.value;
    if (episode !== state.manual_episode) {
      const projectId = state.manual_project.id;
      if (!episode) state.manual_episode = "";
      invalidateUpload();
      command("select_upload_episode", { group_id: state.upload_group.id, project_id: projectId, episode });
      if (!event.target.disabled && state.manual_project.id === projectId) event.target.value = episode;
    }
  });
  bind(q("[data-project]"), "focus", () => { if (!state.shot.shot_uuid) command("refresh_upload_projects"); });
  bind(q("[data-project]"), "pointerdown", (event) => {
    if (event.button === 0 && !state.shot.shot_uuid && !state.upload_projects.length && doc.activeElement === event.currentTarget) command("refresh_upload_projects");
  });
  bind(q("[data-language-toggle]"), "click", () => { state.language = state.language === "ko" ? "en" : "ko"; localMessage = ""; publish(); sync(); });
  bind(q("[data-enable]"), "change", (event) => { state.settings.enabled = event.target.checked; publish(); sync(); });
  bind(q("[data-audio-enable]"), "change", (event) => { state.audio_mix.enabled = event.target.checked; publish(); sync(); });
  bind(q("[data-original-audio]"), "change", (event) => { state.audio_mix.original_audio = event.target.value === "mute" ? "mute" : "preserve"; publish(); sync(); });
  bind(q("[data-audio-source]"), "change", (event) => { state.audio_mix.source = event.target.value === "rendered" ? "rendered" : "current"; publish(); sync(); });
  bind(q("[data-export-local]"), "click", () => command("export", {local_only:true}));
  for (const el of all("[data-adjust]")) {
    bind(el, "input", () => { const key = el.getAttribute("data-adjust"); state.settings[key] = hmbColorLUTStrengthFromStep(el.value); el.value = String(sliderStep(state.settings[key])); state.settings.enabled = true; q("[data-enable]").checked = true; el.setAttribute("aria-valuetext", stageLabel(state, key)); q(`[data-value="${key}"]`).textContent = stageLabel(state, key); q("[data-preview-note]").textContent = textFor(state).enabled; queueDraw(true, false); scheduleCommit(); });
    bind(el, "change", () => { if (pendingEdit) publish(); });
  }
  bind(q("[data-reset]"), "click", () => { state.settings = hmbColorLUTSettings(); publish(); sync(); });
  bind(q("[data-manual-output]"), "change", (event) => { state.output.manual_output_enabled = event.target.checked; publish(); sync(); });
  bind(q("[data-output-path]"), "change", (event) => { state.output.path = clean(event.target.value); publish(); });
  bind(q("[data-codec]"), "change", (event) => { state.output.codec = event.target.value; publish(); sync(); });
  for (const button of all("[data-action]")) bind(button, "click", () => command(button.getAttribute("data-action")));
  for (const button of all("[data-view]")) bind(button, "click", () => { mode = button.getAttribute("data-view"); sync(); });
  const handle = q("[data-wipe-handle]");
  let wipePointer = null;
  const setWipe = (position) => { wipe = clamp(position); q(".cl-seam").style.left = `${wipe * 100}%`; handle.setAttribute("aria-valuenow", String(Math.round(wipe * 100))); queueDraw(true); };
  const dragWipe = (event) => { const box = q(".cl-screen").getBoundingClientRect(); if (box.width) setWipe((event.clientX - box.left) / box.width); event.preventDefault(); event.stopPropagation(); };
  bind(handle, "pointerdown", (event) => { if (event.button !== 0) return; wipePointer = event.pointerId; handle.setPointerCapture?.(wipePointer); dragWipe(event); });
  bind(handle, "pointermove", (event) => { if (event.pointerId === wipePointer) dragWipe(event); });
  const endWipe = (event) => { if (event.pointerId !== wipePointer) return; const id = wipePointer; wipePointer = null; if (handle.hasPointerCapture?.(id)) handle.releasePointerCapture(id); event.stopPropagation(); };
  bind(handle, "pointerup", endWipe); bind(handle, "pointercancel", endWipe); bind(handle, "lostpointercapture", endWipe);
  bind(handle, "keydown", (event) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) { event.preventDefault(); event.stopPropagation(); setWipe(event.key === "Home" ? 0 : event.key === "End" ? 1 : wipe + (event.key === "ArrowRight" ? .01 : -.01)); } });
  const seekTo = (frame) => { if (!video || video.readyState < 2) return; pause(); const fps = state.source.fps || 24, duration = Number.isFinite(video.duration) ? video.duration : state.source.duration; lastSeek = clamp(frame / fps, 0, Math.max(0, duration - 1 / fps)); video.currentTime = lastSeek; updateFrameLabel(); queueDraw(true); };
  bind(q("[data-seek]"), "input", (event) => seekTo(finite(event.target.value)));
  bind(q("[data-step]"), "click", () => seekTo(Math.floor((video?.currentTime || lastSeek) * (state.source.fps || 24) + 0.001) + 1));
  bind(q("[data-play]"), "click", () => { if (!video) return; if (!video.paused) pause(); else { if (video.ended) video.currentTime = 0; const owned = video, token = sourceRevision; Promise.resolve(video.play()).then(() => { if (disposed || owned !== video || token !== sourceRevision) { owned.pause(); return; } updateFrameLabel(); playLoop(); }).catch((error) => { if (token === sourceRevision) say(error.message || error); }); } });
  bind(doc, "visibilitychange", () => { if (doc.hidden) { pause(); caf(drawFrame); drawFrame = 0; cancelPendingCube(); } else queueDraw(); });
  bind(container, "pointerdown", (event) => { if (!nativeHeaderTarget(event.target) && event.target?.closest?.("button,input,select,a")) event.stopPropagation?.(); });
  bind(container, "keydown", (event) => { if (!nativeHeaderTarget(event.target) && (["Backspace", "Delete"].includes(event.key) || event.target?.closest?.("button,input,select"))) event.stopPropagation?.(); });
  bind(canvas, "webglcontextlost", (event) => { event.preventDefault(); pause(); cancelPendingCube(); renderer?.dispose(); renderer = null; say(textFor(state).previewError); });
  bind(canvas, "webglcontextrestored", () => { try { renderer = createRenderer(canvas); cubeKey = ""; queueDraw(); } catch (error) { say(error.message || error); } });
  let observer = null;
  if (typeof win.IntersectionObserver === "function") { observer = new win.IntersectionObserver((entries) => { visible = entries.some((entry) => entry.isIntersecting); if (!visible) { pause(); caf(drawFrame); drawFrame = 0; cancelPendingCube(); } else queueDraw(); }); observer.observe(container); }
  try { renderer = createRenderer(canvas); } catch (error) { say(`${textFor(state).previewError}: ${error.message || error}`); }
  const controller = {
    update(nextProps = {}) {
      if (disposed) return;
      latestProps = nextProps; const incoming = hmbColorLUTState(nextProps), sameShot = incoming.shot.channel_uuid === state.shot.channel_uuid && incoming.shot.shot_uuid === state.shot.shot_uuid;
      const previousResponseState = responseStateKey();
      // Permissions are live even when an older settings revision is in flight.
      state.shot_edit_locks = incoming.shot_edit_locks;
      state.claimed_lut_shots = incoming.claimed_lut_shots;
      if (incoming.project_id !== state.project_id) {
        // Project selection belongs to ImageAsset. A local slider revision may
        // run ahead while its debounce is pending, so compare host revisions
        // separately and retire the old project's timer before adopting it.
        if (incoming.revision <= lastHostRevision) return;
        lastHostRevision = incoming.revision;
        if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; }
        pendingEdit = false; pendingShot = null;
        settingsCache.set(cacheKey(), copy(state.settings)); pause();
        state = incoming; settingsCache.set(cacheKey(), copy(state.settings));
        localMessage = ""; acceptResponseState(previousResponseState); sync(); return;
      }
      lastHostRevision = Math.max(lastHostRevision, incoming.revision);
      const editedShotRemoved = pendingEdit && state.shot.shot_uuid
        && Number(incoming.shot_catalog.generation || 0) > Number(state.shot_catalog.generation || 0)
        && !(incoming.shot_catalog.shots || []).some(shot =>
          incoming.shot_catalog.channel_uuid === state.shot.channel_uuid && shot.shot_uuid === state.shot.shot_uuid);
      if (editedShotRemoved) {
        // The displayed fallback may already be Only while a debounce still
        // owns the deleted Shot. Retire that edit before accepting the catalog.
        if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; }
        pendingEdit = false; pendingShot = null;
        settingsCache.set(cacheKey(), copy(state.settings)); pause();
        state = incoming; settingsCache.set(cacheKey(), copy(state.settings));
        localMessage = ""; acceptResponseState(previousResponseState); sync(); return;
      }
      if (pendingShot) {
        const incomingKey = shotKey(incoming);
        if (incomingKey === pendingShot.targetKey) pendingShot = null;
        else {
          const targetAvailable = pendingShot.targetKey === HMB_COLOR_LUT_ONLY_SHOT_VALUE
            || (incoming.shot_catalog.shots || []).some(
              (shot) => `${incoming.shot_catalog.channel_uuid}\u001f${shot.shot_uuid}` === pendingShot.targetKey,
            );
          const catalogAdvanced = Number(incoming.shot_catalog.generation || 0) > Number(state.shot_catalog.generation || 0);
          const claimed = (incoming.shot_catalog.shots || []).some(shot =>
            pendingShot.targetKey === `${incoming.shot_catalog.channel_uuid}\u001f${shot.shot_uuid}` &&
            incoming.claimed_lut_shots.includes(shot.shot_uuid));
          if (claimed || (!targetAvailable && catalogAdvanced)) {
            pendingShot = null;
            settingsCache.set(cacheKey(), copy(state.settings)); state = incoming; settingsCache.set(cacheKey(), copy(state.settings));
            acceptResponseState(previousResponseState);
            sync(); return;
          }
          if (pendingShot.blockedKeys.has(incomingKey)) {
            if (catalogAdvanced) state.shot_catalog = incoming.shot_catalog;
            sync(); return;
          }
          pendingShot = null;
        }
      }
      if (incoming.revision < state.revision || pendingEdit) {
        // Host echoes can arrive after a newer local drag/shot selection. Preserve authored data.
        if (sameShot && incoming.revision >= state.revision) { state.source = incoming.source; state.sound = incoming.sound; state.status = incoming.status; state.result = incoming.result; state.revision = incoming.revision; }
        if (incoming.shot_catalog.generation >= (state.shot_catalog.generation || 0)) state.shot_catalog = incoming.shot_catalog;
      } else { settingsCache.set(cacheKey(), copy(state.settings)); state = incoming; settingsCache.set(cacheKey(), copy(state.settings)); }
      acceptResponseState(previousResponseState);
      if (state.status.message || state.status.phase !== "idle") localMessage = "";
      sync();
    },
    cleanup() {
      if (disposed) return;
      announceNativeHeader("retire");
      if (pendingEdit) publish(); disposed = true; responseRevision++;
      pendingShot = null;
      if (commitTimer) win.clearTimeout(commitTimer); clearVideo(); observer?.disconnect();
      cancelPendingCube(); for (const cleanup of cleanups.splice(0)) cleanup(); renderer?.dispose(); renderer = null; settingsCache.clear(); audioMixCache.clear(); cubeCache.clear();
      container.innerHTML = "";
      if (hadContainerNoDrag) container.classList?.add("nodrag"); else container.classList?.remove("nodrag");
      container.removeAttribute?.("data-hmb-node-delete-protected");
      container.removeAttribute?.("data-hmb-color-lut-widget");
      if (container.__hmbColorLUTController === controller) delete container.__hmbColorLUTController;
    },
  };
  container.__hmbColorLUTController = controller; sync(); announceNativeHeader("ready"); return controller;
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
        if (Observer) c.observer = new Observer(() => c.sync());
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
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "lut", allowControl: target => Boolean(target?.closest?.("[data-play],[data-step],[data-seek],[data-view],[data-wipe-handle],[data-action='cancel'],[data-hmb-native-identity],[data-hmb-native-actions]")) });
}

// HMB_NATIVE_STOCK_SAFETY_V1_BEGIN
// Public DOM capture only. Never inspect React internals, replay Delete, or
// pretend a disk/Git update installed the native editor safety contract.
function hmbAcquireNativeStockSafety(container) {
  const doc = container?.ownerDocument, win = doc?.defaultView;
  if (!doc?.documentElement || !win?.addEventListener || !doc.createElement) return null;
  const key = "__HMB_NATIVE_STOCK_SAFETY_V1__";
  let shared = doc[key];
  if (!shared) {
    const owners = new Set(), identities = new Set();
    let parents = new WeakSet(), awaitingMount = false;
    let contextNode = null, notice = null, noticeTimer = null, disposed = false;
    const nativeReady = () => doc.documentElement.getAttribute("data-hmb-native-deletion-guard") === "engine-preflight"
      && doc.documentElement.getAttribute("data-hmb-native-deletion-protection-version") === "2";
    const rootOf = value => value?.closest?.(".react-flow__node[data-id]") || null;
    const currentRoot = owner => owner.container?.isConnected ? rootOf(owner.container) : null;
    const trackParents = element => {
      for (let parent = element?.parentNode; parent && !parents.has(parent); parent = parent.parentNode) {
        parents.add(parent);
      }
    };
    const roots = () => {
      parents = new WeakSet();
      awaitingMount = false;
      for (const owner of owners) {
        owner.node = currentRoot(owner);
        if (owner.node) identities.add(owner.node);
        if (owner.container.isConnected) trackParents(owner.container);
        else awaitingMount = true;
      }
      // A stock fold/virtualized widget unmount is not a node deletion. Keep
      // its exact outer DOM identity until that node actually leaves the view.
      for (const node of identities) {
        if (!node.isConnected) identities.delete(node);
        else trackParents(node);
      }
      return identities;
    };
    const isEditing = target => Boolean(target?.closest?.("input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor"));
    const canvasOf = node => node?.closest?.(".react-flow");
    const managed = () => {
      const current = roots();
      if (!current.size) return false;
      const selected = Array.from(doc.querySelectorAll(".react-flow__node.selected,.react-flow__node[aria-selected='true'],.react-flow__node[data-selected='true']"));
      if (selected.some(node => current.has(node))) return true;
      // Native group ownership is not a public DOM contract. Do not guess its
      // children; an unpatched group in an HMB canvas waits for safe installation.
      return selected.some(node => node.classList.contains("react-flow__node-GroupNode")
        && Array.from(current).some(child => canvasOf(child) && canvasOf(child) === canvasOf(node)));
    };
    const ownedTarget = target => roots().has(rootOf(target));
    const internalTarget = target => Boolean(target?.closest?.("[data-hmb-native-node-type]"))
      && !target.closest("[data-hmb-native-identity],[data-hmb-native-actions]");
    const deleteControl = target => {
      const button = target?.closest?.("button,[role='menuitem']");
      if (!button || internalTarget(button)) return null;
      const label = `${button.getAttribute("aria-label") || ""} ${button.getAttribute("title") || ""} ${button.textContent || ""}`.trim();
      const nodeMenu = /^Delete Node(?:\s|$)/i.test(label);
      const trash = Boolean(button.querySelector("svg.lucide-trash,svg.lucide-trash-2,[data-lucide='trash'],[data-lucide='trash-2']"));
      if (!nodeMenu && !(trash && button.closest(".react-flow"))) return null;
      return { button, nodeMenu };
    };
    const dismiss = () => { win.clearTimeout(noticeTimer); notice?.remove(); notice = null; };
    const show = () => {
      if (disposed || nativeReady()) return;
      if (notice?.isConnected) { notice.querySelector("button")?.focus(); return; }
      notice = doc.createElement("section");
      notice.setAttribute("data-hmb-native-safety-notice", "required");
      notice.setAttribute("role", "alert");
      Object.assign(notice.style, { position: "fixed", zIndex: "2147483647", right: "20px", bottom: "64px", maxWidth: "420px", padding: "18px", border: "1px solid #b89458", borderRadius: "18px", background: "#151c29", color: "#f8fafc", font: "13px/1.6 system-ui,sans-serif", boxShadow: "0 8px 32px #0008" });
      const title = doc.createElement("strong"); title.textContent = "HMB 노드 삭제를 중단했습니다";
      const text = doc.createElement("p");
      text.textContent = "현재 화면에서 연결 상태를 확인할 수 없습니다. 작업을 저장하고 Griptape를 다시 시작한 뒤 확인하세요.";
      const close = doc.createElement("button"); close.type = "button"; close.textContent = "확인";
      Object.assign(close.style, { border: "1px solid #64748b", borderRadius: "999px", background: "#243044", color: "#f8fafc", padding: "6px 18px", cursor: "pointer" });
      close.addEventListener("click", dismiss); notice.append(title, text, close); doc.body.append(notice); close.focus();
      noticeTimer = win.setTimeout(dismiss, 8000);
    };
    const stop = event => { event.preventDefault(); event.stopPropagation(); event.stopImmediatePropagation(); show(); };
    const keydown = event => {
      if (disposed || nativeReady() || isEditing(event.target)) return;
      if (["Delete", "Backspace"].includes(event.key) && managed()) stop(event);
    };
    const click = event => {
      if (disposed || nativeReady()) return;
      const action = deleteControl(event.target);
      if (action && (ownedTarget(action.button) || managed()
          || action.nodeMenu && contextNode?.isConnected && roots().has(contextNode))) stop(event);
      else if (!event.target?.closest?.("[data-hmb-native-safety-notice]")) { contextNode = null; dismiss(); }
    };
    const contextmenu = event => { contextNode = rootOf(event.target); };
    const dispose = () => {
      if (disposed) return;
      disposed = true; observer?.disconnect(); dismiss(); contextNode = null;
      win.removeEventListener("keydown", keydown, true); win.removeEventListener("click", click, true); win.removeEventListener("contextmenu", contextmenu, true);
      if (doc[key] === shared) delete doc[key];
    };
    const sync = () => {
      if (disposed) return;
      const retained = roots();
      if (!owners.size && !retained.size) { dispose(); return; }
      if (nativeReady() || !retained.size) dismiss();
    };
    // Card and prompt edits occur below the widget host and cannot move its
    // outer node. Still observe reparenting, folds, native markers and late mounts.
    const observer = typeof win.MutationObserver === "function" ? new win.MutationObserver(records => {
      if (awaitingMount || records.some(record => record.type === "attributes" || parents.has(record.target))) sync();
    }) : null;
    observer?.observe(doc.documentElement, { attributes: true, attributeFilter: ["data-hmb-native-deletion-guard", "data-hmb-native-deletion-protection-version", "data-id"], childList: true, subtree: true });
    win.addEventListener("keydown", keydown, true); win.addEventListener("click", click, true); win.addEventListener("contextmenu", contextmenu, true);
    shared = { owners, sync, refresh(owner) {
      if (currentRoot(owner) !== owner.node) sync();
    }, release(owner) {
      owner.active = false; owners.delete(owner);
      sync();
    } };
    doc[key] = shared;
  }
  const owner = { container, active: true };
  shared.owners.add(owner);
  shared.sync();
  return { refresh() { if (owner.active) (shared.refresh || shared.sync)(owner); }, cleanup() { if (owner.active) shared.release(owner); } };
}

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
          if (added.nodeType !== 1) continue;
          if (added !== frame && added.hasAttribute("data-hmb-scroll-frame")) {
            added.remove();
            continue;
          }
          if (added !== surface) added.removeAttribute(activeScroll);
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
      if (event.button !== 0 || !current?.surface.contains(event.target)) return;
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
  const lease = previous?.active ? previous.lease : hmbAcquireNativeStockSafety(container);
  // The stock WidgetLoader adds nowheel to the entire widget host. Leave
  // wheel ownership to each HMB widget's concrete scroll surfaces instead.
  const canvasHost = container?.matches?.(".widget-container") && container.closest?.(".react-flow__node") ? container : null;
  const restoreWheelClass = previous?.active ? previous.restoreWheelClass : canvasHost?.classList.contains("nowheel");
  let handle;
  try { handle = mount(container, props); }
  catch (error) { if (!previous?.active) lease?.cleanup(); throw error; }
  lease?.refresh();
  if (!lease) return handle;
  const allowCanvasWheel = () => {
    if (canvasHost?.classList.contains("nowheel")) canvasHost.classList.remove("nowheel");
  };
  allowCanvasWheel();
  if (previous?.active && previous.handle === handle) return previous.proxy;
  if (previous) previous.active = false;
  const releaseWheel = previous?.releaseWheel || hmbAcquireCanvasWheel(container);
  const state = { active: true, lease, handle, restoreWheelClass, releaseWheel, proxy: null };
  state.proxy = {
    update(next) {
      if (!state.active) return;
      handle?.update?.(next);
      allowCanvasWheel();
      lease.refresh();
    },
    cleanup() {
      if (!state.active) return;
      state.active = false;
      try { if (typeof handle === "function") handle(); else handle?.cleanup?.(); }
      finally {
        releaseWheel?.();
        lease.cleanup();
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
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBColorLUTLibraryWidget(container, props) {
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
