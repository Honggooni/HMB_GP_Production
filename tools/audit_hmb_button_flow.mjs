// Isolated HMB Flow map. Prevent the close request from reaching any native host.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {nativeTestBrowserPath,nativeTestPlaywright} from "../resources/tests/_hmb_native_editor_fixture.mjs";
const html=fs.readFileSync(path.join(process.env.HMB_TEST_LIBRARY_ROOT,"resources/editor/hmb-flow-map.html"),"utf8");
const browser=await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(),headless:true});
try{
  const page=await browser.newPage({viewport:{width:1440,height:860}}),errors=[],requests=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.route("**/*",r=>{requests.push(r.request().resourceType());return r.abort()});
  await page.setContent(html);
  const setup=await page.evaluate(()=>{
    window.hits=[];
    window.closes=0;
    window.addEventListener("hmb-flow-close",e=>{e.preventDefault();window.closes++});
    window.addEventListener("click",e=>{
      const el=e.target.closest("button");
      if(el)window.hits.push([el.getAttribute("aria-label")||el.textContent,e.isTrusted]);
    },true);
    const shots=["a","b","c","d","e"].map(uuid=>({uuid,label:"Shot "+uuid.toUpperCase(),busy:uuid==="b"}));
    const instances=["image","prompt","generator"].map(kind=>({kind,id:kind}));
    const graph={
      shots,instances,
      slots:shots.flatMap(({uuid:shot})=>instances.map(({id:instance})=>({shot,instance}))),
      edges:shots.map(({uuid:shot})=>({id:"link",shot,from:"image",to:"generator",mediaSupply:true,observed:true})),
    };
    window.graph=graph;
    return window.HMBFlowPreview.connectLive(graph);
  });
  assert.ok(setup);
  const pins=page.locator(".picPins button");
  assert.equal(await pins.count(),6);
  const filters=[];
  for(const n of [1,2,3,4,5,0]){
    await pins.nth(n).click();
    const expected=n?String.fromCharCode(96+n):null;
    assert.equal(await page.evaluate(()=>window.HMBFlowPicture.getFilter()),expected);
    assert.equal(await pins.nth(n).getAttribute("aria-pressed"),"true");
    filters.push(expected);
  }
  await page.evaluate(()=>{
    window.graph.slots=window.graph.slots.filter(r=>r.shot!=="e");
    window.graph.edges=window.graph.edges.filter(r=>r.shot!=="e");
    window.HMBFlowPreview.connectLive(window.graph);
  });
  assert.ok(await pins.nth(5).isDisabled());
  await pins.nth(5).evaluate(el=>el.click());
  await page.locator(".picClose").click();
  const {hits,closes}=await page.evaluate(()=>({hits:window.hits,closes:window.closes}));
  assert.equal(closes,1);
  assert.equal(hits.length,7);
  assert.ok(hits.every(([,trusted])=>trusted));
  assert.deepEqual(errors,[]);
  assert.deepEqual(requests,[]);
  console.log(JSON.stringify({status:"PASS",hits,filters,disabled_suppressed:1,close_intercepted:closes,external_requests:requests.length}));
}finally{await browser.close()}
