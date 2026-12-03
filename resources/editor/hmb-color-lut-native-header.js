/* HMB_COLOR_LUT_NATIVE_HEADER_PORTAL_V1
 * Inserted into the pinned editor bundle by the guarded local prototype tool.
 * React owns every portalled element; no native element is cloned or proxied.
 */
const hmbNativeStudioTypes = new Set([
  "HMBColorLUTLibrary", "HMBAgentLibrary", "HMBFinishLookLibrary",
  "HMBImageAssetLibrary", "HMBImageBash", "HMBImageGeneration",
  "HMBSeedanceGeneration", "HMBPromptLibrary", "HMBVideoPickerLibrary",
]);
const hmbNativeStudioWidgets = new Set([
  "HMBColorLUTLibraryWidget", "HMBAgentLibraryWidget", "HMBFinishLookLibraryWidget",
  "HMBImageAssetLibraryWidget", "HMBImageBashWidget", "HMBImageGenerationWidget",
  "HMBSeedanceGenerationWidget", "HMBPromptLibraryScopedBindingWidget", "HMBVideoPickerLibraryWidget",
]);
// Existing widgets retain their known UI behavior. New tools must explicitly
// opt in with metadata owned by this library; a name prefix alone is not proof
// that a third-party node supports this host UI contract. A new widget also
// supplies [data-hmb-color-lut-widget], its node-type marker, the identity/action
// slots and the existing header-ready/header-retire lifecycle events.
function hmbNativeStudioDeclaredContract(metadata) {
  const contract = metadata?.hmb_native_studio_ui;
  return metadata?.library === "HMB_GP_Production" && contract?.schema === "hmb-native-studio-ui"
    && contract?.version === 1 && typeof contract.node_type === "string" && !!contract.node_type
    && typeof contract.widget === "string" && !!contract.widget ? contract : null;
}
const hmbIsNativeStudioType = (nodeType, metadata = null) => typeof nodeType === "string"
  && (hmbNativeStudioTypes.has(nodeType) || hmbNativeStudioDeclaredContract(metadata)?.node_type === nodeType);
const hmbIsNativeStudioWidget = (widgetName, metadata = null) => typeof widgetName === "string"
  && (hmbNativeStudioWidgets.has(widgetName) || hmbNativeStudioDeclaredContract(metadata)?.widget === widgetName);
