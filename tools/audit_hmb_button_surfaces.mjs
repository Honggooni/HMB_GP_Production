// Isolated DOM coverage of the installed widget modules. The fixture supplies
// the host callback contract only. No Electron bridge, provider, or live values.
import fs from "node:fs";
import path from "node:path";
import {createHash} from "node:crypto";
import {nativeTestBrowserPath,nativeTestPlaywright} from "../resources/tests/_hmb_native_editor_fixture.mjs";
import {variants} from "./audit_hmb_button_states.mjs";

const lib=process.env.HMB_BUTTON_LIBRARY;
const tmp=process.env.HMB_RUN_TEMP;
const inspect=process.env.HMB_BUTTON_INSPECT==="1";
const task=process.argv[2];
const sdk=JSON.parse(fs.readFileSync(path.join(tmp,"bindings.json")));
const manifest=JSON.parse(fs.readFileSync(path.join(lib,"griptape-nodes-library.json")));
const source=Object.fromEntries(manifest.widgets.map(w=>[w.name,fs.readFileSync(path.join(lib,w.path),"utf8")]));
const families={
  "14":["HMBColorLUTLibrary","HMBAgentLibrary","HMBFinishLookLibrary","HMBImageAssetLibrary","HMBImageBash","HMBImageGeneration","HMBImageLoader","HMBSeedanceGeneration","HMBAnalysisAgent","HMBSoundLibrary","HMBPromptLibrary","HMBVideoPickerLibrary"],
  "15":["HMBImageAssetLibrary","HMBImageLoader"],"16":["HMBVideoPickerLibrary"],
  "17":["HMBSoundLibrary"],"18":["HMBImageGeneration","HMBImageBash"],
  "19":["HMBAnalysisAgent","HMBFinishLookLibrary"],"20":["HMBPromptLibrary"],"21":["HMBAgentLibrary"],
  "22":["HMBSeedanceGeneration"],"23":["HMBColorLUTLibrary"]
};
families["24"]=families["14"];
families["24-more"]=families["14"];
families["24-edges"]=families["14"];
families["24-modal"]=families["14"];
families["24-media"]=families["14"];
families["24-selection"]=families["14"];
families["24-tree"]=families["14"];
families["24-compact"]=families["14"];
const rows=sdk.widgets.filter(r=>families[task].includes(r.node));
const guards={browser_http_blocked:0,websocket_blocked:0,downloads_blocked:0,dialogs_dismissed:0,blocked_subprocesses:sdk.guards.length};
const report={scope:"Installed widget default mounts with SDK-derived parameter payloads and synthetic host, one isolated Chromium. Trusted pointer = browser event receipt, not external success. Disabled probes = native DOM click() suppression or actionability block for pointer/inert locks. No provider or real user state.",
  guards,bindings:rows.map(r=>r.parameter),widget_sha256:Object.fromEntries([...new Set(rows.map(r=>r.name))].map(k=>[k,createHash("sha256").update(source[k]).digest("hex")])),cases:[]};
const browser=await nativeTestPlaywright().chromium.launch({headless:true,executablePath:nativeTestBrowserPath(),downloadsPath:tmp,
  args:["--disable-background-networking","--disable-sync","--disable-component-update","--mute-audio","--no-first-run","--disable-default-apps","--disable-client-side-phishing-detection","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND"]});
