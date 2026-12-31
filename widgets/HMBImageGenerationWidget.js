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

function readImageGenerationUI(props) {
  const value = props?.value;
  if (typeof value === "string") {
    if (!value.startsWith("{")) return null;
    try { return JSON.parse(value); } catch { return null; }
  }
  return value && typeof value === "object" ? value : null;
}

const mountedHeaders = new WeakMap();
const generateParameter = '[data-parameter-name="generate_image"][data-param-node]';
const galleryParameter = '[data-parameter-name="HMB_IMAGE_GENERATION_GALLERY"][data-param-node]';
const imageGenerationNode = ".react-flow__node[data-id]";
const imageGenerationControl = Symbol.for("hmb.image-generation.control");
const imageGenerationCapacityEvent = "hmb-image-generation-capacity";
const imageGenerationAcknowledgementMs = 30_000;

function reserveWidgetHeight(element, height) {
  const size = `${height}px`;
  const overrides = [
    ["height", size], ["min-height", size], ["max-height", size],
    ["flex-grow", "0"], ["flex-shrink", "0"], ["flex-basis", size], ["box-sizing", "border-box"],
  ];
  const original = overrides.map(([property, owned]) => ({property, owned,
    value: element.style.getPropertyValue(property), priority: element.style.getPropertyPriority(property)}));
  return {
    apply() {
      for (const [property, value] of overrides) {
        if (element.style.getPropertyValue(property) !== value || element.style.getPropertyPriority(property) !== "important") {
          element.style.setProperty(property, value, "important");
        }
      }
    },
    restore() {
      for (const {property, owned, value, priority} of original) {
        if (element.style.getPropertyValue(property) !== owned || element.style.getPropertyPriority(property) !== "important") continue;
        if (value) element.style.setProperty(property, value, priority);
        else element.style.removeProperty(property);
      }
    }
  };
}

