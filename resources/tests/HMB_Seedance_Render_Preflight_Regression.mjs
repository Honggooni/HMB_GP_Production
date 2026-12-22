// The former standalone preflight row is retired. Exercise the same five
// native slots, mode changes and local readiness feedback without a provider.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
import {nativeTestBrowserPath, nativeTestPlaywright} from "./_hmb_native_editor_fixture.mjs";
const root = fileURLToPath(new URL("../..", import.meta.url));
const source = fs.readFileSync(path.join(process.env.HMB_TEST_LIBRARY_ROOT || root, "widgets/HMBSeedanceGenerationWidget.js"), "utf8");
const receipt = {schema:"hmb-generator-rows-browser",source_sha256:createHash("sha256").update(source).digest("hex"),
  cases:[],external_requests:0,render_calls:0,upload_calls:0,agent_calls:0};
const browser = await nativeTestPlaywright().chromium.launch({headless:true,executablePath:nativeTestBrowserPath()});
try {
  const page = await browser.newPage({viewport:{width:1360,height:1100}});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => { receipt.external_requests++; return route.abort(); });
  await page.setContent(`<!DOCTYPE html><meta charset="utf-8"><style>
    body{background:#0b1020;color:#eee;font:13px system-ui}.flex{display:flex}.flex-col{flex-direction:column}
    [data-stack-row]{overflow:hidden;flex-shrink:0}.react-flow__node{width:980px}
    #native{display:grid;grid-template-columns:1fr 640px;gap:12px;background:#20232a;padding:16px 12px}
    #native label{display:flex;flex-direction:column;gap:6px;margin:12px 0}
    #native input,#native select,#resetBtn{background:#151a23;color:#eee;border:1px solid #495368;border-radius:6px;padding:8px}
    #native video{display:block}#resetBtn{font-size:16px}
    </style><main class="react-flow__node" data-id="Generator">
    <div class="relative flex flex-col h-full text-sm bg-card" id="stack">
      <div data-stack-row style="height:64px" id="top"><div data-parameter-name="HMB_SEEDANCE_SHOT_UI"><div id="host"></div></div></div>
      <div id="oldInspectionRow" style="height:38px"></div>
      <div data-testid="node-body-scroll"><div data-stack-row id="native">
        <div><strong>Generation Settings · SDK fixture</strong>
          <label data-parameter-name="model_id">Model<input id="model" value="Seedance 2.5"></label>
          <label data-parameter-name="resolution">Resolution<select><option>480p</option></select></label>
          <label data-parameter-name="ratio">Ratio<select><option>16:9</option></select></label>
          <label data-parameter-name="duration">Duration<input value="5"></label>
        </div>
        <div data-parameter-name="video_url"><video width="640" height="360" controls></video></div>
      </div></div>
      <div class="absolute pointer-events-none" style="position:absolute;visibility:hidden"><div id="measure"></div></div>
    </div></main><div data-parameter-name="HMB_SEEDANCE_PREFLIGHT"><div id="legacy" style="height:40px"></div></div>`);
  await page.evaluate(async code => {
    window.widget = await import("data:text/javascript;base64," + btoa(unescape(encodeURIComponent(code))));
    window.legacyWidget = widget.default(legacy,{value:{schema:"hmb-seedance-render-preflight",phase:"idle"}});
    window.ids = Array.from({length:8}, (_,n) => "10000000-0000-4000-8000-" + String(n).padStart(12,"0"));
    window.catalog = {schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:ids[0],channel_uuid:ids[1],
      generation:7,metadata_sha256:"d".repeat(64),shots:[1,2,3,4,5].map(n=>({shot_uuid:ids[n+1],number:n,
        name:n===5?"<img src=x>":"Fixture "+n,revision:1}))};
    window.snapshot = (n,revision,ack="",expanded=true,managerRevision=revision) => {
      const shot = n ? {...catalog.shots[n-1],channel_uuid:ids[1]} : {};
      return {schema:"hmb-seedance-shot-ui",schema_version:2,shot_catalog:structuredClone(catalog),shot,pending_shot:shot,
        execution_mode:n?"shot":"only",requested_mode:n?"shot":"only",execution_mode_revision:revision,
        execution_mode_state_revision:revision,execution_mode_instance:"a".repeat(32),
        shot_manager:{revision:managerRevision,expanded,last_shot_uuid:ids[4],request_id:ack,rows:(n?catalog.shots:[]).map(item=>({...item,
          status:"ready",running:false,locked:false,detail:"준비 완료"}))}};
    };
    window.videoElement = document.querySelector("video");
    window.inputElement = document.querySelector("#model");
    window.original = [stack.offsetWidth,stack.offsetHeight,videoElement.offsetWidth,videoElement.offsetHeight];
    oldInspectionRow.remove();
    document.querySelector("#top").style.height="274px";
    window.calls = [];
    window.props = value => ({value,onChange(v){calls.push(structuredClone(v));}});
    // The native header may inspect the slot synchronously on discovery.
    window.initialHeaders = [];
    const captureReady = ({detail:{container}}) => {
      if (container !== host && container !== measure) return;
      initialHeaders.push([container.id, container.offsetHeight, container.querySelectorAll(".hmb-generator-row").length]);
    };
    document.addEventListener("hmb-color-lut-header-ready",captureReady);
    window.control = widget.default(host,props(snapshot(1,1)));
    window.mirror = widget.default(measure,props(snapshot(1,1)));
    document.removeEventListener("hmb-color-lut-header-ready",captureReady);
    window.mode = host.querySelector(".hmb-seedance-shot__mode");
    window.selectMode = name => { mode.value=name; mode.dispatchEvent(new Event("change",{bubbles:true})); };
    host.querySelector("[data-hmb-native-identity]").innerHTML='<span class="min-w-0 max-w-xs truncate select-none">HMB Video Generation</span>';
    host.querySelector("[data-hmb-native-actions]").innerHTML='<button id="nativeRun"><svg class="lucide-square-play"></svg></button><button id="resetBtn" aria-label="Reset">↻</button>';
    host.dispatchEvent(new CustomEvent("hmb-color-lut-header-state",{detail:{active:true}}));
    window.row = n => stack.querySelector('.hmb-generator-row[data-shot-number="'+n+'"]');
    window.pick = n => row(n).querySelector("[data-generator-select]").click();
    window.active = () => [...stack.querySelectorAll('[data-generator-select][aria-expanded=true]')].map(el=>Number(el.parentElement.dataset.shotNumber));
    window.geometry = () => [host.offsetHeight,measure.offsetHeight,stack.offsetWidth,stack.querySelectorAll(".hmb-generator-row").length,
      videoElement.offsetWidth,videoElement.offsetHeight,inputElement===document.querySelector("#model") && inputElement.value==="Seedance 2.5",
      videoElement===document.querySelector("video")];
  },source);
  assert.deepEqual(await page.evaluate(()=>[legacy.offsetHeight,document.querySelectorAll("[data-preflight-open],.hmb-preflight-backdrop,.hmb-generator-row img").length,
    mode.value,host.querySelector(".hmb-seedance-shot__select").hidden,nativeRun.offsetWidth,resetBtn.offsetWidth>0,active(),geometry(),calls.length]),
    [0,0,"shot",true,0,true,[1],[106,274,980,5,640,360,true,true],0]);
  receipt.cases.push("No separate preflight UI, host Run hidden for Binding, original editor and gallery size retained");
  assert.deepEqual(await page.evaluate(()=>initialHeaders),[["host",106,1],["measure",274,0]]);
  assert.deepEqual(await page.evaluate(()=>Array.from(mode.options,o=>[o.value,o.textContent])),[["shot","Binding"],["only","Only"]]);
  assert.deepEqual(await page.evaluate(()=>{
    const sibling=document.createElement("div");
    document.body.append(sibling);
    const other=widget.default(sibling,props(snapshot(3,1)));
    const colors=[host,sibling].map(el=>getComputedStyle(el.querySelector(".hmb-seedance-shot")).getPropertyValue("--shot-accent").trim());
    other.cleanup();sibling.remove();
    return colors;
  }),["#F472B6","#10B981"]);
  assert.deepEqual(await page.evaluate(()=>{
    const observer=new MutationObserver(()=>{});
    observer.observe(stack,{attributes:true,subtree:true,childList:true,characterData:true});
    const echo=value=>{
      control.update(props(value));mirror.update(props(value));
      return observer.takeRecords().length;
    };
    const same=echo(snapshot(1,1));
    const warning=snapshot(1,1);
    warning.shot_manager.error="Fixture warning";
    echo(warning);
    const repeated=echo(warning);
    const status=host.querySelector(".hmb-seedance-shot__status"), message=status.textContent;
    echo(snapshot(1,1));
    observer.disconnect();
    return [same,repeated,message,status.textContent,calls.length];
  }),[0,0,"Fixture warning","",0]);
  receipt.cases.push("Binding and Only, correct height at discovery, no repeated header writes on first echo or warning");
  const generatorReset=page.locator('.hmb-generator-row[data-shot-number="3"] [data-generator-reset]');
  const generatorDialog=page.locator('dialog.hmb-confirm-shot-reset');
  assert.equal(await page.locator('[data-generator-reset]').count(),5);
  await generatorReset.click();
  assert.equal(await generatorDialog.locator('h3').textContent(),'선택한 샷의 제네레이터를 초기화 할까요?');
  assert.equal(await generatorDialog.locator('p').textContent(),'기존. 영상 · 정보 · 설정은 유지하고 오류·이전 요청·실행 상태만 초기화');
  assert.equal(await generatorDialog.locator('strong').textContent(),'03 · Fixture 3');
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),'아니오');
  await page.keyboard.press('Escape');await generatorDialog.waitFor({state:'detached'});
  await generatorReset.click();await generatorDialog.locator('[data-reset-no]').click();
  await generatorReset.click();
  await page.evaluate(()=>{
    const blocked=snapshot(1,1);
    blocked.shot_manager.rows[2].locked=true;
    control.update(props(blocked));
  });
  assert.equal(await generatorDialog.count(),0);assert.equal(await generatorReset.isDisabled(),true);
  await page.evaluate(()=>control.update(props(snapshot(1,1))));
  assert.deepEqual(await page.evaluate(()=>[calls.length,active()]),[0,[1]]);
  await generatorReset.click();
  await generatorDialog.locator('[data-reset-yes]').evaluate(button=>{button.click();button.click();});
  assert.deepEqual(await page.evaluate(()=>[calls.length,active(),calls[0].action,calls[0].shot_uuid===ids[4]]),[1,[1],'reset',true]);
  await page.evaluate(()=>{control.update(props(snapshot(1,1,calls.pop().request_id)));control.update(props(snapshot(1,1)));});
  assert.equal(await generatorReset.isEnabled(),true);
  assert.equal(await page.evaluate(()=>{
    const finals=[...host.querySelectorAll('[data-hmb-seedance-final-controls],[data-hmb-seedance-final-target]')];
    const hidden=finals.map(button=>button.hidden);
    const fits=[1,2,3,4,5].every(n=>{
      const rect=selector=>row(n).querySelector(selector).getBoundingClientRect();
      const reset=rect('[data-generator-reset]'),status=row(n).querySelector('[data-generator-status]'),label=row(n).querySelector('b');
      const oldName=label.textContent, oldStatus=status.textContent;
      label.textContent='e205s130c001__'.repeat(10);status.textContent='결과 확인 필요 '.repeat(10);
      finals.forEach(button=>button.hidden=false);
      const now=rect('[data-generator-reset]'),indicator=rect('[data-generator-indicator]');
      const ok=now.x===reset.x && now.width===62 && rect('b').right<=now.left &&
        now.right<=indicator.left && indicator.right<=rect('[data-generator-run]').left &&
        finals.length===3 && finals.every(button=>button.offsetWidth && button.getBoundingClientRect().bottom<=now.top);
      label.textContent=oldName;status.textContent=oldStatus;finals.forEach((button,i)=>button.hidden=hidden[i]);return ok;
    });
    return fits;
  }),true);
  receipt.cases.push("Five fixed reset columns clear both Draft Final buttons. No, Escape and locks abort. Yes sends one UUID without opening or rendering");
  const first = await page.evaluate(()=>{
    const start=performance.now();
    pick(3);
    return {elapsed:performance.now()-start,active:active(),command:calls[0],busy:stack.dataset.hmbGeneratorStack};
  });
  const {request_id,...command} = first.command;
  assert.match(request_id,/^[a-f0-9]{32}$/);
  assert.deepEqual(command,{schema:"hmb-generator-row-action",version:1,action:"open",expected_revision:1,
    expected_instance:"a".repeat(32),catalog_generation:7,channel_uuid:"10000000-0000-4000-8000-000000000001",
    shot_uuid:"10000000-0000-4000-8000-000000000004"});
  assert.deepEqual([first.active,first.busy],[[3],"switching"]);
  assert.deepEqual(await page.evaluate(()=>{
    const root=host.querySelector(".hmb-seedance-shot");
    const legacySelect=root.querySelector(".hmb-seedance-shot__select");
    legacySelect.value=legacySelect.options[0].value;
    legacySelect.dispatchEvent(new Event("change",{bubbles:true}));
    selectMode("only");
    row(3).querySelector("[data-generator-run]").click();
    inputElement.style.visibility="visible";
    inputElement.focus();
    const editorBlocked=document.activeElement!==inputElement;
    inputElement.style.removeProperty("visibility");
    resetBtn.focus();
    return [root.querySelector(".hmb-seedance-shot__title").textContent,
      root.querySelector("[data-hmb-native-identity] span").textContent,root.dataset.shotNumber,
      getComputedStyle(root).getPropertyValue("--shot-accent").trim(),active(),
      editorBlocked,document.activeElement!==resetBtn,calls.length,mode.value,
      host.__hmbSeedanceLatestProps.value.shot.shot_uuid===catalog.shots[0].shot_uuid];
  }),["03 · Fixture 3","03 · Fixture 3","3","#10B981",[3],true,true,1,"shot",true]);
  receipt.cases.push("The selected header and accent appear before the receipt while editor, Reset, Run and mode actions remain guarded");
  assert.deepEqual(await page.evaluate(()=>{
    control.update(props(snapshot(1,1)));
    const before=active();
    catalog.shots[4].name="Fixture 5";
    control.update(props(snapshot(3,2,calls[0].request_id)));
    inputElement.focus();
    if(document.activeElement!==inputElement) throw new Error("Editable row still blocked after shot receipt");
    inputElement.blur();
    const body=document.querySelector("#native").getBoundingClientRect();
    return [before,active(),geometry(),row(3).getBoundingClientRect().bottom===body.top,body.bottom===row(4).getBoundingClientRect().top];
  }),[[3],[3],[190,274,980,5,640,360,true,true],true,true]);
  receipt.cases.push("Immediate row feedback, exact UUID/revision and non-destructive SDK placement");
  receipt.geometry = await page.evaluate(()=>{
    const visible=catalog.shots.map(({number})=>row(number));
    const area=el=>[el.offsetWidth,el.offsetHeight];
    return {original,active:active(),stack:area(stack),header:area(host.querySelector(".hmb-seedance-shot")),
      rowHeights:visible.map(el=>el.offsetHeight),head:area(host),tail:area(stack.querySelector("[data-generator-tail]")),
      body:area(document.querySelector("#native")),video:area(videoElement),delta:stack.offsetHeight-original[1]};
  });
  assert.deepEqual(receipt.geometry.rowHeights,[42,42,42,42,42]);
  assert.equal(receipt.geometry.delta,172);
  assert.equal(receipt.geometry.header[1],64);
  assert.equal(receipt.geometry.head[0],receipt.geometry.tail[0]);
  assert.deepEqual(receipt.geometry.video,receipt.geometry.original.slice(2));
  assert.equal(receipt.geometry.stack[0],receipt.geometry.original[0]);
  console.log("Measured SDK fixture:",JSON.stringify(receipt.geometry));
  if (process.argv.includes("--preview")) {
    const sample = await page.locator("main").screenshot({path:path.join(process.env.HMB_RUN_TEMP,"generator-rows.png")});
    console.log("PREVIEW_PNG="+sample.toString("base64"));
  }
  assert.deepEqual(await page.evaluate(()=>{
    const originalRows=catalog.shots.map(({number})=>row(number));
    const observer=new MutationObserver(()=>{});
    observer.observe(stack,{attributes:true,subtree:true,childList:true,characterData:true});
    pick(3);pick(3);
    const legacy=snapshot(3,2,calls[0].request_id,false,3);
    control.update(props(legacy));
    control.update(props(legacy));
    const stale=snapshot(3,2,calls[0].request_id,true,2);
    stale.shot_manager.error="Stale warning";
    control.update(props(stale));
    const writes=observer.takeRecords().length;
    observer.disconnect();
    return [writes,calls.length,active(),geometry(),stack.dataset.hmbGeneratorStack,
      originalRows.every((el,i)=>row(i+1)===el),getComputedStyle(inputElement).visibility];
  }),[0,1,[3],[190,274,980,5,640,360,true,true],"open",true,"visible"]);
  receipt.cases.push("Repeated clicks, legacy folded snapshots and stale manager echoes retain the editor without a command or DOM write");
  assert.deepEqual(await page.evaluate(()=>{
    selectMode("only");
    const req=calls.at(-1);
    control.update(props(snapshot(0,5)));
    mirror.update(props(snapshot(0,5)));
    const slot = document.querySelector("#top");
    // The native stack publishes measurements independently from the widget
    // snapshot. Its previous height can survive both directions of a switch.
    const only=[mode.value,nativeRun.offsetWidth>0,host.offsetHeight,stack.querySelectorAll(".hmb-generator-row").length,
      videoElement.offsetHeight,slot.offsetHeight,measure.offsetHeight];
    slot.style.height="64px";
    selectMode("shot");
    const pending=[nativeRun.offsetWidth,getComputedStyle(inputElement).visibility];
    const restore=calls.at(-1);
    control.update(props(snapshot(3,6)));
    mirror.update(props(snapshot(3,6)));
    return [req.selection_request.mode,req.selection_request.expected_revision,"shot_manager" in req,only,pending,
      restore.selection_request.mode,restore.shot.shot_uuid===ids[4],active(),geometry(),slot.offsetHeight,
      getComputedStyle(inputElement).visibility];
  }),["only",2,false,["only",true,64,0,360,64,64],[0,"hidden"],"shot",true,[3],[190,274,980,5,640,360,true,true],190,"visible"]);
  receipt.cases.push("Only and Binding retain correct native slot heights even if the host still has the previous measurement");
  assert.deepEqual(await page.evaluate(()=>{
    const only=snapshot(0,7);
    only.shot_manager.last_shot_uuid=ids[7];
    control.update(props(only));
    selectMode("shot");
    const fallback = calls.at(-1).shot.shot_uuid===ids[2];
    control.cleanup(); mirror.cleanup(); legacyWidget.cleanup();
    return [fallback,stack.querySelectorAll(".hmb-generator-row").length,stack.hasAttribute("data-hmb-generator-stack"),
      document.querySelector("#top").hasAttribute("data-hmb-generator-head"),legacy.offsetHeight,videoElement.offsetHeight];
  }),[true,0,false,false,40,360]);
  receipt.cases.push("Deleted selection falls back to first live UUID and cleanup restores host geometry");
  const initialBinding = await page.evaluate(()=>{
    // A freshly created Generator may mount before its first publisher.
    // Automatic adoption changes the state and rows, but no user mode intent.
    const state=(n,stamp,revision=0)=>{
      const value=snapshot(n,revision,"",true,stamp);
      value.execution_mode_state_revision=stamp;
      if(!n)value.shot_catalog={};
      return value;
    };
    const empty=state(0,1), first=state(1,2);
    const main=widget.default(host,props(empty)), sizing=widget.default(measure,props(empty));
    const mode=host.querySelector(".hmb-seedance-shot__mode");
    const slot=document.querySelector("#top"), y=stack.getBoundingClientRect().top;
    const update=value=>{main.update(props(value));sizing.update(props(value));};
    const view=()=>[mode.value,active(),slot.offsetHeight,stack.offsetHeight,geometry(),
      y===stack.getBoundingClientRect().top];
    const result=[view()];
    update({...first,execution_mode_state_revision:1});
    update({...first,shot_manager:{...first.shot_manager,revision:1}});
    update({...first,shot_manager:{...first.shot_manager,rows:[]}});
    result.push(view());
    update(first);
    result.push(view());
    update(empty);
    update(state(0,3));
    update(state(3,3));
    result.push(view());
    for(let i=0;i<5;i++){
      const stamp=4+i*2;
      const waiting={...state(0,stamp),pending_shot:first.pending_shot,requested_mode:"shot",execution_mode:"waiting"};
      update(waiting);update(first);
      result.push(view());
      update(state(1,stamp+1));update(waiting);
      result.push(view());
    }
    update(state(0,14,1));
    update(state(1,15,1)); // Explicit Only cannot auto-adopt, even with newer layout counters.
    result.push(view());
    main.cleanup();sizing.cleanup();
    return result;
  });
  const emptyView=["only",[],64,456,[64,64,980,0,640,360,true,true],true];
  const waitingView=["shot",...emptyView.slice(1)];
  const firstView=["shot",[1],106,666,[106,274,980,5,640,360,true,true],true];
  assert.deepEqual(initialBinding,[emptyView,emptyView,firstView,firstView,
    ...Array.from({length:5},()=>[waitingView,firstView]).flat(),emptyView]);
  receipt.cases.push("First automatic binding at revision zero, five disconnect/reconnect cycles, late echoes and explicit Only");
  // Sample actual painted geometry while the ACK is outstanding. Checking
  // only the final frame would miss a hidden editor and a move to the
  // intermediate Shot followed by a second move to the last clicked Shot.
  receipt.transitions = await page.evaluate(async () => {
    const owner=stack.closest(".react-flow__node"), body=stack.querySelector("[data-testid=node-body-scroll]");
    const oldStyles=[owner.style.cssText,body.style.cssText];
    owner.style.cssText="height:576px;overflow:auto;transform:scale(.75);transform-origin:top left";
    body.style.cssText="height:330px;overflow:auto;flex:none";
    const requests=[], changes=value=>({value,onChange:command=>{requests.push(structuredClone(command));}});
    let revision=1, current=snapshot(1,revision);
    const mounted=widget.default(host,changes(current));
    const mirror=widget.default(measure,changes(current));
    const header=host.querySelector(".hmb-seedance-shot"), slot=host.closest("[data-stack-row]");
    const settings=stack.querySelector("#native"), select=settings.querySelector("select");
    const originals=[body,settings,inputElement,select,videoElement];
    const rows=catalog.shots.map(({number})=>row(number));
    const tabs=rows.map(el=>el.querySelector("[data-generator-select]"));
    const next=()=>new Promise(done=>requestAnimationFrame(done));
    await next();
    owner.scrollTop=11;
    body.scrollTop=9;
    await next();
    const scroll=()=>[owner.scrollTop,body.scrollTop,window.scrollY];
    const initialScroll=scroll();
    const rect=el=>{const b=el.getBoundingClientRect();return [b.x,b.y,b.width,b.height];};
    const origin=originals.map(rect);
    const step=rect(rows[0])[3];
    const problems=[], stages=[], slotHeights=[], counts={frame:0,resize:0,removed:0};
    let phase;
    const check=(ok,what,detail)=>{
      if(!ok && problems.length<10) problems.push({stage:phase.name,what,detail});
    };
    const sample=kind=>{
      const {committed,chosen,pending}=phase;
      if(kind!=="sync") counts[kind]++;
      const observed=active();
      check(observed.length===1 && observed[0]===chosen && Number(header.dataset.shotNumber)===chosen,
        "selected header/row",[observed,header.dataset.shotNumber]);
      check(slot.offsetHeight===64+42*committed && body.getBoundingClientRect().top===rect(rows[committed-1])[1]+step,
        "editor placement",[kind,slot.offsetHeight,committed]);
      check(rows.every((el,i)=>el===row(i+1)) && inputElement===settings.querySelector("#model")
        && select===settings.querySelector("select") && videoElement===settings.querySelector("video")
        && inputElement.value==="Seedance 2.5","native and tab identity",kind);
      for(const [i,el] of originals.entries()){
        const box=rect(el);
        check(el.isConnected && el.checkVisibility({opacityProperty:true,visibilityProperty:true})
          && box[2]>0 && box[3]>0,"visible native control",[kind,i,box]);
        check(box.every((v,j)=>Math.abs(v-origin[i][j]-(j===1?(committed-1)*step:0))<.6),
          "unexpected movement",[kind,i,origin[i],box]);
      }
      check(scroll().every((v,i)=>v===initialScroll[i]),"scroll jump",[initialScroll,scroll()]);
      check(stack.dataset.hmbGeneratorStack===(pending?"switching":"open"),"guard state",stack.dataset.hmbGeneratorStack);
      const form=getComputedStyle(settings);
      check((form.interactivity==="inert")===pending && (form.pointerEvents==="none")===pending,
        "native edit lock",[kind,form.interactivity,form.pointerEvents]);
      if(pending) check(rows.every(el=>el.querySelector("[data-generator-run]").disabled),"Run unlocked",kind);
    };
    const observer=new ResizeObserver(entries=>{
      for(const entry of entries) if(entry.target===slot) slotHeights.push(slot.offsetHeight);
      sample("resize");
    });
    const removed=new MutationObserver(records=>{
      for(const record of records) for(const el of record.removedNodes)
        if(originals.some(original=>el===original || el.contains(original))) counts.removed++;
    });
    const hold=async(name,committed,chosen,pending,frames=3)=>{
      phase={name,committed,chosen,pending};
      stages.push(name);
      sample("sync");
      if(pending){
        inputElement.focus({preventScroll:true});
        check(document.activeElement!==inputElement,"pending form accepted focus",name);
      }
      for(let i=0;i<frames;i++){await next();sample("frame");}
    };
    const pickTab=n=>{tabs[n-1].focus({preventScroll:true});tabs[n-1].click();};
    const echo=value=>{mounted.update(changes(value));mirror.update(changes(value));};
    const acknowledge=n=>{
      const last=requests.at(-1);
      check(last?.shot_uuid===ids[n+1] && last?.expected_revision===revision,"wrong command",last);
      current=snapshot(n,++revision,last?.request_id);
      echo(current);
    };
    try {
      removed.observe(stack,{subtree:true,childList:true});
      for(const el of [slot,...originals]) observer.observe(el);
      pickTab(1);pickTab(1);
      await hold("repeat 1",1,1,false);
      check(requests.length===0,"active row sent a command",requests.length);
      pickTab(3);pickTab(3);
      await hold("1 to 3 delayed",1,3,true,6);
      echo(current);
      await hold("stale 1",1,3,true);
      check(requests.length===1,"repeated pending command",requests.length);
      acknowledge(3);
      await hold("commit 3",3,3,false);
      pickTab(4);
      await hold("3 to 4",3,4,true);
      pickTab(2);
      await hold("queued 2",3,2,true);
      pickTab(5);pickTab(5);
      await hold("queued 5",3,5,true);
      check(requests.length===2,"more than one outstanding command",requests.length);
      acknowledge(4);
      const intermediate=current;
      await hold("intermediate 4 ACK",3,5,true,5);
      echo(intermediate);
      await hold("intermediate echo",3,5,true);
      acknowledge(5);
      await hold("commit 5",5,5,false);
      echo(intermediate);
      await hold("late 4 ACK",5,5,false);
      for(const [from,to] of [[5,2],[2,4],[4,1]]){
        pickTab(to);
        await hold("request "+to,from,to,true);
        acknowledge(to);
        await hold("commit "+to,to,to,false);
        check(document.activeElement===tabs[to-1],"lost focus on moved tab",to);
      }
      inputElement.focus({preventScroll:true});
      check(document.activeElement===inputElement,"guard not released","final ACK");
      return {initialScroll,counts,stages,slotHeights,problems,commands:requests.map(req=>ids.indexOf(req.shot_uuid)-1)};
    } finally {
      observer.disconnect();removed.disconnect();
      mounted.cleanup();mirror.cleanup();
      [owner.style.cssText,body.style.cssText]=oldStyles;
    }
  });
  assert.deepEqual(receipt.transitions.problems,[]);
  assert.deepEqual(receipt.transitions.commands,[3,4,5,2,4,1]);
  assert.deepEqual(receipt.transitions.slotHeights,[1,3,5,2,4,1].map(n=>64+42*n));
  assert.deepEqual(receipt.transitions.initialScroll.slice(0,2),[11,9]);
  assert.equal(receipt.transitions.counts.removed,0);
  assert.ok(receipt.transitions.counts.frame>=50 && receipt.transitions.counts.resize>0);
  console.log("Measured delayed selections:",JSON.stringify(receipt.transitions));
  receipt.cases.push("Five rows retain visible controls, fixed scroll and one placement per final ACK across rapid selection");
  // Desktop can acknowledge the target model before its visible parameter
  // stack has changed. Its hidden measurement tree can already show the new
  // model. Only a mounted output in the live form can release the split.
  const modelSwitch = await page.evaluate(async () => {
    const output = document.createElement("div"), probe = document.createElement("div");
    output.setAttribute("data-stack-row","");
    output.innerHTML = '<div data-parameter-name="output_file"></div>';
    stack.insertBefore(output,stack.querySelector("[data-testid=node-body-scroll]"));
    measure.parentElement.append(probe);
    const commands = [], options = value => ({value,onChange:command=>commands.push(command)});
    const initial = snapshot(2,1);
    initial.shot_manager.editor_output = "output_file";
    const mounted = widget.default(host,options(initial));
    const frame = () => new Promise(resolve=>requestAnimationFrame(resolve));
    const inspect = () => [active(),stack.dataset.hmbGeneratorStack,host.closest("[data-stack-row]").offsetHeight,
      getComputedStyle(output).pointerEvents === "none",videoElement === stack.querySelector("video")];
    const samples = [];
    try {
      for (const [n,name] of [[1,"kling_output_file"],[2,"output_file"]]) {
        row(n).querySelector("[data-generator-select]").click();
        const confirmed = snapshot(n,commands.length+1,commands.at(-1).request_id);
        confirmed.shot_manager.editor_output = name;
        mounted.update(options(confirmed));
        probe.dataset.parameterName = name;
        await frame();
        samples.push(inspect());
        const native = document.createElement("div");
        native.dataset.parameterName = name;
        output.replaceChildren(native);
        await frame();
        samples.push(inspect());
      }
      return {samples,commands:commands.map(cmd=>cmd.shot_uuid)};
    } finally {
      mounted.cleanup();
      output.remove();
      probe.remove();
    }
  });
  assert.deepEqual(modelSwitch.samples,[
    [[1],"switching",148,true,true], [[1],"open",106,false,true],
    [[2],"switching",106,true,true], [[2],"open",148,false,true],
  ]);
  assert.deepEqual(modelSwitch.commands,await page.evaluate(()=>[ids[2],ids[3]]));
  receipt.cases.push("Seedance and Kling wait for the visible output after the row ACK without moving for a measurement copy");
  const routeHold = await page.evaluate(async () => {
    const form=document.createElement("div");
    form.innerHTML=`<div data-stack-row><div data-parameter-name="model_id"><button role="combobox"><div><div class="truncate">Seedance 2.5</div></div></button></div></div>
      <div data-stack-row style="height:41px"><div data-parameter-name="mode"></div></div>
      <div class="flex-shrink-0"><div data-stack-row style="height:351px"><div data-parameter-name="resolution"></div></div></div>
      <div data-stack-row style="height:41px"><div data-parameter-name="output_file"></div></div>
      <div data-stack-row style="height:556px"><div data-parameter-name="HMB_SEEDANCE_GALLERY"><div class="widget-container" style="height:556px"></div></div></div>`;
    const nodes=[...form.children], [model,mode,settings,output,player]=nodes;
    for(const el of nodes)stack.insertBefore(el,stack.querySelector("[data-testid=node-body-scroll]"));
    const commands=[], options=value=>({value,onChange:cmd=>commands.push(cmd)});
    const mounted=widget.default(host,options(snapshot(2,1)));
    const label=model.querySelector(".truncate");
    const state=()=>[stack.dataset.hmbGeneratorStack,mode.offsetHeight,settings.offsetHeight,
      host.closest("[data-stack-row]").offsetHeight,label.parentElement.dataset.hmbConfirmedModel||"",
      player.offsetHeight,player.querySelector(".widget-container").offsetHeight];
    const ack=(n,rev)=>{
      const x=snapshot(n,rev,commands.at(-1).request_id);
      Object.assign(x.shot_manager,{editor_output:"kling_output_file",editor_model:"Kling 4.0"});
      mounted.update(options(x));
    };
    try {
      pick(1); pick(4); ack(1,2);
      mode.setAttribute("data-hmb-kling-audio-compact","");
      mode.style.height="34px";
      // Draft may omit resolution while the next output row is still pending.
      settings.querySelector('[data-parameter-name="resolution"]').dataset.parameterName="ratio";
      settings.firstElementChild.style.height="216px";
      player.style.height=player.querySelector(".widget-container").style.height="698px";
      ack(4,3);
      output.replaceChildren();
      await new Promise(requestAnimationFrame);
      const pending=state();
      output.innerHTML='<div data-parameter-name="kling_output_file"></div>';
      await new Promise(requestAnimationFrame);
      const ready=state();
      label.textContent="Kling 4.0";
      await new Promise(requestAnimationFrame);
      const settled=state();
      label.textContent="Seedance 2.5";
      await new Promise(requestAnimationFrame);
      const late=state()[4];
      label.textContent="Kling 4.0";
      await new Promise(requestAnimationFrame);
      // In 2.6 the native row is Task. During a queued switch the SDK
      // can momentarily keep both Task and Kling's audio source mounted.
      mode.removeAttribute("data-hmb-kling-audio-compact");
      mode.firstElementChild.dataset.parameterName="task";
      mode.style.height="41px";
      pick(3);
      const audio=mode.cloneNode(true);
      audio.firstElementChild.dataset.parameterName="kling_audio_source";
      mode.after(audio);
      mode.style.height="34px";
      const taskHeight=mode.offsetHeight, extra=audio.offsetHeight;
      audio.remove();
      return [pending,ready,settled,commands.length,late,state()[4],taskHeight,extra];
    } finally {
      mounted.cleanup();
      for(const el of nodes)el.remove();
    }
  });
  assert.deepEqual(routeHold,[["switching",41,351,148,"",556,556],["open",34,216,232,"Kling 4.0",698,698],["open",34,216,232,"",698,698],3,"Kling 4.0","",41,0]);
  receipt.cases.push("Rapid model switches preserve gallery placement through a transient empty output and late model label");
  const projectedLayout=await page.evaluate(()=>{
    const form=document.createElement("div");
    form.innerHTML=`<div data-stack-row style="height:41px"><div data-parameter-name="mode"></div></div>
      <div class="flex-shrink-0"><div data-stack-row style="height:351px"><div class="-ml-1">
        <div data-parameter-name="resolution"></div><div data-parameter-name="generate_audio"></div>
      </div></div></div>
      <div data-stack-row style="height:41px"><div data-parameter-name="output_file"></div></div>
      <div data-stack-row style="height:556px"><div data-parameter-name="HMB_SEEDANCE_GALLERY"><div class="widget-container"></div></div></div>`;
    const nodes=[...form.children],[mode,settings,file,player]=nodes;
    for(const el of nodes)stack.insertBefore(el,stack.querySelector("[data-testid=node-body-scroll]"));
    const value=snapshot(2,1);
    for (const row of value.shot_manager.rows)
      row.display_page={model_id:row.number===1?"Kling 4.0":"Seedance 2.5",mode:"Normal",
        resolution:"1080p",duration:4,ratio:"16:9",kling_dynamic_range:"sdr",generate_audio:false,
        return_last_frame:false,output_format:"mov",local_video_upload_service:"Volcengine TOS"};
    const mounted=widget.default(host,{value,onChange(){},onLiveChange(){}});
    const read=()=>[mode.offsetHeight,settings.offsetHeight,player.offsetHeight,
      getComputedStyle(settings.querySelector('[data-parameter-name="generate_audio"]')).visibility];
    try {
      pick(1);
      const kling=read();
      pick(4);
      return [kling,read()];
    } finally {
      mounted.cleanup();
      for(const el of nodes)el.remove();
    }
  });
  assert.deepEqual(projectedLayout,[[34,216,698,"hidden"],[41,351,556,"visible"]]);
  receipt.cases.push("Reserve the model-specific settings and gallery together on the first and queued selections");
  const taskPages=await page.evaluate(()=>{
    const form=document.createElement("div");
    form.innerHTML=`<div data-stack-row style="height:41px"><div data-parameter-name="model_id"></div></div>
      <div data-stack-row style="height:41px;margin-bottom:4px"><div data-parameter-name="mode"></div></div>
      <div data-stack-row style="height:41px;margin-bottom:4px"><div data-parameter-name="task"></div></div>
      <div class="flex-shrink-0"><div data-stack-row style="height:351px"><div data-parameter-name="resolution"></div></div></div>
      <div data-stack-row style="height:41px"><div data-parameter-name="output_file"></div></div>
      <div data-stack-row style="height:556px"><div data-parameter-name="HMB_SEEDANCE_GALLERY"></div></div>`;
    const nodes=[...form.children],[model,mode,task,,,player]=nodes;
    for(const el of nodes)stack.insertBefore(el,stack.querySelector("[data-testid=node-body-scroll]"));
    const audio=document.createElement("div");
    audio.innerHTML='<div data-parameter-name="kling_audio_source"></div>';
    audio.dataset.stackRow="";
    audio.style.cssText="height:34px;margin-bottom:4px";
    const value=snapshot(2,1),live={},samples=[];
    const tasks=["Video Editing","Reference to Video","Text Only","Video Extension","Video Editing"];
    for (const row of value.shot_manager.rows)
      row.display_page={model_id:row.number===1?"Kling 4.0":row.number%2?"Seedance 2.6":"Seedance 2.5",
        mode:"Normal",task:tasks[row.number-1],kling_audio_source:"stock",
        resolution:"1080p",duration:4,ratio:"16:9",kling_dynamic_range:"sdr",generate_audio:false,
        return_last_frame:false,output_format:"mov",local_video_upload_service:"Volcengine TOS"};
    const mount=value=>widget.default(host,{value,onChange(){},onLiveChange(change){Object.assign(live,change);}});
    let mounted=mount(value);
    const read=()=>samples.push([live.task,task.offsetHeight,getComputedStyle(task.firstElementChild).visibility,
      mode.offsetHeight,audio.offsetHeight,player.offsetTop+player.offsetHeight-model.offsetTop]);
    try {
      pick(1); read(); // Task stays visible while the native tabs mount.
      task.after(audio); read();
      pick(3); read(); // Neither extra row belongs to 2.6.
      mode.remove(); audio.remove();
      pick(4); read();
      task.before(mode); read();
      pick(5); read();
      mounted.cleanup();
      // A 2.6 page initially has Task alone, with the extra space in the player.
      mode.remove();
      player.style.height="601px";
      const initial=snapshot(3,1);
      initial.shot_manager.rows=value.shot_manager.rows;
      mounted=mount(initial);
      pick(1); read();
      task.after(audio); read();
      return samples;
    } finally {
      mounted.cleanup();
      audio.remove();
      for(const el of nodes)el.remove();
    }
  });
  assert.deepEqual(taskPages,[
    ["Video Editing",41,"visible",0,0,1079],["Video Editing",41,"visible",0,34,1079],
    ["Text Only",41,"visible",0,0,1079],["Video Extension",41,"visible",0,0,1079],
    ["Video Extension",41,"visible",41,0,1079],["Video Editing",41,"visible",0,0,1079],
    ["Video Editing",41,"visible",0,0,1079],["Video Editing",41,"visible",0,34,1079],
  ]);
  receipt.cases.push("Binding projects each selected Task independently of Mode and Kling audio, without a vertical jump");
  receipt.projection = await page.evaluate(async () => {
    const commands=[], edits=[], leaked=[];
    const native=document.createElement("section");
    native.innerHTML='<div data-stack-row><div data-parameter-name="model_id"><button role="combobox"><div><div class="truncate">Seedance 2.5</div></div></button></div></div>'+
      '<div data-stack-row><div data-parameter-name="mode">Draft</div></div>'+
      '<div data-stack-row><div data-parameter-name="duration">5</div></div>';
    const [model,mode,duration]=[...native.children];
    for(const field of [model,mode,duration]) stack.insertBefore(field,stack.querySelector("[data-testid=node-body-scroll]"));
    let label=model.querySelector(".truncate");
    const visible=()=>[...[model,mode,duration].map(row=>getComputedStyle(row.firstElementChild).visibility),
      label.parentElement.dataset.hmbConfirmedModel||label.textContent];
    const live={}, frame=()=>new Promise(requestAnimationFrame);
    const values=(n,revision,ack="")=>{
      const v=snapshot(n,revision,ack);
      for(const row of v.shot_manager.rows){
        const i=row.number;
        row.display_page={model_id:i===1?"Kling 4.0":"Seedance 2.5",mode:"Draft",ratio:"16:9",
          duration:i+4,generate_audio:false,output_file:"fixture"+i+".mov",kling_output_file:"kling.mov",
          prompt:"ignored",video_url:"ignored",HMB_SEEDANCE_RECOVERY:{ignored:true}};
      }
      return v;
    };
    const opts=value=>({value,onChange(command){
      for(const key in live) delete live[key];
      commands.push(command);
    },onLiveChange(page){
      edits.push(Object.keys(page));
      for(const [key,value] of Object.entries(page)) {
        if(value===undefined) delete live[key]; else live[key]=value;
      }
    }});
    const guard=event=>leaked.push(event.type);
    const events=["pointerdown","mousedown","click","dblclick"];
    const inspect=()=>[active()[0],host.offsetHeight,!!stack.hasAttribute("data-hmb-hold-settings"),
      live.model_id||"",live.duration,live.output_file||live.kling_output_file||"",
      stack.dataset.hmbGeneratorStack,!!row(2).querySelector("[data-generator-run]").disabled];
    const mounted=widget.default(host,opts(values(2,1)));
    for(const name of events) stack.addEventListener(name,guard);
    try {
      const tab=row(1).querySelector("[data-generator-select]");
      for(const name of events) tab.dispatchEvent(new MouseEvent(name,{bubbles:true,button:0}));
      const first=inspect();
      const kling=visible();
      model.firstElementChild.replaceChildren(model.querySelector("button").cloneNode(true));
      label=model.querySelector(".truncate");
      label.parentElement.removeAttribute("data-hmb-confirmed-model");
      await frame();
      const remounted=visible();
      row(3).querySelector("[data-generator-run]").click();
      inputElement.focus();
      const blocked=document.activeElement!==inputElement;
      pick(4);
      const queued=inspect();
      const seedance=visible();
      mounted.update(opts(values(1,2,commands[0].request_id)));
      const intermediate=inspect();
      await frame();
      const final=values(4,3,commands[1].request_id);
      mounted.update(opts(final));
      const ack=inspect();
      pick(3);
      const rejected=values(4,3,commands[2].request_id);
      rejected.shot_manager.error="Fixture declined";
      mounted.update(opts(rejected));
      const rollback=inspect();
      pick(5);
      const newer=values(4,4);
      newer.shot_catalog.generation++;
      mounted.update(opts(newer));
      const invalidated=inspect();
      const protectedKeys=["prompt","video_url","HMB_SEEDANCE_RECOVERY"];
      return {first,kling,remounted,seedance,queued,intermediate,ack,rollback,invalidated,blocked,leaked,
        cleared:Object.keys(live).length===0 && !stack.hasAttribute("data-hmb-project"),
        inputsOnly:edits.every(keys=>keys.every(k=>!protectedKeys.includes(k))),
        opens:commands.map(c=>[c.action,ids.indexOf(c.shot_uuid)-1,"display_page" in c||"shot_manager" in c])};
    } finally {
      for(const name of events) stack.removeEventListener(name,guard);
      mounted.cleanup();
      for(const field of [model,mode,duration]) field.remove();
    }
  });
  const projected=[4,232,false,"Seedance 2.5",8,"fixture4.mov","switching",true];
  const committed=[4,232,false,"",undefined,"","open",false];
  assert.deepEqual(receipt.projection,{
    first:[1,106,false,"Kling 4.0",5,"kling.mov","switching",true],queued:projected,intermediate:projected,
    kling:["visible","hidden","visible","Kling 4.0"],remounted:["visible","hidden","visible","Kling 4.0"],
    seedance:["visible","visible","visible","Seedance 2.5"],
    ack:committed,rollback:committed,invalidated:committed,blocked:true,leaked:[],cleared:true,inputsOnly:true,
    opens:[1,4,3,5].map(i=>["open",i,false]),
  });
  receipt.cases.push("Prepared native inputs and placement follow the last click before ACK, lock editing, reject stale fields and roll back safely");
  const resets=await page.evaluate(async()=>{
    const commands=[], value=snapshot(2,1);
    value.model_change_confirmation={token:"test-2-6-switch",from_model:"Seedance 2.5",to_model:"Seedance 2.6"};
    const panel=document.createElement("div");
    document.body.append(panel);
    const controls=[],dialogs=()=>document.querySelectorAll("dialog.hmb-seedance-model-reset[open]");
    try {
      const counts=[];
      for(const el of [measure,host,panel]){
        controls.push(widget.default(el,{value,onChange:cmd=>commands.push(cmd)}));
        counts.push(dialogs().length);
      }
      dialogs()[0].querySelector("[data-model-reset-accept]").click();
      await new Promise(requestAnimationFrame);
      return [...counts,dialogs().length,commands.length,commands[0]?.confirm];
    } finally {
      controls.forEach(c=>c.cleanup());
      panel.remove();
    }
  });
  assert.deepEqual(resets,[0,1,1,0,1,true]);
  receipt.cases.push("Canvas, measurement and inspector share one model confirmation and one response");
  const stock = await page.evaluate(async()=>{
    // The 0.34 scroll branch adds native port placeholders, parameter margins
    // and a full-width field with negative margins, outside WidgetLoader.
    const node=document.createElement("main");
    node.className="react-flow__node";
    node.dataset.id="Layout";
    node.style.cssText="width:980px;transform:scale(.75);transform-origin:top left";
    node.innerHTML=`
      <div class="relative flex flex-col h-full pt-2 bg-card" style="height:950px">
        <div class="flex flex-col flex-shrink-0 px-3" style="padding-inline:12px">
          <div data-stack-row data-stack-param class="flex-shrink-0 overflow-hidden" style="height:64px">
            <div data-parameter-name="HMB_SEEDANCE_SHOT_UI" class="flex flex-row items-start mx-3 mb-1 relative" style="margin:0 12px 4px">
              <div class="handle-container flex flex-shrink-0 w-5" style="width:20px;flex:none"></div>
              <div class="relative flex flex-col flex-grow overflow-hidden min-w-0 -mx-7" style="flex:1;min-width:0;margin-inline:-28px;overflow:hidden">
                <div class="flex flex-col w-full h-full min-h-0">
                  <div class="widget-container flex flex-col w-full h-full min-h-0 nodrag nowheel" style="height:64px"></div>
                </div>
              </div>
              <div class="handle-container flex flex-shrink-0 w-5" style="width:20px;flex:none"></div>
            </div>
          </div>
        </div>
        <div data-testid="node-body-scroll"><div class="overflow-y-auto px-3">
          <div class="flex flex-col"><div data-stack-row style="height:450px"><input value="original"><video width="640" height="360"></video></div></div>
        </div></div>
        <div aria-hidden="true" class="min-h-0 grow shrink-0 basis-0" style="flex:1 0 0"></div>
      </div>`;
    document.body.append(node);
    const host=node.querySelector(".widget-container"), slot=host.closest("[data-stack-row]");
    const video=node.querySelector("video"), input=node.querySelector("input");
    // An old save with all five rows folded must immediately show Shot 02.
    const control=widget.default(host,props(snapshot(2,1,"",false)));
    const initialRows=[...node.querySelectorAll(".hmb-generator-row")];
    const open=()=>[...node.querySelectorAll("[data-generator-select][aria-expanded=true]")]
      .map(el=>Number(el.parentElement.dataset.shotNumber));
    const restored=[open(),slot.offsetHeight,video.offsetHeight,getComputedStyle(input).visibility];
    const result=[];
    for(const [index,n] of [1,3,5,2,4,0,3].entries()){
      slot.style.height=(n?"64":"274")+"px";
      node.style.width=(index<4?"980":"1120")+"px";
      const state=snapshot(n,index+2);
      control.update(props(state));
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const rows=[...node.querySelectorAll(".hmb-generator-row")];
      const frame=host.getBoundingClientRect();
      const aligned=rows.every(row=>{
        const r=row.getBoundingClientRect();
        return r.x===frame.x && r.width===frame.width && r.height===42*.75;
      });
      const body=node.querySelector("[data-testid=node-body-scroll]").getBoundingClientRect();
      const placed=(!n||rows[n-1].getBoundingClientRect().bottom===body.top) &&
        (!n||n===5||rows[n].getBoundingClientRect().top===body.bottom);
      result.push([open(),slot.offsetHeight,rows.length,aligned,placed,index>=5||rows.every((el,i)=>el===initialRows[i]),
        video===node.querySelector("video")&&video.offsetWidth===640&&
        video.offsetHeight===360&&input===node.querySelector("input")&&input.value==="original"]);
    }
    control.cleanup();
    node.remove();
    return [restored,result];
  });
  assert.deepEqual(stock,[[[2],148,360,"visible"],[1,3,5,2,4,0,3].map(n=>[n?[n]:[],64+42*n,n?5:0,true,true,true,true])]);
  receipt.cases.push("Legacy Shot 02 opens on mount, row and editor identity survive switches at 75% zoom, Only retains its layout");
  assert.deepEqual(errors,[]); assert.equal(receipt.external_requests,0);
  receipt.passed=true;
  console.log("PASS Generator rows",receipt.cases.length,"browser cases",first.elapsed.toFixed(2),"ms click, offline");
} finally {
  await browser.close();
  const out=process.env.HMB_PREFLIGHT_REPORT_DIR || process.env.HMB_RUN_TEMP;
  if(out){fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,"browser-receipt.json"),JSON.stringify(receipt,null,2));}
}