const hmbNativeStudioCollapsedWidth = 320;
const hmbNativeStudioCollapsedHeight = 64;
// Only HMB capsule transitions use the shorter native duration. Preserve the
// user's animation setting, native easing, push layout and roll-up duration.
const hmbNativeStudioCapsuleDurationMs = 200;
function hmbNativeStudioCapsuleDuration(node, settings) {
  const data = node?.data, metadata = data?.metadata;
  if (metadata?.library !== "HMB_GP_Production"
    || !hmbIsNativeStudioType(data?.node_type, metadata)
    || settings?.nodeAnimationEnabled !== true) return undefined;
  try {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return undefined;
    // The native interpolator divides by duration. One millisecond reaches its
    // final frame without a visible tween and avoids its zero-duration NaN.
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return 1;
  } catch { return undefined; }
  const requested = settings.nodeAnimationDurationMs;
  return Number.isFinite(requested) && requested >= 0
    ? Math.max(1, Math.min(hmbNativeStudioCapsuleDurationMs, requested)) : undefined;
}
const hmbNativeStudioViewMemory = new WeakMap();
const hmbNativeStudioRestoredViews = new WeakSet();
const hmbNativeStudioCompactDispatching = new WeakSet();
const hmbNativeStudioCollapseControllers = new WeakMap();
let hmbNativeStudioFlowEpoch = 0;
const hmbNativeDeletionPending = new Map();
const hmbNativeConnectionLibrary = "HMB_GP_Production";
const hmbNativeConnectionNotices = new Map();
function hmbNativeConnectionManaged(library) { return library === hmbNativeConnectionLibrary; }
const hmbNativePassiveHeaderTypes = new Set([
  "HMBImageAssetLibrary", "HMBSoundLibrary", "HMBVideoPickerLibrary", "HMBAnalysisAgent",
]);
function hmbNativeHeaderItems(nodeType, library, nativeItems) {
  if (!hmbNativeConnectionManaged(library)) return nativeItems || ["lock", "run", "startFlow"];
  return hmbNativePassiveHeaderTypes.has(nodeType) ? ["lock", "reset"] : ["lock", "reset", "run"];
}
const hmbNativeRebindPending = new Map();
async function hmbNativeRefreshConnections(nodeName) {
  const epoch = hmbNativeStudioFlowEpoch;
  if (hmbNativeRebindPending.get(nodeName) === epoch) return;
  hmbNativeRebindPending.set(nodeName, epoch);
  try {
    const scope = { node_name: nodeName };
    const snapshot = hmbNativeConnectionSnapshot(await Xd.request(
      "HMBGetNodeConnectionsRequest", scope, { timeoutMs: 10000 }), nodeName);
    if (epoch !== hmbNativeStudioFlowEpoch) return;
    if (snapshot.detached) {
      ig.info("연결을 다시 적용할 수 없습니다", { description: snapshot.details || "HMB Flow에서 연결을 확인해 주세요." });
      return;
    }
    if (snapshot.can_refresh !== true) {
      ig.info("다시 적용할 연결을 확인하세요", { description: snapshot.connections.length
        ? snapshot.details || "노드 잠금과 진행 중인 작업을 확인해 주세요." : "현재 연결된 소스가 없습니다." });
      return;
    }
    const accepted = hmbNativeConnectionSnapshot(await Xd.request("HMBManageNodeConnectionsRequest", {
      ...scope, operation: "refresh", expected_state_token: snapshot.state_token,
    }, { timeoutMs: 10000 }), nodeName);
    if (epoch === hmbNativeStudioFlowEpoch) {
      if (accepted.refresh_confirmed !== null) hmbNativeConnectionDirty();
      if (accepted.refresh_confirmed === false) {
        ig.warning("일부 입력의 재적용을 확인하지 못했습니다", { description: accepted.details });
      } else if (accepted.refresh_confirmed === null) {
        ig.info("현재 연결을 확인했습니다", { description: accepted.details });
      } else {
        ig.success("연결을 다시 적용했습니다");
      }
    }
  } catch (reason) {
    if (epoch === hmbNativeStudioFlowEpoch) {
      const description = vg(reason);
      if (/timed out|timeout/i.test(description)) hmbNativeConnectionDirty();
      ig.error("연결 재적용을 확인할 수 없습니다", { description });
    }
  } finally {
    if (hmbNativeRebindPending.get(nodeName) === epoch) hmbNativeRebindPending.delete(nodeName);
  }
}
function hmbNativeOpenFlowMap(event) {
  event.preventDefault();
  event.stopPropagation();
  const button = event.currentTarget;
  if (typeof button?.animate === "function") {
    const id = "hmb-flow-button-feedback";
    button.getAnimations().find(animation => animation.id === id)?.cancel();
    button.animate([
      { backgroundColor: "#285d4d", boxShadow: "inset 0 0 0 1px #a7efce", color: "#e9fff3", offset: 0 },
      { backgroundColor: "#285d4d", boxShadow: "inset 0 0 0 1px #a7efce", color: "#e9fff3", offset: 0.45 },
      {},
    ], { id, duration: 210, easing: "ease-out" });
  }
  const state = window.__hmbOpenFlowMap?.(button);
  if (state !== true && button?.ownerDocument) {
    hmbNativeFlowOpeningNotice(button.ownerDocument, state === "queued"
      ? "작업공간이 준비되면 HMB Flow가 열립니다."
      : "작업공간을 불러오는 중입니다. 샷이 열린 뒤 HMB Flow를 다시 눌러 주세요.");
  }
}
function hmbNativeFlowOpeningNotice(doc, message) {
  const id = "hmb-flow-opening-notice";
  let notice = doc.getElementById(id);
  if (!notice) {
    notice = doc.createElement("div");
    notice.id = id;
    notice.setAttribute("role", "status");
    doc.body.appendChild(notice);
  }
  notice.textContent = message;
  const view = doc.defaultView;
  view.clearTimeout(notice.hmbHideTimer);
  notice.hmbHideTimer = view.setTimeout(() => notice.remove(), 3200);
}
function hmbNativePrepareFlowButton(button) {
  const doc = button?.ownerDocument;
  const id = "hmb-flow-button-feedback-style";
  if (!doc?.head || doc.getElementById(id)) return;
  const style = doc.createElement("style");
  style.id = id;
  style.textContent = `
    #hmb-flow-opening-notice{position:fixed;z-index:10000;top:72px;left:50%;translate:-50% 0;max-width:calc(100vw - 24px);box-sizing:border-box;padding:8px 12px;border:1px solid #52756d;border-radius:6px;background:#20292d;color:#e9fff3;font:13px/1.4 system-ui,sans-serif;pointer-events:none}
    [data-hmb-flow-map-button]:focus-visible{outline:2px solid #a7efce;outline-offset:2px}
    [data-hmb-flow-map-button]:active,[data-hmb-flow-map-button][data-hmb-flow-key-pressed]{
      background-color:#285d4d;color:#e9fff3;box-shadow:inset 0 0 0 1px #a7efce;transform:translateY(1px) scale(.92)
    }
    @media(prefers-reduced-motion:reduce){
      [data-hmb-flow-map-button]:active,[data-hmb-flow-map-button][data-hmb-flow-key-pressed]{transform:none}
    }
  `;
  doc.head.appendChild(style);
}
function hmbNativeFlowKey(event) {
  if (event.key !== "Enter" && event.key !== " ") return;
  event.stopPropagation();
  if (event.type === "keyup") hmbNativeClearFlowKey(event);
  else if (event.repeat) event.preventDefault();
  else event.currentTarget.setAttribute("data-hmb-flow-key-pressed", "");
}
function hmbNativeClearFlowKey(event) {
  event.currentTarget.removeAttribute("data-hmb-flow-key-pressed");
}
function hmbNativeConnectionDeletionNotice(request, message) {
  if (typeof message !== "string" || !message.includes("HMB_DELETE_CONNECTED")) return false;
  const names = typeof request?.node_name === "string" ? [request.node_name]
    : Array.isArray(request?.node_names) ? request.node_names : [];
  if (!names.length) return false;
  const epoch = hmbNativeStudioFlowEpoch;
  const key = `${epoch}:${names.join("\n")}:${message}`;
  if ((hmbNativeConnectionNotices.get(key) || 0) + 1000 < Date.now()) {
    hmbNativeConnectionNotices.clear(); hmbNativeConnectionNotices.set(key, Date.now());
    ig.warning(request?.request_type === "ResetNodeToDefaultsRequest" ? "초기화할 수 없습니다" : "삭제할 수 없습니다",
      { description: message, duration: 6000 });
  }
  return true;
}
function hmbNativeConnectionActions(nodeName, library, actions, className, style) {
  if (!hmbNativeConnectionManaged(library) || !actions) return actions;
  const stop = event => event.stopPropagation();
  const button = (0, R.jsx)("button", { type: "button", "data-hmb-flow-map-button": nodeName,
    className: `${className || ""} nodrag`, title: "HMB Flow 연결 지도 열기", "aria-label": "HMB Flow 연결 지도 열기",
    ref: hmbNativePrepareFlowButton, onKeyDown: hmbNativeFlowKey, onKeyUp: hmbNativeFlowKey, onBlur: hmbNativeClearFlowKey,
    onPointerDown: stop, onDoubleClick: stop,
    onClick: hmbNativeOpenFlowMap,
    style: { ...style, width: 24, height: 24, padding: 3, display: "inline-flex", alignItems: "center",
      justifyContent: "center", flexShrink: 0, alignSelf: "center", cursor: "pointer" },
    children: (0, R.jsxs)("svg", { viewBox: "0 0 24 24", width: 17, height: 17, fill: "none",
      stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true,
      children: [(0, R.jsx)("path", { d: "M10 13a5 5 0 0 0 7.1 0l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7" }),
        (0, R.jsx)("path", { d: "M14 11a5 5 0 0 0-7.1 0l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7" })] }) }, "hmb-flow-map");
  return (0, S.cloneElement)(actions, { children: [button, actions.props.children] });
}
function hmbNativeConnectionSnapshot(value, nodeName) {
  if (!value || value.node_name !== nodeName || typeof value.state_token !== "string" || !value.state_token
    || typeof value.detached !== "boolean" || typeof value.can_disconnect !== "boolean"
    || typeof value.can_reconnect !== "boolean" || !Array.isArray(value.connections)
    || (value.can_refresh !== undefined && typeof value.can_refresh !== "boolean")
    || (value.refresh_confirmed != null && typeof value.refresh_confirmed !== "boolean")
    || (value.can_forget_missing !== undefined && typeof value.can_forget_missing !== "boolean")) {
    throw Error("연결 목록을 확인할 수 없습니다. 상태를 다시 확인해 주세요.");
  }
  for (const row of value.connections) {
    if (!row || !["wire", "remote"].includes(row.kind)
      || ["peer_name", "source_node_name", "target_node_name"].some(key => typeof row[key] !== "string")
      || !Array.isArray(row.shots)) throw Error("연결 목록 형식이 올바르지 않습니다.");
    for (const shot of row.shots) {
      if (!shot || typeof shot.name !== "string" || typeof shot.shot_uuid !== "string"
        || typeof shot.channel_uuid !== "string") throw Error("샷 연결 목록 형식이 올바르지 않습니다.");
    }
  }
  return value;
}
function hmbNativeConnectionDirty() {
  if (typeof kq !== "undefined") kq.getState().setDirty(true);
}
// HMB_DELETE_CONFIRM_BEGIN
async function hmbNativeConfirmLibraryDeletion(plan) {
  const nodes = plan?.nodes;
  if (!Array.isArray(nodes) || !nodes.length || nodes.some(n =>
    !n || ["image_asset", "video_picker", "sound"].includes(n.kind))) return false;
  const impact = {
    prompt: "이 인스턴스에 작성한 샷별 프롬프트와 전달 연결이 해제됩니다.",
    agent: "이 Agent의 지시와 분석 결과를 받아 쓰던 Generator의 연결이 해제됩니다.",
    seedance: "이 Generator의 생성 설정과 결과 출력 연결이 해제됩니다. 저장된 영상 파일은 보존됩니다.",
    ref_analysis: "이 분석 인스턴스의 참조 선택과 Prompt·Agent로 전달하던 결과 연결이 해제됩니다.",
    image_bash: "이 Image Bash의 캔버스 설정과 합성 결과를 전달하던 연결이 해제됩니다.",
    finish_look: "이 Finish Look의 샷별 룩 설정과 전달 연결이 해제됩니다."
  };
  const simple = nodes.every(n => ["image_generation", "color_lut"].includes(n.kind));
  const overlay = document.createElement("dialog");
  overlay.dataset.hmbDeleteConfirm = "";
  overlay.setAttribute("aria-label", "라이브러리 삭제 확인");
  overlay.style.cssText = "position:fixed;inset:50% auto auto 50%;transform:translate(-50%,-50%);margin:0;box-sizing:border-box;" +
    "width:min(440px,calc(100vw - 44px));max-height:76vh;overflow:auto;" +
    "border:1px solid #47534f;border-radius:12px;padding:23px;background:#202624;color:#eef4f0;" +
    "font:14px/1.5 'Malgun Gothic',system-ui,sans-serif;box-shadow:0 16px 65px #0009";
  const add = (tag,text,parent=overlay) => {
    const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
  };
  const title=add("h2", nodes.length===1 ? nodes[0].name+" 삭제할까요?" : "라이브러리 "+nodes.length+"개를 삭제할까요?");
  title.style.cssText="font-size:19px;margin:0 0 12px;overflow-wrap:anywhere";
  if (!simple || nodes.length>1) for (const node of nodes) {
    if (nodes.length>1) add("strong",node.name);
    if (["image_generation","color_lut"].includes(node.kind)) continue;
    add("p",impact[node.kind] || "이 노드의 작성값과 연결이 해제됩니다.").style.color="#d3ddd7";
    add("p",(node.shots?.length ? node.shots.join(" · ") : "연결된 샷 없음")).style.color="#a6c9b4";
    const rows = node.connections || [];
    if (rows.length) {
      const list = add("ul","");list.style.cssText="margin:0;padding:0;list-style:none";
      for(const row of rows) {
        const li=add("li",row.source+" → "+row.target,list);
        li.style.cssText="padding:5px 0;border-top:1px solid #36403b;overflow-wrap:anywhere";
        const detail=[row.kind==="remote"?"샷 바인딩":[row.source_port,row.target_port].filter(Boolean).join(" → "),
          (row.shots||[]).join(", ")].filter(Boolean).join(" · ");
        if(detail) add("small",detail,li).style.cssText="display:block;color:#aab9af";
      }
    } else add("p","해제할 연결 없음");
  }
  const actions=add("div","");actions.style.cssText="display:flex;justify-content:flex-end;gap:8px;margin-top:20px";
  const cancel=add("button","취소",actions),accept=add("button","삭제",actions);
  cancel.dataset.deleteCancel="";accept.dataset.deleteAccept="";
  cancel.type=accept.type="button";cancel.autofocus=true;
  for (const b of [cancel,accept]) b.style.cssText="color:#fff;background:#3b4641;border:1px solid #69736d;border-radius:6px;padding:6px 18px;cursor:pointer";
  accept.style.background="#853d40";accept.style.borderColor="#a35154";
  document.body.append(overlay);
  return new Promise(resolve => {
    function finish(answer){if(overlay.open)overlay.close();overlay.remove();resolve(answer);}
    cancel.onclick=()=>finish(false);accept.onclick=()=>finish(true);
    overlay.addEventListener("cancel",e=>{e.preventDefault();finish(false);},{once:true});
    overlay.addEventListener("close",()=>{overlay.remove();resolve(false);},{once:true});
    try {overlay.showModal();cancel.focus();} catch {finish(false);}
  });
}
// HMB_DELETE_CONFIRM_END
let hmbNativeDeletionHostCount = 0;
function hmbUseNativeDeletionGuardHost() {
  (0, S.useLayoutEffect)(() => {
    const root = typeof document === "undefined" ? null : document.documentElement;
    if (!root) return;
    hmbNativeDeletionHostCount += 1;
    root.setAttribute("data-hmb-native-deletion-guard", "engine-preflight");
    root.setAttribute("data-hmb-native-deletion-protection-version", "2");
    return () => {
      hmbNativeDeletionHostCount -= 1;
      if (!hmbNativeDeletionHostCount
        && root.getAttribute("data-hmb-native-deletion-guard") === "engine-preflight") {
        root.removeAttribute("data-hmb-native-deletion-guard");
      }
      if (!hmbNativeDeletionHostCount
        && root.getAttribute("data-hmb-native-deletion-protection-version") === "2") {
        root.removeAttribute("data-hmb-native-deletion-protection-version");
      }
    };
  }, []);
}
function hmbNativeStudioResetCollapseIntents() {
  hmbNativeStudioFlowEpoch += 1;
  hmbNativeDeletionPending.clear();
  hmbNativeConnectionNotices.clear();
}
function hmbNativeDeletionFinished(nodeName) {
  if (typeof nodeName === "string") hmbNativeDeletionPending.delete(nodeName);
}
// Every deletion entry point eventually reaches the controlled canvas change
// handler. Ask the engine to identify HMB library ownership (including future
// node types); never infer ownership from a node's display name or type prefix.
function hmbNativeGuardNodeDeletion(changes, nodes, apply) {
  const removals = changes.filter(change => change.type === "remove");
  if (!removals.length) { apply(changes); return; }
  const otherChanges = changes.filter(change => change.type !== "remove");
  if (otherChanges.length) apply(otherChanges);
  const names = [...new Set(removals.map(change => change.id))];
  const epoch = hmbNativeStudioFlowEpoch;
  const now = Date.now();
  if (names.some(name => (hmbNativeDeletionPending.get(name)?.until || 0) > now)) return;
  const operation = { epoch, until: now + 30000 };
  names.forEach(name => hmbNativeDeletionPending.set(name, operation));
  const release = () => names.forEach(name => {
    if (hmbNativeDeletionPending.get(name) === operation) hmbNativeDeletionPending.delete(name);
  });
  Promise.resolve().then(() => Xd.request("HMBCheckNodeDeletionRequest", { node_names: names, confirm_libraries: true }, { timeoutMs: 10000 }))
    .then(async result => {
      if (epoch !== hmbNativeStudioFlowEpoch) { release(); return; }
      if (result?.protection_ready !== true || result?.protection_version !== 2) {
        release();
        ig.warning("삭제 보호를 다시 시작해야 합니다", {
          description: result?.readiness_error || "HMB 삭제 보호 코드가 현재 엔진과 일치하지 않습니다. Override 업데이트 로그를 확인하고 작업을 저장한 뒤 Griptape를 완전히 종료하고 다시 시작하세요. 자동 적용 실패 또는 상태 확인 불가 시 HMB 업데이트 로그의 원인을 확인하세요. 노드와 결과는 유지됩니다.",
          duration: 8000,
        });
        return;
      }
      if (result?.can_delete !== true) {
        release();
        ig.warning("삭제할 수 없습니다", {
          description: result?.message || "연결을 해제한 뒤 삭제해 주세요.", duration: 6000,
        });
        return;
      }
      const libraryPlan = result.confirmation;
      if (libraryPlan?.nodes?.length) {
        operation.until = Number.POSITIVE_INFINITY;
        if (!result.check_token || !await hmbNativeConfirmLibraryDeletion(libraryPlan) || epoch !== hmbNativeStudioFlowEpoch) {
          release(); return;
        }
        const planned = new Set(libraryPlan.nodes.map(item => item.name));
        for (const name of names.filter(name => planned.has(name))) {
          if (epoch !== hmbNativeStudioFlowEpoch || hmbNativeDeletionPending.get(name) !== operation) {
            release(); return;
          }
          await Xd.request("HMBDeleteCheckedNodeRequest", {
            node_name: name, check_token: result.check_token, confirmed: true
          }, { timeoutMs: 10000 });
        }
        release();
        const remaining = removals.filter(change => !planned.has(change.id));
        if (remaining.length && epoch === hmbNativeStudioFlowEpoch) hmbNativeGuardNodeDeletion(remaining, nodes, apply);
        return;
      }
      // Older guarded engines may omit ownership details. In that case defer
      // every node's removal until its successful engine acknowledgement.
      const hmbNames = new Set(Array.isArray(result.hmb_node_names) ? result.hmb_node_names : names);
      const liveNames = new Set(nodes.map(node => node.id));
      if (!names.every(name => liveNames.has(name))) { release(); return; }
      apply(removals.map(change => hmbNames.has(change.id)
        ? { ...change, hmbGuardedDelete: true } : change));
      names.filter(name => !hmbNames.has(name)).forEach(hmbNativeDeletionFinished);
    })
    .catch(error => {
      release();
      if (epoch !== hmbNativeStudioFlowEpoch) return;
      ig.error("삭제를 확인할 수 없습니다", {
        description: typeof vg === "function" ? vg(error) : String(error), duration: 6000,
      });
    });
}
function hmbNativeStudioCurrentController(node) {
  const current = node && hmbNativeStudioCollapseControllers.get(node);
  return current?.epoch === hmbNativeStudioFlowEpoch ? current : null;
}
function hmbNativeStudioSavedSize(value) {
  return value?.version === 1 && Number.isFinite(value.width) && Number.isFinite(value.height)
    && value.width > 72 && value.height > 72
    && value.width <= 100000 && value.height <= 100000 ? value : null;
}
function hmbNativeStudioAccent(value) {
  const color = typeof value === "string" ? value.trim() : "";
  return /^#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(color)
    || /^rgba?\([0-9.,%\s/]+\)$/i.test(color) ? color : null;
}
function hmbNativeStudioCaptureFoldedStyles(node, current) {
  if (!node || !current || current.foldedStyles) return;
  current.foldedStyles = Object.fromEntries(["width", "height", "min-width", "min-height"].map(key =>
    [key, { value: node.style.getPropertyValue(key), priority: node.style.getPropertyPriority(key) }]));
  const selector = hmbNativeStudioCompactSurfaces[current.nodeType] || hmbNativeStudioHeaderSurfaces[current.nodeType];
  for (const surface of selector ? node.querySelectorAll(selector) : []) {
    if (!hmbNativeStudioVisible(surface, node)) continue;
    const style = node.ownerDocument.defaultView.getComputedStyle(surface);
    for (const variable of ["--shot-accent", "--hmb-shot-accent", "--active-shot-accent", "--ib-accent", "--ig-accent", "--cl-accent", "--hmb-accent", "--accent"]) {
      const accent = hmbNativeStudioAccent(style.getPropertyValue(variable));
      if (!accent) continue;
      current.accent = accent; node.style.setProperty("--hmb-native-capsule-accent", accent); break;
    }
    if (current.accent) break;
  }
}
function hmbNativeStudioRestoreFoldedStyles(node, current) {
  if (!node || !current?.foldedStyles) return;
  for (const [key, original] of Object.entries(current.foldedStyles)) {
    const value = node.style.getPropertyValue(key);
    const ownedValues = key.endsWith("width") ? [`${hmbNativeStudioCollapsedWidth}px`]
      : [`${hmbNativeStudioCollapsedHeight}px`, "48px"];
    if (node.style.getPropertyPriority(key) !== "important" || !ownedValues.includes(value)) continue;
    if (key.startsWith("min-") || original.priority === "important") {
      if (original.value) node.style.setProperty(key, original.value, original.priority);
      else node.style.removeProperty(key);
    } else node.style.setProperty(key, value);
  }
  current.foldedStyles = null;
}
const hmbNativeStudioCompactSurfaces = {
  HMBImageAssetLibrary: "[data-library-toggle-surface=header]",
  HMBVideoPickerLibrary: "[data-picker-toggle-surface=header]",
  HMBSoundLibrary: "[data-sound-toggle-surface=header]",
};
const hmbNativeStudioHeaderSurfaces = {
  HMBColorLUTLibrary: ".cl-head", HMBAgentLibrary: ".agent-topbar",
  HMBFinishLookLibrary: ".hmb-finish-look__topbar", HMBImageBash: ".hmb-image-bash-header__row",
  HMBImageGeneration: ".hmb-image-generation-header__row", HMBSeedanceGeneration: ".hmb-seedance-shot__row",
  HMBPromptLibrary: ".topbar",
};

