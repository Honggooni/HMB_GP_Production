// Used after the stock CGT fixture's setup inside HMB_RUN_TEMP.
// The stock regression remains independent of this two-page scenario.
import assert from "node:assert/strict";
export async function auditPaging(page,initial,errors,externalRequests){
 await page.evaluate(value=>{
   const base=window.catalog.tasks[0];
   window.catalog.tasks=Array.from({length:51},(_,i)=>{
     const id=crypto.randomUUID().toUpperCase();
     return {...base,task_id:id,identity:{...base.identity,task_id:id,entity_id:crypto.randomUUID().toUpperCase()},
       source_name:"e201s"+String(i+1).padStart(3,"0")+"c001__",episode:"e201"};
   });
   window.openGraph(value);
   window.paginationEvents=[];
   window.addEventListener("click",event=>{
     const button=event.target.closest("[data-hier-cgt-prev],[data-hier-cgt-next]");
     if(button)window.paginationEvents.push([button.hasAttribute("data-hier-cgt-next")?"next":"prev",event.isTrusted]);
   },true);
 },initial);
 const open=page.locator("[data-shot-add]").first(),next=page.locator("[data-hier-cgt-next]"),prev=page.locator("[data-hier-cgt-prev]");
 const rows=page.locator("[data-hier-cgt-task]");
 await open.click();
 await page.waitForFunction(()=>window.pending?.operation==="cgt_catalog");
 await page.evaluate(()=>window.finish());
 await page.locator("[data-hier-cgt-episode]").selectOption("e201");
 const sizes=[];
 async function checkPage(size,before,after){
   await rows.first().waitFor();
   sizes.push(await rows.count());
   assert.equal(sizes.at(-1),size);
   assert.equal(await prev.isDisabled(),before);
   assert.equal(await next.isDisabled(),after);
   const unavailable=before?prev:next;
   await unavailable.evaluate(el=>el.click());
   assert.equal(await rows.count(),size);
 }
 await checkPage(50,true,false);
 const first=await rows.first().getAttribute("data-hier-cgt-task");
 await next.click();
 await checkPage(1,false,true);
 assert.notEqual(await rows.first().getAttribute("data-hier-cgt-task"),first);
 await prev.click();
 await checkPage(50,true,false);
 assert.equal(await rows.first().getAttribute("data-hier-cgt-task"),first);
 const events=await page.evaluate(()=>window.paginationEvents);
 assert.deepEqual(events,[["next",true],["prev",true]]);
 await page.locator("[data-hier-cancel]").last().click();
 assert.equal(await page.evaluate(()=>window.commits.length),0);
 assert.deepEqual(errors,[]);
 assert.deepEqual(externalRequests,[]);
 console.log(JSON.stringify({status:"PASS",sizes,events,disabled_suppressed:3,externalRequests,commits:0}));
}
