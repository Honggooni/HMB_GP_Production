const mountedLoaders = new WeakMap();
const nodeDecorationLeases = new WeakMap();

function decorateLoaderNode(container) {
  const node = container.closest(".react-flow__node");
  if (!node) return () => {};
  let lease = nodeDecorationLeases.get(node);
  if (!lease) {
    let footer, output;
    let restoreOutput = () => {};
    const sync = () => {
      const handle = node.querySelector('.react-flow__handle[data-handleid^="ghost-item-"][data-handleid$="-hidden-param"]');
      const next = handle?.closest(".border-t.flex-shrink-0");
      if (footer && footer !== next) footer.removeAttribute("data-hmb-loader-empty-footer");
      footer = next;
      if (footer) footer.toggleAttribute("data-hmb-loader-empty-footer",
        /Collapsed\s*\(\d+\)\s*\|\s*Hidden\s*&\s*Connected\s*\(0\)/.test(footer.textContent));
      if (output && node.contains(output)) return;
      restoreOutput();
      restoreOutput = () => {};
      output = node.querySelector('[data-parameter-name="IMAGE_OUT"] .react-flow__handle.source[data-handleid="IMAGE_OUT"]');
      if (output) {
        const {style} = output;
        const top = style.getPropertyValue("top");
        const priority = style.getPropertyPriority("top");
        // The stock layer uses !important to center handles in parameter rows.
        style.setProperty("top", "24px", "important");
        restoreOutput = () => {
          if (style.getPropertyValue("top") !== "24px" || style.getPropertyPriority("top") !== "important") return;
          if (top) style.setProperty("top", top, priority);
          else style.removeProperty("top");
        };
      }
    };
    // The media card only changes its caption, status and preview. Its own
    // updates cannot replace the stock output port or collapsed footer.
    const observer = new node.ownerDocument.defaultView.MutationObserver(records => {
      if (records.some(record => !container.contains(record.target))) sync();
    });
    observer.observe(node, {subtree: true, childList: true, characterData: true});
    sync();
    // Keep the broad output-child selector out of :has() invalidation on
    // sibling canvas nodes. This marker belongs to the shared node lease.
    const marked = node.hasAttribute("data-hmb-loader-node");
    if (!marked) node.setAttribute("data-hmb-loader-node", "");
    lease = {count: 0, cleanup() {
      observer.disconnect();
      if (!marked && node.getAttribute("data-hmb-loader-node") === "") node.removeAttribute("data-hmb-loader-node");
      footer?.removeAttribute("data-hmb-loader-empty-footer");
      restoreOutput();
    }};
    nodeDecorationLeases.set(node, lease);
  }
  lease.count += 1;
  return () => {
    if (--lease.count) return;
    lease.cleanup();
    nodeDecorationLeases.delete(node);
  };
}

function loaderState(props) {
  let data = props?.value;
  if (typeof data === "string") {
    try { data = JSON.parse(data); }
    catch { data = null; }
  }
  const name = typeof data?.name === "string" ? data.name : "";
  const dropTicket = typeof data?.drop_ticket === "string" ? data.drop_ticket : "";
  if (["ready", "loading"].includes(data?.state) && typeof data.url === "string" && data.url) {
    try {
      const preview = new URL(data.url);
      if (["http:", "https:"].includes(preview.protocol)
          && ["127.0.0.1", "localhost", "[::1]"].includes(preview.hostname)
          && !preview.username && !preview.password) {
        return {name, url: preview.href, state: data.state, dropTicket};
      }
    } catch { /* The editor can only display the resolved local preview. */ }
  }
  const state = data?.state === "ready" ? "preview_unavailable" : data?.state;
  return {name, url: "", state: ["loading", "missing", "preview_unavailable"].includes(state) ? state : "empty", dropTicket};
}