function hmbNativeStudioNode(nodeName) {
  return typeof document === "undefined" ? null
    : document.querySelector(`.react-flow__node[data-id="${CSS.escape(nodeName)}"]`);
}
function hmbNativeStudioRecordCollapsed(nodeType, nodeName, collapsed, metadata = null) {
  if (!hmbIsNativeStudioType(nodeType, metadata)) return;
  const node = hmbNativeStudioNode(nodeName);
  if (!node) return;
  const current = hmbNativeStudioCurrentController(node);
  if (current) current.intent = collapsed;
}
// Repair only the legacy impossible combination of an expanded HMB node and
// the exact capsule dimensions, with a recorded expanded size. The node and
// live geometry are checked immediately before the partial metadata update.
function hmbNativeStudioRepairLegacySize(data, getNodes, updateNode) {
  const metadata = data?.metadata, size = metadata?.size, expanded = hmbNativeStudioSavedSize(metadata?.hmb_native_studio_expanded_size);
  if (!hmbIsNativeStudioType(data?.node_type, metadata) || data?.collapsed !== false || metadata?.rolledUp === true
    || size?.width !== hmbNativeStudioCollapsedWidth || size?.height !== hmbNativeStudioCollapsedHeight || !expanded
    || typeof getNodes !== "function" || typeof updateNode !== "function") return () => {};
  let cancelled = false, frame = null, attempts = 0; const epoch = hmbNativeStudioFlowEpoch;
  const same = live => !!live && live.id === data.node_name && live.data?.node_type === data.node_type && live.data?.collapsed === false
    && live.data?.metadata?.size?.width === hmbNativeStudioCollapsedWidth && live.data?.metadata?.size?.height === hmbNativeStudioCollapsedHeight
    && live.data?.metadata?.hmb_native_studio_expanded_size?.width === expanded.width
    && live.data?.metadata?.hmb_native_studio_expanded_size?.height === expanded.height && !live.resizing;
  const attempt = () => {
    if (cancelled || epoch !== hmbNativeStudioFlowEpoch) return;
    const live = getNodes().find(item => item.id === data.node_name);
    if (!same(live)) return;
    if (Number(live.width) !== expanded.width || Number(live.height) !== expanded.height) {
      if (++attempts < 6) frame = requestAnimationFrame(attempt); return;
    }
    Xd.request("SetNodeMetadataRequest", { node_name: data.node_name, metadata: { size: { width: expanded.width, height: expanded.height } } })
      .then(result => {
        if (cancelled || epoch !== hmbNativeStudioFlowEpoch || result?.succeeded === false) return;
        updateNode(data.node_name, latest => same(latest) && Number(latest.width) === expanded.width && Number(latest.height) === expanded.height
          ? { ...latest, data: { ...latest.data, metadata: { ...latest.data.metadata, size: { width: expanded.width, height: expanded.height } } } } : latest);
      }).catch(() => {});
  };
  frame = requestAnimationFrame(attempt);
  return () => { cancelled = true; if (frame !== null) cancelAnimationFrame(frame); };
}
function hmbUseNativeStudioCollapseState(data, collapsed, setCollapsed, rolledUp = false, animatedSize = null) {
  const owner = (0, S.useRef)({});
  const { updateNode, getNodes } = Nu();
  const epoch = hmbNativeStudioFlowEpoch;
  (0, S.useLayoutEffect)(() => hmbNativeStudioRepairLegacySize(data, getNodes, updateNode),
    [data.node_name, data.node_type, data.collapsed, data.metadata?.rolledUp, data.metadata?.size?.width, data.metadata?.size?.height,
      data.metadata?.hmb_native_studio_expanded_size?.width, data.metadata?.hmb_native_studio_expanded_size?.height, getNodes, updateNode, epoch]);
  (0, S.useLayoutEffect)(() => {
    if (!hmbIsNativeStudioType(data.node_type, data.metadata)) return;
    const node = hmbNativeStudioNode(data.node_name);
    if (!node) return;
    // Shell styling belongs to the HMB node, not to asynchronous widget slots.
    // Layout effects run before paint; a retiring/reloading portal may fall
    // back to native controls without revealing the stock rectangular frame.
    node.setAttribute("data-hmb-native-studio-shell", "active");
    hmbInstallColorLUTUnifiedFrame(node.ownerDocument);
    if (collapsed) node.setAttribute("data-hmb-native-icon-layout", "active");
    else node.removeAttribute("data-hmb-native-icon-layout");
    if (animatedSize) node.setAttribute("data-hmb-native-fold-transition", "active");
    else node.removeAttribute("data-hmb-native-fold-transition");
    if (!collapsed && rolledUp) node.setAttribute("data-hmb-native-rollup-layout", "active");
    else node.removeAttribute("data-hmb-native-rollup-layout");
    let current = hmbNativeStudioCollapseControllers.get(node);
    if (!current || current.owner !== owner.current || current.epoch !== epoch) {
      current = { owner: owner.current, epoch, nodeType: data.node_type, metadata: data.metadata, intent: null,
        accent: hmbNativeStudioAccent(data.metadata?.hmb_native_studio_capsule_accent),
        expandedSize: data.collapsed ? hmbNativeStudioSavedSize(data.metadata?.hmb_native_studio_expanded_size) : null,
        rolledUp: !!data.metadata?.rolledUp,
        rollupSize: data.metadata?.rolledUp ? hmbNativeStudioSavedSize(data.metadata?.hmb_native_studio_rollup_size) : null };
      hmbNativeStudioCollapseControllers.set(node, current);
    }
    current.metadata = data.metadata;
    current.animating = !!animatedSize;
    node.style.setProperty("--hmb-native-capsule-accent", current.accent || "#73517e");
    const wanted = typeof current.intent === "boolean" ? current.intent : data.collapsed;
    if (typeof wanted === "boolean" && wanted !== collapsed) setCollapsed(wanted);
    // A late native reconstruct must not undo this mounted node's explicit
    // arrow selection. Match only the native presentation flag, preserving
    // every parameter, result, binding and metadata field in the live node.
    if (typeof current.intent === "boolean" && data.collapsed !== wanted) {
      updateNode(data.node_name, live => hmbNativeStudioFlowEpoch === epoch && node.isConnected
        && hmbNativeStudioCollapseControllers.get(node) === current && current.intent === wanted
        && live.id === data.node_name && live.data?.node_type === data.node_type
        && live.data.collapsed !== wanted ? { ...live, data: { ...live.data, collapsed: wanted } } : live);
    }
    if (data.metadata?.synthetic_diagnostic === true) {
      node.setAttribute("data-hmb-native-collapse-local", String(collapsed));
      node.setAttribute("data-hmb-native-collapse-prop", String(data.collapsed));
      node.setAttribute("data-hmb-native-collapse-metadata", String(data.metadata?.collapsed));
      node.setAttribute("data-hmb-native-collapse-intent", String(current.intent));
    }
  }, [data.node_type, data.metadata?.library, data.metadata?.hmb_native_studio_ui, data.node_name, data.collapsed, data.metadata?.collapsed,
    data.metadata?.synthetic_diagnostic, collapsed, rolledUp, animatedSize, setCollapsed, updateNode, epoch]);
  (0, S.useEffect)(() => {
    if (!hmbIsNativeStudioType(data.node_type, data.metadata) && data.collapsed !== void 0 && data.collapsed !== collapsed) setCollapsed(data.collapsed);
  }, [data.node_type, data.metadata?.library, data.metadata?.hmb_native_studio_ui, data.collapsed]);
  (0, S.useLayoutEffect)(() => {
    if (!hmbIsNativeStudioType(data.node_type, data.metadata)) return;
    const node = hmbNativeStudioNode(data.node_name), current = hmbNativeStudioCurrentController(node);
    if (!node || !current) return;
    if (!collapsed && !rolledUp) { hmbNativeStudioRestoreFoldedStyles(node, current); return; }
    hmbNativeStudioCaptureFoldedStyles(node, current);
    const force = () => {
      // Native MAr owns interpolated dimensions until its completion callback.
      // A fixed width/height here would oppose each native animation frame and
      // feed a second size back through ReactFlow's controlled node store.
      const dimensions = collapsed ? { ...(!animatedSize ? { width: `${hmbNativeStudioCollapsedWidth}px`, height: `${hmbNativeStudioCollapsedHeight}px` } : {}),
        "min-width": `${hmbNativeStudioCollapsedWidth}px`, "min-height": `${hmbNativeStudioCollapsedHeight}px` }
        : { ...(!animatedSize ? { height: "48px" } : {}), "min-height": "48px" };
      for (const [key, value] of Object.entries(dimensions)) {
        if (node.style.getPropertyValue(key) !== value || node.style.getPropertyPriority(key) !== "important") node.style.setProperty(key, value, "important");
      }
    };
    force();
    // Passive raw-widget cleanup may restore an old inline !important compact
    // size after native layout. Enforce only this mounted folded presentation.
    const observer = new MutationObserver(force);
    observer.observe(node, { attributes: true, attributeFilter: ["style"] });
    return () => observer.disconnect();
  }, [data.node_type, data.metadata?.library, data.metadata?.hmb_native_studio_ui, data.node_name, collapsed, rolledUp, animatedSize, epoch]);
  (0, S.useLayoutEffect)(() => () => {
    if (!hmbIsNativeStudioType(data.node_type, data.metadata)) return;
    const node = hmbNativeStudioNode(data.node_name);
    if (node && hmbNativeStudioCollapseControllers.get(node)?.owner === owner.current) {
      hmbNativeStudioRestoreFoldedStyles(node, hmbNativeStudioCollapseControllers.get(node));
      node.removeAttribute("data-hmb-native-icon-layout");
      node.removeAttribute("data-hmb-native-rollup-layout");
      node.removeAttribute("data-hmb-native-fold-transition");
      node.removeAttribute("data-hmb-native-studio-shell");
      node.style.removeProperty("--hmb-native-capsule-accent");
      hmbNativeStudioCollapseControllers.delete(node);
      for (const suffix of ["local", "prop", "metadata", "intent"]) node.removeAttribute(`data-hmb-native-collapse-${suffix}`);
    }
  }, [data.node_type, data.metadata?.library, data.metadata?.hmb_native_studio_ui, data.node_name]);
}
function hmbNativeStudioVisible(element, node) {
  if (!element?.isConnected || !element.getClientRects().length) return false;
  const view = element.ownerDocument.defaultView;
  for (let current = element; current && current !== node; current = current.parentElement) {
    const style = view.getComputedStyle(current);
    if (style.display === "none" || style.visibility !== "visible" || Number(style.opacity) === 0) return false;
  }
  return true;
}
function hmbNativeStudioView(nodeType, node) {
  const selector = hmbNativeStudioCompactSurfaces[nodeType];
  if (!selector || !node) return null;
  for (const surface of node.querySelectorAll(selector)) {
    if (!hmbNativeStudioVisible(surface, node)) continue;
    const root = surface.closest(nodeType === "HMBImageAssetLibrary" ? ".hmb-image-assets"
      : nodeType === "HMBVideoPickerLibrary" ? ".hmbvp" : ".hmb-sound");
    const compact = nodeType === "HMBImageAssetLibrary" ? root?.dataset.libraryCompact === "true"
      : nodeType === "HMBVideoPickerLibrary" ? root?.dataset.pickerView === "compact"
      : root?.dataset.soundView === "compact";
    return { surface, view: compact ? "compact" : "expanded" };
  }
  return null;
}
function hmbNativeStudioToggleCompact(nodeType, nodeName, fallback) {
  return () => {
    const node = hmbNativeStudioNode(nodeName), current = hmbNativeStudioView(nodeType, node);
    if (!current) { fallback?.(); return; }
    if (hmbNativeStudioCompactDispatching.has(node)) return;
    hmbNativeStudioCompactDispatching.add(node);
    try {
      current.surface.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true }));
    } finally { hmbNativeStudioCompactDispatching.delete(node); }
  };
}
function hmbNativeStudioDoubleClick(nodeType, nodeName, fallback, metadata = null) {
  if (!hmbIsNativeStudioType(nodeType, metadata)) return fallback;
  // Only existing product compact views toggle from a header double click.
  // A HMB node without that view must not expose native rollup as a substitute.
  return hmbNativeStudioCompactSurfaces[nodeType]
    ? hmbNativeStudioToggleCompact(nodeType, nodeName) : undefined;
}
function hmbNativeStudioCollapseMetadata(node, collapsed, maintainWidth) {
  const nodeType = node?.data?.node_type;
  if (!hmbIsNativeStudioType(nodeType, node?.data?.metadata)) return {};
  const root = hmbNativeStudioNode(node.id), controller = hmbNativeStudioCurrentController(root);
  if (maintainWidth) return { hmb_native_studio_rollup_size: controller?.rollupSize || null };
  const savedSize = node?.data?.metadata?.size, expanded = controller?.expandedSize, target = controller?.geometryTarget;
  // A restore can otherwise persist collapsed:false alongside the old capsule
  // size. Correct only a known capsule-to-expanded transition; a manual size
  // or a width-preserving rollup remains owned by the native editor.
  const restoringCapsule = !collapsed && !maintainWidth && savedSize?.width === hmbNativeStudioCollapsedWidth
    && savedSize?.height === hmbNativeStudioCollapsedHeight && expanded && target
    && target.newWidth === expanded.width && target.newHeight === expanded.height;
  const result = { hmb_native_studio_expanded_size: expanded || null,
    hmb_native_studio_rollup_size: controller?.rollupSize || null,
    ...(restoringCapsule ? { size: { width: expanded.width, height: expanded.height } } : {}),
    ...(controller?.accent ? { hmb_native_studio_capsule_accent: controller.accent } : {}) };
  if (!hmbNativeStudioCompactSurfaces[nodeType]) return result;
  if (!collapsed) return { ...result, hmb_native_studio_view: null };
  const current = hmbNativeStudioView(nodeType, root);
  if (!current) return result;
  const record = { version: 1, view: current.view };
  hmbNativeStudioViewMemory.set(root, { ...record, pending: true });
  return { ...result, hmb_native_studio_view: record };
}
function hmbNativeStudioRestoreView(nodeType, node, hint) {
  if (!hmbNativeStudioCompactSurfaces[nodeType] || !node) return;
  const memory = hmbNativeStudioViewMemory.get(node);
  const wanted = memory?.pending ? memory : !hmbNativeStudioRestoredViews.has(node) && hint;
  if (wanted?.version !== 1 || !["compact", "expanded"].includes(wanted.view)) return;
  const current = hmbNativeStudioView(nodeType, node);
  if (!current) return;
  hmbNativeStudioRestoredViews.add(node);
  hmbNativeStudioViewMemory.set(node, { ...wanted, pending: false });
  if (current.view !== wanted.view) hmbNativeStudioToggleCompact(nodeType, node.getAttribute("data-id"))();
}
function hmbNativeStudioConstructedNode(node) {
  if (!hmbIsNativeStudioType(node?.data?.node_type, node?.data?.metadata) || node.type === "GroupNode") return node;
  const metadata = node.data.metadata || {};
  if (node.data.collapsed) return { ...node, width: hmbNativeStudioCollapsedWidth, height: hmbNativeStudioCollapsedHeight,
    data: { ...node.data, hmb_native_studio_restore_view: metadata.hmb_native_studio_view || null } };
  const expanded = hmbNativeStudioSavedSize(metadata.hmb_native_studio_expanded_size);
  if (metadata.collapsed === false && metadata.rolledUp !== true && expanded
    && metadata.size?.width === hmbNativeStudioCollapsedWidth && metadata.size?.height === hmbNativeStudioCollapsedHeight) {
    return { ...node, width: expanded.width, height: expanded.height };
  }
  return node;
}
function hmbNativeStudioDimensions(nodeType, collapsed, maintainWidth, width, height, metadataSize, restoreHeight, nodeName, metadata = null) {
  if (!hmbIsNativeStudioType(nodeType, metadata)) return Tjr(collapsed, maintainWidth, width, height, metadataSize, restoreHeight);
  const node = hmbNativeStudioNode(nodeName), current = hmbNativeStudioCurrentController(node);
  const size = hmbNativeStudioSavedSize({ version: 1, width: Number(width), height: Number(height) });
  if (maintainWidth) {
    if (current) {
      if (collapsed) hmbNativeStudioCaptureFoldedStyles(node, current);
      current.rolledUp = collapsed;
      if (collapsed && size) current.rollupSize = size;
    }
    const restored = restoreHeight ?? current?.rollupSize?.height;
    const target = Tjr(collapsed, true, width, height, metadataSize, restored);
    if (current && !collapsed) current.geometryTarget = target;
    return target;
  }
  if (collapsed) {
    if (current) {
      hmbNativeStudioCaptureFoldedStyles(node, current);
      if (size) current.expandedSize = size;
      else if (current.rollupSize) current.expandedSize = current.rollupSize;
      current.rolledUp = false;
    }
    return { newWidth: hmbNativeStudioCollapsedWidth, newHeight: hmbNativeStudioCollapsedHeight };
  }
  const target = current?.expandedSize ? { newWidth: current.expandedSize.width, newHeight: current.expandedSize.height }
    : Tjr(collapsed, maintainWidth, width, height, metadataSize, restoreHeight);
  if (current) current.geometryTarget = target;
  return target;
}
function hmbNativeStudioFolded(node) {
  if (!hmbIsNativeStudioType(node?.data?.node_type, node?.data?.metadata)) return false;
  const root = hmbNativeStudioNode(node.id), current = hmbNativeStudioCurrentController(root);
  return !!(node.data.collapsed || node.data.metadata?.rolledUp || current?.intent === true || current?.rolledUp);
}
function hmbNativeStudioSuppressInitialSize(node, dimensions) {
  if (!hmbIsNativeStudioType(node?.data?.node_type, node?.data?.metadata)) return false;
  if (hmbNativeStudioFolded(node)) return true;
  const root = hmbNativeStudioNode(node.id), current = hmbNativeStudioCurrentController(root);
  if (!current?.geometryTarget) return false;
  if (Math.abs(Number(dimensions?.width) - current.geometryTarget.newWidth) > 1
    || Math.abs(Number(dimensions?.height) - current.geometryTarget.newHeight) > 1) return true;
  current.geometryTarget = null;
  return false;
}
function hmbNativeStudioCollapsedMeasuredNode(node) {
  const hmb = hmbIsNativeStudioType(node?.data?.node_type, node?.data?.metadata);
  const current = hmb ? hmbNativeStudioCurrentController(hmbNativeStudioNode(node.id)) : null;
  if (current?.animating) return node;
  const size = hmb ? hmbNativeStudioCollapsedWidth : 300;
  const height = hmb ? hmbNativeStudioCollapsedHeight : 48;
  if (hmb && node.width === size && node.height === height
    && node.measured?.width === size && node.measured?.height === height) return node;
  return { ...node, width: size, height, measured: { width: size, height } };
}
function hmbNativeStudioCollapsedMeasuredNodes(nodes, ids) {
  let changed = false;
  const next = nodes.map(node => {
    const result = ids.has(node.id) && node.data?.collapsed === true ? hmbNativeStudioCollapsedMeasuredNode(node) : node;
    if (result !== node) changed = true;
    return result;
  });
  return changed ? next : nodes;
}
function hmbNativeStudioOutgoingMetadata(nodeName, metadata) {
  const current = hmbNativeStudioCurrentController(hmbNativeStudioNode(nodeName));
  if (!current || !hmbIsNativeStudioType(current.nodeType, current.metadata)) return metadata;
  // Native geometry/position persistence spreads an older metadata snapshot.
  // Its dimensions remain original, but it cannot undo the latest view action.
  return { ...metadata,
    ...(typeof current.intent === "boolean" ? { collapsed: current.intent } : {}),
    ...(typeof current.rolledUp === "boolean" ? { rolledUp: current.rolledUp } : {}),
    ...(current.expandedSize ? { hmb_native_studio_expanded_size: current.expandedSize } : {}),
    ...(current.rollupSize ? { hmb_native_studio_rollup_size: current.rollupSize } : {}),
    ...(current.accent ? { hmb_native_studio_capsule_accent: current.accent } : {}) };
}
function hmbNativeStudioNodeStyle(nodeType, animatedSize, collapsed, minHeight, minWidth, locked, rolledUp, metadata = null) {
  const original = Sjr(animatedSize, collapsed, minHeight, minWidth, locked, rolledUp);
  if (!hmbIsNativeStudioType(nodeType, metadata)) return original;
  if (collapsed && !animatedSize) return { ...original, width: hmbNativeStudioCollapsedWidth, height: hmbNativeStudioCollapsedHeight,
    minWidth: hmbNativeStudioCollapsedWidth, minHeight: hmbNativeStudioCollapsedHeight, overflow: "visible" };
  // Keep native dimensions, animation overflow, locked opacity and error state.
  // These visual defaults are present in the first React commit, before a
  // widget mounts or a header-ready/retire event can change portal ownership.
  return { ...original, background: "#0b111b", borderRadius: 24, boxShadow: "none" };
}
function hmbNativeStudioCollapsedHeader(nodeName, icon, headerStyle, expand, locked, error) {
  const restore = event => { event.preventDefault(); event.stopPropagation(); expand?.(); };
  return (0, R.jsxs)("div", { "data-hmb-native-icon-header": true, "data-hmb-native-capsule": "soft-link-02",
    className: "hmb-native-capsule", role: "button", tabIndex: 0, "aria-label": `Expand ${nodeName}`,
    "aria-description": "Double Click to Unlock. Enter or Space also restores this view.",
    title: `${nodeName}${locked ? " · Locked" : ""}${error ? " · Error" : ""}`,
    onDoubleClick: restore,
    onKeyDown: event => { if (!event.repeat && ["Enter", " "].includes(event.key)) restore(event); },
    style: { width: hmbNativeStudioCollapsedWidth, height: hmbNativeStudioCollapsedHeight,
      boxSizing: "border-box", position: "relative", isolation: "isolate", display: "flex", alignItems: "center",
      gap: 10, padding: 5, borderRadius: 999, overflow: "hidden", userSelect: "none", cursor: "grab",
      background: "linear-gradient(125deg,color-mix(in srgb,var(--hmb-native-capsule-accent,#73517e) 29%,#243040),#394253 53%,#303e50)",
      border: "1px solid #e1d6ed45", boxShadow: "inset 0 1px 1px #ffffff25,inset 0 -1px 1px #00000028,0 8px 20px #02060c44" },
    children: [(0, R.jsx)("span", { "data-hmb-capsule-disc": true, "aria-hidden": true,
      style: { flex: "0 0 52px", width: 52, height: 52, borderRadius: "50%", boxSizing: "border-box",
        display: "grid", placeItems: "center", pointerEvents: "none", color: "var(--hmb-native-capsule-accent,#73517e)",
        background: "linear-gradient(150deg,#fff,#ebedf3 65%,#cbd1dd)", border: "1px solid #ffffffbf",
        boxShadow: "0 3px 10px #0609173d,inset 0 1px 2px white" },
      children: (0, R.jsx)("svg", { "data-hmb-soft-link-icon": "02", viewBox: "0 0 64 64", fill: "none", stroke: "currentColor",
        strokeWidth: 3.4, strokeLinecap: "round", strokeLinejoin: "round", width: 36, height: 36,
        children: (0, R.jsxs)("g", { transform: "rotate(-36 32 32)", children: [
          (0, R.jsx)("rect", { x: 8, y: 22, width: 30, height: 20, rx: 10 }),
          (0, R.jsx)("rect", { x: 26, y: 22, width: 30, height: 20, rx: 10 })] }) }) }),
    (0, R.jsx)("span", { "data-hmb-capsule-label": true,
      style: { flex: 1, minWidth: 0, paddingRight: 12, whiteSpace: "nowrap", pointerEvents: "none",
        textAlign: "center", fontFamily: '"Segoe UI",sans-serif', fontSize: 17, fontWeight: 300,
        letterSpacing: ".15px", lineHeight: 1.2, color: "#f2ecf7e8", textShadow: "0 1px 2px #00000025" },
      children: "Double Click to Unlock" })] });
}