function hmbNativeStockSafetyImplementation(element, props) {
  if (!element?.ownerDocument) return { update() {}, cleanup() {} };
  const current = mountedHeaders.get(element);
  if (current?.active && current.header.parentNode === element) {
    current.handle.update(props);
    return current.handle;
  }
  current?.handle.cleanup();

  // The editor's widget carrier reserves its own minimum height. Sizing only
  // the painted header leaves that reservation below it (the blank strip).
  // Compact only our carrier; do not resize the node, its parents or controls.
  const carrierHeight = reserveWidgetHeight(element, 64);
  carrierHeight.apply();

  const header = element.ownerDocument.createElement("div");
  header.className = "hmb-image-generation-header";
  header.setAttribute("aria-label", "HMBImageGeneration");
  header.innerHTML = `
    <style>
      .hmb-image-generation-header button:enabled:active{outline:2px solid #82cfff;outline-offset:-3px}
      .hmb-image-generation-header{
        position:relative;box-sizing:border-box;width:100%;min-width:0;
        height:64px;min-height:64px;max-height:64px;overflow:hidden;
        border:1px solid rgba(244,114,182,.5);border-radius:11px;
        background:radial-gradient(circle at 8% -45%,rgba(244,114,182,.25),transparent 54%),linear-gradient(90deg,rgba(244,114,182,.2),rgba(14,23,38,.96) 46%,#060912);
        color:#e6edf7;box-shadow:inset 0 1px 0 rgba(255,255,255,.04),0 8px 24px rgba(0,0,0,.24),0 0 18px rgba(244,114,182,.18);
        font-family:"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;
        user-select:none;pointer-events:none;
      }
      [data-hmb-image-reference-port] .react-flow__handle.target{border-color:#58aaff!important}
      [data-hmb-image-reference-port] .react-flow__handle.target svg circle{stroke:#58aaff!important}
      [data-hmb-image-reference-port] .react-flow__handle.target svg circle:not([fill=transparent]):not([fill=none]){fill:#58aaff!important}
      .hmb-image-generation-header__row{
        box-sizing:border-box;height:100%;min-width:0;display:flex;
        align-items:center;gap:11px;padding:8px 13px;
      }
      .hmb-image-generation-header__badge{
        box-sizing:border-box;flex:0 0 35px;width:35px;height:35px;
        display:grid;place-items:center;border:1px solid rgba(244,114,182,.52);
        border-radius:8px;background:linear-gradient(145deg,rgba(244,114,182,.14),rgba(5,9,16,.86));
        color:#F472B6;box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 0 12px rgba(244,114,182,.19);
        font-size:9px;font-weight:950;letter-spacing:.06em;
      }
      .hmb-image-generation-header__title{
        box-sizing:border-box;flex:1 1 auto;min-width:0;overflow:hidden;
        text-overflow:ellipsis;white-space:nowrap;color:#e6edf7;font-size:14px;font-weight:850;
      }
      .hmb-image-generation-header__native-identity,.hmb-image-generation-header__native-actions{display:none;min-width:0;pointer-events:auto;--node-header-text:#e6edf7}
      .hmb-image-generation-header[data-hmb-native-header=active]{border:0;border-radius:0;box-shadow:none}
      .hmb-image-generation-header[data-hmb-native-header=active] .hmb-image-generation-header__badge,
      .hmb-image-generation-header[data-hmb-native-header=active] .hmb-image-generation-header__title{display:none}
      .hmb-image-generation-header[data-hmb-native-header=active] .hmb-image-generation-header__native-identity{display:flex;align-items:center;flex:1 1 auto}
      .hmb-image-generation-header[data-hmb-native-header=active] .hmb-image-generation-header__native-actions{display:flex;align-items:center;flex:0 0 auto}
      .hmb-image-generation-header__native-identity>div{min-width:0;max-width:100%}
      /* Let the native name wrapper shrink before it clips the rename control. */
      .hmb-image-generation-header__native-identity span:has(>button[aria-label="Rename node"],>input){min-width:0}
      .hmb-image-generation-header__native-identity button[aria-label="Rename node"]{flex:none}
      .hmb-image-generation-header__actions{display:flex;flex:none;align-items:center;gap:.25rem}
      .hmb-image-generation-header:has([data-image-billing]:not([hidden])){container:hmb-image-billing / inline-size}
      .hmb-image-generation-header [data-image-billing]{display:grid;grid-template-columns:minmax(0,1.08fr) minmax(0,1fr) 24px;gap:4px;align-items:center;pointer-events:auto;flex:0 1 265px;min-width:0;color-scheme:dark}
      .hmb-image-generation-header [data-image-billing]:has(output:not([hidden])){flex-basis:202px}
      .hmb-image-generation-header [data-image-billing][hidden],.hmb-image-generation-header [data-image-billing] [hidden]{display:none}
      .hmb-image-generation-header [data-image-billing] :is(select,output){box-sizing:border-box;width:100%;min-width:0;padding:4px 5px;background:#5a3d65;border:1px solid #8b6395;border-radius:7px;color:#f1e9f5;font:500 12px/1.35 system-ui;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
      .hmb-image-generation-header [data-image-billing] select:not(:disabled){cursor:pointer}
      .hmb-image-generation-header [data-image-billing] option{background:#151b2c;color:#edf1f9}
      .hmb-image-generation-header [data-image-billing] output{grid-column:1 / 3;text-align:center}
      .hmb-image-generation-header [data-image-billing] button{grid-column:3;display:grid;place-items:center;padding:0;border:1px solid #714e78;border-radius:6px;color:#f1e9f5;background:#34293e;width:24px;height:26px;cursor:pointer}
      .hmb-image-generation-header [data-image-billing] :is(button,select):hover:not(:disabled){background:#6a4b75}
      .hmb-image-generation-header [data-image-billing] :is(button,select):focus-visible{outline:2px solid #f4acd3}
      .hmb-image-generation-header [data-image-billing] :disabled{opacity:.68;cursor:default}
      .hmb-image-generation-header [data-image-billing] small{grid-column:1/-1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#ffcbad;font:11px/1.25 system-ui}
      @container hmb-image-billing (width < 558px){
        .hmb-image-generation-header__row:has([data-image-billing]:not([hidden])){gap:6px;padding-inline:8px}
        .hmb-image-generation-header [data-image-billing]{flex-basis:146px;grid-template-columns:minmax(0,1fr) 24px;gap:2px 4px}
        .hmb-image-generation-header [data-image-billing]:has(output:not([hidden])){flex-basis:171px}
        .hmb-image-generation-header [data-image-billing] :is(select,output){grid-column:1;padding:2px 4px}
        .hmb-image-generation-header [data-image-billing] button{grid-area:1/2/3/3}
        .hmb-image-generation-header [data-image-billing] small{grid-column:1}
        .hmb-image-generation-header [data-image-billing] select:not([hidden])~small{display:none}
      }
      .hmb-image-generation-header [data-hmb-image-generate]{display:grid;place-items:center;flex:none;width:2rem;height:2rem;padding:0;border:1px solid transparent;border-radius:6px;background:transparent;color:#e6edf7;cursor:pointer;pointer-events:auto}
      .hmb-image-generation-header [data-hmb-image-generate][hidden]{display:none}
      .hmb-image-generation-header [data-hmb-image-generate]:hover:not(:disabled){background:#ffffff16}
      .hmb-image-generation-header [data-hmb-image-generate]:active:not(:disabled){transform:translateY(1px);background:#ffffff25}
      .hmb-image-generation-header [data-hmb-image-generate]:focus-visible{outline:2px solid #f472b6;outline-offset:-2px}
      .hmb-image-generation-header [data-hmb-image-generate]:disabled{opacity:.4;cursor:not-allowed}
      .react-flow__node:has(.hmb-image-generation-header [data-hmb-image-generate]:not([hidden])) ${generateParameter}{display:none}
    </style>
    <div class="hmb-image-generation-header__row group">
      <span class="hmb-image-generation-header__badge" aria-hidden="true">IG</span>
      <span class="hmb-image-generation-header__title">HMBImageGeneration</span>
      <div class="hmb-image-generation-header__native-identity" data-hmb-native-identity></div>
      <div class="nodrag nopan nowheel" data-image-billing role="group" aria-label="이미지 정산" hidden>
        <output data-image-billing-linked hidden></output>
        <select data-image-billing-project aria-label="프로젝트" disabled></select>
        <select data-image-billing-episode aria-label="에피소드" disabled></select>
        <button type="button" data-image-billing-refresh title="정산 정보 새로고침" aria-label="정산 정보 새로고침" disabled>
          <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11a8 8 0 1 0-2 6M20 4v7h-7"/></svg>
        </button>
        <small role="status" hidden></small>
      </div>
      <div class="hmb-image-generation-header__actions">
        <div class="hmb-image-generation-header__native-actions nodrag" data-hmb-native-actions></div>
        <button type="button" class="nodrag" data-hmb-image-generate aria-label="이미지 생성" title="이미지 생성" hidden>
          <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="m10 8 6 4-6 4z"/></svg>
        </button>
      </div>
    </div>`;
  element.appendChild(header);

  const generate = header.querySelector("[data-hmb-image-generate]");
  const win = element.ownerDocument.defaultView;
  let node = null;
  const billing = imageBillingControls(header, () => node?.[imageGenerationControl]);
  const nativeGenerate = () => {
    const row = node?.querySelector(generateParameter);
    return row?.closest(".react-flow__node") === node ? row.querySelector("button") : null;
  };
  const awaitingGallery = controller => !controller
    && node?.querySelector(galleryParameter)?.closest(".react-flow__node") === node;
  const observer = win?.MutationObserver;
  const relevantRows = `${generateParameter},${galleryParameter}`;
  function changesGenerationRow(record) {
    if (record.type === "attributes") return Boolean(record.target.closest(generateParameter));
    const parameter = record.target.closest?.("[data-parameter-name]");
    if (parameter) return parameter.matches(generateParameter);
    // Look only at inserted/removed rows. Gallery cards publish capacity through
    // their own event, so repainting thumbnails never needs a node-wide query.
    for (const list of [record.addedNodes, record.removedNodes]) {
      for (const child of list) {
        if (child.nodeType === 1 && (child.matches(relevantRows) || child.querySelector(relevantRows))) return true;
      }
    }
    return false;
  }
  const generationState = observer ? new observer(records => {
    if (records.some(changesGenerationRow)) syncGenerate();
  }) : null;
  function syncGenerate() {
    const next = element.closest(imageGenerationNode);
    if (node !== next) {
      generationState?.disconnect();
      node?.removeEventListener(imageGenerationCapacityEvent, syncGenerate);
      node = next;
      node?.addEventListener(imageGenerationCapacityEvent, syncGenerate);
      if (node) generationState?.observe(node, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"] });
    }
    const original = nativeGenerate();
    const controller = node?.[imageGenerationControl];
    billing(controller);
    const hidden = !original && !controller?.managed;
    if (generate.hidden !== hidden) generate.hidden = hidden;
    const disabled = hidden || Boolean(original?.disabled) || controller?.disabled === true || awaitingGallery(controller);
    if (generate.disabled !== disabled) generate.disabled = disabled;
    const title = controller?.generationNotice || "이미지 생성";
    if (generate.title !== title) generate.title = title;
  }
  generate.addEventListener("click", event => {
    event.stopPropagation();
    const original = nativeGenerate();
    const controller = node?.[imageGenerationControl];
    if (original?.disabled || controller?.disabled || awaitingGallery(controller)) return;
    if (controller?.managed) controller.start();
    else original?.click();
  });
  // The gallery can mount before the header. Publish the finished controls
  // on the first ready event, including the current billing and run state.
  syncGenerate();
  const nativeHeader = hmbInstallNativeHeaderBridge(element, "HMBImageGeneration", ".hmb-image-generation-header");
  const state = { active: true, header, handle: null };
  const handle = {
    update() {
      if (!state.active) return;
      carrierHeight.apply();
      nativeHeader.refresh();
      syncGenerate();
    },
    cleanup() {
      if (!state.active) return;
      state.active = false;
      generationState?.disconnect();
      node?.removeEventListener(imageGenerationCapacityEvent, syncGenerate);
      node = null;
      nativeHeader.cleanup();
      if (header.parentNode === element) header.remove();
      if (mountedHeaders.get(element) === state) {
        mountedHeaders.delete(element);
        carrierHeight.restore();
      }
    },
  };
  state.handle = handle;
  mountedHeaders.set(element, state);
  return handle;
}

const mountedGalleries = new WeakMap();
const measuredCarriers = new WeakMap();

function isMeasurementCarrier(container) {
  const column = container?.closest?.(".absolute.left-0.right-0.pointer-events-none");
  if (column?.style?.visibility !== "hidden") return false;
  const node = container.closest(imageGenerationNode);
  return Boolean(node && column.closest(imageGenerationNode) === node);
}

// The editor renders a second, hidden copy of every row to measure it.
// It needs only the fixed dimensions. A second gallery would own the live
// toolbar, issue another billing read and detach the controls on cleanup.
function measureImageGeneration(container, gallery) {
  const size = reserveWidgetHeight(container, gallery ? 200 : 64);
  size.apply();
  let live;
  const handle = {
    update(next) {
      if (measuredCarriers.get(container) !== handle) return;
      if (live) return live.update(next);
      if (isMeasurementCarrier(container)) return size.apply();
      // Some hosts reuse the measured element for a visible row.
      size.restore();
      live = hmbNativeStockSafetyContract(container, next, gallery ? mountImageGenerationGallery : hmbNativeStockSafetyImplementation);
    },
    cleanup() {
      if (measuredCarriers.get(container) !== handle) return;
      measuredCarriers.delete(container);
      if (live) live.cleanup();
      else size.restore();
    },
  };
  measuredCarriers.set(container, handle);
  return handle;
}

const imageJobLabels = {generating: "생성 중…", failed: "생성 실패", interrupted: "생성 중단"};

function imageBillingControls(header, current) {
  const root = header.querySelector("[data-image-billing]");
  const project = root.querySelector("[data-image-billing-project]");
  const episode = root.querySelector("[data-image-billing-episode]");
  const linked = root.querySelector("output");
  const refresh = root.querySelector("button");
  const status = root.querySelector("small");
  let previous = "";
  function options(select, rows, value) {
    const key = JSON.stringify(rows);
    if (select._billingOptions !== key) {
      select.replaceChildren(...rows.map(([id, label]) => {
        const item = header.ownerDocument.createElement("option");
        item.value = id;
        item.textContent = label;
        return item;
      }));
      select._billingOptions = key;
    }
    select.value = value;
  }
  root.addEventListener("keydown", event => event.stopPropagation());
  project.addEventListener("change", () => current()?.setBilling(project.value, ""));
  episode.addEventListener("change", () => current()?.setBilling(project.value, episode.value));
  refresh.addEventListener("click", () => current()?.refreshBilling());
  return controller => {
    const data = controller?.billing;
    const key = data ? JSON.stringify([data, controller.billingBusy, controller.billingNotice]) : "";
    if (previous === key) return;
    previous = key;
    root.hidden = !data;
    if (!data) {
      project.disabled = episode.disabled = refresh.disabled = true;
      return;
    }
    const auto = data.mode === "auto";
    const projects = Array.isArray(data.projects) ? data.projects : [];
    const selected = projects.find(row => row.project_id === data.project_id);
    const projectName = data.project_name || selected?.name || data.project_id;
    const notice = controller.billingNotice;
    linked.hidden = !auto;
    project.hidden = episode.hidden = auto;
    refresh.disabled = controller.billingBusy;
    status.hidden = !notice || !auto && !data.message && !controller.billingBusy && !controller.billingFailed;
    status.textContent = notice && data.ready !== true && !/[가-힣]/.test(notice)
      ? "정산할 프로젝트와 에피소드를 확인하세요." : notice;
    root.title = notice || (auto ? "이미지 어셋과 연동된 정산 대상" : "이미지 정산 대상");
    if (auto) {
      project.disabled = episode.disabled = true;
      linked.textContent = [projectName, data.episode].filter(Boolean).join(" · ") || "정산 정보 확인";
      linked.title = "이미지 어셋 연동 · " + linked.textContent;
      return;
    }
    const choices = projects.map(row => [row.project_id, row.name || row.project_id]);
    if (!selected && data.project_id && data.project_locked) choices.push([data.project_id, projectName]);
    const episodes = Array.isArray(selected?.episodes) ? selected.episodes : [];
    options(project, [["", "프로젝트 선택"], ...choices], data.project_id || "");
    options(episode, [["", "에피소드 선택"], ...episodes.map(code => [code, code])], data.episode || "");
    project.disabled = controller.billingBusy || data.loading === true || data.project_locked === true || !choices.length;
    episode.disabled = controller.billingBusy || data.loading === true || !episodes.length;
  };
}

function galleryImageURL(value) {
  if (typeof value !== "string" || !value) return "";
  try {
    const url = new URL(value);
    if (["http:", "https:"].includes(url.protocol) && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
        && !url.username && !url.password) return url.href;
  } catch { /* Legacy or missing file paths cannot be loaded by the browser. */ }
  return "";
}

function hmbBindImageGalleryDrag(element, send, canDrag) {
  const mime = "application/x-hmb-generated-image";
  const win = element.ownerDocument.defaultView;
  let active = null;

  function end() {
    if (!active) return;
    active.canvas.removeEventListener("dragover", onDragOver, true);
    active.canvas.removeEventListener("drop", onDrop, true);
    active = null;
  }

  function begin(event, id, image) {
    end();
    const canvas = element.closest(".react-flow");
    const tile = event.currentTarget;
    if (!canvas || !event.dataTransfer || !canDrag(id, tile) || event.target?.closest?.(".hmb-image-generation-gallery__tile-button")) {
      event.preventDefault();
      return false;
    }
    event.dataTransfer.setData(mime, id);
    event.dataTransfer.effectAllowed = "copy";
    event.stopPropagation();
    win.__hmbImageDragPreview?.(event, image);
    active = {canvas, id, image, tile};
    canvas.addEventListener("dragover", onDragOver, true);
    canvas.addEventListener("drop", onDrop, true);
    return true;
  }

  function validate() {
    if (active && (!canDrag(active.id, active.tile) || element.closest(".react-flow") !== active.canvas)) end();
    return Boolean(active);
  }

  function dropPane(event) {
    if (!validate()) return null;
    const target = event.target;
    const pane = target?.closest?.(".react-flow__pane");
    if (pane?.closest(".react-flow") !== active.canvas || target.closest(".react-flow__node,[data-hmb-color-lut-widget]")) return null;
    if (!Array.from(event.dataTransfer?.types || []).includes(mime)) return null;
    return pane;
  }

  function canvasDrop(event) {
    const viewport = dropPane(event)?.querySelector(".react-flow__viewport");
    if (!viewport) return null;
    const transform = win.getComputedStyle(viewport).transform;
    const matrix = new win.DOMMatrixReadOnly(transform === "none" ? undefined : transform);
    if (!matrix.is2D || matrix.b || matrix.c || matrix.a <= 0 || matrix.d <= 0) return null;
    const bounds = viewport.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / matrix.a;
    const y = (event.clientY - bounds.top) / matrix.d;
    return Number.isFinite(x) && Number.isFinite(y) ? {x, y} : null;
  }

  function onDragOver(event) {
    if (!dropPane(event)) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "copy";
  }

  function onDrop(event) {
    const position = canvasDrop(event);
    if (!position || event.dataTransfer.getData(mime) !== active.id) return;
    event.preventDefault();
    event.stopPropagation();
    const {canvas, id: imageId, image} = active;
    end();
    send({schema: "hmb-image-gallery-action-v1", action: "load", image_id: imageId, ...position}, canvas, image);
  }

  return {begin, end, validate, cleanup: end};
}

function mountImageGenerationGallery(element, props) {
  if (!element?.ownerDocument) return { update() {}, cleanup() {} };
  const current = mountedGalleries.get(element);
  if (current?.gallery.parentNode === element) {
    current.handle.update(props);
    return current.handle;
  }
  current?.handle.cleanup();

  const doc = element.ownerDocument;
  const carrierHeight = reserveWidgetHeight(element, 200);
  const gallery = doc.createElement("section");
  gallery.className = "hmb-image-generation-gallery nodrag";
  gallery.setAttribute("aria-label", "생성 이미지 모아보기");
  gallery.innerHTML = `
    <style>
      .hmb-image-generation-gallery button:enabled:active{outline:2px solid #82cfff;outline-offset:-3px}
      .hmb-image-generation-gallery{
        box-sizing:border-box;width:100%;height:100%;min-width:0;min-height:0;padding:10px;
        display:grid;grid-template-rows:auto minmax(0,1fr);gap:8px;color:#e6edf7;
        border:1px solid #754363;border-radius:9px;background:linear-gradient(150deg,#1d1727,#0c1220 65%);
        font:13px/1.35 "Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,sans-serif;
      }
      .hmb-image-generation-gallery [hidden]{display:none!important}
      .hmb-image-generation-gallery__title{display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700}
      .hmb-image-generation-gallery__count{color:#f9a8d4;font-variant-numeric:tabular-nums;white-space:nowrap}
      .hmb-image-generation-gallery__status{flex:1;text-align:right;color:#ffb4bc;font-size:11px}
      .hmb-image-generation-gallery__rail{display:flex;gap:8px;align-items:stretch;min-width:0;min-height:0;overflow:auto;padding:3px 3px 5px}
      .hmb-image-generation-gallery__empty{margin:0;align-self:center;text-align:center;color:#a8b6cb}
      .hmb-image-generation-gallery__item{
        box-sizing:border-box;flex:0 0 clamp(100px,23%,154px);display:grid;grid-template-rows:minmax(30px,1fr) auto;gap:5px;
        align-content:stretch;min-width:0;min-height:0;padding:5px;border:1px solid #3c4358;border-radius:7px;
        position:relative;background:#0a101d;color:inherit;text-align:left;font:inherit;
      }
      .hmb-image-generation-gallery__item[draggable=true]{cursor:grab}
      .hmb-image-generation-gallery__item[draggable=true]:active{cursor:grabbing}
      .hmb-image-generation-gallery__item:hover{border-color:#f9a8d4}
      .hmb-image-generation-gallery button:focus-visible{outline:2px solid #f9a8d4;outline-offset:1px}
      .hmb-image-generation-gallery__item[data-selected=true]{border-color:#58aaff;box-shadow:0 0 0 2px #58aaff}
      .hmb-image-generation-gallery__job{
        box-sizing:border-box;flex:0 0 clamp(100px,23%,154px);display:grid;align-content:center;justify-items:center;
        gap:8px;min-width:0;padding:8px;border:1px solid #4c435d;border-radius:7px;background:#131624;
        color:#f0c8db;text-align:center;font-size:11px;overflow:hidden;
      }
      .hmb-image-generation-gallery__job[data-state=failed],.hmb-image-generation-gallery__job[data-state=interrupted]{color:#ffb4bc}
      .hmb-image-generation-gallery__job[data-state=generating]::before{
        content:"";width:18px;height:18px;border:2px solid #f9a8d44d;border-top-color:currentColor;
        border-radius:50%;animation:hmb-image-gallery-spin .8s linear infinite;
      }
      .hmb-image-generation-gallery__job-details{display:-webkit-box;overflow:hidden;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow-wrap:anywhere;color:#b5c3d9}
      @keyframes hmb-image-gallery-spin{to{transform:rotate(360deg)}}
      @media(prefers-reduced-motion:reduce){.hmb-image-generation-gallery__job[data-state=generating]::before{animation:none}}
      .hmb-image-generation-gallery__tile-button,.hmb-image-generation-gallery__nav{
        z-index:1;box-sizing:border-box;display:grid;place-items:center;padding:0;flex:none;
        border:1px solid #53637f;border-radius:5px;background:#0c1629e8;color:#e6edf7;cursor:pointer;
      }
      .hmb-image-generation-gallery__select{
        position:absolute;top:7px;right:36px;min-width:38px;height:23px;padding:0 5px;
        font:inherit;font-size:11px;font-weight:700;line-height:1;white-space:nowrap;
      }
      .hmb-image-generation-gallery__nav svg{display:block;pointer-events:none}
      .hmb-image-generation-gallery__tile-button:hover:not(:disabled),.hmb-image-generation-gallery__nav:hover:not(:disabled){background:#243653}
      .hmb-image-generation-gallery__select[aria-pressed=true]{color:#071c35;border-color:#58aaff;background:#58aaff}
      .hmb-image-generation-gallery__select[aria-pressed=true]:hover:not(:disabled){background:#8bc5ff}
      .hmb-image-generation-gallery__remove{
        z-index:2;display:grid;place-items:center;width:23px;height:23px;padding:0;flex:none;
        border:1px solid #e86a79;border-radius:5px;background:#4a1523;color:#ffb1bb;cursor:pointer;
        font:700 16px/1 system-ui,sans-serif;
      }
      .hmb-image-generation-gallery__remove:hover:not(:disabled){background:#86293d;color:#fff}
      .hmb-image-generation-gallery__item>.hmb-image-generation-gallery__remove{position:absolute;top:7px;right:7px}
      .hmb-image-generation-gallery button:disabled{opacity:.45;cursor:default}
      .hmb-image-generation-gallery__media{
        position:relative;display:grid;place-items:center;min-height:0;border:0;padding:0;
        background:#050911;border-radius:4px;overflow:hidden;cursor:zoom-in;
      }
      .hmb-image-generation-gallery__media img{position:absolute;inset:0;display:block;width:100%;height:100%;object-fit:contain}
      .hmb-image-generation-gallery__name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px}
      .hmb-image-generation-gallery__missing{padding:4px;color:#b1bfd2;text-align:center;font-size:11px}
      .hmb-image-generation-gallery__viewer{
        position:fixed;inset:0;margin:auto;box-sizing:border-box;width:min(1100px,calc(100vw - 32px));
        max-width:none;max-height:calc(100dvh - 32px);overflow:auto;padding:13px;color:#e6edf7;
        background:#101827;border:1px solid #9c6087;border-radius:12px;box-shadow:0 16px 54px #000c;
      }
      .hmb-image-generation-gallery__viewer::backdrop{background:#02050cd9}
      .hmb-image-generation-gallery__viewer-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:9px}
      .hmb-image-generation-gallery__viewer-name{overflow-wrap:anywhere}
      .hmb-image-generation-gallery__viewer-status{margin-inline-start:auto;color:#ffb4bc;font-size:12px}
      .hmb-image-generation-gallery__viewer-body{position:relative;display:grid;min-height:56px;align-items:center}
      .hmb-image-generation-gallery__viewer-body>img{display:block;width:100%;max-height:calc(100dvh - 188px);object-fit:contain}
      .hmb-image-generation-gallery__close{flex:none;border:1px solid #566580;background:#1d263a;color:inherit;border-radius:6px;padding:4px 10px;cursor:pointer;font:inherit}
      .hmb-image-generation-gallery__viewer-remove{border-color:#e86a79;background:#4a1523;color:#ffb1bb}
      .hmb-image-generation-gallery__viewer-remove:hover:not(:disabled){background:#86293d;color:#fff}
      .hmb-image-generation-gallery__nav{position:absolute;top:50%;width:34px;height:38px;transform:translateY(-50%);border-radius:7px}
      .hmb-image-generation-gallery__prev{left:8px}
      .hmb-image-generation-gallery__next{right:8px}
      .hmb-image-generation-gallery__viewer-strip{display:flex;gap:7px;margin-top:10px;padding:4px;overflow-x:auto;scrollbar-width:thin}
      .hmb-image-generation-gallery__viewer-card{display:grid;justify-items:center;align-content:start;gap:4px;flex:0 0 76px;min-width:0}
      .hmb-image-generation-gallery__viewer-card>.hmb-image-generation-gallery__remove{width:15px;height:15px;font-size:12px}
      .hmb-image-generation-gallery__viewer-thumb{
        display:grid;place-items:center;width:100%;height:50px;min-width:0;padding:1px;
        border:1px solid #53637f;border-radius:5px;background:#050911;cursor:pointer;
      }
      .hmb-image-generation-gallery__viewer-thumb[aria-current=true]{border-color:#58aaff;box-shadow:0 0 0 2px #58aaff}
      .hmb-image-generation-gallery__viewer-thumb img{width:100%;height:100%;min-height:0;object-fit:contain}
      .react-flow__node:has(.hmb-image-generation-gallery) .react-flow__handle.source[data-handleid="IMAGE_OUT"]{border-color:#58aaff!important}
      .react-flow__node:has(.hmb-image-generation-gallery) .react-flow__handle.source[data-handleid="IMAGE_OUT"] svg circle{stroke:#58aaff!important}
      .react-flow__node:has(.hmb-image-generation-gallery) .react-flow__handle.source[data-handleid="IMAGE_OUT"] svg circle:not([fill=transparent]):not([fill=none]){fill:#58aaff!important}
    </style>
    <div class="hmb-image-generation-gallery__title"><span>생성 이미지</span><span class="hmb-image-generation-gallery__status" role="status"></span><span class="hmb-image-generation-gallery__count"></span></div>
    <p class="hmb-image-generation-gallery__empty"></p>
    <div class="hmb-image-generation-gallery__rail" data-hmb-scroll-viewport data-hmb-wheel-key="image-generation-gallery" hidden></div>
    <dialog class="hmb-image-generation-gallery__viewer nodrag" aria-label="생성 이미지 미리보기">
      <div class="hmb-image-generation-gallery__viewer-top">
        <strong class="hmb-image-generation-gallery__viewer-name"></strong>
        <span class="hmb-image-generation-gallery__viewer-status" role="status"></span>
        <form method="dialog"><button type="submit" class="hmb-image-generation-gallery__close" autofocus>닫기</button></form>
      </div>
      <div class="hmb-image-generation-gallery__viewer-body">
        <button type="button" class="hmb-image-generation-gallery__nav hmb-image-generation-gallery__prev" aria-label="이전 이미지" title="이전 이미지">
          <svg viewBox="0 0 16 16" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="m10 3-5 5 5 5"/></svg>
        </button>
        <img alt="" decoding="async" hidden>
        <p class="hmb-image-generation-gallery__missing" hidden>이미지를 불러올 수 없습니다.</p>
        <button type="button" class="hmb-image-generation-gallery__nav hmb-image-generation-gallery__next" aria-label="다음 이미지" title="다음 이미지">
          <svg viewBox="0 0 16 16" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="m6 3 5 5-5 5"/></svg>
        </button>
      </div>
      <div class="hmb-image-generation-gallery__viewer-strip" role="group" aria-label="미리보기 이미지 목록"></div>
    </dialog>`;
  element.appendChild(gallery);

  const count = gallery.querySelector(".hmb-image-generation-gallery__count");
  const status = gallery.querySelector(".hmb-image-generation-gallery__status");
  const empty = gallery.querySelector(".hmb-image-generation-gallery__empty");
  const rail = gallery.querySelector(".hmb-image-generation-gallery__rail");
  const viewer = gallery.querySelector("dialog");
  const viewerName = viewer.querySelector("strong");
  const viewerStatus = viewer.querySelector(".hmb-image-generation-gallery__viewer-status");
  let viewerImage = viewer.querySelector("img");
  const viewerMissing = viewer.querySelector(".hmb-image-generation-gallery__missing");
  const viewerPrevious = viewer.querySelector(".hmb-image-generation-gallery__prev");
  const viewerNext = viewer.querySelector(".hmb-image-generation-gallery__next");
  const viewerStrip = viewer.querySelector(".hmb-image-generation-gallery__viewer-strip");
  const tiles = new Map();
  const jobCards = new Map();
  const viewerThumbs = new Map();
  let orderedImageIds = [];
  let active = true;
  let selectedImageId = "";
  let selectionExplicit = false;
  let previewedImageId = "";
  let lastValue;
  let currentProps = props;
  let staleReadOnly = false;
  let latestAction = 0;
  let snapshot;
  let runtimeId = "";
  const retiredRuntimes = new Set();
  const localJobs = new Map();
  let jobStream = "", jobSequence = 0;
  let ownerNode = null;
  let lastCapacity = "";
  const win = doc.defaultView;
  let billingPending = null;
  let billingLoadTimer = null;
  let billingFailed = "";
  let billingChecked = false;

  const generation = {
    get billing() { return snapshot?.billing; },
    get billingFailed() { return Boolean(billingFailed); },
    get billingBusy() {
      return Boolean(billingPending || (this.billing?.loading && !billingFailed) || staleReadOnly || currentProps?.disabled || currentProps?.locked
        || typeof currentProps?.onChange !== "function");
    },
    get billingNotice() {
      const data = this.billing;
      if (!data) return "";
      if (billingFailed) return billingFailed;
      if (billingPending || data.loading) return "정산 정보를 확인하고 있습니다.";
      if (data.ready === true && data.project_id && data.episode && runtimeId) return "";
      return data.message || "정산할 프로젝트와 에피소드를 선택하세요.";
    },
    setBilling(project_id, episode) {
      if (this.billing?.mode !== "manual" || !runtimeId
          || this.billing.project_locked && project_id !== this.billing.project_id) return;
      requestBilling("billing", {project_id, episode});
    },
    refreshBilling() { requestBilling("billing_refresh"); },
    get managed() {
      // A positive legacy limit identifies a gallery command channel only.
      return snapshot?.generation_managed === true || Number.isInteger(snapshot?.generation_limit) && snapshot.generation_limit > 0;
    },
    get generationNotice() {
      return snapshot?.recovery_invalid ? "저장된 이미지 작업 복구 정보를 확인하세요." : this.billingNotice;
    },
    get disabled() {
      return staleReadOnly || !snapshot || Boolean(this.generationNotice) || this.managed && (currentProps?.disabled === true
        || currentProps?.locked === true || typeof currentProps?.onChange !== "function");
    },
    start: startGeneration,
  };

  function notifyCapacity(node) {
    node?.dispatchEvent(new win.Event(imageGenerationCapacityEvent));
  }

  function detachGeneration() {
    if (ownerNode?.[imageGenerationControl] === generation) {
      delete ownerNode[imageGenerationControl];
      notifyCapacity(ownerNode);
    }
    ownerNode = null;
    lastCapacity = "";
  }

  function syncGeneration() {
    const node = element.closest(imageGenerationNode);
    if (node !== ownerNode) {
      detachGeneration();
      ownerNode = node;
      if (node) node[imageGenerationControl] = generation;
    }
    const capacity = JSON.stringify([generation.managed, generation.disabled, generation.generationNotice,
      generation.billing, generation.billingBusy, generation.billingNotice]);
    if (capacity !== lastCapacity) {
      lastCapacity = capacity;
      notifyCapacity(ownerNode);
    }
  }

  function billingIdentity() {
    return generation.billing ? {gallery_runtime_id: runtimeId, billing_revision: generation.billing.revision} : {};
  }

  function clearBillingPending() {
    if (billingPending) win.clearTimeout(billingPending.timer);
    billingPending = null;
  }

  // The engine can acknowledge a request with loading=true before the CGT
  // read finishes. Keep a separate watchdog for a lost completion update.
  function watchBillingLoad() {
    win.clearTimeout(billingLoadTimer);
    billingLoadTimer = null;
    if (!snapshot?.billing?.loading || billingPending) return;
    billingLoadTimer = win.setTimeout(() => {
      if (!active || !snapshot?.billing?.loading || billingPending) return;
      billingFailed = "정산 조회가 지연됐습니다. 새로고침하세요.";
      syncGeneration();
    }, imageGenerationAcknowledgementMs);
  }

  function requestBilling(action, fields = {}) {
    if (!active || !generation.billing || generation.billingBusy) return;
    win.clearTimeout(billingLoadTimer);
    const request = {action};
    const fail = () => {
      if (!active || billingPending !== request) return;
      clearBillingPending();
      billingFailed = "정산 정보를 새로고침하세요.";
      syncGeneration();
    };
    billingFailed = "";
    request.timer = win.setTimeout(fail, imageGenerationAcknowledgementMs);
    billingPending = request;
    syncGeneration();
    try {
      const result = sendGalleryCommand({schema: "hmb-image-gallery-action-v1", action, ...billingIdentity(), ...fields});
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }

  function checkBilling() {
    const data = generation.billing;
    if (!active || !data || billingChecked || generation.billingBusy) return;
    billingChecked = true;
    if (!runtimeId || (data.mode === "manual" ? !data.projects?.length : !data.ready)) {
      generation.refreshBilling();
    }
  }

  function clearLocalJob(id) {
    win.clearTimeout(localJobs.get(id)?.timer);
    localJobs.delete(id);
  }

  function reconcileSettledJobs(receipts) {
    if (!runtimeId || !receipts) return;
    // Jobs are inserted in click order. Walk sorted inclusive spans once,
    // without expanding ranges or assuming every earlier request arrived.
    let previousStream, index;
    for (const id of localJobs.keys()) {
      const stream = id.slice(0, 24);
      const spans = receipts[stream];
      if (!Array.isArray(spans)) continue;
      if (stream !== previousStream) { previousStream = stream; index = 0; }
      const sequence = parseInt(id.slice(24), 16);
      while (index < spans.length) {
        const span = spans[index];
        if (!Array.isArray(span) || !Number.isInteger(span[0]) || !Number.isInteger(span[1])
            || span[0] < 1 || span[1] > 0xffffffff || span[0] > span[1] || span[1] < sequence) {
          index++;
          continue;
        }
        if (span[0] <= sequence) clearLocalJob(id);
        break;
      }
    }
  }

  function failLocalJob(id, state, message) {
    const job = localJobs.get(id);
    if (!active || job?.state !== "generating") return;
    win.clearTimeout(job.timer);
    localJobs.set(id, {id, state, message});
    const terminal = [...localJobs.values()].filter(entry => entry.state !== "generating");
    for (const entry of terminal.slice(0, -16)) clearLocalJob(entry.id);
    paintLocalJobs();
  }

  function startGeneration() {
    if (!active || !generation.managed || generation.disabled) return;
    // Independent mounts and runtime changes get distinct streams. Consecutive
    // IDs let the host acknowledge arbitrarily long bursts in one small span.
    if (!jobStream || jobSequence === 0xffffffff) {
      jobStream = Array.from(win.crypto.getRandomValues(new Uint8Array(12)), value => value.toString(16).padStart(2, "0")).join("");
      jobSequence = 0;
    }
    const id = jobStream + (++jobSequence).toString(16).padStart(8, "0");
    const timer = win.setTimeout(() => failLocalJob(id, "interrupted", "생성 요청 확인이 지연됐습니다."), imageGenerationAcknowledgementMs);
    localJobs.set(id, {id, state: "generating", timer});
    paintLocalJobs();
    const fail = () => failLocalJob(id, "failed", "이미지 생성 요청을 보내지 못했습니다.");
    try {
      const result = sendGalleryCommand({schema: "hmb-image-gallery-action-v1", action: "generate", job_id: id,
        ...billingIdentity()});
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }

  function sendGalleryCommand(payload) {
    return currentProps.onChange(JSON.stringify(payload));
  }

  const readOnly = () => !active || staleReadOnly || !!currentProps?.disabled || !!currentProps?.locked;
  function sendAction(payload, canvas, image) {
    if (readOnly() || !tiles.has(payload.image_id)) return;
    const action = ++latestAction;
    let dropSelection;
    const fail = () => {
      if (dropSelection) win?.__hmbCancelImageCanvasDrop?.(dropSelection);
      if (!active || action !== latestAction) return;
      const message = payload.action === "load" ? "HMB Image Loader를 만들지 못했습니다."
        : payload.action === "remove" ? "목록에서 이미지를 삭제하지 못했습니다." : "이미지를 선택하지 못했습니다.";
      (viewer.open ? viewerStatus : status).textContent = message;
    };
    status.textContent = "";
    viewerStatus.textContent = "";
    try {
      if (typeof currentProps?.onChange !== "function") return fail();
      if (canvas) dropSelection = win?.__hmbBeginImageCanvasDrop?.(canvas, {x:payload.x, y:payload.y, image});
      const result = sendGalleryCommand({...payload, drop_selection: dropSelection});
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }
  const drag = hmbBindImageGalleryDrag(element, sendAction, (id, tile) =>
    !readOnly() && tile.isConnected && tiles.get(id)?.tile === tile && tile.dataset.available === "true");

  function createRemoveButton(getId, {viewerHeader = false} = {}) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = viewerHeader
      ? "hmb-image-generation-gallery__close hmb-image-generation-gallery__viewer-remove nodrag"
      : "hmb-image-generation-gallery__remove hmb-image-generation-gallery__tile-button nodrag";
    button.textContent = viewerHeader ? "삭제" : "×";
    button.disabled = readOnly();
    button.addEventListener("click", event => {
      event.stopPropagation();
      const id = getId();
      if (gallery.contains(button) && tiles.has(id)) sendAction({schema: "hmb-image-gallery-action-v1", action: "remove", image_id: id});
    });
    return button;
  }

  function labelRemove(button, name) {
    button.setAttribute("aria-label", `${name} 목록에서 삭제`);
    button.title = "목록에서 삭제 (원본 보존)";
  }

  const viewerRemove = createRemoveButton(() => previewedImageId, {viewerHeader: true});
  viewer.querySelector("form").before(viewerRemove);

  function showViewer(entry) {
    if (tiles.get(entry.id)?.tile.dataset.available !== "true") return;
    previewedImageId = entry.id;
    viewerName.textContent = entry.name;
    labelRemove(viewerRemove, entry.name);
    viewerStatus.textContent = "";
    if (viewerImage.getAttribute("src") !== entry.url) {
      // A delayed error from the previous URL must not hide its replacement.
      const next = viewerImage.cloneNode(false);
      next.addEventListener("error", () => {
        if (viewer.open && next === viewerImage) {
          next.hidden = true;
          viewerMissing.hidden = false;
        }
      });
      next.src = entry.url;
      viewerImage.replaceWith(next);
      viewerImage = next;
    }
    viewerImage.alt = entry.name;
    viewerImage.hidden = false;
    viewerMissing.hidden = true;
    if (!viewer.open) viewer.showModal();
    updateViewerNavigation();
    updateViewerStrip();
  }
  const previewOrder = () => orderedImageIds.filter(id => {
    const record = tiles.get(id);
    return record?.url && record.tile.dataset.available === "true";
  });
  function updateViewerNavigation() {
    const focused = doc.activeElement;
    const order = previewOrder();
    const index = order.indexOf(previewedImageId);
    const first = index <= 0, last = index < 0 || index >= order.length - 1;
    if (viewerPrevious.disabled !== first) viewerPrevious.disabled = first;
    if (viewerNext.disabled !== last) viewerNext.disabled = last;
    if ((focused === viewerPrevious || focused === viewerNext) && focused.disabled) {
      viewer.querySelector("form button").focus({preventScroll: true});
    }
  }
  function updateViewerStrip() {
    const order = orderedImageIds;
    const retained = new Set(order);
    for (const [id, record] of viewerThumbs) {
      if (retained.has(id)) continue;
      record.card.remove();
      viewerThumbs.delete(id);
    }
    let cursor = viewerStrip.firstElementChild;
    for (const id of order) {
      const entry = tiles.get(id);
      let thumb = viewerThumbs.get(id);
      if (!thumb) {
        const card = doc.createElement("div");
        card.className = "hmb-image-generation-gallery__viewer-card";
        const button = doc.createElement("button");
        button.type = "button";
        button.className = "hmb-image-generation-gallery__viewer-thumb";
        const image = doc.createElement("img");
        image.alt = "";
        image.loading = "lazy";
        image.decoding = "async";
        image.draggable = false;
        button.appendChild(image);
        button.addEventListener("click", () => {
          if (tiles.has(id) && id !== previewedImageId) showViewer(tiles.get(id));
        });
        const remove = createRemoveButton(() => id);
        card.append(button, remove);
        thumb = {card, button, image, remove};
        viewerThumbs.set(id, thumb);
      }
      const available = entry.tile.dataset.available === "true";
      if (thumb.button.disabled === available) thumb.button.disabled = !available;
      if (thumb.image.hidden === available) thumb.image.hidden = !available;
      if (available && thumb.image.getAttribute("src") !== entry.url) thumb.image.src = entry.url;
      if (thumb.name !== entry.name) {
        thumb.name = entry.name;
        thumb.button.setAttribute("aria-label", entry.name);
        thumb.button.title = entry.name;
        labelRemove(thumb.remove, entry.name);
      }
      const current = String(id === previewedImageId);
      if (thumb.button.getAttribute("aria-current") !== current) thumb.button.setAttribute("aria-current", current);
      if (thumb.card !== cursor) viewerStrip.insertBefore(thumb.card, cursor);
      cursor = thumb.card.nextElementSibling;
    }
    const current = viewerThumbs.get(previewedImageId)?.card;
    if (!current) return;
    const box = current.getBoundingClientRect();
    const strip = viewerStrip.getBoundingClientRect();
    if (box.left - 4 < strip.left) viewerStrip.scrollLeft += box.left - 4 - strip.left;
    else if (box.right + 4 > strip.right) viewerStrip.scrollLeft += box.right + 4 - strip.right;
  }
  function movePreview(direction) {
    const order = previewOrder();
    const index = order.indexOf(previewedImageId);
    const next = index < 0 ? null : tiles.get(order[index + direction]);
    if (next) showViewer(next);
  }
  viewerPrevious.addEventListener("click", () => movePreview(-1));
  viewerNext.addEventListener("click", () => movePreview(1));
  viewer.addEventListener("keydown", event => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    event.stopPropagation();
    movePreview(event.key === "ArrowLeft" ? -1 : 1);
  });
  viewer.addEventListener("close", () => {
    if (viewer.open) return;
    previewedImageId = "";
    viewerImage.removeAttribute("src");
  });

  function createTile(entry) {
    const tile = doc.createElement("div");
    tile.className = "hmb-image-generation-gallery__item nodrag";
    tile.title = entry.name;
    tile.draggable = Boolean(entry.url);
    tile.dataset.available = String(Boolean(entry.url));
    const select = doc.createElement("button");
    select.type = "button";
    select.title = "Image Out으로 보내기";
    select.className = "hmb-image-generation-gallery__tile-button hmb-image-generation-gallery__select";
    select.setAttribute("aria-label", `${entry.name} Image Out으로 선택`);
    select.textContent = "선택";
    select.disabled = !entry.url;
    const media = doc.createElement("button");
    media.type = "button";
    media.className = "hmb-image-generation-gallery__media";
    media.setAttribute("aria-label", `${entry.name} 크게 보기`);
    media.disabled = !entry.url;
    media.draggable = Boolean(entry.url);
    const missing = doc.createElement("span");
    missing.className = "hmb-image-generation-gallery__missing";
    missing.textContent = "이미지 없음";
    missing.hidden = Boolean(entry.url);
    media.appendChild(missing);
    if (entry.url) {
      const image = doc.createElement("img");
      image.alt = "";
      image.draggable = false;
      image.loading = "lazy";
      image.decoding = "async";
      image.addEventListener("error", () => {
        if (!active || tiles.get(entry.id)?.tile !== tile) return;
        image.hidden = true;
        missing.hidden = false;
        tile.dataset.available = "false";
        media.disabled = select.disabled = true;
        media.draggable = tile.draggable = false;
        drag.validate();
        if (viewer.open) syncPreview(orderedImageIds);
      });
      image.src = entry.url;
      media.appendChild(image);
      let dragged = false;
      tile.addEventListener("pointerdown", () => { dragged = false; });
      tile.addEventListener("dragstart", event => { dragged = drag.begin(event, entry.id, image); });
      tile.addEventListener("dragend", drag.end);
      media.addEventListener("click", event => {
        event.stopPropagation();
        if (tiles.get(entry.id)?.tile === tile && (!dragged || event.detail === 0)) showViewer(entry);
      });
      select.addEventListener("click", event => {
        event.stopPropagation();
        if (tiles.get(entry.id)?.tile === tile && !select.disabled && (entry.id !== selectedImageId || !selectionExplicit)) {
          sendAction({schema: "hmb-image-gallery-action-v1", action: "select", image_id: entry.id});
        }
      });
    }
    const name = doc.createElement("span");
    name.className = "hmb-image-generation-gallery__name";
    name.textContent = entry.name;
    const remove = createRemoveButton(() => entry.id);
    labelRemove(remove, entry.name);
    tile.append(media, name, select, remove);
    return {...entry, tile, select, remove, media};
  }

  function paintJobCards() {
    const visible = new Map();
    const jobs = Array.isArray(snapshot?.jobs) ? snapshot.jobs : [];
    for (const job of [...jobs, ...localJobs.values()]) {
      const id = job?.id;
      // Older gallery snapshots used a separate queued state for accepted jobs.
      const wasQueued = job?.state === "queued";
      const state = wasQueued ? "generating" : job?.state;
      if (typeof id !== "string" || !id || visible.has(id) || !Object.hasOwn(imageJobLabels, state)) continue;
      const message = !wasQueued && typeof job.message === "string" && job.message !== imageJobLabels[state] ? job.message : "";
      visible.set(id, {state, message});
    }
    let cursor = rail.firstElementChild;
    let last = null;
    // Keep click order even when the engine acknowledges later requests first.
    const order = generation.managed ? new Set([...jobCards.keys(), ...visible.keys()]) : visible.keys();
    for (const id of order) {
      const job = visible.get(id);
      if (!job) continue;
      const {state, message} = job;
      let record = jobCards.get(id);
      if (!record) {
        const card = doc.createElement("div");
        const label = doc.createElement("strong");
        const details = doc.createElement("span");
        card.className = "hmb-image-generation-gallery__job";
        card.dataset.jobId = id;
        card.setAttribute("role", "status");
        details.className = "hmb-image-generation-gallery__job-details";
        card.append(label, details);
        record = {card, label, details};
        jobCards.set(id, record);
      }
      if (record.card.dataset.state !== state) record.card.dataset.state = state;
      if (record.label.textContent !== imageJobLabels[state]) record.label.textContent = imageJobLabels[state];
      const shown = state !== "generating" && message && !/[가-힣]/.test(message)
        ? "다시 생성하기 전에 기존 작업 상태를 확인하세요." : message;
      if (record.details.textContent !== shown) record.details.textContent = shown;
      if (record.details.hidden !== !message) record.details.hidden = !message;
      if (record.card.title !== message) record.card.title = message;
      if (record.card !== cursor) rail.insertBefore(record.card, cursor);
      cursor = record.card.nextElementSibling;
      last = record.card;
    }
    for (const [id, record] of jobCards) {
      if (visible.has(id)) continue;
      record.card.remove();
      jobCards.delete(id);
    }
    return last ? last.nextElementSibling : rail.firstElementChild;
  }

  function updateEmpty() {
    const noItems = tiles.size + jobCards.size === 0;
    if (rail.hidden !== noItems) rail.hidden = noItems;
    if (empty.hidden === noItems) empty.hidden = !noItems;
    const message = snapshot?.busy ? "첫 이미지를 생성 중…" : "아직 생성한 이미지가 없습니다.";
    if (empty.textContent !== message) empty.textContent = message;
  }

  function paintLocalJobs() {
    paintJobCards();
    updateEmpty();
    syncGeneration();
  }

  let previousReadOnly;
  function syncEditability(imagesChanged = false) {
    drag.validate();
    const disabled = readOnly();
    if (!imagesChanged && previousReadOnly === disabled) return;
    previousReadOnly = disabled;
    viewerRemove.disabled = disabled;
    for (const {tile, select, remove, media} of tiles.values()) {
      const available = tile.dataset.available === "true" && !disabled;
      tile.draggable = media.draggable = available;
      select.disabled = !available;
      remove.disabled = disabled;
    }
    for (const thumb of viewerThumbs.values()) thumb.remove.disabled = disabled;
  }
  function syncPreview(previousOrder) {
    const current = tiles.get(previewedImageId);
    if (current?.tile.dataset.available === "true") {
      if (viewerImage.getAttribute("src") !== current.url || viewerName.textContent !== current.name) showViewer(current);
      else { updateViewerNavigation(); updateViewerStrip(); }
      return;
    }
    const index = previousOrder.indexOf(previewedImageId);
    const order = new Set(previewOrder());
    const next = [...previousOrder.slice(index + 1), ...previousOrder.slice(0, index).reverse()]
      .find(id => order.has(id)) ?? order.values().next().value;
    if (!next) { viewer.close(); return; }
    showViewer(tiles.get(next));
    if (!viewerRemove.disabled) viewerRemove.focus();
  }
  function update(nextProps) {
    if (!active) return;
    carrierHeight.apply();
    const sameValue = nextProps?.value === lastValue;
    const data = sameValue ? null : readImageGenerationUI(nextProps);
    if (data?.kind !== "gallery" || !Array.isArray(data.images)) {
      // A pending command echo cannot release a lock from the host.
      if (staleReadOnly && !sameValue) return;
      staleReadOnly = false;
      currentProps = nextProps;
      syncEditability();
      syncGeneration();
      if (!billingChecked && generation.billing) win.queueMicrotask(checkBilling);
      return;
    }
    const nextRuntime = typeof data.gallery_runtime_id === "string" ? data.gallery_runtime_id : "";
    if (runtimeId && !nextRuntime) return;
    if (nextRuntime && retiredRuntimes.has(nextRuntime)) return;
    if (nextRuntime && nextRuntime === runtimeId && data.gallery_revision < snapshot?.gallery_revision) {
      // Host permissions are independent of the gallery revision. Only tighten
      // them here, retaining the accepted snapshot, billing and callbacks.
      if (!staleReadOnly && (nextProps.locked === true || nextProps.disabled === true)) {
        staleReadOnly = true;
        syncEditability();
        syncGeneration();
      }
      return;
    }
    staleReadOnly = false;
    const runtimeChanged = nextRuntime !== runtimeId;
    let imagesChanged = runtimeChanged;
    if (nextRuntime && nextRuntime !== runtimeId) {
      drag.end();
      latestAction++;
      if (runtimeId) {
        retiredRuntimes.add(runtimeId);
        for (const id of localJobs.keys()) clearLocalJob(id);
        billingChecked = false;
      }
      runtimeId = nextRuntime;
      jobStream = "";
    }
    const previous = snapshot?.billing;
    const billingChanged = previous && data.billing && (previous.mode !== data.billing.mode
      || Boolean(previous.project_locked) !== Boolean(data.billing.project_locked)
      || data.billing.project_locked && previous.project_id !== data.billing.project_id);
    if (billingChanged) billingChecked = false;
    // An unrelated gallery update (for example a previous image finishing)
    // must not re-enable Generate against a still-unconfirmed selection.
    const loadChanged = Boolean(data.billing?.loading) !== Boolean(previous?.loading);
    const billingUpdated = billingChanged || loadChanged || data.billing?.revision !== previous?.revision
        || nextRuntime !== snapshot?.gallery_runtime_id
        || (billingPending?.action === "billing_refresh" && !data.billing?.loading
          && data.gallery_revision > snapshot?.gallery_revision
          && (data.billing?.mode === "auto"
            || JSON.stringify(data.billing?.projects) !== JSON.stringify(previous?.projects)));
    if (billingUpdated) {
      clearBillingPending();
      billingFailed = "";
    }
    currentProps = nextProps;
    lastValue = nextProps.value;
    snapshot = data;
    if (billingUpdated) watchBillingLoad();
    for (const job of Array.isArray(data.jobs) ? data.jobs : []) clearLocalJob(job?.id);
    for (const id of Array.isArray(data.completed_job_ids) ? data.completed_job_ids : []) clearLocalJob(id);
    reconcileSettledJobs(data.settled_job_ranges);
    selectedImageId = typeof data.selected_image_id === "string" ? data.selected_image_id : "";
    selectionExplicit = data.selection_explicit === true;
    const oldPreviewOrder = orderedImageIds;
    const retained = new Set();
    let cursor = paintJobCards();
    for (const image of data.images) {
      if (typeof image?.id !== "string" || !image.id || retained.has(image.id)) continue;
      const entry = {id: image.id, url: galleryImageURL(image.url), name: String(image.name || "생성 이미지")};
      if (orderedImageIds[retained.size] !== entry.id) imagesChanged = true;
      retained.add(entry.id);
      let record = tiles.get(entry.id);
      if (runtimeChanged || !record || record.url !== entry.url || record.name !== entry.name) {
        imagesChanged = true;
        const fresh = createTile(entry);
        if (record) {
          if (record.tile === cursor) cursor = fresh.tile;
          record.tile.replaceWith(fresh.tile);
        }
        record = fresh;
        tiles.set(entry.id, record);
      }
      if (record.tile !== cursor) rail.insertBefore(record.tile, cursor);
      const selected = String(entry.id === selectedImageId);
      if (record.tile.dataset.selected !== selected) record.tile.dataset.selected = selected;
      if (record.select.getAttribute("aria-pressed") !== selected) record.select.setAttribute("aria-pressed", selected);
      cursor = record.tile.nextElementSibling;
    }
    for (const [id, record] of tiles) {
      if (retained.has(id)) continue;
      record.tile.remove();
      tiles.delete(id);
    }
    // Job, billing and output selection updates must not scroll the open
    // viewer back to its active thumbnail. Image errors sync it separately.
    if (orderedImageIds.length !== retained.size) imagesChanged = true;
    if (imagesChanged) orderedImageIds = [...retained];
    if (viewer.open && imagesChanged) syncPreview(oldPreviewOrder);
    syncEditability(imagesChanged);
    updateEmpty();
    syncGeneration();
    if (!billingChecked && generation.billing) win.queueMicrotask(checkBilling);
    const total = `${retained.size}장`;
    if (count.textContent !== total) count.textContent = total;
  }
  const handle = {
    update,
    cleanup() {
      if (!active) return;
      active = false;
      detachGeneration();
      clearBillingPending();
      win.clearTimeout(billingLoadTimer);
      for (const id of localJobs.keys()) clearLocalJob(id);
      drag.cleanup();
      if (viewer.open) viewer.close();
      gallery.remove();
      if (mountedGalleries.get(element)?.handle === handle) {
        mountedGalleries.delete(element);
        carrierHeight.restore();
      }
    },
  };
  mountedGalleries.set(element, {gallery, handle});
  update(props);
  return handle;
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
  return attachHmbPanel(HMBImageGenerationWidget, container, options);
}
// HMB_NATIVE_STOCK_SAFETY_V1_END

export default function HMBImageGenerationWidget(container, props) {
  // A canvas remount can see an optimistic action before the engine returns
  // its gallery snapshot. Preserve the slot role without replaying the action.
  const measured = measuredCarriers.get(container);
  if (measured) { measured.update(props); return measured; }
  const gallery = (props && Object.hasOwn(props, "parameterName") && props.parameterName === "HMB_IMAGE_GENERATION_GALLERY")
    || readImageGenerationUI(props)?.kind === "gallery";
  if (isMeasurementCarrier(container)) return measureImageGeneration(container, gallery);
  return hmbNativeStockSafetyContract(container, props, gallery ? mountImageGenerationGallery : hmbNativeStockSafetyImplementation);
}
