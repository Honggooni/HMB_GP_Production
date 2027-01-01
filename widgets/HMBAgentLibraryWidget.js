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
          if (rootToken.test(cleanSelector) || cleanSelector.includes(":root")) return cleanSelector.replaceAll(":root", root);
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
  return String(markup || "").replace(/<style>([\s\S]*?)<\/style>/g, (_match, css) => `<style>${hmbScopeWidgetCss(css, rootSelector)}</style>`);
}

function hmbAgentEscape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

const HMB_AGENT_EXECUTION_STAGES = Object.freeze({
  source_wait: "소스 준비 중…", policy_verify: "정책 검증 중…",
  policy_bootstrap: "최초 정책 준비 중…", prompt_prepare: "프롬프트 준비 중…",
  native_prepare: "모델 요청 준비 중…", media_prepare: "참고 미디어 준비 중…",
  inference: "모델 응답 대기 중…", finalize: "결과 정리 중…", complete: "",
});
function hmbAgentPublicProgress(raw) {
  const stage = Object.hasOwn(HMB_AGENT_EXECUTION_STAGES, String(raw?.execution_stage || "")) ? raw.execution_stage : "";
  const elapsed = Number(raw?.execution_elapsed_seconds);
  return {execution_stage: stage, execution_elapsed_seconds: Number.isFinite(elapsed) && elapsed >= 0 ? Math.min(elapsed, 86400) : 0};
}
export function hmbAgentProgressLabel(raw, fallback = "") {
  const progress = hmbAgentPublicProgress(raw);
  const label = HMB_AGENT_EXECUTION_STAGES[progress.execution_stage] || fallback;
  return label;
}