function hmbBindNativeSoundSnapshot(container, nodeName, isCurrent) {
  const node = container.closest(".react-flow__node[data-id]");
  let retired = false;
  const live = () => !retired && isCurrent() && container.isConnected && node?.isConnected
    && node.getAttribute("data-id") === nodeName && container.closest(".react-flow__node[data-id]") === node;
  const read = async event => {
    const { expectedStreamId, receive } = event.detail || {};
    if (event.target !== container || !live() || typeof receive !== "function"
      || typeof expectedStreamId !== "string" || expectedStreamId.length > 128) return;
    const session = Xd.getSessionId?.();
    if (typeof session !== "string" || !session) return;
    const epoch = hmbNativeStudioFlowEpoch;
    try {
      // Keep the editor's native session and request correlation. The node
      // name is the verified owner above, never an argument from the widget.
      const reply = await Xd.request("HMBGetSoundUISnapshotRequest", { node_name: nodeName,
        ...(expectedStreamId ? { expected_stream_id: expectedStreamId } : {}) }, { timeoutMs: 5000 });
      if (!live() || epoch !== hmbNativeStudioFlowEpoch || session !== Xd.getSessionId?.()
        || reply?.node_name !== nodeName || reply.altered_workflow_state !== false) return;
      const snapshot = reply.snapshot, stream = snapshot?.__hmb_sound_transport?.stream_id;
      if (!snapshot || (expectedStreamId && stream !== expectedStreamId)) return;
      receive(snapshot);
    } catch { /* The widget owns bounded read retries and their status. */ }
  };
  container.addEventListener("hmb-sound-read-snapshot", read);
  return () => { retired = true; container.removeEventListener("hmb-sound-read-snapshot", read); };
}

