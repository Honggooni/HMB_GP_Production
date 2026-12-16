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
  console.log("PASS prompt reopen, leading newline and selection replacement");
} finally {
  await browser.close();
}
