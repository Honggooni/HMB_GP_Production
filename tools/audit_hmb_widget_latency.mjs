// Opt in with HMB_WIDGET_LATENCY=1 and verify_hmb_local_independence.py --widgets-only.
// All input targets are local. The surrounding stock editor fixture blocks network I/O.
import assert from 'node:assert/strict';

export function withSampleImages(bindings) {
  const rows = structuredClone(bindings);
  const image = {id:'first', name:'fixture.png', url:'http://127.0.0.1/images/latency.png'};
  for (const row of rows) {
    const patch = {
      HMB_IMAGE_BASH_UI:{sources:[{id:'local',workspace_id:'local',label:'Fixture'}]},
      HMB_IMAGE_GENERATION_GALLERY:{images:[image]},
      HMB_IMAGE_LOADER_UI:{...image,state:'ready'},
    }[row.parameter];
    if (!patch) continue;
    const text = typeof row.value === 'string';
    const value = {...(text ? JSON.parse(row.value) : row.value), ...patch};
    row.value = text ? JSON.stringify(value) : value;
  }
  return rows;
}

// Simulate a synchronous local engine acknowledgement for controlled fields.
// Updates still flow through React and the stock loader. No service is contacted.
export function acknowledge(row, value) {
  if (['output_language','kling_audio_source'].includes(row.parameter)) return value;
  if (!['HMB_ANALYSIS_UI_STATE','HMB_IMAGE_BASH_UI'].includes(row.parameter)) return;
  const prior = typeof row.value==='string' ? JSON.parse(row.value) : row.value;
  let patch;
  const analysis = value?.__hmb_analysis_command;
  if (analysis?.action==='set_role') patch = {role:analysis.role,ack:analysis.id,revision:prior.revision+1};
  const bash = value?.hmb_image_bash_command;
  if (bash?.operation==='bind') patch = {bound_source:bash.source_node_name};
  if (!patch) return;
  const next = {...prior,...patch};
  return typeof row.value==='string' ? JSON.stringify(next) : next;
}

// A multi-shot prompt has five independently owned documents. Import the same
// browser module as the host to construct realistic normalized source mappings.
async function preparePrompt(page) {
  await page.evaluate(async dense=>{
    const widget = await import('/widget/HMBPromptLibraryScopedBindingWidget');
    const channel = '11111111-1111-4111-8111-111111111111';
    const shots = Array.from({length:5},(_,i)=>({
      channel_uuid:channel,shot_uuid:'22222222-2222-4222-8222-'+String(i+1).padStart(12,'0'),
      number:i+1,name:'Shot '+(i+1),selected_source_uids:[],
    }));
    const images = n=>Array.from({length:50},(_,i)=>{
      const uid = 'project:shot-'+n+'-image-'+i;
      return {slot:i+1,present:true,label:'Actor '+n+'/'+i,asset_source_uid:uid,asset_library_id:uid,
        asset_source_kind:'project',asset_managed:true,asset_verified:true,image_main_type:'Character',
        image_sub_type:'Full Appearance',owner:'Actor '+i,
        color_picks:dense ? ['Green','Pink','Blue'] : ['Green'],binding_video_slots:dense ? [1,2,3] : [1]};
    });
    for (const shot of shots) shot.selected_source_uids=images(shot.number).map(image=>image.asset_source_uid);
    const videos = Array.from({length:10},(_,i)=>({slot:i+1,present:true,label:'Ref '+i,manual:true}));
    const state = widget.normalizeState({multi_shot_enabled:true,shot:shots[0],images:images(1),videos,source_sync_revision:100,
      image_asset:{enabled:true,project_id:'fixture',selected_assets:50,order_managed:true,
        ordered_source_uids:shots[0].selected_source_uids,shot_catalog:shots,
        shot_catalog_routing:{publisher_instance_uuid:channel,channel_uuid:channel,generation:1,metadata_sha256:'a'.repeat(64)}}});
    for (const shot of shots) {
      widget.hmbSwitchPromptShot(state,shot.shot_uuid);
      state.images=images(shot.number);
      state.videos=structuredClone(videos);
      widget.hmbStorePromptShotDocument(state);
    }
    widget.hmbSwitchPromptShot(state,shots[0].shot_uuid);
    window.setPromptFixture(JSON.stringify(state));
  },densePrompt);
  await page.waitForFunction(()=>document.querySelectorAll('.source-row.image .source-label-input').length===50,null,{timeout:3000});
}

// HMB_WIDGET_DENSE=1 covers 150 independent color picks and 150 video bindings per shot.
const densePrompt = process.env.HMB_WIDGET_DENSE==='1';
const cases = [
  ['HMB_COLOR_LUT_UI_STATE','[data-view="original"]','[data-view="original"][aria-pressed=true]'],
  ['output_language','[data-agent-language][aria-checked=false]','[data-agent-language=ko][aria-checked=true]'],
  ['HMB_FINISH_LOOK_UI_STATE','[data-enable="beauty"]','[data-enable="beauty"]:checked'],
  ['HMB_IMAGE_ASSET_STATE','[data-asset-view-toggle]','[data-asset-view-toggle][aria-pressed=true]'],
  ['HMB_IMAGE_BASH_UI','[data-bash-source]','source','ArrowDown'],
  ['kling_audio_source','[role=tab][aria-selected=false]','selection'],
  ['HMB_ANALYSIS_UI_STATE','[data-role=before]','[data-role=before][aria-pressed=true]'],
  ['HMB_SOUND_UI_STATE','input[data-search]','text','q'],
  ['HMB_UI_STATE','input[data-field=label]','text','q'],
  ['HMB_IMAGE_LOADER_UI','.hmb-image-loader__preview','dialog[open]'],
  ['HMB_IMAGE_GENERATION_GALLERY','.hmb-image-generation-gallery__item img','[role=dialog],dialog[open]'],
  ['HMB_UI_STATE','[data-prompt-shot$="000002"]','shot'],
  ...(densePrompt ? [
    ['HMB_UI_STATE','select[data-field=color_picks]','pick','ArrowDown'],
    ['HMB_UI_STATE','select[data-field=binding_video_slots]','pick','ArrowDown'],
  ] : []),
  ['HMB_UI_STATE','.frame-range-toggle-wrap','range'],
  ['HMB_PICKER_STATE','.picker-shot-rename','input:focus'],
];

