// Keep the family private to HMB. Flow popups reuse the declaration without
// inheriting the parent's editor rules. This module can also run in a worker.
function hmb130InstallUiFont(doc) {
  if (!doc?.head || doc.getElementById("hmb-ui-font-face")) return;
  const face = doc.createElement("style");
  face.id = "hmb-ui-font-face";
  // A single regular face. Enlarge its glyphs once, even in deeply nested controls.
  face.textContent = '@font-face{font-family:"HMB Hangul UI";src:url("data:font/woff2;base64,__HMB_UI_FONT_WOFF2__") format("woff2");font-weight:400;font-style:normal;size-adjust:112%;font-display:swap}';
  const style = doc.createElement("style");
  style.id = "hmb-ui-font-style";
  const roots = [
    ".react-flow__node[data-hmb-size-floor]", "[data-hmb-collapsed-header]", "[data-hmb-native-node-type]", "[data-hmb-native-identity]",
    "[data-hmb-native-actions]", "[data-hmb-library-row]", ".hmb-shot-basket", ".hmb-flow-fallback",
    "#hmb-flow-opening-notice", "#hmb-flow-live-status", "[data-hmb-delete-confirm]",
    ".hmb-project-folders", "dialog[data-shot-hierarchy-dialog]", ".hmb-owned-bash", ".hmb-prompt-expanded",
    ".hmb-seedance-cgt-dialog", ".hmb-seedance-shot-code-dialog", ".hmb-seedance-model-reset",
    ".hmb-seedance-broker-backdrop", ".hmb-preflight-backdrop",
  ];
  const scope = ":where(" + roots.join(",") + ")";
  // Layered important rules also cover the existing shot check labels and
  // form controls with a font shorthand, without replacing icon font glyphs.
  style.textContent = "@layer hmb-type{" + scope + "," + scope +
    ' :where(*):not(.material-icons,.material-symbols-outlined,.fa,.fas,.far,.fab,[data-icon-font])' +
    '{font-family:"HMB Hangul UI","Malgun Gothic",system-ui,sans-serif!important;font-weight:400!important;font-synthesis:none!important}}';
  doc.head.append(face, style);
}
if (typeof document !== "undefined") hmb130InstallUiFont(document);

// CSS pixels, independent of React Flow's canvas transform. Auto-sized
// parameters keep their native content floor. Never use a saved (possibly
// enlarged) node as its own minimum.
const hmb130StartSize = Object.freeze({
  HMBImageAssetLibrary:[1600,1200], HMBSoundLibrary:[1600,710],
  HMBVideoPickerLibrary:[1600,360], HMBPromptLibrary:[1600,1750],
  HMBColorLUTLibrary:[1220,1160], HMBFinishLookLibrary:[980,864],
  HMBAnalysisAgent:[780,1160], HMBSeedanceGeneration:[750,1260],
  HMBImageBash:[800,680], HMBImageLoader:[350,0],
  HMBAgentLibrary:[600,151], HMBImageGeneration:[600,181],
});
const hmb130Folded = "[data-hmb-native-icon-layout],[data-hmb-native-rollup-layout],[data-hmb-native-fold-transition]";
const hmb130FloorRule = ".react-flow__node[data-hmb-size-floor]:not(" + hmb130Folded + ")";

function hmb130ResizeFloor(node) {
  const type = hmb130ResizeNodes.get(node)?.nodeType;
  if (!type || node.matches(hmb130Folded)) return {width:0,height:0};
  const [width, height] = hmb130StartSize[type] || [0,0];
  if (type === "HMBVideoPickerLibrary" && node.querySelector('[data-picker-view="expanded"]'))
    return {width,height:1200};
  if ((type === "HMBSoundLibrary" && node.querySelector('[data-hmb-sound-frame][data-sound-view="compact"]'))
      || (type === "HMBImageAssetLibrary" && node.hasAttribute("data-hmb-image-asset-compact")))
    return {width,height:node.offsetHeight};
  return {width,height};
}

