let hmbQueuedBasket = null;

function hmbWaitForBasket(workflow, timeoutMs = 30000) {
  if (hmbQueuedBasket !== workflow) return Promise.resolve(true);
  return new Promise(resolve => {
    const finish = opened => {
      clearTimeout(timeout);
      window.removeEventListener("hmb-rodong-mart-basket-opened", onOpened);
      resolve(opened);
    };
    const onOpened = () => {
      if (hmbQueuedBasket !== workflow) finish(true);
    };
    const timeout = setTimeout(() => finish(false), timeoutMs);
    window.addEventListener("hmb-rodong-mart-basket-opened", onOpened);
  });
}

// A stable ref runs once at handoff, before the stock focus trap selects
// the first button (Close). Do not steal focus on workflow list updates.
function hmbFocusWorkflowTitle(title) {
  title?.focus({preventScroll:true});
}

function hmbMartStartup({onDismiss, onEnter}) {
  const host = Y.useRef(null), latest = Y.useRef(null);
  latest.current = {onDismiss, onEnter};
  Y.useLayoutEffect(() => window.__hmbMountRodongMartStartup({
    host: host.current,
    onDismiss: () => latest.current.onDismiss(),
    onEnter: () => latest.current.onEnter(),
  }), []);
  return Z.jsx("div", {ref:host});
}

function hmbUseMartStartup(openWorkflows, connection, workflowsOpen, workflow, closeWorkflows) {
  const phase = Y.useRef("fresh");
  const [visible, setVisible] = Y.useState(false);
  const [entering, setEntering] = Y.useState(false);
  const createdWorkflow = Y.useRef(null);
  const show = Y.useCallback(() => {
    if (phase.current !== "fresh") return;
    phase.current = "visible";
    setVisible(true);
  }, []);
  // Decide the first owner before the stock Workflows dialog can take focus.
  const opening = connection === "connected" && workflowsOpen && !workflow && phase.current === "fresh";
  Y.useLayoutEffect(() => {
    if (opening) show();
  }, [opening, show]);
  const complete = Y.useCallback(() => {
    phase.current = "done";
    createdWorkflow.current = null;
    setEntering(false);
    setVisible(false);
  }, []);
  const dismiss = () => {
    if (hmbQueuedBasket === createdWorkflow.current) hmbQueuedBasket = null;
    complete();
    openWorkflows();
  };
  const enter = async create => {
    setEntering(true);
    try {
      let name = createdWorkflow.current;
      if (!name) {
        name = await create(created => {
          createdWorkflow.current = created;
          hmbQueuedBasket = created;
          closeWorkflows();
        });
      }
      return Boolean(name && await hmbWaitForBasket(name));
    } finally {
      setEntering(false);
    }
  };
  Y.useEffect(() => {
    window.addEventListener("hmb-rodong-mart-basket-opened", complete);
    return () => window.removeEventListener("hmb-rodong-mart-basket-opened", complete);
  }, [complete]);
  Y.useEffect(() => {
    if (connection !== "connected") return;
    void yn.request("HMBShotBasketRequest", {
      action:"status", payload:{flow_name:"", workflow_name:"", prewarm:true},
    }, {timeoutMs:5000}).catch(() => {});
  }, [connection]);
  const reopen = () => {
    phase.current = "fresh";
    show();
  };
  return {visible:visible || opening, entering, awaitingWorkflow: createdWorkflow.current === workflow && Boolean(workflow), show, dismiss, enter, reopen};
}

let hmbNativeStudioFlowEpoch = 0;
let hmb130CanvasScope = null;

function hmb130SoundScope() {
  return hmb130CanvasScope?.workflow_name === fO.getState().workflowName ? hmb130CanvasScope : null;
}

function hmb130HeaderArtwork(nodeName, library) {
  return Y.useMemo(() => {
    if (library !== "HMB_GP_Production") return undefined;
    let card;
    return header => {
      if (!header) return;
      const artwork = window.__hmbRodongMartHeaderArt;
      if (!artwork) return;
      card ??= artwork.next();
      // React can replace the stock header with a widget header in the same
      // commit. Keep its card choice, but skip the synchronous style read for
      // a retired placeholder. The integrated header still mounts immediately.
      if (!header.isConnected || !header.hasAttribute("data-node-header")) return artwork.mount(header, card, true);
      let retired = false, dispose;
      queueMicrotask(() => {
        if (!retired && header.isConnected) dispose = artwork.mount(header, card, true);
      });
      return () => {
        retired = true;
        dispose?.();
      };
    };
  }, [nodeName, library]);
}