export default function HMBImageLoaderWidget(container, props) {
  if (!container?.ownerDocument) return {update() {}, cleanup() {}};
  // The stack measures each row in a second, invisible column. Measuring
  // the full image there makes the host hide Path, shrink, and evict the
  // live row on the next pass. Only the visible row owns image geometry.
  if (container.closest(".bg-card > .absolute.pointer-events-none")
      && !container.closest("[data-stack-row]")) return {update() {}, cleanup() {}};
  const previous = mountedLoaders.get(container);
  if (previous?.card.parentNode === container) {
    previous.handle.update(props);
    return previous.handle;
  }
  previous?.handle.cleanup();

  const card = container.ownerDocument.createElement("section");
  card.className = "hmb-image-loader nodrag";
  card.setAttribute("aria-label", "HMB Image Loader 미리보기");
  card.innerHTML = `
    <style>
      /* Keep the stack's two 40px row slots and spacing available even
         for an empty or panoramic preview with IMAGE_OUT in the header. */
      .hmb-image-loader{box-sizing:border-box;width:100%;height:auto;min-height:96px;min-width:0;padding:7px;
        display:grid;gap:6px;border:1px solid #305889;border-radius:9px;
        background:linear-gradient(155deg,#16273e,#101626 62%);color:#e6edf7;
        font:13px/1.4 "Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,sans-serif}
      .hmb-image-loader [hidden]{display:none!important}
      .hmb-image-loader__media{display:grid;place-items:center;min-height:0;overflow:hidden;
        border-radius:5px;border:1px solid #294362;background:#080b13}
      .hmb-image-loader__preview{display:block;width:100%;margin:0;padding:0;border:0;
        background:transparent;cursor:zoom-in}
      .hmb-image-loader__preview:focus-visible{outline:2px solid #58aaff;outline-offset:-3px}
      .hmb-image-loader button:enabled:active{outline:2px solid #82cfff;outline-offset:-3px}
      .hmb-image-loader__preview img{display:block;width:100%;height:auto;aspect-ratio:auto 16/9}
      .hmb-image-loader__status{margin:0;min-height:44px;padding:8px;display:grid;place-items:center;color:#aebbd0;text-align:center}
      /* A failed request must not collapse the pending preview and move the
         output ports. Empty loaders still use the compact message. */
      .hmb-image-loader__status[data-preview-error]{box-sizing:border-box;width:100%;aspect-ratio:16/9}
      .hmb-image-loader__name{padding:0 3px 1px;min-width:0;color:#e6edf7;overflow:hidden;
        text-overflow:ellipsis;white-space:nowrap;line-height:1.45}
      .hmb-image-loader__dialog{box-sizing:border-box;position:fixed;inset:0;margin:auto;padding:12px;width:min(1120px,calc(100vw - 32px));
        max-width:none;max-height:calc(100dvh - 32px);overflow:auto;border:1px solid #305889;border-radius:11px;
        background:#101827;color:#e6edf7;box-shadow:0 18px 62px #000c;font:inherit}
      .hmb-image-loader__dialog::backdrop{background:#02050cd9}
      .hmb-image-loader__dialog-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 9px}
      .hmb-image-loader__dialog-title{overflow-wrap:anywhere}
      .hmb-image-loader__dialog-bar form{margin:0}
      .hmb-image-loader__dialog-close{padding:4px 10px;border:1px solid #305889;border-radius:6px;
        background:#16273e;color:#e6edf7;cursor:pointer;font:inherit}
      .hmb-image-loader__dialog-close:focus-visible{outline:2px solid #58aaff;outline-offset:1px}
      .hmb-image-loader__dialog img{display:block;width:100%;max-height:calc(100dvh - 106px);object-fit:contain}
      /* The visible row owns the height. Side and corner resizing keep the
         native width and the decoded image supplies its intrinsic ratio. */
      .react-flow__node:has(.flex-shrink-0.overflow-hidden > [data-parameter-name="HMB_IMAGE_LOADER_UI"] .hmb-image-loader){
        height:auto!important;min-height:0!important}
      .react-flow__node:has(.flex-shrink-0.overflow-hidden > [data-parameter-name="HMB_IMAGE_LOADER_UI"] .hmb-image-loader)
        >.flex.flex-col.h-full{height:auto!important;min-height:0!important}
      .react-flow__node .flex-shrink-0.overflow-hidden:has(> [data-parameter-name="HMB_IMAGE_LOADER_UI"] .hmb-image-loader){
        height:auto!important}
      .react-flow__node [data-parameter-name="HMB_IMAGE_LOADER_UI"]:has(.hmb-image-loader){height:auto!important}
      .react-flow__node [data-parameter-name="HMB_IMAGE_LOADER_UI"]:has(.hmb-image-loader) .h-full:has(.hmb-image-loader){
        height:auto!important}
      .react-flow__node [data-parameter-name="HMB_IMAGE_LOADER_UI"] .widget-container:has(>.hmb-image-loader){
        height:auto!important;flex:none!important}
      .react-flow__node .flex-1.min-h-0:has(> .bg-card > .flex-shrink-0.overflow-hidden > [data-parameter-name="HMB_IMAGE_LOADER_UI"] .hmb-image-loader){
        flex:0 0 auto}
      .react-flow__node .bg-card:has(> .flex-shrink-0.overflow-hidden > [data-parameter-name="HMB_IMAGE_LOADER_UI"] .hmb-image-loader){
        height:auto!important;min-height:0!important;padding-bottom:12px}
      .react-flow__node:has(.hmb-image-loader) [data-hmb-loader-empty-footer]{display:none!important}
      .react-flow__node:has(.hmb-image-loader) .react-flow__resize-control:is(.top,.bottom):not(.left,.right){display:none!important}
      .react-flow__node:has(.hmb-image-loader)> .flex.flex-col.h-full{--tw-ring-color:#305889}
      .react-flow__node.selected:has(.hmb-image-loader)> .flex.flex-col.h-full{--tw-ring-color:#58aaff}
      .react-flow__node.selected:has(.hmb-image-loader) .hmb-image-loader{border-color:#58aaff}
      /* The stock canvas positions each node with a transform, which makes the
         node the containing block of its native fixed-position output handle. */
      .react-flow__node:has(.hmb-image-loader) .group[class~="h-[48px]"]{padding-right:52px!important}
      .react-flow__node:has(.hmb-image-loader) .flex-shrink-0.overflow-hidden:has(> [data-param-node][data-parameter-name="IMAGE_OUT"]){
        height:0!important;margin-bottom:0!important}
      .react-flow__node:has(.hmb-image-loader) [data-param-node][data-parameter-name="IMAGE_OUT"]{
        height:0!important;min-height:0!important;margin:0!important;padding:0!important}
      .react-flow__node${container.closest(".react-flow__node") ? "[data-hmb-loader-node]" : ":has(.hmb-image-loader)"} [data-param-node][data-parameter-name="IMAGE_OUT"]>
        :not(.handle-container){display:none}
      .react-flow__node:has(.hmb-image-loader) [data-param-node][data-parameter-name="IMAGE_OUT"]
        .react-flow__handle.source[data-handleid="IMAGE_OUT"]{
        position:fixed!important;right:32px!important;bottom:auto!important;left:auto!important;
        transform:translate(50%,-50%)!important;transition-property:width,height,opacity;z-index:5}
      .react-flow__node:has(.hmb-image-loader) .react-flow__handle.source[data-handleid="IMAGE_OUT"]{border-color:#58aaff!important}
      .react-flow__node:has(.hmb-image-loader) .react-flow__handle.source[data-handleid="IMAGE_OUT"] svg circle{stroke:#58aaff!important}
      .react-flow__node:has(.hmb-image-loader) .react-flow__handle.source[data-handleid="IMAGE_OUT"] svg circle:not([fill=transparent]):not([fill=none]){fill:#58aaff!important}
    </style>
    <div class="hmb-image-loader__media">
      <button type="button" class="hmb-image-loader__preview nodrag" aria-label="이미지 확대" hidden><img alt="" draggable="false" decoding="async"></button>
      <p class="hmb-image-loader__status" role="status"></p>
    </div>
    <div class="hmb-image-loader__name" hidden></div>
    <dialog class="hmb-image-loader__dialog nodrag" aria-label="원본 이미지 미리보기">
      <div class="hmb-image-loader__dialog-bar">
        <strong class="hmb-image-loader__dialog-title"></strong>
        <form method="dialog"><button type="submit" class="hmb-image-loader__dialog-close" autofocus>닫기</button></form>
      </div>
      <img alt="" draggable="false" decoding="async">
    </dialog>`;

  // Let the scoped stylesheet own height in the canvas. The host rewrites
  // its inline height during layout, including in the middle of an update.
  const hostOverrides = [
    ["min-height", "0px"], ["max-height", "none"], ["flex-basis", "auto"],
    ["flex-grow", "0"], ["flex-shrink", "0"], ["box-sizing", "border-box"],
  ];
  if (!container.closest('.react-flow__node [data-parameter-name="HMB_IMAGE_LOADER_UI"]')) {
    hostOverrides.push(["height", "auto"]);
  }
  const hostStyles = hostOverrides.map(([name, owned]) => [
    name, owned, container.style.getPropertyValue(name), container.style.getPropertyPriority(name),
  ]);
  const restoreWheel = container.matches(".widget-container.nowheel");
  container.appendChild(card);
  const releaseNodeDecoration = decorateLoaderNode(container);

  const preview = card.querySelector("button.hmb-image-loader__preview");
  const image = preview.querySelector("img");
  const filename = card.querySelector(".hmb-image-loader__name");
  const status = card.querySelector(".hmb-image-loader__status");
  const dialog = card.querySelector("dialog");
  const dialogTitle = dialog.querySelector("strong");
  const dialogImage = dialog.querySelector("img");
  let state;
  let acknowledgedDrop;
  let retryWhenReady = false;

  function showStatus(message, previewError = false) {
    preview.hidden = true;
    status.toggleAttribute("data-preview-error", previewError);
    status.textContent = message;
    status.hidden = false;
  }

  function showDialogImage() {
    dialogTitle.textContent = state.name;
    dialogImage.alt = state.name;
    if (dialogImage.getAttribute("src") !== state.url) dialogImage.src = state.url;
  }

  preview.addEventListener("click", event => {
    event.stopPropagation();
    if (!state?.url || preview.hidden || dialog.open) return;
    showDialogImage();
    dialog.showModal();
  });
  preview.addEventListener("dblclick", event => event.stopPropagation());
  // The catalog URL can become available before or after its first error event.
  // Only a request started during loading gets one more try when ready.
  function retryLoadingPreview() {
    if (!retryWhenReady || state.state !== "ready") return false;
    retryWhenReady = false;
    image.src = state.url;
    return true;
  }
  image.addEventListener("error", () => {
    if (mountedLoaders.get(container)?.handle !== handle) return;
    if (!state?.url || !image.complete || image.naturalWidth || image.src !== state.url) return;
    if (dialog.open) dialog.close();
    if (retryLoadingPreview()) return;
    showStatus("원본 이미지 미리보기를 열 수 없습니다.", true);
  });
  dialog.addEventListener("click", event => event.stopPropagation());
  dialog.addEventListener("close", () => {
    if (!dialog.open) dialogImage.removeAttribute("src");
  });

  function display(next) {
    // The catalog preview usually becomes the final URL. Keep the painted
    // preview and caption intact when only its loading state changes.
    const unchanged = state && next.name === state.name && next.url === state.url
      && (next.state === state.state || (next.url && !preview.hidden));
    state = next;
    if (unchanged) return;
    filename.textContent = state.name;
    filename.title = state.name;
    filename.hidden = !state.name;
    image.alt = state.name;
    if (!state.url) {
      retryWhenReady = false;
      if (dialog.open) dialog.close();
      image.removeAttribute("src");
      if (state.state === "loading") showStatus("원본 이미지를 확인 중입니다.");
      else if (state.state === "missing") showStatus("원본 이미지를 찾을 수 없습니다.");
      else if (state.state === "preview_unavailable") showStatus("원본 이미지 미리보기를 열 수 없습니다.");
      else showStatus("연결된 이미지가 없습니다.");
      return;
    }
    if (image.getAttribute("src") !== state.url) {
      retryWhenReady = state.state === "loading";
      image.src = state.url;
    } else if (!status.hidden && status.hasAttribute("data-preview-error") && !retryLoadingPreview()) {
      return;
    }
    status.hidden = true;
    preview.hidden = false;
    if (dialog.open) showDialogImage();
  }

  const handle = {
    update(nextProps) {
      if (mountedLoaders.get(container)?.handle !== handle) return;
      for (const [name, value] of hostOverrides) {
        if (container.style.getPropertyValue(name) !== value || container.style.getPropertyPriority(name) !== "important") {
          container.style.setProperty(name, value, "important");
        }
      }
      if (container.matches(".widget-container.nowheel")) container.classList.remove("nowheel");
      const next = loaderState(nextProps);
      // The canvas removes its pending card synchronously on this event.
      // Publish the replacement first, even for a ticket-only update.
      display(next);
      // The properties panel also renders a copy of a selected loader.
      if (next.dropTicket && acknowledgedDrop !== next.dropTicket && container.closest(".react-flow__viewport")) {
        acknowledgedDrop = next.dropTicket;
        const view = container.ownerDocument.defaultView;
        card.dispatchEvent(new view.CustomEvent("hmb-image-loader-mounted", {
          bubbles: true, detail: {ticket: next.dropTicket},
        }));
      }
    },
    cleanup() {
      if (mountedLoaders.get(container)?.handle !== handle) return;
      mountedLoaders.delete(container);
      if (dialog.open) dialog.close();
      card.remove();
      releaseNodeDecoration();
      for (const [name, owned, value, priority] of hostStyles) {
        if (container.style.getPropertyValue(name) !== owned || container.style.getPropertyPriority(name) !== "important") continue;
        if (value) container.style.setProperty(name, value, priority);
        else container.style.removeProperty(name);
      }
      if (restoreWheel) container.classList.add("nowheel");
    },
  };
  mountedLoaders.set(container, {card, handle});
  handle.update(props);
  return handle;
}
