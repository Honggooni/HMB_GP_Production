import assert from "node:assert/strict";
import fs from "node:fs";
import { nativeTestBrowserPath, nativeTestPlaywright } from "./_hmb_native_editor_fixture.mjs";

// Exercise the browser's real textarea parser and maxlength replacement rules.
const source = fs.readFileSync(new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js", import.meta.url), "utf8");
const browser = await nativeTestPlaywright().chromium.launch({
  executablePath: nativeTestBrowserPath(), headless: true,
});
try {
  const page = await browser.newPage();
  await page.route("**/*", route => route.abort());
  await page.evaluate(async source => {
    const url = URL.createObjectURL(new Blob([source, "\nexport {textField};"], {type: "text/javascript"}));
    try {
      const widget = await import(url);
      window.promptWidget = widget;
      window.reopen = value => {
        const state = widget.normalizeState({text: {SCENE_CONTEXT: value}});
        document.body.innerHTML = widget.textField("SCENE_CONTEXT", "장면", value, "", state, false);
      };
    } finally {
      URL.revokeObjectURL(url);
    }
  }, source);
  const field = page.locator('textarea[data-text-key="SCENE_CONTEXT"]');
  for (const value of ["\n첫 줄 & <대사>", "가".repeat(6000), "\n" + "가".repeat(6500)]) {
    await page.evaluate(value => window.reopen(value), value);
    assert.equal(await field.inputValue(), value);
    assert.equal(await field.evaluate(t => t.maxLength), Math.max(6000, value.length));
    await field.evaluate(t => { t.focus(); t.setSelectionRange(2, 4); });
    await page.keyboard.insertText("교체");
    const changed = value.slice(0, 2) + "교체" + value.slice(4);
    assert.equal(await field.inputValue(), changed);
    await page.evaluate(value => window.reopen(value), changed);
    assert.equal(await field.inputValue(), changed);
  }
  // A Picker deselection and an immediate Run can arrive in the same browser
  // task, before either queued paint. Observe what the host receives at Run.
  for (const action of ["shortcut", "blur", "mixed", "timer"]) {
    const result = await page.evaluate(async action => {
      const widget = window.promptWidget;
      document.body.innerHTML = '<div id="host" style="width:1600px;height:1750px"></div><button>Run</button>';
      const host = document.getElementById("host"), run = host.nextElementSibling;
      const rows = Array.from({length: 10}, (_, i) => ({
        slot: i + 1, label: "Image " + i, present: true, asset_source_uid: "image-" + i,
        asset_managed: true, asset_verified: true, asset_source_kind: "project",
      }));
      const writes = [];
      const props = count => ({
        value: JSON.stringify(widget.normalizeState({
          source_sync_revision: count === 10 ? 76 : 81, ui_edit_revision: 90,
          text: {SCENE_CONTEXT: "기존 문장"}, images: rows.slice(0, count),
          image_asset: {enabled: true, order_managed: true, selected_assets: count,
            verified_assets: count, ordered_source_uids: rows.slice(0, count).map(row => row.asset_source_uid)},
        })),
        onChange: value => writes.push(JSON.parse(value)),
      });
      const controller = widget.default(host, props(10));
      try {
        controller.update(props(9));
        const staged = Boolean(host.__hmbPromptLibrarySourcePropsApply);
        if (action === "mixed") host.querySelector("[data-frame-range-toggle]").click();
        const entry = host.querySelector("[data-text-key=SCENE_CONTEXT]");
        entry.focus();
        entry.value = "마지막 입력 @image1";
        entry.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertText"}));
        if (action === "blur") run.focus();
        if (action !== "timer") {
          entry.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", ctrlKey: true, bubbles: true}));
          run.click();
        }
        const atRun = writes.length;
        await new Promise(resolve => setTimeout(resolve, 320));
        const [sent] = writes;
        return {staged, atRun, total: writes.length, revision: sent?.source_sync_revision,
          text: sent?.text.SCENE_CONTEXT, sources: sent?.images.map(row => row.asset_source_uid),
          range: sent?.images[0].frame_range_intent.enabled};
      } finally {
        controller.cleanup();
      }
    }, action);
    assert.deepEqual(result, {staged: true, atRun: action === "timer" ? 0 : 1, total: 1,
      revision: 81, text: "마지막 입력 @image1",
      sources: Array.from({length: 9}, (_, i) => "image-" + i), range: action === "mixed"}, action);
  }
  console.log("PASS prompt reopen, leading newline, selection replacement and Picker updates at Run");
} finally {
  await browser.close();
}
