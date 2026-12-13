// Run with node. No browser, SDK or host globals.
import assert from "node:assert/strict";
import {attachHmbPanel} from "../../tools/hmb_panel_host.mjs";

const slot = () => ({clears:0, replaceChildren(){ this.clears++; }});
const owner = Symbol.for("hmb.panel.owner.v1");
const key = {id:"피커 1", field:"샷"};
const view = slot(), other = slot(), sent = [], updates = [];
const abort = new AbortController();
const options = {...key, value:false, signal:abort.signal, emit:e => {
  sent.push(e);
  if (e.kind === "command") view[owner].update({...key, value:0, sequence:0});
}};
let disposed = 0, first;
const panel = attachHmbPanel((slot, props) => {
  first = props;
  props.onCommand("열기", 1);
  return {
    update(next) {
      if (next.value === "실패") throw Error("거부");
      if (next.value === "재진입") {
        slot[owner].update({...key, value:25, sequence:9});
        throw Error("늦은 오류");
      }
      updates.push(next);
      next.value = "수신 측 변경";
    },
    cleanup() { disposed++; props.onChange("닫힘"); },
  };
},view,options);
assert.equal(first.value,false);
assert.deepEqual(sent,[{...key,kind:"command",value:"열기",args:["열기",1]}]);
assert.equal(updates.length,1);
assert.equal(panel.update({...key,value:1,sequence:0}),false);
for (const e of [{id:"다른 창",value:""}, {field:"다른 값",value:false},
  {sequence:1}, {value:1, sequence:-1}, {value:1, sequence:2.5}]) {
  assert.equal(panel.update({...key,...e}),false);
}
let value;
const side = attachHmbPanel(() => ({update:p => { value=p.value; }}),other,{...key, emit(){}});
const seen = [];
for (const [i,v] of [0,"",false,null,{}].entries()) {
  assert.equal(panel.update({...key,value:v,sequence:i+1}),true);
  assert.equal(side.update({...key,value:v,sequence:i}),true);
  seen.push(value);
}
assert.deepEqual(seen,[0,"",false,null,{}]);
assert.throws(()=>panel.update({...key,sequence:6,value:"실패"}),/거부/);
assert.equal(panel.update({...key,sequence:6,disabled:true,options:{color:"blue"}}),true);
assert.deepEqual(updates.at(-1).ui_options,{color:"blue"});
assert.equal(updates.at(-1).disabled,true);
assert.throws(()=>panel.update({...key,sequence:7,value:"재진입"}),/늦은 오류/);
assert.equal(panel.update({...key,sequence:8,value:12}),false);
assert.equal(panel.update({...key,sequence:10,disabled:false}),true);
let last;
const again = attachHmbPanel((_,p)=>({update:n=>{last=n;},cleanup:()=>disposed++}),view,options);
assert.equal(disposed,1);
panel.dispose();
first.onCommand("열기");
assert.equal(sent.length,1);
assert.equal(panel.update({...key,value:1}),false);
assert.equal(again.update({...key,value:0,sequence:0}),true);
assert.equal(again.update({...key,disabled:true}),true);
assert.equal(last.value,0);
abort.abort();
again.dispose();
assert.equal(disposed,2);
assert.equal(view.clears,2);
assert.equal(other.clears,0);
assert.equal(again.update({...key,value:5}),false);
assert.throws(()=>attachHmbPanel(()=>assert.fail("호출 금지"),view,options),{name:"AbortError"});
assert.throws(()=>attachHmbPanel(()=>({cleanup:()=>disposed++}),view,{...key,emit(){}}),TypeError);
assert.equal(disposed,3);
assert.equal(view[owner],undefined);
const early = new AbortController();
attachHmbPanel(()=>{early.abort();return {update(){},cleanup:()=>disposed++};},
  view,{...key,signal:early.signal,emit(){}});
assert.equal(disposed,4);
assert.equal(view[owner],undefined);
side.dispose();
assert.equal(other.clears,1);
console.log("독립 패널 호스트 통과 · 초기 응답, 격리, 순서, 오류 복원, 교체 및 중단");