function hmbUseColorLUTNativeHeader(nodeType, nodeName, hostExpanded, doubleClick, restoreView, collapsed = false, metadata = null) {
  const [slots, setSlots] = (0, S.useState)(null);
  const current = (0, S.useRef)(null);
  const refreshNodeGeometry = FEr();
  const eligible = hmbIsNativeStudioType(nodeType, metadata) && hostExpanded;
  const valid = (candidate) => {
    if (!candidate?.container?.isConnected || !candidate.identity?.isConnected || !candidate.actions?.isConnected) return false;
    const node = candidate.container.closest?.(".react-flow__node");
    // Every HMB header receives the document-wide ready event. Reject another
    // node's slots before style/rect reads so mounting N nodes does not measure
    // every header N times. Do not cache visibility: measurement copies can be
    // promoted into the visible widget after a native fold/restore.
    if (node?.getAttribute("data-id") !== nodeName
      || !candidate.container.matches?.("[data-hmb-color-lut-widget]")
      || (!candidate.container.hasAttribute("data-hmb-native-node-type")
        ? nodeType !== "HMBColorLUTLibrary" : candidate.container.getAttribute("data-hmb-native-node-type") !== nodeType)
      || !candidate.container.contains(candidate.identity) || !candidate.container.contains(candidate.actions)) return false;
    const view = candidate.container.ownerDocument.defaultView;
    // The native collapsed-parameter footer also mounts a live YTr under
    // opacity:0. Visibility/getClientRects alone accepts that measurement copy
    // and moves the only native controls into an unclickable footer.
    for (let element = candidate.container; element && element !== node; element = element.parentElement) {
      const style = view.getComputedStyle(element);
      if (style.visibility !== "visible" || style.display === "none" || Number(style.opacity) === 0) return false;
    }
    return !!candidate.container.getClientRects().length;
  };
  const notify = (container, active) => {
    container?.dispatchEvent?.(new CustomEvent("hmb-color-lut-header-state", { detail: { active } }));
  };
  (0, S.useLayoutEffect)(() => {
    if (!hmbIsNativeStudioType(nodeType, metadata)) return;
    let cancelled = false, frame = null, attempts = 0, releaseSoundRead = null;
    const ownsSound = nodeType === "HMBSoundLibrary"
      && hmbNativeStudioDeclaredContract(metadata)?.widget === "HMBSoundLibraryWidget";
    const discover = (container) => {
      if (cancelled || !container) return false;
      const candidate = { container,
        identity: container.querySelector?.("[data-hmb-native-identity]"),
        actions: container.querySelector?.("[data-hmb-native-actions]") };
      if (!valid(candidate)) return false;
      const replaced = current.current?.container !== container;
      if (replaced) notify(current.current?.container, false);
      current.current = candidate;
      if (ownsSound && replaced) {
        releaseSoundRead?.();
        releaseSoundRead = hmbBindNativeSoundSnapshot(container, nodeName,
          () => !cancelled && current.current?.container === container);
      }
      setSlots(previous => previous?.container === container && previous.identity === candidate.identity
        && previous.actions === candidate.actions ? previous : candidate);
      return true;
    };
    const ready = (event) => discover(event.detail?.container);
    const retire = (event) => {
      if (event.detail?.container !== current.current?.container) return;
      releaseSoundRead?.(); releaseSoundRead = null;
      notify(current.current.container, false); current.current = null; setSlots(null);
    };
    const initial = () => {
      if (cancelled) return;
      const node = document.querySelector(`.react-flow__node[data-id="${CSS.escape(nodeName)}"]`);
      for (const container of node?.querySelectorAll("[data-hmb-color-lut-widget]") || []) {
        if (discover(container)) break;
      }
      if (!valid(current.current) && ++attempts < 6) frame = requestAnimationFrame(initial);
    };
    document.addEventListener("hmb-color-lut-header-ready", ready);
    document.addEventListener("hmb-color-lut-header-retire", retire);
    initial();
    return () => {
      cancelled = true;
      if (frame !== null) cancelAnimationFrame(frame);
      document.removeEventListener("hmb-color-lut-header-ready", ready);
      document.removeEventListener("hmb-color-lut-header-retire", retire);
      releaseSoundRead?.();
      notify(current.current?.container, false); current.current = null;
    };
  }, [nodeType, nodeName, metadata?.library, metadata?.hmb_native_studio_ui?.schema,
    metadata?.hmb_native_studio_ui?.version, metadata?.hmb_native_studio_ui?.node_type, metadata?.hmb_native_studio_ui?.widget]);
  const active = !!eligible && valid(slots);
  (0, S.useLayoutEffect)(() => {
    // ReactFlow may reuse a node DOM shell while opening a saved Workflow.
    // Re-arm only a real icon-collapse cycle, never a normal props refresh or
    // native width-preserving rollup. A freshly captured current view wins.
    if (!collapsed || !hmbNativeStudioCompactSurfaces[nodeType]) return;
    const node = hmbNativeStudioNode(nodeName);
    if (!node) return;
    hmbNativeStudioRestoredViews.delete(node);
    if (!hmbNativeStudioViewMemory.get(node)?.pending && restoreView?.version === 1
      && ["compact", "expanded"].includes(restoreView.view)) {
      hmbNativeStudioViewMemory.set(node, { ...restoreView, pending: true });
    }
  }, [nodeType, nodeName, collapsed, restoreView]);
  (0, S.useLayoutEffect)(() => {
    if (!active || !slots?.container) return;
    const container = slots.container, node = container.closest(".react-flow__node");
    hmbNativeStudioRestoreView(nodeType, node, restoreView);
    const selector = hmbNativeStudioHeaderSurfaces[nodeType];
    if (!selector || !doubleClick || !hmbNativeStudioCompactSurfaces[nodeType]) return;
    const onDoubleClick = event => {
      const target = event.target;
      if (target?.closest?.("[data-hmb-native-identity],[data-hmb-native-actions],button,input,select,textarea,label,a,[contenteditable=true]")) return;
      if (!target?.closest?.(selector)) return;
      event.preventDefault(); event.stopPropagation(); doubleClick();
    };
    container.addEventListener("dblclick", onDoubleClick);
    return () => container.removeEventListener("dblclick", onDoubleClick);
  }, [slots, active, nodeType, doubleClick, restoreView]);
  (0, S.useLayoutEffect)(() => {
    if (!slots?.container) return;
    notify(slots.container, active);
    return () => notify(slots.container, false);
  }, [slots, active]);
  (0, S.useLayoutEffect)(() => {
    const node = slots?.container?.closest?.(".react-flow__node");
    if (!active || !node) return;
    hmbInstallColorLUTUnifiedFrame(node.ownerDocument);
    node.setAttribute("data-hmb-color-lut-native-layout", "active");
    // Use the editor's own coalesced ReactFlow geometry refresh. Handle IDs,
    // contexts, drag/reconnect callbacks and engine connections stay native.
    refreshNodeGeometry(nodeName);
    return () => {
      node.removeAttribute("data-hmb-color-lut-native-layout");
      refreshNodeGeometry(nodeName);
    };
  }, [slots, active, nodeName, refreshNodeGeometry]);
  return { ...slots, active };
}

