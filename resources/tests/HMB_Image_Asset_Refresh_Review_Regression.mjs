import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import {
  hmbNormalizeImageAssetState,
  hmbSyncImageAssetRefreshReview,
  hmbRenderImageAssetRefreshReview,
  hmbImageAssetRefreshCleanupEligible,
  hmbInstallImageAssetRefreshReviewEvents,
  hmbPublishImageAssetState,
} from "../../widgets/HMBImageAssetLibraryWidget.js";

const report = {
  request_id: "review-1",
  project_root: "C:/projects/Example",
  project_id: "Example",
  status: "review",
  registered_count: 7,
  file_count: 8,
  missing_count: 1,
  unregistered_count: 2,
  safe_to_clean: true,
  error: "",
  missing_paths: ['Character/<missing> & "old".png'],
  unregistered_paths: ["Background/new.png", "Background/새 이미지.png"],
  cleaned_count: 0,
  backup_path: "",
  folders: [
    {label:"Ai_Ct_image",project_root:"C:/projects/Example",registered_count:3,file_count:4,missing_count:0,cleaned_count:0,backup_path:""},
    {label:"Partner A",project_root:"D:/Partner A",registered_count:4,file_count:4,missing_count:1,cleaned_count:0,backup_path:""},
  ],
};
const initial = hmbNormalizeImageAssetState({
  project_root: report.project_root,
  project_id: report.project_id,
  asset_refresh_review: report,
});
assert.deepEqual(initial.asset_refresh_review, report);
assert.deepEqual(hmbNormalizeImageAssetState(initial).asset_refresh_review, report);
assert.deepEqual(hmbNormalizeImageAssetState({ asset_refresh_review: [] }).asset_refresh_review, {});
assert.deepEqual(hmbNormalizeImageAssetState({ asset_cleanup_request: { request_id: "review-1", paths: ["injected"] } }).asset_cleanup_request, { request_id: "review-1" });
assert.equal(hmbImageAssetRefreshCleanupEligible(initial), true);
assert.equal(hmbImageAssetRefreshCleanupEligible(initial, { ...report, project_root: report.project_root.toUpperCase() }), true);
for (const change of [
  { safe_to_clean: false }, { safe_to_clean: "true" }, { missing_count: 0 },
  { status: "error" }, { status: "cleaned" }, { project_root: "C:/projects/Other" },
  { project_id: "Other" },
]) {
  assert.equal(hmbImageAssetRefreshCleanupEligible(initial, { ...report, ...change }), false);
}

const lifecycle = {};
let view = hmbSyncImageAssetRefreshReview(lifecycle, initial);
let markup = hmbRenderImageAssetRefreshReview(initial, view);
assert.match(markup, /data-refresh-cleanup-confirm[^>]*>확인</);
assert.match(markup, /이동되었거나 이름이 바뀌었을 수/);
assert.match(markup, /자동으로 등록하지 않습니다/);
assert.match(markup, /검사한 폴더/);
assert.match(markup, /Partner A/);
assert.ok(markup.includes("Character/&lt;missing&gt; &amp; &quot;old&quot;.png"));
assert.ok(!markup.includes("<missing>"));
delete lifecycle.__hmbImageAssetRefreshReviewOpen;
assert.equal(hmbSyncImageAssetRefreshReview(lifecycle, hmbNormalizeImageAssetState(initial)), null, "An echo must not reopen a dismissed report.");
assert.equal(hmbSyncImageAssetRefreshReview(lifecycle, { ...initial, asset_refresh_review: { ...report, status: "cleaned" } }), null, "A dismissed report stays closed when its status changes.");
const next = hmbNormalizeImageAssetState({ ...initial, asset_refresh_review: { ...report, request_id: "review-2" } });
assert.ok(hmbSyncImageAssetRefreshReview(lifecycle, next), "A new refresh token opens a fresh report.");
assert.equal(hmbSyncImageAssetRefreshReview(lifecycle, { ...next, project_root: "C:/projects/Other" }), null);