function hmb130ConnectionRequest(type, payload, options) {
  return yn.request(type, payload, options);
}

function hmb130SessionId() {
  return yn.getSessionId?.();
}

window.__hmbReadImageAssetAuthority0130 = async (nodeName, value, timeoutMs) => {
  const result = await yn.request("SetParameterValueRequest", {
    node_name: nodeName,
    parameter_name: "HMB_IMAGE_ASSET_THUMBNAIL_PATCH",
    value,
  }, {timeoutMs});
  return result.finalized_value;
};

function hmb130ConnectionError(reason, fallback = "연결 상태를 확인한 뒤 다시 시도하세요.") {
  // ResultDetails can contain another result_details object and an array of
  // {level, message} entries. Never pass that object to the React toast.
  function read(value, depth) {
    if (depth > 6 || !value) return "";
    if (typeof value === "string") {
      const text = value.trim();
      if (/failed when attempting to delete connection/i.test(text))
        return "노드의 연결을 해제하지 못했습니다. 남은 연결을 확인한 뒤 다시 시도하세요.";
      if (/timeout|timed out/i.test(text)) return "응답이 지연되고 있습니다. 작업 상태를 확인하세요.";
      return /[가-힣]/.test(text) ? text.replace(/^\[HMB_[A-Z_]+\]\s*/, "").slice(0, 500) : "";
    }
    if (Array.isArray(value)) {
      for (const entry of value.slice(0, 16)) {
        const text = read(entry, depth + 1);
        if (text) return text;
      }
    } else if (typeof value === "object") {
      return read(value.result_details, depth + 1) || read(value.message, depth + 1)
        || read(value.payload, depth + 1) || read(value.exception, depth + 1)
        || read(value.validation_exceptions, depth + 1) || read(value.detail, depth + 1);
    }
    return "";
  }
  return read(reason, 0) || (typeof fallback === "string" ? fallback : "연결을 확인하세요.");
}

function hmb130ErrorText(value) {
  if (typeof value === "string") return value;
  if (value == null) return "";
  if (typeof value !== "object") return String(value);
  return hmb130ConnectionError(value, "오류 내용을 확인할 수 없습니다. 작업 기록을 확인하세요.");
}

function hmb130DeleteSummary(nodes, impact, simple, add) {
  const unique = new Map(), shots = new Set(), notices = new Set();
  for (const node of nodes) {
    if (!["image_generation", "color_lut"].includes(node.kind))
      notices.add(impact[node.kind] || "이 노드의 작성값과 연결이 해제됩니다.");
    for (const shot of node.shots || []) shots.add(shot);
    for (const row of node.connections || []) {
      const key = JSON.stringify([row.source, row.target]);
      if (!unique.has(key)) unique.set(key, new Set());
      const port = row.kind === "remote" ? "샷 바인딩" :
        [row.source_port, row.target_port].filter(Boolean).join(" → ");
      unique.get(key).add(port);
      for (const shot of row.shots || []) shots.add(shot);
    }
  }
  const compact = values => values.slice(0, 2).join(" · ") +
    (values.length > 2 ? " 외 " + (values.length - 2) + "개" : "");
  if (nodes.length > 1) add("strong", compact(nodes.map(n => n.name))).style.overflowWrap = "anywhere";
  for (const text of notices) add("p", text).style.cssText = "margin:6px 0;color:#d3ddd7";
  if (shots.size) add("p", compact([...shots])).style.cssText = "margin:6px 0;color:#a6c9b4;overflow-wrap:anywhere";
  if (!unique.size && nodes.length <= 2 && shots.size <= 2) {
    if (!simple) add("small", "해제할 연결 없음");
    return;
  }
  // Build port details only when requested. No graph updates on expand/cancel.
  const details = add("details", "");
  const count = [...unique.values()].reduce((n, ports) => n + ports.size, 0);
  const toggle = add("summary", (count ? "연결 " + count + "개 해제 · " : "") + "상세 보기", details);
  toggle.style.cssText = "cursor:pointer;padding:7px 0;color:#b2d7c0";
  details.addEventListener("toggle", () => {
    if (!details.open || details.childElementCount > 1) return;
    const list = add("div", "", details);
    list.style.cssText = "max-height:26vh;overflow:auto;overflow-wrap:anywhere";
    if (nodes.length > 2) add("p", nodes.map(n => n.name).join(" · "), list);
    if (shots.size > 2) add("p", [...shots].join(" · "), list);
    for (const [key, ports] of unique) {
      const line = add("div", JSON.parse(key).join(" → "), list);
      line.style.cssText = "padding:5px 0;border-top:1px solid #36403b";
      add("small", [...ports].filter(Boolean).join(" · "), line).style.cssText = "display:block;color:#aab9af";
    }
  });
}