function hmbInstallColorLUTUnifiedFrame(doc) {
  if (doc.getElementById("hmb-color-lut-unified-frame-v1")) return;
  const style = doc.createElement("style");
  style.id = "hmb-color-lut-unified-frame-v1";
  style.textContent = `
.react-flow__node[data-hmb-native-icon-layout=active]{min-width:${hmbNativeStudioCollapsedWidth}px!important;min-height:${hmbNativeStudioCollapsedHeight}px!important}
.react-flow__node[data-hmb-native-icon-layout=active]:not([data-hmb-native-fold-transition]){width:${hmbNativeStudioCollapsedWidth}px!important;height:${hmbNativeStudioCollapsedHeight}px!important}
.react-flow__node[data-hmb-native-rollup-layout=active]{min-height:48px!important}
.react-flow__node[data-hmb-native-rollup-layout=active]:not([data-hmb-native-fold-transition]){height:48px!important}
.hmb-native-capsule:focus-visible{outline:2px solid var(--hmb-native-capsule-accent,#c9a8d4);outline-offset:4px}
.react-flow__node[data-hmb-native-studio-shell=active]:not([data-hmb-native-icon-layout=active])>div{background:#0b111b!important;border-radius:24px!important;box-shadow:none!important}
.react-flow__node[data-hmb-native-studio-shell=active]:not([data-hmb-native-icon-layout=active])>div .group[class~="h-[48px]"]{background:#0b111b!important;border-radius:22px 22px 0 0!important;box-shadow:none!important}
.react-flow__node[data-hmb-color-lut-native-layout=active]>div{background:#0b111b!important;border:1px solid #273241;border-radius:24px!important;box-shadow:none!important;overflow:visible!important}
.react-flow__node[data-hmb-color-lut-native-layout=active].selected>div{border-color:#51637d}
.react-flow__node[data-hmb-color-lut-native-layout=active] .bg-card{background:transparent!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] .hmb-color-lut{border:0!important;border-radius:0!important;box-shadow:none!important;background:transparent!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] [data-handleid=exec_in]{left:12px!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] [data-handleid=exec_out]{right:12px!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] [data-handleid=video_url]{right:10px!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__handle-left:not([data-handleid=exec_in]){left:10px!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__handle-right:not([data-handleid=exec_out]){right:10px!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__handle{z-index:8!important}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__resize-control{opacity:0!important;background:transparent!important;border-color:transparent!important;box-shadow:none!important;z-index:6}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__resize-control.line:is(.left,.right){width:10px}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__resize-control.line:is(.top,.bottom){height:10px}
.react-flow__node[data-hmb-color-lut-native-layout=active] .react-flow__resize-control.handle{width:16px;height:16px}
`;
  doc.head.appendChild(style);
}