class Control {
  constructor() { this.handlers = new Map(); this.disabled = false; }
  addEventListener(type, handler) {
    const items = this.handlers.get(type) || [];
    items.push(handler);
    this.handlers.set(type, items);
  }
  focus() { this.focused = true; }
  removeEventListener(type, handler) {
    this.handlers.set(type, (this.handlers.get(type) || []).filter((item) => item !== handler));
  }
  setAttribute() {}
  removeAttribute() {}
  querySelectorAll() { return []; }
  dispatch(type, details = {}) {
    const event = { type, target: this, preventDefault() { this.prevented = true; }, stopPropagation() { this.stopped = true; }, ...details };
    for (const handler of this.handlers.get(type) || []) handler(event);
    return event;
  }
}

function makeHarness(value = initial, publish = () => {}) {
  const writes = [];
  const container = {
    controls: new Map(),
    querySelector(selector) { return this.controls.get(selector) || null; },
    querySelectorAll(selector) {
      if (selector === "[data-refresh-review-cancel]") return [this.controls.get(selector)].filter(Boolean);
      return [];
    },
  };
  const props = { onChange(serialized) { writes.push(JSON.parse(serialized)); return publish(serialized); } };
  const remount = (incoming) => {
    const state = hmbNormalizeImageAssetState(incoming);
    container.__hmbImageAssetLatestState = state;
    const current = hmbSyncImageAssetRefreshReview(container, state);
    container.markup = hmbRenderImageAssetRefreshReview(state, current);
    container.controls.clear();
    for (const attribute of ["data-refresh-review-backdrop", "data-refresh-review-cancel", "data-refresh-cleanup-confirm"]) {
      if (container.markup.includes(attribute)) container.controls.set(`[${attribute}]`, new Control());
    }
    hmbInstallImageAssetRefreshReviewEvents(container, state, props, remount, (target, type, handler, options) => target?.addEventListener(type, handler, options));
    return state;
  };
  remount(value);
  return { container, props, writes, remount, click(selector) { return container.querySelector(selector)?.dispatch("click"); } };
}

const cancelled = makeHarness();
assert.match(cancelled.container.markup, /JSON 메타데이터만/);
assert.match(cancelled.container.markup, /실제 이미지 파일은 변경하지 않습니다/);
assert.match(cancelled.container.markup, /백업을 생성/);
assert.match(cancelled.container.markup, /기존 Shot은 수정하지 않습니다/);
assert.equal(cancelled.writes.length, 0, "Displaying the report never publishes.");
cancelled.click("[data-refresh-review-cancel]");
assert.equal(cancelled.writes.length, 0, "Cancel never publishes.");
assert.equal(cancelled.container.markup, "");
cancelled.remount(initial);
assert.equal(cancelled.container.markup, "", "An unrelated remount preserves dismissal.");

const escape = makeHarness();
const escaped = escape.container.querySelector("[data-refresh-review-backdrop]").dispatch("keydown", { key: "Escape" });
assert.equal(escaped.stopped, true);
assert.equal(escape.container.markup, "");
assert.equal(escape.writes.length, 0);

const confirmed = makeHarness();
const confirm = confirmed.container.querySelector("[data-refresh-cleanup-confirm]");
confirm.dispatch("click");
confirm.dispatch("click");
assert.equal(confirmed.writes.length, 1, "A duplicate confirm event cannot publish twice.");
assert.deepEqual(confirmed.writes[0].asset_cleanup_request, { request_id: report.request_id });
assert.deepEqual(confirmed.writes[0].asset_refresh_review, report);
assert.deepEqual(confirmed.container.__hmbImageAssetLatestState.asset_cleanup_request, {}, "The transient request is cleared locally after emission.");
const futureWrites = [];
hmbPublishImageAssetState(confirmed.container, { onChange(value) { futureWrites.push(JSON.parse(value)); } }, confirmed.container.__hmbImageAssetLatestState);
assert.deepEqual(futureWrites[0].asset_cleanup_request, {}, "Later state publications cannot replay cleanup.");
const cleanedState = hmbNormalizeImageAssetState({ ...confirmed.container.__hmbImageAssetLatestState, asset_refresh_review: {
  ...report, status: "cleaned", cleaned_count: 1, backup_path: "D:/Partner A/backup.json",
  folders: [report.folders[0], {...report.folders[1], missing_count:0, cleaned_count:1, backup_path:"D:/Partner A/backup.json"}],
} });
confirmed.remount(cleanedState);
assert.match(confirmed.container.markup, /정리한 등록: 1/);
assert.match(confirmed.container.markup, /backup\.json/);
assert.equal(confirmed.container.__hmbImageAssetRefreshCleanupPending, undefined);
assert.equal(confirmed.container.querySelector("[data-refresh-cleanup-confirm]"), null);