const context=await browser.newContext({viewport:{width:2160,height:1660},locale:"ko-KR",acceptDownloads:false,serviceWorkers:"block"});
await context.route("**/*",route=>{
  if(task==="24-media"&&route.request().url()==="http://127.0.0.1:8912/color.mp4"){
    guards.media_fulfilled_in_memory=(guards.media_fulfilled_in_memory||0)+1;
    const body=fs.readFileSync(path.join(tmp,"color.mp4"));
    return route.fulfill({contentType:"video/mp4",body,headers:{"access-control-allow-origin":"*","accept-ranges":"none"}});
  }
  if(/^http:\/\/127\.0\.0\.1:(8912\/images|7564\/workspace)\//.test(route.request().url())){
    guards.images_fulfilled_in_memory=(guards.images_fulfilled_in_memory||0)+1;
    return route.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="260"><rect width="400" height="260" fill="#7a9eb7"/></svg>'});
  }
  guards.browser_http_blocked++;return route.abort();
});
if(context.routeWebSocket)await context.routeWebSocket("**/*",socket=>{guards.websocket_blocked++;return socket.close();});
const short=e=>String(e.message??e).replace(/data:.+$/gm,"[module]").slice(0,145);
const configured=new WeakSet();
async function configure(page,row,variant) {
  page.setDefaultTimeout(1100);
  if(!configured.has(page)){
    configured.add(page);
    page.on("download",d=>{guards.downloads_blocked++;d.cancel().catch(()=>{});});
    page.on("dialog",d=>{guards.dialogs_dismissed++;d.dismiss().catch(()=>{});});
  }
  await page.setContent("<!doctype html><html><head><meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' data: blob:; style-src 'unsafe-inline'; img-src data: blob: http://127.0.0.1:8912 http://127.0.0.1:7564; media-src data: blob: "+(task==="24-media"?"http://127.0.0.1:8912/color.mp4":"")+"; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'\"><style>body{background:#222;color:white;margin:20px}.react-flow__node{width:1700px;min-height:940px;position:relative}.widget-container{width:100%;position:relative}</style></head><body><main class='react-flow'><div class='react-flow__node' data-id='node'><div data-parameter-name='param'><div class='widget-container'></div></div></div></main></body></html>");
  return page.evaluate(async({code,row,variant})=>{
    const widgets=document.querySelector(".widget-container"),node=widgets.closest(".react-flow__node");
    node.dataset.id=row.node;
    widgets.parentElement.dataset.parameterName=row.parameter;
    widgets.id="widget-"+row.parameter;
    const hits=[],calls=[],blocked=[],events=[];
    Object.defineProperty(navigator,"clipboard",{value:{writeText:async()=>{blocked.push("copy")},readText:async()=>""},configurable:true});
    window.open=()=>{blocked.push("popup");return null};
    window.showOpenFilePicker=window.showSaveFilePicker=window.showDirectoryPicker=async()=>{blocked.push("file");throw new DOMException("Offline","AbortError")};
    window.fetch=async()=>{blocked.push("fetch");throw new TypeError("Offline")};
    window.WebSocket=class {constructor(){blocked.push("websocket");throw new TypeError("Offline")}};
    window.alert=()=>{blocked.push("alert")};window.confirm=()=>{blocked.push("confirm");return false};window.prompt=()=>{blocked.push("prompt");return null};
    Object.defineProperty(navigator,"sendBeacon",{value:()=>{blocked.push("beacon");return false}});
    const parse=v=>{try{return JSON.parse(v)}catch{return v}};
    const command=(kind,v)=>{
      let x=parse(v);
      calls.push([kind,String(x?.action??x?.command?.action??x?.type??x?.op??"").slice(0,48)]);
      if(variant.catalog&&["catalog","select"].includes(x?.action)){
        const data=x.action==="select"?{name:x.name,project_id:x.project_id}:variant.catalog;
        queueMicrotask(()=>view.update({...props,value:{...variant.value,action_result:{request_id:x.request_id,ok:true,data}}}));
      }
      return Promise.resolve();
    };
    const props={value:variant.value,parameterName:row.parameter,nodeName:row.node,ui_options:row.options,
      syncedParameters:row.synced??{},syncedValues:row.synced??{},disabled:!!variant.disabled,
      onChange:v=>command("change",v),onCommand:v=>command("command",v)};
    if(variant.blob){
      const bytes=Uint8Array.from(atob(variant.blob),ch=>ch.charCodeAt(0));
      const url=URL.createObjectURL(new Blob([bytes],{type:"video/mp4"}));
      if(props.value.source)props.value.source.url=url;
      for(const v of props.value.videos||[])v.video_url=url;
    }
    const mod=await import(URL.createObjectURL(new Blob([code],{type:"text/javascript"})));
    if(variant.broker){
      const panel=document.createElement("div");
      panel.className="relative flex flex-col h-full px-3 pt-2 bg-card";
      panel.style.cssText="position:relative;width:600px;display:flex;flex-direction:column";
      panel.innerHTML='<div>HMBSeedanceGeneration</div><div><div data-parameter-name="model_id" style="display:flex;align-items:center;height:40px;width:600px"><label style="flex:1">Model</label><select style="width:200px;height:35px"><option selected>Seedance 2.5</option></select></div></div>';
      const slot=document.createElement("div");
      slot.className="native-slot flex-shrink-0 overflow-hidden";
      slot.append(widgets.parentElement);panel.append(slot);node.append(panel);
    }
    if(variant.nativeGenerate){
      const carrier=document.createElement("div");
      carrier.setAttribute("data-parameter-name","generate_image");
      carrier.dataset.paramNode=row.node;
      const trigger=document.createElement("button");
      trigger.dataset.syntheticNative="1";
      trigger.addEventListener("click",()=>command("mock-native",{action:"generate_image"}));
      carrier.append(trigger);node.append(carrier);
      if(variant.billing){
        const gallery=document.createElement("div");
        gallery.setAttribute("data-parameter-name","HMB_IMAGE_GENERATION_GALLERY");
        gallery.dataset.paramNode=row.node;
        const content=document.createElement("div");gallery.append(content);node.append(gallery);
        mod.default(content,{parameterName:"HMB_IMAGE_GENERATION_GALLERY",value:{kind:"gallery",images:[],jobs:[],gallery_revision:1,gallery_runtime_id:"a".repeat(32),billing:{mode:"manual",ready:false,projects:[{project_id:"showA",name:"Fixture A",episodes:["e201"]}],revision:1}},
          onChange:v=>command("billing",v)});
      }
    }
    if(variant.stack){
      const holder=document.createElement("div");
      holder.className="relative flex flex-col h-full text-sm bg-card";
      const top=document.createElement("div");
      top.dataset.stackRow="";top.style.height="274px";
      top.append(widgets.parentElement);holder.append(top);node.append(holder);
      const body=document.createElement("div");
      body.dataset.testid="node-body-scroll";body.innerHTML='<div data-stack-row><div data-parameter-name="model_id"><input value="Seedance 2.5"></div><div data-parameter-name="video_url"><video controls></video></div></div>';
      holder.append(body);
    }
    if (row.parameter==="HMB_SEEDANCE_SHOT_UI"){
      const outer=document.createElement("div"),inner=document.createElement("div");
      outer.dataset.parameterName="HMB_SEEDANCE_REFRESH_COMMAND";outer.append(inner);node.append(outer);
      mod.default(inner,{parameterName:"HMB_SEEDANCE_REFRESH_COMMAND",value:{schema:"hmb-seedance-refresh-command",version:1},
        onChange:v=>command("refresh-command",v)});
    }
    const mask="button,[role=button],[role=tab],[role=menuitem],input[type=button],input[type=submit],input[type=reset],input[type=image],summary";
    const select=el=>el?.closest?.(mask);
    document.addEventListener("click",e=>{const el=select(e.target);if(el)hits.push([el,e.isTrusted]);if(e.target.closest?.('a,input[type=file]')){e.preventDefault();blocked.push("chooser")}},true);
    document.addEventListener("submit",e=>{e.preventDefault();blocked.push("submit")},true);
    document.addEventListener("pointerdown",e=>{if(e.isTrusted)events.push(select(e.target))},true);
    let view;
    window.rebuild=()=>{
      view?.cleanup?.();
      for(const el of Array.from(document.body.children))if(el.localName!=="main"&&el.localName!=="script")el.remove();
      widgets.replaceChildren();
      view=mod.default(widgets,{...props,value:structuredClone(props.value)});
      if(variant.compact)mod.hmbSetImageAssetLibraryCompact(widgets,true);
      if(variant.selectRebind){
        const select=widgets.querySelector(".agent-rebind-panel select");
        if(select){
          select.selectedIndex=Math.max(0,select.options.length-1);
          select.dispatchEvent(new Event("change",{bubbles:true}));
        }
      }
      if(row.parameter==="HMB_PICKER_STATE"&&(variant.expandPicker||["outliner","expanded-no-scene"].includes(variant.name))){
        const toggle=widgets.querySelector('[data-picker-toggle-surface="header"]');
        if(!widgets.querySelector(".scene-load-bar"))toggle?.dispatchEvent(new MouseEvent("dblclick",{bubbles:true,cancelable:true}));
      }
      if(variant.previewFailure)mod.hmbShowPickerPreviewLoadFailure(widgets,"Synthetic failed video");
      if(variant.selectClip){
        const select=widgets.querySelector("[data-picker-concatenate-source]");
        if(select&&select.options.length>1){
          select.selectedIndex=select.options.length-1;
          select.dispatchEvent(new Event("change",{bubbles:true}));
        }
      }
    };
    window.rebuild();
    const normalize=s=>String(s||"").replace(/\s+/g," ").trim().replace(/[a-f0-9]{8}-[a-f0-9-]{25,}/gi,"ID")
      .replace(/hmb-image-bash-[\da-z]+-\d+-[\da-z]+/ig,"created-layer").slice(0,65);
    const indexed=()=>Array.from(document.querySelectorAll(mask)).filter(el=>el.getAttribute("role")!=="slider"&&!el.dataset.syntheticNative).map(el=>{
      const attrs=Array.from(el.attributes).filter(a=>a.name.startsWith("data-")&&!/^(data-(hmb-)?(state|id|disabled|waiting|busy|selected|revision|uuid|owner|active|current|loading|ready|enabled|locked|index|testid|runtime-instance-id))$/.test(a.name));
      const data=attrs.map(a=>a.name.slice(5)+(a.value&&!a.value.startsWith("{")?"="+normalize(a.value):"")).slice(0,3).join(":");
      const label=normalize(el.getAttribute("aria-label")||el.getAttribute("title")||el.textContent||el.value);
      const cls=normalize(el.id||el.className).split(/\s+/).filter(k=>!["nodrag","nowheel","nopan","active","is-active","selected","is-selected"].includes(k)).slice(0,2).join(".");
      const buttonRole=el.getAttribute("role")||el.localName;
      const key=buttonRole+":"+(data||cls||"_")+"|"+label;
      const style=getComputedStyle(el);
      const folded=el.closest("details:not([open])");
      const hidden=!!el.closest("[hidden]")||style.visibility==="hidden"||!el.getClientRects().length||
        (!!folded&&!folded.querySelector(":scope>summary")?.contains(el));
      const native=el.matches(":disabled");
      const disabled=native||!!el.closest('[aria-disabled="true"],[inert]')||style.pointerEvents==="none";
      return {el,key,state:hidden?"hidden":disabled?"disabled":"active",native};
    });
    const signature=()=>JSON.stringify(indexed().map(({key,state})=>[key,state]));
    window.inventory=()=>indexed().map(({el,...item})=>item);
    window.prepare=(key,state)=>{
      const t=indexed().find(r=>r.key===key&&r.state===state);
      if(!t)return null;
      window.probe={t,hit:hits.length,pointer:events.length,start:calls.length,denied:blocked.length,before:signature()};
      if(state==="disabled"&&t.native)t.el.click();
      return t.el;
    };
    window.outcome=()=>{
      const {t,hit,pointer,start,denied,before}=window.probe;
      return {
        trusted:hits.slice(hit).some(([el,real])=>real&&el===t.el),
        pointer:events.slice(pointer).some(el=>el===t.el),
        changed:signature()!==before,
        clicked:hits.slice(hit).some(([el])=>el===t.el),
        calls:calls.slice(start),mocks:blocked.slice(denied),
      };
    };
    window.retire=()=>view?.cleanup?.();
    return true;
  },{code:source[row.name],row,variant:variant.blob?{...variant,blob:fs.readFileSync(path.join(tmp,"color.mp4")).toString("base64")}:variant});
}