function hmbUseColorLUTFrameActive(nodeType, nodeName, metadata = null) {
  const [active, setActive] = (0, S.useState)(false);
  (0, S.useLayoutEffect)(() => {
    if (!hmbIsNativeStudioType(nodeType, metadata)) { setActive(false); return; }
    const node = document.querySelector(`.react-flow__node[data-id="${CSS.escape(nodeName)}"]`);
    if (!node) return;
    const sync = () => {
      const next = node.getAttribute("data-hmb-color-lut-native-layout") === "active";
      setActive(previous => previous === next ? previous : next);
    };
    const observer = new MutationObserver(sync);
    observer.observe(node, { attributes: true, attributeFilter: ["data-hmb-color-lut-native-layout"] });
    sync();
    return () => observer.disconnect();
  }, [nodeType, nodeName, metadata?.library, metadata?.hmb_native_studio_ui?.schema,
    metadata?.hmb_native_studio_ui?.version, metadata?.hmb_native_studio_ui?.node_type, metadata?.hmb_native_studio_ui?.widget]);
  return active;
}

function hmbColorLUTHeaderPortals(slots, identity, actions, headerStyle) {
  const variables = Object.fromEntries(Object.entries(headerStyle || {}).filter(([key]) => key.startsWith("--")));
  const nativeIdentity = (0, R.jsx)("div", {
    className: "hmb-native-header-identity flex items-center min-w-0 group",
    style: variables, children: identity,
  });
  const nativeActions = (0, R.jsx)("div", {
    className: "hmb-native-header-actions flex items-center nodrag",
    style: variables, children: actions,
  });
  // This helper's global T is ReactDOM. D$t has a local T for openModal.
  return [(0, T.createPortal)(nativeIdentity, slots.identity, "hmb-native-identity"),
    (0, T.createPortal)(nativeActions, slots.actions, "hmb-native-actions")];
}
/* END_HMB_COLOR_LUT_NATIVE_HEADER_PORTAL_V1 */