let syncHarness;
syncHarness = makeHarness(initial, () => {
  syncHarness.remount(cleanedState);
});
syncHarness.click("[data-refresh-cleanup-confirm]");
assert.equal(syncHarness.container.__hmbImageAssetLatestState.asset_refresh_review.status, "cleaned", "A synchronous server completion must not be overwritten by the submitted review.");

let rejectTransport;
const failed = makeHarness(initial, () => new Promise((_resolve, reject) => { rejectTransport = reject; }));
failed.click("[data-refresh-cleanup-confirm]");
const previousError = console.error;
console.error = () => {};
try {
  rejectTransport(new Error("cleanup transport failed"));
  await Promise.resolve();
  assert.equal(failed.container.__hmbImageAssetRefreshCleanupPending, undefined);
  assert.match(failed.container.markup, /cleanup transport failed/);
  assert.deepEqual(failed.container.__hmbImageAssetLatestState.asset_cleanup_request, {});
} finally {
  console.error = previousError;
}

const legacyEnglish = hmbNormalizeImageAssetState({ ...initial, language: "en" });
assert.equal(legacyEnglish.language, "ko");
markup = hmbRenderImageAssetRefreshReview(legacyEnglish, { review: legacyEnglish.asset_refresh_review });
assert.match(markup, /실제 이미지 파일은 변경하지 않습니다/);
assert.match(markup, /기존 Shot은 수정하지 않습니다/);
assert.match(markup, /자동으로 등록하지 않습니다/);

console.log("HMB ImageAsset Refresh review regression: PASS (safe review, explicit confirmation, dismissal, escaped paths, transient command, completion and failure)");