function hmb130BindResizeFloor(node, type) {
  const doc = node.ownerDocument;
  const size = hmb130StartSize[type];
  if (!size) return () => {};
  // CSS also covers restoration, undo and direct host style writes. Only
  // explicit compact views may fit their content below the expanded height.
  if (!doc.getElementById("hmb-130-size-floors")) {
    const style = doc.createElement("style");
    style.id = "hmb-130-size-floors";
    const rule = hmb130FloorRule;
    style.textContent = rule + "{min-width:var(--hmb-floor-w)!important}" +
      rule + ":not([data-hmb-image-asset-compact],[data-hmb-size-floor=HMBSoundLibrary])" +
      "{min-height:var(--hmb-floor-h)!important}" +
      rule + "[data-hmb-size-floor=HMBSoundLibrary]:not(:has([data-hmb-sound-frame][data-sound-view=compact]))" +
      "{min-height:var(--hmb-floor-h)!important}" +
      rule + "[data-hmb-size-floor=HMBVideoPickerLibrary]:has([data-picker-view=expanded])" +
      "{min-height:1200px!important}";
    doc.head.appendChild(style);
  }
  node.style.setProperty("--hmb-floor-w", size[0] + "px");
  node.style.setProperty("--hmb-floor-h", size[1] ? size[1] + "px" : "auto");
  node.setAttribute("data-hmb-size-floor",type);
  return () => {
    node.removeAttribute("data-hmb-size-floor");
    node.style.removeProperty("--hmb-floor-w");
    node.style.removeProperty("--hmb-floor-h");
  };
}

function hmb130HeaderItems(nodeType, library, nativeItems) {
  if (library !== "HMB_GP_Production") return nativeItems || ["lock", "run", "startFlow"];
  return nodeType === "HMBSeedanceGeneration" ? ["lock", "reset", "run"] : ["lock", "reset"];
}

const hmb130PendingRefreshes = new Map();
async function hmb130RefreshConnections(nodeName) {
  // Library ownership was checked by the header. A recycled DOM slot, Only
  // or an intentionally detached node must never trigger native replacement.
  const epoch = hmbNativeStudioFlowEpoch;
  if (hmb130PendingRefreshes.get(nodeName) === epoch) return;
  hmb130PendingRefreshes.set(nodeName, epoch);
  try {
    const node = {node_name: nodeName};
    const status = hmbNativeConnectionSnapshot(await hmb130ConnectionRequest(
      "HMBGetNodeConnectionsRequest", node, {timeoutMs:10000}), nodeName);
    if (epoch !== hmbNativeStudioFlowEpoch) return;
    const refreshed = hmbNativeConnectionSnapshot(await hmb130ConnectionRequest(
      "HMBManageNodeConnectionsRequest", {...node, operation:"recover", expected_state_token:status.state_token},
      {timeoutMs:10000}), nodeName);
    if (epoch !== hmbNativeStudioFlowEpoch) return;
    if (refreshed.altered_workflow_state === true) hmbNativeConnectionDirty();
    if (refreshed.refresh_confirmed === true) z.success(refreshed.details || "화면을 갱신했습니다.", {style:{color:"#4ade80"}});
    else z.warning("복구 상태를 확인하세요", {description:hmb130ConnectionError(refreshed.details), style:{color:"#facc15"}});
  } catch (error) {
    if (epoch === hmbNativeStudioFlowEpoch) z.error("복구 요청에 실패했습니다", {description:hmb130ConnectionError(error), style:{color:"#f87171"}});
  } finally {
    if (hmb130PendingRefreshes.get(nodeName) === epoch) hmb130PendingRefreshes.delete(nodeName);
  }
}

const hmb130HeaderWidget = "[data-hmb-color-lut-widget]";
const hmb130IdentitySlot = "data-hmb-native-identity";
const hmb130ActionsSlot = "data-hmb-native-actions";
const hmb130HeaderSlots = `[${hmb130IdentitySlot}],[${hmb130ActionsSlot}]`;

function hmb130ReadHeaderSlots(container, node, nodeType) {
  if (!container?.matches(hmb130HeaderWidget) || container.closest(".react-flow__node") !== node) return null;
  const declared = container.getAttribute("data-hmb-native-node-type");
  if (declared !== nodeType && !(declared === null && nodeType === "HMBColorLUTLibrary")) return null;
  const identity = container.querySelector(`[${hmb130IdentitySlot}]`);
  const actions = container.querySelector(`[${hmb130ActionsSlot}]`);
  if (!identity || !actions || !container.getClientRects().length) return null;
  const view = node.ownerDocument.defaultView;
  for (let parent = container; parent && parent !== node; parent = parent.parentElement) {
    const style = view.getComputedStyle(parent);
    if (style.display === "none" || style.visibility !== "visible" || Number(style.opacity) === 0) return null;
  }
  let surface = identity.parentElement;
  while (surface && !surface.contains(actions)) surface = surface.parentElement;
  return {container, identity, actions, surface, node};
}

