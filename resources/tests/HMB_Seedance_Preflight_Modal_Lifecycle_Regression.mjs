// Companion to the retired modal regression. Exercise the replacement
// controls under delayed ACKs, concurrent shots and repeated widget disposal.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
import {nativeTestBrowserPath,nativeTestPlaywright} from "./_hmb_native_editor_fixture.mjs";
const root = fileURLToPath(new URL("../..", import.meta.url));
const source = fs.readFileSync(path.join(process.env.HMB_TEST_LIBRARY_ROOT || root,"widgets/HMBSeedanceGenerationWidget.js"),"utf8");
const receipt={scope:"Generator row lifecycle, isolated Chrome with fake receipts",source_sha256:createHash("sha256").update(source).digest("hex"),network:0,paid:0,cases:[]};
const browser=await nativeTestPlaywright().chromium.launch({headless:true,executablePath:nativeTestBrowserPath()});
try {
  const page=await browser.newPage(), errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.route("**/*",route=>{receipt.network++;return route.abort();});
  await page.setContent('<main class="react-flow__node" data-id="One"><div data-stack-row><div id="one"></div></div><div data-stack-row><input value="original"></div></main><main class="react-flow__node" data-id="Two"><div data-stack-row><div id="two"></div></div></main>');
  await page.evaluate(async code=>{
    window.mount=(await import("data:text/javascript;base64,"+btoa(unescape(encodeURIComponent(code))))).default;
    window.ids=Array.from({length:7},(_,n)=>"20000000-0000-4000-8000-"+String(n).padStart(12,"0"));
    window.setup = el=>{
      const node=el.closest("main"), calls=[], deferred=[];
      const catalog={schema:"hmb-shot-routing-catalog",version:1,publisher_instance_uuid:ids[0],channel_uuid:ids[1],
        generation:7,metadata_sha256:"c".repeat(64),shots:[1,2,3,4,5].map(n=>({shot_uuid:ids[n+1],number:n,name:"Test "+n,revision:1}))};
      const snapshot=(n=1,rev=1,ack="",running=[],error="")=>{
        const shot=n?{...catalog.shots[n-1],channel_uuid:ids[1]}:{};
        const mode=n?"shot":"only";
        return {schema:"hmb-seedance-shot-ui",schema_version:2,shot_catalog:structuredClone(catalog),shot,pending_shot:shot,
          execution_mode:mode,requested_mode:mode,execution_mode_revision:rev,execution_mode_state_revision:rev,
          execution_mode_instance:"a".repeat(32),shot_manager:{expanded:true,last_shot_uuid:shot.shot_uuid||ids[2],request_id:ack,error,
            rows:(n?catalog.shots:[]).map(item=>({...item,running:running.includes(item.number),locked:item.number===5,
              status:item.number===2?"warning":"ready",detail:item.number===2?"입력 파일 확인":""}))}};
      };
      const props=(value,disabled=false)=>({value,disabled,onChange(command){
        calls.push(structuredClone(command));
        return new Promise((resolve,reject)=>deferred.push({resolve,reject}));
      }});
      const handle=mount(el,props(snapshot()));
      const row=n=>node.querySelector('.hmb-generator-row[data-shot-number="'+n+'"]');
      const button=(n,action)=>row(n).querySelector("[data-generator-"+action+"]");
      const run=n=>button(n,"run").click(), open=n=>button(n,"select").click();
      const active=()=>Number(node.querySelector(".hmb-generator-row[data-active=true]")?.dataset.shotNumber);
      const list=()=>Array.from(node.querySelectorAll("[data-generator-run]"),b=>b.disabled);
      return {node,el,calls,deferred,snapshot,handle,props,row,button,open,run,active,list,
        update:(...args)=>handle.update(props(snapshot(...args)))};
    };
    window.a=setup(one);window.b=setup(two);
  },source);
  assert.deepEqual(await page.evaluate(()=>{
    a.run(1);a.run(1);a.run(2);a.run(5);
    return [a.calls.map(command=>[command.action,ids.indexOf(command.shot_uuid)]),
      new Set(a.calls.map(command=>command.request_id)).size,a.list(),a.active(),b.calls.length,b.list()];
  }),[[["run",2],["run",3]],2,[true,true,false,false,true],1,0,[false,false,false,false,true]]);
  receipt.cases.push("Two distinct requests, no duplicate for a pending shot, no effect on another node");
  assert.deepEqual(await page.evaluate(()=>{
    a.update(1,1,a.calls[1].request_id,[2]);
    a.update(1,1,a.calls[0].request_id,[1,2]);
    a.open(3);
    const selection=a.calls[2];
    a.handle.update(a.props(selection)); // Local echo of the action is not a snapshot.
    const feedback=a.active();
    a.update(3,2,selection.request_id,[1,2]);
    a.run(4);
    return [feedback,a.active(),a.calls.map(x=>x.action),a.list(),a.button(2,"select").title,a.button(5,"select").disabled];
  }),[3,3,["run","run","open","run"],[true,true,false,true,true],"입력 파일 확인",false]);
  receipt.cases.push("Out-of-order receipts, two running shots, other rows remain navigable and runnable");
  assert.deepEqual(await page.evaluate(async ()=>{
    a.deferred[3].reject(new Error("ambiguous"));
    await Promise.resolve();
    a.run(4);
    const uncertain=a.row(4).querySelector("[data-generator-status]").textContent;
    a.update(3,2,a.calls[3].request_id,[1,2,4]);
    a.deferred[2].reject(new Error("late selection failure"));
    await Promise.resolve();
    return [uncertain,a.calls.length,a.list(),a.active(),a.el.querySelector(".hmb-seedance-shot__status").textContent];
  }),["접수 확인 필요",4,[true,true,false,true,true],3,""]);
  receipt.cases.push("Ambiguous submission remains guarded, a late confirmed response wins without automatic retry");
  assert.deepEqual(await page.evaluate(()=>{
    a.open(1);a.open(2);a.open(5);
    const header=a.el.querySelector(".hmb-seedance-shot");
    const title=header.querySelector(".hmb-seedance-shot__title");
    const before=[a.active(),a.calls.length,a.calls[4].expected_revision,title.textContent,header.dataset.lockedShot];
    const observer=new MutationObserver(()=>{});
    observer.observe(title,{subtree:true,characterData:true,childList:true});
    a.handle.update(a.props(a.calls[4]));
    a.update(1,3,a.calls[4].request_id,[1,2,4]);
    const after=[a.active(),a.calls.length,a.calls[5].expected_revision,title.textContent,header.dataset.lockedShot];
    a.update(5,4,a.calls[5].request_id,[1,2,4]);
    a.update(1,3,a.calls[4].request_id,[1,2,4]);
    const writes=observer.takeRecords().length;
    observer.disconnect();
    return [before,after,a.active(),a.list(),writes];
  }),[[5,5,2,"05 · Test 5","true"],[5,6,3,"05 · Test 5","true"],5,[true,true,false,true,true],0]);
  receipt.cases.push("Rapid selections retain the latest click, wait for the current revision and ignore stale echoes");
  assert.deepEqual(await page.evaluate(()=>{
    const last=a.calls.length;
    a.handle.update(a.props(a.snapshot(5,4),true));
    a.run(4);a.open(1);
    const disabled=[a.list(),a.calls.length===last];
    a.update(5,4);
    a.open(3);a.update(5,4,a.calls.at(-1).request_id,[],"다른 작업에서 연결을 변경했습니다.");
    return [disabled,a.active(),a.el.querySelector(".hmb-seedance-shot__status").textContent,a.list(),
      a.el.querySelector(".hmb-seedance-shot__title").textContent,a.el.querySelector(".hmb-seedance-shot").dataset.lockedShot];
  }),[[[true,true,true,true,true],true],5,"다른 작업에서 연결을 변경했습니다.",[false,false,false,false,true],"05 · Test 5","true"]);
  receipt.cases.push("The native disabled state also covers trailing rows, rejected switches retain the current editor");
  assert.deepEqual(await page.evaluate(()=>{
    b.run(1);
    const renamed=b.snapshot(1,1);
    renamed.shot_catalog.generation++;
    renamed.shot_manager.revision=2;
    b.handle.update(b.props(renamed));
    b.run(1);
    const queued=[b.calls.length,b.list()];
    const accepted=structuredClone(renamed);
    accepted.shot_manager.request_id=b.calls[0].request_id;
    accepted.shot_manager.rows[0].running=true;
    accepted.shot_manager.revision=3;
    b.handle.update(b.props(accepted));
    b.handle.update(b.props(renamed));
    b.run(1);
    const held=[b.calls.length,b.list()];
    renamed.shot_manager.revision=4;
    b.handle.update(b.props(renamed));
    return [queued,held,b.list()];
  }),[[1,[true,false,false,false,true]],[1,[true,false,false,false,true]],[false,false,false,false,true]]);
  receipt.cases.push("A catalog edit or stale manager echo cannot re-enable an unresolved or running shot");
  assert.deepEqual(await page.evaluate(()=>{
    const start=a.calls.length;
    const observer=new MutationObserver(()=>{});
    observer.observe(a.node,{attributes:true,subtree:true,childList:true,characterData:true});
    const repeat=n=>{
      observer.takeRecords();
      a.open(n);a.open(n);
      return observer.takeRecords().length;
    };
    a.open(2);
    const pending=repeat(2);
    a.open(3);
    const queued=repeat(3);
    const immediate=a.active();
    a.update(2,5,a.calls.at(-1).request_id);
    const snap=a.snapshot(3,6,a.calls.at(-1).request_id);
    snap.shot_manager.expanded=false;
    a.handle.update(a.props(snap));
    const committed=repeat(3);
    observer.disconnect();
    return [immediate,a.calls.slice(start).map(x=>[x.action,ids.indexOf(x.shot_uuid)-1,x.expected_revision]),
      a.active(),a.node.dataset.hmbGeneratorStack,[pending,queued,committed],
      a.node.querySelectorAll('[data-generator-select][aria-expanded=true]').length];
  }),[3,[["open",2,4],["open",3,5]],3,"open",[0,0,0],1]);
  receipt.cases.push("Repeated pending, queued and committed selections keep one editor open without extra requests or DOM writes");
  assert.deepEqual(await page.evaluate(async ()=>{
    a.open(4);
    const index=a.calls.length-1;
    a.deferred[index].reject(new Error("late transport"));
    await Promise.resolve();
    const first=a.el.querySelector(".hmb-seedance-shot__status").textContent;
    a.update(4,7,a.calls[index].request_id);
    return [first.length>0,a.active(),a.el.querySelector(".hmb-seedance-shot__status").textContent];
  }),[true,4,""]);
  receipt.cases.push("A matching late selection ACK clears just its transport warning");
  assert.deepEqual(await page.evaluate(()=>{
    const before=a.calls.length;
    const publish=draft=>{
      const snap=a.snapshot(4,7);
      snap.draft=draft;
      a.handle.update(a.props(snap));
      return [a.list(),a.button(4,"run").title];
    };
    const held=publish({run_locked:true});
    a.run(4);
    const complete=publish({render_completed:true});
    a.run(4);
    const [after]=publish({run_locked:false,render_completed:false});
    return [held,complete,after,a.calls.length===before];
  }),[[[false,false,false,true,true],"입력 변경 필요"],[[false,false,false,true,true],"렌더 완료"],
    [false,false,false,false,true],true]);
  receipt.cases.push("Current Draft and completion prevent only the selected shot from running until inputs change");
  assert.deepEqual(await page.evaluate(()=>{
    const node=document.createElement("main");
    node.className="react-flow__node";
    node.dataset.id="Five";
    node.innerHTML='<div data-stack-row><div id="five"></div></div><div data-stack-row><input data-parameter-name="model_id" value="original"><video></video></div>';
    document.body.append(node);
    const input=node.querySelector("input"), video=node.querySelector("video");
    const f=setup(node.querySelector("#five")), mode=f.el.querySelector(".hmb-seedance-shot__mode");
    let stamp=0;
    const publish=(n,rev,running)=>{
      const snapshot=f.snapshot(n,rev,f.calls.at(-1)?.request_id || "",running);
      snapshot.shot_manager.revision=++stamp;
      for(const row of snapshot.shot_manager.rows) row.locked=row.running;
      snapshot.shot_edit_fields=running.includes(n)?["model_id"]:[];
      snapshot.shot_edit_locks=running.map(id=>({channel_uuid:ids[1],shot_uuid:ids[id+1]}));
      f.handle.update(f.props(snapshot));
    };
    publish(1,1,[]);
    f.run(1);
    const immediate=[mode.disabled,f.list()];
    publish(1,1,[1]);
    const locked=input.inert;
    f.open(2);publish(2,2,[1]);
    mode.value="only";mode.dispatchEvent(new Event("change",{bubbles:true}));
    const during=[mode.disabled,mode.value,input.inert,f.list(),f.calls.length];
    for(const n of [2,3,4,5])f.run(n);
    publish(2,2,[1,2,3,4,5]);
    const all=[mode.disabled,input.inert,f.list(),f.calls.map(x=>x.action)];
    f.open(3);publish(3,3,[1,2,3,4,5]);
    const review=[f.active(),mode.disabled,input.inert];
    const leaving=[];
    for(const remaining of [[1,2,4,5],[2,4],[2],[]]){
      publish(3,3,remaining);
      leaving.push([mode.disabled,input.inert]);
    }
    const reused=input===node.querySelector("input") && video===node.querySelector("video") && input.value==="original";
    f.handle.cleanup();node.remove();
    return [immediate,locked,during,all,review,leaving,reused];
  }),[[true,[true,false,false,false,false]],true,[true,"shot",false,[true,false,false,false,false],2],
    [true,true,[true,true,true,true,true],["run","open","run","run","run","run"]],[3,true,true],
    [[true,false],[true,false],[true,false],[false,false]],true]);
  receipt.cases.push("Only cannot detach during any pending or active render. Five jobs share one native body with per-shot edit locks");
  assert.deepEqual(await page.evaluate(async ()=>{
    const f=a;
    f.open(1);
    const previous=f.calls.length;
    const retired=f.button(4,"run");
    f.handle.cleanup();
    f.deferred.at(-1).reject(new Error("disposed"));
    await Promise.resolve();
    f.handle.update(f.props(f.snapshot()));
    retired.click();
    for(let index=0;index<30;index++){
      const held=setup(one);
      held.open(3);
      held.handle.cleanup();
    }
    const residual=f.node.querySelectorAll(".hmb-generator-row,[data-generator-tail],.hmb-preflight-backdrop").length;
    b.run(3);
    b.handle.cleanup();
    return [previous===f.calls.length,residual,b.calls.length,document.querySelectorAll("[data-hmb-generator-stack]").length,
      f.node.querySelector("input").value];
  }),[true,0,2,0,"original"]);
  receipt.cases.push("Thirty remounts, no stale requests, detached controls or leftover UI changes");
  assert.deepEqual(await page.evaluate(async ()=>{
    const node=document.createElement("main");
    node.className="react-flow__node";node.dataset.id="Replies";
    node.innerHTML='<div data-stack-row><div></div></div><div data-stack-row><input value="original"></div>';
    document.body.append(node);
    const h=setup(node.querySelector("div > div"));
    const info=()=>h.el.querySelector(".hmb-seedance-shot__status").textContent;
    const result=[];
    for(const reply of [false,{ok:false},{success:false}]){
      h.open(2);h.open(3);h.deferred.at(-1).resolve(reply);await Promise.resolve();
      result.push([h.active(),h.list()[0],!!info()]);
    }
    const count=h.calls.length;
    h.open(2);
    const late=h.deferred.at(-1);
    h.update(2,2,h.calls.at(-1).request_id);
    h.open(3);late.resolve({success:false});await Promise.resolve();
    const pending=[h.active(),h.list()[0],!!info()];
    h.deferred.at(-1).resolve(undefined);await Promise.resolve();
    const waiting=h.list()[0];
    h.update(3,3,h.calls.at(-1).request_id);
    h.run(1);h.deferred.at(-1).resolve({ok:false});await Promise.resolve();
    h.run(1);
    const uncertain=[h.row(1).querySelector("[data-generator-status]").textContent,h.list(),h.calls.length-count];
    h.update(3,4,h.calls.at(-1).request_id,[1]);
    const accepted=[h.list(),info()];
    h.handle.update({...h.props(h.snapshot(3,5)),onChange:()=>false});
    h.open(4);await Promise.resolve();
    const sync=[h.active(),h.list()[0],!!info()];
    h.handle.cleanup();node.remove();
    return [result,count,pending,waiting,uncertain,accepted,sync];
  }),[Array(3).fill([1,false,true]),3,[3,true,false],true,
     ["접수 확인 필요",[true,false,false,false,true],3],[[true,false,false,false,true],""],[3,false,true]]);
  receipt.cases.push("Explicit negative replies release selection immediately, preserve unresolved runs and ignore stale failures");
  assert.deepEqual(await page.evaluate(async ()=>{
    const node=document.createElement("main");node.className="react-flow__node";node.dataset.id="ModeReply";
    node.innerHTML='<div data-stack-row><div></div></div><div data-stack-row><input value="original"></div>';
    document.body.append(node);
    const h=setup(node.querySelector("div > div"));
    const mode=h.el.querySelector(".hmb-seedance-shot__mode");
    const select=value=>{mode.value=value;mode.dispatchEvent(new Event("change",{bubbles:true}));};
    const props=(value,reply)=>({...h.props(value),onChange:()=>reply});
    const replies=[];
    let rev=2;
    for(const [from,want] of [[1,"only"],[0,"shot"]]){
      for(const reply of [false,Promise.resolve({ok:false}),{success:false}]){
        h.handle.update(props(h.snapshot(from,rev++),reply));
        select(want);
        await Promise.resolve();
        replies.push([mode.value,!!h.el.__hmbSeedancePendingShot,h.el.__hmbSeedanceShotChangeError]);
      }
    }
    let finish;
    h.handle.update(props(h.snapshot(1,rev++),new Promise(r=>finish=r)));
    select("only");h.update(0,rev++);finish(false);await Promise.resolve();
    const after=[mode.value,!!h.el.__hmbSeedancePendingShot];
    h.handle.cleanup();node.remove();
    return [replies,after];
  }),[["shot","shot","shot","only","only","only"].map(x=>[x,false,"샷 모드를 변경하지 못했습니다. 다시 선택하세요."]),["only",false]]);
  receipt.cases.push("Explicit refusal restores both mode choices and never overrides a later confirmed selection");
  assert.deepEqual(errors,[]);assert.equal(receipt.network,0);
  receipt.passed=true;
  console.log("PASS Generator action lifecycle",receipt.cases.length,"browser cases, offline");
}finally{
  await browser.close();
  const out=process.env.HMB_POPUP_REPORT_DIR || process.env.HMB_RUN_TEMP;
  if(out){fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,"preflight-modal-lifecycle.json"),JSON.stringify(receipt,null,2));}
}
