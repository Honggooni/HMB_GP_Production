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
  const roots = new Map();
  let active = false, disposed = false;
  const noDrag = (element, value) => { if (Boolean(element?.classList?.contains?.("nodrag")) === value) return; if (value) element?.classList?.add?.("nodrag"); else element?.classList?.remove?.("nodrag"); };
  const refresh = () => {
    if (disposed) return;
    const root = container.querySelector?.(selector);
    if (root) {
      if (!roots.has(root)) roots.set(root, Boolean(root.classList?.contains?.("nodrag")));
      const status = active ? "active" : "fallback";
      if (root.getAttribute?.("data-hmb-native-header") !== status) root.setAttribute?.("data-hmb-native-header", status);
      noDrag(root, active ? false : roots.get(root));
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
    for (const [root, old] of roots) { root.removeAttribute?.("data-hmb-native-header"); noDrag(root, old); }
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
      .hmb-image-generation-header__actions{display:flex;flex:none;align-items:center;gap:.25rem}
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
      <div class="hmb-image-generation-header__actions">
        <div class="hmb-image-generation-header__native-actions nodrag" data-hmb-native-actions></div>
        <button type="button" class="nodrag" data-hmb-image-generate aria-label="이미지 생성" title="이미지 생성" hidden>
          <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="m10 8 6 4-6 4z"/></svg>
        </button>
      </div>
    </div>`;
  element.appendChild(header);

  const nativeHeader = hmbInstallNativeHeaderBridge(element, "HMBImageGeneration", ".hmb-image-generation-header");
  const generate = header.querySelector("[data-hmb-image-generate]");
  const win = element.ownerDocument.defaultView;
  let node = null;
  const nativeGenerate = () => {
    const row = node?.querySelector(generateParameter);
    return row?.closest(".react-flow__node") === node ? row.querySelector("button") : null;
  };
  const awaitingGallery = controller => !controller
    && node?.querySelector(galleryParameter)?.closest(".react-flow__node") === node;
  const observer = win?.MutationObserver;
  const generationState = observer ? new observer(() => syncGenerate()) : null;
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
    if (generate.hidden !== !original) generate.hidden = !original;
    const disabled = !original || original.disabled || controller?.disabled === true || awaitingGallery(controller);
    if (generate.disabled !== disabled) generate.disabled = disabled;
    const title = controller?.full ? `동시 생성은 최대 ${controller.limit}개입니다.` : "이미지 생성";
    if (generate.title !== title) generate.title = title;
  }
  generate.addEventListener("click", event => {
    event.stopPropagation();
    const original = nativeGenerate();
    if (!original || original.disabled) return;
    const controller = node?.[imageGenerationControl];
    if (controller?.disabled || awaitingGallery(controller)) return;
    if (controller?.managed) controller.start();
    else original.click();
  });
  syncGenerate();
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
const imageJobLabels = {generating: "생성 중…", failed: "생성 실패", interrupted: "생성 중단"};

function galleryImageURL(value) {
  if (typeof value !== "string" || !value) return "";
  try {
    const url = new URL(value);
    if (["http:", "https:"].includes(url.protocol) && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
        && !url.username && !url.password) return url.href;
  } catch { /* Legacy or missing file paths cannot be loaded by the browser. */ }
  return "";
}

function hmbBindImageGalleryDrag(element, send) {
  const mime = "application/x-hmb-generated-image";
  const win = element.ownerDocument.defaultView;
  let active = null;

  function end() {
    if (!active) return;
    active.canvas.removeEventListener("dragover", onDragOver, true);
    active.canvas.removeEventListener("drop", onDrop, true);
    active = null;
  }

  function begin(event, id) {
    end();
    const canvas = element.closest(".react-flow");
    if (!canvas || !event.dataTransfer || event.target?.closest?.(".hmb-image-generation-gallery__tile-button")) {
      event.preventDefault();
      return false;
    }
    event.dataTransfer.setData(mime, id);
    event.dataTransfer.effectAllowed = "copy";
    event.stopPropagation();
    active = {canvas, id};
    canvas.addEventListener("dragover", onDragOver, true);
    canvas.addEventListener("drop", onDrop, true);
    return true;
  }

  function canvasDrop(event) {
    if (!active || !element.isConnected || element.closest(".react-flow") !== active.canvas) return null;
    const target = event.target;
    const pane = target?.closest?.(".react-flow__pane");
    if (pane?.closest(".react-flow") !== active.canvas || target.closest(".react-flow__node,[data-hmb-color-lut-widget]")) return null;
    if (!Array.from(event.dataTransfer?.types || []).includes(mime)) return null;
    const viewport = pane.querySelector(".react-flow__viewport");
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
    if (!canvasDrop(event)) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "copy";
  }

  function onDrop(event) {
    const position = canvasDrop(event);
    if (!position || event.dataTransfer.getData(mime) !== active.id) return;
    event.preventDefault();
    event.stopPropagation();
    const {canvas, id: imageId} = active;
    end();
    send({schema: "hmb-image-gallery-action-v1", action: "load", image_id: imageId, ...position}, canvas);
  }

  return {begin, end, cleanup: end};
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
  const viewerImage = viewer.querySelector("img");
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
  let latestAction = 0;
  let snapshot;
  let runtimeId = "";
  const retiredRuntimes = new Set();
  const localJobs = new Map();
  let ownerNode = null;
  let lastCapacity = "";
  const win = doc.defaultView;

  const generation = {
    get limit() {
      const limit = snapshot?.generation_limit;
      return Number.isInteger(limit) && limit > 0 ? Math.min(limit, 5) : 0;
    },
    get managed() { return this.limit !== 0; },
    get full() {
      if (!this.managed) return false;
      const jobs = Array.isArray(snapshot.jobs) ? snapshot.jobs : [];
      const confirmed = Number.isInteger(snapshot.active_job_count) ? Math.max(0, snapshot.active_job_count)
        : jobs.filter(job => job?.state === "generating" || job?.state === "queued").length;
      const pending = [...localJobs.values()].filter(job => job.state === "generating").length;
      return confirmed + pending >= this.limit;
    },
    get disabled() {
      return !snapshot || this.managed && (this.full || currentProps?.disabled === true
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
    const capacity = `${generation.limit}:${generation.full}:${generation.disabled}`;
    if (capacity !== lastCapacity) {
      lastCapacity = capacity;
      notifyCapacity(ownerNode);
    }
  }

  function clearLocalJob(id) {
    win.clearTimeout(localJobs.get(id)?.timer);
    localJobs.delete(id);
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
    const id = Array.from(win.crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2, "0")).join("");
    const timer = win.setTimeout(() => failLocalJob(id, "interrupted", "생성 요청 확인이 지연됐습니다."), imageGenerationAcknowledgementMs);
    localJobs.set(id, {id, state: "generating", timer});
    paintLocalJobs();
    const fail = () => failLocalJob(id, "failed", "이미지 생성 요청을 보내지 못했습니다.");
    try {
      const result = sendGalleryCommand({schema: "hmb-image-gallery-action-v1", action: "generate", job_id: id});
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }

  function sendGalleryCommand(payload) {
    return currentProps.onChange(JSON.stringify(payload));
  }

  function sendAction(payload, canvas) {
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
      if (canvas) dropSelection = win?.__hmbBeginImageCanvasDrop?.(canvas);
      const result = sendGalleryCommand({...payload, drop_selection: dropSelection});
      Promise.resolve(result).then(value => { if (value?.success === false) fail(); }, fail);
    } catch { fail(); }
  }
  const drag = hmbBindImageGalleryDrag(element, sendAction);

  function createRemoveButton(getId, {viewerHeader = false} = {}) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = viewerHeader
      ? "hmb-image-generation-gallery__close hmb-image-generation-gallery__viewer-remove nodrag"
      : "hmb-image-generation-gallery__remove hmb-image-generation-gallery__tile-button nodrag";
    button.textContent = viewerHeader ? "삭제" : "×";
    button.addEventListener("click", event => {
      event.stopPropagation();
      const id = getId();
      if (tiles.has(id)) sendAction({schema: "hmb-image-gallery-action-v1", action: "remove", image_id: id});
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
    previewedImageId = entry.id;
    viewerName.textContent = entry.name;
    labelRemove(viewerRemove, entry.name);
    viewerStatus.textContent = "";
    viewerImage.alt = entry.name;
    viewerImage.hidden = false;
    viewerMissing.hidden = true;
    viewerImage.src = entry.url;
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
    viewerPrevious.disabled = index <= 0;
    viewerNext.disabled = index < 0 || index >= order.length - 1;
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
      thumb.button.disabled = !available;
      thumb.image.hidden = !available;
      if (available && thumb.image.getAttribute("src") !== entry.url) thumb.image.src = entry.url;
      thumb.button.setAttribute("aria-label", entry.name);
      thumb.button.title = entry.name;
      thumb.button.setAttribute("aria-current", String(id === previewedImageId));
      labelRemove(thumb.remove, entry.name);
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
  viewerImage.addEventListener("error", () => {
    if (!viewer.open) return;
    viewerImage.hidden = true;
    viewerMissing.hidden = false;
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
        image.hidden = true;
        missing.hidden = false;
        tile.dataset.available = "false";
        media.disabled = select.disabled = true;
        media.draggable = tile.draggable = false;
        if (viewer.open) { updateViewerNavigation(); updateViewerStrip(); }
      });
      image.src = entry.url;
      media.appendChild(image);
      let dragged = false;
      tile.addEventListener("pointerdown", () => { dragged = false; });
      tile.addEventListener("dragstart", event => { dragged = drag.begin(event, entry.id); });
      tile.addEventListener("dragend", drag.end);
      media.addEventListener("click", event => {
        event.stopPropagation();
        if (!dragged || event.detail === 0) showViewer(entry);
      });
      select.addEventListener("click", event => {
        event.stopPropagation();
        if (entry.id !== selectedImageId || !selectionExplicit) {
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
    return {...entry, tile, select};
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
      if (record.details.textContent !== message) record.details.textContent = message;
      record.details.hidden = !message;
      record.card.title = message;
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
    rail.hidden = tiles.size + jobCards.size === 0;
    empty.hidden = !rail.hidden;
    empty.textContent = snapshot?.busy ? "첫 이미지를 생성 중…" : "아직 생성한 이미지가 없습니다.";
  }

  function paintLocalJobs() {
    paintJobCards();
    updateEmpty();
    syncGeneration();
  }

  function update(nextProps) {
    if (!active) return;
    carrierHeight.apply();
    const data = nextProps?.value === lastValue ? null : readImageGenerationUI(nextProps);
    if (data?.kind !== "gallery" || !Array.isArray(data.images)) {
      currentProps = nextProps;
      syncGeneration();
      return;
    }
    const nextRuntime = typeof data.gallery_runtime_id === "string" ? data.gallery_runtime_id : "";
    if (runtimeId && !nextRuntime) return;
    if (nextRuntime && retiredRuntimes.has(nextRuntime)) return;
    if (nextRuntime && nextRuntime === runtimeId && data.gallery_revision < snapshot?.gallery_revision) return;
    if (nextRuntime && nextRuntime !== runtimeId) {
      if (runtimeId) {
        retiredRuntimes.add(runtimeId);
        for (const id of localJobs.keys()) clearLocalJob(id);
      }
      runtimeId = nextRuntime;
    }
    currentProps = nextProps;
    lastValue = nextProps.value;
    snapshot = data;
    for (const job of Array.isArray(data.jobs) ? data.jobs : []) clearLocalJob(job?.id);
    for (const id of Array.isArray(data.completed_job_ids) ? data.completed_job_ids : []) clearLocalJob(id);
    selectedImageId = typeof data.selected_image_id === "string" ? data.selected_image_id : "";
    selectionExplicit = data.selection_explicit === true;
    const oldPreviewOrder = viewer.open ? previewOrder() : [];
    const retained = new Set();
    let cursor = paintJobCards();
    for (const image of data.images) {
      if (typeof image?.id !== "string" || !image.id || retained.has(image.id)) continue;
      const entry = {id: image.id, url: galleryImageURL(image.url), name: String(image.name || "생성 이미지")};
      retained.add(entry.id);
      let record = tiles.get(entry.id);
      if (!record || record.url !== entry.url || record.name !== entry.name) {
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
      record.tile.dataset.selected = selected;
      record.select.setAttribute("aria-pressed", selected);
      cursor = record.tile.nextElementSibling;
    }
    for (const [id, record] of tiles) {
      if (retained.has(id)) continue;
      record.tile.remove();
      tiles.delete(id);
    }
    orderedImageIds = [...retained];
    if (viewer.open && previewedImageId && !retained.has(previewedImageId)) {
      const index = oldPreviewOrder.indexOf(previewedImageId);
      const order = previewOrder();
      const next = [...oldPreviewOrder.slice(index + 1), ...oldPreviewOrder.slice(0, index).reverse()]
        .find(id => order.includes(id)) ?? order[0];
      if (next) {
        showViewer(tiles.get(next));
        viewerRemove.focus();
      } else viewer.close();
    }
    else if (viewer.open) { updateViewerNavigation(); updateViewerStrip(); }
    updateEmpty();
    syncGeneration();
    count.textContent = `${retained.size}장`;
  }
  const handle = {
    update,
    cleanup() {
      if (!active) return;
      active = false;
      detachGeneration();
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

export default function HMBImageGenerationWidget(container, props) {
  const gallery = readImageGenerationUI(props)?.kind === "gallery";
  return hmbNativeStockSafetyContract(container, props, gallery ? mountImageGenerationGallery : hmbNativeStockSafetyImplementation);
}
