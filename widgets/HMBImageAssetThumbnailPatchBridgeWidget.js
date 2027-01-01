// Hidden compact thumbnail request/result transport for HMBImageAssetLibrary.
// Persistent catalog and Shot authority remain owned by the main state widget.

const HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY =
  "__HMB_IMAGE_ASSET_THUMBNAIL_PATCH_BRIDGES_V1__";
const HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY =
  "__HMB_IMAGE_ASSET_PRESENTATION_CACHE_V1__";
// A small read can lose its first startup event. Keep both attempts inside
// the Main widget's existing 10s budget; semantic commands are never retried here.
const IMAGE_ASSET_AUTHORITY_ATTEMPT_MS = 3000;
const IMAGE_ASSET_AUTHORITY_MAX_ATTEMPTS = 2;
const IMAGE_ASSET_AUTHORITY_TOTAL_MS = 10000;
const IMAGE_ASSET_AUTO_READ_COOLDOWN_MS = 60000;
const authorityNow = () => globalThis.performance?.now?.() ?? Date.now();
const IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED = Symbol.for("hmb-imageasset-authority-local-superseded-v1");
const AUTHORITY_TIMEOUT_MESSAGE = "라이브러리 연결 확인 응답을 받지 못했습니다. 프로젝트를 다시 선택하세요.";
const AUTHORITY_ERRORS = {
  state_changed: "이미지 라이브러리 상태가 갱신되었습니다. 현재 화면을 다시 확인하세요.",
  view_too_large: "이미지 라이브러리 화면 데이터가 큽니다. 현재 작업을 저장하고 새 화면에서 다시 확인하세요.",
  unavailable: "이미지 라이브러리 화면을 확인하지 못했습니다. 연결을 다시 확인하세요.",
  locked: "이미지 라이브러리가 잠겨 있습니다. 잠금을 해제한 뒤 다시 확인하세요.",
};

function authorityError(code) {
  return Object.assign(new Error(AUTHORITY_ERRORS[code]), { code });
}

function isRuntimeId(value) {
  return /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value);
}

function clean(value) {
  return String(value == null ? "" : value).trim();
}

function bridgeRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY] instanceof Map)) {
    root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY] = new Map();
  }
  return root[HMB_IMAGE_ASSET_THUMBNAIL_BRIDGE_REGISTRY_KEY];
}

function hasConsumers(entry) {
  return Boolean(
    typeof entry?.consumer === "function"
    || typeof entry?.catalogConsumer === "function"
    || (entry?.consumers instanceof Map && entry.consumers.size)
    || (entry?.catalogConsumers instanceof Map && entry.catalogConsumers.size)
    || (entry?.pageConsumers instanceof Map && entry.pageConsumers.size),
  );
}

function deliverToConsumers(entry, catalog, value) {
  const consumers = catalog ? entry?.catalogConsumers : entry?.consumers;
  const legacy = catalog ? entry?.catalogConsumer : entry?.consumer;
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
      if (consumers.get(token) !== item) continue;
      deliver(catalog ? item.consumer : item);
    }
  }
  if (hasError) throw firstError;
  return delivered.size > 0;
}

function wakeCatalogConsumers(entry) {
  const wakes = new Set();
  if (typeof entry?.catalogWake === "function") wakes.add(entry.catalogWake);
  if (entry?.catalogConsumers instanceof Map) {
    for (const item of entry.catalogConsumers.values()) {
      if (typeof item.wake === "function") wakes.add(item.wake);
    }
  }
  if (entry?.pageConsumers instanceof Map) {
    for (const item of entry.pageConsumers.values()) if (typeof item.wake === "function") wakes.add(item.wake);
  }
  for (const wake of wakes) {
    try { wake(); } catch (_error) {}
  }
}

function presentationRegistry() {
  const root = typeof globalThis !== "undefined" ? globalThis : null;
  if (!root) return null;
  if (!(root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY] instanceof Map)) {
    root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY] = new Map();
  }
  return root[HMB_IMAGE_ASSET_PRESENTATION_CACHE_KEY];
}

