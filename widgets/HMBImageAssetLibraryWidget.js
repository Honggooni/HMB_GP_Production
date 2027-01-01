// Standalone Griptape widgets load as individual modules. Keep this dialog in sync in both libraries.
function projectFolderMemory(container) {
  return container.__hmbFolderMemory ||= {profiles:new Map(), selections:new Map(), project:"", pending:null};
}

function rememberProjectFolderProfile(memory, uid, value, confirmed = false) {
  if (!uid || !value?.revision || !Array.isArray(value.links)) return;
  const previous = memory.profiles.get(uid);
  if (previous) {
    const incoming = Number.isSafeInteger(value.generation) ? value.generation : -1;
    const current = Number.isSafeInteger(previous.generation) ? previous.generation : -1;
    if (incoming < current || (!confirmed && incoming === current && previous.revision !== value.revision
        && (current >= 0 || previous.confirmed))) return;
    if (previous.revision === value.revision && incoming === current) {
      if (confirmed) previous.confirmed = true;
      return;
    }
    if (value.selected_site_id !== previous.selected_site_id && memory.selections.get(uid) === previous.selected_site_id) {
      memory.selections.set(uid, value.selected_site_id || "");
    }
  }
  memory.profiles.set(uid, {revision:value.revision, generation:value.generation, selected_site_id:value.selected_site_id || "",
    write_site_id:value.write_site_id || "hq", links:value.links.map(link=>({...link})), confirmed:confirmed || previous?.confirmed === true});
}

function syncProjectFolderProfiles(container, snapshot, receiptOnly = false) {
  const memory = container.__hmbFolderMemory;
  if (!memory) return;
  // A missing entry in a partial snapshot says nothing about a saved folder.
  // Explicit profiles, including empty tombstones, carry the workstation's durable generation.
  if (!receiptOnly) {
    rememberProjectFolderProfile(memory, snapshot.project_uid, snapshot.site_settings);
    for (const [id, value] of Object.entries(snapshot.site_profiles || {})) {
      rememberProjectFolderProfile(memory, id, value);
    }
  }
  const req = memory.pending, result = snapshot.site_settings_result;
  if (!req || result?.request_id !== req.request_id || result.project_uid !== req.project_uid) return null;
  memory.pending = null;
  rememberProjectFolderProfile(memory, req.project_uid, result, true);
  const current = memory.profiles.get(req.project_uid);
  if (result.ok && !result.cancelled && req.action === "browse_add"
      && current && current.revision === result.revision && current.generation === result.generation
      && current.links.some(link => link.id === result.added_site_id)) {
    memory.selections.set(req.project_uid, result.added_site_id);
  }
  return {req, result};
}

function openProjectFolderCards(container, state, options) {
  container.__hmbFolderCards?.close();
  const doc = container.ownerDocument, sound = options.media === "sound";
  const leaf = path => String(path || "").replace(/[/\\]+$/, "").split(/[/\\]/).pop() || "";
  const memory = projectFolderMemory(container);
  let projects = new Map();
  const dialog = doc.createElement("dialog");
  dialog.className = "hmb-project-folders nodrag nopan nowheel";
  dialog.setAttribute("aria-label", "프로젝트 Add");
  dialog.innerHTML = `<style>
.hmb-project-folders{position:fixed;inset:0;margin:auto;height:fit-content;box-sizing:border-box;color-scheme:dark;width:min(540px,94vw);max-height:86vh;padding:0;background:#101725;color:#e6edf7;border:1px solid #46546d;border-radius:12px;box-shadow:0 16px 60px #000a;font:14px/1.4 system-ui,sans-serif;overflow:auto}
.hmb-project-folders::backdrop{background:#06091099}
.hmb-project-folders *{box-sizing:border-box}
.hmb-project-folders header,.hmb-project-folders footer{display:flex;gap:9px;align-items:center}
.hmb-project-folders header{padding:12px 16px;background:linear-gradient(110deg,#4e253f,#182236 70%);border-bottom:1px solid #3b475b;font-size:16px;font-weight:700}
.hmb-project-folders header button{margin-left:auto}
.hmb-project-folders section{padding:16px}
.hmb-project-folders label,.hmb-project-folders [data-pf-heading]{display:block;margin:0 0 6px;color:#c4cfdf;font-size:13px}
.hmb-project-folders select,.hmb-project-folders button{font:inherit;color:inherit;background:#131c2c;border:1px solid #42506a;border-radius:6px;padding:6px 11px}
.hmb-project-folders button{cursor:pointer}
.hmb-project-folders button:enabled:active{outline:2px solid #89d5ff;outline-offset:-3px}
.hmb-project-folders button:disabled{opacity:.45;cursor:default}
.hmb-project-folders :focus-visible{outline:2px solid #65dbed;outline-offset:2px}
.hmb-project-folders select{width:100%;height:36px;background:#0c1320}
.hmb-project-folders .pf-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(195px,100%),1fr));gap:8px;max-height:40vh;overflow:auto;padding:3px}
.hmb-project-folders .pf-card{min-width:0;border:1px solid #42506a;border-radius:6px;background:#131c2c;overflow:hidden}
.hmb-project-folders .pf-card:has([aria-pressed=true]){border-color:#42c2d4;background:#123444}
.hmb-project-folders .pf-select{display:flex;align-items:center;gap:10px;width:100%;min-height:50px;text-align:left;border:0;background:transparent}
.hmb-project-folders .pf-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.hmb-project-folders .pf-icon{color:#7ccadc}
.hmb-project-folders [data-pf-status]{min-height:1.5em;color:#9cabbf;font-size:12px;margin:9px 0;overflow-wrap:anywhere}
.hmb-project-folders footer{justify-content:flex-end;border-top:1px solid #334054;padding:10px 16px}
.hmb-project-folders [data-pf-add]{background:#225368;border-color:#387f90}
.hmb-project-folders .pf-controls{margin-top:14px}
.hmb-project-folders [hidden]{display:none!important}
</style>`
    + '<header><span class="pf-icon" aria-hidden="true">▱</span><span data-pf-title></span><button type="button" data-pf-close>×</button></header>'
    + '<section><label><span data-pf-project-label></span><select data-pf-project></select></label><div class="pf-controls"><strong data-pf-heading></strong><div class="pf-grid" data-pf-cards></div></div>'
    + '<div data-pf-status role="status" aria-live="polite"></div></section>'
    + '<footer><button type="button" data-pf-add></button><button type="button" data-pf-remove></button>'
    + (sound ? '<button type="button" data-pf-done></button>' : '') + '</footer>';
  const find = name => dialog.querySelector("[data-pf-" + name + "]");
  const select = find("project"), closeButton = find("close"), add = find("add"), remove = find("remove"), done = find("done");
  find("title").textContent = "프로젝트 Add";
  find("project-label").textContent = "프로젝트";
  find("heading").textContent = "프로젝트 폴더";
  add.textContent = "추가"; remove.textContent = "삭제";
  if (done) done.textContent = "완료";
  closeButton.setAttribute("aria-label", "닫기");
  let project = memory.pending?.project_uid || memory.project, disposed = false, confirmRequest = "";
  const notice = (text, failed = false) => {
    const status = find("status");
    status.title = failed ? text || "" : "";
    status.textContent = failed && !/[가-힣]/.test(text) ? "폴더 설정을 저장하지 못했습니다. 경로와 연결 상태를 확인하세요." : text || "";
  };
  const profile = () => memory.profiles.get(project);
  const selectedId = () => memory.selections.get(project) || (sound && project ? profile()?.selected_site_id || "hq" : "");
  const writeId = () => profile()?.write_site_id || "hq";
  function useSnapshot(snapshot) {
    // The editor may publish the local project catalog after the dialog opens.
    const available = sound && Array.isArray(snapshot.site_projects) ? snapshot.site_projects : snapshot.projects || [];
    const next = new Map();
    for (const row of [...available, {project_uid:snapshot.project_uid, project_id:snapshot.project_id, path:snapshot.project_root}]) {
      const id = String(row.project_uid || (row.project_id === snapshot.project_id && snapshot.project_uid) || row.project_id || "");
      const path = String((sound && row.project_root) || row.path || row.project_root || "");
      if (sound && leaf(path).toLowerCase() !== "ai_ct_audio") continue;
      if (id && path && !next.has(id)) next.set(id, {path,name:row.name || row.project_id || leaf(path)});
    }
    const changed = next.size !== projects.size || [...next].some(([id, row]) => {
      const old = projects.get(id); return !old || old.path !== row.path || old.name !== row.name;
    });
    if (changed || !next.has(project)) {
      projects = next;
      if (!projects.has(project)) {
        project = [memory.pending?.project_uid, memory.project, snapshot.project_uid].find(id=>projects.has(id)) || projects.keys().next().value || "";
      }
      select.replaceChildren();
      for (const [id, row] of projects) select.add(new doc.defaultView.Option(row.name, id));
      select.value = project;
    }
    if (project) memory.project = project;
    return changed;
  }
  function paint(focusSite = null) {
    const grid = find("cards");
    if (!focusSite && grid.contains(doc.activeElement)) focusSite = doc.activeElement.dataset.pfSite;
    grid.replaceChildren();
    const links = profile()?.links || [];
    // The project root is a built-in card, never a removable external link.
    const base = projects.get(project)?.path || "";
    const folders = base ? [
      ...links,
      {id: "hq", label: sound ? leaf(base) : "Ai_Ct_image", root: base},
    ] : links;
    const pending = memory.pending;
    let selected = selectedId();
    if (!folders.some(folder => folder.id === selected)) {
      selected = [profile()?.selected_site_id, folders[0]?.id].find(id=>folders.some(folder=>folder.id === id)) || "";
      memory.selections.set(project, selected);
    }
    for (const item of folders) {
      const card = doc.createElement("div"), button = doc.createElement("button"), icon = doc.createElement("span"), name = doc.createElement("span");
      card.className = "pf-card";
      button.type = "button"; button.className = "pf-select"; button.dataset.pfSite = item.id; button.title = item.root;
      button.setAttribute("aria-pressed", String(item.id === selected));
      button.disabled = !!pending;
      icon.className = "pf-icon"; icon.textContent = "📁"; icon.setAttribute("aria-hidden","true");
      name.className = "pf-name"; name.textContent = item.label || leaf(item.root);
      button.append(icon,name); card.appendChild(button); grid.appendChild(card);
      button.onclick = () => { memory.selections.set(project, item.id); paint(item.id); notice(item.root); };
    }
    select.disabled = !!pending;
    add.disabled = !project || !!pending;
    if (done) done.disabled = !project || !!pending;
    remove.disabled = !profile()?.revision || !!pending || !links.some(link => link.id === selected);
    if (!pending && focusSite && focusSite === selected) {
      grid.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    }
  }
  function close() {
    if (disposed) return;
    disposed = true; dialog.close(); dialog.remove(); delete container.__hmbFolderCards;
    options.trigger?.focus?.({preventScroll:true});
  }
  function request(action, extra = {}) {
    if (disposed || !project || memory.pending) return;
    const id = globalThis.crypto?.randomUUID?.() || Date.now().toString(16) + Math.random().toString(16).slice(2);
    const req = {request_id:id, project_uid:project, action, ...extra};
    memory.pending = req;
    if (action === "confirm") confirmRequest = id;
    paint();
    notice(action === "browse_add" ? "추가할 폴더를 선택하고 확인을 누르세요." : "폴더 설정 저장 중…");
    const fail = error => {
      if (memory.pending !== req) return;
      memory.pending = null;
      container.__hmbFolderCards?.failed(String(error?.message || error));
    };
    try { Promise.resolve(options.send(req)).catch(fail); } catch(error) { fail(error); }
  }
  function save(links, id) {
    if (profile()?.revision) request("update_links", {links, write_site_id:id, expected_revision:profile().revision});
  }
  function receive(snapshot, receiptOnly = false) {
    if (disposed) return;
    const before = profile();
    const acknowledged = syncProjectFolderProfiles(container, snapshot, receiptOnly);
    const changed = !receiptOnly && !memory.pending && useSnapshot(snapshot);
    if (!acknowledged && !changed && before === profile()) return;
    paint();
    if (!acknowledged) return;
    const {req,result} = acknowledged;
    if (!result.ok) {
      notice(result.message || "폴더 설정을 저장하지 못했습니다.", true); return;
    }
    if (req.action === "confirm" && req.request_id === confirmRequest) {
      const savedSelection = req.selected_site_id === "hq" ? "" : req.selected_site_id;
      if (result.revision && result.revision === profile()?.revision && Array.isArray(result.links)
          && result.selected_site_id === savedSelection && profile()?.selected_site_id === savedSelection
          && !result.cancelled) close();
      else notice("현재 폴더 설정을 다시 확인해 주세요.");
      return;
    }
    const card = find("cards").querySelector('[aria-pressed="true"]');
    notice(result.message || card?.title || "");
  }
  select.onchange = () => { memory.project = project = select.value; paint(); notice(""); };
  add.onclick = () => request("browse_add");
  if (done) done.onclick = () => request("confirm", {expected_revision:profile()?.revision || "", selected_site_id:selectedId()});
  remove.onclick = () => {
    const selected = selectedId();
    if (profile()?.links.some(link => link.id === selected)) {
      const remaining = profile().links.filter(link => link.id !== selected);
      const destination = writeId() === selected ? "hq" : writeId();
      save(remaining, destination);
    }
  };
  closeButton.onclick = close;
  dialog.addEventListener("cancel", event => { event.preventDefault(); close(); });
  dialog.addEventListener("keydown", event => {
    if (event.key === "Escape") { event.preventDefault(); close(); }
    event.stopPropagation();
  });
  for (const type of ["pointerdown","mousedown","click","wheel"]) dialog.addEventListener(type, event=>event.stopPropagation());
  container.__hmbFolderCards = {close, receive, failed:message=>{paint(); notice(message, true);}};
  syncProjectFolderProfiles(container, state);
  useSnapshot(state); paint(); doc.body.appendChild(dialog); dialog.showModal();
  if (!project) notice("먼저 프로젝트 폴더를 선택하세요.");
}
// End standalone project folder dialog.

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
const MAX_SELECTED_IMAGES = 50;
const MAX_IMAGE_ASSET_SHOTS = 5;
const MAX_SHOT_IMAGES = MAX_SELECTED_IMAGES;
const HMB_IMAGE_ASSET_SHOT_PALETTE = Object.freeze([
  Object.freeze({ number: 1, accent: "#F472B6", rgb: "244,114,182" }),
  Object.freeze({ number: 2, accent: "#3B82F6", rgb: "59,130,246" }),
  Object.freeze({ number: 3, accent: "#10B981", rgb: "16,185,129" }),
  Object.freeze({ number: 4, accent: "#8B5CF6", rgb: "139,92,246" }),
  Object.freeze({ number: 5, accent: "#EAB308", rgb: "234,179,8" }),
]);
const SHOT_ROUTING_SCHEMA = "hmb-shot-routing";
const SHOT_ROUTING_VERSION = 1;
const SHOT_HIERARCHY_SCHEMA = "hmb-shot-hierarchy";
const SHOT_HIERARCHY_EDIT_SCHEMA = "hmb-shot-hierarchy-edit";
const MAX_IMAGE_ASSET_REVISION = Number.MAX_SAFE_INTEGER;
const IMAGE_ASSET_UI_EDIT_REVISION_KEY = "ui_edit_revision";
const IMAGE_ASSET_EDIT_SCHEMA = "hmb-image-asset-edit-v1";
const IMAGE_BASH_WORKSPACE_EDIT_SCHEMA = "hmb-image-bash-workspace-edit-v1";
const ROOT_FOLDER_KEY = "$root";
const DEFAULT_FOLDER_KEY = "$default";
const MY_UPLOAD_LABEL = "My Upload";
const DEFAULT_FOLDER_LABEL = "Ai_Ct_image";
const IMAGE_ASSET_STATE_VERSION = 4;
const IMAGE_TAXONOMY_SCHEMA = "hmb-image-taxonomy";
const IMAGE_TAXONOMY_VERSION = 3;
const IMAGE_ASSET_ECHO_EXPIRY_MS = 1500;
// Search covers the complete in-memory catalog, but foreground DOM work stays
// bounded for projects containing thousands of images.
const IMAGE_ASSET_RENDER_WINDOW = 80;
const IMAGE_ASSET_THUMBNAIL_FIRST_BATCH = 12;
const IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH = 64;
const IMAGE_ASSET_THUMBNAIL_ERROR_RETRY_LIMIT = 1;
const IMAGE_ASSET_THUMBNAIL_WATCHDOG_MS = 15000;
const IMAGE_ASSET_REFRESH_RESPONSE_TIMEOUT_MS = 40000;
const IMAGE_ASSET_THUMBNAIL_WATCHDOG_RETRIES = 1;
const IMAGE_ASSET_SEARCH_DEBOUNCE_MS = 72;
const IMAGE_ASSET_LOCAL_SEARCH_DEBOUNCE_MS = 24;
const HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY =
  "__HMB_IMAGE_ASSET_THUMBNAIL_PATCH_BRIDGES_V1__";
const HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY =
  "__HMB_IMAGE_ASSET_PRESENTATION_CACHE_V1__";
const HMB_IMAGE_ASSET_PRESENTATION_CACHE_LIMIT = 32;
const IMAGE_ASSET_PROJECT_THUMBNAIL_CACHE_LIMIT = 5000;
const IMAGE_ASSET_BROWSE_CACHE_LIMIT = 12;
let imageAssetWidgetMountSequence = 0;
const imageAssetMountedContainers = new Set();
const imageAssetCompactNodeKeys = new Set();
const imageAssetNativeResizeLocks = new WeakMap();
const imageAssetImportHandleDecorations = new WeakMap();
let imageAssetSelectionCommitSequence = 0;
let imageAssetPublicationSequence = 0;
const imageAssetBashHandledEvents = new WeakSet();
let imageAssetAuthoritySequence = 0;
const IMAGE_ASSET_TRANSPORT_RETRY_MS = 32;
const IMAGE_ASSET_AUTHORITY_STAMP = Symbol("hmbImageAssetAuthorityStamp");
const IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED = Symbol.for("hmb-imageasset-authority-local-superseded-v1");
const IMAGE_ASSET_THUMBNAIL_FAILED_STAMP = Symbol("hmbImageAssetThumbnailFailed");

// Structural edits are semantic jobs, never last-value debounced snapshots.
// Only a canonical acknowledgement releases the next job. Native onChange
// returning void (or resolving a Promise) is deliberately not an acknowledgement.
export function hmbCreateImageBashEditQueue(hooks, clock = globalThis) {
  let jobs = [], active = null, timer = null, recoveryTimer = null, recoveryAttempts = 0, firstAt = 0, stopped = "", disposed = false, preparing = false;
  const notify = () => hooks.status?.({pending:jobs.length, active:Boolean(active), preparing, stopped});
  const cancelTimer = () => { if(timer !== null)clock.clearTimeout(timer); timer = null; };
  const scheduleRecovery = () => {
    if(disposed || recoveryTimer!==null || recoveryAttempts>=3 || !(active || jobs.length))return;
    recoveryTimer=clock.setTimeout(()=>{recoveryTimer=null;recoveryAttempts++;queue.recover(true);},500*2**recoveryAttempts);
  };
  const pause = message => { stopped=String(message || "연결 확인이 필요합니다.");cancelTimer();notify();
    if(/sessionId|without a session|연결|준비 중|완료 응답/.test(stopped))scheduleRecovery();
  };
  const pump = async () => {
    cancelTimer();firstAt=0;
    if(disposed || active || preparing || stopped || !jobs.length)return;
    const job=jobs[0];
    if(!hooks.owned(job)){pause("작업 연결이 변경되었습니다. 대기 작업을 취소하고 현재 작업을 확인하세요.");return;}
    preparing=true;notify();
    try {
      if(hooks.busy?.())throw Error("작업 준비 중입니다. 완료 후 연결을 확인합니다.");
      await hooks.ready(job);
      if(disposed || stopped)return;
      if(!hooks.owned(job))throw Error("작업 연결이 변경되었습니다.");
      if(hooks.busy?.())throw Error("작업 준비 중입니다. 완료 후 연결 확인을 눌러 주세요.");
      jobs.shift();active=job;preparing=false;notify();
      const started=hooks.execute(job, {
        confirmed: () => { if(disposed || active!==job)return;active=null;recoveryAttempts=0;notify();schedule(0); },
        failed: error => { if(disposed || active!==job)return;
          // This exact native guard throws before transmission. Only this
          // proven-unsent case may retain its intent for a later fresh read.
          if(String(error?.message||error).startsWith("Refusing to send SetParameterValueRequest without a session"))jobs.unshift(job);
          active=null;pause(error?.message || error);
        },
        uncertain: error => { if(disposed || active!==job)return;pause(error?.message || error); },
      });
      if(started===false && active===job){active=null;notify();schedule(0);}
    } catch(error) { if(!disposed)pause(error?.message || error); }
    finally { preparing=false;notify(); }
  };
  const schedule = delay => {
    if(disposed || stopped || active || preparing || !jobs.length)return;
    cancelTimer();timer=clock.setTimeout(pump,delay);
  };
  const queue = {
    push(job) {
      if(disposed)return false;
      // An unsent copy followed by deleting precisely that copy can cancel.
      // Source equality is never a reason to remove an authored instance.
      const index=job.operation==='remove'?jobs.findIndex(row=>row.operation==='copy'&&row.new_instance_id===job.instance_id):-1;
      if(index>=0)jobs.splice(index,1);else jobs.push(job);
      if(!firstAt)firstAt=clock.Date?.now?.() || Date.now();
      const elapsed=(clock.Date?.now?.() || Date.now())-firstAt;
      schedule(Math.min(220,Math.max(0,600-elapsed)));notify();return true;
    },
    pause,
    async recover(automatic = false) {
      if(disposed || preparing)return;
      if(recoveryTimer!==null)clock.clearTimeout(recoveryTimer);recoveryTimer=null;
      if(!automatic)recoveryAttempts=0;
      const job=active || jobs[0];if(!job){stopped="";notify();return;}
      if(!hooks.owned(job)){pause("작업 연결이 변경되었습니다. 대기 작업을 취소하세요.");return;}
      preparing=true;notify();
      try {
        if(hooks.busy?.())throw Error("작업 준비 중입니다. 완료 후 연결을 확인합니다.");
        await hooks.ready(job);
        if(disposed || !hooks.owned(job))return;
        // A timed-out request is never blindly replayed. An exact fresh
        // canonical workspace may confirm it; otherwise it stays held.
        if(active){if(!hooks.reconciled?.(active))throw Error("이전 변경의 적용 여부를 확인하지 못했습니다. 대기 취소 후 현재 목록을 확인하세요.");active=null;}
        stopped="";
      } catch(error){if(!disposed)stopped=String(error?.message || error);}
      finally{preparing=false;if(!disposed){notify();if(stopped)scheduleRecovery();else schedule(0);}}
    },
    cancel() { const cancelled=jobs;jobs=[];for(const job of cancelled)hooks.cancelled?.(job);cancelTimer();firstAt=0;if(recoveryTimer!==null)clock.clearTimeout(recoveryTimer);recoveryTimer=null;if(!active)stopped="";notify(); },
    dispose() {disposed=true;for(const job of jobs)hooks.cancelled?.(job);jobs=[];active=null;cancelTimer();if(recoveryTimer!==null)clock.clearTimeout(recoveryTimer);},
    snapshot: () => ({pending:jobs.length,active:Boolean(active),preparing,stopped}),
    render: notify,
  };
  return queue;
}

function imageAssetThumbnailBridgeRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY] instanceof Map)) {
    root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY] = new Map();
  }
  return root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY];
}

function imageAssetBridgeForNode(container, runtimeId) {
  const entry = imageAssetThumbnailBridgeRegistry()?.get(runtimeId);
  const root = container?.closest?.(".react-flow__node") || null;
  const name = clean(root?.getAttribute?.("data-id") || container?.__hmbImageAssetNativeNodeName);
  if (typeof entry?.forNode === "function") return root && name ? entry.forNode(name, root) : null;
  return entry;
}

function hmbCancelImageAssetAuthorityWait(container) {
  const pending = container?.__hmbImageAssetAuthorityWait;
  if (!pending) return;
  clearTimeout(pending.timer); delete container.__hmbImageAssetAuthorityWait;
  pending.reject(new Error("이미지 라이브러리 연결이 변경되었습니다. 다시 선택하세요."));
}

function imageAssetLocalAuthoritySuperseded(message = "작업이 변경되었습니다. 최신 상태에서 다시 선택하세요.") {
  const error = new Error(message);
  error.code = "HMB_IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED";
  error[IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED] = true;
  return error;
}

function imageAssetRecheckAuthorityInBackground(container, state, onError) {
  const generation = Number(container.__hmbImageAssetSemanticGeneration) || 0;
  const mount = container.__hmbImageAssetMountToken, lease = hmbImageAssetWidgetLease(state);
  const runtime = imageAssetThumbnailRuntimeId(state), root = container.closest?.(".react-flow__node");
  const nodeName = clean(root?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName);
  const promise = hmbWaitForImageAssetAuthority(container, state, {fresh:true});
  promise.catch(error => {
    const current = container.__hmbImageAssetLatestState;
    const superseded = error?.[IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED];
    // Only this mounted background read may quietly yield to its next local
    // edit. Foreground actions and actual transport/owner failures still fail.
    if (superseded?.promise === promise && Number.isSafeInteger(superseded.generation)
      && error.code === "HMB_IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED"
      && container.__hmbImageAssetMountToken === mount && container.isConnected !== false
      && container.closest?.(".react-flow__node") === root
      && clean(root?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName) === nodeName
      && hmbImageAssetWidgetLease(current) === lease && imageAssetThumbnailRuntimeId(current) === runtime
      && superseded.generation <= generation
      && (Number(container.__hmbImageAssetSemanticGeneration) || 0) > superseded.generation) return;
    onError(error);
  });
}

export function hmbWaitForImageAssetAuthority(container, state, options = {}) {
  const lease = hmbImageAssetWidgetLease(state), runtime = imageAssetThumbnailRuntimeId(state);
  if (!lease) return Promise.resolve(state);
  const old = container?.__hmbImageAssetAuthorityWait;
  if (old?.lease === lease && old.runtime === runtime) { if(options.ownerScope&&!old.ownerScope)old.ownerScope=options.ownerScope;old.wake(); return old.promise; }
  hmbCancelImageAssetAuthorityWait(container);
  let resolve, reject;
  const promise = new Promise((yes,no)=>{resolve=yes;reject=no});
  const pending = {lease,runtime,promise,resolve,reject,querying:false,queried:options.fresh!==true,timer:null,ownerScope:options.ownerScope||null};
  container.__hmbImageAssetAuthorityWait = pending;
  const finish = (error) => {
    if (container.__hmbImageAssetAuthorityWait !== pending) return;
    clearTimeout(pending.timer); delete container.__hmbImageAssetAuthorityWait;
    if(error&&pending.querying&&pending.readPromise)imageAssetBridgeForNode(container,runtime)?.retireAuthorityRead?.(pending.readPromise);
    if (error?.[IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED] === true) {
      // A Bridge read can be shared by measurement clones. Give this waiter
      // its own receipt instead of changing the shared rejection object.
      error = imageAssetLocalAuthoritySuperseded(error.message);
      error[IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED] = {promise, generation:pending.readGeneration};
    }
    if (error) reject(error); else resolve(container.__hmbImageAssetLatestState || state);
  };
  pending.wake = () => {
    if (container.__hmbImageAssetAuthorityWait !== pending) return;
    const current = container.__hmbImageAssetLatestState || state;
    if (pending.ownerScope && !imageAssetWorkspaceScopeCurrent(container, pending.ownerScope)) {
      finish(new Error("이미지 라이브러리 연결이 변경되었습니다. 현재 작업을 다시 확인하세요.")); return;
    }
    if (hmbImageAssetWidgetLease(current) !== lease || imageAssetThumbnailRuntimeId(current) !== runtime) {
      finish(new Error("이미지 라이브러리 연결이 변경되었습니다. 다시 선택하세요.")); return;
    }
    const bridge = imageAssetBridgeForNode(container,runtime);
    if (!bridge) return;
    if(typeof bridge.dispatch!=="function"&&typeof bridge.queryWidgetLease!=="function")return;
    if(bridge.authorityProtocol!=="hmb-imageasset-authority-scope-v2" || typeof bridge.queryWidgetLease!=="function"){
      finish(new Error("이미지 라이브러리 화면 업데이트가 필요합니다. 작업을 저장하고 Griptape를 완전히 종료한 뒤 다시 여세요."));return;
    }
    if(pending.readGeneration!==undefined && pending.readGeneration!==(Number(container.__hmbImageAssetSemanticGeneration)||0)){
      finish(imageAssetLocalAuthoritySuperseded());return;
    }
    if(pending.queried&&pending.readCanonicalGeneration!==undefined&&pending.readCanonicalGeneration!==(Number(container.__hmbImageAssetCanonicalGeneration)||0)
      &&bridge.authoritySnapshot?.canonical_scope&&imageAssetScopeKey(bridge.authoritySnapshot.canonical_scope)!==(pending.latestCanonicalKey||imageAssetScopeKey(hmbImageAssetAuthorityScope(current)))){
      finish(new Error("라이브러리 작업 정보가 변경되었습니다. 최신 상태에서 다시 선택하세요."));return;
    }
    if(container.__hmbImageAssetPendingPublications?.size)return;
    if (bridge.widget_runtime_lease === lease && pending.queried) {
      const snapshot = bridge.authoritySnapshot;
      if (!snapshot?.canonical_scope) { finish(new Error("라이브러리 작업 정보를 확인하지 못했습니다. 다시 선택하세요.")); return; }
      if (container.__hmbImageAssetAdoptAuthority?.(snapshot)) { finish(); return; }
      // A scoped bridge can still hold the view from before a folder click or
      // thumbnail update. Request the current pair once, then wait for either
      // delivery order of its canonical view and receipt.
      if (pending.readPromise) return;
      pending.queried = false;
    }
    if (pending.querying || typeof bridge.queryWidgetLease !== "function") return;
    pending.readGeneration=Number(container.__hmbImageAssetSemanticGeneration)||0;
    pending.readCanonicalGeneration=Number(container.__hmbImageAssetCanonicalGeneration)||0;
    pending.querying = true;
    const readPromise=bridge.queryWidgetLease();pending.readPromise=readPromise;
    Promise.resolve(readPromise).then(confirmed=>{
      pending.querying=false;pending.queried=true;
      if (confirmed !== lease) finish(new Error("현재 이미지 라이브러리의 작업 정보를 다시 확인하세요."));
      else pending.wake();
    },finish);
  };
  pending.timer=setTimeout(()=>finish(new Error("연결을 확인하지 못했습니다. 프로젝트를 다시 선택하세요.")),10000);
  pending.wake(); return promise;
}

function imageAssetPresentationCacheRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY] instanceof Map)) {
    root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY] = new Map();
  }
  return root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY];
}

export function hmbImageAssetPresentationCacheKey(state) {
  const projectUid = clean(state?.project_cache_uid || state?.project_uid);
  if (!projectUid) return "";
  // The project UUID is location- and manifest-revision-independent. Per-asset
  // media signatures below invalidate only changed files after a teammate Add,
  // instead of discarding every unchanged thumbnail in the project.
  return projectUid;
}

function imageAssetPresentationCacheEntry(state, create = true) {
  const key = hmbImageAssetPresentationCacheKey(state);
  const registry = imageAssetPresentationCacheRegistry();
  if (!key || !registry) return null;
  let entry = registry.get(key);
  if (!entry && create) {
    entry = {
      key,
      thumbnails: new Map(),
      requested: new Set(),
      failed: new Set(),
      errorRetries: new Map(),
      inflight: new Map(),
      touchedAt: Date.now(),
    };
    registry.set(key, entry);
  }
  if (entry) {
    entry.touchedAt = Date.now();
    // A process-level LRU keeps node deletion/recreation fast without letting
    // unrelated projects accumulate for the lifetime of a long Griptape run.
    registry.delete(key);
    registry.set(key, entry);
  }
  while (registry.size > HMB_IMAGE_ASSET_PRESENTATION_CACHE_LIMIT) {
    const oldestKey = registry.keys().next().value;
    if (!oldestKey) break;
    registry.delete(oldestKey);
  }
  return entry;
}

function imageAssetPresentationIdentity(asset) {
  return {
    sourceUid: clean(asset?.source_uid),
    mediaSignature: clean(asset?.media_signature),
    relativePath: clean(asset?.relative_path).replaceAll("\\", "/"),
  };
}

function imageAssetPresentationIdentityMatches(cached, asset) {
  if (!cached || !asset) return false;
  const identity = imageAssetPresentationIdentity(asset);
  if (cached.sourceUid && identity.sourceUid && cached.sourceUid !== identity.sourceUid) {
    return false;
  }
  if (
    cached.mediaSignature
    && identity.mediaSignature
    && cached.mediaSignature !== identity.mediaSignature
  ) return false;
  return Boolean(
    (cached.mediaSignature && identity.mediaSignature)
    || (cached.relativePath && cached.relativePath === identity.relativePath),
  );
}

function rememberImageAssetThumbnail(entry, key, identity, thumbnailUrl) {
  entry.thumbnails.delete(key);
  entry.thumbnails.set(key, { ...identity, thumbnailUrl });
  while (entry.thumbnails.size > IMAGE_ASSET_PROJECT_THUMBNAIL_CACHE_LIMIT) {
    entry.thumbnails.delete(entry.thumbnails.keys().next().value);
  }
  entry.failed.delete(key);
  entry.requested.delete(key);
  entry.inflight.delete(key);
}

export function hmbRememberImageAssetPresentation(state, changedAssets = null) {
  const entry = imageAssetPresentationCacheEntry(state, true);
  if (!entry || !Array.isArray(state?.assets)) return 0;
  let remembered = 0;
  (Array.isArray(changedAssets) ? changedAssets : state.assets).forEach((asset) => {
    const key = clean(asset?.asset_library_id);
    const thumbnailUrl = clean(asset?.thumbnail_url);
    const persistedProjectAsset = Number(asset?.import_index || 0) === 0
      && Boolean(clean(asset?.relative_path));
    if (!key || !thumbnailUrl || !persistedProjectAsset) return;
    rememberImageAssetThumbnail(entry, key, imageAssetPresentationIdentity(asset), thumbnailUrl);
    remembered += 1;
  });
  return remembered;
}

export function hmbAdoptImageAssetPresentation(state, preferCached = false) {
  const entry = imageAssetPresentationCacheEntry(state, false);
  if (!entry || !Array.isArray(state?.assets)) return [];
  const adopted = [];
  state.assets.forEach((asset) => {
    const key = clean(asset?.asset_library_id);
    if (!key || (!preferCached && imageSource(asset))) return;
    const cached = entry.thumbnails.get(key);
    if (!imageAssetPresentationIdentityMatches(cached, asset)) {
      if (cached) {
        entry.thumbnails.delete(key);
        entry.requested.delete(key);
        entry.failed.delete(key);
        entry.errorRetries.delete(key);
        entry.inflight.delete(key);
      }
      return;
    }
    asset.thumbnail_url = cached.thumbnailUrl;
    entry.thumbnails.delete(key);
    entry.thumbnails.set(key, cached);
    entry.requested.delete(key);
    entry.failed.delete(key);
    entry.inflight.delete(key);
    adopted.push(key);
  });
  return adopted;
}

export function hmbImageAssetPresentationCacheRegistry() {
  return imageAssetPresentationCacheRegistry();
}

function hmbImageAssetBridgeHasConsumers(entry) {
  return Boolean(
    typeof entry?.consumer === "function"
    || typeof entry?.catalogConsumer === "function"
    || (entry?.consumers instanceof Map && entry.consumers.size)
    || (entry?.catalogConsumers instanceof Map && entry.catalogConsumers.size)
    || (entry?.pageConsumers instanceof Map && entry.pageConsumers.size),
  );
}

function hmbDeliverImageAssetBridgeConsumers(entry, value) {
  const consumers = entry?.consumers;
  const legacy = entry?.consumer;
  const delivered = new Set();
  let firstError;
  let hasError = false;
  const deliver = (consumer) => {
    if (typeof consumer !== "function" || delivered.has(consumer)) return;
    delivered.add(consumer);
    try { consumer(value); } catch (error) {
      if (!hasError) { firstError = error; hasError = true; }
    }
  };
  deliver(legacy);
  if (consumers instanceof Map) {
    for (const [token, item] of Array.from(consumers.entries())) {
      // Another consumer can synchronously unmount a sibling while receiving
      // the same result. Never call a removed mount from the copied iteration.
      if (consumers.get(token) !== item) continue;
      deliver(item);
    }
  }
  if (hasError) throw firstError;
}

function hmbUnregisterImageAssetThumbnailConsumer(container) {
  const registry = imageAssetThumbnailBridgeRegistry();
  const runtimeId = clean(container?.__hmbImageAssetThumbnailConsumerRuntimeId);
  const token = container?.__hmbImageAssetThumbnailConsumerToken;
  const current = runtimeId ? registry?.get(runtimeId) : null;
  if (current && token) {
    const bridge = { ...current };
    bridge.consumers?.delete?.(token);
    if (bridge.consumerToken === token) {
      delete bridge.consumer;
      delete bridge.consumerToken;
    }
    if (bridge.dispatch || hmbImageAssetBridgeHasConsumers(bridge)) registry.set(runtimeId, bridge);
    else registry.delete(runtimeId);
  }
  delete container?.__hmbImageAssetThumbnailConsumerRuntimeId;
  delete container?.__hmbImageAssetThumbnailConsumerToken;
  delete container?.__hmbImageAssetThumbnailConsumer;
}

function hmbRegisterImageAssetThumbnailConsumer(container, state, consumer) {
  if (!container || typeof consumer !== "function") return false;
  const runtimeId = imageAssetThumbnailRuntimeId(state);
  if (!runtimeId) {
    hmbUnregisterImageAssetThumbnailConsumer(container);
    return false;
  }
  if (
    container.__hmbImageAssetThumbnailConsumerRuntimeId === runtimeId
    && container.__hmbImageAssetThumbnailConsumer === consumer
    && imageAssetThumbnailBridgeRegistry()?.get(runtimeId)?.consumers
      ?.get(container.__hmbImageAssetThumbnailConsumerToken) === consumer
  ) return true;
  hmbUnregisterImageAssetThumbnailConsumer(container);
  const registry = imageAssetThumbnailBridgeRegistry();
  const token = `hmb-image-thumbnail-consumer-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const current = registry?.get(runtimeId) || {};
  const consumers = current.consumers instanceof Map ? current.consumers : new Map();
  consumers.set(token, consumer);
  registry?.set(runtimeId, { ...current, consumers });
  container.__hmbImageAssetThumbnailConsumerRuntimeId = runtimeId;
  container.__hmbImageAssetThumbnailConsumerToken = token;
  container.__hmbImageAssetThumbnailConsumer = consumer;
  if (current.pendingResult) {
    // Consume at most once. The consumer performs exact runtime, pending
    // request, project, manifest, scan, media-signature, and revision checks.
    const registered = registry?.get(runtimeId) || {};
    const { pendingResult: _pendingResult, ...withoutPending } = registered;
    registry?.set(runtimeId, withoutPending);
    hmbDeliverImageAssetBridgeConsumers(withoutPending, current.pendingResult);
  }
  return true;
}
export function hmbImageAssetShotPalette(value = 1) {
  const number = Number.parseInt(value, 10);
  const index = Number.isInteger(number) && number >= 1 && number <= MAX_IMAGE_ASSET_SHOTS
    ? number - 1
    : 0;
  return HMB_IMAGE_ASSET_SHOT_PALETTE[index];
}

const IMAGE_ASSET_UI_TEXT = {
  en: {
    select_project: "Select Project",
    select_a_project: "Select a project",
    project: "PROJECT",
    reload_projects: "Choose folders to refresh",
    refresh_current: "Current folder",
    refresh_all: "All folders",
    refresh_select_folder: "Select a folder first",
    refresh_include_children: "Include subfolders",
    project_set: "Project Add",
    registered: "REG",
    unregistered: "UNREG",
    selected: "SEL",
    project_root: "Project Root",
    project_folders: "PROJECT FOLDERS",
    ready: "READY",
    search_placeholder: "Search Image Name, Asset ID, path, Main Type, or Sub Type",
    choose_folder: "Select a folder or enter a search term.",
    no_match: "No image asset matches this project folder or search.",
    no_owned_uploads: "This account has no registered images in this project.",
    selected_images: "SELECTED IMAGES / GENERATOR ORDER",
    drag_hint: "Drag cards; Prompt image order updates automatically.",
    tray_empty: "Select a verified project asset or connect IMAGE_IMPORT_IN.",
    name_order_only: "Image + available metadata",
    external_image: "EXTERNAL IMAGE",
    verified_project_asset: "VERIFIED PROJECT ASSET",
    drag_reorder: "Drag to reorder",
    remove_selection: "Remove from selection",
    remove_external_selection: "Disconnect this external image from IMAGE_IMPORT_IN. Multi-image or ambiguous links must be removed at the input port.",
    disconnecting_external_import: "Disconnecting external image…",
    add: "Add",
    add_image_asset: "Add image asset",
    registered_project_asset: "Registered project asset",
    metadata_pending: "Raster metadata pending",
    register_before_select: "Register this image with Add before selecting it.",
    image_limit: `The ${MAX_SHOT_IMAGES}-image Shot limit has been reached.`,
    click_select: "Click the card to select or deselect this image.",
    project_state: "PROJECT",
    unregistered_state: "ADD",
    image_name: "Image Name",
    asset_id: "ASSET ID",
    main_type: "Main Type",
    unclassified: "Unclassified",
    sub_type: "Sub Type",
    sub_unassigned: "Sub Type candidate not assigned",
    hmb_project_asset: "HMB PROJECT ASSET",
    asset_passport: "ASSET PASSPORT",
    close_registration: "Close asset registration",
    final_image_name: "FINAL IMAGE NAME",
    main_type_label: "MAIN TYPE (REQUIRED)",
    select_main_type: "Select Main Type",
    custom_main_type: "CUSTOM MAIN TYPE",
    sub_type_label: "SUB TYPE (OPTIONAL)",
    taxonomy_contract: "AGENT MEANING",
    select_sub_type: "Select Sub Type",
    cancel: "Cancel",
    register_asset: "Register Asset",
    edit_asset: "Edit registration",
    delete_asset_registration: "Remove registration",
    import_in: "IMAGE IMPORT IN",
    project_folder: "ASSET FOLDER",
    project_folder_locked: "Existing project assets keep their current folder.",
    project_folder_select: "Select the existing child Asset Folder where the external image will be copied.",
    select_project_folder: "Select Asset Folder",
    registration_folder_root: "Project folders",
    registration_folder_parent: "Parent folder",
    registration_folder_close: "Close folder chooser",
    registration_folder_choose: "Save in this folder",
    registration_folder_empty: "No folders available",
    details_view: "Details view",
    image_only_view: "Image-only view",
    language: "Language",
    show_more: "Show more images",
    showing_images: "Showing",
    busy_loading: "Loading project assets…",
    refresh_delayed: "Refresh delayed",
    transport_failed: "The change could not be saved. Please try again.",
    refresh_review: "Project media scan review",
    refresh_folders: "Folders checked",
    refresh_files: "Image files",
    refresh_missing: "Registered paths without files",
    refresh_missing_hint: "These files may have been moved or renamed. Check the paths before removing their registrations.",
    refresh_unregistered: "Unregistered image files",
    refresh_unregistered_hint: "These files are not added automatically. Use Add to register them.",
    refresh_none: "None",
    refresh_confirm: "Confirm cleanup",
    refresh_confirm_hint: "Only the missing registrations in JSON metadata will be removed. Media files are unaffected. A backup is created before cleanup. Existing Shots are not edited.",
    refresh_cleaning: "Cleaning registrations…",
    refresh_cleaned: "Registrations cleaned",
    refresh_backup: "Backup",
    refresh_unsafe: "Cleanup is unavailable for this review. Check the error and rescan the project media folders.",
    refresh_close: "Close project media scan review",
    close: "Close",
  },
  ko: {
    select_project: "프로젝트 선택",
    select_a_project: "프로젝트를 선택하세요",
    project: "프로젝트",
    reload_projects: "새로고침 범위 선택",
    refresh_current: "현재 폴더",
    refresh_all: "전체 폴더",
    refresh_select_folder: "먼저 폴더를 선택하세요",
    refresh_include_children: "하위 폴더 포함",
    project_set: "프로젝트 Add",
    registered: "등록",
    unregistered: "미등록",
    selected: "선택",
    project_root: "프로젝트 루트",
    project_folders: "프로젝트 폴더",
    ready: "준비됨",
    search_placeholder: "이미지 이름, 에셋 ID, 경로, 주요 유형 또는 세부 유형 검색",
    choose_folder: "폴더를 선택하거나 검색어를 입력하세요.",
    no_match: "이 프로젝트 폴더 또는 검색 조건에 맞는 이미지 에셋이 없습니다.",
    no_owned_uploads: "이 프로젝트에 이 계정으로 등록한 이미지가 없습니다.",
    selected_images: "선택 이미지 / 생성기 순서",
    drag_hint: "카드를 드래그하면 프롬프트 이미지 순서가 자동으로 갱신됩니다.",
    tray_empty: "검증된 프로젝트 에셋을 선택하거나 IMAGE_IMPORT_IN을 연결하세요.",
    name_order_only: "이미지 + 사용 가능한 메타데이터",
    external_image: "외부 이미지",
    verified_project_asset: "검증된 프로젝트 에셋",
    drag_reorder: "드래그하여 순서 변경",
    remove_selection: "선택에서 제거",
    remove_external_selection: "이 외부 이미지를 IMAGE_IMPORT_IN에서 연결 해제합니다. 여러 이미지를 함께 전달하거나 연결이 모호하면 입력 포트에서 직접 해제하세요.",
    disconnecting_external_import: "외부 이미지 연결 해제 중…",
    add: "Add",
    add_image_asset: "이미지 에셋 추가",
    registered_project_asset: "등록된 프로젝트 에셋",
    metadata_pending: "래스터 메타데이터 확인 중",
    register_before_select: "선택하기 전에 추가 버튼으로 이 이미지를 등록하세요.",
    image_limit: `Shot마다 이미지는 최대 ${MAX_SHOT_IMAGES}개까지 선택할 수 있습니다.`,
    click_select: "카드를 클릭하여 이미지를 선택하거나 선택 해제합니다.",
    project_state: "프로젝트",
    unregistered_state: "ADD",
    image_name: "이미지 이름",
    asset_id: "에셋 ID",
    main_type: "주요 유형",
    unclassified: "미분류",
    sub_type: "세부 유형",
    sub_unassigned: "세부 유형 후보가 지정되지 않음",
    hmb_project_asset: "HMB 프로젝트 에셋",
    asset_passport: "에셋 등록 정보",
    close_registration: "에셋 등록 창 닫기",
    final_image_name: "최종 이미지 이름",
    main_type_label: "주요 유형 (필수)",
    select_main_type: "주요 유형 선택",
    custom_main_type: "사용자 지정 주요 유형 입력",
    sub_type_label: "세부 유형 (선택)",
    taxonomy_contract: "에이전트 적용 의미",
    select_sub_type: "세부 유형 선택",
    cancel: "취소",
    register_asset: "에셋 등록",
    edit_asset: "등록 정보 편집",
    delete_asset_registration: "등록 삭제",
    import_in: "이미지 가져오기",
    project_folder: "에셋 폴더",
    project_folder_locked: "기존 프로젝트 에셋은 현재 폴더로 고정됩니다.",
    project_folder_select: "외부 이미지를 복사할 기존 하위 에셋 폴더를 선택하세요.",
    select_project_folder: "에셋 폴더 선택",
    registration_folder_root: "프로젝트 폴더",
    registration_folder_parent: "상위 폴더",
    registration_folder_close: "폴더 선택 닫기",
    registration_folder_choose: "여기에 저장",
    registration_folder_empty: "선택할 폴더가 없습니다.",
    details_view: "자세히 보기",
    image_only_view: "이미지만 보기",
    language: "언어",
    show_more: "이미지 더 보기",
    showing_images: "표시 중",
    busy_loading: "프로젝트 에셋 불러오는 중…",
    refresh_delayed: "새로고침 지연 중",
    transport_failed: "변경 사항을 저장하지 못했습니다. 다시 시도하세요.",
    refresh_review: "프로젝트 미디어 목록 검사 결과",
    refresh_folders: "검사한 폴더",
    refresh_files: "이미지 파일",
    refresh_missing: "파일이 없는 등록 경로",
    refresh_missing_hint: "파일이 이동되었거나 이름이 바뀌었을 수 있습니다. 등록을 정리하기 전에 경로를 확인하세요.",
    refresh_unregistered: "미등록 이미지 파일",
    refresh_unregistered_hint: "자동으로 등록하지 않습니다. Add로 개별 등록하세요.",
    refresh_none: "없음",
    refresh_confirm: "확인",
    refresh_confirm_hint: "파일이 없는 등록의 JSON 메타데이터만 정리합니다. 실제 이미지 파일은 변경하지 않습니다. 정리 전에 백업을 생성하며, 기존 Shot은 수정하지 않습니다.",
    refresh_cleaning: "등록 정리 중…",
    refresh_cleaned: "정리한 등록",
    refresh_backup: "백업",
    refresh_unsafe: "현재 검사 결과로는 정리할 수 없습니다. 오류를 확인하고 프로젝트 미디어 폴더를 다시 읽으세요.",
    refresh_close: "프로젝트 미디어 목록 검사 닫기",
    close: "닫기",
  },
};

function imageAssetLanguage() {
  return "ko";
}

export function hmbCgtStatusMessage(status, language = "ko") {
  const messages = {
    ko: {
      not_requested: "CGT 연결 확인 필요 · 새로고침으로 본인 작업을 확인하세요.", loading: "CGT 본인 작업 조회 중…",
      LOGIN_REQUIRED: "CGT 앱에서 로그인 후 새로고침하세요.", TLS_REJECTED: "CGT 인증서 검증에 실패했습니다. 관리자에게 인증서 상태를 확인하세요.",
      TRUST_CHANGED: "CGT 신뢰 인증서 정보가 변경되었습니다. 관리자에게 확인하세요.", INVALID_ORIGIN: "CGT 서버 주소가 올바르지 않습니다. 관리자에게 확인하세요.",
      READ_SCOPE_REJECTED: "CGT 읽기 요청이 허용된 조회 범위를 벗어났습니다. 관리자에게 확인하세요.",
      SOURCE_SCHEMA: "CGT 프로젝트 또는 작업 데이터 형식을 확인할 수 없습니다. 관리자에게 확인하세요.",
      OWNERSHIP_CHANGED: "조회된 작업의 담당자가 현재 CGT 계정과 일치하지 않습니다. 새로고침 후 다시 확인하세요.",
      INVALID_BINDING: "CGT 샷 연결 정보가 올바르지 않습니다. 현재 샷을 다시 선택하세요.",
      SELECT_GP_PROJECT: "CGT 프로젝트를 선택하세요.",
      PROJECT_UNAVAILABLE: "CGT와 연결할 이미지 어셋 프로젝트를 확인할 수 없습니다. 새로고침 후 다시 확인하세요.",
      PROJECT_IN_USE: "현재 프로젝트에 연결된 작업이 있어 전환할 수 없습니다. 기존 작업을 확인하세요.",
      EDIT_LOCKED: "편집 잠금을 해제한 뒤 선택을 확정하세요.",
      PICKER_READ_BUSY: "피커에서 파일을 읽는 중입니다. 읽기가 끝나면 샷을 변경할 수 있습니다.",
      PICKER_READ_LABEL: "피커에서 샷 읽는 중…",
      PICKER_READ_RETRY: "피커가 샷을 읽는 동안 변경을 적용하지 못했습니다. 선택한 샷을 다시 확인해 주세요.",
      SHOT_STRUCTURE_CHANGED: "샷 구성이 변경되었습니다. 창을 다시 열어 현재 구성을 확인하세요.",
      REDISTRIBUTION_FAILED: "샷 구성은 저장됐지만 라이브러리 연결을 확인하지 못했습니다. 창을 다시 열어 현재 구성을 확인하세요.",
      APPLY_FAILED: "선택한 샷을 저장하지 못했습니다. 현재 샷 구성을 확인하세요.",
      SOURCE_CHANGED: "CGT 계정·프로젝트·작업이 변경되었습니다. 새로고침 후 다시 선택하세요.",
      ACCOUNT_CHANGED: "CGT 로그인 계정이 기존 연결과 다릅니다. 기존 연결은 유지됩니다. 올바른 계정으로 로그인 후 다시 확인하세요.",
      SDK_UNAVAILABLE: "CGT 앱과 설치된 Python SDK 연결을 확인한 뒤 새로고침하세요.", TIMEOUT: "CGT 응답 시간 초과 · 새로고침 후 다시 확인하세요.",
      ACCESS_DENIED: "CGT에서 현재 계정의 조회 접근을 거부했습니다. 관리자에게 권한을 확인하세요.",
      RATE_LIMITED: "CGT 조회 요청이 제한되었습니다. 잠시 후 새로고침하세요.",
      SERVER_UNAVAILABLE: "CGT 서버가 조회 요청을 처리하지 못했습니다. 서버 상태를 확인하고 다시 시도하세요.",
      CONNECTION_FAILED: "CGT 서버에 연결할 수 없습니다. 네트워크와 서버 상태를 확인하세요.",
      REQUEST_REJECTED: "CGT가 조회 요청을 거부했습니다. 관리자에게 요청 설정을 확인하세요.",
      empty: "본인에게 배정된 AI_Shot 작업이 없습니다.", unknown: "CGT 작업을 확인할 수 없습니다. 새로고침하세요.",
    },
    en: {
      not_requested: "Check the CGT connection and refresh to see your tasks.", loading: "Loading your CGT tasks…",
      LOGIN_REQUIRED: "Sign in to the CGT app and refresh.", TLS_REJECTED: "CGT certificate verification failed. Ask the administrator to check the certificate.",
      TRUST_CHANGED: "The trusted CGT certificate information changed. Ask the administrator to check it.", INVALID_ORIGIN: "The CGT server address is invalid. Ask the administrator to check it.",
      READ_SCOPE_REJECTED: "The CGT request is outside the allowed read scope. Ask the administrator to check it.",
      SOURCE_SCHEMA: "The CGT project or task data format could not be verified. Ask the administrator to check it.",
      OWNERSHIP_CHANGED: "A returned task is not assigned to the current CGT account. Refresh and check again.",
      INVALID_BINDING: "The CGT shot binding is invalid. Select the current shots again.",
      SELECT_GP_PROJECT: "Select a CGT project.",
      PROJECT_UNAVAILABLE: "Could not match the CGT project to an image asset project. Refresh and try again.",
      PROJECT_IN_USE: "The current project has linked work. Check it before switching projects.",
      EDIT_LOCKED: "Unlock editing before confirming the selection.",
      PICKER_READ_BUSY: "Wait for the Picker to finish reading before changing shots.",
      PICKER_READ_LABEL: "Picker reading shots…",
      PICKER_READ_RETRY: "Changes could not be applied while the Picker was reading shots. Please confirm your selection again.",
      SHOT_STRUCTURE_CHANGED: "The Shot layout changed. Reopen the dialog to review it.",
      REDISTRIBUTION_FAILED: "The layout was saved. Reopen the dialog to check the library connections.",
      APPLY_FAILED: "The selected Shots could not be saved. Review the current Shot layout.",
      SOURCE_CHANGED: "The CGT account, project, or task changed. Refresh and select again.",
      ACCOUNT_CHANGED: "The CGT account differs from the existing binding. The binding is retained; sign in with the correct account and check again.",
      SDK_UNAVAILABLE: "Check the CGT app and installed Python SDK connection, then refresh.", TIMEOUT: "CGT did not respond in time. Refresh and try again.",
      ACCESS_DENIED: "CGT denied read access for this account. Ask the administrator to check its permissions.",
      RATE_LIMITED: "CGT read requests are temporarily limited. Wait and refresh.",
      SERVER_UNAVAILABLE: "The CGT server could not process the read request. Check its status and try again.",
      CONNECTION_FAILED: "Could not connect to the CGT server. Check the network and server status.",
      REQUEST_REJECTED: "CGT rejected the read request. Ask the administrator to check the request configuration.",
      empty: "No AI_Shot tasks are assigned to your account.", unknown: "CGT tasks could not be checked. Refresh and try again.",
    },
  };
  const copy = messages[language === "en" ? "en" : "ko"];
  return copy[status] || copy.unknown;
}

function imageAssetText(state, key) {
  const language = imageAssetLanguage(state);
  return IMAGE_ASSET_UI_TEXT[language]?.[key] || IMAGE_ASSET_UI_TEXT.en[key] || key;
}

function imageAssetTaxonomyLabel(state, value) {
  const text = clean(value);
  const language = imageAssetLanguage(state);
  return clean(state?.taxonomy?.labels?.[language]?.[text]) || text;
}

function imageAssetTaxonomyMeaning(state, mainType, subType) {
  const main = clean(mainType);
  const sub = clean(subType);
  const pair = (Array.isArray(state?.taxonomy?.semantic_pairs)
    ? state.taxonomy.semantic_pairs
    : []).find((item) => item.main_type === main && item.sub_type === sub);
  if (!pair) return "";
  return [clean(pair.source_type), clean(pair.scope)].filter(Boolean).join(" · ");
}

function imageAssetStatusCount(value) {
  return Math.min(9999, Math.max(0, Number.parseInt(value || 0, 10) || 0));
}

export function hmbImageAssetStatusSummary(state) {
  return `${imageAssetStatusCount(state?.status?.registered_asset_count)} ${imageAssetText(state, "registered")} | ${imageAssetStatusCount(state?.status?.unregistered_asset_count)} ${imageAssetText(state, "unregistered")} | ${imageAssetStatusCount(state?.status?.selected_count)}/${MAX_SELECTED_IMAGES} ${imageAssetText(state, "selected")}`;
}

export function hmbNormalizeCgtWorkStartNotice(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)
      || value.schema !== "hmb-cgt-work-start-notice-v1"
      || !["queued","running","completed","partial","failed","unknown"].includes(value.status)
      || typeof value.request_id !== "string" || !/^[A-Za-z0-9_.:-]{1,128}$/.test(value.request_id)) return {};
  const notice={schema:value.schema,status:value.status,request_id:value.request_id};
  for(const key of ["updated_count","already_work_count","skipped_count","failed_count"]){
    if(!Number.isSafeInteger(value[key]) || value[key]<0 || value[key]>5)return {};
    notice[key]=value[key];
  }
  return notice;
}

export function hmbCgtWorkStartNoticeMessage(value, language = "ko") {
  const notice=hmbNormalizeCgtWorkStartNotice(value);
  if(!notice.schema || ["queued","running","completed"].includes(notice.status))return "";
  const english=language==="en";
  const counts=english
    ? "Work "+notice.updated_count+" · already Work "+notice.already_work_count+" · skipped "+notice.skipped_count+" · failed "+notice.failed_count
    : "Work 변경 "+notice.updated_count+" · 이미 Work "+notice.already_work_count+" · 건너뜀 "+notice.skipped_count+" · 실패 "+notice.failed_count;
  const messages={
    queued:english?"CGT start notice queued.":"CGT 작업 시작 알림 대기 중입니다.",
    running:english?"Applying CGT Wait → Work.":"CGT Wait → Work 변경 중입니다.",
    completed:english?"CGT start notice completed.":"CGT 작업 시작 알림이 완료되었습니다.",
    partial:english?"Some CGT start notices failed. Local shots are retained; refresh CGT to check.":"CGT 작업 시작 알림 일부가 실패했습니다. 로컬 샷은 유지됩니다. CGT를 새로고침하여 확인하세요.",
    failed:english?"CGT start notice failed. Local shots are retained; refresh CGT to check.":"CGT 작업 시작 알림에 실패했습니다. 로컬 샷은 유지됩니다. CGT를 새로고침하여 확인하세요.",
    unknown:english?"CGT start status is unconfirmed. Refresh CGT to check; no automatic resubmission.":"CGT 작업 시작 상태가 미확정입니다. CGT를 새로고침하여 확인하세요. 자동 재요청하지 않습니다.",
  };
  return messages[notice.status]+" "+counts;
}

function imageAssetScanLoading(state) {
  return state.scan_busy && !state.scan_delayed;
}

// Keep the host's original receipt and diagnostic text for retries. Translate
// only identifiable errors at the point they are shown to a Korean user.
const imageAssetRecoveryMessages = [
  [/^HMB editor consolidation is updating this flow/i, "기존 작업의 노드 연결을 복원하고 있습니다. 복원이 끝나면 다시 시도하세요."],
  [/^(Image library connection changed|Unconfirmed ImageAsset authority|This widget is no longer mounted|Refusing to send SetParameterValueRequest without a session)/i, "이미지 라이브러리 연결을 확인하고 프로젝트를 다시 선택하세요."],
  [/^This control is disabled by Griptape/i, "Griptape에서 편집이 잠겨 있습니다."],
  [/^ImageAsset (project read is still pending|project (catalog is|registrations are) still preparing|exact Shot media (cache )?is still preparing)/i, "프로젝트의 이미지 정보를 읽고 있습니다. 잠시 후 다시 시도하세요."],
  [/^(ImageAsset project catalog could not be read|Project root does not exist|Catalog path is no longer|Project folder read timed out|\[WinError (3|53|64|67)\])/i, "프로젝트 폴더를 읽지 못했습니다. 공유 드라이브 연결을 확인하고 새로고침하세요."],
  [/^(The )?selected (ImageAsset )?project (is no longer available|is outside)/i, "현재 목록에서 프로젝트를 찾지 못했습니다. 프로젝트를 다시 연결하고 새로고침하세요."],
  [/^(ImageAsset exact Shot addresses an unavailable selected image|The external IMAGE_IMPORT_IN|Unable to read imported image|Image data could not be read safely|\[WinError 2\])/i, "연결된 원본 이미지를 읽지 못했습니다. 원본 파일과 이미지 입력 연결을 확인하세요."],
  [/^(ImageAsset exact Shot|The image selection belongs to a different Shot|Image asset active Shot)/i, "저장된 샷과 현재 이미지 선택이 일치하지 않습니다. 샷과 이미지 순서를 확인하세요."],
  [/^(The image (file|path|identity|source) (changed|has recovered)|ImageAsset (inputs|imports|selection) changed)/i, "이미지 원본 또는 선택이 변경되었습니다. 새로고침 후 현재 선택을 확인하세요."],
  [/^(Project folders changed|Registration JSON changed|Refresh confirmation expired|Refresh image changed|Refresh this project again|Project files or registration JSON changed)/i, "검사 이후 폴더나 등록 정보가 변경되었거나 확인 시간이 지났습니다. 다시 새로고침하세요."],
  [/^(Folder scan incomplete|Refresh inspection is incomplete|Project folder was not verified|Invalid ImageAsset refresh folder)/i, "폴더 검사를 마치지 못했습니다. 전체 폴더를 새로고침하세요."],
  [/^(The selected Project Folder is no longer available|Select an existing (Asset|Project) Folder)/i, "등록할 프로젝트 폴더를 다시 선택하세요."],
  [/^(The (selected )?image (path is not a safe|resolves outside)|Image paths cannot traverse|Project Folder (contains|resolves|cannot)|Selected Asset Folder resolves)/i, "이 경로는 사용할 수 없습니다. 프로젝트 안의 실제 파일과 폴더를 선택하세요."],
];

function imageAssetErrorText(state, error) {
  const message = clean(error?.message || error);
  if (!message || imageAssetLanguage(state) === "en") return message;
  const reason = message.replace(/^(?:ValueError|RuntimeError|TimeoutError|OSError|Error):\s*/i, "");
  return imageAssetRecoveryMessages.find(([pattern]) => pattern.test(reason))?.[1] || message;
}

function hmbImageAssetDisplayStatus(state) {
  if (state.scan_delayed) return imageAssetText(state, "refresh_delayed");
  return state.scan_busy ? imageAssetText(state,"busy_loading")
    : state.error ? imageAssetErrorText(state, state.error)
    : state.asset_registration_result?.ok && state.asset_registration_result.message
      ? state.asset_registration_result.message
      : hmbCgtWorkStartNoticeMessage(state.cgt_work_start_notice,imageAssetLanguage(state))
        || hmbImageAssetStatusSummary(state);
}

function hmbImageAssetDisplayStatusTitle(state) {
  return [...new Set([hmbImageAssetDisplayStatus(state),hmbImageAssetStatusSummary(state),
    hmbCgtWorkStartNoticeMessage(state.cgt_work_start_notice,imageAssetLanguage(state))].filter(Boolean))].join("\n");
}

export function hmbApplyCgtWorkStartNotice(container, state) {
  const notice=hmbCgtWorkStartNoticeMessage(state?.cgt_work_start_notice,imageAssetLanguage(state));
  const status=container?.querySelector?.(".toolbar-status strong");
  if(status){
    status.textContent=hmbImageAssetDisplayStatus(state);
    status.setAttribute?.("title",hmbImageAssetDisplayStatusTitle(state));
  }
  const cgtStatus=container?.__hmbHierarchyDialog?.querySelector?.("[data-hier-cgt-status]");
  if(cgtStatus){
    const base=cgtStatus.getAttribute("data-hier-cgt-base-status") || "";
    cgtStatus.textContent=[base,notice].filter(Boolean).join(" · ");
  }
}

function hmbClearImageAssetRefreshWait(container) {
  clearTimeout(container.__hmbImageAssetRefreshWait?.timer);
  delete container.__hmbImageAssetRefreshWait;
}

function hmbImageAssetRefreshScope(state) {
  return JSON.stringify([
    hmbImageAssetWidgetLease(state), imageAssetThumbnailRuntimeId(state),
    state?.shot_routing?.channel_uuid, imageAssetProjectPathKey(state?.catalog_root),
    imageAssetProjectPathKey(state?.project_root),
  ]);
}

function imageAssetRefreshFolder(state) {
  const folder = state.selected_folder_path;
  return !state.error && state.project_root && !state.my_upload_only && state.selected_source_view !== "user"
    && folder && state.folders.includes(folder) ? folder : "";
}

export function hmbSetImageAssetBusy(container, busy, message = "") {
  if (!container) return false;
  const root = container.querySelector?.(".hmb-image-assets");
  root?.setAttribute?.("data-busy", busy ? "true" : "false");
  if (busy) root?.setAttribute?.("aria-busy", "true");
  else root?.removeAttribute?.("aria-busy");
  const controls = Array.from(container.querySelectorAll?.(
    "[data-project-set],[data-project-reload],[data-project-select]",
  ) || []);
  if (busy) {
    const previous = new Map((container.__hmbImageAssetBusyControls || []).map(({control, disabled}) => [control, disabled]));
    container.__hmbImageAssetBusyControls = controls.map((control) => ({
      control,
      disabled: previous.get(control) ?? Boolean(control.disabled),
    }));
    controls.forEach((control) => { control.disabled = true; });
  } else {
    (container.__hmbImageAssetBusyControls || []).forEach(({ control, disabled }) => {
      if (control?.isConnected !== false) control.disabled = Boolean(disabled);
    });
    delete container.__hmbImageAssetBusyControls;
  }
  container.__hmbImageAssetBusy = Boolean(busy);
  const status = container.querySelector?.(".toolbar-status strong");
  if (busy && status) {
    status.textContent = message || "Loading…";
    status.setAttribute?.("title", status.textContent);
  }
  return true;
}

export function hmbShowImageAssetTransportError(container, error, state = null) {
  if (!container) return false;
  const live = container.querySelector?.("[data-transport-status]");
  if (!live) return false;
  const current = state || container.__hmbImageAssetLatestState;
  live.textContent = imageAssetErrorText(current, error) || imageAssetText(current, "transport_failed");
  return true;
}

function hmbClearImageAssetTransportError(container) {
  const live = container?.querySelector?.("[data-transport-status]");
  if (live) live.textContent = "";
}

function hmbAfterImageAssetPaint(callback) {
  const scheduleTask = () => {
    if (typeof setTimeout === "function") setTimeout(callback, 0);
    else callback();
  };
  if (typeof requestAnimationFrame === "function") requestAnimationFrame(scheduleTask);
  else scheduleTask();
}

function clean(value) {
  return String(value ?? "").trim();
}

export function hmbHierarchyShotName(value) {
  if (typeof value !== "string" || !value || value !== value.trim() || value.length > 128
      || /[\\/:?*"<>|#\x00-\x1f\x7f]/.test(value) || [".", ".."].includes(value)
      || /[^\S ]| {2}/.test(value)
      || /https?:\/\/|data:|Bearer\s|(?:api[_-]?key|access[_-]?token)\s*[=:]/i.test(value)) {
    throw new Error("샷 이름은 공백·경로·제어문자 없이 1~128자로 입력하세요. 이름은 자동 축약하지 않습니다.");
  }
  if (/\b(authorization|api[_ -]?key|access[_ -]?token|bearer|password|secret|session[_ -]?token)\b\s*[:=]?\s*\S+/i.test(value)) throw new Error("샷 이름에 인증정보 형식의 문구를 사용할 수 없습니다.");
  return value;
}

export function hmbHierarchyParseName(value) {
  if (typeof value !== "string" || [...value].length > 256) throw new Error("샷 이름이 올바르지 않습니다.");
  const match = /^(?:(e[0-9]{3,})\/)?((e[0-9]{3,})(s[0-9]{3,})(c[0-9]{3,})__)$/.exec(value);
  if (!match) return { source_name: value, canonical_name: hmbHierarchyShotName(value), context_episode: "", episode: "", shot: "", split_cut: "" };
  const [, context, canonical, episode, shot, splitCut] = match;
  if (context && context !== episode) throw new Error("에피소드 접두 문맥과 샷 코드가 다릅니다.");
  return { source_name: value, canonical_name: hmbHierarchyShotName(canonical), context_episode: context || "", episode, shot, split_cut: splitCut };
}

function hierarchyProjectKey(state) {
  return String(state?.project_root || "").replaceAll("\\", "/").replace(/\/+$/, "").toLowerCase() || clean(state?.project_uid);
}

export function hmbHierarchyDerivedNames(binding) {
  const rows = binding?.members || [];
  return Object.fromEntries(rows.map(row => {
    const group = [row, ...rows.filter(child => child.parent_id === row.member_id)];
    const parts = group.map(item => hmbHierarchyParseName(item.source_name));
    const name = group.length > 1 && parts.every(item => item.episode && item.episode === parts[0].episode)
      ? `${parts[0].episode}_${parts.map(item => item.shot + item.split_cut).join("-")}__`
      : group.map(item => item.canonical_name).join("+");
    return [row.gp_shot_uuid, hmbHierarchyShotName(name)];
  }));
}

export function hmbNormalizeShotHierarchy(value) {
  if (value == null || (typeof value === "object" && !Array.isArray(value) && !Object.keys(value).length)) return {};
  const fields = ["schema", "version", "binding_id", "revision", "project_identity", "channel_uuid", "cgt_account_id", "members"];
  if (value.version === 2) fields.push("cgt_scope");
  const exact = (item, keys) => item && !Array.isArray(item) && typeof item === "object" && Object.keys(item).length === keys.length && keys.every(key => Object.hasOwn(item, key));
  const uuid = id => typeof id === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(id);
  const cgtId = id => typeof id === "string" && /^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/.test(id);
  if (!exact(value, fields) || value.schema !== SHOT_HIERARCHY_SCHEMA || ![1, 2].includes(value.version)
      || !Number.isSafeInteger(value.revision) || value.revision < 1 || !uuid(value.binding_id) || !uuid(value.channel_uuid)
      || (value.version === 1 && value.cgt_account_id !== null) || typeof value.project_identity !== "string"
      || value.project_identity.length > 4096 || /[\x00-\x1f]/.test(value.project_identity)) throw new Error("지원하지 않는 샷 구성입니다.");
  if (!Array.isArray(value.members) || value.members.length > 5) throw new Error("대표와 하위를 합쳐 최대 5개 샷을 선택할 수 있습니다.");
  const memberFields = ["member_id", "origin", "manual_uuid", "source_name", "canonical_name", "gp_shot_uuid", "parent_id", "selection_order", "cgt_task_id", "artist", "status"];
  const scope = value.cgt_scope;
  if (value.version === 2) {
    memberFields.push("cgt_identity");
    if (value.members.some(row => row?.origin === "cgt")) {
      if (!value.project_identity || !exact(scope, ["origin", "project_id", "project_db", "module", "module_type", "pipeline_id", "account_id"])
          || scope.module !== "shot" || scope.module_type !== "task" || !/^https:\/\/[a-zA-Z0-9.\[\]:-]+$/.test(scope.origin)
          || !/^[A-Za-z0-9_-]{1,128}$/.test(scope.project_db) || !cgtId(scope.project_id) || !cgtId(scope.pipeline_id)
          || !cgtId(scope.account_id) || scope.account_id !== value.cgt_account_id) throw new Error("CGT 계정·프로젝트·공정 범위가 올바르지 않습니다.");
    } else if (scope !== null || value.cgt_account_id !== null) throw new Error("CGT 항목이 없는 구성에 다른 계정 범위를 남길 수 없습니다.");
  }
  const ids = new Set(); const slots = new Set(); const names = new Set();
  const episodes = new Set();
  value.members.forEach((row, i) => {
    if (!exact(row, memberFields) || !(value.version === 2 ? ["manual", "cgt"] : ["manual"]).includes(row.origin) || row.selection_order !== i + 1) throw new Error("샷 구성 항목이 올바르지 않습니다.");
    if (row.origin === "manual") {
      if (row.member_id !== `manual:${row.manual_uuid}` || [row.cgt_task_id, row.artist, row.status, row.cgt_identity ?? null].some(item => item !== null)) throw new Error("수동 항목은 CGT 계정·상태를 가질 수 없습니다.");
    } else if (!exact(row.cgt_identity, ["entity_id", "task_id", "pipeline_id"]) || !cgtId(row.cgt_task_id)
        || row.cgt_identity.task_id !== row.cgt_task_id || !cgtId(row.cgt_identity.entity_id) || row.cgt_identity.pipeline_id !== scope.pipeline_id
        || row.member_id !== `cgt:${row.cgt_task_id.toLowerCase()}` || [row.artist, row.status].some(item => typeof item !== "string" || item.length > 256 || /[\x00-\x1f]/.test(item))) throw new Error("CGT 원본 작업 범위가 일치하지 않습니다.");
    if (!uuid(row.manual_uuid) || !uuid(row.gp_shot_uuid) || ids.has(row.member_id) || slots.has(row.gp_shot_uuid)) throw new Error("같은 컷 또는 같은 샷 슬롯을 두 번 선택할 수 없습니다.");
    const name = hmbHierarchyShotName(row.canonical_name);
    const parsedName = hmbHierarchyParseName(row.source_name);
    if (parsedName.episode) episodes.add(parsedName.episode);
    if (parsedName.canonical_name !== name) throw new Error("입력한 정식 샷 이름과 실행명이 다릅니다.");
    if (names.has(name)) throw new Error("동일한 수동 샷 이름이 있습니다. 서로 다른 이름을 입력하세요.");
    ids.add(row.member_id); slots.add(row.gp_shot_uuid); names.add(name);
  });
  if (episodes.size > 1) throw new Error("서로 다른 에피소드의 샷을 같은 구성에 연결할 수 없습니다.");
  const byId = new Map(value.members.map(row => [row.member_id, row]));
  value.members.forEach(row => {
    if (row.parent_id !== null && !byId.has(row.parent_id)) throw new Error("선택한 대표 샷이 현재 구성에 없습니다.");
  });
  value.members.forEach(row => {
    const seen = new Set([row.member_id]);
    let parent = row.parent_id;
    while (parent !== null) {
      if (seen.has(parent)) throw new Error("자기 자신이나 자신의 하위 샷을 대표로 지정할 수 없습니다.");
      seen.add(parent); parent = byId.get(parent).parent_id;
    }
  });
  hmbHierarchyDerivedNames(value);
  return JSON.parse(JSON.stringify(value));
}

export function hmbValidateHierarchyRouting(binding, routing) {
  const normalized = hmbNormalizeShotHierarchy(binding);
  if (!normalized.schema) return {};
  if (normalized.channel_uuid !== routing?.channel_uuid) throw new Error("다른 라이브러리의 샷 구성을 적용할 수 없습니다.");
  const rows = new Map((routing.shots || []).map(row => [row.shot_uuid, row]));
  for (const [slot, name] of Object.entries(hmbHierarchyDerivedNames(normalized))) {
    if (rows.get(slot)?.name !== name) throw new Error("묶음에 연결된 샷은 ± Shot에서 수정·해제하세요.");
  }
  return normalized;
}

export function hmbShotHierarchyEditStructure(state) {
  const routing = state.shot_routing || {};
  const binding = hmbShotHierarchyForDialog(state);
  delete binding.revision;
  for (const member of binding.members || []) delete member.status;
  return {project_identity:hierarchyProjectKey(state),channel_uuid:routing.channel_uuid,
    publisher_instance_uuid:routing.publisher_instance_uuid,
    shots:(routing.shots || []).map(row => Object.fromEntries(
      ["shot_uuid","number","name","name_is_custom"].map(key => [key,row[key] ?? null]))),binding};
}

function hmbShotHierarchyForDialog(state) {
  const binding = hmbValidateHierarchyRouting(state.shot_hierarchy, state.shot_routing);
  const selected = hierarchyProjectKey(state);
  // This is a host-view hint for local validation. Authenticated confirmation
  // still rechecks the exact account, project and tasks on the Python side.
  return selected && binding.cgt_account_id && state.cgt_restored_project_identity === selected
    ? { ...binding, project_identity: selected } : binding;
}

function hmbOrderedMembers(members, slots) {
  return [...members].sort((a, b) => slots.indexOf(a.gp_shot_uuid) - slots.indexOf(b.gp_shot_uuid))
    .map((row, i) => ({ ...row, selection_order: i + 1 }));
}

export function hmbRebaseShotHierarchyEdit(state, request) {
  const fields = ["schema", "version", "expected_generation", "expected_binding_revision", "removed_member_ids", "binding"];
  if (request?.version === 2) fields.push("expected_structure", "removed_shot_uuids", "removed_shot_revisions");
  const allowed = new Set([...fields,"expected_structure"]);
  if (request?.version === 2) allowed.add("ordered_shot_uuids");
  if (!request || Object.keys(request).some(key => !allowed.has(key)) || fields.some(key => !Object.hasOwn(request, key))
      || request.schema !== SHOT_HIERARCHY_EDIT_SCHEMA || ![1, 2].includes(request.version)) throw new Error("샷 구성 요청이 올바르지 않습니다.");
  if (!Object.hasOwn(request,"expected_structure")) return request;
  if (!Number.isSafeInteger(request.expected_generation) || request.expected_generation < 0
      || !Number.isSafeInteger(request.expected_binding_revision) || request.expected_binding_revision < 0
      || imageAssetScopeKey(request.expected_structure) !== imageAssetScopeKey(hmbShotHierarchyEditStructure(state))) {
    throw new Error("샷 구성이 변경되었습니다. 현재 구성을 확인한 뒤 다시 선택하세요.");
  }
  const binding = hmbNormalizeShotHierarchy(request.binding), prior = state.shot_hierarchy || {};
  if (binding.revision !== request.expected_binding_revision + 1) throw new Error("샷 구성 요청의 수정 번호가 올바르지 않습니다.");
  const statuses = new Map((prior.members || []).map(row => [row.member_id,row.status]));
  for (const row of binding.members || []) if (row.origin === "cgt" && statuses.has(row.member_id)) row.status = statuses.get(row.member_id);
  binding.revision = (prior.revision || 0) + 1;
  return {...request,expected_generation:state.shot_routing.generation,
    expected_binding_revision:prior.revision || 0,binding};
}

export function hmbApplyShotHierarchyEdit(state, request) {
  request = hmbRebaseShotHierarchyEdit(state, request);
  const routing = state.shot_routing;
  const prior = hmbShotHierarchyForDialog(state);
  if (!Number.isSafeInteger(request.expected_generation) || request.expected_generation !== routing.generation
      || !Number.isSafeInteger(request.expected_binding_revision) || request.expected_binding_revision !== (prior.revision || 0)) throw new Error("샷이 변경되었습니다. 창을 닫고 다시 열어 주세요.");
  const binding = hmbNormalizeShotHierarchy(request.binding);
  if (!binding.schema || binding.channel_uuid !== routing.channel_uuid
      || binding.project_identity !== hierarchyProjectKey(state) || binding.revision !== (prior.revision || 0) + 1
      || (prior.schema && binding.binding_id !== prior.binding_id)) throw new Error("현재 프로젝트·샷 구성의 소유권이 변경되었습니다.");
  const byId = new Map(binding.members.map(row => [row.member_id, row]));
  if (binding.members.some(row => row.parent_id !== null && byId.get(row.parent_id).parent_id !== null)) {
    throw new Error("하위 샷은 대표로 지정할 수 없습니다. 먼저 독립 대표로 변경하세요.");
  }
  const removed = request.removed_member_ids;
  const expectedRemoved = (prior.members || []).filter(row => !byId.has(row.member_id)).map(row => row.member_id);
  if (!Array.isArray(removed) || removed.some(key => typeof key !== "string") || new Set(removed).size !== removed.length
      || removed.length !== expectedRemoved.length || expectedRemoved.some(key => !removed.includes(key))) throw new Error("연결 해제 목록이 일치하지 않아 샷을 변경하지 않았습니다. 구성을 다시 확인하세요.");
  if (prior.schema && prior.project_identity !== binding.project_identity && (prior.members || []).some(row => byId.has(row.member_id))) throw new Error("이전 프로젝트의 연결을 먼저 모두 해제하세요. 수동 ID는 다른 프로젝트로 옮기지 않습니다.");
  (prior.members || []).forEach(old => {
    if (byId.has(old.member_id) && byId.get(old.member_id).gp_shot_uuid !== old.gp_shot_uuid) throw new Error("기존 컷의 독립 샷 슬롯은 변경할 수 없습니다.");
    const next = byId.get(old.member_id);
    if (next && next.origin !== old.origin) throw new Error("기존 샷의 생성 출처를 변경할 수 없습니다.");
    if (next && old.origin === "cgt" && (Object.keys(prior.cgt_scope || {}).some(key => prior.cgt_scope[key] !== binding.cgt_scope?.[key])
        || Object.keys(old.cgt_identity || {}).some(key => old.cgt_identity[key] !== next.cgt_identity?.[key])
        || old.source_name !== next.source_name || old.canonical_name !== next.canonical_name)) {
      throw new Error("CGT에서 선택한 샷의 원본 이름과 작업 ID는 변경할 수 없습니다.");
    }
  });
  const deleted = new Set(request.removed_shot_uuids || []);
  const redistribute = request.version === 2;
  if (redistribute) {
    const expected = request.removed_shot_revisions;
    if (!Array.isArray(request.removed_shot_uuids) || deleted.size !== request.removed_shot_uuids.length
        || !expected || Array.isArray(expected) || typeof expected !== "object" || Object.keys(expected).length !== deleted.size
        || [...deleted].some(id => !Number.isSafeInteger(expected[id]) || !routing.shots.some(row => row.shot_uuid === id && (row.revision ?? 0) === expected[id]))
        || (prior.members || []).some(row => removed.includes(row.member_id) && !deleted.has(row.gp_shot_uuid))
        || binding.members.some(row => deleted.has(row.gp_shot_uuid))) {
      throw new Error("삭제할 샷이 변경되었습니다. 샷 구성을 다시 확인하세요.");
    }
  }
  const rows = routing.shots.filter(row => !deleted.has(row.shot_uuid))
    .map(row => ({ ...row, selected_source_uids: [...row.selected_source_uids] }));
  if (redistribute && !rows.length && !binding.members.length) {
    throw new Error("마지막 샷은 선택 해제할 수 없습니다.");
  }
  const bySlot = new Map(rows.map(row => [row.shot_uuid, row]));
  const order = request.ordered_shot_uuids;
  if (Object.hasOwn(request, "ordered_shot_uuids")) {
    const owners = new Set([...bySlot.keys(), ...binding.members.map(row => row.gp_shot_uuid)]);
    if (!Array.isArray(order) || order.length !== owners.size || new Set(order).size !== owners.size
        || order.some(id => !owners.has(id))) throw new Error("샷 순서가 변경되었습니다. 다시 확인하세요.");
    binding.members = hmbOrderedMembers(binding.members, order);
  }
  const names = Object.fromEntries((prior.members || []).map(row => [row.gp_shot_uuid, row.canonical_name]));
  Object.assign(names, hmbHierarchyDerivedNames(binding));
  const additions = binding.members.filter(row => !bySlot.has(row.gp_shot_uuid));
  if (rows.length + additions.length > 5) throw new Error("기존 샷을 포함해 최대 5개입니다. 기존 샷 슬롯을 명시적으로 선택하세요.");
  additions.forEach(item => {
    const row = { shot_uuid: item.gp_shot_uuid, number: order ? order.indexOf(item.gp_shot_uuid) + 1 : rows.length + 1, name: names[item.gp_shot_uuid], name_is_custom: true, revision: 0, selected_source_uids: [], media_count: 0, metadata_sha256: "", media_sha256: "" };
    rows.push(row); bySlot.set(row.shot_uuid, row);
  });
  if (order) rows.splice(0, rows.length, ...order.map(id => bySlot.get(id)));
  rows.forEach((row, index) => {
    const name = names[row.shot_uuid];
    const moved = redistribute && row.number !== index + 1;
    const renamed = name && (row.name !== name || !row.name_is_custom);
    if (moved) {
      Object.assign(row, { number: index + 1, media_count: 0, metadata_sha256: "", media_sha256: "" });
      if (!row.name_is_custom) row.name = "Shot " + row.number;
    }
    if (renamed) Object.assign(row, { name, name_is_custom: true });
    if (moved || renamed) row.revision += 1;
  });
  if (!deleted.size && prior.schema && rows.every((row, i) => row.shot_uuid === routing.shots[i]?.shot_uuid)
      && Object.keys(binding).every(key => key === "revision" || JSON.stringify(binding[key]) === JSON.stringify(prior[key]))) return { ...state };
  const result = { ...state, shot_routing: { ...routing, generation: routing.generation + 1, shots: rows }, shot_hierarchy: binding };
  if (deleted.size) {
    if (state.picker_read_busy) throw new Error(hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(state)));
    const survivors = routing.shots.filter(row => !deleted.has(row.shot_uuid));
    if (deleted.has(routing.active_shot_uuid)) {
      const active = routing.shots.find(row => row.shot_uuid === routing.active_shot_uuid);
      const next = survivors.find(row => row.number > active.number) || survivors.at(-1) || rows[0];
      result.shot_routing.active_shot_uuid = next.shot_uuid;
    }
    const orphaned = new Set(routing.shots.filter(row => deleted.has(row.shot_uuid)).flatMap(row => row.selected_source_uids));
    for (const row of rows) for (const id of row.selected_source_uids) orphaned.delete(id);
    for (const item of state.image_bash_workspace?.instances || []) orphaned.delete(item.source_uid);
    if (orphaned.size && state.assets) {
      result.assets = state.assets.map(asset => orphaned.has(asset.source_uid)
        ? { ...asset, selected: false, selection_order: 0 } : { ...asset });
      compactSelectionOrder(result.assets);
      if (state.status) result.status = { ...state.status, selected_count: result.assets.filter(asset => asset.selected).length };
    }
  }
  for (const shot of routing.shots) {
    if (!imageShotStatus(state, shot.shot_uuid)) continue;
    const relation = hierarchy => {
      const members = hierarchy.members || [];
      const owner = members.find(member => member.gp_shot_uuid === shot.shot_uuid);
      if (!owner) return null;
      return [hierarchy.binding_id, owner.member_id, owner.parent_id, members.filter(member => member.parent_id === owner.member_id).map(member => member.member_id)];
    };
    const updated = bySlot.get(shot.shot_uuid);
    if (!updated || shot.number !== updated.number || shot.name !== updated.name || shot.name_is_custom !== updated.name_is_custom
        || JSON.stringify(relation(prior)) !== JSON.stringify(relation(binding))) {
      throw new Error("로동중... 수정불가");
    }
  }
  delete result.shot_hierarchy_request;
  hmbValidateHierarchyRouting(binding, result.shot_routing);
  return result;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function parseValue(value) {
  if (value && typeof value === "object") return value;
  if (typeof value !== "string" || !value.trim()) return {};
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch (_error) {
    return {};
  }
}

function uniqueStrings(value) {
  const seen = new Set();
  return (Array.isArray(value) ? value : [])
    .map(clean)
    .filter((item) => item && !seen.has(item) && seen.add(item));
}

function hmbImageAssetOnlyWarningsChanged(currentValue, currentWarnings, nextValue, nextWarnings) {
  const prefix = ',"warnings":';
  const currentField = prefix + JSON.stringify(currentWarnings);
  const nextField = prefix + JSON.stringify(nextWarnings);
  if (currentField === nextField) return false;
  const offset = currentValue.lastIndexOf(currentField);
  return offset >= 0 && nextValue.startsWith(nextField, offset)
    && currentValue.slice(0, offset) === nextValue.slice(0, offset)
    && currentValue.slice(offset + currentField.length) === nextValue.slice(offset + nextField.length);
}

function hmbPatchImageAssetWarnings(container, warnings) {
  const panel = container.querySelector("[data-library-expanded] .assets-panel");
  if (!panel) return false;
  let list = panel.querySelector(":scope > .warnings");
  if (!warnings.length) {
    list?.remove();
    return true;
  }
  const document = panel.ownerDocument;
  if (!list) {
    list = document.createElement("div");
    list.className = "warnings";
    panel.appendChild(list);
  }
  list.replaceChildren(...warnings.map((warning) => {
    const line = document.createElement("div");
    line.textContent = warning;
    return line;
  }));
  return true;
}

function normalizeRelativeFolder(value) {
  const parts = clean(value)
    .replaceAll("\\", "/")
    .replace(/^\/+|\/+$/g, "")
    .split("/")
    .filter((part) => part && part !== ".");
  return parts.some((part) => part === "..") ? "" : parts.join("/");
}

function imageAssetSourceView(value) {
  const view = clean(value).toLowerCase();
  return ["user", "default"].includes(view) ? view : "project";
}

function imageAssetCatalogView(state) {
  return state.my_upload_only ? "owned" : imageAssetSourceView(state.selected_source_view);
}

function imageAssetCatalogFolder(state) {
  return state.my_upload_only ? "" : normalizeRelativeFolder(state.selected_folder_path);
}

const PRODUCTION_PROJECTS_ROOT = "P:/projects";
const PREVIOUS_PROJECTS_ROOT = "//192.168.200.19/v/projects";
const RETIRED_PROJECTS_ROOT = "//fin-rcomp1/Composite_Team/projects_AI";

export function hmbRelocateImageProjectPath(value) {
  const text = clean(value);
  let path = text.replaceAll("\\", "/");
  const prefix = RETIRED_PROJECTS_ROOT;
  if (path.toLowerCase() === prefix.toLowerCase() || path.toLowerCase().startsWith(prefix.toLowerCase() + "/")) {
    const parts = path.slice(prefix.length).replace(/^\/+|\/+$/g, "").split("/");
    if (!parts[0]) return PRODUCTION_PROJECTS_ROOT;
    if (parts.some((part) => part === "." || part === "..")) return text;
    const assetStart = parts[1]?.toLowerCase() === "ai_ct_image" ? 2 : 1;
    path = [PRODUCTION_PROJECTS_ROOT, parts[0], "Ai_Ct_image", ...parts.slice(assetStart)].join("/");
  }
  if (path.includes("://") || path.split("/").some((part) => part === "." || part === "..")) return text;
  const alias = [PREVIOUS_PROJECTS_ROOT, PRODUCTION_PROJECTS_ROOT].find(root =>
    path.toLowerCase() === root.toLowerCase() || path.toLowerCase().startsWith(root.toLowerCase() + "/"));
  if (!alias) return text;
  path = PRODUCTION_PROJECTS_ROOT + path.slice(alias.length);
  const flat = path.match(/^(.*?\/projects)\/ai_ct_image(?:\/([^/]+)(\/.*)?)?\/?$/i);
  if (flat) return flat[2] ? `${flat[1]}/${flat[2]}/Ai_Ct_image${flat[3] || ""}` : flat[1];
  const nested = path.match(/^(.*?\/projects\/([^/]+)\/ai_ct_image)\/([^/]+)(\/.*)?$/i);
  if (nested && nested[2].toLowerCase() === nested[3].toLowerCase()) return nested[1] + (nested[4] || "");
  return path;
}

function normalizeProject(raw) {
  if (!raw || typeof raw !== "object") return null;
  const path = hmbRelocateImageProjectPath(raw.path).replaceAll("\\", "/");
  const name = clean(raw.name) || imageAssetProjectFolderName(path);
  const projectId = clean(raw.project_id);
  if (!path || !name || !projectId) return null;
  return {
    project_id: projectId,
    project_uid: clean(raw.project_uid),
    name,
    path,
  };
}

function normalizeAsset(raw) {
  if (!raw || typeof raw !== "object") return null;
  const assetLibraryId = clean(raw.asset_library_id || raw.asset_key);
  const assetId = clean(raw.asset_id);
  const imageName = clean(raw.image_name || raw.label);
  if (!assetLibraryId || !assetId || !imageName) return null;
  const sourceKind = clean(raw.source_kind).toLowerCase() === "project" ? "project" : "user";
  const registered = sourceKind === "project" && Boolean(raw.registered);
  const imageMainType = clean(raw.image_main_type);
  const imageSubType = clean(raw.image_sub_type);
  return {
    asset_library_id: assetLibraryId,
    source_uid: clean(raw.source_uid) || assetLibraryId,
    source_kind: sourceKind,
    import_source_uid: clean(raw.import_source_uid),
    asset_project_uid: clean(raw.asset_project_uid),
    asset_id: assetId,
    image_name: imageName,
    ...(raw.registration_default_name ? {registration_default_name:clean(raw.registration_default_name).slice(0,256)} : {}),
    path: hmbRelocateImageProjectPath(raw.path || raw.asset_path).replaceAll("\\", "/"),
    thumbnail_url: hmbRelocateImageProjectPath(raw.thumbnail_url),
    ...(sourceKind === "user" && raw.import_thumbnail_failed === true && !raw.thumbnail_url
      && Number(raw.import_index) > 0 ? { import_thumbnail_failed: true } : {}),
    media_signature: clean(raw.media_signature).slice(0, 64),
    relative_path: clean(raw.relative_path).replaceAll("\\", "/"),
    extension: clean(raw.extension).toLowerCase(),
    width: Math.max(0, Number.parseInt(raw.width || 0, 10) || 0),
    height: Math.max(0, Number.parseInt(raw.height || 0, 10) || 0),
    image_main_type: imageMainType || "Select Image Main Type",
    image_sub_type: imageSubType,
    source_type: clean(raw.source_type) || "Role Required / Select Source Type",
    custom_source_type: clean(raw.custom_source_type),
    scope_candidate: clean(raw.scope_candidate),
    color_pick_candidates: uniqueStrings(raw.color_pick_candidates),
    registered,
    ...(registered && raw.registration_revision ? {registration_revision: clean(raw.registration_revision).slice(0,128)} : {}),
    selected: Boolean(raw.selected) && (sourceKind === "user" || registered),
    selection_order: Math.max(0, Number.parseInt(raw.selection_order || 0, 10) || 0),
    import_index: Math.max(0, Number.parseInt(raw.import_index || 0, 10) || 0),
    ...(sourceKind === "user" && raw.import_shot_initialized === true ? { import_shot_initialized: true } : {}),
    media_ref_kind: clean(raw.media_ref_kind) || "path",
    connected: raw.connected !== false,
  };
}

function normalizeRegistrationRequest(raw) {
  if (!raw || typeof raw !== "object") return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  const assetLibraryId = clean(raw.asset_library_id).slice(0, 512);
  const sourceKind = clean(raw.source_kind).toLowerCase() === "user" ? "user" : "project";
  const sourceUid = clean(raw.source_uid).slice(0, 512);
  const relativePath = clean(raw.relative_path).replaceAll("\\", "/").slice(0, 1024);
  const targetFolder = normalizeRelativeFolder(raw.target_folder).slice(0, 1024);
  const action = clean(raw.action);
  if (
    !requestId
    || !assetLibraryId
    || (sourceKind === "project" && !relativePath)
    || (sourceKind === "user" && !sourceUid)
  ) return {};
  const imageMainType = clean(raw.image_main_type);
  const imageSubType = clean(raw.image_sub_type);
  return {
    request_id: requestId,
    ...(action ? {action, registration_revision: clean(raw.registration_revision).slice(0,128)} : {}),
    project_uid: clean(raw.project_uid).slice(0, 256),
    asset_library_id: assetLibraryId,
    ...(raw.site_settings_revision ? {site_settings_revision:clean(raw.site_settings_revision)} : {}),
    source_kind: sourceKind,
    source_uid: sourceUid,
    relative_path: relativePath,
    target_folder: targetFolder,
    ...(raw.target_site_id && sourceKind === "user" ? {target_site_id: clean(raw.target_site_id).slice(0, 128)} : {}),
    image_name: clean(raw.image_name).slice(0, 256),
    asset_id: clean(raw.asset_id).slice(0, 256),
    image_main_type: imageMainType.slice(0, 256),
    image_sub_type: imageSubType.slice(0, 256),
    custom_source_type: clean(raw.custom_source_type).slice(0, 256),
  };
}

function normalizeRegistrationResult(raw) {
  if (!raw || typeof raw !== "object") return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  if (!requestId) return {};
  return {
    request_id: requestId,
    ok: Boolean(raw.ok),
    asset_library_id: clean(raw.asset_library_id).slice(0, 512),
    message: clean(raw.message).slice(0, 1000),
  };
}

function normalizeAssetRefreshReview(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  const status = clean(raw.status);
  if (!requestId || !["review", "cleaned", "error"].includes(status)) return {};
  const count = (value) => hmbNormalizeImageAssetRevision(value);
  return {
    request_id: requestId,
    project_root: clean(raw.project_root).replaceAll("\\", "/"),
    project_id: clean(raw.project_id),
    status,
    registered_count: count(raw.registered_count),
    file_count: count(raw.file_count),
    missing_count: count(raw.missing_count),
    unregistered_count: count(raw.unregistered_count),
    safe_to_clean: raw.safe_to_clean === true,
    error: clean(raw.error),
    missing_paths: uniqueStrings(raw.missing_paths),
    unregistered_paths: uniqueStrings(raw.unregistered_paths),
    cleaned_count: count(raw.cleaned_count),
    backup_path: clean(raw.backup_path),
    folders: (Array.isArray(raw.folders) ? raw.folders.slice(0, 129) : [])
      .filter(folder => folder && typeof folder === "object" && clean(folder.label))
      .map(folder => ({label:clean(folder.label), project_root:clean(folder.project_root),
        registered_count:count(folder.registered_count), file_count:count(folder.file_count),
        missing_count:count(folder.missing_count), cleaned_count:count(folder.cleaned_count),
        backup_path:clean(folder.backup_path)})),
  };
}

function normalizeAssetCleanupRequest(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  return requestId ? { request_id: requestId } : {};
}

function normalizeThumbnailRequest(raw) {
  if (!raw || typeof raw !== "object") return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  const projectUid = clean(raw.project_uid).slice(0, 256);
  const assetLibraryIds = uniqueStrings(raw.asset_library_ids)
    .map((value) => value.slice(0, 512))
    .slice(0, IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH);
  if (!requestId || !projectUid || !assetLibraryIds.length) return {};
  return {
    request_id: requestId,
    project_uid: projectUid,
    project_cache_uid: clean(raw.project_cache_uid).slice(0, 256),
    manifest_signature: clean(raw.manifest_signature).slice(0, 128),
    scan_revision: hmbNormalizeImageAssetRevision(raw.scan_revision),
    asset_library_ids: assetLibraryIds,
  };
}

function normalizeThumbnailResult(raw) {
  if (!raw || typeof raw !== "object") return {};
  const requestId = clean(raw.request_id).slice(0, 128);
  const projectUid = clean(raw.project_uid).slice(0, 256);
  if (!requestId || !projectUid) return {};
  return {
    request_id: requestId,
    project_uid: projectUid,
    project_cache_uid: clean(raw.project_cache_uid).slice(0, 256),
    manifest_signature: clean(raw.manifest_signature).slice(0, 128),
    scan_revision: hmbNormalizeImageAssetRevision(raw.scan_revision),
    completed_asset_library_ids: uniqueStrings(raw.completed_asset_library_ids)
      .map((value) => value.slice(0, 512))
      .slice(0, IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH),
    failed_asset_library_ids: uniqueStrings(raw.failed_asset_library_ids)
      .map((value) => value.slice(0, 512))
      .slice(0, IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH),
  };
}

function compactSelectionOrder(assets) {
  const selected = assets
    .map((asset, index) => ({ asset, index }))
    .filter(({ asset }) => asset.selected)
    .sort((left, right) => {
      const leftOrder = left.asset.selection_order || 100000 + left.index;
      const rightOrder = right.asset.selection_order || 100000 + right.index;
      return leftOrder - rightOrder || left.index - right.index;
    });
  selected.slice(MAX_SELECTED_IMAGES).forEach(({ asset }) => {
    asset.selected = false;
    asset.selection_order = 0;
  });
  selected.slice(0, MAX_SELECTED_IMAGES).forEach(({ asset }, index) => {
    asset.selection_order = index + 1;
  });
  assets.filter((asset) => !asset.selected).forEach((asset) => {
    asset.selection_order = 0;
  });
}

function imageAssetUuid(value) {
  const text = clean(value).toLowerCase();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(text)
    ? text
    : "";
}

function newImageAssetUuid() {
  if (typeof globalThis?.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID().toLowerCase();
  }
  const bytes = Array.from({ length: 16 }, () => Math.floor(Math.random() * 256));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = bytes.map((item) => item.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function normalizeImageAssetShotRouting(rawValue, assets) {
  const raw = rawValue && typeof rawValue === "object" ? rawValue : {};
  const masterSourceUids = selectedAssets({ assets });
  const orderedSourceUids = masterSourceUids
    .map((asset) => clean(asset.source_uid))
    .filter(Boolean);
  const masterSet = new Set(orderedSourceUids);
  const seenShotUuids = new Set();
  const shots = [];
  let compacted = false;
  (Array.isArray(raw.shots) ? raw.shots : []).slice(0, MAX_IMAGE_ASSET_SHOTS).forEach((item) => {
    if (!item || typeof item !== "object") return;
    let shotUuid = imageAssetUuid(item.shot_uuid);
    if (!shotUuid || seenShotUuids.has(shotUuid)) shotUuid = newImageAssetUuid();
    seenShotUuids.add(shotUuid);
    const selectedSourceUids = [];
    (Array.isArray(item.selected_source_uids) ? item.selected_source_uids : []).forEach((value) => {
      const sourceUid = clean(value);
      if (
        sourceUid
        && masterSet.has(sourceUid)
        && !selectedSourceUids.includes(sourceUid)
        && selectedSourceUids.length < MAX_SHOT_IMAGES
      ) selectedSourceUids.push(sourceUid);
    });
    const number = shots.length + 1;
    const previousNumber = Math.max(1, Math.floor(Number(item.number) || number));
    const previousName = clean(item.name).slice(0, 128);
    const nameIsCustom = typeof item.name_is_custom === "boolean"
      ? item.name_is_custom
      : Boolean(previousName && previousName !== `Shot ${previousNumber}`);
    const reindexed = previousNumber !== number;
    if (reindexed) compacted = true;
    const metadataSha256 = clean(item.metadata_sha256).toLowerCase();
    const mediaSha256 = clean(item.media_sha256).toLowerCase();
    shots.push({
      shot_uuid: shotUuid,
      number,
      name: nameIsCustom ? previousName || `Shot ${number}` : `Shot ${number}`,
      name_is_custom: nameIsCustom,
      revision: Math.max(0, Math.floor(Number(item.revision) || 0)) + (reindexed ? 1 : 0),
      selected_source_uids: selectedSourceUids,
      ...(Array.isArray(item.image_link_notices) ? {image_link_notices: item.image_link_notices.slice(-MAX_SHOT_IMAGES)} : {}),
      media_count: Math.min(
        selectedSourceUids.length,
        Math.max(0, Math.floor(Number(item.media_count) || 0)),
      ),
      metadata_sha256: /^[0-9a-f]{64}$/.test(metadataSha256) ? metadataSha256 : "",
      media_sha256: /^[0-9a-f]{64}$/.test(mediaSha256) ? mediaSha256 : "",
    });
  });
  if (!shots.length) {
    shots.push({
      shot_uuid: newImageAssetUuid(),
      number: 1,
      name: "Shot 1",
      name_is_custom: false,
      revision: orderedSourceUids.length ? 1 : 0,
      selected_source_uids: orderedSourceUids.slice(0, MAX_SHOT_IMAGES),
      media_count: 0,
      metadata_sha256: "",
      media_sha256: "",
    });
  }
  let activeShotUuid = imageAssetUuid(raw.active_shot_uuid);
  if (!shots.some((shot) => shot.shot_uuid === activeShotUuid)) {
    activeShotUuid = shots[0].shot_uuid;
  }
  return {
    schema: SHOT_ROUTING_SCHEMA,
    version: SHOT_ROUTING_VERSION,
    publisher_instance_uuid: imageAssetUuid(raw.publisher_instance_uuid) || newImageAssetUuid(),
    channel_uuid: imageAssetUuid(raw.channel_uuid) || newImageAssetUuid(),
    generation: Math.max(1, Math.floor(Number(raw.generation) || 1)) + (compacted ? 1 : 0),
    active_shot_uuid: activeShotUuid,
    expanded: Boolean(raw.expanded),
    shots,
  };
}

function normalizedFolders(inputFolders, assets) {
  const result = new Set();
  const add = (raw) => {
    const folder = normalizeRelativeFolder(raw);
    if (!folder) return;
    const parts = folder.split("/");
    for (let index = 1; index <= parts.length; index += 1) {
      result.add(parts.slice(0, index).join("/"));
    }
  };
  (Array.isArray(inputFolders) ? inputFolders : []).forEach(add);
  assets.forEach((asset) => {
    const relative = clean(asset.relative_path).replaceAll("\\", "/");
    if (relative.includes("/")) add(relative.slice(0, relative.lastIndexOf("/")));
  });
  return [...result].sort((left, right) => left.localeCompare(right, undefined, {
    numeric: true,
    sensitivity: "base",
  }));
}

function markCanonicalImageAssetState(state) {
  if (!state || typeof state !== "object") return state;
  Object.defineProperty(state, IMAGE_ASSET_AUTHORITY_STAMP, {
    configurable: false,
    enumerable: false,
    writable: false,
    value: ++imageAssetAuthoritySequence,
  });
  return state;
}

function imageAssetAuthorityStamp(state) {
  return Number(state?.[IMAGE_ASSET_AUTHORITY_STAMP]) || 0;
}

function isCanonicalImageAssetState(state) {
  return imageAssetAuthorityStamp(state) > 0;
}

function normalizeImageTaxonomyContract(value) {
  const raw = value && typeof value === "object" && !Array.isArray(value)
    ? value
    : {};
  if (
    raw.schema !== IMAGE_TAXONOMY_SCHEMA
    || Number(raw.version) !== IMAGE_TAXONOMY_VERSION
  ) return {};
  const mainTypes = uniqueStrings(raw.image_main_type_choices);
  const rawSubTypes = (
    raw.image_sub_type_choices
    && typeof raw.image_sub_type_choices === "object"
    && !Array.isArray(raw.image_sub_type_choices)
  ) ? raw.image_sub_type_choices : {};
  const subTypes = Object.fromEntries(
    Object.entries(rawSubTypes)
      .map(([mainType, values]) => [clean(mainType), uniqueStrings(values)])
      .filter(([mainType, values]) => mainType && values.length),
  );
  const semanticPairs = (Array.isArray(raw.semantic_pairs) ? raw.semantic_pairs : [])
    .map((pair) => ({
      main_type: clean(pair?.main_type),
      sub_type: clean(pair?.sub_type),
      source_type: clean(pair?.source_type),
      scope: clean(pair?.scope),
    }))
    .filter((pair) => pair.main_type && pair.sub_type && pair.source_type);
  const pairKeys = Object.entries(subTypes)
    .flatMap(([mainType, values]) => values.map((subType) => `${mainType}\u0000${subType}`));
  const selectableMainCount = Math.max(0, mainTypes.length - 1);
  const subTypeCount = Object.values(subTypes)
    .reduce((sum, values) => sum + values.length, 0);
  if (mainTypes[0] !== "Select Image Main Type") return {};
  const labels = raw.labels && typeof raw.labels === "object" && !Array.isArray(raw.labels)
    ? {
        en: { ...(raw.labels.en && typeof raw.labels.en === "object" ? raw.labels.en : {}) },
        ko: { ...(raw.labels.ko && typeof raw.labels.ko === "object" ? raw.labels.ko : {}) },
      }
    : { en: {}, ko: {} };
  return {
    schema: IMAGE_TAXONOMY_SCHEMA,
    version: IMAGE_TAXONOMY_VERSION,
    main_type_count: selectableMainCount,
    sub_type_count: subTypeCount,
    pair_count: pairKeys.length,
    image_main_type_choices: mainTypes,
    image_sub_type_choices: subTypes,
    semantic_pairs: semanticPairs,
    labels,
  };
}

export function hmbNormalizeImageBashWorkspace(value) {
  const workspaceId = imageAssetUuid(value?.workspace_id);
  if (!workspaceId) return {};
  const instances = [], seen = new Set();
  for (const raw of Array.isArray(value?.instances) ? value.instances : []) {
    const instanceId = imageAssetUuid(raw?.instance_id), sourceUid = clean(raw?.source_uid).slice(0, 512);
    if (!instanceId || !sourceUid || seen.has(instanceId)) continue;
    seen.add(instanceId); instances.push({ instance_id: instanceId, source_uid: sourceUid });
    if (instances.length >= MAX_SELECTED_IMAGES) break;
  }
  return { workspace_id: workspaceId, revision: hmbNormalizeImageAssetRevision(value.revision), instances };
}

export function hmbImageAssetWidgetLease(state) {
  return imageAssetUuid(state?.widget_runtime_lease);
}

export function hmbImageAssetAuthorityScope(value) {
  const state=parseValue(value),project={};
  for(const key of ["catalog_root","project_root","project_id","project_uid","project_cache_uid","manifest_signature","folder_signature"])project[key]=clean(state[key]).replaceAll("\\","/");
  return {schema:"hmb-image-bash-widget-authority-v1",widget_runtime_lease:hmbImageAssetWidgetLease(state),project,
    publisher_instance_uuid:clean(state.shot_routing?.publisher_instance_uuid),channel_uuid:clean(state.shot_routing?.channel_uuid),
    scan_revision:hmbNormalizeImageAssetRevision(state.scan_revision),ui_edit_revision:hmbNormalizeImageAssetRevision(state.ui_edit_revision),
    thumbnail_revision:hmbNormalizeImageAssetRevision(state.thumbnail_revision),image_bash_workspace:hmbNormalizeImageBashWorkspace(state.image_bash_workspace),image_bash_active:state.image_bash_active===true};
}
function imageAssetScopeKey(value) {
  const order=item=>Array.isArray(item)?item.map(order):item&&typeof item==="object"?Object.fromEntries(Object.keys(item).sort().map(key=>[key,order(item[key])])):item;
  return JSON.stringify(order(value));
}
function imageAssetAuthorityMatches(container,value,snapshot) {
  const name=clean(container?.closest?.(".react-flow__node")?.getAttribute?.("data-id")||container?.__hmbImageAssetNativeNodeName);
  return Boolean(snapshot?.canonical_scope && clean(snapshot.canonical_node_name)===name
    && imageAssetScopeKey(hmbImageAssetAuthorityScope(value))===imageAssetScopeKey(snapshot.canonical_scope));
}

function imageAssetRequestCache(state, shared) {
  const lease = hmbImageAssetWidgetLease(state);
  if (!shared || !lease) return shared;
  if (!(shared.requestOwners instanceof Map)) shared.requestOwners = new Map();
  let owned = shared.requestOwners.get(lease);
  if (!owned) owned = {requested:new Set(), failed:new Set(), errorRetries:new Map(), inflight:new Map()};
  shared.requestOwners.delete(lease); shared.requestOwners.set(lease, owned);
  while (shared.requestOwners.size > 64) shared.requestOwners.delete(shared.requestOwners.keys().next().value);
  return owned;
}

export function hmbAcceptImageAssetWidgetLease(container, state, confirmedLease) {
  const lease = hmbImageAssetWidgetLease(state);
  if (!container || !lease || lease !== imageAssetUuid(confirmedLease)) return false;
  const retired = container.__hmbImageAssetRetiredWidgetLeases || new Set();
  if (retired.has(lease)) return false;
  const previous = container.__hmbImageAssetWidgetLease || hmbImageAssetWidgetLease(container.__hmbImageAssetLatestState);
  if (previous && previous !== lease) {
    retired.add(previous);
    hmbResetImageAssetRuntimeState(container,state);
  }
  container.__hmbImageAssetRetiredWidgetLeases = retired;
  container.__hmbImageAssetWidgetLease = lease;
  return true;
}
function hmbResetImageAssetRuntimeState(container,state) {
    hmbClearImageAssetRefreshWait(container);
    delete container.__hmbImageAssetSettledRefresh;
    const workspaceHold = container.__hmbImageAssetWorkspaceAuthorityUnknown;
    if (workspaceHold && (workspaceHold.lease !== hmbImageAssetWidgetLease(state)
      || workspaceHold.runtime !== imageAssetThumbnailRuntimeId(state))) delete container.__hmbImageAssetWorkspaceAuthorityUnknown;
    hmbInvalidateImageAssetPublication(container);
    hmbCancelImageAssetSelectionCommit(container);
    hmbForgetImageAssetStateEcho(container);
    hmbCancelImageAssetThumbnailRequest(container);
    clearTimeout(container.__hmbImageAssetSearchTimer);
    delete container.__hmbImageAssetSearchTimer;
    container.__hmbFolderCards?.close();
    container.__hmbHierarchyDispose?.();
    const page = container.__hmbImageAssetPageControl;
    if (page) { clearTimeout(page.timer); page.pending = null; page.key = ""; page.acceptedContext = ""; page.disabledContext = ""; page.fullState = state; }
    for (const key of ["CurrentScanRevision", "CurrentUiEditRevision", "LatestLocalUiEditRevision", "CanonicalSerialization",
      "PendingSlowAction", "SlowActionToken", "PendingAuthoritativeProps", "SelectionBase", "SelectionBaseAuthority",
      "SelectionBasePropValue", "SelectionBaseCurrentScanRevision", "SelectionBaseCurrentUiEditRevision", "SelectionBaseLatestLocalUiEditRevision",
      "RegistrationDraft", "DeferredProps", "DeferredAuthorityClock", "RegistrationReturnFocus", "SearchDraft", "LastConsumedEchoWasStale"]) delete container[`__hmbImageAsset${key}`];
}

export function hmbCreateImageBashWorkspace(state) {
  if (!state) return false;
  if (!hmbNormalizeImageBashWorkspace(state.image_bash_workspace).workspace_id) {
    state.image_bash_workspace = { workspace_id: newImageAssetUuid(), revision: 0, instances: [] };
  }
  state.image_bash_active = true;
  return true;
}

export function hmbImageBashWorkspaceAssets(state) {
  const byUid = new Map((state?.assets || []).map(asset => [clean(asset.source_uid), asset]));
  return (state?.image_bash_workspace?.instances || []).map(instance => ({
    ...instance, asset: byUid.get(instance.source_uid) || null,
  }));
}

export function hmbAddImageBashSource(state, sourceUid) {
  const workspace = state?.image_bash_workspace, uid = clean(sourceUid);
  const asset = state?.assets?.find(row => row.source_uid === uid);
  if (!workspace?.workspace_id || !asset || !hmbImageAssetCanSelect(asset) || workspace.instances.some(row=>row.source_uid===uid) || workspace.instances.length >= MAX_SELECTED_IMAGES) return false;
  workspace.instances.push({ instance_id: newImageAssetUuid(), source_uid: uid });
  workspace.revision += 1; return true;
}

export function hmbRemoveImageBashInstance(state, instanceId) {
  const workspace = state?.image_bash_workspace;
  const index = workspace?.instances?.findIndex(row => row.instance_id === instanceId) ?? -1;
  if (index < 0) return false;
  workspace.instances.splice(index, 1); workspace.revision += 1; return true;
}

export function hmbDuplicateImageBashInstance(state, instanceId) {
  const workspace = state?.image_bash_workspace;
  const index = workspace?.instances?.findIndex(row => row.instance_id === instanceId) ?? -1;
  if (index < 0 || workspace.instances.length >= MAX_SELECTED_IMAGES) return false;
  workspace.instances.splice(index + 1, 0, { ...workspace.instances[index], instance_id: newImageAssetUuid() });
  workspace.revision += 1; return true;
}

export function hmbReorderImageBashInstance(state, fromId, toId) {
  const workspace = state?.image_bash_workspace;
  const from = workspace?.instances?.findIndex(row => row.instance_id === fromId) ?? -1;
  const to = workspace?.instances?.findIndex(row => row.instance_id === toId) ?? -1;
  if (from < 0 || to < 0 || from === to) return false;
  const [instance] = workspace.instances.splice(from, 1); workspace.instances.splice(to, 0, instance);
  workspace.revision += 1; return true;
}

function imageBashSourceUids(state) {
  return new Set((state?.image_bash_workspace?.instances || []).map(row => row.source_uid));
}

export function hmbBuildImageBashWorkspaceEdit(previous,next,hint={}) {
  const before=hmbNormalizeImageBashWorkspace(previous),after=hmbNormalizeImageBashWorkspace(next);
  if(JSON.stringify(before.instances||[])===JSON.stringify(after.instances||[]))return {};
  const old=new Map((before.instances||[]).map(row=>[row.instance_id,row])),now=new Map((after.instances||[]).map(row=>[row.instance_id,row]));
  const added=(after.instances||[]).filter(row=>!old.has(row.instance_id)),removed=(before.instances||[]).filter(row=>!now.has(row.instance_id));
  const edit={schema:"hmb-image-bash-workspace-mutation-v1",version:1,operation_id:newImageAssetUuid(),workspace_id:after.workspace_id,expected_revision:before.revision||0};
  if(added.length===1&&!removed.length){
    Object.assign(edit,{operation:hint.operation==="copy"?"copy":"add",new_instance_id:added[0].instance_id});
    if(edit.operation==="copy")edit.instance_id=hint.instance_id;else edit.source_uid=added[0].source_uid;
  }else if(removed.length===1&&!added.length)Object.assign(edit,{operation:"remove",instance_id:removed[0].instance_id});
  else if(!added.length&&!removed.length&&hint.operation==="reorder")Object.assign(edit,{operation:"reorder",instance_id:hint.instance_id,target_instance_id:hint.target_instance_id});
  else throw new Error("이미지 작업 변경을 다시 선택하세요.");
  return edit;
}

function normalizeState(value) {
  const input = parseValue(value);
  const catalogProjection = hmbCatalogProjection(input.catalog_page);
  const folderCounts = input.catalog_folder_counts ?? catalogProjection?.folder_counts;
  const taxonomy = normalizeImageTaxonomyContract(input.taxonomy);
  const projects = [];
  const seenProjects = new Set();
  (Array.isArray(input.projects) ? input.projects : []).forEach((raw) => {
    const project = normalizeProject(raw);
    const key = project?.path.toLowerCase();
    if (!project || seenProjects.has(key)) return;
    seenProjects.add(key);
    projects.push(project);
  });
  const assets = [];
  const seenAssets = new Set();
  (Array.isArray(input.assets) ? input.assets : []).forEach((raw) => {
    const asset = normalizeAsset(raw);
    if (!asset || seenAssets.has(asset.asset_library_id)) return;
    seenAssets.add(asset.asset_library_id);
    assets.push(asset);
  });
  compactSelectionOrder(assets);
  const folders = normalizedFolders(input.folders, assets);
  const selectedFolderPath = normalizeRelativeFolder(input.selected_folder_path);
  const hasExpandedFolders = Array.isArray(input.expanded_folders);
  const expandedFolders = uniqueStrings(input.expanded_folders)
    .map(normalizeRelativeFolder)
    .filter((item) => item === ROOT_FOLDER_KEY || item === DEFAULT_FOLDER_KEY || folders.includes(item));
  const projectRoot = hmbRelocateImageProjectPath(input.project_root).replaceAll("\\", "/");
  if (projectRoot && !hasExpandedFolders) expandedFolders.push(ROOT_FOLDER_KEY, DEFAULT_FOLDER_KEY);
  if (selectedFolderPath && !selectedFolderPath.startsWith("site:") && !expandedFolders.includes(DEFAULT_FOLDER_KEY)) {
    expandedFolders.push(DEFAULT_FOLDER_KEY);
  }
  const selectedSourceView = imageAssetSourceView(input.selected_source_view);
  const selectedMainType = clean(input.selected_main_type);
  const selectedSubType = clean(input.selected_sub_type);
  const shotRouting = normalizeImageAssetShotRouting(input.shot_routing, assets);
  const shotHierarchy = hmbValidateHierarchyRouting(input.shot_hierarchy, shotRouting);
  const selectedProjectKey = hierarchyProjectKey({ project_root: projectRoot, project_uid: input.project_uid });
  if (shotHierarchy.schema && shotHierarchy.project_identity && !shotHierarchy.cgt_account_id) {
    const previousIdentity = shotHierarchy.project_identity;
    const previousKey = hierarchyProjectKey({ project_root: previousIdentity });
    const canonicalIdentity = hierarchyProjectKey({ project_root: hmbRelocateImageProjectPath(previousIdentity) });
    if (canonicalIdentity !== previousKey && canonicalIdentity === selectedProjectKey) {
      // Local manual groups carry no CGT authority.
      shotHierarchy.project_identity = canonicalIdentity;
    }
  }
  if (shotHierarchy.schema && !shotHierarchy.project_identity && selectedProjectKey
      && shotHierarchy.members.every(row => row.origin === "manual")) {
    shotHierarchy.project_identity = selectedProjectKey;
    shotHierarchy.revision = Math.min(Number.MAX_SAFE_INTEGER, shotHierarchy.revision + 1);
  }
  return markCanonicalImageAssetState({
    schema: "hmb-image-asset-library-state",
    ...(hmbImageAssetWidgetLease(input) ? {widget_runtime_lease:hmbImageAssetWidgetLease(input)} : {}),
    version: IMAGE_ASSET_STATE_VERSION,
    edit_transport_schema: clean(input.edit_transport_schema) === IMAGE_ASSET_EDIT_SCHEMA
      ? IMAGE_ASSET_EDIT_SCHEMA : "",
    catalog_root: hmbRelocateImageProjectPath(
      input.catalog_root || PRODUCTION_PROJECTS_ROOT,
    ).replaceAll("\\", "/"),
    projects,
    project_root: projectRoot,
    project_id: clean(input.project_id),
    project_display_name: clean(input.project_display_name),
    project_uid: clean(input.project_uid),
    project_cache_uid: clean(input.project_cache_uid),
    ...(input.site_settings && typeof input.site_settings === "object" ? {site_settings:input.site_settings} : {}),
    ...(input.site_profiles && typeof input.site_profiles === "object" ? {site_profiles:input.site_profiles} : {}),
    ...(input.site_selection_memory && typeof input.site_selection_memory === "object" ? {site_selection_memory:input.site_selection_memory} : {}),
    ...(input.site_picker_draft?.token ? {site_picker_draft:input.site_picker_draft} : {}),
    ...(input.site_settings_result?.request_id ? {site_settings_result:input.site_settings_result} : {}),
    ...(input.site_settings_request?.request_id ? {site_settings_request: input.site_settings_request} : {}),
    manifest_signature: clean(input.manifest_signature).slice(0, 128),
    folder_signature: clean(input.folder_signature).slice(0, 128),
    taxonomy,
    folders,
    assets,
    ...(catalogProjection ? {catalog_page: catalogProjection} : {}),
    ...(catalogProjection && folderCounts ? {catalog_folder_counts: folderCounts} : {}),
    shot_routing: shotRouting,
    picker_read_busy: input.picker_read_busy === true,
    picker_read_revision: hmbNormalizeImageAssetRevision(input.picker_read_revision),
    shot_status_revision: hmbNormalizeImageAssetRevision(input.shot_status_revision),
    shot_edit_locks: Array.isArray(input.shot_edit_locks) ? input.shot_edit_locks : [],
    verified_shots: Array.isArray(input.verified_shots) ? input.verified_shots : [],
    shot_hierarchy: shotHierarchy,
    ...(shotHierarchy.cgt_account_id && selectedProjectKey
      && input.cgt_restored_project_identity === selectedProjectKey
      ? {cgt_restored_project_identity: selectedProjectKey} : {}),
    shot_hierarchy_request: input.shot_hierarchy_request || {},
    image_bash_workspace: hmbNormalizeImageBashWorkspace(input.image_bash_workspace),
    image_bash_active: Boolean(input.image_bash_active && imageAssetUuid(input.image_bash_workspace?.workspace_id)),
    image_bash_workspace_request: input.image_bash_workspace_request || {},
    image_bash_workspace_edit: input.image_bash_workspace_edit || {},
    root_edit_enabled: Boolean(input.root_edit_enabled),
    selected_folder_path: folders.includes(selectedFolderPath) ? selectedFolderPath : "",
    expanded_folders: expandedFolders,
    selected_main_type: selectedMainType,
    selected_sub_type: selectedSubType,
    selected_source_view: selectedSourceView,
    my_upload_only: input.my_upload_only === true,
    search: clean(input.search).slice(0, 256),
    language: "ko",
    asset_view_mode: clean(input.asset_view_mode).toLowerCase() === "detail" ? "detail" : "image",
    [IMAGE_ASSET_UI_EDIT_REVISION_KEY]: Math.max(
      0,
      Math.min(
        MAX_IMAGE_ASSET_REVISION,
        Math.floor(Number(input?.[IMAGE_ASSET_UI_EDIT_REVISION_KEY]) || 0),
      ),
    ),
    scan_revision: Math.max(0, Number.parseInt(input.scan_revision || 0, 10) || 0),
    refresh_revision: Math.max(0, Number.parseInt(input.refresh_revision || 0, 10) || 0),
    ...(selectedFolderPath && input.refresh_folder === selectedFolderPath && folders.includes(selectedFolderPath)
      ? { refresh_folder: selectedFolderPath } : {}),
    scan_busy: Boolean(input.scan_busy),
    scan_delayed: Boolean(input.scan_busy && input.scan_delayed),
    scan_request_id: clean(input.scan_request_id).slice(0, 128),
    thumbnail_request: normalizeThumbnailRequest(input.thumbnail_request),
    thumbnail_result: normalizeThumbnailResult(input.thumbnail_result),
    thumbnail_revision: hmbNormalizeImageAssetRevision(input.thumbnail_revision),
    thumbnail_busy: Boolean(input.thumbnail_busy),
    asset_registration_request: normalizeRegistrationRequest(input.asset_registration_request),
    asset_registration_result: normalizeRegistrationResult(input.asset_registration_result),
    asset_refresh_review: normalizeAssetRefreshReview(input.asset_refresh_review),
    asset_cleanup_request: normalizeAssetCleanupRequest(input.asset_cleanup_request),
    ...(hmbNormalizeCgtWorkStartNotice(input.cgt_work_start_notice).schema
      ? {cgt_work_start_notice:hmbNormalizeCgtWorkStartNotice(input.cgt_work_start_notice)} : {}),
    disconnect_import_uid: clean(input.disconnect_import_uid).startsWith("import:")
      ? clean(input.disconnect_import_uid).slice(0, 512)
      : "",
    warnings: uniqueStrings(input.warnings).slice(0, 100),
    error: clean(input.error),
    status: catalogProjection ? {
      ...input.status,
      project_asset_count: input.status?.project_asset_count
        ?? folderCounts?.[""]
        ?? (catalogProjection.source_view === "project" && !catalogProjection.query && !catalogProjection.folder
          ? catalogProjection.total : undefined),
      selected_count: assets.filter((asset) => asset.selected).length,
    } : {
      asset_count: assets.length,
      selected_count: assets.filter((asset) => asset.selected).length,
      project_asset_count: assets.filter((asset) => asset.source_kind === "project").length,
      user_asset_count: assets.filter((asset) => asset.source_kind === "user").length,
      registered_asset_count: assets.filter(
        (asset) => asset.source_kind === "project" && asset.registered,
      ).length,
      unregistered_asset_count: assets.filter(
        (asset) => asset.source_kind === "project" && !asset.registered,
      ).length,
    },
  });
}

export function hmbNormalizeImageAssetState(value) {
  return normalizeState(value);
}

function imageAssetThumbnailContextMatches(state, result) {
  return Boolean(
    clean(state?.project_uid)
    && clean(result?.request_id)
    && clean(result?.project_uid) === clean(state?.project_uid)
    && (!clean(result?.project_cache_uid)
      || clean(result?.project_cache_uid) === clean(state?.project_cache_uid))
    && clean(result?.manifest_signature) === clean(state?.manifest_signature)
    && hmbNormalizeImageAssetRevision(result?.scan_revision)
      === hmbNormalizeImageAssetRevision(state?.scan_revision)
  );
}

// A thumbnail completion is allowed to update presentation media only. In
// particular, delayed hydration must never become an authority for Shot
// membership, selection order, raster metadata, paths, or taxonomy fields.
export function hmbMergeImageAssetThumbnailResponse(
  localValue,
  incomingValue,
  expectedRequestId = "",
) {
  const local = normalizeState(localValue);
  const incoming = isCanonicalImageAssetState(incomingValue)
    ? incomingValue
    : normalizeState(incomingValue);
  if (hmbImageAssetWidgetLease(local) && hmbImageAssetWidgetLease(incoming) !== hmbImageAssetWidgetLease(local)) return local;
  const result = incoming.thumbnail_result;
  const pendingRequestId = clean(expectedRequestId)
    || clean(local.thumbnail_request?.request_id);
  if (
    !imageAssetThumbnailContextMatches(local, result)
    || (pendingRequestId && result.request_id !== pendingRequestId)
    || incoming.thumbnail_revision <= local.thumbnail_revision
  ) return local;

  const completed = new Set(result.completed_asset_library_ids || []);
  const incomingById = new Map(
    incoming.assets.map((asset) => [clean(asset.asset_library_id), asset]),
  );
  local.assets.forEach((asset) => {
    const key = clean(asset.asset_library_id);
    if (!completed.has(key)) return;
    const hydrated = incomingById.get(key);
    const mediaSignature = clean(asset.media_signature);
    if (
      !hydrated
      || clean(hydrated.source_uid) !== clean(asset.source_uid)
      || !mediaSignature
      || clean(hydrated.media_signature) !== mediaSignature
    ) return;
    const thumbnailUrl = clean(hydrated.thumbnail_url);
    if (thumbnailUrl) asset.thumbnail_url = thumbnailUrl;
  });
  local.thumbnail_revision = incoming.thumbnail_revision;
  local.thumbnail_result = result;
  local.thumbnail_busy = incoming.thumbnail_busy;
  if (local.thumbnail_request?.request_id === result.request_id) {
    local.thumbnail_request = {};
  }
  hmbRememberImageAssetPresentation(local);
  return local;
}

function imageAssetShotAuthorityMatches(localState, incomingState) {
  if (JSON.stringify(localState?.image_bash_workspace) !== JSON.stringify(incomingState?.image_bash_workspace)
      || Boolean(localState?.image_bash_active) !== Boolean(incomingState?.image_bash_active)) return false;
  const localRouting = localState?.shot_routing;
  const incomingRouting = incomingState?.shot_routing;
  const localShots = Array.isArray(localRouting?.shots) ? localRouting.shots : [];
  const incomingShots = Array.isArray(incomingRouting?.shots) ? incomingRouting.shots : [];
  if (
    clean(localRouting?.schema) !== clean(incomingRouting?.schema)
    || Number(localRouting?.version || 0) !== Number(incomingRouting?.version || 0)
    || clean(localRouting?.publisher_instance_uuid)
      !== clean(incomingRouting?.publisher_instance_uuid)
    || clean(localRouting?.channel_uuid) !== clean(incomingRouting?.channel_uuid)
    || Number(localRouting?.generation || 0) !== Number(incomingRouting?.generation || 0)
    || clean(localRouting?.active_shot_uuid) !== clean(incomingRouting?.active_shot_uuid)
    || localShots.length !== incomingShots.length
  ) return false;
  return localShots.every((shot, index) => {
    const incoming = incomingShots[index];
    const localSources = uniqueStrings(shot?.selected_source_uids);
    const incomingSources = uniqueStrings(incoming?.selected_source_uids);
    return Boolean(
      incoming
      && clean(shot?.shot_uuid) === clean(incoming.shot_uuid)
      && Number(shot?.number || 0) === Number(incoming.number || 0)
      && clean(shot?.name) === clean(incoming.name)
      && localSources.length === incomingSources.length
      && localSources.every((sourceUid, sourceIndex) => sourceUid === incomingSources[sourceIndex])
    );
  });
}

function imageAssetThumbnailOnlyTransition(localState, incomingState, expectedRequestId = "") {
  const result = incomingState?.thumbnail_result;
  const pendingRequestId = clean(expectedRequestId)
    || clean(localState?.thumbnail_request?.request_id);
  return Boolean(
    localState
    && incomingState
    && imageAssetThumbnailContextMatches(localState, result)
    && (!pendingRequestId || clean(result?.request_id) === pendingRequestId)
    && hmbNormalizeImageAssetRevision(incomingState.thumbnail_revision)
      > hmbNormalizeImageAssetRevision(localState.thumbnail_revision)
    && clean(localState.project_uid) === clean(incomingState.project_uid)
    && clean(localState.project_cache_uid) === clean(incomingState.project_cache_uid)
    && clean(localState.manifest_signature) === clean(incomingState.manifest_signature)
    && hmbNormalizeImageAssetRevision(localState.scan_revision)
      === hmbNormalizeImageAssetRevision(incomingState.scan_revision)
    && localState.refresh_revision === incomingState.refresh_revision
    && localState.scan_request_id === incomingState.scan_request_id
    && hmbNormalizeImageAssetRevision(localState[IMAGE_ASSET_UI_EDIT_REVISION_KEY])
      === hmbNormalizeImageAssetRevision(incomingState[IMAGE_ASSET_UI_EDIT_REVISION_KEY])
    && Boolean(localState.scan_busy) === Boolean(incomingState.scan_busy)
    && Boolean(localState.scan_delayed) === Boolean(incomingState.scan_delayed)
    && clean(localState.error) === clean(incomingState.error)
    && clean(localState.asset_registration_result?.request_id)
      === clean(incomingState.asset_registration_result?.request_id)
    && JSON.stringify(localState.asset_refresh_review)
      === JSON.stringify(incomingState.asset_refresh_review)
    && imageAssetShotAuthorityMatches(localState, incomingState)
  );
}

// Optional compact host transport. Current hosts continue to deliver the full
// canonical state through `value`; hosts that understand presentation patches
// may instead send this envelope without retransmitting the catalog. The
// project/manifest/scan tuple and per-asset media signature keep the patch from
// becoming semantic state authority.
function hmbApplyImageAssetThumbnailPresentationPatch(localValue, patchValue) {
  const local = isCanonicalImageAssetState(localValue)
    ? localValue
    : normalizeState(localValue);
  const patch = patchValue && typeof patchValue === "object" ? patchValue : null;
  const pendingRequestId = clean(local.thumbnail_request?.request_id);
  if (
    !patch
    || (hmbImageAssetWidgetLease(local) && hmbImageAssetWidgetLease(patch) !== hmbImageAssetWidgetLease(local))
    || clean(patch.schema) !== "hmb-image-asset-thumbnail-bridge"
    || clean(patch.operation) !== "hydrate"
    || clean(patch.phase) !== "result"
    || clean(patch.project_uid) !== clean(local.project_uid)
    || (clean(patch.project_cache_uid)
      && clean(patch.project_cache_uid) !== clean(local.project_cache_uid))
    || (clean(patch.runtime_instance_id)
      && clean(patch.runtime_instance_id) !== imageAssetThumbnailRuntimeId(local))
    || (pendingRequestId && clean(patch.request_id) !== pendingRequestId)
    || clean(patch.manifest_signature) !== clean(local.manifest_signature)
    || hmbNormalizeImageAssetRevision(patch.scan_revision)
      !== hmbNormalizeImageAssetRevision(local.scan_revision)
    || hmbNormalizeImageAssetRevision(patch.thumbnail_revision)
      <= hmbNormalizeImageAssetRevision(local.thumbnail_revision)
  ) return null;

  const entries = Array.isArray(patch.completed_assets) ? patch.completed_assets : [];
  const localById = new Map(
    local.assets.map((asset) => [clean(asset.asset_library_id), asset]),
  );
  const completed = [];
  const completedAssets = [];
  const rejected = [];
  const offPage = new Set(uniqueStrings(local.thumbnail_request?.asset_library_ids));
  entries.forEach((entry) => {
    const key = clean(entry?.asset_library_id);
    const asset = localById.get(key);
    const thumbnailUrl = clean(entry?.thumbnail_url);
    if (!asset && thumbnailUrl && pendingRequestId && offPage.has(key)) {
      // A page may leave the window while its thumbnails are in flight. This
      // result belongs to the accepted request, not to the newly visible page.
      const sourceUid = clean(entry.source_uid);
      const mediaSignature = clean(entry.media_signature);
      const cache = sourceUid && mediaSignature && imageAssetPresentationCacheEntry(local);
      if (cache) {
        rememberImageAssetThumbnail(cache, key, {sourceUid, mediaSignature}, thumbnailUrl);
        completed.push(key);
        return;
      }
    }
    if (
      !asset
      || !thumbnailUrl
      || clean(entry?.source_uid) !== clean(asset.source_uid)
      || clean(entry?.media_signature) !== clean(asset.media_signature)
    ) {
      if (key) rejected.push(key);
      return;
    }
    asset.thumbnail_url = thumbnailUrl;
    completed.push(key);
    completedAssets.push(asset);
  });
  const failed = uniqueStrings([
    ...(Array.isArray(patch.failed_asset_library_ids)
      ? patch.failed_asset_library_ids
      : []),
    ...rejected,
  ]).map((value) => value.slice(0, 512));
  local.thumbnail_revision = hmbNormalizeImageAssetRevision(patch.thumbnail_revision);
  local.thumbnail_busy = false;
  local.thumbnail_result = {
    request_id: clean(patch.request_id),
    project_uid: clean(patch.project_uid),
    project_cache_uid: clean(patch.project_cache_uid),
    manifest_signature: clean(patch.manifest_signature),
    scan_revision: hmbNormalizeImageAssetRevision(patch.scan_revision),
    completed_asset_library_ids: uniqueStrings(completed),
    failed_asset_library_ids: failed,
  };
  if (local.thumbnail_request?.request_id === local.thumbnail_result.request_id) {
    local.thumbnail_request = {};
  }
  hmbRememberImageAssetPresentation(local, completedAssets);
  return {
    state: local,
    completedAssetLibraryIds: completed,
    failedAssetLibraryIds: failed,
    changedAssetLibraryIds: uniqueStrings([...completed, ...failed]),
  };
}

function selectedAssets(state) {
  return state.assets
    .filter((asset) => asset.selected)
    .sort((left, right) => left.selection_order - right.selection_order);
}

function ensureImageAssetShotRouting(state) {
  if (!state || !Array.isArray(state.assets)) return null;
  state.shot_routing = normalizeImageAssetShotRouting(state.shot_routing, state.assets);
  return state.shot_routing;
}

function activeImageAssetShot(state) {
  const routing = ensureImageAssetShotRouting(state);
  return routing?.shots.find((shot) => shot.shot_uuid === routing.active_shot_uuid)
    || routing?.shots[0]
    || null;
}

function imageAssetShotAssets(state, shot = activeImageAssetShot(state), selectedByUid = null) {
  if (!shot || !Array.isArray(state?.assets)) return [];
  const bySourceUid = selectedByUid || new Map(
    selectedAssets(state).map((asset) => [clean(asset.source_uid), asset]),
  );
  return shot.selected_source_uids
    .map((sourceUid) => bySourceUid.get(clean(sourceUid)))
    .filter(Boolean)
    .slice(0, MAX_SHOT_IMAGES);
}

function imageAssetShotContains(shot, sourceUid) {
  return Boolean(
    shot
    && clean(sourceUid)
    && shot.selected_source_uids.includes(clean(sourceUid)),
  );
}

function bumpImageAssetShotRouting(routing, shot = null) {
  if (!routing) return;
  routing.generation = Math.max(1, Math.floor(Number(routing.generation) || 1) + 1);
  if (shot) shot.revision = Math.max(0, Math.floor(Number(shot.revision) || 0) + 1);
}

function cloneImageAssetShotRouting(routing) {
  if (!routing || typeof routing !== "object") return null;
  return {
    schema: routing.schema,
    version: routing.version,
    publisher_instance_uuid: routing.publisher_instance_uuid,
    channel_uuid: routing.channel_uuid,
    generation: routing.generation,
    active_shot_uuid: routing.active_shot_uuid,
    expanded: Boolean(routing.expanded),
    shots: (Array.isArray(routing.shots) ? routing.shots : []).map((shot) => ({
      shot_uuid: shot.shot_uuid,
      number: shot.number,
      name: shot.name,
      name_is_custom: Boolean(shot.name_is_custom),
      revision: shot.revision,
      selected_source_uids: [...shot.selected_source_uids],
      ...(shot.image_link_notices ? {image_link_notices: [...shot.image_link_notices]} : {}),
      media_count: shot.media_count,
      metadata_sha256: shot.metadata_sha256,
      media_sha256: shot.media_sha256,
    })),
  };
}

export function hmbImageAssetShotRouting(state) {
  return ensureImageAssetShotRouting(state);
}

export function hmbImageAssetShotRoutingCatalog(state) {
  const routing = ensureImageAssetShotRouting(state);
  return {
    schema: "hmb-shot-routing-ui-catalog",
    version: 1,
    publisher_kind: "image_asset",
    publisher_instance_uuid: routing.publisher_instance_uuid,
    channel_uuid: routing.channel_uuid,
    generation: routing.generation,
    shots: routing.shots.map((shot) => ({
      shot_uuid: shot.shot_uuid,
      number: shot.number,
      name: shot.name,
      revision: shot.revision,
    })),
  };
}

export function hmbPublishImageAssetShotRoutingCatalog(state, eventTarget = globalThis?.window) {
  const detail = hmbImageAssetShotRoutingCatalog(state);
  const EventConstructor = eventTarget?.CustomEvent || globalThis?.CustomEvent;
  if (eventTarget?.dispatchEvent && typeof EventConstructor === "function") {
    eventTarget.dispatchEvent(new EventConstructor("hmb-shot-routing-catalog-v1", { detail }));
  }
  return detail;
}

// The bound Prompt can paint the same controls as its verified editor while
// the engine checks the files. Only display metadata crosses this UI event.
const selectionPreviewEvent = "hmb-shot-media-selection-preview-v1";
let previewRevision = 0;
function publishShotPreview(container, routing, shot, assets, scope = "shot", cancelled = false) {
  const Custom = container?.ownerDocument?.defaultView?.CustomEvent;
  if (!Custom || !routing?.publisher_instance_uuid || !routing.channel_uuid || !shot?.shot_uuid) return;
  const rows = assets.map(asset => ({
    source_uid: asset.source_uid, label: asset.image_name,
    source_kind: asset.source_kind, registered: asset.registered,
    image_main_type: asset.image_main_type, image_sub_type: asset.image_sub_type,
    source_type: asset.source_type,
  }));
  const previews = container.__hmbImageAssetShotPreviews ||= new Map();
  const key = scope === "direct" ? "direct" : shot.shot_uuid;
  const signature = JSON.stringify([routing.publisher_instance_uuid, routing.channel_uuid, rows, cancelled]);
  if (previews.get(key)?.signature === signature) return;
  const detail = {schema:selectionPreviewEvent, kind:"image_asset", scope,
    publisher_instance_uuid:routing.publisher_instance_uuid, channel_uuid:routing.channel_uuid,
    shot_uuid:shot.shot_uuid, revision:++previewRevision, rows, cancelled};
  if (scope === "shot") detail.source_generation = routing.generation;
  previews.set(key, {signature, detail});
  container.dispatchEvent(new Custom(selectionPreviewEvent, {detail, bubbles:true, composed:true}));
}

function publishDirectPreview(container, state, selected, cancelled = false) {
  const lease = hmbImageAssetWidgetLease(state);
  if (lease) publishShotPreview(container, {publisher_instance_uuid:lease, channel_uuid:lease},
    {shot_uuid:state.shot_routing?.active_shot_uuid}, selected, "direct", cancelled);
}

function retireShotPreviews(container, routing, lease) {
  const previews = container.__hmbImageAssetShotPreviews;
  if (!previews) return;
  for (const [shotId, {detail}] of previews) {
    if (shotId === "direct" && lease && detail.publisher_instance_uuid === lease) continue;
    if (routing?.publisher_instance_uuid === detail.publisher_instance_uuid && routing.channel_uuid === detail.channel_uuid
      && routing.shots.some(shot => shot.shot_uuid === shotId)) continue;
    previews.delete(shotId);
    const Custom = container.ownerDocument?.defaultView?.CustomEvent;
    if (Custom) container.dispatchEvent(new Custom(selectionPreviewEvent, {
      detail:{...detail, revision:++previewRevision, cancelled:true}, bubbles:true, composed:true,
    }));
  }
}

export function hmbAddImageAssetShot(state) {
  if (state.picker_read_busy) return false;
  const routing = ensureImageAssetShotRouting(state);
  if (!routing || routing.shots.length >= MAX_IMAGE_ASSET_SHOTS) return false;
  const number = routing.shots.length + 1;
  const shot = {
    shot_uuid: newImageAssetUuid(),
    number,
    name: `Shot ${number}`,
    name_is_custom: false,
    revision: 0,
    selected_source_uids: [],
    media_count: 0,
    metadata_sha256: "",
    media_sha256: "",
  };
  routing.shots.push(shot);
  routing.active_shot_uuid = shot.shot_uuid;
  routing.expanded = true;
  bumpImageAssetShotRouting(routing);
  return true;
}

function imageShotStatus(state, shotUuid, field = "shot_edit_locks") {
  return !!shotUuid && !!state[field]?.some(row => row.channel_uuid === state.shot_routing?.channel_uuid && row.shot_uuid === shotUuid);
}
function imageShotCheckAttributes(state, shotUuid) {
  const verified = imageShotStatus(state, shotUuid, "verified_shots");
  return `data-hmb-shot-check="${verified}" title="${verified ? "검증 완료" : ""}"`;
}
function imageShotBadge(state, shotUuid) {
  const badge = imageShotStatus(state, shotUuid) ? '<strong data-shot-lock>로동중... 수정불가</strong>' : '';
  return '<span data-shot-badges>' + badge + '</span>';
}

// A READ locks the shot identities only. Keep the asset grid, dialog cancel
// and all other controls available, including a guard for an already open draft.
function patchImageShotReadLock(container, state) {
  const busy = state.picker_read_busy === true;
  const message = hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(state));
  const label = busy ? hmbCgtStatusMessage("PICKER_READ_LABEL", imageAssetLanguage(state)) : "";
  const toggle = control => {
    if (busy) {
      if (!control.hasAttribute("data-hmb-read-lock")) {
        control.dataset.hmbReadLock = control.disabled ? "disabled" : "enabled";
        control.dataset.hmbReadTitle = control.title;
      }
      if (control.title !== message) control.title = message;
      if (!control.disabled) control.disabled = true;
    } else if (control.hasAttribute("data-hmb-read-lock")) {
      control.disabled = control.dataset.hmbReadLock === "disabled";
      control.title = control.dataset.hmbReadTitle;
      delete control.dataset.hmbReadLock;
      delete control.dataset.hmbReadTitle;
    }
  };
  const selector = "[data-shot-add],[data-compact-shot-add],[data-shot-tab],[data-compact-shot-tab]";
  const expanded = container.__hmbImageAssetExpandedElement;
  for (const root of [container, expanded && !container.contains(expanded) && expanded]) {
    if (!root) continue;
    // A status event can arrive without a full widget render.
    const notice = root.querySelector?.("[data-picker-read-status]");
    if (notice && notice.textContent !== label) notice.textContent = label;
    for (const button of root.querySelectorAll(selector)) toggle(button);
  }
  const dialog = container.__hmbHierarchyDialog;
  if (!dialog) return;
  for (const control of dialog.querySelectorAll("[data-hier-confirm],[data-hier-cgt-add],[data-hier-parent],[data-hier-remove],[data-hier-add],[data-hier-name],[data-hier-manual-name],[data-hier-slot]")) toggle(control);
  const notice = dialog.querySelector("[data-hier-message]");
  if (notice && (busy || notice.textContent === message)) notice.textContent = busy ? message : "";
}

function applyImagePickerReadStatus(container, state, packet) {
  if (typeof packet?.picker_read_busy !== "boolean") return;
  const revision = hmbNormalizeImageAssetRevision(packet.picker_read_revision);
  if (revision < state.picker_read_revision) return;
  const changed = state.picker_read_busy !== packet.picker_read_busy;
  state.picker_read_busy = packet.picker_read_busy;
  state.picker_read_revision = revision;
  if (changed) patchImageShotReadLock(container, state);
}

function applyImageShotStatus(container, state, value) {
  // Status-only events and page snapshots share the live node's clock. An
  // older host has no such clock, so reject stale documents when available.
  const snapshot = value.schema === "hmb-image-shot-status" ? value.document : value;
  const revision = hmbNormalizeImageAssetRevision(value.shot_status_revision ?? snapshot?.shot_status_revision);
  if (revision < state.shot_status_revision
      || (!revision && snapshot && hmbImageAssetRevisionDisposition(container, snapshot) === "stale")) return;
  state.shot_status_revision = revision;
  const previous = {shot_routing:state.shot_routing, shot_edit_locks:state.shot_edit_locks, verified_shots:state.verified_shots};
  Object.assign(state, {shot_edit_locks:value.shot_edit_locks, verified_shots:value.verified_shots});
  const detached = container.__hmbImageAssetExpandedElement;
  for (const {shot_uuid:uuid} of state.shot_routing.shots) {
    const locked = imageShotStatus(state, uuid);
    const verified = imageShotStatus(state, uuid, "verified_shots");
    const lockChanged = locked !== imageShotStatus(previous, uuid);
    const checkChanged = verified !== imageShotStatus(previous, uuid, "verified_shots");
    if (!lockChanged && !checkChanged) continue;
    if (lockChanged) {
      // Never enable an option already claimed by a member of the draft.
      const slot = container.__hmbHierarchyDialog?.querySelector(`option[data-hier-free-slot][value="${uuid}"]`);
      if (slot) slot.disabled = locked;
    }
    const selector = `[data-shot-panel][data-shot-uuid="${uuid}"],[data-compact-shot-row="${uuid}"]`;
    const panels = [...container.querySelectorAll(selector)];
    if (detached && !container.contains(detached)) panels.push(...detached.querySelectorAll(selector));
    for (const panel of panels) {
      if (checkChanged) {
        const number = panel.querySelector("[data-hmb-shot-check]");
        if (number) {
          number.dataset.hmbShotCheck = String(verified);
          number.title = verified ? "검증 완료" : "";
        }
      }
      if (!lockChanged) continue;
      panel.dataset.renderLocked = String(locked);
      const badge = panel.querySelector("[data-shot-badges]");
      if (badge) badge.outerHTML = imageShotBadge(state, uuid);
      for (const button of panel.querySelectorAll("[data-remove-selected],[data-dismiss-shot-link]")) button.disabled = locked;
      for (const card of panel.querySelectorAll("[data-selected-key],[data-compact-asset-key]")) card.draggable = !locked;
    }
  }
}
export function hmbActivateImageAssetShot(state, shotUuid) {
  if (state.picker_read_busy) return false;
  return activateImageAssetShot(ensureImageAssetShotRouting(state), shotUuid);
}

function activateImageAssetShot(routing, shotUuid) {
  const target = imageAssetUuid(shotUuid);
  if (!routing?.shots.some((shot) => shot.shot_uuid === target)) return false;
  if (routing.active_shot_uuid === target) return false;
  routing.active_shot_uuid = target;
  return true;
}

export function hmbToggleImageAssetShotSource(state, shotUuid, sourceUid) {
  if (imageShotStatus(state, shotUuid)) return false;
  const routing = ensureImageAssetShotRouting(state);
  const shot = routing?.shots.find((item) => item.shot_uuid === imageAssetUuid(shotUuid));
  const uid = clean(sourceUid);
  const available = new Set(selectedAssets(state).map((asset) => clean(asset.source_uid)));
  if (!shot || !uid || !available.has(uid)) return false;
  const index = shot.selected_source_uids.indexOf(uid);
  if (index >= 0) shot.selected_source_uids.splice(index, 1);
  else {
    if (shot.selected_source_uids.length >= MAX_SHOT_IMAGES) return false;
    shot.selected_source_uids.push(uid);
  }
  shot.media_count = 0;
  shot.metadata_sha256 = "";
  shot.media_sha256 = "";
  bumpImageAssetShotRouting(routing, shot);
  return true;
}

export function hmbReorderImageAssetShotSource(state, shotUuid, sourceUid, targetSourceUid) {
  if (imageShotStatus(state, shotUuid)) return false;
  const routing = ensureImageAssetShotRouting(state);
  const shot = routing?.shots.find((item) => item.shot_uuid === imageAssetUuid(shotUuid));
  const source = clean(sourceUid);
  const target = clean(targetSourceUid);
  const from = shot?.selected_source_uids.indexOf(source) ?? -1;
  const to = shot?.selected_source_uids.indexOf(target) ?? -1;
  if (!shot || from < 0 || to < 0 || from === to) return false;
  const [moved] = shot.selected_source_uids.splice(from, 1);
  shot.selected_source_uids.splice(to, 0, moved);
  shot.media_count = 0;
  shot.metadata_sha256 = "";
  shot.media_sha256 = "";
  bumpImageAssetShotRouting(routing, shot);
  return true;
}

export function hmbToggleImageAssetShotAsset(state, shotUuid, sourceUid, assetHint = null) {
  if (imageShotStatus(state, shotUuid)) return false;
  const routing = ensureImageAssetShotRouting(state);
  const shot = routing?.shots.find((item) => item.shot_uuid === imageAssetUuid(shotUuid));
  const uid = clean(sourceUid);
  const asset = clean(assetHint?.source_uid) === uid
    ? assetHint
    : state?.assets?.find((item) => clean(item?.source_uid) === uid);
  if (!shot || !asset || !uid || !hmbImageAssetCanSelect(asset)) return false;
  const memberIndex = shot.selected_source_uids.indexOf(uid);
  if (memberIndex < 0) {
    if (shot.selected_source_uids.length >= MAX_SHOT_IMAGES) return false;
    if (!asset.selected) {
      const master = selectedAssets(state);
      if (master.length >= MAX_SELECTED_IMAGES) return false;
      asset.selected = true;
      asset.selection_order = Math.max(0, ...master.map((item) => item.selection_order)) + 1;
    }
    shot.selected_source_uids.push(uid);
  } else {
    shot.selected_source_uids.splice(memberIndex, 1);
    const retainedByAnotherShot = routing.shots.some((item) => (
      item !== shot && item.selected_source_uids.includes(uid)
    ));
    if (!retainedByAnotherShot) {
      asset.selected = false;
      asset.selection_order = 0;
      compactSelectionOrder(state.assets);
    }
  }
  shot.media_count = 0;
  shot.metadata_sha256 = "";
  shot.media_sha256 = "";
  bumpImageAssetShotRouting(routing, shot);
  return true;
}

export function hmbReconcileImageAssetShotRouting(state, addedSourceUid = "") {
  const previous = state?.shot_routing && typeof state.shot_routing === "object"
    ? state.shot_routing
    : null;
  const before = new Map(
    (Array.isArray(previous?.shots) ? previous.shots : []).map((shot) => [
      clean(shot?.shot_uuid),
      (Array.isArray(shot?.selected_source_uids) ? shot.selected_source_uids : []).map(clean),
    ]),
  );
  const routing = ensureImageAssetShotRouting(state);
  if (!routing) return false;
  const active = routing.shots.find((shot) => shot.shot_uuid === routing.active_shot_uuid);
  const added = clean(addedSourceUid);
  if (
    added
    && active
    && selectedAssets(state).some((asset) => clean(asset.source_uid) === added)
    && !active.selected_source_uids.includes(added)
    && active.selected_source_uids.length < MAX_SHOT_IMAGES
  ) active.selected_source_uids.push(added);
  let changed = false;
  routing.shots.forEach((shot) => {
    const old = before.get(shot.shot_uuid) || [];
    if (JSON.stringify(old) === JSON.stringify(shot.selected_source_uids)) return;
    shot.media_count = 0;
    shot.metadata_sha256 = "";
    shot.media_sha256 = "";
    shot.revision = Math.max(0, Math.floor(Number(shot.revision) || 0) + 1);
    changed = true;
  });
  if (changed) routing.generation = Math.max(1, Math.floor(Number(routing.generation) || 1) + 1);
  return changed;
}

export function hmbImageAssetSelectionSnapshot(state) {
  if (!state || !Array.isArray(state.assets)) return [];
  return selectedAssets(state).map((asset) => ({
    asset_library_id: clean(asset.asset_library_id),
    selection_order: Math.max(0, Number(asset.selection_order) || 0),
  }));
}

export function hmbRestoreImageAssetSelectionSnapshot(state, snapshot) {
  if (!state || !Array.isArray(state.assets)) return state;
  const selectedById = new Map(
    (Array.isArray(snapshot) ? snapshot : [])
      .map((item) => [
        clean(item?.asset_library_id),
        Math.max(0, Number(item?.selection_order) || 0),
      ])
      .filter(([key, order]) => key && order > 0),
  );
  let restoredCount = 0;
  state.assets.forEach((asset) => {
    const order = selectedById.get(clean(asset.asset_library_id)) || 0;
    asset.selected = order > 0 && hmbImageAssetCanSelect(asset);
    asset.selection_order = asset.selected ? order : 0;
    if (asset.selected) restoredCount += 1;
  });
  compactSelectionOrder(state.assets);
  if (state.status && typeof state.status === "object") {
    state.status.selected_count = restoredCount;
  }
  return state;
}

export function hmbImageAssetAuthorityStamp(state) {
  return imageAssetAuthorityStamp(state);
}

export function hmbMergeImageAssetSelectionDelta(
  authoritativeValue,
  baseSelection,
  localValue,
) {
  const authoritative = normalizeState(authoritativeValue);
  const local = normalizeState(localValue);
  const baseById = new Map(
    (Array.isArray(baseSelection) ? baseSelection : [])
      .map((item) => [
        clean(item?.asset_library_id),
        Math.max(0, Number(item?.selection_order) || 0),
      ])
      .filter(([key]) => key),
  );
  const localById = new Map(
    hmbImageAssetSelectionSnapshot(local)
      .map((item) => [item.asset_library_id, item.selection_order]),
  );
  const authoritativeById = new Map(
    authoritative.assets.map((asset) => [clean(asset.asset_library_id), asset]),
  );
  const changedKeys = new Set([...baseById.keys(), ...localById.keys()]);

  changedKeys.forEach((key) => {
    const asset = authoritativeById.get(key);
    if (!asset) return;
    const wasSelected = baseById.has(key);
    const isSelected = localById.has(key);
    if (wasSelected !== isSelected) {
      asset.selected = isSelected && hmbImageAssetCanSelect(asset);
      asset.selection_order = asset.selected ? localById.get(key) : 0;
      return;
    }
    if (
      isSelected
      && asset.selected
      && baseById.get(key) !== localById.get(key)
    ) {
      asset.selection_order = localById.get(key);
    }
  });
  compactSelectionOrder(authoritative.assets);
  // Shot membership is node-local UI intent just like the master selection.
  // Preserve it across a delayed catalog echo, then filter it against the
  // authoritative master assets during normalization.
  authoritative.shot_routing = local.shot_routing;
  authoritative.shot_hierarchy = local.shot_hierarchy;
  return normalizeState(authoritative);
}

function hmbMergeImageAssetActiveShot(authoritative, local) {
  const routing = authoritative.shot_routing;
  const desired = local.shot_routing;
  if (
    routing.publisher_instance_uuid !== desired.publisher_instance_uuid
    || routing.channel_uuid !== desired.channel_uuid
    || routing.active_shot_uuid === desired.active_shot_uuid
    || !routing.shots.some(shot => shot.shot_uuid === desired.active_shot_uuid)
  ) return authoritative;
  return markCanonicalImageAssetState({
    ...authoritative,
    shot_routing: { ...routing, active_shot_uuid: desired.active_shot_uuid },
  });
}

export function hmbImageAssetCanSelect(asset) {
  return Boolean(
    asset
    && (
      clean(asset.source_kind).toLowerCase() === "user"
      || Boolean(asset.registered)
    )
  );
}

export function hmbMoveSelectedAsset(state, sourceKey, targetKey) {
  if (!state || !Array.isArray(state.assets)) return false;
  const ordered = selectedAssets(state);
  const from = ordered.findIndex((asset) => asset.asset_library_id === clean(sourceKey));
  const to = ordered.findIndex((asset) => asset.asset_library_id === clean(targetKey));
  if (from < 0 || to < 0 || from === to) return false;
  const [moved] = ordered.splice(from, 1);
  ordered.splice(to, 0, moved);
  ordered.forEach((asset, index) => {
    asset.selection_order = index + 1;
  });
  return true;
}

function hmbNormalizeImageAssetRevision(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.min(MAX_IMAGE_ASSET_REVISION, Math.floor(parsed)));
}

function hmbRememberImageAssetRevisionState(container, state, local = false) {
  if (!container || !state) return;
  const scanRevision = hmbNormalizeImageAssetRevision(state.scan_revision);
  const uiEditRevision = hmbNormalizeImageAssetRevision(
    state[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
  );
  container.__hmbImageAssetCurrentScanRevision = scanRevision;
  container.__hmbImageAssetCurrentUiEditRevision = uiEditRevision;
  if (local) {
    container.__hmbImageAssetLatestLocalUiEditRevision = Math.max(
      hmbNormalizeImageAssetRevision(
        container.__hmbImageAssetLatestLocalUiEditRevision,
      ),
      uiEditRevision,
    );
  }
}

function hmbNextImageAssetUiEditRevision(container, state) {
  return Math.min(
    MAX_IMAGE_ASSET_REVISION,
    Math.max(
      hmbNormalizeImageAssetRevision(state?.[IMAGE_ASSET_UI_EDIT_REVISION_KEY]),
      hmbNormalizeImageAssetRevision(
        container?.__hmbImageAssetLatestLocalUiEditRevision,
      ),
    ) + 1,
  );
}

function hmbImageAssetAuthorityClock(state) {
  if (state?.schema !== "hmb-image-asset-library-state") return null;
  return {
    lease: hmbImageAssetWidgetLease(state),
    runtime: imageAssetThumbnailRuntimeId(state),
    channel: clean(state.shot_routing?.channel_uuid),
    scan: hmbNormalizeImageAssetRevision(state.scan_revision),
    edit: hmbNormalizeImageAssetRevision(state[IMAGE_ASSET_UI_EDIT_REVISION_KEY]),
  };
}

function hmbImageAssetHeldAuthorityIsNewer(container, incomingState) {
  const deferred = container.__hmbImageAssetDeferredAuthorityClock;
  const pending = container.__hmbImageAssetPendingAuthoritativeProps?.state;
  if (!deferred && !pending) return false;
  const incoming = hmbImageAssetAuthorityClock(incomingState);
  if (!incoming) return false;
  // A scan or edit may arrive while the visible form or optimistic selection
  // still uses its previous view. Keep the newest received clock for its owner.
  const supersedes = (clock) => clock && clock.lease === incoming.lease
    && clock.runtime === incoming.runtime && clock.channel === incoming.channel
    && (clock.scan > incoming.scan || (clock.scan === incoming.scan && clock.edit > incoming.edit));
  return Boolean(supersedes(deferred) || supersedes(hmbImageAssetAuthorityClock(pending)));
}

function hmbImageAssetRevisionDisposition(container, incomingState) {
  if (!container || !incomingState) return "unknown";
  if (hmbImageAssetHeldAuthorityIsNewer(container, incomingState)) return "stale";
  const hasCurrentScan = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbImageAssetCurrentScanRevision",
  );
  const incomingScan = hmbNormalizeImageAssetRevision(incomingState.scan_revision);
  const currentScan = hmbNormalizeImageAssetRevision(
    container.__hmbImageAssetCurrentScanRevision,
  );
  if (hasCurrentScan && incomingScan > currentScan) return "authoritative";
  if (hasCurrentScan && incomingScan < currentScan) return "stale";

  const hasCurrentUi = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbImageAssetCurrentUiEditRevision",
  );
  const hasLatestLocalUi = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbImageAssetLatestLocalUiEditRevision",
  );
  if (!hasCurrentUi && !hasLatestLocalUi) return "unknown";
  const latestUi = Math.max(
    hmbNormalizeImageAssetRevision(container.__hmbImageAssetCurrentUiEditRevision),
    hmbNormalizeImageAssetRevision(container.__hmbImageAssetLatestLocalUiEditRevision),
  );
  const incomingUi = hmbNormalizeImageAssetRevision(
    incomingState[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
  );
  if (incomingUi < latestUi) return "stale";
  if (incomingUi > latestUi) return "authoritative";
  return "current";
}

function hmbForgetImageAssetStateEcho(container, publicationToken = null) {
  if (!container) return false;
  const prior = Array.isArray(container.__hmbImageAssetPendingStateEchoes)
    ? container.__hmbImageAssetPendingStateEchoes
    : [];
  const next = publicationToken == null
    ? []
    : prior.filter((item) => item?.publicationToken !== publicationToken);
  if (next.length) container.__hmbImageAssetPendingStateEchoes = next;
  else delete container.__hmbImageAssetPendingStateEchoes;
  if (!next.length && container.__hmbImageAssetStateEchoTimer != null) {
    try { clearTimeout(container.__hmbImageAssetStateEchoTimer); } catch (_error) {}
    delete container.__hmbImageAssetStateEchoTimer;
  }
  return next.length !== prior.length;
}

function hmbRememberImageAssetStateEcho(container, value, publicationToken, compact = false) {
  if (!container || typeof value !== "string") return false;
  const prior = Array.isArray(container.__hmbImageAssetPendingStateEchoes)
    ? container.__hmbImageAssetPendingStateEchoes
    : [];
  container.__hmbImageAssetPendingStateEchoes = [
    ...prior.filter((item) => item?.value !== value),
    { value, publicationToken, compact },
  ].slice(-16);
  if (container.__hmbImageAssetStateEchoTimer != null) {
    try { clearTimeout(container.__hmbImageAssetStateEchoTimer); } catch (_error) {}
  }
  if (typeof setTimeout === "function") {
    container.__hmbImageAssetStateEchoTimer = setTimeout(() => {
      hmbForgetImageAssetStateEcho(container);
    }, IMAGE_ASSET_ECHO_EXPIRY_MS);
  }
  return true;
}

function imageAssetCompactEditEcho(container, value, request = parseValue(value)) {
  if (request?.schema !== IMAGE_ASSET_EDIT_SCHEMA) return null;
  // The host can optimistically echo onChange's request before Python expands
  // it into a canonical state. This command has no assets/projects and must
  // never replace the retained catalog or advance its authority clocks.
  const wire = typeof value === "string" ? value : JSON.stringify(request);
  const known = container?.__hmbImageAssetPendingStateEchoes?.some?.(
    (entry) => entry?.compact && entry.value === wire,
  );
  return {
    current: Boolean(known && hmbImageAssetRevisionDisposition(container, request) !== "stale"),
  };
}

function imageAssetHasWorkspaceCommand(state) {
  return Boolean(state?.image_bash_workspace_edit?.operation_id || state?.image_bash_workspace_request?.request_id);
}

function imageAssetWorkspaceScopeCurrent(container, hold) {
  const state = container?.__hmbImageAssetLatestState;
  const root = container?.closest?.(".react-flow__node");
  return Boolean(hold
    && container.isConnected !== false && container.__hmbImageAssetMountToken === hold.mount
    && root === hold.root && root?.parentNode === hold.parent
    && clean(root?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName) === hold.nodeName
    && hmbImageAssetWidgetLease(state) === hold.lease && imageAssetThumbnailRuntimeId(state) === hold.runtime);
}

function imageAssetWorkspaceHoldOwned(container, hold) {
  return container?.__hmbImageAssetWorkspaceAuthorityUnknown === hold && imageAssetWorkspaceScopeCurrent(container, hold);
}

function imageAssetRecheckUnknownWorkspace(container, state) {
  const hold = container?.__hmbImageAssetWorkspaceAuthorityUnknown;
  if (!hold) return false;
  if (!imageAssetWorkspaceHoldOwned(container, hold)) {
    hmbShowImageAssetTransportError(container, new Error("이미지 라이브러리 연결이 변경되었습니다. 현재 작업을 다시 확인하세요."), state);
    return true;
  }
  if (hold.read) return true;
  hmbShowImageAssetTransportError(container, new Error(imageAssetLanguage(state) === "en"
    ? "Checking the last change. After confirmation, click Copy or Remove again."
    : "이전 변경을 확인 중입니다. 확인 후 원하는 복제·삭제를 다시 눌러 주세요."), state);
  hold.read = hmbWaitForImageAssetAuthority(container, state, {fresh:true,ownerScope:hold});
  hold.read.then(() => {
    if (!imageAssetWorkspaceHoldOwned(container, hold)) return;
    const current = container.__hmbImageAssetLatestState;
    const bridge = imageAssetBridgeForNode(container, hold.runtime);
    if (!imageAssetAuthorityMatches(container, current, bridge?.authoritySnapshot)) {
      hold.read = null;
      hmbShowImageAssetTransportError(container, new Error("최신 작업 정보를 확인하지 못했습니다. 다시 확인하세요."), current);
      return;
    }
    delete container.__hmbImageAssetWorkspaceAuthorityUnknown;
    hmbShowImageAssetTransportError(container, new Error(imageAssetLanguage(current) === "en"
      ? "The latest state is confirmed. Click Copy or Remove again."
      : "최신 작업 정보를 확인했습니다. 원하는 복제·삭제를 다시 눌러 주세요."), current);
  }, error => {
    if (!imageAssetWorkspaceHoldOwned(container, hold)) return;
    hold.read = null; hmbShowImageAssetTransportError(container, error, container.__hmbImageAssetLatestState);
  });
  return true;
}

export function hmbConsumeImageAssetStateEcho(container, nextProps = {}) {
  if (!container) return false;
  const retainedIncomingState = container.__hmbImageAssetIncomingState;
  delete container.__hmbImageAssetIncomingState;
  const commandEcho = isCanonicalImageAssetState(retainedIncomingState)
    ? null : imageAssetCompactEditEcho(container, nextProps?.value);
  if (commandEcho) {
    container.__hmbImageAssetLastConsumedEchoWasStale = !commandEcho.current;
    // Keep the pending entry: the later full canonical response is the actual
    // acknowledgement, and must still be matched against this publication.
    return true;
  }
  container.__hmbImageAssetLastConsumedEchoWasStale = false;
  delete container.__hmbImageAssetIncomingSerialized;
  let incomingState = null;
  try {
    incomingState = isCanonicalImageAssetState(retainedIncomingState)
      ? retainedIncomingState
      : normalizeState(nextProps?.value);
  } catch (_error) {
    return false;
  }
  const disposition = hmbImageAssetRevisionDisposition(container, incomingState);
  if (disposition === "stale") {
    container.__hmbImageAssetLastConsumedEchoWasStale = true;
    return true;
  }
  if (disposition === "authoritative") {
    hmbForgetImageAssetStateEcho(container);
    return false;
  }
  const pending = container?.__hmbImageAssetPendingStateEchoes;
  if (!Array.isArray(pending) || !pending.length) {
    return false;
  }
  if (pending.some((item) => item?.compact)) {
    const compact = hmbBuildImageAssetCompactEdit(
      incomingState, imageAssetEditCatalogIdentity(incomingState),
    );
    const incomingCompact = compact ? JSON.stringify(compact) : "";
    const match = pending.find((item) => item?.compact && item.value === incomingCompact);
    if (match) {
      hmbForgetImageAssetStateEcho(container, match.publicationToken);
      return true;
    }
  }
  let incoming = "";
  try {
    incoming = JSON.stringify(incomingState);
    // applyProps reuses this exact canonical serialization when the value is
    // not an echo, avoiding a second full-catalog JSON walk.
    container.__hmbImageAssetIncomingSerialized = incoming;
  } catch (_error) {
    return false;
  }
  const match = pending.find((item) => item?.value === incoming);
  if (!match) return false;
  delete container.__hmbImageAssetIncomingSerialized;
  hmbForgetImageAssetStateEcho(container, match.publicationToken);
  return true;
}

function imageAssetEditCatalogIdentity(state) {
  return {
    catalog_root: clean(state?.catalog_root), project_root: clean(state?.project_root),
    project_uid: clean(state?.project_uid), project_cache_uid: clean(state?.project_cache_uid),
    manifest_signature: clean(state?.manifest_signature), folder_signature: clean(state?.folder_signature),
    scan_revision: hmbNormalizeImageAssetRevision(state?.scan_revision),
  };
}

export function hmbBuildImageAssetCompactEdit(state, acceptedIdentity) {
  if (state?.edit_transport_schema !== IMAGE_ASSET_EDIT_SCHEMA || !acceptedIdentity) return null;
  const identity = imageAssetEditCatalogIdentity(state);
  if (Object.keys(identity).some((field) => identity[field] !== acceptedIdentity[field])) return null;
  const edits = {};
  for (const field of [
    "root_edit_enabled", "selected_folder_path", "expanded_folders", "selected_main_type",
    "selected_sub_type", "selected_source_view", "my_upload_only", "search", "language", "asset_view_mode",
    "refresh_revision", "thumbnail_request", "asset_registration_request",
    "asset_cleanup_request", "disconnect_import_uid", "shot_routing", "shot_hierarchy", "shot_hierarchy_request",
    "image_bash_workspace", "image_bash_active", "image_bash_workspace_request", "image_bash_workspace_edit",
  ]) edits[field] = state[field];
  if (state.refresh_folder) edits.refresh_folder = state.refresh_folder;
  if (state.site_settings_request?.request_id) edits.site_settings_request = state.site_settings_request;
  return {
    schema: IMAGE_ASSET_EDIT_SCHEMA, version: 1,
    ...(hmbImageAssetWidgetLease(state) ? {widget_runtime_lease:hmbImageAssetWidgetLease(state)} : {}),
    catalog_identity: identity, scan_revision: identity.scan_revision,
    [IMAGE_ASSET_UI_EDIT_REVISION_KEY]: state[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
    thumbnail_revision: hmbNormalizeImageAssetRevision(state?.thumbnail_revision),
    selected_source_uids: selectedAssets(state).map((asset) => asset.source_uid), edits,
  };
}

export function hmbPublishImageAssetState(
  container,
  props,
  state,
  onFailure = null,
  options = {},
) {
  // Explicit commands and non-batched transports are ordering boundaries. A
  // visible optimistic Shot edit must become host authority before the command
  // publishes its following state. The coordinator marks its own callback as
  // running, preventing recursive flush when that callback reaches here.
  if (
    container?.__hmbImageAssetSelectionCommitPending
    && !container.__hmbImageAssetSelectionCommitRunning
  ) {
    hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
  }
  hmbClearImageAssetTransportRetry(container);
  const normalized = isCanonicalImageAssetState(state) ? state : normalizeState(state);
  const lease = hmbImageAssetWidgetLease(normalized);
  const bridge = imageAssetBridgeForNode(container, imageAssetThumbnailRuntimeId(normalized));
  const boundScope=bridge?.authoritySnapshot?.canonical_scope;
  const nodeName=clean(container?.closest?.(".react-flow__node")?.getAttribute?.("data-id")||container?.__hmbImageAssetNativeNodeName);
  if (lease && (container?.__hmbImageAssetLeaseTransitionPending || container?.__hmbImageAssetRetiredWidgetLeases?.has(lease) || bridge?.authorityProtocol!=="hmb-imageasset-authority-scope-v2" || bridge?.widget_runtime_lease !== lease
    || !boundScope || boundScope.widget_runtime_lease!==lease || clean(bridge.authoritySnapshot.canonical_node_name)!==nodeName
    || boundScope.publisher_instance_uuid!==clean(normalized.shot_routing?.publisher_instance_uuid) || boundScope.channel_uuid!==clean(normalized.shot_routing?.channel_uuid))) {
    const error = new Error("이미지 라이브러리 연결을 확인하고 다시 시도하세요.");
    bridge?.queryWidgetLease?.().catch?.(() => {});
    if (typeof onFailure === "function") onFailure(error, normalized);
    else hmbShowImageAssetTransportError(container, error, normalized);
    return normalized;
  }
  const revisionBaseline = {
    currentScanRevision: container?.__hmbImageAssetCurrentScanRevision,
    currentUiEditRevision: container?.__hmbImageAssetCurrentUiEditRevision,
    latestLocalUiEditRevision: container?.__hmbImageAssetLatestLocalUiEditRevision,
  };
  const preserveUiEditRevision = options?.preserveUiEditRevision === true;
  const nextUiEditRevision = preserveUiEditRevision
    ? Math.max(
        hmbNormalizeImageAssetRevision(normalized[IMAGE_ASSET_UI_EDIT_REVISION_KEY]),
        hmbNormalizeImageAssetRevision(container?.__hmbImageAssetCurrentUiEditRevision),
        hmbNormalizeImageAssetRevision(container?.__hmbImageAssetLatestLocalUiEditRevision),
      )
    : hmbNextImageAssetUiEditRevision(container, normalized);
  normalized[IMAGE_ASSET_UI_EDIT_REVISION_KEY] = nextUiEditRevision;
  hmbRememberImageAssetRevisionState(container, normalized, !preserveUiEditRevision);
  const compactEdit = hmbBuildImageAssetCompactEdit(
    normalized, container?.__hmbImageAssetAcceptedEditCatalogIdentity,
  );
  const value = JSON.stringify(compactEdit || normalized);
  const workspaceCommand = imageAssetHasWorkspaceCommand(normalized)
    ? {workspace:imageAssetScopeKey(hmbNormalizeImageBashWorkspace(normalized.image_bash_workspace))} : null;
  if (container) {
    // Cache only the exact canonical snapshot that is about to become host
    // authority. Live state remains mutable; callers may reuse this string only
    // while no optimistic commit is pending and both revision clocks still
    // match, which makes the cache an immutable publication snapshot rather
    // than an object-identity shortcut.
    container.__hmbImageAssetCanonicalSerialization = {
      state: normalized,
      scanRevision: hmbNormalizeImageAssetRevision(normalized.scan_revision),
      uiEditRevision: hmbNormalizeImageAssetRevision(
        normalized[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
      ),
      value: compactEdit ? "" : value,
    };
  }
  const publicationToken = ++imageAssetPublicationSequence;
  if (container) {
    container.__hmbImageAssetPublicationOwner = publicationToken;
    if(lease){
    bridge?.retireAuthorityRead?.(undefined, "local_edit");
    container.__hmbImageAssetSemanticGeneration=(Number(container.__hmbImageAssetSemanticGeneration)||0)+1;
    if(!(container.__hmbImageAssetPendingPublications instanceof Map))container.__hmbImageAssetPendingPublications=new Map();
    const publicationRoot = container.closest?.(".react-flow__node");
    const pending={wire:value,lease,runtime:imageAssetThumbnailRuntimeId(normalized),ui:nextUiEditRevision,projectRoot:clean(normalized.project_root).replaceAll("\\","/"),workspace:normalized.image_bash_workspace_edit?.operation_id?imageAssetScopeKey(hmbNormalizeImageBashWorkspace(normalized.image_bash_workspace)):null,timer:null,
      onCanonical:options?.onCanonical,onUncertain:options?.onUncertain,
      mount:container.__hmbImageAssetMountToken,root:publicationRoot,parent:publicationRoot?.parentNode,nodeName:clean(publicationRoot?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName)};
    pending.timer=setTimeout(()=>{
      if(container.__hmbImageAssetPendingPublications?.get(publicationToken)!==pending)return;
      container.__hmbImageAssetPendingPublications.delete(publicationToken);
      if (workspaceCommand && hmbImageAssetWidgetLease(container.__hmbImageAssetLatestState) === lease
        && imageAssetThumbnailRuntimeId(container.__hmbImageAssetLatestState) === pending.runtime) {
        const prior = container.__hmbImageAssetWorkspaceAuthorityUnknown;
        if (!prior || pending.ui >= prior.ui) container.__hmbImageAssetWorkspaceAuthorityUnknown = {
          lease, runtime:pending.runtime, ui:pending.ui, workspace:workspaceCommand.workspace,
          mount:pending.mount, root:pending.root, parent:pending.parent, nodeName:pending.nodeName, read:null,
        };
      }
      Promise.resolve().then(()=>container.__hmbImageAssetAuthorityWait?.wake?.());
      const error=new Error("변경 완료 응답을 확인하지 못했습니다. 연결 확인 후 현재 작업을 확인하세요.");
      pending.onUncertain?.(error);
      hmbShowImageAssetTransportError(container,error,normalized);
    },10000);
    container.__hmbImageAssetPendingPublications.set(publicationToken,pending);
    }
  }
  const settlePublication=()=>{const pending=container?.__hmbImageAssetPendingPublications?.get(publicationToken);clearTimeout(pending?.timer);container?.__hmbImageAssetPendingPublications?.delete(publicationToken);Promise.resolve().then(()=>container?.__hmbImageAssetAuthorityWait?.wake?.());};
  if (options?.suppressMatchingEcho === true) {
    hmbRememberImageAssetStateEcho(container, value, publicationToken, Boolean(compactEdit));
  }
  let attemptCount = 0;
  const maxRetries = typeof onFailure === "function" ? 0 : 1;
  const scheduleRetry = () => {
    if (
      !container
      || container.__hmbImageAssetPublicationOwner !== publicationToken
      || attemptCount > maxRetries
      || typeof setTimeout !== "function"
    ) {
      return false;
    }
    const timer = setTimeout(() => {
      if (container.__hmbImageAssetTransportRetryTimer !== timer) return;
      container.__hmbImageAssetTransportRetryTimer = null;
      if (container.__hmbImageAssetPublicationOwner !== publicationToken) return;
      attemptPublish();
    }, IMAGE_ASSET_TRANSPORT_RETRY_MS);
    container.__hmbImageAssetTransportRetryTimer = timer;
    return true;
  };
  const fail = (error) => {
    if (!container || container.__hmbImageAssetPublicationOwner !== publicationToken) {
      settlePublication();
      return false;
    }
    hmbForgetImageAssetStateEcho(container, publicationToken);
    container.__hmbImageAssetLastPublishError = {
      message: String(error?.message || error || "Image asset state publication failed"),
      publicationToken,
      at: Date.now(),
    };
    try { console?.error?.("[HMBImageAssetLibrary] state publication failed", error); } catch (_e) {}
    if (typeof onFailure === "function") {
      settlePublication();
      if (workspaceCommand) {
        // The owned structural request did not become canonical authority.
        // Roll back its revision clocks with the caller's workspace rollback.
        container.__hmbImageAssetCurrentScanRevision = revisionBaseline.currentScanRevision;
        container.__hmbImageAssetCurrentUiEditRevision = revisionBaseline.currentUiEditRevision;
        container.__hmbImageAssetLatestLocalUiEditRevision = revisionBaseline.latestLocalUiEditRevision;
        delete container.__hmbImageAssetCanonicalSerialization;
      }
      try { onFailure(error, normalized); } catch (_error) {}
    } else {
      // Generic semantic actions have already updated their local retained
      // state. Retry the exact canonical payload once on the next task so a
      // transient host transport failure cannot leave backend/output state old.
      const retryScheduled = scheduleRetry();
      if (!retryScheduled) {
        settlePublication();
        // The failed revision never became host authority. Restore the
        // pre-publication watermark so a canonical backend echo can recover
        // the optimistic generic control rather than being rejected as stale.
        normalized[IMAGE_ASSET_UI_EDIT_REVISION_KEY] = hmbNormalizeImageAssetRevision(
          revisionBaseline.currentUiEditRevision
            ?? normalized[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
        );
        container.__hmbImageAssetCurrentScanRevision =
          revisionBaseline.currentScanRevision;
        container.__hmbImageAssetCurrentUiEditRevision =
          revisionBaseline.currentUiEditRevision;
        container.__hmbImageAssetLatestLocalUiEditRevision =
          revisionBaseline.latestLocalUiEditRevision;
      }
    }
    hmbShowImageAssetTransportError(container, error, normalized);
    return false;
  };
  const succeed = () => {
    if (container?.__hmbImageAssetPublicationOwner === publicationToken) {
      delete container.__hmbImageAssetLastPublishError;
      hmbClearImageAssetTransportError(container);
      try { options?.onSuccess?.(normalized); } catch (_error) {}
    }
    return true;
  };
  const attemptPublish = () => {
    if (!container || container.__hmbImageAssetPublicationOwner !== publicationToken) {
      return false;
    }
    attemptCount += 1;
    if (!props || typeof props.onChange !== "function") { settlePublication(); return succeed(); }
    try {
      const result = props.onChange(value);
      if (result && typeof result.then === "function") {
        Promise.resolve(result).then(succeed, fail);
      } else {
        succeed();
      }
    } catch (error) {
      fail(error);
    }
    return true;
  };
  attemptPublish();
  return normalized;
}

function hmbClearImageAssetTransportRetry(container) {
  if (!container) return false;
  const timer = container.__hmbImageAssetTransportRetryTimer;
  const hadTimer = timer !== null && timer !== undefined;
  try { if (hadTimer) clearTimeout(timer); } catch (_error) {}
  try { container.__hmbImageAssetTransportRetryTimer = null; } catch (_error) {}
  return hadTimer;
}

export function hmbInvalidateImageAssetPublication(container) {
  hmbClearImageAssetTransportRetry(container);
  const publicationToken = ++imageAssetPublicationSequence;
  if (container) container.__hmbImageAssetPublicationOwner = publicationToken;
  return publicationToken;
}

function emit(props, state, container = null, onFailure = null, options = {}) {
  return hmbPublishImageAssetState(container, props, state, onFailure, options);
}

function hmbCachedImageAssetSerialization(container, state) {
  const cached = container?.__hmbImageAssetCanonicalSerialization;
  if (
    !cached
    || cached.state !== state
    || container.__hmbImageAssetSelectionCommitPending
    || typeof container.__hmbImageAssetSearchDraft === "string"
    || clean(state?.thumbnail_request?.request_id)
    || Boolean(state?.thumbnail_busy)
    || hmbNormalizeImageAssetRevision(state?.scan_revision) !== cached.scanRevision
    || hmbNormalizeImageAssetRevision(state?.[IMAGE_ASSET_UI_EDIT_REVISION_KEY])
      !== cached.uiEditRevision
  ) return "";
  return typeof cached.value === "string" ? cached.value : "";
}

export function hmbDeferImageAssetPropsDuringRegistration(container, nextProps = {}) {
  if (!container?.__hmbImageAssetRegistrationDraft) return false;
  const state = parseValue(nextProps?.value);
  if (hmbImageAssetHeldAuthorityIsNewer(container, state)) return true;
  container.__hmbImageAssetDeferredAuthorityClock = hmbImageAssetAuthorityClock(state);
  // The current callback record is mutated on later host updates. Keep the
  // deferred registration snapshot paired with the callback it arrived with.
  container.__hmbImageAssetDeferredProps = { ...nextProps };
  return true;
}

export function hmbTakeDeferredImageAssetProps(container) {
  if (!container) return null;
  const deferred = container.__hmbImageAssetDeferredProps || null;
  delete container.__hmbImageAssetDeferredProps;
  delete container.__hmbImageAssetDeferredAuthorityClock;
  return deferred;
}

export function hmbUpdateImageAssetPropsReference(current, next, preserveValue = false) {
  const target = current && typeof current === "object" ? current : {};
  const authoritativeValue = target.value;
  const replacement = next && typeof next === "object"
    ? (next === target ? { ...next } : next)
    : {};
  Object.keys(target).forEach((key) => { delete target[key]; });
  Object.assign(target, replacement);
  if (preserveValue) target.value = authoritativeValue;
  return target;
}

function imageAssetProjectPathKey(value) {
  const path = clean(value).replaceAll("\\", "/");
  // Display comparison only: retain drive/absolute roots while ignoring a
  // trailing directory separator. Never rewrite backend project authority.
  return (/^(?:[a-z]:)?\/+$/i.test(path) ? path : path.replace(/\/+$/, "")).toLowerCase();
}

function imageAssetProjectFolderName(value) {
  const parts = clean(value).replaceAll("\\", "/").split("/").filter(Boolean);
  if (parts.at(-1)?.toLowerCase() === "ai_ct_image") parts.pop();
  return parts.at(-1) || "";
}

function projectOptions(state) {
  const options = [`<option value="">${escapeHtml(imageAssetText(state, "select_project"))}</option>`];
  const selectedPath = clean(state.project_root).replaceAll("\\", "/");
  const selectedKey = imageAssetProjectPathKey(selectedPath);
  let hasSelected = false;
  state.projects.forEach((project) => {
    const selected = !hasSelected && imageAssetProjectPathKey(project.path) === selectedKey;
    if (selected) hasSelected = true;
    options.push(
      `<option value="${escapeHtml(project.path)}" ${selected ? "selected" : ""}>${escapeHtml(project.name)}</option>`,
    );
  });
  if (selectedPath && !hasSelected) {
    // A partial catalog may omit the current path during a scan. Render its
    // existing selection without adding a project record or fabricating UID.
    const label = hmbImageAssetProjectDisplayName(state)
      || imageAssetProjectFolderName(selectedPath) || selectedPath;
    options.push(`<option value="${escapeHtml(selectedPath)}" selected disabled data-project-selection-display>${escapeHtml(label)}</option>`);
  }
  return options.join("");
}

export function hmbImageAssetProjectDisplayName(state) {
  const resolvedName = clean(state?.project_display_name) || clean(state?.project_id);
  if (resolvedName) return resolvedName;
  const selectedPath = imageAssetProjectPathKey(state?.project_root);
  if (!selectedPath) return "";
  const project = (Array.isArray(state?.projects) ? state.projects : []).find((item) => (
    imageAssetProjectPathKey(item?.path) === selectedPath
  ));
  // A selected catalog entry already supplies its display name while the scan
  // resolves media authority. Keep that name out of state: UID/cache/manifest
  // ownership must still come only from the backend's completed snapshot.
  return project ? clean(project.name) || clean(project.project_id) : "";
}

const imageAssetFolderCollator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function buildFolderTree(state, sortFolders = true) {
  const folderCounts = state.catalog_folder_counts ?? state.catalog_page?.folder_counts;
  const root = {
    key: ROOT_FOLDER_KEY,
    path: "",
    label: hmbImageAssetProjectDisplayName(state) || imageAssetText(state, "select_project"),
    children: [],
    assetCount: 0,
  };
  const byPath = new Map([["", root]]);
  state.folders.filter((folderPath) => !isUserImportFolder(folderPath)).forEach((folderPath) => {
    const parentPath = folderPath.includes("/")
      ? folderPath.slice(0, folderPath.lastIndexOf("/"))
      : "";
    const node = {
      key: folderPath,
      path: folderPath,
      label: folderPath.split("/").pop(),
      children: [],
      assetCount: 0,
    };
    byPath.set(folderPath, node);
    (byPath.get(parentPath) || root).children.push(node);
  });
  const directCounts = new Map();
  const knownCount = (path) => folderCounts?.[path]
    ?? (path === "" && state.catalog_page ? state.status?.project_asset_count : undefined);
  const isCount = (value) => Number.isSafeInteger(value) && value >= 0;
  const needsProjectCounts = Array.from(byPath.keys()).some((path) => !isCount(knownCount(path)));
  let importedCount = state.catalog_page ? Number(state.status?.user_asset_count) || 0 : 0;
  if (needsProjectCounts || !state.catalog_page) {
    for (const asset of state.assets) {
      if (!state.catalog_page && asset.source_kind === "user") importedCount += 1;
      if (!needsProjectCounts || asset.source_kind !== "project") continue;
      const relative = clean(asset.relative_path).replaceAll("\\", "/");
      const folder = relative.slice(0, Math.max(0, relative.lastIndexOf("/")));
      directCounts.set(folder, (directCounts.get(folder) || 0) + 1);
    }
  }
  const finalize = (node) => {
    if (sortFolders) node.children.sort((left, right) => imageAssetFolderCollator.compare(left.label, right.label));
    const children = node.children.reduce((total, child) => total + finalize(child), 0);
    const total = knownCount(node.path);
    node.assetCount = isCount(total) ? total : (directCounts.get(node.path) || 0) + children;
    return node.assetCount;
  };
  finalize(root);
  if (state.project_root) {
    const linkedFolders = root.children.filter((node) => node.path.startsWith("site:"));
    const defaultFolders = root.children.filter((node) => !node.path.startsWith("site:"));
    const linkedAssetCount = linkedFolders.reduce((total, node) => total + node.assetCount, 0);
    root.children = [
      ...linkedFolders,
      {key: DEFAULT_FOLDER_KEY, path: "", label: DEFAULT_FOLDER_LABEL, sourceView: "default",
        children: defaultFolders, assetCount: Math.max(0, root.assetCount - linkedAssetCount)},
    ];
  }
  if (importedCount > 0 || (state.catalog_page && state.assets.some((asset) => asset.source_kind === "user"))) {
    root.children.push({
      key: "$imports",
      path: "",
      label: imageAssetText(state, "import_in"),
      sourceView: "user",
      children: [],
      assetCount: importedCount,
    });
  }
  return root;
}

function hmbPatchImageAssetFolderCounts(container, state) {
  const counts = new Map();
  const collect = (node) => {
    counts.set(node.key, node.assetCount);
    node.children.forEach(collect);
  };
  collect(buildFolderTree(state, false));
  for (const badge of container.querySelectorAll(".tree [data-folder-key] > b")) {
    const count = counts.get(badge.parentElement.dataset.folderKey);
    if (count != null && badge.textContent !== String(count)) badge.textContent = String(count);
  }
}

function renderFolderNode(node, state, depth = 0) {
  const expanded = state.expanded_folders.includes(node.key);
  const sourceView = imageAssetSourceView(node.sourceView);
  const selected = state.selected_source_view === sourceView
    && state.selected_folder_path === node.path;
  const hasChildren = node.children.length > 0;
  const row = `
    <button class="tree-row ${node.key === ROOT_FOLDER_KEY ? "root" : ""} ${selected ? "active" : ""}"
      data-folder-path="${escapeHtml(node.path)}"
      data-folder-key="${escapeHtml(node.key)}"
      data-source-view="${sourceView}"
      data-has-children="${hasChildren ? "1" : "0"}"
      style="--tree-depth:${depth}">
      <i>${hasChildren ? (expanded ? "▾" : "▸") : "·"}</i>
      <span>${escapeHtml(imageFolderLabel(state, node.path, node.label))}</span><b>${node.assetCount}</b>
    </button>`;
  if (!hasChildren || !expanded) return row;
  return row + node.children.map((child) => renderFolderNode(child, state, depth + 1)).join("");
}

function folderAssets(state, search) {
  // A local search needs only one pass. Root browsing does not inspect paths.
  const matches = asset => !search || assetSearchText(asset).includes(search);
  if (state.my_upload_only) {
    return state.assets.filter(asset => asset.registration_revision && matches(asset));
  }
  if (state.selected_source_view === "user") {
    return state.assets.filter(asset => asset.source_kind === "user" && matches(asset));
  }
  const defaults = state.selected_source_view === "default";
  const folder = normalizeRelativeFolder(state.selected_folder_path).toLowerCase();
  const prefix = folder + "/";
  return state.assets.filter((asset) => {
    if (asset.source_kind !== "project") return false;
    if (defaults || folder) {
      const relative = clean(asset.relative_path).replaceAll("\\", "/").toLowerCase();
      if (defaults ? relative.startsWith("site:") : relative !== folder && !relative.startsWith(prefix)) return false;
    }
    return matches(asset);
  });
}

function hmbCatalogProjection(value) {
  if (!value || value.version !== 1 || !Array.isArray(value.asset_library_ids)
    || value.asset_library_ids.length > 80 || !Number.isSafeInteger(value.total) || value.total < 0
    || !Number.isSafeInteger(value.offset) || value.offset < 0 || !Number.isSafeInteger(value.limit)
    || value.limit < 1 || value.limit > 80) return null;
  return {...value, asset_library_ids: uniqueStrings(value.asset_library_ids)};
}

function hmbCatalogPage(value) {
  if (!Number.isSafeInteger(value?.sequence) || value.sequence < 1 || !clean(value.session_id)) return null;
  return hmbCatalogProjection(value);
}

function hmbImageAssetCatalogFingerprint(assets) {
  const fields=["asset_id","image_name","relative_path","image_main_type","image_sub_type","source_kind","asset_library_id","source_uid","registration_revision"];
  return JSON.stringify((Array.isArray(assets)?assets:[]).map(asset=>fields.map(key=>clean(asset?.[key]))));
}

function hmbCatalogPageContext(state) {
  return {runtime_instance_id:clean(state?.shot_routing?.publisher_instance_uuid),
    ...(hmbImageAssetWidgetLease(state) ? {widget_runtime_lease:hmbImageAssetWidgetLease(state)} : {}),
    project_uid:clean(state?.project_uid),project_cache_uid:clean(state?.project_cache_uid),
    manifest_signature:clean(state?.manifest_signature),folder_signature:clean(state?.folder_signature),
    scan_revision:hmbNormalizeImageAssetRevision(state?.scan_revision)};
}

function hmbCatalogPageContextKey(state) {return JSON.stringify(hmbCatalogPageContext(state));}

function hmbImageAssetBrowseCacheKey(requestKey, state) {
  return JSON.stringify([requestKey, state.catalog_page?.catalog_revision, state.catalog_page?.import_revision]);
}

function hmbImageAssetPageMatchesBrowse(state, request) {
  return String(state.search || "").slice(0, 256).trim() === request.query
    && imageAssetCatalogFolder(state) === request.folder
    && imageAssetCatalogView(state) === request.source_view;
}

function hmbImageAssetAcceptedFirstPage(page, request) {
  // A native compact snapshot already contains the root page. Treat it as a
  // ready page only with the backend's verified catalog and import cursor.
  return Boolean(page && request.offset === 0 && page.offset === 0
    && Number.isSafeInteger(page.catalog_revision) && Number.isSafeInteger(page.import_revision)
    && page.runtime_instance_id === request.runtime_instance_id
    && page.project_uid === request.project_uid && page.project_cache_uid === request.project_cache_uid
    && page.manifest_signature === request.manifest_signature && page.scan_revision === request.scan_revision
    && page.query === request.query && page.folder === request.folder && page.source_view === request.source_view);
}

function hmbImageAssetLocalPageProjection(value,current,container) {
  const control=container?.__hmbImageAssetPageControl;
  const projection = hmbCatalogProjection(value?.catalog_page);
  if (projection) {
    const knownCounts = current?.catalog_folder_counts ?? current?.catalog_page?.folder_counts;
    if (!value.catalog_folder_counts && !projection.folder_counts && knownCounts
        && hmbCatalogPageContextKey(value) === hmbCatalogPageContextKey(current)) {
      return {...value, catalog_folder_counts: knownCounts};
    }
    return value;
  }
  if(control && Array.isArray(value?.assets) && hmbImageAssetRevisionDisposition(container,value)!=="stale") {
    control.fullState=value;
    const fingerprint=hmbImageAssetCatalogFingerprint(value.assets);
    if(fingerprint!==control.fingerprint) {
      control.fingerprint=fingerprint;
      clearTimeout(control.timer);control.pending=null;control.key="";control.acceptedContext="";control.disabledContext="";
      control.pageCache?.clear();
      return value;
    }
  }
  const page=hmbCatalogPage(current?.catalog_page);
  if(!page || !Array.isArray(value?.assets) || hmbCatalogPageContextKey(value)!==hmbCatalogPageContextKey(current))return value;
  const wanted=new Set(page.asset_library_ids);
  const workspaceUids=imageBashSourceUids(value);
  return {...value,catalog_page:page,assets:value.assets.filter(asset=>asset.selected || workspaceUids.has(asset.source_uid) || wanted.has(asset.asset_library_id))};
}

export function hmbRequestImageAssetCatalogPage(container,state,offset=0) {
  const control=container?.__hmbImageAssetPageControl;
  const context=hmbCatalogPageContext(state),entry=imageAssetBridgeForNode(container,context.runtime_instance_id);
  if(!control || !imageAssetGridVisible(container, state) || control.disabledContext===hmbCatalogPageContextKey(state)
    || entry?.catalogPageVersion!==1 || !context.project_uid || !entry.dispatch)return false;
  const request={schema:"hmb-image-asset-thumbnail-bridge",version:1,operation:"catalog_page",phase:"request",...context,
    session_id:control.session,query:String(state.search||"").slice(0,256).trim(),folder:imageAssetCatalogFolder(state),
    source_view:imageAssetCatalogView(state),offset:Math.max(0,Number(offset)||0),limit:80};
  const key=JSON.stringify(request);
  if(control.key===key && control.pending)return true;
  const page=hmbCatalogPage(state.catalog_page);
  if(!control.pending && !page && hmbImageAssetAcceptedFirstPage(hmbCatalogProjection(state.catalog_page),request)) {
    control.rememberPage(key,{...state,assets:[...state.assets]});
    return false;
  }
  if(!control.pending && page && page.session_id===control.session && page.query===request.query && page.folder===request.folder
    && page.source_view===request.source_view && page.offset===request.offset && control.acceptedContext===hmbCatalogPageContextKey(state))return false;
  control.sequence+=1;request.sequence=control.sequence;request.request_id=`page-${control.session}-${control.sequence}`;
  control.key=key;control.pending=request;control.pendingContext=hmbCatalogPageContextKey(state);
  const cacheKey=hmbImageAssetBrowseCacheKey(key,state),cached=control.pageCache.get(cacheKey);
  if(cached){
    control.pageCache.delete(cacheKey);
    control.pageCache.set(cacheKey,cached);
    control.paintCached(cached,request);
  }
  clearTimeout(control.timer);
  const fallback = () => control.fallback(request);
  control.timer=setTimeout(fallback,15000);
  try{const result=entry.dispatch(request);if(result?.catch)result.catch(fallback);}
  catch(_error){fallback();return true;}
  return true;
}

function hmbInstallImageAssetCatalogPages(container,getState,accept,acceptFallback) {
  const control={session:`${Date.now().toString(36)}-${Math.random().toString(36).slice(2,10)}`,sequence:0,pending:null,key:"",runtime:"",timer:0,
    pageCache:new Map(),
    fingerprint:hmbImageAssetCatalogFingerprint(getState()?.assets),
    fullState:getState()?.catalog_page ? null : {...getState()}};
  control.rememberPage=(key,pageState)=>{
    const cacheKey=hmbImageAssetBrowseCacheKey(key,pageState);
    control.pageCache.delete(cacheKey);
    control.pageCache.set(cacheKey,pageState);
    while(control.pageCache.size>IMAGE_ASSET_BROWSE_CACHE_LIMIT)control.pageCache.delete(control.pageCache.keys().next().value);
  };
  control.paintCached=(cached,request)=>accept({...cached,
    catalog_page:{...cached.catalog_page,session_id:request.session_id,sequence:request.sequence}},true);
  container.__hmbImageAssetPageControl=control;
  const retire=request=>{
    if(container.__hmbImageAssetPageControl!==control || control.pending!==request)return false;
    clearTimeout(control.timer);control.pending=null;control.key="";
    return true;
  };
  control.fallback=request=>{
    if(!retire(request))return;
    const current=getState();
    if(!hmbImageAssetPageMatchesBrowse(current,request)
      || control.pendingContext!==hmbCatalogPageContextKey(current))return;
    control.disabledContext=control.pendingContext;
    if (!control.fullState || hmbCatalogPageContextKey(control.fullState) !== hmbCatalogPageContextKey(current)) return;
    acceptFallback(control.fullState);
  };
  const wake=()=>{
    const state=getState(),runtime=hmbCatalogPageContext(state).runtime_instance_id;
    if(runtime!==control.runtime){
      const old=imageAssetThumbnailBridgeRegistry()?.get(control.runtime);old?.pageConsumers?.delete(control.session);
      control.runtime=runtime;control.pending=null;control.key="";
      control.pageCache.clear();
    }
    if(!runtime)return;
    const registry=imageAssetThumbnailBridgeRegistry();const entry=registry?.get(runtime)||{};
    if(!(entry.pageConsumers instanceof Map))entry.pageConsumers=new Map();
    entry.pageConsumers.set(control.session,{consumer:receive,wake:onBridgeReady});registry?.set(runtime,entry);
    if(container.__hmbImageAssetSearchTimer!=null)return;
    hmbRequestImageAssetCatalogPage(container,state,container.__hmbImageAssetRenderOffset||0);
  };
  const onBridgeReady = () => {
    container.__hmbImageAssetAuthorityWait?.wake?.();
    container.__hmbImageAssetLeaseWake?.();
    wake();
  };
  const receive=result=>{
    const request=control.pending,state=getState();
    if(!request || result?.operation!=="catalog_page" || result.phase!=="result"
      || result.session_id!==control.session || result.request_id!==request.request_id || result.sequence!==request.sequence)return false;
    if(!hmbImageAssetPageMatchesBrowse(state,request) || control.pendingContext!==hmbCatalogPageContextKey(state)){
      retire(request);
      return false;
    }
    if(result.outcome!=="ready"){control.fallback(request);return false;}
    if(JSON.stringify(hmbCatalogPageContext(result.state))!==JSON.stringify(hmbCatalogPageContext(state)))return false;
    const page=hmbCatalogPage(result.state?.catalog_page);if(!page || page.session_id!==control.session || page.sequence!==request.sequence)return false;
    if(page.query!==request.query || page.folder!==request.folder || page.source_view!==request.source_view)return false;
    control.rememberPage(control.key,result.state);
    retire(request);control.acceptedContext=hmbCatalogPageContextKey(state);
    accept(result.state);return true;
  };
  return {wake,cleanup(){clearTimeout(control.timer);control.pending=null;const entry=imageAssetThumbnailBridgeRegistry()?.get(control.runtime);
    entry?.pageConsumers?.delete(control.session);delete container.__hmbImageAssetPageControl;}};
}

function isUserImportFolder(value) {
  const parts = normalizeRelativeFolder(value)
    .split("/")
    .filter(Boolean)
    .map((part) => part.toLowerCase().replace(/[^a-z0-9]+/g, ""));
  return Boolean(
    parts.length
    && (
      ["user", "userimports"].includes(parts[0])
      || (parts[0] === "custom" && ["user", "userimports"].includes(parts[1] || ""))
    )
  );
}

const imageAssetSearchWords = new WeakMap();

function assetSearchText(asset) {
  const {asset_id, image_name, relative_path, image_main_type, image_sub_type} = asset;
  const previous = imageAssetSearchWords.get(asset);
  if (previous && previous.asset_id === asset_id && previous.image_name === image_name && previous.relative_path === relative_path
    && previous.image_main_type === image_main_type && previous.image_sub_type === image_sub_type) return previous.text;
  const text = [asset_id, image_name, relative_path, image_main_type, image_sub_type]
    .map((value) => clean(value).toLowerCase()).join("\n");
  imageAssetSearchWords.set(asset, {asset_id, image_name, relative_path, image_main_type, image_sub_type, text});
  return text;
}

const IMAGE_ASSET_SCROLL_SELECTORS = [".tree", ".asset-scroll", ".shot-stack", ".tray-scroll", ".asset-passport"];
const IMAGE_ASSET_FOCUSABLE_SELECTOR = "input,select,textarea,button,[tabindex]";

function imageAssetViewKey(state) {
  return `${clean(state?.project_root).toLowerCase()}\n${normalizeRelativeFolder(state?.selected_folder_path).toLowerCase()}`;
}

function imageAssetFocusDescriptor(container) {
  const active = typeof document !== "undefined" ? document.activeElement : null;
  if (!active || !container?.contains?.(active)) return null;
  const directAttributes = [
    "data-search",
    "data-project-set",
    "data-asset-view-toggle",
    "data-project-reload",
    "data-project-select",
    "data-shot-add",
    "data-shot-tab",
    "data-registration-field",
    "data-registration-destination",
    "data-registration-folder-action",
    "data-registration-main",
    "data-registration-sub",
    "data-registration-submit",
    "data-refresh-review-cancel",
    "data-refresh-cleanup-confirm",
  ];
  for (const attribute of directAttributes) {
    if (!active.hasAttribute?.(attribute)) continue;
    const value = active.getAttribute(attribute) || "";
    const matches = [...container.querySelectorAll(`[${attribute}]`)]
      .filter((element) => (element.getAttribute(attribute) || "") === value);
    return {
      kind: "direct",
      attribute,
      value,
      index: Math.max(0, matches.indexOf(active)),
      start: Number.isFinite(Number(active.selectionStart)) ? Number(active.selectionStart) : null,
      end: Number.isFinite(Number(active.selectionEnd)) ? Number(active.selectionEnd) : null,
    };
  }
  const owner = active.closest?.("[data-asset-key],[data-selected-key],[data-registration-backdrop]");
  if (!owner) return null;
  const ownerAttribute = owner.hasAttribute("data-asset-key")
    ? "data-asset-key"
    : owner.hasAttribute("data-selected-key")
      ? "data-selected-key"
      : "data-registration-backdrop";
  const controls = [owner, ...owner.querySelectorAll(IMAGE_ASSET_FOCUSABLE_SELECTOR)];
  return {
    kind: "owned",
    ownerAttribute,
    ownerValue: owner.getAttribute(ownerAttribute) || "",
    index: Math.max(0, controls.indexOf(active)),
  };
}

function captureImageAssetUi(container, state, nextState = null) {
  if (!container?.querySelector) return null;
  const scroll = {};
  IMAGE_ASSET_SCROLL_SELECTORS.forEach((selector) => {
    const element = container.querySelector(selector);
    // An expanded paint keeps these scrollers in place. Reading their offsets
    // here forces layout for every catalog update even when nothing scrolled.
    if (nextState && element?.closest?.("[data-library-expanded]")) {
      if (selector === ".tree" || selector === ".asset-scroll" || selector === ".shot-stack") return;
      if (selector === ".tray-scroll" && !nextState.image_bash_active
        && element.getAttribute("data-shot-tray") === nextState.shot_routing?.active_shot_uuid) return;
    }
    if (element) scroll[selector] = {
      top: Number(element.scrollTop) || 0,
      left: Number(element.scrollLeft) || 0,
    };
  });
  return { viewKey: imageAssetViewKey(state), scroll, focus: imageAssetFocusDescriptor(container) };
}

function restoreImageAssetUi(container, state, memory) {
  if (!container?.querySelector || !memory) return;
  const sameView = memory.viewKey === imageAssetViewKey(state);
  IMAGE_ASSET_SCROLL_SELECTORS.forEach((selector) => {
    if (!sameView && selector !== ".tray-scroll") return;
    const element = container.querySelector(selector);
    const position = memory.scroll?.[selector];
    if (!element || !position) return;
    try {
      element.scrollTop = Number(position.top) || 0;
      element.scrollLeft = Number(position.left) || 0;
    } catch (_error) {}
  });
  const focus = memory.focus;
  if (!focus) return;
  let target = null;
  if (focus.kind === "direct") {
    const matches = [...container.querySelectorAll(`[${focus.attribute}]`)]
      .filter((element) => (element.getAttribute(focus.attribute) || "") === focus.value);
    target = matches[focus.index] || matches[0] || null;
  } else if (focus.kind === "owned") {
    const owners = [...container.querySelectorAll(`[${focus.ownerAttribute}]`)]
      .filter((element) => (element.getAttribute(focus.ownerAttribute) || "") === focus.ownerValue);
    const owner = owners[0] || null;
    const controls = owner ? [owner, ...owner.querySelectorAll(IMAGE_ASSET_FOCUSABLE_SELECTOR)] : [];
    target = controls[focus.index] || null;
  }
  if (!target || target.disabled || target.hidden) return;
  if (target.ownerDocument?.activeElement !== target) {
    try { target.focus({ preventScroll: true }); } catch (_error) { try { target.focus(); } catch (__error) {} }
  }
  if (
    Number.isFinite(focus.start)
    && Number.isFinite(focus.end)
    && typeof target.setSelectionRange === "function"
  ) {
    const maximum = String(target.value || "").length;
    try {
      target.setSelectionRange(
        Math.max(0, Math.min(maximum, focus.start)),
        Math.max(0, Math.min(maximum, focus.end)),
      );
    } catch (_error) {}
  }
}

const IMAGE_ASSET_DOM_KEY_ATTRIBUTES = [
  "data-asset-key",
  "data-selected-key",
  "data-compact-asset-key",
  "data-hmb-native-identity",
  "data-hmb-native-actions",
  "data-image-bash-instance",
  "data-image-bash-panel",
  "data-hmb-catalog-grid",
  "data-compact-shot-row",
  "data-shot-uuid",
  "data-folder-key",
  "data-registration-backdrop",
  "data-refresh-review-backdrop",
  "data-hier-member",
  "data-hier-unbound",
  "data-hier-children",
  "data-hier-cgt-task",
  "data-hier-cgt-scroll",
  "data-hier-selected-scroll",
  "id",
];

const IMAGE_ASSET_DOM_KEY_PRECEDENCE = new Map(IMAGE_ASSET_DOM_KEY_ATTRIBUTES.map((name, index) => [name, index]));

function imageAssetDomKey(node) {
  if (!node || node.nodeType !== 1) return "";
  const attributes = node.attributes;
  let priority = IMAGE_ASSET_DOM_KEY_ATTRIBUTES.length;
  let key = null;
  for (let index = 0, count = attributes.length; index < count; index += 1) {
    const attribute = attributes[index];
    const order = IMAGE_ASSET_DOM_KEY_PRECEDENCE.get(attribute.name);
    if (order === undefined || order >= priority) continue;
    key = attribute;
    priority = order;
    if (priority === 0) break;
  }
  return key ? `${node.tagName}:${key.name}:${key.value || ""}` : "";
}

function hmbSyncImageAssetAttributes(current, desired) {
  const currentAttributes = current.attributes;
  const desiredAttributes = desired.attributes;
  // Attribute collections are live. Remove backward so the next index still
  // refers to the same attribute without taking an array snapshot.
  for (let index = currentAttributes.length - 1; index >= 0; index -= 1) {
    const { name } = currentAttributes[index];
    if (desired.hasAttribute(name)) continue;
    if (
      name === "src"
      && current.matches?.("img[data-hmb-compact-src]")
      && desired.matches?.("img[data-hmb-compact-src]")
    ) continue;
    current.removeAttribute(name);
  }
  for (let index = 0, count = desiredAttributes.length; index < count; index += 1) {
    const { name, value } = desiredAttributes[index];
    if (current.getAttribute(name) !== value) current.setAttribute(name, value);
  }
  if ("disabled" in current && current.disabled !== desired.disabled) current.disabled = Boolean(desired.disabled);
  if ("checked" in current && current.checked !== desired.checked) current.checked = Boolean(desired.checked);
  if (
    "value" in current
    && current.tagName !== "SELECT"
    && !current.matches?.("[data-search],[data-hier-manual-name]")
    && current.value !== desired.value
  ) current.value = desired.value;
}

// Small retained-mode morph used by structural controls. It preserves the
// mounted root, scroll containers, focused controls, images, and keyed cards;
// unlike innerHTML replacement it cannot flash the entire widget.
export function hmbPatchImageAssetElement(current, desired) {
  if (!current || !desired || current.nodeType !== desired.nodeType) return false;
  if (current.nodeType === 3) {
    if (current.nodeValue !== desired.nodeValue) current.nodeValue = desired.nodeValue;
    return true;
  }
  if (current.nodeType !== 1 || current.tagName !== desired.tagName) return false;
  // The catalog patches its bounded page independently of the surrounding
  // widget. An empty slot in the widget template owns only the grid shell.
  if (current.hasAttribute?.("data-hmb-catalog-grid") && desired.hasAttribute?.("data-hmb-catalog-grid")
    && !desired.firstChild) return true;
  if (current.matches?.("[data-hmb-native-identity],[data-hmb-native-actions]")
    && desired.matches?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return true;
  if (current.matches?.("[data-hier-drag-handle]") && desired.matches?.("[data-hier-drag-handle]")) return true;
  const hierarchyPanel = "[data-hier-cgt],[data-hier-name-preview]";
  if (current.matches?.(hierarchyPanel) && desired.matches?.(hierarchyPanel) && !desired.firstChild) return true;
  // Catalog cards have no live form values. Compare the mounted card instead
  // of just its template so independent selection and thumbnail updates count.
  const catalogCard = desired.hasAttribute?.("data-asset-key");
  if (catalogCard && current.isEqualNode?.(desired)) return true;
  hmbSyncImageAssetAttributes(current, desired);
  if (catalogCard && current.isEqualNode?.(desired)) return true;

  hmbPatchImageAssetChildren(current, Array.from(desired.childNodes || []));
  // Option nodes are retained by position. Updating their values/selected
  // attributes (or removing an earlier option) can clear or move selection.
  // Apply the desired value only after the final option list is in place.
  if (current.tagName === "SELECT" && current.value !== desired.value) {
    current.value = desired.value;
  }
  return true;
}

function hmbPatchImageAssetChildren(current, desiredChildren) {
  const original = Array.from(current.childNodes || []);
  const keyed = new Map();
  const keyedOriginals = new Set();
  for (const child of original) {
    const key = imageAssetDomKey(child);
    if (!key) continue;
    keyed.set(key, child);
    keyedOriginals.add(child);
  }
  const desiredKeys = current.classList?.contains("asset-grid") ? desiredChildren.map(imageAssetDomKey) : null;
  if (desiredKeys) {
    const visibleKeys = new Set(desiredKeys);
    for (const [key, child] of keyed) {
      if (!visibleKeys.has(key)) child.remove?.();
    }
  }
  const retained = new Set();
  let cursor = current.firstChild || null;
  desiredChildren.forEach((desiredChild, index) => {
    let candidate = null;
    const key = desiredKeys ? desiredKeys[index] : imageAssetDomKey(desiredChild);
    if (key) candidate = keyed.get(key) || null;
    if (!candidate && cursor && !retained.has(cursor)) {
      const sameText = desiredChild.nodeType === 3 && cursor.nodeType === 3;
      const sameElement = desiredChild.nodeType === 1
        && cursor.nodeType === 1
        && desiredChild.tagName === cursor.tagName
        && !keyedOriginals.has(cursor);
      if (sameText || sameElement) candidate = cursor;
    }
    const reused = Boolean(candidate);
    if (!candidate) candidate = desiredChild.cloneNode?.(true) || null;
    if (!candidate) return;
    if (candidate !== cursor) current.insertBefore?.(candidate, cursor);
    if (reused) {
      hmbPatchImageAssetElement(candidate, desiredChild);
    }
    retained.add(candidate);
    cursor = candidate.nextSibling || null;
  });
  original.forEach((child) => {
    if (!retained.has(child) && child.parentNode === current) child.remove?.();
  });
}

export function hmbPatchImageAssetMarkup(container, markup) {
  const ownerDocument = container?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!container || !ownerDocument?.createElement) return false;
  const template = ownerDocument.createElement("template");
  template.innerHTML = String(markup || "");
  const desiredChildren = Array.from(template.content?.childNodes || []);
  const currentChildren = Array.from(container.childNodes || []);
  if (!container.querySelector?.(".hmb-image-assets")) {
    container.replaceChildren?.(...desiredChildren.map((node) => node.cloneNode(true)));
    return true;
  }
  desiredChildren.forEach((desired, index) => {
    const current = currentChildren[index] || null;
    if (current && hmbPatchImageAssetElement(current, desired)) return;
    const replacement = desired.cloneNode(true);
    if (current) current.replaceWith?.(replacement);
    else container.appendChild?.(replacement);
  });
  currentChildren.slice(desiredChildren.length).forEach((node) => node.remove?.());
  return true;
}

function collectReusableImageAssets(container) {
  const images = new Map();
  container?.querySelectorAll?.("img[src]").forEach((image) => {
    const source = image.getAttribute("src") || "";
    if (!source) return;
    images.set(image, {
      source,
      fallback: Boolean(image.closest?.(".asset-thumb,.selected-thumb,.passport-photo")?.classList?.contains("fallback")),
    });
  });
  return images;
}

function restoreReusableImageAssets(container, images) {
  if (!images?.size) return;
  const displacedBySource = new Map();
  for (const [image, previous] of images) {
    if (container.contains(image)) continue;
    const queue = displacedBySource.get(previous.source) || [];
    queue.push({ image, fallback: previous.fallback });
    displacedBySource.set(previous.source, queue);
  }
  container?.querySelectorAll?.("img[src]").forEach((placeholder) => {
    const source = placeholder.getAttribute("src") || "";
    const previous = images.get(placeholder);
    const reusable = previous?.source === source ? { image: placeholder, fallback: previous.fallback }
      : displacedBySource.get(source)?.shift();
    if (!reusable?.image) return;
    if (reusable.fallback) {
      placeholder.closest?.(".asset-thumb,.selected-thumb,.passport-photo")?.classList?.add("fallback");
    }
    if (reusable.image === placeholder) return;
    hmbSyncImageAssetAttributes(reusable.image, placeholder);
    placeholder.replaceWith(reusable.image);
  });
}

function imageSource(asset) {
  const thumbnailUrl = clean(asset.thumbnail_url);
  if (/^(data:image\/|https?:\/\/|blob:)/i.test(thumbnailUrl)) return thumbnailUrl;
  const path = clean(asset.path);
  if (!path) return "";
  if (/^(data:image\/|https?:\/\/|blob:)/i.test(path)) return path;
  // Browsers cannot safely load Windows or UNC files from a custom widget.
  // Project assets receive a backend-generated HTTP thumbnail_url instead.
  return "";
}

export function hmbImageAssetImageSource(asset) {
  return imageSource(asset || {});
}

function thumbnailImageMarkup(asset, state) {
  const source = imageSource(asset);
  const fallback = escapeHtml((asset.extension || ".img").replace(".", "").toUpperCase() || "IMG");
  return source
    ? `<img src="${escapeHtml(source)}" alt="" draggable="false" loading="lazy" decoding="async" fetchpriority="low"/><span>${fallback}</span>`
    : `<span class="thumbnail-placeholder" aria-hidden="true">${imageAssetThumbnailFallbackMarkup(asset, state)}</span>`;
}

function imageAssetLeafLoaderMarkup() {
  return `<span class="hmb-image-leaf-loader">${Array.from(
    { length: 8 },
    (_unused, index) => `<i style="--leaf-index:${index}"></i>`,
  ).join("")}</span>`;
}

function imageAssetThumbnailFallbackMarkup(asset, state) {
  if (!hmbImageAssetThumbnailFailed(asset)) return imageAssetLeafLoaderMarkup();
  const english = imageAssetLanguage(state) === "en";
  const message = Number(asset?.import_index) > 0
    ? (english ? "Preview unavailable. Check the connected source image, then refresh."
      : "미리보기를 불러오지 못했습니다. 연결된 원본 이미지를 확인하고 새로고침하세요.")
    : (english ? "Thumbnail unavailable. Refresh to retry." : "미리보기를 불러오지 못했습니다. 새로고침하세요.");
  return `<span class="hmb-image-thumbnail-unavailable" title="${escapeHtml(message)}">!</span>`;
}

function assetCardThumbnailImageMarkup(asset, state) {
  const source = imageSource(asset);
  return source
    ? `<img src="${escapeHtml(source)}" alt="" draggable="false" loading="lazy" decoding="async" fetchpriority="low"/>`
    : `<span class="asset-thumb-placeholder" aria-hidden="true">${imageAssetThumbnailFallbackMarkup(asset, state)}</span>`;
}

function imageFolderSite(value) {
  return /^site:([^/]+)(?:\/|$)/.exec(clean(value).replaceAll("\\", "/"))?.[1] || "hq";
}

function imageFolderLabel(state, folder, fallback) {
  if (!folder.startsWith("site:") || folder.includes("/")) return fallback;
  return state.site_settings?.links?.find(link => link.id === imageFolderSite(folder))?.label || fallback;
}

function imageFolderDisplayPath(state, pathname) {
  const path = clean(pathname);
  if (!path.startsWith("site:")) return path;
  const [root, ...parts] = path.split("/");
  return [imageFolderLabel(state, root, root), ...parts].join("/");
}

export function hmbImageAssetCanRegister(asset) {
  if (!asset || typeof asset !== "object" || asset.registered) return false;
  const sourceKind = clean(asset.source_kind).toLowerCase();
  if (!sourceKind || sourceKind === "project") return true;
  return sourceKind === "user"
    && Number(asset.import_index || 0) > 0;
}

function thumbnailHtml(asset, className = "asset-thumb", state) {
  const source = imageSource(asset);
  const failed = !source && hmbImageAssetThumbnailFailed(asset);
  return `<div class="${className} ${source ? "" : failed ? "fallback thumbnail-failed" : "fallback thumbnail-loading"}" data-thumbnail-loading="${source || failed ? "false" : "true"}" data-thumbnail-failed="${failed ? "true" : "false"}">${thumbnailImageMarkup(asset, state)}</div>`;
}

function assetThumbnailHtml(asset, state) {
  const source = imageSource(asset);
  const failed = !source && hmbImageAssetThumbnailFailed(asset);
  const sourceName = clean(asset.image_name) || clean(asset.asset_id) || "Image";
  const add = hmbImageAssetCanRegister(asset)
    ? `<button type="button" class="asset-add" data-asset-add aria-label="${escapeHtml(imageAssetText(state, "add_image_asset"))}">${escapeHtml(imageAssetText(state, "add"))}</button>`
    : "";
  const edit = asset.registration_revision
    ? `<button type="button" class="asset-edit" data-asset-edit aria-label="${escapeHtml(imageAssetText(state, "edit_asset"))}" title="${escapeHtml(imageAssetText(state, "edit_asset"))}">✎</button>`
    : "";
  return `
    <div class="asset-thumb ${source ? "" : failed ? "fallback thumbnail-failed" : "fallback thumbnail-loading"}" data-thumbnail-loading="${source || failed ? "false" : "true"}" data-thumbnail-failed="${failed ? "true" : "false"}">
      <div class="asset-thumb-media">${assetCardThumbnailImageMarkup(asset, state)}${add}${edit}</div>
      <div class="asset-thumb-footer"><span class="asset-source-name" title="${escapeHtml(sourceName)}">${escapeHtml(sourceName)}</span></div>
    </div>
  `;
}

function hmbImageAssetCanDragOriginal(asset) {
  const id = asset?.asset_library_id;
  if (typeof id !== "string" || !/^[0-9a-f]{24}$/.test(id)
      || asset.source_uid !== `project:${id}` || typeof asset.relative_path !== "string") return false;
  const relative = asset.relative_path.replace(/^site:site-[0-9a-f]{32}\//, "");
  return Boolean(relative) && !relative.startsWith("/") && !/[:\\]/.test(relative)
    && !relative.split("/").some(part => !part || part === "." || part === "..");
}

function imageAssetCardInputs(asset, search, state, selection) {
  // Keep the inert card template current across normalized host snapshots and
  // in-place thumbnail updates. Compare values that affect its presentation.
  const selected = selection.sourceUids.has(clean(asset.source_uid));
  return [asset.asset_id, asset.image_name, asset.source_uid, asset.source_kind,
    asset.registered, asset.registration_revision, asset.import_index,
    asset.extension, asset.relative_path, asset.media_ref_kind, asset.width, asset.height,
    asset.thumbnail_url, asset.path, hmbImageAssetThumbnailFailed(asset),
    asset.image_main_type, asset.image_sub_type,
    imageAssetTaxonomyLabel(state, asset.image_main_type), imageAssetTaxonomyLabel(state, asset.image_sub_type),
    imageFolderDisplayPath(state, asset.relative_path || asset.media_ref_kind), imageAssetLanguage(state),
    selected, selection.locked, selection.full, state.image_bash_active,
    !search || assetSearchText(asset).includes(search)];
}

function renderAssetCard(asset, search, state, selection) {
  const dimensions = asset.width && asset.height
    ? `${asset.width} × ${asset.height}`
    : imageAssetText(state, "metadata_pending");
  const selectable = hmbImageAssetCanSelect(asset);
  const selectedForShot = selection.sourceUids.has(clean(asset.source_uid));
  const selectionBlocked = selection.locked || selectable && selection.full && (state.image_bash_active || !selectedForShot);
  const cardTitle = !selectable
    ? imageAssetText(state, "register_before_select")
    : selectionBlocked
      ? imageAssetText(state, "image_limit")
      : imageAssetText(state, "click_select");
  const unclassified = imageAssetText(state, "unclassified");
  const sourceTypeLabel = clean(asset.image_main_type) === "Select Image Main Type"
    ? unclassified
    : imageAssetTaxonomyLabel(state, asset.image_main_type) || unclassified;
  const subUnassigned = imageAssetText(state, "sub_unassigned");
  const subTypeLabel = imageAssetTaxonomyLabel(state, asset.image_sub_type) || subUnassigned;
  const extension = (asset.extension || ".img").replace(".", "").toUpperCase() || "IMG";
  const location = imageFolderDisplayPath(state, asset.relative_path || asset.media_ref_kind);
  const searchText = assetSearchText(asset);
  return `
    <article class="asset-card ${selectedForShot ? "selected" : ""} ${selectionBlocked ? "selection-blocked" : ""} ${selectable ? "" : "unregistered"}"
      data-asset-key="${escapeHtml(asset.asset_library_id)}"
      data-asset-registered="${asset.registered ? "1" : "0"}"
      data-search-text="${escapeHtml(searchText)}"
      data-selection-disabled="${selectionBlocked ? "1" : "0"}"
      ${hmbImageAssetCanDragOriginal(asset) ? 'draggable="true"' : ""}
      ${!search || searchText.includes(search) ? "" : "hidden"}
      role="${selectable ? "button" : "group"}" tabindex="0" ${selectable ? `aria-pressed="${selectedForShot ? "true" : "false"}"` : ""}
      title="${escapeHtml(cardTitle)}">
      ${assetThumbnailHtml(asset, state)}
      <div class="asset-content">
        <div class="asset-title">
          <div class="asset-title-copy">
            <span class="asset-state">${escapeHtml(imageAssetText(state, asset.registered ? "project_state" : "unregistered_state"))}</span>
            <small class="asset-id-line" title="${escapeHtml(imageAssetText(state, "asset_id"))}: ${escapeHtml(asset.asset_id)}"><em>${escapeHtml(imageAssetText(state, "asset_id"))}</em><span>${escapeHtml(asset.asset_id)}</span></small>
          </div>
          <span class="asset-extension-badge" title="${escapeHtml(extension)}">${escapeHtml(extension)}</span>
        </div>
        <div class="asset-meta">
          <b title="${escapeHtml(imageAssetText(state, "main_type"))}: ${escapeHtml(sourceTypeLabel)}">${escapeHtml(sourceTypeLabel)}</b>
          <span title="${escapeHtml(imageAssetText(state, "sub_type"))}: ${escapeHtml(subTypeLabel)}">${escapeHtml(subTypeLabel)}</span>
          <span class="asset-location" title="${escapeHtml(`${dimensions} · ${location}`)}">${escapeHtml(dimensions)} · ${escapeHtml(location)}</span>
        </div>
      </div>
    </article>
  `;
}

export function hmbImageAssetCatalogWindow(
  state,
  limit = IMAGE_ASSET_RENDER_WINDOW,
  offset = 0,
) {
  const page=hmbCatalogProjection(state?.catalog_page);
  if(page && page.source_view === imageAssetCatalogView(state)){const byId=new Map(state.assets.map(asset=>[asset.asset_library_id,asset]));return {
    matches:{length:page.total},rendered:page.asset_library_ids.map(id=>byId.get(id)).filter(Boolean),
    offset:page.offset,limit:page.limit};}
  const search = String(state.search || "").trim().toLowerCase();
  const matches = folderAssets(state, search);
  const boundedLimit = Math.min(
    IMAGE_ASSET_RENDER_WINDOW,
    Math.max(1, Math.floor(Number(limit) || IMAGE_ASSET_RENDER_WINDOW)),
  );
  const requestedOffset = Math.max(0, Math.floor(Number(offset) || 0));
  const lastOffset = matches.length
    ? Math.floor((matches.length - 1) / boundedLimit) * boundedLimit
    : 0;
  const boundedOffset = Math.min(requestedOffset, lastOffset);
  return {
    matches,
    rendered: matches.slice(boundedOffset, boundedOffset + boundedLimit),
    limit: boundedLimit,
    offset: boundedOffset,
  };
}

function imageAssetThumbnailContextKey(state) {
  const projectUid = clean(state?.project_cache_uid || state?.project_uid);
  if (!projectUid) return "";
  return [
    projectUid,
    hmbImageAssetWidgetLease(state),
    clean(state?.manifest_signature),
    hmbNormalizeImageAssetRevision(state?.scan_revision),
  ].join("\n");
}

function imageAssetThumbnailRuntimeId(state) {
  return clean(state?.shot_routing?.publisher_instance_uuid);
}

function imageAssetThumbnailRequestMatchesState(state, request) {
  return Boolean(
    clean(request?.request_id)
    && clean(request?.project_uid) === clean(state?.project_uid)
    && (!clean(request?.project_cache_uid)
      || clean(request?.project_cache_uid) === clean(state?.project_cache_uid))
    && clean(request?.manifest_signature) === clean(state?.manifest_signature)
    && hmbNormalizeImageAssetRevision(request?.scan_revision)
      === hmbNormalizeImageAssetRevision(state?.scan_revision)
  );
}

export function hmbImageAssetThumbnailRequestIds(
  state,
  limit = IMAGE_ASSET_RENDER_WINDOW,
  offset = 0,
  options = {},
) {
  const canonical = isCanonicalImageAssetState(state) ? state : normalizeState(state);
  const visible = options.includeWindow === false
    ? []
    : hmbImageAssetCatalogWindow(canonical, limit, offset).rendered;
  // Hydrate the project catalog once instead of coupling thumbnail availability
  // to the currently opened folder or Shot. Selected/visible rows keep
  // priority. The scheduler uses 12 items for its first response, then drains
  // the remainder through 64-item post-paint batches.
  const workspaceAssets = hmbImageBashWorkspaceAssets(canonical).map(row => row.asset).filter(Boolean);
  const groups = [selectedAssets(canonical), workspaceAssets];
  if (options.viewportIds?.size) groups.push(visible.filter(asset => options.viewportIds.has(asset.asset_library_id)));
  if (options.viewportAssets?.length) groups.push(options.viewportAssets);
  groups.push(visible);
  if (options.includeCatalog !== false) groups.push(canonical.assets);
  const batchSize = Math.min(IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH,
    Math.max(1, Number.parseInt(options.batchSize, 10) || IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH));
  const result = [];
  const seen = new Set();
  for (const assets of groups) {
    for (const asset of assets) {
      const key = clean(asset?.asset_library_id);
      // The project catalog can legitimately contain source_kind="user"
      // assets after they are registered into its User folder. Eligibility is
      // therefore based on persisted project identity, not source_kind. Live
      // IMAGE_IMPORT_IN rows have import_index > 0 or no relative_path and
      // remain browser-owned instead of entering backend hydration.
      const persistedProjectAsset = Number(asset?.import_index || 0) === 0
        && Boolean(clean(asset?.relative_path));
      if (!key || !persistedProjectAsset || options.excludeIds?.has(key) || seen.has(key) || imageSource(asset)) continue;
      if (options.onlyViewport && !options.viewportIds?.has(key)) continue;
      seen.add(key);
      result.push(key);
      if (result.length === batchSize) return result;
    }
  }
  return result;
}

function imageAssetThumbnailRequestTracking(container, state) {
  const contextKey = imageAssetThumbnailContextKey(state);
  if (!container || !contextKey) {
    return { contextKey, requested: new Set(), failed: new Set() };
  }
  if (container.__hmbImageAssetThumbnailContextKey !== contextKey) {
    hmbClearImageAssetThumbnailWatchdog(container);
    const priorPending = clean(container.__hmbImageAssetThumbnailPendingRequestId);
    const priorInflight = container.__hmbImageAssetThumbnailInflight;
    const priorRequested = container.__hmbImageAssetThumbnailRequestedIds;
    if (priorPending && priorInflight instanceof Map) {
      for (const [key, requestId] of priorInflight.entries()) {
        if (clean(requestId) !== priorPending) continue;
        priorInflight.delete(key);
        priorRequested?.delete?.(key);
      }
    }
    container.__hmbImageAssetThumbnailContextKey = contextKey;
    container.__hmbImageAssetThumbnailFirstBatchStarted = false;
    const shared = imageAssetRequestCache(state, imageAssetPresentationCacheEntry(state, true));
    // A new catalog revision may change an asset that previously failed or
    // was in flight. Valid cached URLs survive by media signature; unresolved
    // request bookkeeping must not suppress the new revision.
    const sharedAuthority = [
      clean(state?.manifest_signature),
      hmbNormalizeImageAssetRevision(state?.scan_revision),
    ].join("\n");
    if (shared && shared.authorityContext && shared.authorityContext !== sharedAuthority) {
      shared.requested.clear();
      shared.failed.clear();
      shared.errorRetries.clear();
      shared.inflight.clear();
    }
    if (shared) shared.authorityContext = sharedAuthority;
    container.__hmbImageAssetThumbnailRequestedIds = shared?.requested || new Set();
    container.__hmbImageAssetThumbnailFailedIds = shared?.failed || new Set();
    container.__hmbImageAssetThumbnailErrorRetries = shared?.errorRetries || new Map();
    container.__hmbImageAssetThumbnailInflight = shared?.inflight || new Map();
    delete container.__hmbImageAssetThumbnailPendingRequestId;
  }
  if (!(container.__hmbImageAssetThumbnailRequestedIds instanceof Set)) {
    container.__hmbImageAssetThumbnailRequestedIds = new Set();
  }
  if (!(container.__hmbImageAssetThumbnailErrorRetries instanceof Map)) {
    container.__hmbImageAssetThumbnailErrorRetries = new Map();
  }
  if (!(container.__hmbImageAssetThumbnailFailedIds instanceof Set)) {
    container.__hmbImageAssetThumbnailFailedIds = new Set();
  }
  if (!(container.__hmbImageAssetThumbnailInflight instanceof Map)) {
    container.__hmbImageAssetThumbnailInflight = new Map();
  }
  return {
    contextKey,
    requested: container.__hmbImageAssetThumbnailRequestedIds,
    failed: container.__hmbImageAssetThumbnailFailedIds,
    inflight: container.__hmbImageAssetThumbnailInflight,
  };
}

function hmbImageAssetThumbnailResultIds(state) {
  const result = state?.thumbnail_result;
  return uniqueStrings([
    ...(Array.isArray(result?.completed_asset_library_ids)
      ? result.completed_asset_library_ids
      : []),
    ...(Array.isArray(result?.failed_asset_library_ids)
      ? result.failed_asset_library_ids
      : []),
  ]);
}

function hmbApplyImageAssetThumbnailFailurePresentation(container, state) {
  if (!state || !Array.isArray(state.assets)) return state;
  const failed = container?.__hmbImageAssetThumbnailFailedIds instanceof Set
    ? container.__hmbImageAssetThumbnailFailedIds
    : new Set();
  state.assets.forEach((asset) => {
    try {
      Object.defineProperty(asset, IMAGE_ASSET_THUMBNAIL_FAILED_STAMP, {
        configurable: true,
        enumerable: false,
        writable: true,
        value: failed.has(clean(asset?.asset_library_id)),
      });
    } catch (_error) {}
  });
  return state;
}

function hmbImageAssetThumbnailFailed(asset) {
  return Boolean(asset?.import_thumbnail_failed || asset?.[IMAGE_ASSET_THUMBNAIL_FAILED_STAMP]);
}

function hmbAcceptImageAssetThumbnailResult(container, state) {
  const result = state?.thumbnail_result;
  if (!container || !imageAssetThumbnailContextMatches(state, result)) return false;
  hmbClearImageAssetThumbnailWatchdog(container, result.request_id);
  const tracking = imageAssetThumbnailRequestTracking(container, state);
  uniqueStrings(result.completed_asset_library_ids).forEach((key) => {
    tracking.failed.delete(key);
    tracking.requested.delete(key);
    tracking.inflight.delete(key);
    container.__hmbImageAssetThumbnailErrorRetries?.delete?.(key);
  });
  uniqueStrings(result.failed_asset_library_ids).forEach((key) => {
    tracking.requested.add(key);
    tracking.failed.add(key);
    tracking.inflight.delete(key);
  });
  hmbRememberImageAssetPresentation(state);
  if (container.__hmbImageAssetThumbnailPendingRequestId === result.request_id) {
    delete container.__hmbImageAssetThumbnailPendingRequestId;
  }
  if (
    !state.thumbnail_busy
    && state.thumbnail_request?.request_id === result.request_id
  ) state.thumbnail_request = {};
  hmbApplyImageAssetThumbnailFailurePresentation(container, state);
  return true;
}

export function hmbClearImageAssetThumbnailWatchdog(
  container,
  expectedRequestId = "",
) {
  if (!container) return false;
  const watchdog = container.__hmbImageAssetThumbnailWatchdog;
  if (
    expectedRequestId
    && clean(watchdog?.requestId) !== clean(expectedRequestId)
  ) return false;
  const timer = watchdog?.timer;
  if (timer !== null && timer !== undefined && typeof clearTimeout === "function") {
    try { clearTimeout(timer); } catch (_error) {}
  }
  delete container.__hmbImageAssetThumbnailWatchdog;
  return Boolean(watchdog);
}

export function hmbCancelImageAssetThumbnailRequest(container) {
  if (!container) return false;
  hmbClearImageAssetThumbnailViewportWake(container);
  hmbClearImageAssetThumbnailWatchdog(container);
  const pendingRequestId = clean(container.__hmbImageAssetThumbnailPendingRequestId);
  const inflight = container.__hmbImageAssetThumbnailInflight;
  const requested = container.__hmbImageAssetThumbnailRequestedIds;
  if (pendingRequestId && inflight instanceof Map) {
    for (const [key, requestId] of inflight.entries()) {
      if (clean(requestId) !== pendingRequestId) continue;
      inflight.delete(key);
      requested?.delete?.(key);
    }
  }
  container.__hmbImageAssetThumbnailScheduleToken =
    (Number(container.__hmbImageAssetThumbnailScheduleToken) || 0) + 1;
  delete container.__hmbImageAssetThumbnailPendingRequestId;
  delete container.__hmbImageAssetThumbnailRequestedIds;
  delete container.__hmbImageAssetThumbnailFailedIds;
  delete container.__hmbImageAssetThumbnailErrorRetries;
  delete container.__hmbImageAssetThumbnailInflight;
  delete container.__hmbImageAssetThumbnailContextKey;
  return true;
}

export function hmbResetImageAssetThumbnailRetryState(container, state) {
  if (!container || !state) return false;
  hmbClearImageAssetThumbnailWatchdog(container);
  container.__hmbImageAssetThumbnailScheduleToken =
    (Number(container.__hmbImageAssetThumbnailScheduleToken) || 0) + 1;
  const shared = imageAssetRequestCache(state, imageAssetPresentationCacheEntry(state, true));
  shared?.requested?.clear?.();
  shared?.failed?.clear?.();
  shared?.errorRetries?.clear?.();
  shared?.inflight?.clear?.();
  container.__hmbImageAssetThumbnailRequestedIds = shared?.requested || new Set();
  container.__hmbImageAssetThumbnailFailedIds = shared?.failed || new Set();
  container.__hmbImageAssetThumbnailErrorRetries = shared?.errorRetries || new Map();
  container.__hmbImageAssetThumbnailInflight = shared?.inflight || new Map();
  delete container.__hmbImageAssetThumbnailPendingRequestId;
  state.thumbnail_request = {};
  state.thumbnail_result = {};
  state.thumbnail_busy = false;
  hmbApplyImageAssetThumbnailFailurePresentation(container, state);
  return true;
}

export function hmbFinalizeImageAssetThumbnailTimeout(container, state, request) {
  if (!container || !state || !request) return false;
  const requestId = clean(request.request_id);
  const contextKey = imageAssetThumbnailContextKey(state);
  if (
    !requestId
    || !contextKey
    || clean(request.project_uid) !== clean(state.project_uid)
    || (clean(request.project_cache_uid)
      && clean(request.project_cache_uid) !== clean(state.project_cache_uid))
    || clean(request.manifest_signature) !== clean(state.manifest_signature)
    || hmbNormalizeImageAssetRevision(request.scan_revision)
      !== hmbNormalizeImageAssetRevision(state.scan_revision)
  ) return false;
  hmbClearImageAssetThumbnailWatchdog(container, requestId);
  const failedIds = uniqueStrings(request.asset_library_ids);
  const tracking = imageAssetThumbnailRequestTracking(container, state);
  failedIds.forEach((key) => {
    tracking.requested.add(key);
    tracking.failed.add(key);
    tracking.inflight.delete(key);
  });
  state.thumbnail_request = {};
  state.thumbnail_busy = false;
  state.thumbnail_result = {
    request_id: requestId,
    project_uid: clean(request.project_uid),
    project_cache_uid: clean(request.project_cache_uid || state.project_cache_uid),
    manifest_signature: clean(request.manifest_signature),
    scan_revision: hmbNormalizeImageAssetRevision(request.scan_revision),
    completed_asset_library_ids: [],
    failed_asset_library_ids: failedIds,
  };
  if (container.__hmbImageAssetThumbnailPendingRequestId === requestId) {
    delete container.__hmbImageAssetThumbnailPendingRequestId;
  }
  container.__hmbImageAssetLatestState = state;
  hmbApplyImageAssetThumbnailFailurePresentation(container, state);
  hmbPatchImageAssetThumbnailMedia(container, state, failedIds);
  return true;
}

export function hmbArmImageAssetThumbnailWatchdog(
  container,
  state,
  props,
  request,
) {
  if (!container || !state || !request || typeof setTimeout !== "function") {
    return false;
  }
  hmbClearImageAssetThumbnailWatchdog(container);
  const watchdog = {
    requestId: clean(request.request_id),
    runtimeId: imageAssetThumbnailRuntimeId(state),
    contextKey: imageAssetThumbnailContextKey(state),
    mountToken: Number(container.__hmbImageAssetMountToken) || 0,
    request: {
      ...request,
      asset_library_ids: uniqueStrings(request.asset_library_ids),
    },
    retries: 0,
    timer: null,
  };
  if (!watchdog.requestId || !watchdog.contextKey) return false;

  const isCurrent = () => {
    const live = container.__hmbImageAssetLatestState || state;
    return Boolean(
      container.__hmbImageAssetThumbnailWatchdog === watchdog
      && imageAssetThumbnailContextKey(live) === watchdog.contextKey
      && (!watchdog.mountToken
        || Number(container.__hmbImageAssetMountToken) === watchdog.mountToken)
      && clean(container.__hmbImageAssetThumbnailPendingRequestId)
        === watchdog.requestId
    );
  };
  const schedule = () => {
    watchdog.timer = setTimeout(onTimeout, IMAGE_ASSET_THUMBNAIL_WATCHDOG_MS);
  };
  const terminalize = () => {
    if (!isCurrent()) {
      hmbClearImageAssetThumbnailWatchdog(container, watchdog.requestId);
      return false;
    }
    const live = container.__hmbImageAssetLatestState || state;
    try {
      console?.warn?.(
        "[HMBImageAssetLibrary] thumbnail response timed out; use Refresh to retry.",
        watchdog.requestId,
      );
    } catch (_error) {}
    return hmbFinalizeImageAssetThumbnailTimeout(
      container,
      live,
      watchdog.request,
    );
  };
  const probe = () => {
    const live = container.__hmbImageAssetLatestState || state;
    const bridge = imageAssetBridgeForNode(container, watchdog.runtimeId);
    const dispatch = typeof bridge?.dispatch === "function" ? bridge.dispatch : null;
    try {
      let result;
      if (dispatch) {
        result = dispatch(watchdog.request);
      } else if (!hmbImageAssetWidgetLease(live) && typeof props?.onChange === "function") {
        // One bounded legacy wake-up is allowed only after the compact result
        // lease expires. It reuses the exact request ID, so the backend either
        // drains a pending result or republishes its completed envelope rather
        // than starting duplicate decode work.
        result = props.onChange(JSON.stringify({
          ...live,
          thumbnail_request: watchdog.request,
          thumbnail_busy: true,
          __hmb_thumbnail_watchdog_probe: watchdog.requestId,
        }));
      } else {
        return terminalize();
      }
      if (result && typeof result.then === "function") {
        Promise.resolve(result).catch(() => terminalize());
      }
      return true;
    } catch (_error) {
      return terminalize();
    }
  };
  const onTimeout = () => {
    if (!isCurrent()) {
      hmbClearImageAssetThumbnailWatchdog(container, watchdog.requestId);
      return;
    }
    const live = container.__hmbImageAssetLatestState || state;
    const result = live.thumbnail_result;
    if (
      !live.thumbnail_busy
      && imageAssetThumbnailContextMatches(live, result)
      && clean(result?.request_id) === watchdog.requestId
    ) {
      hmbAcceptImageAssetThumbnailResult(container, live);
      hmbPatchImageAssetThumbnailMedia(
        container,
        live,
        hmbImageAssetThumbnailResultIds(live),
      );
      return;
    }
    if (watchdog.retries >= IMAGE_ASSET_THUMBNAIL_WATCHDOG_RETRIES) {
      terminalize();
      return;
    }
    watchdog.retries += 1;
    if (probe() && container.__hmbImageAssetThumbnailWatchdog === watchdog) {
      schedule();
    }
  };

  container.__hmbImageAssetThumbnailWatchdog = watchdog;
  schedule();
  return true;
}

export function hmbResumeImageAssetThumbnailRequest(container, state, props = {}) {
  if (!container || !state || !state.thumbnail_busy) return false;
  if (container.__hmbImageAssetLeaseTransitionPending) return false;
  const existing = container.__hmbImageAssetThumbnailWatchdog;
  if (
    clean(container.__hmbImageAssetThumbnailPendingRequestId)
    && clean(existing?.requestId)
      === clean(container.__hmbImageAssetThumbnailPendingRequestId)
  ) return true;
  const tracking = imageAssetThumbnailRequestTracking(container, state);
  if (!tracking.contextKey) {
    state.thumbnail_request = {};
    state.thumbnail_busy = false;
    return false;
  }
  let request = state.thumbnail_request;
  if (!imageAssetThumbnailRequestMatchesState(state, request)) {
    // Legacy full-state acknowledgements intentionally clear the consumed
    // request. If React recreates the widget during that short busy interval,
    // reconstruct one bounded lease from the still-missing visible/selected
    // media. Backend single-flight queues this newer intent safely.
    const recoveredIds = hmbImageAssetThumbnailRequestIds(
      state,
      container.__hmbImageAssetRenderLimit || IMAGE_ASSET_RENDER_WINDOW,
      container.__hmbImageAssetRenderOffset || 0,
      {
        includeWindow: !container.__hmbImageAssetCompact,
        excludeIds: tracking.failed,
      },
    );
    if (!recoveredIds.length) {
      state.thumbnail_request = {};
      state.thumbnail_busy = false;
      return false;
    }
    request = {
      request_id: `thumbnail-resume-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
      project_uid: state.project_uid,
      project_cache_uid: state.project_cache_uid,
      manifest_signature: state.manifest_signature,
      scan_revision: state.scan_revision,
      asset_library_ids: recoveredIds,
    };
    state.thumbnail_request = request;
  }
  const available = new Map(
    (Array.isArray(state.assets) ? state.assets : [])
      .filter((asset) => asset && typeof asset === "object")
      .map((asset) => [clean(asset.asset_library_id), asset]),
  );
  const requestIds = uniqueStrings(request.asset_library_ids)
    .filter((key) => {
      const asset = available.get(key);
      return asset && !imageSource(asset);
    })
    .slice(0, IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH);
  if (!requestIds.length) {
    state.thumbnail_request = {};
    state.thumbnail_busy = false;
    return false;
  }
  const requestId = clean(request.request_id);
  requestIds.forEach((key) => {
    tracking.requested.add(key);
    tracking.inflight.set(key, requestId);
  });
  container.__hmbImageAssetThumbnailPendingRequestId = requestId;
  container.__hmbImageAssetLatestState = state;
  const bridgeRequest = {
    schema: "hmb-image-asset-thumbnail-bridge",
    version: 1,
    operation: "hydrate",
    phase: "request",
    runtime_instance_id: imageAssetThumbnailRuntimeId(state),
    ...(hmbImageAssetWidgetLease(state) ? {widget_runtime_lease:hmbImageAssetWidgetLease(state)} : {}),
    request_id: requestId,
    project_uid: clean(request.project_uid),
    project_cache_uid: clean(request.project_cache_uid || state.project_cache_uid),
    manifest_signature: clean(request.manifest_signature),
    scan_revision: hmbNormalizeImageAssetRevision(request.scan_revision),
    asset_library_ids: requestIds,
  };
  if (hmbArmImageAssetThumbnailWatchdog(container, state, props, bridgeRequest)) {
    // Wake the backend immediately. Reusing the same request ID is idempotent:
    // it either rejoins the active single-flight or republishes its completion.
    const bridge = imageAssetBridgeForNode(container, bridgeRequest.runtime_instance_id);
    try {
      let dispatched = null;
      if (typeof bridge?.dispatch === "function") {
        dispatched = bridge.dispatch(bridgeRequest);
      } else if (!hmbImageAssetWidgetLease(state) && typeof props?.onChange === "function") {
        dispatched = props.onChange(JSON.stringify({
          ...state,
          thumbnail_request: {
            request_id: requestId,
            project_uid: bridgeRequest.project_uid,
            project_cache_uid: bridgeRequest.project_cache_uid,
            manifest_signature: bridgeRequest.manifest_signature,
            scan_revision: bridgeRequest.scan_revision,
            asset_library_ids: [...requestIds],
          },
          thumbnail_busy: true,
        }));
      }
      if (dispatched && typeof dispatched.then === "function") {
        Promise.resolve(dispatched).catch(() => {});
      }
    } catch (_error) {
      // The watchdog owns the one bounded retry/finalization path.
    }
    return true;
  }
  // A browser without timers cannot own a bounded lease. End the visual state
  // deterministically instead of preserving a loader that can never wake.
  return hmbFinalizeImageAssetThumbnailTimeout(container, state, bridgeRequest);
}

function imageAssetThumbnailAssetForElement(container, state, image) {
  if (!state || !Array.isArray(state.assets) || !image) return null;
  const keyedOwner = image.closest?.("[data-asset-key]")
    || image.closest?.("[data-selected-key]") || image.closest?.("[data-image-bash-asset-key]");
  const libraryId = clean(
    keyedOwner?.getAttribute?.("data-asset-key")
    || keyedOwner?.getAttribute?.("data-selected-key") || keyedOwner?.getAttribute?.("data-image-bash-asset-key"),
  );
  if (libraryId) {
    return state.assets.find((asset) => clean(asset.asset_library_id) === libraryId) || null;
  }
  const compactOwner = image.closest?.("[data-compact-asset-key]");
  const sourceUid = clean(compactOwner?.getAttribute?.("data-shot-source-uid"));
  if (sourceUid) {
    return state.assets.find((asset) => clean(asset.source_uid) === sourceUid) || null;
  }
  if (image.closest?.(".passport-photo")) {
    const draftId = clean(container?.__hmbImageAssetRegistrationDraft?.asset_library_id);
    return state.assets.find((asset) => clean(asset.asset_library_id) === draftId) || null;
  }
  return null;
}

function imageAssetThumbnailElementMatchesAsset(image, asset) {
  const thumbnailUrl = clean(asset?.thumbnail_url);
  const persistedProjectAsset = Number(asset?.import_index || 0) === 0
    && Boolean(clean(asset?.relative_path));
  let localCacheMedia = false;
  try {
    const url = new URL(thumbnailUrl);
    const signature = clean(asset?.media_signature);
    localCacheMedia = /^https?:$/.test(url.protocol)
      && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
      && /^\/(external|workspace)\//.test(url.pathname)
      && /^[0-9a-f]{64}$/.test(signature)
      && [".webp", ".png"].some(extension => url.pathname.endsWith(`/${signature}${extension}`));
  } catch {
    // Non-URL media values do not use the project thumbnail error path.
  }
  if (
    !persistedProjectAsset
    || (!localCacheMedia && !/^https?:\/\/[^/]+\/workspace\/static_files(?:\/|[?#]|$)/i.test(thumbnailUrl))
  ) return false;
  const elementUrl = clean(
    image?.getAttribute?.("src")
    || image?.getAttribute?.("data-hmb-compact-src"),
  );
  return Boolean(elementUrl && elementUrl === thumbnailUrl);
}

export function hmbHandleImageAssetThumbnailError(container, state, image, props) {
  const liveState = container?.__hmbImageAssetLatestState || state;
  const asset = imageAssetThumbnailAssetForElement(container, liveState, image);
  if (!imageAssetThumbnailElementMatchesAsset(image, asset)) return false;
  const tracking = imageAssetThumbnailRequestTracking(container, liveState);
  if (!tracking.contextKey) return false;
  const key = clean(asset.asset_library_id);
  const retries = container.__hmbImageAssetThumbnailErrorRetries;
  const retryCount = Math.max(0, Number(retries.get(key)) || 0);
  asset.thumbnail_url = "";
  const presentation = imageAssetPresentationCacheEntry(liveState, false);
  presentation?.thumbnails?.delete?.(key);
  const shared = imageAssetRequestCache(liveState, presentation);
  shared?.inflight?.delete?.(key);
  container.__hmbImageAssetLatestState = liveState;
  image.closest?.(".asset-thumb,.selected-thumb,.passport-photo,.compact-shot-asset")
    ?.classList?.add?.("fallback");
  if (retryCount >= IMAGE_ASSET_THUMBNAIL_ERROR_RETRY_LIMIT) {
    tracking.requested.add(key);
    tracking.failed.add(key);
    image.removeAttribute?.("src");
    image.removeAttribute?.("data-hmb-compact-src");
    hmbApplyImageAssetThumbnailFailurePresentation(container, liveState);
    hmbPatchImageAssetThumbnailMedia(container, liveState, [key]);
    return true;
  }
  retries.set(key, retryCount + 1);
  tracking.failed.delete(key);
  tracking.requested.delete(key);
  hmbApplyImageAssetThumbnailFailurePresentation(container, liveState);
  hmbPatchImageAssetThumbnailMedia(container, liveState, [key]);
  hmbScheduleImageAssetThumbnailRequest(container, liveState, props, {
    includeWindow: !container.__hmbImageAssetCompact,
  });
  return true;
}

export function hmbRememberLoadedImageAssetThumbnail(container, state, image) {
  const liveState = container?.__hmbImageAssetLatestState || state;
  const asset = imageAssetThumbnailAssetForElement(container, liveState, image);
  if (!imageAssetThumbnailElementMatchesAsset(image, asset)) return false;
  const tracking = imageAssetThumbnailRequestTracking(container, liveState);
  if (!tracking.contextKey) return false;
  const key = clean(asset.asset_library_id);
  container.__hmbImageAssetThumbnailErrorRetries.delete(key);
  tracking.failed.delete(key);
  hmbApplyImageAssetThumbnailFailurePresentation(container, liveState);
  return true;
}

function hmbClearImageAssetThumbnailViewportWake(container) {
  container.__hmbImageAssetThumbnailViewportWake?.observer.disconnect();
  delete container.__hmbImageAssetThumbnailViewportWake;
}

function hmbDeferImageAssetThumbnailHydration(container, state, props, options) {
  const canvas = container.closest?.(".react-flow[data-viewport-moving]");
  const Observer = container.ownerDocument?.defaultView?.MutationObserver;
  if (!canvas || !Observer) return null;
  const contextKey = imageAssetThumbnailContextKey(state);
  const resume = () => {
    const current = container.__hmbImageAssetLatestState || state;
    if (canvas.contains(container) && imageAssetThumbnailContextKey(current) === contextKey) {
      hmbScheduleImageAssetThumbnailRequest(container, current, props, options);
    }
  };
  const pending = container.__hmbImageAssetThumbnailViewportWake;
  if (pending?.canvas === canvas) {
    pending.resume = resume;
    return canvas;
  }
  hmbClearImageAssetThumbnailViewportWake(container);
  const observer = new Observer(() => {
    if (canvas.hasAttribute("data-viewport-moving")) return;
    const wake = container.__hmbImageAssetThumbnailViewportWake;
    hmbClearImageAssetThumbnailViewportWake(container);
    wake?.resume();
  });
  container.__hmbImageAssetThumbnailViewportWake = { canvas, observer, resume };
  observer.observe(canvas, { attributes: true, attributeFilter: ["data-viewport-moving"] });
  return canvas;
}

export function hmbScheduleImageAssetThumbnailRequest(
  container,
  state,
  props,
  options = {},
) {
  if (container?.__hmbImageAssetLeaseTransitionPending) return false;
  if (!container) return false;
  const liveState = container.__hmbImageAssetLatestState || state;
  if (!liveState || imageAssetScanLoading(liveState) || liveState.thumbnail_busy) return false;
  const tracking = imageAssetThumbnailRequestTracking(container, liveState);
  if (!tracking.contextKey) return false;
  if (imageAssetThumbnailRequestMatchesState(liveState, liveState.thumbnail_request)) {
    return false;
  }
  const movingCanvas = hmbDeferImageAssetThumbnailHydration(container, liveState, props, options);
  if (!movingCanvas) {
    const requestIds = hmbImageAssetThumbnailRequestIds(
      liveState,
      options.limit ?? container.__hmbImageAssetRenderLimit ?? IMAGE_ASSET_RENDER_WINDOW,
      options.offset ?? container.__hmbImageAssetRenderOffset ?? 0,
      { ...options, excludeIds: tracking.requested,
        batchSize: container.__hmbImageAssetThumbnailFirstBatchStarted
          ? IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH : IMAGE_ASSET_THUMBNAIL_FIRST_BATCH },
    );
    if (!requestIds.length) return false;
  }

  const token = (Number(container.__hmbImageAssetThumbnailScheduleToken) || 0) + 1;
  container.__hmbImageAssetThumbnailScheduleToken = token;
  hmbAfterImageAssetPaint(() => {
    if (container.__hmbImageAssetThumbnailScheduleToken !== token) return;
    const current = container.__hmbImageAssetLatestState || liveState;
    const currentTracking = imageAssetThumbnailRequestTracking(container, current);
    const runtimeId = imageAssetThumbnailRuntimeId(current);
    const bridge = imageAssetBridgeForNode(container, runtimeId);
    const bridgeDispatch = typeof bridge?.dispatch === "function" ? bridge.dispatch : null;
    if (
      !currentTracking.contextKey
      || currentTracking.contextKey !== tracking.contextKey
      || imageAssetScanLoading(current)
      || current.thumbnail_busy
      || imageAssetThumbnailRequestMatchesState(current, current.thumbnail_request)
      || container.__hmbImageAssetThumbnailPendingRequestId
    ) return;
    const canvas = hmbDeferImageAssetThumbnailHydration(container, current, props, options);
    const viewportIds = canvas
      ? hmbImageAssetMovingThumbnailIds(container, canvas, options.includeWindow !== false)
      : options.includeWindow === false ? null : hmbImageAssetViewportIds(container);
    if (canvas && !viewportIds?.size) return;
    const viewportAssets = canvas && container.__hmbImageAssetByLibraryId
      ? [...viewportIds].map(key => container.__hmbImageAssetByLibraryId.get(key)).filter(Boolean)
      : null;
    const currentIds = hmbImageAssetThumbnailRequestIds(
      current,
      options.limit ?? container.__hmbImageAssetRenderLimit ?? IMAGE_ASSET_RENDER_WINDOW,
      options.offset ?? container.__hmbImageAssetRenderOffset ?? 0,
      { ...options, excludeIds: currentTracking.requested,
        viewportIds, viewportAssets, onlyViewport: Boolean(canvas), includeCatalog: !canvas && options.includeCatalog,
        batchSize: container.__hmbImageAssetThumbnailFirstBatchStarted
          ? IMAGE_ASSET_THUMBNAIL_REQUEST_BATCH : IMAGE_ASSET_THUMBNAIL_FIRST_BATCH },
    );
    if (!currentIds.length) return;

    const requestId = `thumbnail-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    current.thumbnail_request = {
      request_id: requestId,
      project_uid: current.project_uid,
      project_cache_uid: current.project_cache_uid,
      manifest_signature: current.manifest_signature,
      scan_revision: current.scan_revision,
      asset_library_ids: currentIds,
    };
    current.thumbnail_result = {};
    current.thumbnail_busy = true;
    container.__hmbImageAssetThumbnailFirstBatchStarted = true;
    currentIds.forEach((key) => {
      currentTracking.requested.add(key);
      currentTracking.inflight.set(key, requestId);
    });
    container.__hmbImageAssetThumbnailPendingRequestId = requestId;
    container.__hmbImageAssetLatestState = current;
    const bridgeRequest = {
      schema: "hmb-image-asset-thumbnail-bridge",
      version: 1,
      operation: "hydrate",
      phase: "request",
      runtime_instance_id: runtimeId,
      ...(hmbImageAssetWidgetLease(current) ? {widget_runtime_lease:hmbImageAssetWidgetLease(current)} : {}),
      request_id: requestId,
      project_uid: current.project_uid,
      project_cache_uid: current.project_cache_uid,
      manifest_signature: current.manifest_signature,
      scan_revision: current.scan_revision,
      asset_library_ids: [...currentIds],
    };
    // Own one bounded lease for both the compact bridge and legacy transport.
    // A lost result gets one idempotent same-request probe, then becomes a
    // static failure marker instead of an infinite animation.
    hmbArmImageAssetThumbnailWatchdog(container, current, props, bridgeRequest);
    const preservePendingForWatchdog = () => {
      const live = container.__hmbImageAssetLatestState || current;
      if (
        clean(container.__hmbImageAssetThumbnailPendingRequestId) !== requestId
        || imageAssetThumbnailContextKey(live) !== currentTracking.contextKey
      ) return false;
      // The transport itself can fail before the backend sees the request.
      // Keep the exact request lease alive: its watchdog performs one bounded
      // idempotent probe and then turns every affected loader into a static
      // failure marker. Rolling back here would remove that only wake-up path.
      current.thumbnail_request = {
        request_id: requestId,
        project_uid: bridgeRequest.project_uid,
        project_cache_uid: bridgeRequest.project_cache_uid,
        manifest_signature: bridgeRequest.manifest_signature,
        scan_revision: bridgeRequest.scan_revision,
        asset_library_ids: [...bridgeRequest.asset_library_ids],
      };
      current.thumbnail_result = {};
      current.thumbnail_busy = true;
      currentIds.forEach((key) => {
        currentTracking.requested.add(key);
        currentTracking.inflight.set(key, requestId);
      });
      container.__hmbImageAssetLatestState = current;
      return true;
    };
    if (bridgeDispatch) {
      try {
        const dispatched = bridgeDispatch(bridgeRequest);
        if (dispatched && typeof dispatched.then === "function") {
          Promise.resolve(dispatched).catch(preservePendingForWatchdog);
        }
      } catch (_error) {
        preservePendingForWatchdog();
      }
      return;
    }
    if (hmbImageAssetWidgetLease(current)) {
      bridge?.queryWidgetLease?.().catch?.(() => {});
      return;
    }
    emit(props, current, container, preservePendingForWatchdog, {
      suppressMatchingEcho: true,
      preserveUiEditRevision: true,
      onSuccess: () => {
        if (current.thumbnail_request?.request_id === requestId) {
          current.thumbnail_request = {};
        }
      },
    });
  });
  return true;
}

function imageAssetBrowseKey(state) {
  return JSON.stringify([imageAssetThumbnailRuntimeId(state), state.project_uid, state.project_root]);
}

function hmbImageAssetBoundsOverlap(bounds, clip) {
  return bounds?.width > 0 && bounds.height > 0 && bounds.right > clip.left
    && bounds.left < clip.right && bounds.bottom > clip.top && bounds.top < clip.bottom;
}

function hmbImageAssetMovingThumbnailIds(container, canvas, includeWindow) {
  const clip = canvas.getBoundingClientRect();
  if (!hmbImageAssetBoundsOverlap(container.getBoundingClientRect(), clip)) return null;
  const viewportIds = (includeWindow && hmbImageAssetViewportIds(container, clip)) || new Set();
  const selected = container.__hmbImageAssetSelectedCardByLibraryId;
  const compact = container.__hmbImageAssetCompactCardsByLibraryId;
  const workspace = container.__hmbImageAssetBashCardsByLibraryId;
  const trayBounds = new Map();
  const cardIsVisible = card => {
    const bounds = card.getBoundingClientRect();
    if (!hmbImageAssetBoundsOverlap(bounds, clip)) return false;
    const tray = card.closest("[data-shot-tray],[data-compact-shot-assets],.tray-scroll");
    if (!tray) return true;
    if (!trayBounds.has(tray)) trayBounds.set(tray, tray.getBoundingClientRect());
    const trayClip = trayBounds.get(tray);
    return hmbImageAssetBoundsOverlap(trayClip, clip) && hmbImageAssetBoundsOverlap(bounds, trayClip);
  };
  selected?.forEach((card, key) => {
    if (cardIsVisible(card)) viewportIds.add(key);
  });
  for (const index of [compact, workspace]) {
    index?.forEach((cards, key) => {
      if (cards.some(cardIsVisible)) viewportIds.add(key);
    });
  }
  return viewportIds;
}

function hmbImageAssetViewportIds(container, clip = null) {
  const scroll = container.querySelector?.("[data-asset-scroll]");
  if (!scroll?.getBoundingClientRect) return null;
  const viewport = scroll.getBoundingClientRect();
  if (!viewport.height || (clip && !hmbImageAssetBoundsOverlap(viewport, clip))) return null;
  const top = clip ? Math.max(viewport.top, clip.top) : viewport.top;
  const bottom = clip ? Math.min(viewport.bottom, clip.bottom) : viewport.bottom;
  const cards = Array.from(container.__hmbImageAssetCardByLibraryId || []).filter(([, card]) => !card.hidden);
  // The CSS grid keeps cards in row order. Locate the viewport edges only when
  // a real hydration batch is about to run, without measuring the whole page.
  const boundary = (outside) => {
    let first = 0;
    let end = cards.length;
    while (first < end) {
      const middle = first + Math.floor((end - first) / 2);
      if (outside(cards[middle][1].getBoundingClientRect())) first = middle + 1;
      else end = middle;
    }
    return first;
  };
  const first = boundary(bounds => bounds.bottom <= top);
  const end = boundary(bounds => bounds.top < bottom);
  const rows = cards.slice(first, end);
  const visible = clip ? rows.filter(([, card]) => hmbImageAssetBoundsOverlap(card.getBoundingClientRect(), clip)) : rows;
  return new Set(visible.map(([key]) => key));
}

function imageAssetGridVisible(container, state) {
  return Boolean(state.my_upload_only || clean(state.search) || state.selected_folder_path || state.selected_source_view !== "project"
    || container?.__hmbImageAssetBrowseKey === imageAssetBrowseKey(state));
}

function hmbImageAssetGridContents(
  state,
  limit = IMAGE_ASSET_RENDER_WINDOW,
  offset = 0,
  visible = true,
) {
  if (!visible) return {
    search: "", selection: null,
    footer: `<div class="empty" data-folder-prompt>${escapeHtml(imageAssetText(state, "choose_folder"))}</div>`,
    matches: [], rendered: [], offset: 0, limit,
  };
  const windowed = hmbImageAssetCatalogWindow(state, limit, offset);
  const shot = activeImageAssetShot(state);
  const selection = state.image_bash_active ? {
    sourceUids: imageBashSourceUids(state),
    locked: false,
    full: state.image_bash_workspace.instances.length >= MAX_SELECTED_IMAGES,
  } : {
    sourceUids: new Set(shot?.selected_source_uids || []),
    locked: Boolean(imageShotStatus(state, shot?.shot_uuid)),
    full: imageAssetShotAssets(state, shot).length >= MAX_SHOT_IMAGES,
  };
  const search = String(state.catalog_page?.query ?? state.search ?? "").trim().toLowerCase();
  const empty = windowed.matches.length
    ? ""
    : `<div class="empty" data-search-empty>${escapeHtml(imageAssetText(state,
      state.my_upload_only && !clean(state.search) ? "no_owned_uploads" : "no_match"))}</div>`;
  const first = windowed.rendered.length ? windowed.offset + 1 : 0;
  const last = windowed.offset + windowed.rendered.length;
  const previous = windowed.offset > 0
    ? `<button type="button" class="asset-window-more" data-assets-previous aria-label="Previous images">&#8592; ${first}-${last}/${windowed.matches.length}</button>`
    : "";
  const more = last < windowed.matches.length
    ? `<button type="button" class="asset-window-more" data-assets-more aria-label="${escapeHtml(imageAssetText(state, "show_more"))}">${escapeHtml(imageAssetText(state, "showing_images"))} ${first}-${last}/${windowed.matches.length} · ${escapeHtml(imageAssetText(state, "show_more"))} &#8594;</button>`
    : "";
  const navigation = previous || more
    ? `<nav class="asset-window-nav" aria-label="Image pages">${previous}${more}</nav>`
    : "";
  return { search, selection, footer: empty + navigation, ...windowed };
}

export function hmbRenderImageAssetGrid(state, limit, offset, visible) {
  const { search, selection, footer, ...windowed } = hmbImageAssetGridContents(state, limit, offset, visible);
  const cards = windowed.rendered.map((asset) => renderAssetCard(asset, search, state, selection).trim());
  return { markup: `<div class="asset-grid">${cards.join("")}${footer}</div>`, ...windowed };
}

const imageAssetGridCardTemplates = new WeakMap();

function hmbPatchImageAssetGrid(grid, ownerDocument, contents, state) {
  // The detached templates are only syntax caches. Compare current DOM
  // against them even when the inputs match, as selection and thumbnails
  // can also update a mounted card independently.
  const previous = imageAssetGridCardTemplates.get(grid);
  const templates = previous?.cards || new Map();
  const { search, selection } = contents;
  const changed = [];
  const entries = contents.rendered.map((asset) => {
    const key = asset.asset_library_id;
    const inputs = imageAssetCardInputs(asset, search, state, selection);
    const cached = templates.get(key);
    if (cached && inputs.every((value, index) => value === cached.inputs[index])) return cached;
    const entry = { key, inputs };
    changed.push({ entry, markup: renderAssetCard(asset, search, state, selection).trim() });
    return entry;
  });
  const footerChanged = previous?.footer !== contents.footer;
  let parsed = [];
  if (changed.length || footerChanged) {
    const template = ownerDocument.createElement("template");
    template.innerHTML = changed.map((card) => card.markup).join("") + (footerChanged ? contents.footer : "");
    parsed = Array.from(template.content.childNodes);
    template.content.replaceChildren();
  }
  changed.forEach(({ entry }, index) => { entry.element = parsed[index]; });
  const desired = entries.map((entry) => {
    templates.delete(entry.key);
    templates.set(entry.key, entry);
    return entry.element;
  });
  // A search refinement can hide cards still needed by the next keystroke.
  // Retain only two pages of inert templates.
  while (templates.size > IMAGE_ASSET_RENDER_WINDOW * 2) templates.delete(templates.keys().next().value);
  const footerNodes = footerChanged ? parsed.slice(changed.length) : previous.footerNodes;
  hmbPatchImageAssetChildren(grid, [...desired, ...footerNodes]);
  imageAssetGridCardTemplates.set(grid, { cards: templates, footer: contents.footer, footerNodes });
}

function hmbPaintImageAssetCatalog(container, state, options = {}) {
  const grid = container?.querySelector?.(".asset-grid");
  const ownerDocument = grid?.ownerDocument || container?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (!grid || !ownerDocument?.createElement) return null;
  const limit = Math.min(
    IMAGE_ASSET_RENDER_WINDOW,
    Math.max(
      1,
      Math.floor(Number(options.limit ?? container.__hmbImageAssetRenderLimit) || IMAGE_ASSET_RENDER_WINDOW),
    ),
  );
  const offset = Math.max(
    0,
    Math.floor(Number(options.offset ?? container.__hmbImageAssetRenderOffset) || 0),
  );
  const rendered = hmbImageAssetGridContents(state, limit, offset, imageAssetGridVisible(container, state));
  hmbPatchImageAssetGrid(grid, ownerDocument, rendered, state);
  return {grid, rendered, limit};
}

export function hmbReconcileImageAssetCatalog(container, state, options = {}) {
  if(!options.paintOnly && hmbRequestImageAssetCatalogPage(container,state,options.offset ?? container?.__hmbImageAssetRenderOffset ?? 0))return {pending:true};
  const painted = hmbPaintImageAssetCatalog(container, state, options);
  if (!painted) return null;
  const {grid, rendered, limit} = painted;
  container.__hmbImageAssetRenderLimit = limit;
  container.__hmbImageAssetRenderOffset = rendered.offset;
  if (options.browseOnly && container.__hmbImageAssetIndexedState === state
    && container.__hmbImageAssetIndexedAssets === state.assets) {
    container.__hmbImageAssetCardByLibraryId = hmbIndexImageAssetGrid(grid);
  } else {
    hmbRebuildImageAssetIndexes(container, state);
  }
  const cardMap = container.__hmbImageAssetCardByLibraryId || new Map();
  return {
    total: rendered.matches.length,
    rendered: rendered.rendered.length,
    domCards: cardMap.size,
  };
}

export function hmbDismissShotLinkNotice(state, shotUuid, uid) {
  if (imageShotStatus(state, shotUuid)) return false;
  const shot = state.shot_routing.shots.find(row => row.shot_uuid === shotUuid);
  if (!shot?.image_link_notices?.some(n => n.uid === uid)) return false;
  shot.image_link_notices = shot.image_link_notices.filter(n => n.uid !== uid);
  bumpImageAssetShotRouting(state.shot_routing, shot);
  return true;
}

function renderShotLinkNotices(shot, state) {
  const label = imageAssetLanguage(state) === "ko" ? "이전 연결" : "Previous link";
  return (shot.image_link_notices || []).map(notice =>
    `<aside class="shot-link-notice" style="align-self:center;min-width:100px;color:#ffa5b7" title="${escapeHtml(notice.path)}"><span>🔗 ${label}</span>
      <button type="button" data-dismiss-shot-link="${escapeHtml(notice.uid)}" data-notice-shot="${escapeHtml(shot.shot_uuid)}" aria-label="${label} ×">×</button>
      <div>${escapeHtml(notice.label)}</div></aside>`
  ).join("");
}

function renderSelectedCard(asset, index, selected, state, shot = activeImageAssetShot(state)) {
  const number = String(index + 1).padStart(2, "0");
  const removeTitle = imageAssetText(state, "remove_selection");
  return `
    <article class="selected-card ${asset.connected ? "" : "missing"}" draggable="${!imageShotStatus(state, shot?.shot_uuid)}" aria-grabbed="false"
      data-selected-key="${escapeHtml(asset.asset_library_id)}" data-shot-source-uid="${escapeHtml(asset.source_uid)}" data-shot-uuid="${escapeHtml(shot?.shot_uuid || "")}" aria-label="${escapeHtml(`${number} ${asset.image_name}`)}" title="${escapeHtml(asset.image_name)}">
      <div class="selected-card-top">
        <strong class="slot">${number}</strong>
        <div class="selected-actions">
          <button type="button" data-remove-selected ${imageShotStatus(state, shot?.shot_uuid) ? "disabled" : ""} title="${escapeHtml(removeTitle)}" aria-label="${escapeHtml(removeTitle)}">×</button>
        </div>
      </div>
      <div class="selected-card-body">
        ${thumbnailHtml(asset, "selected-thumb", state)}
      </div>
    </article>
  `;
}

function hmbApplyImageAssetCardFeedback(card, asset, selectedCount, state, shot = activeImageAssetShot(state)) {
  if (!card || !asset) return false;
  const selectable = hmbImageAssetCanSelect(asset);
  const selectedForShot = state.image_bash_active ? imageBashSourceUids(state).has(asset.source_uid) : imageAssetShotContains(shot, asset.source_uid);
  const selectionBlocked = (!state.image_bash_active && imageShotStatus(state, shot?.shot_uuid)) || selectable && (state.image_bash_active
    ? state.image_bash_workspace.instances.length >= MAX_SELECTED_IMAGES : !selectedForShot && selectedCount >= MAX_SHOT_IMAGES);
  card.classList?.toggle("selected", selectedForShot);
  card.classList?.toggle("selection-blocked", selectionBlocked);
  card.setAttribute?.("data-selection-disabled", selectionBlocked ? "1" : "0");
  if (selectable) card.setAttribute?.("aria-pressed", selectedForShot ? "true" : "false");
  const title = !selectable
    ? imageAssetText(state, "register_before_select")
    : selectionBlocked
      ? imageAssetText(state, "image_limit")
      : imageAssetText(state, "click_select");
  card.setAttribute?.("title", title);
  return true;
}

function hmbCreateSelectedAssetCard(tray, asset, index, selected, state, factory = null, shot = null) {
  if (typeof factory === "function") {
    return factory(asset, index, selected, state, renderSelectedCard(asset, index, selected, state, shot));
  }
  const ownerDocument = tray?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!ownerDocument?.createElement) return null;
  const template = ownerDocument.createElement("template");
  template.innerHTML = renderSelectedCard(asset, index, selected, state, shot).trim();
  return template.content?.firstElementChild || null;
}

function hmbUpdateSelectedAssetCard(card, asset, index, state, shot = null) {
  if (!card || !asset) return false;
  const number = String(index + 1).padStart(2, "0");
  const removeTitle = imageAssetText(state, "remove_selection");
  card.classList?.toggle("missing", !asset.connected);
  const set = (element, key, value) => {
    if (element.getAttribute?.(key) !== value) element.setAttribute?.(key, value);
  };
  const locked = Boolean(imageShotStatus(state, shot?.shot_uuid));
  set(card, "data-selected-key", asset.asset_library_id);
  set(card, "data-shot-source-uid", asset.source_uid);
  set(card, "data-shot-uuid", shot?.shot_uuid || "");
  set(card, "draggable", String(!locked));
  if (!card.classList?.contains?.("dragging")) set(card, "aria-grabbed", "false");
  set(card, "aria-label", `${number} ${asset.image_name}`);
  set(card, "title", asset.image_name);
  const slot = card.querySelector?.(".slot");
  if (slot && slot.textContent !== number) slot.textContent = number;
  const remove = card.querySelector?.("[data-remove-selected]");
  if (remove) {
    if (remove.disabled !== locked) remove.disabled = locked;
    set(remove, "title", removeTitle);
    set(remove, "aria-label", removeTitle);
    if (remove.hasAttribute?.("aria-busy")) remove.removeAttribute?.("aria-busy");
  }
  return true;
}

function hmbCreateSelectedAssetTrayEmpty(tray, state, factory = null) {
  if (typeof factory === "function") return factory(state);
  const ownerDocument = tray?.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!ownerDocument?.createElement) return null;
  const empty = ownerDocument.createElement("div");
  empty.className = "tray-empty";
  empty.textContent = imageAssetText(state, "tray_empty");
  return empty;
}

export function hmbReconcileImageAssetSelectionTray(tray, selected, state, options = {}) {
  if (!tray) return { created: 0, removed: 0, retained: 0 };
  const ordered = Array.isArray(selected) ? selected : [];
  const scrollLeft = options.shotSwitch ? null : Number(tray.scrollLeft || 0);
  const existingCards = Array.from(tray.querySelectorAll?.("[data-selected-key]") || []);
  const cardsByKey = new Map(existingCards.map((card) => [
    clean(card.getAttribute?.("data-selected-key")),
    card,
  ]));
  let removed = 0;
  let created = 0;
  let retained = 0;
  const empty = tray.querySelector?.(".tray-empty");
  if (ordered.length || tray.querySelector?.(".shot-link-notice")) empty?.remove?.();
  const wanted = new Set(ordered.map(asset => clean(asset.asset_library_id)));
  for (const [key, card] of cardsByKey) {
    if (wanted.has(key)) continue;
    card.remove?.();
    cardsByKey.delete(key);
    removed += 1;
  }

  ordered.forEach((asset, index) => {
    const key = clean(asset.asset_library_id);
    let card = cardsByKey.get(key) || null;
    if (card) {
      retained += 1;
    } else {
      card = hmbCreateSelectedAssetCard(
        tray,
        asset,
        index,
        ordered,
        state,
        options.createSelectedCard,
        options.shot || null,
      );
      if (!card) return;
      created += 1;
    }
    hmbUpdateSelectedAssetCard(card, asset, index, state, options.shot || null);
    const current = tray.children?.[index] || null;
    if (current !== card) {
      if (typeof tray.insertBefore === "function") tray.insertBefore(card, current);
      else tray.appendChild?.(card);
    }
  });
  if (!ordered.length && !tray.querySelector?.(".shot-link-notice") && !tray.querySelector?.(".tray-empty")) {
    const trayEmpty = hmbCreateSelectedAssetTrayEmpty(
      tray,
      state,
      options.createTrayEmpty,
    );
    if (trayEmpty) tray.appendChild?.(trayEmpty);
  }
  if (scrollLeft !== null) {
    try { tray.scrollLeft = scrollLeft; } catch (_error) {}
  }
  return { created, removed, retained };
}

export function hmbApplyImageAssetShotSourceOrderToDom(container, state, shotUuid) {
  const uuid = imageAssetUuid(shotUuid);
  const shot = (Array.isArray(state?.shot_routing?.shots) ? state.shot_routing.shots : [])
    .find((item) => imageAssetUuid(item?.shot_uuid) === uuid);
  if (!uuid || !shot) return false;
  const trays = [
    container?.querySelector?.("[data-shot-tray]"),
    ...Array.from(container?.querySelectorAll?.("[data-compact-shot-assets]") || []),
  ].filter((tray) => tray && imageAssetUuid(
    tray.getAttribute?.("data-shot-tray") || tray.getAttribute?.("data-compact-shot-assets"),
  ) === uuid);
  if (!trays.length) return false;
  trays.forEach((tray) => {
    const compact = Boolean(tray.getAttribute?.("data-compact-shot-assets"));
    const cards = Array.from(tray.querySelectorAll?.(compact ? "[data-compact-asset-key]" : "[data-selected-key]") || []);
    const cardsByUid = new Map(cards.map((card) => [
      clean(card.getAttribute?.("data-shot-source-uid")),
      card,
    ]));
    const orderedCards = shot.selected_source_uids
      .map((sourceUid) => cardsByUid.get(clean(sourceUid)))
      .filter(Boolean);
    orderedCards.forEach((card, index) => {
      const current = tray.children?.[index] || null;
      if (current !== card) {
        if (typeof tray.insertBefore === "function") tray.insertBefore(card, current);
        else tray.appendChild?.(card);
      }
      card.setAttribute?.("data-shot-uuid", uuid);
      card.setAttribute?.("aria-posinset", String(index + 1));
      card.setAttribute?.("aria-setsize", String(orderedCards.length));
      if (compact) card.setAttribute?.("data-compact-order", String(index + 1));
      const slot = card.querySelector?.(compact ? ".compact-shot-thumb > small" : ".slot");
      if (slot) slot.textContent = String(index + 1).padStart(2, "0");
    });
    // The expanded tray may be parked in a detached fragment in compact mode.
    // Rebuild it from the current Shot state on expansion, never its old order.
    if (compact) container.__hmbImageAssetExpandedDirty = true;
  });
  return [...shot.selected_source_uids];
}

function hmbImageAssetShotForDrag(state, shotUuid) {
  const uuid = imageAssetUuid(shotUuid);
  if (imageShotStatus(state, uuid)) return null;
  return (Array.isArray(state?.shot_routing?.shots) ? state.shot_routing.shots : [])
    .find((item) => imageAssetUuid(item?.shot_uuid) === uuid) || null;
}

function hmbImageAssetSelectedCardFromDragEvent(container, event) {
  const target = event?.target?.nodeType === 3 ? event.target.parentElement : event?.target;
  const card = target?.closest?.("[data-selected-key]") || target?.closest?.("[data-compact-asset-key]") || null;
  if (!card || (typeof container?.contains === "function" && !container.contains(card))) return null;
  const tray = card.closest?.("[data-shot-tray]") || card.closest?.("[data-compact-shot-assets]") || null;
  if (!tray || (typeof container?.contains === "function" && !container.contains(tray))) return null;
  return { card, tray, target };
}

function hmbClearImageAssetDropTargets(container) {
  hmbImageAssetDragCards(container, ".drop-target").forEach((card) => {
    card.classList?.remove?.("drop-target");
  });
}

function hmbImageAssetDragCards(container, suffix = "") {
  return [".selected-card", ".compact-shot-asset"].flatMap((selector) => (
    Array.from(container?.querySelectorAll?.(`${selector}${suffix}`) || [])
  ));
}

const IMAGE_ASSET_DRAG_CONTROL_SELECTOR = [
  "button",
  "input",
  "select",
  "textarea",
  "a",
  "[role='button']",
  "[contenteditable='true']",
  "[contenteditable='']",
].join(",");

export function hmbInstallImageAssetShotDragReorder(container, options = {}) {
  if (!container || typeof container.addEventListener !== "function") return () => {};
  const currentState = typeof options.currentState === "function" ? options.currentState : () => ({});
  const commitReorder = typeof options.commitReorder === "function" ? options.commitReorder : () => false;
  const listeners = [];
  const listen = (eventName, handler) => {
    if (typeof options.listen === "function") {
      options.listen(eventName, handler);
      return;
    }
    container.addEventListener(eventName, handler, true);
    listeners.push([eventName, handler]);
  };
  const releaseClickSuppression = () => {
    const release = () => { delete container.__hmbSuppressImageAssetCardClick; };
    if (typeof setTimeout === "function") setTimeout(release, 0);
    else Promise.resolve().then(release);
  };
  const clearCandidate = () => {
    const session = container.__hmbImageAssetDragSession;
    if (session && typeof session === "object") {
      session.targetUid = "";
      session.targetIndex = -1;
    }
    hmbClearImageAssetDropTargets(container);
  };
  const clearSession = () => {
    hmbClearImageAssetDropTargets(container);
    hmbImageAssetDragCards(container, ".dragging").forEach((card) => {
      card.classList?.remove?.("dragging");
      card.setAttribute?.("aria-grabbed", "false");
    });
    delete container.__hmbImageAssetDragSession;
    releaseClickSuppression();
  };
  const setCandidate = (entry, event) => {
    const session = container.__hmbImageAssetDragSession;
    const card = entry?.card || null;
    const targetUid = clean(card?.getAttribute?.("data-shot-source-uid"));
    const targetShotUuid = imageAssetUuid(card?.getAttribute?.("data-shot-uuid"));
    if (
      !session
      || !targetUid
      || targetUid === clean(session.sourceUid)
      || !targetShotUuid
      || targetShotUuid !== imageAssetUuid(session.shotUuid)
    ) {
      clearCandidate();
      return false;
    }
    const shot = hmbImageAssetShotForDrag(currentState(), targetShotUuid);
    const targetIndex = shot?.selected_source_uids.indexOf(targetUid) ?? -1;
    if (targetIndex < 0) {
      clearCandidate();
      return false;
    }
    event?.preventDefault?.();
    event?.stopPropagation?.();
    try { if (event?.dataTransfer) event.dataTransfer.dropEffect = "move"; } catch (_error) {}
    hmbClearImageAssetDropTargets(container);
    card.classList?.add?.("drop-target");
    session.targetUid = targetUid;
    session.targetIndex = targetIndex;
    return true;
  };
  const finalize = (reason) => {
    const session = container.__hmbImageAssetDragSession;
    if (!session || session.committed) return false;
    const shotUuid = imageAssetUuid(session.shotUuid);
    const shot = hmbImageAssetShotForDrag(currentState(), shotUuid);
    const sourceUid = clean(session.sourceUid);
    const targetUid = clean(session.targetUid);
    const sourceIndex = shot?.selected_source_uids.indexOf(sourceUid) ?? -1;
    const targetIndex = shot?.selected_source_uids.indexOf(targetUid) ?? -1;
    if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex) {
      clearSession();
      return false;
    }
    session.committed = true;
    const details = {
      reason: clean(reason),
      shotUuid,
      sourceUid,
      targetUid,
      sourceIndex,
      targetIndex,
    };
    // Drop and dragend are two completion routes for the same native gesture.
    // Clear the session first so a synchronous host echo/remount cannot publish
    // the same reorder twice. commitReorder owns the optimistic DOM order and
    // the single authoritative state publication.
    clearSession();
    return commitReorder(details) !== false;
  };

  const retainedSession = container.__hmbImageAssetDragSession;
  if (retainedSession) {
    hmbClearImageAssetDropTargets(container);
    const cards = [
      ...Array.from(container.querySelectorAll?.("[data-selected-key]") || []),
      ...Array.from(container.querySelectorAll?.("[data-compact-asset-key]") || []),
    ];
    const sourceCard = cards.find((card) => (
      clean(card.getAttribute?.("data-shot-source-uid")) === clean(retainedSession.sourceUid)
      && imageAssetUuid(card.getAttribute?.("data-shot-uuid")) === imageAssetUuid(retainedSession.shotUuid)
    ));
    const targetCard = cards.find((card) => (
      clean(card.getAttribute?.("data-shot-source-uid")) === clean(retainedSession.targetUid)
      && imageAssetUuid(card.getAttribute?.("data-shot-uuid")) === imageAssetUuid(retainedSession.shotUuid)
    ));
    if (sourceCard) {
      sourceCard.classList?.add?.("dragging");
      sourceCard.setAttribute?.("aria-grabbed", "true");
      targetCard?.classList?.add?.("drop-target");
    } else {
      clearSession();
    }
  }

  listen("dragstart", (event) => {
    const entry = hmbImageAssetSelectedCardFromDragEvent(container, event);
    const card = entry?.card || null;
    const sourceUid = clean(card?.getAttribute?.("data-shot-source-uid"));
    const shotUuid = imageAssetUuid(card?.getAttribute?.("data-shot-uuid"));
    const shot = hmbImageAssetShotForDrag(currentState(), shotUuid);
    const interactive = entry?.target?.closest?.(IMAGE_ASSET_DRAG_CONTROL_SELECTOR) || null;
    if (
      !card
      || card.getAttribute?.("draggable") !== "true"
      || interactive
      || !sourceUid
      || !shotUuid
      || !shot
      || shot.selected_source_uids.length < 2
      || !shot.selected_source_uids.includes(sourceUid)
    ) {
      event?.preventDefault?.();
      return;
    }
    container.__hmbImageAssetDragSession = {
      shotUuid,
      sourceUid,
      targetUid: "",
      targetIndex: -1,
      committed: false,
    };
    container.__hmbSuppressImageAssetCardClick = true;
    card.classList?.add?.("dragging");
    card.setAttribute?.("aria-grabbed", "true");
    event?.stopPropagation?.();
    try {
      if (event?.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData?.("text/plain", sourceUid);
      }
    } catch (_error) {}
  });
  listen("dragover", (event) => {
    if (!container.__hmbImageAssetDragSession) return;
    const entry = hmbImageAssetSelectedCardFromDragEvent(container, event);
    if (!setCandidate(entry, event)) clearCandidate();
  });
  listen("dragleave", (event) => {
    if (!container.__hmbImageAssetDragSession) return;
    const related = event?.relatedTarget || null;
    if (!related || typeof container.contains !== "function" || !container.contains(related)) clearCandidate();
  });
  listen("drop", (event) => {
    const session = container.__hmbImageAssetDragSession;
    if (!session) return;
    const entry = hmbImageAssetSelectedCardFromDragEvent(container, event);
    if (entry) setCandidate(entry, event);
    if (!clean(session.targetUid)) {
      clearSession();
      return;
    }
    event?.preventDefault?.();
    event?.stopPropagation?.();
    finalize("drop");
  });
  listen("dragend", () => {
    // Griptape can morph a selected card before bubble-phase drop is delivered.
    // The last valid capture-phase target remains authoritative for this drag.
    if (!finalize("dragend")) clearSession();
  });
  listen("click", (event) => {
    if (!container.__hmbSuppressImageAssetCardClick) return;
    const entry = hmbImageAssetSelectedCardFromDragEvent(container, event);
    if (!entry) return;
    event?.preventDefault?.();
    event?.stopPropagation?.();
    event?.stopImmediatePropagation?.();
  });

  return () => {
    listeners.forEach(([eventName, handler]) => {
      container.removeEventListener?.(eventName, handler, true);
    });
    hmbClearImageAssetDropTargets(container);
    hmbImageAssetDragCards(container, ".dragging").forEach((card) => {
      card.classList?.remove?.("dragging");
    });
    // Deliberately retain __hmbImageAssetDragSession: a normal host update
    // morphs this widget in-place and the replacement controller resumes it.
  };
}

export function hmbApplyImageAssetSelectionFeedback(container, state, options = {}) {
  if (!container || !state || !Array.isArray(state.assets)) return null;
  const shot = options.activeShot || activeImageAssetShot(state);
  const selected = Array.isArray(options.selectedAssets)
    ? options.selectedAssets
    : imageAssetShotAssets(state, shot);
  const selectedCount = selected.length;
  publishShotPreview(container, state.shot_routing, shot, selected);
  // Switching the active Shot leaves the master selection and its preview intact.
  if (!options.shotSwitch) {
    const master = selectedAssets(state);
    publishDirectPreview(container, state, master);
    state.status = {
      ...(state.status || {}),
      selected_count: master.length,
    };
  }
  const previousSelectedCount = Number(options.previousSelectedCount);
  const crossedSelectionLimit = Number.isFinite(previousSelectedCount) && (
    (previousSelectedCount < MAX_SHOT_IMAGES && selectedCount >= MAX_SHOT_IMAGES)
    || (previousSelectedCount >= MAX_SHOT_IMAGES && selectedCount < MAX_SHOT_IMAGES)
  );
  let cardScanCount = 0;
  const cardMap = options.cardByLibraryId instanceof Map
    ? options.cardByLibraryId
    : container.__hmbImageAssetCardByLibraryId;
  const updateVisibleCards = crossedSelectionLimit || options.lockChanged;
  if (Array.isArray(options.changedAssets) && !updateVisibleCards) {
    options.changedAssets.forEach((asset) => {
      const card = cardMap?.get?.(clean(asset?.asset_library_id));
      if (card && asset) hmbApplyImageAssetCardFeedback(card, asset, selectedCount, state, shot);
    });
  } else if (options.changedCard && options.changedAsset && !updateVisibleCards) {
    hmbApplyImageAssetCardFeedback(
      options.changedCard,
      options.changedAsset,
      selectedCount,
      state,
      shot,
    );
  } else {
    const assetsByLibraryId = options.assetsByLibraryId instanceof Map
      ? options.assetsByLibraryId
      : new Map(state.assets.map((asset) => [clean(asset.asset_library_id), asset]));
    const visibleCards = options.shotSwitch && cardMap instanceof Map
      ? cardMap
      : hmbIndexImageAssetGrid(container);
    visibleCards.forEach((card, key) => {
      cardScanCount += 1;
      const asset = assetsByLibraryId.get(key);
      if (asset) hmbApplyImageAssetCardFeedback(card, asset, selectedCount, state, shot);
    });
  }

  const trayCount = container.querySelector?.(".shot-panel.active .shot-panel-toggle em")
    || container.querySelector?.(".tray-head em");
  const countText = `${selectedCount}/${MAX_SHOT_IMAGES}`;
  if (trayCount && trayCount.textContent !== countText) trayCount.textContent = countText;
  const tray = container.querySelector?.("[data-shot-tray]") || container.querySelector?.(".tray-scroll");
  const trayResult = hmbReconcileImageAssetSelectionTray(tray, selected, state, {
    ...options,
    shot,
  });
  const selectedCardById = new Map();
  tray?.querySelectorAll?.("[data-selected-key]").forEach((card) => {
    const key = clean(card.getAttribute?.("data-selected-key"));
    if (key) selectedCardById.set(key, card);
  });
  container.__hmbImageAssetSelectedCardByLibraryId = selectedCardById;
  if (!options.shotSwitch && !state.error && !state.asset_registration_result?.message) {
    const status = container.querySelector?.(".toolbar-status strong");
    if (status) {
      status.textContent = hmbImageAssetDisplayStatus(state);
      status.setAttribute?.("title", hmbImageAssetDisplayStatusTitle(state));
    }
  }
  return { cardScanCount, selectedCount, tray: trayResult };
}

export function hmbApplyImageAssetShotSwitchFeedback(container, state, options = {}) {
  if (!container || !state) return false;
  const shot = options.activeShot || activeImageAssetShot(state);
  const root = container.querySelector?.(".hmb-image-assets");
  if (!shot || !root) return false;
  const compact = options.compact === true;
  const tab = compact ? "data-compact-shot-tab" : "data-shot-tab";
  const panelSelector = compact ? "[data-compact-shot-row]" : "[data-shot-panel]";
  const activePanel = root.querySelector?.(`[${tab}="${shot.shot_uuid}"]`)?.closest?.(panelSelector);
  if (!activePanel) return false;
  const previousPanel = root.querySelector?.(`${panelSelector}.active`);
  const updatePanel = (panel, active) => {
    if (!panel) return;
    panel.classList?.toggle?.("active", active);
    if (!compact) panel.classList?.toggle?.("collapsed", !active);
    panel.querySelector?.(`[${tab}]`)?.setAttribute?.(compact ? "aria-pressed" : "aria-expanded", String(active));
  };
  if (previousPanel !== activePanel) {
    updatePanel(previousPanel, false);
    updatePanel(activePanel, true);
  }
  const palette = hmbImageAssetShotPalette(shot.number);
  root.setAttribute?.("data-shot-number", String(shot.number));
  root.style?.setProperty?.("--active-shot-accent", palette.accent);
  root.style?.setProperty?.("--active-shot-rgb", palette.rgb);

  const assetsBySourceUid = options.assetsBySourceUid instanceof Map
    ? options.assetsBySourceUid
    : new Map(state.assets.map((asset) => [clean(asset.source_uid), asset]));
  const selected = imageAssetShotAssets(state, shot, assetsBySourceUid).filter(asset => asset.selected);
  if (compact) {
    publishShotPreview(container, state.shot_routing, shot, selected);
    container.__hmbImageAssetExpandedDirty = true;
    return true;
  }

  const tray = container.querySelector?.("[data-shot-tray]") || null;
  if (tray && tray.parentElement !== activePanel) {
    if (typeof activePanel.moveBefore === "function" && activePanel.isConnected && tray.isConnected) {
      activePanel.moveBefore(tray, null);
    } else {
      activePanel.appendChild?.(tray);
    }
    // The visible tray is reused, but link notices belong to its owning Shot.
    tray.querySelectorAll?.(".shot-link-notice").forEach(notice => notice.remove());
    if (shot.image_link_notices?.length) {
      tray.insertAdjacentHTML?.("beforeend", renderShotLinkNotices(shot, state));
    }
  }
  tray?.setAttribute?.("data-shot-tray", shot.shot_uuid);
  const previousUids = new Set(options.previousShot?.selected_source_uids || []);
  const nextUids = new Set(shot.selected_source_uids || []);
  const changedUids = new Set([
    ...[...previousUids].filter((uid) => !nextUids.has(uid)),
    ...[...nextUids].filter((uid) => !previousUids.has(uid)),
  ]);
  hmbApplyImageAssetSelectionFeedback(container, state, {
    assetsByLibraryId: options.assetsByLibraryId,
    cardByLibraryId: options.cardByLibraryId || container.__hmbImageAssetCardByLibraryId,
    changedAssets: [...changedUids].map((uid) => assetsBySourceUid.get(uid)).filter(Boolean),
    previousSelectedCount: previousUids.size,
    selectedAssets: selected,
    activeShot: shot,
    shotSwitch: true,
    lockChanged: imageShotStatus(state, options.previousShot?.shot_uuid)
      !== imageShotStatus(state, shot.shot_uuid),
  });
  return true;
}

function hmbCancelImageAssetSelectionJobHandles(job) {
  if (!job) return;
  if (job.fallbackTimer != null && typeof clearTimeout === "function") {
    try { clearTimeout(job.fallbackTimer); } catch (_error) {}
  }
  if (typeof cancelAnimationFrame === "function") {
    if (job.firstFrame != null) {
      try { cancelAnimationFrame(job.firstFrame); } catch (_error) {}
    }
  }
  job.fallbackTimer = null;
  job.firstFrame = null;
}

function hmbSettleImageAssetSelectionCommit(container, job, publish) {
  if (!container || !job || job.settled) return false;
  if (container.__hmbImageAssetSelectionCommitJob !== job) return false;
  const currentMountToken = Number(container.__hmbImageAssetMountToken) || 0;
  if (job.mountToken && currentMountToken !== job.mountToken) publish = false;
  job.settled = true;
  hmbCancelImageAssetSelectionJobHandles(job);
  delete container.__hmbImageAssetSelectionCommitJob;
  container.__hmbImageAssetSelectionCommitPending = false;
  if (!publish) return false;
  container.__hmbImageAssetSelectionCommitRunning = true;
  try {
    job.commit(job.token);
  } finally {
    container.__hmbImageAssetSelectionCommitRunning = false;
  }
  return true;
}

export function hmbCancelImageAssetSelectionCommit(container) {
  const job = container && container.__hmbImageAssetSelectionCommitJob;
  return hmbSettleImageAssetSelectionCommit(container, job, false);
}

export function hmbFlushImageAssetSelectionCommit(container) {
  const job = container && container.__hmbImageAssetSelectionCommitJob;
  return hmbSettleImageAssetSelectionCommit(container, job, true);
}

export function hmbScheduleImageAssetSelectionCommit(container, commit) {
  if (!container || typeof commit !== "function") return 0;
  const mountToken = Number(container.__hmbImageAssetMountToken) || 0;
  const queued = container.__hmbImageAssetSelectionCommitJob;
  if (queued && !queued.settled && queued.mountToken === mountToken) {
    // Every click already paints its feedback. Keep the first click's frame
    // and timer so the native graph also advances during a continuous burst.
    queued.commit = commit;
    return queued.token;
  }
  hmbCancelImageAssetSelectionCommit(container);
  const token = ++imageAssetSelectionCommitSequence;
  const job = {
    token,
    mountToken,
    commit,
    settled: false,
    firstFrame: null,
    fallbackTimer: null,
  };
  container.__hmbImageAssetSelectionCommitJob = job;
  container.__hmbImageAssetSelectionCommitPending = true;
  const run = () => hmbSettleImageAssetSelectionCommit(container, job, true);
  if (typeof setTimeout === "function") {
    // Selection feedback was applied by the input handler. Dispatch on the
    // next turn even when the editor throttles or suspends animation frames.
    job.fallbackTimer = setTimeout(run, 0);
  }
  if (typeof requestAnimationFrame === "function") {
    job.firstFrame = requestAnimationFrame(run);
  } else if (job.fallbackTimer == null) {
    run();
  }
  return token;
}

function displayWindowsPath(value) {
  const path = clean(value);
  return /^[A-Za-z]:\//.test(path) ? path.replaceAll("/", "\\") : path;
}

function registrationMainTypes(taxonomy) {
  return uniqueStrings(taxonomy?.image_main_type_choices).filter(
    (value) => value !== "Select Image Main Type",
  );
}

export function hmbImageAssetRegistrationSubTypes(taxonomy, sourceType) {
  const mapped = taxonomy?.image_sub_type_choices?.[clean(sourceType)];
  return uniqueStrings(Array.isArray(mapped) ? mapped : []).filter(Boolean);
}

export function hmbCreateImageAssetRegistrationDraft(asset, taxonomy = {}, state) {
  if (!asset?.registration_revision && !hmbImageAssetCanRegister(asset)) return null;
  const assetMainType = clean(asset.image_main_type);
  const assetSubType = clean(asset.image_sub_type);
  const sourceType = assetMainType !== "Select Image Main Type" ? assetMainType : "";
  const sourceKind = clean(asset.source_kind).toLowerCase() === "user" ? "user" : "project";
  const relativePath = clean(asset.relative_path).replaceAll("\\", "/");
  const lockedFolder = relativePath.includes("/")
    ? relativePath.slice(0, relativePath.lastIndexOf("/"))
    : ROOT_FOLDER_KEY;
  return {
    asset_library_id: clean(asset.asset_library_id),
    site_settings_revision: clean(state?.site_settings?.revision),
    source_kind: sourceKind,
    source_uid: clean(asset.source_uid),
    relative_path: relativePath,
    ...(asset.registration_revision ? {registration_revision: asset.registration_revision} : {}),
    target_folder: sourceKind === "project" ? lockedFolder : "",
    target_folder_confirmed: sourceKind === "project",
    ...(sourceKind === "user" ? {folder_picker_path: ""} : {}),
    image_name: (clean(asset.registration_default_name) || clean(asset.image_name)).slice(0, 256),
    asset_id: clean(asset.asset_id).slice(0, 256),
    image_main_type: sourceType,
    image_sub_type: assetSubType,
    custom_source_type: clean(asset.custom_source_type).slice(0, 256),
  };
}

export function hmbInstallImageAssetRegistrationBackdropDismissal(
  backdrop,
  closeRegistration,
  addListener = null,
) {
  if (!backdrop?.addEventListener || typeof closeRegistration !== "function") return () => {};
  const ownedListeners = [];
  const listen = typeof addListener === "function"
    ? addListener
    : (target, type, handler, options) => {
      target.addEventListener(type, handler, options);
      ownedListeners.push([target, type, handler, options]);
    };
  const dragThresholdSquared = 36;
  let gesture = null;
  const eventCoordinate = (event, key) => {
    const value = Number(event?.[key]);
    return Number.isFinite(value) ? value : null;
  };
  const gestureMatches = (event) => {
    if (!gesture) return false;
    if (gesture.family !== "pointer") return !String(event?.type || "").startsWith("pointer");
    return (
      String(event?.type || "").startsWith("pointer")
      && (gesture.pointerId == null || event?.pointerId == null || event.pointerId === gesture.pointerId)
    );
  };
  const updateGestureMovement = (event) => {
    if (!gestureMatches(event) || gesture.moved) return;
    const x = eventCoordinate(event, "clientX");
    const y = eventCoordinate(event, "clientY");
    if (x == null || y == null || gesture.startX == null || gesture.startY == null) return;
    const deltaX = x - gesture.startX;
    const deltaY = y - gesture.startY;
    if ((deltaX * deltaX) + (deltaY * deltaY) > dragThresholdSquared) gesture.moved = true;
  };
  const beginGesture = (event) => {
    const family = String(event?.type || "").startsWith("pointer") ? "pointer" : "mouse";
    // Ignore the compatibility mousedown that follows a PointerEvent. The
    // PointerEvent carries the stable pointerId needed to keep multitouch and
    // mixed-device sequences from completing one another.
    if (family === "mouse" && gesture?.family === "pointer") return;
    const button = Number(event?.button ?? 0);
    if (button !== 0 || event?.isPrimary === false) {
      gesture = null;
      return;
    }
    gesture = {
      family,
      pointerId: family === "pointer" && event?.pointerId != null ? event.pointerId : null,
      startedOnBackdrop: event?.target === backdrop,
      endedOnBackdrop: false,
      ended: false,
      moved: false,
      startX: eventCoordinate(event, "clientX"),
      startY: eventCoordinate(event, "clientY"),
    };
  };
  const endGesture = (event) => {
    if (!gestureMatches(event)) return;
    updateGestureMovement(event);
    gesture.endedOnBackdrop = event?.target === backdrop;
    gesture.ended = true;
  };
  const cancelGesture = () => {
    gesture = null;
  };
  const cancelMatchingGesture = (event) => {
    if (gestureMatches(event)) cancelGesture();
  };
  const activateBackdrop = (event) => {
    const shouldClose = (
      event?.target === backdrop
      && gesture?.startedOnBackdrop
      && gesture?.endedOnBackdrop
      && gesture?.ended
      && !gesture?.moved
    );
    cancelGesture();
    if (shouldClose) closeRegistration();
  };
  // A browser may target `click` at the nearest common ancestor when text
  // selection starts in an input and the pointer is released on the backdrop.
  // Both ends must therefore be the real backdrop surface. Capture phase keeps
  // this record reliable even when a form control stops its own pointer event.
  for (const type of ["pointerdown", "mousedown"]) {
    listen(backdrop, type, beginGesture, true);
  }
  for (const type of ["pointermove", "mousemove"]) {
    listen(backdrop, type, updateGestureMovement, true);
  }
  for (const type of ["pointerup", "mouseup"]) {
    listen(backdrop, type, endGesture, true);
  }
  listen(backdrop, "pointercancel", cancelMatchingGesture, true);
  listen(backdrop, "lostpointercapture", cancelMatchingGesture, true);
  listen(backdrop, "click", activateBackdrop);
  return () => {
    ownedListeners.forEach(([target, type, handler, options]) => {
      target.removeEventListener?.(type, handler, options);
    });
    ownedListeners.length = 0;
    cancelGesture();
  };
}

function registrationOptions(state, values, selected, placeholder) {
  return [
    `<option value="">${escapeHtml(placeholder)}</option>`,
    ...values.map((value) => (
      `<option value="${escapeHtml(value)}" ${value === selected ? "selected" : ""}>${escapeHtml(imageAssetTaxonomyLabel(state, value))}</option>`
    )),
  ].join("");
}

function registrationDraftIsComplete(draft) {
  return Boolean(
    clean(draft?.image_name)
    && clean(draft?.asset_id)
    && clean(draft?.image_main_type)
    && (
      draft?.source_kind !== "user"
      || (
        draft?.target_folder_confirmed
        && typeof draft.folder_picker_path !== "string"
        && clean(draft?.target_folder)
        && clean(draft?.target_folder) !== ROOT_FOLDER_KEY
      )
    )
  );
}

function registrationFolderContents(state, draft) {
  const text = (key) => escapeHtml(imageAssetText(state, key));
  const roots = new Map((state.site_settings?.links || []).map(link => [`site:${link.id}`, link.label]));
  roots.set(DEFAULT_FOLDER_KEY, "Ai_Ct_image");
  const folderLabel = (path) => {
    const [root, ...parts] = path.split("/");
    return path ? [roots.get(root) || root, ...parts].join(" / ") : imageAssetText(state, "registration_folder_root");
  };
  const current = draft.folder_picker_path;
  if (typeof current !== "string") {
    const selected = draft.target_folder_confirmed ? clean(draft.target_folder) : "";
    const display = selected && !selected.startsWith("site:") && selected !== DEFAULT_FOLDER_KEY ? `${DEFAULT_FOLDER_KEY}/${selected}` : selected;
    return `<button type="button" class="passport-folder-trigger" data-registration-folder-action="open" aria-expanded="false"><span>${display ? escapeHtml(folderLabel(display)) : text("select_project_folder")}</span><span aria-hidden="true">⌄</span></button>`;
  }

  const available = new Set(roots.keys());
  for (const folder of state.folders) {
    if (!folder || folder === ROOT_FOLDER_KEY || folder === DEFAULT_FOLDER_KEY) continue;
    const site = imageFolderSite(folder);
    const root = site === "hq" ? DEFAULT_FOLDER_KEY : `site:${site}`;
    const relative = site === "hq" ? folder : folder.slice(root.length + 1);
    if (!roots.has(root) || !relative || isUserImportFolder(relative)) continue;
    available.add(`${root}/${relative}`);
  }
  const prefix = current ? `${current}/` : "";
  const children = new Map();
  for (const folder of available) {
    if (!folder.startsWith(prefix) || folder === current) continue;
    const [name, descendant] = folder.slice(prefix.length).split("/", 2);
    const path = prefix + name;
    children.set(path, Boolean(descendant) || children.get(path) === true);
  }
  const selectCurrent = available.has(current)
    ? `<button type="button" class="passport-folder-here" data-registration-folder-action="choose" data-registration-folder-path="${escapeHtml(current)}">${text("registration_folder_choose")}</button>` : "";
  const rows = [...children].map(([path, hasChildren]) =>
    `<button type="button" data-registration-folder-action="${hasChildren || !current ? "enter" : "choose"}" data-registration-folder-path="${escapeHtml(path)}"><span>${escapeHtml(current ? path.slice(prefix.length) : roots.get(path))}</span>${hasChildren || !current ? '<span aria-hidden="true">›</span>' : ""}</button>`).join("");
  const heading = escapeHtml(folderLabel(current));
  return `<div class="passport-folder-nav">
    ${current ? `<button type="button" data-registration-folder-action="back" aria-label="${text("registration_folder_parent")}">‹</button>` : ""}
    <b title="${heading}">${heading}</b>
    <button type="button" data-registration-folder-action="close" aria-label="${text("registration_folder_close")}">&times;</button>
  </div><div class="passport-folder-list" role="group" aria-label="${heading}">
    ${selectCurrent}${rows || (!selectCurrent ? `<span>${text("registration_folder_empty")}</span>` : "")}
  </div>`;
}

function registrationFolderField(state, draft, externalImport) {
  if (!externalImport) return "";
  return (
    `<div class="passport-folder" data-registration-folder title="${escapeHtml(imageAssetText(state, "project_folder_select"))}">`
    + `<span>${escapeHtml(imageAssetText(state, "project_folder"))}</span>`
    + `<div class="passport-folder-controls">${registrationFolderContents(state, draft)}</div>`
    + "</div>"
  );
}

function renderRegistrationDialog(state, draft) {
  if (!draft) return "";
  const asset = state.assets.find(
    (item) => item.asset_library_id === clean(draft.asset_library_id),
  );
  const externalImport = asset?.source_kind === "user" && Number(asset?.import_index || 0) > 0;
  if (
    !asset
    || (draft.registration_revision
      ? draft.registration_revision !== asset.registration_revision
      : !hmbImageAssetCanRegister(asset))
  ) return "";
  const mainTypes = uniqueStrings([
    ...registrationMainTypes(state.taxonomy),
    clean(draft.image_main_type),
  ]).filter(Boolean);
  const subTypes = uniqueStrings([
    ...hmbImageAssetRegistrationSubTypes(state.taxonomy, draft.image_main_type),
    clean(draft.image_sub_type),
  ]).filter(Boolean);
  const customMainType = draft.image_main_type === "Custom / Context" && draft.image_sub_type === "Custom"
    ? `<label><span>${escapeHtml(imageAssetText(state, "custom_main_type"))}</span><input data-registration-field="custom_source_type" maxlength="256" value="${escapeHtml(draft.custom_source_type)}"/></label>`
    : "";
  const taxonomyMeaning = imageAssetTaxonomyMeaning(
    state,
    draft.image_main_type,
    draft.image_sub_type,
  );
  const thumbnailSource = imageSource(asset);
  const thumbnailFailed = !thumbnailSource && hmbImageAssetThumbnailFailed(asset);
  return `
    <div class="asset-registration-backdrop nowheel" data-registration-backdrop popover="manual">
      <section class="asset-passport" role="dialog" aria-modal="true" aria-labelledby="asset-registration-title">
        <header class="passport-head" data-hmb-popup-header>
          <div><small>${escapeHtml(imageAssetText(state, "hmb_project_asset"))}</small><h2 id="asset-registration-title">${escapeHtml(imageAssetText(state, draft.registration_revision ? "edit_asset" : "asset_passport"))}</h2></div>
          <button type="button" data-registration-cancel aria-label="${escapeHtml(imageAssetText(state, "close_registration"))}">&times;</button>
        </header>
        <div class="passport-photo ${thumbnailSource ? "" : thumbnailFailed ? "fallback thumbnail-failed" : "fallback thumbnail-loading"}" data-thumbnail-loading="${thumbnailSource || thumbnailFailed ? "false" : "true"}" data-thumbnail-failed="${thumbnailFailed ? "true" : "false"}">${thumbnailImageMarkup(asset, state)}</div>
        <div class="passport-file"><b>${escapeHtml(imageFolderDisplayPath(state, asset.relative_path || asset.path || asset.media_ref_kind))}</b><span>${asset.width && asset.height ? `${asset.width} × ${asset.height}` : escapeHtml(imageAssetText(state, "metadata_pending"))}</span></div>
        <div class="passport-fields">
          ${registrationFolderField(state, draft, externalImport)}
          <label><span>${escapeHtml(imageAssetText(state, "final_image_name"))}</span><input data-registration-field="image_name" maxlength="256" value="${escapeHtml(draft.image_name)}"/></label>
          <label><span>${escapeHtml(imageAssetText(state, "asset_id"))}</span><input data-registration-field="asset_id" maxlength="256" value="${escapeHtml(draft.asset_id)}"/></label>
          <label><span>${escapeHtml(imageAssetText(state, "main_type_label"))}</span><select data-registration-main>${registrationOptions(state, mainTypes, draft.image_main_type, imageAssetText(state, "select_main_type"))}</select></label>
           ${customMainType}
           <label><span>${escapeHtml(imageAssetText(state, "sub_type_label"))}</span><select data-registration-sub ${draft.image_main_type ? "" : "disabled"}>${registrationOptions(state, subTypes, draft.image_sub_type, imageAssetText(state, "select_sub_type"))}</select></label>
          <div class="passport-taxonomy-contract" ${taxonomyMeaning ? "" : "hidden"}><small>${escapeHtml(imageAssetText(state, "taxonomy_contract"))}</small><span>${escapeHtml(taxonomyMeaning)}</span></div>
         </div>
        <div role="status" data-registration-status>${escapeHtml(draft.save_message || "")}</div>
        <footer class="passport-actions">
          <button type="button" data-registration-cancel>${escapeHtml(imageAssetText(state, "cancel"))}</button>
          ${draft.registration_revision ? `<button type="button" data-registration-delete ${draft.saving ? "disabled" : ""}>${escapeHtml(imageAssetText(state, "delete_asset_registration"))}</button>` : ""}
          ${externalImport && state.image_bash_active && state.image_bash_workspace?.workspace_id ? `<button type="button" data-registration-bash-add ${draft.bash_pending || state.image_bash_workspace.instances.length >= MAX_SELECTED_IMAGES ? "disabled" : ""}>HMBImageBash에 추가</button>` : ""}
          <button type="button" class="passport-register" data-registration-submit ${registrationDraftIsComplete(draft) && !draft.bash_pending && !draft.saving ? "" : "disabled"}>${escapeHtml(draft.registration_revision ? (state.language === "ko" ? "저장" : "Save") : imageAssetText(state, "register_asset"))}</button>
        </footer>
      </section>
    </div>
  `;
}

function imageAssetRefreshReviewKey(review) {
  return review?.request_id
    ? JSON.stringify([clean(review.project_root).toLowerCase(), review.project_id, review.request_id])
    : "";
}

export function hmbImageAssetRefreshCleanupEligible(state, review = state?.asset_refresh_review) {
  return Boolean(
    review?.request_id
    && review.status === "review"
    && review.safe_to_clean === true
    && review.missing_count > 0
    && clean(review.project_root).toLowerCase() === clean(state?.project_root).toLowerCase()
    && clean(review.project_id) === clean(state?.project_id),
  );
}

export function hmbSyncImageAssetRefreshReview(container, state) {
  if (!container) return null;
  const review = state?.asset_refresh_review;
  const key = imageAssetRefreshReviewKey(review);
  if (
    !key
    || clean(review.project_root).toLowerCase() !== clean(state?.project_root).toLowerCase()
    || clean(review.project_id) !== clean(state?.project_id)
  ) {
    delete container.__hmbImageAssetRefreshReviewOpen;
    delete container.__hmbImageAssetRefreshCleanupPending;
    return null;
  }
  const seen = container.__hmbImageAssetRefreshReviewsSeen ||= new Set();
  if (!seen.has(key)) {
    seen.add(key);
    while (seen.size > 64) seen.delete(seen.values().next().value);
    container.__hmbImageAssetRefreshReviewOpen = key;
    delete container.__hmbImageAssetRefreshReviewError;
  }
  if (
    container.__hmbImageAssetRefreshCleanupPending !== key
    || review.status !== "review"
  ) delete container.__hmbImageAssetRefreshCleanupPending;
  if (review.status !== "review") {
    delete container.__hmbImageAssetRefreshReviewError;
  }
  // Dismissal is local UI state. A thumbnail echo or the completion of an
  // already-dismissed report must not reopen that report or write a command.
  if (container.__hmbImageAssetRefreshReviewOpen !== key) return null;
  return {
    review,
    busy: container.__hmbImageAssetRefreshCleanupPending === key,
    error: clean(container.__hmbImageAssetRefreshReviewError),
  };
}

export function hmbRenderImageAssetRefreshReview(state, view) {
  if (!view?.review?.request_id) return "";
  const { review, busy } = view;
  const label = (key) => escapeHtml(imageAssetText(state, key));
  const paths = (items) => items.length
    ? `<ul>${items.map((path) => `<li>${escapeHtml(path)}</li>`).join("")}</ul>`
    : `<p>${label("refresh_none")}</p>`;
  const canClean = hmbImageAssetRefreshCleanupEligible(state, review) && !busy && !state.scan_busy;
  const folders = review.folders || [];
  return `<div class="asset-registration-backdrop asset-refresh-backdrop nodrag nopan nowheel" data-refresh-review-backdrop popover="manual">
    <section class="asset-passport asset-refresh-review" role="dialog" aria-modal="true" aria-label="${label("refresh_review")}" ${busy ? 'aria-busy="true"' : ""}>
      <header class="passport-head" data-hmb-popup-header><div><small>${label("project")} · ${escapeHtml(review.project_id)}</small><h2>${label("refresh_review")}</h2></div><button type="button" data-refresh-review-cancel aria-label="${label("refresh_close")}">&times;</button></header>
      <div class="refresh-review-body">
        <p class="refresh-review-root">${escapeHtml(review.project_root)}</p>
        <p>${label("registered")}: ${review.registered_count} · ${label("refresh_files")}: ${review.file_count}</p>
        ${review.status === "cleaned" ? `<p role="status">${label("refresh_cleaned")}: ${review.cleaned_count}</p>${review.backup_path && folders.length < 2 ? `<p>${label("refresh_backup")}: <span class="refresh-review-path">${escapeHtml(review.backup_path)}</span></p>` : ""}` : ""}
        ${folders.length > 1 ? `<h3>${label("refresh_folders")}</h3><ul>${folders.map(folder => `
          <li title="${escapeHtml(folder.project_root)}"><strong>${escapeHtml(folder.label)}</strong> ·
            ${label("registered")}: ${folder.registered_count} · ${label("refresh_files")}: ${folder.file_count} · ${label("refresh_missing")}: ${folder.missing_count}
            ${folder.cleaned_count ? ` · ${label("refresh_cleaned")}: ${folder.cleaned_count}` : ""}
            ${folder.backup_path ? `<div>${label("refresh_backup")}: <span class="refresh-review-path">${escapeHtml(folder.backup_path)}</span></div>` : ""}</li>`).join("")}</ul>` : ""}
        ${view.error || review.error ? `<p class="refresh-review-error" role="alert">${escapeHtml(imageAssetErrorText(state, view.error || review.error))}</p>` : ""}
        ${review.status === "review" && !review.safe_to_clean ? `<p class="refresh-review-error">${label("refresh_unsafe")}</p>` : ""}
        <h3>${label("refresh_missing")}: ${review.missing_count}</h3><p>${label("refresh_missing_hint")}</p>${paths(review.missing_paths)}
        <h3>${label("refresh_unregistered")}: ${review.unregistered_count}</h3><p>${label("refresh_unregistered_hint")}</p>${paths(review.unregistered_paths)}
        ${review.status === "review" && review.missing_count ? `<p class="refresh-review-confirm">${label("refresh_confirm_hint")}</p>` : ""}
        ${busy ? `<p role="status">${label("refresh_cleaning")}</p>` : ""}
      </div>
      <footer class="passport-actions"><button type="button" data-refresh-review-cancel>${label(review.status === "review" ? "cancel" : "close")}</button>${review.status === "review" ? `<button type="button" class="passport-register" data-refresh-cleanup-confirm ${canClean ? "" : "disabled"}>${label(busy ? "refresh_cleaning" : "refresh_confirm")}</button>` : ""}</footer>
    </section>
  </div>`;
}

function hmbSetImageAssetRefreshReviewInert(container, active) {
  const root = container.querySelector?.(".hmb-image-assets");
  root?.querySelectorAll?.("[data-refresh-review-inert]").forEach((element) => {
    element.removeAttribute?.("inert");
    element.removeAttribute?.("aria-hidden");
    element.removeAttribute?.("data-refresh-review-inert");
  });
  if (!active) return;
  for (const selector of [".top", "[data-library-expanded]", "[data-library-compact-summary]"]) {
    const element = root?.querySelector?.(selector);
    element?.setAttribute?.("inert", "");
    element?.setAttribute?.("aria-hidden", "true");
    element?.setAttribute?.("data-refresh-review-inert", "");
  }
}

export function hmbPatchImageAssetRefreshReview(container, state, view) {
  const root = container.querySelector?.(".hmb-image-assets");
  if (!root) return false;
  const current = root.querySelector?.("[data-refresh-review-backdrop]");
  const ownerDocument = root.ownerDocument || container.ownerDocument;
  if (view && ownerDocument?.createElement) {
    const template = ownerDocument.createElement("template");
    template.innerHTML = hmbRenderImageAssetRefreshReview(state, view).trim();
    const desired = template.content?.firstElementChild;
    if (current && desired) hmbPatchImageAssetElement(current, desired);
    else if (desired) root.appendChild?.(desired);
  } else current?.remove?.();
  hmbSetImageAssetRefreshReviewInert(container, Boolean(view));
  return true;
}

function hmbOpenImageAssetPassport(backdrop) {
  // Keep the widget's listeners while escaping the transformed canvas and its clipping.
  if (backdrop?.isConnected && backdrop.showPopover && !backdrop.matches(":popover-open")
      && hmbImageAssetMountIsVisible(backdrop.parentElement)) {
    backdrop.showPopover();
  }
  const dialog = backdrop?.querySelector?.(".asset-passport");
  if (dialog) globalThis.__hmbStylePopupHeader?.(dialog.querySelector(".passport-head"), dialog);
}

export function hmbInstallImageAssetRefreshReviewEvents(container, state, props, remount) {
  container.__hmbImageAssetRefreshReviewCleanup?.();
  delete container.__hmbImageAssetRefreshReviewCleanup;
  const backdrop = container.querySelector("[data-refresh-review-backdrop]");
  if (!backdrop) return;
  hmbOpenImageAssetPassport(backdrop);
  const listeners = [];
  const on = (target, type, handler, options) => {
    if (!target?.addEventListener) return;
    target.addEventListener(type, handler, options);
    listeners.push([target, type, handler, options]);
  };
  container.__hmbImageAssetRefreshReviewCleanup = () => {
    listeners.forEach(([target, type, handler, options]) => target.removeEventListener?.(type, handler, options));
  };
  const currentState = () => container.__hmbImageAssetLatestState || state;
  const close = () => {
    delete container.__hmbImageAssetRefreshReviewOpen;
    delete container.__hmbImageAssetRefreshReviewError;
    remount(currentState());
    container.querySelector("[data-project-reload]")?.focus?.();
  };
  container.querySelectorAll("[data-refresh-review-cancel]").forEach((button) => {
    on(button, "click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      close();
    });
  });
  hmbInstallImageAssetRegistrationBackdropDismissal(backdrop, close, on);
  for (const type of ["click", "dblclick", "pointerdown", "mousedown", "pointerup", "mouseup", "wheel"]) {
    on(backdrop, type, (event) => event.stopPropagation(), type === "wheel" ? { passive: true } : undefined);
  }
  on(backdrop, "keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const buttons = Array.from(backdrop.querySelectorAll("button:not([disabled])"));
    if (!buttons.length) return;
    const active = typeof document !== "undefined" ? document.activeElement : null;
    const index = buttons.indexOf(active);
    if (event.shiftKey && index <= 0) {
      event.preventDefault();
      buttons[buttons.length - 1].focus?.();
    } else if (!event.shiftKey && (index < 0 || index >= buttons.length - 1)) {
      event.preventDefault();
      buttons[0].focus?.();
    }
  });
  const displayedReviewKey = imageAssetRefreshReviewKey(state.asset_refresh_review);
  on(container.querySelector("[data-refresh-cleanup-confirm]"), "click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    state = currentState();
    const key = imageAssetRefreshReviewKey(state.asset_refresh_review);
    if (
      !hmbImageAssetRefreshCleanupEligible(state)
      || state.scan_busy
      || container.__hmbImageAssetRefreshCleanupPending
      || displayedReviewKey !== key
      || container.__hmbImageAssetRefreshReviewOpen !== key
    ) return;
    container.__hmbImageAssetRefreshCleanupPending = key;
    delete container.__hmbImageAssetRefreshReviewError;
    const baseline = remount(state);
    const commandState = normalizeState(baseline);
    commandState.asset_cleanup_request = { request_id: commandState.asset_refresh_review.request_id };
    const published = emit(props, commandState, container, (error) => {
      if (container.__hmbImageAssetRefreshCleanupPending !== key) return;
      delete container.__hmbImageAssetRefreshCleanupPending;
      container.__hmbImageAssetRefreshReviewError = clean(error?.message || error)
        || imageAssetText(currentState(), "transport_failed");
      remount(currentState());
    });
    // The command belongs only to this publication. Never replay it through a
    // later language/selection/thumbnail update, or replace a synchronous
    // authoritative completion with the pre-cleanup review.
    published.asset_cleanup_request = {};
    delete container.__hmbImageAssetCanonicalSerialization;
    if (container.__hmbImageAssetLatestState === baseline) {
      state = published;
      container.__hmbImageAssetLatestState = state;
    }
  });
}

function renderImageBashWorkspace(state, compact = false) {
  const workspace = state.image_bash_workspace;
  if (!workspace?.workspace_id) return "";
  const active = Boolean(state.image_bash_active), rows = hmbImageBashWorkspaceAssets(state);
  const cards = rows.map(({ instance_id: id, source_uid: sourceUid, asset }, index) => {
    const name = clean(asset?.image_name) || clean(asset?.asset_id) || sourceUid;
    return `<article class="${compact ? "compact-shot-asset" : "selected-card"} image-bash-card ${asset ? "" : "missing"}" data-image-bash-instance="${escapeHtml(id)}" data-image-bash-source="${escapeHtml(sourceUid)}" data-image-bash-asset-key="${escapeHtml(asset?.asset_library_id || "")}" draggable="true" role="listitem" aria-posinset="${index + 1}" aria-setsize="${rows.length}" title="${escapeHtml(name)}"><div class="selected-card-top"><strong class="slot">${String(index + 1).padStart(2, "0")}</strong><div class="selected-actions"><button type="button" data-image-bash-duplicate="${id}" aria-label="Duplicate image" title="${imageAssetLanguage(state) === "ko" ? "이미지 인스턴스 복제" : "Duplicate image instance"}" ${rows.length >= MAX_SELECTED_IMAGES ? "disabled" : ""}>⧉</button><button type="button" data-image-bash-remove="${id}" aria-label="Remove image instance">×</button></div></div><div class="selected-card-body">${asset ? thumbnailHtml(asset, "selected-thumb", state) : '<span class="image-bash-missing">이미지 연결 확인 필요</span>'}</div>${compact ? `<b>${escapeHtml(name)}</b>` : ""}</article>`;
  }).join("");
  const tray = active || compact ? `<div class="${compact ? "compact-shot-assets" : "tray-scroll"}" data-image-bash-tray="${workspace.workspace_id}" role="list">${cards || `<div class="tray-empty">${imageAssetLanguage(state) === "ko" ? "라이브러리 이미지를 클릭하여 추가하세요. 같은 이미지는 복제 버튼으로 추가하세요." : "Click library images to add them. Use Duplicate for another copy."}</div>`}</div>` : "";
  return `<section class="${compact ? "compact-shot-row" : "shot-panel"} image-bash-panel ${active ? "active" : "collapsed"}" data-image-bash-panel="${workspace.workspace_id}" style="--shot-accent:#22d3ee;--shot-rgb:34,211,238"><header class="shot-panel-head"><button type="button" class="shot-panel-toggle" data-image-bash-tab aria-expanded="${active}"><small>IB</small><b>HMBImageBash</b><span>${escapeHtml(imageAssetText(state, "selected_images"))}</span><em>${rows.length}/${MAX_SELECTED_IMAGES}</em><i>REMOTE</i></button></header>${tray}</section>`;
}

function imageShotAddButton(state, number, compact = false) {
  if (number !== 1) return "";
  const title = imageAssetLanguage(state) === "ko"
    ? "샷 관리 · 추가·삭제 · 순서 변경 · 묶음 구성" : "Manage shots · Add, remove, reorder or group shots";
  return `<button type="button" class="shot-add" ${compact ? "data-compact-shot-add" : "data-shot-add"} title="${escapeHtml(title)}">± Shot</button>`;
}

function renderImageAssetShotStack(state) {
  const routing = ensureImageAssetShotRouting(state);
  const active = routing.shots.find((shot) => shot.shot_uuid === routing.active_shot_uuid)
    || routing.shots[0];
  const isKorean = imageAssetLanguage(state) === "ko";
  return `<section class="shot-stack" data-shot-stack data-channel="${escapeHtml(routing.channel_uuid)}">${routing.shots.map((shot) => {
    const isActive = !state.image_bash_active && shot.shot_uuid === active.shot_uuid;
    const palette = hmbImageAssetShotPalette(shot.number);
    const shotAssets = imageAssetShotAssets(state, shot);
    const number = String(shot.number).padStart(2, "0");
    const addButton = imageShotAddButton(state, shot.number);
    const tray = isActive
      ? `<div class="tray-scroll" data-shot-tray="${escapeHtml(shot.shot_uuid)}">${shotAssets.map((asset, index) => renderSelectedCard(asset, index, shotAssets, state, shot)).join("") + renderShotLinkNotices(shot, state) || `<div class="tray-empty">${escapeHtml(imageAssetText(state, "tray_empty"))}</div>`}</div>`
      : "";
    return `<section class="shot-panel ${isActive ? "active" : "collapsed"}" data-shot-panel data-render-locked="${!!imageShotStatus(state, shot.shot_uuid)}" data-shot-number="${shot.number}" data-shot-uuid="${escapeHtml(shot.shot_uuid)}" style="--shot-accent:${palette.accent};--shot-rgb:${palette.rgb}">
      <header class="shot-panel-head">
        <button type="button" class="shot-panel-toggle" data-shot-tab="${escapeHtml(shot.shot_uuid)}" aria-expanded="${isActive ? "true" : "false"}" title="${escapeHtml(isKorean ? "클릭하여 Shot 열기" : "Open Shot")}">
          <small ${imageShotCheckAttributes(state, shot.shot_uuid)}>${number}</small><b data-shot-name>${escapeHtml(shot.name)}${imageShotBadge(state, shot.shot_uuid)}</b><span>${escapeHtml(imageAssetText(state, "selected_images"))}</span><em>${shotAssets.length}/${MAX_SHOT_IMAGES}</em><i>REMOTE</i>
        </button>${addButton}
      </header>${tray}
    </section>`;
  }).join("")}${renderImageBashWorkspace(state)}</section>`;
}

export function hmbImageAssetCompactShotRows(state) {
  const routing = ensureImageAssetShotRouting(state);
  if (!routing) return [];
  // One ephemeral index per projection, not five full-catalog scans/sorts.
  // Never cache by array identity: selection is intentionally mutated in place.
  const selectedByUid = new Map(selectedAssets(state).map((asset) => [clean(asset.source_uid), asset]));
  return routing.shots.slice(0, MAX_IMAGE_ASSET_SHOTS).map((shot) => ({
    shot_uuid: shot.shot_uuid,
    number: shot.number,
    name: shot.name,
    active: !state.image_bash_active && shot.shot_uuid === routing.active_shot_uuid,
    palette: hmbImageAssetShotPalette(shot.number),
    image_link_notices: shot.image_link_notices,
    assets: imageAssetShotAssets(state, shot, selectedByUid).map((asset, index) => ({
      ...asset,
      order: index + 1,
    })),
  }));
}

function renderImageAssetCompactAsset(asset, index, shotUuid, count, locked = false, state) {
  const sourceUid = clean(asset?.source_uid);
  const key = sourceUid || clean(asset?.asset_library_id) || `compact-${index}`;
  const name = clean(asset?.image_name) || clean(asset?.asset_id) || `Image ${index + 1}`;
  const source = imageSource(asset || {});
  const failed = !source && hmbImageAssetThumbnailFailed(asset);
  const media = source
    ? `<img data-hmb-compact-src="${escapeHtml(source)}" alt="" draggable="false" loading="lazy" decoding="async" fetchpriority="low"/>`
    : `<span class="compact-shot-placeholder" aria-hidden="true">${imageAssetThumbnailFallbackMarkup(asset, state)}</span>`;
  return `<article class="compact-shot-asset ${source ? "" : failed ? "thumbnail-failed" : "thumbnail-loading"}" draggable="${!locked}" aria-grabbed="false" role="listitem" aria-posinset="${index + 1}" aria-setsize="${count}" data-thumbnail-loading="${source || failed ? "false" : "true"}" data-thumbnail-failed="${failed ? "true" : "false"}" data-compact-asset-key="${escapeHtml(key)}" data-shot-source-uid="${escapeHtml(sourceUid)}" data-shot-uuid="${escapeHtml(shotUuid)}" data-compact-order="${index + 1}" title="${escapeHtml(name)}">
      <div class="compact-shot-thumb">${media}<small>${String(index + 1).padStart(2, "0")}</small></div>
      <b>${escapeHtml(name)}</b>
    </article>`;
}

function renderImageAssetCompactShotRow(state, row) {
  const assets = Array.isArray(row?.assets) ? row.assets.slice(0, MAX_SHOT_IMAGES) : [];
  return `<article class="compact-shot-row ${row.active ? "active" : ""}" data-render-locked="${!!imageShotStatus(state, row.shot_uuid)}" data-compact-shot-row="${escapeHtml(row.shot_uuid)}" data-shot-number="${row.number}" style="--shot-accent:${row.palette.accent};--shot-rgb:${row.palette.rgb}">
      <header class="compact-shot-head"><small ${imageShotCheckAttributes(state, row.shot_uuid)}>${String(row.number).padStart(2, "0")}</small><button type="button" data-compact-shot-tab="${escapeHtml(row.shot_uuid)}" aria-pressed="${row.active}"><b data-compact-shot-name>${escapeHtml(row.name)}${imageShotBadge(state, row.shot_uuid)}</b></button><span>${escapeHtml(imageAssetText(state, "selected_images"))}</span><em data-compact-shot-count>${assets.length}/${MAX_SHOT_IMAGES}</em><i>REMOTE</i>${imageShotAddButton(state, row.number, true)}</header>
      <div class="compact-shot-assets ${assets.length ? "" : "empty"}" role="list" data-compact-shot-assets="${escapeHtml(row.shot_uuid)}">${assets.map((asset, index) => renderImageAssetCompactAsset(asset, index, row.shot_uuid, assets.length, imageShotStatus(state, row.shot_uuid), state)).join("") + renderShotLinkNotices(row, state) || `<span class="compact-shot-empty">${escapeHtml(imageAssetText(state, "tray_empty"))}</span>`}</div>
    </article>`;
}

export function hmbRenderImageAssetCompactSummary(state) {
  const rows = hmbImageAssetCompactShotRows(state);
  return `<section class="library-compact-summary" data-library-compact-summary hidden aria-label="HMBImageAssetLibrary Shot summary">${rows.map(
    (row) => renderImageAssetCompactShotRow(state, row),
  ).join("")}${renderImageBashWorkspace(state, true)}</section>`;
}

function hmbPatchImageAssetThumbnailFragment(current, markup) {
  const ownerDocument = current?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (!current || !ownerDocument?.createElement) return false;
  const template = ownerDocument.createElement("template");
  template.innerHTML = String(markup || "").trim();
  const desired = template.content?.firstElementChild;
  return Boolean(desired && hmbPatchImageAssetElement(current, desired));
}

function hmbIndexImageAssetGrid(root) {
  const cards = new Map();
  root.querySelectorAll?.("[data-asset-key]").forEach((card) => {
    const key = clean(card.getAttribute?.("data-asset-key"));
    if (key) cards.set(key, card);
  });
  return cards;
}

function hmbRebuildImageAssetIndexes(container, state) {
  if (!container || !state) return false;
  const assetsById = new Map();
  const assetsBySourceUid = new Map();
  const selected = [];
  state.assets.forEach((asset) => {
    const assetId = clean(asset.asset_library_id);
    const sourceUid = clean(asset.source_uid);
    if (assetId) assetsById.set(assetId, asset);
    if (sourceUid) assetsBySourceUid.set(sourceUid, asset);
    if (asset.selected) selected.push(asset);
  });
  const selectedById = new Map();
  const compactById = new Map();
  const bashById = new Map();
  container.querySelectorAll?.("[data-selected-key]").forEach((card) => {
    const key = clean(card.getAttribute?.("data-selected-key"));
    if (key) selectedById.set(key, card);
  });
  container.querySelectorAll?.("[data-compact-asset-key]").forEach((card) => {
    const sourceUid = clean(card.getAttribute?.("data-shot-source-uid"));
    const assetId = clean(assetsBySourceUid.get(sourceUid)?.asset_library_id);
    if (!assetId) return;
    const cards = compactById.get(assetId) || [];
    cards.push(card);
    compactById.set(assetId, cards);
  });
  container.querySelectorAll?.("[data-image-bash-asset-key]").forEach((card) => {
    const assetId = clean(card.getAttribute?.("data-image-bash-asset-key"));
    if (!assetId) return;
    const cards = bashById.get(assetId) || [];
    cards.push(card);
    bashById.set(assetId, cards);
  });
  container.__hmbImageAssetByLibraryId = assetsById;
  container.__hmbImageAssetBySourceUid = assetsBySourceUid;
  // Host updates include Standard LoadImage wires and restored workspaces.
  // Reuse the index this paint already built, including non-visible Shot rows.
  const routing = state.shot_routing;
  retireShotPreviews(container, routing, hmbImageAssetWidgetLease(state));
  let incomplete = false;
  for (const shot of routing?.shots || []) {
    const assets = shot.selected_source_uids.map(uid => assetsBySourceUid.get(uid));
    // New edits clear both hashes. An SDK-authored complete snapshot carries
    // a hash even when verification rejected one of the originally chosen files.
    const rejected = Boolean(shot.media_sha256) && shot.media_count !== assets.length;
    incomplete ||= rejected;
    // A catalog or folder error can coexist with valid selected images.
    // Only the verification result for this Shot can retract its preview.
    if (assets.every(Boolean)) publishShotPreview(container, routing, shot, assets, "shot", rejected);
  }
  publishDirectPreview(container, state, selected.sort((left, right) => left.selection_order - right.selection_order), incomplete);
  container.__hmbImageAssetIndexedState = state;
  container.__hmbImageAssetIndexedAssets = state.assets;
  container.__hmbImageAssetCardByLibraryId = hmbIndexImageAssetGrid(container);
  container.__hmbImageAssetSelectedCardByLibraryId = selectedById;
  container.__hmbImageAssetCompactCardsByLibraryId = compactById;
  container.__hmbImageAssetBashCardsByLibraryId = bashById;
  return true;
}

export function hmbPatchImageAssetThumbnailMedia(container, state, assetLibraryIds) {
  if (!container || !state) return 0;
  const changed = new Set(uniqueStrings(assetLibraryIds));
  if (!changed.size) return 0;
  if (!(container.__hmbImageAssetByLibraryId instanceof Map)) {
    hmbRebuildImageAssetIndexes(container, state);
  }
  const assetsById = container.__hmbImageAssetByLibraryId;
  let patched = 0;
  changed.forEach(assetLibraryId => {
    const asset = assetsById.get(assetLibraryId);
    if (!asset) return;
    const cards = container.__hmbImageAssetBashCardsByLibraryId?.get(assetLibraryId) || [];
    cards.forEach(card => {
      const thumbnail = card.querySelector?.(".selected-thumb");
      if (thumbnail && hmbPatchImageAssetThumbnailFragment(thumbnail, thumbnailHtml(asset, "selected-thumb", state))) patched += 1;
    });
  });
  changed.forEach((assetLibraryId) => {
    const asset = assetsById.get(assetLibraryId);
    const card = container.__hmbImageAssetCardByLibraryId?.get(assetLibraryId);
    const thumbnail = card?.querySelector?.(".asset-thumb");
    if (!asset || !thumbnail) return;
    if (hmbPatchImageAssetThumbnailFragment(thumbnail, assetThumbnailHtml(asset, state))) {
      patched += 1;
    }
  });
  changed.forEach((assetLibraryId) => {
    const asset = assetsById.get(assetLibraryId);
    const card = container.__hmbImageAssetSelectedCardByLibraryId?.get(assetLibraryId);
    const thumbnail = card?.querySelector?.(".selected-thumb");
    if (!asset || !thumbnail) return;
    if (hmbPatchImageAssetThumbnailFragment(
      thumbnail,
      thumbnailHtml(asset, "selected-thumb", state),
    )) patched += 1;
  });
  changed.forEach((assetLibraryId) => {
    const asset = assetsById.get(assetLibraryId);
    const cards = container.__hmbImageAssetCompactCardsByLibraryId?.get(assetLibraryId) || [];
    if (!asset) return;
    cards.forEach((card) => {
      const index = Math.max(0, Number(card.getAttribute?.("data-compact-order")) - 1 || 0);
      const shotUuid = clean(card.getAttribute?.("data-shot-uuid"));
      if (hmbPatchImageAssetThumbnailFragment(
        card,
        renderImageAssetCompactAsset(asset, index, shotUuid, card.getAttribute?.("aria-setsize"), imageShotStatus(state, shotUuid), state),
      )) patched += 1;
    });
  });
  const draftId = clean(container.__hmbImageAssetRegistrationDraft?.asset_library_id);
  if (draftId && changed.has(draftId)) {
    const asset = assetsById.get(draftId);
    const passport = container.querySelector?.(".passport-photo");
    const source = imageSource(asset || {});
    const failed = !source && hmbImageAssetThumbnailFailed(asset);
    if (
      asset
      && passport
      && hmbPatchImageAssetThumbnailFragment(
        passport,
        `<div class="passport-photo ${source ? "" : failed ? "fallback thumbnail-failed" : "fallback thumbnail-loading"}" data-thumbnail-loading="${source || failed ? "false" : "true"}" data-thumbnail-failed="${failed ? "true" : "false"}">${thumbnailImageMarkup(asset, state)}</div>`,
      )
    ) patched += 1;
  }
  return patched;
}

function hmbSetImageAssetCompactSummaryActive(summary, active) {
  // Existing Rodong Mart editors dispatch directly to [data-shot-add].
  // Expose exactly one trigger even after refreshing the compact summary.
  summary?.querySelector?.("[data-compact-shot-add]")?.toggleAttribute?.("data-shot-add", active);
  summary?.querySelectorAll?.("img[data-hmb-compact-src]").forEach((image) => {
    const source = image.getAttribute?.("data-hmb-compact-src") || "";
    const current = image.getAttribute?.("src") || "";
    if (active) {
      if (source && source !== current) image.setAttribute?.("src", source);
    } else if (current) {
      image.removeAttribute?.("src");
    }
  });
}

// Native Editor controls remain React-owned. Keep each portal container alive
// across retained markup updates and controller rebuilds; never morph its children.
export function hmbInstallImageAssetNativeHeader(container) {
  if (!container) return null;
  if (container.__hmbImageAssetNativeHeader) return container.__hmbImageAssetNativeHeader;
  const doc = container.ownerDocument || globalThis.document;
  const win = doc?.defaultView || globalThis;
  let active = false, disposed = false, announcedRoot = null;
  const slots = container.__hmbImageAssetNativeHeaderSlots || {};
  container.__hmbImageAssetNativeHeaderSlots = slots;
  const toggle = (element, name, value) => {
    if (element?.classList && element.classList.contains(name) !== value) element.classList.toggle(name, value);
  };
  const announce = phase => {
    if (typeof win.CustomEvent === "function") doc?.dispatchEvent?.(new win.CustomEvent(`hmb-color-lut-header-${phase}`, { detail: { container } }));
  };
  const apply = () => {
    const root = container.querySelector?.(".hmb-image-assets");
    if (!root) return;
    const value = active ? "active" : "fallback";
    if (root.getAttribute?.("data-hmb-native-header") !== value) root.setAttribute?.("data-hmb-native-header", value);
    toggle(container, "nodrag", !active);
    toggle(root, "nodrag", !active);

    for (const body of root.querySelectorAll?.("[data-library-expanded],[data-library-compact-summary]") || []) toggle(body, "nodrag", true);
    for (const control of root.querySelectorAll?.(".top > .project-switch,.top > .header-actions") || []) toggle(control, "nodrag", true);
  };
  const onState = event => {
    if (disposed || event.target !== container) return;
    active = event.detail?.active === true;
    apply();
  };
  container.addEventListener?.("hmb-color-lut-header-state", onState);
  const api = {
    sync() {
      if (disposed) return;
      const root = container.querySelector?.(".hmb-image-assets");
      if (!root) return;
      for (const name of ["identity", "actions"]) {
        const incoming = root.querySelector?.(`[data-hmb-native-${name}]`);
        if (!incoming) return;
        if (slots[name] && slots[name] !== incoming) incoming.replaceWith?.(slots[name]);
        else slots[name] = incoming;
      }
      if (!container.hasAttribute?.("data-hmb-color-lut-widget")) container.setAttribute?.("data-hmb-color-lut-widget", "");
      if (container.getAttribute?.("data-hmb-native-node-type") !== "HMBImageAssetLibrary") container.setAttribute?.("data-hmb-native-node-type", "HMBImageAssetLibrary");
      apply();
      if (announcedRoot !== root) { announcedRoot = root; announce("ready"); }
    },
    cleanup() {
      if (disposed) return;
      announce("retire"); active = false; apply(); disposed = true;
      container.removeEventListener?.("hmb-color-lut-header-state", onState);
      container.removeAttribute?.("data-hmb-color-lut-widget");
      container.removeAttribute?.("data-hmb-native-node-type");
      if (container.__hmbImageAssetNativeHeader === api) delete container.__hmbImageAssetNativeHeader;
      // Retain the slots, including React children, until React unmounts them.
    },
  };
  container.__hmbImageAssetNativeHeader = api;
  return api;
}

function renderImageAssetFixedTop(state) {
  const language = imageAssetLanguage(state);
  const readLabel = state.picker_read_busy ? hmbCgtStatusMessage("PICKER_READ_LABEL", language) : "";
  return `<header class="top group" data-library-toggle-surface="header">
      <div class="mark">IA</div>
      <div class="heading"><b>HMB ImageAsset Library</b><span>${escapeHtml(displayWindowsPath(state.catalog_root))} → ${escapeHtml(hmbImageAssetProjectDisplayName(state) || imageAssetText(state, "select_a_project"))}</span></div>
      <div class="hmb-native-identity" data-hmb-native-identity></div>
      <span data-picker-read-status role="status" aria-live="polite" aria-atomic="true" title="${escapeHtml(hmbCgtStatusMessage("PICKER_READ_BUSY", language))}">${escapeHtml(readLabel)}</span>
      <div class="hmb-native-actions nodrag" data-hmb-native-actions></div>
      <div class="project-switch">
        <div class="project-actions">
          <button type="button" class="project-action" data-project-set aria-label="${escapeHtml(imageAssetText(state, "project_set"))}" title="${escapeHtml(imageAssetText(state, "project_set"))}" ${imageAssetScanLoading(state) ? "disabled" : ""}>S</button>
          <button type="button" class="project-action" data-project-reload aria-haspopup="dialog" aria-expanded="false" aria-label="${escapeHtml(imageAssetText(state, "reload_projects"))}" title="${escapeHtml(imageAssetText(state, "reload_projects"))}" ${imageAssetScanLoading(state) ? "disabled" : ""}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 19V6h6l2 2h10v4M3 19h8"/><circle cx="16" cy="15" r="3"/><path d="m18.2 17.2 3 3"/></svg>
          </button>
        </div>
        <label>${escapeHtml(imageAssetText(state, "project"))}</label>
        <select data-project-select ${imageAssetScanLoading(state) ? "disabled" : ""}>${projectOptions(state)}</select>
      </div>
    </header>`;
}

export function hmbPatchCompactImageAssetState(container, state) {
  const root = container?.querySelector?.(".hmb-image-assets");
  const summary = root?.querySelector?.("[data-library-compact-summary]");
  const ownerDocument = summary?.ownerDocument || container?.ownerDocument
    || (typeof document !== "undefined" ? document : null);
  if (!root || !summary || !ownerDocument?.createElement) return false;
  const template = ownerDocument.createElement("template");
  template.innerHTML = hmbRenderImageAssetCompactSummary(state).trim();
  const desired = template.content?.firstElementChild;
  if (!desired) return false;
  const wasHidden = Boolean(summary.hidden);
  hmbPatchImageAssetElement(summary, desired);
  summary.hidden = wasHidden;
  const fixedTop = root.querySelector?.(".top[data-library-toggle-surface='header']");
  template.innerHTML = renderImageAssetFixedTop(state).trim();
  const desiredTop = template.content?.firstElementChild;
  if (fixedTop && desiredTop) hmbPatchImageAssetElement(fixedTop, desiredTop);
  const activeShot = activeImageAssetShot(state);
  const palette = hmbImageAssetShotPalette(activeShot?.number || 1);
  const number = String(activeShot?.number || 1);
  const busy = imageAssetScanLoading(state);
  if (root.getAttribute?.("data-shot-number") !== number) root.setAttribute?.("data-shot-number", number);
  if (root.getAttribute?.("data-busy") !== String(busy)) root.setAttribute?.("data-busy", String(busy));
  if (busy) {
    if (root.getAttribute?.("aria-busy") !== "true") root.setAttribute?.("aria-busy", "true");
  } else root.removeAttribute?.("aria-busy");
  if (root.style?.getPropertyValue?.("--active-shot-accent") !== palette.accent) root.style?.setProperty?.("--active-shot-accent", palette.accent);
  if (root.style?.getPropertyValue?.("--active-shot-rgb") !== palette.rgb) root.style?.setProperty?.("--active-shot-rgb", palette.rgb);
  hmbInstallImageAssetNativeHeader(container)?.sync();
  hmbSetImageAssetCompactSummaryActive(summary, !summary.hidden);
  container.__hmbImageAssetLatestState = state;
  if (state.picker_read_busy) patchImageShotReadLock(container, state);
  hmbApplyCgtWorkStartNotice(container,state);
  hmbRebuildImageAssetIndexes(container, state);
  container.__hmbImageAssetExpandedDirty = true;
  if (container.__hmbImageAssetExpandedGeometry) {
    hmbSetImageAssetCompactShellGeometry(container, true);
  }
  return true;
}

export function hmbSyncImageAssetCompactEntryState(container, state) {
  if (!state || !hmbPatchCompactImageAssetState(container, state)) return false;
  // The expanded subtree already represents this live canonical state. Entry
  // synchronization refreshes only the hidden summary/top and must not force a
  // rebuild when the same subtree is reopened.
  delete container.__hmbImageAssetExpandedDirty;
  container.__hmbImageAssetLatestState = state;
  return true;
}

// The first allocation can still be a 40px row. Fill its visible branch
// immediately, including the SDK's scroll/fixed wrappers. The offscreen
// measurement tree is a separate absolute child, never a visible branch.
const imageAssetExpandedRoot = '.hmb-image-assets[data-library-compact="false"]';
const imageAssetNativeSpacer = '.min-h-0.grow.shrink-0.basis-0[aria-hidden="true"]';
const imageAssetExpandedParameter = `[data-parameter-name="HMB_IMAGE_ASSET_STATE"] ${imageAssetExpandedRoot}`;
const imageAssetExpandedBranch = '.react-flow__node:not([data-hmb-native-icon-layout],[data-hmb-native-rollup-layout],[data-hmb-native-fold-transition])'
  + ' .relative.flex.flex-col.h-full > :is(.flex-shrink-0.overflow-hidden,.flex.flex-col.flex-shrink-0,[data-testid="node-body-scroll"])'
  + `:has(${imageAssetExpandedParameter})`;
const imageAssetExpandedRow = `:is(${imageAssetExpandedBranch}.overflow-hidden,${imageAssetExpandedBranch} .flex-shrink-0.overflow-hidden:has(${imageAssetExpandedParameter}))`;
const imageAssetNativeAllocationCss = `
  ${imageAssetExpandedBranch},${imageAssetExpandedRow}{flex:1 1 auto!important;min-height:0}
  ${imageAssetExpandedBranch} ~ ${imageAssetNativeSpacer}{flex:0 0 0!important}
  ${imageAssetExpandedBranch}[data-testid="node-body-scroll"] > .overflow-y-auto{flex:1 1 auto;min-height:0}
  ${imageAssetExpandedBranch}[data-testid="node-body-scroll"] > .overflow-y-auto > .flex.flex-col{height:100%}
  ${imageAssetExpandedRow} div:has(${imageAssetExpandedRoot}){height:100%!important;min-height:0;box-sizing:border-box}
  ${imageAssetExpandedRow} ${imageAssetExpandedRoot},${imageAssetExpandedRow} .library-expanded{min-height:0}
`;

function imageAssetBrowseFilterLabel(state) {
  if (state.my_upload_only) return imageAssetText(state, "project_root");
  if (state.selected_source_view === "user") return imageAssetText(state, "import_in");
  if (state.selected_source_view === "default") return DEFAULT_FOLDER_LABEL;
  return state.selected_folder_path
    ? imageFolderDisplayPath(state, state.selected_folder_path)
    : imageAssetText(state, "project_root");
}

function imageAssetViewportKey(state, section, folder = "") {
  const shot = activeImageAssetShot(state);
  return state.project_root && shot?.shot_uuid
    ? JSON.stringify([section, state.project_root, shot.shot_uuid, folder]) : "";
}

function render(
  state,
  registrationDraft = null,
  refreshReview = null,
) {
  const activeShot = activeImageAssetShot(state);
  const viewportKey = (section, folder = "") => {
    const key = imageAssetViewportKey(state, section, folder);
    return key ? ` data-hmb-wheel-key="${escapeHtml(key)}"` : "";
  };
  const activePalette = hmbImageAssetShotPalette(activeShot?.number || 1);
  const statusText = hmbImageAssetDisplayStatus(state);
  const filterLabel = imageAssetBrowseFilterLabel(state);
  const detailView = state.asset_view_mode === "detail";
  const viewToggleLabel = imageAssetText(state, detailView ? "image_only_view" : "details_view");
  return `
    <style>
      .hmb-image-assets :is(.tree,.asset-scroll,.shot-stack,[data-shot-tray]){overflow-anchor:none}
      .hmb-image-assets :is(button,input,select,textarea):not([data-hmb-native-identity] *,[data-hmb-native-actions] *){font-family:inherit}
      .hmb-image-assets .compact-shot-asset[draggable="true"]{cursor:grab;user-select:none}
      .hmb-image-assets .asset-grid [data-asset-key][draggable="true"]{cursor:grab;user-select:none}
      .hmb-image-assets .compact-shot-asset.dragging{cursor:grabbing;opacity:.6}
      .hmb-image-assets .compact-shot-asset.drop-target{border-color:var(--shot-accent);box-shadow:inset 0 0 0 1px var(--shot-accent)}
      .hmb-image-assets{--bg:#090c16;--panel:#101523;--line:rgba(148,163,184,.19);--accent:#22d3ee;--pink:#f472b6;--asset-selection:#f472b6;--text:#e6edf7;--muted:#8fa3b8;--selection-rgb:244,114,182;--selection-deep-rgb:190,24,93;--selection-secondary-rgb:217,70,239;--selection-text:#f8c6df;--selection-soft:#f3a8ce;--selection-strong:#ffe4f2;--selection-panel:rgba(30,14,30,.9);--selection-card:rgba(61,23,49,.6);--header-tint:rgba(72,35,101,.44);container-type:inline-size;position:relative;width:100%;height:100%;min-height:680px;display:grid;grid-template-rows:58px minmax(0,1fr);overflow:hidden;border:1px solid var(--line);border-radius:11px;background:radial-gradient(circle at 8% -10%,rgba(168,85,247,.16),transparent 34%),linear-gradient(180deg,#0b1020,#060912);color:var(--text);font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;font-synthesis:none;-webkit-font-smoothing:antialiased;box-sizing:border-box}
      .hmb-image-assets *{box-sizing:border-box;min-width:0}.top{display:flex;align-items:center;gap:12px;padding:8px 13px;border-bottom:1px solid var(--line);background:linear-gradient(90deg,rgba(72,35,101,.44),rgba(14,23,38,.9) 44%)}.mark{flex:0 0 35px;width:35px;height:35px;display:grid;place-items:center;border:1px solid rgba(34,211,238,.7);border-radius:8px;background:rgba(8,145,178,.12);color:var(--accent);font-size:11px;font-weight:950}.heading{display:flex;flex:0 1 auto;flex-direction:column;gap:2px;overflow:hidden}.heading b{overflow:hidden;font-size:15px;letter-spacing:.01em;white-space:nowrap;text-overflow:ellipsis}.heading span{max-width:360px;color:var(--muted);font-size:9px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.project-switch{margin-left:auto;display:grid;grid-template-columns:auto auto minmax(150px,260px);align-items:center;gap:7px;min-width:0}.project-actions{display:flex;align-items:center;gap:5px}.project-action{width:31px;height:31px;display:grid;place-items:center;padding:0;border:1px solid rgba(96,165,250,.5);border-radius:7px;background:linear-gradient(180deg,rgba(37,99,235,.3),rgba(15,23,42,.9));color:#93c5fd;font-size:12px;font-weight:950;cursor:pointer}.project-action:hover{border-color:var(--accent);color:#fff;box-shadow:0 0 10px rgba(34,211,238,.2)}.project-action svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.project-switch label{min-width:max-content;color:#aebed0;font-size:8px;font-weight:900;letter-spacing:.08em;white-space:nowrap;word-break:keep-all}.project-switch select{width:100%;height:31px;border:1px solid rgba(148,163,184,.28);border-radius:7px;background:#080d17;color:#edf5ff;padding:0 8px;font-size:10px;outline:none}.project-switch select:focus{border-color:var(--accent)}.status{display:flex;flex:0 1 auto;flex-direction:column;align-items:flex-end;gap:2px;font-size:8px;color:var(--muted)}.status strong{max-width:260px;color:${state.error ? "#fda4af" : "#86efac"};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .workspace{display:grid;grid-template-columns:minmax(230px,252px) minmax(0,1fr);gap:8px;min-height:0;padding:8px}.panel{min-height:0;border:1px solid var(--line);border-radius:9px;background:rgba(8,13,23,.76);overflow:hidden}.tree-panel{display:flex;flex-direction:column}.panel-title{height:35px;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 10px;border-bottom:1px solid var(--line);background:rgba(19,27,42,.78);color:#bed0e3;font-size:9px;font-weight:900;letter-spacing:.07em}.panel-title>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;word-break:keep-all}.panel-title b{flex:0 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--accent);font-size:8px}.tree{padding:6px;overflow:auto;scrollbar-gutter:stable}.tree-row{width:100%;min-height:30px;display:grid;grid-template-columns:13px minmax(0,1fr) auto;align-items:center;gap:5px;margin:0 0 3px;padding:5px 8px 5px calc(8px + var(--tree-depth,0) * 14px);border:1px solid transparent;border-radius:6px;background:transparent;color:#96a9bd;font-size:8px;text-align:left;cursor:pointer}.tree-row i{color:#61778c;font-style:normal}.tree-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tree-row b{color:#587087}.tree-row:hover{border-color:rgba(34,211,238,.3);color:#def9ff}.tree-row.active{border-color:rgba(34,211,238,.52);background:linear-gradient(90deg,rgba(8,145,178,.2),rgba(8,145,178,.04));color:#e7fcff}.tree-row.root{min-height:35px;color:#fff;font-size:10px;font-weight:850}
      .assets-panel{display:flex;flex-direction:column}.toolbar{height:44px;display:flex;align-items:center;gap:8px;padding:7px 9px;border-bottom:1px solid var(--line)}.toolbar [data-search]{flex:1;min-width:0;height:30px;border:1px solid rgba(148,163,184,.25);border-radius:7px;background:#070c15;color:#edf5ff;padding:0 9px;font-size:9px;outline:none}.toolbar [data-search]:focus{border-color:var(--accent)}.filter-chip{max-width:260px;padding:5px 8px;border:1px solid rgba(244,114,182,.3);border-radius:99px;background:rgba(131,24,67,.1);color:#f8c6df;font-size:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.asset-scroll{flex:1;min-height:0;overflow:auto;scrollbar-gutter:stable;padding:9px}.asset-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px}.asset-card{display:grid;grid-template-columns:112px minmax(0,1fr);gap:10px;min-height:152px;padding:9px;border:1px solid rgba(148,163,184,.16);border-radius:9px;background:linear-gradient(145deg,rgba(19,27,42,.86),rgba(9,14,24,.82));cursor:pointer;outline:none;content-visibility:auto;contain-intrinsic-size:167px}.asset-card:hover{border-color:rgba(34,211,238,.34)}.asset-card:focus-visible{box-shadow:0 0 0 2px rgba(34,211,238,.45)}.asset-card.selected{border-color:var(--asset-selection);box-shadow:inset 0 0 0 .3px rgba(244,114,182,.45),0 0 15px rgba(244,114,182,.34),0 0 4px rgba(217,70,239,.55)}.asset-card.selection-blocked{opacity:.58}.asset-card.unregistered{cursor:default}.asset-card.unregistered .asset-state{color:#f3a8ce}.asset-thumb{position:relative;width:112px;height:132px;display:grid;grid-template-rows:2fr 1fr;overflow:hidden;border:1px solid rgba(148,163,184,.2);border-radius:7px;background:#050910;color:#648198;font-size:9px;font-weight:900}.asset-thumb-media{position:relative;display:grid;place-items:center;min-height:0;overflow:hidden;border-bottom:1px solid rgba(148,163,184,.18)}.asset-thumb-media img{width:100%;height:100%;object-fit:cover}.asset-thumb-media>span{display:none}.asset-thumb.fallback .asset-thumb-media img{display:none}.asset-thumb.fallback .asset-thumb-media>span{display:block}.asset-thumb-footer{display:flex;align-items:center;justify-content:center;gap:6px;min-height:0;padding:4px 6px;background:linear-gradient(180deg,#080d16,#050810)}.asset-source-name{min-width:0;flex:1;color:#a8bdd0;font-size:8px;font-weight:800;line-height:1.25;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.asset-extension-badge{flex:0 0 auto;max-width:48px;padding:3px 5px;border:1px solid rgba(34,211,238,.4);border-radius:5px;background:rgba(8,145,178,.1);color:var(--accent);font-family:inherit;font-size:7px;font-weight:900;line-height:1;letter-spacing:.07em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.asset-thumb-media .asset-add{position:absolute;right:5px;bottom:5px;z-index:2}.asset-add{min-width:56px;height:25px;padding:0 13px;border:1px solid rgba(244,114,182,.7);border-radius:99px;background:rgba(131,24,67,.26);color:#ffd5eb;font-size:9px;font-weight:950;letter-spacing:.04em;cursor:pointer;box-shadow:0 0 10px rgba(244,114,182,.16)}.asset-add:hover{border-color:#f9a8d4;background:rgba(190,24,93,.32);box-shadow:0 0 13px rgba(244,114,182,.3)}.asset-content{display:flex;flex-direction:column;gap:8px}.asset-title{display:flex;align-items:flex-start;justify-content:space-between;gap:8px}.asset-title-copy{display:flex;flex:1;flex-direction:column;gap:2px;min-width:0}.asset-state{color:var(--accent);font-size:7px;font-weight:900}.asset-id-line{display:flex;align-items:center;gap:5px;min-width:0;color:#9bacc0;font-size:7px;font-weight:500}.asset-id-line em{flex:0 0 auto;color:#6e859c;font-size:6px;font-style:normal;font-weight:900;letter-spacing:.05em}.asset-id-line span{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.asset-meta{display:flex;flex-direction:column;gap:3px;color:#71879c;font-size:7px}.asset-meta b,.asset-meta span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.asset-meta b{color:#bcd0e2}.empty{grid-column:1/-1;padding:30px;border:1px dashed rgba(148,163,184,.2);border-radius:8px;color:#667e94;font-size:9px;text-align:center}.warnings{max-height:64px;overflow:auto;padding:6px 9px;border-top:1px solid rgba(251,191,36,.2);background:rgba(120,53,15,.1);color:#fcd34d;font-size:7px}
      .asset-window-nav{grid-column:1/-1;display:flex;justify-content:center;gap:8px}.asset-window-more{min-width:160px;min-height:34px;border:1px solid rgba(34,211,238,.3);border-radius:8px;background:rgba(8,145,178,.1);color:#a5f3fc;font-size:9px;font-weight:850;cursor:pointer}.asset-window-more:hover,.asset-window-more:focus-visible{border-color:var(--accent);outline:none;background:rgba(8,145,178,.18)}
      @keyframes hmb-image-leaf-turn{to{transform:rotate(1turn)}}
      .thumbnail-loading .thumbnail-placeholder,.thumbnail-loading .asset-thumb-placeholder,.thumbnail-loading .compact-shot-placeholder{display:grid!important;width:100%;height:100%;place-items:center;background:rgba(5,9,16,.82)}.thumbnail-loading .thumbnail-placeholder{min-width:100%;min-height:100%}.hmb-image-leaf-loader{position:relative;display:block!important;pointer-events:none;width:38px!important;height:38px!important;min-width:38px!important;min-height:38px!important;background:transparent!important}.hmb-image-leaf-loader>i{--leaf-angle:calc(var(--leaf-index) * 45deg);position:absolute;left:50%;top:50%;width:6px;height:12px;margin:-6px 0 0 -3px;border-radius:90% 12% 90% 12%;background:linear-gradient(135deg,#fff 4%,#cbd5e1 48%,#64748b 100%);transform:rotate(var(--leaf-angle)) translateY(-13px) rotate(45deg);transform-origin:50% 50%;opacity:calc(.98 - var(--leaf-index) * .11)}
      @media (prefers-reduced-motion:no-preference){.hmb-image-leaf-loader{animation:hmb-image-leaf-turn 1s steps(8,end) infinite}}
      .hmb-image-leaf-loader,.hmb-image-leaf-loader *{pointer-events:none}
      .thumbnail-failed .thumbnail-placeholder,.thumbnail-failed .asset-thumb-placeholder,.thumbnail-failed .compact-shot-placeholder{display:grid!important;width:100%;height:100%;place-items:center;background:rgba(5,9,16,.82)}.thumbnail-failed .thumbnail-placeholder{min-width:100%;min-height:100%}.hmb-image-thumbnail-unavailable{display:grid!important;place-items:center;width:30px!important;height:30px!important;border:1px solid rgba(248,113,113,.42);border-radius:50%;background:rgba(69,10,10,.36)!important;color:#fca5a5;font-size:15px;font-weight:950;line-height:1}.thumbnail-failed{animation:none!important}
      .toolbar-status{flex:0 0 190px;width:190px;min-width:190px;height:30px;display:flex;align-items:center;justify-content:flex-end;overflow:hidden;color:var(--muted);font-size:8px}.toolbar-status strong{display:block;width:100%;color:${state.error ? "#fda4af" : "#86efac"};font-variant-numeric:tabular-nums;letter-spacing:-.02em;text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.toolbar .filter-chip{flex:0 0 120px;width:120px;max-width:120px;text-align:center}
      .my-upload-toggle{display:flex;align-items:center;gap:5px;flex:0 0 auto;color:#c1d7e7;font-size:10px;font-weight:800;white-space:nowrap;cursor:pointer}.my-upload-toggle input{inline-size:13px;block-size:13px;margin:0;accent-color:var(--accent);cursor:pointer}.my-upload-toggle input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.my-upload-toggle:has(input:checked){color:var(--accent)}.my-upload-toggle:has(input:disabled){opacity:.52;cursor:default}
      .asset-view-toggle{flex:0 0 31px;width:31px;height:30px;display:grid;place-items:center;padding:0;border:1px solid rgba(96,165,250,.46);border-radius:7px;background:linear-gradient(180deg,rgba(37,99,235,.2),rgba(15,23,42,.88));color:#7dd3fc;cursor:pointer}.asset-view-toggle:hover,.asset-view-toggle:focus-visible,.asset-view-toggle[aria-pressed="true"]{border-color:var(--accent);background:linear-gradient(180deg,rgba(37,99,235,.38),rgba(15,23,42,.94));color:#e0f2fe;outline:none;box-shadow:0 0 10px rgba(34,211,238,.2)}.asset-view-toggle svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
      .hmb-image-assets .asset-card{min-height:167px;padding:10px}.hmb-image-assets .asset-thumb{width:123px;height:145px}.hmb-image-assets .asset-add{min-width:52px;height:28px;padding:0 10px;font-size:10px}.hmb-image-assets .asset-source-name{font-size:9px}.hmb-image-assets[data-asset-view="image"] .asset-grid{grid-template-columns:repeat(auto-fill,145px);align-content:start;justify-content:start;gap:9px}.hmb-image-assets[data-asset-view="image"] .asset-card{width:145px;grid-template-columns:123px;gap:0}.hmb-image-assets[data-asset-view="image"] .asset-content,.hmb-image-assets[data-asset-view="image"] .asset-extension-badge{display:none}.hmb-image-assets[data-asset-view="detail"] .asset-grid{grid-template-columns:repeat(auto-fill,286px);align-content:start;justify-content:start;gap:9px}.hmb-image-assets[data-asset-view="detail"] .asset-card{width:286px;grid-template-columns:123px minmax(0,1fr);gap:11px}.hmb-image-assets[data-asset-view="detail"] .asset-content{display:flex}
      .tray{margin:0 8px 8px;border:1px solid rgba(244,114,182,.34);border-radius:10px;background:linear-gradient(180deg,rgba(30,14,30,.9),rgba(8,11,19,.96));overflow:hidden}.tray-head{height:34px;display:flex;align-items:center;gap:9px;padding:0 10px;border-bottom:1px solid rgba(244,114,182,.2)}.tray-head b{font-size:9px;letter-spacing:.07em;color:#f9c2df}.tray-head span{color:#8ea3b8;font-size:7px}.tray-head em{margin-left:auto;color:var(--asset-selection);font-size:7px;font-style:normal}.tray-scroll{height:132px;display:flex;align-items:stretch;gap:8px;overflow-x:auto;overflow-y:hidden;padding:7px}.selected-card{position:relative;flex:0 0 244.5px;display:grid;grid-template-rows:25px minmax(0,1fr);padding:6px;border:1px solid rgba(244,114,182,.25);border-radius:8px;background:linear-gradient(145deg,rgba(61,23,49,.6),rgba(12,17,28,.94));cursor:grab}.selected-card:active{cursor:grabbing}.selected-card.dragging{opacity:.35}.selected-card.drop-target{border-color:var(--accent);box-shadow:0 0 0 1px rgba(34,211,238,.28)}.selected-card.missing{border-color:rgba(248,113,113,.5)}.selected-card-top{display:flex;align-items:center;gap:7px}.slot{min-width:30px;height:21px;display:grid;place-items:center;border:1px solid rgba(96,165,250,.68);border-radius:5px;background:rgba(37,99,235,.24);color:#93c5fd;font-size:10px;font-weight:950}.selected-actions{display:flex;gap:3px;margin-left:auto}.selected-actions button{width:23px;height:21px;border:1px solid rgba(148,163,184,.2);border-radius:5px;background:#0a101b;color:#b9cad9;cursor:pointer}.selected-actions button:hover{border-color:var(--accent);color:#fff}.selected-card-body{display:grid;grid-template-columns:102px minmax(0,1fr);align-items:center;gap:9px}.selected-thumb{position:relative;width:102px;height:82px;display:grid;place-items:center;overflow:hidden;border:1px solid rgba(244,114,182,.25);border-radius:6px;background:#060912;color:#725a70;font-size:7px;font-weight:900}.selected-thumb img{width:100%;height:100%;object-fit:cover}.selected-thumb span{display:none}.selected-thumb.fallback span{display:block}.selected-copy{display:flex;flex-direction:column;gap:4px}.selected-copy b,.selected-copy span,.selected-copy small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.selected-copy b{font-size:10px}.selected-copy span{color:#a7b7c8;font-size:8px}.selected-copy em{color:#f3a8ce;font-size:7px;font-style:normal;font-weight:900}.selected-copy small{color:#667e94;font-size:7px}.tray-empty{min-width:100%;display:grid;place-items:center;border:1px dashed rgba(244,114,182,.18);border-radius:7px;color:#765d70;font-size:9px}
      .selected-card{flex-basis:120px;width:120px;height:118px;grid-template-rows:23px minmax(0,1fr)}.selected-card-top{gap:4px}.slot{flex:0 0 28px;width:28px;min-width:28px;height:21px;font-size:9px;font-variant-numeric:tabular-nums}.selected-actions{display:flex;gap:2px;margin-left:auto}.selected-actions button{width:22px;height:21px;padding:0;display:grid;place-items:center}.selected-card-body{display:grid;grid-template-columns:1fr;place-items:center;gap:0;min-height:0}.selected-thumb{width:106px;height:81px}.selected-copy{display:none}
      .shot-routing{margin:0 8px 8px;border:1px solid rgba(34,211,238,.3);border-radius:9px;background:linear-gradient(180deg,rgba(7,28,40,.94),rgba(6,10,18,.98));overflow:hidden}.shot-routing-head{height:38px;display:flex;align-items:center;gap:7px;padding:0 8px}.shot-toggle,.shot-add,.shot-tab,.shot-source button{border:1px solid rgba(34,211,238,.24);border-radius:6px;background:#08131e;color:#a9c6d8;cursor:pointer}.shot-toggle{width:25px;height:25px;padding:0;color:var(--accent)}.shot-routing-head>b{font-size:8px;letter-spacing:.08em;color:var(--accent);white-space:nowrap}.shot-channel{max-width:58px;color:#5f7f94;font-size:7px;font-family:ui-monospace,monospace}.shot-tabs{display:flex;flex:1;align-items:center;gap:5px;min-width:0;overflow-x:auto;padding:2px}.shot-tab{height:27px;display:flex;align-items:center;gap:5px;padding:0 7px;white-space:nowrap}.shot-tab small{color:#5e7e93;font-size:6px}.shot-tab b{max-width:92px;overflow:hidden;text-overflow:ellipsis;font-size:8px}.shot-tab em{color:#6f90a5;font-size:7px;font-style:normal}.shot-tab.active{border-color:var(--accent);background:rgba(8,145,178,.18);color:#e6fbff}.shot-add{height:27px;padding:0 9px;color:#bceef5;font-size:8px;font-weight:900;white-space:nowrap}.shot-add:disabled,.shot-source button:disabled{opacity:.28;cursor:default}.shot-routing-body{min-height:78px;display:grid;grid-template-columns:190px minmax(0,1fr);gap:8px;padding:7px 9px 9px;border-top:1px solid rgba(34,211,238,.14)}.shot-routing-summary{display:flex;flex-direction:column;gap:3px;padding:7px;border:1px solid rgba(34,211,238,.16);border-radius:7px;background:rgba(4,14,24,.65)}.shot-routing-summary b{color:#d9f8ff;font-size:10px}.shot-routing-summary span{color:var(--accent);font-size:8px;font-weight:900}.shot-routing-summary small{color:#708ba0;font-size:7px;line-height:1.35}.shot-sources{display:flex;align-content:flex-start;gap:5px;overflow-x:auto;padding:3px}.shot-source{height:30px;display:flex;flex:0 0 auto;align-items:stretch}.shot-source>button:first-child{max-width:145px;display:flex;align-items:center;gap:5px;padding:0 7px}.shot-source i{color:#5d7d91;font-size:8px;font-style:normal}.shot-source span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:8px}.shot-source.selected>button:first-child{border-color:rgba(244,114,182,.62);background:rgba(131,24,67,.22);color:#ffe0f1}.shot-source.selected i{color:#f9a8d4}.shot-source .shot-source-move{width:22px;margin-left:2px;padding:0;color:#8eb6ca}.shot-routing-empty{align-self:center;color:#607b90;font-size:8px}
      .hmb-image-assets [data-render-locked="true"]{filter:grayscale(1)!important}
.hmb-image-assets :is(button:disabled,[role="button"][aria-disabled="true"],button[inert]){filter:grayscale(1)!important;cursor:not-allowed}
[data-render-locked="true"] :is(.tray-scroll,.compact-shot-assets),[data-render-locked="true"] .shot-panel-toggle>:not([data-hmb-shot-check]),[data-render-locked="true"] .compact-shot-head>:not(.shot-add,[data-hmb-shot-check]){filter:saturate(.30)}
      .hmb-image-assets .shot-panel-toggle:has(>[data-hmb-shot-check="true"]){height:34px;grid-template-columns:38px minmax(0,1fr) minmax(0,1fr) auto auto}
      .hmb-image-assets .compact-shot-head:has(>[data-hmb-shot-check="true"]){min-height:32px;grid-template-columns:38px minmax(90px,auto) minmax(120px,1fr) auto auto}
      .hmb-image-assets .compact-shot-head:has([data-compact-shot-add]){grid-template-columns:38px minmax(90px,auto) minmax(50px,1fr) auto auto auto}
      .hmb-image-assets [data-compact-shot-tab]{min-width:0;max-width:100%;text-align:left;overflow:hidden;text-overflow:ellipsis;background:none;border:0;padding:0;color:inherit;cursor:pointer}
      [data-shot-lock]{margin-inline-start:4px;color:#e2e8f0!important;font-size:10px;white-space:nowrap}
      .hmb-image-assets [data-hmb-native-actions] div:is(.bg-green-600,.bg-blue-600):has(>span.leading-none){display:none!important}
      .shot-stack{max-height:360px;margin:0 8px 8px;display:flex;flex-direction:column;gap:5px;overflow:auto;scrollbar-gutter:stable}.shot-panel{flex:0 0 auto;overflow:hidden;border:1px solid rgba(var(--shot-rgb),.34);border-radius:10px;background:linear-gradient(180deg,rgba(var(--shot-rgb),.10),rgba(8,11,19,.96));box-shadow:0 0 16px rgba(var(--shot-rgb),.07)}.shot-panel-head{height:38px;display:flex;align-items:center;gap:6px;padding:4px 7px;min-width:0;border-bottom:1px solid transparent}.shot-panel.active .shot-panel-head{border-bottom-color:rgba(var(--shot-rgb),.20)}.shot-panel-toggle{height:29px;min-width:0;flex:1;display:grid;grid-template-columns:30px minmax(0,1fr) minmax(0,1fr) auto auto;align-items:center;gap:7px;padding:0 8px;border:1px solid rgba(var(--shot-rgb),.32);border-radius:7px;background:linear-gradient(90deg,rgba(var(--shot-rgb),.16),rgba(8,13,23,.72));color:#d9e6f3;text-align:left;cursor:pointer}.shot-panel-toggle small{color:var(--shot-accent);font-size:8px;font-weight:950}.shot-panel-toggle b{max-width:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#f8fafc;font-size:10px}.shot-panel-toggle span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:rgba(var(--shot-rgb),.92);font-size:8px;font-weight:900;letter-spacing:.06em}.shot-panel-toggle em{color:var(--shot-accent);font-size:8px;font-style:normal;font-weight:900}.shot-panel-toggle i{color:#7f95a8;font-size:7px;font-style:normal;letter-spacing:.08em}.shot-panel.active{border-color:rgba(var(--shot-rgb),.68);box-shadow:0 0 18px rgba(var(--shot-rgb),.14)}.shot-panel.active .shot-panel-toggle{border-color:var(--shot-accent);box-shadow:0 0 10px rgba(var(--shot-rgb),.14)}.shot-panel .shot-add{flex:0 0 auto;height:29px;padding:0 11px;border:1px solid rgba(var(--shot-rgb),.54);border-radius:7px;background:rgba(var(--shot-rgb),.14);color:var(--shot-accent);font-size:8px;font-weight:950;white-space:nowrap;cursor:pointer}.shot-panel .shot-add:disabled{opacity:.3;cursor:default}.shot-panel .tray-scroll{height:132px;display:flex;align-items:stretch;gap:8px;overflow-x:auto;overflow-y:hidden;padding:7px}.shot-panel .selected-card{border-color:rgba(var(--shot-rgb),.30);background:linear-gradient(145deg,rgba(var(--shot-rgb),.15),rgba(12,17,28,.94))}.shot-panel .selected-thumb{border-color:rgba(var(--shot-rgb),.30)}.shot-panel .slot{border-color:rgba(var(--shot-rgb),.70);background:rgba(var(--shot-rgb),.20);color:var(--shot-accent)}.shot-panel .tray-empty{border-color:rgba(var(--shot-rgb),.22);color:rgba(var(--shot-rgb),.72)}.hmb-image-assets .asset-card.selected{border-color:var(--active-shot-accent);box-shadow:inset 0 0 0 .3px rgba(var(--active-shot-rgb),.48),0 0 15px rgba(var(--active-shot-rgb),.34),0 0 4px rgba(var(--active-shot-rgb),.55)}
      .asset-registration-backdrop{position:absolute;inset:0;z-index:80;display:grid;place-items:center;padding:18px;background:rgba(1,4,10,.78);backdrop-filter:blur(5px)}.asset-passport{width:min(390px,100%);max-height:calc(100% - 12px);display:flex;flex-direction:column;overflow:auto;border:1px solid rgba(244,114,182,.62);border-radius:18px 18px 28px 28px;background:radial-gradient(circle at 50% -8%,rgba(190,24,93,.24),transparent 30%),linear-gradient(180deg,#171020,#090d17 45%,#060912);box-shadow:0 24px 70px rgba(0,0,0,.62),0 0 28px rgba(244,114,182,.2)}.passport-head{display:flex;align-items:center;justify-content:space-between;padding:14px 16px 10px;border-bottom:1px solid rgba(244,114,182,.2)}.passport-head small{display:block;color:#d8a2be;font-size:7px;font-weight:900;letter-spacing:.18em}.passport-head h2{margin:3px 0 0;color:#fff1f8;font-size:15px;letter-spacing:.08em}.passport-head button{width:28px;height:28px;border:1px solid rgba(244,114,182,.25);border-radius:50%;background:#0b0d16;color:#e7b9d1;font-size:18px;line-height:1;cursor:pointer}.passport-photo{position:relative;width:128px;aspect-ratio:3/4;display:grid;place-items:center;align-self:center;margin:14px 0 8px;overflow:hidden;border:1px solid rgba(244,114,182,.38);border-radius:8px;background:#050910;color:#84677a;font-size:10px;font-weight:900;box-shadow:0 0 18px rgba(244,114,182,.12)}.passport-photo img{width:100%;height:100%;object-fit:cover}.passport-photo>span{display:none}.passport-photo.fallback img{display:none}.passport-photo.fallback>span{display:block}.passport-file{display:flex;flex-direction:column;gap:3px;padding:0 18px 12px;text-align:center}.passport-file b,.passport-file span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.passport-file b{color:#d7e2ef;font-size:8px}.passport-file span{color:#73899d;font-size:7px}.passport-fields{display:grid;grid-template-columns:1fr 1fr;gap:9px;padding:12px 16px;border-top:1px dashed rgba(244,114,182,.24)}.passport-fields label{display:flex;flex-direction:column;gap:4px}.passport-fields label:nth-last-child(1){grid-column:1/-1}.passport-fields label span{color:#bb8fa8;font-size:7px;font-weight:900;letter-spacing:.06em}.passport-fields input,.passport-fields select{width:100%;height:32px;border:1px solid rgba(148,163,184,.27);border-radius:7px;background:#060b13;color:#eef5ff;padding:0 8px;font-size:9px;outline:none}.passport-fields input:focus,.passport-fields select:focus{border-color:var(--asset-selection);box-shadow:0 0 0 1px rgba(244,114,182,.18)}.passport-fields select:disabled{opacity:.42}.passport-actions{display:flex;justify-content:flex-end;gap:7px;padding:11px 16px 15px}.passport-actions button{height:31px;padding:0 13px;border:1px solid rgba(148,163,184,.24);border-radius:7px;background:#0a101a;color:#bac9d8;font-size:8px;font-weight:900;cursor:pointer}.passport-actions .passport-register{border-color:rgba(244,114,182,.62);background:linear-gradient(180deg,rgba(190,24,93,.55),rgba(88,28,135,.42));color:#ffe4f2;box-shadow:0 0 12px rgba(244,114,182,.18)}.passport-actions button:disabled{opacity:.32;cursor:default;box-shadow:none}
      .asset-registration-backdrop:popover-open{position:fixed;inset:0;width:auto;height:auto;max-width:none;max-height:none;margin:0;border:0;box-sizing:border-box;overflow:hidden}
      [data-registration-backdrop]>.asset-passport{
        zoom:1.3;
        --registration-text-ratio:calc(1.2 / 1.3);
        font-size:calc(1em * var(--registration-text-ratio));
      }
      [data-registration-backdrop] .passport-head small,
      [data-registration-backdrop] .passport-file span,
      [data-registration-backdrop] .passport-fields label span,
      [data-registration-backdrop] .passport-folder>span,
      [data-registration-backdrop] .passport-taxonomy-contract small{font-size:calc(7px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-file b,
      [data-registration-backdrop] .passport-actions button,
      [data-registration-backdrop] .passport-taxonomy-contract span{font-size:calc(8px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-fields input,
      [data-registration-backdrop] .passport-fields select,
      [data-registration-backdrop] .passport-folder-controls{font-size:calc(9px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-photo{font-size:calc(10px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-folder-nav button{font-size:calc(14px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-head h2{font-size:calc(15px * var(--registration-text-ratio))}
      [data-registration-backdrop] .passport-head button{font-size:calc(18px * var(--registration-text-ratio))}
      .passport-fields .passport-folder{grid-column:1/-1;min-width:0;display:grid;gap:4px}
      .asset-edit{position:absolute;top:5px;right:5px;z-index:2;width:25px;height:25px;border:1px solid var(--asset-selection);border-radius:6px;background:#141522;color:#ffd5eb;cursor:pointer}
      .passport-actions [data-registration-delete]{color:#fda4af}
      .passport-folder>span{color:var(--selection-soft,#bb8fa8);font-size:7px;font-weight:900;letter-spacing:.06em}
      .passport-folder-controls{border:1px solid rgba(148,163,184,.27);border-radius:7px;background:#060b13;color:#eef5ff;font-size:9px}
      .passport-folder-controls:focus-within{border-color:var(--asset-selection)}
      .passport-folder-controls button{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:29px;padding:0 8px;border:0;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
      .passport-folder-controls button:hover,.passport-folder-controls button:focus-visible{background:rgba(148,163,184,.12);outline:none}
      .passport-folder-controls button:disabled{opacity:.42;cursor:default;background:transparent}
      .passport-folder-controls button span,.passport-folder-nav b{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .passport-folder-trigger,.passport-folder-list button{width:100%}
      .passport-folder-nav{display:flex;align-items:center;gap:4px;padding:0 3px;border-bottom:1px solid rgba(148,163,184,.18)}
      .passport-folder-nav b{flex:1;padding:0 5px}
      .passport-folder-nav button{font-size:14px}
      .passport-folder-list{max-height:145px;overflow:auto;overscroll-behavior:contain}
      .passport-folder-list>span{display:block;padding:8px;color:#a0afc1}
      .passport-folder-controls .passport-folder-here{color:var(--selection-strong,#ffe4f2);font-weight:900}
      .passport-taxonomy-contract{grid-column:1/-1;display:flex;flex-direction:column;gap:4px;padding:8px 9px;border:1px solid rgba(148,163,184,.18);border-radius:7px;background:rgba(2,6,14,.58)}.passport-taxonomy-contract[hidden]{display:none}.passport-taxonomy-contract small{color:#bb8fa8;font-size:7px;font-weight:900;letter-spacing:.06em}.passport-taxonomy-contract span{color:#cbd8e6;font-size:8px;line-height:1.45}
      .asset-refresh-review{width:min(580px,100%)}.refresh-review-body{padding:4px 16px 12px;font-size:10px;line-height:1.6;color:#cbd8e6}.refresh-review-body h3{margin:14px 0 4px;font-size:11px;color:var(--selection-text)}.refresh-review-body p{margin:7px 0}.refresh-review-body ul{max-height:120px;overflow:auto;margin:8px 0;padding:9px 9px 9px 26px;border:1px solid rgba(148,163,184,.2);border-radius:7px;background:#060b13}.refresh-review-body li,.refresh-review-root,.refresh-review-path{overflow-wrap:anywhere;white-space:pre-wrap}.refresh-review-error{color:#fca5a5}.refresh-review-confirm{padding:10px;border:1px solid var(--selection-soft);border-radius:7px;color:var(--selection-strong);background:rgba(var(--selection-rgb),.12)}
      /* Fixed P-base visual language. Shot 1-5 are the only accent authority. */
      .hmb-image-assets[data-theme] .top{background:linear-gradient(90deg,var(--header-tint),rgba(14,23,38,.92) 44%,rgba(6,9,18,.96))}.hmb-image-assets[data-theme] .mark{border-color:rgba(var(--selection-rgb),.54);background:linear-gradient(145deg,rgba(var(--selection-rgb),.16),rgba(8,13,23,.86));color:var(--accent);box-shadow:inset 0 0 0 1px rgba(255,255,255,.025),0 0 14px rgba(var(--selection-rgb),.11)}
      .hmb-image-assets[data-theme] .filter-chip{border-color:rgba(var(--selection-rgb),.3);background:rgba(var(--selection-deep-rgb),.1);color:var(--selection-text)}.hmb-image-assets[data-theme] .asset-card.selected{box-shadow:inset 0 0 0 .3px rgba(var(--selection-rgb),.45),0 0 15px rgba(var(--selection-rgb),.34),0 0 4px rgba(var(--selection-secondary-rgb),.55)}.hmb-image-assets[data-theme] .asset-card.unregistered .asset-state{color:var(--selection-soft)}.hmb-image-assets[data-theme] .asset-add{border-color:rgba(var(--selection-rgb),.7);background:rgba(var(--selection-deep-rgb),.26);color:var(--selection-strong);box-shadow:0 0 10px rgba(var(--selection-rgb),.16)}.hmb-image-assets[data-theme] .asset-add:hover{border-color:var(--selection-soft);background:rgba(var(--selection-deep-rgb),.34);box-shadow:0 0 13px rgba(var(--selection-rgb),.3)}
      .hmb-image-assets[data-theme] .tray{border-color:rgba(var(--selection-rgb),.34);background:linear-gradient(180deg,var(--selection-panel),rgba(8,11,19,.96))}.hmb-image-assets[data-theme] .tray-head{border-bottom-color:rgba(var(--selection-rgb),.2)}.hmb-image-assets[data-theme] .tray-head b{color:var(--selection-text)}.hmb-image-assets[data-theme] .selected-card{border-color:rgba(var(--selection-rgb),.25);background:linear-gradient(145deg,var(--selection-card),rgba(12,17,28,.94))}.hmb-image-assets[data-theme] .selected-thumb{border-color:rgba(var(--selection-rgb),.25)}.hmb-image-assets[data-theme] .selected-copy em{color:var(--selection-soft)}.hmb-image-assets[data-theme] .tray-empty{border-color:rgba(var(--selection-rgb),.18);color:rgba(var(--selection-rgb),.48)}
      .hmb-image-assets[data-theme] .asset-passport{border-color:rgba(var(--selection-rgb),.62);background:radial-gradient(circle at 50% -8%,rgba(var(--selection-deep-rgb),.24),transparent 30%),linear-gradient(180deg,#111827,#090d17 45%,#060912);box-shadow:0 24px 70px rgba(0,0,0,.62),0 0 28px rgba(var(--selection-rgb),.2)}.hmb-image-assets[data-theme] .passport-head{border-bottom-color:rgba(var(--selection-rgb),.2)}.hmb-image-assets[data-theme] .passport-head small,.hmb-image-assets[data-theme] .passport-fields label span{color:var(--selection-soft)}.hmb-image-assets[data-theme] .passport-head h2{color:var(--selection-strong)}.hmb-image-assets[data-theme] .passport-head button{border-color:rgba(var(--selection-rgb),.25);color:var(--selection-text)}.hmb-image-assets[data-theme] .passport-photo{border-color:rgba(var(--selection-rgb),.38);box-shadow:0 0 18px rgba(var(--selection-rgb),.12)}.hmb-image-assets[data-theme] .passport-fields{border-top-color:rgba(var(--selection-rgb),.24)}.hmb-image-assets[data-theme] .passport-fields input:focus,.hmb-image-assets[data-theme] .passport-fields select:focus{box-shadow:0 0 0 1px rgba(var(--selection-rgb),.18)}.hmb-image-assets[data-theme] .passport-actions .passport-register{border-color:rgba(var(--selection-rgb),.62);background:linear-gradient(180deg,rgba(var(--selection-deep-rgb),.55),rgba(var(--selection-secondary-rgb),.42));color:var(--selection-strong);box-shadow:0 0 12px rgba(var(--selection-rgb),.18)}
      .hmb-image-assets[data-theme] .asset-card.selected{border-color:var(--active-shot-accent);box-shadow:inset 0 0 0 .3px rgba(var(--active-shot-rgb),.48),0 0 15px rgba(var(--active-shot-rgb),.34),0 0 4px rgba(var(--active-shot-rgb),.55)}
      .hmb-image-assets :is(button:enabled,.asset-card:not(.selection-blocked,.unregistered)):not([aria-disabled="true"]):active{outline:2px solid var(--accent,#93c5fd);outline-offset:-2px;transition:none}
      .hmb-image-assets .top [data-picker-read-status]{flex:0 0 auto;color:#fcd58a;font-size:11px;font-weight:750;white-space:nowrap}
      .hmb-image-assets .top [data-picker-read-status]:empty{display:none}
      @container(max-width:1100px){.status{display:none}.heading{flex-basis:170px}.heading span{display:none}.project-switch{grid-template-columns:auto auto minmax(120px,210px)}}
      @container(max-width:720px){.heading{display:none}.project-switch{grid-template-columns:auto minmax(120px,1fr)}.project-switch label{display:none}}
      .refresh-chooser[hidden]{display:none}
      .refresh-chooser:not([hidden]){position:absolute;top:52px;z-index:50;display:grid;grid-template-columns:repeat(2,1fr);gap:4px;width:max-content;max-width:calc(100% - 12px);padding:5px;border:1px solid rgba(147,197,253,.38);border-radius:11px;background:var(--panel);box-shadow:0 8px 22px #0007}
      .refresh-chooser button{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 12px;height:36px;font:inherit;font-size:13px;font-weight:700;color:var(--text);white-space:nowrap;background:rgba(148,163,184,.07);border:1px solid transparent;border-radius:7px;cursor:pointer}
      .refresh-chooser button::after{content:"";width:12px;height:12px;flex:none;box-sizing:border-box;border:2px solid currentColor;border-radius:50%;color:#93c5fd}
      .refresh-chooser button:is(:hover,:focus-visible):enabled{background:rgba(59,130,246,.22);border-color:#60a5fa;outline:none}
      .refresh-chooser button:is(:hover,:focus-visible):enabled::after{color:var(--accent);background:radial-gradient(circle,currentColor 0 44%,transparent 48%)}
      .refresh-chooser button:disabled{opacity:.4;cursor:default}
      @container(max-width:620px){
        .toolbar{display:grid;grid-template-columns:31px minmax(0,1fr) clamp(72px,25%,120px);height:auto;flex:none;gap:4px 7px}
        .toolbar [data-search]{width:100%}
        .toolbar .toolbar-status{grid-column:1/3;width:auto;min-width:0;height:auto}
        .toolbar-status strong{text-align:left}
        .toolbar .filter-chip{width:100%;justify-self:end}
      }
      @container(max-width:920px){.workspace{grid-template-columns:1fr;grid-template-rows:minmax(150px,30%) minmax(0,1fr)}.tree-panel{display:flex}.project-switch{grid-template-columns:auto minmax(130px,1fr)}.project-switch label{position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)}.status{display:flex}}
      @container(max-width:450px){
        .top{padding-inline:8px;gap:6px}
        .project-switch{flex:1 1 auto;grid-template-columns:max-content minmax(0,1fr);gap:4px}
        .project-action{flex:0 0 31px}
      }
      .hmb-image-assets[data-busy="true"] .project-switch{opacity:.72}.hmb-image-assets[data-busy="true"] .project-action svg{animation:hmb-image-spin .8s linear infinite}@keyframes hmb-image-spin{to{transform:rotate(360deg)}}
      .transport-status{position:absolute;z-index:70;top:48px;left:50%;max-width:min(520px,80%);transform:translateX(-50%);padding:7px 12px;border:1px solid rgba(248,113,113,.65);border-radius:8px;background:rgba(69,10,10,.96);color:#fecaca;font-size:9px;font-weight:800;box-shadow:0 8px 24px rgba(0,0,0,.35)}.transport-status:empty{display:none}
      .library-expanded{height:100%;min-height:622px;display:grid;grid-template-rows:minmax(min(164px,70%),1fr) minmax(0,max-content);overflow:hidden}
      @container(max-width:920px){.library-expanded{grid-template-rows:minmax(min(320px,70%),1fr) minmax(0,max-content)}}
      .library-expanded[hidden],.library-compact-summary[hidden]{display:none!important}.top[data-library-toggle-surface="header"]{cursor:default}.library-compact-summary{position:relative;width:100%;display:flex;flex-direction:column;gap:6px;padding:6px;background:#060912;cursor:default}.compact-shot-row{display:flex;flex-direction:column;gap:6px;padding:6px;border:1px solid rgba(var(--shot-rgb),.38);border-radius:7px;background:linear-gradient(90deg,rgba(var(--shot-rgb),.17),rgba(8,13,23,.86));color:#d9e6f3;overflow:hidden}.compact-shot-row.active{border-color:var(--shot-accent);box-shadow:inset 0 0 0 1px rgba(var(--shot-rgb),.16)}.compact-shot-head{height:28px;display:grid;grid-template-columns:34px minmax(90px,auto) minmax(120px,1fr) auto auto;align-items:center;gap:8px;padding:0 4px}.compact-shot-head small{color:var(--shot-accent);font-size:9px;font-weight:950}.compact-shot-head b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:10px}.compact-shot-head span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8ea3b8;font-size:7px}.compact-shot-head em{color:var(--shot-accent);font-size:8px;font-style:normal}.compact-shot-head i{color:#688096;font-size:7px;font-style:normal}.compact-shot-assets{height:132px;display:flex;align-items:stretch;gap:8px;padding:7px;overflow-x:auto;overflow-y:hidden;scrollbar-gutter:stable;border-top:1px solid rgba(var(--shot-rgb),.18)}.compact-shot-assets.empty{height:38px;display:grid;place-items:center}.compact-shot-empty{color:#688096;font-size:8px}.compact-shot-asset{position:relative;flex:0 0 120px;width:120px;height:118px;display:grid;grid-template-rows:81px minmax(0,1fr);gap:4px;padding:6px;border:1px solid rgba(var(--shot-rgb),.28);border-radius:8px;background:rgba(5,9,16,.82);overflow:hidden}.compact-shot-thumb{position:relative;width:106px;height:81px;display:grid;place-items:center;overflow:hidden;border-radius:6px;background:#050910}.compact-shot-thumb img{width:100%;height:100%;display:block;object-fit:cover}.compact-shot-thumb>small{position:absolute;top:3px;left:3px;min-width:22px;padding:2px 3px;border-radius:3px;background:rgba(0,0,0,.76);color:var(--shot-accent);font-size:7px;font-weight:950;text-align:center}.compact-shot-placeholder{width:100%;height:100%;background:linear-gradient(135deg,rgba(var(--shot-rgb),.17),rgba(15,23,42,.84))}.compact-shot-asset>b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#cbd8e5;font-size:7px}.hmb-image-assets[data-library-compact="true"]{height:auto!important;min-height:0!important;grid-template-rows:58px auto;background:#060912}.hmb-image-assets[data-library-compact="true"] .library-compact-summary{display:flex}
      .image-bash-panel .shot-panel-head{display:flex;align-items:center;min-height:38px}.image-bash-panel .shot-panel-toggle{min-width:0;flex:1}.image-bash-panel .selected-actions{display:flex;gap:3px}.image-bash-panel .selected-actions button{min-width:18px}.image-bash-panel .selected-actions button:disabled{opacity:.3}.image-bash-card.compact-shot-asset{grid-template-rows:18px 60px 12px;gap:4px}.image-bash-card.compact-shot-asset .selected-thumb{width:100%;height:60px}.image-bash-card.compact-shot-asset .selected-card-top{margin:0}.image-bash-missing{font-size:8px;color:#94a3b8}.image-bash-panel .tray-scroll{min-height:110px}
      .hmb-image-assets .hmb-native-identity,.hmb-image-assets .hmb-native-actions{display:none;min-width:0;--node-header-text:#e8eef7}.hmb-image-assets[data-hmb-native-header="active"]>.top>.mark,.hmb-image-assets[data-hmb-native-header="active"]>.top>.heading{display:none}.hmb-image-assets[data-hmb-native-header="active"]>.top>.hmb-native-identity{display:flex;align-items:center;flex:1;min-width:0}.hmb-image-assets[data-hmb-native-header="active"]>.top>.hmb-native-actions{display:flex;align-items:center;flex:0 0 auto}.hmb-image-assets .hmb-native-identity>div{min-width:0;max-width:100%}.hmb-image-assets .hmb-native-actions svg{flex-shrink:0}.hmb-image-assets[data-hmb-native-header="active"]>.top{cursor:grab}.hmb-image-assets[data-hmb-native-header="active"]>.top:active{cursor:grabbing}
      @media (prefers-reduced-motion:reduce){.hmb-image-assets *{scroll-behavior:auto!important;animation-duration:.001ms!important;animation-iteration-count:1!important;transition-duration:.001ms!important}}
      [data-hmb-shot-check="true"]{display:inline-flex!important;align-items:center;justify-content:center;gap:2px!important;width:38px!important;min-width:38px!important;max-width:38px!important;height:30px!important;min-height:30px!important;max-height:30px!important;flex:none!important;padding:0!important;box-sizing:border-box!important;font:700 11px/1 system-ui!important;font-variant-numeric:tabular-nums;background:#12301d!important;color:#dcfce7!important;border:1px solid #4ade80!important;border-radius:5px!important;filter:none!important;opacity:1!important}[data-hmb-shot-check="true"]::before{content:"✓";font:900 20px/1 system-ui;color:#4ade80;flex:none}
    </style>
    <div class="hmb-image-assets nodrag" data-hmb-library="image-asset" data-library-compact="false" data-theme="P" data-shot-number="${activeShot?.number || 1}" data-asset-view="${detailView ? "detail" : "image"}" data-busy="${imageAssetScanLoading(state) ? "true" : "false"}" ${imageAssetScanLoading(state) ? 'aria-busy="true"' : ""} style="--active-shot-accent:${activePalette.accent};--active-shot-rgb:${activePalette.rgb}" tabindex="0">
      ${renderImageAssetFixedTop(state)}
      <div class="refresh-chooser nodrag nopan nowheel" data-refresh-chooser hidden role="dialog" aria-label="${escapeHtml(imageAssetText(state, "reload_projects"))}">
        <button type="button" data-refresh-scope="current">${escapeHtml(imageAssetText(state, "refresh_current"))}</button>
        <button type="button" data-refresh-scope="all">${escapeHtml(imageAssetText(state, "refresh_all"))}</button>
      </div>
      <div class="library-expanded" data-library-expanded>
      <main class="workspace">
        <aside class="panel tree-panel">
          <div class="panel-title"><span>${escapeHtml(imageAssetText(state, "project_folders"))}</span><b>${escapeHtml(hmbImageAssetProjectDisplayName(state) || imageAssetText(state, "ready"))}</b></div>
          <div class="tree"${viewportKey("image-folders")}>${renderFolderNode(buildFolderTree(state), state)}</div>
        </aside>
        <section class="panel assets-panel">
          <div class="toolbar">
            <button type="button" class="asset-view-toggle" data-asset-view-toggle aria-pressed="${detailView ? "true" : "false"}" aria-label="${escapeHtml(viewToggleLabel)}" title="${escapeHtml(viewToggleLabel)}">
              <svg viewBox="0 0 18 18" aria-hidden="true"><rect x="2" y="2.5" width="4.5" height="4.5" rx=".8"/><path d="M9 4.75h7"/><rect x="2" y="11" width="4.5" height="4.5" rx=".8"/><path d="M9 13.25h7"/></svg>
            </button>
            <input data-search value="${escapeHtml(state.search)}" placeholder="${escapeHtml(imageAssetText(state, "search_placeholder"))}" aria-label="${escapeHtml(imageAssetText(state, "search_placeholder"))}"/>
            <label class="my-upload-toggle nodrag"><input type="checkbox" data-my-upload ${state.my_upload_only ? "checked" : ""} ${state.project_root ? "" : "disabled"}/>${MY_UPLOAD_LABEL}</label>
            <div class="toolbar-status" data-count-digits="4" aria-live="polite"><strong title="${escapeHtml(hmbImageAssetDisplayStatusTitle(state))}">${escapeHtml(statusText)}</strong></div>
            <span class="filter-chip">${escapeHtml(filterLabel)}</span>
          </div>
          <div class="asset-scroll nodrag nopan nowheel" data-asset-scroll${viewportKey("image-cards", [imageAssetCatalogView(state), imageAssetCatalogFolder(state)])}>
            <div class="asset-grid" data-hmb-catalog-grid></div>
          </div>
          ${state.warnings.length ? `<div class="warnings">${state.warnings.map((item) => `<div>${escapeHtml(item)}</div>`).join("")}</div>` : ""}
        </section>
      </main>
      ${renderImageAssetShotStack(state)}
      ${renderRegistrationDialog(state, registrationDraft)}
      <div class="transport-status" data-transport-status role="alert" aria-live="assertive" aria-atomic="true"></div>
      </div>
      ${hmbRenderImageAssetCompactSummary(state)}
      ${registrationDraft ? "" : hmbRenderImageAssetRefreshReview(state, refreshReview)}
      <style data-hmb-image-asset-native-allocation>${imageAssetNativeAllocationCss}</style>
    </div>
  `;
}

function findNodeRoot(container) {
  let current = container?.parentElement || null;
  let fallback = null;
  for (let depth = 0; current && depth < 16; depth += 1, current = current.parentElement) {
    const className = clean(current.className).toLowerCase();
    if (className.includes("react-flow__node")) return current;
    if (!fallback && (
      current.hasAttribute?.("data-node-id")
      || current.hasAttribute?.("data-nodeid")
      || current.hasAttribute?.("data-id")
    )) fallback = current;
  }
  return fallback || container?.parentElement || container || null;
}

// Griptape's ParameterList uses the same ghost handle id for its collapsed
// header and its expanded Add item row. The native header has
// data-parameter-name; the Add item row deliberately omits it. These contracts
// and the 16x16 SVG circle are verified against the installed editor renderer.
// Decorate only this ImageAsset mount's node. Native handles, ids, listeners,
// accepted types and connection state remain owned by the editor.
export function hmbInstallImageAssetImportHandleDecoration(container) {
  const nodeRoot = findNodeRoot(container);
  const document = nodeRoot?.ownerDocument;
  const view = document?.defaultView;
  if (!nodeRoot?.classList?.contains("react-flow__node") || !document?.createElementNS) {
    return () => {};
  }
  let record = imageAssetImportHandleDecorations.get(nodeRoot);
  if (!record) {
    record = { owners: new Set(), parents: new Map(), overlays: new Map(), observer: null, frame: null };
    const restoreParent = (handle, snapshot) => {
      hmbRestoreImageAssetStyleValue(handle, "visibility", snapshot);
      record.parents.delete(handle);
    };
    const sync = () => {
      const nodeId = hmbImageAssetNodeId(nodeRoot);
      const ghostId = `ghost-item-${nodeId}-IMAGE_IMPORT_IN`;
      const handles = Array.from(nodeRoot.querySelectorAll(
        ".react-flow__handle.target[data-handleid]",
      )).filter((handle) => handle.getAttribute("data-nodeid") === nodeId);
      const parents = handles.filter((handle) => handle.getAttribute("data-handleid") === "IMAGE_IMPORT_IN");
      const addHandles = handles.filter((handle) => {
        if (handle.getAttribute("data-handleid") !== ghostId) return false;
        if (handle.closest("[data-parameter-name]")) return false;
        // Confirm the native ghost row, rather than relying on displayed text.
        for (let row = handle.parentElement; row && row !== nodeRoot; row = row.parentElement) {
          if (row.classList?.contains(ghostId)) return true;
        }
        return false;
      });
      const wantedParents = new Set(addHandles.length ? parents : []);
      record.parents.forEach((snapshot, handle) => {
        if (!wantedParents.has(handle)) restoreParent(handle, snapshot);
      });
      const blue = parents[0]?.querySelector("svg circle")?.getAttribute("stroke") || "#3b82f6";
      wantedParents.forEach((handle) => {
        if (!record.parents.has(handle)) record.parents.set(handle, hmbImageAssetStyleValue(handle, "visibility"));
        // visibility preserves the handle's measured box and existing edges.
        hmbSetImageAssetStyleValue(handle, "visibility", "hidden");
      });
      const wantedSvgs = new Set(addHandles.map((handle) => handle.querySelector("svg"))
        .filter((svg) => svg?.getAttribute("viewBox") === "0 0 16 16" && svg.querySelector("circle")));
      record.overlays.forEach((overlay, svg) => {
        if (!wantedSvgs.has(svg) || overlay.parentElement !== svg) {
          overlay.remove();
          record.overlays.delete(svg);
        }
      });
      wantedSvgs.forEach((svg) => {
        let overlay = record.overlays.get(svg);
        if (!overlay) {
          overlay = document.createElementNS("http://www.w3.org/2000/svg", "path");
          overlay.setAttribute("data-hmb-image-import-universal", "");
          overlay.setAttribute("d", "M 8 1 A 7 7 0 0 1 8 15");
          overlay.setAttribute("fill", "none");
          overlay.setAttribute("stroke-width", "2");
          overlay.setAttribute("pointer-events", "none");
          overlay.setAttribute("aria-hidden", "true");
          svg.appendChild(overlay);
          record.overlays.set(svg, overlay);
        }
        if (overlay.getAttribute("stroke") !== blue) overlay.setAttribute("stroke", blue);
      });
    };
    const schedule = () => {
      if (record.frame != null) return;
      if (!view?.requestAnimationFrame) { sync(); return; }
      record.frame = view.requestAnimationFrame(() => { record.frame = null; sync(); });
    };
    if (view?.MutationObserver) {
      record.observer = new view.MutationObserver((mutations) => {
        if (mutations.some(({ target }) => !Array.from(record.owners).some((owner) => owner.contains(target)))) schedule();
      });
      record.observer.observe(nodeRoot, {
        subtree: true, childList: true, attributes: true,
        attributeFilter: ["data-id", "data-nodeid", "data-handleid", "data-parameter-name", "class", "stroke"],
      });
    }
    record.sync = sync;
    record.restoreParent = restoreParent;
    imageAssetImportHandleDecorations.set(nodeRoot, record);
  }
  record.owners.add(container);
  record.sync();
  let disposed = false;
  return () => {
    if (disposed) return;
    disposed = true;
    record.owners.delete(container);
    if (record.owners.size) return;
    record.observer?.disconnect();
    if (record.frame != null) view?.cancelAnimationFrame?.(record.frame);
    record.parents.forEach((snapshot, handle) => record.restoreParent(handle, snapshot));
    record.overlays.forEach((overlay) => overlay.remove());
    record.overlays.clear();
    imageAssetImportHandleDecorations.delete(nodeRoot);
  };
}

const IMAGE_ASSET_INTERNAL_TOGGLE_INTERACTIVE_SELECTOR = [
  ".project-switch",
  "[data-hmb-native-identity]",
  "[data-hmb-native-actions]",
  "button",
  "input",
  "select",
  "textarea",
  "a",
  "[role='button']",
  "[contenteditable='true']",
  "[contenteditable='']",
].join(",");

export function hmbImageAssetInternalToggleSurfaceForEvent(container, event) {
  if (!container || !event || event.type !== "dblclick") return null;
  if (event.defaultPrevented || Number(event.button ?? 0) !== 0) return null;
  const target = event.target?.nodeType === 3 ? event.target.parentElement : event.target;
  if (!target || !container.contains?.(target)) return null;
  const surface = target.closest?.("[data-library-toggle-surface]") || null;
  if (!surface || !container.contains?.(surface)) return null;
  const kind = surface.getAttribute?.("data-library-toggle-surface") || "";
  if (kind === "header") {
    if (!surface.classList?.contains?.("top")) return null;
    const interactive = target.closest?.(IMAGE_ASSET_INTERNAL_TOGGLE_INTERACTIVE_SELECTOR);
    if (interactive && surface.contains?.(interactive)) return null;
    return surface;
  }
  return null;
}

const IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES = Object.freeze([
  "height",
  "min-height",
  "max-height",
]);
const IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE = "data-hmb-image-asset-compact";
const IMAGE_ASSET_HOST_MEASUREMENT_ATTRIBUTE = "data-hmb-image-asset-host-measurement";
const IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE = "data-hmb-image-asset-resize-locked";
const IMAGE_ASSET_NATIVE_RESIZE_CONTROL_SELECTOR = ".react-flow__resize-control";

export function hmbSetImageAssetNativeResizeLocked(container, locked) {
  const next = Boolean(locked);
  const previousRoot = container?.__hmbImageAssetResizeLockRoot || null;
  const nodeRoot = next ? findNodeRoot(container) : previousRoot || findNodeRoot(container);
  if (!container || !nodeRoot || typeof nodeRoot !== "object") return false;
  if (next && previousRoot && previousRoot !== nodeRoot) {
    hmbSetImageAssetNativeResizeLocked(container, false);
  }
  if (!next) {
    const record = imageAssetNativeResizeLocks.get(nodeRoot);
    delete container.__hmbImageAssetResizeLockRoot;
    if (!record) return false;
    record.owners.delete(container);
    if (record.owners.size) return true;
    record.listeners.forEach(([type, handler, options]) => {
      try { nodeRoot.removeEventListener?.(type, handler, options); } catch (_error) {}
    });
    record.observer?.disconnect?.();
    record.styleElement?.remove?.();
    if (record.attribute.present) {
      nodeRoot.setAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE, record.attribute.value);
    } else {
      nodeRoot.removeAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE);
    }
    imageAssetNativeResizeLocks.delete(nodeRoot);
    return true;
  }

  let record = imageAssetNativeResizeLocks.get(nodeRoot);
  if (!record) {
    const attribute = {
      present: Boolean(nodeRoot.hasAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE)),
      value: nodeRoot.getAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE) || "",
    };
    const ownerDocument = nodeRoot.ownerDocument || container.ownerDocument
      || (typeof document !== "undefined" ? document : null);
    const styleElement = ownerDocument?.createElement?.("style") || null;
    if (styleElement) {
      styleElement.setAttribute?.("data-hmb-image-asset-resize-lock-style", "");
      styleElement.textContent = `[${IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE}="true"] ${IMAGE_ASSET_NATIVE_RESIZE_CONTROL_SELECTOR}{display:none!important;visibility:hidden!important;pointer-events:none!important;opacity:0!important}`;
      const styleHost = ownerDocument.head || ownerDocument.querySelector?.("head") || nodeRoot;
      styleHost?.appendChild?.(styleElement);
    }
    const blockNativeResizeStart = (event) => {
      const target = event?.target?.nodeType === 3 ? event.target.parentElement : event?.target;
      const control = target?.closest?.(IMAGE_ASSET_NATIVE_RESIZE_CONTROL_SELECTOR) || null;
      if (!control || !nodeRoot.contains?.(control)) return;
      event.preventDefault?.();
      event.stopImmediatePropagation?.();
      event.stopPropagation?.();
    };
    const options = { capture: true, passive: false };
    const listeners = ["pointerdown", "mousedown", "touchstart"].map((type) => {
      nodeRoot.addEventListener?.(type, blockNativeResizeStart, options);
      return [type, blockNativeResizeStart, options];
    });
    const Observer = ownerDocument?.defaultView?.MutationObserver
      || (typeof MutationObserver === "function" ? MutationObserver : null);
    let observer = null;
    if (Observer) {
      observer = new Observer(() => {
        const current = imageAssetNativeResizeLocks.get(nodeRoot);
        if (
          current?.owners?.size
          && nodeRoot.getAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE) !== "true"
        ) nodeRoot.setAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE, "true");
      });
      try {
        observer.observe(nodeRoot, {
          attributes: true,
          attributeFilter: [IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE],
        });
      } catch (_error) {
        observer = null;
      }
    }
    record = { owners: new Set(), attribute, styleElement, listeners, observer };
    imageAssetNativeResizeLocks.set(nodeRoot, record);
  }
  record.owners.add(container);
  container.__hmbImageAssetResizeLockRoot = nodeRoot;
  nodeRoot.setAttribute?.(IMAGE_ASSET_RESIZE_LOCK_ATTRIBUTE, "true");
  return true;
}

function hmbImageAssetNodeId(nodeRoot) {
  return clean(
    nodeRoot?.getAttribute?.("data-id")
    || nodeRoot?.getAttribute?.("data-node-id")
    || nodeRoot?.getAttribute?.("data-nodeid"),
  );
}

function hmbImageAssetNodeIdentity(nodeRoot) {
  const id = hmbImageAssetNodeId(nodeRoot);
  // Temporary ids are recyclable host labels, not stable node identities.
  // Key them by their exact shell until React Flow publishes the final id.
  return id && !id.endsWith("_temp") ? `id:${id}` : nodeRoot;
}

function hmbImageAssetTempFinalIdentityRename(previousId, nextId) {
  return previousId.endsWith("_temp") && nextId === previousId.slice(0, -5);
}

function hmbImageAssetCompactKeyHasOtherOwner(nodeKey, excludedContainer = null) {
  if (!nodeKey) return false;
  const sourceRoot = excludedContainer?.__hmbImageAssetRecordedNodeRoot;
  return Array.from(imageAssetMountedContainers).some((candidate) => (
    candidate !== excludedContainer
    && (candidate.__hmbImageAssetCompact === true
      || (sourceRoot && candidate.__hmbImageAssetRecordedNodeRoot === sourceRoot
        && candidate.hasAttribute?.(IMAGE_ASSET_HOST_MEASUREMENT_ATTRIBUTE)))
    && candidate.__hmbImageAssetRecordedNodeKey === nodeKey
  ));
}

function hmbReleaseImageAssetCompactKey(nodeKey, excludedContainer = null) {
  if (!nodeKey || hmbImageAssetCompactKeyHasOtherOwner(nodeKey, excludedContainer)) return false;
  return imageAssetCompactNodeKeys.delete(nodeKey);
}

// React Flow assigns a temporary data-id before finalizing a newly-created
// node. Record every identity observed by this mount so teardown never derives
// cleanup solely from the mutable, final DOM attribute. The exact `_temp` ->
// final rename is the only identity transition allowed to carry compact state;
// arbitrary id reuse is treated as a different node.
export function hmbImageAssetRecordedNodeIdentity(container) {
  if (!container) return null;
  const nodeRoot = findNodeRoot(container);
  const currentId = hmbImageAssetNodeId(nodeRoot);
  const currentKey = hmbImageAssetNodeIdentity(nodeRoot);
  if (!currentKey) return null;
  const hasRecordedKey = Object.prototype.hasOwnProperty.call(
    container,
    "__hmbImageAssetRecordedNodeKey",
  );
  const previousKey = hasRecordedKey
    ? container.__hmbImageAssetRecordedNodeKey
    : null;
  const previousId = clean(container.__hmbImageAssetRecordedNodeId);
  if (!hasRecordedKey) {
    container.__hmbImageAssetRecordedNodeKey = currentKey;
    container.__hmbImageAssetRecordedNodeId = currentId;
    container.__hmbImageAssetRecordedNodeRoot = nodeRoot;
  } else if (previousKey !== currentKey) {
    const carryCompact = hmbImageAssetTempFinalIdentityRename(previousId, currentId)
      && (
        imageAssetCompactNodeKeys.has(previousKey)
        || container.__hmbImageAssetCompact === true
      );
    hmbReleaseImageAssetCompactKey(previousKey, container);
    if (carryCompact) imageAssetCompactNodeKeys.add(currentKey);
    container.__hmbImageAssetRecordedNodeKey = currentKey;
    container.__hmbImageAssetRecordedNodeId = currentId;
    container.__hmbImageAssetRecordedNodeRoot = nodeRoot;
  } else {
    container.__hmbImageAssetRecordedNodeId = currentId;
    container.__hmbImageAssetRecordedNodeRoot = nodeRoot;
  }
  let recordedKeys = container.__hmbImageAssetRecordedNodeKeys;
  if (!(recordedKeys instanceof Set)) {
    recordedKeys = new Set();
    container.__hmbImageAssetRecordedNodeKeys = recordedKeys;
  }
  recordedKeys.add(currentKey);
  return currentKey;
}

export function hmbAttachImageAssetRegistryContainer(container) {
  if (!container) return null;
  imageAssetMountedContainers.add(container);
  return hmbImageAssetRecordedNodeIdentity(container);
}

export function hmbRememberImageAssetCompactRegistry(container, compactMode) {
  const nodeKey = hmbImageAssetRecordedNodeIdentity(container);
  if (!nodeKey) return false;
  if (compactMode) imageAssetCompactNodeKeys.add(nodeKey);
  else imageAssetCompactNodeKeys.delete(nodeKey);
  return imageAssetCompactNodeKeys.has(nodeKey);
}

export function hmbImageAssetCompactRegistryHas(container) {
  const nodeKey = hmbImageAssetRecordedNodeIdentity(container);
  return !!nodeKey && imageAssetCompactNodeKeys.has(nodeKey);
}

export function hmbDetachImageAssetRegistryContainer(container) {
  if (!container) return false;
  if (!imageAssetMountedContainers.has(container)) {
    delete container.__hmbImageAssetRecordedNodeKey;
    delete container.__hmbImageAssetRecordedNodeId;
    delete container.__hmbImageAssetRecordedNodeRoot;
    delete container.__hmbImageAssetRecordedNodeKeys;
    return false;
  }
  const nodeRoot = findNodeRoot(container);
  hmbImageAssetRecordedNodeIdentity(container);
  const recordedKeys = container.__hmbImageAssetRecordedNodeKeys instanceof Set
    ? Array.from(container.__hmbImageAssetRecordedNodeKeys)
    : [container.__hmbImageAssetRecordedNodeKey].filter(Boolean);
  const wasMounted = imageAssetMountedContainers.delete(container);
  recordedKeys.forEach((nodeKey) => hmbReleaseImageAssetCompactKey(nodeKey, container));
  const currentKey = hmbImageAssetNodeIdentity(nodeRoot);
  if (!currentKey || !imageAssetCompactNodeKeys.has(currentKey)) {
    nodeRoot?.removeAttribute?.(IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE);
  }
  delete container.__hmbImageAssetRecordedNodeKey;
  delete container.__hmbImageAssetRecordedNodeId;
  delete container.__hmbImageAssetRecordedNodeRoot;
  delete container.__hmbImageAssetRecordedNodeKeys;
  return wasMounted;
}

function hmbImageAssetStyleValue(element, property) {
  const style = element?.style;
  if (!style) return { value: "", priority: "" };
  if (typeof style.getPropertyValue === "function") {
    return {
      value: style.getPropertyValue(property) || "",
      priority: style.getPropertyPriority?.(property) || "",
    };
  }
  const camel = property.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
  return { value: clean(style[camel]), priority: "" };
}

function hmbSetImageAssetStyleValue(element, property, value, priority = "important") {
  const style = element?.style;
  if (!style) return;
  const previous = hmbImageAssetStyleValue(element, property);
  if (previous.value === value && previous.priority === priority) return;
  if (typeof style.setProperty === "function") {
    style.setProperty(property, value, priority);
    return;
  }
  const camel = property.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
  style[camel] = value;
}

function hmbRestoreImageAssetStyleValue(element, property, snapshot) {
  const style = element?.style;
  if (!style) return;
  if (snapshot?.value) {
    hmbSetImageAssetStyleValue(element, property, snapshot.value, snapshot.priority || "");
    return;
  }
  if (typeof style.removeProperty === "function") style.removeProperty(property);
  else {
    const camel = property.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
    style[camel] = "";
  }
}

function hmbImageAssetLayoutHeight(element) {
  const offset = Number(element?.offsetHeight) || 0;
  if (offset > 0) return offset;
  try {
    const height = Number(element?.getBoundingClientRect?.()?.height) || 0;
    if (height > 0) return height;
  } catch (_error) {}
  return Number.parseFloat(hmbImageAssetStyleValue(element, "height").value) || 0;
}

function hmbImageAssetOffsetWithin(element, ancestor) {
  // offsetTop is relative to offsetParent, not parentElement. Summing it for
  // every wrapper counts the same native input rows several times. Rects also
  // reflect list expansion; remove the canvas zoom before using the distance.
  try {
    const outer = ancestor?.getBoundingClientRect?.();
    const inner = element?.getBoundingClientRect?.();
    const width = Number(ancestor?.offsetWidth) || 0;
    const zoom = width > 0 ? Number(outer?.width) / width : 0;
    const delta = Number(inner?.top) - Number(outer?.top);
    if (zoom > 0 && Number.isFinite(delta)) return Math.max(0, delta / zoom);
  } catch (_error) {}
  let offset = 0;
  for (let current = element, depth = 0; current && depth < 16; depth += 1) {
    if (current === ancestor) return Math.max(0, offset);
    offset += Number(current.offsetTop) || 0;
    current = current.offsetParent;
  }
  return null;
}

function hmbImageAssetCompactSummaryHeight(summary) {
  const measured = Number(summary?.scrollHeight) || Number(summary?.offsetHeight) || 0;
  if (measured > 0) return measured;
  const rows = Array.from(summary?.querySelectorAll?.("[data-compact-shot-row]") || []);
  if (!rows.length) return 1;
  const rowsHeight = rows.reduce((total, row) => {
    const ownHeight = hmbImageAssetLayoutHeight(row);
    if (ownHeight > 0) return total + ownHeight;
    const hasAssets = Boolean(row.querySelectorAll?.("[data-compact-asset-key]")?.length);
    return total + (hasAssets ? 180 : 80);
  }, 0);
  return rowsHeight + Math.max(0, rows.length - 1) * 6 + 12;
}

function hmbImageAssetMountIsVisible(container) {
  for (let current = container, depth = 0; current && depth < 16; depth += 1) {
    if (current.hidden || current.hasAttribute?.("hidden")) return false;
    let computed = null;
    try { computed = current.ownerDocument?.defaultView?.getComputedStyle?.(current); } catch (_error) {}
    const display = clean(computed?.display || current.style?.display).toLowerCase();
    const visibility = clean(computed?.visibility || current.style?.visibility).toLowerCase();
    const opacity = Number.parseFloat(computed?.opacity || current.style?.opacity);
    if (display === "none" || ["hidden", "collapse"].includes(visibility) || opacity === 0) return false;
    current = current.parentElement;
  }
  try {
    if (typeof container?.getClientRects === "function" && container.getClientRects().length === 0) {
      return false;
    }
  } catch (_error) {}
  return true;
}

function hmbCaptureImageAssetExpandedGeometry(container) {
  if (!container || container.__hmbImageAssetExpandedGeometry) {
    return container?.__hmbImageAssetExpandedGeometry || null;
  }
  const nodeRoot = findNodeRoot(container);
  const root = container.querySelector?.(".hmb-image-assets");
  if (!nodeRoot || nodeRoot === container || !nodeRoot.style || !root) return null;
  const shells = [];
  for (let current = container, depth = 0; current && depth < 16; depth += 1) {
    if (current.style) shells.push(current);
    if (current === nodeRoot) break;
    current = current.parentElement;
  }
  if (!shells.includes(nodeRoot)) return null;
  const records = shells.map((element) => ({
    element,
    properties: Object.fromEntries(IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES.map(
      (property) => [property, hmbImageAssetStyleValue(element, property)],
    )),
  }));
  const expandedNodeHeight = hmbImageAssetLayoutHeight(nodeRoot);
  const expandedWidgetHeight = hmbImageAssetLayoutHeight(root);
  const widgetOffset = hmbImageAssetOffsetWithin(root, nodeRoot);
  const heightDifference = expandedNodeHeight > expandedWidgetHeight
    ? expandedNodeHeight - expandedWidgetHeight
    : 0;
  // In Griptape 0.122 every native row precedes the custom widget.  Its actual
  // top offset is therefore the chrome delta.  A fixed expanded node can have
  // unused height below the widget; treating nodeHeight-widgetHeight as chrome
  // recreates the large black tail compact mode is meant to remove.
  const chromeHeight = Math.max(0, widgetOffset > 0 ? widgetOffset : heightDifference);
  const geometry = { nodeRoot, records, expandedNodeHeight, chromeHeight };
  container.__hmbImageAssetExpandedGeometry = geometry;
  return geometry;
}

function hmbRequestImageAssetNodeInternals(container, nodeRoot) {
  const updater = container?.__hmbImageAssetUpdateNodeInternals
    || container?.updateNodeInternals
    || null;
  if (typeof updater !== "function") return false;
  const nodeId = clean(
    nodeRoot?.getAttribute?.("data-id")
    || nodeRoot?.getAttribute?.("data-node-id")
    || nodeRoot?.getAttribute?.("data-nodeid"),
  );
  try {
    updater(nodeId || nodeRoot);
    return true;
  } catch (_error) {
    return false;
  }
}

export function hmbSetImageAssetCompactShellGeometry(container, compactMode) {
  if (!container) return false;
  if (!compactMode) {
    hmbStopImageAssetCompactGeometryObserver(container);
    const geometry = container.__hmbImageAssetExpandedGeometry;
    if (!geometry) return false;
    geometry.records.slice().reverse().forEach(({ element, properties }) => {
      IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES.forEach((property) => {
        hmbRestoreImageAssetStyleValue(element, property, properties[property]);
      });
    });
    delete container.__hmbImageAssetExpandedGeometry;
    hmbRequestImageAssetNodeInternals(container, geometry.nodeRoot);
    return true;
  }
  const geometry = hmbCaptureImageAssetExpandedGeometry(container);
  const summary = container.querySelector?.("[data-library-compact-summary]");
  if (!geometry || !summary) return false;
  // React can replace row wrappers when a native ParameterList changes. Only
  // size the current ancestor chain, and retain each original style for exit.
  const activeShells = new Set([geometry.nodeRoot]);
  for (let element = container, depth = 0; element && depth < 16; depth += 1, element = element.parentElement) {
    if (element === geometry.nodeRoot) break;
    activeShells.add(element);
    if (!geometry.records.some((record) => record.element === element)) {
      geometry.records.push({ element, properties: Object.fromEntries(
        IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES.map((property) => [property, hmbImageAssetStyleValue(element, property)]),
      ) });
    }
    hmbSetImageAssetStyleValue(element, "height", "auto");
    hmbSetImageAssetStyleValue(element, "min-height", "0px");
    hmbSetImageAssetStyleValue(element, "max-height", "none");
  }
  geometry.records = geometry.records.filter(({ element, properties }) => {
    if (activeShells.has(element)) return true;
    IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES.forEach((property) => {
      hmbRestoreImageAssetStyleValue(element, property, properties[property]);
    });
    return false;
  });
  const root = container.querySelector?.(".hmb-image-assets");
  const liveChrome = hmbImageAssetOffsetWithin(root, geometry.nodeRoot);
  if (liveChrome != null) geometry.chromeHeight = liveChrome;
  const fixedTop = container.querySelector?.(".top[data-library-toggle-surface='header']");
  const fixedTopHeight = hmbImageAssetLayoutHeight(fixedTop) || 58;
  const targetHeight = Math.max(
    1,
    Math.ceil(
      geometry.chromeHeight
      + fixedTopHeight
      + hmbImageAssetCompactSummaryHeight(summary)
      + 2, // widget border; never trim the last compact Shot row
    ),
  );
  const height = `${targetHeight}px`;
  const changed = IMAGE_ASSET_COMPACT_GEOMETRY_PROPERTIES.some((property) => (
    hmbImageAssetStyleValue(geometry.nodeRoot, property).value !== height
    || hmbImageAssetStyleValue(geometry.nodeRoot, property).priority !== "important"
  ));
  hmbSetImageAssetStyleValue(geometry.nodeRoot, "height", height);
  hmbSetImageAssetStyleValue(geometry.nodeRoot, "min-height", height);
  hmbSetImageAssetStyleValue(geometry.nodeRoot, "max-height", height);
  if (changed) hmbRequestImageAssetNodeInternals(container, geometry.nodeRoot);
  hmbWatchImageAssetCompactGeometry(container);
  return true;
}

function hmbStopImageAssetCompactGeometryObserver(container) {
  const watch = container?.__hmbImageAssetCompactGeometryObserver;
  if (!watch) return;
  watch.mutations?.disconnect?.();
  watch.resize?.disconnect?.();
  if (watch.frame != null) watch.view.cancelAnimationFrame?.(watch.frame);
  delete container.__hmbImageAssetCompactGeometryObserver;
}

function hmbWatchImageAssetCompactGeometry(container) {
  const geometry = container.__hmbImageAssetExpandedGeometry;
  const nodeRoot = geometry?.nodeRoot;
  const view = nodeRoot?.ownerDocument?.defaultView;
  if (!nodeRoot || !view?.requestAnimationFrame) return;
  let watch = container.__hmbImageAssetCompactGeometryObserver;
  if (watch && watch.nodeRoot !== nodeRoot) {
    hmbStopImageAssetCompactGeometryObserver(container);
    watch = null;
  }
  if (!watch) {
    watch = { nodeRoot, view, frame: null, targets: new Set() };
    const schedule = () => {
      if (watch.frame != null) return;
      watch.frame = view.requestAnimationFrame(() => {
        watch.frame = null;
        if (container.__hmbImageAssetCompactGeometryObserver !== watch) return;
        if (!container.__hmbImageAssetCompact || !hmbImageAssetMountIsVisible(container)) return;
        hmbSetImageAssetCompactShellGeometry(container, true);
      });
    };
    // No polling or state publication. Native input rows change outside the
    // widget's props/update path; observe their layout, not thumbnail churn.
    if (view.MutationObserver) {
      // React Flow translates the whole node while dragging. Measuring that
      // unchanged layout at fractional zoom can move the rounded height by 1px.
      const shellStyleKey = () => (nodeRoot.style.cssText || "")
        .replace(/(^|;)\s*transform:[^;]*;/, "$1").trim();
      let previousStyle = shellStyleKey();
      watch.mutations = new view.MutationObserver((records) => {
        let checkStyle = false, changed = false;
        for (const { target, attributeName } of records) {
          if (target === nodeRoot && attributeName === "style") checkStyle = true;
          else if (!container.contains?.(target)) changed = true;
        }
        if (checkStyle) {
          const next = shellStyleKey();
          if (next !== previousStyle) changed = true;
          previousStyle = next;
        }
        if (changed) schedule();
      });
      watch.mutations.observe(nodeRoot, {
        subtree: true, childList: true, attributes: true,
        attributeFilter: ["style", "class", "hidden", "aria-expanded"],
      });
    }
    if (view.ResizeObserver) watch.resize = new view.ResizeObserver(schedule);
    container.__hmbImageAssetCompactGeometryObserver = watch;
  }
  const targets = new Set([container.querySelector?.("[data-library-compact-summary]")]);
  for (let element = container, depth = 0; element && depth < 16; depth += 1, element = element.parentElement) {
    targets.add(element);
    if (element === nodeRoot) break;
    // Includes IMAGE_IMPORT_IN and any live import children, without changing
    // their native controls or the input handles used for connections.
    Array.from(element.parentElement?.children || []).forEach((sibling) => {
      if (sibling !== element && !["STYLE", "SCRIPT"].includes(sibling.tagName)) targets.add(sibling);
    });
  }
  targets.delete(null);
  targets.delete(undefined);
  watch.targets.forEach((element) => { if (!targets.has(element)) watch.resize?.unobserve?.(element); });
  targets.forEach((element) => { if (!watch.targets.has(element)) watch.resize?.observe?.(element); });
  watch.targets = targets;
}

function hmbCancelImageAssetCompactGeometrySettle(container) {
  const handle = container?.__hmbImageAssetCompactGeometryFrame;
  if (handle != null && typeof cancelAnimationFrame === "function") cancelAnimationFrame(handle);
  if (container) {
    delete container.__hmbImageAssetCompactGeometryFrame;
    delete container.__hmbImageAssetCompactGeometryFramesLeft;
  }
}

function hmbSettleImageAssetCompactGeometry(container) {
  hmbCancelImageAssetCompactGeometrySettle(container);
  if (typeof requestAnimationFrame !== "function") return false;
  container.__hmbImageAssetCompactGeometryFramesLeft = 3;
  const settle = () => {
    delete container.__hmbImageAssetCompactGeometryFrame;
    const root = container?.querySelector?.(".hmb-image-assets");
    if (!root || root.getAttribute?.("data-library-compact") !== "true") {
      delete container.__hmbImageAssetCompactGeometryFramesLeft;
      return;
    }
    hmbSetImageAssetCompactShellGeometry(container, true);
    const framesLeft = Math.max(0, Number(container.__hmbImageAssetCompactGeometryFramesLeft) - 1);
    container.__hmbImageAssetCompactGeometryFramesLeft = framesLeft;
    if (framesLeft > 0) container.__hmbImageAssetCompactGeometryFrame = requestAnimationFrame(settle);
    else delete container.__hmbImageAssetCompactGeometryFramesLeft;
  };
  container.__hmbImageAssetCompactGeometryFrame = requestAnimationFrame(settle);
  return true;
}

export function hmbSetImageAssetLibraryCompact(container, compactMode, options = {}) {
  const root = container?.querySelector?.(".hmb-image-assets");
  const summary = root?.querySelector?.("[data-library-compact-summary]");
  let expanded = root?.querySelector?.("[data-library-expanded]")
    || container?.__hmbImageAssetExpandedElement
    || container?.__hmbImageAssetExpandedFragment?.querySelector?.("[data-library-expanded]")
    || null;
  if (!root || !expanded || !summary) return false;
  const next = Boolean(compactMode);
  if (Boolean(container.__hmbImageAssetCompact) === next) {
    hmbSetImageAssetNativeResizeLocked(container, next);
    return true;
  }
  const ownsGeometry = options.geometry !== false
    && (options.forceGeometry === true || hmbImageAssetMountIsVisible(container));
  hmbCancelImageAssetCompactGeometrySettle(container);
  if (next && ownsGeometry) hmbCaptureImageAssetExpandedGeometry(container);
  if (next) hmbSetImageAssetNativeResizeLocked(container, true);
  root.setAttribute?.("data-library-compact", next ? "true" : "false");
  if (next) {
    container.__hmbImageAssetCompactUiMemory = captureImageAssetUi(
      container,
      container.__hmbImageAssetLatestState || {},
    );
    container.__hmbImageAssetExpandedElement = expanded;
    const ownerDocument = root.ownerDocument || container.ownerDocument
      || (typeof document !== "undefined" ? document : null);
    const fragment = ownerDocument?.createDocumentFragment?.();
    if (fragment) {
      fragment.appendChild(expanded);
      container.__hmbImageAssetExpandedFragment = fragment;
    } else {
      expanded.hidden = true;
    }
    summary.hidden = false;
    hmbSetImageAssetCompactSummaryActive(summary, true);
    container.__hmbImageAssetCompact = true;
    if (ownsGeometry) {
      hmbSetImageAssetCompactShellGeometry(container, true);
      hmbSettleImageAssetCompactGeometry(container);
    }
  } else {
    if (expanded.parentElement !== root && expanded.parentNode !== root) {
      root.insertBefore?.(expanded, summary);
    }
    expanded.hidden = false;
    summary.hidden = true;
    hmbSetImageAssetCompactSummaryActive(summary, false);
    container.__hmbImageAssetCompact = false;
    if (container.__hmbImageAssetExpandedGeometry) {
      hmbSetImageAssetCompactShellGeometry(container, false);
    }
    hmbSetImageAssetNativeResizeLocked(container, false);
    restoreImageAssetUi(
      container,
      container.__hmbImageAssetLatestState || {},
      container.__hmbImageAssetCompactUiMemory,
    );
    delete container.__hmbImageAssetExpandedFragment;
    delete container.__hmbImageAssetExpandedElement;
  }
  return true;
}

function hmbSetImageAssetLibraryCompactGroup(container, compactMode) {
  const nodeKey = hmbImageAssetRecordedNodeIdentity(container);
  const candidates = [container, ...Array.from(imageAssetMountedContainers).filter(
    (candidate) => (
      candidate !== container
      && !candidate.hasAttribute?.(IMAGE_ASSET_HOST_MEASUREMENT_ATTRIBUTE)
      && hmbImageAssetRecordedNodeIdentity(candidate) === nodeKey
    ),
  )];
  hmbRememberImageAssetCompactRegistry(container, compactMode);
  candidates.forEach((candidate) => {
    const candidateRoot = findNodeRoot(candidate);
    if (compactMode) candidateRoot?.setAttribute?.(IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE, "true");
    else candidateRoot?.removeAttribute?.(IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE);
  });
  const changed = candidates.map((candidate, index) => ({
    candidate,
    ok: hmbSetImageAssetLibraryCompact(candidate, compactMode, {
      geometry: index === 0,
      forceGeometry: index === 0,
    }),
  }));
  if (!compactMode) {
    changed.forEach(({ candidate, ok }) => {
      if (ok) candidate.__hmbImageAssetRefreshAfterCompactExpand?.();
    });
  }
  return changed.some(({ ok }) => ok);
}

export function hmbPrepareImageAssetCanvasGestures(container) {
  if (!container) return;
  container.querySelectorAll?.(".tree,.shot-stack,.tray-scroll,[data-compact-shot-assets]")?.forEach(element => element.classList?.add("nowheel"));
  container.classList?.remove("nopan");
  container.classList?.add("nodrag");
  const dashboard = container.querySelector?.(".hmb-image-assets");
  dashboard?.classList?.remove("nopan", "nowheel");
  dashboard?.classList?.add("nodrag");
}

function hmbImageAssetWheelPixels(event, viewportHeight) {
  const mode = Number(event?.deltaMode) || 0;
  const unit = mode === 1
    ? 40
    : mode === 2
      ? Math.max(1, Number(viewportHeight) || 1)
      : 1;
  return {
    left: (Number(event?.deltaX) || 0) * unit,
    top: (Number(event?.deltaY) || 0) * unit,
  };
}

export function hmbInstallImageAssetScrollGestures(container, on) {
  const assetScroll = container?.querySelector?.("[data-asset-scroll]");
  if (!assetScroll || typeof on !== "function") return null;
  // React Flow treats `nowheel` as a local no-zoom island. It is deliberately
  // scoped to the asset viewport; the rest of the node keeps canvas zoom.
  // Middle-button gestures are deliberately left untouched so Griptape owns
  // whole-canvas panning even when the pointer is over an image card. The
  // host's middle-button path bypasses `nopan`; other local drag gestures do not.
  assetScroll.classList?.add("nowheel");

  const stopLocalGesture = (event) => {
    event?.preventDefault?.();
    event?.stopPropagation?.();
  };

  on(assetScroll, "wheel", (event) => {
    const delta = hmbImageAssetWheelPixels(event, assetScroll.clientHeight);
    if (!delta.left && !delta.top) return;
    assetScroll.scrollLeft = (Number(assetScroll.scrollLeft) || 0) + delta.left;
    assetScroll.scrollTop = (Number(assetScroll.scrollTop) || 0) + delta.top;
    stopLocalGesture(event);
  }, { passive: false });
  return assetScroll;
}

function isSelectedNodeRoot(root) {
  if (!root) return false;
  if (root.classList?.contains("selected")) return true;
  if (clean(root.getAttribute?.("aria-selected")).toLowerCase() === "true") return true;
  if (clean(root.getAttribute?.("data-selected")).toLowerCase() === "true") return true;
  return Boolean(root.querySelector?.(
    ".react-flow__resize-control,.react-flow__node-resizer,[class*='node-resizer']",
  ));
}

function hmbImageAssetDeleteEditingTarget(event) {
  return Boolean(event?.target?.closest?.(
    "input,textarea,select,[contenteditable='true'],[contenteditable=''],[role='textbox'],.CodeMirror,.cm-editor",
  ));
}

export function hmbGuardSelectedNodeKeyboardDelete(container, event) {
  if (!["Backspace", "Delete"].includes(event?.key)) return false;
  if (container?.ownerDocument?.documentElement?.getAttribute?.("data-hmb-native-deletion-guard") === "engine-preflight") return false;
  if (event?.target?.closest?.("[data-hmb-node-delete-protected='true']")) return false;
  if (hmbImageAssetDeleteEditingTarget(event)) return false;
  if (!isSelectedNodeRoot(findNodeRoot(container))) return false;
  event.preventDefault?.();
  event.stopPropagation?.();
  event.stopImmediatePropagation?.();
  return true;
}

function nativeProjectRootElements(container, root = findNodeRoot(container)) {
  if (!root?.querySelectorAll) return [];
  const selectors = [
    '[data-parameter-name="PROJECT_ROOT"] input',
    '[data-parameter-name="PROJECT_ROOT"] textarea',
    '[data-parameter="PROJECT_ROOT"] input',
    '[data-parameter="PROJECT_ROOT"] textarea',
    '[data-parameter-key="PROJECT_ROOT"] input',
    '[data-parameter-key="PROJECT_ROOT"] textarea',
    'input[name="PROJECT_ROOT"]',
    'textarea[name="PROJECT_ROOT"]',
    'input[id*="PROJECT_ROOT" i]',
    'textarea[id*="PROJECT_ROOT" i]',
    'input[aria-label*="PROJECT_ROOT" i]',
    'textarea[aria-label*="PROJECT_ROOT" i]',
  ];
  const found = [];
  const seen = new Set();
  selectors.forEach((selector) => {
    root.querySelectorAll(selector).forEach((element) => {
      if (container.contains?.(element) || seen.has(element)) return;
      seen.add(element);
      found.push(element);
    });
  });
  return found;
}

function nativeProjectRootHosts(container, root) {
  if (!root?.querySelectorAll) return [];
  const found = [];
  const seen = new Set();
  const add = (host) => {
    if (!host || host === root || container.contains?.(host) || host.contains?.(container) || seen.has(host)) return;
    seen.add(host);
    found.push(host);
  };
  [
    '[data-parameter-name="PROJECT_ROOT"]',
    '[data-parameter-name="HMB_SITE_FOLDER_DRAFT"]',
    '[data-parameter="PROJECT_ROOT"]',
    '[data-parameter-key="PROJECT_ROOT"]',
    '[data-parameter-id*="PROJECT_ROOT" i]',
    '[aria-label*="PROJECT_ROOT" i]',
  ].forEach((selector) => root.querySelectorAll(selector).forEach(add));
  nativeProjectRootElements(container, root).forEach((element) => {
    add(element.closest?.(
      '[data-parameter-name], [data-parameter], [data-parameter-key], [data-parameter-id], [role="group"]',
    ) || element.parentElement);
  });
  return found;
}

export function hmbCollapseNativeProjectRootRows(container) {
  return hmbApplyNativeProjectRootRowLayout(container, false);
}

const HMB_PROJECT_ROOT_BRANCH_STYLES = [
  ["min-height", "0px"], ["max-height", "0px"], ["margin", "0px"],
  ["padding", "0px"], ["border", "0px"], ["flex", "0 0 0px"], ["overflow", "hidden"],
];
const HMB_PROJECT_ROOT_WRAPPER_STYLES = [["height", "0px"], ...HMB_PROJECT_ROOT_BRANCH_STYLES];
const HMB_PROJECT_ROOT_CONCEALED_STYLES = [
  ["position", "absolute"], ["left", "-100000px"], ["width", "1px"], ["height", "1px"],
  ["overflow", "hidden"], ["opacity", "0"], ["pointer-events", "none"],
];

function hmbHasImageAssetInlineStyles(element, styles) {
  return styles.every(([property, value]) => {
    const current = hmbImageAssetStyleValue(element, property);
    return current.value === value && current.priority === "important";
  });
}

function hmbApplyNativeProjectRootRowLayout(container, concealHosts) {
  const shell = findNodeRoot(container);
  const hosts = nativeProjectRootHosts(container, shell);
  // Native collapsed footers can contain a third, opacity:0 widget copy in
  // addition to the regular visibility:hidden measurement row. Neither copy
  // may prune the live node's authoring column through a sibling PROJECT_ROOT.
  if (!hosts.length || (!concealHosts && !hmbImageAssetMountIsVisible(container))) return 0;
  const branches = [];
  for (const host of hosts) {
    let branch = host;
    while (
      branch?.parentElement
      && branch.parentElement !== shell
      && !branch.parentElement.contains?.(container)
      && !branch.parentElement.querySelector?.(".hmb-image-assets")
      && !clean(branch.parentElement.className).toLowerCase().includes("react-flow__")
    ) {
      branch = branch.parentElement;
    }
    if (!branch?.style || branch === shell || branch.contains?.(container)
        || branch.querySelector?.(".hmb-image-assets")) continue;
    // A direct native row receives its final height during concealment below.
    const styles = concealHosts && hosts.includes(branch)
      ? HMB_PROJECT_ROOT_BRANCH_STYLES
      : HMB_PROJECT_ROOT_WRAPPER_STYLES;
    branches.push({ branch, styles });
  }
  if (concealHosts) {
    // Native rows can be replaced or restyled by the editor. Inspect the current
    // inline declarations first so that routine widget refreshes need no layout read.
    const branchesCollapsed = branches.every(({ branch, styles }) => (
      branch.dataset.hmbProjectRootLayoutCollapsed === "1" && hmbHasImageAssetInlineStyles(branch, styles)
    ));
    const hostsConcealed = branchesCollapsed && hosts.every((host) => (
      host.inert && host.getAttribute("aria-hidden") === "true"
      && hmbHasImageAssetInlineStyles(host, HMB_PROJECT_ROOT_CONCEALED_STYLES)
    ));
    if (hostsConcealed || !hmbImageAssetMountIsVisible(container)) return 0;
  }
  branches.forEach(({ branch, styles }) => {
    if (branch.dataset.hmbProjectRootLayoutCollapsed !== "1") {
      branch.dataset.hmbProjectRootLayoutCollapsed = "1";
    }
    styles.forEach(([property, value]) => {
      hmbSetImageAssetStyleValue(branch, property, value);
    });
  });
  if (concealHosts) {
    hosts.forEach((host) => {
      // Conceal the native folder controls from keyboard navigation as well,
      // including any inputs or browse buttons replaced later by the editor.
      if (!host.inert) host.inert = true;
      if (host.getAttribute("aria-hidden") !== "true") host.setAttribute("aria-hidden", "true");
      HMB_PROJECT_ROOT_CONCEALED_STYLES.forEach(([property, value]) => {
        hmbSetImageAssetStyleValue(host, property, value);
      });
    });
  }
  return branches.length;
}

function concealNativeProjectRootPicker(container) {
  hmbApplyNativeProjectRootRowLayout(container, true);
}

function hmbInstallShotHierarchyDragging(dialog, doc) {
  const view = doc.defaultView;
  let drag = null;
  let moved = false;
  let scale = 1;
  let userScale = null;
  const geometry = () => {
    const rect = dialog.getBoundingClientRect();
    return {
      rect,
      baseWidth: rect.width / scale,
      baseHeight: rect.height / scale,
      sx: rect.width / (scale * dialog.offsetWidth) || 1,
      sy: rect.height / (scale * dialog.offsetHeight) || 1,
    };
  };
  const place = (left, top, g) => {
    const x = Math.max(0, Math.min(view.innerWidth - g.rect.width, left));
    const y = Math.max(0, Math.min(view.innerHeight - g.rect.height, top));
    Object.assign(dialog.style, { margin: "0", right: "auto", bottom: "auto", left: `${x / g.sx}px`, top: `${y / g.sy}px` });
  };
  const fitScale = (requested, g) => {
    // All controls share the same design coordinates. Fit the whole dialog,
    // keeping the user's preferred zoom independent of temporary viewport limits.
    const maximum = Math.min(1.8, view.innerWidth / g.baseWidth, view.innerHeight / g.baseHeight);
    const initial = Math.min(1, view.innerWidth * .94 / g.baseWidth, Math.max(1, view.innerHeight - 24) / g.baseHeight);
    scale = Math.min(maximum, Math.max(initial, requested ?? initial));
    dialog.style.transformOrigin = "0 0";
    dialog.style.transform = scale === 1 ? "" : `scale(${scale})`;
  };
  const clampPosition = () => {
    if (!dialog.open) return;
    let ancestorZoom = 1;
    for (let ancestor = dialog.parentElement; ancestor; ancestor = ancestor.parentElement) {
      const raw = String(view.getComputedStyle(ancestor).zoom || "1");
      const zoom = Number.parseFloat(raw) / (raw.endsWith("%") ? 100 : 1);
      if (Number.isFinite(zoom) && zoom > 0) ancestorZoom *= zoom;
    }
    // Chromium's top layer needs inverse ancestor zoom for accurate hit testing.
    dialog.style.zoom = String(1 / ancestorZoom);
    fitScale(userScale, geometry());
    const g = geometry();
    place(moved ? g.rect.left : (view.innerWidth - g.rect.width) / 2,
      moved ? g.rect.top : (view.innerHeight - g.rect.height) / 2, g);
  };
  const editable = target => target?.closest?.("button,input,textarea,select,option,a,[contenteditable='true']");
  dialog.addEventListener("pointerdown", event => {
    if (drag || editable(event.target)) return;
    const middle = event.button === 1;
    if (!middle && (event.button !== 0 || !event.target.closest?.("[data-hier-drag-handle]"))) return;
    const g = geometry();
    drag = { id: event.pointerId, middle, start: event.timeStamp, x: event.clientX, y: event.clientY,
      left: g.rect.left, top: g.rect.top, scale, g, travelled: false };
    dialog.setPointerCapture?.(event.pointerId);
    event.preventDefault(); event.stopPropagation();
  });
  dialog.addEventListener("pointermove", event => {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (drag.middle) {
      if (!drag.travelled && Math.hypot(dx, dy) < 5) return;
      drag.travelled = true;
      fitScale(drag.scale * Math.exp(-dy / 260), drag.g);
      if (scale === drag.scale && !drag.resized) return;
      drag.resized = moved = true;
      userScale = scale;
      const g = geometry(), ratio = scale / drag.scale;
      place(drag.x - (drag.x - drag.left) * ratio, drag.y - (drag.y - drag.top) * ratio, g);
    } else {
      moved = true;
      place(drag.left + dx, drag.top + dy, drag.g);
    }
    event.preventDefault(); event.stopPropagation();
  });
  const stop = event => {
    if (!drag || event.pointerId !== drag.id) return;
    if (event.type === "pointerup" && drag.middle && !drag.travelled && event.timeStamp - drag.start < 500) {
      moved = true;
      place(drag.left + view.innerWidth / 2 - drag.x, drag.top + view.innerHeight / 2 - drag.y, drag.g);
    }
    drag = null;
  };
  dialog.addEventListener("pointerup", stop);
  dialog.addEventListener("pointercancel", stop);
  dialog.addEventListener("lostpointercapture", stop);
  dialog.addEventListener("auxclick", event => {
    if (event.button === 1 && !editable(event.target)) event.preventDefault();
  });
  view.addEventListener("resize", clampPosition);
  const dispose = () => view.removeEventListener("resize", clampPosition);
  dispose.reposition = clampPosition;
  return dispose;
}

// Measure the original gaps once. Moving neighbours must never change the
// hit test, even at a non-default canvas zoom or with a collapsed group.
function hmbInstallHierarchySorting(list, events, canEdit, commitOrder) {
  const view = list.ownerDocument.defaultView;
  let drag = null;
  const unitsFor = handle => {
    const parent = handle.closest("[data-hier-children]") || list;
    return [...parent.querySelectorAll(":scope > .hier-row")].map(row => {
      const next = row.nextElementSibling;
      const children = next?.matches("[data-hier-children]") ? next : null;
      const handles = [row.querySelector("[data-hier-reorder]"), ...(children?.querySelectorAll("[data-hier-reorder]") || [])];
      const rows = handles.map(h => h.closest(".hier-row")).filter(node => node.getClientRects().length)
        .map(node => ({ node, rect: node.getBoundingClientRect() }));
      return { handles, rows, middle: (rows[0].rect.top + rows.at(-1).rect.bottom) / 2 };
    });
  };
  const insert = (units, from, to) => {
    if (to < 0 || to >= units.length || from === to || !canEdit()) return;
    const [unit] = units.splice(from, 1);
    units.splice(to, 0, unit);
    commitOrder(units.flatMap(item => item.handles.map(h => h.dataset.hierReorder)), unit.handles[0]);
  };
  const stop = () => {
    if (!drag) return;
    const { slots, pointer, handle } = drag;
    drag = null;
    list.classList.remove("hier-sorting");
    for (const { node } of slots) {
      node.classList.remove("hier-lift", "hier-slide", "hier-drop-space");
      node.style.removeProperty("--hier-shift");
    }
    if (handle.hasPointerCapture(pointer)) handle.releasePointerCapture(pointer);
  };
  const move = event => {
    if (!drag || event.pointerId !== drag.pointer) return;
    const { units, from, slots, bounds, scale, y } = drag;
    const source = units[from], dy = event.clientY - y;
    if (!drag.started && Math.abs(dy) < 4) return;
    const inside = event.clientX >= bounds.left && event.clientX <= bounds.right
      && event.clientY >= slots[0].rect.top - 5 * scale && event.clientY <= bounds.bottom + 5 * scale;
    const dest = inside ? units.filter(unit => unit !== source && event.clientY >= unit.middle).length : from;
    // Only the controls slide. The numbered frames and their colours stay
    // at the same coordinates throughout the entire gesture.
    if (!drag.started || dest !== drag.to || inside !== drag.inside) {
      list.classList.add("hier-sorting");
      const preview = units.filter(unit => unit !== source);
      preview.splice(dest, 0, source);
      let index = 0;
      for (const unit of preview) for (const { node, rect } of unit.rows) {
        const slot = slots[index++];
        slot.node.classList.toggle("hier-drop-space", inside && unit === source);
        node.classList.add(unit === source ? "hier-lift" : "hier-slide");
        // Snap the lifted controls into the gap so they cannot cover two
        // neighbouring names when the pointer is exactly on the boundary.
        node.style.setProperty("--hier-shift", (slot.rect.top - rect.top) / scale + "px");
      }
      Object.assign(drag, { started: true, to: dest, inside });
    }
    event.preventDefault();
    event.stopPropagation();
  };
  list.addEventListener("pointerdown", event => {
    const handle = event.target.closest("[data-hier-reorder]");
    if (!handle || drag || event.button !== 0 || !event.isPrimary || !canEdit()) return;
    const units = unitsFor(handle);
    if (units.length < 2) return;
    const from = units.findIndex(item => item.handles[0] === handle);
    const rect = list.getBoundingClientRect(), scale = rect.width / list.offsetWidth || 1;
    const slots = units.flatMap(unit => unit.rows);
    const bounds = { left: rect.left, right: rect.right,
      bottom: handle.closest("[data-hier-children]") ? slots.at(-1).rect.bottom : rect.bottom };
    event.preventDefault();
    event.stopPropagation();
    handle.setPointerCapture(event.pointerId);
    drag = { handle, units, slots, bounds, from, to: from, scale, y: event.clientY, pointer: event.pointerId };
  }, events);
  list.addEventListener("pointermove", move, events);
  list.addEventListener("pointerup", event => {
    if (!drag || event.pointerId !== drag.pointer) return;
    move(event);
    const { units, from, to } = drag;
    stop();
    insert(units, from, to);
  }, events);
  for (const type of ["pointercancel", "lostpointercapture"]) list.addEventListener(type, event => {
    if (drag?.pointer === event.pointerId) stop();
  }, events);
  view.addEventListener("keydown", event => {
    if (drag && event.key === "Escape") { event.preventDefault(); event.stopPropagation(); stop(); }
  }, { ...events, capture: true });
  for (const type of ["blur", "resize"]) view.addEventListener(type, stop, events);
  events.signal.addEventListener("abort", stop, { once: true });
  list.addEventListener("keydown", event => {
    const handle = event.target.closest("[data-hier-reorder]");
    if (!handle || drag || !["ArrowUp", "ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    const units = unitsFor(handle), from = units.findIndex(unit => unit.handles[0] === handle);
    insert(units, from, from + (event.key === "ArrowUp" ? -1 : 1));
  }, events);
}

// Match the Agent / Generator shot confirmation. Keep the modal alive through
// the host acknowledgement so neither Escape nor a second click can resubmit.
function hmbConfirmShotRedistribution(doc, before, after, accept, dismiss) {
  const modal = doc.createElement("dialog");
  modal.className = "hmb-confirm-shot-reset nodrag nopan";
  modal.setAttribute("data-hier-redistribute", "");
  modal.setAttribute("aria-label", "Shot 재분배");
  modal.innerHTML = `<style>
    dialog[data-hier-redistribute]{position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(460px,94vw);padding:20px;border:1px solid #9c5477;border-radius:12px;background:#101727;color:#edf1f8;box-shadow:0 18px 48px #0008;font:600 15px/1.6 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif}
    [data-hier-redistribute]::backdrop{background:#040712a8}
    [data-hier-redistribute] strong{color:#f6aace}
    [data-hier-redistribute] h3{margin:7px 0;font:inherit;font-size:17px;word-break:keep-all}
    [data-hier-redistribute] p{margin:10px 0 18px;white-space:pre-line;overflow-wrap:anywhere;font-size:14px;color:#c6d3e6;max-height:45vh;overflow:auto}
    [data-hier-redistribute] footer{display:flex;justify-content:flex-end;gap:8px}
    [data-hier-redistribute] button{min-width:78px;padding:6px 14px;border:1px solid #52607b;border-radius:6px;background:#1b253a;color:inherit;font:inherit;cursor:pointer}
    [data-hier-redistribute] [data-redistribute-yes]{background:#8f305d;border-color:#db71a4}
    [data-hier-redistribute] button:focus-visible{outline:2px solid #f9c4df;outline-offset:2px}
  </style><strong>Shot 재분배</strong><h3 role="status" aria-live="polite">기존 Shot 이름, 순서 또는 구성이 달라졌습니다. 샷을 재분배하시겠습니까?</h3>
  <p></p><footer><button type="button" data-redistribute-no autofocus>취소</button><button type="button" data-redistribute-yes>확인</button></footer>`;
  const number = n => String(n).padStart(2, "0");
  const changes = [];
  for (const row of before) {
    const next = after.find(s => s.shot_uuid === row.shot_uuid);
    const old = number(row.number);
    if (!next) changes.push(old + " 삭제  ·  " + row.name);
    else if (row.number !== next.number) changes.push(old + " → " + number(next.number) + "  ·  " + next.name);
    else if (row.name !== next.name) changes.push(old + " 변경  ·  " + next.name);
  }
  for (const row of after) {
    if (!before.some(s => s.shot_uuid === row.shot_uuid)) changes.push(number(row.number) + " 추가  ·  " + row.name);
  }
  modal.querySelector("p").textContent = changes.join("\n");
  let busy = false;
  modal.onkeydown = event => event.stopPropagation();
  modal.oncancel = event => { event.preventDefault(); if (!busy) dismiss(); };
  modal.querySelector("[data-redistribute-no]").onclick = () => { if (!busy) dismiss(); };
  modal.querySelector("[data-redistribute-yes]").onclick = () => {
    if (!modal.open || busy) return;
    busy = true;
    modal.querySelector("footer").remove();
    modal.querySelector("h3").textContent = "재분배중...";
    accept();
  };
  doc.body.append(modal);
  try { modal.showModal(); } catch (error) { modal.remove(); throw error; }
  return modal;
}

export function hmbOpenShotHierarchyDialog(container, state, focusedShotUuid, commit, addImageBash = null, options = {}) {
  const root = container.querySelector?.(".hmb-image-assets");
  const doc = container.ownerDocument;
  if (!root || !doc?.createElement || container.__hmbHierarchyDialog || state.picker_read_busy) return false;
  const liveState = () => container.__hmbImageAssetLatestState || state;
  const reading = () => liveState().picker_read_busy;
  const basketBinding = options.bindOnly === true;
  const prior = hmbShotHierarchyForDialog(state);
  const draft = prior.schema ? hmbNormalizeShotHierarchy(prior) : {
    schema: SHOT_HIERARCHY_SCHEMA, version: 1, binding_id: newImageAssetUuid(), revision: 1,
    project_identity: hierarchyProjectKey(state), channel_uuid: state.shot_routing.channel_uuid,
    cgt_account_id: null, members: [],
  };
  draft.revision = (prior.revision || 0) + 1;
  draft.project_identity = hierarchyProjectKey(state);
  // A legacy file may contain deeper groups. Only edit the dialog's copy.
  // Cancelling keeps the saved members, routing and execution names intact.
  const savedParents = new Map(draft.members.map(row => [row.member_id, row.parent_id]));
  const regrouped = [];
  for (const row of draft.members) {
    if (savedParents.get(row.parent_id)) {
      while (savedParents.get(row.parent_id)) row.parent_id = savedParents.get(row.parent_id);
      regrouped.push(row);
    }
  }
  let repairMessage = "";
  if (regrouped.length) {
    try {
      hmbHierarchyDerivedNames(draft);
      repairMessage = "기존 중첩 샷을 최상위 대표 아래에 모았습니다. 선택 확정 시 저장됩니다.";
    } catch {
      // A formerly valid pair of names can exceed the limit when combined.
      for (const row of regrouped) row.parent_id = null;
      repairMessage = "묶음 이름이 길어 중첩 샷을 독립 대표로 표시했습니다. 구성을 확인한 뒤 선택을 확정하세요.";
    }
  }
  const initialGeneration = state.shot_routing.generation;
  const initialStructure = hmbShotHierarchyEditStructure(state);
  const originalShots = state.shot_routing.shots.map(row => ({ ...row }));
  const originalMembers = new Map((prior.members || []).map(row => [row.gp_shot_uuid, row]));
  const releasedLegacy = new Set();
  let placement = null;
  const baseSlots = candidate => {
    const ids = candidate.members.map(row => row.gp_shot_uuid);
    const existing = originalShots.filter(row => basketBinding || (!releasedLegacy.has(row.shot_uuid)
      && (!originalMembers.has(row.shot_uuid) || ids.includes(row.shot_uuid))));
    return [...new Set([...existing.map(row => row.shot_uuid), ...ids])];
  };
  const projectedSlots = (candidate, order = placement) => {
    const slots = baseSlots(candidate);
    if (!order) return slots;
    return [...order.filter(id => slots.includes(id)), ...slots.filter(id => !order.includes(id))];
  };
  let confirmation = null;
  const dismissConfirmation = () => {
    if (confirmation?.open) confirmation.close();
    confirmation?.remove();
    confirmation = null;
  };
  const dialog = doc.createElement("dialog");
  dialog.className = "shot-hierarchy-dialog";
  dialog.setAttribute("aria-labelledby", "hmb-hierarchy-title");
  dialog.setAttribute("data-shot-hierarchy-dialog", "");
  container.__hmbHierarchyDialog = dialog;
  const cgtSession = newImageAssetUuid();
  let cgtState = { status: "not_requested", tasks: [], projects: [] };
  let cgtRequest = "";
  let cgtTimer = null;
  let confirmingCgt = false;
  let hierarchyClosed = false;
  let selectionCommitted = false;
  let cgtPage = 0;
  const savedCgtMember = prior.members?.find(row => row.origin === "cgt");
  let cgtEpisode = savedCgtMember ? hmbHierarchyParseName(savedCgtMember.source_name).episode || "" : "";
  let cgtProjectId = "";
  let cgtProjects = [];
  let disposePositioning = null;
  let draftRenderEvents = null;
  let catalogRenderEvents = null;
  const updateMarkup = (target, markup) => {
    const template = doc.createElement("template");
    template.innerHTML = markup;
    const desired = target.cloneNode(false);
    desired.append(template.content);
    hmbPatchImageAssetElement(target, desired);
  };
  const sendCgt = (operation, command = null) => {
    if (operation === "cgt_confirm" && !command?.binding?.project_identity && command?.version !== 2) return false;
    const bridge = imageAssetBridgeForNode(container, imageAssetThumbnailRuntimeId(state));
    if (typeof bridge?.dispatch !== "function") return false;
    const requestId = newImageAssetUuid();
    const request = { schema: "hmb-image-asset-thumbnail-bridge", version: 1, operation, phase: "request",
      runtime_instance_id: imageAssetThumbnailRuntimeId(state), session_id: cgtSession, request_id: requestId,
      ...(hmbImageAssetWidgetLease(state) ? {widget_runtime_lease:hmbImageAssetWidgetLease(state)} : {}),
      project_identity: hierarchyProjectKey(state) };
    const selectedProject = operation === "cgt_confirm" ? command?.binding?.cgt_scope?.project_id : cgtProjectId;
    if (selectedProject) request.cgt_project_id = selectedProject;
    if (command) request.hierarchy_request = command;
    if (basketBinding && operation === "cgt_confirm") request.bind_only = true;
    if (operation !== "cgt_cancel") {
      cgtRequest = requestId;
      if (cgtTimer !== null) clearTimeout(cgtTimer);
      cgtTimer = setTimeout(() => {
        if (cgtRequest !== requestId) return;
        if (!confirmingCgt) cgtState = { status: "TIMEOUT", tasks: [] };
        cgtRequest = ""; cgtTimer = null; confirmingCgt = false;
        dismissConfirmation(); sendCgt("cgt_cancel"); renderDraft();
        notice(command?.version === 2 ? "재분배 완료 응답이 없습니다. 창을 다시 열어 현재 샷을 확인하세요."
          : "CGT 응답을 받지 못했습니다. 샷 선택을 유지했습니다. 새로고침 후 다시 확인하세요.");
      }, 30000);
    }
    try {
      const delivery = bridge.dispatch(request);
      Promise.resolve(delivery).catch(() => {
        if (cgtRequest !== requestId) return;
        if (!confirmingCgt) cgtState = { status: "SDK_UNAVAILABLE", tasks: [] };
        cgtRequest = ""; confirmingCgt = false;
        if (cgtTimer !== null) clearTimeout(cgtTimer);
        cgtTimer = null;
        dismissConfirmation(); renderDraft(); notice("연결이 끊어졌습니다. 창을 다시 열어 현재 샷을 확인하세요.");
      });
      return true;
    } catch (error) {
      if (operation !== "cgt_cancel") {
        cgtRequest = ""; confirmingCgt = false;
        if (cgtTimer !== null) clearTimeout(cgtTimer);
        cgtTimer = null;
      }
      return false;
    }
  };
  const close = () => {
    if (confirmingCgt || hierarchyClosed) return;
    hierarchyClosed = true;
    dismissConfirmation();
    if (cgtTimer !== null) clearTimeout(cgtTimer);
    draftRenderEvents?.abort();
    catalogRenderEvents?.abort();
    disposePositioning?.();
    sendCgt("cgt_cancel");
    delete container.__hmbHierarchyReceive;
    delete container.__hmbHierarchyDispose;
    dialog.close?.(); dialog.remove();
    if (container.__hmbHierarchyDialog === dialog) delete container.__hmbHierarchyDialog;
    if (!basketBinding) container.querySelector?.(container.__hmbImageAssetCompact ? "[data-compact-shot-add]" : "[data-shot-add]")?.focus?.({ preventScroll: true });
    if (typeof options.onClose === "function") queueMicrotask(() => options.onClose({ committed: selectionCommitted }));
  };
  const notice = message => { dialog.querySelector("[data-hier-message]").textContent = message || repairMessage; };
  const changed = action => {
    if (reading() || confirmation || confirmingCgt) return;
    try { action(); renderDraft(); } catch (error) { notice(error.message); }
  };
  const makeRequest = (candidate, order = placement) => {
    const binding = hmbNormalizeShotHierarchy(candidate);
    const slots = projectedSlots(binding, order);
    if (order) binding.members = hmbOrderedMembers(binding.members, slots);
    const reordered = order && baseSlots(binding).some((id, i) => slots[i] !== id);
    const removed = originalShots.filter(shot => !slots.includes(shot.shot_uuid));
    const names = hmbHierarchyDerivedNames(binding);
    const renamed = originalShots.some(row => names[row.shot_uuid] && names[row.shot_uuid] !== row.name
      && (originalMembers.has(row.shot_uuid) || row.name_is_custom || row.selected_source_uids?.length));
    const redistribute = !basketBinding && (removed.length || renamed || reordered);
    return { schema: SHOT_HIERARCHY_EDIT_SCHEMA, version: redistribute ? 2 : 1, expected_generation: initialGeneration,
      expected_structure: initialStructure, expected_binding_revision: prior.revision || 0,
      removed_member_ids: (prior.members || []).filter(item => !binding.members.some(row => row.member_id === item.member_id)).map(item => item.member_id),
      ...(redistribute ? { removed_shot_uuids: removed.map(row => row.shot_uuid),
        ...(reordered ? { ordered_shot_uuids: slots } : {}),
        removed_shot_revisions: Object.fromEntries(removed.map(row => [row.shot_uuid, row.revision || 0])) } : {}),
      binding };
  };
  // A provisional selection can be edited even when no image project has
  // been resolved. Its temporary key must never cross the command bridge.
  const draftKey = projectId => `cgt:${projectId.toLowerCase()}`;
  const catalogTarget = () => {
    if (cgtState.status !== "ready" || !cgtState.project || cgtState.can_bind === false) return "";
    const original = hierarchyProjectKey(state);
    const target = hierarchyProjectKey({ project_root: cgtState.target_project_identity }) || original;
    return basketBinding && target !== original ? "" : target;
  };
  const validateDraft = (current, request) => {
    const target = request.binding.project_identity;
    if (!request.binding.cgt_scope || target === hierarchyProjectKey(current)) {
      return hmbApplyShotHierarchyEdit(current, request);
    }
    // Rebase against the original owner first. Only the validation copy may
    // use the proposed project. The outgoing request retains its original scope.
    const { expected_structure, ...edit } = hmbRebaseShotHierarchyEdit(current, request);
    const preview = { ...current, project_root: target };
    if (!hierarchyProjectKey(current) && current.shot_hierarchy?.schema && !current.shot_hierarchy.project_identity) {
      preview.shot_hierarchy = { ...current.shot_hierarchy, project_identity: target };
    }
    if (edit.version === 2) edit.expected_structure = hmbShotHierarchyEditStructure(preview);
    return hmbApplyShotHierarchyEdit(preview, edit);
  };
  const renderCgt = () => {
    const panel = dialog.querySelector("[data-hier-cgt]");
    if (!panel) return;
    catalogRenderEvents?.abort();
    catalogRenderEvents = new AbortController();
    const events = { signal: catalogRenderEvents.signal };
    const ready = cgtState.status === "ready";
    const loading = cgtState.status === "loading";
    const projects = cgtProjects;
    const project = loading ? projects.find(row => row.id === cgtProjectId) || null : cgtState.project || null;
    const imageBashTarget = dialog.querySelector("[data-hier-slot]")?.value === "image_bash";
    const episodeOf = row => {
      if (clean(row.episode)) return clean(row.episode);
      try { return hmbHierarchyParseName(row.source_name).episode || "__unassigned__"; }
      catch { return "__unassigned__"; }
    };
    const showTasks = ready || loading;
    const episodes = showTasks ? [...new Set(cgtState.tasks.map(episodeOf))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })) : [];
    if (ready && cgtEpisode && !episodes.includes(cgtEpisode)) cgtEpisode = "";
    const grouped = new Set(draft.members.filter(row => row.origin === "cgt" && row.parent_id)
      .map(row => row.cgt_task_id.toLowerCase()));
    const matching = showTasks && cgtEpisode
      ? cgtState.tasks.filter(row => episodeOf(row) === cgtEpisode && !grouped.has(row.task_id.toLowerCase())) : [];
    cgtPage = Math.min(cgtPage, Math.max(0, Math.ceil(matching.length / 50) - 1));
    const visible = matching.slice(cgtPage * 50, (cgtPage + 1) * 50);
    const selected = new Set(draft.members.filter(row => row.origin === "cgt").map(row => row.cgt_task_id.toLowerCase()));
    const catalogMessage = !ready ? hmbCgtStatusMessage(cgtState.status, imageAssetLanguage(state))
      : !project ? "CGT 프로젝트를 선택하세요."
      : !cgtState.tasks.length ? hmbCgtStatusMessage("empty", imageAssetLanguage(state))
      : !cgtEpisode ? "에피소드를 선택하면 배정된 샷이 표시됩니다." : "";
    const accountSummary=dialog.querySelector("[data-hier-cgt-account]");
    if(accountSummary){
      const summary=showTasks && project && cgtState.account
        ? cgtState.account+" / "+cgtState.account_name+" · AI_Shot · "+cgtState.tasks.length+"건"+(cgtState.truncated?" (추가 작업 있음)":"") : "";
      accountSummary.textContent=summary;accountSummary.title=summary;accountSummary.hidden=!summary;
    }
    updateMarkup(panel, `<div class="hier-tools hier-project-tools"><label>프로젝트<select data-hier-cgt-project aria-label="CGT 프로젝트" ${!projects.length || cgtRequest || confirmingCgt ? "disabled" : ""}><option value="" ${!project ? "selected" : ""}>프로젝트 선택 필요</option>${projects.map(row => `<option value="${escapeHtml(row.id)}" ${row.id === project?.id ? "selected" : ""}>${escapeHtml(row.display_name || row.entity || row.name)}</option>`).join("")}${project && !projects.some(row => row.id === project.id) ? `<option value="${escapeHtml(project.id)}" selected>${escapeHtml(project.display_name || project.entity || project.name)}</option>` : ""}</select></label><label>에피소드<select data-hier-cgt-episode aria-label="CGT 에피소드" ${!ready || !project || !episodes.length || cgtRequest || confirmingCgt ? "disabled" : ""}><option value="">에피소드 선택</option>${episodes.map(episode => `<option value="${escapeHtml(episode)}" ${episode === cgtEpisode ? "selected" : ""}>${escapeHtml(episode === "__unassigned__" ? "에피소드 미지정" : episode)}</option>`).join("")}</select></label><button type="button" data-hier-cgt-refresh ${cgtRequest || confirmingCgt ? "disabled" : ""}>새로고침</button></div>
      <div class="hier-cgt-scroll" data-hier-cgt-scroll><table class="hier-table"><thead><tr><th>Shot</th><th>Artist</th><th>Task status</th><th></th></tr></thead><tbody>${visible.map(row => `<tr data-hier-cgt-task="${escapeHtml(row.task_id)}"><td>${escapeHtml(row.source_name)}</td><td>${escapeHtml(row.artist)}</td><td>${escapeHtml(row.status)}</td><td><button type="button" data-hier-cgt-add="${escapeHtml(row.task_id)}" ${!ready || selected.has(row.task_id.toLowerCase()) || confirmingCgt || imageBashTarget ? "disabled" : ""}>${selected.has(row.task_id.toLowerCase()) ? "선택됨" : "선택 추가"}</button></td></tr>`).join("")}</tbody></table></div>
      ${matching.length > 50 ? `<div class="hier-tools"><button type="button" data-hier-cgt-prev ${ready && cgtPage ? "" : "disabled"}>이전</button><small>${cgtPage + 1} / ${Math.ceil(matching.length / 50)}</small><button type="button" data-hier-cgt-next ${ready && (cgtPage + 1) * 50 < matching.length ? "" : "disabled"}>다음</button></div>` : ""}
      <p class="hier-offline" data-hier-cgt-status>${escapeHtml(catalogMessage)}</p>`);
    const cgtStatus=panel.querySelector("[data-hier-cgt-status]");
    cgtStatus?.setAttribute("data-hier-cgt-base-status",cgtStatus.textContent);
    hmbApplyCgtWorkStartNotice(container,container.__hmbImageAssetLatestState || state);
    const loadCatalog = (keepTasks = false) => {
      cgtState = { ...cgtState, status: "loading", tasks: keepTasks ? cgtState.tasks : [] };
      if (!sendCgt("cgt_catalog")) cgtState = { ...cgtState, status: "SDK_UNAVAILABLE", tasks: [] };
      renderCgt();
    };
    panel.querySelector("[data-hier-cgt-refresh]").addEventListener("click", () => loadCatalog(true), events);
    panel.querySelector("[data-hier-cgt-project]").addEventListener("change", event => {
      cgtProjectId = event.target.value;
      cgtPage = 0; cgtEpisode = "";
      loadCatalog();
    }, events);
    panel.querySelector("[data-hier-cgt-episode]").addEventListener("change", event => {
      cgtEpisode = event.target.value; cgtPage = 0;
      renderCgt();
      panel.querySelector("[data-hier-cgt-episode]")?.focus({ preventScroll: true });
    }, events);
    panel.querySelector("[data-hier-cgt-prev]")?.addEventListener("click", () => { cgtPage -= 1; renderCgt(); }, events);
    panel.querySelector("[data-hier-cgt-next]")?.addEventListener("click", () => { cgtPage += 1; renderCgt(); }, events);
    panel.querySelectorAll("[data-hier-cgt-add]").forEach(button => button.addEventListener("click", () => changed(() => {
      if (cgtState.status !== "ready" || confirmingCgt) throw new Error("CGT 본인 작업을 먼저 확인하세요.");
      if (!cgtState.project) throw new Error("CGT 프로젝트를 선택하세요.");
      if (basketBinding && !catalogTarget()) throw new Error("현재 샷 장바구니의 프로젝트를 선택하세요.");
      const task = cgtState.tasks.find(row => row.task_id === button.dataset.hierCgtAdd);
      if (!task) throw new Error("CGT 작업이 변경되었습니다.");
      const scope = { origin: cgtState.origin, project_id: cgtState.project.id, project_db: cgtState.project.database,
        module: "shot", module_type: "task", pipeline_id: task.pipeline_id, account_id: cgtState.account_id };
      if (draft.members.some(row => row.origin === "cgt")) {
        // Keep the saved scope intact when adding a shot through the other studio login.
        // The engine verifies all assignments again against the live, authenticated origin.
        const studioOrigins = ["https://192.168.200.18:8383", "https://cgteamwork.funnyflux.kr:443", "https://cgteamwork.funnyflux.kr"];
        if (studioOrigins.includes(scope.origin) && studioOrigins.includes(draft.cgt_scope?.origin)) {
          scope.origin = draft.cgt_scope.origin;
        }
        if (Object.keys(scope).some(key => draft.cgt_scope?.[key] !== scope[key])) throw new Error("다른 CGT 계정·프로젝트·공정은 함께 연결할 수 없습니다.");
      }
      const parsed = hmbHierarchyParseName(task.source_name);
      const slot = dialog.querySelector("[data-hier-slot]").value;
      if (!slot) throw new Error("기존 샷을 포함해 최대 5개입니다. 연결할 기존 샷을 선택하세요.");
      if (slot === "image_bash") throw new Error("HMBImageBash는 아래 추가 버튼으로 추가하세요.");
      const saved = prior.members?.find(item => item.member_id === "cgt:" + task.task_id.toLowerCase());
      const row = saved && !basketBinding ? { ...saved, parent_id: null, selection_order: draft.members.length + 1 }
        : { member_id: `cgt:${task.task_id.toLowerCase()}`, origin: "cgt", manual_uuid: newImageAssetUuid(),
        source_name: parsed.source_name, canonical_name: parsed.canonical_name, gp_shot_uuid: slot === "new" ? newImageAssetUuid() : slot,
        parent_id: null, selection_order: draft.members.length + 1, cgt_task_id: task.task_id, cgt_identity: task.identity, artist: task.artist, status: task.status };
      // Keep the first selection's destination pinned across refreshes. Adding
      // another shot must not accept a changed path on the existing draft.
      const next = { ...draft, project_identity: draft.cgt_scope ? draft.project_identity : catalogTarget() || draftKey(scope.project_id),
        version: 2, cgt_scope: scope, cgt_account_id: cgtState.account_id,
        members: [...draft.members.map(item => ({ ...item, cgt_identity: item.cgt_identity || null })), row] };
      if (saved && !basketBinding) next.members = hmbOrderedMembers(next.members, projectedSlots(next));
      validateDraft(liveState(), makeRequest(next)); Object.assign(draft, next);
    }), events));
    if (reading()) patchImageShotReadLock(container, container.__hmbImageAssetLatestState || state);
    disposePositioning?.reposition?.();
  };
  container.__hmbHierarchyReceive = response => {
    if (hmbImageAssetWidgetLease(state) && hmbImageAssetWidgetLease(response) !== hmbImageAssetWidgetLease(state)) return false;
    if (response?.session_id !== cgtSession || response.request_id !== cgtRequest || response.project_identity !== hierarchyProjectKey(state)
        || response.runtime_instance_id !== imageAssetThumbnailRuntimeId(state)) return false;
    if (cgtTimer !== null) clearTimeout(cgtTimer);
    cgtTimer = null;
    cgtRequest = "";
    if (response.operation === "cgt_confirm") {
      confirmingCgt = false;
      dismissConfirmation();
      if (response.outcome === "committed") { selectionCommitted = true; close(); return true; }
      const status = response.state?.status || "SOURCE_CHANGED";
      // A local edit conflict does not invalidate the authenticated catalog.
      if (!["TIMEOUT", "EDIT_LOCKED", "PICKER_READ_BUSY", "PROJECT_IN_USE", "PROJECT_UNAVAILABLE", "SHOT_STRUCTURE_CHANGED", "APPLY_FAILED", "REDISTRIBUTION_FAILED"].includes(status)) {
        cgtState = { status, tasks: [] };
        cgtProjects = []; cgtProjectId = ""; cgtEpisode = "";
      }
      renderDraft();
      const messageStatus = status === "PICKER_READ_BUSY" && !reading() ? "PICKER_READ_RETRY" : status;
      notice(status === "TIMEOUT"
        ? "CGT 확인 응답이 지연됐습니다. 샷 선택을 유지했습니다. 새로고침 후 다시 확인하세요."
        : hmbCgtStatusMessage(messageStatus, imageAssetLanguage(state)));
      return true;
    }
    cgtState = response.state || { status: "SDK_UNAVAILABLE", tasks: [] };
    if (cgtState.status === "ready") {
      cgtProjectId = cgtState.project?.id || "";
      cgtProjects = Array.isArray(cgtState.projects) ? cgtState.projects : [];
    }
    if (["ACCOUNT_CHANGED", "LOGIN_REQUIRED", "SOURCE_CHANGED"].includes(cgtState.status)
        || (cgtState.status === "ready" && draft.cgt_account_id && draft.cgt_account_id !== cgtState.account_id)) {
      if (cgtState.status === "ready") cgtState = { status: "ACCOUNT_CHANGED", tasks: [] };
      cgtProjects = []; cgtProjectId = "";
    }
    renderCgt(); return true;
  };
  const renderNamePreview = () => {
    const preview = dialog.querySelector("[data-hier-name-preview]");
    if (!preview) return;
    const names = hmbHierarchyDerivedNames(draft);
    const previewRows = basketBinding ? draft.members : hmbOrderedMembers(draft.members, projectedSlots(draft));
    updateMarkup(preview, `<h3>예상 네이밍</h3><div class="hier-name-values" data-hier-name-values tabindex="0" aria-label="예상 네이밍">${previewRows.filter(row => !row.parent_id).map(row => `<small class="hier-output" title="${escapeHtml(names[row.gp_shot_uuid])}">${escapeHtml(names[row.gp_shot_uuid])}</small>`).join("") || "<small>샷을 선택하면 예상 실행명이 표시됩니다.</small>"}</div>`);
  };
  const editedMembers = () => {
    const names = new Map([...dialog.querySelectorAll("[data-hier-name]")].map(input =>
      [input.dataset.hierName, hmbHierarchyParseName(input.value)]));
    return draft.members.map(row => ({ ...row, source_name: names.get(row.manual_uuid).source_name,
      canonical_name: names.get(row.manual_uuid).canonical_name }));
  };
  const renderDraft = (manualDraft = null) => {
    draftRenderEvents?.abort();
    draftRenderEvents = new AbortController();
    const events = { signal: draftRenderEvents.signal };
    const manualSlot = manualDraft?.slot ?? (basketBinding ? "" : dialog.querySelector("[data-hier-slot]:enabled")?.value);
    const scrollPositions = [".hier-body", "[data-hier-cgt-scroll]", "[data-hier-selected-scroll]"].map(selector => [selector, dialog.querySelector(selector)?.scrollTop || 0]);
    const used = new Set(draft.members.map(row => row.gp_shot_uuid));
    const roots = draft.members.filter(row => row.parent_id === null);
    const childSlots = new Set(draft.members.filter(row => row.parent_id).map(row => row.gp_shot_uuid));
    const collapsed = new Set([...dialog.querySelectorAll("details[data-hier-children]:not([open])")].map(el => el.dataset.hierChildren));
    const slots = projectedSlots(draft);
    const slotNumber = row => slots.indexOf(row.gp_shot_uuid) + 1;
    const existing = slots.map(id => originalShots.find(row => row.shot_uuid === id)).filter(Boolean);
    const slotOptions = existing.filter(shot => !childSlots.has(shot.shot_uuid)).map(shot => {
      const occupied = used.has(shot.shot_uuid);
      const disabled = occupied || imageShotStatus(liveState(), shot.shot_uuid);
      return `<option value="${shot.shot_uuid}" title="${escapeHtml(shot.name)} (입력·연결 유지)" ${occupied ? "" : "data-hier-free-slot"} ${disabled ? "disabled" : ""}>${String(slots.indexOf(shot.shot_uuid) + 1).padStart(2, "0")} · ${escapeHtml(shot.name)}</option>`;
    }).join("");
    const unbound = basketBinding ? [] : existing.filter(row => !used.has(row.shot_uuid)
      && (originalShots.length > 1 || slots.length > 1 || row.name_is_custom || row.selected_source_uids?.length));
    const lastLocked = !basketBinding && slots.length === 1 ? 'disabled title="마지막 샷은 선택 해제할 수 없습니다."' : "";
    const numberLabel = (id, number, role, canMove) => {
      const label = String(number).padStart(2, "0") + " · " + role;
      if (basketBinding || slots.length < 2) return `<b>${label}</b>`;
      const hint = role === "하위" ? "같은 묶음 안에서 순서 변경" : "샷 순서 변경 · 하위 샷은 함께 이동";
      const attrs = canMove ? `tabindex="0" title="${hint} · 드래그 또는 ↑ ↓"` : "aria-disabled=\"true\"";
      return `<b data-hier-reorder="${escapeHtml(id)}" ${attrs}>${label}</b>`;
    };
    const standaloneCard = row => {
      const number = slots.indexOf(row.shot_uuid) + 1;
      const palette = hmbImageAssetShotPalette(number);
      return `<article class="hier-row" data-hier-unbound="${row.shot_uuid}" style="--shot-accent:${palette.accent};--shot-rgb:${palette.rgb}">
        <div class="hier-row-head">${numberLabel(row.shot_uuid, number, "기존 샷", true)}</div>
        <div class="hier-name-tools"><label><input readonly aria-label="기존 샷 이름" value="${escapeHtml(row.name_is_custom ? row.name : 'Shot ' + number)}"></label>
        <button type="button" data-hier-remove="${row.shot_uuid}" ${lastLocked}>선택 해제</button></div></article>`;
    };
    const memberCard = (row, hasChildren) => {
      const number = slotNumber(row);
      const palette = hmbImageAssetShotPalette(number);
      const parentOptions = hasChildren ? [] : roots.filter(parent => parent.member_id !== row.member_id);
      const role = row.parent_id ? "하위" : "대표";
      const locked = hasChildren ? 'disabled title="하위 샷을 먼저 독립 대표로 변경하세요."' : "";
      return `<article class="hier-row ${row.parent_id ? "hier-child" : ""}" data-hier-member="${row.manual_uuid}" style="--shot-accent:${palette.accent};--shot-rgb:${palette.rgb}">
        <div class="hier-row-head">${numberLabel(row.gp_shot_uuid, number, role, row.parent_id
          ? draft.members.filter(item => item.parent_id === row.parent_id).length > 1 : roots.length + unbound.length > 1)}
          <select data-hier-parent="${row.manual_uuid}" aria-label="${escapeHtml(row.source_name)} 대표·하위 선택" ${locked}>
            <option value="" ${row.parent_id === null ? "selected" : ""}>${hasChildren ? "묶음 대표" : "독립 대표"}</option>
            ${parentOptions.map(parent => `<option value="${escapeHtml(parent.member_id)}" ${parent.member_id === row.parent_id ? "selected" : ""} title="${escapeHtml(parent.canonical_name)}">${String(slotNumber(parent)).padStart(2, "0")}의 하위</option>`).join("")}
          </select>
        </div>
        <div class="hier-name-tools" data-hier-name-tools>
          <label><input aria-label="샷 이름" title="${escapeHtml(row.source_name)}" data-hier-name="${row.manual_uuid}" value="${escapeHtml(row.source_name)}" autocomplete="off" ${row.origin === "cgt" ? "readonly" : ""}></label>
          <button type="button" data-hier-remove="${row.manual_uuid}" ${locked || (originalMembers.has(row.gp_shot_uuid) || !existing.length ? lastLocked : "")}>선택 해제</button>
        </div>
      </article>`;
    };
    updateMarkup(dialog, `<style>
      .shot-hierarchy-dialog [data-hier-cgt-status]:empty{display:none}
      .shot-hierarchy-dialog [data-hier-children] summary{cursor:pointer;margin:3px 0 3px 8px;padding:1px 6px;color:#c1d2e8;background:#141d30;border-radius:6px}
      .shot-hierarchy-dialog{box-sizing:border-box;position:fixed;inset:0;margin:auto;transform:none;translate:none;width:1000px;height:682px;max-width:none;max-height:none;display:flex;flex-direction:column;padding:0;border:1px solid #9f4a79;border-radius:12px;background:#0b1020;color:#e6edf7;font:12px/1.5 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif;box-shadow:0 16px 80px #000a;overflow:hidden}
      .shot-hierarchy-dialog::backdrop{background:#050814b8}.shot-hierarchy-dialog *{box-sizing:border-box}.shot-hierarchy-dialog header,.shot-hierarchy-dialog footer{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 18px;background:linear-gradient(100deg,#402039,#101626 70%)}
      .shot-hierarchy-dialog h2{margin:0;font-size:15px}.shot-hierarchy-dialog h3{margin:0 0 10px;font-size:13px}.shot-hierarchy-dialog p{margin:6px 0}.shot-hierarchy-dialog small{display:block;color:#9fb0c8}.shot-hierarchy-dialog button,.shot-hierarchy-dialog input,.shot-hierarchy-dialog select{font:inherit;color:inherit;background:#090e1a;border:1px solid #40506a;border-radius:6px;padding:7px 9px;min-height:32px;max-width:100%}.shot-hierarchy-dialog button{cursor:pointer}.shot-hierarchy-dialog button:disabled{opacity:.4;cursor:default}.shot-hierarchy-dialog :focus-visible{outline:2px solid #f472b6;outline-offset:2px}.shot-hierarchy-dialog .hier-primary{background:#88305f;border-color:#f472b6}.shot-hierarchy-dialog .hier-body{padding:14px 18px;overflow:auto;min-height:0}.shot-hierarchy-dialog header,.shot-hierarchy-dialog footer{flex-shrink:0}.shot-hierarchy-dialog .hier-split{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:14px;align-items:start}.shot-hierarchy-dialog .hier-pane{min-width:0;border:1px solid #354058;border-radius:8px;padding:12px;background:#0e1525}.shot-hierarchy-dialog .hier-row{display:grid;gap:6px;border:1px solid var(--shot-accent);border-radius:7px;background:linear-gradient(100deg,rgba(var(--shot-rgb),.18),#0b1020 90%)}.shot-hierarchy-dialog .hier-row input{width:100%}.shot-hierarchy-dialog .hier-tools{display:flex;flex-wrap:wrap;gap:6px;align-items:center}.shot-hierarchy-dialog .hier-tools label{flex:1;min-width:130px}.shot-hierarchy-dialog .hier-tools select{width:100%}.shot-hierarchy-dialog .hier-project-tools{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:end}.shot-hierarchy-dialog .hier-project-tools label{display:grid;gap:4px;min-width:0}.shot-hierarchy-dialog .hier-project-tools button{white-space:nowrap}.shot-hierarchy-dialog .hier-cgt-scroll{max-height:min(46vh,420px);overflow:auto;overscroll-behavior:contain}.shot-hierarchy-dialog .hier-cgt-scroll thead{position:sticky;top:0;background:#0e1525;z-index:1}.shot-hierarchy-dialog .hier-table td{padding:6px;vertical-align:top;overflow-wrap:anywhere}.shot-hierarchy-dialog .hier-table td:last-child{width:70px}.shot-hierarchy-dialog .hier-selection-list{min-width:0}.shot-hierarchy-dialog .hier-name-preview{border:1px solid #354058;border-radius:7px;background:#0b1020}.shot-hierarchy-dialog .hier-manual label{display:grid;gap:4px}.shot-hierarchy-dialog .hier-manual input,.shot-hierarchy-dialog .hier-manual select{width:100%}.shot-hierarchy-dialog .hier-manual{display:grid;border-top:1px solid #354058}.shot-hierarchy-dialog .hier-table{width:100%;border-collapse:collapse}.shot-hierarchy-dialog th{padding:6px;text-align:left;border-bottom:1px solid #354058}.shot-hierarchy-dialog .hier-offline{padding:12px 4px;color:#e6bd85}.shot-hierarchy-dialog [data-hier-message]{min-height:20px;color:#fda4af;white-space:pre-wrap}.shot-hierarchy-dialog .hier-output{overflow-wrap:anywhere;white-space:pre-wrap}.shot-hierarchy-dialog footer{flex-wrap:wrap}.shot-hierarchy-dialog .hier-actions{display:flex;gap:8px;margin-left:auto}
      .shot-hierarchy-dialog [data-hier-drag-handle]{cursor:move;touch-action:none;user-select:none}.shot-hierarchy-dialog [data-hier-drag-handle] button{cursor:pointer}
      .shot-hierarchy-dialog .hier-body{flex:1;display:flex;flex-direction:column;padding-bottom:8px}
      .shot-hierarchy-dialog .hier-split{flex:1;min-height:0;grid-template-rows:minmax(0,1fr)}
      .shot-hierarchy-dialog footer [data-hier-message]{flex:1;min-width:0;min-height:0;max-height:32px;margin:0;line-height:16px;overflow:auto;overflow-wrap:anywhere}
      .shot-hierarchy-dialog [data-hier-message]:empty,.shot-hierarchy-dialog [hidden]{display:none!important}
      .shot-hierarchy-dialog .hier-offline{margin:6px 0 0;padding:6px 0;line-height:1.4}
      .shot-hierarchy-dialog .hier-project-tools{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) auto}
      .shot-hierarchy-dialog .hier-project-tools select{min-width:0}
      .shot-hierarchy-dialog .hier-cgt-heading{display:flex;align-items:center;justify-content:space-between;gap:10px;min-width:0}.shot-hierarchy-dialog .hier-cgt-heading>span{flex:0 0 auto}.shot-hierarchy-dialog .hier-cgt-heading>[data-hier-cgt-account]{min-width:0;margin-left:auto;font-size:10px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:right}
      .shot-hierarchy-dialog [data-hier-source-pane]{height:100%;min-height:0;display:flex;flex-direction:column}
      .shot-hierarchy-dialog [data-hier-cgt]{flex:1;min-height:0;display:flex;flex-direction:column}
      .shot-hierarchy-dialog [data-hier-source-pane] .hier-cgt-scroll{flex:1;min-height:0;max-height:none}
      .shot-hierarchy-dialog [data-hier-source-pane] .hier-tools,.shot-hierarchy-dialog [data-hier-source-pane] .hier-offline{flex-shrink:0}
      .shot-hierarchy-dialog .hier-table td:first-child{min-width:124px}
      .shot-hierarchy-dialog .hier-table td:last-child{white-space:nowrap}
      .shot-hierarchy-dialog [data-hier-cgt-add]{min-width:68px;white-space:nowrap}

      /* Reserve the same two lines and five row heights throughout an edit.
         Only the list takes free space. A name or a new group cannot resize its siblings. */
      .shot-hierarchy-dialog [data-hier-selected-pane]{--shot-row:54px;display:flex;flex-direction:column;min-height:100%}
      .shot-hierarchy-dialog [data-hier-selected-pane]>h3{margin:0 0 10px}
      .shot-hierarchy-dialog .hier-name-preview{display:flex;align-items:center;gap:8px;min-width:0;flex:none;margin:0;padding:7px 9px}
      .shot-hierarchy-dialog .hier-name-preview h3{flex:none;white-space:nowrap;line-height:19px;margin:0}
      .shot-hierarchy-dialog .hier-name-values{flex:1;min-width:0;display:flex;flex-wrap:wrap;align-content:flex-start;gap:0 6px;line-height:19px;height:2lh;overflow:auto;overscroll-behavior:contain}
      .shot-hierarchy-dialog .hier-name-values small{font-size:11px;letter-spacing:-.3px;line-height:inherit;max-width:100%;overflow-wrap:anywhere}
      .shot-hierarchy-dialog .hier-selection-list{display:flex;flex-direction:column;flex:1 0 auto;gap:5px;margin-top:8px}
      .shot-hierarchy-dialog [data-hier-children],.shot-hierarchy-dialog [data-hier-children][open]::details-content{display:contents}
      .shot-hierarchy-dialog [data-hier-children]:not([open])>.hier-row{display:none}
      .shot-hierarchy-dialog [data-hier-children] summary{margin:0 0 0 8px;line-height:16px}
      .shot-hierarchy-dialog .hier-row{flex:none;height:var(--shot-row);margin:0;padding:4px;align-items:stretch;grid-template-columns:minmax(144px,37.5%) minmax(0,1fr);grid-template-rows:minmax(0,1fr)}
      .shot-hierarchy-dialog .hier-row>div{min-width:0}
      .shot-hierarchy-dialog .hier-row-head,.shot-hierarchy-dialog .hier-name-tools{display:grid;gap:5px;align-items:stretch}
      .shot-hierarchy-dialog .hier-row-head{grid-template-columns:60px minmax(0,1fr)}
      .shot-hierarchy-dialog .hier-row-head b{align-self:center;white-space:nowrap;font-size:13px;color:var(--shot-accent)}
      .shot-hierarchy-dialog .hier-selection-list{position:relative;isolation:isolate}
      .shot-hierarchy-dialog .hier-row-head [data-hier-reorder]:not([aria-disabled]){align-self:stretch;display:flex;align-items:center;cursor:grab;user-select:none;touch-action:none;border-radius:4px}
      .shot-hierarchy-dialog [data-hier-reorder]:not([aria-disabled]):hover{background:rgba(var(--shot-rgb),.15)}
      .shot-hierarchy-dialog :is(.hier-lift,.hier-slide) :is(.hier-row-head select,.hier-name-tools){position:relative;z-index:1;transform:translateY(var(--hier-shift,0));pointer-events:none}
      .shot-hierarchy-dialog .hier-lift :is(.hier-row-head select,.hier-name-tools){z-index:2;box-shadow:0 4px 12px #0009}
      .shot-hierarchy-dialog .hier-lift [data-hier-reorder]{cursor:grabbing}
      .shot-hierarchy-dialog .hier-sorting summary{opacity:.4}
      .shot-hierarchy-dialog .hier-drop-space{outline:1px dashed var(--shot-accent);outline-offset:-4px;background-color:rgba(var(--shot-rgb),.13)}
      @media(prefers-reduced-motion:no-preference){.shot-hierarchy-dialog .hier-slide :is(.hier-row-head select,.hier-name-tools){transition:transform .12s ease-out}}
      .shot-hierarchy-dialog .hier-name-tools{grid-template-columns:minmax(0,1fr) auto}
      .shot-hierarchy-dialog .hier-name-tools label{min-width:0}
      .shot-hierarchy-dialog .hier-row :is(input,button,select){height:100%;min-height:0;min-width:0;margin:0;white-space:nowrap;padding:1px 4px;font-size:13px}
      .shot-hierarchy-dialog .hier-row select{width:100%;font-size:12px}
      .shot-hierarchy-dialog .hier-row [data-hier-name]{font-size:16px;line-height:1.3}
      .shot-hierarchy-dialog .hier-manual{flex:none;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;align-items:end;gap:4px 6px;margin-top:7px;padding-top:7px}
      .shot-hierarchy-dialog .hier-manual h3{grid-column:1/-1;margin:0}
      .shot-hierarchy-dialog .hier-manual label{min-width:0}
      .shot-hierarchy-dialog .hier-manual [data-hier-manual-name-field][hidden]+label{grid-column:1/-1}
      .shot-hierarchy-dialog :is(.hier-project-tools,.hier-manual) :is(input,button,select){height:36px;padding-block:4px}
    </style><header data-hier-drag-handle data-hmb-popup-header title="제목을 드래그해 이동 · 휠 클릭으로 중심 이동 · 휠 버튼을 누른 채 위아래 드래그해 확대·축소"><div><h2 id="hmb-hierarchy-title">CGT 샷 선택 · 묶음 구성</h2></div><button type="button" data-hier-cancel aria-label="취소하고 닫기">×</button></header>
    <div class="hier-body"><div class="hier-split">
    <section class="hier-pane" data-hier-source-pane><h3 class="hier-cgt-heading"><span>CGT 본인 작업 목록</span><small data-hier-cgt-account hidden></small></h3><div data-hier-cgt></div></section>
    <section class="hier-pane" data-hier-selected-pane><h3>선택한 샷 · 대표 / 하위 (${draft.members.length + unbound.length}/5)</h3><div class="hier-name-preview" data-hier-name-preview></div><div class="hier-selection-list" data-hier-selected-scroll>${[...roots, ...unbound].sort((a,b) => slots.indexOf(a.gp_shot_uuid || a.shot_uuid) - slots.indexOf(b.gp_shot_uuid || b.shot_uuid)).map(row => {
      if (!row.gp_shot_uuid) return standaloneCard(row);
      const children = draft.members.filter(child => child.parent_id === row.member_id);
      const card = memberCard(row, children.length > 0);
      if (!children.length) return card;
      return card + `<details data-hier-children="${row.manual_uuid}" ${collapsed.has(row.manual_uuid) ? "" : "open"}>
        <summary aria-label="${escapeHtml(row.source_name)} 하위 ${children.length}개 관리">하위 ${children.length}개 관리</summary>
        ${children.map(child => memberCard(child, false)).join("")}
      </details>`;
    }).join("")}</div>
    <div class="hier-manual"><h3 data-hier-manual-title>수동 샷 추가</h3><label data-hier-manual-name-field><input aria-label="샷 이름" data-hier-manual-name placeholder="정식 샷 코드 또는 수동 이름" autocomplete="off"></label><label><select aria-label="연결할 슬롯" data-hier-slot><option value="new">새 독립 샷 추가</option>${slotOptions}${typeof addImageBash === "function" ? '<option value="image_bash">HMBImageBash</option>' : ""}</select></label><button type="button" data-hier-add>수동 추가</button></div></section></div></div>
    <footer><span>${roots.length}개 대표 · ${draft.members.length - roots.length}개 하위</span><p data-hier-message role="status" aria-live="polite"></p><div class="hier-actions"><button type="button" data-hier-cancel>취소</button><button type="button" class="hier-primary" data-hier-confirm>선택 확정</button></div></footer>`);
    dialog.querySelectorAll("[data-hier-cancel]").forEach(button => {
      // The draggable header is retained across renders, including its X.
      button.disabled = confirmingCgt;
      button.addEventListener("click", close, events);
    });
    const confirmImageBash = () => {
      if (confirmingCgt || hierarchyClosed || typeof addImageBash !== "function") return;
      if (releasedLegacy.size || makeRequest(draft).ordered_shot_uuids || JSON.stringify(draft.members) !== JSON.stringify(prior.members || [])) {
        notice("샷 선택 변경을 먼저 확정한 뒤 HMBImageBash를 추가하세요. 기존 샷은 유지됩니다."); return;
      }
      if (container.__hmbNativeUiContract?.props?.disabled) return;
      close(); addImageBash();
    };
    const add = () => {
      if (dialog.querySelector("[data-hier-slot]").value === "image_bash") return;
      changed(() => {
        const parsed = hmbHierarchyParseName(dialog.querySelector("[data-hier-manual-name]").value);
        const slot = dialog.querySelector("[data-hier-slot]").value;
        if (!slot) throw new Error("기존 샷을 포함해 최대 5개입니다. 연결할 기존 샷을 선택하세요.");
        const id = newImageAssetUuid();
        const row = { member_id: `manual:${id}`, origin: "manual", manual_uuid: id, source_name: parsed.source_name, canonical_name: parsed.canonical_name,
          gp_shot_uuid: slot === "new" ? newImageAssetUuid() : slot, parent_id: null, selection_order: draft.members.length + 1, cgt_task_id: null, artist: null, status: null };
        if (draft.version === 2) row.cgt_identity = null;
        const next = { ...draft, members: [...draft.members, row] };
        validateDraft(liveState(), makeRequest(next));
        draft.members = next.members;
        // Only a successful manual add consumes the typed name. CGT redraws
        // may reset a used slot but must leave this independent input alone.
        dialog.querySelector("[data-hier-manual-name]").value = "";
      });
    };
    if (!basketBinding && slots.length > 1) {
      hmbInstallHierarchySorting(dialog.querySelector("[data-hier-selected-scroll]"), events,
        () => !reading() && !confirmation && !confirmingCgt && !hierarchyClosed && !container.__hmbNativeUiContract?.props?.disabled,
        (order, handle) => {
          try {
            // A child drag only permutes that parent's existing positions.
            let cursor = 0;
            const next = slots.map(id => order.includes(id) ? order[cursor++] : id);
            const id = handle.dataset.hierReorder;
            const candidate = { ...draft, members: hmbOrderedMembers(editedMembers(), next) };
            validateDraft(liveState(), makeRequest(candidate, next));
            placement = next;
            draft.members = candidate.members;
            renderDraft({ name: dialog.querySelector("[data-hier-manual-name]").value,
              slot: dialog.querySelector("[data-hier-slot]").value });
            dialog.querySelector(`[data-hier-reorder="${id}"]`)?.focus({ preventScroll: true });
          } catch (error) { notice(error.message); }
        });
    }
    dialog.querySelector("[data-hier-add]").addEventListener("click", add, events);
    const slot = dialog.querySelector("[data-hier-slot]");
    const syncManualSlot = () => {
      const imageBash = slot.value === "image_bash";
      dialog.querySelector("[data-hier-manual-name-field]").hidden = imageBash;
      dialog.querySelector("[data-hier-manual-name]").disabled = imageBash;
      dialog.querySelector("[data-hier-manual-title]").textContent = imageBash ? "HMBImageBash 추가" : "수동 샷 추가";
      dialog.querySelector("[data-hier-add]").hidden = imageBash;
      dialog.querySelector("[data-hier-add]").disabled = imageBash;
    };
    // Capacity, row labels and confirmation all use the same projected order.
    const full = draft.members.length >= 5;
    const noNewSlot = slots.length >= 5;
    if (noNewSlot && !full) {
      const fresh = slot.querySelector('option[value="new"]');
      fresh.textContent = "기존 샷 선택";
      fresh.value = "";
      fresh.disabled = true;
      slot.value = "";
    }
    if (manualDraft) dialog.querySelector("[data-hier-manual-name]").value = manualDraft.name;
    // A sibling removal must not redirect a pending manual name to a new
    // shot. Ignore disabled input and never reselect a now-claimed slot.
    const targetSlot = manualSlot || (basketBinding && !noNewSlot ? focusedShotUuid : "");
    if (targetSlot && [...slot.options].some(option => option.value === targetSlot && !option.disabled)) slot.value = targetSlot;
    syncManualSlot();
    dialog.querySelector("[data-hier-slot]").addEventListener("change", () => {
      notice("");
      syncManualSlot();
      renderCgt();
    }, events);
    dialog.querySelector("[data-hier-manual-name]").addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); add(); }
    }, events);
    dialog.querySelectorAll("[data-hier-name]").forEach(input => input.addEventListener("change", () => {
      try {
        const row = draft.members.find(item => item.manual_uuid === input.dataset.hierName);
        if (row.origin !== "manual") throw new Error("CGT에서 선택한 샷의 이름은 변경할 수 없습니다.");
        const parsed = hmbHierarchyParseName(input.value);
        const candidate = { ...draft, members: draft.members.map(item => item === row ? { ...item, source_name: parsed.source_name, canonical_name: parsed.canonical_name } : item) };
        hmbNormalizeShotHierarchy(candidate); draft.members = candidate.members;
        input.title = parsed.source_name;
        // Keep the clicked action alive: blur/change occurs before its click.
        // Replacing the dialog here used to swallow Confirm's first click.
        renderNamePreview();
        notice("");
      } catch (error) { notice(error.message); }
    }, events));
    dialog.querySelectorAll("[data-hier-parent]").forEach(select => {
      select.title = select.selectedOptions[0]?.title || select.selectedOptions[0]?.textContent || "";
      select.addEventListener("change", () => {
        try {
          if (confirmingCgt || container.__hmbNativeUiContract?.props?.disabled) throw new Error("Griptape에서 편집이 잠겨 있습니다.");
          const candidate = { ...draft, members: draft.members.map(row => row.manual_uuid === select.dataset.hierParent
            ? { ...row, parent_id: select.value || null } : row) };
          if (reading()) throw new Error(hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(state)));
          validateDraft(liveState(), makeRequest(candidate));
          draft.members = candidate.members;
          const key = select.dataset.hierParent;
          renderDraft({ name: dialog.querySelector("[data-hier-manual-name]").value,
            slot: dialog.querySelector("[data-hier-slot]").value });
          dialog.querySelector(`[data-hier-parent="${key}"]`)?.focus({ preventScroll: true });
        } catch (error) {
          select.value = draft.members.find(row => row.manual_uuid === select.dataset.hierParent)?.parent_id || "";
          notice(error.message);
        }
      }, events);
    });
    dialog.querySelectorAll("[data-hier-remove]").forEach(button => button.addEventListener("click", () => changed(() => {
      if (button.closest("[data-hier-unbound]")) {
        if (projectedSlots(draft).length <= 1) throw new Error("마지막 샷은 선택 해제할 수 없습니다.");
        releasedLegacy.add(button.dataset.hierRemove);
        return;
      }
      const row = draft.members.find(item => item.manual_uuid === button.dataset.hierRemove);
      if (!projectedSlots({ ...draft, members: draft.members.filter(item => item !== row) }).length) throw new Error("마지막 샷은 선택 해제할 수 없습니다.");
      if (draft.members.some(child => child.parent_id === row.member_id)) throw new Error("하위를 먼저 선택 해제하세요.");
      draft.members = draft.members.filter(item => item !== row).map((item, i) => ({ ...item, selection_order: i + 1 }));
      if (draft.version === 2 && !draft.members.some(item => item.origin === "cgt")) {
        draft.cgt_scope = null; draft.cgt_account_id = null; draft.project_identity = hierarchyProjectKey(state);
      }
    }), events));
    dialog.querySelector("[data-hier-confirm]").addEventListener("click", () => {
      try {
        if (confirmingCgt || confirmation || hierarchyClosed) return;
        if (reading()) throw new Error(hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(state)));
        if (container.__hmbNativeUiContract?.props?.disabled) throw new Error("Griptape에서 편집이 잠겨 있습니다.");
        if (basketBinding && !draft.members.some(row => row.origin === "cgt")) throw new Error("CGT에서 본인에게 배정된 컷을 먼저 선택하세요.");
        // The selected workspace uses the same confirmation action even when
        // no Shot is selected. A pending Shot edit still retains the existing
        // CGT confirmation boundary and must be confirmed separately.
        if (dialog.querySelector("[data-hier-slot]").value === "image_bash") { confirmImageBash(); return; }
        const candidate = { ...draft, members: editedMembers() };
        const request = makeRequest(candidate);
        const current = container.__hmbImageAssetLatestState || state;
        if (!basketBinding && !request.removed_shot_uuids?.length && !request.ordered_shot_uuids
            && JSON.stringify({ ...request.binding, revision: prior.revision }) === JSON.stringify(prior)) {
          if (imageAssetScopeKey(hmbShotHierarchyEditStructure(current)) !== imageAssetScopeKey(initialStructure)) {
            throw new Error("샷이 변경되었습니다. 창을 닫고 다시 열어 주세요.");
          }
          close();
          return;
        }
        // Validate edited groups against current authority before asking CGT.
        const orderOnly = request.ordered_shot_uuids && !request.removed_shot_uuids.length && prior.schema
          && imageAssetScopeKey(request.binding) === imageAssetScopeKey({ ...prior, revision: draft.revision,
            members: hmbOrderedMembers(prior.members, request.ordered_shot_uuids) });
        if (candidate.cgt_scope && !orderOnly) {
          const target = catalogTarget();
          const projectId = candidate.cgt_scope.project_id;
          if (!target) throw new Error(hmbCgtStatusMessage("PROJECT_UNAVAILABLE", imageAssetLanguage(state)));
          if (cgtState.project.id !== projectId || ![target, draftKey(projectId)].includes(candidate.project_identity)) {
            throw new Error("선택한 샷과 CGT 프로젝트가 다릅니다. 샷을 추가한 프로젝트를 다시 선택하세요.");
          }
          request.binding.project_identity = target;
        }
        const preview = validateDraft(current, request);
        if (request.version === 2) {
          confirmation = hmbConfirmShotRedistribution(doc, current.shot_routing.shots, preview.shot_routing.shots, () => {
            try {
              if (reading()) throw new Error(hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(state)));
              if (container.__hmbNativeUiContract?.props?.disabled) throw new Error("Griptape에서 편집이 잠겨 있습니다.");
              validateDraft(liveState(), request);
              confirmingCgt = true;
              dialog.querySelectorAll("button,input,select").forEach(control => { control.disabled = true; });
              if (!sendCgt("cgt_confirm", request)) throw new Error("샷 관리기 연결을 확인한 후 다시 시도하세요.");
            } catch (error) {
              confirmingCgt = false;
              dismissConfirmation(); renderDraft(); notice(error.message);
            }
          }, dismissConfirmation);
          return;
        }
        if (candidate.cgt_scope) {
          confirmingCgt = true;
          if (!sendCgt("cgt_confirm", request)) { confirmingCgt = false; throw new Error("CGT 확인 연결이 준비되지 않았습니다. 새로고침하세요."); }
          renderDraft(); notice("CGT 계정·본인 배정·샷 구성을 확인하고 있습니다…");
          return;
        }
        close(); commit(request);
      } catch (error) { notice(error.message); }
    }, events);
    if (dialog.isConnected) globalThis.__hmbStylePopupHeader?.(dialog.querySelector("[data-hier-drag-handle]"), dialog);
    renderCgt();
    renderNamePreview();
    scrollPositions.forEach(([selector, top]) => { const target = dialog.querySelector(selector); if (target) target.scrollTop = top; });
    disposePositioning?.reposition?.();
    if (confirmingCgt) dialog.querySelectorAll("button,input,select").forEach(control => { control.disabled = true; });
  };
  dialog.addEventListener("cancel", event => { event.preventDefault(); close(); });
  container.__hmbHierarchyDispose = () => { confirmingCgt = false; close(); };
  dialog.addEventListener("keydown", event => event.stopPropagation());
  disposePositioning = hmbInstallShotHierarchyDragging(dialog, doc);
  try {
    // The modal belongs to the viewport, outside the graph node's zoom and transform.
    renderDraft(); notice(repairMessage); (doc.body || root).appendChild(dialog);
    const title = dialog.querySelector("#hmb-hierarchy-title");
    if (basketBinding) {
      title.tabIndex = -1;
      title.setAttribute("autofocus", "");
      options.beforeOpen?.(container.__hmbHierarchyDispose);
    }
    dialog.showModal();
    globalThis.__hmbStylePopupHeader?.(dialog.querySelector("[data-hier-drag-handle]"), dialog);
    (basketBinding ? title : dialog.querySelector("[data-hier-manual-name]")).focus({ preventScroll: true });
    cgtState = { ...cgtState, status: "loading", tasks: [] };
    if (!sendCgt("cgt_catalog")) cgtState = { ...cgtState, status: "SDK_UNAVAILABLE", tasks: [] };
    renderCgt();
  } catch (error) { close(); throw error; }
  return true;
}

function hmbShowPendingImageLoader(viewport, position, ticket, asset, korean) {
  const doc = viewport.ownerDocument;
  const win = doc.defaultView;
  const card = doc.createElement("section");
  card.dataset.hmbPendingImageLoader = ticket;
  card.setAttribute("role", "status");
  card.setAttribute("aria-busy", "true");
  Object.assign(card.style, {
    position: "absolute", left: `${position.x}px`, top: `${position.y}px`, zIndex: "10",
    width: "240px", padding: "10px 12px", boxSizing: "border-box", display: "grid", gap: "6px",
    border: "1px solid #305889", borderRadius: "9px", background: "#101626", color: "#e6edf7",
    pointerEvents: "none", font: '12px/1.4 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif',
  });
  const title = doc.createElement("strong");
  title.textContent = "HMB Image Loader";
  const name = doc.createElement("span");
  name.textContent = asset?.image_name || asset?.asset_id || "";
  Object.assign(name.style, {overflow:"hidden", whiteSpace:"nowrap", textOverflow:"ellipsis"});
  const progress = doc.createElement("progress");
  progress.style.width = "100%";
  const message = korean ? "원본 이미지를 확인 중입니다." : "Checking the original image.";
  progress.setAttribute("aria-label", message);
  const status = doc.createElement("span");
  status.textContent = message;
  card.append(title, name, progress, status);
  const remove = () => {
    win.clearTimeout(timer);
    viewport.removeEventListener("hmb-image-loader-mounted", onMounted);
    card.remove();
  };
  const onMounted = event => { if (event.detail?.ticket === ticket) remove(); };
  const timer = win.setTimeout(remove, 30000);
  viewport.addEventListener("hmb-image-loader-mounted", onMounted);
  viewport.appendChild(card);
  return remove;
}

export function hmbInstallImageAssetCanvasLoad(container, on, currentState, assetById, props) {
  const mime = "application/x-hmb-image-asset-original";
  const win = container.ownerDocument?.defaultView;
  let active = null;

  function end() {
    if (!active) return;
    active.canvas.removeEventListener("dragover", onDragOver, true);
    active.canvas.removeEventListener("drop", onDrop, true);
    active = null;
  }

  function disabled() {
    return container.__hmbNativeUiContract?.props?.disabled ?? props?.disabled;
  }

  function begin(event) {
    const card = event.target?.closest?.('.asset-grid [data-asset-key][draggable="true"]');
    if (!card || !container.contains(card)) return;
    end();
    const id = card.getAttribute("data-asset-key");
    const canvas = container.closest(".react-flow");
    const state = currentState();
    const lease = hmbImageAssetWidgetLease(state);
    const project = state.project_uid || state.project_id;
    if (!canvas || !event.dataTransfer || !win || disabled() || !lease || !project
        || !hmbImageAssetCanDragOriginal(assetById(id))
        || event.target.closest("button,input,select,textarea,a,[contenteditable=true]")) {
      event.preventDefault();
      return;
    }
    event.dataTransfer.setData(mime, id);
    event.dataTransfer.effectAllowed = "copy";
    // The selected-shot reorder listener is delegated on the same host.
    event.stopImmediatePropagation();
    win.__hmbImageDragPreview?.(event, card.querySelector("img"));
    active = {canvas, id, lease, project};
    canvas.addEventListener("dragover", onDragOver, true);
    canvas.addEventListener("drop", onDrop, true);
  }

  function paneForDrop(event) {
    if (!active || disabled() || !container.isConnected || container.closest(".react-flow") !== active.canvas) return null;
    const target = event.target;
    const pane = target?.closest?.(".react-flow__pane");
    if (pane?.closest(".react-flow") !== active.canvas || target.closest(".react-flow__node,[data-hmb-color-lut-widget]")) return null;
    if (!Array.from(event.dataTransfer?.types || []).includes(mime)) return null;
    return pane;
  }

  function positionForDrop(event) {
    const viewport = paneForDrop(event)?.querySelector(".react-flow__viewport");
    if (!viewport) return null;
    const transform = win.getComputedStyle(viewport).transform;
    const matrix = new win.DOMMatrixReadOnly(transform === "none" ? undefined : transform);
    if (!matrix.is2D || matrix.b || matrix.c || matrix.a <= 0 || matrix.d <= 0) return null;
    const bounds = viewport.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / matrix.a;
    const y = (event.clientY - bounds.top) / matrix.d;
    return Number.isFinite(x) && Number.isFinite(y) ? {x, y, viewport} : null;
  }

  function onDragOver(event) {
    if (!paneForDrop(event)) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "copy";
  }

  function onDrop(event) {
    const position = positionForDrop(event);
    if (!position || event.dataTransfer.getData(mime) !== active.id) return;
    event.preventDefault();
    event.stopPropagation();
    const {canvas, id, lease, project} = active;
    const {x, y, viewport} = position;
    end();
    const latest = currentState();
    const asset = assetById(id);
    if (hmbImageAssetWidgetLease(latest) !== lease || (latest.project_uid || latest.project_id) !== project
        || !hmbImageAssetCanDragOriginal(asset)) return;
    const bridge = imageAssetBridgeForNode(container, imageAssetThumbnailRuntimeId(latest));
    if (typeof bridge?.dispatch !== "function" && typeof props?.onChange !== "function") return;
    let dropSelection, dismissPending;
    const fail = () => {
      dismissPending?.();
      if (dropSelection) win.__hmbCancelImageCanvasDrop?.(dropSelection);
      hmbShowImageAssetTransportError(container, imageAssetLanguage(latest) === "ko"
        ? "HMB Image Loader를 만들지 못했습니다." : "Could not create HMB Image Loader.", latest);
    };
    hmbClearImageAssetTransportError(container);
    try {
      dropSelection = win.__hmbBeginImageCanvasDrop?.(canvas)
        || "hmb-image-canvas-drop-" + Array.from(win.crypto.getRandomValues(new Uint8Array(16)),
          byte => byte.toString(16).padStart(2, "0")).join("");
      dismissPending = hmbShowPendingImageLoader(viewport, {x, y}, dropSelection, asset, imageAssetLanguage(latest) === "ko");
      const command = {schema:"hmb-image-asset-canvas-load-v1", widget_runtime_lease:lease,
        asset_library_id:id, x, y, drop_selection:dropSelection};
      const result = typeof bridge?.dispatch === "function"
        ? bridge.dispatch(command) : props.onChange(JSON.stringify(command));
      if (result?.success === false) { fail(); return; }
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }

  on(container, "dragstart", begin, true);
  on(container, "dragend", end, true);
  return end;
}

function installEvents(container, state, props, remount, listeners) {
  const on = (target, type, handler, options) => {
    if (!target?.addEventListener) return;
    target.addEventListener(type, handler, options);
    listeners.push([target, type, handler, options]);
  };

  const stopNodeDeleteShortcut = (event) => {
    if (event?.target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return;
    if (["Backspace", "Delete"].includes(event?.key)) event.stopPropagation?.();
  };
  on(container, "keydown", stopNodeDeleteShortcut);
  const stopSelectedNodeDeleteShortcut = (event) => hmbGuardSelectedNodeKeyboardDelete(container, event);
  if (typeof window !== "undefined") on(window, "keydown", stopSelectedNodeDeleteShortcut, true);
  const stopInteriorNodeSelection = (event) => {
    const target = event?.target;
    if (target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) return;
    const nativeHeader = target?.closest?.('.hmb-image-assets[data-hmb-native-header="active"] > .top');
    if (nativeHeader && !target?.closest?.(".project-switch")) return;
    if (Number(event?.button) !== 1) event.stopPropagation();
  };
  on(container, "pointerdown", stopInteriorNodeSelection);
  on(container, "dblclick", (event) => {
    if (!hmbImageAssetInternalToggleSurfaceForEvent(container, event)) return;
    event.preventDefault?.();
    event.stopPropagation?.();
    const root = container.querySelector?.(".hmb-image-assets");
    const next = root?.getAttribute?.("data-library-compact") !== "true";
    if (next) {
      if (container.__hmbImageAssetSelectionCommitPending) {
        hmbFlushImageAssetSelectionCommit(container);
      }
      const current = container.__hmbImageAssetLatestState || state;
      hmbSyncImageAssetCompactEntryState(container, current);
    }
    hmbSetImageAssetLibraryCompactGroup(container, next);
    hmbScheduleImageAssetThumbnailRequest(
      container,
      container.__hmbImageAssetLatestState || state,
      props,
      { includeWindow: !next },
    );
  });
  const assetsByLibraryId = new Map(
    state.assets.map((asset) => [clean(asset.asset_library_id), asset]),
  );
  const assetsBySourceUid = new Map(
    state.assets.map((asset) => [clean(asset.source_uid), asset]),
  );
  container.__hmbImageAssetCanvasLoadCleanup = hmbInstallImageAssetCanvasLoad(container, on,
    () => container.__hmbImageAssetLatestState || state,
    id => (container.__hmbImageAssetByLibraryId || assetsByLibraryId).get(id), props);
  const scrollCardStrip = event => {
    const strip = event.target?.closest?.(".tray-scroll,[data-compact-shot-assets]");
    if (!strip || !event.deltaY || event.deltaX || event.ctrlKey || strip.scrollWidth <= strip.clientWidth
        || strip.scrollHeight > strip.clientHeight + 1) return;
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? strip.clientWidth : 1;
    strip.scrollLeft += event.deltaY * unit;
    event.preventDefault();
    event.stopPropagation();
  };
  on(container, "wheel", scrollCardStrip, {passive:false});
  hmbInstallImageAssetScrollGestures(container, on);

  const commitShotMutation = (mutate, paint = null, { activeShotOnly = false } = {}) => {
    const startsBurst = !container.__hmbImageAssetSelectionCommitPending;
    const needsSelectionBase = !activeShotOnly
      && (startsBurst || !container.__hmbImageAssetSelectionBase);
    const baseSelection = needsSelectionBase ? hmbImageAssetSelectionSnapshot(state) : null;
    const baseAuthority = startsBurst ? imageAssetAuthorityStamp(state) : 0;
    const basePropValue = startsBurst ? props?.value : undefined;
    const baseRouting = startsBurst
      ? cloneImageAssetShotRouting(state.shot_routing)
      : null;
    const baseCurrentScanRevision = startsBurst
      ? container.__hmbImageAssetCurrentScanRevision
      : null;
    const baseCurrentUiEditRevision = startsBurst
      ? container.__hmbImageAssetCurrentUiEditRevision
      : null;
    const baseLatestLocalUiEditRevision = startsBurst
      ? container.__hmbImageAssetLatestLocalUiEditRevision
      : null;
    if (typeof mutate !== "function" || !mutate()) return false;
    hmbInvalidateImageAssetPublication(container);
    if (startsBurst || needsSelectionBase) container.__hmbImageAssetSelectionBase = baseSelection;
    if (startsBurst) {
      container.__hmbImageAssetSelectionBaseAuthority = baseAuthority;
      container.__hmbImageAssetSelectionBasePropValue = basePropValue;
      container.__hmbImageAssetShotRoutingBase = baseRouting;
      container.__hmbImageAssetSelectionBaseCurrentScanRevision = baseCurrentScanRevision;
      container.__hmbImageAssetSelectionBaseCurrentUiEditRevision = baseCurrentUiEditRevision;
      container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision =
        baseLatestLocalUiEditRevision;
    }
    delete container.__hmbImageAssetCanonicalSerialization;
    container.__hmbImageAssetLatestState = state;
    // Paint one optimistic frame immediately, then quarantine its exact host
    // echo.  A failed transport restores only when this publication still owns
    // the channel; hmbPublishImageAssetState already ignores an older rejection
    // after a newer Shot action has taken ownership.
    const paintState = () => {
      if (typeof paint === "function") {
        paint();
        return state;
      }
      return remount(state);
    };
    const priorCommitRunning = Boolean(
      container.__hmbImageAssetSelectionCommitRunning,
    );
    container.__hmbImageAssetSelectionCommitRunning = true;
    try {
      state = paintState();
    } finally {
      container.__hmbImageAssetSelectionCommitRunning = priorCommitRunning;
    }
    hmbScheduleImageAssetSelectionCommit(container, () => {
      const pending = container.__hmbImageAssetPendingAuthoritativeProps;
      const baseSelection = container.__hmbImageAssetSelectionBase;
      const baseAuthority = Number(container.__hmbImageAssetSelectionBaseAuthority) || 0;
      const baseRouting = container.__hmbImageAssetShotRoutingBase;
      const baseCurrentScanRevision = container.__hmbImageAssetSelectionBaseCurrentScanRevision;
      const baseCurrentUiEditRevision = container.__hmbImageAssetSelectionBaseCurrentUiEditRevision;
      const baseLatestLocalUiEditRevision =
        container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision;
      delete container.__hmbImageAssetPendingAuthoritativeProps;
      delete container.__hmbImageAssetSelectionBase;
      delete container.__hmbImageAssetSelectionBaseAuthority;
      delete container.__hmbImageAssetSelectionBasePropValue;
      delete container.__hmbImageAssetShotRoutingBase;
      delete container.__hmbImageAssetSelectionBaseCurrentScanRevision;
      delete container.__hmbImageAssetSelectionBaseCurrentUiEditRevision;
      delete container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision;
      let publishedState = state;
      let rollbackState = null;
      if (pending) {
        publishedState = baseSelection
          ? hmbMergeImageAssetSelectionDelta(pending.state, baseSelection, state)
          : hmbMergeImageAssetActiveShot(pending.state, state);
        if (JSON.stringify(publishedState) !== JSON.stringify(state)) {
          state = remount(publishedState);
        }
        rollbackState = pending.state;
      }
      emit(props, publishedState, container, () => {
        if (rollbackState) {
          state = remount(rollbackState);
          container.__hmbImageAssetLatestLocalUiEditRevision =
            hmbNormalizeImageAssetRevision(
              state?.[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
            );
        } else if (imageAssetAuthorityStamp(state) === baseAuthority) {
          if (baseRouting) state.shot_routing = cloneImageAssetShotRouting(baseRouting);
          if (baseSelection) hmbRestoreImageAssetSelectionSnapshot(state, baseSelection);
          state[IMAGE_ASSET_UI_EDIT_REVISION_KEY] = hmbNormalizeImageAssetRevision(
            baseCurrentUiEditRevision ?? state[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
          );
          state = remount(state);
          container.__hmbImageAssetCurrentScanRevision = baseCurrentScanRevision;
          container.__hmbImageAssetCurrentUiEditRevision = baseCurrentUiEditRevision;
          container.__hmbImageAssetLatestLocalUiEditRevision =
            baseLatestLocalUiEditRevision;
        }
      }, { suppressMatchingEcho: true });
    });
    return true;
  };
  const paintActiveShotSelection = () => hmbApplyImageAssetSelectionFeedback(
    container,
    state,
    {
      assetsByLibraryId,
      activeShot: activeImageAssetShot(state),
      selectedAssets: imageAssetShotAssets(state, activeImageAssetShot(state)),
    },
  );
  const commitSlowProjectMutation = (mutate, action = {}) => {
    if ((container.__hmbImageAssetBusy && !container.__hmbImageAssetProjectAuthorityPending) || container.__hmbImageAssetRefreshCleanupPending || typeof mutate !== "function") return false;
    const token = `${Date.now()}-${Math.random()}`;
    const pendingAction = {
      token,
      mountToken: container.__hmbImageAssetMountToken,
      runtimeId: imageAssetThumbnailRuntimeId(state),
      channelUuid: clean(state.shot_routing?.channel_uuid),
      catalogRoot: state.catalog_root,
      projectRoot: state.project_root,
      targetProjectRoot: clean(action.projectRoot),
      projects: state.projects.map((project) => ({ ...project })),
      scanRevision: hmbNormalizeImageAssetRevision(state.scan_revision),
      uiEditRevision: hmbNormalizeImageAssetRevision(state[IMAGE_ASSET_UI_EDIT_REVISION_KEY]),
    };
    container.__hmbImageAssetPendingSlowAction = pendingAction;
    container.__hmbImageAssetSlowActionToken = token;
    container.__hmbImageAssetProjectAuthorityPending = true;
    hmbSetImageAssetBusy(container, true, imageAssetLanguage(state)==="en"?"Checking connection…":"연결 확인 중…");
    for(const item of container.__hmbImageAssetBusyControls||[])if(item.control?.matches?.("[data-project-select]")&&!item.disabled&&!container.__hmbNativeUiContract?.props?.disabled)item.control.disabled=false;
    hmbWaitForImageAssetAuthority(container,state,{fresh:action.refresh===true}).then(()=>{
      if(container.__hmbImageAssetSlowActionToken!==token)return;
      delete container.__hmbImageAssetProjectAuthorityPending;
      hmbSetImageAssetBusy(container,true,imageAssetText(state,"busy_loading"));
      hmbAfterImageAssetPaint(() => {
      if (
        container.__hmbImageAssetSlowActionToken !== token
        || container.__hmbImageAssetPendingSlowAction !== pendingAction
        || container.__hmbImageAssetMountToken !== pendingAction.mountToken
        || imageAssetThumbnailRuntimeId(container.__hmbImageAssetLatestState) !== pendingAction.runtimeId
        || clean(container.__hmbImageAssetLatestState?.shot_routing?.channel_uuid) !== pendingAction.channelUuid
      ) return;
      // Same-project metadata may arrive between the click and its first
      // paint. Publish through the latest callbacks/state, rather than losing
      // the click or overwriting that newer catalog with the pre-click object.
      state = container.__hmbImageAssetLatestState || state;
      // Authority may arrive after a folder change. A stale choice must never
      // turn a scoped refresh into a whole-project scan.
      if (action.refresh && (action.scope !== hmbImageAssetRefreshScope(state)
          || (action.folder && action.folder !== imageAssetRefreshFolder(state)))) {
        delete container.__hmbImageAssetPendingSlowAction;
        delete container.__hmbImageAssetSlowActionToken;
        hmbSetImageAssetBusy(container, false);
        return;
      }
      const previous = {
        catalog_root: state.catalog_root,
        project_root: state.project_root,
        project_id: state.project_id,
        project_uid: state.project_uid,
        project_cache_uid: state.project_cache_uid,
        manifest_signature: state.manifest_signature,
        folder_signature: state.folder_signature,
        selected_folder_path: state.selected_folder_path,
        expanded_folders: [...state.expanded_folders],
        selected_main_type: state.selected_main_type,
        selected_sub_type: state.selected_sub_type,
        selected_source_view: state.selected_source_view,
        refresh_revision: state.refresh_revision,
        refresh_folder: state.refresh_folder,
      };
      delete container.__hmbImageAssetPendingSlowAction;
      if (pendingAction.targetProjectRoot) container.__hmbImageAssetSelectedProjectToShow = pendingAction.targetProjectRoot;
      mutate();
      if (action.refresh) {
        hmbClearImageAssetRefreshWait(container);
        const wait = { scope: hmbImageAssetRefreshScope(state), revision: state.refresh_revision, previousRequestId: state.scan_request_id };
        container.__hmbImageAssetRefreshWait = wait;
        wait.timer = setTimeout(() => {
          if (container.__hmbImageAssetRefreshWait !== wait) return;
          const current = container.__hmbImageAssetLatestState || state;
          if (hmbImageAssetRefreshScope(current) !== wait.scope || container.__hmbImageAssetSlowActionToken !== token) return;
          wait.overdue = true;
          delete container.__hmbImageAssetSlowActionToken;
          hmbSetImageAssetBusy(container, false);
          // The browser's deadline cannot finish a scan owned by the engine.
          // Keep its receipt live so a late failure or report can still arrive.
          if (wait.requestId && current.scan_busy && current.scan_request_id === wait.requestId) {
            state = remount({ ...current, scan_delayed: true }, true);
          } else {
            hmbShowImageAssetTransportError(container, imageAssetLanguage(state) === "en"
              ? "Refresh acknowledgement is pending. The current catalog is available. Check the connection before retrying."
              : "새로고침 접수를 확인하지 못했습니다. 현재 목록을 사용할 수 있습니다. 연결 상태를 확인한 뒤 다시 시도하세요.", state);
          }
          // Re-publish the owner's retained view once in case its completion
          // event was missed. This never requests a new filesystem scan.
          const lease = hmbImageAssetWidgetLease(current);
          const bridge = lease && imageAssetBridgeForNode(container, imageAssetThumbnailRuntimeId(current));
          if (lease && bridge?.widget_runtime_lease === lease && typeof bridge.queryWidgetLease === "function") {
            bridge.queryWidgetLease().catch(() => {});
          }
        }, IMAGE_ASSET_REFRESH_RESPONSE_TIMEOUT_MS);
      }
      container.__hmbImageAssetRenderLimit = IMAGE_ASSET_RENDER_WINDOW;
      container.__hmbImageAssetRenderOffset = 0;
      let failedSynchronously = false;
      const published = emit(props, state, container, (error) => {
        failedSynchronously = true;
        if (container.__hmbImageAssetSlowActionToken !== token) return;
        if (action.refresh) hmbClearImageAssetRefreshWait(container);
        delete container.__hmbImageAssetSelectedProjectToShow;
        Object.assign(state, previous);
        delete container.__hmbImageAssetSlowActionToken;
        hmbSetImageAssetBusy(container, false);
        state = remount(state);
        hmbShowImageAssetTransportError(container, error, state);
      }, {
        onSuccess: () => {
          if (container.__hmbImageAssetSlowActionToken !== token) return;
          // The backend first acknowledges a scan_busy snapshot, then publishes
          // the generation-owned result. Keep feedback/duplicate prevention
          // active until that authoritative completion arrives.
          if (typeof props?.onChange !== "function") {
            if (action.refresh) hmbClearImageAssetRefreshWait(container);
            delete container.__hmbImageAssetSlowActionToken;
            hmbSetImageAssetBusy(container, false);
          }
        },
      });
      if (!failedSynchronously) state = published;
      });
    },error=>{
      if(container.__hmbImageAssetSlowActionToken!==token)return;
      delete container.__hmbImageAssetProjectAuthorityPending;delete container.__hmbImageAssetPendingSlowAction;delete container.__hmbImageAssetSlowActionToken;
      hmbSetImageAssetBusy(container,false);state=remount(container.__hmbImageAssetLatestState||state);hmbShowImageAssetTransportError(container,error,state);
    });
    return true;
  };

  const moveShotSource = (shotUuid, sourceUid, targetUid) => {
    state = container.__hmbImageAssetLatestState || state;
    return commitShotMutation(
      () => hmbReorderImageAssetShotSource(state, shotUuid, sourceUid, targetUid),
      () => {
        hmbApplyImageAssetShotSourceOrderToDom(container, state, shotUuid);
        const shot = state.shot_routing.shots.find(item => item.shot_uuid === shotUuid);
        publishShotPreview(container, state.shot_routing, shot, imageAssetShotAssets(state, shot, assetsBySourceUid));
      },
    );
  };
  const publishShotRouting = () => hmbPublishImageAssetShotRoutingCatalog(state);
  if (typeof window !== "undefined") {
    on(window, "hmb-shot-routing-discover-v1", publishShotRouting);
    on(window, "hmb-prompt-image-order-v1", event => {
      const graph = container.closest?.(".react-flow");
      const live = container.__hmbImageAssetLatestState || state;
      const routing = live.shot_routing;
      const request = event.detail;
      if (!graph || event.defaultPrevented || event.target?.closest?.(".react-flow") !== graph
        || !request || !routing || request.publisher !== routing.publisher_instance_uuid
        || request.channel !== routing.channel_uuid) return;
      const shot = routing.shots.find(item => item.shot_uuid === request.shot);
      if (!shot) return;
      event.preventDefault();
      if (container.__hmbNativeUiContract?.props?.disabled || !Array.isArray(request.order)
        || shot.selected_source_uids.length !== request.order.length
        || !shot.selected_source_uids.every((uid, i) => uid === request.order[i])) return;
      request.applied = moveShotSource(request.shot, request.source, request.target);
    });
    publishShotRouting();
  }
  const executeImageBashMutation = (mutate, create = false, completion = null, event = null, hint = {}, settlement = null, job = null) => {
    if (container.__hmbNativeUiContract?.props?.disabled || typeof mutate !== "function") return false;
    if (!settlement && imageAssetRecheckUnknownWorkspace(container, container.__hmbImageAssetLatestState || state)) return false;
    if(event&&typeof event==="object"){if(imageAssetBashHandledEvents.has(event))return false;imageAssetBashHandledEvents.add(event);}
    hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
    const previous = state;
    const candidate = { ...state, shot_routing: cloneImageAssetShotRouting(state.shot_routing),
      image_bash_workspace: hmbNormalizeImageBashWorkspace(state.image_bash_workspace), image_bash_workspace_request: {},image_bash_workspace_edit:{} };
    if (!mutate(candidate)) return false;
    if(job){job.beforeWorkspace=JSON.stringify(previous.image_bash_workspace);job.expectedWorkspace=JSON.stringify(candidate.image_bash_workspace);}
    if(!create)candidate.image_bash_workspace_edit=hmbBuildImageBashWorkspaceEdit(previous.image_bash_workspace,candidate.image_bash_workspace,hint);
    if (create) candidate.image_bash_workspace_request = { schema: IMAGE_BASH_WORKSPACE_EDIT_SCHEMA, version: 1,
      operation: "create", request_id: newImageAssetUuid(), workspace_id: candidate.image_bash_workspace.workspace_id,
      expected_revision: candidate.image_bash_workspace.revision };
    hmbInvalidateImageAssetPublication(container);
    state = remount(candidate);
    const optimistic = state;
    let failed = false, published = null;
    published = emit(props, state, container, error => {
      failed = true;
      settlement?.failed(error);
      try { completion?.onFailure?.(error); } catch (_error) {}
      if (container.__hmbImageAssetLatestState === optimistic || container.__hmbImageAssetLatestState === published) state = remount(previous);
      else if (JSON.stringify(container.__hmbImageAssetLatestState?.image_bash_workspace) === JSON.stringify(candidate.image_bash_workspace)) {
        // A view-only remount replaces the canonical object, but does not
        // supersede this exact workspace edit or its rollback ownership.
        state = remount({ ...container.__hmbImageAssetLatestState, image_bash_workspace: previous.image_bash_workspace,
          image_bash_active: previous.image_bash_active, image_bash_workspace_request: {} });
      }
      hmbShowImageAssetTransportError(container, error, state);
    }, { onUncertain:error=>settlement?.uncertain(error), onCanonical:canonical=>{
      if (JSON.stringify(canonical.image_bash_workspace)!==JSON.stringify(candidate.image_bash_workspace)) {
        settlement?.uncertain(new Error("변경 결과가 요청과 다릅니다. 연결 확인 후 현재 목록을 확인하세요."));return;
      }
      settlement?.confirmed();
      try {completion?.onSuccess?.();} catch(_error){}
    }, onSuccess: () => {
      if(settlement)return; // A void/native callback success is not authority.
      if (typeof completion?.onSuccess !== "function") return;
      Promise.resolve().then(() => {
        // A canonical acknowledgement may advance the publication clock.
        // The accepted workspace and the caller's draft guard own completion.
        if (!failed && JSON.stringify(container.__hmbImageAssetLatestState?.image_bash_workspace) === JSON.stringify(candidate.image_bash_workspace)) completion.onSuccess();
      });
    } });
    if (!failed) {
      // Only the explicit HMBImageBash add publication carries the create command.
      // Selection, page switches and cold restoration never replay it.
      published.image_bash_workspace_request = {};
      published.image_bash_workspace_edit = {};
      if (container.__hmbImageAssetLatestState === optimistic) { state = published; container.__hmbImageAssetLatestState = published; }
    }
    return !failed;
  };
  container.__hmbImageAssetBashQueueExecute=(job,settlement)=>executeImageBashMutation(job.mutate,job.create,job.completion,null,job.hint,settlement,job);
  if(!container.__hmbImageAssetBashEditQueue){
    container.__hmbImageAssetBashEditQueue=hmbCreateImageBashEditQueue({
      owned:job=>imageAssetWorkspaceScopeCurrent(container,job.owner)
        && clean(container.__hmbImageAssetLatestState?.project_root)===job.projectRoot
        && (!job.workspaceId || container.__hmbImageAssetLatestState?.image_bash_workspace?.workspace_id===job.workspaceId),
      ready:job=>hmbWaitForImageAssetAuthority(container,container.__hmbImageAssetLatestState,{fresh:true,ownerScope:job.owner}),
      busy:()=>Boolean(container.__hmbNativeUiContract?.props?.disabled),
      execute:(job,settlement)=>container.__hmbImageAssetBashQueueExecute?.(job,settlement),
      cancelled:job=>{try{job.completion?.onFailure?.(new Error("아직 전송하지 않은 변경을 취소했습니다."));}catch(_error){}},
      reconciled:job=>{
        if(JSON.stringify(container.__hmbImageAssetLatestState?.image_bash_workspace)!==job.expectedWorkspace)return false;
        delete container.__hmbImageAssetWorkspaceAuthorityUnknown;return true;
      },
      status:snapshot=>{
        const header=container.querySelector("[data-image-bash-panel] > header");if(!header)return;
        let bar=header.querySelector("[data-image-bash-queue-status]");
        if(!bar){bar=container.ownerDocument.createElement("div");bar.dataset.imageBashQueueStatus="";bar.setAttribute("role","status");bar.style.cssText="padding:4px 10px;color:#67e8f9;font-size:12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap";header.appendChild(bar);}
        bar.replaceChildren();bar.hidden=!(snapshot.pending||snapshot.active||snapshot.preparing||snapshot.stopped);
        if(bar.hidden)return;
        const text=container.ownerDocument.createElement("span");text.textContent=snapshot.stopped
          ? `변경 대기 · ${snapshot.stopped} (대기 ${snapshot.pending}개)`
          : `작업 ${snapshot.preparing?'연결 확인 중':snapshot.active?'적용 확인 중':'수집 중'} · 대기 ${snapshot.pending}개 · 완료 후 저장하세요`;bar.appendChild(text);
        if(snapshot.stopped){
          const check=container.ownerDocument.createElement("button");check.type="button";check.textContent="연결 확인";check.onclick=event=>{event.stopPropagation();container.__hmbImageAssetBashEditQueue?.recover();};bar.appendChild(check);
          const cancel=container.ownerDocument.createElement("button");cancel.type="button";cancel.textContent="미전송 대기 취소";cancel.onclick=event=>{event.stopPropagation();container.__hmbImageAssetBashEditQueue?.cancel();};bar.appendChild(cancel);
        }
      },
    });
  }
  container.__hmbImageAssetBashEditQueue.render();
  const commitImageBashMutation = (mutate, create = false, completion = null, event = null, hint = {}) => {
    if(container.__hmbNativeUiContract?.props?.disabled || typeof mutate!=="function")return false;
    if(event&&typeof event==="object"){if(imageAssetBashHandledEvents.has(event))return false;imageAssetBashHandledEvents.add(event);}
    const current=container.__hmbImageAssetLatestState||state,root=container.closest?.(".react-flow__node");
    return container.__hmbImageAssetBashEditQueue.push({mutate,create,completion,hint,...hint,
      projectRoot:clean(current.project_root),workspaceId:current.image_bash_workspace?.workspace_id,
      owner:{mount:container.__hmbImageAssetMountToken,root,parent:root?.parentNode,nodeName:clean(root?.getAttribute?.("data-id")||container.__hmbImageAssetNativeNodeName),lease:hmbImageAssetWidgetLease(current),runtime:imageAssetThumbnailRuntimeId(current)}});
  };
  const commitHierarchyRequest = request => {
    const previous = container.__hmbImageAssetLatestState || state;
    if (previous.picker_read_busy) throw new Error(hmbCgtStatusMessage("PICKER_READ_BUSY", imageAssetLanguage(previous)));
    const candidate = hmbApplyShotHierarchyEdit(previous, request);
    candidate.shot_hierarchy_request = request;
    let failed = false;
    let published = null;
    let optimistic = null;
    published = emit(props, candidate, container, error => {
      failed = true;
      if (container.__hmbImageAssetLatestState === previous || container.__hmbImageAssetLatestState === published
          || (optimistic && container.__hmbImageAssetLatestState === optimistic)) state = remount(previous);
      hmbShowImageAssetTransportError(container, error, state);
    });
    if (!failed) {
      published.shot_hierarchy_request = {};
      // A synchronous host acknowledgement may already contain a newer scan
      // or canonical metadata. Never replace it with the optimistic payload.
      if (container.__hmbImageAssetLatestState === previous) { optimistic = remount(published); state = optimistic; }
    }
  };
  on(container, "click", (event) => {
    if (!event.target?.closest?.("[data-shot-add],[data-compact-shot-add]")) return;
    event.preventDefault();
    event.stopPropagation();
    if (container.__hmbNativeUiContract?.props?.disabled) return;
    hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
    hmbOpenShotHierarchyDialog(container, state, state.shot_routing.active_shot_uuid, commitHierarchyRequest,
      () => commitImageBashMutation(candidate => hmbCreateImageBashWorkspace(candidate), true));
  });
  // Capture the non-bubbling basket event on the stable widget owner. Its
  // active Shot button can be replaced when a compact state is patched.
  on(container, "hmb-basket-open-shot-hierarchy", (event) => {
    if (!event.target?.matches?.("[data-shot-add]") || event.target.disabled || container.__hmbNativeUiContract?.props?.disabled) return;
    if (event.detail?.projectId && (container.__hmbImageAssetLatestState || state).project_id !== event.detail.projectId) return;
    hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
    if (hmbOpenShotHierarchyDialog(container, state, state.shot_routing.active_shot_uuid, commitHierarchyRequest, null,
      { bindOnly: true, beforeOpen: event.detail?.beforeOpen, onClose: event.detail?.onClose })) event.preventDefault();
  }, true);
  on(container, "click", (event) => {
      const button = event.target?.closest?.("[data-shot-tab],[data-compact-shot-tab]");
      if (!button) return;
      const shotUuid = clean(button.dataset.shotTab || button.dataset.compactShotTab);
      event.preventDefault();
      event.stopPropagation();
      state = container.__hmbImageAssetLatestState || state;
      if (state.picker_read_busy) return;
      if (state.image_bash_active) {
        commitImageBashMutation(candidate => { candidate.image_bash_active = false; hmbActivateImageAssetShot(candidate, shotUuid); return true; });
        return;
      }
      const routing = state.shot_routing;
      const previousShot = routing.shots.find(shot => shot.shot_uuid === routing.active_shot_uuid);
      const nextShot = routing.shots.find(shot => shot.shot_uuid === shotUuid);
      if (!nextShot || nextShot === previousShot) return;
      commitShotMutation(
        () => activateImageAssetShot(routing, shotUuid),
        () => {
          const applied = hmbApplyImageAssetShotSwitchFeedback(container, state, {
            assetsByLibraryId: container.__hmbImageAssetByLibraryId || assetsByLibraryId,
            assetsBySourceUid: container.__hmbImageAssetBySourceUid || assetsBySourceUid,
            activeShot: nextShot,
            previousShot,
            compact: container.__hmbImageAssetCompact,
          });
          if (!applied) state = remount(state);
        },
        { activeShotOnly: true },
      );
  });
  on(container, "click", event => {
    const tab = event.target?.closest?.("[data-image-bash-tab]");
    const remove = event.target?.closest?.("[data-image-bash-remove]");
    const duplicate = event.target?.closest?.("[data-image-bash-duplicate]");
    const action = tab || remove || duplicate;
    if (!action || !container.contains(action)) return;
    event.preventDefault(); event.stopPropagation();
    if (tab) commitImageBashMutation(candidate => { if (candidate.image_bash_active) return false; candidate.image_bash_active = true; return true; });
    else if (remove) commitImageBashMutation(candidate => hmbRemoveImageBashInstance(candidate, remove.dataset.imageBashRemove),false,null,event);
    else commitImageBashMutation(candidate => hmbDuplicateImageBashInstance(candidate, duplicate.dataset.imageBashDuplicate),false,null,event,{operation:"copy",instance_id:duplicate.dataset.imageBashDuplicate});
  });
  let imageBashDrag = null;
  on(container, "dragstart", event => {
    const card = event.target?.closest?.("[data-image-bash-instance]");
    if (!card || !container.contains(card) || container.__hmbNativeUiContract?.props?.disabled) return;
    imageBashDrag = { workspace_id: state.image_bash_workspace.workspace_id, instance_id: card.dataset.imageBashInstance };
    event.dataTransfer?.setData("application/x-hmb-image-bash-instance", JSON.stringify(imageBashDrag));
    event.dataTransfer?.setData("text/plain", imageBashDrag.instance_id);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
    event.stopPropagation();
  });
  on(container, "dragover", event => {
    if (imageBashDrag && event.target?.closest?.("[data-image-bash-instance]")) { event.preventDefault(); event.stopPropagation(); }
  });
  on(container, "drop", event => {
    const target = event.target?.closest?.("[data-image-bash-instance]");
    if (!target || !imageBashDrag || !container.contains(target)) return;
    event.preventDefault(); event.stopPropagation();
    const dragged = imageBashDrag; imageBashDrag = null;
    if (dragged.workspace_id !== state.image_bash_workspace.workspace_id) return;
    commitImageBashMutation(candidate => hmbReorderImageBashInstance(candidate, dragged.instance_id, target.dataset.imageBashInstance),false,null,event,{operation:"reorder",instance_id:dragged.instance_id,target_instance_id:target.dataset.imageBashInstance});
  });
  on(container, "dragend", () => { imageBashDrag = null; });
  const projectSelect = container.querySelector("[data-project-select]");
  on(projectSelect, "change", () => {
    state = container.__hmbImageAssetLatestState || state;
    const path = clean(projectSelect.value).replaceAll("\\", "/");
    if (!path || imageAssetProjectPathKey(path) === imageAssetProjectPathKey(state.project_root)) return;
    commitSlowProjectMutation(() => {
      state.project_root = path;
      state.project_id = "";
      state.project_display_name = "";
      state.project_uid = "";
      state.project_cache_uid = "";
      state.folder_signature = "";
      state.selected_folder_path = "";
      state.expanded_folders = [ROOT_FOLDER_KEY, DEFAULT_FOLDER_KEY];
      state.selected_main_type = "";
      state.selected_sub_type = "";
      state.selected_source_view = "project";
    }, { projectRoot: path });
  });

  on(container.querySelector("[data-asset-view-toggle]"), "click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    // Publish any earlier selection in its original view. Its host response
    // may synchronously refresh the catalog, replace the owner or lock editing.
    if (container.__hmbImageAssetSelectionCommitPending) {
      const owner = container.__hmbImageAssetMountToken;
      const previous = container.__hmbImageAssetLatestState || state;
      const scope = hmbImageAssetRefreshScope(previous);
      hmbFlushImageAssetSelectionCommit(container);
      const current = container.__hmbImageAssetLatestState;
      if (!current || owner !== container.__hmbImageAssetMountToken
          || previous.project_uid !== current.project_uid || scope !== hmbImageAssetRefreshScope(current)) return;
    }
    state = container.__hmbImageAssetLatestState || state;
    const button = container.querySelector("[data-asset-view-toggle]");
    const root = button?.closest(".hmb-image-assets");
    if (!root || button.disabled || container.__hmbNativeUiContract?.props?.disabled) return;
    const detail = state.asset_view_mode !== "detail";
    const label = imageAssetText(state, detail ? "image_only_view" : "details_view");
    state.asset_view_mode = detail ? "detail" : "image";
    root.dataset.assetView = state.asset_view_mode;
    button.setAttribute("aria-pressed", String(detail));
    button.setAttribute("aria-label", label);
    button.title = label;
    delete container.__hmbImageAssetCanonicalSerialization;
    // The same cards serve both layouts. A newer synchronous reply owns its
    // layout and thumbnail schedule, so never remount the outbound snapshot.
    emit(props, state, container, null, { suppressMatchingEcho: true });
    if (container.__hmbImageAssetLatestState === state) {
      hmbScheduleImageAssetThumbnailRequest(container, state, props, { includeWindow: true });
    }
  });
  on(container.querySelector("[data-project-set]"), "click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    const live = container.__hmbImageAssetLatestState || state;
    openProjectFolderCards(container,live,{
      media:"image",trigger:event.currentTarget,
      send(request) {
        if (typeof props.onChange !== "function") throw new Error("폴더 선택 요청을 보낼 수 없습니다.");
        return props.onChange(JSON.stringify({schema:"hmb-image-asset-site-command-v1",
          widget_runtime_lease:hmbImageAssetWidgetLease(container.__hmbImageAssetLatestState || live), site_settings_request:request}));
      },
    });
  });
  const reload = container.querySelector("[data-project-reload]");
  const chooser = container.querySelector("[data-refresh-chooser]");
  if (reload && chooser) {
    const current = chooser.querySelector('[data-refresh-scope="current"]');
    const all = chooser.querySelector('[data-refresh-scope="all"]');
    let scope, selected;
    const dismiss = (restoreFocus = false) => {
      chooser.hidden = true;
      reload.setAttribute("aria-expanded", "false");
      if (restoreFocus) reload.focus({preventScroll:true});
    };
    on(reload, "click", event => {
      event.preventDefault();
      event.stopPropagation();
      if (!chooser.hidden) return dismiss(true);
      state = container.__hmbImageAssetLatestState || state;
      scope = hmbImageAssetRefreshScope(state);
      selected = imageAssetRefreshFolder(state);
      current.disabled = !selected;
      current.title = selected ? selected + " · " + imageAssetText(state, "refresh_include_children")
        : imageAssetText(state, state.error ? "refresh_all" : "refresh_select_folder");
      current.textContent = imageAssetText(state, "refresh_current");
      all.textContent = imageAssetText(state, "refresh_all");
      chooser.setAttribute("aria-label", imageAssetText(state, "reload_projects"));
      chooser.hidden = false;
      reload.setAttribute("aria-expanded", "true");
      // Stay directly under the trigger in both compact and zoomed canvases.
      const root = chooser.parentElement;
      const bounds = root.getBoundingClientRect();
      const x = (reload.getBoundingClientRect().left - bounds.left) * root.offsetWidth / bounds.width;
      chooser.style.left = Math.max(6, Math.min(x, root.clientWidth - chooser.offsetWidth - 6)) + "px";
      (selected ? current : all).focus({preventScroll:true});
    });
    on(chooser.ownerDocument, "pointerdown", event => {
      if (chooser.hidden) return;
      const path = event.composedPath();
      if (!path.includes(chooser) && !path.includes(reload)) dismiss();
    }, true);
    on(chooser, "focusout", event => {
      if (!chooser.contains(event.relatedTarget) && event.relatedTarget !== reload) dismiss();
    });
    on(chooser, "keydown", event => {
      if (!["Escape", "ArrowLeft", "ArrowRight"].includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      if (event.key === "Escape") dismiss(true);
      else (event.key === "ArrowLeft" && !current.disabled ? current : all).focus({preventScroll:true});
    });
    on(chooser, "click", event => {
      const button = event.target.closest("[data-refresh-scope]");
      if (chooser.hidden || !button || button.disabled) return;
      event.preventDefault();
      event.stopPropagation();
      dismiss(true);
      state = container.__hmbImageAssetLatestState || state;
      const folder = button === current ? selected : "";
      if (reload.disabled || scope !== hmbImageAssetRefreshScope(state)
          || (button === current && (!folder || folder !== imageAssetRefreshFolder(state)))) return;
      commitSlowProjectMutation(() => {
        hmbResetImageAssetThumbnailRetryState(container, state);
        if (folder) state.refresh_folder = folder;
        else delete state.refresh_folder;
        state.refresh_revision = Math.max(0, Number(state.refresh_revision) || 0) + 1;
      }, { refresh:true, scope, folder });
    });
  }

  const publishBrowseChange = (patchTree) => {
    container.__hmbImageAssetRenderLimit = IMAGE_ASSET_RENDER_WINDOW;
    container.__hmbImageAssetRenderOffset = 0;
    state = emit(props, state, container, null, { suppressMatchingEcho: true });
    const tree = container.querySelector(".tree");
    const scroll = container.querySelector("[data-asset-scroll]");
    const filter = container.querySelector(".filter-chip");
    if (!tree || !scroll || !filter || !tree.ownerDocument?.createElement) {
      state = remount(state);
      return;
    }
    container.__hmbImageAssetLatestState = state;
    if (patchTree) {
      const template = tree.ownerDocument.createElement("template");
      template.innerHTML = renderFolderNode(buildFolderTree(state), state);
      hmbPatchImageAssetChildren(tree, Array.from(template.content.childNodes));
    }
    const label = imageAssetBrowseFilterLabel(state);
    if (filter.textContent !== label) filter.textContent = label;
    const key = imageAssetViewportKey(state, "image-cards", [imageAssetCatalogView(state), imageAssetCatalogFolder(state)]);
    if (key) scroll.setAttribute("data-hmb-wheel-key", key);
    else scroll.removeAttribute("data-hmb-wheel-key");
    // Paint the locally available page immediately, even when the native
    // bridge has a newer page in flight for this folder or filter.
    hmbReconcileImageAssetCatalog(container, state, { browseOnly: true, paintOnly: true });
    hmbRequestImageAssetCatalogPage(container, state, 0);
    hmbScheduleImageAssetThumbnailRequest(container, state, props, { includeWindow: true });
  };

  const onTreeClick = (event) => {
    const row = event.target?.closest?.("[data-folder-key]");
    if (!row || !container.contains(row)) return;
    if (container.__hmbImageAssetSelectionCommitPending) hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
    const key = clean(row.getAttribute("data-folder-key"));
    const path = normalizeRelativeFolder(row.getAttribute("data-folder-path"));
    container.__hmbImageAssetBrowseKey = imageAssetBrowseKey(state);
    state.selected_source_view = imageAssetSourceView(row.getAttribute("data-source-view"));
    state.selected_folder_path = path;
    if (row.getAttribute("data-has-children") === "1") {
      const expanded = new Set(state.expanded_folders);
      if (expanded.has(key)) expanded.delete(key);
      else expanded.add(key);
      state.expanded_folders = [...expanded];
    }
    publishBrowseChange(true);
  };
  on(container, "click", onTreeClick);

  const myUploadToggle = container.querySelector("[data-my-upload]");
  on(myUploadToggle, "change", () => {
    if (container.__hmbImageAssetSelectionCommitPending) hmbFlushImageAssetSelectionCommit(container);
    state = container.__hmbImageAssetLatestState || state;
    state.my_upload_only = myUploadToggle.checked;
    clearTimeout(container.__hmbImageAssetSearchTimer);
    delete container.__hmbImageAssetSearchTimer;
    publishBrowseChange(false);
  });

  const search = container.querySelector("[data-search]");
  const flushSearch = (paintedState = null) => {
    if (container.__hmbImageAssetSearchTimer != null && typeof clearTimeout === "function") {
      clearTimeout(container.__hmbImageAssetSearchTimer);
    }
    delete container.__hmbImageAssetSearchTimer;
    state = container.__hmbImageAssetLatestState || state;
    if (state === paintedState && !state.catalog_page) {
      hmbRequestImageAssetCatalogPage(container, state, container.__hmbImageAssetRenderOffset || 0);
    } else hmbReconcileImageAssetCatalog(container, state, { browseOnly: true });
    hmbScheduleImageAssetThumbnailRequest(container, state, props, {
      includeWindow: true,
    });
  };
  on(search, "input", () => {
    state = container.__hmbImageAssetLatestState || state;
    state.search = String(search.value || "").slice(0, 256);
    container.__hmbImageAssetSearchDraft = state.search;
    container.__hmbImageAssetRenderLimit = IMAGE_ASSET_RENDER_WINDOW;
    container.__hmbImageAssetRenderOffset = 0;
    if (container.__hmbImageAssetSearchTimer != null && typeof clearTimeout === "function") {
      clearTimeout(container.__hmbImageAssetSearchTimer);
    }
    if (typeof setTimeout === "function") {
      // An unpaged catalog is complete locally. Paint it first, but leave
      // native page requests and legacy thumbnail transport on their old delay.
      // Both stages share the existing cancellation/lease cleanup path.
      const localCatalog = () => !state.catalog_page && !container.__hmbImageAssetPageControl?.pending;
      if (localCatalog()) {
        container.__hmbImageAssetSearchTimer = setTimeout(() => {
          state = container.__hmbImageAssetLatestState || state;
          const painted = localCatalog() && hmbReconcileImageAssetCatalog(container, state, { browseOnly: true, paintOnly: true });
          const paintedState = painted ? state : null;
          container.__hmbImageAssetSearchTimer = setTimeout(
            () => flushSearch(paintedState), IMAGE_ASSET_SEARCH_DEBOUNCE_MS - IMAGE_ASSET_LOCAL_SEARCH_DEBOUNCE_MS,
          );
        }, IMAGE_ASSET_LOCAL_SEARCH_DEBOUNCE_MS);
      } else {
        container.__hmbImageAssetSearchTimer = setTimeout(flushSearch, IMAGE_ASSET_SEARCH_DEBOUNCE_MS);
      }
    } else {
      flushSearch();
    }
  });
  const commitSearch = () => {
    state = container.__hmbImageAssetLatestState || state;
    state.search = String(search?.value || "").slice(0, 256);
    flushSearch();
    state = emit(props, state, container);
    delete container.__hmbImageAssetSearchDraft;
  };
  on(search, "change", commitSearch);
  on(container, "click", (event) => {
    const more = event.target?.closest?.("[data-assets-more]");
    const previous = event.target?.closest?.("[data-assets-previous]");
    const control = more || previous;
    if (!control || !container.contains?.(control)) return;
    event.preventDefault();
    event.stopPropagation();
    state = container.__hmbImageAssetLatestState || state;
    const direction = more ? 1 : -1;
    container.__hmbImageAssetRenderLimit = IMAGE_ASSET_RENDER_WINDOW;
    container.__hmbImageAssetRenderOffset = Math.max(
      0,
      (Number(container.__hmbImageAssetRenderOffset) || 0)
        + direction * IMAGE_ASSET_RENDER_WINDOW,
    );
    hmbReconcileImageAssetCatalog(container, state, { browseOnly: true });
    hmbScheduleImageAssetThumbnailRequest(container, state, props, {
      includeWindow: true,
    });
    const nextFocus = container.querySelector?.(
      direction > 0 ? "[data-assets-more]" : "[data-assets-previous]",
    ) || container.querySelector?.(
      direction > 0 ? "[data-assets-previous]" : "[data-assets-more]",
    );
    nextFocus?.focus?.({ preventScroll: true });
  });

  // Keep one handler on the widget root for both retained and newly paged cards.
  const toggleDelegatedAsset = (card, asset, event = null) => {
    if (!hmbImageAssetCanSelect(asset)) return;
    state = container.__hmbImageAssetLatestState || state;
    if (state.image_bash_active) {
      commitImageBashMutation(candidate => hmbAddImageBashSource(candidate, asset.source_uid),false,null,event); return;
    }
    const activeShot = activeImageAssetShot(state);
    if (!activeShot) return;
    const selected = imageAssetShotAssets(state, activeShot);
    hmbInvalidateImageAssetPublication(container);
    if (!container.__hmbImageAssetSelectionCommitPending || !container.__hmbImageAssetSelectionBase) {
      container.__hmbImageAssetSelectionBase = hmbImageAssetSelectionSnapshot(state);
    }
    if (!container.__hmbImageAssetSelectionCommitPending) {
      container.__hmbImageAssetSelectionBaseAuthority = imageAssetAuthorityStamp(state);
      container.__hmbImageAssetSelectionBasePropValue = props?.value;
      container.__hmbImageAssetShotRoutingBase = cloneImageAssetShotRouting(state.shot_routing);
      container.__hmbImageAssetSelectionBaseCurrentScanRevision =
        container.__hmbImageAssetCurrentScanRevision;
      container.__hmbImageAssetSelectionBaseCurrentUiEditRevision =
        container.__hmbImageAssetCurrentUiEditRevision;
      container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision =
        container.__hmbImageAssetLatestLocalUiEditRevision;
    }
    if (!hmbToggleImageAssetShotAsset(state, activeShot.shot_uuid, asset.source_uid, asset)) return;
    container.__hmbImageAssetLatestState = state;
    const nextActiveShot = activeImageAssetShot(state);
    hmbApplyImageAssetSelectionFeedback(container, state, {
      assetsByLibraryId,
      changedAsset: asset,
      changedCard: card,
      previousSelectedCount: selected.length,
      selectedAssets: imageAssetShotAssets(state, nextActiveShot),
      activeShot: nextActiveShot,
    });
    hmbScheduleImageAssetSelectionCommit(container, () => {
      const pending = container.__hmbImageAssetPendingAuthoritativeProps;
      const baseSelection = container.__hmbImageAssetSelectionBase || [];
      const baseAuthority = Number(container.__hmbImageAssetSelectionBaseAuthority) || 0;
      const baseShotRouting = container.__hmbImageAssetShotRoutingBase;
      const baseCurrentScanRevision = container.__hmbImageAssetSelectionBaseCurrentScanRevision;
      const baseCurrentUiEditRevision = container.__hmbImageAssetSelectionBaseCurrentUiEditRevision;
      const baseLatestLocalUiEditRevision = container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision;
      delete container.__hmbImageAssetPendingAuthoritativeProps;
      delete container.__hmbImageAssetSelectionBase;
      delete container.__hmbImageAssetSelectionBaseAuthority;
      delete container.__hmbImageAssetSelectionBasePropValue;
      delete container.__hmbImageAssetShotRoutingBase;
      delete container.__hmbImageAssetSelectionBaseCurrentScanRevision;
      delete container.__hmbImageAssetSelectionBaseCurrentUiEditRevision;
      delete container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision;
      let publishedState = state;
      let rollbackState = null;
      if (pending) {
        publishedState = hmbMergeImageAssetSelectionDelta(pending.state, baseSelection, state);
        if (JSON.stringify(publishedState) !== JSON.stringify(state)) state = remount(publishedState);
        rollbackState = pending.state;
      }
      emit(props, publishedState, container, () => {
        if (rollbackState) {
          state = remount(rollbackState);
          container.__hmbImageAssetLatestLocalUiEditRevision = hmbNormalizeImageAssetRevision(
            state?.[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
          );
        } else if (imageAssetAuthorityStamp(state) === baseAuthority) {
          hmbRestoreImageAssetSelectionSnapshot(state, baseSelection);
          if (baseShotRouting) state.shot_routing = baseShotRouting;
          state[IMAGE_ASSET_UI_EDIT_REVISION_KEY] = hmbNormalizeImageAssetRevision(
            baseCurrentUiEditRevision ?? state[IMAGE_ASSET_UI_EDIT_REVISION_KEY],
          );
          state = remount(state);
          container.__hmbImageAssetCurrentScanRevision = baseCurrentScanRevision;
          container.__hmbImageAssetCurrentUiEditRevision = baseCurrentUiEditRevision;
          container.__hmbImageAssetLatestLocalUiEditRevision = baseLatestLocalUiEditRevision;
        }
      }, { suppressMatchingEcho: true });
    });
  };
  on(container, "click", (event) => {
    const card = event.target?.closest?.("[data-asset-key]");
    if (!card || !container.contains?.(card)) return;
    const key = clean(card.getAttribute("data-asset-key"));
    const asset = container.__hmbImageAssetByLibraryId?.get(key) || assetsByLibraryId.get(key);
    if (!asset) return;
    const add = event.target?.closest?.("[data-asset-add], [data-asset-edit]");
    if (add) {
      event.preventDefault();
      event.stopPropagation();
      if (!asset.registration_revision && !hmbImageAssetCanRegister(asset)) return;
      state = container.__hmbImageAssetLatestState || state;
      container.__hmbImageAssetRegistrationReturnFocus = {
        descriptor: imageAssetFocusDescriptor(container),
        assetKey: asset.asset_library_id,
      };
      container.__hmbImageAssetRegistrationDraft = hmbCreateImageAssetRegistrationDraft(asset, state.taxonomy, state);
      paintRegistration();
      Promise.resolve().then(() => {
        container.querySelector?.('[data-registration-field="image_name"]')?.focus?.();
      });
      return;
    }
    if (event.target?.closest?.("input,button,select,textarea,a")) return;
    toggleDelegatedAsset(card, asset, event);
  });
  on(container, "keydown", (event) => {
    if (!["Enter", " "].includes(event.key)) return;
    const card = event.target?.closest?.("[data-asset-key]");
    if (!card || event.target !== card || !container.contains?.(card)) return;
    const key = clean(card.getAttribute("data-asset-key"));
    const asset = container.__hmbImageAssetByLibraryId?.get(key) || assetsByLibraryId.get(key);
    if (!asset) return;
    event.preventDefault();
    toggleDelegatedAsset(card, asset, event);
  });

  const restoreRegistrationOpener = (returnFocus) => {
    Promise.resolve().then(() => {
      if (!returnFocus) return;
      restoreImageAssetUi(container, state, {
        viewKey: imageAssetViewKey(state),
        scroll: {},
        focus: returnFocus.descriptor,
      });
      const active = typeof document !== "undefined" ? document.activeElement : null;
      if (!active || !container.contains?.(active)) {
        const card = Array.from(container.querySelectorAll("[data-asset-key]"))
          .find((item) => clean(item.getAttribute("data-asset-key")) === clean(returnFocus.assetKey));
        card?.focus?.();
      }
    });
  };
  // Opening a passport must not rebuild the catalog, lose a scrolled page
  // or reissue thumbnail requests. Only a deferred host update needs a remount.
  let registrationLayer = null;
  const paintRegistration = () => {
    const expanded = container.querySelector("[data-library-expanded]");
    const draft = container.__hmbImageAssetRegistrationDraft;
    const template = container.ownerDocument.createElement("template");
    template.innerHTML = renderRegistrationDialog(state, draft).trim();
    const next = template.content.firstElementChild;
    if (!expanded || !next || container.querySelector("[data-refresh-review-backdrop]")) {
      state = remount(state);
      return;
    }
    const current = expanded.querySelector("[data-registration-backdrop]");
    if (current) {
      hmbPatchImageAssetElement(current, next);
      hmbOpenImageAssetPassport(current);
      return;
    }
    const siblings = Array.from(expanded.children, element => ({
      element, inert:element.hasAttribute("inert"), hidden:element.getAttribute("aria-hidden"),
    }));
    for (const {element} of siblings) {
      element.setAttribute("inert", "");
      element.setAttribute("aria-hidden", "true");
    }
    expanded.insertBefore(next, expanded.querySelector("[data-transport-status]"));
    registrationLayer = {backdrop:next, siblings};
    openRegistration(next);
  };
  const closeRegistration = () => {
    const returnFocus = container.__hmbImageAssetRegistrationReturnFocus;
    const deferredProps = hmbTakeDeferredImageAssetProps(container);
    clearTimeout(container.__hmbImageAssetRegistrationDraft?.save_timer);
    delete container.__hmbImageAssetRegistrationDraft;
    delete container.__hmbImageAssetRegistrationReturnFocus;
    if (!deferredProps && registrationLayer?.backdrop.isConnected) {
      const {backdrop, siblings} = registrationLayer;
      registrationLayer = null;
      for (let i = listeners.length - 1; i >= 0; i--) {
        if (listeners[i][0] === backdrop) {
          const [target, type, handler, options] = listeners.splice(i, 1)[0];
          target.removeEventListener(type, handler, options);
        }
      }
      backdrop.remove();
      for (const {element, inert, hidden} of siblings) {
        element.toggleAttribute("inert", inert);
        if (hidden == null) element.removeAttribute("aria-hidden");
        else element.setAttribute("aria-hidden", hidden);
      }
    } else {
      state = remount(deferredProps ? normalizeState(deferredProps.value) : state);
    }
    restoreRegistrationOpener(returnFocus);
  };
  const openRegistration = (backdrop) => {
    hmbOpenImageAssetPassport(backdrop);
    hmbInstallImageAssetRegistrationBackdropDismissal(backdrop, closeRegistration, on);
  };
  openRegistration(container.querySelector("[data-registration-backdrop]"));
  on(container, "click", event => {
    if (!event.target?.closest?.("[data-registration-bash-add]")) return;
    event.preventDefault(); event.stopPropagation();
    if (container.__hmbNativeUiContract?.props?.disabled) return;
    const draft = container.__hmbImageAssetRegistrationDraft;
    if (!draft || draft.bash_pending) return;
    const deferredProps = hmbTakeDeferredImageAssetProps(container);
    if (deferredProps) state = remount(normalizeState(deferredProps.value));
    const current = container.__hmbImageAssetLatestState || state;
    const asset = current.assets.find(row => row.asset_library_id === draft.asset_library_id && row.source_uid === draft.source_uid);
    if (!current.image_bash_active || !current.image_bash_workspace?.workspace_id || !asset
        || asset.source_kind !== "user" || Number(asset.import_index || 0) <= 0
        || !hmbImageAssetCanSelect(asset) || current.image_bash_workspace.instances.length >= MAX_SELECTED_IMAGES) return;
    draft.bash_pending = true;
    const started = commitImageBashMutation(candidate => hmbAddImageBashSource(candidate, asset.source_uid), false, {
      onFailure() { if (container.__hmbImageAssetRegistrationDraft === draft) delete draft.bash_pending; },
      onSuccess() {
        if (container.__hmbImageAssetRegistrationDraft !== draft) return;
        delete draft.bash_pending; closeRegistration();
      },
    },event);
    if (!started) { delete draft.bash_pending; state = remount(state); }
  });
  on(container, "click", (event) => {
    if (!event.target?.closest?.("[data-registration-cancel]")) return;
    event.preventDefault();
    event.stopPropagation();
    closeRegistration();
  });
  hmbInstallImageAssetRefreshReviewEvents(container, state, props, remount);
  const updateRegistrationSubmit = () => {
    const draft = container.__hmbImageAssetRegistrationDraft;
    const submit = container.querySelector("[data-registration-submit]");
    if (submit) {
      submit.disabled = !registrationDraftIsComplete(draft) || Boolean(draft?.bash_pending || draft?.saving);
    }
    const remove = container.querySelector("[data-registration-delete]");
    if (remove) remove.disabled = Boolean(draft?.saving);
  };
  on(container, "input", (event) => {
    const input = event.target?.closest?.("[data-registration-field]");
    if (!input) return;
    const field = clean(input.getAttribute("data-registration-field"));
    const draft = container.__hmbImageAssetRegistrationDraft;
    if (!draft || !field) return;
    draft[field] = String(input.value || "").slice(0, 256);
    updateRegistrationSubmit();
  });
  on(container, "click", (event) => {
    const registrationFolder = event.target?.closest?.("[data-registration-folder]");
    if (!registrationFolder) return;
    const draft = container.__hmbImageAssetRegistrationDraft;
    const button = event.target.closest?.("[data-registration-folder-action]");
    if (!draft || draft.saving || !button || button.disabled) return;
    event.preventDefault();
    event.stopPropagation();
    const action = button.dataset.registrationFolderAction;
    const path = button.dataset.registrationFolderPath;
    const previous = draft.folder_picker_path;
    if (action === "open") {
      draft.folder_picker_path = "";
    } else if (action === "back") {
      draft.folder_picker_path = previous.slice(0, Math.max(0, previous.lastIndexOf("/")));
    } else if (action === "enter") {
      draft.folder_picker_path = path;
    } else {
      if (action === "choose") {
        draft.target_folder = path.startsWith(`${DEFAULT_FOLDER_KEY}/`) ? path.slice(DEFAULT_FOLDER_KEY.length + 1) : path;
        draft.target_folder_confirmed = true;
      }
      delete draft.folder_picker_path;
    }
    const controls = registrationFolder.querySelector(".passport-folder-controls");
    controls.innerHTML = registrationFolderContents(state, draft);
    const previousRow = action === "back" && [...controls.querySelectorAll("[data-registration-folder-path]")]
      .find(row => row.dataset.registrationFolderPath === previous);
    const focus = previousRow || controls.querySelector("[data-registration-folder-action='open'], [data-registration-folder-path]:not(.passport-folder-here)")
      || controls.querySelector("[data-registration-folder-path], [data-registration-folder-action='close']");
    focus?.focus({ preventScroll: true });
    updateRegistrationSubmit();
  });
  on(container, "change", (event) => {
    const select = event.target?.closest?.("[data-registration-main],[data-registration-sub]");
    const draft = container.__hmbImageAssetRegistrationDraft;
    if (!draft || !select) return;
    draft[select.hasAttribute("data-registration-main") ? "image_main_type" : "image_sub_type"] = clean(select.value);
    paintRegistration();
  });
  const commitRegistration = (event, action) => {
    event.preventDefault();
    event.stopPropagation();
    const draft = container.__hmbImageAssetRegistrationDraft;
    if (!draft || draft.saving || draft.bash_pending) return;
    const removing = action === "delete";
    if (removing ? !draft.registration_revision : !registrationDraftIsComplete(draft)) return;
    const projectKey = imageAssetBrowseKey(state);
    const widgetLease = hmbImageAssetWidgetLease(state);
    draft.saving = true;
    updateRegistrationSubmit();
    const english = imageAssetLanguage(state) === "en";
    if (removing) {
      draft.save_message = english ? "Removing registration…" : "등록 삭제 중…";
      const status = container.querySelector("[data-registration-status]");
      if (status) status.textContent = draft.save_message;
    }
    const failed = (error) => {
      if (container.__hmbImageAssetRegistrationDraft !== draft) return;
      clearTimeout(draft.save_timer);
      delete draft.saving;
      delete draft.request_id;
      draft.save_message = imageAssetErrorText(state, error);
      const status = container.querySelector("[data-registration-status]");
      if (status) status.textContent = draft.save_message;
      updateRegistrationSubmit();
      hmbShowImageAssetTransportError(container, error, state);
    };
    hmbFlushImageAssetSelectionCommit(container);
    const publishRegistration = () => {
      if (container.__hmbImageAssetRegistrationDraft !== draft) return;
      const deferred = container.__hmbImageAssetDeferredProps;
      const base = deferred ? normalizeState(deferred.value) : container.__hmbImageAssetLatestState || state;
      if (projectKey !== imageAssetBrowseKey(base) || widgetLease !== hmbImageAssetWidgetLease(base)) {
        failed(new Error("프로젝트 연결이 변경되었습니다. 현재 프로젝트에서 등록 창을 다시 여세요."));
        return;
      }
      if (clean(draft.site_settings_revision) !== clean(base.site_settings?.revision)) {
        failed(new Error("등록 폴더가 변경되었습니다. 등록 창을 다시 열어 주세요."));
        return;
      }
      const request = {
        request_id: `asset-registration-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
        ...(draft.registration_revision ? {action: removing ? "delete" : "edit",
          registration_revision: draft.registration_revision} : {}),
        project_uid: base.project_uid,
        asset_library_id: draft.asset_library_id,
        site_settings_revision: clean(draft.site_settings_revision),
        source_kind: draft.source_kind,
        source_uid: draft.source_uid,
        relative_path: draft.relative_path,
        target_folder: clean(draft.target_folder),
        image_name: clean(draft.image_name),
        asset_id: clean(draft.asset_id),
        image_main_type: clean(draft.image_main_type),
        image_sub_type: clean(draft.image_sub_type),
        custom_source_type: clean(draft.custom_source_type),
      };
      const transport = deferred || props;
      if (typeof transport.onChange !== "function") {
        failed(new Error("이미지 라이브러리 연결을 확인한 뒤 다시 저장하세요."));
        return;
      }
      // Publish a separate command value. Later view edits must never resend this Add.
      draft.request_id = request.request_id;
      draft.project_key = projectKey;
      const status = container.querySelector("[data-registration-status]");
      if (!removing) {
        draft.save_message = english ? "Waiting for project registration…" : "프로젝트 등록 결과를 기다리는 중…";
        if (status) status.textContent = draft.save_message;
      }
      draft.save_timer = setTimeout(() => {
        if (container.__hmbImageAssetRegistrationDraft !== draft || draft.request_id !== request.request_id) return;
        draft.save_message = removing
          ? (english ? "Still waiting for removal. If you close this window, use Refresh to check the result."
            : "삭제 결과를 기다리고 있습니다. 창을 닫은 경우 새로고침으로 확인할 수 있습니다.")
          : (english ? "Still waiting for registration. You can leave this window open for the result. If you close it, use Refresh to check."
            : "등록 확인을 기다리고 있습니다. 이 창에서 결과를 기다리거나, 창을 닫은 경우 새로고침으로 확인할 수 있습니다.");
        const notice = container.querySelector("[data-registration-status]");
        if (notice) notice.textContent = draft.save_message;
      }, 15000);
      const command = {...base, asset_registration_request: request, asset_registration_result: {}};
      emit(transport, command, container, failed);
    };
    if (widgetLease) hmbWaitForImageAssetAuthority(container, state).then(publishRegistration).catch(failed);
    else publishRegistration();
  };
  on(container, "click", event => {
    const button = event.target?.closest?.("[data-registration-submit],[data-registration-delete]");
    if (button) commitRegistration(event, button.hasAttribute("data-registration-delete") ? "delete" : "save");
  });
  on(container, "keydown", (event) => {
    if (!container.__hmbImageAssetRegistrationDraft) return;
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeRegistration();
      return;
    }
    if (event.key !== "Tab") return;
    const dialog = container.querySelector('[data-registration-backdrop] [role="dialog"]');
    if (!dialog) return;
    const focusable = Array.from(dialog.querySelectorAll(
      'button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])',
    ));
    if (!focusable.length) return;
    const active = typeof document !== "undefined" ? document.activeElement : null;
    const currentIndex = focusable.indexOf(active);
    if (event.shiftKey && currentIndex <= 0) {
      event.preventDefault();
      focusable[focusable.length - 1].focus?.();
    } else if (!event.shiftKey && (currentIndex < 0 || currentIndex >= focusable.length - 1)) {
      event.preventDefault();
      focusable[0].focus?.();
    }
  });

  on(container, "error", (event) => {
    const image = event.target;
    if (!image?.matches?.("img")) return;
    image.closest?.(".asset-thumb,.selected-thumb,.passport-photo")?.classList?.add("fallback");
    hmbHandleImageAssetThumbnailError(
      container,
      container.__hmbImageAssetLatestState || state,
      image,
      props,
    );
  }, true);
  on(container, "load", (event) => {
    const image = event.target;
    if (!image?.matches?.("img")) return;
    hmbRememberLoadedImageAssetThumbnail(
      container,
      container.__hmbImageAssetLatestState || state,
      image,
    );
  }, true);

  const selectedTray = container.querySelector("[data-shot-tray]");
  on(container, "click", (event) => {
    const button = event.target?.closest?.("[data-dismiss-shot-link]");
    if (!button) return;
    event.preventDefault();
    event.stopPropagation();
    state = container.__hmbImageAssetLatestState || state;
    commitShotMutation(() => hmbDismissShotLinkNotice(state, button.dataset.noticeShot, button.dataset.dismissShotLink));
  }, true);
  const selectedCardForEvent = (event) => {
    const card = event.target?.closest?.("[data-selected-key]");
    return card && selectedTray?.contains?.(card) ? card : null;
  };
  hmbInstallImageAssetShotDragReorder(container, {
    listen: (eventName, handler) => on(container, eventName, handler, true),
    currentState: () => container.__hmbImageAssetLatestState || state,
    commitReorder: ({ shotUuid, sourceUid, targetUid }) => moveShotSource(shotUuid, sourceUid, targetUid),
  });
  on(selectedTray, "click", (event) => {
    const action = event.target?.closest?.("[data-remove-selected]");
    const card = selectedCardForEvent(event);
    if (!action || !card) return;
    event.preventDefault();
    event.stopPropagation();
    const key = clean(card.getAttribute("data-shot-source-uid"));
    const shotUuid = clean(card.getAttribute("data-shot-uuid"));
    const asset = assetsBySourceUid.get(key);
    if (!asset) return;
    if (action.matches?.("[data-remove-selected]")) {
      commitShotMutation(
        () => hmbToggleImageAssetShotAsset(state, shotUuid, key, asset),
        paintActiveShotSelection,
      );
    }
  });

}

function hmbNativeUiImplementation(container, props) {
  if (!container) return () => {};
  if (typeof container.__hmbImageAssetCleanupProxy !== "function") {
    container.__hmbImageAssetCleanupProxy = () => {
      const activeCleanup = container.__hmbImageAssetCleanup;
      if (typeof activeCleanup === "function") activeCleanup();
    };
  }
  if (typeof container.__hmbImageAssetApplyProps === "function") {
    container.__hmbImageAssetApplyProps(props || {});
    return {
      cleanup: container.__hmbImageAssetCleanupProxy,
      update(nextProps) {
        container.__hmbImageAssetApplyProps?.(nextProps || {});
      },
    };
  }
  const previousCleanup = container.__hmbImageAssetCleanup;
  if (typeof previousCleanup === "function") previousCleanup();
  const mountToken = ++imageAssetWidgetMountSequence;
  container.__hmbImageAssetMountToken = mountToken;
  let initialRootLayout = null;
  hmbAttachImageAssetRegistryContainer(container);
  container.setAttribute?.("data-hmb-node-delete-protected", "true");
  props = hmbUpdateImageAssetPropsReference({}, props);
  const document = container.ownerDocument;
  const activeWorkflow = document?.defaultView?.__hmbImageAssetActiveWorkflow0130;
  const selectedWorkflow = () => document?.querySelector?.('[role="tab"][aria-selected="true"][data-workflow-id]')
    ?.getAttribute("data-workflow-id") || "";
  const workflowId = clean(props.hmbWorkflowId || selectedWorkflow() || activeWorkflow?.());
  const workflowIsCurrent = () => {
    if (typeof props.hmbIsWorkflowCurrent === "function" && !props.hmbIsWorkflowCurrent()) return false;
    return (typeof activeWorkflow === "function" ? activeWorkflow() : selectedWorkflow()) === workflowId;
  };
  const rememberNodeInternalsUpdater = (candidate = {}) => {
    container.__hmbImageAssetNativeNodeName = clean(candidate.nodeName);
    const updater = candidate?.updateNodeInternals
      || candidate?.requestNodeInternalsUpdate
      || candidate?.onUpdateNodeInternals;
    if (typeof updater === "function") container.__hmbImageAssetUpdateNodeInternals = updater;
  };
  rememberNodeInternalsUpdater(props);
  const cleanupImportHandles = hmbInstallImageAssetImportHandleDecoration(container);
  const initial = parseValue(props?.value);
  const initialDocument = initial?.schema === "hmb-image-shot-status"
    && initial.document?.schema === "hmb-image-asset-library-state"
    && hmbImageAssetWidgetLease(initial.document) === hmbImageAssetWidgetLease(initial)
    && initial.document.shot_routing?.channel_uuid === initial.channel_uuid ? initial.document : initial;
  let state = normalizeState(initialDocument);
  if (initialDocument !== initial) applyImagePickerReadStatus(container, state, initial);
  container.__hmbImageAssetAuthorityCandidate = initialDocument;
  container.__hmbImageAssetWidgetLease = hmbImageAssetWidgetLease(state);
  let leaseTransition = null, leaseDisposed = false;
  const clearLeaseTransition = () => {
    clearTimeout(leaseTransition?.deadline);
    clearTimeout(leaseTransition?.retryTimer);
    leaseTransition?.retryButton?.remove();
    leaseTransition = null;
    delete container.__hmbImageAssetLeaseTransitionPending;
    delete container.__hmbImageAssetLeaseWake;
    const root = container.querySelector?.(".hmb-image-assets");
    if (root?.hasAttribute?.("data-hmb-connection-inert")) {
      root.removeAttribute("inert"); root.removeAttribute("data-hmb-connection-inert");
    }
  };
  // A saved value is state, not permission to recreate a graph node.
  state.image_bash_workspace_request = {};
  state.image_bash_workspace_edit = {};
  container.__hmbImageAssetAcceptedEditCatalogIdentity = imageAssetEditCatalogIdentity(state);
  hmbRememberImageAssetPresentation(state);
  hmbAdoptImageAssetPresentation(state);
  container.__hmbImageAssetLatestState = state;
  hmbAcceptImageAssetThumbnailResult(container, state);
  hmbRememberImageAssetRevisionState(container, state, false);
  let listeners = [];
  let renderRevision = 0;
  const catalogPages=hmbInstallImageAssetCatalogPages(container,()=>state,(dto,fromCache=false)=>{
    const page=normalizeState(dto),selected=selectedAssets(state),selectedIds=new Set(selected.map(asset=>asset.source_uid));
    const retained=[...selected,...hmbImageBashWorkspaceAssets(state).map(row=>row.asset).filter(Boolean)];
    const byId=new Map(retained.map(asset=>[asset.asset_library_id,asset]));
    const visible=new Map(state.assets.map(asset=>[asset.asset_library_id,asset]));
    for(const asset of page.assets)if(!byId.has(asset.asset_library_id)){
      const prior=visible.get(asset.asset_library_id);
      const thumbnail=prior?.thumbnail_url && prior.media_signature===asset.media_signature
        && state.thumbnail_revision>=page.thumbnail_revision ? prior.thumbnail_url : asset.thumbnail_url;
      const retained=prior || {};
      Object.assign(retained,asset,{thumbnail_url:thumbnail,
        selected:selectedIds.has(asset.source_uid),selection_order:0});
      if (!asset.registration_revision) delete retained.registration_revision;
      byId.set(asset.asset_library_id,retained);
    }
    state.assets=[...byId.values()];state.catalog_page=page.catalog_page;
    const preferCachedThumbnail=fromCache || state.thumbnail_revision>page.thumbnail_revision;
    if (preferCachedThumbnail) hmbAdoptImageAssetPresentation(state, true);
    hmbRememberImageAssetPresentation(state);
    if (!preferCachedThumbnail) hmbAdoptImageAssetPresentation(state);
    hmbApplyImageAssetThumbnailFailurePresentation(container,state);
    if (!fromCache) {
      if (page.catalog_folder_counts) state.catalog_folder_counts = page.catalog_folder_counts;
      state.status={...page.status,selected_count:selected.length};
    }
    container.__hmbImageAssetLatestState=state;
    container.__hmbImageAssetRenderOffset=page.catalog_page.offset;
    hmbPatchImageAssetFolderCounts(container, state);
    hmbReconcileImageAssetCatalog(container,state,{paintOnly:true});
    hmbScheduleImageAssetThumbnailRequest(container,state,props,{includeWindow:!container.__hmbImageAssetCompact});
  },(full)=>{
    const canonical=normalizeState(full),selected=selectedAssets(state),order=new Map(selected.map((asset,index)=>[asset.source_uid,index+1]));
    const visible=new Map(state.assets.map(asset=>[asset.asset_library_id,asset]));
    state.assets=canonical.assets.map(asset=>{
      const retained = Object.assign(visible.get(asset.asset_library_id) || {}, asset,
        {selected:order.has(asset.source_uid),selection_order:order.get(asset.source_uid)||0});
      if (!asset.registration_revision) delete retained.registration_revision;
      return retained;
    });
    state.status={...canonical.status,selected_count:selected.length};
    delete state.catalog_page;
    delete state.catalog_folder_counts;
    container.__hmbImageAssetLatestState=state;
    hmbPatchImageAssetFolderCounts(container, state);
    hmbReconcileImageAssetCatalog(container,state);
    hmbScheduleImageAssetThumbnailRequest(container,state,props,{includeWindow:!container.__hmbImageAssetCompact});
  });

  const consumeThumbnailPresentationPatch = (patch) => {
    if (patch?.operation?.startsWith("cgt_")) return container.__hmbHierarchyReceive?.(patch) || false;
    const applied = hmbApplyImageAssetThumbnailPresentationPatch(
      container.__hmbImageAssetLatestState || state,
      patch,
    );
    if (!applied) return false;
    state = applied.state;
    container.__hmbImageAssetLatestState = state;
    hmbAcceptImageAssetThumbnailResult(container, state);
    hmbPatchImageAssetThumbnailMedia(
      container,
      state,
      applied.changedAssetLibraryIds,
    );
    hmbScheduleImageAssetThumbnailRequest(container, state, props, {
      includeWindow: !container.__hmbImageAssetCompact,
    });
    return true;
  };
  hmbRegisterImageAssetThumbnailConsumer(
    container,
    state,
    consumeThumbnailPresentationPatch,
  );

  const clearListeners = () => {
    container.__hmbImageAssetCanvasLoadCleanup?.();
    delete container.__hmbImageAssetCanvasLoadCleanup;
    listeners.forEach(([target, type, handler, options]) => {
      try {
        target.removeEventListener(type, handler, options);
      } catch (_error) {}
    });
    listeners = [];
  };

  const remount = (nextState = state, alreadyNormalized = false) => {
    const revisionBeforeFlush = renderRevision;
    if (
      container.__hmbImageAssetSelectionCommitPending
      && !container.__hmbImageAssetSelectionCommitRunning
    ) {
      hmbFlushImageAssetSelectionCommit(container);
      // An authoritative selection merge can perform the required remount from
      // inside the flushed job. Do not then paint the stale outer snapshot.
      if (renderRevision !== revisionBeforeFlush) return state;
    }
    renderRevision += 1;
    const target = container.__hmbImageAssetSelectedProjectToShow;
    if (target && nextState.project_uid && Array.isArray(nextState.assets)
      && nextState.assets.length && imageAssetProjectPathKey(nextState.project_root) === imageAssetProjectPathKey(target)) {
      container.__hmbImageAssetBrowseKey = imageAssetBrowseKey(nextState);
      delete container.__hmbImageAssetSelectedProjectToShow;
    }
    if (container.__hmbImageAssetCompact) {
      state = alreadyNormalized ? nextState : normalizeState(nextState);
      hmbRememberImageAssetPresentation(state);
      hmbAdoptImageAssetPresentation(state);
      hmbApplyImageAssetThumbnailFailurePresentation(container, state);
      hmbRememberImageAssetRevisionState(container, state, false);
      if (typeof container.__hmbImageAssetSearchDraft === "string") {
        state.search = container.__hmbImageAssetSearchDraft.slice(0, 256);
      }
      container.__hmbImageAssetLatestState = state;
      catalogPages.wake();
      hmbRegisterImageAssetThumbnailConsumer(
        container,
        state,
        consumeThumbnailPresentationPatch,
      );
      hmbResumeImageAssetThumbnailRequest(container, state, props);
      hmbPatchCompactImageAssetState(container, state);
      const refreshReview = hmbSyncImageAssetRefreshReview(container, state);
      hmbPatchImageAssetRefreshReview(container, state, refreshReview);
      hmbInstallImageAssetRefreshReviewEvents(container, state, props, remount);
      hmbScheduleImageAssetThumbnailRequest(container, state, props, {
        includeWindow: false,
      });
      return state;
    }
    const uiMemory = container.__hmbImageAssetCompactUiMemory
      || captureImageAssetUi(container, state, nextState);
    const reusableImages = collectReusableImageAssets(container);
    const hierarchyDialog = container.__hmbHierarchyDialog;
    if (hierarchyDialog?.isConnected && container.contains(hierarchyDialog)) { hierarchyDialog.close?.(); hierarchyDialog.remove(); }
    clearListeners();
    state = alreadyNormalized ? nextState : normalizeState(nextState);
    hmbRememberImageAssetPresentation(state);
    hmbAdoptImageAssetPresentation(state);
    hmbApplyImageAssetThumbnailFailurePresentation(container, state);
    hmbRememberImageAssetRevisionState(container, state, false);
    if (typeof container.__hmbImageAssetSearchDraft === "string") {
      state.search = container.__hmbImageAssetSearchDraft.slice(0, 256);
    }
    container.__hmbImageAssetLatestState = state;
    catalogPages.wake();
    hmbRegisterImageAssetThumbnailConsumer(
      container,
      state,
      consumeThumbnailPresentationPatch,
    );
    hmbResumeImageAssetThumbnailRequest(container, state, props);
    const refreshReview = hmbSyncImageAssetRefreshReview(container, state);
    const markup = hmbScopeWidgetStyleMarkup(render(
      state,
      container.__hmbImageAssetRegistrationDraft || null,
      refreshReview,
    ), ".hmb-image-assets");
    hmbPatchImageAssetMarkup(container, markup);
    hmbPaintImageAssetCatalog(container, state);
    hmbApplyCgtWorkStartNotice(container,state);
    if (container.__hmbImageAssetRegistrationDraft) {
      const root = container.querySelector(".hmb-image-assets");
      const expanded = root?.querySelector?.("[data-library-expanded]");
      Array.from(expanded?.children || []).forEach((element) => {
        if (element.hasAttribute?.("data-registration-backdrop")) return;
        element.setAttribute?.("inert", "");
        element.setAttribute?.("aria-hidden", "true");
      });
    }
    hmbSetImageAssetRefreshReviewInert(container, Boolean(refreshReview && !container.__hmbImageAssetRegistrationDraft));
    hmbPrepareImageAssetCanvasGestures(container);
    hmbInstallImageAssetNativeHeader(container)?.sync();
    restoreReusableImageAssets(container, reusableImages);
    // During a workflow open, reading the native visibility of each new
    // PROJECT_ROOT row flushes the entire canvas synchronously. Check once
    // after the browser has laid out the visible row, still before paint.
    if (renderRevision === 1 && typeof ResizeObserver === "function"
        && container.closest?.('[data-parameter-name="HMB_IMAGE_ASSET_STATE"]')
        && !hmbImageAssetCompactRegistryHas(container)
        && findNodeRoot(container)?.getAttribute?.(IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE) !== "true") {
      initialRootLayout = new ResizeObserver(() => {
        initialRootLayout?.disconnect();
        initialRootLayout = null;
        if (container.__hmbImageAssetMountToken === mountToken && container.isConnected) {
          concealNativeProjectRootPicker(container);
        }
      });
      initialRootLayout.observe(container);
    } else if (!initialRootLayout) {
      concealNativeProjectRootPicker(container);
    }
    installEvents(container, state, props, remount, listeners);
    hmbRebuildImageAssetIndexes(container, state);
    restoreImageAssetUi(container, state, uiMemory);
    if (state.picker_read_busy) patchImageShotReadLock(container, state);
    if (hierarchyDialog && container.__hmbHierarchyDialog === hierarchyDialog) {
      if (!hierarchyDialog.isConnected) (container.ownerDocument?.body || container.querySelector(".hmb-image-assets"))?.appendChild(hierarchyDialog);
      if (!hierarchyDialog.open) hierarchyDialog.showModal?.();
    }
    if (refreshReview && !container.__hmbImageAssetRegistrationDraft) {
      const backdrop = container.querySelector("[data-refresh-review-backdrop]");
      const active = typeof document !== "undefined" ? document.activeElement : null;
      if (!active || !backdrop?.contains?.(active)) {
        backdrop?.querySelector?.("[data-refresh-review-cancel]")?.focus?.();
      }
    }
    delete container.__hmbImageAssetCompactUiMemory;
    const currentNodeRoot = findNodeRoot(container);
    if (
      !container.__hmbImageAssetCompact
      && (
        currentNodeRoot?.getAttribute?.(IMAGE_ASSET_COMPACT_NODE_ATTRIBUTE) === "true"
        || hmbImageAssetCompactRegistryHas(container)
      )
    ) {
      // A visible remount lost the previous controller's fitted shell.
      // Hidden measurement copies must still leave the live node untouched.
      hmbSetImageAssetLibraryCompact(container, true);
    }
    hmbScheduleImageAssetThumbnailRequest(container, state, props, {
      includeWindow: !container.__hmbImageAssetCompact,
    });
    return state;
  };

  container.__hmbImageAssetRefreshAfterCompactExpand = () => {
    if (container.__hmbImageAssetExpandedDirty) {
      delete container.__hmbImageAssetExpandedDirty;
      state = remount(container.__hmbImageAssetLatestState || state);
    } else {
      delete container.__hmbImageAssetCompactUiMemory;
    }
    return state;
  };

  const applyProps = (nextProps = {}, forceAuthority = false) => {
    rememberNodeInternalsUpdater(nextProps);
    const previousPropValue = props?.value;
    const sameValue = !forceAuthority && nextProps?.value === previousPropValue;
    const incomingPresentation = nextProps?.thumbnailPresentationPatch || nextProps?.presentationPatch;
    if (sameValue && !incomingPresentation && !container.__hmbImageAssetPendingPublications?.size
      && !container.__hmbImageAssetAuthorityWait) {
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      return;
    }
    const canonicalCandidate = parseValue(nextProps?.value);
    if (canonicalCandidate?.schema === "hmb-image-asset-library-state" && imageAssetHasWorkspaceCommand(canonicalCandidate)) {
      // Native onChange updates React optimistically before its send guard can
      // throw. The full command echo is a request, just like a compact edit;
      // it cannot resurrect a rejected Copy/Remove or acknowledge that write.
      const nodeName = clean(container.closest?.(".react-flow__node")?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName);
      if (hmbImageAssetWidgetLease(canonicalCandidate) === container.__hmbImageAssetWidgetLease
        && imageAssetThumbnailRuntimeId(canonicalCandidate) === imageAssetThumbnailRuntimeId(container.__hmbImageAssetLatestState)
        && (!clean(nextProps.nodeName) || clean(nextProps.nodeName) === nodeName)) props = hmbUpdateImageAssetPropsReference(props, nextProps, true);
      return;
    }
    if(canonicalCandidate?.schema==="hmb-image-asset-library-state" && hmbImageAssetWidgetLease(canonicalCandidate)===container.__hmbImageAssetWidgetLease
      && !hmbImageAssetHeldAuthorityIsNewer(container, canonicalCandidate)){
      container.__hmbImageAssetAuthorityCandidate=nextProps.value;
      let acknowledged=-1, wire, workspace;
      for(const [token,pending] of container.__hmbImageAssetPendingPublications||[]){
        wire ??= typeof nextProps.value==="string"?nextProps.value:JSON.stringify(nextProps.value);
        if(wire!==pending.wire&&!canonicalCandidate.image_bash_workspace_edit?.operation_id&&hmbImageAssetWidgetLease(canonicalCandidate)===pending.lease
          &&imageAssetThumbnailRuntimeId(canonicalCandidate)===pending.runtime&&hmbNormalizeImageAssetRevision(canonicalCandidate.ui_edit_revision)>=pending.ui
          &&clean(canonicalCandidate.project_root).replaceAll("\\","/")===pending.projectRoot
          &&(pending.workspace===null||(workspace ??= imageAssetScopeKey(hmbNormalizeImageBashWorkspace(canonicalCandidate.image_bash_workspace)))===pending.workspace))acknowledged=Math.max(acknowledged,pending.ui);
      }
      for(const [token,pending] of container.__hmbImageAssetPendingPublications||[])if(pending.lease===hmbImageAssetWidgetLease(canonicalCandidate)&&pending.ui<=acknowledged){
        clearTimeout(pending.timer);container.__hmbImageAssetPendingPublications.delete(token);
        if(imageAssetWorkspaceScopeCurrent(container,pending))Promise.resolve().then(()=>pending.onCanonical?.(canonicalCandidate));
      }
      Promise.resolve().then(()=>container.__hmbImageAssetAuthorityWait?.wake?.());
    }
    const presentationPatch = hmbApplyImageAssetThumbnailPresentationPatch(
      container.__hmbImageAssetLatestState || state,
      incomingPresentation,
    );
    if (presentationPatch) {
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      hmbInvalidateImageAssetPublication(container);
      state = presentationPatch.state;
      container.__hmbImageAssetLatestState = state;
      hmbAcceptImageAssetThumbnailResult(container, state);
      hmbPatchImageAssetThumbnailMedia(
        container,
        state,
        presentationPatch.changedAssetLibraryIds,
      );
      hmbScheduleImageAssetThumbnailRequest(container, state, props, {
        includeWindow: !container.__hmbImageAssetCompact,
      });
      return;
    }
    if (sameValue) {
      // A pending acknowledgement or a presentation patch can share this value.
      // After handling it, there is no new catalog snapshot to normalize.
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      return;
    }
    const rawIncoming = canonicalCandidate;
    if (rawIncoming?.schema === "hmb-image-shot-status") {
      if (hmbImageAssetWidgetLease(rawIncoming) === hmbImageAssetWidgetLease(state)
          && rawIncoming.channel_uuid === state.shot_routing.channel_uuid
          && Array.isArray(rawIncoming.shot_edit_locks) && Array.isArray(rawIncoming.verified_shots)) {
        applyImagePickerReadStatus(container, state, rawIncoming);
        applyImageShotStatus(container,state,rawIncoming);
      }
      return;
    }
    // A node-scoped folder command can echo locally before its canonical receipt.
    if (rawIncoming?.schema === "hmb-image-asset-site-command-v1") return;
    if (rawIncoming?.schema === "hmb-image-asset-library-state") {
      const incomingLease = hmbImageAssetWidgetLease(rawIncoming), currentLease = container.__hmbImageAssetWidgetLease;
      if (currentLease && !incomingLease) return;
      if (incomingLease && incomingLease !== currentLease) {
        if (container.__hmbImageAssetRetiredWidgetLeases?.has(incomingLease)) return;
        const runtime = imageAssetThumbnailRuntimeId(rawIncoming), entry = imageAssetBridgeForNode(container, runtime);
        if (entry?.widget_runtime_lease === incomingLease && imageAssetAuthorityMatches(container,rawIncoming,entry.authoritySnapshot)) {
          if (!hmbAcceptImageAssetWidgetLease(container, rawIncoming, incomingLease)) return;
          clearLeaseTransition();
        } else {
          if (leaseTransition?.lease === incomingLease && leaseTransition.runtime === runtime) {
            leaseTransition.props = nextProps;
            leaseTransition.confirm();
            return;
          }
          clearLeaseTransition();
          container.__hmbImageAssetLeaseTransitionPending = true;
          hmbInvalidateImageAssetPublication(container); hmbCancelImageAssetSelectionCommit(container);
          hmbCancelImageAssetThumbnailRequest(container);
          clearTimeout(container.__hmbImageAssetSearchTimer); delete container.__hmbImageAssetSearchTimer;
          delete container.__hmbImageAssetPendingSlowAction; delete container.__hmbImageAssetSlowActionToken;
          delete container.__hmbImageAssetProjectAuthorityPending;
          const owner = container.closest?.(".react-flow__node");
          const nodeName = clean(owner?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName);
          const pending = leaseTransition = {props:nextProps, lease:incomingLease, runtime, attempt:0, querying:false, failed:false};
          const owned = () => !leaseDisposed && leaseTransition === pending && container.isConnected !== false && workflowIsCurrent()
            && container.closest?.(".react-flow__node") === owner
            && clean(owner?.getAttribute?.("data-id") || container.__hmbImageAssetNativeNodeName) === nodeName;
          const root = container.querySelector?.(".hmb-image-assets");
          if (root && !root.hasAttribute("inert")) { root.setAttribute("inert", ""); root.setAttribute("data-hmb-connection-inert", ""); }
          const english = imageAssetLanguage(state) === "en";
          const fail = () => {
            if (!owned() || pending.failed) return;
            clearTimeout(pending.deadline);
            clearTimeout(pending.retryTimer);
            pending.failed = true;
            pending.querying = false;
            hmbSetImageAssetBusy(container, false);
            hmbApplyCgtWorkStartNotice(container, state);
            const retry = pending.retryButton = container.ownerDocument.createElement("button");
            retry.type = "button";
            retry.className = "transport-status";
            retry.setAttribute("data-asset-connection-retry", "");
            retry.textContent = english ? "Connection check failed · Retry" : "연결 확인 실패 · 다시 연결";
            retry.addEventListener("click", event => {
              event.preventDefault();
              event.stopPropagation();
              if (owned()) begin();
            });
            container.appendChild(retry);
          };
          const applyConfirmed = (confirmed, snapshot) => {
            const candidate = parseValue(pending.props.value);
            const view = parseValue(snapshot?.canonical_view);
            const verified = [view, candidate].find(value => value?.schema === "hmb-image-asset-library-state"
              && hmbImageAssetWidgetLease(value) === confirmed && imageAssetAuthorityMatches(container,value,snapshot));
            if (verified && hmbAcceptImageAssetWidgetLease(container, verified, confirmed)) {
              const verifiedProps = {...pending.props,value:JSON.stringify(verified)};
              clearLeaseTransition(); applyProps(verifiedProps, true);
            } else if (confirmed === container.__hmbImageAssetWidgetLease
                && imageAssetAuthorityMatches(container,state,snapshot)) {
              clearLeaseTransition(); remount(state); hmbSetImageAssetBusy(container, false);
            } else fail();
          };
          pending.confirm = () => {
            if (!owned() || pending.failed) return;
            // A host lock blocks authority requests. Pause the deadline and
            // retire any in-flight read without lifting the editing guard.
            if (pending.props.disabled) {
              if (!pending.paused) {
                pending.paused = true;
                pending.attempt += 1;
                pending.querying = false;
                clearTimeout(pending.deadline);
                clearTimeout(pending.retryTimer);
              }
              return;
            }
            if (pending.paused) {
              pending.paused = false;
              begin();
              return;
            }
            const currentBridge = imageAssetBridgeForNode(container, runtime);
            const confirmed = currentBridge?.authoritySnapshot;
            if (currentBridge?.widget_runtime_lease === pending.lease
                && imageAssetAuthorityMatches(container, parseValue(pending.props.value), confirmed)) {
              applyConfirmed(pending.lease, confirmed);
              return;
            }
            if (pending.querying) return;
            const attempt = pending.attempt;
            const readAuthority = container.ownerDocument?.defaultView?.__hmbReadImageAssetAuthority0130;
            const bridge = currentBridge
              || imageAssetBridgeForNode(container,imageAssetThumbnailRuntimeId(state));
            const canReadDirectly = typeof readAuthority === "function" && owner && nodeName
              && (!workflowId || typeof activeWorkflow === "function");
            if (!canReadDirectly && typeof bridge?.queryWidgetLease !== "function") return;
            pending.querying = true;
            const requestId = `widget-authority-recovery-${newImageAssetUuid()}`;
            const read = canReadDirectly
              ? Promise.resolve().then(() => {
                if (!owned() || pending.attempt !== attempt || pending.props.disabled) {
                  throw new Error("Image library connection changed.");
                }
                return readAuthority(nodeName, {
                  schema:"hmb-image-asset-thumbnail-bridge",version:1,operation:"widget_authority",phase:"request",
                  runtime_instance_id:runtime,request_id:requestId,include_view:true,
                }, 4000, workflowId);
              }).then(snapshot => {
                if (snapshot?.schema !== "hmb-image-asset-thumbnail-bridge" || snapshot.version !== 1
                    || snapshot.operation !== "widget_authority" || snapshot.phase !== "result"
                    || snapshot.request_id !== requestId || snapshot.request_runtime_instance_id !== runtime
                    || clean(snapshot.canonical_node_name) !== nodeName || snapshot.authority_error) throw new Error("Unconfirmed ImageAsset authority");
                return [snapshot.widget_runtime_lease,snapshot];
              })
              : Promise.resolve(bridge.queryWidgetLease()).then(lease => [
                lease, imageAssetBridgeForNode(container,runtime)?.authoritySnapshot
                  || imageAssetBridgeForNode(container,imageAssetThumbnailRuntimeId(state))?.authoritySnapshot,
              ]);
            read.then(([lease,snapshot]) => {
              if (owned() && !pending.failed && pending.attempt === attempt) applyConfirmed(lease,snapshot);
            }).catch(() => {
              if (!owned() || pending.failed || pending.attempt !== attempt) return;
              if (pending.retried) return;
              pending.retried = true;
              pending.retryTimer = setTimeout(() => {
                pending.querying = false;
                pending.confirm();
              }, 120);
            });
          };
          const begin = () => {
            pending.retryButton?.remove();
            pending.failed = false;
            pending.querying = false;
            pending.retried = false;
            pending.attempt += 1;
            hmbSetImageAssetBusy(container, true, english ? "Checking connection…" : "연결 확인 중…");
            pending.deadline = setTimeout(fail, 10000);
            pending.confirm();
          };
          container.__hmbImageAssetLeaseWake = pending.confirm;
          begin();
          return;
        }
      }
      if (leaseTransition) return;
    }
    const commandEcho = imageAssetCompactEditEcho(container, nextProps?.value, rawIncoming);
    if (commandEcho) {
      if (commandEcho.current) props = hmbUpdateImageAssetPropsReference(props, nextProps);
      return;
    }
    const incomingState = normalizeState(hmbImageAssetLocalPageProjection(rawIncoming,state,container));
    const staleHeldAuthority = hmbImageAssetHeldAuthorityIsNewer(container, incomingState);
    if (hmbImageAssetWidgetLease(incomingState) === hmbImageAssetWidgetLease(state)
        && incomingState.shot_routing.channel_uuid === state.shot_routing.channel_uuid) {
      applyImagePickerReadStatus(container, state, rawIncoming);
      incomingState.picker_read_busy = state.picker_read_busy;
      incomingState.picker_read_revision = state.picker_read_revision;
      if (Array.isArray(rawIncoming.shot_edit_locks)) applyImageShotStatus(container, state, incomingState);
      // A newer page may have been built before a later lock transition.
      incomingState.shot_status_revision = state.shot_status_revision;
      incomingState.shot_edit_locks = state.shot_edit_locks;
      incomingState.verified_shots = state.verified_shots;
    }
    if (container.__hmbFolderMemory && rawIncoming?.schema === "hmb-image-asset-library-state"
      && hmbImageAssetWidgetLease(incomingState) === hmbImageAssetWidgetLease(state)) {
      // A matching folder receipt is independent of optimistic shot edit revisions.
      const receiptOnly = hmbImageAssetRevisionDisposition(container, incomingState) === "stale";
      if (container.__hmbFolderCards) container.__hmbFolderCards.receive(incomingState, receiptOnly);
      else {
        const acknowledged = syncProjectFolderProfiles(container, incomingState, receiptOnly);
        if (acknowledged && !acknowledged.result.ok && acknowledged.result.message) {
          hmbShowImageAssetTransportError(container, acknowledged.result.message, incomingState);
        }
      }
    }
    delete incomingState.site_settings_request;
    const incomingRefreshScope = hmbImageAssetRefreshScope(incomingState);
    const settledRefresh = container.__hmbImageAssetSettledRefresh;
    if (settledRefresh?.scope === incomingRefreshScope && incomingState.scan_busy
        && incomingState.refresh_revision <= settledRefresh.revision
        && incomingState.scan_request_id === settledRefresh.requestId) return;
    // A delayed generation cannot go back to its initial busy phase.
    if (state.scan_delayed && incomingState.scan_busy && !incomingState.scan_delayed
        && state.scan_request_id && state.scan_request_id === incomingState.scan_request_id
        && hmbImageAssetRefreshScope(state) === incomingRefreshScope) return;
    incomingState.image_bash_workspace_request = {};
    incomingState.image_bash_workspace_edit = {};
    let draft = container.__hmbImageAssetRegistrationDraft;
    const receipt = incomingState.asset_registration_result;
    if (draft?.source_kind === "project" && imageAssetBrowseKey(state) === imageAssetBrowseKey(incomingState)
        && hmbImageAssetRevisionDisposition(container, incomingState) !== "stale"
        && incomingState.site_settings?.revision !== state.site_settings?.revision
        && Array.isArray(incomingState.site_settings?.links)) {
      const site = imageFolderSite(draft.relative_path);
      if (site !== "hq" && !incomingState.site_settings.links.some(link => link.id === site)) {
        clearTimeout(draft.save_timer);
        delete container.__hmbImageAssetRegistrationDraft;
        delete container.__hmbImageAssetRegistrationReturnFocus;
        hmbTakeDeferredImageAssetProps(container);
        draft = null;
      }
    }
    if (draft?.request_id && receipt?.request_id === draft.request_id
        && draft.project_key === imageAssetBrowseKey(incomingState)
        && hmbImageAssetRevisionDisposition(container, incomingState) !== "stale") {
      clearTimeout(draft.save_timer);
      if (receipt.ok) {
        delete container.__hmbImageAssetRegistrationDraft;
        delete container.__hmbImageAssetRegistrationReturnFocus;
        hmbTakeDeferredImageAssetProps(container);
      } else {
        delete draft.request_id;
        delete draft.saving;
        const status = container.querySelector("[data-registration-status]");
        draft.save_message = imageAssetErrorText(incomingState, receipt.message || incomingState.error);
        if (status) status.textContent = draft.save_message;
        const submit = container.querySelector("[data-registration-submit]");
        if (submit) submit.disabled = !registrationDraftIsComplete(draft);
      }
    }
    const workspaceHold = container.__hmbImageAssetWorkspaceAuthorityUnknown;
    if (rawIncoming?.schema === "hmb-image-asset-library-state" && !rawIncoming.image_bash_workspace_edit?.operation_id
      && !rawIncoming.image_bash_workspace_request?.request_id && imageAssetWorkspaceHoldOwned(container, workspaceHold)
      && hmbImageAssetRevisionDisposition(container, incomingState) !== "stale"
      && hmbImageAssetWidgetLease(incomingState) === workspaceHold.lease
      && imageAssetThumbnailRuntimeId(incomingState) === workspaceHold.runtime
      && hmbNormalizeImageAssetRevision(incomingState.ui_edit_revision) >= workspaceHold.ui
      && imageAssetScopeKey(hmbNormalizeImageBashWorkspace(incomingState.image_bash_workspace)) === workspaceHold.workspace) {
      delete container.__hmbImageAssetWorkspaceAuthorityUnknown;
    }
    if (!forceAuthority && rawIncoming?.schema === "hmb-image-asset-library-state"
        && hmbImageAssetRevisionDisposition(container,incomingState) !== "stale") {
      const incomingKey = imageAssetScopeKey(hmbImageAssetAuthorityScope(incomingState));
      if (incomingKey !== imageAssetScopeKey(hmbImageAssetAuthorityScope(state))) {
        container.__hmbImageAssetCanonicalGeneration = (Number(container.__hmbImageAssetCanonicalGeneration) || 0) + 1;
        // During registration the authoritative view may arrive before the
        // edited form is repainted. Compare the read to that accepted view.
        const wait = container.__hmbImageAssetAuthorityWait;
        if (wait) wait.latestCanonicalKey = incomingKey;
      }
    }
    if(!forceAuthority && rawIncoming?.schema==="hmb-image-asset-library-state" && hmbImageAssetWidgetLease(incomingState) && hmbImageAssetRevisionDisposition(container,incomingState)==="stale"){
      imageAssetRecheckAuthorityInBackground(container,container.__hmbImageAssetLatestState||state,error=>hmbShowImageAssetTransportError(container,error,state));
    }
    const queuedOwnerAction = container.__hmbImageAssetPendingSlowAction;
    if (
      queuedOwnerAction
      && queuedOwnerAction.token === container.__hmbImageAssetSlowActionToken
      && queuedOwnerAction.mountToken === container.__hmbImageAssetMountToken
    ) {
      // Revision clocks belong to an owner. Only an explicit replacement while
      // a project action awaits its first paint can reset these watermarks;
      // ordinary lower-revision echoes keep the existing stale-state policy.
      const rawRouting = parseValue(nextProps?.value)?.shot_routing;
      const incomingRuntime = imageAssetThumbnailRuntimeId(incomingState);
      const incomingChannel = clean(incomingState.shot_routing?.channel_uuid);
      const runtimeChanged = queuedOwnerAction.runtimeId && incomingRuntime
        && clean(rawRouting?.publisher_instance_uuid) === incomingRuntime
        && incomingRuntime !== queuedOwnerAction.runtimeId;
      const channelChanged = queuedOwnerAction.channelUuid && incomingChannel
        && clean(rawRouting?.channel_uuid) === incomingChannel
        && incomingChannel !== queuedOwnerAction.channelUuid;
      if (runtimeChanged || channelChanged) {
        delete container.__hmbImageAssetPendingSlowAction;
        delete container.__hmbImageAssetSlowActionToken;
        hmbSetImageAssetBusy(container, false);
        hmbForgetImageAssetStateEcho(container);
        delete container.__hmbImageAssetCurrentScanRevision;
        delete container.__hmbImageAssetCurrentUiEditRevision;
        delete container.__hmbImageAssetLatestLocalUiEditRevision;
        delete container.__hmbImageAssetCanonicalSerialization;
      }
    }
    if (hmbImageAssetRevisionDisposition(container, incomingState) !== "stale") {
      container.__hmbImageAssetAcceptedEditCatalogIdentity = imageAssetEditCatalogIdentity(incomingState);
    }
    hmbRememberImageAssetPresentation(incomingState);
    hmbAdoptImageAssetPresentation(incomingState);
    if (!staleHeldAuthority && imageAssetThumbnailOnlyTransition(
      state,
      incomingState,
      container.__hmbImageAssetThumbnailPendingRequestId,
    )) {
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      hmbInvalidateImageAssetPublication(container);
      const merged = hmbMergeImageAssetThumbnailResponse(
        state,
        incomingState,
        container.__hmbImageAssetThumbnailPendingRequestId,
      );
      const completed = hmbImageAssetThumbnailResultIds(merged);
      state = merged;
      container.__hmbImageAssetLatestState = state;
      hmbRebuildImageAssetIndexes(container, state);
      hmbAcceptImageAssetThumbnailResult(container, state);
      hmbPatchImageAssetThumbnailMedia(container, state, completed);
      hmbScheduleImageAssetThumbnailRequest(container, state, props, {
        includeWindow: !container.__hmbImageAssetCompact,
      });
      return;
    }
    container.__hmbImageAssetIncomingState = incomingState;
    const consumedStateEcho = hmbConsumeImageAssetStateEcho(container, nextProps);
    const incomingSerialized = container.__hmbImageAssetIncomingSerialized;
    delete container.__hmbImageAssetIncomingSerialized;
    if (consumedStateEcho) {
      // A delayed local echo is older than both the visible state and the
      // callback set delivered with its newer sibling.  Ignore it wholesale;
      // otherwise the next user action can publish through an obsolete host
      // callback even though the card DOM correctly stayed on the newer state.
      if (container.__hmbImageAssetLastConsumedEchoWasStale) {
        const incomingThumbnailState = incomingState;
        const localThumbnailState = container.__hmbImageAssetLatestState || state;
        const priorThumbnailRevision = localThumbnailState.thumbnail_revision;
        const merged = hmbMergeImageAssetThumbnailResponse(
          localThumbnailState,
          incomingThumbnailState,
          container.__hmbImageAssetThumbnailPendingRequestId,
        );
        if (merged.thumbnail_revision > priorThumbnailRevision) {
          state = merged;
          container.__hmbImageAssetLatestState = state;
          hmbRebuildImageAssetIndexes(container, state);
          hmbAcceptImageAssetThumbnailResult(container, state);
          hmbPatchImageAssetThumbnailMedia(
            container,
            state,
            hmbImageAssetThumbnailResultIds(state),
          );
          hmbScheduleImageAssetThumbnailRequest(container, state, props, {
            includeWindow: !container.__hmbImageAssetCompact,
          });
        }
        return;
      }
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      return;
    }
    const pendingSlowAction = container.__hmbImageAssetPendingSlowAction;
    if (
      pendingSlowAction
      && pendingSlowAction.token === container.__hmbImageAssetSlowActionToken
      && pendingSlowAction.mountToken === container.__hmbImageAssetMountToken
    ) {
      const sameCatalog = imageAssetProjectPathKey(incomingState.catalog_root)
        === imageAssetProjectPathKey(pendingSlowAction.catalogRoot);
      const sameProject = imageAssetProjectPathKey(incomingState.project_root)
        === imageAssetProjectPathKey(pendingSlowAction.projectRoot);
      const sameOwner = imageAssetThumbnailRuntimeId(incomingState) === pendingSlowAction.runtimeId
        && clean(incomingState.shot_routing?.channel_uuid) === pendingSlowAction.channelUuid;
      const targetKey = imageAssetProjectPathKey(pendingSlowAction.targetProjectRoot);
      const targetPresent = !targetKey || incomingState.projects.some((project) => (
        imageAssetProjectPathKey(project.path) === targetKey
      ));
      const advancedClock = hmbNormalizeImageAssetRevision(incomingState.scan_revision)
        > pendingSlowAction.scanRevision
        || hmbNormalizeImageAssetRevision(incomingState[IMAGE_ASSET_UI_EDIT_REVISION_KEY])
          > pendingSlowAction.uiEditRevision;
      if (
        sameOwner && sameCatalog && sameProject
        && (targetPresent || (!incomingState.projects.length && !advancedClock))
      ) {
        // Keep the selected DOM and loading feedback for this bounded paint
        // interval. Metadata stays authoritative and becomes the command's
        // base; an old non-busy echo cannot cancel the deferred user action.
        props = hmbUpdateImageAssetPropsReference(props, nextProps);
        hmbInvalidateImageAssetPublication(container);
        state = !targetPresent && !incomingState.projects.length && !advancedClock
          ? normalizeState({ ...incomingState, projects: pendingSlowAction.projects })
          : incomingState;
        container.__hmbImageAssetLatestState = state;
        hmbRememberImageAssetRevisionState(container, state, false);
        hmbAcceptImageAssetThumbnailResult(container, state);
        return;
      }
      // A different authoritative context or removal of the selected target
      // wins over an unpublished action. Its scheduled callback is now inert.
      delete container.__hmbImageAssetPendingSlowAction;
      delete container.__hmbImageAssetSlowActionToken;
      hmbSetImageAssetBusy(container, false);
    }
    if (container.__hmbImageAssetSelectionCommitPending) {
      // Preserve the latest authoritative snapshot and merge only the local
      // selection delta into it when the optimistic click is published.
      props = hmbUpdateImageAssetPropsReference(props, nextProps);
      const hasBasePropValue = Object.prototype.hasOwnProperty.call(
        container,
        "__hmbImageAssetSelectionBasePropValue",
      );
      if (
        hasBasePropValue
        && nextProps?.value === container.__hmbImageAssetSelectionBasePropValue
      ) {
        // The exact pre-click prop is already represented by the retained
        // authority stamp. It cannot supersede the newer local selection.
        return;
      }
      hmbInvalidateImageAssetPublication(container);
      const nextState = incomingState;
      hmbAcceptImageAssetThumbnailResult(container, nextState);
      container.__hmbImageAssetPendingAuthoritativeProps = {
        state: nextState,
      };
      return;
    }
    props = hmbUpdateImageAssetPropsReference(props, nextProps);
    hmbInvalidateImageAssetPublication(container);
    const nextState = incomingState;
    hmbAcceptImageAssetThumbnailResult(container, nextState);
    let warningsOnly = false;
    // These revisions are enumerable fields in every normalized snapshot.
    // A changed revision makes the complete JSON different already.
    if (state.scan_revision === nextState.scan_revision
      && state[IMAGE_ASSET_UI_EDIT_REVISION_KEY] === nextState[IMAGE_ASSET_UI_EDIT_REVISION_KEY]) {
      const currentValue = hmbCachedImageAssetSerialization(container, state) || JSON.stringify(state);
      // A pending search draft already owns the displayed text. Compare the
      // view remount would paint while leaving the host snapshot unchanged.
      const draft = container.__hmbImageAssetSearchDraft;
      const compareSearchDraft = typeof draft === "string" && state.search === draft && nextState.search !== draft
        && !forceAuthority && !container.__hmbImageAssetRegistrationDraft && !container.__hmbImageAssetRefreshWait
        && !container.__hmbImageAssetSelectedProjectToShow
        && !container.__hmbImageAssetBusy && !container.__hmbImageAssetSlowActionToken && !imageAssetScanLoading(nextState);
      const incomingView = compareSearchDraft ? { ...nextState, search: draft } : nextState;
      const nextValue = incomingView === nextState && typeof incomingSerialized === "string"
        ? incomingSerialized : JSON.stringify(incomingView);
      if (currentValue === nextValue) return;
      // Equal revisions alone do not prove that the catalog is identical.
      // Compare the full normalized snapshots around the warning field.
      warningsOnly = !forceAuthority && !container.__hmbImageAssetCompact
        && !container.__hmbImageAssetRefreshWait && !container.__hmbImageAssetBusy
        && !state.scan_busy && !nextState.scan_busy && incomingView === nextState
        && hmbImageAssetOnlyWarningsChanged(currentValue, state.warnings, nextValue, nextState.warnings);
    }
    if (hmbDeferImageAssetPropsDuringRegistration(container, props)) return;
    const refreshWait = container.__hmbImageAssetRefreshWait;
    if (refreshWait && refreshWait.scope !== incomingRefreshScope) {
      hmbClearImageAssetRefreshWait(container);
    } else if (refreshWait && nextState.refresh_revision === refreshWait.revision && nextState.scan_request_id
        && nextState.scan_request_id !== refreshWait.previousRequestId
        && (!refreshWait.requestId || refreshWait.requestId === nextState.scan_request_id)) {
      refreshWait.requestId = nextState.scan_request_id;
      if (refreshWait.overdue && nextState.scan_busy) nextState.scan_delayed = true;
      if (refreshWait.overdue) hmbClearImageAssetTransportError(container);
      if (nextState.scan_delayed || !nextState.scan_busy) hmbClearImageAssetRefreshWait(container);
    }
    if (!nextState.scan_busy && nextState.scan_request_id && (refreshWait?.requestId === nextState.scan_request_id
        || (state.scan_delayed && state.scan_request_id === nextState.scan_request_id))) {
      container.__hmbImageAssetSettledRefresh = {
        scope: incomingRefreshScope, revision: nextState.refresh_revision, requestId: nextState.scan_request_id,
      };
    }
    // The incoming view has already been normalized and checked against the
    // current owner and revision. Avoid walking every asset a second time.
    if (warningsOnly && hmbPatchImageAssetWarnings(container, nextState.warnings)) {
      state.warnings = nextState.warnings;
      delete container.__hmbImageAssetCanonicalSerialization;
    } else {
      remount(nextState, true);
    }
    if (imageAssetScanLoading(nextState)) {
      container.__hmbImageAssetBusy = true;
    } else if (container.__hmbImageAssetRefreshWait && !container.__hmbImageAssetRefreshWait.overdue) {
      hmbSetImageAssetBusy(container, true, imageAssetText(nextState, "busy_loading"));
    } else {
      delete container.__hmbImageAssetSlowActionToken;
      hmbSetImageAssetBusy(container, false);
    }
  };
  container.__hmbImageAssetApplyProps = applyProps;
  container.__hmbImageAssetAdoptAuthority = snapshot => {
    const scope=snapshot?.canonical_scope,lease=container.__hmbImageAssetWidgetLease;
    const node=container.closest?.(".react-flow__node"),name=clean(node?.getAttribute?.("data-id")||props?.nodeName);
    if(!scope || scope.widget_runtime_lease!==lease || clean(snapshot.canonical_node_name)!==name)return false;
    const raw=container.__hmbImageAssetAuthorityCandidate,parsed=parseValue(raw);
    if(parsed?.schema!=="hmb-image-asset-library-state" || imageAssetScopeKey(hmbImageAssetAuthorityScope(parsed))!==imageAssetScopeKey(scope))return false;
    if(imageAssetScopeKey(hmbImageAssetAuthorityScope(state))===imageAssetScopeKey(scope))return true;
    // The form intentionally defers host updates while the user edits it.
    // Keep that same form and publish from the verified view when Save resumes.
    if (container.__hmbImageAssetRegistrationDraft && hmbImageAssetRevisionDisposition(container, parsed) !== "stale") {
      hmbDeferImageAssetPropsDuringRegistration(container, {...props, value:raw});
      return true;
    }
    const pending=container.__hmbImageAssetPendingSlowAction,token=container.__hmbImageAssetSlowActionToken,waiting=container.__hmbImageAssetProjectAuthorityPending;
    hmbResetImageAssetRuntimeState(container,parsed);
    if(waiting){container.__hmbImageAssetPendingSlowAction=pending;container.__hmbImageAssetSlowActionToken=token;}
    applyProps({...props,value:raw},true);return true;
  };

  const cleanup = () => {
    initialRootLayout?.disconnect();
    initialRootLayout = null;
    hmbClearImageAssetRefreshWait(container);
    retireShotPreviews(container, null);
    delete container.__hmbImageAssetShotPreviews;
    delete container.__hmbImageAssetSettledRefresh;
    clearTimeout(container.__hmbImageAssetRegistrationDraft?.save_timer);
    container.__hmbImageAssetBashEditQueue?.dispose();delete container.__hmbImageAssetBashEditQueue;delete container.__hmbImageAssetBashQueueExecute;
    hmbCancelImageAssetAuthorityWait(container);
    delete container.__hmbImageAssetProjectAuthorityPending;
    delete container.__hmbImageAssetNativeNodeName;
    delete container.__hmbImageAssetAuthorityCandidate;delete container.__hmbImageAssetAdoptAuthority;
    for(const pending of container.__hmbImageAssetPendingPublications?.values?.()||[])clearTimeout(pending.timer);
    delete container.__hmbImageAssetSemanticGeneration;delete container.__hmbImageAssetPendingPublications;delete container.__hmbImageAssetCanonicalGeneration;
    delete container.__hmbImageAssetWorkspaceAuthorityUnknown;
    leaseDisposed = true; clearLeaseTransition();
    container.__hmbFolderCards?.close();
    container.__hmbHierarchyDispose?.();
    container.__hmbHierarchyDialog?.close?.();
    container.__hmbHierarchyDialog?.remove?.();
    delete container.__hmbHierarchyDialog;
    catalogPages.cleanup();
    cleanupImportHandles();
    hmbCancelImageAssetCompactGeometrySettle(container);
    if (container.__hmbImageAssetExpandedGeometry) {
      hmbSetImageAssetCompactShellGeometry(container, false);
    }
    hmbSetImageAssetNativeResizeLocked(container, false);
    hmbDetachImageAssetRegistryContainer(container);
    hmbUnregisterImageAssetThumbnailConsumer(container);
    hmbInvalidateImageAssetPublication(container);
    // Library removal must be publication-free. A normal structural remount
    // still flushes visible optimistic feedback, but teardown cancels its
    // pending frame/timer so deleting and immediately reloading the Library
    // cannot start an onChange against a disposed widget.
    hmbCancelImageAssetSelectionCommit(container);
    hmbForgetImageAssetStateEcho(container);
    hmbCancelImageAssetThumbnailRequest(container);
    // Invalidate an explicit project action that was queued for the next paint.
    // Its bounded RAF/task may still run, but the token guard makes it inert.
    delete container.__hmbImageAssetPendingSlowAction;
    delete container.__hmbImageAssetSlowActionToken;
    delete container.__hmbImageAssetSelectedProjectToShow;
    clearListeners();
    container.__hmbImageAssetRefreshReviewCleanup?.();
    delete container.__hmbImageAssetRefreshReviewCleanup;
    if (container.__hmbImageAssetCleanup === cleanup) {
      delete container.__hmbImageAssetCleanup;
    }
    if (container.__hmbImageAssetApplyProps === applyProps) {
      delete container.__hmbImageAssetApplyProps;
    }
    delete container.__hmbImageAssetDragSession;
    delete container.__hmbSuppressImageAssetCardClick;
    delete container.__hmbImageAssetRegistrationDraft;
    delete container.__hmbImageAssetRegistrationReturnFocus;
    delete container.__hmbImageAssetDeferredProps;
    delete container.__hmbImageAssetDeferredAuthorityClock;
    delete container.__hmbImageAssetSelectionCommitPending;
    delete container.__hmbImageAssetSelectionCommitRunning;
    delete container.__hmbImageAssetSelectionCommitJob;
    delete container.__hmbImageAssetSelectionBase;
    delete container.__hmbImageAssetSelectionBaseAuthority;
    delete container.__hmbImageAssetSelectionBasePropValue;
    delete container.__hmbImageAssetSelectionBaseCurrentScanRevision;
    delete container.__hmbImageAssetSelectionBaseCurrentUiEditRevision;
    delete container.__hmbImageAssetSelectionBaseLatestLocalUiEditRevision;
    delete container.__hmbImageAssetPendingAuthoritativeProps;
    delete container.__hmbImageAssetCurrentScanRevision;
    delete container.__hmbImageAssetCurrentUiEditRevision;
    delete container.__hmbImageAssetLatestLocalUiEditRevision;
    delete container.__hmbImageAssetLastConsumedEchoWasStale;
    delete container.__hmbImageAssetCanonicalSerialization;
    delete container.__hmbImageAssetThumbnailScheduleToken;
    if (container.__hmbImageAssetSearchTimer != null && typeof clearTimeout === "function") {
      clearTimeout(container.__hmbImageAssetSearchTimer);
    }
    delete container.__hmbImageAssetSearchTimer;
    delete container.__hmbImageAssetCardByLibraryId;
    delete container.__hmbImageAssetByLibraryId;
    delete container.__hmbImageAssetBySourceUid;
    delete container.__hmbImageAssetIndexedState;
    delete container.__hmbImageAssetIndexedAssets;
    delete container.__hmbImageAssetSelectedCardByLibraryId;
    delete container.__hmbImageAssetCompactCardsByLibraryId;
    delete container.__hmbImageAssetBashCardsByLibraryId;
    delete container.__hmbImageAssetThumbnailConsumer;
    delete container.__hmbImageAssetRenderLimit;
    delete container.__hmbImageAssetRenderOffset;
    delete container.__hmbImageAssetExpandedFragment;
    delete container.__hmbImageAssetExpandedElement;
    delete container.__hmbImageAssetCompact;
    delete container.__hmbImageAssetCompactUiMemory;
    delete container.__hmbImageAssetExpandedDirty;
    delete container.__hmbImageAssetLatestState;
    delete container.__hmbImageAssetRefreshAfterCompactExpand;
    delete container.__hmbImageAssetUpdateNodeInternals;
    delete container.__hmbImageAssetResizeLockRoot;
    delete container.__hmbImageAssetExpandedGeometry;
    delete container.__hmbImageAssetCompactGeometryFrame;
    delete container.__hmbImageAssetCompactGeometryFramesLeft;
    delete container.__hmbImageAssetBusyControls;
    delete container.__hmbImageAssetBusy;
    if (Number(container.__hmbImageAssetMountToken) === mountToken) {
      delete container.__hmbImageAssetMountToken;
    }
    container.removeAttribute?.("data-hmb-node-delete-protected");
    container.__hmbImageAssetNativeHeader?.cleanup();
    container.innerHTML = "";
  };
  container.__hmbImageAssetCleanup = cleanup;
  remount(state, true);
  catalogPages.wake();
  return {
    cleanup: container.__hmbImageAssetCleanupProxy,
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

function hmbNativeStockSafetyImplementation(container, props) {
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "asset", allowControl: target => Boolean(target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions]")) });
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
  return attachHmbPanel(HMBImageAssetLibraryWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

function hmbIsNativeImageAssetMeasurement(container) {
  if (container?.style?.height !== "40px") return false;
  const shell = container.closest?.(".react-flow__node");
  const measurement = container.closest?.(".absolute.left-0.right-0.pointer-events-none");
  const parameter = container.closest?.('[data-parameter-name="HMB_IMAGE_ASSET_STATE"]');
  return Boolean(shell && measurement?.style?.visibility === "hidden"
    && measurement.closest(".react-flow__node") === shell && parameter
    && measurement.contains(parameter));
}

export default function HMBImageAssetLibraryWidget(container, props) {
  if (hmbIsNativeImageAssetMeasurement(container)) {
    // The native container already supplies this row's measurement height.
    // Keep its compact-mode identity while the visible controller remounts.
    container.setAttribute(IMAGE_ASSET_HOST_MEASUREMENT_ATTRIBUTE, "true");
    hmbAttachImageAssetRegistryContainer(container);
    let live = null;
    let disposed = false;
    const releaseMeasurement = () => {
      hmbDetachImageAssetRegistryContainer(container);
      container.removeAttribute(IMAGE_ASSET_HOST_MEASUREMENT_ATTRIBUTE);
    };
    return {
      update(nextProps) {
        if (disposed) return;
        if (live) live.update(nextProps);
        else if (hmbIsNativeImageAssetMeasurement(container)) hmbImageAssetRecordedNodeIdentity(container);
        else {
          const compact = hmbImageAssetCompactRegistryHas(container);
          releaseMeasurement();
          if (compact) hmbRememberImageAssetCompactRegistry(container, true);
          live = hmbNativeStockSafetyContract(container, nextProps, hmbNativeStockSafetyImplementation);
        }
      },
      cleanup() {
        if (disposed) return;
        disposed = true;
        if (live) live.cleanup();
        else releaseMeasurement();
      },
    };
  }
  return hmbNativeStockSafetyContract(container, props, hmbNativeStockSafetyImplementation);
}