// Only the two native, interactive placement paths call this decorator. SDK
// workflow deserialization and duplication retain their original metadata.
function hmbColorLUTCreateMetadata(nodeType, metadata, initialSetup = false) {
  if (initialSetup || nodeType !== "HMBColorLUTLibrary" || !metadata || typeof metadata !== "object"
    || Object.keys(metadata).some(key => !["position", "tempId"].includes(key))
    || typeof metadata.tempId !== "string" || !metadata.tempId || metadata.tempId.length > 160) return metadata;
  return { ...metadata, hmb_color_lut_native_factory_request: {
    schema: "hmb-color-lut-native-factory-request-v1", temp_id: metadata.tempId,
  } };
}

const hmbColorLUTInitialGeometryAttempts = new Set();
function hmbColorLUTGeometrySizeMatches(size, width, height) {
  return Number(size?.width) === width && Number(size?.height) === height;
}

function hmbApplyColorLUTInitialGeometry(data, active, getNodes, setNodes, persist, refresh) {
  const key = "hmb_color_lut_native_initial_geometry", hint = data?.metadata?.[key];
  if (!active || data?.node_type !== "HMBColorLUTLibrary" || !hint
    || hint.schema !== "hmb-color-lut-native-initial-geometry-v1" || hint.version !== 1
    || hint.status !== "pending" || typeof hint.token !== "string" || !/^[a-f0-9]{32}$/.test(hint.token)
    || hint.width !== 1225 || hint.height !== 1057 || hint.factory_width !== 1220 || hint.factory_height !== 1160
    || hmbColorLUTInitialGeometryAttempts.has(hint.token)) return null;
  const name = data.node_name, original = getNodes().find(node => node.id === name);
  if (!original || original.data?.node_type !== data.node_type || original.data?.metadata?.[key]?.token !== hint.token) return null;
  hmbColorLUTInitialGeometryAttempts.add(hint.token);
  const isFactorySize = node => hmbColorLUTGeometrySizeMatches(node.data?.metadata?.size, hint.factory_width, hint.factory_height)
    && !node.resizing && !node.data?.collapsed && !node.data?.metadata?.rolledUp && !node.data?.metadata?.expanded_dimensions
    && [node.style, node.measured, node].every(size => (!size || size.width == null || Number(size.width) === hint.factory_width)
      && (!size || size.height == null || Number(size.height) === hint.factory_height));
  const resize = isFactorySize(original), consumed = { ...hint, status: resize ? "applied" : "skipped" };
  const owned = node => node?.id === name && node.data?.node_type === data.node_type
    && node.data?.metadata?.[key]?.token === hint.token;
  const target = { width: hint.width, height: hint.height };
  let finishCommit;
  const committed = new Promise(resolve => { finishCommit = resolve; });
  setNodes(nodes => {
    const current = nodes.find(owned);
    if (!current || current.data.metadata[key].status !== "pending" || resize && !isFactorySize(current)) {
      finishCommit(false); return nodes;
    }
    const resized = resize ? wjr(nodes, name, target.width, target.height) : nodes;
    finishCommit(true);
    return resized.map(node => owned(node) ? { ...node, data: { ...node.data,
      metadata: { ...node.data.metadata, ...(resize ? { size: target } : {}), [key]: consumed } } } : node);
  });
  const rollback = () => {
    setNodes(nodes => {
      const current = nodes.find(owned);
      if (!current || current.data.metadata[key].status !== consumed.status) return nodes;
      // A later manual resize, deletion/recreation, or metadata edit owns its
      // current dimensions. Never replay an old factory snapshot over it.
      const restore = resize && !current.resizing
        && hmbColorLUTGeometrySizeMatches(current.data.metadata.size, target.width, target.height)
        && hmbColorLUTGeometrySizeMatches(current.style, target.width, target.height)
        && hmbColorLUTGeometrySizeMatches(current.measured, target.width, target.height);
      return nodes.map(node => owned(node) ? { ...node,
        ...(restore ? { width: original.width, height: original.height,
          style: { ...node.style, width: original.style?.width, height: original.style?.height },
          measured: original.measured ? { ...original.measured } : undefined } : {}),
        data: { ...node.data, metadata: { ...node.data.metadata,
          ...(restore ? { size: { ...original.data.metadata.size } } : {}), [key]: { ...consumed, status: "rejected" } } } } : node);
    });
    refresh(name);
  };
  // Nu().setNodes queues functional updates in ReactFlow's native nodeQueue.
  // Resolve after that updater runs; never assume it completed synchronously.
  return committed.then(applied => {
    if (!applied) return null;
    const current = getNodes().find(owned);
    if (!current || current.data.metadata[key].status !== consumed.status) return null;
    refresh(name);
    const stillTarget = resize && !current.resizing
      && hmbColorLUTGeometrySizeMatches(current.data.metadata.size, target.width, target.height)
      && hmbColorLUTGeometrySizeMatches(current.style, target.width, target.height)
      && hmbColorLUTGeometrySizeMatches(current.measured, target.width, target.height);
    // The editor's original SDK client handles this partial metadata update.
    // A resize committed between queue flush and dispatch also wins.
    return Promise.resolve(persist(name, { ...(stillTarget ? { size: target } : {}), [key]: consumed }))
      .then(result => { if (result?.succeeded === false) throw new Error("Native metadata update was rejected"); return result; })
      .catch(error => { rollback(); return { rejected: true, error }; });
  }).catch(error => {
    rollback(); return Promise.resolve({ rejected: true, error });
  });
}

function hmbUseColorLUTInitialGeometry(data, active, getNodes, setNodes) {
  const refresh = FEr();
  (0, S.useLayoutEffect)(() => {
    hmbApplyColorLUTInitialGeometry(data, active, getNodes, setNodes, mq, refresh);
  }, [data.node_name, data.node_type, data.metadata?.hmb_color_lut_native_initial_geometry?.token,
    data.metadata?.hmb_color_lut_native_initial_geometry?.status, active, getNodes, setNodes, refresh]);
}
