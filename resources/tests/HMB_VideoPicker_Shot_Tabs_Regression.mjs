import assert from "node:assert/strict";
import fs from "node:fs";
import {nativeTestBrowserPath, nativeTestPlaywright} from "./_hmb_native_editor_fixture.mjs";

const read = file => fs.readFileSync(new URL(file, import.meta.url), "utf8");
const source = read("../../widgets/HMBVideoPickerLibraryWidget_v032.js");
const flow = read("../editor/hmb-flow-map.html");
const palette = flow.match(/const colors=\[([^\]]+)\]/)[1].match(/#[0-9A-F]{6}/g);
assert.equal(palette.length, 5);
const browser = await nativeTestPlaywright().chromium.launch({executablePath:nativeTestBrowserPath(),headless:true});
try {
  const page = await browser.newPage({viewport:{width:1600,height:1200}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("http*/**", route => route.abort());
  await page.setContent('<style>body{margin:0;background:#111}#host{width:1400px;min-height:1100px}</style><div id="host"></div>');
  await page.evaluate(async source => {
    const url = URL.createObjectURL(new Blob([source], {type:"text/javascript"}));
    const picker = window.picker = await import(url);
    URL.revokeObjectURL(url);
    const host = document.getElementById("host");
    window.publications = [];
    window.controller = picker.default(host, {value:{language:"ko",runtime_instance_id:"picker-tabs",state_writer:"python",state_revision:1},
      onChange: v => window.publications.push(v)});
  }, source);
  assert.equal(await page.locator("[data-picker-shot-row]").count(), 1);
  assert.equal(await page.locator("[data-picker-vacant]").count(), 0);
  await page.locator('[data-picker-toggle-surface="header"]').dispatchEvent("dblclick");
  const strip = page.locator('.right-stack .picker-shot-tabs[data-picker-shot-tabs][data-picker-shot-layout="expanded"]');
  await strip.waitFor({timeout:5000});
  const numbers = ["01","02","03","04","05"];
  assert.deepEqual(await strip.locator(".picker-shot-number").allTextContents(), numbers);
  assert.equal(await strip.locator("[data-picker-shot-activate]").count(), 1);
  assert.equal(await strip.locator("[data-picker-vacant]:disabled").count(), 4);
  assert.equal(await strip.evaluate(el => new Set(Array.from(el.children, b=>b.offsetTop)).size), 1);
  const results = await strip.evaluate(tabs => {
    const root = document.createElement("div");
    root.className = "hmbvp";
    document.body.appendChild(root);
    const live = tabs.cloneNode(true);
    root.appendChild(live);
    const clicks = [];
    window.picker.hmbInstallVideoPickerShotWorkspaceDelegation(root, {
      activate: (_, item) => clicks.push(item.dataset.pickerShotActivate),
    });
    const uid = n => "11111111-1111-4111-8111-00000000000" + n;
    const rows = [];
    for (const count of [1,2,3,4,5,3,1]) {
      // Exercise narrow and wide sidebars as real shots replace vacant positions.
      const width = [260,280,320,360,420,480,700][rows.length];
      live.style.width = width + "px";
      const shots = Array.from({length:count}, (_,i)=>({shot_uuid:uid(i+1),name:"Shot "+(i+1),number:i+1}));
      const state = {
        language: rows.length === 6 ? "en" : "ko",
        channel_uuid:"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",shot_publisher_instance_uuid:"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        active_picker_shot_uuid:uid(count),shot_uuid:uid(count),shot_number:count,shot_selections:shots,
        picker_shots:shots.map(s=>({...s,workspace_uuid:s.shot_uuid,bound_shot_uuid:s.shot_uuid})),
      };
      window.picker.hmbPatchVideoPickerShotWorkspace(root, state);
      const children = Array.from(live.children);
      window.picker.hmbPatchVideoPickerShotWorkspace(root, state);
      const buttons = Array.from(live.querySelectorAll("button"));
      const centered = buttons.every((button,i) => {
        const cell = children[i].getBoundingClientRect(), b = button.getBoundingClientRect();
        const label = button.querySelector(".picker-shot-number").getBoundingClientRect();
        const sameCenter = r => Math.abs(r.x+r.width/2-cell.x-cell.width/2)<1
          && Math.abs(r.y+r.height/2-cell.y-cell.height/2)<1;
        return label.width>0 && label.height>0 && sameCenter(b) && sameCenter(label)
          && label.width<=b.width && label.height<=b.height;
      });
      clicks.length=0;
      buttons.forEach(b=>b.click());
      rows.push({
        count, width, centered, numbers:buttons.map(b=>b.querySelector(".picker-shot-number").textContent),
        disabled: buttons.map(b=>b.disabled),
        active: buttons.map(b=>b.getAttribute("aria-pressed")==="true"),
        mounted: live.querySelectorAll("[data-picker-shot-row]").length,
        clicks:[...clicks], expected:shots.map(s=>s.shot_uuid),
        dots:buttons.map(b=>getComputedStyle(b.querySelector(".picker-shot-number"),"::before").backgroundColor),
        reused:children.every((child,i)=>live.children[i]===child),
        vacantTitle:live.querySelector("[data-picker-vacant]")?.title,
      });
    }
    root.remove();
    return rows;
  });
  const rgb = hex => "rgb(" + hex.slice(1).match(/../g).map(x=>parseInt(x,16)).join(", ") + ")";
  for (const row of results) {
    assert.deepEqual(row.numbers, numbers);
    assert.ok(row.centered, "Center each number and dot in its shot tab at " + row.width);
    assert.equal(row.mounted, row.count);
    assert.deepEqual(row.disabled, numbers.map(n=>Number(n)>row.count));
    assert.deepEqual(row.active, numbers.map(n=>Number(n)===row.count));
    assert.deepEqual(row.dots, palette.map((hex,i)=>rgb(i<row.count ? hex : "#687475")));
    assert.deepEqual(row.clicks,row.expected);
    assert.ok(row.reused);
  }
  assert.match(results[0].vacantTitle,/미사용/);
  assert.match(results.at(-1).vacantTitle,/Not in use/);
  assert.deepEqual(errors,[]);
  console.log("PASS Picker five slots: Only, 1→5→3→1, Flow colors, disabled placeholders, identity, navigation, language");
} finally {
  await browser.close();
}