const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function run(row,v){
  const page=await context.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(short(e)));
  const record={node:row.node,parameter:row.parameter,scenario:v.name,errors,targets:[]};
  report.cases.push(record);
  try{
    await configure(page,row,v);
    await delay(v.settle||145);
    const register=async()=>{
      await page.locator("[data-asset-add]").first().click();
      await page.locator('[data-registration-field="image_name"]').fill("Offline sample");
      await page.locator('[data-registration-field="asset_id"]').fill("offline-asset-72");
      await page.locator("[data-registration-main]").selectOption({index:1});
      const openFolder=page.locator('[data-registration-folder-action=open]');
      if(await openFolder.isVisible())await openFolder.click();
      await page.locator('[data-registration-folder-action=enter]').first().click();
      await page.locator('[data-registration-folder-action=choose]').first().click();
      await delay(90);
      record.prerequisite="Opened registration, completed the two synthetic text fields, chose a type and a destination folder";
    };
    if(v.register)await register();
    if(v.clipChoice){
      const select=page.locator("[data-picker-concatenate-source]");
      const choices=await select.locator("option").count();
      record.choices=choices;
      if(choices>1)await select.selectOption({index:choices-1});
    }
    if(v.previewFailure)record.prerequisite="Synthetic failure supplied to the installed hmbShowPickerPreviewLoadFailure helper";
    const initial=await page.evaluate(()=>inventory());
    const match=v.match?new RegExp(v.match):null;
    if(match)record.target_filter=v.match;
    const dedup=items=>Array.from(new Map(items.filter(t=>!match||match.test(t.key)).map(t=>[t.key+"#"+t.state,t])).values());
    const list=dedup(initial);
    record.initial_instances=initial.length;
    if(inspect){
      let value=v.value;try{value=JSON.parse(value)}catch{}
      console.log(row.parameter,v.name,JSON.stringify(list.map(t=>t.state[0]+":"+t.key)));
      if(v.name==="base") console.log("FIELDS",Object.keys(value||{}).join(","));
      return;
    }
    const seen=new Set();
    let stale=false;
    for(const t of list){
      const id=t.key+"#"+t.state;
      if(seen.has(id))continue;
      seen.add(id);
      const target={id:t.key,state:t.state};
      record.targets.push(target);
      if(t.state==="hidden")continue;
      try{
        let handle;
        if(stale||t.dynamic){
          if((row.parameter==="HMB_SOUND_UI_STATE"&&t.dynamic)||row.parameter==="HMB_SEEDANCE_SHOT_UI"||v.name==="cleanup-review"||v.fresh){
            // Site-picker and outstanding Draft requests survive a same-page remount.
            await page.evaluate(()=>retire());
            await page.goto("about:blank");
            await configure(page,row,v);
          }else await page.evaluate(()=>rebuild());
          await delay(v.settle||95);
          if(v.register)await register();
          if(v.clipChoice&&record.choices>1)await page.locator("[data-picker-concatenate-source]").selectOption({index:record.choices-1});
          for(const prerequisite of t.steps??[]){
            const predecessor=await page.evaluateHandle(key=>prepare(key,"active"),prerequisite);
            try{await predecessor.asElement()?.click({timeout:550});await delay(80)}catch{}
            await predecessor.dispose();
          }
        }
        stale=t.state==="active"||!!t.dynamic;
        handle=await page.evaluateHandle(({key,state})=>prepare(key,state),t);
        if(!handle.asElement()){
          await handle.dispose();
          await delay(210);
          handle=await page.evaluateHandle(({key,state})=>prepare(key,state),t);
          if(!handle.asElement()){target.unavailable="remount";target.via=t.steps?.at(-1);await handle.dispose();continue;}
        }
        if(t.state==="active"){
          try{await handle.asElement().click({timeout:600})}
          catch(e){target.blocked=short(e).split("\n")[0];target.reason=String(e.message||"").split("\n").find(s=>/intercepts pointer|not visible|not stable|not attached/.test(s))?.trim().slice(0,120)}
        }
        if(t.state==="disabled"&&!t.native){
          target.probe="pointer";
          try{await handle.asElement().click({timeout:260})}
          catch(e){target.pointerBlocked=/intercepts pointer|is not enabled/.test(String(e.message));}
        }
        await delay(32);
        const result=await page.evaluate(()=>outcome());
        for(const [key,val] of Object.entries(result)){
          if(val===true||val?.length)target[key]=val;
        }
        if(t.state==="disabled")target.suppressed=!result.clicked&&!result.calls.length&&(t.native||!!target.pointerBlocked);
        if(t.state==="active"&&result.changed&&!v.disabled){
          const updated=dedup(await page.evaluate(()=>inventory()));
          for(const entry of updated)if(!seen.has(entry.key+"#"+entry.state)&&!list.some(k=>k.key===entry.key&&k.state===entry.state)){
            if(list.length<240)list.push({...entry,dynamic:true,steps:[...(t.steps||[]),t.key]});
            else record.inventory_limit=true;
          }
        }
        if(t.dynamic){target.dynamic=true;target.via=t.steps.at(-1)}
        await handle.dispose();
      }catch(e){target.error=short(e)}
    }
    await page.evaluate(()=>retire());
    const count=fn=>record.targets.filter(fn).length;
    console.log(record.parameter,v.name,"states",record.targets.length,"trusted",count(x=>x.trusted),"disabled",count(x=>x.suppressed),"hidden",count(x=>x.state==="hidden"),"misses",count(x=>x.state==="active"&&!x.trusted),"errors",errors.length);
  }catch(e){record.failure=short(e);console.log(row.parameter,v.name,record.failure)}
  finally{await page.close()}
}
try{
  for(const row of rows){
    for(const v of variants(row,task)){
      if(process.env.HMB_BUTTON_SCENARIO&&!process.env.HMB_BUTTON_SCENARIO.split(",").includes(v.name))continue;
      await run(row,v);
    }
  }
}finally{await browser.close()}
const tested=report.cases.flatMap(r=>r.targets);
const count=fn=>tested.filter(fn).length;
report.summary={cases:report.cases.length,states:tested.length,trusted:count(x=>x.trusted),pointer:count(x=>x.pointer),
  changed:count(x=>x.trusted&&x.changed),handlers:count(x=>x.trusted&&x.calls?.length),disabled:count(x=>x.state==="disabled"),
  suppressed:count(x=>x.suppressed),hidden:count(x=>x.state==="hidden"),active_unconfirmed:count(x=>x.state==="active"&&!x.trusted),
  errors:report.cases.reduce((n,c)=>n+c.errors.length+Number(!!c.failure),0)+count(x=>x.error)};
fs.writeFileSync(path.join(tmp,"result.json"),JSON.stringify(report));
console.log(JSON.stringify(report.summary));