function rememberThumbnailResult(value) {
  const projectUid = clean(value?.project_cache_uid || value?.project_uid);
  if (!projectUid) return;
  const registry = presentationRegistry();
  let entry = registry?.get(projectUid);
  if (!entry) {
    entry = {
      key: projectUid,
      thumbnails: new Map(),
      requested: new Set(),
      failed: new Set(),
      errorRetries: new Map(),
      inflight: new Map(),
      touchedAt: Date.now(),
    };
  }
  const requests = entry.requestOwners?.get?.(clean(value?.widget_runtime_lease)) || entry;
  (Array.isArray(value?.completed_assets) ? value.completed_assets : []).forEach((asset) => {
    const key = clean(asset?.asset_library_id);
    const thumbnailUrl = clean(asset?.thumbnail_url);
    if (!key || !thumbnailUrl) return;
    entry.thumbnails.set(key, {
      sourceUid: clean(asset?.source_uid),
      mediaSignature: clean(asset?.media_signature),
      relativePath: clean(asset?.relative_path).replaceAll("\\", "/"),
      thumbnailUrl,
    });
    requests.requested.delete(key);
    requests.failed.delete(key);
    requests.inflight.delete(key);
  });
  (Array.isArray(value?.failed_asset_library_ids)
    ? value.failed_asset_library_ids
    : []).map(clean).filter(Boolean).forEach((key) => {
    requests.requested.add(key);
    requests.failed.add(key);
    requests.inflight.delete(key);
  });
  entry.touchedAt = Date.now();
  registry?.delete(projectUid);
  registry?.set(projectUid, entry);
  while (registry && registry.size > 32) {
    const oldestKey = registry.keys().next().value;
    if (!oldestKey) break;
    registry.delete(oldestKey);
  }
}

export function hmbImageAssetThumbnailPatchBridgeRegistry() {
  return bridgeRegistry();
}

function makeContainerInert(container) {
  if (!container?.style) return;
  if (container.getAttribute?.("aria-hidden") !== "true") container.setAttribute?.("aria-hidden", "true");
  for (const [property, value] of [
    ["height", "0px"],
    ["min-height", "0px"],
    ["max-height", "0px"],
    ["margin", "0"],
    ["padding", "0"],
    ["border", "0"],
    ["overflow", "hidden"],
    ["opacity", "0"],
    ["pointer-events", "none"],
  ]) container.style.setProperty?.(property, value, "important");
}

function bridgeValue(props) {
  const value = props?.value;
  return value && typeof value === "object" ? value : {};
}

function bridgeOwnerRank(container) {
  // This transport's own element is intentionally zero-height/transparent.
  // Rank its native host instead, so a measurement/footer clone cannot replace
  // a still-mounted interactive row solely because it mounted last.
  const view = container?.ownerDocument?.defaultView;
  let rank = 0;
  for (let element = container?.parentElement, depth = 0; element && depth < 32; element = element.parentElement, depth += 1) {
    const style = view?.getComputedStyle?.(element) || element.style || {};
    if (element.hidden || style.display === "none" || style.visibility === "hidden" || style.visibility === "collapse") rank -= 100;
    const ownHiddenRow = element.getAttribute?.("data-parameter-name") === "HMB_IMAGE_ASSET_THUMBNAIL_PATCH";
    if (!ownHiddenRow && style.opacity !== "" && style.opacity != null && Number(style.opacity) === 0) rank -= 50;
    if (element.matches?.(".react-flow__node")) break;
  }
  return rank;
}

function bridgeLiveOwner(owners, nodeName = "", lease = "", nodeRoot = null) {
  const eligible = [];
  for (const owner of owners.values()) {
    if (!owner.live()) continue;
    owner.refreshScope?.();
    if (nodeName && owner.nodeName !== nodeName) continue;
    if (nodeRoot && owner.nodeRoot !== nodeRoot) continue;
    if (lease && owner.widgetRuntimeLease !== lease) continue;
    if (owner.container?.isConnected === false) continue;
    // Visibility only breaks ties between mounted transports. A sole hidden
    // carrier is valid after the visible one has been retired.
    eligible.push(owner);
  }
  if (eligible.length < 2) return eligible[0] || null;
  // The native stack mounts a second carrier solely to measure the same
  // parameter. Its inline-hidden sibling can never be the interactive copy.
  // Use structural ownership only for this exact pair. A sidebar, separate
  // view, or multiple live rows still need the full visibility comparison.
  if (eligible.length === 2) {
    const [first, second] = eligible;
    const root = first.nodeRoot;
    if (root && root === second.nodeRoot && first.nodeName === second.nodeName) {
      for (const [main, clone] of [[first, second], [second, first]]) {
        const selector = '[data-parameter-name="HMB_IMAGE_ASSET_THUMBNAIL_PATCH"]';
        const row = main.container?.closest?.(selector)?.parentElement;
        const measure = clone.container?.closest?.(selector)?.parentElement?.parentElement;
        if (row?.matches?.("[data-stack-row]") && measure?.style?.visibility === "hidden" &&
            measure.matches?.(".absolute.left-0.right-0.pointer-events-none") &&
            row.parentElement === measure.parentElement && root.contains?.(measure)) return main;
      }
    }
  }
  let chosen = null, chosenRank = -Infinity;
  for (const owner of eligible) {
    const rank = bridgeOwnerRank(owner.container);
    // Equal ranks retain the previous last-writer behavior. Real visible
    // native rows win over later hidden measurement/footer copies.
    if (rank >= chosenRank) { chosen = owner; chosenRank = rank; }
  }
  return chosen;
}