export async function auditWidgetLatency(page, bindings) {
  // The two non-visual bridge modules have no UI. Report the complete host
  // update separately from interaction latency and validate all 27 bindings.
  const host = await page.evaluate(async count=>{
    const frame=()=>new Promise(done=>requestAnimationFrame(done));
    const start=performance.now();
    window.refreshAll();
    let rows;
    do {
      await frame();
      rows=window.updated.filter(row=>row[1]===2);
      if (performance.now()-start>3000) throw new Error('Unresponsive host update');
    } while(new Set(rows.map(row=>JSON.stringify(row[0]))).size<count);
    await frame();
    return {ms:performance.now()-start,modules:[...new Set(rows.map(row=>row[0][2]))]};
  },bindings.length);
  assert.deepEqual(new Set(host.modules),new Set(bindings.map(row=>row.name)));
  const samples = [];
  for (const [field,selector,expect,key] of cases) {
    if (expect==='shot') await preparePrompt(page);
    const {node,name} = bindings.find(row=>row.parameter===field);
    const target = page.locator('section[data-field="'+field+'"] '+selector).filter({visible:true}).first();
    await target.scrollIntoViewIfNeeded({timeout:2000});
    if (key) await target.focus();
    await target.evaluate((el,{expect,key,name})=>{
      const section = el.closest('section[data-widget]');
      const before = window.changes.length;
      const initial = el.value;
      const pending = () => section.querySelectorAll('[data-hmb-color-options-pending]').length;
      if (expect==='pick' && (pending()!==149 || el.options.length<2)) {
        throw new Error('Expected only the active color picker to have opened');
      }
      const changed = () => {
        if (expect==='range') return el.closest('[data-frame-binding-row]')?.classList.contains('enabled');
        if (expect==='shot') {
          const labels=section.querySelectorAll('.source-row.image .source-label-input');
          return labels.length===50 && [...labels].every((input,i)=>input.value==='Actor 2/'+i);
        }
        if (expect==='pick') return el.value!==initial && el.isConnected && pending()===149;
        if (expect==='source') return window.changes.slice(before).includes(name) && el.value==='local';
        if (expect==='selection') return el.getAttribute('aria-selected')==='true';
        if (expect==='text') return el.value.includes(key);
        return [...(expect.includes('dialog') ? document : section).querySelectorAll(expect)]
          .some(item=>item.checkVisibility() && item.getClientRects().length);
      };
      if (changed()) throw new Error('Fixture already in expected state: '+expect);
      window.latency = new Promise(resolve=>{
        const event = key ? 'keydown' : 'pointerdown';
        window.addEventListener(event,e=>{
          if (!e.isTrusted || !e.composedPath().includes(el)) return resolve({error:'wrong target'});
          // The first frame observes the changed control. The second frame
          // gives Chromium a paint opportunity. Include event queueing time.
          const measure = () => {
            if (changed()) return requestAnimationFrame(()=>resolve({ms:performance.now()-e.timeStamp}));
            if (performance.now()-e.timeStamp > 1000) return resolve({error:'missing update'});
            requestAnimationFrame(measure);
          };
          requestAnimationFrame(measure);
        },{once:true,capture:true});
      });
    },{expect,key,name});
    if (key) await target.press(key,{timeout:2000});
    else await target.click({timeout:2000});
    const sample = await page.evaluate(()=>Promise.race([window.latency,
      new Promise(resolve=>setTimeout(()=>resolve({error:'no input'}),1600))]));
    samples.push({node,field,selector,key,...sample});
    if (expect.includes('dialog')) await page.keyboard.press('Escape');
  }

  assert.deepEqual(new Set(samples.map(s=>s.node)),new Set(bindings.map(row=>row.node)));
  return {host,samples};
}

export function reportLatency(runs) {
  const stats = values=>{
    values.sort((a,b)=>a-b);
    return {count:values.length,p95Ms:values[Math.ceil(values.length*.95)-1],maxMs:values.at(-1)};
  };
  const samples = runs.flatMap(({samples},index)=>samples.map(s=>({...s,round:index+1})));
  const groups = {};
  for (const {node,selector,ms} of samples) {
    const key = node+' '+selector;
    groups[key] ??= [];
    if (Number.isFinite(ms)) groups[key].push(ms);
  }
  const failures = samples.filter(s=>!(s.ms>=0 && s.ms<=100));
  const report = {rounds:runs.length,hostAll14:stats(runs.map(r=>r.host.ms)),
    interactions:Object.fromEntries(Object.entries(groups).map(([key,v])=>[key,stats(v)])),failures};
  console.log('HMB_LATENCY',JSON.stringify(report));
  assert.ok(report.hostAll14.maxMs <= 100,'Host update exceeded 100 ms');
  assert.deepEqual(failures,[],'Missing interaction or exceeded 100 ms');
}
