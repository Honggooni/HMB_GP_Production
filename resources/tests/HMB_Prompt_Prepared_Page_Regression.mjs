// Actual Chromium widget regression. Local synthetic callbacks only; no engine,
// provider, workflow file or billable generation endpoint is contacted.
import { listenBrowserSafeLoopback } from "./_hmb_browser_loopback.mjs";
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const require = createRequire(import.meta.url);
let playwright;
try { playwright = require('playwright'); }
catch { playwright = require(path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')); }
const original = fs.readFileSync(process.env.HMB_PROMPT_TEST_WIDGET || new URL('../../widgets/HMBPromptLibraryScopedBindingWidget.js', import.meta.url), 'utf8');
const imageRows = Number(process.env.HMB_PROMPT_PREPARED_IMAGES || 4);
const baseline = process.env.HMB_PROMPT_MEASURE_BASELINE === '1';
assert.ok([4, 50].includes(imageRows));
let source = original;
for (const [name, probe] of [
  ['normalize', 'export function normalizeState(input) {'],
  ['render', /function render\([^)]*\) \{/u],
  ['tree_patch', /export function hmbPatchPromptDashboard\([^)]*\) \{/u],
  ['fit', 'function hmbFitGroupHeightsToCenter(container, state, measuredHosts = null) {'],
  ['scroll_restore', 'function hmbRestoreSourceScrollNow(container) {'],
]) {
  const declaration = typeof probe === 'string' ? probe : source.match(probe)?.[0];
  assert.ok(declaration && source.includes(declaration), String(probe));
  source = source.replace(declaration, `${declaration}\nif (globalThis.__pageProbe) { globalThis.__pageProbe.${name}++; ${name === 'normalize' ? 'globalThis.__pageStacks.push(new Error().stack);' : ''} }`);
}
for (const [name, declaration] of [
  ['status', 'export function hmbApplyPromptShotRunState(container, channel, options = {}, previousStatus = null) {'],
  ['disabled', 'function hmbApplyPromptDisabledFeedback(container, disabled) {'],
]) {
  assert.ok(source.includes(declaration));
  source = source.replace(declaration, `${declaration}\nif (globalThis.__replayProbe) globalThis.__replayProbe.${name}++;`);
}
source += '\nexport {hmbReadStoredSourceScroll};';
const server = http.createServer((request, response) => {
  response.setHeader('Content-Type', request.url === '/widget.js' ? 'text/javascript; charset=utf-8' : 'text/html; charset=utf-8');
  response.end(request.url === '/widget.js' ? source : '<!doctype html><meta charset="utf-8"><div class="react-flow__node" id="shell" style="height:1350px;width:1800px"><div style="height:96px">Synthetic native header</div><div id="host"></div></div>');
});
await listenBrowserSafeLoopback(server);
const browser = await playwright.chromium.launch({headless: true, executablePath: process.env.HMB_PROMPT_TEST_BROWSER || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'});
const receipt = {schema: 'hmb-prompt-prepared-pages-v1', source_sha256: crypto.createHash('sha256').update(original).digest('hex'), external_requests: 0, paid_submissions: 0};
try {
  const page = await browser.newPage({viewport: {width: 1900, height: 1500}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', route => {
    if (new URL(route.request().url()).hostname !== '127.0.0.1') { receipt.external_requests++; return route.abort(); }
    return route.continue();
  });
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  receipt.result = await page.evaluate(async ({imageRows, baseline}) => {
    const widget = await import('/widget.js');
    const legacy={dataset:{hmbImageSourceScrollTop:'210',hmbVideoSourceScrollTop:'320',hmbManagerBodyScrollTop:'430'}};
    const scrollKeys=['imageSources','videoSources','managerBody'];
    if(JSON.stringify(scrollKeys.map(key=>widget.hmbReadStoredSourceScroll(legacy,key)))!=='[210,320,430]')throw Error('Legacy dataset scroll was discarded');
    legacy.__hmbPromptLibraryScrollMemory={imageSources:0,videoSources:17,managerBody:0};
    if(JSON.stringify(scrollKeys.map(key=>widget.hmbReadStoredSourceScroll(legacy,key)))!=='[0,17,0]')throw Error('Explicit zero scroll leaked a previous page dataset');
    const channel = '11111111-1111-4111-8111-111111111111';
    const shots = Array.from({length: 5}, (_, index) => ({channel_uuid: channel, shot_uuid: `22222222-2222-4222-8222-${String(index + 1).padStart(12, '0')}`, number: index + 1, name: `Prepared asset ${index + 1}`, selected_source_uids: []}));
    let latest = widget.normalizeState({multi_shot_enabled: true, shot: shots[0], source_sync_revision: 1, image_asset: {shot_catalog: shots, shot_catalog_routing: {publisher_instance_uuid: channel, channel_uuid: channel, generation: 1, metadata_sha256: 'a'.repeat(64)}}});
    const key = Object.keys(latest.text)[0];
    const expected = new Map();
    for (const shot of shots) {
      widget.hmbSwitchPromptShot(latest, shot.shot_uuid);
      latest.images[0].label = `Image ${shot.number}`;
      latest.images[0].owner = `Target ${shot.number} {literal}`;
      latest.images[0].surface_2d = false;
      const first = latest.images[0];
      latest.images = Array.from({length: imageRows}, (_, index) => ({...structuredClone(first),
        slot: index + 1, token: `@image${index + 1}`, name: `IMAGE_${String(index + 1).padStart(2, '0')}`,
        label: index ? `Image ${shot.number}/${index + 1}` : first.label,
        ...(imageRows === 50 && !baseline ? {color_picks: ['Green', 'Pink', 'Blue'].slice(0, 1 + index % 3)} : {}),
        owner: index ? `Target ${shot.number}/${index + 1} {literal}` : first.owner}));
      latest.text[key] = `Original ${shot.number} 한글 {literal} 0 OFF`;
      expected.set(shot.shot_uuid, latest.text[key]);
      widget.hmbStorePromptShotDocument(latest);
    }
    widget.hmbSwitchPromptShot(latest, shots[0].shot_uuid);
    const host = document.querySelector('#host');
    let controller;
    let publications = 0;
    let transportOverride;
    const props = value => ({value: JSON.stringify(value), disabled: false, onChange(next) {
      publications++;
      if (transportOverride) return transportOverride(next);
      latest = JSON.parse(next);
      controller.update(props(latest));
    }});
    const frames = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const select = async index => {
      host.querySelector(`[data-prompt-shot="${shots[index].shot_uuid}"]`).click();
      await frames(); await frames();
    };
    const newProbe = () => ({normalize: 0, render: 0, tree_patch: 0, fit: 0, listeners: 0, scroll_restore: 0});
    globalThis.__pageStacks = [];
    globalThis.__pageProbe = newProbe();
    let removedEditors = 0;
    const startup = new MutationObserver(records => {
      for (const record of records) for (const node of record.removedNodes) {
        if (node.matches?.('.prompt-shot-content') || node.querySelector?.('.prompt-shot-content')) removedEditors++;
      }
    });
    startup.observe(host, {childList:true, subtree:true});
    controller = widget.default(host, props(latest));
    const activeEditor = host.querySelector('.prompt-shot-content');
    await frames();
    startup.disconnect();
    const firstMount = {...globalThis.__pageProbe};
    globalThis.__pageProbe = null;
    const lazy = imageRows === 50;
    const firstVisitDeferred = !baseline || lazy;
    if (firstMount.render !== (firstVisitDeferred ? 1 : 5) || publications !== 0
        || (!baseline && (firstMount.normalize !== 1 || firstMount.tree_patch || firstMount.scroll_restore
          || removedEditors || !activeEditor?.isConnected
          || host.querySelectorAll('.prompt-shot-content').length !== 1
          || activeEditor.dataset.shotEditor !== shots[0].shot_uuid))) {
      throw Error(`Unexpected initial preparation: ${JSON.stringify({firstMount, removedEditors, publications})}`);
    }
    if (lazy && !baseline) {
      const list = host.querySelector('.image-card .source-scrollbox');
      const last = list.querySelector('.source-row.image[data-index="49"]');
      const extent = list.scrollHeight;
      if (getComputedStyle(last).contentVisibility !== 'auto') throw Error('Dense offscreen image controls are not deferred');
      const rows = [...list.querySelectorAll('.source-row.image[data-index]')];
      for (const row of rows) row.style.contentVisibility = 'visible';
      if (list.scrollHeight !== extent) throw Error('Deferring compact rows changes the Image source scroll extent');
      for (const row of rows) row.style.removeProperty('content-visibility');
      await frames();
    }
    globalThis.__pageProbe = newProbe();
    const firstVisitStart = performance.now();
    const stringifyFirstVisit = JSON.stringify;
    let firstVisitFullSnapshotsBeforePublish = 0;
    let firstVisitSyncMs;
    JSON.stringify = function(value, ...args) {
      if (publications === 0 && value?.multi_shot_enabled && value?.shot_documents) firstVisitFullSnapshotsBeforePublish++;
      return stringifyFirstVisit.call(JSON, value, ...args);
    };
    try {
      host.querySelector(`[data-prompt-shot="${shots[1].shot_uuid}"]`).click();
      firstVisitSyncMs = performance.now() - firstVisitStart;
      await frames(); await frames();
    } finally { JSON.stringify = stringifyFirstVisit; }
    const firstVisit = {...globalThis.__pageProbe};
    globalThis.__pageProbe = null;
    const firstVisitedEditor = host.querySelector('.center');
    if (firstVisit.render !== (firstVisitDeferred ? 1 : 0) || !firstVisitedEditor
      || host.querySelector(`[data-text-key="${key}"]`).value !== expected.get(shots[1].shot_uuid)) {
      throw Error(`Unexpected first Shot visit: ${JSON.stringify(firstVisit)}`);
    }
    if (!baseline && firstVisitFullSnapshotsBeforePublish !== 1) {
      throw Error(`A first visit serialized ${firstVisitFullSnapshotsBeforePublish} complete archives before its single publication`);
    }
    const references = new Map();
    for (let index = 0; index < 5; index++) {
      await select(index);
      references.set(shots[index].shot_uuid, {center: host.querySelector('.center'), text: host.querySelector(`[data-text-key="${key}"]`), row: host.querySelector('.source-row.image')});
    }
    if (references.get(shots[1].shot_uuid).center !== firstVisitedEditor) throw Error('First visited editor was not retained');
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (...args) { if (globalThis.__pageProbe) globalThis.__pageProbe.listeners++; return add.apply(this, args); };
    globalThis.__pageProbe = newProbe();
    globalThis.__pageStacks = [];
    const layoutReads = {scrollTop: 0, textareaHeight: 0};
    let inClick = false;
    let fullSnapshotsDuringClick = 0;
    const stringify = JSON.stringify;
    JSON.stringify = function(value, ...args) {
      if (inClick && value?.multi_shot_enabled && value?.shot_documents) fullSnapshotsDuringClick++;
      return stringify.call(JSON, value, ...args);
    };
    const installLayoutProbe = (prototype, property, counter, selector) => {
      const original = Object.getOwnPropertyDescriptor(prototype, property);
      Object.defineProperty(prototype, property, {...original, get() {
        if (inClick && this.matches(selector)) layoutReads[counter]++;
        return original.get.call(this);
      }});
      return () => Object.defineProperty(prototype, property, original);
    };
    const stopLayoutProbes = [
      installLayoutProbe(Element.prototype, 'scrollTop', 'scrollTop', '.source-scrollbox,.center'),
      installLayoutProbe(HTMLElement.prototype, 'offsetHeight', 'textareaHeight', '.source-note-input[data-textarea-key]'),
    ];
    const activate = (shot, pointer = true) => {
      const tab = host.querySelector(`[data-prompt-shot="${shot.shot_uuid}"]`);
      if (!pointer || baseline) tab.click();
      else tab.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, detail: 1}));
    };
    const timedClick = shot => {
      const started = performance.now();
      inClick = true;
      try { activate(shot); }
      finally { inClick = false; }
      return performance.now() - started;
    };
    const durations = [];
    const checkPreparedPage = shot => {
      const originalView = references.get(shot.shot_uuid);
      if (host.querySelector('.center') !== originalView.center || host.querySelector(`[data-text-key="${key}"]`) !== originalView.text || host.querySelector('.source-row.image') !== originalView.row) throw Error('A prepared view/control was recreated during navigation');
      if (originalView.text.value !== expected.get(shot.shot_uuid)) throw Error('Cross-shot literal text changed');
      const groupIds = [...host.querySelectorAll('[data-group-id]')].map(group => group.dataset.groupId);
      if (host.querySelectorAll('.center').length !== 1
        || JSON.stringify(groupIds) !== JSON.stringify(['imageSources', 'videoSources', 'soundSources', 'imageText', 'videoText'])) {
        throw Error(`Visible editor structure changed or duplicated: ${JSON.stringify(groupIds)}`);
      }
    };
    const countPageChanges = records => records.flatMap(record => [...record.addedNodes])
      .filter(node => node.matches?.('.prompt-shot-content')).length;
    let burstActivations = 0;
    const burstObserver = new MutationObserver(records => { burstActivations += countPageChanges(records); });
    burstObserver.observe(host, { childList: true, subtree: true });
    const beforeBurstPublications = publications;
    const otherShotControls = document.createElement('div');
    otherShotControls.innerHTML = '<button data-picker-shot-activate></button><button class="hs-shot-head" data-shot></button>'
      + '<button class="agent-shot-tab" data-agent-shot></button><button data-finish-shot></button>';
    document.body.append(otherShotControls);
    const otherTabs = [...otherShotControls.children];
    let burstDestination;
    for (let index = 0; index < 40; index++) {
      burstDestination = shots[(index * 3 + 1) % 5];
      durations.push(timedClick(burstDestination));
      if (baseline) checkPreparedPage(burstDestination);
      else otherTabs[index % otherTabs.length].click();
    }
    otherShotControls.remove();
    if (!baseline) checkPreparedPage(shots[4]);
    await frames(); await frames();
    burstActivations += countPageChanges(burstObserver.takeRecords());
    checkPreparedPage(burstDestination);
    const burstPublications = publications - beforeBurstPublications;
    if (!baseline && (burstActivations !== 1 || burstPublications !== 1 || latest.shot.shot_uuid !== burstDestination.shot_uuid)) {
      throw Error(`Burst activated ${burstActivations} editors and published ${burstPublications} times`);
    }
    burstObserver.disconnect();
    if (!baseline) {
      const stable = publications;
      const returnedEditor = host.querySelector('.prompt-shot-content');
      timedClick(shots[0]);
      timedClick(burstDestination);
      await frames(); await frames();
      if (host.querySelector('.prompt-shot-content') !== returnedEditor || publications !== stable) {
        throw Error('A→B→A replaced or published the current editor');
      }
    }
    const acknowledgedDurations = [], switchFrames = [];
    for (const index of [4, 3, 2, 1, 0, 1, 2, 3, 4, 0]) {
      acknowledgedDurations.push(timedClick(shots[index]));
      await new Promise(resolve => requestAnimationFrame(start => requestAnimationFrame(() => {
        switchFrames.push(performance.now() - start);
        resolve();
      })));
      await frames();
      checkPreparedPage(shots[index]);
    }
    stopLayoutProbes.forEach(stop => stop());
    JSON.stringify = stringify;
    if (!baseline && fullSnapshotsDuringClick) {
      throw Error(`Cached navigation serialized all Shot documents ${fullSnapshotsDuringClick} times inside clicks`);
    }
    if (!baseline && Object.values(layoutReads).some(Boolean)) {
      throw Error(`Cached shot navigation measured live layout: ${JSON.stringify(layoutReads)}`);
    }
    const pure = {...globalThis.__pageProbe};
    if (Object.entries(pure).some(([key, count]) => count && (!baseline || key !== 'scroll_restore'))) throw Error(`Pure navigation performed expensive work: ${JSON.stringify(pure)} ${JSON.stringify(globalThis.__pageStacks)}`);
    globalThis.__pageProbe = null;
    EventTarget.prototype.addEventListener = add;
    if (lazy && !baseline) {
      const shell = document.querySelector('#shell');
      const listFor = index => references.get(shots[index].shot_uuid).center.querySelector('.image-card .source-scrollbox');
      const staged = list => list.querySelector('[data-hmb-offscreen]');
      const open = async (index, pointer = true) => {
        activate(shots[index], pointer);
        await new Promise(resolve => requestAnimationFrame(resolve));
        checkPreparedPage(shots[index]);
        const list = listFor(index);
        const bounds = list.getBoundingClientRect();
        const visible = [...list.querySelectorAll('.source-row.image[data-index]')].filter(row => {
          const rect = row.getBoundingClientRect();
          return rect.top < bounds.bottom && rect.bottom > bounds.top;
        });
        if (!visible.length || visible.some(row => getComputedStyle(row).contentVisibility === 'hidden')) {
          throw Error('A visible image control was hidden in the first frame');
        }
        return list;
      };
      const extent = listFor(0).scrollHeight;
      const first = await open(1);
      const rowHeights = list => [...list.querySelectorAll('.source-row.image[data-index]')].map(row => row.offsetHeight);
      const stagedHeights = rowHeights(first);
      if (new Set(stagedHeights).size !== 2) throw Error('Expected both compact and three-binding rows');
      if (!staged(first) || first.scrollHeight !== extent) throw Error('Dense image staging changed the list extent or did not run');
      document.body.dispatchEvent(new KeyboardEvent('keydown', {key: 'Tab', bubbles: true}));
      if (staged(first)) throw Error('Tab could skip deferred image fields');
      if (rowHeights(first).some((height, i) => height !== stagedHeights[i])) {
        throw Error('Revealing mixed binding counts moved the image controls');
      }
      const keyboard = await open(2, false);
      if (staged(keyboard)) throw Error('Keyboard or assistive activation hid image controls');
      const ime = await open(3);
      const field = references.get(shots[3].shot_uuid).text;
      if (!staged(ime)) throw Error('Missing IME staging fixture');
      field.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true}));
      if (staged(ime) || !host.__hmbPromptLibraryCompositionActive) throw Error('IME began with deferred rows');
      field.dispatchEvent(new CompositionEvent('compositionend', {bubbles:true}));
      widget.hmbFlushPromptInteractionCommit(host);
      await frames(); await frames();
      const row = references.get(shots[1].shot_uuid).row;
      row.classList.add('image-expanded-left-fields');
      if (staged(await open(1))) throw Error('A variable-height list was staged');
      row.classList.remove('image-expanded-left-fields');
      const prior = await open(0);
      if (!staged(prior)) throw Error('Retained editor did not stage its compact rows');
      const current = await open(2);
      if (staged(prior) || !staged(current)) throw Error('A deferred row job crossed into a different shot');
      current.scrollTop = current.scrollHeight;
      current.dispatchEvent(new Event('scroll'));
      if (staged(current)) throw Error('Scrolling did not release deferred controls');
      shell.style.width = '900px';
      await frames(); await frames();
      current.scrollTop = current.scrollHeight;
      current.dispatchEvent(new Event('scroll'));
      if (current.scrollTop <= extent) throw Error('Narrow layout should scroll beyond the wide list');
      const narrow = await open(3);
      if (staged(narrow) && getComputedStyle(staged(narrow)).contentVisibility === 'hidden') {
        throw Error('Narrow image rows cannot use the compact height');
      }
      shell.style.width = '1800px';
      await frames(); await frames();
      const wide = await open(2);
      if (wide.scrollHeight !== extent || wide.scrollTop !== extent - wide.clientHeight) {
        throw Error('Reopening from narrow to wide did not clamp to the new bottom');
      }
      const idle = await open(0);
      const deadline = performance.now() + 2000;
      while (staged(idle) && performance.now() < deadline) await frames();
      if (staged(idle) || host.__hmbPromptRevealImageRows) throw Error('Deferred image controls were not released');
    }
    // Edit and immediately leave each page before the typing debounce fires.
    // Detached old controls must not publish into a different UUID.
    for (let index = 0; index < 5; index++) {
      await select(index);
      const text = host.querySelector(`[data-text-key="${key}"]`);
      const value = `Edited ${index + 1}: 한글 0 OFF {literal}`;
      expected.set(shots[index].shot_uuid, value);
      text.value = value;
      text.dispatchEvent(new Event('input', {bubbles: true}));
      await select((index + 1) % 5);
      text.value = 'FORBIDDEN STALE DETACHED VALUE';
      text.dispatchEvent(new Event('input', {bubbles: true}));
      text.dispatchEvent(new FocusEvent('blur'));
    }
    for (let index = 0; index < 5; index++) {
      await select(index);
      if (host.querySelector(`[data-text-key="${key}"]`).value !== expected.get(shots[index].shot_uuid)) throw Error('Dirty text was lost or copied to another shot');
    }
    // A received newer document replaces only that page, keeping other pages.
    await select(0);
    const next = structuredClone(latest);
    const targetKey = `${channel}/${shots[3].shot_uuid}`;
    const changed = JSON.parse(next.shot_documents[targetKey]);
    changed.text[key] = 'Authoritative source refresh for shot 4';
    expected.set(shots[3].shot_uuid, changed.text[key]);
    next.shot_documents[targetKey] = JSON.stringify(changed);
    next.source_sync_revision++;
    if (!baseline) next.ui_edit_revision++;
    next.image_asset.shot_catalog_routing.generation++;
    next.image_asset.shot_catalog_routing.metadata_sha256 = 'b'.repeat(64);
    const unchangedEditor = host.querySelector('.center');
    if (!baseline) globalThis.__pageProbe = newProbe();
    latest = next;
    controller.update(props(next));
    await frames(); await frames();
    if (!baseline) {
      const {render, tree_patch} = globalThis.__pageProbe;
      globalThis.__pageProbe = null;
      if (render || tree_patch || host.querySelector('.center') !== unchangedEditor) {
        throw Error('Updating only an inactive Shot rebuilt the visible editor');
      }
    }
    await select(3);
    if (host.querySelector(`[data-text-key="${key}"]`).value !== expected.get(shots[3].shot_uuid)) throw Error('Changed inactive page reused stale controls');
    const saved = structuredClone(latest);
    controller.cleanup();
    controller = widget.default(host, props(saved));
    await frames();
    for (let index = 4; index >= 0; index--) {
      await select(index);
      if (host.querySelector(`[data-text-key="${key}"]`).value !== expected.get(shots[index].shot_uuid)) throw Error('Save/reopen lost a shot document');
      if (latest.images[0].owner !== `Target ${index + 1} {literal}`) throw Error('Save/reopen lost per-shot Target binding');
    }
    // A removed slot is not an excuse to reuse its page for a different UUID.
    const removed = structuredClone(latest);
    removed.image_asset.shot_catalog = removed.image_asset.shot_catalog.filter(shot => shot.shot_uuid !== shots[2].shot_uuid);
    removed.source_sync_revision++;
    removed.image_asset.shot_catalog_routing.generation++;
    removed.image_asset.shot_catalog_routing.metadata_sha256 = 'c'.repeat(64);
    latest = removed;
    if (!baseline) host.querySelector(`[data-prompt-shot="${shots[2].shot_uuid}"]`).click();
    controller.update(props(removed)); await frames(); await frames();
    if (host.querySelector(`[data-prompt-shot="${shots[2].shot_uuid}"]`)) throw Error('Deleted catalog slot remained visible');
    if (!baseline && latest.shot.shot_uuid === shots[2].shot_uuid) throw Error('A queued removed Shot was published');
    const replacement = {...shots[2], shot_uuid: '33333333-3333-4333-8333-000000000003', name: 'New UUID at number 3'};
    const replaced = structuredClone(latest);
    replaced.image_asset.shot_catalog = [...replaced.image_asset.shot_catalog, replacement].sort((a, b) => a.number - b.number);
    replaced.source_sync_revision++;
    replaced.image_asset.shot_catalog_routing.generation++;
    replaced.image_asset.shot_catalog_routing.metadata_sha256 = 'd'.repeat(64);
    latest = replaced;
    controller.update(props(replaced)); await frames(); await frames();
    host.querySelector(`[data-prompt-shot="${replacement.shot_uuid}"]`).click(); await frames(); await frames();
    if (host.querySelector(`[data-text-key="${key}"]`).value === expected.get(shots[2].shot_uuid)
      || latest.images[0].owner === 'Target 3 {literal}') throw Error('New UUID inherited a removed shot page');
    // Returning the exact old UUID restores its archived document, not the
    // replacement. Source generation must be newer than the temporary catalog.
    const restored = structuredClone(saved);
    restored.source_sync_revision = latest.source_sync_revision + 1;
    restored.ui_edit_revision = latest.ui_edit_revision + 1;
    restored.image_asset.shot_catalog_routing.generation = latest.image_asset.shot_catalog_routing.generation + 1;
    restored.image_asset.shot_catalog_routing.metadata_sha256 = 'e'.repeat(64);
    latest = restored;
    controller.update(props(restored)); await frames(); await frames();
    await select(2);
    if (host.querySelector(`[data-text-key="${key}"]`).value !== expected.get(shots[2].shot_uuid)) throw Error('Exact UUID restoration lost its document');
    // Prepared-page interaction regression: nonzero per-shot scroll and restored
    // focus/caret survive switches, including a rapid unacknowledged burst.
    const expectedScroll = new Map(), expectedBodyScroll = new Map();
    for (let index=0;index<5;index++) {
      await select(index);
      const center=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox');
      for(const [key,value] of [['height','120px'],['min-height','120px'],['max-height','120px'],['overflow-y','auto'],['flex','0 0 120px']])center.style.setProperty(key,value,'important');
      await frames();
      center.scrollTop=index===2 ? 0 : 200+index*170;
      center.dispatchEvent(new Event('scroll'));
      expectedScroll.set(shots[index].shot_uuid,center.scrollTop);
      const body=host.querySelector('.center');
      body.scrollTop=index===2 ? 0 : 50+index*35;
      body.dispatchEvent(new Event('scroll'));
      expectedBodyScroll.set(shots[index].shot_uuid,body.scrollTop);
      if(index!==2 && !body.scrollTop)throw Error('Manager scroll fixture did not overflow');
      if(index!==2 && center.scrollTop<=0)throw Error('Scroll fixture did not overflow '+JSON.stringify({height:center.clientHeight,scroll:center.scrollHeight,overflow:getComputedStyle(center).overflowY,html:center.outerHTML.slice(0,300)}));
    }
    // A Run outside Prompt flushes its pending shot change before the first
    // paint. The saved scroll belongs to the incoming shot even if its editor
    // has just been reattached and Chromium still reports zero.
    host.querySelector(`[data-prompt-shot="${shots[1].shot_uuid}"]`).click();
    document.body.dispatchEvent(new MouseEvent('click', {bubbles:true}));
    if (latest.shot.shot_uuid !== shots[1].shot_uuid) throw Error('External Run did not flush the requested Shot synchronously');
    await frames(); await frames();
    const afterFlush=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
    if(Math.abs(afterFlush-expectedScroll.get(shots[1].shot_uuid))>1)throw Error(`Early commit lost shot scroll: ${afterFlush} expected ${expectedScroll.get(shots[1].shot_uuid)}`);
    for(const index of [4,2,0,3,1,4,0]) {
      activate(shots[index]);
      await new Promise(resolve => requestAnimationFrame(resolve));
      const incoming=host.querySelector(`[data-shot-editor="${shots[index].shot_uuid}"] .group-card[data-group-id="imageSources"] .source-scrollbox`);
      if(!incoming || Math.abs(incoming.scrollTop-expectedScroll.get(shots[index].shot_uuid))>1)
        throw Error(`Shot ${index+1} opened at ${incoming?.scrollTop} before restoring ${expectedScroll.get(shots[index].shot_uuid)}`);
      if(Math.abs(incoming.closest('.center').scrollTop-expectedBodyScroll.get(shots[index].shot_uuid))>1)
        throw Error(`Shot ${index+1} flashed the wrong manager scroll position`);
      await frames(); await frames();
      const actual=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
      if(Math.abs(actual-expectedScroll.get(shots[index].shot_uuid))>1)throw Error(`Nonzero shot scroll lost ${index}: ${actual} expected ${expectedScroll.get(shots[index].shot_uuid)}`);
    }
    for(let index=0;index<40;index++)host.querySelector(`[data-prompt-shot="${shots[(index*3+1)%5].shot_uuid}"]`).click();
    await frames();await frames();
    const afterBurst=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
    if(Math.abs(afterBurst-expectedScroll.get(latest.shot.shot_uuid))>1)throw Error('Rapid switch lost selected shot scroll');
    const beforeLateAck=structuredClone(latest);
    for(const index of [2,4,2,0,2,1])host.querySelector(`[data-prompt-shot="${shots[index].shot_uuid}"]`).click();
    controller.update(props(beforeLateAck));
    await frames();await frames();
    if(latest.shot.shot_uuid!==shots[1].shot_uuid || host.querySelector(`[data-prompt-shot="${shots[1].shot_uuid}"]`).getAttribute('aria-selected')!=='true')throw Error('Stale ACK changed the selected page');
    const afterLateAck=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
    if(Math.abs(afterLateAck-expectedScroll.get(shots[1].shot_uuid))>1)throw Error('Stale ACK or deferred callback changed the new page scroll');
    const selectWithPointer = async (index) => {
      const button=host.querySelector(`[data-prompt-shot="${shots[index].shot_uuid}"]`);
      button.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0}));activate(shots[index]);await frames();await frames();
    };
    for(let index=0;index<5;index++) {
      await selectWithPointer(index);
      const field=host.querySelector(`[data-text-key="${key}"]`);
      field.focus({preventScroll:true});field.setSelectionRange(index+1,index+3);
      await selectWithPointer((index+1)%5);
    }
    for(const index of [4,2,0,3,1]) {
      await selectWithPointer(index);
      const field=host.querySelector(`[data-text-key="${key}"]`);
      if(document.activeElement!==field || field.selectionStart!==index+1 || field.selectionEnd!==index+3)throw Error('Per-shot focus or caret lost '+index);
      if(host.querySelector('[data-hmb-offscreen]'))throw Error('A restored text editor still had deferred image controls');
      if(field.value!==expected.get(shots[index].shot_uuid))throw Error('Focus restore changed authored text');
    }
    const externalControl = document.createElement('input');
    externalControl.style.cssText = 'position:fixed;top:5px;left:5px;z-index:101';
    document.body.append(externalControl);
    try {
      for (const [index, afterFirstRestore] of [[4, false], [1, true]]) {
        const tab = host.querySelector(`[data-prompt-shot="${shots[index].shot_uuid}"]`);
        tab.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, button:0}));
        tab.focus({preventScroll:true});
        tab.click();
        document.body.dispatchEvent(new MouseEvent('click', {bubbles:true}));
        if (!host.querySelector(`[data-shot-editor="${shots[index].shot_uuid}"]`)) {
          throw Error('The external action did not flush the requested prepared Shot');
        }
        if (afterFirstRestore) {
          await new Promise(resolve => requestAnimationFrame(resolve));
          if (document.activeElement !== host.querySelector(`[data-text-key="${key}"]`)) {
            throw Error('The first deferred frame did not restore the requested Shot field');
          }
        }
        externalControl.focus({preventScroll:true});
        await frames(); await frames();
        if (document.activeElement !== externalControl) {
          throw Error('Deferred Prompt restore overrode the latest external focus');
        }
      }
    } finally {
      externalControl.remove();
    }
    const finalSaved=JSON.parse(JSON.stringify(latest));
    controller.cleanup();
    controller=widget.default(host,props(finalSaved));await frames();await frames();
    for(let index=0;index<5;index++){
      await select(index);
      if(host.querySelector(`[data-text-key="${key}"]`).value!==expected.get(shots[index].shot_uuid))throw Error('Reconstruction after mixed scroll lost authored text');
      if(latest.images[0].owner!==`Target ${index+1} {literal}`)throw Error('Reconstruction after mixed scroll lost binding');
      const box=host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox');
      for(const [key,value] of [['height','120px'],['min-height','120px'],['max-height','120px'],['overflow-y','auto'],['flex','0 0 120px']])box.style.setProperty(key,value,'important');
      await frames();box.scrollTop=index%2 ? 0 : 90+index*70;box.dispatchEvent(new Event('scroll'));expectedScroll.set(shots[index].shot_uuid,box.scrollTop);
    }
    for(const index of [3,4,1,0,2]){
      await select(index);
      if(Math.abs(host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop-expectedScroll.get(shots[index].shot_uuid))>1)throw Error('Reconstructed zero/nonzero page scroll leaked');
    }
    const active = () => host.querySelector('[data-prompt-shot][aria-selected="true"]')?.dataset.promptShot;
    if (!baseline) {
      const tab = host.querySelector(`[data-prompt-shot="${shots[4].shot_uuid}"]`);
      const prior = active();
      const beforeLock = publications;
      const status = (revision, locks, completed = []) => ({
        ...props(latest), value: JSON.stringify({ schema: 'hmb-prompt-shot-status',
          status: { shot_status_revision: revision, shot_edit_locks: locks, completed_prompt_shots: completed },
          document: latest }),
      });
      tab.click();
      controller.update(status(2, [{ channel_uuid: channel, shot_uuid: shots[4].shot_uuid }]));
      await frames(); await frames();
      if (active() !== prior || publications !== beforeLock) throw Error('A queued Shot passed a newly received lock');
      tab.click();
      await frames(); await frames();
      if (active() !== shots[4].shot_uuid || !host.querySelector(`[data-text-key="${key}"]`).inert) {
        throw Error('An explicitly selected locked Shot lost its read-only editor');
      }
      const currentEditor=host.querySelector('.prompt-shot-content');
      const lockedField=currentEditor.querySelector(`[data-text-key="${key}"]`);
      const activeLock={channel_uuid:channel,shot_uuid:shots[4].shot_uuid};
      const otherLock={channel_uuid:channel,shot_uuid:shots[0].shot_uuid};
      const otherTab=host.querySelector(`[data-prompt-shot="${otherLock.shot_uuid}"]`);
      const otherCheck=channel+'/'+otherLock.shot_uuid;
      const nativeQuery=currentEditor.querySelectorAll;
      let controlScans=0;
      currentEditor.querySelectorAll=function(selector){
        if(selector.startsWith('input,select,textarea,button,[contenteditable=true]')||selector==='[data-hmb-shot-inert]')controlScans++;
        return nativeQuery.call(this,selector);
      };
      const beforeStatus=publications;
      try {
        controller.update(status(3,[activeLock,otherLock],[otherCheck]));
        if (!otherTab.hasAttribute('data-render-locked') || !otherTab.hasAttribute('data-stage-completed')) throw Error('Another Shot did not receive its lock and completion.');
        controller.update(status(4,[activeLock,otherLock]));
        controller.update(status(3,[]));
        if (controlScans || otherTab.hasAttribute('data-stage-completed') || !lockedField.inert) throw Error('An unrelated or older receipt touched the locked visible editor.');
        const foreignLock={...activeLock,channel_uuid:'33333333-3333-4333-8333-333333333333'};
        controller.update(status(5,[foreignLock,otherLock]));
        if(controlScans!==1 || lockedField.inert)throw Error('Same shot ID in another channel prevented a real unlock.');
        controller.update(status(6,[activeLock]));
        if(controlScans!==2 || !lockedField.inert || otherTab.hasAttribute('data-render-locked'))throw Error('Missing real relock or other Shot release.');
        if(publications!==beforeStatus || !currentEditor.isConnected)throw Error('A status receipt republished or replaced the current editor.');
      } finally {delete currentEditor.querySelectorAll;}
      controller.update(status(10, []));
      const visibleEditor = host.querySelector('.prompt-shot-content');
      const replayField = host.querySelector(`[data-text-key="${key}"]`);
      replayField.focus({preventScroll:true});
      replayField.setSelectionRange(1, 3);
      const stale = props(saved);
      globalThis.__replayProbe = {status:0, disabled:0};
      for (let count = 0; count < 8; count++) {
        controller.update(status(11 + count, []));
        controller.update(stale);
      }
      const replay = globalThis.__replayProbe;
      globalThis.__replayProbe = null;
      if (replay.status || replay.disabled) throw Error(`Unchanged replays touched editor controls: ${JSON.stringify(replay)}`);
      // The replayed higher status watermark must still supersede an older lock.
      controller.update(status(10, [{ channel_uuid: channel, shot_uuid: shots[4].shot_uuid }]));
      if (host.querySelector('.prompt-shot-content') !== visibleEditor || replayField.inert
        || active() !== shots[4].shot_uuid || document.activeElement !== replayField || replayField.selectionStart !== 1
        || replayField.selectionEnd !== 3 || replayField.value !== expected.get(shots[4].shot_uuid)) {
        throw Error('Status or stale old-shot replay changed current lock, UUID, text or caret');
      }
      host.querySelector(`[data-prompt-expand-text="${key}"]`).click();
      const expanded = document.querySelector(`[data-prompt-expanded-editor="${key}"]`);
      const floatingField = expanded?.querySelector('textarea');
      if (!floatingField || floatingField.readOnly) throw Error('Missing editable expanded Prompt');
      const title = expanded.getAttribute('aria-label');
      const renamed = structuredClone(latest);
      renamed.shot.name = 'Renamed active Shot';
      renamed.image_asset.shot_catalog.find(shot => shot.shot_uuid === renamed.shot.shot_uuid).name = renamed.shot.name;
      renamed.image_asset.shot_catalog_routing.generation++;
      renamed.image_asset.shot_catalog_routing.metadata_sha256 = 'f'.repeat(64);
      renamed.source_sync_revision++;
      latest = renamed;
      controller.update(props(renamed));
      await frames(); await frames();
      if (!tab.textContent.includes(renamed.shot.name) || !expanded.isConnected || expanded.getAttribute('aria-label') !== title
        || floatingField.value !== expected.get(shots[4].shot_uuid) || floatingField.readOnly) {
        throw Error('Same-UUID authoritative rename desynchronized the floating Prompt title, document or permissions');
      }
      controller.update({...stale, disabled:true});
      if (!floatingField.readOnly) throw Error('A host-disabled stale echo did not protect the open floating Prompt');
      controller.update({...stale, disabled:false});
      if (floatingField.readOnly) throw Error('Restoring host editing did not unlock the open floating Prompt');
      expanded.querySelector('[data-prompt-expanded-close]').click();
      await select(1);
      const previous = host.querySelector(`[data-text-key="${key}"]`);
      host.querySelector(`[data-prompt-shot="${shots[4].shot_uuid}"]`).click();
      const edited = previous.value + ' immediately before paint';
      previous.value = edited;
      previous.dispatchEvent(new Event('input', {bubbles: true}));
      document.body.dispatchEvent(new MouseEvent('click', {bubbles: true}));
      await frames(); await frames();
      if (active() !== shots[1].shot_uuid || latest.text[key] !== edited) {
        throw Error('Input sent to the still-visible editor lost its Shot before the queued navigation');
      }
      expected.set(shots[1].shot_uuid, edited);
    }
    const waitFor = async predicate => {
      const deadline = performance.now() + 3000;
      while (!predicate()) {
        if (performance.now() > deadline) throw Error('Timed out awaiting test publication');
        await new Promise(resolve => setTimeout(resolve, 10));
      }
    };
    let failOlder;
    transportOverride = () => {
      transportOverride = null;
      return new Promise((_resolve, reject) => { failOlder = reject; });
    };
    await select(3);
    await waitFor(() => Boolean(failOlder));
    await select(4);
    failOlder(new Error('Superseded transport'));
    await frames(); await frames();
    if (active() !== shots[4].shot_uuid || latest.shot.shot_uuid !== shots[4].shot_uuid) throw Error('Old failure rolled back the newer selection');
    if (host.__hmbPromptLibraryTransportRetryTimer != null) throw Error('Superseded failure scheduled a retry');

    // Constrain both the current and rebuilt editors so this scroll remains
    // physically possible in the four-row variant after rollback remounts it.
    const rollbackViewport = document.createElement('style');
    rollbackViewport.textContent = '#host .group-card[data-group-id="imageSources"] .source-scrollbox {height:120px!important;min-height:120px!important;max-height:120px!important;overflow-y:auto!important;flex:0 0 120px!important}';
    document.head.append(rollbackViewport);
    await frames();
    const goodScroll = host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
    if (goodScroll <= 0) throw Error('Rollback fixture did not retain a nonzero scroll');
    const goodField = host.querySelector(`[data-text-key="${key}"]`);
    goodField.focus({preventScroll: true});
    goodField.setSelectionRange(2, 7);
    const failed = [];
    transportOverride = next => { failed.push(next); return Promise.reject(new Error('Retained test transport failed')); };
    host.querySelector(`[data-prompt-shot="${shots[0].shot_uuid}"]`).dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, button: 0}));
    for (const index of [0, 1, 3, 2]) host.querySelector(`[data-prompt-shot="${shots[index].shot_uuid}"]`).click();
    await waitFor(() => failed.length >= 2 && active() === shots[4].shot_uuid);
    if (failed.length !== 2 || failed[0] !== failed[1] || JSON.parse(failed[0]).shot.shot_uuid !== shots[2].shot_uuid) throw Error('Burst rollback lost exact ownership');
    await frames(); await frames();
    const rolledBackScroll = host.querySelector('.group-card[data-group-id="imageSources"] .source-scrollbox').scrollTop;
    if (Math.abs(rolledBackScroll - goodScroll) > 1) throw Error(`Rollback lost exact scroll ${rolledBackScroll},${goodScroll}`);
    const rolledBackField = host.querySelector(`[data-text-key="${key}"]`);
    if (rolledBackField.value !== expected.get(shots[4].shot_uuid)) throw Error('Rollback lost exact authored field');
    if (document.activeElement !== rolledBackField || rolledBackField.selectionStart !== 2 || rolledBackField.selectionEnd !== 7) throw Error('Rollback lost exact focus or caret');
    rollbackViewport.remove();
    transportOverride = null;
    await select(1);
    if (active() !== shots[1].shot_uuid || latest.text[key] !== expected.get(shots[1].shot_uuid)) throw Error('Recovery publication lost the selected page');
    for (const shot of shots) {
      const doc = JSON.parse(latest.shot_documents[`${channel}/${shot.shot_uuid}`]);
      if (doc.text[key] !== expected.get(shot.shot_uuid) || doc.images[0].owner !== `Target ${shot.number} {literal}`) {
        throw Error(`Recovery publication changed archived fields for ${shot.shot_uuid}`);
      }
    }
    let suspendedNavigationMs;
    if (!baseline) {
      const retainedShot = active();
      const rebased = structuredClone(latest);
      rebased.source_sync_revision++;
      rebased.image_asset.shot_catalog_routing.publisher_instance_uuid = '44444444-4444-4444-8444-444444444444';
      rebased.image_asset.shot_catalog_routing.generation = 1;
      host.querySelector(`[data-prompt-shot="${shots[3].shot_uuid}"]`).click();
      latest = rebased;
      controller.update(props(rebased));
      await frames(); await frames();
      if (active() !== retainedShot || latest.shot.shot_uuid !== retainedShot) {
        throw Error('Pending Shot crossed into a replacement catalog publisher');
      }
      const raf = window.requestAnimationFrame;
      const beforeSuspension = publications;
      const startSuspended = performance.now();
      window.requestAnimationFrame = () => 0;
      try {
        host.querySelector(`[data-prompt-shot="${shots[3].shot_uuid}"]`).click();
        await waitFor(() => active() === shots[3].shot_uuid && latest.shot.shot_uuid === shots[3].shot_uuid);
        suspendedNavigationMs = performance.now() - startSuspended;
        if (publications !== beforeSuspension + 1) throw Error('Suspended navigation must publish exactly once');
      } finally {
        window.requestAnimationFrame = raf;
      }
    }
    const max = Math.max(...durations);
    host.querySelector(`[data-prompt-shot="${shots[2].shot_uuid}"]`).click();
    controller.cleanup();
    const cleanupPublications=publications;
    await frames();await frames();
    if (!baseline) await new Promise(resolve => setTimeout(resolve, 150));
    if(publications!==cleanupPublications)throw Error('Cleanup allowed a deferred navigation publication');
    if (host.children.length || host.__hmbPromptLibraryApplyProps || host.__hmbPromptLibraryLifecycle || host.__hmbPromptRevealImageRows) throw Error('Cleanup left a cached page or lifecycle behind');
    let nativeMeasurement = false;
    if (!baseline) {
      const shell = document.createElement('div');
      shell.className = 'react-flow__node';
      shell.style.cssText = 'position:relative;width:1220px;height:1300px';
      shell.innerHTML = '<div class="native-stack"><div class="absolute left-0 right-0 pointer-events-none" style="visibility:hidden"><div style="min-height:40px"><div><div><div data-parameter-name="HMB_UI_STATE"><div class="widget-container"></div></div></div></div></div></div></div>';
      document.body.appendChild(shell);
      const stack = shell.firstElementChild;
      const layer = stack.firstElementChild;
      const row = layer.firstElementChild;
      const hidden = row.querySelector('.widget-container');
      const stackStyle = stack.getAttribute('style');
      const observedHeight = () => new Promise(resolve => {
        const observer = new ResizeObserver(([entry]) => {
          observer.disconnect();
          resolve(entry.contentRect.height);
        });
        observer.observe(row);
      });
      const measurementProps = {
        value: JSON.stringify(latest), disabled: false,
        onChange() { throw Error('Hidden measurement published Prompt state'); },
      };
      const measurement = widget.default(hidden, measurementProps);
      if (widget.default(hidden, measurementProps) !== measurement) throw Error('Hidden measurement lost its controller');
      for (const height of [1300, 1540]) {
        shell.style.height = `${height}px`;
        await frames(); await frames();
        if (await observedHeight() !== widget.hmbPromptResponsiveAvailableHeight(row)) throw Error('Native measurement row height drifted');
        if (hidden.children.length !== 1 || hidden.querySelector('input, textarea, select, button')) throw Error('Hidden measurement mounted the full Prompt');
        if (stack.getAttribute('style') !== stackStyle || shell.offsetHeight !== height) throw Error('Hidden measurement changed a shared host');
      }
      measurement.cleanup();
      measurement.cleanup();
      if (row.style.minHeight !== '40px' || row.style.height || hidden.children.length) throw Error('Hidden measurement left stale sizing or content');
      const visible = document.createElement('div');
      stack.appendChild(visible);
      const live = widget.default(visible, measurementProps);
      await frames();
      const dashboard = visible.querySelector('.hmb-dashboard');
      const viewport = dashboard.querySelector('.center');
      const viewportWidth = viewport.clientWidth;
      if (getComputedStyle(viewport).scrollbarWidth !== 'thin' || getComputedStyle(viewport).scrollbarGutter !== 'stable') {
        throw Error(`The Prompt outer scrollbar can still change the layout width (${getComputedStyle(viewport).scrollbarWidth}, ${getComputedStyle(viewport).scrollbarGutter})`);
      }
      for (const height of [1580, 1350, 1600, 1400]) {
        await new Promise((resolve, reject) => {
          const observer = new ResizeObserver(() => {
            observer.disconnect();
            const available = widget.hmbPromptResponsiveAvailableHeight(visible);
            if (viewport.clientWidth !== viewportWidth || visible.offsetHeight !== available || dashboard.offsetHeight !== available ||
                visible.querySelector('.hmb-dashboard') !== dashboard) {
              reject(Error('A native resize left the visible Prompt behind for a frame'));
              return;
            }
            resolve();
          });
          observer.observe(shell);
          shell.style.height = `${height}px`;
        });
      }
      live.cleanup();
      shell.remove();
      nativeMeasurement = true;
    }
    const sorted = [...durations].sort((a, b) => a - b);
    const median = (sorted[19] + sorted[20]) / 2;
    return {shots: 5, image_rows_per_shot: imageRows, suspendedNavigationMs, switch_frames_ms: switchFrames, initial_preparation: firstMount, first_other_visit: firstVisit, lazy_heavy: lazy, burst_selections: 40, burst_activations: burstActivations, burst_publications: burstPublications, acknowledged_selections: 10, pure_navigation_work: pure, first_visit_sync_ms: firstVisitSyncMs, first_visit_full_snapshots_before_publish: firstVisitFullSnapshotsBeforePublish, median_click_ms: median, max_click_ms: max, full_snapshots_during_click: fullSnapshotsDuringClick, transport_rollback_checks: 2, burst_clicks_ms: durations, frame_separated_clicks_ms: acknowledgedDurations, synchronous_layout_reads: layoutReads, per_shot_dirty_edit: 5, save_reopen_checks: 5, deleted_replaced_restored_uuid: true, publications, scroll_checks:18, immediate_run_scroll_checks:1, immediate_run_scroll_px:afterFlush, rapid_scroll_switches:46, focus_caret_checks:5, legacy_scroll_checks:6, stale_scroll_ack_checks:1, post_scroll_save_reopen_checks:5, deferred_cleanup_checks:1, native_measurement: nativeMeasurement, passed: true};
  }, {imageRows, baseline});
  receipt.structure = await page.evaluate(async () => {
    const widget = await import('/widget.js');
    const host = document.querySelector('#host');
    const value = widget.normalizeState({
      images: [{manual:true, present:true, label:'Image 1'}],
      videos: Array.from({length:10}, (_, index) => ({slot:index+1, manual:true, present:true, label:'Video '+(index+1)})),
    });
    const writes = [];
    const handle = widget.default(host, {value:JSON.stringify(value), disabled:false,
      onChange(next) { writes.push(JSON.parse(next)); }});
    const selector = '.source-note-input[data-textarea-key]';
    const notes = [...host.querySelectorAll(selector)].filter(note=>note.dataset.textareaKey.endsWith(':keep_out'));
    const height = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetHeight').get;
    let reads = 0, scans = 0;
    for (const note of notes) Object.defineProperty(note, 'offsetHeight', {
      configurable:true, get(){ reads++; return height.call(this); },
    });
    const query = host.querySelectorAll;
    host.querySelectorAll = function (name) {
      if (name === selector) scans++;
      return query.call(this, name);
    };
    try {
      host.querySelector('.add-image-source').click();
      const click = {notes:notes.length, reads, scans, images:host.querySelectorAll('.source-row[data-kind="image"]').length, writes:writes.length};
      // A resize after the synchronous paint belongs to the saved state.
      const note = host.querySelector('[data-textarea-key="video:1:keep_out"]');
      note.style.cssText = 'height:87px;min-height:87px;max-height:87px';
      const beforeFlush = scans;
      widget.hmbFlushPromptInteractionCommit(host);
      return {click, flush:{scans:scans-beforeFlush, writes:writes.length,
        images:writes[0]?.images.length, savedHeight:writes[0]?.ui.textarea_heights['video:1:keep_out']}};
    } finally {
      delete host.querySelectorAll;
      for (const note of notes) delete note.offsetHeight;
      handle.cleanup();
    }
  });
  if (!baseline) assert.deepEqual(receipt.structure.click, {notes:10, reads:10, scans:1, images:2, writes:0});
  assert.deepEqual(receipt.structure.flush, {scans:1, writes:1, images:2, savedHeight:87});
  assert.deepEqual(errors, []);
  assert.equal(receipt.external_requests, 0);
  receipt.passed = true;
} catch (error) {
  receipt.passed = false;
  receipt.failure = String(error.stack || error);
  throw error;
} finally {
  await browser.close();
  await new Promise(resolve => server.close(resolve));
  const reportDir = process.env.HMB_TEST_REPORT_DIR || fileURLToPath(new URL('../../reports/slot-switch-optimization-20261020/', import.meta.url));
  const output = process.env.HMB_PROMPT_TEST_OUTPUT || path.join(reportDir, `prompt-prepared-pages${imageRows === 50 ? '-50' : ''}.json`);
  fs.mkdirSync(path.dirname(output), {recursive: true});
  fs.writeFileSync(output, JSON.stringify(receipt, null, 2) + '\n');
  console.log(JSON.stringify(receipt));
}
