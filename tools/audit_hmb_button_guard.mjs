// Restrict the targeted browser fixtures to their own in-memory loopback servers.
// Scripts may further intercept requests with page.route for synthetic images.
import {Server} from "node:net";
import fs from "node:fs";
import path from "node:path";
import {nativeTestPlaywright} from "../resources/tests/_hmb_native_editor_fixture.mjs";
const addresses=new Set();
const controls=new Map();
const observe=process.env.HMB_OBSERVE_BUTTON_CLICKS==="1";
if(observe)process.once("exit",()=>{
  fs.writeFileSync(path.join(process.env.HMB_RUN_TEMP,"fixture-clicks.json"),JSON.stringify([...controls.values()]));
});
const listen=Server.prototype.listen;
Server.prototype.listen=function(...args){
  this.once("listening",()=>{
    const a=this.address();
    if(a&&typeof a==="object"&&["127.0.0.1","::1"].includes(a.address)){
      addresses.add(a.port);
      this.once("close",()=>addresses.delete(a.port));
    }
  });
  return listen.apply(this,args);
};
const chromium=nativeTestPlaywright().chromium;
const launch=chromium.launch.bind(chromium);
chromium.launch=async options=>{
  const flags=["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
    "--disable-component-update","--disable-sync","--disable-default-apps","--mute-audio"];
  const browser=await launch({...options,headless:true,args:[...(options?.args||[]),...flags]});
  const newContext=browser.newContext.bind(browser);
  browser.newContext=async options=>{
    const context=await newContext({...options,acceptDownloads:false,serviceWorkers:"block"});
    if(observe){
      await context.exposeBinding("__recordFixtureButton",(_,name,trusted)=>{
        const row=controls.get(name)||{name,trusted:0,scripted:0};
        if(trusted)row.trusted++;else row.scripted++;
        controls.set(name,row);
      });
      const listenForClicks=()=>{
        if(document.__observedFixtureBody===document.body&&document.body)return;
        document.__observedFixtureBody=document.body;
        if(window.__installedButtonListener)window.removeEventListener("click",window.__installedButtonListener,true);
        window.__installedButtonListener=event=>{
          const el=event.composedPath().find(x=>x.matches?.("button,[role=button],[role=tab],[role=menuitem],summary"));
          if(!el)return;
          const names=Array.from(el.attributes).filter(a=>a.name.startsWith("data-")).map(a=>{
            const literal=/^data-(action|picker-tool-action|picker-tool-tab|view|role|cut-tab|hmb-seedance-final-target)$/.test(a.name)&&/^[\w-]{1,40}$/.test(a.value);
            return a.name+(literal?"="+a.value:"");
          });
          const name=names.slice(0,3).join(":")||el.id||el.classList[0]||el.localName;
          window.__recordFixtureButton(name.slice(0,100),event.isTrusted).catch(()=>{});
        };
        window.addEventListener("click",window.__installedButtonListener,true);
      };
      await context.addInitScript(listenForClicks);
      context.on("page",page=>{
        const set=page.setContent.bind(page);
        page.setContent=async(...args)=>{
          await set(...args);
          await page.evaluate(listenForClicks);
        };
      });
    }
    await context.route("**/*",route=>{
      const u=new URL(route.request().url());
      return u.protocol==="http:"&&["127.0.0.1","[::1]"].includes(u.hostname)&&addresses.has(Number(u.port))?
        route.continue():route.abort();
    });
    if(context.routeWebSocket)await context.routeWebSocket("**/*",socket=>socket.close());
    return context;
  };
  return browser;
};