const hmb130NodeTypes = new Set([
  "HMBAgentLibrary", "HMBAnalysisAgent", "HMBColorLUTLibrary", "HMBFinishLookLibrary",
  "HMBImageAssetLibrary", "HMBImageBash", "HMBImageGeneration", "HMBImageLoader", "HMBPromptLibrary",
  "HMBSeedanceGeneration", "HMBSoundLibrary", "HMBVideoPickerLibrary",
]);

function hmb130Library(node) {
  const library = node?.metadata?.library;
  if (typeof library === "string" && library) return library === "HMB_GP_Production" ? library : "";
  return node?.node_category === "HMB_GP_Production" || hmb130NodeTypes.has(node?.node_type) ? "HMB_GP_Production" : "";
}

const hmb130PendingDeletes = new Map();

function hmb130HandledNodeFailure(request, result) {
  const type = request?.request_type;
  const args = request?.request || request?.payload;
  const name = args?.node_name;
  // These requests already display a Korean failure from their own catch.
  if (type === "HMBCheckNodeDeletionRequest")
    return Array.isArray(args?.node_names) && args.node_names.some(id => hmb130PendingDeletes.has(id));
  if (type === "HMBDeleteCheckedNodeRequest") return hmb130PendingDeletes.has(name);
  if (type === "HMBGetNodeConnectionsRequest" || type === "HMBManageNodeConnectionsRequest")
    return hmb130PendingRefreshes.get(name) === hmbNativeStudioFlowEpoch && hmb130PendingRefreshes.has(name);
  if (!name || (type !== "ResetNodeToDefaultsRequest" && type !== "DeleteNodeRequest")) return false;
  // Native reset and unguarded delete only log their rejection. Own the notice
  // solely for a mounted HMB node, never on the basis of its editable name.
  const root = Array.from(document.querySelectorAll(".react-flow__node[data-id]"))
    .find(node => node.getAttribute("data-id") === name);
  if (!root?.querySelector("[data-hmb-flow-map-button]")) return false;
  z.error(type === "ResetNodeToDefaultsRequest" ? "노드를 초기화할 수 없습니다" : "노드를 삭제할 수 없습니다",
    {description:hmb130ConnectionError(result), style:{color:"#f87171"}});
  return true;
}

function hmb130GuardRemovals(changes, nodes, apply) {
  const removals = changes.filter(change => change.type === "remove");
  if (!removals.length) {
    apply(changes);
    return;
  }
  const byName = new Map(nodes.map(node => [node.id, node]));
  const containsHmb = nodes.some(node => hmb130Library(node.data));
  if (!removals.some(change => {
    const node = byName.get(change.id);
    return node && (hmb130Library(node.data) || (containsHmb && $D(node)));
  })) {
    apply(changes);
    return;
  }
  const other = changes.filter(change => change.type !== "remove");
  if (other.length) apply(other);
  const names = [...new Set(removals.map(change => change.id))];
  if (names.some(name => hmb130PendingDeletes.has(name))) return;
  const epoch = hmbNativeStudioFlowEpoch, operation = {};
  names.forEach(name => hmb130PendingDeletes.set(name, operation));
  void (async () => {
    try {
      const result = await yn.request("HMBCheckNodeDeletionRequest", {node_names: names, confirm_libraries: true}, {timeoutMs: 10000});
      if (epoch !== hmbNativeStudioFlowEpoch) return;
      if (result.protection_ready !== true || result.protection_version !== 2) {
        apply(removals);
        return;
      }
      if (result.can_delete !== true) {
        z.warning("노드 삭제", {
          description: hmb130ConnectionError(result.message, "이 노드는 삭제할 수 없습니다. HMB Flow에서 연결 상태를 확인하세요."),
          style:{color:"#facc15"},
        });
        return;
      }
      if (!Array.isArray(result.hmb_node_names) || !result.check_token) {
        throw new Error("삭제 확인 응답이 올바르지 않습니다.");
      }
      const plan = result.confirmation;
      const confirmed = plan?.nodes?.length ? await hmbNativeConfirmLibraryDeletion(plan) : false;
      if (epoch !== hmbNativeStudioFlowEpoch || (plan?.nodes?.length && !confirmed)) return;
      const guarded = new Set(result.hmb_node_names);
      for (const name of names) {
        if (hmb130Library(byName.get(name)?.data)) guarded.add(name);
      }
      for (const name of names) {
        if (epoch !== hmbNativeStudioFlowEpoch) return;
        if (guarded.has(name)) {
          // The native success event removes the node and its edges. Keep the
          // editor state intact if a new connection blocks the final delete.
          await yn.request("HMBDeleteCheckedNodeRequest", {
            node_name: name, check_token: result.check_token, confirmed,
          }, {timeoutMs: 10000});
        }
      }
      if (epoch === hmbNativeStudioFlowEpoch) {
        const ordinary = removals.filter(change => !guarded.has(change.id));
        if (ordinary.length) apply(ordinary);
      }
    } catch (error) {
      if (epoch === hmbNativeStudioFlowEpoch) {
        z.error("노드를 삭제할 수 없습니다", {description:hmb130ConnectionError(error, "노드와 연결 상태를 확인한 뒤 다시 시도하세요."), style:{color:"#f87171"}});
      }
    } finally {
      names.forEach(name => {
        if (hmb130PendingDeletes.get(name) === operation) hmb130PendingDeletes.delete(name);
      });
    }
  })();
}