function hmb130HeaderStillOwned(slots, nodeName) {
  if (!slots) return false;
  const {node, container, identity, actions, surface} = slots;
  return node.isConnected && node.getAttribute("data-id") === nodeName
    && container.matches(hmb130HeaderWidget) && container.closest(".react-flow__node") === node
    && identity.hasAttribute(hmb130IdentitySlot) && actions.hasAttribute(hmb130ActionsSlot)
    && container.contains(identity) && container.contains(actions)
    && surface?.contains(identity) && surface.contains(actions);
}

// Forward only the integrated title/blank area to the widget's existing
// compact-mode handler. Controls keep their own actions and widgets own state.
function hmb130BindCompactHeader(slots, nodeType) {
  const selectors = {
    HMBImageAssetLibrary: '.top[data-library-toggle-surface="header"]',
    HMBVideoPickerLibrary: '.top[data-picker-toggle-surface="header"]',
    HMBSoundLibrary: '[data-sound-toggle-surface="header"]',
  };
  const {container, identity, surface, node} = slots;
  if (!selectors[nodeType] || !surface?.matches(selectors[nodeType])) return;
  const controls = 'button,input,select,textarea,label,a,[role="button"],'
    + '[contenteditable]:not([contenteditable="false"]),[data-hmb-native-actions]';
  const forward = event => {
    const target = event.target?.nodeType === 1 ? event.target : event.target?.parentElement;
    if (event.defaultPrevented || event.button !== 0 || !target || !identity.contains(target)
        || target.closest(controls) || !container.isConnected || !identity.isConnected
        || container.closest('.react-flow__node') !== node || !surface.contains(identity)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    surface.dispatchEvent(new node.ownerDocument.defaultView.MouseEvent('dblclick', {
      bubbles:true, cancelable:true, button:0,
    }));
  };
  container.addEventListener('dblclick', forward, true);
  return () => container.removeEventListener('dblclick', forward, true);
}

// Only a mounted HMB header can opt its own native XYFlow node into this
// behavior. No document-wide drag listeners or synthetic resize events.
const hmb130ResizeNodes = new WeakMap();

function hmb130PlayingMedia(viewport) {
  for (const media of viewport.querySelectorAll("video,audio,[data-hmb-lut-playing]")) {
    if (!media.hasAttribute("data-hmb-lut-playing") && (media.paused || media.ended || media.error)) continue;
    if (hmb130ResizeNodes.has(media.closest(".react-flow__node"))) return true;
  }
  return false;
}

function hmb130BeginResize(handle, model, start, origin, nativeBounds) {
  const node = handle?.closest?.(".react-flow__node");
  const owner = hmb130ResizeNodes.get(node);
  if (!owner || node.getAttribute("data-id") !== model.id) return null;
  owner.cancel?.();
  const floor = hmb130ResizeFloor(node);
  const bounds = {...nativeBounds,
    minWidth: Math.max(nativeBounds.minWidth, floor.width),
    minHeight: Math.max(nativeBounds.minHeight, floor.height),
  };
  const viewport = node.closest(".react-flow__viewport");
  if (!viewport || !hmb130PlayingMedia(viewport)) return {bounds};

  // Use flow coordinates, so snapped movement, nested nodes and zoom share
  // exactly the same rectangle as the native commit. Only this empty outline
  // changes while the media decoder and widget content remain in place.
  const doc = node.ownerDocument, view = doc.defaultView;
  const {x: left, y: top} = model.internals.positionAbsolute;
  const zoom = start.width && node.getBoundingClientRect().width / start.width || 1;
  const outline = doc.createElement("div");
  outline.setAttribute("data-hmb-resize-preview", model.id);
  outline.setAttribute("aria-hidden", "true");
  outline.style.cssText = "position:absolute;pointer-events:none;top:0;left:0;z-index:2147483646;" +
    "box-sizing:border-box;border-radius:6px;outline:" + 2 / zoom + "px solid #77deff";
  let pending = null, closed = false;
  const owned = () => node.isConnected && hmb130ResizeNodes.get(node) === owner && node.getAttribute("data-id") === model.id;
  function cancel() {
    if (closed) return;
    closed = true;
    pending = null;
    outline.remove();
    if (owner.cancel === cancel) owner.cancel = null;
    view.removeEventListener("blur", cancel);
    view.removeEventListener("keydown", escape, true);
    view.removeEventListener("pointercancel", cancel, true);
  }
  function escape(event) { if (event.key === "Escape") cancel(); }
  owner.cancel = cancel;
  view.addEventListener("blur", cancel);
  view.addEventListener("keydown", escape, true);
  view.addEventListener("pointercancel", cancel, true);
  return {
    bounds, cancel,
    preview(x, y, width, height, commit) {
      if (closed || !owned()) return cancel();
      pending = commit;
      const dx = left + x - start.x + origin[0] * (start.width - width);
      const dy = top + y - start.y + origin[1] * (start.height - height);
      outline.style.transform = `translate(${dx}px,${dy}px)`;
      outline.style.width = width + "px";
      outline.style.height = height + "px";
      if (!outline.isConnected) viewport.appendChild(outline);
    },
    finish(event) {
      const commit = pending;
      const active = owned();
      cancel();
      if (!active) return false;
      if (event?.type !== "touchcancel") commit?.();
      return true;
    },
  };
}

function hmbUse130IntegratedHeader(host, nodeName, nodeType, library, collapsed, artwork) {
  const [slots, setSlots] = Y.useState(null);
  Y.useLayoutEffect(() => {
    const node = host.current?.closest(".react-flow__node");
    if (library !== "HMB_GP_Production" || node?.getAttribute("data-id") !== nodeName) return;
    if (collapsed) {
      node.setAttribute("data-hmb-collapsed-header", "");
      return () => node.removeAttribute("data-hmb-collapsed-header");
    }
    const doc = node.ownerDocument, view = doc.defaultView;
    const owner = {nodeType};
    hmb130ResizeNodes.set(node, owner);
    const releaseSize = hmb130BindResizeFloor(node, nodeType);
    let active, frame = null, retired = null;
    const discover = () => {
      frame = null;
      const candidate = [...node.querySelectorAll(hmb130HeaderWidget)]
        .filter(container => container !== retired)
        .map(container => hmb130ReadHeaderSlots(container, node, nodeType)).find(Boolean) || null;
      if (candidate === active || (candidate && active && candidate.container === active.container
          && candidate.identity === active.identity && candidate.actions === active.actions
          && candidate.surface === active.surface)) return;
      active = candidate;
      setSlots(candidate);
    };
    const schedule = () => { if (frame === null) frame = view.requestAnimationFrame(discover); };
    const ready = event => {
      const container = event.detail?.container;
      if (container?.closest?.(".react-flow__node") !== node) return;
      if (retired === container) retired = null;
      schedule();
    };
    const retire = event => {
      if (event.detail?.container !== active?.container || !active) return;
      retired = active.container; active = null; setSlots(null); schedule();
    };
    const selector = `${hmb130HeaderWidget},${hmb130HeaderSlots}`;
    const containsSlot = element => element.nodeType === 1 && (element.matches(selector) || element.querySelector(selector));
    // React Flow moves selected nodes with inline transforms. Never measure
    // the header on that path. ResizeObserver covers real size changes.
    const visibilityKey = () => {
      const s = node.style;
      return [s.display, s.visibility, s.opacity, s.contentVisibility].join("|");
    };
    let visibility = visibilityKey();
    const needsHeader = change => {
      if (change.type !== "attributes") {
        if (active && active.container.contains(change.target) && active.identity.isConnected &&
            active.actions.isConnected && active.surface?.contains(active.identity) &&
            active.surface.contains(active.actions)) return false;
        return [...change.addedNodes, ...change.removedNodes].some(containsSlot);
      }
      if (change.target === node && change.attributeName === "style") {
        const next = visibilityKey();
        if (next === visibility) return false;
        visibility = next;
        return true;
      }
      return change.attributeName === hmb130IdentitySlot || change.attributeName === hmb130ActionsSlot
        || change.target === node || (active ? change.target.contains(active.container) : containsSlot(change.target));
    };
    const observer = new view.MutationObserver(changes => {
      if (changes.some(needsHeader)) schedule();
    });
    observer.observe(node, {childList:true, subtree:true, attributes:true,
      attributeFilter:["hidden", "style", "class", "data-hmb-color-lut-widget", "data-hmb-native-node-type",
        hmb130IdentitySlot, hmb130ActionsSlot]});
    // Local Shot creation can mount widgets while the node is being measured.
    // Recheck the real header when layout makes its widget visible.
    const resize = view.ResizeObserver ? new view.ResizeObserver(schedule) : null;
    resize?.observe(node);
    doc.addEventListener("hmb-color-lut-header-ready", ready);
    doc.addEventListener("hmb-color-lut-header-retire", retire);
    discover();
    return () => {
      owner.cancel?.();
      releaseSize();
      if (hmb130ResizeNodes.get(node) === owner) hmb130ResizeNodes.delete(node);
      observer.disconnect();
      resize?.disconnect();
      if (frame !== null) view.cancelAnimationFrame(frame);
      doc.removeEventListener("hmb-color-lut-header-ready", ready);
      doc.removeEventListener("hmb-color-lut-header-retire", retire);
    };
  }, [host, nodeName, nodeType, library, collapsed]);

  const current = library === "HMB_GP_Production" && !collapsed && hmb130HeaderStillOwned(slots, nodeName) ? slots : null;
  Y.useLayoutEffect(() => {
    if (!current) {
      const clearArt = artwork?.(host.current);
      return typeof clearArt === "function" ? clearArt : undefined;
    }
    const {container, surface, node} = current, view = node.ownerDocument.defaultView;
    const notify = active => container.dispatchEvent(new view.CustomEvent("hmb-color-lut-header-state", {detail:{active}}));
    let mounted = true;
    const unbindSound = nodeType === "HMBSoundLibrary"
      ? hmbBindNativeSoundSnapshot(container, nodeName, () => mounted) : undefined;
    const unbindCompact = hmb130BindCompactHeader(current, nodeType);
    notify(true);
    node.setAttribute("data-hmb-0130-integrated-header", "true");
    const clearArt = surface && artwork?.(surface);
    return () => {
      mounted = false;
      unbindSound?.();
      unbindCompact?.();
      notify(false);
      node.removeAttribute("data-hmb-0130-integrated-header");
      if (typeof clearArt === "function") clearArt();
    };
  }, [current, artwork, host, nodeName, nodeType]);
  return current;
}

function hmb130IntegratedHeader(slots, header) {
  if (!slots) return header;
  const [identity, actions] = header.props.children;
  const style = Object.fromEntries(Object.entries(header.props.style || {}).filter(([key]) => key.startsWith("--")));
  return Y.cloneElement(header, {hidden:true, "aria-hidden":true, style:{display:"none"}, onDoubleClick:undefined,
    children:[
      Cm.createPortal(Z.jsx("div", {className:"flex items-center min-w-0 group", style, children:identity}), slots.identity, "hmb-identity"),
      Cm.createPortal(Z.jsx("div", {className:"flex items-center nodrag", style, children:actions}), slots.actions, "hmb-actions"),
    ]});
}
function hmbBindNativeSoundSnapshot(container, nodeName, isCurrent) {
  const node = container.closest(".react-flow__node[data-id]");
  let retired = false;
  const live = () => !retired && isCurrent() && container.isConnected && node?.isConnected
    && node.getAttribute("data-id") === nodeName && container.closest(".react-flow__node[data-id]") === node;
  const read = async event => {
    const {expectedStreamId, receive} = event.detail || {};
    if (event.target !== container || !live() || typeof receive !== "function"
      || typeof expectedStreamId !== "string" || expectedStreamId.length > 128) return;
    const scope = hmb130SoundScope(), session = hmb130SessionId();
    if (!scope || typeof session !== "string" || !session) return;
    const epoch = hmbNativeStudioFlowEpoch;
    try {
      const reply = await hmb130ConnectionRequest("HMBGetSoundUISnapshotRequest", {
        ...scope, node_name:nodeName, expected_stream_id:expectedStreamId,
      }, {timeoutMs:5000});
      if (!live() || epoch !== hmbNativeStudioFlowEpoch || scope !== hmb130SoundScope()
        || session !== hmb130SessionId() || reply?.node_name !== nodeName
        || reply.altered_workflow_state !== false) return;
      const snapshot = reply.snapshot, stream = snapshot?.__hmb_sound_transport?.stream_id;
      if (!stream || (expectedStreamId && stream !== expectedStreamId)) return;
      receive(snapshot);
    } catch { /* The widget owns bounded read retries and their status. */ }
  };
  container.addEventListener("hmb-sound-read-snapshot", read);
  return () => { retired = true; container.removeEventListener("hmb-sound-read-snapshot", read); };
}