function publishBridgeOwners(registry, runtimeId, owners) {
  const prior = registry?.get(runtimeId) || {};
  const owner = bridgeLiveOwner(owners);
  if (owner) {
    const entry = { ...prior, bridgeOwners: owners, bridgeToken: owner.token,
      authorityProtocol:"hmb-imageasset-authority-scope-v2",
      catalogPageVersion: owner.catalogPageVersion,
      widget_runtime_lease: owner.widgetRuntimeLease,
      forNode(nodeName, nodeRoot = null) {
        const name = clean(nodeName), candidates = [...owners.values()].filter(item => item.live() && (!name || item.nodeName === name));
        if (!nodeRoot && new Set(candidates.map(item => item.nodeRoot)).size > 1) return null;
        const live = bridgeLiveOwner(owners, name, "", nodeRoot);
        if (!live || (!name && owners.size > 1)) return null;
        return {authorityProtocol:"hmb-imageasset-authority-scope-v2",widget_runtime_lease:live.widgetRuntimeLease,authoritySnapshot:live.authoritySnapshot,catalogPageVersion:live.catalogPageVersion,
          queryWidgetLease:()=>live.queryWidgetLease(),
          retireAuthorityRead:(expected,reason)=>live.retireAuthorityRead(expected,reason),
          dispatch(request) {
            const current = bridgeLiveOwner(owners, name, clean(request?.widget_runtime_lease), nodeRoot);
            if (registry?.get(runtimeId)?.bridgeOwners !== owners || !current) throw new Error("Image library owner changed.");
            return current.dispatch(request);
          }};
      },
      queryWidgetLease() {
        const live = bridgeLiveOwner(owners);
        if (new Set([...owners.values()].filter(item=>item.live()).map(item=>item.nodeName)).size > 1) return Promise.reject(new Error("Image library owner is ambiguous."));
        if (registry?.get(runtimeId)?.bridgeOwners !== owners || !live) return Promise.reject(new Error("Image library connection changed."));
        return live.queryWidgetLease();
      },
      dispatch(request) {
        const current = registry?.get(runtimeId);
        if (current?.bridgeOwners !== owners) throw new Error("This image bridge is no longer mounted.");
        const live = bridgeLiveOwner(owners, "", clean(request?.widget_runtime_lease));
        if (!live) throw new Error("This image bridge has no mounted owner.");
        return live.dispatch(request);
      } };
    registry?.set(runtimeId, entry);
    return entry;
  }
  const { bridgeOwners: _owners, bridgeToken: _token, dispatch: _dispatch,
    queryWidgetLease: _query, authorityProtocol:_protocol, widget_runtime_lease: _lease, forNode: _scope, ...consumers } = prior;
  if (hasConsumers(consumers)) registry?.set(runtimeId, consumers);
  else registry?.delete(runtimeId);
  return null;
}