function hmbAgentCatalog(value) {
  const source = value && typeof value === "object" && !Array.isArray(value) ? value : {};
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
  for (const raw of source.shots) {
    const shotUuid = String(raw?.shot_uuid || "").trim().slice(0, 128);
    const number = Number(raw?.number);
    const name = String(raw?.name || "").trim().replace(/\s+/g, " ").slice(0, 128);
    const revision = Number(raw?.revision);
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

export function hmbAgentState(props) {
  const raw = props?.value ?? props?.parameterValue ?? props?.defaultValue;
  const state = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  const shot = state.shot && typeof state.shot === "object" ? state.shot : {};
  const shotUuid = String(shot.shot_uuid || "").trim().slice(0, 128);
  const channelUuid = String(shot.channel_uuid || "").trim().slice(0, 128);
  const bound = Boolean(shotUuid && channelUuid);
  const catalog = hmbAgentCatalog(state.shot_catalog);
  const manualRaw=state.manual_rebind && typeof state.manual_rebind==="object" ? state.manual_rebind : {};
  const manual=/^[0-9a-f]{64}$/.test(String(manualRaw.expected_source_digest || "")) ? {
    required:manualRaw.required===true,status:String(manualRaw.status || ""),reason:String(manualRaw.reason || ""),
    error:String(manualRaw.error || ""),request_id:String(manualRaw.request_id || ""),
    source_node_name:String(manualRaw.source_node_name || ""),backup_path:String(manualRaw.backup_path || ""),
    expected_source_digest:String(manualRaw.expected_source_digest)} : null;
  const catalogMatchesChannel = manual?.required || !bound || catalog.channel_uuid === channelUuid;
  const selected = bound && catalogMatchesChannel
    ? (catalog.shots || []).find((item) => item.shot_uuid === shotUuid) || null
    : null;
  const executionPhase = ["authorizing", "preparing", "running"].includes(
    String(state.execution_phase || "").trim().toLowerCase(),
  ) ? String(state.execution_phase).trim().toLowerCase() : "";
  return {
    schema: "hmb-agent-ui", schema_version: 2, native_agent: true,
    policy_vault: "sealed", policy_injection: "runtime_only", output_sanitizer: true,
    execution_phase: executionPhase,
    ...hmbAgentPublicProgress(state),
    execution_mode: state.execution_mode === "only" ? "only" : "shot",
    shot_manager: state.execution_mode !== "only",
    shot_editor_expanded: true,
    shot_states: Object.fromEntries(Object.entries(state.shot_states || {}).filter(([, value]) => ["preparing", "running", "succeeded", "failed", "cancelled"].includes(value))),
    shot_catalog: catalogMatchesChannel ? catalog : {},
    ...(manual ? {manual_rebind:manual} : {}),
    shot: {
      channel_uuid: selected ? channelUuid : "",
      shot_uuid: selected ? selected.shot_uuid : "",
      number: selected ? selected.number : 1,
      name: selected ? selected.name : "샷 선택",
    },
  };
}

export function hmbAgentShotOptions(state) {
  const catalog = state?.shot_catalog && typeof state.shot_catalog === "object"
    ? state.shot_catalog : {};
  const options = [];
  // This bounded catalog arrived in widget props only after Python reconciled
  // the exact same-flow publisher. Process-global browser events are never an
  // option source and can therefore not cross-adopt a cloned Flow.
  if (
    catalog.channel_uuid
    && (!state.shot.channel_uuid || catalog.channel_uuid === state.shot.channel_uuid)
  ) {
    for (const shot of catalog.shots || []) {
      options.push({ key: `${catalog.channel_uuid}\u001f${shot.shot_uuid}`, channel_uuid: catalog.channel_uuid, ...shot, only: false });
    }
  }
  return options;
}

export const HMB_JEWEL_NIGHT_SHOT_PALETTE = Object.freeze({
  1: "#F472B6",
  2: "#3B82F6",
  3: "#10B981",
  4: "#8B5CF6",
  5: "#EAB308",
});

export function hmbAgentPaletteShotNumber(state) {
  const current = state?.shot && typeof state.shot === "object" ? state.shot : {};
  const catalog = state?.shot_catalog && typeof state.shot_catalog === "object"
    ? state.shot_catalog : {};
  if (!current.channel_uuid || !current.shot_uuid || catalog.channel_uuid !== current.channel_uuid) return 1;
  const exact = (catalog.shots || []).find((shot) => (
    shot.shot_uuid === current.shot_uuid && shot.number === current.number
  ));
  return exact && HMB_JEWEL_NIGHT_SHOT_PALETTE[exact.number] ? exact.number : 1;
}

export function hmbAgentShotAccent(state) {
  return HMB_JEWEL_NIGHT_SHOT_PALETTE[hmbAgentPaletteShotNumber(state)];
}

function hmbAgentShotOptionLabel(item) {
  return `${String(item.number).padStart(2, "0")} · ${item.name || `Shot ${item.number}`}`;
}

function hmbAgentShotOptionsMarkup(state) {
  const options = hmbAgentShotOptions(state);
  const current = state.shot.channel_uuid && state.shot.shot_uuid
    ? `${state.shot.channel_uuid}\u001f${state.shot.shot_uuid}`
    : "";
  return options.map((item) => {
    const label = hmbAgentShotOptionLabel(item);
    return `<option value="${hmbAgentEscape(item.key)}"${item.key === current ? " selected" : ""}>${hmbAgentEscape(label)}</option>`;
  }).join("");
}

export function hmbSyncAgentShotSelect(select, state) {
  if (!select) return false;
  const desired = hmbAgentShotOptions(state).map((item) => ({
    value: item.key,
    label: hmbAgentShotOptionLabel(item),
  }));
  const current = Array.from(select.options || []);
  const changed = current.length !== desired.length || desired.some((item, index) => {
    const option = current[index];
    return !option
      || String(option.value) !== item.value
      || String(option.textContent ?? option.text ?? "") !== item.label;
  });
  if (changed) select.innerHTML = hmbAgentShotOptionsMarkup(state);
  const expected = state.shot.channel_uuid && state.shot.shot_uuid
    ? `${state.shot.channel_uuid}\u001f${state.shot.shot_uuid}`
    : "";
  if (String(select.value || "") !== expected) select.value = expected;
  return changed;
}

function hmbAgentSetAttribute(element, name, value) {
  if (element?.getAttribute?.(name) !== String(value)) element?.setAttribute?.(name, String(value));
}

function hmbSetAgentStatus(container, message = "", detail = "") {
  const status = container?.querySelector?.(".agent-publication-status");
  if (!status) return false;
  const nextText = String(message || "");
  if (status.textContent !== nextText) status.textContent = nextText;
  hmbAgentSetAttribute(status, "title", message ? String(detail?.message || detail || message) : "");
  return true;
}

function hmbAgentExecutionStatus(phase) {
  return ({
    authorizing: "정책 확인 중…",
    preparing: "프롬프트 준비 중…",
    running: "Agent 실행 중…",
  })[String(phase || "")] || "";
}

function hmbAgentDashboardStatus(state) {
  return hmbAgentProgressLabel(state, hmbAgentExecutionStatus(state.execution_phase))
    || (!state.shot_manager || state.shot.shot_uuid ? "" : "ImageAsset 샷이 연결된 HMBPrompt를 선택하세요");
}

export function hmbAgentWidgetHeight(state) { return state?.manual_rebind?.required ? 144 : 64; }

function renderAgentDashboard(state, container) {
  const paletteShotNumber = hmbAgentDisplayShotNumber(container, state);
  const executionStatus = hmbAgentDashboardStatus(state);
  const height = hmbAgentWidgetHeight(state);
  return `
    <style>
      .hmb-agent-dashboard .agent-mode{color:inherit;background:#161826;border:1px solid var(--hmb-shot-line);border-radius:5px;flex:0 0 clamp(100px,25cqw,182px);width:clamp(100px,25cqw,182px);height:40px;padding:0 10px;font-weight:700;text-overflow:ellipsis}
      .hmb-agent-dashboard .agent-only-run{width:32px;height:32px;flex:none;border:1px solid var(--hmb-shot-line);border-radius:6px;background:#161826;color:inherit;cursor:pointer}
      .hmb-agent-dashboard .agent-only-run[hidden]{display:none}
      .hmb-agent-dashboard :is(button,input,select,textarea):not([data-hmb-native-identity] *):not([data-hmb-native-actions] *){font-family:inherit}
      .hmb-agent-dashboard{--hmb-shot-accent:#F472B6;--hmb-shot-rgb:244,114,182;--hmb-shot-deep:#BE185D;--hmb-shot-soft:#FBCFE8;--hmb-shot-line:rgba(244,114,182,.48);--hmb-shot-glow:rgba(244,114,182,.2);--hmb-bg-top:#0b1020;--hmb-bg-bottom:#060912;--hmb-line:var(--hmb-shot-line);--hmb-accent:var(--hmb-shot-accent);--hmb-highlight:var(--hmb-shot-soft);--hmb-text:#e6edf7;--hmb-muted:#8fa3b8;--hmb-haze:var(--hmb-shot-glow);--hmb-head-wash:rgba(var(--hmb-shot-rgb),.22);--hmb-mark-bg:rgba(var(--hmb-shot-rgb),.12);--hmb-mark-line:var(--hmb-shot-line);--hmb-mark-glow:var(--hmb-shot-glow);--hmb-chip-bg:rgba(var(--hmb-shot-rgb),.18);--hmb-chip-line:var(--hmb-shot-line);--hmb-chip-text:var(--hmb-shot-soft);--hmb-chip-glow:var(--hmb-shot-glow);--hmb-status-error:#FB7185;--hmb-status-warning:#FBBF24;--hmb-status-success:#34D399;container-type:inline-size;position:relative;width:100%;height:64px;overflow:hidden;border:1px solid var(--hmb-line);border-radius:11px;background:radial-gradient(circle at 8% -42%,var(--hmb-haze),transparent 54%),linear-gradient(90deg,var(--hmb-head-wash),rgba(14,23,38,.95) 46%,var(--hmb-bg-bottom));color:var(--hmb-text);box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 8px 24px rgba(0,0,0,.24),0 0 18px var(--hmb-chip-glow);font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;box-sizing:border-box;user-select:none}
      .hmb-agent-dashboard[data-shot-number="2"]{--hmb-shot-accent:#3B82F6;--hmb-shot-rgb:59,130,246;--hmb-shot-deep:#1D4ED8;--hmb-shot-soft:#DBEAFE;--hmb-shot-line:rgba(59,130,246,.5);--hmb-shot-glow:rgba(59,130,246,.2)}
      .hmb-agent-dashboard[data-shot-number="3"]{--hmb-shot-accent:#10B981;--hmb-shot-rgb:16,185,129;--hmb-shot-deep:#047857;--hmb-shot-soft:#D1FAE5;--hmb-shot-line:rgba(16,185,129,.5);--hmb-shot-glow:rgba(16,185,129,.2)}
      .hmb-agent-dashboard[data-shot-number="4"]{--hmb-shot-accent:#8B5CF6;--hmb-shot-rgb:139,92,246;--hmb-shot-deep:#6D28D9;--hmb-shot-soft:#EDE9FE;--hmb-shot-line:rgba(139,92,246,.5);--hmb-shot-glow:rgba(139,92,246,.2)}
      .hmb-agent-dashboard[data-shot-number="5"]{--hmb-shot-accent:#EAB308;--hmb-shot-rgb:234,179,8;--hmb-shot-deep:#A16207;--hmb-shot-soft:#FEF3C7;--hmb-shot-line:rgba(234,179,8,.5);--hmb-shot-glow:rgba(234,179,8,.2)}
      .hmb-agent-dashboard *{box-sizing:border-box;min-width:0}.hmb-agent-dashboard .agent-topbar{position:relative;height:100%;display:flex;align-items:center;gap:11px;padding:8px 13px}.hmb-agent-dashboard .agent-topbar::after{content:"";position:absolute;right:13px;bottom:0;left:13px;height:1px;background:linear-gradient(90deg,var(--hmb-accent),var(--hmb-highlight),transparent);opacity:.32}.hmb-agent-dashboard .agent-mark{flex:0 0 35px;width:35px;height:35px;display:grid;place-items:center;overflow:hidden;border:1px solid var(--hmb-mark-line);border-radius:8px;background:linear-gradient(145deg,var(--hmb-mark-bg),rgba(5,9,16,.86));color:var(--hmb-accent);box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 0 12px var(--hmb-mark-glow);font-size:10px;font-weight:950;letter-spacing:.08em}.hmb-agent-dashboard .agent-heading{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:3px;overflow:hidden}.hmb-agent-dashboard .agent-heading b,.hmb-agent-dashboard .agent-heading span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.hmb-agent-dashboard .agent-heading b{color:var(--hmb-text);font-size:15px;font-weight:850;line-height:1;letter-spacing:.01em}.hmb-agent-dashboard .agent-heading span{color:var(--hmb-muted);font-size:9px;font-weight:650;line-height:1;letter-spacing:.055em}.hmb-agent-dashboard .agent-publication-status{flex:0 1 190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--hmb-status-error);font-size:8px;font-weight:800;text-align:right}.hmb-agent-dashboard[data-execution-phase]:not([data-execution-phase=""]) .agent-publication-status{color:var(--hmb-status-warning)}.hmb-agent-dashboard .agent-publication-status:empty{display:none}.hmb-agent-dashboard .agent-shot-select{flex:0 1 210px;width:210px;height:29px;margin-left:auto;padding:0 28px 0 10px;border:1px solid var(--hmb-chip-line);border-radius:7px;outline:none;background:linear-gradient(180deg,rgba(255,255,255,.04),transparent),var(--hmb-chip-bg);color:var(--hmb-chip-text);box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 0 12px var(--hmb-chip-glow);font:inherit;font-size:10px;font-weight:850;letter-spacing:.035em}.hmb-agent-dashboard .agent-shot-select:focus{border-color:var(--hmb-accent);box-shadow:0 0 0 2px var(--hmb-mark-glow)}.hmb-agent-dashboard .agent-shot-select option{background:#0b1020;color:var(--hmb-text)}
      @container(max-width:420px){.hmb-agent-dashboard .agent-shot-select{flex-basis:120px;width:120px}}@container(max-width:280px){.hmb-agent-dashboard .agent-heading span{display:none}.hmb-agent-dashboard .agent-heading b{font-size:13px}}
      /* Match the Prompt header while preserving the existing selector position and responsive width. */
      .hmb-agent-dashboard .agent-heading b{font-size:15px;font-weight:800;letter-spacing:.01em;line-height:normal}
      .hmb-agent-dashboard .agent-shot-select{height:44px;font-size:13px;font-weight:800;line-height:normal}
      .hmb-agent-dashboard .agent-topbar{height:64px}
      .hmb-agent-dashboard .agent-rebind-panel{display:none;padding:0 12px 10px;gap:6px;flex-wrap:wrap;align-items:center;font-size:10px;color:var(--hmb-text)}
      .hmb-agent-dashboard .agent-rebind-panel>span{flex:1 0 100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#FBBF24}
      .hmb-agent-dashboard .agent-rebind-select{flex:1;min-width:100px;height:32px;border:1px solid var(--hmb-chip-line);border-radius:6px;background:#0b1020;color:var(--hmb-text)}
      .hmb-agent-dashboard .agent-rebind-confirm{height:32px;border:1px solid var(--hmb-chip-line);border-radius:6px;background:var(--hmb-chip-bg);color:var(--hmb-text);padding:0 10px}
      .react-flow__node:has(.hmb-agent-dashboard) [data-parameter-name^="HMB_AGENT_SHOT_ROW_"] .nodrag.justify-end:has(> button:only-child > svg):has(+ .widget-container),
      .nodrag.justify-end:has(> button:only-child > svg):has(+ .widget-container > .hmb-agent-dashboard.hmb-agent-shot-accordion){display:none!important}
      .hmb-agent-dashboard .agent-shot-row{--hmb-shot-accent:#F472B6;--row-rgb:244,114,182;display:flex;align-items:center;gap:6px;height:42px;border-top:1px solid rgba(var(--row-rgb),.35);background:linear-gradient(90deg,rgba(var(--row-rgb),.12),transparent);border-radius:5px}
      .hmb-agent-dashboard .agent-shot-row[data-shot-number="2"]{--hmb-shot-accent:#3B82F6;--row-rgb:59,130,246}.hmb-agent-dashboard .agent-shot-row[data-shot-number="3"]{--hmb-shot-accent:#10B981;--row-rgb:16,185,129}.hmb-agent-dashboard .agent-shot-row[data-shot-number="4"]{--hmb-shot-accent:#8B5CF6;--row-rgb:139,92,246}.hmb-agent-dashboard .agent-shot-row[data-shot-number="5"]{--hmb-shot-accent:#EAB308;--row-rgb:234,179,8}
      .hmb-agent-dashboard .agent-shot-row[data-active="true"]{box-shadow:inset 3px 0 var(--hmb-shot-accent);background:linear-gradient(90deg,rgba(var(--row-rgb),.23),rgba(var(--row-rgb),.04))}
      .hmb-agent-dashboard .agent-shot-tab{flex:1;display:flex;align-items:center;gap:10px;height:100%;padding:4px 8px;border:0;background:transparent;color:var(--hmb-text);text-align:left;font:inherit;font-size:11px}
      .hmb-agent-dashboard .agent-row-number{width:29px;height:29px;display:grid;place-items:center;border:1px solid var(--hmb-shot-accent);border-radius:7px;color:var(--hmb-shot-accent);font-weight:850}
      .hmb-agent-dashboard .agent-shot-tab{min-width:0}
      .hmb-agent-dashboard .agent-row-number{flex:none}
      .hmb-agent-dashboard .agent-shot-tab b,.hmb-agent-dashboard .agent-row-status{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .hmb-agent-dashboard .agent-shot-reset{flex:0 0 62px;height:27px;padding:0;white-space:nowrap;border:1px solid rgba(var(--row-rgb),.48);border-radius:6px;background:rgba(var(--row-rgb),.1);color:#e6edf7;font-weight:700;font-size:11px}
      .hmb-agent-dashboard .agent-shot-reset:enabled:hover{background:rgba(var(--row-rgb),.25)}
      .hmb-agent-dashboard .agent-shot-indicator{flex:0 0 101px;min-width:0;display:flex;align-items:center;justify-content:flex-end;gap:6px;height:100%;padding:0 4px;border:0;background:transparent;color:var(--hmb-muted);font-size:10px}
      .hmb-agent-dashboard .agent-row-chevron{flex:none}
      .hmb-agent-dashboard .agent-shot-run{flex:0 0 29px;height:29px;margin-right:6px;border:1px solid rgba(var(--row-rgb),.5);border-radius:7px;background:rgba(var(--row-rgb),.12);color:var(--hmb-shot-accent);font-size:16px}
      .hmb-agent-dashboard .agent-native-identity,.hmb-agent-dashboard .agent-native-actions{display:none;min-width:0;--node-header-text:var(--hmb-text)}
      .hmb-agent-dashboard [data-hmb-native-actions] button:has(svg:is(.lucide-square-play,.lucide-play-square,.lucide-fast-forward)){display:none!important}
      .hmb-agent-dashboard[data-hmb-native-header="active"] .agent-mark,.hmb-agent-dashboard[data-hmb-native-header="active"] .agent-heading{display:none}
      .hmb-agent-dashboard[data-hmb-native-header="active"] .agent-native-identity{display:flex;align-items:center;flex:1;min-width:0}
      .hmb-agent-dashboard[data-hmb-native-header="active"] .agent-native-actions{display:flex;align-items:center;flex:0 0 auto}
      .hmb-agent-dashboard .agent-native-identity>div{min-width:0;max-width:100%}.hmb-agent-dashboard .agent-native-actions svg{flex-shrink:0}
      .hmb-agent-dashboard[data-hmb-native-header="active"] .agent-topbar{cursor:grab}.hmb-agent-dashboard[data-hmb-native-header="active"] .agent-topbar:active{cursor:grabbing}
      .hmb-agent-dashboard[data-hmb-managed-shot=true] [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
      .hmb-agent-dashboard .agent-shot-row[data-render-locked=true]{filter:grayscale(1)!important}
      .hmb-agent-dashboard button:enabled:not([aria-disabled="true"]):active{outline:2px solid #d9bbff;outline-offset:-2px}
.hmb-agent-dashboard :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
.hmb-agent-dashboard .agent-shot-row[data-render-locked=true]{--hmb-shot-accent:#939aa6;background:#232630;color:#c1c4cb;box-shadow:none;border-color:#555d68}
      .hmb-agent-dashboard .agent-shot-row[data-stage-completed=true]:not([data-render-locked=true]) .agent-row-status{color:#92e5ad}
      [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}
      [data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
    </style>
    <div class="hmb-agent-dashboard nodrag" data-shot-number="${paletteShotNumber}" data-hmb-managed-shot="${Boolean(state.shot?.shot_uuid)}" data-execution-phase="${hmbAgentEscape(state.execution_phase)}" style="height:${height}px" tabindex="0">
      <header class="agent-topbar group">
        <div class="agent-mark" aria-hidden="true"><span>AG</span></div>
        <div class="agent-heading"><b>HMB Agent</b></div>
        <div class="agent-native-identity" data-hmb-native-identity></div>
        <span class="agent-publication-status" role="status" aria-live="polite" aria-atomic="true">${hmbAgentEscape(executionStatus)}</span>
        <div class="agent-native-actions nodrag" data-hmb-native-actions></div>
        <button type="button" class="agent-only-run nodrag" aria-label="Run Only Agent" title="이 Agent만 실행" hidden>▷</button>
        <select class="agent-mode nodrag" aria-label="Agent mode"><option value="shot">Binding</option><option value="only">Only</option></select>
      </header>
      <div class="agent-rebind-panel nodrag"><span role="status"></span><select class="agent-rebind-select" aria-label="기존 Agent를 연결할 샷 선택"></select><button type="button" class="agent-rebind-confirm">직접 재연결</button></div>
    </div>`;
}

function setAgentWidgetHostHeight(container, height) {
  if (!container?.style) return;
  const values = {height:`${height}px`,"min-height":`${height}px`,"max-height":`${height}px`,flex:`0 0 ${height}px`,"flex-basis":`${height}px`,overflow:"hidden","box-sizing":"border-box"};
  for (const [name,value] of Object.entries(values)) {
    if (container.style.getPropertyValue?.(name) !== value) container.style.setProperty(name,value,"important");
  }
}

function compactAgentWidgetHost(container, state = null) {
  setAgentWidgetHostHeight(container, hmbAgentWidgetHeight(state));
}

function hmbAgentDashboardBusy(state, props) {
  return Boolean(props?.disabled || state.execution_phase ||
    Object.values(state.shot_states).some(phase => phase === "preparing" || phase === "running"));
}

function hmbSyncAgentRunStatus(container, state, busy, mode, failed = false) {
  // A host-driven Shot change or execution update supersedes a late error,
  // but cannot settle the Only request. Keep its guard until delivery settles.
  const ticket = container.__hmbAgentOnlyPending;
  const only = state.execution_mode === "only";
  if (ticket && (!only || state.execution_phase)) ticket.superseded = true;
  const sending = Boolean(only && ticket && !state.execution_phase);
  const modeLocked = busy || sending || Boolean(state.manual_rebind?.required);
  if (mode && mode.disabled !== modeLocked) mode.disabled = modeLocked;
  const run = hmbAgentDashboardRoot(container)?.querySelector?.(".agent-only-run");
  if (run) {
    const hidden = !only;
    if (run.hidden !== hidden) run.hidden = hidden;
    if (run.disabled !== (busy || sending)) run.disabled = busy || sending;
    hmbAgentSetAttribute(run, "aria-busy", sending);
  }
  const error = container.__hmbAgentShotChangeError;
  const message = sending ? "전달 중…" : failed ? "Agent 실행 요청 실패"
    : error ? "저장 실패 · 이전 샷으로 복원했습니다." : hmbAgentDashboardStatus(state);
  hmbSetAgentStatus(container, message, sending || failed ? message : error || message);
}

function hmbRefreshAgentDashboard(container, props) {
  const root = hmbAgentDashboardRoot(container);
  if (!root) return false;
  const state = hmbAgentState(props);
  compactAgentWidgetHost(container, state);
  if (root.style.height !== `${hmbAgentWidgetHeight(state)}px`) root.style.height = `${hmbAgentWidgetHeight(state)}px`;
  hmbPrepareAgentCanvasGestures(container);
  const paletteShotNumber = hmbAgentDisplayShotNumber(container, state);
  const error = container.__hmbAgentShotChangeError || "";
  const signature = JSON.stringify([paletteShotNumber, state.execution_phase, state.execution_stage, state.execution_elapsed_seconds, error,
    props?.disabled, state.execution_mode, state.shot_states, state.shot_manager, state.shot, state.shot_catalog,state.manual_rebind,
    container.__hmbAgentManualPending?.request_id,container.__hmbAgentManualError]);
  if (root.__hmbAgentPresentationSignature === signature) return true;
  root.__hmbAgentPresentationSignature = signature;
  hmbAgentSetAttribute(root,"data-shot-number",String(paletteShotNumber));
  hmbAgentSetAttribute(root,"data-hmb-managed-shot",String(Boolean(state.shot?.shot_uuid)));
  hmbAgentSetAttribute(root,"data-execution-phase",state.execution_phase || "");
  const mode = root.querySelector?.(".agent-mode");
  const busy = hmbAgentDashboardBusy(state, props);
  if (mode && mode.value !== state.execution_mode) mode.value = state.execution_mode;
  const select = root.querySelector?.(".agent-shot-select");
  if (select) {
    hmbSyncAgentShotSelect(select, state);
    select.style.display = state.shot_manager ? "none" : "";
  }
  hmbRefreshManualAgentRebind(container,state);
  hmbSyncAgentRunStatus(container, state, busy, mode);
  if (select) select.disabled = Boolean(state.execution_phase);
  return true;
}

function hmbRefreshManualAgentRebind(container,state){
  const panel=container.querySelector?.(".agent-rebind-panel");if(!panel)return;
  const manual=state.manual_rebind || {},pending=container.__hmbAgentManualPending;
  if(pending && manual.request_id===pending.request_id){clearTimeout(pending.timer);pending.guardCleanup?.();delete container.__hmbAgentManualPending;}
  panel.style.display=manual.required ? "flex" : "none";
  if(!manual.required)return;
  const select=panel.querySelector("select"),button=panel.querySelector("button"),message=panel.querySelector("span");
  const options=hmbAgentShotOptions(state),signature=JSON.stringify(options.map(item=>[item.key,item.name,item.number]));
  if(select.__hmbOptionSignature!==signature){const value=select.value;select.innerHTML='<option value="">재연결할 샷 선택…</option>'+options.map(item=>`<option value="${hmbAgentEscape(item.key)}">${hmbAgentEscape(hmbAgentShotOptionLabel(item))}</option>`).join("");select.__hmbOptionSignature=signature;select.value=options.some(item=>item.key===value) ? value : "";}
  const busy=Boolean(container.__hmbAgentManualPending);select.disabled=busy;button.disabled=busy || !select.value;
  const detail=container.__hmbAgentManualError || manual.error || manual.reason || "";
  message.title=[detail, manual.backup_path].filter(Boolean).join("\n");
  message.textContent=/[가-힣]/.test(detail) ? detail
    : /target already authored/i.test(detail) ? "이미 입력이 있는 샷입니다. 다른 샷을 선택하세요."
    : "기존 입력을 보존했습니다. 해당 샷을 직접 선택한 뒤 재연결하세요.";
  button.textContent=busy ? "확인 중…" : "직접 재연결";
}

function hmbAgentShotKey(state) {
  return state?.shot?.shot_uuid
    ? `${state.shot.channel_uuid}\u001f${state.shot.shot_uuid}` : "";
}

function hmbAgentResolveShotEcho(container, incomingProps) {
  const manualPending=container.__hmbAgentManualPending;
  if(manualPending && incomingProps!==container.__hmbAgentLatestProps){
    const incoming=hmbAgentState(incomingProps).manual_rebind;
    if(!incoming || incoming.expected_source_digest!==manualPending.expected_source_digest
        || (!incoming.required && incoming.request_id!==manualPending.request_id)){
      return {props:container.__hmbAgentLatestProps || incomingProps,stale:true};
    }
  }
  const pending = container.__hmbAgentPendingShot;
  if (!pending || incomingProps === container.__hmbAgentLatestProps) return { props: incomingProps, stale: false };
  const incoming = hmbAgentState(incomingProps);
  const selected = hmbAgentState(container.__hmbAgentLatestProps);
  const catalogOlder = incoming.shot_catalog.channel_uuid === selected.shot_catalog.channel_uuid
    && Number(incoming.shot_catalog.generation || 0) < Number(selected.shot_catalog.generation || 0);
  const catalog = catalogOlder ? selected.shot_catalog : incoming.shot_catalog;
  const incomingKey = hmbAgentShotKey(incoming);
  // A mode-only request has no target UUID. The engine projects its last
  // validated selection, including renumbered rows, on return to Binding.
  if ((incomingKey === pending.targetKey || pending.modeOnly) && incoming.shot_manager === pending.targetMode) {
    delete container.__hmbAgentPendingShot;
    return { props: incomingProps, stale: false };
  }
  const targetAvailable = (catalog.shots || []).some(
    (shot) => `${catalog.channel_uuid}\u001f${shot.shot_uuid}` === pending.targetKey,
  );
  const previousModeEcho = incomingKey === pending.targetKey && incoming.shot_manager !== pending.targetMode;
  if (incoming.manual_rebind?.required || (!pending.modeOnly &&
      (!targetAvailable || (!pending.blockedKeys.has(incomingKey) && !previousModeEcho)))) {
    delete container.__hmbAgentPendingShot;
    return { props: incomingProps, stale: false };
  }
  const retained = { ...incoming, shot_catalog: catalog, shot: selected.shot,
    execution_mode:selected.execution_mode, shot_manager:selected.shot_manager };
  return {
    props: { ...incomingProps, value: retained, parameterValue: retained, defaultValue: retained },
    stale: true,
  };
}

export function hmbPrepareAgentCanvasGestures(container) {
  if (!container) return;
  // The widget surface must not drag the node itself, but it must not retain
  // broad pan/zoom guards from an older mount. With no local pointer or wheel
  // handlers, Griptape owns left/middle-button pan, wheel zoom, and its native
  // grab -> grabbing cursor transition.
  if (container.classList?.contains("nopan")) container.classList.remove("nopan");
  const nativeActive = container.__hmbAgentNativeHeaderActive === true;
  container.classList?.toggle("nodrag", !nativeActive);
  const root = hmbAgentDashboardRoot(container);
  for (const name of ["nopan","nowheel"]) if (root?.classList?.contains(name)) root.classList.remove(name);
  root?.classList?.toggle("nodrag", !nativeActive);
}

function hmbAgentNativeHeaderTarget(target) {
  return Boolean(target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]"));
}

function hmbAgentDashboardRoot(container) {
  let root = container?.__hmbAgentDashboardRoot;
  if (!root || container?.contains?.(root) === false) {
    root = container?.querySelector?.(".hmb-agent-dashboard");
    if (root) container.__hmbAgentDashboardRoot = root;
  }
  return root;
}

function hmbAgentDisplayShotNumber(container, state) {
  const fallback = hmbAgentPaletteShotNumber(state);
  const channel = state?.shot_catalog?.channel_uuid || state?.shot?.channel_uuid;
  const host = hmbAgentNodeRoot(container);
  if (!host) return fallback;
  const entry = hmbAgentChannels(container,host).get(channel);
  if (!entry) return fallback;
  const pending = entry.pending;
  // A new catalog can reach this header before the five row widgets.
  const uuid = pending?.kind === "select" && !pending.recovering && hmbAgentNodeRoot(pending.owner) === host
    ? pending.shotUuid : entry.theme?.shotUuid;
  return state.shot_catalog?.shots?.find(shot => shot.shot_uuid === uuid)?.number || fallback;
}

function hmbAgentNodeRoot(container) {
  let current = container?.parentElement || null;
  for (let depth = 0; current && depth < 16; depth += 1, current = current.parentElement) {
    const className = String(current.className || "").toLowerCase();
    const testId = String(current.getAttribute?.("data-testid") || "").toLowerCase();
    if (className.includes("react-flow__node") || testId === "node") return current;
    if (className.includes("react-flow__pane") || className.includes("react-flow__viewport")) return null;
  }
  return null;
}

function hmbAgentNodeIsSelected(root) {
  if (!root) return false;
  if (root.classList?.contains("selected")) return true;
  if (String(root.getAttribute?.("aria-selected") || "").toLowerCase() === "true") return true;
  if (String(root.getAttribute?.("data-selected") || "").toLowerCase() === "true") return true;
  return Boolean(root.querySelector?.(
    ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
  ));
}

function hmbAgentDeleteEditingTarget(event) {
  return Boolean(event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (hmbAgentDeleteEditingTarget(event)) return false;
  if (!hmbAgentNodeIsSelected(hmbAgentNodeRoot(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

function hmbAgentOutputLanguageWidget(container, initialProps) {
  if (container.__hmbAgentOutputLanguage) {
    container.__hmbAgentOutputLanguage.update(initialProps);
    return container.__hmbAgentOutputLanguage;
  }

  container.innerHTML = `<style>
    .hmb-agent-output-language{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));width:100%;min-height:34px;border:1px solid #51475c;border-radius:8px;box-sizing:border-box;overflow:hidden;background:#161826}
    .hmb-agent-output-language button{min-width:0;padding:5px 12px;color:#c7bfce;background:transparent;border:0;font:500 13px system-ui}
    .hmb-agent-output-language button+button{border-left:1px solid #51475c}
    .hmb-agent-output-language button[aria-checked="true"]{color:#1d1030;background:#bd8cff;font-weight:700;box-shadow:inset 0 0 0 1px #dfc6ff}
    .hmb-agent-output-language button:hover:not(:disabled){background:#31243b}
    .hmb-agent-output-language button[aria-checked="true"]:hover:not(:disabled){background:#d2aaff}
    .hmb-agent-output-language button:focus-visible{outline:2px solid currentColor;outline-offset:-3px}
    .hmb-agent-output-language button:disabled{opacity:.6}
    .hmb-agent-output-language button:enabled:active{outline:2px solid #d9bbff;outline-offset:-2px}
  </style><div class="hmb-agent-output-language nodrag" role="radiogroup" aria-label="출력 언어">
    <button type="button" role="radio" data-agent-language="ko" lang="ko">한국어</button>
    <button type="button" role="radio" data-agent-language="en" lang="ko">영어</button>
  </div>`;
  const group = container.querySelector(".hmb-agent-output-language");
  const buttons = [...group.querySelectorAll("button")];
  let props = initialProps;
  let pending = null;
  let disposed = false;

  const authored = () => props.value ?? props.parameterValue ?? props.defaultValue;
  const disabled = () => Boolean(props.disabled) || typeof props.onChange !== "function";
  const sync = () => {
    setAgentWidgetHostHeight(container, 38);
    const active = (pending?.value ?? authored()) === "en" ? "en" : "ko";
    hmbAgentSetAttribute(group, "aria-busy", Boolean(pending));
    const locked = disabled();
    for (const button of buttons) {
      const selected = button.dataset.agentLanguage === active;
      hmbAgentSetAttribute(button, "aria-checked", selected);
      const tabIndex = selected ? 0 : -1;
      if (button.tabIndex !== tabIndex) button.tabIndex = tabIndex;
      if (button.disabled !== locked) button.disabled = locked;
    }
  };

  async function select(button) {
    const value = button.dataset.agentLanguage;
    if (pending || disabled() || value === authored()) return;
    const ticket = {value};
    pending = ticket;
    sync();
    try { await props.onChange(value); }
    catch (error) { console.warn("Unable to set Agent output language", error); }
    finally {
      if (!disposed && pending === ticket) { pending = null; sync(); }
    }
  }

  const click = (event) => {
    const button = event.target.closest("[data-agent-language]");
    if (!button) return;
    event.stopPropagation();
    void select(button);
  };
  const keydown = (event) => {
    const index = buttons.indexOf(event.target);
    if (index < 0 || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    if (pending || disabled()) return;
    const next = buttons[event.key === "Home" ? 0 : event.key === "End" ? 1 : 1 - index];
    next.focus();
    void select(next);
  };
  group.addEventListener("click", click);
  group.addEventListener("keydown", keydown);
  sync();
  const handle = {
    update(next) {
      props = next;
      if (pending && (authored() === pending.value || disabled())) pending = null;
      sync();
    },
    cleanup() {
      disposed = true;
      pending = null;
      group.removeEventListener("click", click);
      group.removeEventListener("keydown", keydown);
      if (container.__hmbAgentOutputLanguage === handle) {
        delete container.__hmbAgentOutputLanguage;
        container.replaceChildren();
      }
    },
  };
  container.__hmbAgentOutputLanguage = handle;
  return handle;
}

function hmbAgentSlot(container, props) {
  // A newly mounted SDK slot can receive its parameter name before its
  // first value. Pick the right view immediately, including on a cold load.
  const rawValue = props?.value ?? props?.parameterValue ?? props?.defaultValue;
  const name = props?.parameterName || container.closest?.("[data-parameter-name]")?.getAttribute?.("data-parameter-name");
  const isRow = rawValue?.schema === "hmb-agent-shot-row" || /^HMB_AGENT_SHOT_ROW_[1-5]$/.test(name);
  return {name, isRow};
}

const hmbAgentMeasurements = new WeakMap();
function hmbAgentMeasuring(container) {
  return !container?.closest?.("[data-stack-row]") && container?.closest?.(".absolute.pointer-events-none");
}

// A sizing copy owns no channels or listeners. A host may promote that same
// slot with an identical, locked value, so check visibility before echo filtering.
function hmbMeasureAgent(container, props) {
  const {name, isRow} = hmbAgentSlot(container, props);
  let live;
  const handle = {
    update(next = props) {
      if (live) return live.update(next);
      if (hmbAgentMeasurements.get(container) !== handle) return;
      if (hmbAgentMeasuring(container)) {
        setAgentWidgetHostHeight(container,
          isRow ? 42 : name === "output_language" ? 38 : hmbAgentWidgetHeight(hmbAgentState(next)));
        return;
      }
      hmbAgentMeasurements.delete(container);
      const incoming = name && !next?.parameterName ? {...next, parameterName:name} : next;
      live = hmbNativeStockSafetyContract(container, incoming, hmbNativeStockSafetyImplementation);
    },
    cleanup() {
      if (live) live.cleanup();
      else if (hmbAgentMeasurements.get(container) === handle) hmbAgentMeasurements.delete(container);
    },
  };
  hmbAgentMeasurements.set(container, handle);
  handle.update(props);
  return handle;
}

function hmbNativeUiImplementation(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  const {name, isRow} = hmbAgentSlot(container, props);
  if (name === "output_language") return hmbAgentOutputLanguageWidget(container, props);
  if (isRow) return hmbAgentShotRowWidget(container, props);
  // The host can call the factory again without replacing the mounted DOM.
  // Keep callbacks/state pointed at the newest props instead of the first
  // mount's closure.
  const incomingProps = props || container.__hmbAgentLatestProps || {};
  const resolved = hmbAgentResolveShotEcho(container, incomingProps);
  if (!resolved.stale && container.__hmbAgentLatestProps && incomingProps !== container.__hmbAgentLatestProps) {
    container.__hmbAgentShotChangeOwner = Math.max(
      0,
      Number(container.__hmbAgentShotChangeOwner) || 0,
    ) + 1;
  }
  container.__hmbAgentLatestProps = resolved.props;
  props = resolved.props;
  if (typeof container.__hmbAgentCleanupProxy !== "function") {
    container.__hmbAgentCleanupProxy = () => {
      const currentCleanup = container.__hmbAgentCleanup;
      if (typeof currentCleanup === "function") currentCleanup();
    };
  }
  const previousCleanup = container.__hmbAgentCleanup;
  // Griptape can invoke the widget factory again for an ordinary value or
  // selection refresh. Keep the mounted dashboard intact so the host never
  // observes the former cleanup -> empty container -> rebuild sequence.
  if (typeof previousCleanup === "function" && hmbRefreshAgentDashboard(container, resolved.props)) {
    return {
      cleanup: container.__hmbAgentCleanupProxy,
      update(nextProps) {
        const incoming = nextProps || container.__hmbAgentLatestProps || {};
        const next = hmbAgentResolveShotEcho(container, incoming);
        if (!next.stale) container.__hmbAgentShotChangeOwner = Math.max(0, Number(container.__hmbAgentShotChangeOwner) || 0) + 1;
        props = next.props;
        container.__hmbAgentLatestProps = next.props;
        if (!hmbRefreshAgentDashboard(container, next.props)) {
          HMBAgentLibraryWidget(container, next.props);
        }
      },
    };
  }
  if (typeof previousCleanup === "function") previousCleanup();

  // A transport Promise can reject after the host has fully unmounted and
  // remounted this same container. Keep one monotonic epoch on the container;
  // old accept/rollback closures may never acquire a replacement mount even
  // if its local numeric change owner happens to match.
  const lifecycleEpoch = Math.max(
    0,
    Number(container.__hmbAgentLifecycleEpoch) || 0,
  ) + 1;
  container.__hmbAgentLifecycleEpoch = lifecycleEpoch;
  let disposed = false;
  const ownsLifecycle = () => (
    !disposed && container.__hmbAgentLifecycleEpoch === lifecycleEpoch
  );

  const initialState = hmbAgentState(props);
  compactAgentWidgetHost(container, initialState);
  const hadContainerNoDrag = container.classList?.contains("nodrag");
  container.setAttribute?.("data-hmb-node-delete-protected", "true");
  container.setAttribute?.("data-hmb-color-lut-widget", "");
  container.setAttribute?.("data-hmb-native-node-type", "HMBAgentLibrary");
  container.innerHTML = hmbScopeWidgetStyleMarkup(
    renderAgentDashboard(initialState, container),
    ".hmb-agent-dashboard",
  );
  hmbRefreshAgentDashboard(container, props);
  const documentRef = container.ownerDocument || (typeof document !== "undefined" ? document : null);
  const announceNativeHeader = (phase) => {
    const Event = documentRef?.defaultView?.CustomEvent || (typeof CustomEvent !== "undefined" ? CustomEvent : null);
    if (Event) documentRef?.dispatchEvent?.(new Event(`hmb-color-lut-header-${phase}`, {detail:{container}}));
  };
  const nativeHeaderState = (event) => {
    if (!ownsLifecycle() || event.target !== container) return;
    container.__hmbAgentNativeHeaderActive = event.detail?.active === true;
    hmbAgentDashboardRoot(container)?.setAttribute("data-hmb-native-header", container.__hmbAgentNativeHeaderActive ? "active" : "fallback");
    hmbPrepareAgentCanvasGestures(container);
  };
  container.addEventListener?.("hmb-color-lut-header-state", nativeHeaderState);
  // Discovery asks a local publisher to refresh its backend state. The
  // process-global response is deliberately not observed by this widget.
  if (typeof window !== "undefined" && typeof window.dispatchEvent === "function") {
    try { window.dispatchEvent(new CustomEvent("hmb-shot-routing-discover-v1")); } catch (_error) {}
  }
  const shotSelect = container.querySelector?.(".agent-shot-select");
  const manualSelect=container.querySelector?.(".agent-rebind-select"),manualConfirm=container.querySelector?.(".agent-rebind-confirm");
  const manualSelectHandler=()=>{delete container.__hmbAgentManualError;hmbRefreshManualAgentRebind(container,hmbAgentState(container.__hmbAgentLatestProps || props));};
  const manualConfirmHandler=()=>{
    const live=container.__hmbAgentLatestProps || props,state=hmbAgentState(live),manual=state.manual_rebind;
    if(!ownsLifecycle() || !manual?.required || live.disabled || container.__hmbAgentManualPending || typeof live.onChange!=="function")return;
    const selected=hmbAgentShotOptions(state).find(item=>item.key===manualSelect?.value);if(!selected)return;
    const bytes=new Uint8Array(16);crypto.getRandomValues(bytes);const requestId=Array.from(bytes,byte=>byte.toString(16).padStart(2,"0")).join("");
    const ticket={request_id:requestId,expected_source_digest:manual.expected_source_digest,owner:container,recovering:false};
    container.__hmbAgentManualPending=ticket;delete container.__hmbAgentManualError;
    ticket.guardCleanup=hmbGuardPendingAgentEditor(container,ticket);
    const pending=()=>ownsLifecycle() && container.__hmbAgentManualPending===ticket;
    const uncertain=()=>{if(!pending())return;ticket.recovering=true;container.__hmbAgentManualError="응답 확인이 필요합니다. 자동 재전송하지 않으며 현재 안내를 다시 확인하세요.";hmbRefreshManualAgentRebind(container,hmbAgentState(container.__hmbAgentLatestProps || props));};
    ticket.timer=setTimeout(uncertain,15000);
    hmbRefreshManualAgentRebind(container,state);
    const next={...state,action:{kind:"manual_rebind",request_id:requestId,
      expected_source_digest:manual.expected_source_digest,channel_uuid:selected.channel_uuid,shot_uuid:selected.shot_uuid}};
    try{Promise.resolve(live.onChange(next)).catch(uncertain);}catch{uncertain();}
  };
  manualSelect?.addEventListener?.("change",manualSelectHandler);manualConfirm?.addEventListener?.("click",manualConfirmHandler);
  const shotChangeHandler = (requestedState = null) => {
    const liveProps = container.__hmbAgentLatestProps || props || {};
    const option = hmbAgentShotOptions(hmbAgentState(liveProps)).find((item) => item.key === shotSelect?.value);
    if ((!requestedState && !option) || typeof liveProps?.onChange !== "function") {
      hmbRefreshAgentDashboard(container, liveProps);
      return;
    }
    const previousProps = liveProps;
    const next = requestedState || hmbAgentState(liveProps);
    if (!requestedState) next.shot = {
      channel_uuid: option.channel_uuid,
      shot_uuid: option.shot_uuid,
      number: option.number,
      name: option.name,
    };
    const owner = Math.max(0, Number(container.__hmbAgentShotChangeOwner) || 0) + 1;
    container.__hmbAgentShotChangeOwner = owner;
    const previousKey = hmbAgentShotKey(hmbAgentState(liveProps));
    const blockedKeys = new Set(container.__hmbAgentPendingShot?.blockedKeys || []);
    blockedKeys.add(previousKey);
    container.__hmbAgentPendingShot = { targetKey: hmbAgentShotKey(next), targetMode:next.shot_manager,
      modeOnly: Boolean(requestedState), blockedKeys };
    const optimisticState = hmbAgentState({ value: next });
    const optimisticProps = { ...liveProps, value: optimisticState, parameterValue: optimisticState, defaultValue: optimisticState };
    const accept = () => {
      if (!ownsLifecycle() || container.__hmbAgentShotChangeOwner !== owner) return false;
      props = optimisticProps;
      container.__hmbAgentLatestProps = props;
      delete container.__hmbAgentShotChangeError;
      hmbRefreshAgentDashboard(container, props);
      return true;
    };
    const rollback = (error) => {
      if (!ownsLifecycle() || container.__hmbAgentShotChangeOwner !== owner) return false;
      delete container.__hmbAgentPendingShot;
      props = previousProps;
      container.__hmbAgentLatestProps = previousProps;
      container.__hmbAgentShotChangeError = String(error?.message || error || "Shot selection publication failed");
      hmbRefreshAgentDashboard(container, previousProps);
      return true;
    };
    accept();
    let result;
    try {
      result = liveProps.onChange(next);
    } catch (error) {
      rollback(error);
      return;
    }
    if (result && typeof result.then === "function") {
      Promise.resolve(result).catch(rollback);
    }
  };
  const modeSelect = container.querySelector?.(".agent-mode");
  const changeMode = () => {
    const state = hmbAgentState(container.__hmbAgentLatestProps || props);
    if (!ownsLifecycle() || modeSelect.disabled || state.execution_mode === modeSelect.value ||
        (state.execution_mode === "only" && container.__hmbAgentOnlyPending)) {
      modeSelect.value = state.execution_mode;
      return;
    }
    state.execution_mode = modeSelect.value === "only" ? "only" : "shot";
    state.shot_manager = state.execution_mode === "shot";
    state.shot = {channel_uuid:"",shot_uuid:"",number:1,name:""};
    shotChangeHandler(state);
  };
  const onlyRun = container.querySelector?.(".agent-only-run");
  const runOnly = async () => {
    const live = container.__hmbAgentLatestProps || props;
    const current = hmbAgentState(live);
    if (!ownsLifecycle() || current.execution_mode !== "only" || container.__hmbAgentOnlyPending
        || hmbAgentDashboardBusy(current, live) || onlyRun.disabled || typeof live?.onChange !== "function") return;
    const ticket = {superseded:false};
    container.__hmbAgentOnlyPending = ticket;
    hmbSyncAgentRunStatus(container, current, false, modeSelect);
    let failed = false;
    try {
      await live.onChange({...current, action:{kind:"run_only", request_id:Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("")}});
    } catch {
      failed = true;
    }
    if (!ownsLifecycle() || container.__hmbAgentOnlyPending !== ticket) return;
    delete container.__hmbAgentOnlyPending;
    const latest = container.__hmbAgentLatestProps || props;
    const state = hmbAgentState(latest);
    if (state.execution_mode !== "only") return;
    hmbSyncAgentRunStatus(container, state, hmbAgentDashboardBusy(state, latest), modeSelect, failed && !ticket.superseded);
  };
  onlyRun?.addEventListener?.("click", runOnly);
  modeSelect?.addEventListener?.("change", changeMode);
  const legacyShotChangeHandler = () => shotChangeHandler();
  shotSelect?.addEventListener?.("change", legacyShotChangeHandler);
  const stopSelectedNodeDeleteShortcut = (event) => hmbGuardSelectedNodeKeyboardDelete(container, event);
  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("keydown", stopSelectedNodeDeleteShortcut, true);
  }
  const stopNodeDeleteShortcut = (event) => {
    if (hmbAgentNativeHeaderTarget(event.target)) return;
    if (["Backspace", "Delete"].includes(event?.key)) event.stopPropagation?.();
  };
  const stopInteriorNodeSelection = (event) => {
    if (hmbAgentNativeHeaderTarget(event.target)
      || container.__hmbAgentNativeHeaderActive && event.target?.closest?.(".agent-topbar")
        && !event.target?.closest?.("button,input,select,textarea,label,a")) return;
    if (Number(event?.button) !== 1) event.stopPropagation?.();
  };
  container.addEventListener?.("keydown", stopNodeDeleteShortcut);
  container.addEventListener?.("pointerdown", stopInteriorNodeSelection);

  const cleanup = () => {
    announceNativeHeader("retire");
    disposed = true;
    if (container.__hmbAgentLifecycleEpoch === lifecycleEpoch) {
      container.__hmbAgentLifecycleEpoch = lifecycleEpoch + 1;
    }
    if (typeof window !== "undefined" && typeof window.removeEventListener === "function") {
      window.removeEventListener("keydown", stopSelectedNodeDeleteShortcut, true);
    }
    container.removeEventListener?.("keydown", stopNodeDeleteShortcut);
    container.removeEventListener?.("pointerdown", stopInteriorNodeSelection);
    container.removeEventListener?.("hmb-color-lut-header-state", nativeHeaderState);
    onlyRun?.removeEventListener?.("click", runOnly);
    delete container.__hmbAgentOnlyPending;
    modeSelect?.removeEventListener?.("change", changeMode);
    shotSelect?.removeEventListener?.("change", legacyShotChangeHandler);
    manualSelect?.removeEventListener?.("change",manualSelectHandler);manualConfirm?.removeEventListener?.("click",manualConfirmHandler);
    const manualPending=container.__hmbAgentManualPending;if(manualPending){clearTimeout(manualPending.timer);manualPending.guardCleanup?.();delete container.__hmbAgentManualPending;}
    delete container.__hmbAgentManualError;
    container.removeAttribute?.("data-hmb-node-delete-protected");
    container.removeAttribute?.("data-hmb-color-lut-widget");
    container.removeAttribute?.("data-hmb-native-node-type");
    delete container.__hmbAgentNativeHeaderActive;
    container.classList?.toggle("nodrag", Boolean(hadContainerNoDrag));
    try {
      container.style.removeProperty("height");
      container.style.removeProperty("min-height");
      container.style.removeProperty("max-height");
      container.style.removeProperty("flex");
      container.style.removeProperty("flex-basis");
      container.style.removeProperty("overflow");
      container.style.removeProperty("box-sizing");
    } catch (_error) {}
    if (container.__hmbAgentCleanup === cleanup) {
      delete container.__hmbAgentCleanup;
    }
    delete container.__hmbAgentLatestProps;
    delete container.__hmbAgentDashboardRoot;
    delete container.__hmbAgentPendingShot;
    // Preserve monotonic ownership across a real cleanup/remount. Deleting
    // this counter allowed a replacement mount to reuse an old pending
    // request's owner value.
    container.__hmbAgentShotChangeOwner = Math.max(
      0,
      Number(container.__hmbAgentShotChangeOwner) || 0,
    ) + 1;
    delete container.__hmbAgentShotChangeError;
    container.innerHTML = "";
  };
  container.__hmbAgentCleanup = cleanup;
  announceNativeHeader("ready");
  return {
    cleanup: container.__hmbAgentCleanupProxy,
    update(nextProps) {
      const incoming = nextProps || container.__hmbAgentLatestProps || {};
      const next = hmbAgentResolveShotEcho(container, incoming);
      if (!next.stale) container.__hmbAgentShotChangeOwner = Math.max(0, Number(container.__hmbAgentShotChangeOwner) || 0) + 1;
      props = next.props;
      container.__hmbAgentLatestProps = next.props;
      if (!hmbRefreshAgentDashboard(container, next.props)) {
        HMBAgentLibraryWidget(container, next.props);
      }
    },
  };
}


export function hmbAgentShotRowState(props) {
  const raw = props?.value ?? props?.parameterValue ?? props?.defaultValue;
  const shot = raw?.shot && typeof raw.shot === "object" ? raw.shot : {};
  const number = Number(shot.number);
  const valid = raw?.schema === "hmb-agent-shot-row" && raw.version === 1
    && typeof shot.channel_uuid === "string" && shot.channel_uuid.trim()
    && typeof shot.shot_uuid === "string" && shot.shot_uuid.trim()
    && Number.isInteger(number) && number >= 1 && number <= 5;
  const selected = Boolean(valid && raw.selected === true);
  // Pre-tab saves can mark the confirmed selection as folded. Wait for the
  // publisher before opening a still-unconfirmed row on a restored channel.
  const expanded = selected && (raw.routing_pending !== true || raw.expanded === true);
  return {schema:"hmb-agent-shot-row",version:1,
    shot:valid ? {channel_uuid:shot.channel_uuid,shot_uuid:shot.shot_uuid,number,name:String(shot.name || `Shot ${number}`).slice(0,128),revision:Number(shot.revision)||0} : {},
    selected, expanded,
    render_locked:valid && Array.isArray(raw.shot_edit_locks) && raw.shot_edit_locks.some(
      lock=>lock?.channel_uuid===shot.channel_uuid && lock?.shot_uuid===shot.shot_uuid),
    stage_completed:valid && raw.stage_completed===true && raw.status==="succeeded",
    ...(valid && raw.display_page && typeof raw.display_page.prompt === "string" ? {
      display_page:Object.fromEntries(["prompt","additional_context","output"]
        .filter(key=>typeof raw.display_page[key]==="string").map(key=>[key,raw.display_page[key]]))} : {}),
    ...(raw?.routing_pending===true ? {routing_pending:true} : {}),
    request_id:/^[0-9a-f]{32}$/.test(String(raw?.request_id || "")) ? raw.request_id : "",
    ...(/^[0-9a-f]{32}$/.test(String(raw?.rejected_request_id || "")) && ["SHOT_IDENTITY_UNAVAILABLE","SHOT_RESET_BLOCKED"].includes(raw?.error_code)
      ? {rejected_request_id:raw.rejected_request_id,error_code:raw.error_code} : {}),
    ...hmbAgentPublicProgress(raw),
    status:["preparing","running","succeeded","failed","cancelled"].includes(raw?.status) ? raw.status : ""};
}

// Desktop can import the header and each row from separate module URLs.
// Share the pending switch only within this Agent, even on a shared channel.
const hmbAgentChannelsKey = Symbol.for("hmb.agent.row-channels.v1");
const hmbAgentDetachedChannels = new Map();
function hmbAgentChannels(container, node=hmbAgentNodeRoot(container)) {
  const host = node || container?.parentElement || container?.ownerDocument;
  return host ? (host[hmbAgentChannelsKey] ??= new Map()) : hmbAgentDetachedChannels;
}

// The SDK commits the native form's order separately from its live text.
// While that text is projected, sort only the surrounding header and tabs
// visually. React keeps every field in its original slot until confirmation.
// Desktop commits the live value, the saved page and the row order separately.
// Present the two prepared text fields together until the native form catches up.
// These read-only views never write a value into the SDK or a downstream port.
function hmbAgentMeasureText(container, page) {
  const stack=container.closest?.("[data-stack-row]")?.parentElement;
  const win=container.ownerDocument?.defaultView;
  if (!stack?.isConnected || !win?.requestAnimationFrame) return null;
  const field=(name,tag)=>stack.querySelector(`[data-stack-row] [data-parameter-name="${name}"] ${tag}`);
  const fields=[];
  for (const key of ["prompt","output"]) {
    const el=field(key,"textarea");
    if (!el?.parentElement.classList.contains("param-field") || typeof page[key]!=="string" ||
        el.offsetParent!==el.parentElement || !el.offsetHeight) return null;
    // offset* rounds the native box to whole CSS pixels. A fractional node
    // width can otherwise rewrap the last word while waiting for the SDK.
    let left=el.offsetLeft, top=el.offsetTop, width=el.offsetWidth, height=el.offsetHeight;
    const css=win.getComputedStyle?.(el);
    if (css?.boxSizing==="border-box") {
      const box=el.getBoundingClientRect(), parent=el.parentElement;
      const origin=parent.getBoundingClientRect();
      // Computed styles serialize rounded decimals. Snap back to the
      // Chromium layout unit before assigning pixel values.
      const unit=value=>Math.round(value*64)/64;
      width=unit(parseFloat(css.width)) || width;
      height=unit(parseFloat(css.height)) || height;
      // The node canvas scales both rectangles. Convert their difference
      // back into the positioning parent's unscaled padding coordinates.
      if (box.width && box.height) {
        const x=unit((box.left-origin.left)*width/box.width-parent.clientLeft+parent.scrollLeft);
        const y=unit((box.top-origin.top)*height/box.height-parent.clientTop+parent.scrollTop);
        if (Math.abs(x-left)<1) left=x;
        if (Math.abs(y-top)<1) top=y;
      }
    }
    fields.push({el,previous:el.value,value:page[key].replace(/\r\n?/g,"\n"),left,top,width,height});
  }
  return {stack,win,fields};
}

function hmbAgentPreparedText(container, page, entry, layout=hmbAgentMeasureText(container,page), canProjectContext=false) {
  if (!layout) return null;
  const {stack,win,fields}=layout;
  // A synchronous SDK update may have replaced the native controls.
  if (!stack.isConnected || !stack.contains(container) || fields.some(({el})=>!stack.contains(el))) return null;
  // A different context also requires the SDK's ordinary live projection.
  const context=stack.querySelector('[data-stack-row] [data-parameter-name="additional_context"] input');
  const needsLive=context && typeof page.additional_context==="string" && context.value!==page.additional_context;
  // Late restoration has no live projection. Hold the previous page intact
  // until the SDK supplies the selected shot's context along with its text.
  if (needsLive && !canProjectContext) return null;
  const mirrors=[];
  const directInput=["pointerdown","focusin","beforeinput","input"];
  let timer, frame;
  const release=()=>{
    if (entry.releaseText===release) delete entry.releaseText;
    if (frame!=null) win.cancelAnimationFrame(frame);
    clearTimeout(timer);
    for (const {el} of fields) for (const name of directInput) el.removeEventListener(name,release,true);
    for (const copy of mirrors) copy.remove();
  };
  release.owner=container;
  entry.releaseText=release;
  try {
    for (const {el,value,left,top,width,height} of fields) {
      const copy=el.ownerDocument.createElement("textarea");
      copy.className=el.className;
      copy.readOnly=true;
      copy.inert=true;
      copy.tabIndex=-1;
      copy.setAttribute("aria-hidden","true");
      copy.setAttribute("data-hmb-prepared-text","");
      copy.placeholder=el.placeholder;
      copy.value=value;
      Object.assign(copy.style,{position:"absolute",left:left+"px",top:top+"px",width:width+"px",
        boxSizing:"border-box",height:height+"px",margin:"0",pointerEvents:"none",opacity:"1",backgroundColor:"inherit"});
      mirrors.push(copy);
      el.parentElement.append(copy);
    }
  } catch { release(); return null; }
  return {needsLive, finish(committed) {
    if (!committed || entry.releaseText!==release) return release();
    // Never cover an interactive edit once the pending-shot lock is gone.
    for (const {el} of fields) for (const name of directInput) el.addEventListener(name,release,true);
    // The SDK removes a trailing newline from a native prompt.
    const ready=({el,value})=>!el.isConnected || el.value===value ||
      (value.endsWith("\n") && el.value===value.slice(0,-1));
    const grace=win.performance.now()+300;
    let matches=0;
    const check=()=>{
      if (entry.releaseText!==release) return;
      matches=fields.every(ready) ? matches+1 : 0;
      // A late output can still contain the previous shot after the prompt
      // commits. Extend only for that old value, never a different SDK edit.
      if (!matches && win.performance.now()>=grace &&
          fields.some(field=>!ready(field) && field.el.value!==field.previous)) return release();
      if (matches>=2) release();
      else frame=win.requestAnimationFrame(check);
    };
    timer=setTimeout(release,1000);
    check();
  }};
}

// Restored rows can arrive before the Prompt owner has published its page.
// Keep the old editor under its own shot until an exact public page arrives.
// Its publication can precede the selection ACK during workflow restoration.
function hmbAgentHoldNativeOrder(container,entry,ticket) {
  const stack=container.closest?.("[data-stack-row]")?.parentElement;
  const win=container.ownerDocument?.defaultView;
  const output=stack?.querySelector?.('[data-stack-row] [data-parameter-name="output"] textarea');
  if (!output?.isConnected || !win?.requestAnimationFrame) return;
  // Group headings (e.g. Tools and Behaviors) are ordinary flex siblings,
  // not data-stack-row elements. They must stay between prompt and output.
  const rows=Array.from(stack.children);
  if (rows.some(el=>el.style.order) || rows.length<2) return;
  const original=output.value;
  const firstTab=rows.findIndex(el=>el.querySelector?.(".agent-shot-tab"));
  if (firstTab<0) return;
  const order=rows.slice(firstTab).map((el,index)=>[el,String(index+1)]);
  for (const [el,index] of order) el.style.order=index;
  let timer, frame;
  const restore=()=>{
    if (entry.placement?.restore!==restore) return;
    delete entry.placement;
    if (frame!=null) win.cancelAnimationFrame(frame);
    clearTimeout(timer);
    for (const [el,index] of order) if (el.style.order===index) el.style.removeProperty("order");
  };
  entry.placement={owner:container,restore};
  ticket.pageArrived=page=>{
    if (entry.placement?.restore!==restore || entry.pending!==ticket || ticket.recovering) return;
    const preview=hmbAgentPreparedText(container,page,entry);
    if (!preview) return;
    delete ticket.pageArrived;
    restore();
    const release=hmbPreviewAgentRowOrder(container,entry);
    ticket.liveCleanup=()=>{
      const final=ticket.replyPage;
      const changed=final && (final.prompt!==page.prompt || final.output!==page.output ||
        final.additional_context!==page.additional_context);
      release(ticket.committed,()=>{
        preview.finish(ticket.committed && !changed);
        if (ticket.committed && changed) hmbAgentPreparedText(container,final,entry)?.finish(true);
      });
    };
  };
  ticket.liveCleanup=()=>{
    if (!ticket.committed || entry.placement?.restore!==restore) return restore();
    // A matching prepared page is sometimes available for the first time
    // on the reply itself. Reveal it atomically while the SDK updates.
    const preview=ticket.replyPage && hmbAgentPreparedText(container,ticket.replyPage,entry);
    if (preview) {
      restore();
      const release=hmbPreviewAgentRowOrder(container,entry);
      release(true,()=>preview.finish(true));
      return;
    }
    let remaining=4;
    const check=()=>{
      if (!output.isConnected || output.value!==original || --remaining<=0) restore();
      else frame=win.requestAnimationFrame(check);
    };
    timer=setTimeout(restore,200);
    check();
  };
}

function hmbPreviewAgentRowOrder(container, entry) {
  let handled = false;
  const immediate = (_committed, afterRestore) => {
    if (handled) return;
    handled = true;
    afterRestore?.();
  };
  const target = container.closest?.("[data-stack-row]");
  const stack = target?.parentElement;
  if (!stack?.matches?.(".flex.flex-col")) return immediate;
  const tabs = new Set();
  for (const owner of entry.owners) {
    const slot = owner.container.closest?.("[data-stack-row]");
    if (slot?.parentElement === stack) tabs.add(slot);
  }
  if (tabs.size < 2 || !tabs.has(target)) return immediate;
  const siblings = Array.from(stack.children);
  if (siblings.some(el => el.style.order)) return immediate;
  const beforeBody = tab => {
    const next = tab.nextElementSibling;
    return next && !tabs.has(next) && !next.matches("[aria-hidden=true],.absolute.pointer-events-none");
  };
  const openTabs = Array.from(tabs).filter(beforeBody);
  if (openTabs.includes(target) || !openTabs.length) return immediate;
  const start = siblings.findIndex(el => tabs.has(el)), split = siblings.indexOf(target);
  const changed = [];
  // The SDK omits its row gap only on the last DOM row. When the form
  // crosses the last tab, move that omission with the visual order. Leave
  // React's physical margins untouched so a commit or rejection can win.
  const spacing = [];
  const lastTab = siblings.findLast(el => tabs.has(el));
  if (openTabs.length === 1 && (target === lastTab || openTabs[0] === lastTab)) {
    const bodyTail = siblings.findLast((el,index) => index > start && !tabs.has(el)
      && !el.matches("[aria-hidden=true],.absolute.pointer-events-none"));
    const [oldEnd,newEnd] = target === lastTab ? [lastTab,bodyTail] : [bodyTail,lastTab];
    const gap = newEnd?.style.marginBottom;
    if (oldEnd?.style.marginBottom === "0px" && parseFloat(gap) > 0
        && !oldEnd.style.marginBlockEnd && !newEnd.style.marginBlockEnd) {
      spacing.push([oldEnd,gap],[newEnd,"0px"]);
    }
  }
  siblings.forEach((el, index) => {
    // Leave the integrated header at its native order. Mutating that row
    // makes Desktop discover and measure every header slot again.
    const order = index < start || (tabs.has(el) && index <= split) ? ""
      : tabs.has(el) ? "2" : el.matches("[aria-hidden=true].grow.shrink-0.basis-0") ? "3" : "1";
    if (!order) return;
    changed.push([el,order]);
  });
  let observer, expiry, onRestored, projected=false;
  const project = () => {
    for (const [el,order] of changed) el.style.order=order;
    for (const [el,value] of spacing) el.style.marginBlockEnd=value;
    projected=true;
  };
  const revealNative = () => {
    if (!projected) return;
    projected=false;
    for (const [el,order] of changed) if (el.style.order === order) el.style.removeProperty("order");
    for (const [el,value] of spacing) if (el.style.marginBlockEnd === value) el.style.removeProperty("margin-block-end");
    const release=onRestored;
    onRestored=undefined;
    release?.();
  };
  const restore = () => {
    if (entry.placement?.restore !== restore) return;
    delete entry.placement;
    observer?.disconnect();
    clearTimeout(expiry);
    revealNative();
  };
  project();
  entry.placement = {owner:container, restore};
  return (committed, afterRestore) => {
    if (handled) return;
    if (entry.placement?.restore !== restore) return immediate(committed, afterRestore);
    handled = true;
    onRestored = afterRestore;
    // Native row order can briefly replay the previous layout after the ACK.
    // Release the live values once, then cover only that exact old order, before
    // paint. A different layout, a new command or teardown ends the observer.
    const Observer = container.ownerDocument?.defaultView?.MutationObserver;
    if (!committed || !Observer) return restore();
    observer = new Observer(() => {
      if (target.parentElement !== stack) return restore();
      if (beforeBody(target)) return revealNative();
      if (stack.children.length!==siblings.length ||
          !siblings.every((el,i)=>stack.children[i]===el)) return restore();
      if (!projected && !changed.some(([el])=>el.style.order) &&
          !spacing.some(([el])=>el.style.marginBlockEnd)) project();
    });
    observer.observe(stack,{childList:true});
    expiry = setTimeout(restore,1000);
    if (beforeBody(target)) revealNative();
  };
}

function hmbGuardPendingAgentEditor(container,ticket) {
  const host=hmbAgentNodeRoot(container);
  if(!host?.addEventListener)return ()=>{};
  // The SDK owns native parameter rows and their element IDs. Quarantine only
  // those editors and Shot actions while their identity is unconfirmed. The
  // host header, Delete menu and canvas must remain usable even after a lost
  // ACK; guarding the whole node made a local transport error look like a hang.
  const guard=event=>{
    if(Number(event.button)===1 || event.target?.closest?.(".react-flow__handle,.react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']"))return;
    if(ticket.recovering && event.target?.closest?.(".agent-shot-run")===container.querySelector?.(".agent-shot-run"))return;
    const action=event.target?.closest?.(".agent-shot-tab,.agent-shot-run,.agent-shot-reset,.agent-shot-indicator");
    const parameter=event.target?.closest?.("[data-parameter-name],[data-parameter],[data-parameter-key]");
    const name=String(parameter?.getAttribute?.("data-parameter-name") || parameter?.getAttribute?.("data-parameter") || parameter?.getAttribute?.("data-parameter-key") || "");
    const nativeEditor=parameter && host.contains?.(parameter) && name!=="HMB_AGENT_UI" && !/^HMB_AGENT_SHOT_ROW_[1-5]$/.test(name);
    if(!action && !nativeEditor)return;
    event.preventDefault?.();event.stopImmediatePropagation?.();event.stopPropagation?.();
  };
  const events=["pointerdown","mousedown","click","dblclick","keydown","beforeinput","input","change","paste","drop"];
  for(const name of events)host.addEventListener(name,guard,true);
  return ()=>{for(const name of events)host.removeEventListener(name,guard,true);};
}

const hmbAgentRenderEditorOwners = new WeakMap();
function hmbProtectAgentRenderInputs(container) {
  const host = hmbAgentNodeRoot(container);
  if (!host?.querySelectorAll) return () => {};
  const previous = hmbAgentRenderEditorOwners.get(host);
  if (previous) {
    previous.owners.add(container);
    return () => previous.release(container);
  }
  const owned = new Map();
  const authored = row => /^(?:model_provider|model|agent|include_details|output_language|output_schema|additional_context|agent_memory|prompt|tools|rulesets|tools_.+|rulesets_.+|behavior.*)$/i.test(row.getAttribute("data-parameter-name"));
  const restore = (row,filter) => {row.inert = false; row.style.filter = filter; owned.delete(row);};
  const protectRow = row => {
    if (!authored(row) || !host.contains(row)) {
      if (owned.has(row)) restore(row, owned.get(row));
      return;
    }
    if (row.inert) return;
    if (!owned.has(row)) owned.set(row, row.style.filter);
    row.inert = true;
    row.style.filter = "saturate(.2)";
  };
  const selector = "[data-parameter-name]";
  for (const row of host.querySelectorAll(selector)) protectRow(row);
  // Progress text is repainted frequently while rendering. Only newly added
  // subtrees and renamed native rows can introduce additional inputs.
  const protectChanges = records => {
    let removed = false;
    for (const change of records) {
      if (change.type === "attributes") {
        protectRow(change.target);
        continue;
      }
      if (!removed) for (const node of change.removedNodes) {
        if (node.nodeType === 1) { removed = true; break; }
      }
      for (const node of change.addedNodes) {
        if (node.nodeType !== 1 || !host.contains(node)) continue;
        if (node.matches(selector)) protectRow(node);
        if (node.childElementCount) for (const row of node.querySelectorAll(selector)) protectRow(row);
      }
    }
    if (removed) for (const [row,filter] of owned) if (!host.contains(row)) restore(row,filter);
  };
  const Observer = host.ownerDocument?.defaultView?.MutationObserver;
  const observer = Observer ? new Observer(protectChanges) : null;
  observer?.observe(host, {subtree:true,childList:true,attributes:true,attributeFilter:["data-parameter-name"]});
  const owners = new Set([container]);
  const release = owner => {
    owners.delete(owner);
    if (owners.size) return;
    observer?.disconnect();
    for (const [row,filter] of owned) restore(row,filter);
    hmbAgentRenderEditorOwners.delete(host);
  };
  hmbAgentRenderEditorOwners.set(host,{owners,release});
  return () => release(container);
}

let hmbAgentRowCss;
function hmbAcquireAgentRowStyle(container) {
  // A stock or cached Desktop can prepend an Enlarge toolbar even when the
  // editor patch is absent. Cover both its empty sizing copy and the live row
  // to collapse the toolbar without detaching React-owned elements.
  // WidgetLoader may import a separate module for every row. Keep one sheet
  // outside the reordered stack, shared by the rows in this document or shadow.
  const doc = container.ownerDocument, root = container.getRootNode?.();
  const host = root?.host ? root : doc?.head;
  const css = () => hmbAgentRowCss ??= hmbScopeWidgetStyleMarkup(
    renderAgentDashboard(hmbAgentState({value:{}}),container),".hmb-agent-dashboard",
  ).match(/<style>([\s\S]*?)<\/style>/)?.[1] || "";
  if (!host?.appendChild || !doc?.createElement) return {style:`<style>${css()}</style>`};
  const key = "__HMB_AGENT_ROW_STYLE_V1__";
  let shared = host[key];
  if (!shared || shared.sheet.parentNode !== host) {
    const sheet = doc.createElement("style");
    sheet.setAttribute("data-hmb-agent-row-style", "");
    sheet.textContent = css();
    host.appendChild(sheet);
    shared = host[key] = {sheet, users:0};
  }
  shared.users++;
  return {style:"", release(){
    if (--shared.users === 0 && host[key] === shared) {
      shared.sheet.remove();
      delete host[key];
    }
  }};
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
    .hmb-confirm-shot-reset button{min-width:78px;padding:6px 14px;border:1px solid #52607b;border-radius:6px;background:#1b253a;color:inherit;font:inherit}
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

function hmbAgentShotRowWidget(container, initialProps) {
  if (!container) return {cleanup(){},update(){}};
  if (container.__hmbAgentRowHandle) {
    container.__hmbAgentRowHandle.update(initialProps);
    return container.__hmbAgentRowHandle;
  }
  let props=initialProps || {};let disposed=false;let channel="";let acceptedAck="";let lastError="";let lastRejected=false;
  const retiredAcks=new Set();
  const channels=hmbAgentChannels(container);
  const channelEntry=()=>channels.get(channel);
  const refreshChannel=()=>{const themed=new Set();for(const owner of channelEntry()?.owners || [])owner.refresh(themed);};
  const releaseTheme=()=>{
    const entry=channelEntry(),current=entry?.theme;
    if(current?.deferred?.owner===owner)delete current.deferred;
    if(current?.owner!==owner)return;
    delete entry.theme;
    // A catalog change can send the replacement before it removes the
    // selected shot. Promote the replacement only if it is still selected.
    if(current.deferred){
      entry.theme=current.deferred;
      current.deferred.owner.refresh();
    }
  };
  const unregister=()=>{
    const entry=channelEntry();if(!entry)return;
    if(entry.pending?.owner===container)finish(entry.pending);
    if(entry.placement?.owner===container)entry.placement.restore();
    if(entry?.releaseText?.owner===container)entry.releaseText();
    releaseTheme();
    entry.owners.delete(owner);
    if(!entry.owners.size)channels.delete(channel);
  };
  const register=()=>{
    const next=hmbAgentShotRowState(props).shot.channel_uuid || "";
    if(next===channel)return;
    unregister();
    channel=next;
    acceptedAck="";
    retiredAcks.clear();
    if(!channel)return;
    if(!channels.has(channel))channels.set(channel,{owners:new Set(),pending:null});
    channelEntry().owners.add(owner);
  };
  const rememberTheme=(state,previous)=>{
    const entry=channelEntry();
    if(!entry)return;
    const confirmed=entry.theme;
    if(!state.selected)return releaseTheme();
    // The host retains each row's last request ID even after deselection.
    // A replay with that same ID (including an empty initial ID) cannot
    // supersede another row's confirmed switch. Locks and status still update.
    const pending=entry.pending;
    const acknowledged=pending?.owner===container && pending.acceptedIds.has(state.request_id);
    const sameShot=confirmed?.shotUuid===state.shot.shot_uuid;
    const theme={owner,shotUuid:state.shot.shot_uuid,
      acknowledged:acknowledged || (sameShot && confirmed.acknowledged)};
    if(!sameShot && confirmed?.acknowledged && !acknowledged &&
        (!previous || previous.request_id===state.request_id)){
      confirmed.deferred=theme;
      return;
    }
    entry.theme=theme;
  };
  // The new row's ACK can precede the old row's deselection by one or more
  // frames. Use the same confirmed UUID as this Agent's header in that gap.
  const superseded=state=>{
    if(!state.selected)return false;
    const confirmed=channelEntry()?.theme;
    return Boolean(confirmed && confirmed.shotUuid!==state.shot.shot_uuid);
  };
  const finish=(ticket,error)=>{const entry=channelEntry();if(entry?.pending!==ticket)return;for(const id of ticket.frames)cancelAnimationFrame(id);clearTimeout(ticket.fallback);clearTimeout(ticket.expiry);ticket.liveCleanup?.();ticket.guardCleanup?.();entry.pending=null;if(error && !disposed)lastError=String(error?.message||error);refreshChannel();};
  const recover=(ticket,error)=>{if(disposed || channelEntry()?.pending!==ticket)return;ticket.liveCleanup?.();ticket.liveCleanup=null;ticket.recovering=true;lastRejected=false;lastError=String(error?.message||error);clearTimeout(ticket.expiry);refreshChannel();};
  const reject=(ticket,error)=>{
    if(disposed || channelEntry()?.pending!==ticket)return;
    for(const id of ticket.acceptedIds)retiredAcks.add(id);
    while(retiredAcks.size>256)retiredAcks.delete(retiredAcks.values().next().value);
    lastRejected=true;finish(ticket,error);
  };
  container.classList?.add("nodrag");container.classList?.remove("nopan");
  container.setAttribute?.("data-hmb-node-delete-protected","true");
  const state=hmbAgentShotRowState(props);
  const {style, release:releaseRowStyle}=hmbAcquireAgentRowStyle(container);
  container.innerHTML=style+`<div class="hmb-agent-dashboard hmb-agent-shot-accordion nodrag" style="height:42px;border-radius:7px;box-shadow:none" data-shot-number="${state.shot.number || 1}"><div class="agent-shot-row" style="height:40px" data-shot-number="${state.shot.number || 1}"><button type="button" class="agent-shot-tab nodrag" data-agent-shot="${hmbAgentEscape(state.shot.shot_uuid || "")}" aria-expanded="false"><span class="agent-row-number"></span><b></b></button><button type="button" class="agent-shot-reset nodrag">초기화</button><button type="button" class="agent-shot-indicator nodrag" tabindex="-1"><span class="agent-row-status"></span><span class="agent-row-chevron" aria-hidden="true"></span></button><button type="button" class="agent-shot-run nodrag" aria-label="Run Shot Agent"></button></div></div>`;
  const root=container.querySelector(".hmb-agent-dashboard"),row=container.querySelector(".agent-shot-row"),select=container.querySelector(".agent-shot-tab"),run=container.querySelector(".agent-shot-run");
  let releaseNativeEditor = null;
  const resetButton=container.querySelector(".agent-shot-reset"),indicator=container.querySelector(".agent-shot-indicator");
  let confirmation=null;
  const number=select.querySelector(".agent-row-number"),label=select.querySelector("b"),status=indicator.querySelector(".agent-row-status"),chevron=indicator.querySelector(".agent-row-chevron");
  let presentationSignature="";
  const refresh=(themed)=>{
    const raw=hmbAgentShotRowState(props);const shot=raw.shot;
    const canonical=superseded(raw) ? {...raw,selected:false,expanded:false} : raw;
    const ticket=channelEntry()?.pending;
    const switching=ticket?.kind==="select" && !ticket.recovering;
    const own=ticket?.owner===container;
    const current=switching ? {...canonical,selected:own,expanded:own && ticket.expanded} : canonical;
    const protectEditor = canonical.selected && canonical.expanded && canonical.render_locked;
    if (protectEditor && !releaseNativeEditor) releaseNativeEditor = hmbProtectAgentRenderInputs(container);
    if (!protectEditor && releaseNativeEditor) {releaseNativeEditor(); releaseNativeEditor = null;}
    const recovering=own && ticket?.recovering;
    const savedResult=typeof current.display_page?.output==="string" ? current.display_page.output : "";
    const resultAvailable=current.status==="succeeded" && Boolean(savedResult.trim()) && !current.expanded;
    const text=canonical.render_locked ? "로동중... 수정불가" : canonical.routing_pending ? "샷 연결 확인 중…" : own ? (recovering ? "응답 확인 필요" : switching ? "전환 중…" : "전달 중…") : lastError ? (lastRejected ? "요청 거절됨" : "응답 확인 필요") : hmbAgentProgressLabel(current, ({preparing:"소스 준비 중…",running:"Agent 실행 중…",succeeded:current.stage_completed?(resultAvailable?"완료 · 결과 보기":"완료"):"",failed:"실패",cancelled:"취소"})[current.status] || "");
    const running=["preparing","running"].includes(current.status),runText=recovering ? "↻" : running ? "■" : "▷";
    const title=recovering?"현재 상태만 확인합니다. Agent/Run은 다시 실행하지 않습니다.":lastError || (running?"이 샷 Agent만 취소":"이 샷 Agent만 실행");
    const unavailable=Boolean(canonical.routing_pending) || !shot.shot_uuid;
    const disabled=Boolean(ticket) || unavailable;
    // The owning row must still be able to query a failed switch during a render.
    const runDisabled=unavailable || (!recovering && (Boolean(ticket) || canonical.render_locked));
    // The host may update geometry independently of the authored value.
    for(const [key,value] of [["height","42px"],["min-height","42px"],["max-height","42px"],["flex","0 0 42px"],["overflow","hidden"]])if(container.style?.getPropertyValue?.(key)!==value)container.style?.setProperty?.(key,value,"important");
    const resultTitle=resultAvailable ? "클릭하여 저장된 FINAL TEXT를 확인합니다.\n"+savedResult.slice(0,600)
      : current.expanded ? "현재 편집 중인 샷입니다." : "클릭하여 이 샷을 엽니다.";
    const signature=JSON.stringify([shot,current.selected,current.expanded,current.stage_completed,current.render_locked,text,runText,title,resultTitle,Boolean(ticket),disabled,runDisabled,Boolean(props.disabled)]);
    if(confirmation && (!confirmation.modal.open || !confirmation.valid())){confirmation.close();confirmation=null;}
    if(signature===presentationSignature)return;
    presentationSignature=signature;
    const visibility=shot.shot_uuid ? "" : "hidden";
    if(row.style.visibility!==visibility)row.style.visibility=visibility;
    hmbAgentSetAttribute(root,"data-shot-number",String(shot.number || 1));hmbAgentSetAttribute(row,"data-shot-number",String(shot.number || 1));
    hmbAgentSetAttribute(row,"data-active",String(current.selected));hmbAgentSetAttribute(row,"data-shot-uuid",shot.shot_uuid || "");
    hmbAgentSetAttribute(row,"data-render-locked",String(current.render_locked));
    hmbAgentSetAttribute(row,"data-stage-completed",String(current.stage_completed));
    hmbAgentSetAttribute(number,"data-hmb-shot-check",String(current.stage_completed));
    hmbAgentSetAttribute(number,"title",current.stage_completed?"완료":"");
    hmbAgentSetAttribute(select,"data-agent-shot",shot.shot_uuid || "");hmbAgentSetAttribute(select,"aria-expanded",String(current.expanded));hmbAgentSetAttribute(select,"aria-pressed",String(current.selected));
    hmbAgentSetAttribute(select,"title",resultTitle);
    if(number.textContent!==String(shot.number||0).padStart(2,"0"))number.textContent=String(shot.number||0).padStart(2,"0");
    if(label.textContent!==(shot.name||""))label.textContent=shot.name||"";
    if(status.textContent!==text)status.textContent=text;
    const arrow=current.expanded ? "▾" : "▸";if(chevron.textContent!==arrow)chevron.textContent=arrow;
    if(run.textContent!==runText)run.textContent=runText;
    hmbAgentSetAttribute(run,"aria-label",recovering?"Refresh Agent Shot":running?"Cancel Shot Agent":"Run Shot Agent");hmbAgentSetAttribute(run,"title",title);
    hmbAgentSetAttribute(row,"aria-busy",String(Boolean(ticket)));
    if(select.disabled!==disabled)select.disabled=disabled;
    if(indicator.disabled!==disabled)indicator.disabled=disabled;
    hmbAgentSetAttribute(indicator,"title",text || resultTitle);
    hmbAgentSetAttribute(indicator,"aria-label","샷 열기");
    hmbAgentSetAttribute(resetButton,"aria-label",(shot.name || "")+" 초기화");
    const resetDisabled=disabled || canonical.render_locked || running || Boolean(props.disabled);
    if(resetButton.disabled!==resetDisabled)resetButton.disabled=resetDisabled;
    if(run.disabled!==runDisabled)run.disabled=runDisabled;
    const host=hmbAgentNodeRoot(container);
    if (themed?.has(host)) return;
    themed?.add(host);
    const header=host?.querySelector?.(".hmb-agent-dashboard:not(.hmb-agent-shot-accordion)");
    const headerContainer=header?.parentElement,headerProps=headerContainer?.__hmbAgentLatestProps;
    if(headerProps)hmbAgentSetAttribute(header,"data-shot-number",String(hmbAgentDisplayShotNumber(headerContainer,hmbAgentState(headerProps))));
  };
  const send=(kind)=>{
    if(kind==="reset" && resetButton.disabled)return;
    if (!["select","refresh"].includes(kind) && hmbAgentShotRowState(props).render_locked) return;
    const previous=channelEntry()?.pending;
    if(disposed || (previous && !(kind==="refresh" && previous.recovering && previous.owner===container)) || typeof props.onChange!=="function")return;
    const current=hmbAgentShotRowState(props);if(!current.shot.shot_uuid || current.routing_pending)return;
    // A selection changes pages. The last open page stays open, without
    // even a pending highlight or a redundant SDK round trip.
    if(kind==="select" && current.selected && current.expanded && !superseded(current))return;
    const bytes=new Uint8Array(16);crypto.getRandomValues(bytes);
    const requestId=Array.from(bytes,byte=>byte.toString(16).padStart(2,"0")).join("");
    const acceptedIds=new Set([...(previous?.acceptedIds || []),requestId]);
    while(acceptedIds.size>256)acceptedIds.delete(acceptedIds.values().next().value);
    const mutationIds=new Set(previous?.mutationIds || []),rejectedIds=new Set(previous?.rejectedIds || []);
    if(kind!=="refresh")mutationIds.add(requestId);
    const ticket={owner:container,kind,requestId,acceptedIds,mutationIds,rejectedIds,
      shotUuid:current.shot.shot_uuid,shotNumber:current.shot.number,expanded:true,frames:[],dispatched:false};
    const {rejected_request_id:_rejectedRequest,error_code:_errorCode,display_page:_displayPage,...commandState}=current;
    const next={...commandState,action:{kind,request_id:requestId,...(kind==="select" ? {expanded:ticket.expanded} : {})}};
    lastError="";lastRejected=false;
    if(previous)finish(previous);
    channelEntry().placement?.restore();
    channelEntry().releaseText?.();
    // Read the stable form before changing the busy flags, theme and tab order.
    // Otherwise reading the textarea bounds forces layout of the entire flow.
    const layout=kind==="select" && current.display_page && typeof props.onLiveChange==="function"
      ? hmbAgentMeasureText(container,current.display_page) : null;
    channelEntry().pending=ticket;ticket.guardCleanup=hmbGuardPendingAgentEditor(container,ticket);refreshChannel();
    const dispatch=()=>{
      if(disposed || channelEntry()?.pending!==ticket || ticket.dispatched)return;
      if(props.disabled && !["refresh","cancel_selected"].includes(kind)){
        reject(ticket,new Error("Griptape에서 잠긴 요청은 전달하지 않았습니다. 잠금이 해제된 후 다시 선택하세요."));return;
      }
      ticket.dispatched=true;clearTimeout(ticket.fallback);
      let result;try{result=props.onChange(next);}catch(error){recover(ticket,error);return;}
      // onChange clears the host's live-value store; project only afterwards.
      // A synchronous ACK already finished the lease and must win over preview.
      if(kind==="select" && ticket.expanded && channelEntry()?.pending===ticket &&
          current.display_page && typeof props.onLiveChange==="function"){
        const entry=channelEntry(), live=props.onLiveChange;
        const preview=hmbAgentPreparedText(container,current.display_page,entry,layout,true);
        const useLive=!preview || preview.needsLive;
        let restoreOrder;
        const clearPage=()=>{
          if (useLive) {
            try{live(Object.fromEntries(Object.keys(current.display_page).map(key=>[key,undefined])));}catch{}
          }
          preview?.finish(ticket.committed);
        };
        ticket.liveCleanup=()=>{
          if (restoreOrder) restoreOrder(ticket.committed,clearPage);
          else clearPage();
        };
        try {
          if (useLive) live(current.display_page);
          if (entry.pending===ticket) restoreOrder=hmbPreviewAgentRowOrder(container,entry);
        } catch { /* Hosts without live projection keep the normal native page. */ }
      } else if (kind==="select" && channelEntry()?.pending===ticket) {
        hmbAgentHoldNativeOrder(container,channelEntry(),ticket);
      }
      // Resolution alone only confirms delivery. Keep the row/Run lease until
      // its canonical request ID acknowledges the actual native editor change.
      Promise.resolve(result).catch(error=>recover(ticket,error));
    };
    ticket.expiry=setTimeout(()=>recover(ticket,new Error("Agent 응답을 확인하지 못했습니다. ↻로 현재 상태를 확인하세요. Agent/Run은 자동 재전송하지 않습니다.")),15000);
    // Sending a page command is cheap. Waiting two animation frames added a
    // visible delay and could stall indefinitely in a throttled Desktop view.
    dispatch();
  };
  const selectClick=event=>{
    // A shot switch is local to this Agent. Selecting the enclosing Flow node
    // as well forces a second editor commit before the first frame can paint.
    event?.stopPropagation();
    send("select");
  };
  const runClick=()=>send(channelEntry()?.pending?.recovering ? "refresh" : ["preparing","running"].includes(hmbAgentShotRowState(props).status)?"cancel_selected":"run_selected");
  const resetClick=event=>{
    event.stopPropagation();
    if(event.detail>1 || confirmation?.modal.open || resetButton.disabled)return;
    const before=hmbAgentShotRowState(props),shot=before.shot;
    const active=()=>channelEntry()?.theme?.shotUuid;
    const selected=active();
    const valid=()=>{
      const current=hmbAgentShotRowState(props);
      return !disposed && !channelEntry()?.pending && !props.disabled && !current.routing_pending &&
        !current.render_locked && !["running","preparing"].includes(current.status) &&
        current.selected===before.selected && selected===active() && current.shot.shot_uuid===shot.shot_uuid &&
        current.shot.channel_uuid===shot.channel_uuid && current.shot.number===shot.number &&
        current.shot.name===shot.name && current.shot.revision===shot.revision;
    };
    if(valid())confirmation=hmbConfirmShotReset(resetButton,shot,"선택한 샷의 에이전트를 초기화 할까요?",
      "프롬프트와 연결은 유지하고 해당 샷의 에이전트 결과와 실행 상태만 초기화",valid,()=>send("reset"));
  };
  indicator.addEventListener("click",selectClick);resetButton.addEventListener("click",resetClick);
  const keydown=event=>{if(["Backspace","Delete"].includes(event.key))event.stopPropagation?.();};
  const pointerdown=event=>{if(Number(event.button)!==1)event.stopPropagation?.();};
  select.addEventListener("click",selectClick);run.addEventListener("click",runClick);container.addEventListener?.("keydown",keydown);container.addEventListener?.("pointerdown",pointerdown);
  const owner={refresh,container};
  const handle={update(next){
    if(disposed)return;
    const incoming=hmbAgentShotRowState(next || props),previous=hmbAgentShotRowState(props);
    const same=incoming.shot.channel_uuid===previous.shot.channel_uuid && incoming.shot.shot_uuid===previous.shot.shot_uuid;
    const pending=channelEntry()?.pending;
    const rejected=pending?.owner===container && pending.acceptedIds.has(incoming.rejected_request_id);
    if(rejected){
      pending.rejectedIds.add(incoming.rejected_request_id);
      const error=new Error(incoming.error_code==="SHOT_RESET_BLOCKED"?"실행 또는 잠금 상태를 확인한 뒤 다시 초기화하세요.":"샷 목록이 변경되어 요청이 적용되지 않았습니다. 현재 샷을 다시 선택하세요.");
      // A rejection of a later read-only Refresh says nothing about an older
      // uncertain mutation. Keep that lease until its own NACK or exact ACK.
      if([...pending.mutationIds].every(id=>pending.rejectedIds.has(id)))reject(pending,error);
      else recover(pending,error);
    }
    // A late unacknowledged echo must not move the editor highlight backwards.
    if(same && !rejected && (retiredAcks.has(incoming.request_id) || (acceptedAck && !incoming.request_id)))return;
    // The SDK keeps five row parameter IDs while catalog numbering can move a
    // different UUID into a row. An acknowledgement belongs to that UUID,
    // never to the row's previous occupant or its replacement after deletion.
    if(!same){releaseTheme();acceptedAck="";retiredAcks.clear();if(!rejected){lastError="";lastRejected=false;}}
    props=next || props;register();
    if(!same || incoming.selected!==previous.selected || incoming.shot.number!==previous.shot.number ||
        incoming.request_id!==previous.request_id)rememberTheme(incoming,same ? previous : null);
    const ticket=channelEntry()?.pending;
    // The read-only pair may be shown while the SDK is still restoring
    // siblings. Keep the pending editor guard and all action leases intact.
    if (same && ticket?.owner===container && ticket.pageArrived && incoming.display_page &&
        !incoming.routing_pending && !rejected && incoming.shot.number===ticket.shotNumber &&
        incoming.request_id===previous.request_id && !ticket.acceptedIds.has(incoming.request_id))
      ticket.pageArrived(incoming.display_page);
    if(ticket?.owner===container && (!same || ticket.acceptedIds.has(incoming.request_id))){
      if(ticket.acceptedIds.has(incoming.request_id)){
        ticket.committed=same && incoming.selected && incoming.expanded;
        if (ticket.committed) ticket.replyPage=incoming.display_page;
        for(const id of ticket.acceptedIds)if(id!==incoming.request_id)retiredAcks.add(id);
        if(acceptedAck)retiredAcks.add(acceptedAck);acceptedAck=incoming.request_id;lastError="";
      }
      finish(ticket);
    }else if(incoming.request_id){if(acceptedAck && acceptedAck!==incoming.request_id)retiredAcks.add(acceptedAck);acceptedAck=incoming.request_id;}
    while(retiredAcks.size>256)retiredAcks.delete(retiredAcks.values().next().value);
    refresh();
  },cleanup(){
    releaseNativeEditor?.();
    if(disposed)return;disposed=true;unregister();
    releaseRowStyle?.();
    confirmation?.close();confirmation=null;
    indicator.removeEventListener("click",selectClick);resetButton.removeEventListener("click",resetClick);
    select.removeEventListener("click",selectClick);run.removeEventListener("click",runClick);container.removeEventListener?.("keydown",keydown);container.removeEventListener?.("pointerdown",pointerdown);container.removeAttribute?.("data-hmb-node-delete-protected");delete container.__hmbAgentRowHandle;container.innerHTML="";
  }};
  container.__hmbAgentRowHandle=handle;register();rememberTheme(state);refresh();return handle;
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
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "agent", allowControl: (target, props, container) => {
    if (hmbAgentNativeHeaderTarget(target)) return true;
    const button = target?.closest?.(".agent-shot-run");
    if (!button) return false;
    const channels = hmbAgentChannels(container);
    const state = hmbAgentShotRowState(props), pending = channels.get(state.shot.channel_uuid)?.pending;
    return ["preparing","running"].includes(state.status) || Boolean(pending?.recovering && pending.owner === container);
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
  return attachHmbPanel(HMBAgentLibraryWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBAgentLibraryWidget(container, props) {
  const measured = hmbAgentMeasurements.get(container);
  if (measured) { measured.update(props); return measured; }
  if (!container?.__hmbNativeUiContract && hmbAgentMeasuring(container)) return hmbMeasureAgent(container, props);
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