function Hmb130ConnectionManager({flowName, workflowName}) {
  Y.useLayoutEffect(() => {
    hmbNativeStudioFlowEpoch += 1;
    const scope = workflowName && flowName ? {workflow_name:workflowName, flow_name:flowName} : null;
    hmb130CanvasScope = scope;
    hmb130PendingDeletes.clear();
    return () => {
      if (hmb130CanvasScope === scope) hmb130CanvasScope = null;
      hmbNativeStudioFlowEpoch += 1;
    };
  }, [flowName, workflowName]);
  Y.useLayoutEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-hmb-native-deletion-guard", "engine-preflight");
    root.setAttribute("data-hmb-native-deletion-protection-version", "2");
    return () => {
      root.removeAttribute("data-hmb-native-deletion-guard");
      root.removeAttribute("data-hmb-native-deletion-protection-version");
    };
  }, []);
  return null;
}

function hmbMartCanvas({ready, empty, hasBasket, flowName, workflowName, onCreated}) {
  const host = Y.useRef(null), controller = Y.useRef(null), latest = Y.useRef(null);
  latest.current = {ready, empty, hasBasket, flowName, workflowName, onCreated};
  Y.useLayoutEffect(() => {
    controller.current = window.__hmbMountShotBasket({
      host:host.current, context:latest.current,
      request:async (action, payload) => {
        const origin = latest.current;
        const {workflowName, flowName} = origin;
        if (!origin.ready || !workflowName || !flowName) throw Error("작업공간 연결을 확인해 주세요.");
        const result = await yn.request("HMBShotBasketRequest", {
          action, payload:{...payload, flow_name:flowName, workflow_name:workflowName},
        }, {timeoutMs:action === "prepare" || action === "create" ? 90000 : 30000});
        const isCurrent = () => controller.current && fO.getState().workflowName === workflowName
          && latest.current.flowName === flowName;
        if (!isCurrent()) throw Error("작업공간이 변경되었습니다.");
        const data = result?.data;
        if (!data || typeof data !== "object") throw Error("샷 바구니 응답을 확인할 수 없습니다.");
        if (data.changed || data.accepted_pending) fO.getState().setIsSaved(false);
        if (data.created && data.flow_name === flowName) await origin.onCreated(flowName, isCurrent);
        return data;
      },
    });
    return () => { controller.current?.destroy(); controller.current = null; };
  }, []);
  Y.useLayoutEffect(() => {
    controller.current?.setContext(latest.current);
    if (ready && empty && flowName && workflowName && workflowName === hmbQueuedBasket
        && controller.current?.open([], true)) {
      hmbQueuedBasket = null;
      window.dispatchEvent(new Event("hmb-rodong-mart-basket-opened"));
    }
  });
  return Z.jsxs(Z.Fragment, {children:[
    Z.jsx("div", {ref:host, style:{position:"absolute",inset:0,zIndex:20,pointerEvents:"none"}}),
    Z.jsx(Hmb130ConnectionManager, {flowName, workflowName}),
  ]});
}
