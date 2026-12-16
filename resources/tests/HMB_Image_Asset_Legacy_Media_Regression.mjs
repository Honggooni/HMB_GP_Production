import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import path from "node:path";

const widget = await import(process.env.HMB_IMAGE_ASSET_TEST_ROOT
  ? pathToFileURL(path.join(process.env.HMB_IMAGE_ASSET_TEST_ROOT, "widgets", "HMBImageAssetLibraryWidget.js"))
  : new URL("../../widgets/HMBImageAssetLibraryWidget.js", import.meta.url));

const assets = Array.from({ length: 4 }, (_, index) => ({
  asset_library_id: `import:${index}`, source_uid: `import:${index}`, source_kind: "user",
  asset_id: `fixture-${index}`, image_name: `fixture-${index}`,
  import_index: index + 1, selected: true, selection_order: index + 1,
  path: `{project_dir}/staticfiles/fixture-${index}.png`, media_ref_kind: "artifact",
  import_thumbnail_failed: true,
}));
for (const language of ["ko", "en"]) {
  const state = widget.hmbNormalizeImageAssetState({ language, selected_source_view: "user", assets });
  const status = { textContent: "", setAttribute() {} };
  const container = { querySelector: () => status };
  for (const [message, translated] of [
    ["ImageAsset project read is still pending.", /이미지 정보를 읽고/],
    ["HMB editor consolidation is updating this flow. Retry after it finishes; no render was started.", /노드 연결을 복원/],
    ["ValueError: The external IMAGE_IMPORT_IN payload is no longer available.", /원본 이미지/],
    ["The selected ImageAsset project is no longer available in this catalog.", /프로젝트를 다시 연결/],
    ["Error: Image library connection changed.", /라이브러리 연결/],
    ["폴더를 확인하세요.", /폴더를 확인하세요/],
  ]) {
    const failed = { ...state, error: message };
    widget.hmbApplyCgtWorkStartNotice(container, failed);
    if (language === "ko") assert.match(status.textContent, translated);
    else assert.equal(status.textContent, message);
    const text = status.textContent;
    status.textContent = "";
    widget.hmbShowImageAssetTransportError(container, new Error(message), failed);
    assert.equal(status.textContent, text);
    assert.equal(failed.error, message);
  }
  state.shot_routing.shots[0].selected_source_uids = assets.map(asset => asset.source_uid);
  for (const markup of [
    widget.hmbRenderImageAssetGrid(state).markup,
    widget.hmbRenderImageAssetCompactSummary(state),
  ]) {
    assert.equal(markup.match(/data-thumbnail-failed="true"/g)?.length, 4);
    assert.doesNotMatch(markup, /hmb-image-leaf-loader/);
    assert.match(markup, language === "ko" ? /연결된 원본 이미지/ : /connected source image/);
  }
  const ready = widget.hmbNormalizeImageAssetState({ ...state, assets: assets.map(asset => ({
    ...asset, media_ref_kind: "path", path: `X:/fixture/${asset.image_name}.png`,
    thumbnail_url: `https://example.invalid/${asset.image_name}.webp`,
  })) });
  assert.deepEqual(ready.assets.map(asset => asset.source_uid), assets.map(asset => asset.source_uid));
  for (const markup of [
    widget.hmbRenderImageAssetGrid(ready).markup,
    widget.hmbRenderImageAssetCompactSummary(ready),
  ]) {
    assert.doesNotMatch(markup, /data-thumbnail-failed="true"|hmb-image-leaf-loader/);
    assert.equal(markup.match(/\.webp/g)?.length, 4);
  }
}
console.log("ImageAsset legacy import failure and restored previews (KO/EN, grid + compact): PASS");