function hmbNativeUiImplementation(container, props) {
  if (!container) return { cleanup() {}, update() {} };
  container.__hmbImageAssetThumbnailBridgeCleanup?.();
  makeContainerInert(container);

  let latestProps = props || {};
  let runtimeId = "";
  let widgetLease = "", authority = null, authoritySequence = 0, authoritySnapshot = null;
  let scopeRoot = null, scopeName = "", scopeInitialized = false;
  let registeredOnce = false;
  const retiredLeases = new Set();
  let disposed = false;
  let deliveredResultKey = "";
  const token = `hmb-image-thumbnail-bridge-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const registry = bridgeRegistry();
  const document = container.ownerDocument;
  const selectedWorkflow = () => document?.querySelector?.('[role="tab"][aria-selected="true"][data-workflow-id]')
    ?.getAttribute("data-workflow-id") || "";
  const activeWorkflow = document?.defaultView?.__hmbImageAssetActiveWorkflow0130;
  const workflowId = clean(latestProps.hmbWorkflowId || selectedWorkflow() || activeWorkflow?.());
  const workflowIsCurrent = () => {
    if (disposed || container.isConnected === false) return false;
    if (typeof latestProps.hmbIsWorkflowCurrent === "function" && !latestProps.hmbIsWorkflowCurrent()) return false;
    if (!workflowId) return !selectedWorkflow() && !activeWorkflow?.();
    return (typeof activeWorkflow === "function" ? activeWorkflow() : selectedWorkflow()) === workflowId
      && container.closest?.(".react-flow__node")?.isConnected === true;
  };
  const currentScope = () => {
    const root = container.closest?.(".react-flow__node") || null;
    return {root, name:clean(root?.getAttribute?.("data-id") || latestProps?.nodeName)};
  };
  // Only a flat idle projection can repeat the automatic startup probe.
  // Never cache a canonical view, a request, or the host's callback wrapper.
  const view = document?.defaultView;
  const reader = () => scopeName && (!workflowId || typeof activeWorkflow === "function")
    ? view?.__hmbReadImageAssetAuthority0130 : undefined;
  let cooldown = null;
  const clearCooldown = () => {
    if (!cooldown) return;
    clearTimeout(cooldown.timer);
    view?.removeEventListener?.("online", cooldown.resume);
    cooldown = null;
  };
  const sameIdle = (probe, value) => {
    if (latestProps.disabled || typeof latestProps.onChange !== "function" || container.isConnected === false
        || probe.reader !== reader() || probe.workflow !== latestProps.hmbWorkflowId) return false;
    const keys = Object.keys(value);
    return keys.length === probe.keys.length && probe.keys.every(key => Object.hasOwn(value,key) && value[key] === probe.value[key]);
  };
  const pauseAutomaticRead = probe => {
    const hold = cooldown = {probe, skipped:false, until:authorityNow()+IMAGE_ASSET_AUTO_READ_COOLDOWN_MS};
    hold.resume = () => {
      if (cooldown !== hold) return;
      clearCooldown();
      const scope = currentScope();
      if (!disposed && !authority && scope.root === scopeRoot && scope.name === scopeName
          && runtimeId === probe.value.runtime_instance_id && !retiredLeases.has(probe.value.widget_runtime_lease)) {
        queryWidgetLease(probe.value).catch(() => {});
      }
    };
    view?.addEventListener?.("online", hold.resume);
    // Resume only a deferred echo. An idle canvas with no further updates
    // must not start a new polling loop.
    hold.timer = setTimeout(() => {
      if (cooldown !== hold) return;
      if (hold.skipped) hold.resume();
      else clearCooldown();
    }, IMAGE_ASSET_AUTO_READ_COOLDOWN_MS);
    hold.timer?.unref?.();
  };
  const refreshScope = () => {
    const scope = currentScope();
    if (scopeInitialized && (scope.root !== scopeRoot || scope.name !== scopeName)) {
      clearCooldown();
      if (authority) { clearTimeout(authority.timer); authority.reject(new Error("Image library connection changed.")); authority = null; }
      widgetLease = ""; authoritySnapshot = null; deliveredResultKey = "";
    }
    scopeInitialized = true; scopeRoot = scope.root; scopeName = scope.name;
  };
  const retireAuthorityRead = (expected, reason) => {
    if (authority && (!expected || authority.promise===expected)) {
      const error = new Error("작업이 변경되었습니다. 최신 상태에서 다시 확인하세요.");
      if (reason === "local_edit") {
        error.code = "HMB_IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED";
        error[IMAGE_ASSET_AUTHORITY_LOCAL_SUPERSEDED] = true;
      }
      clearTimeout(authority.timer); authority.reject(error); authority = null;
    }
  };

  const queryWidgetLease = (automaticValue = null) => {
    clearCooldown();
    refreshScope();
    if (latestProps.disabled) return Promise.reject(authorityError("locked"));
    if (!workflowIsCurrent() || registry?.get(runtimeId)?.bridgeOwners?.get(token)?.container !== container
        || typeof latestProps?.onChange !== "function") return Promise.reject(new Error("Image library connection is unavailable."));
    if (authority) return authority.promise;
    let resolve, reject;
    const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
    const pending = { requestId: "", promise, resolve, reject, timer: null, attempts:0,
      root:scopeRoot,name:scopeName,runtime:runtimeId,expectedLease:widgetLease||clean(bridgeValue(latestProps).widget_runtime_lease),deadline:authorityNow()+IMAGE_ASSET_AUTHORITY_TOTAL_MS };
    if (automaticValue?.phase === "idle" && (!automaticValue.operation || automaticValue.operation === "idle")) {
      const keys = Object.keys(automaticValue);
      if (keys.every(key => ["string","number","boolean"].includes(typeof automaticValue[key]))) {
        pending.auto = {keys,value:{...automaticValue},reader:reader(),workflow:latestProps.hmbWorkflowId,misses:0};
      }
    }
    authority = pending;
    const fail = error => { if(authority!==pending)return;clearTimeout(pending.timer);authority=null;reject(error); };
    const sendRead = () => {
      if(authority!==pending)return;
      const remaining=pending.deadline-authorityNow();
      if(remaining<=0){fail(new Error(AUTHORITY_TIMEOUT_MESSAGE));return;}
      refreshScope();
      if(authority!==pending)return;
      if (latestProps.disabled) { fail(authorityError("locked")); return; }
      if(!workflowIsCurrent()||scopeRoot!==pending.root||scopeName!==pending.name||runtimeId!==pending.runtime
        ||registry?.get(runtimeId)?.bridgeOwners?.get(token)?.container!==container){fail(new Error("Image library connection changed."));return;}
      clearTimeout(pending.timer);pending.attempts+=1;
      const requestId=pending.requestId=`widget-authority-${token}-${++authoritySequence}`;
      pending.timer=setTimeout(()=>{
        if(authority!==pending||pending.requestId!==requestId)return;
        if (pending.auto) pending.auto.misses++;
        if(pending.attempts<IMAGE_ASSET_AUTHORITY_MAX_ATTEMPTS)sendRead();
        else {
          if (pending.auto?.misses === IMAGE_ASSET_AUTHORITY_MAX_ATTEMPTS
              && sameIdle(pending.auto,bridgeValue(latestProps))) pauseAutomaticRead(pending.auto);
          fail(new Error(AUTHORITY_TIMEOUT_MESSAGE));
        }
      },Math.min(IMAGE_ASSET_AUTHORITY_ATTEMPT_MS,remaining));
      try {
        const request = { schema: "hmb-image-asset-thumbnail-bridge", version: 1,
          operation: "widget_authority", phase: "request", runtime_instance_id: runtimeId, request_id: requestId };
        const readAuthority = container.ownerDocument?.defaultView?.__hmbReadImageAssetAuthority0130;
        if (typeof readAuthority === "function" && pending.name && (!workflowId || typeof activeWorkflow === "function")) {
          Promise.resolve(readAuthority(pending.name, request, Math.min(IMAGE_ASSET_AUTHORITY_ATTEMPT_MS, remaining), workflowId))
            .then(value => {
              if (authority === pending && pending.requestId === requestId && isAuthorityResult(value)) register(value);
            })
            .catch(() => {
              // Keep the SDK's bounded retry but do not count a rejection as silence.
              if (authority === pending && pending.requestId === requestId) pending.auto = null;
            });
          return;
        }
        const result = latestProps.onChange(request);
        if (result?.catch) result.catch(error => { if(pending.requestId===requestId)fail(error); });
      } catch (error) { fail(error); }
    };
    pending.retry = sendRead;
    sendRead();
    return promise;
  };

  const dispatch = (rawRequest) => {
    if (!workflowIsCurrent()) throw new Error("Image library connection changed.");
    if (typeof latestProps?.onChange !== "function") {
      throw new Error("HMB image thumbnail bridge did not receive props.onChange.");
    }
    const source = rawRequest && typeof rawRequest === "object" ? rawRequest : {};
    if (clean(source.operation) === "widget_authority") return queryWidgetLease();
    if (widgetLease && clean(source.widget_runtime_lease) !== widgetLease) throw new Error("Image library connection changed; refresh before editing.");
    if (source.schema === "hmb-image-asset-canvas-load-v1") return latestProps.onChange(source);
    const operation = ["catalog_probe", "catalog_page", "cgt_catalog", "cgt_confirm", "cgt_cancel"].includes(clean(source.operation))
      ? clean(source.operation) : "hydrate";
    const request = {
      schema: "hmb-image-asset-thumbnail-bridge",
      version: 1,
      operation,
      phase: "request",
      runtime_instance_id: clean(source.runtime_instance_id),
      ...(clean(source.widget_runtime_lease) ? {widget_runtime_lease:clean(source.widget_runtime_lease)} : {}),
      request_id: clean(source.request_id),
      project_uid: clean(source.project_uid),
      manifest_signature: clean(source.manifest_signature),
      scan_revision: Math.max(0, Math.floor(Number(source.scan_revision) || 0)),
    };
    const projectCacheUid = clean(source.project_cache_uid);
    if (projectCacheUid) request.project_cache_uid = projectCacheUid;
    if (operation.startsWith("cgt_")) {
      request.session_id = clean(source.session_id);
      request.project_identity = clean(source.project_identity);
      if (!request.session_id || !request.request_id || request.runtime_instance_id !== runtimeId) throw new Error("Invalid CGT dialog request.");
      const cgtProjectId = clean(source.cgt_project_id);
      if (cgtProjectId) {
        if (!/^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/.test(cgtProjectId)) throw new Error("Invalid CGT project identity.");
        request.cgt_project_id = cgtProjectId;
      }
      if (operation === "cgt_confirm") {
        // On first project selection the current owner is empty. The engine
        // checks the proposed destination against the authenticated catalog.
        if (!request.project_identity) {
          const edit = source.hierarchy_request, binding = edit?.binding;
          const local = edit?.version === 2 && binding?.project_identity === "" && !binding.cgt_scope
            && Array.isArray(binding.members) && binding.members.every(row => row?.origin === "manual");
          if (source.bind_only || edit?.expected_structure?.project_identity !== "" || (!local && (!cgtProjectId
              || !clean(binding?.project_identity) || binding.cgt_scope?.project_id !== cgtProjectId))) {
            throw new Error("Invalid CGT project selection.");
          }
        }
        request.hierarchy_request = source.hierarchy_request;
        if (source.bind_only === true) request.bind_only = true;
      }
    } else if (operation === "catalog_page") {
      Object.assign(request,{session_id:clean(source.session_id),sequence:Math.max(0,Math.floor(Number(source.sequence)||0)),
        query:String(source.query||"").slice(0,256),folder:clean(source.folder).replaceAll("\\","/"),
        folder_signature:clean(source.folder_signature),
        source_view:["user","owned","default"].includes(source.source_view)?source.source_view:"project",
        offset:Math.max(0,Math.floor(Number(source.offset)||0)),limit:Math.min(80,Math.max(1,Math.floor(Number(source.limit)||80)))});
      if(!request.session_id || !request.request_id || request.runtime_instance_id!==runtimeId || !request.project_uid)
        throw new Error("Invalid HMB image catalog page request.");
    } else if (operation === "catalog_probe") {
      request.project_root = clean(source.project_root).replaceAll("\\", "/");
      request.probe_kind = clean(source.probe_kind);
      if (
        !request.runtime_instance_id
        || request.runtime_instance_id !== runtimeId
        || !request.request_id
        || !request.project_uid
        || !request.project_root
        || !["manifest", "folder"].includes(request.probe_kind)
      ) throw new Error("Invalid HMB image catalog probe request.");
    } else {
      request.asset_library_ids = Array.from(new Set(
        (Array.isArray(source.asset_library_ids) ? source.asset_library_ids : [])
          .map(clean)
          .filter(Boolean),
      ));
      if (
        !request.runtime_instance_id
        || request.runtime_instance_id !== runtimeId
        || !request.request_id
        || !request.project_uid
        || !request.manifest_signature
        || !request.asset_library_ids.length
      ) throw new Error("Invalid HMB image thumbnail bridge request.");
    }
    return latestProps.onChange(request);
  };

  const isAuthorityResult = value => value?.schema === "hmb-image-asset-thumbnail-bridge"
    && value.version === 1 && value.operation === "widget_authority" && value.phase === "result";

  const matchesAuthorityRead = value => {
    const pending = authority;
    const responseRuntime = clean(value?.runtime_instance_id);
    const requestRuntime = clean(value?.request_runtime_instance_id);
    const lease = clean(value?.widget_runtime_lease);
    if (!pending || !pending.requestId || latestProps.disabled || !workflowIsCurrent()
        || registry?.get(runtimeId)?.bridgeOwners?.get(token)?.container !== container || pending.root !== scopeRoot
        || pending.name !== scopeName || clean(value.request_id) !== pending.requestId
        || clean(value.canonical_node_name) !== pending.name || !isRuntimeId(lease)
        || retiredLeases.has(lease) || !isRuntimeId(responseRuntime)
        || (requestRuntime ? requestRuntime !== pending.runtime : responseRuntime !== pending.runtime)) return false;
    if (value.authority_error) return Object.hasOwn(AUTHORITY_ERRORS, value.authority_error) && value.authority_error !== "locked";
    const scope = value.canonical_scope;
    return scope?.schema === "hmb-image-bash-widget-authority-v1" && scope.widget_runtime_lease === lease
      && scope.publisher_instance_uuid === responseRuntime && isRuntimeId(clean(scope.channel_uuid));
  };

  const deliverResult = (value) => {
    if (
      clean(value?.schema) !== "hmb-image-asset-thumbnail-bridge"
      || clean(value?.phase) !== "result"
    ) return false;
    const operation = clean(value?.operation);
    if (operation === "widget_authority") {
      if (!isAuthorityResult(value) || !matchesAuthorityRead(value)) return false;
      const pending = authority, lease = clean(value.widget_runtime_lease);
      if (authorityNow() >= pending.deadline) {
        clearTimeout(pending.timer); authority = null; pending.reject(new Error(AUTHORITY_TIMEOUT_MESSAGE)); return false;
      }
      clearTimeout(pending.timer); authority = null;
      if (value.authority_error) {
        authoritySnapshot = null;
        if (value.authority_error === "state_changed" && pending.attempts < IMAGE_ASSET_AUTHORITY_MAX_ATTEMPTS) {
          authority = pending;
          pending.requestId = "";
          pending.timer = setTimeout(pending.retry, Math.min(120, pending.deadline - authorityNow()));
        } else pending.reject(authorityError(value.authority_error));
        return true;
      }
      if (widgetLease && widgetLease !== lease) retiredLeases.add(widgetLease);
      widgetLease = lease;
      authoritySnapshot = { ...value };
      const entry = publishBridgeOwners(registry, runtimeId, registry?.get(runtimeId)?.bridgeOwners || new Map());
      pending.resolve(lease); if (entry) wakeCatalogConsumers(entry);
      return true;
    }
    if (clean(value?.runtime_instance_id) !== runtimeId) return false;
    if (widgetLease && clean(value?.widget_runtime_lease) !== widgetLease) return false;
    if (!["hydrate", "catalog_probe", "catalog_page", "cgt_catalog", "cgt_confirm", "cgt_cancel"].includes(operation)) return false;
    const resultKey = `${operation}:${clean(value.request_id)}:${Math.max(0, Math.floor(Number(value.thumbnail_revision) || 0))}:${clean(value.outcome)}`;
    if (!resultKey || resultKey === deliveredResultKey) return false;
    const current = registry?.get(runtimeId) || {};
    if(operation==="catalog_page") {
      for(const item of current.pageConsumers?.values?.() || []) {
        try {item.consumer?.(value);} catch(_error) { /* Other mounted clients retain their own result. */ }
      }
      deliveredResultKey=resultKey;return true;
    }
    if (operation === "hydrate") rememberThumbnailResult(value);
    if (!deliverToConsumers(current, operation === "catalog_probe", value)) {
      // A result can race the main widget mount/remount. Retain one bounded
      // envelope; the consumer validates request/context/revision before use.
      const pendingKey = operation === "catalog_probe"
        ? "catalogPendingResult"
        : "pendingResult";
      registry?.set(runtimeId, { ...current, [pendingKey]: value });
      deliveredResultKey = resultKey;
      return false;
    }
    deliveredResultKey = resultKey;
    const pendingKey = operation === "catalog_probe"
        ? "catalogPendingResult"
        : "pendingResult";
    if (current[pendingKey]) {
      // A consumer may synchronously replace the bridge or enqueue a newer
      // envelope. Retire only the exact envelope on the current owner entry.
      const latest = registry?.get(runtimeId);
      if (latest?.[pendingKey] === current[pendingKey]) {
        const withoutPending = { ...latest };
        delete withoutPending[pendingKey];
        registry?.set(runtimeId, withoutPending);
      }
    }
    return true;
  };

  const register = (value, unlocked = false) => {
    const initialRegistration=!registeredOnce;registeredOnce=true;
    refreshScope();
    if (latestProps.disabled) {
      clearCooldown();
      if (authority) { clearTimeout(authority.timer); authority.reject(authorityError("locked")); authority = null; }
      authoritySnapshot = null;
    }
    const nextRuntimeId = clean(value?.runtime_instance_id);
    const incomingLease = clean(value?.widget_runtime_lease);
    const authorityResult = isAuthorityResult(value);
    if (!initialRegistration && runtimeId && nextRuntimeId !== runtimeId
        && !authorityResult && value?.phase !== "idle") return;
    if (authorityResult && !initialRegistration) {
      if (!matchesAuthorityRead(value)) {
        if (unlocked && (widgetLease || incomingLease) && !authority) queryWidgetLease().catch(() => {});
        return;
      }
      if (value.authority_error) {
        // A correlated failure may report the new publisher, but it never
        // replaces the live registry or certifies a widget lease.
        deliverResult(value);
        return;
      }
      if (authorityNow() >= authority.deadline) {
        const pending = authority;
        clearTimeout(pending.timer); authority = null; pending.reject(new Error(AUTHORITY_TIMEOUT_MESSAGE));
        return;
      }
    }
    if (cooldown && (unlocked || authorityNow() >= cooldown.until || !sameIdle(cooldown.probe,value))) clearCooldown();
    if (runtimeId && runtimeId !== nextRuntimeId) {
      if (authority && !authorityResult) { clearTimeout(authority.timer); authority.reject(new Error("Image library connection changed.")); authority = null; }
      widgetLease = ""; authoritySnapshot = null; retiredLeases.clear(); deliveredResultKey = "";
      const owners = registry?.get(runtimeId)?.bridgeOwners;
      if (owners instanceof Map) { owners.delete(token); publishBridgeOwners(registry, runtimeId, owners); }
    }
    runtimeId = nextRuntimeId;
    if(authority&&incomingLease&&clean(value?.phase)!=="result"&&authority.expectedLease&&incomingLease!==authority.expectedLease){
      clearTimeout(authority.timer);authority.reject(new Error("이미지 라이브러리 연결이 갱신되었습니다. 다시 선택하세요."));authority=null;
    }
    if (runtimeId && registry) {
      const prior = registry.get(runtimeId) || {};
      const owners = prior.bridgeOwners instanceof Map ? prior.bridgeOwners : new Map();
      owners.delete(token);
      owners.set(token, { token, container, dispatch, live: () => !disposed,
        refreshScope, get nodeName() { return currentScope().name; }, get nodeRoot() { return currentScope().root; },
        queryWidgetLease, get widgetRuntimeLease() { return widgetLease; },
        retireAuthorityRead,
        get authoritySnapshot() { return authoritySnapshot; },
        catalogPageVersion: Number(value?.catalog_page_version) || 0 });
      const entry = publishBridgeOwners(registry, runtimeId, owners);
      if (entry) wakeCatalogConsumers(entry);
    }
    deliverResult(value);
    if (!latestProps.disabled && incomingLease && !retiredLeases.has(incomingLease) && !authority
        && (incomingLease !== widgetLease || !authoritySnapshot) && (!authorityResult || initialRegistration || unlocked)) {
      if (cooldown) cooldown.skipped = true;
      else queryWidgetLease(value).catch(() => {});
    }
  };
  register(bridgeValue(latestProps));

  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    clearCooldown();
    if (authority) { clearTimeout(authority.timer); authority.reject(new Error("Image library connection was closed.")); authority = null; }
    const owners = runtimeId ? registry?.get(runtimeId)?.bridgeOwners : null;
    if (owners instanceof Map && owners.delete(token)) {
      // Teardown restores transport ownership without scheduling fresh work.
      // The surviving visible consumer keeps its existing cadence/requests.
      publishBridgeOwners(registry, runtimeId, owners);
    }
    if (container.__hmbImageAssetThumbnailBridgeCleanup === cleanup) {
      delete container.__hmbImageAssetThumbnailBridgeCleanup;
    }
  };
  container.__hmbImageAssetThumbnailBridgeCleanup = cleanup;

  return {
    cleanup,
    update(nextProps) {
      if (disposed) return;
      const unlocked = Boolean(latestProps.disabled) && !nextProps?.disabled;
      latestProps = nextProps || {};
      register(bridgeValue(latestProps), unlocked);
      makeContainerInert(container);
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

export default function HMBImageAssetThumbnailPatchBridgeWidget(container, props) {
  return hmbNativeUiContract(container, props, hmbNativeUiImplementation, { kind: "thumbnail", allowControl: null });
}