const require = createRequire(import.meta.url);
let playwright;
try { playwright = require("playwright"); }
catch {
  try { playwright = require(path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright")); }
  catch { /* Pure state/event regressions above remain portable. */ }
}
const executablePath = process.env.HMB_IMAGE_ASSET_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
if (playwright && fs.existsSync(executablePath)) {
  const widgetSource = fs.readFileSync(new URL("../../widgets/HMBImageAssetLibraryWidget.js", import.meta.url));
  const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#111}#widget{width:1100px;height:780px}</style><div id="widget"></div><script type="module">
    import mount, * as widget from '/widget.js'; window.widget=widget;
    window.mountReview=(state,compact)=>{window.controller?.cleanup();const previous=document.getElementById('widget'),container=document.createElement('div');container.id='widget';previous.replaceWith(container);window.container=container;window.writes=[];window.props=(value)=>({value,onChange:(serialized)=>window.writes.push(JSON.parse(serialized))});window.controller=mount(container,window.props(state));if(compact)widget.hmbSetImageAssetLibraryCompact(container,true,{geometry:false});};window.ready=true;
  </script>`;
  let browser;
  try {
    browser = await playwright.chromium.launch({ executablePath, headless: true });
    const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== "http://imageasset.test") return route.abort();
      const script = url.pathname === "/widget.js";
      return route.fulfill({ contentType: script ? "text/javascript" : "text/html", body: script ? widgetSource : html });
    });
    await page.goto("http://imageasset.test/");
    await page.waitForFunction(() => window.ready);
    await page.clock.install();
    const saved = { ...initial, project_uid: "example", project_cache_uid: "example-cache", asset_refresh_review: {},
      edit_transport_schema: "hmb-image-asset-edit-v1",
      assets: [{ source_uid: "source-hero", asset_library_id: "asset-hero", asset_id: "Hero", registered: true, relative_path: "BG/Hero.png",
        selected: true, selection_order: 1, source_kind: "project", image_name: "Hero" }],
      shot_routing: { ...initial.shot_routing, shots: initial.shot_routing.shots.map(
        (shot, index) => index ? shot : { ...shot, selected_source_uids: ["source-hero"] }) } };
    await page.evaluate(value => {
      window.bridgeRequests = [];
      const registry = window.__HMB_IMAGE_ASSET_THUMBNAIL_PATCH_BRIDGES_V1__ ||= new Map();
      registry.set(value.shot_routing.publisher_instance_uuid, { dispatch: request => window.bridgeRequests.push(request) });
      window.mountReview(value, false);
    }, saved);
    await page.clock.fastForward(61000);
    await page.evaluate(value => {
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
      window.controller.update(window.props(value));
    }, saved);
    await page.clock.fastForward(61000);
    await page.evaluate(value => window.mountReview(value, false), saved);
    await page.clock.fastForward(61000);
    assert.deepEqual(await page.evaluate(() => window.bridgeRequests.filter(request => request.operation === "catalog_probe")), [],
      "Idle time, focus and reopening a saved widget must never poll the shared catalog.");
    assert.equal(await page.evaluate(() => window.writes.some(value => (value.edits || value).refresh_revision > 0)), false);
    const reload = page.locator("[data-project-reload]");
    const chooser = page.locator("[data-refresh-chooser]");
    const currentFolder = chooser.locator('[data-refresh-scope="current"]');
    const allFolders = chooser.locator('[data-refresh-scope="all"]');
    const refreshRevision = () => page.evaluate(() => Math.max(0,
      ...window.writes.map(value => Number((value.edits || value).refresh_revision) || 0)));
    const openRefresh = async (shift = false) => {
      const before = await refreshRevision();
      await reload.click({ modifiers: shift ? ["Shift"] : [] });
      await chooser.waitFor({ state: "visible" });
      await page.clock.runFor(80);
      assert.equal(await chooser.locator("button").count(), 2);
      assert.equal(await allFolders.isEnabled(), true);
      assert.equal(await refreshRevision(), before, "Opening the chooser must never start a scan, even with Shift");
    };
    const refreshAll = async () => {
      await openRefresh();
      await allFolders.click();
      await chooser.waitFor({ state: "hidden" });
    };
    await refreshAll();
    await page.waitForFunction(() => window.writes.some(value => (value.edits || value).refresh_revision === 1));
    assert.equal(await reload.isDisabled(), true);
    await page.evaluate(() => {
      window.ack = { ...window.container.__hmbImageAssetLatestState, scan_busy: true, scan_request_id: "slow-refresh", refresh_revision: 1 };
      window.controller.update(window.props(window.ack));
    });
    assert.equal(await page.evaluate(() => window.writes.find(value => value.edits?.refresh_revision === 1)?.schema),
      "hmb-image-asset-edit-v1", "Exercise the installed widget's compact edit transport");
    assert.equal(await page.evaluate(() => window.container.__hmbImageAssetLatestState.scan_request_id), "slow-refresh",
      "An engine scan receipt must not be consumed as the compact edit's local echo");
    await page.clock.fastForward(41000);
    assert.equal(await reload.isEnabled(), true, "An acknowledged slow scan leaves the catalog usable");
    assert.equal(await page.locator(".toolbar-status strong").textContent(), "새로고침 지연 중");
    assert.equal(await page.locator("[data-transport-status]").textContent(), "");
    assert.deepEqual(await page.evaluate(() => {
      const state = window.container.__hmbImageAssetLatestState;
      return [state.assets.map(row => row.source_uid), state.shot_routing.shots[0].selected_source_uids,
        window.writes.filter(value => value.edits?.refresh_revision === 1).length];
    }), [["source-hero"], ["source-hero"], 1], "A UI deadline preserves cards and shot selections without resubmitting");
    await page.evaluate(() => window.controller.update(window.props({ ...window.ack })));
    assert.equal(await reload.isEnabled(), true, "A late busy frame cannot re-lock Refresh");
    await page.evaluate(() => window.controller.update(window.props({ ...window.ack, scan_delayed: true })));
    assert.equal(await page.locator(".toolbar-status strong").textContent(), "새로고침 지연 중",
      "A late delay acknowledgement supersedes the client deadline for the same request");
    assert.doesNotMatch(await page.locator("[data-transport-status]").textContent(), /결과를 받지 못했습니다/);
    await page.evaluate(() => window.controller.update(window.props({ ...window.ack, scan_busy: false })));
    assert.doesNotMatch(await page.locator(".toolbar-status strong").textContent(), /지연 중|불러오는 중/);
    await refreshAll();
    await page.waitForFunction(() => window.writes.some(value => (value.edits || value).refresh_revision === 2));
    await page.evaluate(() => {
      const result = { ...window.container.__hmbImageAssetLatestState, scan_busy: false, scan_request_id: "refresh-two", refresh_revision: 2 };
      window.controller.update(window.props(result));
      window.controller.update(window.props({ ...result, scan_busy: true }));
    });
    assert.equal(await reload.isEnabled(), true, "A successful retry stays idle after an out-of-order busy frame");
    await refreshAll();
    await page.waitForFunction(() => window.writes.some(value => (value.edits || value).refresh_revision === 3));
    await page.evaluate(() => {
      window.delayed = { ...window.container.__hmbImageAssetLatestState, scan_request_id: "slow-share",
        refresh_revision: 3, scan_busy: true, scan_delayed: true };
      window.controller.update(window.props({ ...window.delayed, scan_delayed: false }));
      window.controller.update(window.props(window.delayed));
    });
    const status = page.locator(".toolbar-status strong");
    assert.equal(await status.textContent(), "새로고침 지연 중");
    assert.equal(await page.locator("[data-project-select]").isEnabled(), true, "A slow share leaves project navigation usable");
    await page.clock.fastForward(81000);
    await page.evaluate(() => window.controller.update(window.props({ ...window.delayed, scan_delayed: false })));
    assert.equal(await status.textContent(), "새로고침 지연 중", "The local deadline and older busy frame cannot end an active scan");
    assert.doesNotMatch(await page.locator("[data-transport-status]").textContent(), /결과를 받지 못했습니다/);
    await page.evaluate(() => {
      window.controller.update(window.props({ ...window.delayed, scan_revision: 2, scan_busy: false, scan_delayed: false }));
      window.controller.update(window.props(window.delayed));
    });
    assert.doesNotMatch(await status.textContent(), /지연 중|불러오는 중/);
    assert.equal(await reload.isEnabled(), true);
    await refreshAll();
    await page.waitForFunction(() => window.writes.some(value => value.edits?.refresh_revision === 4));
    await page.clock.fastForward(41000);
    assert.match(await page.locator("[data-transport-status]").textContent(), /새로고침 접수를 확인하지 못했습니다/);
    await page.evaluate(() => {
      window.late = { ...window.container.__hmbImageAssetLatestState, scan_busy: true,
        scan_request_id: "late-receipt", refresh_revision: 4 };
      window.controller.update(window.props(window.late));
    });
    assert.equal(await status.textContent(), "새로고침 지연 중");
    assert.equal(await page.locator("[data-transport-status]").textContent(), "");
    await page.evaluate(() => window.controller.update(window.props({
      ...window.late, scan_busy: false, error: "프로젝트 공유 폴더 접근 거부",
    })));
    assert.equal(await status.textContent(), "프로젝트 공유 폴더 접근 거부", "A real scan error remains visible after a late receipt");
    // Exercise the real folder tree and compact transport. The selected
    // directory is the root of the requested subtree, not its first child.
    const folder = "BG/세트 1";
    const subtree = {
      ...saved, folders: [folder, `${folder}/하위`], expanded_folders: ["$root", "$default", "BG"],
      assets: saved.assets.map(asset => ({ ...asset, relative_path: `${folder}/하위/Hero.png` })),
    };
    const labels = async () => Promise.all([currentFolder, allFolders].map(async button => (await button.innerText()).trim()));
    await page.evaluate(value => window.mountReview(value, false), { ...subtree, language: "ko" });
    await page.locator(`.tree [data-folder-path="${folder}"]`).click();
    for (const cancel of ["outside", "escape", "toggle"]) {
      await openRefresh(cancel === "escape");
      assert.deepEqual(await labels(), ["현재 폴더", "전체 폴더"]);
      assert.equal(await currentFolder.isEnabled(), true);
      if (cancel === "outside") await page.mouse.click(1170, 870);
      else if (cancel === "escape") await page.keyboard.press("Escape");
      else await reload.click();
      await chooser.waitFor({ state: "hidden" });
      await page.clock.runFor(80);
      assert.equal(await refreshRevision(), 0, `${cancel}: cancellation must not submit a scan`);
    }
    for (const [revision, scope] of [[1, "current"], [2, "all"], [3, "current"], [4, "all"]]) {
      const root = revision === 4;
      if (root) await page.locator('.tree [data-folder-key="$root"]').click();
      await openRefresh(revision === 1);
      assert.equal(await currentFolder.isDisabled(), root);
      await (scope === "current" ? currentFolder : allFolders).click();
      await chooser.waitFor({ state: "hidden" });
      await page.waitForFunction(rev => window.writes.some(write => write.edits?.refresh_revision === rev), revision);
      const requests = await page.evaluate(rev => window.writes.filter(write => write.edits?.refresh_revision === rev), revision);
      assert.equal(requests.length, 1, `${scope}: one refresh per explicit choice`);
      const [{ schema, edits }] = requests;
      assert.equal(schema, "hmb-image-asset-edit-v1");
      assert.equal(edits.selected_folder_path, root ? "" : folder);
      if (scope === "current") assert.equal(edits.refresh_folder, folder);
      else assert.equal(Object.hasOwn(edits, "refresh_folder"), false, "All folders must clear any previous subtree");
      await page.evaluate(rev => {
        const ack = { ...window.container.__hmbImageAssetLatestState, scan_request_id: `scope-${rev}`, scan_busy: true };
        window.controller.update(window.props(ack));
        window.controller.update(window.props({ ...ack, scan_busy: false, scan_revision: rev }));
      }, revision);
    }
    await page.evaluate(value => window.mountReview(value, false), {
      ...subtree, language: "en", selected_folder_path: folder, error: "Project scan failed",
    });
    await openRefresh(true);
    assert.deepEqual(await labels(), ["현재 폴더", "전체 폴더"]);
    assert.equal(await currentFolder.isDisabled(), true, "A scan error requires a full refresh despite the selected folder");
    await allFolders.click();
    await chooser.waitFor({ state: "hidden" });
    await page.waitForFunction(() => window.writes.some(write => write.edits?.refresh_revision === 1));
    assert.equal(await page.evaluate(() => Object.hasOwn(
      window.writes.find(write => write.edits?.refresh_revision === 1).edits, "refresh_folder")), false);
    for (const compact of [false, true]) {
      await page.evaluate(({ value, compact }) => {
        window.mountReview(value, compact);
        window.container.style.cssText = "transform-origin:0 0;transform:scale(.65)";
      }, { value: { ...subtree, language: "ko", selected_folder_path: folder }, compact });
      await openRefresh();
      const [left, right, root, panel] = await Promise.all(
        [currentFolder, allFolders, page.locator(".hmb-image-assets"), chooser].map(item => item.boundingBox()));
      assert.equal(left.y, right.y, "Folder choices must share a row");
      assert.ok(left.x + left.width <= right.x);
      assert.ok(panel.x >= root.x && panel.x + panel.width <= root.x + root.width && panel.y + panel.height <= root.y + root.height);
      await page.keyboard.press("ArrowRight");
      assert.equal(await allFolders.evaluate(el => el === document.activeElement), true);
      await page.keyboard.press("ArrowLeft");
      assert.equal(await currentFolder.evaluate(el => el === document.activeElement), true);
      await currentFolder.evaluate(el => { el.click(); el.click(); });
      await page.clock.runFor(150);
      const writes = await page.evaluate(() => window.writes.filter(write => write.edits?.refresh_revision));
      assert.equal(writes.length, 1, "Repeated clicks must submit only one scan");
      assert.equal(writes[0].edits.refresh_folder, folder);
    }
    console.log("HMB ImageAsset Refresh chooser: PASS (KO/EN, Shift, cancel, subtree, all, repeat, root, error, zoom and compact)");
    await page.evaluate(value => {
      const node = document.createElement("div");
      node.className = "react-flow__node";
      node.dataset.id = "RefreshOwner";
      window.container.replaceWith(node);
      node.appendChild(window.container);
      window.serverView = { ...value, widget_runtime_lease: "50428a08-7111-43b8-886f-4dc478587382" };
      window.readCount = 0;
      const bridge = {
        authorityProtocol: "hmb-imageasset-authority-scope-v2",
        widget_runtime_lease: window.serverView.widget_runtime_lease,
        // Keep the node-scoped thumbnail transport. Without it the first
        // thumbnail paint asks for the lease again, racing the refresh timer.
        dispatch: request => window.bridgeRequests.push(request),
        get authoritySnapshot() {
          return { canonical_node_name: node.dataset.id, canonical_scope: window.widget.hmbImageAssetAuthorityScope(window.serverView) };
        },
        async queryWidgetLease() {
          window.readCount++;
          window.controller.update(window.props(JSON.stringify(window.serverView)));
          return this.widget_runtime_lease;
        },
      };
      window.mountReview(window.serverView, false);
      const registry = window.__HMB_IMAGE_ASSET_THUMBNAIL_PATCH_BRIDGES_V1__;
      const runtime = value.shot_routing.publisher_instance_uuid;
      registry.set(runtime, { ...registry.get(runtime), forNode: (name, root) => name === node.dataset.id && root === node ? bridge : null });
    }, saved);
    await refreshAll();
    await page.clock.runFor(150);
    await page.waitForFunction(() => window.writes.some(value => value.edits?.refresh_revision === 1));
    await page.evaluate(() => {
      const state = window.container.__hmbImageAssetLatestState;
      window.readsBeforeDeadline = window.readCount;
      window.serverView = { ...state, scan_revision: state.scan_revision + 1,
        scan_busy: false, scan_request_id: "completed-while-restoring", error: "읽기 권한 없음" };
      // The engine finished during restore, but its normal completion event was dropped.
    });
    await page.clock.fastForward(41000);
    assert.equal(await status.textContent(), "읽기 권한 없음");
    assert.equal(await page.locator("[data-transport-status]").textContent(), "");
    assert.deepEqual(await page.evaluate(() => [window.readCount - window.readsBeforeDeadline,
      window.writes.filter(value => value.edits?.refresh_revision === 1).length]), [1, 1],
      "A single read-only recovery retrieves the retained result without starting another scan");
    for (const compact of [false, true]) {
      await page.evaluate(({ value, compact }) => window.mountReview(value, compact), { value: { ...initial, asset_refresh_review: {} }, compact });
      const sizeBefore = await page.locator(".hmb-image-assets").boundingBox();
      await page.evaluate((report) => {
        window.controller.update(window.props({ ...window.container.__hmbImageAssetLatestState, scan_revision: 1, asset_refresh_review: report }));
      }, report);
      const layout = await page.locator("[data-refresh-review-backdrop]").evaluate((backdrop) => ({
        insideHiddenExpanded: Boolean(backdrop.closest("[data-library-expanded]")),
        compact: backdrop.parentElement.getAttribute("data-library-compact"),
        topInert: backdrop.parentElement.querySelector(".top").inert,
        compactContentInert: backdrop.parentElement.querySelector("[data-library-compact-summary]").inert,
        dialogHeight: backdrop.querySelector('[role="dialog"]').getBoundingClientRect().height,
      }));
      assert.equal(layout.insideHiddenExpanded, false);
      assert.equal(layout.compact, String(compact));
      assert.equal(layout.topInert, true);
      assert.equal(layout.compactContentInert, true);
      assert.ok(layout.dialogHeight > 50, JSON.stringify(layout));
      const sizeDuring = await page.locator(".hmb-image-assets").boundingBox();
      assert.equal(sizeDuring.height, sizeBefore.height, "The modal must not resize or switch the compact/expanded layout.");
      assert.equal(await page.evaluate(() => window.writes.length), 0);
      await page.locator("[data-refresh-cleanup-confirm]").click();
      assert.equal(await page.evaluate(() => window.writes.length), 1);
      assert.deepEqual(await page.evaluate(() => window.writes[0].asset_cleanup_request), { request_id: report.request_id });
      await page.evaluate((report) => {
        window.controller.update(window.props({ ...window.container.__hmbImageAssetLatestState, scan_revision: 2, asset_refresh_review: { ...report, status: "cleaned", cleaned_count: 1, backup_path: "backup.json" } }));
      }, report);
      assert.match(await page.locator("[data-refresh-review-backdrop]").textContent(), /정리한 등록: 1/);
      await page.locator("[data-refresh-review-cancel]").first().click();
      assert.equal(await page.locator("[data-refresh-review-backdrop]").count(), 0);
      assert.equal(await page.locator(".top").evaluate((element) => element.inert), false);
      assert.equal(await page.locator(".hmb-image-assets").getAttribute("data-library-compact"), String(compact));
    }
    assert.deepEqual(errors, []);
    console.log("HMB ImageAsset Refresh browser regression: PASS (local catalog on reopen, delayed scan, late acknowledgement/completion, unresponsive request, expanded/compact review)");
  } finally {
    await browser?.close();
  }
} else console.log("HMB ImageAsset Refresh browser regression: SKIP (optional Playwright/Chrome unavailable)");
