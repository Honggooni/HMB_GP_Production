// Standalone Griptape widget: one persistent mount, local LUT preview and captured commands.
export const HMB_COLOR_LUT_SCHEMA_VERSION = 1;
export const HMB_COLOR_LUT_CUBE_SIZE = 33;
export const HMB_COLOR_LUT_PRECISION_VERSION = 2;
export const HMB_COLOR_LUT_MAX_STEP = 12;
export const HMB_COLOR_LUT_ONLY_SHOT_VALUE = "__hmb_only__";
export const HMB_COLOR_LUT_BINDING_VALUE = "__hmb_binding__";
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
// The picker may authorize a new delivery without changing the editing shot.
const manualDestination = state => !state.shot.shot_uuid || state.upload_picker_manual === true;
function projectOptions(state) {
  const privateLabel = state.language === "ko" ? "마이박스" : "My Box";
  if (!manualDestination(state)) {
    const bound = `<option value="${escape(state.project_id)}">${escape(state.project_display_name || state.project.name || "—")}</option>`;
    return state.project_id && state.project_id !== "my-box" && state.upload_projects.some(p => p.id === "my-box")
      ? bound + `<option value="my-box">${privateLabel}</option>` : bound;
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
  for (const project of state.upload_projects) options.push(option(project.id, project.id === "my-box" ? privateLabel : project.display_name || project.name));
  return options.join("");
}
export function hmbColorLUTShotOptions(value) {
  const state = record(value), catalog = hmbColorLUTShotCatalog(state.shot_catalog);
  const selected = catalog.channel_uuid === state.shot?.channel_uuid && catalog.shots?.find((s) => s.shot_uuid === state.shot?.shot_uuid);
  // The selector changes modes. Routing, edits, receipts and stale replies
  // still belong to one exact Shot, independently of the gallery contents.
  const available = (catalog.shots || []).filter(shot => !(state.claimed_lut_shots || []).includes(shot.shot_uuid));
  const remembered = state.binding_shot?.channel_uuid === catalog.channel_uuid
    && available.find(shot => shot.shot_uuid === state.binding_shot?.shot_uuid);
  const target = selected || remembered || available[0];
  return [
    { key: HMB_COLOR_LUT_BINDING_VALUE, name: "Binding", selected: !!selected, disabled: !target,
      number: target?.number || 0, shot: target && { channel_uuid: catalog.channel_uuid, shot_uuid: target.shot_uuid, number: target.number, name: target.name } },
    { key: HMB_COLOR_LUT_ONLY_SHOT_VALUE, name: "Only", selected: !selected, number: 0, shot: onlyShot() },
  ];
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
  // The broker appends a separately authorized private destination to up to 100 public projects.
  const projects = (Array.isArray(s.upload_projects) ? s.upload_projects : []).slice(0, 101).map(uploadProject).filter(Boolean);
  const manualReady = manualProject.id && projects.some(p => p.id === manualProject.id && p.name === manualProject.name) && source.path;
  return { schema_version: 1, revision: Math.max(0, Math.trunc(finite(s.revision))), language: "ko",
    claimed_lut_shots: Array.isArray(s.claimed_lut_shots) ? s.claimed_lut_shots : [],
    binding_shot: { channel_uuid: clean(s.binding_shot?.channel_uuid, 128), shot_uuid: clean(s.binding_shot?.shot_uuid, 128) },
    shot, shot_catalog: catalog, project_id: clean(s.project_id), project: record(s.project), preset_name: clean(s.preset_name, 80), preset_id: clean(s.preset_id, 128), profiles,
    project_display_name: clean(s.project_display_name, 256),
    manual_project_display_name: clean(s.manual_project_display_name, 256),
    manual_project: manualProject, upload_projects: projects,
    ...(shot.shot_uuid && s.upload_picker_manual === true ? {upload_picker_manual:true} : {}),
    ...(shot.shot_uuid && clean(s.upload_bound_project_id,128) ? {upload_bound_project_id:clean(s.upload_bound_project_id,128)} : {}),
    upload_group: { id: clean(record(s.upload_group).id, 128), name: clean(record(s.upload_group).name, 256) },
    upload_group_status: clean(s.upload_group_status, 32),
    upload_groups: (Array.isArray(s.upload_groups) ? s.upload_groups : []).map(g => ({ id: clean(record(g).id, 128), name: clean(record(g).name, 256) })).filter(g => g.id),
    manual_group_id: clean(s.manual_group_id, 128), manual_group_owner: clean(s.manual_group_owner, 64),
    upload_group_selectable: s.upload_group_selectable === true,
    upload_destination_readonly: s.upload_destination_readonly === true,
    upload_projects_notice: clean(s.upload_projects_notice, 32), manual_episode: clean(s.manual_episode, 4), upload_episodes_status: clean(s.upload_episodes_status, 32),
    upload_episodes: Array.isArray(s.upload_episodes) ? s.upload_episodes.filter(e => typeof e === "string" && /^e[0-9]{3}$/.test(e)) : [],
    gallery: (Array.isArray(s.gallery) ? s.gallery : []).filter(row => row && row.id && row.path).map(row => ({
      id: clean(row.id,128), path: clean(row.path), name: clean(row.name,256), url: clean(row.url), model: clean(row.model,64),
      timeline_only: row.timeline_only === true, removable: row.removable === true,
      fps: finite(row.fps,24), frames: finite(row.frames), duration: finite(row.duration),
      shot_uuid: clean(row.shot_uuid,128), shot_name: clean(row.shot_name,128), peaks: Array.isArray(row.peaks) ? row.peaks : [],
    })),
    timeline: (Array.isArray(s.timeline) ? s.timeline : []).filter(c=>c && c.id).map(c=>({
      id:clean(c.id,128),b:finite(c.b),e:finite(c.e),mute:c.mute===true,g:hmbColorLUTSettings(c.g)
    })),
    settings: hmbColorLUTSettings(s.settings), source: sourceMatches ? { path: clean(source.path), url: clean(source.url), name: clean(source.name, 256),
      revision: clean(source.revision, 128), grade_unavailable: clean(source.grade_unavailable, 512), shot_uuid: clean(source.shot_uuid, 128), channel_uuid: clean(source.channel_uuid, 128),
      width: Math.max(0, finite(source.width)), height: Math.max(0, finite(source.height)), fps: Math.max(0, finite(source.fps)), duration: Math.max(0, finite(source.duration)) } : {},
    audio_mix: { enabled: record(s.audio_mix).enabled === true, original_audio: record(s.audio_mix).original_audio === "mute" ? "mute" : "preserve", source: record(s.audio_mix).source === "rendered" ? "rendered" : "current" },
    sound: { connected: record(s.sound).connected === true, revision: clean(record(s.sound).revision, 128) },
    output: { codec: ["hevc10", "prores", "ffv1"].includes(output.codec) ? output.codec : "hevc10", manual_output_enabled: output.manual_output_enabled === true, path: clean(output.path) },
    status: { phase: clean(status.phase, 40) || "idle", message: clean(status.message), progress: clamp(finite(status.progress)),
      ...(status.phase === "error" && status.upload_stage ? {upload_stage: clean(status.upload_stage, 32)} : {}) },
    lut_activity: ["checking","uploading","review","publishing"].includes(s.lut_activity) ? s.lut_activity : "",
    upload_operation: clean(s.upload_operation, 192),
    upload_cancelling: s.upload_cancelling === true,
    web_upload: { enabled: upload.enabled === true && Boolean(shot.shot_uuid || manualReady), phase: clean(upload.phase, 32), reason: clean(upload.reason, 512),
      ...(upload.phase === "unavailable" && upload.source_blocked === true ? {source_blocked:true} : {}),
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
  if (!["browse_video", "export", "export_upload", "cancel", "save_profile", "delete_profile", "upload_web", "select_upload_group", "select_upload_project", "refresh_upload_projects", "dismiss_upload_picker", "select_upload_episode", "refresh_upload_episodes", "refresh_cut_jobs", "refresh_cut_gallery", "remove_cut_source"].includes(action)) throw new Error("Unsupported Color LUT action.");
  const captured = hmbColorLUTState(state);
  if (action === "delete_profile") {
    if (!hmbColorLUTCanDeleteProfile(captured)) throw new Error("Select a saved personal preset before deleting.");
    return { id, action, state: captured, preset_id: captured.preset_id, project_id: captured.project_id, preset_name: captured.preset_name };
  }
  return { id, action, state: captured };
}

const TEXT = {
  ko: { subtitle: "최종 영상 컬러 마감", language: "언어", shot: "입력 모드", preview: "미리보기", original: "원본", compare: "비교", graded: "보정", wipe: "비교 위치",
    browse: "영상 불러오기", standalone: "Only · 독립 영상 입력", empty: "위 갤러리에서 영상을 선택하세요.", loading: "영상을 불러오는 중", ready: "준비됨", sourceError: "영상을 읽을 수 없습니다", previewError: "컬러 미리보기를 표시할 수 없습니다", transportError: "상태 전송을 사용할 수 없습니다", commandError: "요청을 전달할 수 없습니다",
    play: "▶ 재생", pause: "Ⅱ 일시정지", step: "한 프레임", seek: "프레임 탐색", frame: "프레임", enable: "사용", grade: "프로젝트 룩 · 샷 보정", group: "그룹", groupUnassigned: "미분류", groupNamePending: "소속 그룹 · 이름 확인 중", groupBrowseOnly: "이 그룹은 조회 전용입니다. 업로드하려면 내 소속 그룹 또는 My Box를 선택하세요.", groupAutomatic: "서버 자동 배정", groupUnavailable: "그룹 조회 불가", privateGroup: "개인", project: "프로젝트", episode: "에피소드", filenameEpisode: "파일명 기준", projectSelect: "프로젝트 선택", projectLogin: "Generator 로그인 후 다시 조회", projectEmpty: "업로드 가능한 프로젝트 없음", projectRetry: "클릭하여 다시 조회", reset: "원본 값", upload: "웹 업로드", uploadCheck: "업로드 상태 확인", uploadRetry: "다시 업로드", uploaded: "웹 업로드 완료", uploading: "웹 업로드 중…", neutral: "기본", stage: "단계",
    exposure: "노출", temperature: "색온도", contrast: "대비", saturation: "채도", shadows: "그림자", highlights: "하이라이트", low: ["어둡게", "차갑게", "부드럽게", "낮게", "깊게", "억제"], high: ["밝게", "따뜻하게", "선명하게", "높게", "밝게", "강조"],
    enabled: "샷별 보정 적용 중", disabled: "원본 유지 · 보정 사용 안함", live: "조절 중 미리보기", output: "최종 영상 출력", outputUpload: "최종출력 & 웹 업로드", outputSource: "영상을 연결하거나 불러온 뒤 출력하세요.", outputUploadProject: "업로드할 프로젝트 또는 My Box를 선택하세요.", outputLocalFormat: "FFV1은 웹 업로드 없이 로컬에 무손실 영상으로 출력합니다.", outputNote: "원본 해상도 · FPS 유지 / 원본에서 1회 인코딩", manual: "출력 경로 직접 지정", path: "출력 경로", autoPath: "직접 지정을 켜면 로컬에 저장할 수 있습니다", customPath: "저장할 전체 파일 경로", codec: "출력 형식", hevc: "HEVC 10-bit · 고품질", prores: "ProRes 422 HQ · 마스터", ffv1: "FFV1 · 무손실", cancel: "출력 취소", result: "출력 영상 열기", pending: "요청을 처리하는 중", bound: "샷 연결", unbound: "샷 바인딩 없음" },
  en: { subtitle: "Final video color finishing", language: "Language", shot: "Input mode", preview: "Preview", original: "Original", compare: "Compare", graded: "Graded", wipe: "Compare position",
    browse: "Import video", standalone: "Only · Standalone video", empty: "Connect a completed video or import a video to begin", loading: "Loading video", ready: "Ready", sourceError: "Unable to load video", previewError: "Unable to display color preview", transportError: "State transport is unavailable", commandError: "Unable to deliver request",
    play: "▶ Play", pause: "Ⅱ Pause", step: "One frame", seek: "Seek frame", frame: "Frame", enable: "Enable", grade: "Project look · Shot grade", group: "Group", groupUnassigned: "Unclassified", groupNamePending: "Group name pending", groupBrowseOnly: "This group is view-only. To upload, select your assigned group or My Box.", groupAutomatic: "Server assigned", groupUnavailable: "Group unavailable", privateGroup: "Private", project: "Project", episode: "Episode", filenameEpisode: "From filename", projectSelect: "Select project", projectLogin: "Sign in to Generator, then retry", projectEmpty: "No upload projects available", projectRetry: "Click to retry", reset: "Original values", upload: "Upload to web", uploadCheck: "Check upload", uploadRetry: "Retry upload", uploaded: "Uploaded", uploading: "Uploading…", neutral: "Neutral", stage: "stage",
    exposure: "Exposure", temperature: "Temperature", contrast: "Contrast", saturation: "Saturation", shadows: "Shadows", highlights: "Highlights", low: ["Darker", "Cooler", "Softer", "Lower", "Deeper", "Suppress"], high: ["Brighter", "Warmer", "Sharper", "Higher", "Brighter", "Emphasize"],
    enabled: "Shot grade enabled", disabled: "Original · Grading disabled", live: "Live preview while adjusting", output: "Export final video", outputUpload: "Final export & web upload", outputSource: "Connect or import a video before exporting.", outputUploadProject: "Select an upload project or My Box.", outputLocalFormat: "FFV1 exports lossless video locally without web upload.", outputNote: "Original resolution · FPS / Encode once from source", manual: "Set output path", path: "Output path", autoPath: "Enable manual output to save locally", customPath: "Full output file path", codec: "Output format", hevc: "HEVC 10-bit · High quality", prores: "ProRes 422 HQ · Master", ffv1: "FFV1 · Lossless", cancel: "Cancel export", result: "Open output video", pending: "Processing request", bound: "Shot linked", unbound: "No shot binding" },
};
Object.assign(TEXT.ko, { audioSource: "사운드 소스", currentSound: "현재 샷 사운드", renderedSound: "생성 당시 사운드", audioMix: "Audio Mix", soundConnected: "Sound Library 연결됨", soundMissing: "Sound Library를 연결하세요", originalAudio: "원본 오디오", preserveAudio: "유지하며 믹스", muteAudio: "음소거 / 선택 음원만", soundNote: "선택 음원은 지정경로 저장 · 최종출력 & 웹 업로드에 적용됩니다. 색상 보정 OFF 시 가능한 원본 영상은 재인코딩 없이 저장합니다.", saveLocal: "지정경로 저장", pathRequired: "저장할 파일의 전체 경로를 입력하세요.", uploadManualOff: "업로드하려면 출력 경로 직접 지정을 끄세요.", uploadSource: "원본 웹 업로드" });
Object.assign(TEXT.en, { audioSource: "Sound source", currentSound: "Current Shot sound", renderedSound: "Sound captured at generation", audioMix: "Audio Mix", soundConnected: "Sound Library connected", soundMissing: "Connect a Sound Library", originalAudio: "Original audio", preserveAudio: "Preserve in mix", muteAudio: "Mute / Selected sounds only", soundNote: "Selected sounds apply to Save to path and Final export & web upload. With grading off, compatible video is copied without re-encoding.", saveLocal: "Save to path", pathRequired: "Enter the full output file path.", uploadManualOff: "Turn off manual output to upload.", uploadSource: "Upload original" });
const textFor = (s) => TEXT[s.language] || TEXT.ko;
const privateDestination = (s) => (manualDestination(s) ? s.manual_project.id : s.project_id) === "my-box";
const groupSelectable = state => manualDestination(state) && !privateDestination(state) && state.upload_group_selectable && state.upload_groups.length > 0;
const groupReadOnlyDestination = state => state.upload_destination_readonly && !privateDestination(state);
const groupOptions = state => {
  const choose = state.upload_groups.length && !state.upload_group.id
    ? `<option value="" disabled>${state.language === "ko" ? "그룹 선택" : "Select group"}</option>` : "";
  return choose + state.upload_groups.map(group =>
    `<option value="${escape(group.id)}">${escape(group.id === "ungrouped" ? textFor(state).groupUnassigned : group.name)}</option>`).join("");
};
const hasUploadDestination = (state) => Boolean(!manualDestination(state)
  || (state.manual_project.id && (state.manual_project.id === "my-box" || /^e(?!000)[0-9]{3}$/.test(state.manual_episode))));
const uploadDestinationHint = (state) => state.manual_project.id
  ? (state.language === "ko" ? "업로드할 에피소드를 선택하세요." : "Select an episode to upload.")
  : textFor(state).outputUploadProject;
const needsUploadRecovery = state => ["unknown", "media_retry"].includes(state.web_upload.phase);
const uploadFailureText = (state, stage, message) => {
  const ko = state.language !== "en";
  if (message && /[가-힣]/.test(message)) return message;
  switch (stage) {
    case "workflow": return ko ? "워크플로 저장 폴더를 확인한 뒤 다시 업로드하세요." : "Check the workflow save folder and retry.";
    case "audio": return ko ? "Audio Mix의 사운드 연결과 선택한 샷을 확인하세요." : "Check Audio Mix and the selected shot’s sound connection.";
    case "selection": return ko ? "타임라인과 선택한 출력 범위를 확인하세요." : "Check the timeline and the selected output range.";
    default: return ko ? "업로드할 원본 영상과 Generator의 완료 샷을 확인하세요." : "Check the source video and the completed Generator shot.";
  }
};
// Eligibility checks are read-only. Keep the picker and the editor usable while waiting.
const uploadProbeReason = (state, inPicker = false) => {
  const { phase, reason } = state.web_upload;
  const ko = state.language !== "en";
  if (state.web_upload.source_blocked) return uploadFailureText(state, "source", reason);
  switch (phase) {
    case "idle": return inPicker ? (ko ? "업로드 자격을 확인하는 중입니다." : "Checking upload eligibility…") : "";
    case "checking": return ko ? reason || "업로드 자격을 확인하는 중입니다." : "Checking upload eligibility…";
    case "delayed": return ko ? reason || "응답이 늦어지고 있습니다. 자동으로 다시 확인합니다." : "The broker is slow to respond. Rechecking automatically…";
    case "auth_required": return ko ? reason || "브로커 인증을 확인한 뒤 업로드 창을 다시 여세요." : "Check broker sign-in and reopen Upload.";
    case "offline": return ko ? reason || "브로커에 연결할 수 없습니다. 자동으로 다시 확인합니다." : "Cannot reach the broker. Rechecking automatically…";
    default: return "";
  }
};
const exportAction = (state, openingPicker = false, usesTimeline = false) => {
  const text = textFor(state);
  const local = state.output.codec === "ffv1";
  const label = local ? text.output : text.outputUpload;
  let reason = !usesTimeline && !state.source.path && !state.source.url ? text.outputSource : "";
  if (!usesTimeline && !reason && state.source.grade_unavailable) reason = state.source.grade_unavailable;
  if (!reason && state.audio_mix.enabled && !state.sound.connected) reason = text.soundMissing;
  if (!local && !openingPicker) {
    if (!reason) reason = uploadProbeReason(state, true);
    if (!reason && manualDestination(state) && !state.upload_projects.some(project => project.id === state.manual_project.id
      && project.name === state.manual_project.name)) reason = text.outputUploadProject;
    if (!hasUploadDestination(state)) reason = uploadDestinationHint(state);
    if (groupReadOnlyDestination(state)) reason = text.groupBrowseOnly;
  }
  return { action: local ? "export" : "export_upload", label, reason,
    title: reason ? `${reason}${local ? ` ${text.outputLocalFormat}` : ""}` : local ? text.outputLocalFormat : label };
};
const stageLabel = (s, key) => {
  const step = sliderStep(s.settings[key]);
  if (!step) return textFor(s).neutral;
  return `${step > 0 ? "+" : "−"}${Math.abs(step)} ${textFor(s).stage}`;
};
// Match the browser's innerHTML serialization so an unchanged list keeps its option nodes.
const shotMarkup = (s, options = hmbColorLUTShotOptions(s)) => options.map((option) => `<option value="${escape(option.key)}"${option.selected ? ' selected=""' : ""}${option.disabled ? ' disabled=""' : ""}>${option.name}</option>`).join("");

// Static glyphs also distinguish the empty panels without relying on color.
function cutHint(kind, heading, note) {
  const icon = {
    gallery: "M6 6h15v12H6z M3 3h15 M3 7v14h15 M12 9l4 3-4 3z",
    preview: "M3 8V4h5 M16 4h5v4 M21 16v4h-5 M8 20H3v-4 M10 8l6 4-6 4z",
    timeline: "M3 5h10v6H3z M16 5h5v6h-5z M3 14h5v5H3z M11 14h10v5H11z M7 2v20",
  }[kind];
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${icon}"/></svg>
    <strong>${escape(heading)}</strong><span${kind === "preview" ? " data-empty-caption" : ""}>${escape(note)}</span>`;
}

export function hmbRenderColorLUTWidget(input = {}) {
  const s = hmbColorLUTState(input), t = textFor(s), accent = hmbColorLUTShotAccent(s);
  const label = (key) => `<span data-text="${key}">${escape(t[key])}</span>`;
  const audioDetails = `<div class="cl-audio-mix" data-audio-details${s.audio_mix.enabled ? "" : " hidden"}>
    <label>${label("audioSource")}<select data-audio-source aria-label="${t.audioSource}"><option value="current" data-text="currentSound"${s.audio_mix.source === "current" ? " selected" : ""}>${t.currentSound}</option><option value="rendered" data-text="renderedSound"${s.audio_mix.source === "rendered" ? " selected" : ""}${s.shot.shot_uuid ? "" : " disabled"}>${t.renderedSound}</option></select></label>
    <label>${label("originalAudio")}<select data-original-audio aria-label="${t.originalAudio}"><option value="preserve" data-text="preserveAudio"${s.audio_mix.original_audio === "preserve" ? " selected" : ""}>${t.preserveAudio}</option><option value="mute" data-text="muteAudio"${s.audio_mix.original_audio === "mute" ? " selected" : ""}>${t.muteAudio}</option></select></label>
    <small data-sound-status>${s.sound.connected ? t.soundConnected : t.soundMissing}</small>
    <small data-text="soundNote">${t.soundNote}</small>
  </div>`;
  return `<style>
/* Keep corners clickable even while the host animates the handle size. */
.react-flow__node[data-hmb-color-lut-native-layout=active]:has(.hmb-color-lut) .react-flow__resize-control.handle{min-width:16px;min-height:16px}
.hmb-color-lut :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmb-color-lut{--cl-accent:${accent};--cl-rgb:${accent.slice(1).match(/../g).map((x) => parseInt(x, 16)).join(",")};--cl-bg:#090c16;--cl-panel:#0f1726;--cl-line:#283347;--cl-muted:#a7b3c6;color:#e8eef7;font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12px;line-height:1.45;background:var(--cl-bg);border:1px solid rgba(var(--cl-rgb),.5);border-radius:11px;overflow:auto;width:100%;height:100%;min-height:640px;container:cl-frame / size;color-scheme:dark;box-shadow:0 8px 24px #0004}
.hmb-color-lut *{box-sizing:border-box}.hmb-color-lut [hidden]{display:none!important}.hmb-color-lut :is(button,input,select):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font:inherit}.hmb-color-lut :is(button,select,input[type=text]):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){min-height:32px;border:1px solid #344057;border-radius:6px;background:#0b111d;color:#edf2fa;padding:5px 9px}.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){cursor:pointer}.hmb-color-lut :disabled:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){opacity:.5;cursor:default}.hmb-color-lut :focus-visible:not([data-hmb-native-identity] *,[data-hmb-native-actions] *){outline:2px solid var(--cl-accent);outline-offset:2px}.hmb-color-lut button:not([data-hmb-native-identity] *,[data-hmb-native-actions] *)[aria-pressed=true]{border-color:var(--cl-accent);background:rgba(var(--cl-rgb),.19)}.hmb-color-lut label{min-width:0}
.hmb-color-lut .cl-head{display:flex;align-items:center;gap:12px;padding:0 16px;height:68px;background:linear-gradient(90deg,rgba(var(--cl-rgb),.2),#090c16fa);border-bottom:1px solid rgba(var(--cl-rgb),.4)}.hmb-color-lut .cl-mark{flex:0 0 30px;width:30px;height:30px;display:grid;place-items:center;border:1px solid var(--cl-accent);border-radius:8px;color:var(--cl-accent);font-size:9px;font-weight:950;letter-spacing:.06em}.hmb-color-lut .cl-brand{flex:1;min-width:0;overflow:hidden}.hmb-color-lut .cl-brand strong{display:block;font-size:15px;font-weight:800;white-space:nowrap}.hmb-color-lut .cl-brand small{display:block;color:var(--cl-muted);font-size:9px;white-space:nowrap}.hmb-color-lut .cl-shot-shell{display:flex;gap:7px;align-items:center;flex:0 1 210px;width:210px;min-width:120px}.hmb-color-lut .cl-shot-shell>span{font-size:8px;color:var(--cl-muted);font-weight:900}.hmb-color-lut .cl-shot-shell select{width:100%;height:44px;font-size:13px;font-weight:800;border-color:rgba(var(--cl-rgb),.6);background:rgba(var(--cl-rgb),.1)}.hmb-color-lut option{background:#0b111d}
.hmb-color-lut .cl-input{display:flex;align-items:center;gap:9px;padding:10px 14px;border-bottom:1px solid var(--cl-line);flex-wrap:wrap}.hmb-color-lut .cl-dot{width:7px;height:7px;border-radius:50%;background:var(--cl-accent)}.hmb-color-lut .cl-source{flex:1;min-width:120px;overflow-wrap:anywhere}.hmb-color-lut .cl-input small{color:var(--cl-muted);font-size:10px}.hmb-color-lut .cl-input button{font-size:11px}.hmb-color-lut .cl-work{display:grid;grid-template-columns:minmax(0,1.85fr) minmax(250px,1fr);gap:12px;padding:12px}.hmb-color-lut :is(.cl-preview,.cl-grade){min-width:0;border:1px solid var(--cl-line);border-radius:8px;background:var(--cl-panel);overflow:hidden}.hmb-color-lut .cl-panel-head{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid var(--cl-line);min-height:46px}.hmb-color-lut .cl-panel-head>span:first-child{flex:1}.hmb-color-lut .cl-mode{display:flex;gap:4px}.hmb-color-lut .cl-mode button{font-size:11px;min-height:28px;padding:4px 8px}
.hmb-color-lut .cl-screen{position:relative;background:#05070c;aspect-ratio:16/10;overflow:hidden}.hmb-color-lut canvas{position:absolute;width:100%;height:100%;object-fit:contain;inset:0}.hmb-color-lut .cl-seam{position:absolute;inset:0 auto 0 50%;width:1px;background:#fff;pointer-events:none}.hmb-color-lut .cl-seam button{position:absolute;top:45%;left:-20px;width:40px;height:40px;min-width:40px;min-height:40px;padding:0;border-radius:50%;background:#142033;border:1px solid #b8c9e1;display:grid;place-items:center;pointer-events:auto;touch-action:none;cursor:ew-resize}.hmb-color-lut .cl-label{position:absolute;top:12px;font-size:11px;padding:4px 8px;border-radius:4px;background:#090e18dc;pointer-events:none}.hmb-color-lut .cl-before{left:12px}.hmb-color-lut .cl-after{right:12px;color:var(--cl-accent)}.hmb-color-lut .cl-empty{position:absolute;inset:0;background:#0a101b;display:grid;place-items:center;padding:20px;text-align:center;color:var(--cl-muted)}.hmb-color-lut input[type=range]{width:100%;accent-color:var(--cl-accent);cursor:pointer;margin:0;min-height:23px;touch-action:pan-y}.hmb-color-lut .cl-transport{padding:12px;border-top:1px solid var(--cl-line)}.hmb-color-lut .cl-player-row{display:flex;align-items:center;gap:8px;margin-top:7px}.hmb-color-lut .cl-player-row small{margin-left:auto;color:var(--cl-muted);font-size:10px;font-variant-numeric:tabular-nums}.hmb-color-lut .cl-player-row button{font-size:11px;min-height:29px}.hmb-color-lut .cl-note{display:flex;justify-content:space-between;gap:8px;padding:10px 12px;border-top:1px solid var(--cl-line);color:var(--cl-muted);font-size:10px}
.hmb-color-lut .cl-grade-body{padding:12px}.hmb-color-lut .cl-enable{display:flex;align-items:center;gap:6px;font-size:11px}.hmb-color-lut input[type=checkbox]{accent-color:var(--cl-accent);width:14px;height:14px}.hmb-color-lut .cl-control{margin:0 0 9px}.hmb-color-lut .cl-control label{display:flex;flex-direction:column;gap:2px;font-size:12px}.hmb-color-lut .cl-control label>span:first-child{display:flex;justify-content:space-between;gap:6px}.hmb-color-lut .cl-value{color:var(--cl-accent);font-size:11px}.hmb-color-lut .cl-endpoints{display:flex;justify-content:space-between;color:#8795aa;font-size:10px;margin-top:-3px}.hmb-color-lut .cl-grade-actions{display:flex;gap:6px;padding-top:8px;border-top:1px solid var(--cl-line)}.hmb-color-lut .cl-grade-actions button{flex:1;font-size:11px}
.hmb-color-lut [data-upload-reason]{margin-top:6px;color:var(--cl-muted);font-size:10px;line-height:1.4;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;max-height:2.8em}.hmb-color-lut .cl-output{padding:12px;border-top:1px solid var(--cl-line);background:#0c1220}.hmb-color-lut .cl-output-top{display:flex;gap:10px;align-items:center;margin-bottom:9px}.hmb-color-lut .cl-output-top>span{flex:1}.hmb-color-lut .cl-output-top small{color:var(--cl-muted);font-size:10px}.hmb-color-lut .cl-output-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.hmb-color-lut .cl-output-controls label{display:flex;gap:6px;align-items:center;font-size:11px;white-space:nowrap}.hmb-color-lut .cl-output-controls input[type=text]{flex:1;min-width:120px;font-size:11px}.hmb-color-lut .cl-output-controls :is(select,button){font-size:11px}.hmb-color-lut .cl-export{flex:0 0 auto;width:auto;min-width:max-content;white-space:nowrap;padding-inline:20px;background:rgba(var(--cl-rgb),.85);border-color:var(--cl-accent);color:#090d17;font-weight:700}.hmb-color-lut .cl-status{padding:10px 14px;border-top:1px solid var(--cl-line);display:flex;align-items:center;gap:8px;color:#b5c0d0;font-size:11px;min-height:38px;overflow-wrap:anywhere}.hmb-color-lut .cl-status progress{width:80px;accent-color:var(--cl-accent)}.hmb-color-lut .cl-status a{color:var(--cl-accent)}
@container(max-width:720px){.hmb-color-lut .cl-head{gap:9px;padding:0 12px}.hmb-color-lut .cl-brand small{display:none}.hmb-color-lut .cl-shot-shell{flex:1;width:auto}.hmb-color-lut .cl-work{grid-template-columns:1fr}.hmb-color-lut .cl-control-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px 16px}.hmb-color-lut .cl-output-controls input[type=text]{min-width:50%;flex-basis:60%}.hmb-color-lut .cl-output-top{flex-wrap:wrap}}
@container(max-width:430px){.hmb-color-lut .cl-mark,.hmb-color-lut .cl-shot-shell>span{display:none}.hmb-color-lut .cl-brand strong{font-size:12px}.hmb-color-lut .cl-work{padding:7px}.hmb-color-lut .cl-panel-head{flex-wrap:wrap}.hmb-color-lut .cl-note{flex-wrap:wrap}.hmb-color-lut .cl-output-controls>*{max-width:100%}}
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
.hmb-color-lut .cl-empty{align-content:center;gap:6px;background:radial-gradient(ellipse at center,#162942,#0a1221 76%);border:1px solid #30486b;color:#b4c6dd}
.hmb-color-lut .cl-empty svg{width:43px;height:43px;color:#91c1ff;margin-bottom:6px}
.hmb-color-lut .cl-empty strong{font-size:16px;color:#d7e8ff}
.hmb-color-lut:not([data-cut-preview-active]) .cl-screen:has([data-empty]:not([hidden])) :is(.cl-seam,.cl-label),
.hmb-color-lut[data-cut-preview-active] .cl-screen:has(.ct-message:not([hidden])) :is(.cl-seam,.cl-label){visibility:hidden}
.hmb-color-lut .cl-seam button{background:#1b2838;border-color:#6f8198}
.hmb-color-lut .cl-grade-actions button:last-child{background:rgba(var(--cl-rgb),.1);border-color:rgba(var(--cl-rgb),.32)}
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
.hmb-color-lut:not([data-shot-number="0"]) [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
.hmb-color-lut .cl-input{padding:3px 13px;min-height:24px;font-size:11px}
.hmb-color-lut :is(button,select,input[type=range]):enabled:active:not([aria-disabled=true]), .hmb-lut-picker button:enabled:active{outline:2px solid var(--cl-accent,#f7a1cc);outline-offset:-2px;transition:none}
.hmb-color-lut .cl-input [data-source]{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hmb-color-lut .cl-work .cl-note{display:none}
@container(min-width:721px){
  .hmb-color-lut .cl-transport{display:flex;align-items:center;gap:10px;padding:5px 10px}
  .hmb-color-lut .cl-transport .cl-player-row{flex:1;margin:0;white-space:nowrap}
}
.hmb-color-lut .cl-screen{aspect-ratio:16/9}
.hmb-color-lut .cl-screen:focus-visible{outline:2px solid var(--cl-accent,currentColor);outline-offset:-2px}
.hmb-color-lut [data-preview-toggle]{position:absolute;inset:50% auto auto 50%;transform:translate(-50%,-50%);z-index:3;width:clamp(42px,5cqw,64px);aspect-ratio:1;border:1px solid #ffffff75;border-radius:50%;display:grid;place-items:center;background:#070d19ab;color:#fff;box-shadow:0 2px 10px #0003;pointer-events:none;opacity:0;transition:opacity .12s}
.hmb-color-lut [data-preview-toggle]:before{content:"";width:36%;height:40%;background:currentColor;clip-path:polygon(10% 0,100% 50%,10% 100%)}
.hmb-color-lut [data-preview-toggle][data-action=pause]:before{clip-path:polygon(0 0,34% 0,34% 100%,66% 100%,66% 0,100% 0,100% 100%,0 100%)}
.hmb-color-lut [data-preview-toggle][data-action=play]{opacity:.78}
.hmb-color-lut .cl-screen:is(:hover,:focus-visible) [data-preview-toggle]{opacity:1}
.hmb-color-lut:has([data-cut-transport][data-trim]) .cl-screen:not(:hover) [data-preview-toggle]{opacity:0}
.hmb-color-lut .cl-screen:has(.cl-seam:not([hidden])) [data-preview-toggle]{top:calc(50% + 55px)}
.hmb-color-lut .cl-screen:has(:is(.cl-seek,.cl-seam):hover) [data-preview-toggle]{opacity:0}
.hmb-color-lut .cl-screen:has([data-preview-toggle]:not([hidden])){cursor:pointer}
.hmb-color-lut [data-preview-toggle][data-action=pause]{animation:hmb-lut-hide-pause .22s ease .55s forwards}
@keyframes hmb-lut-hide-pause{to{opacity:0}}
.hmb-color-lut .cl-screen .cl-seam,.hmb-color-lut .cl-screen .cl-label{z-index:4}
.hmb-color-lut [data-lut-activity]{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);z-index:6;width:min(62%,570px);padding:clamp(12px,1.55cqw,26px) clamp(16px,2cqw,34px);display:grid;grid-template-columns:1fr auto;align-items:center;gap:clamp(8px,1cqw,15px);border:1px solid #ffffff45;border-radius:clamp(10px,1cqw,18px);background:rgba(7,14,29,.78);box-shadow:0 6px 28px #0003;color:#fff;font-size:clamp(16px,1.8cqw,30px);font-weight:700;line-height:1.25;pointer-events:none;user-select:none}
.hmb-color-lut [data-lut-activity] *{pointer-events:none}
.hmb-color-lut [data-activity-percent]{font-variant-numeric:tabular-nums;color:#91f6e2}
.hmb-color-lut [data-progress]{grid-column:1/-1;width:100%;height:clamp(6px,.6cqw,10px);border:0;border-radius:12px;overflow:hidden;appearance:none;background:#ffffff35;accent-color:#6ce8d0}
.hmb-color-lut [data-progress]::-webkit-progress-bar{background:transparent}
.hmb-color-lut [data-progress]::-webkit-progress-value{background:#6ce8d0;border-radius:12px}
.hmb-color-lut [data-progress]:indeterminate{background:linear-gradient(90deg,transparent,#6ce8d0,transparent) 0 0/55% 100% no-repeat,#ffffff35;animation:hmb-lut-working 1.5s ease-in-out infinite alternate}
@keyframes hmb-lut-working{from{background-position:-45% 0}to{background-position:145% 0}}
@media (prefers-reduced-motion:reduce){.hmb-color-lut [data-progress]:indeterminate{animation:none;background-position:50% 0}}
.hmb-color-lut .cl-screen:has([data-lut-activity]:not([hidden])) [data-preview-toggle]{visibility:hidden}
.hmb-color-lut .cl-screen:has([data-lut-activity]:not([hidden])) .cl-seam button{top:18%;transform:translateY(-50%)}
.hmb-color-lut .cl-work{grid-template-columns:minmax(0,2fr) minmax(320px,1fr);gap:10px;padding:6px 12px}
.hmb-color-lut .cl-panel-head,.hmb-color-lut .cl-grade-body{padding:6px 10px}
.hmb-color-lut .cl-panel-head{min-height:36px}
.hmb-color-lut .cl-side{min-width:0;display:flex;flex-direction:column;gap:6px}
.hmb-color-lut .cl-tabs,.hmb-color-lut .cl-file-actions{display:flex;gap:5px}
.hmb-color-lut .cl-side :is(.cl-tabs,.cl-file-actions)>button{flex:1;min-width:0}
.hmb-color-lut[data-shot-number="0"] .cl-tabs button[aria-pressed=true]{color:#e2e8f0;border-color:#8296b3;background:#24334a}
.hmb-color-lut .cl-panels{display:grid;grid-template-columns:minmax(0,1fr)}
.hmb-color-lut .cl-panels>section{grid-area:1/1;align-self:stretch;min-width:0}
.hmb-color-lut .cl-panels>section[aria-hidden=true]{visibility:hidden;pointer-events:none}
.hmb-color-lut .cl-control{margin:0 0 4px}
.hmb-color-lut .cl-control label{gap:0}
.hmb-color-lut .cl-grade-actions{padding-top:4px}
.hmb-color-lut .cl-output{display:flex;flex-direction:column;gap:10px;padding:10px 12px;border:1px solid var(--cl-line);border-radius:12px}
.hmb-color-lut .cl-output-top{justify-content:space-between;border-bottom:1px solid var(--cl-line);padding-bottom:8px}
.hmb-color-lut .cl-output-top .cl-audio-toggle{display:flex;align-items:center;gap:4px}
.hmb-color-lut .cl-scope{display:grid;grid-template-columns:68px minmax(0,1fr);align-items:center;font-size:12px}
.hmb-color-lut .cl-scope{margin-bottom:6px;gap:5px}
.hmb-color-lut .cl-output-controls{display:grid;grid-template-columns:minmax(0,1fr);gap:6px;padding-top:10px;border-top:1px solid var(--cl-line)}
.hmb-color-lut .cl-output-controls input[data-output-path]{width:100%;min-width:0}
.hmb-color-lut .cl-save{margin-top:auto;display:flex;gap:6px}
.hmb-color-lut .cl-output .cl-save button{flex:1}
.hmb-color-lut .cl-output .cl-audio-mix{margin-top:5px;display:grid;gap:4px;font-size:11px}
.hmb-color-lut .cl-output .cl-audio-mix label{display:flex;justify-content:space-between;align-items:center}
.hmb-color-lut .cl-side .cl-file-actions button.cl-export{color:#ffe4f2;background:#692f51;border-color:#d681b0;font-weight:700;padding:4px}
.hmb-color-lut .cl-side button{font-size:12px}
.hmb-color-lut .cl-side [data-upload-reason]:empty{display:none}
.hmb-color-lut [data-upload-reason][data-probe=checking]{color:#93c5fd}
.hmb-color-lut [data-upload-reason][data-probe=delayed]{color:#fcd34d}
.hmb-color-lut [data-upload-reason]:is([data-probe=offline],[data-probe=auth_required],[data-probe=unavailable],[data-probe=error]){color:#fda4af}
.hmb-color-lut .cl-output [data-export-local]{width:100%}
.hmb-color-lut .cl-output [data-export-local]:enabled{color:#ffe4f2;background:#692f51;border-color:#d681b0;font-weight:700}
.hmb-color-lut .cl-side .cl-file-actions button.cl-export:disabled{background:#24252b;border-color:#424550;color:#90929c;box-shadow:none}
.hmb-color-lut .cl-status{min-height:30px;padding:5px 12px}
@container(max-width:720px){.hmb-color-lut .cl-work{grid-template-columns:minmax(0,1fr)}}
</style><div class="hmb-color-lut nodrag" data-language="${s.language}" data-shot-number="${hmbColorLUTShotOptions(s).find((x) => x.selected)?.number || 0}" tabindex="0">
<header class="cl-head group"><div class="cl-mark" aria-hidden="true">CL</div><div class="cl-brand"><strong>HMB Color LUT</strong><small data-text="subtitle">${t.subtitle}</small></div><div class="cl-native-identity" data-hmb-native-identity></div><div class="cl-native-actions nodrag" data-hmb-native-actions></div><label class="cl-shot-shell nodrag"><select data-shot-selector aria-label="${t.shot}">${shotMarkup(s)}</select></label></header>
<div class="cl-input nodrag"><span class="cl-dot"></span><span class="cl-source" data-source></span><small data-source-revision></small><button data-action="browse_video" type="button" style="display:none">${label("browse")}</button></div>
<div data-cut-gallery class="nodrag nowheel"></div>
<main class="cl-work nodrag"><section class="cl-preview"><div class="cl-panel-head">${label("preview")}<div class="cl-mode">${["original", "compare", "graded", "boundary"].map((view) => `<button type="button" data-view="${view}" aria-pressed="${view === "compare"}">${view==="boundary"?(s.language==="ko"?"컷 경계":"Boundary"):label(view)}</button>`).join("")}</div></div><div class="cl-screen"><canvas data-preview width="960" height="540" role="img" aria-label="${t.preview}"></canvas><div data-cut-screen></div><span data-preview-toggle hidden aria-hidden="true"></span><div data-lut-activity hidden role="status" aria-live="polite"><span data-activity-label></span><span data-activity-percent aria-hidden="true" hidden></span><progress data-progress max="1"></progress></div><div class="cl-seek"><input data-seek type="range" min="0" max="0" value="0" step="1" aria-label="${t.seek}" disabled><input aria-label="편집본 재생 위치" class="ct-scrub" type="range" min="0" step="1" max="0" value="0"></div><span class="cl-label cl-before" data-text="original">${t.original}</span><span class="cl-label cl-after" data-text="graded">${t.graded}</span><div class="cl-seam"><button type="button" data-wipe-handle role="slider" aria-label="${t.wipe}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">↔</button></div><div class="cl-empty" data-empty>${cutHint("preview", "영상 미리보기", t.empty)}</div></div><div data-cut-transport></div><div class="cl-transport"><div class="cl-player-row"><button data-play type="button" disabled>${t.play}</button><button data-step type="button" disabled>${label("step")}</button><small data-frame></small></div></div><div class="cl-note"><span data-preview-note></span>${label("live")}</div></section>
<aside class="cl-side"><nav class="cl-tabs"><button type="button" data-cut-tab="color" aria-pressed="true">${s.language==="ko"?"컬러":"Color"}</button><button type="button" data-cut-tab="upload" aria-pressed="false">${s.language==="ko"?"업로더":"Uploader"}</button></nav><div class="cl-panels">
<section class="cl-grade"><div class="cl-panel-head">${label("grade")}<label class="cl-enable"><input data-enable type="checkbox"${s.settings.enabled ? " checked" : ""}>${label("enable")}</label></div><div class="cl-grade-body"><div class="cl-control-grid">${HMB_COLOR_LUT_CONTROLS.map((key, i) => `<div class="cl-control"><label><span>${label(key)}<output class="cl-value" data-value="${key}">${escape(stageLabel(s, key))}</output></span><input data-adjust="${key}" type="range" min="-${HMB_COLOR_LUT_MAX_STEP}" max="${HMB_COLOR_LUT_MAX_STEP}" step="1" value="${sliderStep(s.settings[key])}" aria-label="${t[key]}" aria-valuetext="${escape(stageLabel(s, key))}"><span class="cl-endpoints"><span data-low="${i}">${t.low[i]}</span><span data-high="${i}">${t.high[i]}</span></span></label></div>`).join("")}</div><div class="cl-grade-actions"><button data-reset type="button">${label("reset")}</button></div></div></section>
<section class="cl-output nodrag" aria-hidden="true"><div class="cl-output-top"><b>${s.language==="ko"?"출력 설정":"Output settings"}</b><label class="cl-audio-toggle"><input data-audio-enable type="checkbox"${s.audio_mix.enabled ? " checked" : ""}>${label("audioMix")}</label></div>
<label class="cl-scope">${s.language==="ko"?"출력 대상":"Scope"}<select data-cut-scope><option value="all">${s.language==="ko"?"전체 편집본":"Timeline"}</option><option value="clip">${s.language==="ko"?"선택한 컷":"Selected cut"}</option><option value="source">${s.language==="ko"?"원본 영상":"Original"}</option></select></label>
<label class="cl-scope">${label("codec")}<select data-codec aria-label="${t.codec}">${[["hevc10", "hevc"], ["prores", "prores"], ["ffv1", "ffv1"]].map(([v, k]) => `<option value="${v}" data-text="${k}"${s.output.codec === v ? " selected" : ""}>${t[k]}</option>`).join("")}</select></label>
${audioDetails}
<div class="cl-output-controls"><label><input data-manual-output type="checkbox"${s.output.manual_output_enabled ? " checked" : ""}>${label("manual")}</label><input data-output-path type="text" value="${escape(s.output.path)}" aria-label="${t.path}" placeholder="${s.output.manual_output_enabled ? t.customPath : t.autoPath}"${s.output.manual_output_enabled ? "" : " disabled"}></div>
<div class="cl-save"><button data-export-local type="button" disabled>${label("saveLocal")}</button><button data-action="cancel" type="button" hidden>${label("cancel")}</button></div>
<small data-upload-reason aria-live="polite"></small></section>
</div><div class="cl-file-actions"><button type="button" data-cut-copy>${s.language==="ko"?"전체 컷에 색 복사":"Copy color to all"}</button><button class="cl-export" hidden aria-haspopup="dialog" data-action="export" type="button" ${exportAction(s,true).reason ? "disabled" : ""} title="${escape(exportAction(s,true).title)}" aria-label="${escape(exportAction(s,true).label)}">${escape(exportAction(s,true).label)}</button></div></aside></main>
<div data-cut-timeline class="nodrag nowheel"></div><div class="cl-status nodrag" role="status" aria-live="polite"><span data-status>${t.ready}</span><a data-result target="_blank" rel="noopener noreferrer" hidden>${t.result}</a></div></div>`;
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
    const status = active ? "active" : "fallback";
    if (root?.getAttribute?.("data-hmb-native-header") !== status) root?.setAttribute("data-hmb-native-header", status);
    root?.classList.toggle("nodrag", !active);
    container.classList?.toggle("nodrag", !active);
  });
  const canDraw = () => !disposed && visible && !doc?.hidden;
  let hostPaintKey = null;
  let editor = null, pickerDispose = null, tab = null;
  const selectedCuts = () => {
    const scope = q("[data-cut-scope]")?.value || "all";
    const cuts = state.timeline;
    return scope === "source" ? [] : scope === "clip" ? cuts.slice(editor?.getIndex() ?? 0, (editor?.getIndex() ?? 0)+1) : cuts;
  };
  const setTab = (next) => {
    if (next === tab) return;
    tab = next;
    for (const b of all("[data-cut-tab]")) b.setAttribute("aria-pressed",String(b.getAttribute("data-cut-tab")===next));
    q(".cl-grade")?.setAttribute("aria-hidden",String(next!=="color"));
    q(".cl-output")?.setAttribute("aria-hidden",String(next!=="upload"));
    if (q("[data-cut-copy]")) q("[data-cut-copy]").hidden = next!=="color";
    if (editor) q('[data-action="export"]').hidden = next !== "upload";
  };
  // Preview controls are local. Changing them should not rebuild the timeline,
  // refresh upload destinations or interrupt a draft in a different control.
  const syncView = () => {
    q(".cl-before").hidden = mode === "graded" || mode === "boundary";
    q(".cl-after").hidden = mode === "original" || mode === "boundary";
    q(".cl-seam").hidden = mode !== "compare";
    q(".cl-seam").style.left = `${wipe * 100}%`;
    for (const button of all("[data-view]")) button.setAttribute("aria-pressed", String(button.getAttribute("data-view") === mode));
  };
  const syncGradeControls = () => {
    const t = textFor(state), enabled = q("[data-enable]"), note = q("[data-preview-note]");
    if (enabled.checked !== state.settings.enabled) enabled.checked = state.settings.enabled;
    const label = state.settings.enabled ? t.enabled : t.disabled;
    if (note.textContent !== label) note.textContent = label;
    for (const key of HMB_COLOR_LUT_CONTROLS) {
      const el = q(`[data-adjust="${key}"]`), output = q(`[data-value="${key}"]`);
      const value = String(sliderStep(state.settings[key])), text = stageLabel(state, key);
      if (el.value !== value) el.value = value;
      if (el.getAttribute("aria-valuetext") !== text) el.setAttribute("aria-valuetext", text);
      if (el.getAttribute("aria-label") !== t[key]) el.setAttribute("aria-label", t[key]);
      if (output.textContent !== text) output.textContent = text;
    }
  };
  const applyGrade = () => {
    if (editor && state.timeline.length) {
      state.timeline = editor.setGrade(state.settings);
    }
  };
  let localDetail = "", cancellingId = "";
  const stoppingUpload = () => Boolean(state.upload_operation &&
    (state.upload_cancelling || state.upload_operation === cancellingId));
  const activityLabels = {
    preparing:"영상 처리 중", encoding:"영상 인코딩 중", saving:"영상 저장 중", loading:"영상 불러오는 중",
    uploading:"웹 업로드 중", checking:"업로드 기록 확인 중", publishing:"웹 게시 확인 중",
    review:"미리보기 준비 중", cancelling:"취소 중"
  };
  const activityStage = () => {
    const {phase,message} = state.status;
    if (stoppingUpload()) return "cancelling";
    if (state.lut_activity) return state.lut_activity;
    if (state.web_upload.phase === "uploading") return /기록 확인/.test(state.web_upload.reason) ? "checking" : "uploading";
    if (Object.hasOwn(activityLabels,phase)) return phase;
    if (!["working","running","exporting","busy"].includes(phase)) return "";
    if (/인코딩|encoding/i.test(message)) return "encoding";
    if (/저장|saving/i.test(message)) return "saving";
    if (/불러오|loading/i.test(message)) return "loading";
    return "preparing";
  };
  const paintActivity = () => {
    const panel = q("[data-lut-activity]"), stage = activityStage();
    panel.hidden = !stage;
    q("[data-status]").hidden = !!stage;
    if (!stage) return;
    const label = q("[data-activity-label]"), percent = q("[data-activity-percent]"), bar = q("[data-progress]");
    if (panel.getAttribute("data-stage") !== stage) {
      panel.setAttribute("data-stage",stage);
      label.textContent = activityLabels[stage];
      bar.setAttribute("aria-label",label.textContent);
    }
    // Encoding progress measures local frames only. Never carry its 100% into a POST.
    percent.hidden = stage !== "encoding";
    if (percent.hidden) bar.removeAttribute("value");
    else {
      bar.value = state.status.progress;
      const text = Math.round(100 * state.status.progress) + "%";
      if (percent.textContent !== text) percent.textContent = text;
    }
  };
  const paintStatus = (override = "") => {
    const status = q("[data-status]");
    if (!status) return;
    const text = override || localMessage || state.status.message || textFor(state).ready;
    const failed = !override && !localMessage && ["error", "failed"].includes(state.status.phase);
    status.title = failed ? text : !override && localMessage ? localDetail : "";
    status.textContent = failed && state.status.upload_stage ? uploadFailureText(state, state.status.upload_stage, text)
      : failed && !/[가-힣]/.test(text) ? "컬러 처리를 완료하지 못했습니다. 원본 영상과 출력 위치를 확인하세요." : text;
  };
  const say = (message, detail = "") => {
    hostPaintKey = null;
    localMessage = String(message || "");
    localDetail = String(detail || "");
    paintStatus();
  };
  const indicator = q("[data-preview-toggle]");
  const showPlayback = (available, playing) => {
    if (!indicator) return;
    if (indicator.hidden !== !available) indicator.hidden = !available;
    const action = playing ? "pause" : "play";
    if (indicator.getAttribute("data-action") !== action) indicator.setAttribute("data-action",action);
  };
  const updateFrameLabel = () => {
    const fps = state.source.fps || 24, duration = Number.isFinite(video?.duration) ? video.duration : state.source.duration || 0;
    const total = Math.max(1, Math.ceil(duration * fps)), frame = Math.min(total - 1, Math.max(0, Math.round((video?.currentTime || 0) * fps)));
    const seek = q("[data-seek]"); if (seek) { seek.max = String(total - 1); seek.value = String(frame); seek.disabled = !video || video.readyState < 2; }
    const label = q(".cl-transport [data-frame]");
    if (label) label.textContent = `${textFor(state).frame} ${frame + 1} / ${total} · ${Math.round(fps * 1000) / 1000} FPS`;
    if (q("[data-play]")) { q("[data-play]").textContent = video && !video.paused ? textFor(state).pause : textFor(state).play; q("[data-play]").disabled = !video || video.readyState < 2; }
    if (q("[data-step]")) q("[data-step]").disabled = !video || video.readyState < 2;
    if (indicator && !root.hasAttribute?.("data-cut-preview-active")) showPlayback(video?.readyState>=2, video && !video.paused);
  };
  const stopLoop = () => { caf(playbackFrame); playbackFrame = 0; if (videoFrame && video?.cancelVideoFrameCallback) video.cancelVideoFrameCallback(videoFrame); videoFrame = 0; };
  const cancelPreviewSettle = () => { if (previewSettleTimer) win.clearTimeout(previewSettleTimer); previewSettleTimer = 0; };
  const pause = () => { stopLoop(); cancelPreviewSettle(); interactiveUntil = 0; if (video) { video.pause(); updateFrameLabel(); } };
  const cancelPendingCube = () => { pendingCube?.cancel(); pendingCube = null; };
  const installCube = (key, cube) => {
    cancelPendingCube(); renderer.setCube(cube); cubeKey = key;
    cubeCache.delete(key); cubeCache.set(key, cube);
    if (cubeCache.size > 4) cubeCache.delete(cubeCache.keys().next().value);
  };
  // Empty/restored panels need no GL context. Allocate only for a drawable,
  // visible source. Never retry a lost context before the browser restores it.
  let contextLost = false;
  const draw = () => {
    drawFrame = 0;
    if (!canDraw() || contextLost || !video || video.readyState < 2) return;
    try {
      if (!renderer) { renderer = createRenderer(canvas); cubeKey = ""; }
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
    } catch (error) { pause(); say(TEXT.ko.previewError, `${textFor(state).previewError}: ${error.message || error}`); }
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
    if (canDraw() && video?.readyState >= 2 && !drawFrame) drawFrame = raf(draw);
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
    root.removeAttribute("data-hmb-lut-playing");
    for (const cleanup of videoCleanups.splice(0)) cleanup();
    if (video) { video.pause(); video.removeAttribute("src"); video.load(); video = null; }
    renderer?.clear(); updateFrameLabel();
  };
  const loadSource = () => {
    if (editor && state.timeline.length) {
      if (video) clearVideo();
      sourceKey = "";
      return;
    }
    const s = state.source, nextKey = JSON.stringify([state.shot.channel_uuid, state.shot.shot_uuid, s.path || "", s.url || "", s.revision || ""]);
    if (nextKey === sourceKey) return;
    sourceKey = nextKey; clearVideo(); const url = clean(s.url);
    q("[data-empty]").hidden = false; q("[data-empty-caption]").textContent = url ? textFor(state).loading : textFor(state).empty;
    if (!url) return; // Local filesystem paths must be served by the backend's media URL transport.
    const candidate = doc.createElement("video"), token = sourceRevision;
    video = candidate; candidate.preload = "auto"; candidate.muted = true; candidate.playsInline = true; candidate.crossOrigin = "anonymous";
    const current = () => !disposed && token === sourceRevision && candidate === video;
    bind(candidate, "loadeddata", () => { if (!current()) return; q("[data-empty]").hidden = true; localMessage = ""; updateFrameLabel(); queueDraw(); }, undefined, videoCleanups);
    bind(candidate, "loadedmetadata", () => { if (current()) updateFrameLabel(); }, undefined, videoCleanups);
    bind(candidate, "seeked", () => { if (current()) { updateFrameLabel(); queueDraw(); } }, undefined, videoCleanups);
    // The LUT decoder is detached from the DOM and draws into a canvas.
    // Expose its playback state without touching the DOM on every frame.
    bind(candidate, "play", () => { if (current() && !candidate.paused && !candidate.ended) {
      root.setAttribute("data-hmb-lut-playing", "true"); updateFrameLabel(); playLoop();
    } }, undefined, videoCleanups);
    const stopped = () => { if (current()) {
      root.removeAttribute("data-hmb-lut-playing"); stopLoop(); updateFrameLabel(); queueDraw();
    } };
    bind(candidate, "pause", stopped, undefined, videoCleanups);
    bind(candidate, "ended", stopped, undefined, videoCleanups);
    bind(candidate, "error", () => { if (current()) { pause(); q("[data-empty]").hidden = false; q("[data-empty-caption]").textContent = TEXT.ko.sourceError; say(TEXT.ko.sourceError, textFor(state).sourceError); } }, undefined, videoCleanups);
    candidate.src = url; candidate.load();
  };
  // Probing a new take only holds output. Existing clips still own their media.
  const editBusy = () => !!state.upload_operation || state.web_upload.phase === "uploading" || !!state.lut_activity ||
    ["working", "busy", "exporting", "running", "encoding", "cancelling"].includes(state.status.phase) ||
    (state.status.phase === "probing" && !state.gallery.length);
  const outputBusy = () => editBusy() || state.status.phase === "probing";
  const usesTimeline = () => !!editor && q("[data-cut-scope]").value !== "source";
  const emptySelection = () => usesTimeline() && !state.timeline.length;
  const missingSelectedCut = () => editor?.isAuditioning() && q("[data-cut-scope]").value === "clip";
  const cutSelectionHint = () => state.language==="ko" ? "타임라인에서 출력할 컷을 선택하세요." : "Select a cut on the timeline first.";
  const requestCutSelection = () => say(cutSelectionHint());
  const syncCutSelection = () => {
    const original = editor.isAuditioning();
    // The gallery is for preview. Never grade the parked cut behind it.
    for (const el of all(".cl-grade-body,.cl-enable")) el.inert = original && !!state.timeline.length;
    q("[data-cut-copy]").disabled = original || !!latestProps.disabled || editBusy() || !state.timeline.length;
    q('[data-view="boundary"]').disabled = original || state.timeline.length < 2;
  };
  // Local cuts read the verified gallery, even if the Generator preview has gone away.
  const saveIssue = t => {
    if (!state.output.manual_output_enabled) return t.manual;
    if (latestProps.disabled) return "노드 잠금을 해제한 뒤 저장하세요.";
    if (outputBusy()) return activityLabels[activityStage()] || t.pending;
    if (usesTimeline()) {
      if (emptySelection()) return "타임라인에 영상을 추가하세요.";
      if (!editor.hasCuts()) return "타임라인 원본과 프레임 범위를 확인하세요.";
      if (missingSelectedCut()) return cutSelectionHint();
    } else {
      if (!state.source.path) return t.outputSource;
      if (state.source.grade_unavailable) return state.source.grade_unavailable;
    }
    return state.audio_mix.enabled && !state.sound.connected ? t.soundMissing : "";
  };
  const saveFailure = message => {
    const suffix = state.output.codec === "ffv1" ? ".mkv" : ".mov";
    if (/already exists|matches the source/i.test(message)) return "이미 존재하는 파일입니다. 새 파일 이름으로 저장하세요.";
    if (/choose a new .*output|export requires|absolute file path|output directory/i.test(message))
      return "존재하는 폴더에 새 " + suffix + " 파일의 전체 경로를 입력하세요.";
    if (/permission denied|access is denied/i.test(message)) return "저장할 폴더의 쓰기 권한을 확인하세요.";
    return /[가-힣]/.test(message) ? message : "저장하지 못했습니다. 영상과 출력 경로를 확인하세요.";
  };
  const showNotice = (message, phase, detail = "") => {
    const notice = q("[data-upload-reason]");
    if (notice.getAttribute("data-probe") !== phase) notice.setAttribute("data-probe", phase);
    if (notice.textContent !== message) notice.textContent = message;
    notice.title = detail || message;
  };
  // FFV1 is local only and uses the footer for the same save action.
  const syncLocalSave = () => {
    const ffv1 = state.output.codec === "ffv1";
    const local = q("[data-export-local]");
    local.hidden = ffv1;
    const save = ffv1 ? q('[data-action="export"]') : local;
    const t = textFor(state), issue = saveIssue(t);
    save.disabled = !!issue;
    save.title = issue || (ffv1 ? t.outputLocalFormat : t.saveLocal);
    if (state.output.manual_output_enabled) {
      const failed = !state.status.upload_stage && ["error","failed"].includes(state.status.phase);
      const sent = [t.pending, t.commandError, t.transportError, t.pathRequired].includes(localMessage);
      const feedback = issue || (sent ? localMessage : failed ? saveFailure(state.status.message) : "");
      showNotice(feedback, !feedback ? "" : outputBusy() || feedback === t.pending ? "checking" : "error",
        issue || (sent ? localDetail : failed ? state.status.message : ""));
    }
    return !save.disabled;
  };
  const sync = (fromHost = false) => {
    if (disposed) return;
    // Compare only after host ownership, callbacks and pending edits are reconciled.
    // Locks, language and upload destinations can change without a revision bump.
    let nextKey = null;
    if (fromHost && !pendingShot && !pendingEdit && !contextLost &&
        doc.activeElement !== q("[data-output-path]") && root.isConnected !== false &&
        q("[data-preview]") === canvas && q("[data-status]")) {
      // A missing or slow clip can stay in the same state for many host updates.
      // Media events remain live, and a source, error or readiness change repaints.
      // A transport acknowledgement alone changes no pixels. Retain its
      // revision while the upload dialog is reconciling destination updates.
      const visual = pickerDispose ? state : { ...state, revision: 0 };
      try { nextKey = JSON.stringify([!!latestProps.disabled, visual, localMessage, localDetail, video?.readyState, video?.error?.code]); }
      catch { /* Non-JSON host metadata needs a full refresh. */ }
      if (nextKey !== null && nextKey === hostPaintKey) {
        editor?.restoreSelectedGrade(state);
        return;
      }
    }
    hostPaintKey = null;
    audioMixCache.set(cacheKey(), copy(state.audio_mix));
    const shotOptions = hmbColorLUTShotOptions(state), selected = shotOptions.find(option => option.selected);
    const t = textFor(state), accent = HMB_COLOR_LUT_SHOT_PALETTE[selected?.number] || "#64748B", busy = outputBusy();
    root.style.setProperty("--cl-accent", accent); root.style.setProperty("--cl-rgb", accent.slice(1).match(/../g).map((x) => parseInt(x, 16)).join(","));
    if (root.getAttribute("data-language") !== state.language) {
      root.setAttribute("data-language", state.language);
      for (const el of all("[data-text]")) el.textContent = t[el.getAttribute("data-text")] || "";
      for (const el of all("[data-low]")) el.textContent = t.low[Number(el.getAttribute("data-low"))];
      for (const el of all("[data-high]")) el.textContent = t.high[Number(el.getAttribute("data-high"))];
    }
    root.setAttribute("data-shot-number", String(selected?.number || 0));
    root.setAttribute("data-project-id", state.project_id);
    const shot = q("[data-shot-selector]"), options = shotMarkup(state, shotOptions); if (shot.innerHTML !== options) shot.innerHTML = options;
    shot.value = selected?.key || HMB_COLOR_LUT_ONLY_SHOT_VALUE; shot.setAttribute("aria-label", t.shot);
    const published = Boolean(state.web_upload.published_shot && ["idle","complete"].includes(state.status.phase) && !busy);
    shot.title = published ? (state.language === "ko" ? "웹 게시 완료" : "Published to web") : "";
    q("[data-source]").textContent = state.source.name || (state.shot.shot_uuid ? `${state.shot.name}` : t.standalone);
    q("[data-source-revision]").textContent = `${state.source.revision ? `r${state.source.revision} · ` : ""}${state.shot.shot_uuid ? t.bound : t.unbound}`;
    q('[data-action="browse_video"]').hidden = Boolean(state.shot.shot_uuid);
    if (editor) {
      editor.sync(state, editBusy() || !!latestProps.disabled, busy || !!pendingShot);
      if (!tab) setTab("color");
      const btn=q("[data-cut-copy]");
      syncCutSelection();
      btn.textContent = state.language==="ko"?"전체 컷에 색 복사":"Copy color to all";
      q('[data-cut-tab="color"]').textContent=state.language==="ko"?"컬러":"Color";
      q('[data-cut-tab="upload"]').textContent=state.language==="ko"?"업로더":"Uploader";
      const boundary=q('[data-view="boundary"]');
      if(boundary.disabled && mode==="boundary")mode="compare";
    }
    q("[data-audio-enable]").checked = state.audio_mix.enabled; q("[data-audio-enable]").disabled = busy;
    q("[data-audio-details]").hidden = !state.audio_mix.enabled;
    q("[data-original-audio]").value = state.audio_mix.original_audio; q("[data-original-audio]").disabled = busy || !state.audio_mix.enabled;
    q("[data-original-audio]").setAttribute("aria-label", t.originalAudio);
    q("[data-audio-source]").value = state.audio_mix.source; q("[data-audio-source]").disabled = busy || !state.audio_mix.enabled;
    q("[data-audio-source]").setAttribute("aria-label", t.audioSource); const renderedAudioOption = q("[data-audio-source] option[value=rendered]"); if (renderedAudioOption) renderedAudioOption.disabled = !state.shot.shot_uuid;
    q("[data-sound-status]").textContent = state.sound.connected ? t.soundConnected : t.soundMissing;
    syncGradeControls();
    q("[data-manual-output]").checked = state.output.manual_output_enabled;
    const path = q("[data-output-path]"); path.disabled = !state.output.manual_output_enabled; path.placeholder = state.output.manual_output_enabled ? t.customPath : t.autoPath; path.setAttribute("aria-label", t.path); if (doc.activeElement !== path) path.value = state.output.path;
    q("[data-codec]").value = state.output.codec; q("[data-codec]").setAttribute("aria-label", t.codec);
    const exportMode = exportAction(state, Boolean(editor), usesTimeline());
    const exportButton = q('[data-action="export"]'); exportButton.disabled = busy || Boolean(exportMode.reason);
    if (!editor) exportButton.hidden = exportMode.action === "export_upload" && !hasUploadDestination(state);
    exportButton.textContent = exportMode.label;
    exportButton.title = exportMode.title; exportButton.setAttribute("aria-label", exportMode.label); q('[data-action="cancel"]').hidden = !busy || !!state.upload_operation;
    if (editor) {
      const emptyEdit = emptySelection() || (usesTimeline() && !editor.hasCuts());
      const recovery = needsUploadRecovery(state) && state.output.codec !== "ffv1";
      exportButton.disabled = busy || !!latestProps.disabled || (recovery
        ? !state.web_upload.enabled || groupReadOnlyDestination(state) : emptyEdit || Boolean(exportMode.reason));
      exportButton.textContent = recovery ? state.web_upload.phase === "unknown" ? t.uploadCheck : "미리보기 확인 · 복구"
        : exportMode.action === "export" ? t.saveLocal : state.language === "ko" ? "업로드" : "Upload";
      exportButton.setAttribute("aria-label", exportButton.textContent);
      exportButton.title = recovery ? state.web_upload.reason : emptyEdit ? "타임라인의 영상과 프레임 범위를 확인하세요."
        : exportMode.reason || (exportMode.action === "export" ? t.outputLocalFormat : "프로젝트와 샷 선택");
    }
    if (state.output.manual_output_enabled && state.output.codec !== "ffv1") {
      exportButton.disabled = true;
      exportButton.title = t.uploadManualOff;
      dismissPicker();
    }
    syncLocalSave();
    if (state.upload_operation !== cancellingId) cancellingId = "";
    if (state.upload_operation) {
      const stopping = stoppingUpload(), ko = state.language !== "en";
      exportButton.disabled = stopping;
      exportButton.setAttribute("data-upload-cancel", "");
      exportButton.removeAttribute("aria-haspopup");
      exportButton.textContent = ko ? (stopping ? "취소 중" : "취소") : (stopping ? "Cancelling" : "Cancel");
      exportButton.title = ko ? "남은 작업을 중단합니다. 완성된 영상과 접수된 원본은 유지됩니다."
        : "Stop remaining work. Saved files and accepted originals are kept.";
      exportButton.setAttribute("aria-label", exportButton.textContent);
    } else {
      exportButton.removeAttribute("data-upload-cancel");
      exportButton.setAttribute("aria-haspopup", "dialog");
    }
    if (!state.output.manual_output_enabled) {
      const showReceipt = ["unknown","media_retry","complete","uploading","absent"].includes(state.web_upload.phase);
      const probe = uploadProbeReason(state);
      const failure = state.status.upload_stage && !busy && !state.upload_operation
        ? uploadFailureText(state, state.status.upload_stage, state.status.message) : "";
      showNotice(probe || failure || (showReceipt ? state.web_upload.reason : ""), probe ? state.web_upload.phase : failure ? "error" : "");
    }
    paintActivity();
    paintStatus("");
    const result = q("[data-result]"); result.textContent = t.result; result.hidden = !state.result.url; if (state.result.url && /^(https?:|blob:|\/)/i.test(state.result.url)) result.href = state.result.url; else { result.removeAttribute("href"); result.hidden = true; }
    for (const key of ["seek"]) q(`[data-${key}]`).setAttribute("aria-label", t[key]); canvas.setAttribute("aria-label", t.preview);
    syncView();
    loadSource(); if (!video) q("[data-empty-caption]").textContent = t.empty; else if (video.readyState < 2 && !video.error) q("[data-empty-caption]").textContent = t.loading;
    editor?.draw();
    updateFrameLabel(); queueDraw();
    hostPaintKey = nextKey;
    pickerDispose?.updateState(state, !!latestProps.disabled || busy);
  };
  let lastSubmission = null;
  const advanceRevision = (timelineEdit = false) => {
    // Python acknowledges revision N at N+1. A grade, toggle or command
    // following a trim must outrun that echo even if it arrives mid-debounce.
    const key = cacheKey();
    const awaitingAck = lastSubmission?.key === key && lastSubmission.revision === state.revision;
    state.revision += timelineEdit || awaitingAck ? 2 : 1;
    lastSubmission = { key, revision:state.revision };
  };
  const publish = (shotSelection = false, timelineEdit = false) => {
    const settledInteraction = interactiveUntil > 0 || previewSettleTimer;
    cancelPreviewSettle(); interactiveUntil = 0;
    if (renderer?.fallback && settledInteraction) queueDraw();
    if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; }
    if (disposed) return false;
    pendingEdit = false; if (!shotSelection) invalidateUpload();
    advanceRevision(timelineEdit);
    settingsCache.set(cacheKey(), copy(state.settings));
    const token = ++responseRevision, current = () => !disposed && token === responseRevision;
    if (typeof latestProps.onChange !== "function") { if (shotSelection) pendingShot = null; say(TEXT.ko.transportError, textFor(state).transportError); return false; }
    const captured = copy(state);
    const shotRequest = shotSelection ? pendingShot : null;
    try { Promise.resolve(latestProps.onChange(captured)).catch((error) => { if (current()) { if (shotRequest && pendingShot === shotRequest) pendingShot = null; say(TEXT.ko.transportError, `${textFor(state).transportError}: ${error.message || error}`); } }); return true; }
    catch (error) { if (current()) { if (shotRequest && pendingShot === shotRequest) pendingShot = null; say(TEXT.ko.transportError, `${textFor(state).transportError}: ${error.message || error}`); } return false; }
  };
  const invalidateUpload = () => {
    hostPaintKey = null;
    state.web_upload.enabled = false;
    delete state.web_upload.published_shot;
    q("[data-shot-selector]").title = "";
  };
  const scheduleCommit = () => { invalidateUpload(); responseRevision++; pendingEdit = true; if (commitTimer) win.clearTimeout(commitTimer); commitTimer = win.setTimeout(publish, 180); };
  const command = (action, extra = {}) => {
    if (["upload_web", "export_upload"].includes(action) && (state.output.manual_output_enabled || uploadProbeReason(state, true))) return;
    if ((action==="export" || action==="export_upload") && missingSelectedCut()) return requestCutSelection();
    if (action === "export" && (extra.local_only || state.output.codec === "ffv1")) {
      if (!syncLocalSave()) return;
      const path = q("[data-output-path]");
      if (!clean(path.value)) {
        path.focus({preventScroll:true});
        say(textFor(state).pathRequired);
        syncLocalSave();
        return;
      }
      extra = {...extra, local_only:true};
    }
    if (editor && ["export","export_upload","upload_web"].includes(action)) {
      editor.stop();
      extra={...extra, cut_scope:q("[data-cut-scope]").value,cut_index:editor.getIndex()};
    }
    if (action === "export" && !extra.local_only) {
      const mode = exportAction(state);
      if (mode.reason) { say(mode.reason); return; }
      action = mode.action;
    }
    if (action === "upload_web" && (!hasUploadDestination(state) || !state.web_upload.enabled || groupReadOnlyDestination(state))) return;
    const priorUpload = action === "upload_web" ? copy(state.web_upload) : null;
    if (priorUpload) {
      extra = { ...extra, check_only: priorUpload.phase === "unknown", repair_only: priorUpload.phase === "media_retry" };
      state.web_upload.enabled = false;
      state.web_upload.phase = "uploading";
      state.web_upload.reason = extra.check_only || extra.repair_only ? "업로드 기록 확인 중…" : "웹 업로드 중…";
    }
    // The linked episode selection is dialog state, not an authored media edit.
    // Keep the host revision so a rejection or a catalog echo at that revision is still accepted.
    const quiet = action === "cancel" || (action === "select_upload_episode" && !!state.shot.shot_uuid && !!extra.picker_id)
      || ["dismiss_upload_picker", "refresh_upload_projects", "refresh_upload_episodes", "refresh_cut_jobs", "refresh_cut_gallery"].includes(action);
    if (!quiet) {
      if (commitTimer) { win.clearTimeout(commitTimer); commitTimer = 0; }
      pendingEdit = false;
      state.output.path = clean(q("[data-output-path]").value);
    }
    // A command that follows a known host revision must still accept the
    // next host lock/status. Only skip the pending echo if the host is behind.
    if (!quiet) {
      if (state.revision > lastHostRevision) advanceRevision();
      else state.revision++;
    }
    settingsCache.set(cacheKey(), copy(state.settings));
    const captured = copy(state), request = { ...hmbColorLUTCommand(action, captured), ...extra };
    const token = ++responseRevision, current = () => !disposed && token === responseRevision;
    const owner = pickerDispose;
    const failed = error => {
      if (!disposed && action === "cancel" && request.cancel_id && request.cancel_id === cancellingId
          && request.cancel_id === state.upload_operation && !state.upload_cancelling) {
        cancellingId = "";
        sync();
      }
      if (!current()) return;
      if (owner && owner === pickerDispose && (action.startsWith("select_upload_") || action === "refresh_upload_projects")) owner.rejectSelection();
      if (owner && owner === pickerDispose && action === "refresh_cut_jobs") owner.updateCatalog([], "unavailable");
      if (priorUpload && !state.lut_activity && state.web_upload.phase === "uploading") {
        state.web_upload = priorUpload;
        sync();
      }
      say(TEXT.ko.commandError, `${textFor(state).commandError}: ${error?.message || error}`);
      if (extra.local_only) syncLocalSave();
    };
    try {
      let result;
      if (typeof latestProps.onCommand === "function") result = latestProps.onCommand(JSON.stringify(request));
      else if (typeof latestProps.onChange === "function") result = latestProps.onChange({ ...captured, [HMB_COLOR_LUT_COMMAND_FIELD]: request });
      else throw new Error(textFor(state).transportError);
      // A list-only removal can be acknowledged with an idle, empty status.
      if (current() && action !== "dismiss_upload_picker") { if (!quiet && action !== "remove_cut_source") say(textFor(state).pending); sync(); }
      Promise.resolve(result).catch(failed);
    } catch (error) { failed(error); }
  };
  const dismissPicker = () => {
    if (!pickerDispose) return;
    const close = pickerDispose;
    pickerDispose = null;
    close();
    command("dismiss_upload_picker", {picker_id:close.pickerId});
  };
  const submitEdit = () => {
    if (q('[data-action="export"]')?.disabled) return;
    if (state.upload_operation) {
      if (stoppingUpload()) return;
      cancellingId = state.upload_operation;
      return command("cancel", {cancel_id:cancellingId});
    }
    if (state.output.manual_output_enabled && state.output.codec !== "ffv1") return;
    if (!editor || state.output.codec==="ffv1") return command("export");
    if (pickerDispose || latestProps.disabled) return;
    if (needsUploadRecovery(state)) return command("upload_web");
    if (missingSelectedCut()) return requestCutSelection();
    if (pendingEdit && !publish()) return;
    editor.stop(); pause();
    const rows = new Map(state.gallery.map(r=>[r.id,r]));
    const files = selectedCuts().map(c=>rows.get(c.id));
    if(q("[data-cut-scope]").value==="source")files.push({...state.source,shot_name:state.shot.shot_uuid?state.shot.name:""});
    const shots=files.map(row=>({shot_uuid:row?.shot_uuid||"",name:row?.shot_name||row?.name?.match(/e\d{3,}(?:_s\d{3,}c\d{3,}(?:-s\d{3,}c\d{3,})+|s\d{3,}c\d{3,})/i)?.[0]?.toLowerCase()||""}));
    // Only destination commands may change the upload project while the dialog is open.
    // The media, edit and actual shot binding must still be the ones the user reviewed.
    const signature = () => JSON.stringify([shotKey(state),state.shot.shot_uuid && state.project_id,
      state.timeline,state.source.path,state.source.revision,state.settings,state.output,state.audio_mix,
      state.sound,state.shot_catalog.generation,q("[data-cut-scope]").value,editor.getIndex()]);
    const stamp = signature();
    const restoreFocus = () => q('[data-action="export"]')?.focus?.({preventScroll:true});
    // A delayed selection or close must only affect the dialog that issued it.
    const pickerId = win.crypto?.randomUUID?.() || `lut-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const sendPicker = (action, extra) => command(action, {...extra, picker_id:pickerId});
    const manualEdit = !!state.shot.shot_uuid;
    const openRequest = {picker_open:true,cut_scope:q("[data-cut-scope]").value,cut_index:editor.getIndex(),
      ...(manualEdit ? {manual_edit:true} : {})};
    const prepare = () => sendPicker("refresh_upload_projects", openRequest);
    pickerDispose=hmbOpenLutShotPicker({container,state,shots,manualEdit,onRetryOpen:prepare,usesTimeline:usesTimeline(),onCancel:()=>{dismissPicker();restoreFocus();},onDestination:sendPicker,
      onUpload:selection=>{
        // The explicit confirmation hands the prepared context to export_upload.
        pickerDispose=null;
        restoreFocus();
        if (disposed || latestProps.disabled || signature()!==stamp || q('[data-action="export"]').disabled
            || needsUploadRecovery(state) || exportAction(state,false,usesTimeline()).reason) {
          if (!disposed) sendPicker("dismiss_upload_picker");
          say("편집 내용이나 대상이 변경되었습니다. 다시 확인하세요.");return;
        }
        sendPicker("export_upload",{cut_name:selection.name,...selection.destination,
          ...(state.upload_picker_manual ? {manual_edit:true} : {})});
      }});
    pickerDispose.pickerId = pickerId;
    prepare();
    if (!manualEdit) pickerDispose?.loadJobs();
  };
  const switchContext = (mutate) => {
    dismissPicker();editor?.stop();
    if (pendingEdit) publish(); settingsCache.set(cacheKey(), copy(state.settings)); pause();
    const previousKey = shotKey(state);
    mutate();
    const blockedKeys = new Set(pendingShot?.blockedKeys || []);
    blockedKeys.add(previousKey);
    pendingShot = { targetKey: shotKey(state), blockedKeys };
    state.settings = copy(settingsCache.get(cacheKey()) || hmbColorLUTSettings()); state.audio_mix = copy(audioMixCache.get(cacheKey()) || {enabled:false,original_audio:"preserve",source:"current"}); state.source = {}; state.gallery=[];state.timeline=[]; state.result = {}; state.web_upload = { enabled: false, phase: "unavailable", reason: "" }; localMessage = ""; publish(true); sync();
  };
  bind(q("[data-shot-selector]"), "change", (event) => {
    const option = hmbColorLUTShotOptions(state).find((s) => s.key === event.target.value);
    if (!option || option.disabled || option.selected || latestProps.disabled) return;
    switchContext(() => {
      if (state.shot.shot_uuid) state.binding_shot = { channel_uuid: state.shot.channel_uuid, shot_uuid: state.shot.shot_uuid };
      state.shot = option.shot;
    });
  });
  bind(q("[data-enable]"), "change", (event) => { state.settings.enabled = event.target.checked; applyGrade(); publish(); sync(); });
  bind(q("[data-audio-enable]"), "change", (event) => { state.audio_mix.enabled = event.target.checked; publish(); sync(); });
  bind(q("[data-original-audio]"), "change", (event) => { state.audio_mix.original_audio = event.target.value === "mute" ? "mute" : "preserve"; publish(); sync(); });
  bind(q("[data-audio-source]"), "change", (event) => { state.audio_mix.source = event.target.value === "rendered" ? "rendered" : "current"; publish(); sync(); });
  bind(q("[data-export-local]"), "click", () => command("export", {local_only:true}));
  for (const el of all("[data-adjust]")) {
    bind(el, "input", () => { const key = el.getAttribute("data-adjust"); state.settings[key] = hmbColorLUTStrengthFromStep(el.value); el.value = String(sliderStep(state.settings[key])); state.settings.enabled = true; q("[data-enable]").checked = true; el.setAttribute("aria-valuetext", stageLabel(state, key)); q(`[data-value="${key}"]`).textContent = stageLabel(state, key); q("[data-preview-note]").textContent = textFor(state).enabled; applyGrade(); queueDraw(true, false); scheduleCommit(); });
    bind(el, "change", () => { if (pendingEdit) publish(); });
  }
  bind(q("[data-reset]"), "click", () => { state.settings = hmbColorLUTSettings(); applyGrade(); publish(); sync(); });
  bind(q("[data-manual-output]"), "change", (event) => { state.output.manual_output_enabled = event.target.checked; publish(); sync(); });
  bind(q("[data-output-path]"), "change", (event) => { state.output.path = clean(event.target.value); publish(); });
  bind(q("[data-codec]"), "change", (event) => { state.output.codec = event.target.value; publish(); sync(); });
  for (const button of all("[data-action]")) bind(button, "click", () => button.getAttribute("data-action")==="export" ? submitEdit() : command(button.getAttribute("data-action")));
  for (const button of all("[data-cut-tab]")) bind(button,"click",()=>setTab(button.getAttribute("data-cut-tab")));
  bind(q("[data-cut-scope]"),"change",()=>sync());
  bind(q("[data-cut-copy]"),"click",()=>editor?.copyGrade());
  for (const button of all("[data-view]")) bind(button, "click", () => {
    const next = button.getAttribute("data-view");
    if (button.disabled || next === mode || (next === "boundary" && state.timeline.length < 2)) return;
    mode = next;
    syncView();
    editor?.draw();
    queueDraw();
  });
  const handle = q("[data-wipe-handle]");
  let wipePointer = null;
  const setWipe = (position) => { wipe = clamp(position); q(".cl-seam").style.left = `${wipe * 100}%`; handle.setAttribute("aria-valuenow", String(Math.round(wipe * 100))); editor?.draw();queueDraw(true); };
  const dragWipe = (event) => { const box = q(".cl-screen").getBoundingClientRect(); if (box.width) setWipe((event.clientX - box.left) / box.width); event.preventDefault(); event.stopPropagation(); };
  bind(handle, "pointerdown", (event) => { if (event.button !== 0) return; wipePointer = event.pointerId; handle.setPointerCapture?.(wipePointer); dragWipe(event); });
  bind(handle, "pointermove", (event) => { if (event.pointerId === wipePointer) dragWipe(event); });
  const endWipe = (event) => { if (event.pointerId !== wipePointer) return; const id = wipePointer; wipePointer = null; if (handle.hasPointerCapture?.(id)) handle.releasePointerCapture(id); event.stopPropagation(); };
  bind(handle, "pointerup", endWipe); bind(handle, "pointercancel", endWipe); bind(handle, "lostpointercapture", endWipe);
  bind(handle, "keydown", (event) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) { event.preventDefault(); event.stopPropagation(); setWipe(event.key === "Home" ? 0 : event.key === "End" ? 1 : wipe + (event.key === "ArrowRight" ? .01 : -.01)); } });
  const seekTo = (frame) => { if (!video || video.readyState < 2) return; pause(); const fps = state.source.fps || 24, duration = Number.isFinite(video.duration) ? video.duration : state.source.duration; lastSeek = clamp(frame / fps, 0, Math.max(0, duration - 1 / fps)); video.currentTime = lastSeek; updateFrameLabel(); queueDraw(true); };
  bind(q("[data-seek]"), "input", (event) => seekTo(finite(event.target.value)));
  const stepSource = dir => {
    const fps = state.source.fps || 24;
    const at = video?.ended ? Math.max(0, video.duration - 1 / fps) : (video?.currentTime ?? lastSeek);
    seekTo(Math.floor(at * fps + .001) + dir);
  };
  bind(q("[data-step]"), "click", () => stepSource(1));
  bind(q("[data-play]"), "click", () => {
    if (!video) return;
    if (!video.paused) {pause();return;}
    if (video.ended) video.currentTime=0;
    const owned=video, token=sourceRevision;
    const started=video.play();
    updateFrameLabel();
    Promise.resolve(started).then(()=>{
      if (disposed || owned!==video || token!==sourceRevision) {owned.pause();return;}
      updateFrameLabel();playLoop();
    }).catch(error=>{
      if (disposed || owned!==video || token!==sourceRevision) return;
      updateFrameLabel();
      if (error?.name!=="AbortError") say(error.message || error);
    });
  });
  // Focus belongs to this monitor only. Keep the wipe and seek controls' own keys.
  const monitor = q(".cl-screen");
  monitor.tabIndex = 0;
  monitor.setAttribute("role", "group");
  monitor.setAttribute("aria-label", canvas.getAttribute("aria-label"));
  monitor.setAttribute("aria-keyshortcuts", "Space ArrowLeft ArrowRight");
  const videoSurface = event => event.button===0 && !event.target.closest("button,input,select,textarea,a,[contenteditable],.cl-seek,.cl-seam");
  let press = null;
  bind(monitor,"focus",()=>editor?.clearTrim());
  bind(monitor, "pointerdown", event => {
    press = null;
    if (!videoSurface(event)) return;
    press = [event.clientX,event.clientY];
    editor?.clearTrim();
    monitor.focus({preventScroll:true});
    event.stopPropagation();
  });
  bind(monitor,"pointercancel",()=>{press=null;});
  bind(monitor,"click",event=>{
    const start=press;press=null;
    if (!start || event.defaultPrevented || !videoSurface(event) || wipePointer!==null ||
        Math.hypot(event.clientX-start[0],event.clientY-start[1])>5 || indicator?.hidden) return;
    event.stopPropagation();
    q(root.hasAttribute("data-cut-preview-active")?"[data-cut-play]":"[data-play]")?.click();
  });
  bind(monitor, "keydown", event => {
    if (event.target !== monitor || doc.activeElement !== monitor || event.defaultPrevented ||
        event.ctrlKey || event.altKey || event.metaKey || event.isComposing || wipePointer !== null) return;
    const toggle = event.key === " " || event.code === "Space";
    const dir = (event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0)*(event.shiftKey?5:1);
    const cut = root.hasAttribute("data-cut-preview-active");
    const jump = cut && !event.shiftKey && ["ArrowUp","ArrowDown","Home","End"].includes(event.key);
    if ((!toggle && !dir && !jump) || (toggle && event.shiftKey)) return;
    event.preventDefault();
    event.stopPropagation();
    if (toggle && event.repeat) return;
    if(jump) editor.jump(event.key);
    else if (cut) {
      if (toggle) q("[data-cut-play]").click();
      else editor.stepPreview(dir);
    } else if (toggle) q("[data-play]").click();
    else if (video) stepSource(dir);
  });
  bind(doc, "visibilitychange", () => {
    if (doc.hidden) { editor?.stop(); pause(); caf(drawFrame); drawFrame = 0; cancelPendingCube(); }
    else { editor?.draw(); queueDraw(); }
  });
  bind(container, "pointerdown", (event) => { if (!nativeHeaderTarget(event.target) && event.target?.closest?.("button,input,select,a")) event.stopPropagation?.(); });
  bind(container, "keydown", (event) => { if (!nativeHeaderTarget(event.target) && (["Backspace", "Delete"].includes(event.key) || event.target?.closest?.("button,input,select"))) event.stopPropagation?.(); });
  bind(canvas, "webglcontextlost", (event) => { event.preventDefault(); contextLost = true; pause(); cancelPendingCube(); renderer?.dispose(); renderer = null; say(TEXT.ko.previewError, textFor(state).previewError); });
  bind(canvas, "webglcontextrestored", () => { contextLost = false; cubeKey = ""; queueDraw(); });
  let observer = null;
  if (typeof win.IntersectionObserver === "function") {
    observer = new win.IntersectionObserver(entries => {
      // This observer has one target. During a fast pan only its final
      // transition matters, including when the initial state is unchanged.
      if (disposed || !entries.length) return;
      const next = entries[entries.length - 1].isIntersecting;
      if (visible === next) return;
      visible = next;
      if (!visible) { pause(); caf(drawFrame); drawFrame = 0; cancelPendingCube(); }
      else { editor?.draw(); queueDraw(); }
    });
    observer.observe(container);
  }
  const controller = {
    update(nextProps = {}) {
      if (disposed) return;
      latestProps = nextProps; const incoming = hmbColorLUTState(nextProps), sameShot = incoming.shot.channel_uuid === state.shot.channel_uuid && incoming.shot.shot_uuid === state.shot.shot_uuid;
      let incomingJobs;
      if (sameShot && pickerDispose && incoming.revision >= state.revision) {
        let payload = nextProps.value ?? nextProps.parameterValue ?? nextProps.defaultValue ?? nextProps;
        if (typeof payload === "string") { try { payload = JSON.parse(payload); } catch { payload = null; } }
        if (payload?.cgt_shots_picker_id && payload.cgt_shots_picker_id !== pickerDispose.pickerId) return;
        // Griptape can echo its saved parameter after a picker-only publication at
        // the same revision. Missing transient fields do not revoke that mode.
        if (state.upload_picker_manual && incoming.project_id === state.project_id) {
          incoming.upload_picker_manual = true;
          if (incoming.revision === state.revision) {
            for (const key of ["upload_bound_project_id","manual_project","manual_episode","upload_episodes","upload_episodes_status",
                "upload_projects","upload_group","upload_group_status"]) {
              if (!Object.hasOwn(payload || {}, key)) incoming[key] = state[key];
            }
          }
        }
        if (Array.isArray(payload?.cgt_shots) || payload?.cgt_shots_status) incomingJobs = payload;
      }
      const previousResponseState = responseStateKey();
      // Other LUT bindings are live even when an older settings revision is in flight.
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
      if (state.status.message || state.status.phase !== "idle"
          || (state === incoming && localMessage === textFor(state).pending)) localMessage = "";
      sync(true);
      if (incomingJobs && state === incoming) pickerDispose?.updateCatalog(incomingJobs.cgt_shots || [],
        incomingJobs.cgt_shots_status, incomingJobs.cgt_episodes, incomingJobs.cgt_shots_reason);
    },
    cleanup() {
      if (disposed) return;
      announceNativeHeader("retire");
      dismissPicker();editor?.cleanup();editor=null;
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
  if (root?.querySelector?.("[data-cut-gallery]") && typeof hmbMountCutEditor === "function") {
    editor=hmbMountCutEditor(root,{
      getState:()=>state,browse:()=>command("browse_video",{gallery:true}),
      refresh:()=>{if(!pendingEdit || publish())command("refresh_cut_gallery");},say,
      removeSource:id=>{
        const allowed=()=>!disposed && !pendingShot && !latestProps.disabled && !outputBusy() && !pickerDispose &&
          state.gallery.some(row=>row.id===id && row.removable && !row.timeline_only) && !state.timeline.some(c=>c.id===id);
        const key=cacheKey();
        if(!allowed() || (pendingEdit && !publish()))return;
        // A synchronous onChange can replace the current shot or lock the LUT.
        if(key!==cacheKey() || !allowed())return;
        say("");
        command("remove_cut_source",{source_id:id});
      },
      getView:()=>({mode,wipe}),pauseSource:pause,canDraw,showPlayback,
      onSelection:()=>{
        syncCutSelection();
        if (state.output.manual_output_enabled && q("[data-cut-scope]").value === "clip") syncLocalSave();
      },
      onGrade:g=>{
        state.settings=hmbColorLUTSettings(g);
        syncGradeControls();
      },
      change: timeline=>{if(!disposed){state.timeline=copy(timeline);publish(false,true);sync()}}
    });
  }
  container.__hmbColorLUTController = controller; sync(true); announceNativeHeader("ready"); return controller;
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
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "lut", allowControl: target => Boolean(target?.closest?.("[data-play],[data-step],[data-seek],[data-view],[data-wipe-handle],[data-action='cancel'],[data-upload-cancel],[data-hmb-native-identity],[data-hmb-native-actions]")) });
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
  return attachHmbPanel(HMBColorLUTLibraryWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBColorLUTLibraryWidget(container, props) {
  // Stock owns the fixed height of its hidden ruler and footer handles.
  // Only the live row should start a preview or claim the header portals.
  const copy = container?.matches?.(".widget-container") && !container.closest?.("[data-stack-row]")
    && container.closest?.('[data-parameter-name="HMB_COLOR_LUT_UI_STATE"]')
      ?.closest?.(".react-flow__node .absolute.pointer-events-none");
  if (copy && ((copy.matches(".left-0.right-0") && copy.style.visibility === "hidden")
      || copy.matches('.opacity-0[data-handle-param="HMB_COLOR_LUT_UI_STATE"]'))) {
    return { update() {}, cleanup() {} };
  }
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}

export function hmbOpenLutShotPicker({container, state, shots = [], manualEdit = false, usesTimeline = false, onUpload, onCancel, onDestination, onRetryOpen}) {
  const doc = container.ownerDocument, dialog = doc.createElement("dialog");
  const t = (ko, en) => state.language === "en" ? en : ko;
  const find = selector => dialog.querySelector(selector);
  const setText = (el, value) => { if (el.textContent !== value) el.textContent = value; };
  const node = (tag, text = "") => {
    const el = doc.createElement(tag);
    el.textContent = text;
    return el;
  };
  const option = (select, text, value) => {
    const el = node("option", text);
    el.value = value;
    select.append(el);
  };
  const button = (label, click) => {
    const el = node("button", label);
    el.type = "button";
    el.addEventListener("click", click);
    return el;
  };

  // Names are a local draft. The host confirms manual upload destinations separately.
  const canonical = value => String(value ?? "").trim()
    .replace(/^(e\d{3,})\/(\1_?s\d{3,}c\d{3,}(?:-s\d{3,}c\d{3,})*__)$/i, "$2")
    .replace(/^(e\d{3,}s\d{3,}c\d{3,})_*$/i, (_, code) => code.toLowerCase() + "__");
  // Match _cut_name's final stem constraints before dismissing the dialog.
  const valid = name => name.length > 0 && [...name].length <= 120 && !name.endsWith(".")
    && !/^(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?$/i.test(name)
    && !/[\\/:?*"<>|#\p{C}]|[^\S ]| {2}/u.test(name)
    && !/\b(authorization|api[_ -]?key|access[_ -]?token|bearer|password|secret|session[_ -]?token)\b\s*[:=]?\s*\S+/i.test(name);
  const number = n => String(n).padStart(2, "0");
  const catalog = state.shot_catalog?.shots || [], choices = new Map(), rows = [];
  const episodeOf = name => /^e(?!000)\d{3}(?!\d)/i.exec(name)?.[0].toLowerCase() || "";
  // Unpack only the grouped codes produced by groupName. Custom names stay intact.
  const shotNames = value => {
    const name = canonical(value);
    const group = /^(e\d{3,})_(s\d{3,}c\d{3,}(?:-s\d{3,}c\d{3,})+)_*$/i.exec(name);
    return group ? group[2].split("-").map(code => canonical(group[1] + code)) : [name];
  };
  const nameKeys = value => shotNames(value).map(name => name.toLowerCase());
  // A name is reusable after a rename. The source UUID is never a destination lock.
  const selected = shot => rows.some(r => nameKeys(r.name).includes(shot.name.toLowerCase()));
  function remember(shot) {
    const uuid = clean(shot.shot_uuid, 128);
    const source = uuid && catalog.find(c => c.shot_uuid === uuid);
    const names = shotNames(source?.name || shot.name);
    if (!names[0] || (!uuid && names[0].toLowerCase() === "only")) return [];
    return names.map((name, index) => {
      const key = name.toLowerCase();
      const item = choices.get(key) || {name, shot_uuid:"", episode:episodeOf(name)};
      if (uuid && index === 0 && !item.shot_uuid) {
        item.shot_uuid = uuid;
        item.number = source?.number;
      }
      if (shot.artist) item.artist = clean(shot.artist, 256);
      if (shot.status) item.status = clean(shot.status, 256);
      if (!item.episode) item.episode = clean(shot.episode, 256).toLowerCase();
      choices.set(key, item);
      return item;
    });
  }
  const active = new Set(shots.flatMap(remember));
  catalog.forEach(remember);
  const localChoices = new Map(choices);
  let jobs = [], jobEpisodes = [], assignedOnly = false, page = 0;
  const add = (item, parent = null) => {
    if (!item || rows.length >= 5 || selected(item)) return false;
    const free = n => !rows.some(row => row.slot === n);
    const slot = item.number && free(item.number) ? item.number : [1, 2, 3, 4, 5].find(free);
    rows.push({name: item.name, shot_uuid: item.shot_uuid, slot, parent});
    return true;
  };
  for (const shot of active) add(shot, rows[0]);
  const children = owner => rows.filter(r => r.parent === owner);
  const roots = () => rows.filter(r => !r.parent);
  const groupName = owner => {
    const names = [owner, ...children(owner)].map(r => canonical(r.name));
    const parts = names.map(name => /^(e\d{3,})(s\d{3,}c\d{3,})__$/.exec(name));
    return parts.length > 1 && parts.every(p => p && p[1] === parts[0][1])
      ? parts[0][1] + "_" + parts.map(p => p[2]).join("-") + "__" : names.join("+");
  };

  const title = t("CGT 샷 선택 · 묶음 구성", "CGT shot selection · Grouping");
  dialog.className = "hmb-lut-picker nodrag nowheel nopan";
  dialog.setAttribute("aria-label", title);
  dialog.innerHTML = `<style>
    dialog.hmb-lut-picker{position:fixed;inset:0;margin:auto;padding:0;width:min(1000px,96vw);height:min(682px,94vh);max-width:none;max-height:none;overflow:hidden;background:#0b1020;border:1px solid #9f4a79;border-radius:12px;box-shadow:0 16px 80px #000a;color:#e6edf7;color-scheme:dark;font:12px/1.5 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif}
    .hmb-lut-picker[open]{display:flex;flex-direction:column}
    .hmb-lut-picker::backdrop{background:#050814b8}
    .hmb-lut-picker,.hmb-lut-picker *{box-sizing:border-box;min-width:0}
    .hmb-lut-picker :is(button,select,input){font:inherit;color:inherit;background:#090e1a;border:1px solid #40506a;border-radius:6px;min-height:32px;padding:6px 8px}
    .hmb-lut-picker :is(button,select,summary){cursor:pointer}
    .hmb-lut-picker button{white-space:nowrap}
    .hmb-lut-picker :disabled{opacity:.45;cursor:default}
    .hmb-lut-picker :focus-visible{outline:2px solid #f472b6;outline-offset:1px}
    .hmb-lut-picker :is(header,footer){display:flex;align-items:center;gap:9px;background:linear-gradient(105deg,#402039,#101626 70%);padding:12px 16px}
    .hmb-lut-picker header{justify-content:space-between;font-size:15px}
    .hmb-lut-picker [role=status]{flex:1;color:#fda4af;max-height:36px;overflow:auto}
    .hmb-lut-picker[data-linked-project] footer{flex:none;height:64px}
    .hmb-lut-picker[data-linked-project] .heading{flex:none;height:28px;white-space:nowrap}
    .hmb-lut-picker[data-linked-project] .heading :is(b,small){overflow:hidden;text-overflow:ellipsis}
    .hmb-lut-picker[data-linked-project] .filters{flex:none}
    .hmb-lut-picker [data-fixed-project]{line-height:32px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .hmb-lut-picker[data-linked-project] .selection{min-height:0;overflow:auto}
    .hmb-lut-picker[data-linked-project] .catalog{scrollbar-gutter:stable}
    .hmb-lut-picker[data-linked-project] table{table-layout:fixed}
    .hmb-lut-picker[data-linked-project] th:first-child{width:40%}
    .hmb-lut-picker[data-linked-project] th:last-child{width:82px}
    @media(max-width:470px){.hmb-lut-picker[data-linked-project] footer{height:104px}}
    .hmb-lut-picker [role=status][data-probe=checking]{color:#93c5fd}
    .hmb-lut-picker [role=status][data-probe=delayed]{color:#fcd34d}
    .hmb-lut-picker [data-upload]{background:#88305f;border-color:#f472b6}
    .hmb-lut-picker .picker-body{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:14px;flex:1;min-height:0;padding:14px 16px;overflow:auto;overscroll-behavior:contain}
    .hmb-lut-picker section{background:#0e1525;border:1px solid #354058;border-radius:8px;padding:12px;display:flex;flex-direction:column;gap:9px;min-height:516px}
    .hmb-lut-picker .heading{display:flex;align-items:center;gap:8px}
    .hmb-lut-picker .heading b{font-size:13px;margin-right:auto}
    .hmb-lut-picker .heading small{color:#bdcce2;font-size:11px}
    .hmb-lut-picker .heading button{min-height:26px;padding:3px 6px}
    .hmb-lut-picker .filters,.hmb-lut-picker .manual{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:6px}
    .hmb-lut-picker .filters label{display:grid;gap:4px}
    .hmb-lut-picker [hidden]{display:none!important}
    .hmb-lut-picker .filters{grid-template-columns:minmax(0,1fr) minmax(110px,.65fr)}
    .hmb-lut-picker .filters.private label{grid-column:1/-1}
    .hmb-lut-picker .filters select,.hmb-lut-picker [data-group-select]{width:100%;text-overflow:ellipsis}
    .hmb-lut-picker [data-group-choice]{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:8px}
    .hmb-lut-picker .catalog{overflow:auto;overscroll-behavior:contain;flex:1 1 0;min-height:0}
    .hmb-lut-picker .pages:not([hidden]){display:flex;align-items:center;justify-content:center;gap:12px}
    .hmb-lut-picker table{border-collapse:collapse;text-align:left;width:100%}
    .hmb-lut-picker :is(th,td){padding:6px 4px;overflow-wrap:anywhere}
    .hmb-lut-picker th{position:sticky;top:0;background:#0e1525;border-bottom:1px solid #354058}
    .hmb-lut-picker td:last-child{text-align:right}
    .hmb-lut-picker .preview{display:flex;align-items:center;gap:8px;flex:none;padding:7px 9px;background:#0b1020;border:1px solid #354058;border-radius:7px}
    .hmb-lut-picker .preview b{flex:none}
    .hmb-lut-picker output{height:38px;line-height:19px;overflow:auto;overflow-wrap:anywhere;color:#bdcce2}
    .hmb-lut-picker .selection{display:grid;gap:5px;align-content:start;flex:1}
    .hmb-lut-picker article{display:grid;align-items:center;grid-template-columns:60px 22% 1fr auto;gap:5px;min-height:51px;padding:4px;border:1px solid var(--slot);border-radius:7px;background:linear-gradient(100deg,color-mix(in srgb,var(--slot) 18%,#0b1020),#0b1020 90%)}
    .hmb-lut-picker article :is(button,input,select){padding:4px;height:41px}
    .hmb-lut-picker article input{font-size:16px;font-weight:600;width:100%}
    .hmb-lut-picker article b{color:var(--slot);white-space:nowrap}
    .hmb-lut-picker summary{padding:1px 5px;margin:0 0 4px 6px;background:#141d30;border-radius:5px}
    .hmb-lut-picker article+article{margin-top:5px}
    .hmb-lut-picker .manual{grid-template-columns:1fr 1fr auto;border-top:1px solid #354058;padding-top:8px}
    .hmb-lut-picker .manual b{grid-column:1/-1}
    @media(max-width:900px){.hmb-lut-picker .picker-body{grid-template-columns:minmax(0,1fr);gap:7px;padding:7px}.hmb-lut-picker section:first-child{min-height:215px;max-height:290px}}
    @media(max-width:470px){.hmb-lut-picker article{grid-template-columns:auto 1fr auto}.hmb-lut-picker article input{grid-row:2;grid-column:1/-1}.hmb-lut-picker section:last-child{min-height:fit-content}.hmb-lut-picker .manual{grid-template-columns:1fr auto}.hmb-lut-picker .manual input{grid-column:1/-1}.hmb-lut-picker footer{flex-wrap:wrap}.hmb-lut-picker [role=status]{order:3;flex-basis:100%}}
  </style>
  <header><b>${title}</b><button type="button" data-dismiss aria-label="${t("닫기", "Close")}">×</button></header>
  <div class="picker-body">
    <section><div class="heading"><b data-list-title></b><small data-jobs-status aria-live="polite"></small>
      <button type="button" data-jobs-refresh>${t("CGT 새로고침", "Refresh CGT")}</button></div>
      <label data-group-choice hidden>${t("그룹", "Group")}<select data-group-select></select></label>
      <div class="filters">
        <label>${t("프로젝트", "Project")}<select data-project></select><span data-fixed-project hidden></span></label>
        <label>${t("에피소드", "Episode")}<select data-episode></select></label>
      </div>
      <div class="catalog"><table><thead></thead><tbody></tbody></table></div>
      <div class="pages" hidden><button type="button">${t("이전", "Previous")}</button><span></span><button type="button">${t("다음", "Next")}</button></div>
    </section>
    <section><div class="heading"><b data-count></b><button type="button" data-clear>${t("전체 해제", "Clear all")}</button></div>
      <div class="preview"><b>${t("예상 네이밍", "Filename")}</b><output aria-live="polite"></output></div>
      <div class="selection"></div>
      <div class="manual"><b>${t("수동 샷 추가", "Add manually")}</b>
        <input type="text" placeholder="${t("정식 샷 코드 또는 수동 이름", "Shot code or name")}" aria-label="${t("샷 이름", "Shot name")}">
        <select aria-label="${t("연결할 슬롯", "Slot")}"></select><button type="button"></button>
      </div>
    </section>
  </div>
  <footer><b></b><span role="status"></span><button type="button" data-retry-destination hidden>${t("다시 확인", "Retry")}</button><button type="button" data-dismiss>${t("취소", "Cancel")}</button><button type="button" data-upload>${t("업로드", "Upload")}</button></footer>`;

  const project = find("[data-project]"), episode = find("[data-episode]"), group = find("[data-group-select]");
  const manual = find(".manual input"), target = find(".manual select");
  const send = find("[data-upload]"), apply = find(".manual button"), feedback = find("[role=status]");
  const linked = !!state.shot.shot_uuid;
  // Freeze the linked layout before the first paint. The host confirms the
  // delivery protocol separately, so legacy hosts can still use bound naming.
  const fixedProject = linked && manualEdit && !!state.project_id;
  // ImageAsset's hmbp2 routing identity stays on the edited source. The
  // destination ID belongs to the server and can arrive after the dialog opens.
  const linkedProjectId = () => {
    const id = state.upload_bound_project_id || (state.upload_picker_manual && state.manual_project.id) || state.project_id;
    return /^hmbp2:/i.test(id) ? "" : id;
  };
  if (fixedProject) {
    dialog.setAttribute("data-linked-project", "");
    const label = find("[data-fixed-project]");
    label.textContent = label.title = state.project_display_name || state.project.name || linkedProjectId();
    label.hidden = false;
    option(project, label.textContent, linkedProjectId());
    project.hidden = project.disabled = group.disabled = true;
  }
  const bound = !fixedProject && !manualDestination(state);
  const awaitingHost = () => fixedProject && !state.upload_picker_manual;
  let episodeOptions = "", queuedEpisode = null;
  const projectId = () => fixedProject ? linkedProjectId() : bound ? state.project_id : state.manual_project.id || "";
  let privateCopy = false, pending = null, locked = false, lastFilters = "", selectionError = "";
  const personal = () => fixedProject ? projectId() === "my-box" : privateCopy || privateDestination(state);
  const key = () => fixedProject ? state.project_id : (personal() ? "my-box" : JSON.stringify([bound ? "bound" : state.upload_group.id, projectId()]));
  // The bound picker_open command also starts CGT. Keep "All" across host updates.
  let lastLookup = linked ? key() : "", boundEpisode = episodeOf(state.shot.name);
  const reload = find("[data-jobs-refresh]"), clear = find("[data-clear]");
  const retry = find("[data-retry-destination]");
  // A delivered command is not an acknowledgement. Only a host echo can
  // verify the target. This one-shot timeout never initiates another read.
  let ackTimer = 0, failedRequest = null;
  const stopWait = () => {
    if (ackTimer) doc.defaultView.clearTimeout(ackTimer);
    ackTimer = 0;
  };
  const waitForReply = () => {
    stopWait();
    ackTimer = doc.defaultView.setTimeout(() => dispose.rejectSelection(true), 5000);
  };
  const missingCatalog = () => fixedProject && !personal() && !awaitingHost()
    && (!projectId() || state.manual_project.id !== projectId() || !state.upload_projects.some(row => row.id === projectId()
      && row.name === state.manual_project.name) || !state.upload_episodes.length);
  const valueFor = field => ({group_id:state.upload_group.id, project_id:projectId(), episode:state.manual_episode})[field];
  const loadJobs = (manual = false) => {
    if (disposed || locked || (pending && pending.field !== "episode") || personal() || (!fixedProject && !projectId())
        || awaitingHost() || (!manual && (fixedProject || lastLookup === key()))) return;
    lastLookup = key();
    setText(find("[data-jobs-status]"), t("CGT 조회 중…", "Checking CGT…"));
    onDestination?.("refresh_cut_jobs", manual && fixedProject ? {manual_refresh:true} : {});
  };
  function request(action, field, value, extra = {}) {
    if (pending || disposed || locked || (!failedRequest && value === valueFor(field))) return;
    failedRequest = null;
    selectionError = "";
    retry.hidden = true;
    pending = {action,field,value,extra};
    waitForReply();
    // Wait for the host before enabling confirmation for a new destination.
    send.disabled = project.disabled = group.disabled = true;
    episode.disabled = !fixedProject;
    feedback.textContent = t("업로드 대상 확인 중…", "Checking destination…");
    onDestination(action, {...extra,[field]:value});
  }
  function updateFilters() {
    if (fixedProject) {
      const label = find("[data-fixed-project]");
      const title = state.project_display_name || state.project.name || projectId();
      if (title && title !== label.textContent) {
        setText(label, title);
        label.title = title;
        project.options[0].text = title;
      }
      if (project.options[0].value !== projectId()) project.options[0].value = projectId();
    } else {
      const showGroups = groupSelectable(state);
      find("[data-group-choice]").hidden = !showGroups;
      group.innerHTML = groupOptions(state);
      group.value = state.upload_group.id;
      group.disabled = locked || !!pending || !showGroups;
      project.innerHTML = projectOptions(state);
      project.value = privateCopy ? "my-box" : projectId();
      project.disabled = locked || !!pending || (bound && project.options.length < 2);
    }
    find(".filters").classList.toggle("private", personal());
    episode.parentElement.hidden = personal();
    episode.disabled = locked || !!awaitingHost() || !!missingCatalog() || (!fixedProject && !!pending) || personal() || !projectId();
    reload.hidden = personal() || (!fixedProject && !projectId());
    reload.disabled = locked || (!!pending && pending.field !== "episode") || !!awaitingHost();
    if (pending) ({group_id:group,project_id:project,episode})[pending.field].value = queuedEpisode ?? pending.value;
  }
  function updateEpisodes() {
    const before = bound ? boundEpisode : state.manual_episode;
    // Only the broker's writable project list can authorize an episode.
    // CGT assignments, edited clips and old filenames provide shot names only.
    const episodes = new Set(awaitingHost() || missingCatalog() ? [] : state.upload_episodes);
    if (bound) {
      for (const code of jobEpisodes) episodes.add(code);
      for (const item of choices.values()) if (item.episode) episodes.add(item.episode);
    }
    const status = state.upload_episodes_status;
    const partial = status === "partial" || status === "unavailable";
    const placeholder = fixedProject ? awaitingHost() || (missingCatalog() && !partial && status !== "complete" && !failedRequest)
      ? t("목록 확인 중…", "Loading…") : missingCatalog() ? t("목록 확인 필요", "Check episodes") : t("에피소드 선택", "Select episode") : bound ? t("전체", "All") : status === "loading" ? t("목록 확인 중…", "Loading…")
      : partial && !episodes.size ? t("다시 조회", "Retry") : t("에피소드 선택", "Select episode");
    if (!fixedProject && before && (bound || status !== "complete")) episodes.add(before);
    const codes = personal() ? [] : [...episodes].sort();
    const optionsKey = JSON.stringify([placeholder, codes]);
    if (optionsKey !== episodeOptions) {
      episodeOptions = optionsKey;
      episode.replaceChildren();
      option(episode, placeholder, "");
      for (const code of codes) option(episode, code, code);
    }
    const candidate = pending || failedRequest;
    const desired = queuedEpisode ?? (candidate?.field === "episode" ? candidate.value : before);
    const selectedCode = codes.includes(desired) ? desired : "";
    if (episode.value !== selectedCode) episode.value = selectedCode;
    episode.title = partial ? (bound || fixedProject) ? t("CGT 새로고침으로 목록 갱신", "Refresh CGT to retry") : t("다시 열어 목록 갱신", "Reopen to refresh") : "";
  }
  function destinationError() {
    if (locked) return t("작업 중에는 업로드할 수 없습니다.", "Busy");
    if (pending) return t("업로드 대상 확인 중…", "Checking destination…");
    if (needsUploadRecovery(state)) return state.web_upload.phase === "unknown"
      ? t("이전 업로드 기록이 있습니다. 창을 닫고 ‘업로드 상태 확인’을 누르세요.", "Close this dialog and check the previous upload status.")
      : t("기존 업로드의 미리보기를 확인해야 합니다. 창을 닫고 ‘미리보기 확인 · 복구’를 누르세요.", "Close this dialog and check the previous upload preview.");
    if (selectionError) return selectionError;
    if (missingCatalog()) return ["unavailable","partial","complete"].includes(state.upload_episodes_status)
      ? t("업로드 가능한 에피소드가 없습니다. CGT 새로고침을 누르세요.", "No writable episodes. Refresh CGT to retry.")
      : t("프로젝트의 업로드 가능 에피소드를 확인 중입니다.", "Checking writable project episodes…");
    if (privateCopy && !state.upload_projects.some(item => item.id === "my-box")) return t("마이박스 권한을 확인하세요.", "Check My Box access.");
    const reason = exportAction(state, false, usesTimeline).reason;
    if (reason) return reason;
    if (awaitingHost()) return t("업로드 대상 확인 중…", "Checking destination…");
    if (!personal()) {
      if (!bound && (!episode.value || episode.value !== state.manual_episode)) return t("에피소드를 다시 선택하세요.", "Select an episode.");
      const codes = new Set(rows.flatMap(row => Array.from(row.name.matchAll(/e[0-9]{3}(?![0-9])/ig), m => m[0].toLowerCase())));
      if (episode.value) codes.add(episode.value);
      if (codes.size > 1 || codes.has("e000")) {
        return t("샷 이름과 선택한 에피소드가 다릅니다.", "The shot and episode do not match.");
      }
    }
    return "";
  }
  const pages = find(".pages"), prev = pages.firstElementChild, next = pages.lastElementChild;
  function updateCatalog(items, status, episodes, initial = false, reason = "") {
    if (disposed || !Array.isArray(items) || (!initial && (personal() || pending?.field === "project_id" || pending?.field === "group_id"))) return;
    const codes = Array.isArray(episodes) ? episodes.map(episodeOf).filter(Boolean) : [];
    const phase = status || (items.length ? "ready" : initial ? "" : "empty");
    const note = {loading:t("CGT 조회 중…", "Checking CGT…"), unavailable:t("CGT 연결 실패", "CGT unavailable"),
      empty:t("CGT 배정 샷 없음", "No CGT assignments"), truncated:t("CGT 일부만 표시", "Partial CGT list")};
    const notice = phase === "unavailable" && clean(reason,120) || (Object.hasOwn(note, phase) ? note[phase] : "");
    const badge = find("[data-jobs-status]");
    setText(badge, notice);
    if (badge.title !== notice) badge.title = notice;
    if (!initial && phase === "loading") return;
    const assigned = fixedProject && ["ready","truncated","empty"].includes(phase);
    if (!initial && assigned === assignedOnly && codes.join() === jobEpisodes.join() && items.length === jobs.length && items.every((item, i) =>
      ["name", "artist", "status", "episode"].every(key => item[key] === jobs[i][key]))) return;
    jobs = items;
    assignedOnly = assigned;
    jobEpisodes = codes;
    choices.clear();
    for (const [key, item] of localChoices) choices.set(key, {...item});
    for (const {name, artist, status, episode} of jobs) {
      for (const item of remember({name, artist, status, episode})) item.assigned = true;
    }
    setText(find("[data-list-title]"), fixedProject ? t("CGT · 편집 샷 목록", "CGT · Edit shots")
      : jobs.length ? t("CGT 본인 작업 목록", "My CGT assignments") : t("편집 영상의 샷 목록", "Shots in this edit"));
    const columns = fixedProject || jobs.length ? ["Shot", "Artist", "Task status", ""] : ["Shot", ""];
    if (find("thead tr")?.cells.length !== columns.length) {
      const header = node("tr");
      for (const label of columns) header.append(node("th", label));
      find("thead").replaceChildren(header);
    }
    updateEpisodes();
    page = 0;
    if (!initial) { list(); refresh(); }
  }
  function refresh() {
    const owners = roots(), members = rows.map(r => ({
      name: canonical(r.name), shot_uuid: r.shot_uuid, parent: r.parent ? rows.indexOf(r.parent) + 1 : 0,
    }));
    const draft = owners.map(groupName).join("+");
    // A bound upload carries its destination in cut_name, never in the source binding.
    const prefix = (bound || fixedProject) && !personal() && episode.value && episode.value !== episodeOf(state.shot.name);
    const name = draft && prefix && !episodeOf(draft) ? episode.value + "_" + draft : draft;
    const keys = members.flatMap(row => nameKeys(row.name));
    const error = destinationError() || (!rows.length ? t("업로드할 샷을 선택하세요.", "Choose a shot.")
      : !valid(name) || members.some(row => !valid(row.name)) ? t("유효한 파일 이름을 1~120자로 입력하세요.", "Use a valid filename of 1–120 characters.")
      : keys.length > 5 ? t("최대 5개 샷까지 선택하세요.", "Choose up to five shots.")
      : new Set(keys).size !== keys.length ? t("중복된 샷 이름을 확인하세요.", "Check duplicate shot names.") : "");
    setText(find("output"), name || "—");
    if (find("output").title !== name) find("output").title = name;
    setText(find("[data-count]"), t("선택한 샷 · 대표 / 하위", "Selected shots · Parent / child") + ` (${rows.length}/5)`);
    setText(find("footer b"), t(`${owners.length}개 대표 · ${rows.length - owners.length}개 하위`, `${owners.length} parent · ${rows.length - owners.length} child`));
    const probe = error && error === uploadProbeReason(state, true)
      ? state.web_upload.phase === "idle" ? "checking" : state.web_upload.phase : "";
    if (feedback.getAttribute("data-probe") !== probe) feedback.setAttribute("data-probe", probe);
    setText(feedback, error || (active.size > 5 ? t("타임라인의 샷 중 최대 5개를 선택하세요.", "Choose up to five shots from the timeline.") : ""));
    if (retry.hidden !== !failedRequest) retry.hidden = !failedRequest;
    if (retry.disabled !== locked) retry.disabled = locked;
    if (send.disabled !== !!error) send.disabled = !!error;
    if (clear.disabled !== !rows.length) clear.disabled = !rows.length;
    setText(apply, target.value ? t("이름 적용", "Rename") : t("수동 추가", "Add"));
    const invalidInput = !manual.value.trim() || (!target.value && rows.length >= 5);
    if (apply.disabled !== invalidInput) apply.disabled = invalidInput;
    return {name, members};
  }
  // Renaming must not replace the catalog button being clicked to leave the input.
  const buttons = new Map();
  function updateChoices() {
    for (const [pick, item] of buttons) {
      const used = selected(item);
      const caption = used ? t("선택됨", "Selected") : t("선택 추가", "Add");
      if (pick.textContent !== caption) {
        pick.textContent = caption;
        pick.setAttribute("aria-label", item.name + " " + caption);
      }
      pick.disabled = used || rows.length >= 5;
    }
  }
  function list() {
    const body = find("tbody");
    buttons.clear();
    body.replaceChildren();
    // As in the shot basket, filter the already-loaded assignments immediately.
    // An eligibility reply controls sending only. Drafts remain editable here.
    const visible = [...choices.values()].filter(item => assignedOnly
      ? item.assigned && episode.value && episode.value === item.episode
      : !episode.value || episode.value === item.episode);
    const count = Math.max(1, Math.ceil(visible.length / 50));
    page = Math.min(page, count - 1);
    pages.hidden = count === 1;
    prev.disabled = page === 0;
    next.disabled = page === count - 1;
    find(".pages span").textContent = (page + 1) + " / " + count;
    for (const item of visible.slice(page * 50, page * 50 + 50)) {
      const tr = body.insertRow();
      tr.insertCell().textContent = item.name;
      if (fixedProject || jobs.length) {
        tr.insertCell().textContent = item.artist || "—";
        tr.insertCell().textContent = item.status || "—";
      }
      const pick = button("", () => {
        if (add(item)) render();
      });
      buttons.set(pick, item);
      tr.insertCell().append(pick);
    }
    updateChoices();
    if (!body.rows.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = fixedProject || jobs.length ? 4 : 2;
      cell.textContent = assignedOnly && !episode.value ? t("에피소드를 선택하세요.", "Choose an episode.")
        : t("표시할 샷이 없습니다.", "No shots available.");
    }
  }
  function card(row) {
    const el = node("article"), n = number(row.slot);
    el.style.setProperty("--slot", HMB_COLOR_LUT_SHOT_PALETTE[row.slot]);
    const select = node("select"), input = node("input");
    option(select, children(row).length ? t("묶음 대표", "Group") : t("독립 대표", "Parent"), "");
    for (const owner of rows) if (owner !== row && (!owner.parent || owner.parent === row)) {
      option(select, t(number(owner.slot) + "의 하위", "Of " + number(owner.slot)), owner.slot);
    }
    select.value = row.parent?.slot || "";
    select.setAttribute("aria-label", n + t(" 대표·하위 선택", " Grouping"));
    select.onchange = () => {
      const owner = rows.find(r => r.slot === Number(select.value)) || null;
      if (owner) {
        // Promote a child, or merge into another group, without creating a cycle.
        owner.parent = null;
        for (const child of children(row)) child.parent = owner;
      }
      row.parent = owner;
      render();
    };
    input.value = row.name;
    input.setAttribute("aria-label", n + t(" 샷 이름", " Shot name"));
    input.oninput = () => { row.name = input.value; updateChoices(); refresh(); };
    input.onchange = () => { input.value = row.name = canonical(row.name); slots(); refresh(); };
    const remove = button(t("선택 해제", "Remove"), () => {
      for (const child of children(row)) child.parent = null;
      rows.splice(rows.indexOf(row), 1);
      render();
    });
    remove.setAttribute("aria-label", n + " " + remove.textContent);
    el.append(node("b", n + " · " + (row.parent ? t("하위", "Child") : t("대표", "Parent"))), select, input, remove);
    return el;
  }
  function slots() {
    const prior = target.value;
    target.replaceChildren();
    option(target, t("새 독립 샷 추가", "New shot"), "");
    for (const r of rows) option(target, number(r.slot) + " · " + r.name, r.slot);
    if (rows.some(r => String(r.slot) === prior)) target.value = prior;
  }
  function render() {
    const panel = find(".selection");
    panel.replaceChildren();
    for (const owner of roots()) {
      panel.append(card(owner));
      const kids = children(owner);
      if (kids.length) {
        const box = node("details");
        box.open = true;
        box.append(node("summary", t(`하위 ${kids.length}개 관리`, `${kids.length} child shots`)), ...kids.map(card));
        panel.append(box);
      }
    }
    slots(); list(); refresh();
  }
  const go = index => { page = index; list(); find(".catalog").scrollTop = 0; };
  clear.onclick = () => { rows.length = 0; render(); };
  const refreshProjects = () => {
    failedRequest = null;
    selectionError = "";
    waitForReply();
    updateEpisodes(); refresh();
    onDestination?.("refresh_upload_projects");
  };
  reload.onclick = () => {
    if (disposed || locked || awaitingHost()) return;
    loadJobs(true);
    if (missingCatalog()) refreshProjects();
    else if (fixedProject && ["partial","unavailable"].includes(state.upload_episodes_status))
      onDestination?.("refresh_upload_episodes");
  };
  group.onchange = () => { if (!fixedProject) request("select_upload_group", "group_id", group.value); };
  project.onchange = () => {
    if (fixedProject) return;
    if (bound) {
      privateCopy = project.value === "my-box";
      lastLookup = "";
      updateCatalog([], "", [], true);
      updateFilters();
      list(); refresh(); loadJobs();
    } else request("select_upload_project", "project_id", project.value, {group_id:state.upload_group.id});
  };
  // Binding follows ImageAsset. A previous Only group may still be present
  // before project hydration and must never override the server's own group.
  const selectEpisode = value => request("select_upload_episode", "episode", value,
    {project_id:projectId(), ...(!fixedProject ? {group_id:state.upload_group.id} : {})});
  retry.onclick = () => {
    if (!failedRequest || disposed || locked || pending) return;
    const {action,field,value,extra} = failedRequest;
    if (field === "open" && awaitingHost()) {
      failedRequest = null;
      selectionError = "";
      waitForReply();
      refresh();
      onRetryOpen?.();
    } else if (field === "catalog" || missingCatalog()) refreshProjects();
    else if (field === "episode") selectEpisode(value);
    else request(action,field,value,extra);
  };
  episode.onchange = () => {
    if (bound) { boundEpisode = episode.value; go(0); refresh(); }
    else if (fixedProject && pending?.field === "episode") {
      // Keep the last user choice visible while the prior request is in flight.
      queuedEpisode = episode.value === pending.value ? null : episode.value;
      go(0);
    } else {
      if (fixedProject) go(0);
      selectEpisode(episode.value);
    }
  };
  const retryEpisodes = () => {
    if (!fixedProject && !bound && !personal() && !pending && ["partial","unavailable"].includes(state.upload_episodes_status))
      onDestination("refresh_upload_episodes");
  };
  episode.onfocus = retryEpisodes;
  episode.onpointerdown = () => { if (doc.activeElement === episode) retryEpisodes(); };
  prev.onclick = () => go(page - 1);
  next.onclick = () => go(page + 1);
  manual.oninput = target.onchange = () => refresh();
  manual.onkeydown = event => {
    if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); apply.click(); }
  };
  apply.onclick = () => {
    const owner = rows.find(r => String(r.slot) === target.value);
    const name = canonical(manual.value);
    const keys = nameKeys(name);
    if (!valid(name) || new Set(keys).size !== keys.length || rows.some(r => r !== owner && nameKeys(r.name).some(key => keys.includes(key)))) {
      feedback.textContent = t("샷 이름의 형식과 중복을 확인하세요.", "Check for invalid or duplicate names.");
      return;
    }
    if (owner) owner.name = name;
    else {
      const names = shotNames(name);
      if (rows.length + names.length > 5) {
        feedback.textContent = t("최대 5개 샷까지 선택하세요.", "Choose up to five shots.");
        return;
      }
      const start = rows.length;
      for (const code of names) add({name:code, shot_uuid:""}, rows[start]);
    }
    manual.value = target.value = "";
    render();
  };

  let disposed = false;
  const dispose = () => {
    if (disposed) return;
    disposed = true;
    stopWait();
    if (dialog.open) dialog.close();
    dialog.remove();
  };
  const cancel = () => { if (!disposed) { dispose(); onCancel?.(); } };
  for (const control of dialog.querySelectorAll("[data-dismiss]")) control.onclick = cancel;
  dialog.oncancel = event => { event.preventDefault(); cancel(); };
  dialog.onclose = cancel;
  for (const type of ["pointerdown", "mousedown", "click", "keydown", "keyup", "wheel", "paste"]) {
    dialog.addEventListener(type, event => event.stopPropagation());
  }
  send.onclick = () => {
    if (disposed) return;
    const result = refresh();
    if (send.disabled) return;
    result.destination = bound ? (privateCopy ? {cut_destination:"my-box"} : {}) : {
      expected_upload_target:{group_id:state.upload_group.id,project_id:projectId(),episode:personal() ? "" : state.manual_episode}
    };
    dispose();
    onUpload(result);
  };
  dispose.loadJobs = loadJobs;
  dispose.updateCatalog = (items, status, episodes, reason) => updateCatalog(items, status, episodes, false, reason);
  dispose.rejectSelection = (timedOut = false) => {
    if (disposed || (!pending && !awaitingHost() && !missingCatalog())) return;
    stopWait();
    failedRequest = pending ? {...pending, value:queuedEpisode ?? pending.value} : {field:awaitingHost() ? "open" : "catalog"};
    pending = queuedEpisode = null;
    lastFilters = "";
    selectionError = timedOut
      ? t("업로드 대상 응답이 없습니다. ‘다시 확인’을 누르세요.", "No destination reply. Click Retry.")
      : t("업로드 대상을 확인하지 못했습니다. 다시 선택하거나 ‘다시 확인’을 누르세요.", "Choose a destination or click Retry.");
    updateEpisodes(); updateFilters(); list(); refresh();
  };
  dispose.updateState = (next, blocked) => {
    if (disposed) return;
    if (state.shot.channel_uuid !== next.shot.channel_uuid || state.shot.shot_uuid !== next.shot.shot_uuid
        || (linked && state.project_id !== next.project_id)) return cancel();
    const prior = key(), fromHost = state !== next;
    state = next;
    locked = blocked;
    if (!pending && !awaitingHost() && !missingCatalog()) {
      stopWait();
      if (["open","catalog"].includes(failedRequest?.field)) { failedRequest = null; selectionError = ""; }
    } else if (!pending && missingCatalog() && !ackTimer && !failedRequest) {
      waitForReply();
    }
    if (pending && fromHost && valueFor(pending.field) === pending.value) {
      stopWait();
      pending = null;
      if (queuedEpisode !== null) {
        const requested = queuedEpisode;
        queuedEpisode = null;
        if (requested !== state.manual_episode && !locked) return selectEpisode(requested);
      }
    } else if (pending && fromHost && state.status.phase === "error") return dispose.rejectSelection();
    const filters = JSON.stringify(fixedProject
      ? [awaitingHost(),missingCatalog(),projectId(),state.project_display_name,state.upload_episodes,state.upload_episodes_status,state.manual_episode,locked,pending]
      : [key(),state.upload_groups,state.upload_group_selectable,state.upload_projects,state.upload_projects_notice,
        state.upload_episodes,state.upload_episodes_status,state.manual_episode,state.manual_project,state.project_display_name,locked,pending]);
    if (filters !== lastFilters) {
      lastFilters = filters;
      const oldEpisode = episode.value;
      if (key() !== prior) {
        lastLookup = "";
        updateCatalog([], "", [], true);
      } else updateEpisodes();
      updateFilters();
      if (!fixedProject || oldEpisode !== episode.value) { page = 0; list(); }
    }
    refresh();
    if (!fixedProject && !pending && lastLookup !== key()) queueMicrotask(loadJobs);
  };
  try {
    updateCatalog(personal() ? [] : state.cgt_shots || [], personal() ? "" : state.cgt_shots_status,
      personal() ? [] : state.cgt_episodes, true);
    updateFilters();
    render();
    doc.body.append(dialog);
    dialog.showModal();
    if ((awaitingHost() && onRetryOpen) || missingCatalog()) waitForReply();
  } catch (error) {
    dispose();
    throw error;
  }
  return dispose;
}

// Non-destructive cut list. Only gallery IDs and edit decisions go back to
// the node. Decoder URLs, thumbnails, playback position and history stay here.
function hmbMountCutEditor(root, options) {
  const doc = root?.ownerDocument, win = doc?.defaultView;
  if (!win?.AbortController || !doc?.createDocumentFragment) return null;
  const q = selector => root.querySelector(selector);
  const bar = q("[data-cut-gallery]"), area = q("[data-cut-timeline]");
  const screen = q("[data-cut-screen]"), controls = q("[data-cut-transport]");
  if (!bar || !area || !screen || !controls) return null;
  const life = new win.AbortController();
  const listen = (element, event, handler, opts = {}) => element.addEventListener(event, handler, {signal:life.signal, ...opts});
  const node = (tag, cls, text) => {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  };
  const button = (cls, text, title, run) => {
    const el = node("button", cls, text);
    el.type = "button"; el.title = title; el.setAttribute("aria-label", title);
    el.onclick = run;
    return el;
  };
  bar.innerHTML = `<style>
.hmb-color-lut [data-cut-gallery],.hmb-color-lut [data-cut-timeline],.hmb-color-lut [data-cut-transport]{font-family:"HMB Hangul UI","Malgun Gothic",system-ui,sans-serif;min-width:0;font-variant-numeric:tabular-nums}
.hmb-color-lut :is([data-cut-gallery],.cl-head,.cl-work){--ct-gap:8px;--ct-pad:4px;--ct-inset:3px;--ct-tile:clamp(64px,((100cqw - 134px - 6 * var(--ct-gap)) / 7 - 2 * var(--ct-inset)) * 9 / 16 + 2 * var(--ct-inset),156px)}
.hmb-color-lut [data-cut-gallery]{display:grid;grid-template-columns:minmax(0,1fr) 100px;gap:10px;align-items:start;padding:5px 12px 0;background:var(--cl-panel);border-bottom:1px solid var(--cl-line)}
.hmb-color-lut .ct-gallery-wrap{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:calc(var(--ct-tile) + 2 * var(--ct-pad)) 14px;gap:2px}
.hmb-color-lut .ct-gallery{min-width:0;display:flex;gap:var(--ct-gap);padding-block:var(--ct-pad);overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain;scrollbar-width:none;overflow-anchor:none}
.hmb-color-lut .ct-gallery::-webkit-scrollbar{display:none}
.hmb-color-lut [data-cut-gallery] .ct-source-card{position:relative;flex:0 0 calc((100% - 6 * var(--ct-gap)) / 7);min-width:0;height:100%}
.hmb-color-lut [data-cut-gallery] button.ct-source{position:relative;width:100%;min-width:0;height:100%;display:block;overflow:hidden;border:var(--ct-inset) solid var(--ct-color);border-radius:7px;box-shadow:none;padding:0;background:var(--cl-bg);touch-action:none;user-select:none;cursor:grab}
.hmb-color-lut [data-cut-gallery] button.ct-remove-source{position:absolute;top:7px;right:7px;display:grid;place-items:center;width:clamp(20px,2cqw,26px);height:clamp(20px,2cqw,26px);min-width:0;min-height:0;padding:0;border:1px solid #ff92a6;border-radius:6px;background:#780d24ed;color:#fff;box-shadow:0 1px 4px #0008;touch-action:manipulation;cursor:pointer}
.hmb-color-lut [data-cut-gallery] button.ct-remove-source svg{display:block;width:14px;height:14px;pointer-events:none}
.hmb-color-lut [data-cut-gallery] button.ct-remove-source:enabled:hover{background:#d11237}
.hmb-color-lut [data-cut-gallery] button.ct-remove-source:focus-visible{outline:2px solid #fff;outline-offset:1px}
.hmb-color-lut [data-cut-gallery] button.ct-remove-source:disabled{opacity:.68;cursor:not-allowed}
.hmb-color-lut [data-cut-gallery] button.ct-source[aria-pressed=true]{border-color:var(--ct-color);background:var(--cl-bg)}
.hmb-color-lut [data-cut-gallery] button.ct-source:focus-visible{outline:2px solid #fff;outline-offset:calc(-1 * var(--ct-inset) - 3px)}
.hmb-color-lut [data-cut-gallery] .ct-source canvas,.hmb-color-lut [data-cut-timeline] canvas{position:static;object-fit:contain;display:block;width:100%;height:100%;min-width:0;max-height:52px;pointer-events:none}
.hmb-color-lut [data-cut-gallery] .ct-source canvas{max-height:none;border-radius:4px;background:#050811}
.hmb-color-lut .ct-source .ct-used{display:none;position:absolute;right:5px;bottom:5px;width:clamp(15px,2cqw,26px);height:auto;pointer-events:none;border-radius:50%;background:#03142bdf;color:#23bdff;box-shadow:0 1px 4px #0008}
.hmb-color-lut .ct-source[data-cut-used] .ct-used{display:block}
.hmb-color-lut .ct-used path{filter:drop-shadow(0 0 2px #008aff)}
.hmb-color-lut [data-cut-gallery] .ct-source:not([aria-pressed=true]) canvas,
.hmb-color-lut .ct-item:not(.ct-selected) .ct-film canvas{filter:brightness(.6) saturate(.8)}
.hmb-color-lut .ct-caption b,.hmb-color-lut .ct-playing{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hmb-color-lut [data-cut-gallery] input.ct-scroll{appearance:none;display:block;height:8px;min-height:0;padding:0;align-self:center;border:none;border-radius:5px;background:var(--cl-line);cursor:ew-resize}
.hmb-color-lut .ct-scroll::-webkit-slider-thumb{appearance:none;width:var(--ct-thumb,100%);height:7px;background:#8291a8;border-radius:5px}
.hmb-color-lut .ct-scroll::-moz-range-thumb{width:var(--ct-thumb,100%);height:7px;background:#8291a8;border:0;border-radius:5px}
.hmb-color-lut .ct-gallery-actions{display:grid;grid-template-rows:minmax(0,2fr) minmax(0,1fr);gap:4px;height:var(--ct-tile);margin-top:var(--ct-pad)}
.hmb-color-lut [data-cut-gallery] .ct-gallery-actions button{display:flex;min-height:0;gap:5px;white-space:nowrap;padding:0 4px;align-items:center;justify-content:center;font-size:13px;line-height:1.2;font-weight:700;border-radius:7px}
.hmb-color-lut [data-cut-gallery] button.ct-load{font-size:14px;color:#f3abce;background:#39273d;border-color:#774967}
.hmb-color-lut [data-cut-gallery] button.ct-refresh{color:#d3e0f2;background:#192435;border-color:#374c66}
.hmb-color-lut [data-cut-gallery] .ct-gallery-actions button:enabled:hover{border-color:currentColor}
.hmb-color-lut .ct-none,.hmb-color-lut .ct-rail .ct-drop{flex:1;min-width:0;display:grid;align-content:center;justify-content:center;grid-template-columns:auto minmax(0,max-content);gap:2px 12px;padding:4px 10px;border-radius:8px;text-align:left;font-size:12px;line-height:1.4}
.hmb-color-lut :is(.ct-none,.ct-drop) svg{grid-row:span 2;align-self:center;width:26px;height:26px}
.hmb-color-lut :is(.ct-none,.ct-drop) strong{font-size:14px}
.hmb-color-lut .ct-none{border:1px solid #584677;background:#211e36;color:#e0cdff}
.hmb-color-lut .ct-none span{color:#c0b7d9}
.hmb-color-lut[data-cut-preview-active] :is(.cl-transport,[data-seek],[data-empty],canvas[data-preview]){display:none}
.hmb-color-lut [data-cut-screen]{position:absolute;inset:0;pointer-events:none;background:#05070c}
.hmb-color-lut [data-cut-screen] canvas{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.hmb-color-lut [data-cut-screen] .ct-boundary{display:grid;grid-template-columns:1fr 1fr;gap:3px;width:100%;height:100%}
.hmb-color-lut [data-cut-screen] .ct-half{position:relative;min-width:0}
.hmb-color-lut [data-cut-screen] .ct-half span{position:absolute;bottom:32px;left:7px;font-size:11px;color:#fff;max-width:95%;text-overflow:ellipsis;white-space:nowrap;overflow:hidden}
.hmb-color-lut [data-cut-screen] .ct-message{position:absolute;inset:0;background:var(--cl-bg);display:grid;place-items:center;color:var(--cl-muted)}
.hmb-color-lut[data-cut-boundary] :is(.cl-seam,.cl-label),.hmb-color-lut[data-cut-boundary] [data-cut-screen] > .ct-message{display:none}
.hmb-color-lut [data-cut-transport]{display:flex;gap:5px;align-items:center;padding:6px 9px;background:var(--cl-panel);border-top:1px solid var(--cl-line);flex-wrap:wrap}
.hmb-color-lut [data-cut-transport] button{padding:3px 8px;min-height:28px;border-radius:6px;white-space:nowrap;font-weight:600}
.hmb-color-lut .ct-playing{flex:1;min-width:50px;color:#dae3f1}
.hmb-color-lut .ct-position{color:var(--cl-muted);white-space:nowrap;font-size:11px}
.hmb-color-lut [data-cut-timeline]{background:var(--cl-panel);border-top:1px solid var(--cl-line);padding:6px 12px 2px}
.hmb-color-lut .ct-title{display:flex;align-items:center;gap:7px;min-height:23px;margin:0 0 4px}
.hmb-color-lut .ct-title .cl-status{border:0;padding:0 4px;min-height:0;min-width:0;max-width:55%}
.hmb-color-lut .ct-title .cl-status a{flex:none}
.hmb-color-lut .ct-title small{color:var(--cl-muted);font-size:11px}
.hmb-color-lut .ct-info{flex:1;text-align:right;min-width:0;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.hmb-color-lut .ct-rail{position:relative;display:flex;min-height:110px;overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain;overflow-anchor:none;scrollbar-width:thin;scrollbar-color:#6a7890 var(--cl-line);padding-bottom:2px}
.hmb-color-lut .ct-item{position:relative;flex:none;min-width:0;box-sizing:border-box;border:1px solid var(--cl-line);background:var(--cl-bg);border-radius:7px;overflow:hidden;container:ct-card / inline-size}
.hmb-color-lut .ct-item.ct-selected{border-color:var(--ct-color);box-shadow:inset 0 0 0 1px var(--ct-color);background:color-mix(in srgb,var(--ct-color) 12%,var(--cl-bg))}
.hmb-color-lut .ct-rail button.ct-clip{display:block;width:100%;padding:0;cursor:grab;background:transparent;border:0;border-radius:0;color:inherit;text-align:left;touch-action:none;user-select:none}
.hmb-color-lut .ct-caption{display:flex;height:30px;gap:5px;padding:0 30px 0 7px;align-items:center;white-space:nowrap}
.hmb-color-lut .ct-caption:before{content:"";width:8px;height:8px;flex:none;border-radius:50%;background:var(--ct-color)}
.hmb-color-lut .ct-caption small{flex:none;font-size:11px;color:var(--cl-muted)}
.hmb-color-lut .ct-rail button.ct-delete{position:absolute;top:2px;right:2px;min-height:24px;height:24px;width:24px;background:transparent;padding:0;border:0;font-size:17px;color:var(--cl-muted);line-height:1}
.hmb-color-lut .ct-rail button.ct-delete:hover{color:#ff9fc5;background:#512942}
.hmb-color-lut .ct-film{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));position:relative;height:49px;width:100%;background:#080f1e}
.hmb-color-lut .ct-film canvas{object-fit:cover}
.hmb-color-lut .ct-rail button.ct-edge{position:absolute;top:30px;padding:0;height:49px;width:15px;display:grid;place-items:center;background:#08111d9c;cursor:ew-resize;touch-action:none;border-radius:0;border:none}
.hmb-color-lut .ct-edge:before{content:"";width:3px;height:29px;border-radius:3px;background:#f8fffccc}
.hmb-color-lut .ct-selected .ct-edge:before,.hmb-color-lut .ct-edge:hover:before{background:#6aebcd}
.hmb-color-lut .ct-rail button.ct-edge[aria-pressed=true]{background:#6aebcd;box-shadow:inset 0 0 0 1px #071725}
.hmb-color-lut .ct-rail .ct-edge[aria-pressed=true]:before{background:#071725}
.hmb-color-lut [data-cut-transport][data-trim] :is([data-cut-prev],[data-cut-next]){color:#6aebcd;border-color:#6aebcd}
.hmb-color-lut .ct-rail button.ct-in{left:0;border-radius:0 5px 5px 0}
.hmb-color-lut .ct-rail button.ct-out{right:0;border-radius:5px 0 0 5px}
.hmb-color-lut .ct-marker{position:absolute;top:30px;height:49px;background:white;width:2px;box-shadow:0 0 2px #0008;pointer-events:none}
.hmb-color-lut [data-cut-timeline] canvas.ct-wave{height:25px;width:100%}
.hmb-color-lut .ct-rail.ct-target,.hmb-color-lut .ct-item.ct-target{outline:2px dashed #f69bc6;outline-offset:-3px}
.hmb-color-lut .ct-rail .ct-drop{background:#10292e;border:1px dashed #458f87;color:#8cebd7}
.hmb-color-lut .ct-drop span{color:#b2d6d2}
.hmb-color-lut .ct-rail button.ct-drop:enabled:hover,.hmb-color-lut .ct-rail.ct-target .ct-drop{background:#163d40;border-color:#70ead2}
.hmb-color-lut .cl-screen .cl-seek{position:absolute;display:flex;z-index:5;inset:auto 0 0;padding:10px 12px 3px;pointer-events:none;background:linear-gradient(transparent,#030812a6)}
.hmb-color-lut .cl-seek input[type=range]{pointer-events:auto;min-height:22px;height:22px;filter:drop-shadow(0 1px 2px #0009)}
.hmb-color-lut:not([data-cut-preview-active]) .ct-scrub,
.hmb-color-lut:not([data-cut-preview-active]) .cl-seek:has([data-seek]:disabled),
.hmb-color-lut[data-cut-preview-active] .cl-seek:has(.ct-scrub:disabled){display:none}
/* The filmstrip is in its own inline-size container, so only use the
   outer frame height for its spacing. Keep the preview at 16:9. */
@container cl-frame (min-width:760px){
  .hmb-color-lut :is(.cl-head,.cl-work,[data-cut-timeline]){--ct-film-space:clamp(0px,1cqh - 8.45px,1.5px)}
  .hmb-color-lut :is(.cl-head,.cl-work){--ct-room:calc(100cqh - 304px - var(--ct-tile) - 2*var(--ct-pad) - 13*var(--ct-film-space));--ct-space:clamp(0px,(var(--ct-room) - 38.5cqw) / 25,var(--ct-film-space))}
  .hmb-color-lut .cl-head{height:calc(50px + 12*var(--ct-space))}
  .hmb-color-lut .cl-input{padding-block:2px}
  .hmb-color-lut .cl-work{--ct-height:calc(var(--ct-room) - 25*var(--ct-space));grid-template-columns:minmax(0,min(100% - 330px,clamp(54%,var(--ct-height)*16/9,70% - 7px))) minmax(320px,1fr);padding-block:4px}
  .hmb-color-lut .cl-side .cl-panels{flex:1}
  .hmb-color-lut .cl-grade,.hmb-color-lut .cl-grade-body,.hmb-color-lut .cl-control-grid{display:flex;flex-direction:column}
  .hmb-color-lut .cl-grade-body,.hmb-color-lut .cl-control-grid{flex:1;justify-content:space-evenly}
  .hmb-color-lut .cl-side .cl-output{padding-block:calc(5px + 5*var(--ct-space));gap:calc(4px + 6*var(--ct-space))}
  .hmb-color-lut .cl-side .cl-output :is(select,input[type=text],button){min-height:calc(25px + 8*var(--ct-space));padding-block:2px}
  .hmb-color-lut .cl-side .cl-output :is(.cl-output-top,.cl-scope){margin-bottom:3px}
  .hmb-color-lut .cl-side .cl-output :is(.cl-output-controls,.cl-audio-mix){gap:3px}
  .hmb-color-lut .cl-panel-head{padding-block:calc(2px + 2*var(--ct-space));min-height:32px}
  .hmb-color-lut .cl-control{margin-bottom:calc(1px + 3*var(--ct-space));line-height:1.3}
  .hmb-color-lut .cl-control input[type=range]{min-height:calc(18px + 3*var(--ct-space))}
  .hmb-color-lut .cl-transport,.hmb-color-lut [data-cut-transport]{padding-block:calc(2px + 2*var(--ct-space))}
  .hmb-color-lut [data-cut-timeline]{--ct-space:var(--ct-film-space);padding-top:3px;--ct-caption:calc(26px + 3*var(--ct-space));--ct-film:calc(38px + 7*var(--ct-space))}
  .hmb-color-lut .ct-title{min-height:20px;margin-bottom:2px}
  .hmb-color-lut .ct-rail{min-height:calc(90px + 13*var(--ct-space))}
  .hmb-color-lut .ct-caption{height:var(--ct-caption)}
  .hmb-color-lut .ct-film{height:var(--ct-film)}
  .hmb-color-lut .ct-rail button.ct-edge,.hmb-color-lut .ct-marker{top:var(--ct-caption);height:var(--ct-film)}
  .hmb-color-lut [data-cut-timeline] canvas.ct-wave{height:calc(20px + 3*var(--ct-space))}
}
@container cl-frame (min-width:760px) and (max-height:745px){
  .hmb-color-lut .cl-side .cl-control-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 10px;align-content:space-evenly}
  .hmb-color-lut [data-cut-transport]{gap:3px;padding-inline:4px}
  .hmb-color-lut [data-cut-transport] button{padding-inline:4px}
}
@container cl-frame (max-width:759px){
  .hmb-color-lut .ct-title{flex-wrap:wrap}
  .hmb-color-lut .ct-title .cl-status{order:1;flex-basis:100%;max-width:100%}
}
@container cl-frame (max-width:835px){
  .hmb-color-lut [data-cut-gallery]{--ct-gap:5px}
}
@container (max-width:570px){
  .hmb-color-lut [data-cut-gallery]{grid-template-columns:minmax(0,1fr) 69px;padding-inline:4px;gap:4px}
  .hmb-color-lut [data-cut-gallery] .ct-gallery-actions button{font-size:12px;padding-inline:2px}
  .hmb-color-lut [data-cut-gallery] .ct-gallery-actions svg{display:none}
}
@container ct-card (max-width:84px){.hmb-color-lut .ct-caption:before{display:none}.hmb-color-lut .ct-caption{padding-left:4px;font-size:11px}}
</style>
<div class="ct-gallery-wrap"><div class="ct-gallery" role="group" aria-label="영상 갤러리"></div><input class="ct-scroll" aria-label="갤러리 좌우 스크롤" type="range" min="0" max="1" step="1" value="0" hidden></div>
<div class="ct-gallery-actions">
<button type="button" class="ct-load" data-cut-load><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M3 18V5h7l2 3h9v3M3 19L6 11H22L19 19H3Z"/></svg>불러오기</button>
<button type="button" class="ct-refresh" data-action="refresh_cut_gallery" title="제네레이터에서 추가하거나 삭제한 영상을 목록에 반영합니다."><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2 6M20 5v6h-6"/></svg>새로고침</button>
</div>`;
  area.innerHTML = `<div class="ct-title"><b>타임라인</b><small class="ct-total"></small><small class="ct-info" role="status"></small></div><div class="ct-rail" aria-label="편집 순서"></div>`;
  const status=q(".cl-status");
  if (status) q(".ct-total").after(status);
  controls.innerHTML = `<button type="button" data-cut-prev aria-label="이전 프레임">−1f</button><button type="button" data-cut-play aria-label="재생">▶</button><button type="button" data-cut-next aria-label="다음 프레임">+1f</button><button type="button" data-cut-split title="현재 프레임 앞에서 분할 (S)">분할</button><button type="button" data-cut-mute>음소거</button><span class="ct-playing"></span><small class="ct-position"></small>`;
  const gallery = q(".ct-gallery"), scroll = q(".ct-scroll"), rail = q(".ct-rail"), scrub = q(".ct-scrub");
  const refreshButton = q(".ct-refresh");
  const load = q("[data-cut-load]"), prev = q("[data-cut-prev]"), play = q("[data-cut-play]"), next = q("[data-cut-next]");
  const split = q("[data-cut-split]"), mute = q("[data-cut-mute]"), info = q(".ct-info");
  const canvas = node("canvas"), boundary = node("div","ct-boundary"), message = node("span","ct-message");
  canvas.setAttribute("aria-label", "편집 영상"); boundary.setAttribute("aria-label", "앞 컷의 끝과 다음 컷의 시작");
  screen.replaceChildren(canvas,boundary,message);
  const display = text => { info.textContent = text; info.title = text; };
  const thumb = (width=192) => { const image = node("canvas"); image.width = width; image.height = width*9/16; return image; };
  const length = clip => clip.e - clip.b + 1;
  const stepWidth = 1.25, railGap = 6;
  rail.style.columnGap=railGap+"px";
  let sources = new Map(), clips = [], history = [], index = 0, frame = 1, picked = "", audition = false;
  let scope = "", galleryKey = "", editKey = "", locked = true, removeBusy = true, disposed = false, interaction = null;
  let trimSide = "", trimOrigin = 0, review = null;
  const current = () => clips[index];
  const source = clip => sources.get(clip?.id);
  const frameSeconds = (s, f) => (f - 1) / s.fps;
  // Seeking to an exact fractional PTS can round down to the previous picture.
  // Seek just inside the sample. Keep the edit clock and frame 1 at exact time.
  const seekSeconds = (s, f) => f <= 1 ? 0 : frameSeconds(s,f) + Math.min(.001, .1/s.fps);
  let shotNumbers = new Map();
  const accent = s => HMB_COLOR_LUT_SHOT_PALETTE[shotNumbers.get(s.shot_uuid) || s.fallbackNumber] || "#8e99b0";
  const label = s => {
    const full = s.shot_name || s.name || "영상";
    return full.match(/\be\d{3,}s\d{3,}c\d{3,}/i)?.[0] || full;
  };
  const title = (s,frames=s.frames) => `${s.name || s.shot_name} · ${frames}f · ${+s.fps.toFixed(3)} fps`;
  // Playback across an edit has its own cursor, never the user's editing target.
  const viewIndex = () => review ? review.ranges[review.part].i : index;
  const preview = () => audition ? sources.get(picked) : source(clips[viewIndex()]);
  // A gallery preview has its own playhead. It must never move or edit the cut underneath.
  let auditionFrame = 1;
  const displayedFrame = () => audition ? auditionFrame : review?.frame ?? frame;
  // Match the native state projection, including its field order. A successful
  // host echo of a local edit must not reset playback or erase the undo stack.
  const normalizedClips = rows => rows.map(c=>({id:c.id,b:c.b,e:c.e,mute:c.mute===true,g:hmbColorLUTSettings(c.g)}));
  const getTimeline = () => normalizedClips(clips);
  const snapshot = () => ({clips:getTimeline(),index,frame,scrollLeft:rail.scrollLeft});
  const redoStack=[];
  const remember = (old = snapshot()) => {
    redoStack.length=0;
    history.push(old);
    if (history.length > 36) history.shift();
  };
  const grade = () => { if (current()) options.onGrade?.(copy(current().g)); };
  const sourceUrl = row => {
    try {
      const url = new URL(row.url);
      if (!["http:","https:"].includes(url.protocol) || !["localhost","127.0.0.1","[::1]"].includes(url.hostname)
          || url.username || url.password || url.hash) return "";
      return url.href;
    } catch { return ""; }
  };

  // Keep a single decoder for poster extraction. A repeated clip shares frame
  // pixels, never the in/out points or the mutable grade of another clip.
  const createVideo = () => {
    const v = node("video"); v.crossOrigin = "anonymous"; v.preload = "auto"; v.playsInline = true; v.muted = true;
    return v;
  };
  const release = v => { if (v) {v.pause(); v.removeAttribute("src"); v.load();} };
  const posters = new Map(), pending = new Map(), grades = new Map();
  const lru = (cache,k,v,max) => {
    cache.delete(k); cache.set(k,v);
    if (cache.size > max) cache.delete(cache.keys().next().value);
    return v;
  };
  let sampler = null, sampleKey = "", sampleDone = null, waveAbort = null;
  function sampleNext() {
    if (disposed || sampleDone) return;
    for (const [key,job] of pending) {
      if (!job.outputs.some(o => root.contains(o.image) && o.image.dataset.frame===key)) {pending.delete(key); continue;}
      const s = job.s;
      if (sampleKey !== s.url) {release(sampler); sampler = createVideo(); sampleKey = s.url; }
      const v = sampler;
      const abort = new win.AbortController();
      const timeout = win.setTimeout(() => finish(false), 8000);
      const finish = (ok, cancelled = false) => {
        win.clearTimeout(timeout); abort.abort(); sampleDone = null; pending.delete(key);
        if (cancelled) return;
        let pixels = null;
        if (ok) {
          try {
            const image = thumb(Math.max(...job.outputs.map(o=>o.image.width))), scale = Math.min(image.width / v.videoWidth,image.height / v.videoHeight);
            const w = v.videoWidth * scale, h = v.videoHeight * scale;
            image.getContext("2d").drawImage(v,(image.width-w)/2,(image.height-h)/2,w,h);
            pixels=lru(posters,key,image,128);
          } catch { /* Poster failures must never stop preview or editing. */ }
        }
        for (const item of job.outputs) if (root.contains(item.image) && item.image.dataset.frame === key) item.paint(pixels);
        win.queueMicrotask(sampleNext);
      };
      sampleDone = () => finish(false,true);
      const seek = () => {
        const time = Math.min(seekSeconds(s,job.frame), Math.max(0, v.duration - .001));
        if (v.readyState >= 2 && Math.abs(v.currentTime-time)<.0001 && !v.seeking) return finish(true);
        v.addEventListener("seeked",()=>finish(true),{signal:abort.signal});
        v.currentTime = time;
      };
      v.addEventListener("error",()=>finish(false),{signal:abort.signal});
      if (!v.src) {
        v.addEventListener("loadeddata", seek, {signal:abort.signal,once:true}); v.src=s.url;
      } else if (v.readyState >= 2) seek();
      else finish(false);
      return;
    }
    release(sampler); sampler = null; sampleKey = "";
  }
  function poster(image,s,f,g,ready) {
    const key = JSON.stringify([s.id,f,s.url]);
    image.dataset.frame = key;
    if (!s.url) return ready?.(false);
    // Keep the requested grade even if another preview evicts it during decode.
    const gradeKey = g?.enabled && JSON.stringify(g);
    const prepared = gradeKey && grades.get(gradeKey);
    const paint = pixels => {
      if (!pixels) return ready?.(false);
      try {
        const ctx = image.getContext("2d");
        ctx.clearRect(0,0,image.width,image.height);
        ctx.drawImage(pixels,0,0,image.width,image.height);
        const cube = prepared || (gradeKey && grades.get(gradeKey));
        if (cube) {
          const data = ctx.getImageData(0,0,image.width,image.height);
          hmbColorLUTGradePixels(data.data,image.width,cube,2,0);
          ctx.putImageData(data,0,0);
        }
      } catch { return ready?.(false); }
      ready?.(true);
    };
    if (posters.has(key)) {paint(posters.get(key));return;}
    if (!pending.has(key)) pending.set(key,{s,frame:f,outputs:[]});
    const job=pending.get(key);
    job.outputs=job.outputs.filter(item=>item.image!==image);
    job.outputs.push({image,paint});
    if (!sampleDone) win.queueMicrotask(sampleNext);
  }
  function wave(image,c) {
    const s = source(c), values = s.peaks;
    const ctx = image.getContext("2d");
    if (!ctx) return;
    const w=image.width,h=image.height;
    ctx.clearRect(0,0,w,h);
    ctx.fillStyle=c.mute?"#8894a8":"#72d5c2";
    if (!values?.length) {
      image.setAttribute("aria-label","오디오 없음 또는 파형 미확인");
      ctx.fillStyle="#8594a8";for(let x=5;x<w-5;x+=12)ctx.fillRect(x,h/2,7,2);
      return;
    }
    image.setAttribute("aria-label",c.mute?"음소거된 파형":"오디오 파형");
    const scale=values.length/s.frames, dx=length(c)*scale/(w-10);
    for(let x=5;x<w-5;x+=4) {
      const p=(c.b-1)*scale+(x-5)*dx;
      let peak=0;
      for(let j=Math.floor(p);j<Math.ceil(p+4*dx)&&j<values.length;j++)peak=Math.max(peak,Math.abs(finite(values[j])));
      const height=1+Math.min(1,peak)*(h-4);
      ctx.fillRect(x,(h-height)/2,2,height);
    }
  }
  async function prepareWaves() {
    if (waveAbort || !win.OfflineAudioContext || !win.fetch) return;
    const controller = waveAbort = new win.AbortController();
    const {signal} = controller;
    // The local preview may be a proxy. Prefer the engine's original audio
    // envelope. Decode one bounded local preview at a time as a fallback.
    while (!signal.aborted) {
      const s=clips.map(source).find(entry=>entry && !entry.peaks && !entry.waveChecked);
      if(!s) break;
      s.waveChecked=true;
      if (!s.url || s.has_audio===false || s.frames/s.fps>600) continue;
      if (!/\.(?:mp4|webm|mov|m4v)(?:\?|$)/i.test(s.url)) continue;
      try {
        const response = await win.fetch(s.url,{signal,credentials:"omit",redirect:"error"});
        const bytes = Number(response.headers.get("Content-Length"));
        if (!response.ok || !(bytes>0 && bytes<=96*1024*1024)) {await response.body?.cancel();continue;}
        const data = await response.arrayBuffer();
        if (signal.aborted) break;
        const decoded = await new win.OfflineAudioContext(1,1,12000).decodeAudioData(data);
        if (signal.aborted) break;
        const values = new Float32Array(Math.min(8192,Math.max(256,s.frames*3)));
        let max=0;
        for(let ch=0;ch<decoded.numberOfChannels;ch++){
          const channel = decoded.getChannelData(ch);
          for(let i=0;i<channel.length;i++){
            const j=Math.floor(i*values.length/channel.length);
            values[j]=Math.max(values[j],Math.abs(channel[i]));max=Math.max(max,values[j]);
          }
        }
        if(max>.0001)s.peaks=values.map(v=>Math.sqrt(v/max));
        clips.forEach((c,i)=>{if(c.id===s.id)wave(rail.children[i].querySelector(".ct-wave"),c);});
      } catch { /* Absent/unsupported audio keeps the dashed baseline. */ }
    }
    if (waveAbort===controller)waveAbort=null;
  }
  let video = null, spare = null, playing = false, playToken=0, renderer = null, cubeKey = "";
  let animation=0, pendingCube=null, drawId=0, lost=false, elapsed=[], totalSeconds=0;
  let spareFrame=0, afterFirstPaint=null, videoTick=null, trimSeek=null;
  const view = () => options.getView?.() || {mode:"compare",wipe:.5};
  const isBoundary = () => view().mode==="boundary" && !audition && clips.length>1;
  const syncPlayback = () => options.showPlayback?.(!!preview()?.url && !isBoundary() && !video?.error,playing);
  const cancelPlaybackTick = () => {
    afterFirstPaint=null;
    if (videoTick !== null) video?.cancelVideoFrameCallback?.(videoTick);
    videoTick=null;
    if (animation) win.cancelAnimationFrame(animation);
    animation=0;
  };
  const stop = () => {
    playToken++; playing = false;
    cancelPlaybackTick();
    video?.pause();if(video)video.muted=true;
    play.textContent="▶";play.setAttribute("aria-label","재생");
    root.removeAttribute("data-hmb-cut-playing");
    if(review){
      review=null;
      root.removeAttribute("data-cut-review");
      if(!disposed && current() && source(current()))previewFrame();
    }
    syncPlayback();
  };
  const cancelCube = () => {pendingCube?.cancel();pendingCube=null;};
  function previewCube(g) {
    const key = JSON.stringify(g);
    if (key===cubeKey) {cancelCube();return true;}
    const install = cube => {
      cancelCube();lru(grades,key,cube,5);
      renderer.setCube(cube);cubeKey=key;
    };
    if (grades.has(key)) {install(grades.get(key));return true;}
    if (pendingCube?.key!==key) {
      cancelCube();
      const job = {key};
      pendingCube = job;
      job.cancel=hmbColorLUTCubeChunked(g, fn=>win.setTimeout(fn,0), t=>win.clearTimeout(t),cube=>{
        if (disposed || !renderer || job!==pendingCube) return;
        install(cube);draw();
      });
    }
    return false;
  }
  const showMessage = text => {
    if (message.hidden !== !text) message.hidden = !text;
    if (message.textContent !== text) message.textContent = text;
  };
  let boundaryKey="";
  const boundaryJobs=new Map();
  function clearBoundary() {
    boundaryKey="";
    for (const job of boundaryJobs.values()) job.cancel();
    boundaryJobs.clear();
    boundary.replaceChildren();
  }
  function drawBoundary() {
    const n=Math.max(1,index), a=clips[n-1], b=clips[n];
    const key=JSON.stringify([a,b]);
    if (boundaryKey===key) return;
    clearBoundary();
    boundaryKey=key;
    // A neighbouring cut may never have been played. Prepare both sides
    // independently and share a single build for identical grades.
    for (const [clip,f,side] of [[a,a.e,"끝"],[b,b.b,"시작"]]) {
      const cell=node("div","ct-half"),image=thumb(),s=source(clip),g=clip.g;
      const notice=node("div","ct-message","영상 준비 중…");
      cell.append(image,notice,node("span","",`${label(s)} · ${side} F${f}`));
      boundary.append(cell);
      const render=()=>poster(image,s,f,g,ok=>{
        if (disposed || key!==boundaryKey || !boundary.contains(cell)) return;
        if (ok) notice.hidden=true;
        else notice.textContent="원본 미리보기를 사용할 수 없습니다.";
      });
      const gradeKey=g.enabled && JSON.stringify(g);
      if (!s.url || !gradeKey || grades.has(gradeKey)) {render();continue;}
      const prior=boundaryJobs.get(gradeKey);
      if (prior) {prior.waiters.push(render);continue;}
      const job={waiters:[render]};
      boundaryJobs.set(gradeKey,job);
      job.cancel=hmbColorLUTCubeChunked(g,fn=>win.setTimeout(fn,0),t=>win.clearTimeout(t),cube=>{
        if (disposed || key!==boundaryKey || boundaryJobs.get(gradeKey)!==job) return;
        boundaryJobs.delete(gradeKey);
        lru(grades,gradeKey,cube,5);
        for (const paintSide of job.waiters) paintSide();
      });
    }
  }
  function paint(mediaTime=video?.currentTime) {
    if (disposed || doc.hidden || screen.hidden || options.canDraw?.() === false) return;
    const edge=isBoundary();
    syncPlayback();
    root.toggleAttribute("data-cut-boundary",edge);
    if (canvas.hidden !== edge) canvas.hidden = edge;
    if (boundary.hidden !== !edge) boundary.hidden = !edge;
    if (edge) {stop();cancelCube();drawBoundary();return;}
    if (boundaryKey) clearBoundary();
    if(lost || !video || video.readyState<2 || video.seeking || trimSeek!==null) return;
    if (playing && !audition) {
      const range=review ? review.ranges[review.part] : current();
      const n=Math.floor(mediaTime*preview().fps+.0001)+1;
      if (n<range.b || n>range.e) return;
    }
    try {
      if(!renderer)renderer=createRenderer(canvas);
      const {mode,wipe} = view();
      const g = audition ? null : clips[viewIndex()]?.g;
      const gradeVisible = mode!=="original" && g?.enabled;
      // Keep the loading state or the last correct frame while the LUT is
      // built. Drawing an ungraded frame here flashes the wrong colors.
      if (gradeVisible && !previewCube(g)) return;
      if (!gradeVisible) cancelCube();
      const w=Math.min(video.videoWidth,renderer.maxWidth),h=Math.max(1,Math.round(video.videoHeight*w/video.videoWidth));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      renderer.draw(video,gradeVisible?(mode==="compare"?1:2):0,clamp(wipe));
      showMessage("");
      // Keep the transport paused through the initial seek and any LUT build.
      // Even a one-frame insert must reach the canvas before its clock starts.
      const resume=afterFirstPaint;
      afterFirstPaint=null;
      resume?.();
    } catch(error) {
      stop();showMessage("영상 미리보기를 표시할 수 없습니다.");options.say?.(message.textContent,String(error));
    }
  }
  function draw(){
    if (!disposed && !drawId && !screen.hidden && options.canDraw?.() !== false) {
      drawId=win.requestAnimationFrame(()=>{drawId=0;paint();});
    }
  }
  listen(canvas,"webglcontextlost",e=>{e.preventDefault();stop();lost=true;cancelCube();renderer?.dispose();renderer=null;cubeKey="";});
  listen(canvas,"webglcontextrestored",()=>{lost=false;draw();});
  const timeLabel = t => {
    const cs=Math.round(t*100);
    return `${Math.floor(cs/6000)}:${String(Math.floor(cs/100)%60).padStart(2,"0")}.${String(cs%100).padStart(2,"0")}`;
  };
  const position = q(".ct-position");
  const disableTransport = (button, value) => {
    const disabled = Boolean(value);
    if (button.disabled !== disabled) button.disabled = disabled;
  };
  const cutSeconds = i => (elapsed[i+1]??totalSeconds)-elapsed[i];
  function timeUI(){
    const c=current(),s=preview(), i=viewIndex(), shown=clips[i];
    const at=audition ? frameSeconds(s,auditionFrame) : elapsed[i]+cutSeconds(i)*(displayedFrame()-shown.b)/length(shown);
    const duration=audition ? s.frames/s.fps : totalSeconds;
    const max=String(Math.max(0,Math.round(duration*1000000)-1));
    if (scrub.max!==max) scrub.max=max;
    if (scrub.disabled) scrub.disabled=false;
    const cursor = String(Math.round(at*1000000));
    if (scrub.value !== cursor) scrub.value = cursor;
    disableTransport(prev,trimSide ? c[trimSide]<=(trimSide==="b"?1:c.b) : audition ? auditionFrame<=1 : index===0&&frame<=c.b);
    disableTransport(next,trimSide ? c[trimSide]>=(trimSide==="b"?c.e:source(c).frames) : audition ? auditionFrame>=s.frames : index===clips.length-1&&frame>=c.e);
    disableTransport(split,locked||!c||audition||review||frame<=c.b);
    disableTransport(mute,locked||!c||audition);
    const muted = String(!audition && Boolean(c?.mute));
    if (mute.getAttribute("aria-pressed") !== muted) mute.setAttribute("aria-pressed",muted);
    disableTransport(play,!s.url);
    const prefix=review ? "구간 반복 · " : trimSide ? (trimSide==="b"?"시작 · ":"끝 · ") : "";
    const text = `${prefix}${timeLabel(at)} / ${timeLabel(duration)} · F${displayedFrame()}`;
    if (position.textContent !== text) position.textContent = text;
    if(marker.parentElement&&c)marker.style.left=`${100*(frame-c.b+.5)/length(c)}%`;
  }
  function summary() {
    // Match the exporter's per-cut rounding to the first clip's frame rate.
    const fps=clips.length ? source(clips[0]).fps : 24;
    let count=0;
    elapsed=clips.map(c=>{
      const at=count/fps;
      count+=Math.max(1,Math.round(length(c)*fps/source(c).fps));
      return at;
    });
    totalSeconds=count/fps;
    q(".ct-total").textContent=`${clips.length}컷 · ${count}f · ${(Math.round(totalSeconds*100)/100).toFixed(2)}초`;
    scrub.max=String(Math.max(0,Math.round(totalSeconds*1000000)-1));scrub.disabled=!clips.length;
  }
  function prepareVideo(s,f) {
    const v=createVideo();
    v.onloadedmetadata=()=>{
      if (v!==video && v!==spare) return;
      const target=seekSeconds(s,v===video?displayedFrame():f);
      if (Math.abs(v.currentTime-target)>.0001) v.currentTime=target;
    };
    v.onloadeddata=v.onseeked=()=>{
      if (v!==video || v.seeking) return;
      // Finish the current decode before seeking to the newest drag position.
      // Never paint a superseded frame or restart the decoder for each pointer event.
      const target=trimSeek;
      trimSeek=null;
      if (target!==null && Math.abs(v.currentTime-target)>.0001) {
        v.currentTime=target;return;
      }
      draw();
    };
    v.onerror=()=>{if(v===video&&!disposed){stop();disableTransport(play,true);showMessage("원본 영상이나 미리보기 경로를 확인하세요.");}};
    v.onended=()=>{if(v===video&&playing&&v.ended)advance();};
    v.src=s.url;
    return v;
  }
  function previewFrame(handoff=false) {
    const s=preview();
    trimSeek=null;
    const active=Boolean(s);
    root.toggleAttribute("data-cut-preview-active",active);
    screen.hidden=controls.hidden=!active;
    if (!active) {stop();release(video);release(spare);video=spare=null;root.removeAttribute("data-cut-boundary");return;}
    options.pauseSource?.();
    q(".ct-playing").textContent=`${audition?"원본 전체":"편집본"} · ${label(s)} · ${+s.fps.toFixed(3)} fps`;
    q(".ct-playing").title=audition ? title(s) : title(s,length(clips[viewIndex()]));
    timeUI();
    if (!s.url) {stop();release(video);video=null;showMessage("원본 미리보기를 사용할 수 없습니다.");draw();return;}
    const target=seekSeconds(s,displayedFrame());
    const prepared=spare?.src===s.url && spareFrame===displayedFrame() && !spare.error;
    if(video?.src!==s.url || (handoff && prepared)){
      const old=video;
      if (!handoff) showMessage("영상 준비 중…");
      if (prepared) {video=spare;spare=null;}
      else video=prepareVideo(s,displayedFrame());
      release(old);
    }
    if(trimSide && !review && video.seeking) trimSeek=target;
    else if(video.readyState>=1 && Math.abs(video.currentTime-target)>.0001) video.currentTime=target;
    syncPlayback();
    draw();
  }
  function reviewEdit() {
    const right=index+(trimSide==="e"?1:0);
    const ranges=[];
    for(const i of [right-1,right]){
      const clip=clips[i], s=source(clip);
      if(!s?.url)continue;
      const span=Math.max(1,Math.round(s.fps))-1;
      const b=i===right?clip.b:Math.max(clip.b,clip.e-span);
      const e=i===right?Math.min(clip.e,clip.b+span):clip.e;
      ranges.push({i,b,e,mute:clip.mute});
    }
    if(!ranges.length)return;
    if(ranges.length===1 && ranges[0].b===ranges[0].e){
      display("한 프레임 구간입니다.");return;
    }
    review={ranges,part:0,frame:ranges[0].b};
    root.setAttribute("data-cut-review","true");
    previewFrame();start();
  }
  function start() {
    const active=preview();
    if (!active?.url || !video || isBoundary()) return;
    const range=audition ? {b:1,e:active.frames,mute:false} : review ? review.ranges[review.part] : current();
    const token=++playToken, v=video;
    playing=true;v.muted=range.mute;
    play.textContent="Ⅱ";play.setAttribute("aria-label","일시 정지");
    root.setAttribute("data-hmb-cut-playing","true");
    syncPlayback();
    const upcoming=review && review.ranges[(review.part+1)%review.ranges.length];
    const following=audition ? null : clips[upcoming?.i??(index+1)],s=source(following);
    const nextFrame=upcoming?.b??following?.b;
    if (s?.url && (spare?.src!==s.url || spareFrame!==nextFrame || spare.error)){
      // The same file can occur twice with different in-points.
      release(spare);spareFrame=nextFrame;spare=prepareVideo(s,nextFrame);
    }
    const schedule=()=>{
      if(v.requestVideoFrameCallback) videoTick=v.requestVideoFrameCallback((_,meta)=>tick(meta.mediaTime));
      else animation=win.requestAnimationFrame(()=>tick(v.currentTime));
    };
    const tick=mediaTime=>{
      if(disposed || !playing || token!==playToken || v!==video)return;
      animation=0;videoTick=null;
      if(!v.seeking && v.readyState>=2) {
        const f=Math.floor(mediaTime*active.fps+.0001)+1;
        if (f>range.e || v.ended) {advance();return;}
        if (displayedFrame()!==f && f>=range.b){
          if(audition)auditionFrame=f;
          else if(review)review.frame=f;
          else frame=f;
          timeUI();
          // Use the decoded frame now, before a later RAF can cross the out-point.
          if (drawId) win.cancelAnimationFrame(drawId);
          drawId=0;paint(mediaTime);
        }
      }
      if (playing && token===playToken) schedule();
    };
    afterFirstPaint=()=>{
      if(token!==playToken || disposed || v!==video || !playing)return;
      schedule();
      Promise.resolve(v.play()).catch(()=>{if(token===playToken){stop();display("재생할 수 없는 영상입니다.");}});
    };
    draw();
  }
  function advance() {
    if(review){
      cancelPlaybackTick();
      video.pause();
      review.part=(review.part+1)%review.ranges.length;
      review.frame=review.ranges[review.part].b;
      previewFrame(true);start();return;
    }
    stop();
    if (audition) {auditionFrame=preview().frames;previewFrame();return;}
    if (index+1<clips.length) {select(index+1,clips[index+1].b,true,true); start();}
    else {frame=current().e;previewFrame();}
  }

  // Keep the range in CSS pixels. Never quantize or settle on a card boundary.
  let wheelFrame=0, wheelPosition=0, wheelTarget=0, wheelTime=0;
  function stopWheel(){
    if (wheelFrame) win.cancelAnimationFrame(wheelFrame);
    wheelFrame=0;
  }
  function scrollPosition(){
    if (!scroll.hidden && scroll.valueAsNumber!==gallery.scrollLeft) scroll.value=String(gallery.scrollLeft);
  }
  function scrollState(){
    if (disposed) return;
    const width=gallery.clientWidth, extent=gallery.scrollWidth, max=extent-width;
    scroll.hidden=max<=1;
    if (scroll.hidden) {stopWheel();return;}
    scroll.max=String(max);
    scroll.style.setProperty("--ct-thumb",`${100*width/extent}%`);
    scrollPosition();
  }
  function glide(now){
    const distance=wheelTarget-wheelPosition;
    const elapsed=Math.max(1,now-wheelTime);
    wheelTime=now;
    if (Math.abs(distance)<=1 || elapsed>160) {
      gallery.scrollLeft=wheelTarget;
      wheelFrame=0;
      return;
    }
    // Carry fractional pixels between frames, even on high refresh displays.
    wheelPosition+=distance*(1-Math.exp(-elapsed/36));
    gallery.scrollLeft=wheelPosition;
    wheelFrame=win.requestAnimationFrame(glide);
  }
  listen(gallery,"scroll",scrollPosition,{passive:true});
  listen(gallery,"pointerdown",stopWheel);
  listen(scroll,"pointerdown",stopWheel);
  listen(scroll,"input",()=>{stopWheel();gallery.scrollLeft=scroll.valueAsNumber;});
  const resize=win.ResizeObserver ? new win.ResizeObserver(()=>{stopWheel();scrollState();}) : null;
  resize?.observe(gallery);
  listen(gallery,"wheel",e=>{
    if (e.ctrlKey || e.metaKey || scroll.hidden) return;
    const horizontal=Math.abs(e.deltaX)>Math.abs(e.deltaY);
    const unit=e.deltaMode===1?16:e.deltaMode===2?gallery.clientWidth:1;
    const delta=(horizontal?e.deltaX:e.deltaY)*unit;
    if (!delta) return;
    e.preventDefault();e.stopPropagation();
    const start=wheelFrame?wheelTarget:gallery.scrollLeft;
    wheelTarget=clamp(start+delta,0,Number(scroll.max));
    // Trackpad gestures already carry continuous motion and inertia.
    if (horizontal || win.matchMedia?.("(prefers-reduced-motion: reduce)").matches){
      stopWheel();gallery.scrollLeft=wheelTarget;
    } else if (!wheelFrame){
      wheelPosition=gallery.scrollLeft;
      wheelTime=win.performance.now();
      wheelFrame=win.requestAnimationFrame(glide);
    }
  },{passive:false});
  listen(rail,"wheel",e=>{
    if (e.ctrlKey || e.metaKey || Math.abs(e.deltaY)<Math.abs(e.deltaX) || rail.scrollWidth<=rail.clientWidth)return;
    const old=rail.scrollLeft;
    rail.scrollLeft+=e.deltaY*(e.deltaMode===1?16:1);
    if (rail.scrollLeft!==old){e.preventDefault();e.stopPropagation();}
  },{passive:false});
  function reveal(parent,item){
    if(!item)return;
    const bounds=parent.getBoundingClientRect();
    const x=(item.getBoundingClientRect().left-bounds.left)*parent.offsetWidth/Math.max(1,bounds.width)+parent.scrollLeft;
    if(x<parent.scrollLeft)parent.scrollLeft=x;
    else if(x+item.offsetWidth>parent.scrollLeft+parent.clientWidth)parent.scrollLeft=x+item.offsetWidth-parent.clientWidth;
  }
  const marker=node("i","ct-marker");
  // Selection changes only affect the old/new buttons. Do not traverse
  // every thumbnail and cut on a seek, a clip boundary or a trim gesture.
  const sourceButtons=new Map();
  let selectedSource=null;
  function decorate(follow=false){
    const nextSource=(audition || !clips.length) ? sourceButtons.get(picked) : null;
    if (selectedSource!==nextSource) {
      selectedSource?.setAttribute("aria-pressed","false");
      nextSource?.setAttribute("aria-pressed","true");
      selectedSource=nextSource;
    }
    const prior=marker.parentElement;
    const nextSlot=!audition && current() ? rail.children[index] : null;
    if (prior!==nextSlot) {
      prior?.classList.remove("ct-selected");
      prior?.querySelector(".ct-clip")?.setAttribute("aria-pressed","false");
      if (nextSlot) {
        nextSlot.classList.add("ct-selected");
        nextSlot.querySelector(".ct-clip").setAttribute("aria-pressed","true");
        nextSlot.append(marker);
      } else marker.remove();
    }
    if (follow && !audition) reveal(rail,rail.children[index]);
    options.onSelection?.();
  }
  function select(i,at=clips[i]?.b,follow=true,handoff=false) {
    if (!clips[i])return;
    setTrimSide("");
    if(i!==index)editTime=-Infinity;
    stop();audition=false;index=i;frame=clamp(at,current().b,current().e);picked=current().id;
    grade();decorate(follow);previewFrame(handoff);
    const c=current();
    display(`${label(source(c))} · F${c.b} – F${c.e} · ${length(c)}f`);
  }
  function commit(text,scrollLeft) {
    setTrimSide("");
    stop();audition=false;editTime=-Infinity;
    const restoreFocus=rail.contains(doc.activeElement);
    index=clamp(index,0,Math.max(0,clips.length-1));
    if (current()) {frame=clamp(frame,current().b,current().e); picked=current().id;}
    else frame=1;
    editKey=JSON.stringify(getTimeline());
    renderRail(scrollLeft);decorate(scrollLeft===undefined);grade();previewFrame();
    if (restoreFocus)rail.querySelector(".ct-selected .ct-clip,.ct-drop")?.focus({preventScroll:true});
    display(text);options.change(getTimeline());
  }
  function add(id,after) {
    const s=sources.get(id);
    if(locked || !s || s.timeline_only)return;
    remember();index=clamp(after+1,0,clips.length);
    const g=hmbColorLUTSettings(s.settings);
    clips.splice(index,0,{id,b:1,e:s.frames,mute:false,g});
    frame=1;commit(`${label(s)} · 새 컷 추가`);
  }
  function remove(i) {
    if(locked || !clips[i])return;
    remember();clips.splice(i,1);
    if(index>i)index--;
    else if(index===i)frame=clips[Math.min(index,clips.length-1)]?.b||1;
    commit("타임라인에서만 삭제 · 원본 유지");
  }
  function move(from,to) {
    if(locked || !clips[from] || !clips[to] || from===to)return;
    remember();clips.splice(to,0,clips.splice(from,1)[0]);index=to;frame=current().b;commit("컷 순서 변경");
  }
  function undo(redo=false){
    const stack=redo?redoStack:history;
    if(!stack.length||locked)return;
    stop();
    (redo?history:redoStack).push(snapshot());
    const old=stack.pop();
    clips=old.clips;index=old.index;frame=old.frame;
    commit(redo?"편집 다시 실행":"직전 편집 취소",old.scrollLeft);
  }
  function pointer(el,onStart){
    el.onpointerdown=e=>{
      if(disposed || locked || !e.isPrimary || e.button!==0 || interaction)return;
      e.stopPropagation();stop();
      const id=e.pointerId, controller=new win.AbortController(), signal=controller.signal;
      const scale=rail.getBoundingClientRect().width/Math.max(1,rail.offsetWidth)||1;
      const task=onStart(e,scale);
      if (!task)return;
      const finish=(cancel,event)=>{
        if (signal.aborted)return;
        controller.abort();interaction=null;
        if(el.hasPointerCapture(id))el.releasePointerCapture(id);
        task.finish(cancel,event);
      };
      interaction={cancel:()=>finish(true)};
      const handle=(event,fn)=>{if(event.pointerId===id)fn();};
      win.addEventListener("pointermove",p=>handle(p,()=>task.adjust(p)),{signal,capture:true});
      win.addEventListener("pointerup",p=>handle(p,()=>finish(false,p)),{signal,capture:true});
      win.addEventListener("pointercancel",p=>handle(p,()=>finish(true)),{signal,capture:true});
      el.addEventListener("lostpointercapture",p=>handle(p,()=>finish(true)),{signal});
      win.addEventListener("blur",()=>finish(true),{signal});
      win.addEventListener("keydown",ev=>{if(ev.key==="Escape"){ev.preventDefault();finish(true);}}, {signal,capture:true});
    };
  }
  function drag(el,from,id) {
    pointer(el,e=>{
      let target=null,active=false;
      const hit=p=>doc.elementFromPoint(p.clientX,p.clientY);
      const at=p=>hit(p)?.closest(".ct-item");
      const clear=()=>{target?.classList.remove("ct-target");target=null;};
      return {
        adjust(p){
          if(!active){
            if(Math.hypot(p.clientX-e.clientX,p.clientY-e.clientY)<5)return;
            active=true;el.setPointerCapture(e.pointerId);
          }
          p.preventDefault();
          const rect=rail.getBoundingClientRect();
          if(p.clientY>=rect.top&&p.clientY<=rect.bottom){
            if(p.clientX<rect.left+18)rail.scrollLeft-=12;
            if(p.clientX>rect.right-18)rail.scrollLeft+=12;
          }
          clear();const item=at(p);
          target=rail.contains(item)?item:area.contains(hit(p))?rail:null;
          target?.classList.add("ct-target");
        },
        finish(cancel,p){
          clear();
          if(!active||cancel)return;
          const blocker=ev=>{ev.preventDefault();ev.stopImmediatePropagation();};
          el.addEventListener("click",blocker,{once:true,capture:true});
          win.setTimeout(()=>el.removeEventListener("click",blocker,true),0);
          if(!area.contains(hit(p)))return;
          const dest=Array.from(rail.children).indexOf(at(p)),i=dest<0?clips.length-1:dest;
          if(id)add(id,i);else move(from,i);
        },
      };
    });
  }
  function removalButton(s){
    const remove=button("ct-remove-source","","",e=>{
      e.preventDefault();e.stopPropagation();
      if(e.detail>1 || disposed || locked || removeBusy || interaction || !gallery.contains(remove) ||
         sources.get(s.id)!==s || clips.some(c=>c.id===s.id))return;
      options.removeSource(s.id);
    });
    remove.dataset.removeSource=s.id;
    remove.innerHTML='<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M3 3L13 13M13 3L3 13"/></svg>';
    remove.onpointerdown=remove.onmousedown=remove.ondblclick=remove.onkeyup=e=>e.stopPropagation();
    remove.onkeydown=e=>{
      e.stopPropagation();
      if((e.repeat && (e.key==="Enter" || e.key===" ")) || ["Backspace","Delete"].includes(e.key))e.preventDefault();
    };
    return remove;
  }
  function syncRemovalButtons(){
    for(const remove of gallery.querySelectorAll(".ct-remove-source")){
      const card=remove.previousElementSibling, used=card.hasAttribute("data-cut-used");
      remove.disabled=used || locked || removeBusy;
      const hint=used?"타임라인 사용 중 · 이 영상을 사용한 컷을 모두 제거한 뒤 목록에서 삭제할 수 있습니다.":
        remove.disabled?"현재 목록에서 삭제할 수 없습니다.":"갤러리 목록에서 삭제 · 원본 파일 유지";
      remove.title=card.title+" · "+hint;
      remove.setAttribute("aria-label",remove.title);
    }
  }
  function galleryUI(appendFrom=0){
    stopWheel();
    const prior=gallery.scrollLeft;
    if (!appendFrom) {gallery.replaceChildren();sourceButtons.clear();selectedSource=null;}
    let i=0;
    for(const s of sources.values()){
      if (i++<appendFrom || s.timeline_only) continue;
      const el=button("ct-source","",title(s),()=>{
        // Even a source used in the current cut owns an independent full-range cursor.
        setTrimSide("");stop();normalView();
        picked=s.id;audition=true;auditionFrame=1;
        decorate();previewFrame();start();
        display("두 번 누르거나 타임라인으로 끌어 놓으면 새 컷으로 추가됩니다.");
      });
      el.dataset.source=s.id;el.style.setProperty("--ct-color",accent(s));
      sourceButtons.set(s.id,el);
      el.setAttribute("aria-pressed","false");
      const image=thumb(320);el.append(image);
      el.insertAdjacentHTML("beforeend",'<svg class="ct-used" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"><path d="M5 12l4.5 4.5L19 7"/></svg>');
      el.ondblclick=()=>add(s.id,clips.length?index:-1);
      el.onkeydown=e=>{if(e.shiftKey&&e.key==="Enter"){e.preventDefault();add(s.id,clips.length?index:-1);}};
      const card=node("div","ct-source-card");
      card.append(el);
      if(s.removable===true)card.append(removalButton(s));
      drag(el,null,s.id);gallery.append(card);poster(image,s,1);
    }
    if (gallery.querySelector(".ct-source")) gallery.querySelector(".ct-none")?.remove();
    else if (!gallery.children.length) {
      const hint=node("div","ct-none");
      hint.innerHTML=cutHint("gallery","영상 갤러리","영상을 연결하거나 오른쪽에서 불러오세요.");
      gallery.append(hint);
    }
    gallery.scrollLeft=prior;scrollState();
  }
  const clipWidth=c=>66+Math.min(32000,stepWidth*length(c));
  function sizeClip(slot,c){slot.style.width=clipWidth(c)+"px";}
  // Both trim handles change the source range. Only later cuts move in the edit.
  // Preserve an existing scroll position at the right end without offsetting frame 1.
  function restoreRailScroll(scrollLeft){
    if(!clips.length)return;
    let tail="";
    if(scrollLeft>0){
      const width=clips.reduce((sum,c)=>sum+clipWidth(c),railGap*(clips.length-1));
      tail="max(0px, calc(100% - "+(width-scrollLeft)+"px))";
    }
    rail.lastElementChild.style.marginRight=tail;
    rail.scrollLeft=scrollLeft;
  }
  function trim(c,left,n) {
    if(left)c.b=clamp(n,1,c.e);
    else c.e=clamp(n,c.b,source(c).frames);
    frame=left?c.b:c.e;
  }
  // Only an explicitly selected handle changes the meaning of the frame buttons.
  // Never persist this mode to a different clip, source, or workflow.
  function setTrimSide(side) {
    if (trimSide===side) return;
    trimSide=side;
    trimOrigin=side?current()[side]:0;
    play.title=side?"편집점 전후 1초 반복 · Space로 복귀":"재생 / 일시 정지";
    if (side) controls.dataset.trim=side;
    else controls.removeAttribute("data-trim");
    const name=side==="b"?"시작점":"끝점";
    for(const [btn,dir] of [[prev,"이전"],[next,"다음"]]){
      btn.title=side?`${name}을 ${dir} 프레임으로 이동`:`${dir} 프레임`;
      btn.setAttribute("aria-label",btn.title);
    }
    rail.querySelector('.ct-edge[aria-pressed="true"]')?.setAttribute("aria-pressed","false");
    if(side) rail.children[index]?.querySelector(side==="b"?".ct-in":".ct-out")?.setAttribute("aria-pressed","true");
  }
  function clearTrim() {
    if (!trimSide || interaction) return;
    setTrimSide("");
    if(current()){
      timeUI();
      display(`${label(source(current()))} · F${current().b} – F${current().e} · ${length(current())}f`);
    }
  }
  function selectEdge(i,left) {
    normalView();
    const c=clips[i], side=left?"b":"e";
    select(i,c[side],false);
    setTrimSide(side);
    timeUI();
    display(`${left?"시작":"끝"} F${frame} · ← → 1f · Shift 5f · Space 구간 반복`);
  }
  function updateTrim(slot,c,scrollLeft,dragging=false) {
    sizeClip(slot,c);
    const setTitle=(el,text)=>{el.title=text;el.setAttribute("aria-label",text);};
    setTitle(slot.querySelector(".ct-clip"),clipTitle(index,c));
    for(const left of [true,false])setTitle(slot.querySelector(left?".ct-in":".ct-out"),edgeTitle(c,left));
    restoreRailScroll(scrollLeft);
    slot.querySelector(".ct-caption small").textContent=`${length(c)}f`;
    summary();
    if (dragging) timeUI();
    else {wave(slot.querySelector(".ct-wave"),c);previewFrame();}
    const delta=c[trimSide]-trimOrigin;
    display(`${trimSide==="b"?"시작":"끝"} ${delta>0?"+":""}${delta}f · F${c.b} – F${c.e} · ${length(c)}f`);
  }
  // Keep the handle, decoder and other cuts mounted during repeated one-frame edits.
  function saveTrim(slot,c) {
    const s=source(c);
    const frames=[c.b,Math.round((c.b+c.e)/2),c.e];
    slot.querySelectorAll(".ct-film canvas").forEach((image,i)=>{
      if(image.dataset.frame!==JSON.stringify([s.id,frames[i],s.url]))poster(image,s,frames[i],c.g);
    });
    editTime=-Infinity;
    const timeline=getTimeline();
    editKey=JSON.stringify(timeline);
    options.change(timeline);
  }
  function nudgeTrim(delta,limit) {
    const c=current();
    if(locked||interaction||!trimSide||!c||audition)return;
    const left=trimSide==="b",old=c[trimSide];
    const n=clamp(limit??old+delta,left?1:c.b,left?c.e:source(c).frames);
    if(n===old)return;
    stop();normalView();remember();
    const scrollLeft=rail.scrollLeft;
    trim(c,left,n);
    const slot=rail.children[index];
    const focused=doc.activeElement;
    updateTrim(slot,c,scrollLeft);
    if((focused===prev || focused===next)&&focused.disabled)slot.querySelector(left?".ct-in":".ct-out").focus({preventScroll:true});
    reveal(rail,slot.querySelector(left?".ct-in":".ct-out"));
    saveTrim(slot,c);
  }
  const clipTitle=(i,c)=>`${i+1}번째 컷 · ${title(source(c),length(c))} · F${c.b} – F${c.e}`;
  const edgeTitle=(c,left)=>`${label(source(c))} · ${left?"시작":"끝"} F${left?c.b:c.e} · 드래그 또는 방향키`;
  function edge(slot,i,left){
    const cls=left?"ct-in":"ct-out",side=left?"b":"e",c=clips[i],s=source(c);
    const h=button("ct-edge "+cls,"",edgeTitle(c,left),e=>{
      if(!locked && !interaction && e.detail===0)selectEdge(i,left);
    });
    h.setAttribute("aria-pressed",String(i===index && trimSide===side));
    slot.append(h);h.disabled=locked;
    h.onkeydown=e=>{
      if(locked || interaction || e.altKey || e.ctrlKey || e.metaKey || !["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
      e.preventDefault();e.stopPropagation();
      if(index!==i || trimSide!==side)selectEdge(i,left);
      nudgeTrim((e.key==="ArrowRight"?1:-1)*(e.shiftKey?5:1),e.key==="Home"?1:e.key==="End"?s.frames:null);
    };
    pointer(h,(e,scale)=>{
      e.preventDefault();const before=snapshot(),start=left?c.b:c.e;
      const previous={picked,audition,auditionFrame};
      selectEdge(i,left);h.focus({preventScroll:true});h.setPointerCapture(e.pointerId);
      let lastX=e.clientX, pos=start, dragged=false, pending=0;
      const paintEdge=()=>{
        pending=0;
        wave(slot.querySelector(".ct-wave"),c);
        previewFrame();
      };
      const adjust=p=>{
        // Integrate movement in the current sensitivity only. Saturate at the
        // source bounds so reversing direction never has a dead zone.
        if(!dragged && Math.abs(p.clientX-e.clientX)<2)return;
        if(p.clientX===lastX)return;
        dragged=true;
        const old=frame;
        pos=clamp(pos+(p.clientX-lastX)/((p.shiftKey?5:stepWidth)*scale),
                  left?1:c.b,left?c.e:s.frames);
        lastX=p.clientX;
        trim(c,left,Math.round(pos));
        if(old===frame)return;
        updateTrim(slot,c,before.scrollLeft,true);
        if(!pending)pending=win.requestAnimationFrame(paintEdge);
      };
      return {adjust,finish(cancel,p){
        if(!cancel)adjust(p);
        if(pending){
          win.cancelAnimationFrame(pending);
          if(!cancel)paintEdge();
        }
        if(cancel) {
          setTrimSide("");
          clips=before.clips;index=before.index;frame=before.frame;
          ({picked,audition,auditionFrame}=previous);
          renderRail(before.scrollLeft);decorate();grade();previewFrame();display("구간 조절 취소");return;
        }
        if(frame!==start){remember(before);saveTrim(slot,c);}
      }};
    });
  }
  function renderRail(scrollLeft=rail.scrollLeft) {
    // Usage follows the full edit, independently of the preview selection.
    const used=new Set(clips.map(c=>c.id));
    for(const card of gallery.querySelectorAll(".ct-source")){
      const active=used.has(card.dataset.source);
      card.toggleAttribute("data-cut-used",active);
      card.setAttribute("aria-label",active ? card.title+" · 타임라인 사용 중" : card.title);
    }
    syncRemovalButtons();
    marker.remove();
    rail.replaceChildren();
    if(!clips.length) {
      const available=sources.has(picked) && !sources.get(picked).timeline_only;
      const drop=available ? button("ct-drop","","선택한 영상 추가",()=>add(picked,-1)) : node("div","ct-drop");
      if (available) drop.disabled=locked;
      drop.innerHTML=cutHint("timeline",available?"선택한 영상 추가":"편집할 컷이 없습니다",
        available?"여기를 누르거나 갤러리에서 영상을 끌어 놓으세요.":"갤러리에 영상을 불러온 뒤 이곳으로 끌어 놓으세요.");
      rail.append(drop);
    }
    clips.forEach((c,i)=>{
      const s=source(c);
      const slot=node("div","ct-item");sizeClip(slot,c);
      slot.style.setProperty("--ct-color",accent(s));
      const clip=button("ct-clip","",clipTitle(i,c),()=>{
        normalView();select(i);start();
      });
      clip.setAttribute("aria-pressed","false");
      const head=node("span","ct-caption"),film=node("span","ct-film"),shape=node("canvas","ct-wave");
      head.append(node("b","",label(s)),node("small","",`${length(c)}f`));
      shape.width=256;shape.height=36;wave(shape,c);
      for(const f of [c.b,Math.round((c.b+c.e)/2),c.e]){
        const image=thumb();film.append(image);poster(image,s,f,c.g);
      }
      clip.append(head,film,shape);drag(clip,i);
      const del=button("ct-delete","×",label(s)+" · 타임라인에서만 삭제",()=>remove(i));
      del.disabled=locked;
      slot.append(clip,del);rail.append(slot);
      edge(slot,i,true);edge(slot,i,false);
    });
    restoreRailScroll(scrollLeft);summary();
    void prepareWaves();
  }

  function step(dir) {
    if (!preview())return;
    stop();
    if (audition) {auditionFrame=clamp(auditionFrame+dir,1,preview().frames);previewFrame();return;}
    let i=index,n=frame+dir;
    while(i>0 && n<clips[i].b){n=clips[i-1].e+1-(clips[i].b-n);i--;}
    while(i+1<clips.length && n>clips[i].e){n=clips[i+1].b+n-clips[i].e-1;i++;}
    if(i!==index)select(i,n);
    else {frame=clamp(n,current().b,current().e);previewFrame();}
  }
  function jump(key){
    if(!preview()||interaction)return;
    stop();clearTrim();normalView();
    const end=key==="End"||key==="ArrowDown";
    if(audition){
      auditionFrame=end?preview().frames:1;previewFrame();return;
    }
    if(key==="Home")select(0);
    else if(key==="ArrowUp")select(frame>current().b?index:Math.max(0,index-1));
    else if(key==="ArrowDown" && index+1<clips.length)select(index+1);
    else select(clips.length-1,clips.at(-1).e);
  }
  function normalView() { if(view().mode==="boundary")q('[data-view="graded"]')?.click(); }
  load.onclick=()=>{if(!locked){stop();options.browse();}};
  listen(refreshButton,"click",()=>{if(!refreshButton.disabled)options.refresh();});
  function stepPreview(dir) {if (!interaction) {clearTrim();normalView();step(dir);}}
  const stepControl=dir=>trimSide?nudgeTrim(dir):stepPreview(dir);
  prev.onclick=()=>stepControl(-1);next.onclick=()=>stepControl(1);
  // Each click already applied one frame. Keep double clicks out of Flow.
  for (const btn of [prev,next]) listen(btn,"dblclick",e=>e.stopPropagation());
  play.onclick=()=>{
    if(playing){stop();return;}
    if(!preview()||interaction)return;
    normalView();
    if(trimSide){reviewEdit();return;}
    if (audition) {
      if (auditionFrame===preview().frames)auditionFrame=1;
      previewFrame();start();return;
    }
    if (index===clips.length-1&&frame===current().e)select(0);
    else {audition=false;picked=current().id;decorate(true);previewFrame();}
    start();
  };
  split.onclick=()=>{
    if(locked||!current()||frame<=current().b||audition)return;
    remember();const c=current();
    clips.splice(index+1,0,{...copy(c),b:frame});c.e=frame-1;index++;
    commit(`F${frame}에서 분할`);
  };
  mute.onclick=()=>{
    if(locked||!current()||audition)return;
    remember();current().mute=!current().mute;commit(current().mute?"음소거 · 원본 파형 유지":"음소거 해제");
  };
  scrub.oninput=()=>{
    if(!preview())return;
    const secondsAt=scrub.valueAsNumber/1000000;
    clearTrim();normalView();
    if (audition) {
      stop();auditionFrame=clamp(1+Math.floor((secondsAt+.0000005)*preview().fps),1,preview().frames);
      previewFrame();return;
    }
    const i=elapsed.findLastIndex(t=>t<=secondsAt+.0000005);
    const f=clips[i].b+Math.floor((secondsAt-elapsed[i]+.0000005)*length(clips[i])/cutSeconds(i));
    if (index===i && !audition) {stop();frame=clamp(f,clips[i].b,clips[i].e);previewFrame();}
    else select(i,f);
  };
  listen(root,"keydown",e=>{
    if (e.defaultPrevented||interaction||e.altKey||e.isComposing)return;
    const inEditor=e.target.closest("[data-cut-gallery],[data-cut-transport],[data-cut-timeline],.ct-scrub");
    const key=e.key.toLowerCase();
    if(e.ctrlKey||e.metaKey) {
      if(key!=="z"||(!inEditor&&!e.target.closest("[data-cut-copy],.cl-grade,.cl-screen"))||
         e.target.closest("textarea,input:not([type=range]),[contenteditable=true]"))return;
      undo(e.shiftKey);
    }
    else if(!inEditor||e.target.closest("input,select,textarea,[contenteditable=true]"))return;
    // Tab focus on a gallery button does not activate a source. Keep
    // timeline shortcuts and Flow deletion away from that button.
    else if(!audition && bar.contains(e.target)){
      if(key==="delete"||key==="backspace")e.preventDefault();
      e.stopPropagation();
      return;
    }
    else if(key==="escape"&&(trimSide||review)){
      stop();clearTrim();
      rail.querySelector(".ct-selected .ct-clip")?.focus({preventScroll:true});
    }
    else if((key===" "||e.code==="Space") && (trimSide||e.target.closest(".ct-clip,.ct-source[aria-pressed=true]"))){
      if(!e.repeat)play.click();
    }
    else if(key==="arrowup"||key==="arrowdown")jump(e.key);
    else if(key==="delete"&&current()&&!audition)remove(index);
    else if(key==="s")split.click();
    else if(key==="arrowleft"||key==="arrowright"){
      const dir=key==="arrowleft"?-1:1;
      if (e.shiftKey&&!trimSide&&!audition)move(index,index+dir);else stepControl(dir*(e.shiftKey?5:1));
    }
    else if((key==="i"||key==="o")&&!locked&&current()&&!audition){
      remember();trim(current(),key==="i",frame);commit(`${length(current())}f · 원본 유지`);
    }
    else return;
    e.preventDefault();e.stopPropagation();
  });
  function resetMedia(){
    trimSeek=null;
    stop();cancelCube();waveAbort?.abort();waveAbort=null;sampleDone?.();
    release(sampler);release(video);release(spare);video=spare=sampler=null;
    sampleKey="";clearBoundary();posters.clear();pending.clear();
  }
  let editTime=-Infinity;
  function setGrade(g){
    if (!locked && !audition && current()){
      const value=hmbColorLUTSettings(g);
      if (JSON.stringify(value)!==JSON.stringify(current().g)){
        stop();
        const now=win.performance.now();
        if (now-editTime>450)remember();
        editTime=now;current().g=value;editKey=JSON.stringify(clips);
        draw();
      }
    }
    return getTimeline();
  }
  function copyGrade(){
    if(locked || audition || !current())return;
    remember();for(const c of clips)c.g=copy(current().g);
    commit(`${clips.length}컷에 색 복사 · 이후 컷별 조정 가능`);
  }
  function restoreSelectedGrade(state) {
    if (current() && !audition) state.settings = hmbColorLUTSettings(current().g);
  }
  // A new MOV can acquire a browser preview after its card is appended.
  // Refresh just that poster if nothing used by playback or the edit changed.
  function updateBackgroundPreviews(rows,nextGallery) {
    if (!sources.size || rows.length !== sources.size) return false;
    const previous = JSON.parse(galleryKey), updates = new Map();
    if (previous.length !== rows.length) return false;
    for (const [i,row] of rows.entries()) {
      if (row.url === previous[i].url) continue;
      const url = sourceUrl(row);
      if (!url || row.id === picked || clips.some(c => c.id === row.id)) return false;
      previous[i].url = row.url;
      updates.set(row.id,url);
    }
    if (!updates.size || JSON.stringify(previous) !== nextGallery) return false;
    for (const [id,url] of updates) sources.get(id).url = url;
    for (const card of gallery.querySelectorAll(".ct-source")) {
      const id = card.dataset.source;
      if (updates.has(id)) poster(card.querySelector("canvas"),sources.get(id),1);
    }
    return true;
  }
  // Wait for the host's revised gallery. Removing unrelated cards must not
  // detach the current player or interrupt a trim, an audition or a cut.
  function pruneBackgroundSources(rows,nextGallery){
    if(!rows.some(row=>!row.timeline_only) || rows.length>=sources.size || interaction)return false;
    const ids=new Set(rows.map(row=>row.id));
    if(!ids.has(picked) || clips.some(c=>!ids.has(c.id)))return false;
    const previous=JSON.parse(galleryKey);
    if(previous.length!==sources.size || JSON.stringify(previous.filter(row=>ids.has(row.id)))!==nextGallery)return false;
    stopWheel();
    for(const card of gallery.querySelectorAll(".ct-source")){
      if(!ids.has(card.dataset.source)){
        sourceButtons.delete(card.dataset.source);
        card.parentElement.remove();
      }
    }
    for(const id of sources.keys())if(!ids.has(id))sources.delete(id);
    scrollState();
    return true;
  }
  // Renumbering can leave the media and edit byte-for-byte unchanged.
  // Repaint retained cards and every occurrence of a clip in place.
  function syncShotColors(shots){
    if (shots.length===shotNumbers.size && shots.every(s=>shotNumbers.get(s.shot_uuid)===s.number)) return;
    shotNumbers=new Map(shots.map(s=>[s.shot_uuid,s.number]));
    for(const [id,button] of sourceButtons){
      const s=sources.get(id);
      if(s) button.style.setProperty("--ct-color",accent(s));
    }
    rail.querySelectorAll(".ct-item").forEach((item,i)=>{
      const s=source(clips[i]);
      if(s) item.style.setProperty("--ct-color",accent(s));
    });
  }
  function sync(state,disabled=false,removalBlocked=false){
    if (disposed)return;
    syncShotColors(state.shot_catalog?.shots || []);
    const rows=state.gallery||[], edits=normalizedClips(state.timeline||[]);
    const nextScope=JSON.stringify([state.project_id,state.shot?.channel_uuid,state.shot?.shot_uuid]);
    const nextGallery=JSON.stringify(rows), nextEdit=JSON.stringify(edits);
    const changed=scope!==nextScope;
    const background=!changed && nextGallery!==galleryKey && editKey===nextEdit && clips.length===edits.length;
    const pruned=background && pruneBackgroundSources(rows,nextGallery);
    if (pruned || (background && updateBackgroundPreviews(rows,nextGallery))) {
      galleryKey=nextGallery;
    }
    const refresh=changed||nextGallery!==galleryKey;
    // Gallery workers publish in batches. Only an exact extension of the
    // existing, valid list can leave the active edit and decoders untouched.
    const appendFrom=!changed && editKey===nextEdit && clips.length===edits.length &&
      sources.size>0 && rows.length>sources.size && JSON.stringify(rows.slice(0,sources.size))===galleryKey
      ? sources.size : 0;
    const adopt=(refresh&&!appendFrom)||editKey!==nextEdit;
    if (adopt||disabled) interaction?.cancel();
    const previousTrim=trimSide && source(current());
    const restoreEdgeFocus=adopt && trimSide && rail.contains(doc.activeElement);
    if (refresh){
      const old=sources;
      if (!appendFrom) {resetMedia();sources=new Map();}
      for(let n=appendFrom;n<rows.length;n++){
        const row=rows[n];
        if (!row?.id || sources.has(row.id))continue;
        const fps=row.fps>0?row.fps:24,frames=Math.round(row.frames||row.duration*fps);
        if (!Number.isSafeInteger(frames)||frames<1)continue;
        const url=sourceUrl(row), cached=old.get(row.id);
        const peaks=row.peaks?.length ? row.peaks : !changed && url===cached?.url ? cached?.peaks : null;
        sources.set(row.id,{...row,fps,frames,url,fallbackNumber:(n%5)+1,peaks});
      }
      galleryUI(appendFrom);
      scope=nextScope;galleryKey=nextGallery;
    }
    const invalidClip=c=>!source(c)||!Number.isInteger(c.b)||!Number.isInteger(c.e)||c.b<1||c.e<c.b||c.e>source(c).frames;
    const invalid=edits.some(invalidClip);
    const readOnly=disabled||invalid;
    const lockChanged=locked!==readOnly;
    const removeBusyChanged=removeBusy!==removalBlocked;
    removeBusy=removalBlocked;
    locked=readOnly;load.disabled=refreshButton.disabled=disabled;
    // A catalog-only refresh must not rewind an edit or make Undo depend
    // on a source that no longer exists in this workspace.
    const sameEdit=!changed && !invalid && editKey===nextEdit && clips.length===edits.length;
    // A refresh can change poster URLs or labels while the user nudges an
    // edge. Retain it only for the same valid edit and the same source frames.
    if (trimSide && (adopt || readOnly)) {
      const nextSource=source(current());
      if (readOnly || !sameEdit || !previousTrim || !nextSource || previousTrim.path!==nextSource.path ||
          previousTrim.frames!==nextSource.frames || previousTrim.fps!==nextSource.fps) setTrimSide("");
    }
    if(adopt||pruned){
      history=sameEdit ? history.filter(snapshot=>!snapshot.clips.some(invalidClip)) : [];
      if(!sameEdit||redoStack.some(entry=>entry.clips.some(invalidClip)))redoStack.length=0;
    }
    if(adopt){
      stop();editTime=-Infinity;
      audition=Boolean(sameEdit && audition && sources.has(picked) && !sources.get(picked).timeline_only);
      if (audition) auditionFrame=clamp(auditionFrame,1,sources.get(picked).frames);
      clips=invalid ? [] : copy(edits);editKey=nextEdit;
      index=changed?0:clamp(index,0,Math.max(0,clips.length-1));
      if (!audition) picked=current()?.id || gallery.querySelector(".ct-source")?.dataset.source || "";
      frame=sameEdit && current() ? clamp(frame,current().b,current().e) : current()?.b||1;
      if (!trimSide) display(invalid?"타임라인 원본과 프레임 범위를 확인하세요.":clips.length?"양끝 드래그 · I / O 시작과 끝 · S 분할 · Ctrl+Z 취소":"");
    }
    if (adopt||lockChanged){
      if(locked)stop();
      renderRail(sameEdit?undefined:0);decorate();previewFrame();
      if (restoreEdgeFocus && trimSide) rail.querySelector('.ct-edge[aria-pressed="true"]')?.focus({preventScroll:true});
    }else if(appendFrom||removeBusyChanged) syncRemovalButtons();
    // The host synchronizes its controls immediately after this method.
    restoreSelectedGrade(state);
  }
  function cleanup(){
    if(disposed)return;
    interaction?.cancel();disposed=true;life.abort();resize?.disconnect();resetMedia();
    stopWheel();
    if(drawId)win.cancelAnimationFrame(drawId);
    renderer?.dispose();grades.clear();sources.clear();sourceButtons.clear();selectedSource=null;
    history=[];redoStack.length=0;clips=[];
    root.removeAttribute("data-cut-preview-active");root.removeAttribute("data-cut-boundary");
  }
  return {sync,restoreSelectedGrade,setGrade,copyGrade,stop,draw,stepPreview,jump,clearTrim,cleanup,getTimeline,hasCuts:()=>clips.length>0,getIndex:()=>index,isAuditioning:()=>audition};
}
