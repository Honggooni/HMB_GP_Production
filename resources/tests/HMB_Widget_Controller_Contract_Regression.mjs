import assert from "node:assert/strict";
import fs from "node:fs";

const videoPath = new URL("../../widgets/HMBVideoPickerLibraryWidget_v032.js", import.meta.url);
const commandPath = new URL("../../widgets/HMBVideoPickerCommandBridgeWidget_v032.js", import.meta.url);
const promptPath = new URL("../../widgets/HMBPromptLibraryScopedBindingWidget.js", import.meta.url);
const agentPath = new URL("../../widgets/HMBAgentLibraryWidget.js", import.meta.url);
const assetPath = new URL("../../widgets/HMBImageAssetLibraryWidget.js", import.meta.url);
const seedancePath = new URL("../../widgets/HMBSeedanceGenerationWidget.js", import.meta.url);
const videoSource = fs.readFileSync(videoPath, "utf8");
const commandSource = fs.readFileSync(commandPath, "utf8");
const promptSource = fs.readFileSync(promptPath, "utf8").replace(/\r\n?/g, "\n");
const agentSource = fs.readFileSync(agentPath, "utf8");
const assetSource = fs.readFileSync(assetPath, "utf8");
const seedanceSource = fs.readFileSync(seedancePath, "utf8");
const pickerModule = await import(videoPath);
const assetModule = await import(assetPath);
const promptModule = await import(promptPath);
const agentModule = await import(agentPath);

for (const [name, module, root] of [
  ["VideoPicker", pickerModule, ".hmbvp"],
  ["PromptLibrary", promptModule, ".hmb-dashboard"],
  ["AgentLibrary", agentModule, ".hmb-agent-dashboard"],
  ["ImageAssetLibrary", assetModule, ".hmb-image-assets"],
]) {
  const scoped = module.hmbScopeWidgetCss(
    `.panel,.panel-title,.warnings{color:red}@media(max-width:900px){.app-header,.header-actions{display:none}}${root} .owned{display:block}${root}-clip{overflow:hidden}`,
    root,
  );
  assert.ok(scoped.includes(`${root} .panel,${root} .panel-title,${root} .warnings{`), `${name} must scope generic selectors.`);
  assert.ok(scoped.includes(`@media(max-width:900px){${root} .app-header,${root} .header-actions{`), `${name} must scope selectors inside at-rules.`);
  assert.ok(!scoped.includes(`${root} ${root} .owned`), `${name} must not double-scope selectors already owned by its root.`);
  assert.ok(scoped.includes(`${root} ${root}-clip{`), `${name} must scope similarly named sibling classes instead of mistaking them for its exact root token.`);
}

const actualScopedStyles = [
  ["VideoPicker", videoSource, pickerModule, ".hmbvp"],
  ["PromptLibrary", promptSource, promptModule, ".hmb-dashboard"],
  ["AgentLibrary", agentSource, agentModule, ".hmb-agent-dashboard"],
  ["ImageAssetLibrary", assetSource, assetModule, ".hmb-image-assets"],
].map(([name, source, module, root]) => {
  const rawStyle = (source.match(/<style>([\s\S]*?)<\/style>/)?.[1] || "")
    .replace(/\$\{[\s\S]*?\}/g, "0");
  assert.ok(rawStyle, `${name} must expose its rendered stylesheet to the scope regression.`);
  const scopedStyle = module.hmbScopeWidgetCss(rawStyle, root);
  assert.doesNotMatch(
    scopedStyle,
    /(^|[{}])\s*\.(?:app-header|header-actions|settings-grid|panel|panel-title|warnings|topbar|layout|workspace|statusbar|status)(?=[\s.#:[>,{])/m,
    `${name}'s actual rendered CSS must contain zero unscoped generic selectors, including nested at-rules.`,
  );
  const exactRootToken = new RegExp(`${root.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`);
  for (const match of scopedStyle.matchAll(/(^|[{}])\s*([^{}]+?)\{/gm)) {
    const header = String(match[2] || "").trim();
    if (!header || header.startsWith("@")) continue;
    for (const selector of header.split(",")) {
      assert.match(selector, exactRootToken, `${name} rendered an unscoped selector: ${selector.trim()}`);
    }
  }
  return scopedStyle;
});
const unsafeMountOrderSelector = /(^|[{}])\s*\.(?:app-header|header-actions|settings-grid|panel|panel-title|warnings|topbar|layout|workspace|statusbar|status)(?=[\s.#:[>,{])/m;
assert.doesNotMatch(actualScopedStyles.join("\n"), unsafeMountOrderSelector, "Forward widget mount order must keep all generic selectors isolated.");
assert.doesNotMatch([...actualScopedStyles].reverse().join("\n"), unsafeMountOrderSelector, "Reverse widget mount order must keep all generic selectors isolated.");

const markerCatalogProbe = {
  character: [
    { name: "Red", rgb: [1, 0, 0] },
    { name: "Green", rgb: [0, 1, 0] },
    { name: "Blue", rgb: [0, 0, 1] },
  ],
  background: [
    { name: "Sky Blue", rgb: [0.36, 0.72, 1] },
    { name: "Direction Checker", pattern: "direction_checker" },
  ],
};
assert.equal(pickerModule.hmbPickerMarkerAllowsRepeat("Sky Blue", markerCatalogProbe), true);
assert.equal(pickerModule.hmbPickerMarkerAllowsRepeat("Direction Checker", markerCatalogProbe), true);
assert.equal(pickerModule.hmbPickerMarkerAllowsRepeat("Red", markerCatalogProbe), true);
assert.equal(pickerModule.hmbPickerMarkerAllowsRepeat("Unknown Marker", markerCatalogProbe), false);
assert.equal(
  pickerModule.hmbPickerColorStyle("Green", markerCatalogProbe),
  "background:rgb(0,255,0)",
);
assert.equal(
  pickerModule.hmbPickerColorStyle("Blue", markerCatalogProbe),
  "background:rgb(0,0,255)",
);
const directionCheckerStyle = pickerModule.hmbPickerColorStyle("Direction Checker", markerCatalogProbe);
assert.match(directionCheckerStyle, /background-color:#000/);
assert.match(directionCheckerStyle, /#fff/);
assert.doesNotMatch(directionCheckerStyle, /#111|#f5f5f5/);
const paletteGroups = pickerModule.hmbPickerPaletteGroups({
  character: [
    "Red", "Green", "Blue", "Yellow", "Orange", "Purple", "Pink",
  ].map((name) => ({ name, kind: "solid" })),
  background: [
    "Sky Blue", "Mint", "Beige",
  ].map((name) => ({ name, kind: "solid" })).concat([
    "Direction Checker", "Sky Grid", "Floor Grid", "Position Pattern",
  ].map((name) => ({ name, kind: "pattern" }))),
});
assert.deepEqual(paletteGroups.actor, [
  "Red", "Green", "Blue", "Yellow", "Orange", "Purple", "Pink", "Cyan", "Teal", "Brown", "Scarlet", "Amber", "Lime", "Jade", "Azure", "Indigo", "Fuchsia", "Rose", "Maroon", "Navy",
]);
assert.deepEqual(paletteGroups.ghost, ["Sky Blue", "Mint", "Beige", "Lavender", "Olive", "Dusty Plum", "Sage", "Powder Blue", "Peach", "Slate"]);
assert.deepEqual(paletteGroups.object, [
  "Direction Checker", "Sky Grid", "Floor Grid", "Position Pattern", "Contrast Checker",
]);

assert.match(
  videoSource,
  /container\.__hmbVideoPickerControllerProxy\s*=\s*\{[\s\S]*?cleanup\(\)[\s\S]*?update\(nextProps\)[\s\S]*?return container\.__hmbVideoPickerControllerProxy/,
  "VideoPicker must keep one stable cleanup/update controller across compact/full remounts.",
);
for (const [name, source] of [
  ["VideoPickerCommandBridge", commandSource],
  ["PromptLibrary", promptSource],
  ["AgentLibrary", agentSource],
  ["ImageAssetLibrary", assetSource],
]) {
  assert.match(
    source,
    /return\s*\{\s*cleanup:\s*container\.__hmb[A-Za-z]+CleanupProxy,\s*update\(nextProps\)/s,
    `${name} must return Griptape's cleanup/update widget controller.`,
  );
}

assert.match(
  videoSource,
  /stopDelegatedInteraction[\s\S]*?target\?\.closest\?\.\(interactionSelector\)[\s\S]*?if \(!interaction\) return;[\s\S]*?event\.stopPropagation\?\.\(\)/,
  "VideoPicker delegates control isolation once while keeping panel backgrounds available to the canvas.",
);
for (const [name, source] of [
  ["VideoPicker", videoSource],
  ["PromptLibrary", promptSource],
  ["AgentLibrary", agentSource],
  ["ImageAssetLibrary", assetSource],
]) {
  assert.doesNotMatch(source, /hmb_gp_production_ui_theme/, `${name} must not revive the retired P/T theme storage.`);
  assert.doesNotMatch(source, /hmb-gp-production-theme-change/, `${name} must not observe the retired P/T theme event.`);
  assert.match(
    source,
    /"Pretendard Variable",Pretendard,Inter,"Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif/,
    `${name} must use the unified HMB Latin/Korean font stack.`,
  );
  assert.match(source, /#(?:0b1020|090c16)/i, `${name} must retain the single deep-navy base design.`);
  for (const accent of ["F472B6", "3B82F6", "10B981", "8B5CF6", "EAB308"]) {
    assert.match(source, new RegExp(`#${accent}`, "i"), `${name} must expose Jewel Night ${accent}.`);
  }
}
assert.match(promptSource, /class="title-mark" aria-hidden="true">PL<\/span>/, "Prompt must use the rounded PL monogram.");
assert.match(
  promptSource,
  /imageSources: 500,[\s\S]*?imageText: 230,[\s\S]*?videoSources: 200,[\s\S]*?soundSources: 260,[\s\S]*?videoText: 210,[\s\S]*?const HMB_START_LAYOUT_CHROME_HEIGHT = 133;[\s\S]*?const HMB_NATIVE_ASSET_INPUT_ROW_HEIGHT = 0;[\s\S]*?HMB_START_LAYOUT_CHROME_HEIGHT \+[\s\S]*?HMB_NATIVE_ASSET_INPUT_ROW_HEIGHT;/,
  "Prompt opens with the reference image, video, audio and text card proportions and no native input-row overhead.",
);
assert.match(promptSource, /\.topbar\{height:58px;flex:0 0 58px;padding:8px 13px/);
assert.match(promptSource, /\.title-mark\{flex:0 0 35px;width:35px;height:35px/);
assert.doesNotMatch(
  promptSource,
  /\.topbar\{height:38px;flex-basis:38px/,
  "Responsive Prompt layouts must retain the unified 58px header instead of restoring the compact legacy bar.",
);
assert.match(
  promptSource,
  /const HMB_HEADER_LAYOUT_VERSION = 2;[\s\S]*?legacyDefaultLayout[\s\S]*?HMB_LEGACY_IMAGE_SOURCES_DEFAULT_HEIGHT[\s\S]*?key === "imageSources" && legacyDefaultLayout\s*\? 514/,
  "A saved legacy default 542px Image Sources layout must migrate once to 514px without shrinking intentional custom layouts.",
);
const promptDefaultGeometry = promptModule.normalizeState({});
assert.equal(promptDefaultGeometry.ui.header_layout_version, 2);
assert.deepEqual(promptDefaultGeometry.ui.group_heights, {});
const promptLegacyDefaultGeometry = promptModule.normalizeState({
  ui: {
    resize_mode: "stacked_outer_1000",
    group_heights: { imageSources: 542, imageText: 200, videoSources: 200, videoText: 150 },
  },
});
assert.equal(promptLegacyDefaultGeometry.ui.group_heights.imageSources, 514);
assert.equal(promptLegacyDefaultGeometry.ui.header_layout_version, 2);
const promptLegacyCustomGeometry = promptModule.normalizeState({
  ui: {
    resize_mode: "stacked_outer_1000",
    group_heights: { imageSources: 560, imageText: 200, videoSources: 200, videoText: 150 },
  },
});
assert.equal(promptLegacyCustomGeometry.ui.group_heights.imageSources, 560);
assert.match(
  promptSource,
  /export function hmbImagePickerEnabled\(state\)[\s\S]*?return videos\.some\(isActiveVideo\);/,
  "Image color picking must be governed by any real active video, without requiring @video1.",
);
assert.match(
  promptSource,
  /class="source-select color-pick-select"[\s\S]*?aria-label=/,
  "The color picker must remain independently editable and accessible while video slots are inactive.",
);
assert.match(
  promptSource,
  /if \(kind === "video"\) hmbRefreshImageColorControls\(container, state\);/,
  "Editing any video slot must refresh picker disabled state immediately even when the local state echo skips remounting.",
);
assert.doesNotMatch(promptSource, /theme-control-button|data-theme-choice/, "The retired Prompt P/T selector must not return.");
assert.match(promptSource, /HMB_JEWEL_NIGHT_SHOT_PALETTE/, "Prompt must use the single Jewel Night Shot palette.");
assert.doesNotMatch(promptSource, /data-language-toggle|class="language-button"/, "Prompt header must have no language button or event binding.");
assert.doesNotMatch(promptSource, /<select class="language-select"/, "The old Prompt language dropdown must not return.");
assert.match(videoSource, /\.brand-mark:after\{content:"VP";transform:none;/, "VideoPicker must use the static rounded VP mark.");
assert.match(assetSource, /class="mark">IA<\/div>/, "ImageAsset must retain the rounded IA mark.");
assert.equal(
  assetModule.hmbNormalizeImageAssetState({}).catalog_root,
  "P:/projects",
  "ImageAssetLibrary must default new state to the shared production projects root.",
);
assert.equal(
  assetModule.hmbNormalizeImageAssetState({ catalog_root: "//artist-server/custom-projects" }).catalog_root,
  "//artist-server/custom-projects",
  "ImageAssetLibrary must preserve an existing custom catalog root.",
);
assert.match(agentSource, /class="agent-mark" aria-hidden="true"><span>AG<\/span>/, "Agent must use the static rounded AG mark.");
assert.match(assetSource, /data-project-select/, "ImageAssetLibrary must expose project switching.");
assert.doesNotMatch(assetSource, /Project and Custom \/ User Imports share this order/, "External imports must not be presented as project Custom assets.");
assert.match(assetSource, /Image \+ available metadata/, "IMAGE_IMPORT_IN must expose readable image content plus optional metadata.");
assert.match(assetSource, /MAIN TYPE \(REQUIRED\)/, "Image Main Type must be visibly required for registration.");
assert.match(assetSource, /주요 유형 \(필수\)/, "The Korean Image Main Type label must match PromptLibrary.");
assert.match(assetSource, /세부 유형 \(선택\)/, "The Korean Image Sub Type label must match PromptLibrary.");
assert.match(assetSource, /사용자 지정 주요 유형 입력/, "The Korean custom Image Main Type prompt must match PromptLibrary.");
assert.doesNotMatch(assetSource, /메인 유형|하위 유형/, "Retired ImageAsset taxonomy labels must not return.");
assert.match(
  assetSource.match(/function registrationDraftIsComplete\(draft\) \{[\s\S]*?\n\}/)?.[0] || "",
  /image_main_type/,
  "Image Main Type must gate new asset registration.",
);
assert.doesNotMatch(
  assetSource.match(/function registrationDraftIsComplete\(draft\) \{[\s\S]*?\n\}/)?.[0] || "",
  /image_sub_type|custom_source_type/,
  "Sub/custom meaning must remain optional during registration.",
);
assert.match(assetSource, /asset\.source_kind !== "project"/, "The project asset grid must exclude external imports.");
assert.match(assetSource, /isUserImportFolder\(folderPath\)/, "The project folder tree must hide the reserved import cache.");
assert.doesNotMatch(assetSource, /root-load-bar|data-root-edit|data-root-path|data-root-browse/, "The removed Project Set/check/path bar must not return.");
assert.match(assetSource, /data-project-set[^>]*>S<\/button>/, "The original S slot must remain available for project folders.");
assert.match(assetSource, /on\(container\.querySelector\("\[data-project-set\]"\)[\s\S]*?openProjectFolderCards\(container,live/, "The former Project Set slot must open the linked folder cards.");
assert.doesNotMatch(assetSource, /project_set_request/, "Project Set root selection must not trigger default-folder creation.");
assert.match(assetSource, /data-project-reload[^>]*aria-label="\$\{escapeHtml\(imageAssetText\(state, "reload_projects"\)\)\}"/, "Project reload must use a localized accessible icon button.");
assert.match(assetSource, /<select data-project-select(?:\s[^>]*)?>/, "Project selection remains available.");
assert.doesNotMatch(assetSource, /data-language-toggle|class="language-button"/, "ImageAsset header must have no language control or binding.");
assert.match(assetSource, /data-project-reload[\s\S]*?state\.refresh_revision = Math\.max\(0, Number\(state\.refresh_revision\) \|\| 0\) \+ 1/, "The reload icon must emit a monotonic rescan request.");
assert.match(assetSource, /grid-template-rows:58px minmax\(0,1fr\)/, "The Shot accordion must stay inside the single rendered content row without reviving the removed output row.");
assert.doesNotMatch(assetSource, /<div class="status">/, "The selection status must not consume header space.");
assert.match(assetSource, /<div class="toolbar">[\s\S]*?data-asset-view-toggle[\s\S]*?<input data-search[\s\S]*?<div class="toolbar-status"[\s\S]*?<span class="filter-chip">/, "The Windows-style view toggle must lead the search/status/project-root toolbar.");
assert.match(assetSource, /\.toolbar-status\{[^}]*flex:0 0 190px;[^}]*width:190px;[^}]*min-width:190px;[^}]*height:30px;/, "The bilingual selection status must retain a fixed 190px footprint.");
assert.match(assetSource, /registered: "등록"[\s\S]*?unregistered: "미등록"[\s\S]*?selected: "선택"/);
assert.match(assetSource, /class="toolbar-status" data-count-digits="4"/, "The toolbar status must declare its four-digit counter capacity.");
assert.match(assetSource, /font-variant-numeric:tabular-nums;letter-spacing:-\.02em;text-align:right;white-space:nowrap/, "Four-digit counters must retain stable, single-line numeric geometry.");
assert.match(assetSource, /\.toolbar \.filter-chip\{[^}]*flex:0 0 120px;[^}]*width:120px;[^}]*max-width:120px;/, "The project-root filter must retain a fixed 120px footprint beside the status.");
assert.match(assetSource, /\.asset-view-toggle\{[^}]*flex:0 0 31px;[^}]*width:31px;[^}]*height:30px;/, "The compact Windows-style view toggle must retain a fixed footprint.");
assert.match(assetSource, /details_view: "Details view"[\s\S]*?image_only_view: "Image-only view"[\s\S]*?details_view: "자세히 보기"[\s\S]*?image_only_view: "이미지만 보기"/, "The view toggle must remain localized without changing its icon geometry.");
assert.match(assetSource, /data-asset-view="\$\{detailView \? "detail" : "image"\}"/, "The asset root must expose the persisted card view mode.");
const toggleView = assetSource.slice(assetSource.indexOf('on(container.querySelector("[data-asset-view-toggle]")'),
  assetSource.indexOf('on(container.querySelector("[data-project-set]")'));
assert.match(toggleView, /root\.dataset\.assetView = state\.asset_view_mode;[\s\S]*?suppressMatchingEcho: true/,
  "Update the layout before publishing it, and preserve the same cards on the matching reply.");
assert.doesNotMatch(toggleView, /\bremount\s*\(/, "The view button must retain the mounted asset grid.");
assert.match(assetSource, /\.project-switch label\{[^}]*min-width:max-content;[^}]*white-space:nowrap;[^}]*word-break:keep-all/, "PROJECT must stay horizontal when the node narrows.");
assert.match(assetSource, /hmbCollapseNativeProjectRootRows/, "The hidden native PROJECT_ROOT row must remain collapsed.");
assert.match(assetSource, /selected_folder_path/, "ImageAssetLibrary must persist the active real project folder.");
assert.match(assetSource, /expanded_folders/, "ImageAssetLibrary must persist independently expanded folders.");
assert.match(assetSource, /PROJECT FOLDERS/, "ImageAssetLibrary must render real project folders rather than a synthetic taxonomy list.");
assert.match(assetSource, /if \(importedCount > 0[\s\S]*?key: "\$imports"[\s\S]*?sourceView: "user"[\s\S]*?assetCount: importedCount/, "Connected IMAGE_IMPORT_IN sources must remain reachable in a virtual Import In tree entry after tray deselection.");
assert.match(assetSource, /state\.selected_source_view === "user"[\s\S]*?asset\.source_kind === "user"/, "Selecting Import In must render external source cards in the main grid.");
assert.match(assetSource, /SELECTED IMAGES \/ GENERATOR ORDER/, "ImageAssetLibrary must expose the ordered selection tray.");
assert.match(assetSource, /data-selected-key/, "ImageAssetLibrary must expose stable draggable selection identities.");
assert.match(assetSource, /event\.dataTransfer\.setData\?\.\("text\/plain", sourceUid\)/, "ImageAssetLibrary drag ordering must transport the stable Shot-local asset UID.");
assert.match(assetSource, /selection_order = index \+ 1/, "ImageAssetLibrary drag ordering must renumber @image slots.");
assert.match(assetSource, /MAX_SELECTED_IMAGES = 50/, "ImageAssetLibrary must enforce the 50-image selection limit.");
const selectedAssetRule = assetSource.match(/\.asset-card\.selected\{([^}]*)\}/)?.[1] || "";
assert.match(assetSource, /\.asset-card\{[^}]*border:1px solid/, "Asset cards must keep one fixed border width across selection changes.");
assert.match(selectedAssetRule, /border-color:var\(--asset-selection\)/, "Selected assets must retain the purple neon border color.");
assert.match(selectedAssetRule, /box-shadow:inset 0 0 0 \.3px/, "Selected assets must add the requested 0.3px neon line without changing geometry.");
assert.doesNotMatch(selectedAssetRule, /border-width:/, "Selection must not resize the card border and shift its contents.");
assert.match(assetSource, /\.asset-thumb\{[^}]*grid-template-rows:2fr 1fr;/, "The thumbnail preview must grow downward while the format footer shrinks.");
assert.match(assetSource, /class="asset-title-copy"[\s\S]*?class="asset-state"[\s\S]*?class="asset-id-line"[\s\S]*?imageAssetText\(state, "asset_id"\)/, "Detail content must retain Project state and localized Asset ID.");
assert.doesNotMatch(assetSource.match(/function renderAssetCard\([\s\S]*?\n\}/)?.[0] || "", /<b title="\$\{escapeHtml\(imageAssetText\(state, "image_name"\)\)/, "The source name moved to the thumbnail footer must not be duplicated in the detail title.");
assert.doesNotMatch(assetSource, /<div class="asset-fields">/, "Asset cards must not spend half of their content width on a separate Asset ID field.");
assert.match(assetSource, /\.hmb-image-assets \.asset-card\{[^}]*min-height:167px;[^}]*padding:10px/, "Asset cards must grow by the requested rounded 10 percent.");
assert.match(assetSource, /\.hmb-image-assets \.asset-thumb\{[^}]*width:123px;[^}]*height:145px/, "Asset thumbnails must grow by the requested rounded 10 percent.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="image"\] \.asset-grid\{[^}]*repeat\(auto-fill,145px\)/, "Image-only must use the 10%-larger fixed thumbnail grid.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="image"\] \.asset-card\{[^}]*width:145px;[^}]*grid-template-columns:123px;[^}]*gap:0/, "Image-only cards must fit the enlarged thumbnail exactly without a trailing detail bar.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="image"\] \.asset-content,\.hmb-image-assets\[data-asset-view="image"\] \.asset-extension-badge\{display:none\}/, "Image-only cards must hide the detail column and its extension badge.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="detail"\] \.asset-grid\{[^}]*repeat\(auto-fill,286px\)/, "Detailed cards must retain their compact fixed track after the requested 10% enlargement.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="detail"\] \.asset-card\{[^}]*width:286px;[^}]*grid-template-columns:123px minmax\(0,1fr\)/, "Detailed cards must keep the enlarged image plus a compact metadata column.");
assert.match(assetSource, /\.hmb-image-assets\[data-asset-view="detail"\] \.asset-content\{display:flex\}/, "Detailed view must restore the red-box metadata region.");
assert.doesNotMatch(assetSource, /data-asset-view="image"[\s\S]{0,500}asset-thumb-footer\{display:none/, "Image-only mode must retain the source-name/Add thumbnail footer.");
assert.doesNotMatch(assetSource, /@media\(max-width:920px\)\{[^}]*\.asset-grid\{grid-template-columns:1fr\}/, "Responsive layout must not restore the stretched green trailing area.");
assert.match(assetSource, /data-registration-field="asset_id"/, "The Add passport must retain editable Asset ID because Picker and Prompt bind against it.");
assert.match(assetSource, /function assetCardThumbnailImageMarkup\(asset, state\)[\s\S]*?class="asset-thumb-placeholder"[\s\S]*?class="asset-thumb-media">\$\{assetCardThumbnailImageMarkup\(asset, state\)\}\$\{add\}\$\{edit\}<\/div>[\s\S]*?class="asset-thumb-footer"><span class="asset-source-name"/, "Asset cards keep the action controls in the media area and the source name in the footer.");
assert.doesNotMatch(assetSource.match(/function assetThumbnailHtml\(asset, state\)[\s\S]*?\n\}/)?.[0] || "", /thumbnailImageMarkup\(asset\)/, "Asset-card fallback media must never expose extension text.");
const assetThumbnailSource = assetSource.match(/function assetThumbnailHtml\([\s\S]*?\n\}/)?.[0] || "";
assert.match(assetThumbnailSource, /const add = hmbImageAssetCanRegister\(asset\)[\s\S]*?data-asset-add[\s\S]*?: ""/, "Only unregistered registerable media may expose Add.");
assert.match(assetThumbnailSource, /const edit = asset\.registration_revision[\s\S]*?data-asset-edit/, "Only an owner-authorized registration can expose the edit icon.");
assert.doesNotMatch(assetSource, /class="asset-format"/, "Thumbnail footers must no longer spend their label on the file extension.");
assert.match(assetSource, /class="asset-title"[\s\S]*?class="asset-extension-badge"/, "Detail content must place the extension badge at the title's top-right edge.");
assert.match(assetSource, /\.asset-extension-badge\{[^}]*color:var\(--accent\);[^}]*font-family:inherit;[^}]*font-size:7px;[^}]*font-weight:900/, "The detail extension badge must use the project accent and inherited project font.");
assert.match(assetSource, /data-asset-view="image"\] \.asset-content,\.hmb-image-assets\[data-asset-view="image"\] \.asset-extension-badge\{display:none\}/, "Image-only view must explicitly hide the detail-only extension badge.");
assert.match(assetSource, /role="dialog" aria-modal="true"[\s\S]*?"edit_asset" : "asset_passport"[\s\S]*?data-registration-main[\s\S]*?data-registration-sub/, "Add and Edit share the localized passport fields.");
assert.match(assetSource, /function registrationFolderField\(state, draft, externalImport\)[\s\S]*?if \(!externalImport\) return "";[\s\S]*?data-registration-folder/, "Only external imports should render the destination Asset Folder chooser.");
assert.match(assetSource, /source_kind: draft\.source_kind[\s\S]*?source_uid: draft\.source_uid[\s\S]*?target_folder:/, "External registration requests must carry trusted source identity and the selected destination folder.");
assert.match(assetSource, /asset_registration_request/, "The registration dialog must submit a one-shot backend request.");
assert.match(assetSource, /export function hmbImageAssetCanRegister\(asset\)[\s\S]*?asset\.registered[\s\S]*?source_kind[\s\S]*?import_index/, "One central contract must allow Add only for unregistered project media or live external imports.");
assert.match(assetSource, /if \(!asset\?\.registration_revision && !hmbImageAssetCanRegister\(asset\)\) return null;/, "The passport requires a new Add or owner-authorized registration.");
assert.match(assetSource, /draft\.registration_revision !== asset\.registration_revision[\s\S]*?data-registration-delete/, "Edit is bound to one registration revision and offers removal.");
const promptSubtypeControlSource = promptSource.match(
  /function renderSubtypeControls\(item, state\)[\s\S]*?\n\}/,
)?.[0] || "";
assert.match(promptSubtypeControlSource, /data-field="image_sub_type"/, "Sub Type controls must remain available.");
assert.doesNotMatch(promptSubtypeControlSource, /disabled/, "Registered Sub Type controls must remain editable.");
const promptOwnerSelectSource = promptSource.match(
  /<select class="source-select source-target-select" data-field="owner"[^>]*>/,
)?.[0] || "";
assert.match(
  promptOwnerSelectSource,
  /data-hmb-base-disabled="0"/,
  "Look and non-Look Target selectors must start from the same editable base state.",
);
assert.doesNotMatch(
  promptOwnerSelectSource,
  /\sdisabled(?:\s|=|>)/,
  "A Look Reference must never render its Target selector disabled.",
);
const promptTargetRefreshSource = promptSource.match(
  /function refreshImageTargetControls\([\s\S]*?\n\}/,
)?.[0] || "";
assert.doesNotMatch(
  promptTargetRefreshSource,
  /Look Reference|image_main_type/,
  "Refreshing Target options must not restore a Look-specific lock.",
);
assert.match(
  promptTargetRefreshSource,
  /select\.disabled\s*=\s*false[\s\S]*?data-hmb-base-disabled",\s*"0"/,
  "A dependent-control refresh must explicitly retain the editable Target base state.",
);
assert.doesNotMatch(
  promptSource,
  /no_color_pick:\s*"[^"]*(?:장면 전체 적용|Scene-wide)|Scene-wide · no Color Pick/,
  "No-Color-Pick guidance must not claim scene-wide Look application.",
);
assert.doesNotMatch(promptSource, /verifiedAsset[^\n]*\?[^\n]*disabled[^\n]*data-field="owner"/, "Other verified Asset targets must remain freely editable.");
assert.doesNotMatch(
  promptSource,
  /registeredSubtypeLocked|verifiedRegisteredSubtype/,
  "Registered assets must not restore a Sub Type lock.",
);
assert.match(
  promptSource,
  /renderSubtypeControls\(item, state\)/,
  "Every registered or manual image row must use the same editable Sub Type control.",
);
const promptImageRowSource = promptSource.match(/function renderImageRow\([\s\S]*?\n\}\n\nfunction renderVideoRow/)?.[0] || "";
assert.doesNotMatch(
  promptImageRowSource,
  /Asset ID: \$\{escapeHtml\(item\.asset_id\)\}/,
  "Prompt Image rows must not spend vertical space on a duplicate Asset ID label.",
);
assert.match(
  promptImageRowSource,
  /image-main-type-cell[\s\S]*?binding-scope-cell[\s\S]*?image-target-cell[\s\S]*?color-pick-cell/,
  "Prompt Image rows must group automatic Main Type and Sub Type before the editable Target.",
);
assert.match(
  promptImageRowSource,
  /\$\{verifiedAsset \? "asset-authority-managed" : ""\}/,
  "Verified Asset rows must expose one semantic class for their automatic authority fields.",
);
const promptImageHeaderSource = promptSource.match(/class="source-header image-header"[\s\S]*?<\/div>\$\{images\.map/)?.[0] || "";
assert.match(
  promptImageHeaderSource,
  /uiText\(state, "name"[\s\S]*?uiText\(state, "main_type"[\s\S]*?uiText\(state, "sub_type"[\s\S]*?uiText\(state, "target"[\s\S]*?uiText\(state, "video_color_pick"/,
  "Prompt Image headers must display NAME, MAIN TYPE, and SUB TYPE together before TARGET.",
);
assert.match(
  promptSource,
  /\.source-row\.image>\.binding-scope-cell\{grid-column:4;grid-row:1\}[\s\S]*?\.source-row\.image>\.image-target-cell\{grid-column:5;grid-row:1\}/,
  "Wide Prompt rows must place Sub Type in column 4 and editable Target in column 5.",
);
assert.match(
  promptSource,
  /\.source-row\.asset-authority-managed \.binding-scope-cell select:disabled\{border-color:/,
  "Registered Sub Type must share the automatic-field visual treatment.",
);
assert.match(assetSource, /if \(!hmbImageAssetCanSelect\(asset\)\) return;/, "Unregistered project cards must not enter generator selection.");
assert.match(assetSource, /IMAGE_ASSET_SEARCH_DEBOUNCE_MS[\s\S]*?hmbReconcileImageAssetCatalog\(container, state, \{ browseOnly: true \}\)/, "Search must debounce and reconcile a bounded catalog window without remounting on every character.");
assert.match(assetSource, /class="hmb-image-assets nodrag"/, "Asset interior gestures must not drag the node.");
assert.doesNotMatch(assetSource, /class="hmb-image-assets nodrag nowheel"/, "Asset must not broadly disable Griptape wheel zoom.");
assert.match(assetSource, /const strip = event\.target\?\.closest\?\.\("\.tray-scroll,\[data-compact-shot-assets\]"\);\s*if \(!strip \|\|/, "Asset horizontal scrolling is limited to card strips.");
assert.match(assetSource, /export function hmbPrepareImageAssetCanvasGestures\(container\)/, "Asset must expose Prompt-style persistent-host wheel cleanup.");
assert.match(assetSource, /dashboard\?\.classList\?\.remove\("nopan", "nowheel"\)/, "Asset remounts clear stale wheel blockers on their dashboard. The shared router owns the SDK host.");
assert.match(assetSource, /const markup = hmbScopeWidgetStyleMarkup\(render\([\s\S]*?container\.__hmbImageAssetRegistrationDraft \|\| null,[\s\S]*?\), "\.hmb-image-assets"\);[\s\S]*?hmbPatchImageAssetMarkup\(container, markup\);[\s\S]*?hmbPrepareImageAssetCanvasGestures\(container\);/, "Every Asset structural update must retain-patch scoped local registration state, apply modal isolation when needed, and restore canvas wheel behavior.");
assert.match(assetSource, /container\.__hmbImageAssetApplyProps/, "Asset must reuse one mounted controller across host refreshes.");
assert.match(assetSource, /if \(currentValue === nextValue\) return;/, "An identical Asset state update must not rebuild the dashboard.");
assert.match(
  assetSource,
  /if \(hmbDeferImageAssetPropsDuringRegistration\(container, props\)\) return;/,
  "Host props must not remount the Asset registration dialog while its text fields are being edited.",
);
assert.match(assetSource, /collectReusableImageAssets\(container\)[\s\S]*?restoreReusableImageAssets\(container, reusableImages\)/, "Asset updates must retain loaded thumbnail elements.");
assert.match(assetSource, /on\(window, "hmb-shot-routing-discover-v1", publishShotRouting\)/, "Asset must answer late Shot-routing discovery without polling the manifest.");
assert.match(assetSource, /dispatchEvent\(new EventConstructor\("hmb-shot-routing-catalog-v1"/, "Asset must publish its current Shot catalog to newly mounted consumers.");
assert.match(assetSource, /\.asset-scroll\{[^}]*scrollbar-gutter:stable/, "Asset scrollbars must reserve stable layout space.");
assert.match(assetSource, /class="asset-scroll nodrag nopan nowheel" data-asset-scroll/, "Only the red Asset viewport must suppress wheel zoom and non-middle local pan.");
assert.match(assetSource, /hmbInstallImageAssetScrollGestures\(container, on\)/, "Every Asset remount must restore local wheel scrolling.");
assert.match(
  assetSource,
  /on\(assetScroll, "wheel",[\s\S]*?scrollTop[\s\S]*?stopLocalGesture\(event\)[\s\S]*?\{ passive: false \}/,
  "Wheel input over the Asset viewport must scroll locally and remain non-passive.",
);
assert.doesNotMatch(
  assetModule.hmbInstallImageAssetScrollGestures.toString(),
  /beginMiddlePan|moveMiddlePan|endMiddlePan|setPointerCapture|globalPanTarget|__hmbImageAssetViewportPanning|__hmbImageAssetCancelViewportPan/,
  "The Asset viewport must not own, capture, or mutate middle-button drag state.",
);
// The open CGT modal owns its gestures locally; the Asset viewport still
// passes middle-button pan through to the surrounding canvas.
const hierarchyDragSource = assetSource.slice(
  assetSource.indexOf("function hmbInstallShotHierarchyDragging("),
  assetSource.indexOf("export function hmbOpenShotHierarchyDialog("),
);
const installHierarchyDragging = new Function(`${hierarchyDragSource}\nreturn hmbInstallShotHierarchyDragging;`)();
const hierarchyHandlers = new Map();
const capturedPointers = [];
const hierarchyDialog = {
  addEventListener: (type, handler) => hierarchyHandlers.set(type, handler),
  setPointerCapture: (id) => capturedPointers.push(id),
  getBoundingClientRect: () => ({ width: 200, height: 100, left: 100, top: 100 }),
  offsetWidth: 200,
  offsetHeight: 100,
};
const disposeHierarchyDragging = installHierarchyDragging(hierarchyDialog, {
  defaultView: { addEventListener() {}, removeEventListener() {} },
});
for (const [button, target, captures] of [
  [0, "heading", true], [0, "body", false], [0, "button", false],
  [1, "heading", true], [1, "body", true], [1, "textarea", false],
  [2, "heading", false],
]) {
  capturedPointers.length = 0;
  let prevented = false;
  let stopped = false;
  hierarchyHandlers.get("pointerdown")({
    button, pointerId: 7, timeStamp: 0, clientX: 120, clientY: 120,
    target: { closest(selector) {
      return selector === "[data-hier-drag-handle]" ? target !== "body" : selector.split(",").includes(target);
    } },
    preventDefault: () => { prevented = true; },
    stopPropagation: () => { stopped = true; },
  });
  assert.deepEqual(capturedPointers, captures ? [7] : [], `CGT pointer capture for button ${button} on ${target}`);
  assert.equal(prevented, captures, `CGT default handling for button ${button} on ${target}`);
  assert.equal(stopped, captures, `CGT gesture isolation for button ${button} on ${target}`);
  hierarchyHandlers.get("pointercancel")({ type: "pointercancel", pointerId: 7 });
}
disposeHierarchyDragging();
assert.doesNotMatch(
  assetSource,
  /on\(assetScroll, "(?:pointerdown|pointermove|pointerup|pointercancel|mousedown|mousemove|mouseup|auxclick)"/,
  "Middle pointer and mouse events over an image card must pass through to Griptape.",
);
const assetInteriorGuardSource = assetSource.match(/const stopInteriorNodeSelection = (\(event\) => \{[\s\S]*?\n  \});/)?.[1];
assert.ok(assetInteriorGuardSource, "The Asset interior pointer guard must remain present.");
const assetInteriorGuard = new Function(`return ${assetInteriorGuardSource}`)();
for (const button of [0, 1]) {
  let stopped = 0;
  assetInteriorGuard({ button, target: { closest: () => null }, stopPropagation: () => { stopped++; } });
  assert.equal(stopped, button === 1 ? 0 : 1,
    "The actual interior guard must pass middle-button input and retain left-click isolation, including native-header exceptions.");
}
assert.match(
  assetSource,
  /on\(container, "click", \(event\) => \{[\s\S]*?event\.target\?\.closest\?\.\("\[data-asset-key\]"\)[\s\S]*?toggleDelegatedAsset\(card, asset, event\);\s*\}\);/,
  "Passing middle-button gestures through must retain left-click image selection through one delegated root handler.",
);
assert.match(
  assetSource,
  /on\(container, "keydown", \(event\) => \{[\s\S]*?\["Enter", " "\]\.includes\(event\.key\)[\s\S]*?toggleDelegatedAsset\(card, asset, event\);\s*\}\);/,
  "Virtualized image cards must retain keyboard selection through root delegation.",
);
assert.doesNotMatch(
  assetSource,
  /on\(card, "(click|keydown)"/,
  "Visible and newly paged asset cards must share the delegated selection handlers.",
);
assert.doesNotMatch(assetSource, /data-asset-selected|type="checkbox" data-asset-selected/, "Asset selection must use the card outline, not per-card checkboxes.");
assert.doesNotMatch(assetSource, /candidate-list|writing-mode/, "Removed color chips and rotated slot text must not return.");
assert.match(assetSource, /String\(index \+ 1\)\.padStart\(2, "0"\)/, "Selected cards must use horizontal 01/02 numbering.");
assert.doesNotMatch(assetSource, /IMAGE_IMPORT_IN →[\s\S]*?Video Generation Out → Generator/, "The removed header flow-help text must not return.");
const selectedCardMarkup = assetSource.match(/function renderSelectedCard\([\s\S]*?\r?\n\}/)?.[0] || "";
assert.match(selectedCardMarkup, /class="slot"[\s\S]*?data-remove-selected[\s\S]*?selected-thumb/, "Compact selected cards must keep number, delete, and image controls inside one draggable box.");
assert.doesNotMatch(selectedCardMarkup, /data-move=|move_left|move_right|>‹<|>›</, "The retired one-step arrow controls must not remain in selected-card markup.");
assert.doesNotMatch(selectedCardMarkup, /drag-handle|selected-copy/, "Compact selected cards must not render drag hints or metadata text.");
assert.match(assetSource, /hmbToggleImageAssetShotAsset\(state, shotUuid, key, asset\),\s*paintActiveShotSelection/, "Selected-card X must remove only this Shot membership, preserve the shared source, and patch the mounted tray without rebuilding the catalog.");
const shotMutation = assetSource.match(/const commitShotMutation = [\s\S]*?\r?\n  \};/)?.[0] || "";
assert.match(shotMutation, /activeShotOnly = false[\s\S]*?const needsSelectionBase = !activeShotOnly[\s\S]*?const baseSelection = needsSelectionBase \? hmbImageAssetSelectionSnapshot\(state\)[\s\S]*?const baseRouting = startsBurst\s*\? cloneImageAssetShotRouting\(state\.shot_routing\)[\s\S]*?const baseLatestLocalUiEditRevision = startsBurst\s*\? container\.__hmbImageAssetLatestLocalUiEditRevision/, "Structural Shot edits must capture membership, routing and revision before the first mutation of a burst.");
assert.match(shotMutation, /hmbScheduleImageAssetSelectionCommit\(container,[\s\S]*?emit\(props, publishedState, container,[\s\S]*?if \(rollbackState\)[\s\S]*?remount\(rollbackState\)[\s\S]*?else if \(imageAssetAuthorityStamp\(state\) === baseAuthority\)[\s\S]*?state\.shot_routing = cloneImageAssetShotRouting\(baseRouting\)[\s\S]*?hmbRestoreImageAssetSelectionSnapshot\(state, baseSelection\)[\s\S]*?__hmbImageAssetLatestLocalUiEditRevision =\s*baseLatestLocalUiEditRevision[\s\S]*?suppressMatchingEcho: true/, "Every Shot structure action must suppress its exact echo and restore the prior Shot/membership/revision authority if the newest publication fails.");
assert.match(assetSource, /이 외부 이미지를 IMAGE_IMPORT_IN에서 연결 해제합니다\./, "The external X connection explanation must be available in Korean too.");
assert.match(assetSource, /\.selected-card\{flex-basis:120px;width:120px;height:118px;grid-template-rows:23px minmax\(0,1fr\)\}/, "Selected cards must match the confirmed 120x118 blue-box footprint.");
assert.match(assetSource, /\.selected-actions\{[^}]*display:flex;[^}]*margin-left:auto/, "The selected-card delete control must remain aligned inside the compact header after arrows are removed.");
assert.doesNotMatch(assetSource, /grid-template-columns:repeat\(3,22px\)|move_left:|move_right:/, "Arrow-only CSS and translations must be removed with the controls.");
assert.doesNotMatch(assetSource, /@media\(max-width:920px\)[\s\S]*?\.selected-card\{flex-basis:225px\}/, "Responsive layout must not restore the old wide selected card.");

assert.equal(
  assetModule.hmbImageAssetStatusSummary({
    language: "en",
    status: { registered_asset_count: 9999, unregistered_asset_count: 9999, selected_count: 9999 },
  }),
  "9999 등록 | 9999 미등록 | 9999/50 선택",
  "The status contract must use Korean even for an older English save.",
);
const assetStateProbe = assetModule.hmbNormalizeImageAssetState({
  language: "ko",
  asset_view_mode: "detail",
  project_root: "C:/Project/sw12",
  project_id: "sw12",
  project_uid: "sw12:test",
  assets: Array.from({ length: 53 }, (_, index) => ({
    asset_library_id: `asset-${index + 1}`,
    source_uid: `source-${index + 1}`,
    source_kind: "project",
    registered: true,
    asset_id: `Asset_${index + 1}`,
    image_name: `Image ${index + 1}`,
    selected: true,
    selection_order: index + 1,
  })),
});
assert.equal(assetStateProbe.language, "ko", "ImageAsset language must survive state normalization.");
assert.equal(assetStateProbe.asset_view_mode, "detail", "Detailed card view must survive state normalization.");
assert.equal(assetModule.hmbNormalizeImageAssetState({ asset_view_mode: "invalid" }).asset_view_mode, "image", "Image-only must be the safe default card view.");
assert.equal(assetStateProbe.status.selected_count, 50);
assert.deepEqual(
  assetStateProbe.assets.filter((item) => item.selected).map((item) => item.selection_order),
  Array.from({ length: 50 }, (_, index) => index + 1),
);
assert.equal(
  assetModule.hmbMoveSelectedAsset(assetStateProbe, "asset-1", "asset-3"),
  true,
);
assert.deepEqual(
  assetStateProbe.assets
    .filter((item) => item.selected)
    .sort((left, right) => left.selection_order - right.selection_order)
    .map((item) => item.asset_library_id)
    .slice(0, 3),
  ["asset-2", "asset-3", "asset-1"],
);
const feedbackClasses = new Set();
const feedbackAttributes = new Map([["data-asset-key", "asset-feedback"]]);
const feedbackCard = {
  classList: {
    toggle(name, enabled) {
      if (enabled) feedbackClasses.add(name);
      else feedbackClasses.delete(name);
    },
  },
  getAttribute(name) { return feedbackAttributes.get(name) || ""; },
  setAttribute(name, value) { feedbackAttributes.set(name, String(value)); },
};
const feedbackTrayCount = { textContent: "" };
const makeFeedbackSelectedCard = (asset) => {
  const attributes = new Map([["data-selected-key", asset.asset_library_id]]);
  const control = () => ({
    disabled: false,
    setAttribute() {},
    removeAttribute() {},
  });
  const controls = {
    ".slot": { textContent: "" },
    "[data-remove-selected]": control(),
  };
  return {
    parentTray: null,
    classList: { toggle() {} },
    getAttribute(name) { return attributes.get(name) || ""; },
    setAttribute(name, value) { attributes.set(name, String(value)); },
    querySelector(selector) { return controls[selector] || null; },
    remove() { this.parentTray?.removeChild?.(this); },
  };
};
const feedbackTray = {
  children: [],
  scrollLeft: 17,
  querySelectorAll(selector) {
    return selector === "[data-selected-key]" ? this.children : [];
  },
  querySelector(selector) {
    return selector === ".tray-empty" ? null : null;
  },
  appendChild(child) {
    this.removeChild(child);
    child.parentTray = this;
    this.children.push(child);
  },
  removeChild(child) {
    const index = this.children.indexOf(child);
    if (index >= 0) this.children.splice(index, 1);
    if (child?.parentTray === this) child.parentTray = null;
  },
};
const feedbackStatusAttributes = new Map();
const feedbackStatus = {
  textContent: "",
  setAttribute(name, value) { feedbackStatusAttributes.set(name, String(value)); },
};
const feedbackContainer = {
  querySelectorAll(selector) { return selector === "[data-asset-key]" ? [feedbackCard] : []; },
  querySelector(selector) {
    return new Map([
      [".tray-head em", feedbackTrayCount],
      [".tray-scroll", feedbackTray],
      [".toolbar-status strong", feedbackStatus],
    ]).get(selector) || null;
  },
};
const feedbackState = assetModule.hmbNormalizeImageAssetState({
  language: "en",
  assets: [{
    asset_library_id: "asset-feedback",
    source_uid: "project:asset-feedback",
    source_kind: "project",
    registered: true,
    asset_id: "Feedback",
    image_name: "Feedback Image",
    selected: true,
    selection_order: 1,
  }],
});
assetModule.hmbApplyImageAssetSelectionFeedback(feedbackContainer, feedbackState, {
  createSelectedCard: makeFeedbackSelectedCard,
});
assert.equal(feedbackClasses.has("selected"), true, "Local feedback must outline the clicked card immediately.");
assert.equal(feedbackAttributes.get("aria-pressed"), "true");
assert.equal(feedbackTrayCount.textContent, "1/50");
assert.equal(feedbackTray.children[0]?.getAttribute?.("data-selected-key"), "asset-feedback", "Local feedback must populate the selected tray before the host round trip.");
assert.equal(feedbackTray.scrollLeft, 17, "Local tray feedback must preserve its horizontal position.");
assert.match(feedbackStatus.textContent, /1\/50 선택/);
assert.deepEqual(
  feedbackState,
  assetModule.hmbNormalizeImageAssetState(feedbackState),
  "Local selection feedback must keep the live state canonical so an exact host echo skips remount.",
);
const assetInstallEventsSource = assetSource.match(/function installEvents\([\s\S]*?\n\}\n\n(?:export default function HMBImageAssetLibraryWidget|function hmbNativeUiImplementation)/)?.[0] || "";
assert.match(assetInstallEventsSource, /const assetsByLibraryId = new Map\(/, "Asset event installation must index cards in one linear pass.");
assert.doesNotMatch(assetInstallEventsSource, /state\.assets\.find\(/, "Delegated card events must not rescan the full asset array.");
const assetToggleSource = assetInstallEventsSource.match(/const toggleDelegatedAsset = \(card, asset, event = null\) => \{[\s\S]*?\n  \};/)?.[0] || "";
assert.ok(assetToggleSource, "Delegated selection keeps the actual event-aware handler, including Bash duplicate-event protection.");
const assetOrdinaryToggleSource = assetToggleSource.slice(
  0,
  assetToggleSource.indexOf("hmbScheduleImageAssetSelectionCommit(container"),
);
assert.ok(
  assetToggleSource.indexOf("hmbApplyImageAssetSelectionFeedback(container, state")
    < assetToggleSource.indexOf("hmbScheduleImageAssetSelectionCommit(container"),
  "Card/tray feedback must update locally before publishing state to the host.",
);
assert.doesNotMatch(
  assetOrdinaryToggleSource,
  /normalizeState\(|JSON\.stringify\(|compactSelectionOrder\(|remount\(/,
  "A grid card selection must not clone/stringify/compact or rebuild the 5,000-card dashboard.",
);
assert.match(
  assetInstallEventsSource,
  /hmbInstallImageAssetShotDragReorder\(container, \{[\s\S]*?listen: \(eventName, handler\) => on\(container, eventName, handler, true\)[\s\S]*?on\(selectedTray, "click"/,
  "Capture-phase root drag delegation must survive selected-card morphs while the delete control remains tray-local.",
);
const selectionScheduler = assetSource.match(/export function hmbScheduleImageAssetSelectionCommit\([\s\S]*?\n\}/)[0];
assert.match(selectionScheduler, /setTimeout\(run, 0\)/, "A backgrounded editor must dispatch on the next turn.");
assert.match(selectionScheduler, /requestAnimationFrame\(run\)/, "The first available frame must dispatch the same selection.");
assert.equal(selectionScheduler.match(/requestAnimationFrame\(/g).length, 1, "Do not wait a second frame to publish.");
assert.match(
  assetSource,
  /if \(!container\.__hmbImageAssetSelectionCommitPending\) \{[\s\S]*?__hmbImageAssetSelectionBase/,
  "The first immediate local selection must capture one rollback base while later clicks coalesce into the same commit.",
);
const unverifiedAssetProbe = assetModule.hmbNormalizeImageAssetState({
  assets: [{
    asset_library_id: "unknown-source",
    source_uid: "unknown-source",
    source_kind: "forged",
    asset_id: "Forged",
    image_name: "Forged",
  }],
});
assert.equal(unverifiedAssetProbe.assets[0].source_kind, "user");
const unregisteredProjectProbe = assetModule.hmbNormalizeImageAssetState({
  assets: [{
    asset_library_id: "project-unregistered",
    source_uid: "project-unregistered",
    source_kind: "project",
    asset_id: "Draft",
    image_name: "Draft",
    selected: true,
  }],
});
assert.equal(unregisteredProjectProbe.assets[0].registered, false);
assert.equal(unregisteredProjectProbe.assets[0].selected, false);
assert.equal(assetModule.hmbImageAssetCanSelect(unregisteredProjectProbe.assets[0]), false);
const registrationDraftProbe = assetModule.hmbCreateImageAssetRegistrationDraft({
  asset_library_id: "project-unregistered",
  relative_path: "Character/Hero.png",
  asset_id: "Hero",
  image_name: "Hero Beauty",
  image_main_type: "Character",
  image_sub_type: "Full Appearance",
}, {
  image_main_type_choices: ["Select Image Main Type", "Character", "Look Reference"],
  image_sub_type_choices: {
    Character: ["Full Appearance", "Head / Face"],
  },
});
assert.equal(registrationDraftProbe.image_main_type, "Character");
assert.equal(registrationDraftProbe.image_sub_type, "Full Appearance");
assert.equal(registrationDraftProbe.source_kind, "project");
assert.equal(registrationDraftProbe.target_folder, "Character");
assert.equal(registrationDraftProbe.target_folder_confirmed, true);
assert.equal(
  assetModule.hmbCreateImageAssetRegistrationDraft({
    asset_library_id: "registered-project-asset",
    registered: true,
  }, {}),
  null,
  "Registered assets must not reopen the Add passport.",
);
const externalRegistrationDraftProbe = assetModule.hmbCreateImageAssetRegistrationDraft({
  asset_library_id: "import-source",
  source_uid: "import:source",
  source_kind: "user",
  import_index: 1,
  asset_id: "External",
  image_name: "External Image",
  image_main_type: "Character",
  image_sub_type: "Full Appearance",
}, {
  image_main_type_choices: ["Select Image Main Type", "Character"],
  image_sub_type_choices: {
    Character: ["Full Appearance"],
  },
});
assert.equal(externalRegistrationDraftProbe.source_kind, "user");
assert.equal(externalRegistrationDraftProbe.source_uid, "import:source");
assert.equal(externalRegistrationDraftProbe.target_folder, "");
assert.equal(externalRegistrationDraftProbe.target_folder_confirmed, false);
assert.equal(externalRegistrationDraftProbe.folder_picker_path, "");
const deferredRegistrationContainer = {
  __hmbImageAssetRegistrationDraft: {
    image_name: "Typing Hero Beauty",
    asset_id: "Typing_Hero",
  },
};
const firstDeferredRegistrationProps = { value: JSON.stringify({ scan_revision: 1 }) };
const latestDeferredRegistrationProps = { value: JSON.stringify({ scan_revision: 2 }) };
assert.equal(
  assetModule.hmbDeferImageAssetPropsDuringRegistration({}, firstDeferredRegistrationProps),
  false,
  "Normal host refreshes must remain immediate when no Add passport is open.",
);
assert.equal(
  assetModule.hmbDeferImageAssetPropsDuringRegistration(
    deferredRegistrationContainer,
    firstDeferredRegistrationProps,
  ),
  true,
  "An open Add passport must defer a host refresh instead of replacing its live text controls.",
);
assert.equal(
  assetModule.hmbDeferImageAssetPropsDuringRegistration(
    deferredRegistrationContainer,
    latestDeferredRegistrationProps,
  ),
  true,
);
assert.equal(
  deferredRegistrationContainer.__hmbImageAssetRegistrationDraft.image_name,
  "Typing Hero Beauty",
  "Deferring host props must preserve the exact in-progress Image Name draft.",
);
const retainedRegistrationValue = latestDeferredRegistrationProps.value;
latestDeferredRegistrationProps.value = firstDeferredRegistrationProps.value;
assert.equal(
  assetModule.hmbTakeDeferredImageAssetProps(deferredRegistrationContainer).value,
  retainedRegistrationValue,
  "The latest deferred host value remains paired with its callback when the mutable prop record is reused.",
);
assert.equal(
  assetModule.hmbTakeDeferredImageAssetProps(deferredRegistrationContainer),
  null,
  "Deferred host props must be consumed exactly once.",
);
const legacyUnclassifiedProbe = assetModule.hmbNormalizeImageAssetState({
  assets: [{
    asset_library_id: "legacy-import",
    source_uid: "import:legacy",
    source_kind: "user",
    import_index: 1,
    asset_id: "Legacy",
    image_name: "Legacy Image",
    source_type: "Role Required / Select Source Type",
    selected: true,
  }],
});
assert.equal(legacyUnclassifiedProbe.assets[0].image_main_type, "Select Image Main Type");
assert.equal(legacyUnclassifiedProbe.assets[0].source_type, "Role Required / Select Source Type");
const legacyDraftProbe = assetModule.hmbCreateImageAssetRegistrationDraft(
  legacyUnclassifiedProbe.assets[0],
  {
    image_main_type_choices: ["Select Image Main Type", "Character"],
    image_sub_type_choices: { Character: ["Head / Face"] },
  },
);
assert.equal(legacyDraftProbe.image_main_type, "", "Legacy roles must not migrate into the new taxonomy.");
assert.equal(legacyDraftProbe.image_sub_type, "");
assert.deepEqual(
  assetModule.hmbImageAssetRegistrationSubTypes({
    image_sub_type_choices: { Character: ["Full Appearance", "Head / Face"] },
  }, "Character"),
  ["Full Appearance", "Head / Face"],
);
const legacyScaleDraft = assetModule.hmbCreateImageAssetRegistrationDraft({
  asset_library_id: "legacy-scale-sheet",
  relative_path: "Look/Scale.png",
  asset_id: "ScaleSheet",
  image_name: "Scale Sheet",
  image_main_type: "Look Reference",
  image_sub_type: "Scale / Composition",
}, {
  image_main_type_choices: ["Select Image Main Type", "Look Reference"],
  image_sub_type_choices: {
    "Look Reference": ["ch_Scale", "bg_Scale", "ch_Scale / bg_Scale"],
  },
});
assert.equal(legacyScaleDraft.image_main_type, "Look Reference");
assert.equal(
  legacyScaleDraft.image_sub_type,
  "Scale / Composition",
  "Registration drafts must preserve an authored Sub Type outside the convenience list.",
);
assert.deepEqual(
  assetModule.hmbImageAssetRegistrationSubTypes({
    image_sub_type_choices: {
      "Look Reference": ["ch_Scale", "bg_Scale", "ch_Scale / bg_Scale"],
    },
  }, "Look Reference"),
  ["ch_Scale", "bg_Scale", "ch_Scale / bg_Scale"],
);
assert.equal(
  assetModule.hmbImageAssetImageSource({
    thumbnail_url: "http://localhost:8124/workspace/static_files/thumb.webp",
    path: "//SERVER/Share/Hero.png",
  }),
  "http://localhost:8124/workspace/static_files/thumb.webp",
  "Browser thumbnails must prefer the backend HTTP URL over a UNC source path.",
);
assert.equal(
  assetModule.hmbImageAssetImageSource({ path: "C:/ServerShare/Hero.png" }),
  "",
  "The widget must never turn a local or mapped-drive path into file://.",
);
assert.match(promptSource, /asset_verified:\s*false/, "Prompt rows must default to unverified.");
assert.match(promptSource, /item\.asset_verified/, "Prompt metadata locking must require verified provenance.");
assert.match(promptSource, /Name and Prompt fields remain editable/, "External imported Prompt rows must remain editable.");
for (const [name, source] of [
  ["VideoPicker", videoSource],
  ["PromptLibrary", promptSource],
  ["AgentLibrary", agentSource],
  ["ImageAssetLibrary", assetSource],
]) {
  assert.doesNotMatch(
    source,
    /hmbPublishSharedUiTheme|hmbReadSharedUiTheme|sharedThemeHandler|__hmbGpProductionUiTheme/,
    `${name} must not retain the retired cross-widget P/T theme transport.`,
  );
}
assert.match(videoSource, /state\.ui_theme = "P";/, "VideoPicker must normalize to the single P base design.");
assert.match(videoSource, /const uiTheme = "P";/, "VideoPicker rendering must ignore stale T storage.");
assert.doesNotMatch(
  agentSource,
  /PROJECT_IDENTITY_SOURCE_AUTHORITY_AND_LANGUAGE|SHOT_ACTIVATION_IDENTIFIERS_IMAGE_AND_MARKER_BINDING/,
  "Agent widget source must not contain internal policy identifiers.",
);
assert.match(agentSource, /<b>HMB Agent<\/b>/, "Agent must use the approved HMB Agent display title while retaining its node type.");
assert.doesNotMatch(agentSource, /DISPLAY → FINAL TEXT/, "Agent header must omit the retired subtitle.");
assert.match(agentSource, /class="hmb-agent-dashboard hmb-agent-shot-accordion nodrag"/,
  "Agent Shot selection must use independent native accordion row widgets.");
assert.match(
  agentSource,
  /const catalog = hmbAgentCatalog\(state\.shot_catalog\)/,
  "Agent must receive its bounded Shot catalog through backend-authoritative widget props.",
);
assert.doesNotMatch(
  agentSource,
  /addEventListener\([^\n]*hmb-shot-routing-catalog-v1|__hmbAgentShotCatalogs|shotCatalogHandler/,
  "Agent must never display or commit a process-global Shot catalog, including a cloned Flow with identical UUIDs.",
);
assert.match(
  agentSource,
  /window\.dispatchEvent\(new CustomEvent\("hmb-shot-routing-discover-v1"\)\)/,
  "Agent may request a notification replay while leaving the response to backend same-flow reconciliation.",
);
assert.doesNotMatch(
  agentSource,
  /class="agent-flow"|class="agent-statusbar"/,
  "Agent customization must stop at the compact title header and leave the native controls unchanged.",
);
assert.match(
  agentSource,
  /class="hmb-agent-dashboard nodrag"/,
  "Agent's custom background must keep only nodrag so left/middle drag pans the canvas instead of moving the node.",
);
assert.match(
  agentSource,
  /export function hmbPrepareAgentCanvasGestures\(container\)/,
  "Agent must expose its persistent-host gesture cleanup for behavioral regression tests.",
);
assert.match(
  agentSource,
  /if \(container\.classList\?\.contains\("nopan"\)\) container\.classList\.remove\("nopan"\);\s*const nativeActive = container\.__hmbAgentNativeHeaderActive === true;\s*container\.classList\?\.toggle\("nodrag", !nativeActive\);/,
  "Agent's persistent host must clear stale blockers and permit dragging only through its active native header.",
);
assert.match(
  agentSource,
  /for \(const name of \["nopan","nowheel"\]\) if \(root\?\.classList\?\.contains\(name\)\) root\.classList\.remove\(name\);\s*root\?\.classList\?\.toggle\("nodrag", !nativeActive\);/,
  "Agent's rendered dashboard must also clear stale blockers and track the same native-header gesture mode.",
);
assert.match(
  agentSource,
  /const initialState = hmbAgentState\(props\);\s*compactAgentWidgetHost\(container, initialState\);[\s\S]*?container\.innerHTML = hmbScopeWidgetStyleMarkup\(\s*renderAgentDashboard\(initialState, container\),\s*"\.hmb-agent-dashboard",\s*\);\s*hmbRefreshAgentDashboard\(container, props\);/,
  "The first Agent mount must apply the native canvas gesture contract.",
);
assert.match(agentSource, /function hmbRefreshAgentDashboard\(container, props\) \{[^}]*?compactAgentWidgetHost\(container, state\);[\s\S]{0,180}hmbPrepareAgentCanvasGestures\(container\);/);
assert.equal(
  (agentSource.match(/container\.innerHTML = hmbScopeWidgetStyleMarkup/g) || []).length,
  1,
  "Agent updates must retain the existing static dashboard DOM.",
);
assert.match(agentSource, /hmbRefreshAgentDashboard\(container, props\)/, "Agent updates must refresh Shot color, status, and gestures in place.");
assert.doesNotMatch(
  agentSource,
  /class="[^"]*\b(?:nopan|nowheel)\b[^"]*"/,
  "Agent markup must never ship with a pan or wheel blocker.",
);
assert.match(agentSource, /container\.addEventListener\?\.\("pointerdown", stopInteriorNodeSelection\)/);
// Evaluate the current interior handler rather than pinning its former single
// if-statement: native portal controls and an active title drag surface must
// reach Griptape, while ordinary body controls retain left-click isolation.
function assertNativeHeaderInteriorGuard(source, {
  name, handlerName, nativeTargetName, activeProperty, headerSelector,
}) {
  const escaped = handlerName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const handlerSource = source.match(new RegExp(`const ${escaped} = (\\(event\\) => \\{[\\s\\S]*?\\n  \\});`))?.[1];
  assert.ok(handlerSource, `${name} must retain its actual interior pointer handler.`);
  const targetSource = source.match(new RegExp(`function ${nativeTargetName}\\(target\\) \\{([\\s\\S]*?)\\n\\}`))?.[1];
  assert.ok(targetSource, `${name} must retain the bounded native-header target helper.`);
  assert.match(targetSource, /\[data-hmb-native-identity\],\[data-hmb-native-actions\]/,
    `${name} may bypass body isolation only for the native identity/action slots.`);
  const nativeTarget = new Function("target", targetSource);
  const container = { [activeProperty]: false }, nativeHeader = { active: false };
  const handler = new Function("container", "nativeHeader", nativeTargetName, `return ${handlerSource}`)(container, nativeHeader, nativeTarget);
  const target = (kind) => ({ closest(selector) {
    if (selector === "[data-hmb-native-identity],[data-hmb-native-actions]") return kind === "native" ? this : null;
    if (selector === headerSelector) return ["header", "control"].includes(kind) ? this : null;
    if (selector === "button,input,select,textarea,label,a" || selector === "button,input,select,textarea") return kind === "control" ? this : null;
    return null;
  } });
  for (const active of [false, true]) {
    container[activeProperty] = active; nativeHeader.active = active;
    for (const kind of ["body", "header", "control", "native"]) for (const button of [0, 1]) {
      let stopped = 0;
      handler({ button, target: target(kind), stopPropagation: () => { stopped++; } });
      const nativePass = kind === "native" || active && (kind === "header" || !headerSelector && kind === "body");
      assert.equal(stopped, button === 1 || nativePass ? 0 : 1,
        `${name}: middle-button pan, native slots and active header drag must pass; body/control left clicks remain isolated (${active}/${kind}/${button}).`);
    }
  }
}
assertNativeHeaderInteriorGuard(agentSource, {
  name: "Agent", handlerName: "stopInteriorNodeSelection", nativeTargetName: "hmbAgentNativeHeaderTarget",
  activeProperty: "__hmbAgentNativeHeaderActive", headerSelector: ".agent-topbar",
});
const agentNativeDragRules = /\.hmb-agent-dashboard\[data-hmb-native-header="active"\] \.agent-topbar(?::active)?\{cursor:(?:grab|grabbing)\}/g;
assert.equal([...agentSource.matchAll(agentNativeDragRules)].length, 2,
  "Only the active native title has its explicit grab/grabbing cursor pair.");
// The separate decorative scroll frame must pass every pointer event through.
// Ignore only that declaration under the exact single selector. Grouped
// selectors, other frame declarations and every interactive body rule remain.
const scrollFrameRule = /(^|\})\s*\.react-flow \[data-hmb-scroll-frame\]\s*\{([^{}]*)\}/g;
const passThrough = /(^|;)\s*pointer-events\s*:\s*none\s*!important\s*(?=;|$)/;
const onlyRunRule = /(^|\})\s*\.hmb-agent-dashboard \.agent-only-run\s*\{([^{}]*)\}/g;
const disabledControlsRule = /(^|\})\s*\.hmb-agent-dashboard :is\(button:disabled,\[role="button"\]\[aria-disabled="true"\],button\[inert\]\)\s*\{([^{}]*)\}/g;
const unexpectedHitRule = /(?:^|[;{])\s*cursor\s*:|pointer-events\s*:/m;
function agentBodyUnderTest(source) {
  return source.replace(agentNativeDragRules, "")
    .replace(scrollFrameRule, (rule, _boundary, declarations) =>
      rule.replace(declarations, declarations.replace(passThrough, "$1")))
    .replace(onlyRunRule, (rule, _boundary, declarations) =>
      rule.replace(declarations, declarations.replace(/(^|;)\s*cursor\s*:\s*pointer\s*(?=;|$)/, "$1")))
    .replace(disabledControlsRule, (rule, _boundary, declarations) =>
      rule.replace(declarations, declarations.replace(/(^|;)\s*cursor\s*:\s*not-allowed\s*(?=;|$)/, "$1")));
}
const frames = [...agentSource.matchAll(scrollFrameRule)];
assert.equal(frames.length, 1);
assert.match(frames[0][2], passThrough);
assert.doesNotMatch(
  agentBodyUnderTest(agentSource), unexpectedHitRule,
  "The remaining Agent body must inherit native cursor and hit testing; no broad pointer/cursor override is allowed.",
);
for (const prohibited of [
  ".agent-topbar { pointer-events: none !important; }",
  ".agent-topbar, .react-flow [data-hmb-scroll-frame] { pointer-events: none !important; }",
  ".react-flow [data-hmb-scroll-frame] { pointer-events: auto !important; }",
  ".react-flow [data-hmb-scroll-frame] { cursor: grab; pointer-events: none !important; }",
  ".hmb-agent-dashboard .agent-only-run { cursor: pointer; pointer-events: none; }",
  ".hmb-agent-dashboard .agent-only-run, .agent-topbar { cursor: pointer; }",
]) {
  assert.match(agentBodyUnderTest(prohibited), unexpectedHitRule);
}
assert.doesNotMatch(agentSource, /<select\b[^>]*class="agent-shot-select\b/i,
  "The singleton Agent must not render the retired header Shot selector.");
assert.doesNotMatch(agentSource, /<button\b[^>]*class="agent-only-toggle\b/i,
  "The mode selector replaces the retired independent Only toggle.");
assert.match(agentSource, /data-agent-shot="\$\{hmbAgentEscape\(state\.shot\.shot_uuid \|\| ""\)\}" aria-expanded="false"/,
  "Each native row must expose its exact Shot identity and accordion state.");
assert.match(agentSource, /const isRow = rawValue\?\.schema === "hmb-agent-shot-row" \|\| \/\^HMB_AGENT_SHOT_ROW_\[1-5\]\$\/\.test\(name\);/,
  "Agent identifies cold rows by parameter name even before their values arrive.");
assert.match(agentSource, /function hmbNativeUiImplementation\(container, props\) \{[\s\S]{0,160}hmbAgentSlot\(container, props\);[\s\S]{0,140}if \(isRow\) return hmbAgentShotRowWidget\(container, props\)/,
  "Native row props must dispatch to the independent retained row controller.");
assert.doesNotMatch(agentSource, /<(?:input|textarea)\b/i,
  "Agent model, prompt, tools and result fields must remain the native editor.");
const agentCustomButtons = [...agentSource.matchAll(/<button\b[^>]*class="([^"]+)"/g)]
  .map((match) => match[1].split(/\s+/)[0]);
assert.deepEqual([...new Set(agentCustomButtons)].sort(),
  ["agent-only-run", "agent-rebind-confirm", "agent-shot-indicator", "agent-shot-reset", "agent-shot-run", "agent-shot-tab"],
  "Custom Agent buttons are limited to execution, row selection, confirmed per-Shot reset and explicit recovery.");
assert.match(agentSource, /panel\.style\.display\s*=\s*manual\.required\s*\?\s*"flex"\s*:\s*"none"/,
  "Explicit recovery controls must stay hidden during ordinary Agent use.");
assert.match(agentSource, /if\(!ownsLifecycle\(\)\s*\|\|\s*!manual\?\.required\s*\|\|\s*live\.disabled\s*\|\|\s*container\.__hmbAgentManualPending/,
  "Recovery confirmation must reject stale, ordinary, disabled and already pending editors.");

for (const [name, source] of [
  ["PromptLibrary", promptSource],
  ["AgentLibrary", agentSource],
  ["ImageAssetLibrary", assetSource],
]) {
  assert.match(
    source,
    /export function hmbGuardSelectedNodeKeyboardDelete\(container, event\)/,
    `${name} must expose the selected-node keyboard deletion guard.`,
  );
  assert.match(
    source,
    /stopNodeDeleteShortcut/,
    `${name} must keep widget-interior deletion keys from bubbling to React Flow.`,
  );
  assert.match(source, /data-hmb-node-delete-protected/);
  assert.match(source, /event\.preventDefault\?\.\(\)/);
  assert.match(source, /event\.stopImmediatePropagation\?\.\(\)/);
  assert.match(source, /removeAttribute\?\.\("data-hmb-node-delete-protected"\)/);
}
assert.match(agentSource, /window\.addEventListener\("keydown", stopSelectedNodeDeleteShortcut, true\)/);
assert.match(videoSource, /window\.addEventListener\("keydown", stopSelectedNodeDeleteShortcut, true\)/);
assert.match(promptSource, /window\.addEventListener\("keydown", stopSelectedNodeDeleteShortcut, true\)/);
assert.match(agentSource, /window\.removeEventListener\("keydown", stopSelectedNodeDeleteShortcut, true\)/);
assert.match(videoSource, /window\.removeEventListener\("keydown", stopSelectedNodeDeleteShortcut, true\)/);
assert.match(promptSource, /listeners\.push\(\[window, "keydown", stopSelectedNodeDeleteShortcut, true\]\)/);
assert.match(assetSource, /on\(window, "keydown", stopSelectedNodeDeleteShortcut, true\)/);
for (const [name, source] of [
  ["PromptLibrary", promptSource],
  ["AgentLibrary", agentSource],
  ["ImageAssetLibrary", assetSource],
]) {
  assert.match(
    source,
    /stopInteriorNodeSelection/,
    `${name} must reserve whole-node selection and resize activation for the native title bar.`,
  );
}
assert.match(
  videoSource,
  /export function hmbInstallPickerInteractionIsolation\(container, cleanupList\)/,
  "VideoPicker must keep one delegated interaction-isolation controller.",
);
assert.match(
  videoSource,
  /const delegatedEvents = \["pointerdown", "mousedown", "click", "dblclick"\]/,
  "VideoPicker must delegate pointer isolation instead of installing listeners per row.",
);
assert.match(
  videoSource,
  /stopDelegatedInteraction[\s\S]*?target\?\.closest\?\.\(interactionSelector\)[\s\S]*?if \(!interaction\) return;[\s\S]*?event\.stopPropagation\?\.\(\)/,
  "VideoPicker control events stay isolated without consuming panel-background gestures.",
);

// Each custom widget updates only its own parameter. The visible picker commits
// HMB_PICKER_STATE; the hidden bridge commits only HMB_PICKER_COMMAND.
assert.match(
  videoSource,
  /hmbDeliverPickerStateIfMounted\(\s*container,\s*props\.onChange,\s*JSON\.parse\(JSON\.stringify\(normalized\)\),?\s*\)/s,
  "Picker state publication must be gated by the mounted-widget lifecycle before invoking onChange.",
);
assert.match(
  videoSource,
  /export function hmbDeliverPickerStateIfMounted\(container, onChange, value\)[\s\S]*?container\.__hmbVideoPickerDeleted === true[\s\S]*?onChange\(value\)/,
  "A deleted Picker must refuse late widget publications while a mounted Picker still delivers them.",
);
assert.match(videoSource, /HMB_VIDEO_PICKER_COMMAND_REGISTRY_KEY/);
assert.match(commandSource, /return latestProps\.onChange\(command\)/);
assert.match(commandSource, /registry\.set\(runtimeId, \{ token, dispatch \}\)/);
assert.doesNotMatch(commandSource, /react-flow|parentElement|closest\?|querySelector\?/i);
assert.doesNotMatch(videoSource, /pending_action:\s*"(?:read_scene|run_video|render_snapshot|stop_read)"/);
assert.doesNotMatch(videoSource, /commitAndRemount/);
assert.doesNotMatch(videoSource, /HMBVideoPickerLibraryWidget\(container,\s*\{/);
assert.equal(typeof pickerModule.hmbRememberPendingPickerStateEcho, "function");
assert.equal(typeof pickerModule.hmbConsumePendingPickerStateEcho, "function");
assert.match(videoSource, /const commit = \(next, options = \{\}\) =>/);
assert.match(
  videoSource,
  /options && options\.suppressMatchingEcho === true[\s\S]*?hmbRememberPendingPickerStateEcho\(container, normalized, props\)/,
);
assert.match(
  videoSource,
  /container\.__hmbVideoPickerControllerUpdate\s*=\s*\(nextProps\)\s*=>\s*\{[\s\S]*?if \(hmbConsumePendingPickerStateEcho\(container, nextProps \|\| \{\}\)\) \{[\s\S]*?acceptMatchingPickerStateEchoWithoutDom\(nextProps \|\| \{\}\);\s*return;/s,
  "An exact local echo must accept transport metadata without repainting the already-correct Loader DOM.",
);

const localPickerEcho = {
  state_revision: 41,
  state_writer: "widget",
  state_published_at_ms: 123456,
  frontend_seen_revision: 40,
  status: "READY",
  message: "Local selection",
};
const pickerEchoContainer = {};
pickerModule.hmbRememberPendingPickerStateEcho(
  pickerEchoContainer,
  localPickerEcho,
  { disabled: false },
);
assert.equal(
  pickerModule.hmbConsumePendingPickerStateEcho(
    pickerEchoContainer,
    {
      value: {
        ...localPickerEcho,
        state_writer: "python",
        frontend_seen_revision: 41,
      },
      disabled: false,
    },
  ),
  true,
  "Transport-only Python ownership metadata must not remount an otherwise exact safe local echo.",
);
assert.equal(pickerEchoContainer.__hmbPendingPickerStateEchoes, undefined);

const pickerBackendUpdateContainer = {};
pickerModule.hmbRememberPendingPickerStateEcho(
  pickerBackendUpdateContainer,
  localPickerEcho,
  { disabled: false },
);
assert.equal(
  pickerModule.hmbConsumePendingPickerStateEcho(
    pickerBackendUpdateContainer,
    {
      value: {
        ...localPickerEcho,
        state_writer: "python",
        frontend_seen_revision: 41,
        status: "RUNNING",
        message: "Authoritative Maya progress",
      },
      disabled: false,
    },
  ),
  false,
  "A functional Python status/progress update must use the normal authoritative render path.",
);
pickerModule.hmbClearPendingPickerStateEcho(pickerBackendUpdateContainer);

const pickerNewRevisionContainer = {};
pickerModule.hmbRememberPendingPickerStateEcho(
  pickerNewRevisionContainer,
  localPickerEcho,
  { disabled: false },
);
assert.equal(
  pickerModule.hmbConsumePendingPickerStateEcho(
    pickerNewRevisionContainer,
    {
      value: {
        ...localPickerEcho,
        state_revision: 42,
        state_writer: "python",
        state_published_at_ms: 123457,
        frontend_seen_revision: 42,
      },
      disabled: false,
    },
  ),
  false,
  "A newer Python revision must never be consumed as a disposable local echo.",
);
pickerModule.hmbClearPendingPickerStateEcho(pickerNewRevisionContainer);

const pickerDisabledUpdateContainer = {};
pickerModule.hmbRememberPendingPickerStateEcho(
  pickerDisabledUpdateContainer,
  localPickerEcho,
  { disabled: false },
);
assert.equal(
  pickerModule.hmbConsumePendingPickerStateEcho(
    pickerDisabledUpdateContainer,
    { value: localPickerEcho, disabled: true },
  ),
  false,
  "A host disabled-state change must never be consumed as a local picker echo.",
);
pickerModule.hmbClearPendingPickerStateEcho(pickerDisabledUpdateContainer);

const pickerResolutionHandler = videoSource.slice(
  videoSource.indexOf('on(container.querySelector("#playblast-resolution")'),
  videoSource.indexOf('on(container.querySelector("#clear-activity-log")'),
);
assert.doesNotMatch(
  pickerResolutionHandler,
  /suppressMatchingEcho:\s*true/,
  "Resolution changes need the normal morph to refresh the resolution summary, message, and activity log.",
);
const pickerSelectionHandler = videoSource.slice(
  videoSource.indexOf("const toggleSharedLoaderVideoSelection ="),
  videoSource.indexOf("const commitSharedLoaderVideoDrag ="),
);
assert.match(
  pickerSelectionHandler,
  /hmbApplySelectedVideoAssetOrderToDom\(\s*container,\s*nextState/,
  "UID selection must update outline/order fields locally without rebuilding every media row.",
);
assert.match(
  pickerSelectionHandler,
  /suppressMatchingEcho:\s*true/,
  "The exact retained-mode selection echo must be quarantined after local row feedback.",
);
assert.match(pickerSelectionHandler, /selectionSurface\?\.getAttribute\?\.\("aria-disabled"\) === "true"/);
assert.match(pickerSelectionHandler, /container\.__hmbSuppressVideoSelectionClick/);
const pickerDelegationHandler = videoSource.slice(
  videoSource.indexOf("export function hmbInstallVideoAssetRootDelegation"),
  videoSource.indexOf("export function hmbSetVideoPickerCanvasMotion"),
);
assert.match(pickerDelegationHandler, /container\.addEventListener\("click", delegatedClick\)/);
assert.match(pickerDelegationHandler, /container\.addEventListener\("keydown", delegatedKeydown\)/);
assert.match(pickerDelegationHandler, /\["Enter", " "\]\.includes\(event\?\.key\)/);
assert.doesNotMatch(
  videoSource,
  /querySelectorAll\("\[data-(?:play|toggle|delete)-video-uid\]"\)\.forEach\([\s\S]{0,900}?on\([^,]+,\s*"(?:click|keydown)"/,
  "Video cards must not regain per-row click/keyboard listeners after root delegation.",
);
const pickerPlaybackHandlerStart = videoSource.indexOf("const playInPreview =");
const pickerPlaybackHandler = videoSource.slice(
  pickerPlaybackHandlerStart,
  videoSource.indexOf("const toggleVideoSelection =", pickerPlaybackHandlerStart),
);
assert.match(pickerPlaybackHandler, /container\.querySelector\("#picker-video"\)/);
assert.match(pickerPlaybackHandler, /container\.__hmbAutoplayVideoUid = uid/);
assert.match(pickerPlaybackHandler, /container\.__hmbForceVideoPreviewUid = uid/);
assert.match(
  pickerPlaybackHandler,
  /const nextState = livePreviewUid === uid[\s\S]*hmbPreviewVideoAsset\(liveState, uid\)[\s\S]*hmbPatchVideoPickerPreviewDom\(container, nextState[\s\S]*mediaController\.refresh\(nextState\)[\s\S]*commit\(nextState, \{ suppressMatchingEcho: true \}\)/,
);
assert.doesNotMatch(
  pickerPlaybackHandler,
  /video-asset-thumb-media|\bmedia\.play|\bmedia\.pause|\botherMedia\b/,
  "Catalog play controls must route only the main preview player.",
);
const pickerSearchHandler = videoSource.slice(
  videoSource.indexOf('const outlinerSearchInput = container.querySelector("#outliner-search")'),
  videoSource.indexOf('const outlinerScroll = container.querySelector(".outliner-scroll")'),
);
assert.match(
  pickerSearchHandler,
  /dueAtMs: Date\.now\(\) \+ 180/,
  "Outliner search publication must remain debounced.",
);
assert.match(
  pickerSearchHandler,
  /hmbRenderPickerOutlinerLocal\([\s\S]*?container,[\s\S]*?localState,[\s\S]*?tr,[\s\S]*?pickerLocalInteractionLocked\(localState\),[\s\S]*?\)/,
  "Outliner search must filter its visible rows immediately.",
);
assert.match(
  pickerSearchHandler,
  /suppressMatchingEcho: true/,
  "Outliner search may consume only its exact fully-rendered echo.",
);
const pickerCameraHandler = videoSource.slice(
  videoSource.indexOf('container.querySelectorAll("[data-camera-path]")'),
  videoSource.indexOf('container.querySelectorAll("[data-color]")'),
);
assert.doesNotMatch(
  pickerCameraHandler,
  /suppressMatchingEcho:\s*true/,
  "Camera changes need the normal morph to refresh the active camera and output controls.",
);
const pickerClearLogHandler = videoSource.slice(
  videoSource.indexOf('on(container.querySelector("#clear-activity-log")'),
  videoSource.indexOf('const outlinerSearchInput = container.querySelector("#outliner-search")'),
);
assert.doesNotMatch(
  pickerClearLogHandler,
  /suppressMatchingEcho:\s*true/,
  "Clearing the activity log needs the normal morph to clear visible text, message, and button state.",
);
const pickerVisibilityHandler = videoSource.slice(
  videoSource.indexOf('const toggleOutlinerVisibility = (path) =>'),
  videoSource.indexOf('on(outlinerScroll, "pointerdown"'),
);
assert.match(
  pickerVisibilityHandler,
  /availability\.operationBusy \|\| container\.__hmbPickerOperationSubmissionPending[\s\S]*?hmbRenderPickerOutlinerLocal[\s\S]*?suppressMatchingEcho: outlinerUpdated/,
  "Visibility is guarded during active work and publishes only after the local Outliner is complete.",
);
assert.doesNotMatch(
  videoSource,
  /\.outliner-row\{transition:|transition:[^}]*background-color/,
  "Selection-bearing backgrounds must update instantly instead of flashing through a transition.",
);
assert.equal(
  (promptSource.match(/\bremount\(null, true, false, \{ capturedUiFor: state \}\);/g) || []).length,
  1,
  "Prompt must mount the selected page once without capturing empty startup DOM.",
);
assert.doesNotMatch(promptSource, /\bremount\(\);/, "Startup must not rebuild a second empty page.");
assert.equal(
  (promptSource.match(/\bremount\(null, !hadUncommittedText, publisherChanged\);/g) || []).length,
  1,
  "Authoritative props must protect pending text and pass the publisher change to the remount.",
);
assert.match(
  promptSource,
  /export function hmbCommitLocalPromptStructure[\s\S]*?hmbCaptureUiBeforeStateEmit\(container, state\);[\s\S]*?rollbackValue[\s\S]*?committedState = remount\(null, false, false, \{ capturedUiFor: state \}\) \|\| state[\s\S]*?hmbSchedulePromptInteractionCommit\(container, props, committedState,[\s\S]*?remount\(rollbackState\)/,
  "Prompt structural source edits must repaint before publishing without waiting for a Picker props event.",
);
assert.match(
  promptSource,
  /hmbRestorePromptShotInteraction\(container, rollbackState\);\s*remount\(rollbackState, false, true\);/,
  "A failed prepared Shot switch must restore the prior Shot's interaction state and editor.",
);
assert.match(
  promptSource,
  /if \(!disabledChanged && hmbPromptCanonicalStatesEqual\(normalizedCurrentState, normalizedNextState\)\) \{[\s\S]*?return;[\s\S]*?\}[\s\S]*?state = normalizedNextState;[\s\S]*?hmbRememberPromptRevisionState\(container, state, state\.disabled, false\);[\s\S]*?if \(shotRegionOnly\) \{[\s\S]*?hmbApplyPromptShotFeedback\(container, state\);[\s\S]*?\} else \{\s*remount\(null, !hadUncommittedText, publisherChanged\);/,
  "A newer state must patch only the Shot selector when possible and reserve full Prompt remounting for other authoritative changes.",
);
assert.match(promptSource, /hmbCapturePromptControlFocus\(container\)[\s\S]*?hmbRestorePromptControlFocus\(container\)/, "Prompt structural refreshes must preserve non-text control focus.");
assert.match(promptSource, /container\.__hmbPromptLibraryApplyProps/, "Prompt must reuse one mounted controller across host refreshes.");
assert.match(promptSource, /data-image-drag-handle draggable=/);
const orderEvents = promptSource.match(/for \(const type of (\[[^\]]+\])\) \{\s*container\.addEventListener\(type, orderInteraction, true\);\s*listeners\.push\(\[container,type,orderInteraction,true\]\);/);
assert.ok(orderEvents, "Prompt must own and release delegated order listeners for dynamic image rows.");
for (const event of ["dragstart","dragover","drop","dragend"]) assert.ok(JSON.parse(orderEvents[1]).includes(event));
assert.match(promptSource, /export function moveImageRowWithoutReset\(state, sourceIndex, targetIndex\)/);
assert.match(promptSource, /export function removeImageRowAndPromote\(state, sourceIndex\)/);
assert.match(promptSource, /state\.images\.splice\(index, 1\)/);
assert.match(
  promptSource,
  /if \(kind === "image"\) \{[\s\S]*?removeImageRowAndPromote\(state, index\)/,
  "Image X must delete the selected row instead of clearing a middle slot.",
);
assert.doesNotMatch(
  promptSource,
  /target\[index\] = kind === "image" \? defaultImage\(slot\)/,
  "Middle image deletion must not leave an empty numbered line.",
);
assert.match(
  videoSource,
  /READ request submitted through HMB_PICKER_COMMAND\. Waiting for Python acknowledgement\./,
  "VideoPicker must not report READ completion before Python acknowledgement.",
);
assert.match(
  videoSource,
  /READ transport timed out before Python acknowledgement \(20 seconds\)\./,
  "VideoPicker must release the local pending state when Python does not acknowledge READ.",
);
assert.match(videoSource, /const action = processPid > 0 \? "stop_read" : "cancel_pending";/);
assert.match(videoSource, /target_action_id: target\.id/, "Stop must target the acknowledged READ, including requests without a process PID.");
assert.match(videoSource, /container\.__hmbStoppingReadKey === target\.key/, "A second click must not submit another cancellation.");

assert.match(videoSource, /const HMB_DEFAULT_NODE_WIDTH = 1600;/, "Picker must start at the requested 1600px width.");
assert.match(videoSource, /const HMB_DEFAULT_NODE_HEIGHT = 1200;/, "Picker must retain the 1200px expanded default height.");
assert.match(videoSource, /const HMB_MIN_NODE_HEIGHT = 1151;/, "Picker must preserve the established manual-resize floor.");
assert.doesNotMatch(videoSource, /class="step-nav"|\.step-nav\{|\.step\.active\{|1&nbsp;/);
assert.match(videoSource, /\.app-header\{height:68px;display:flex;align-items:center;justify-content:space-between/);
assert.match(
  videoSource,
  /\.scene-load-bar\{height:36px;flex:0 0 36px;display:grid;grid-template-columns:auto minmax\(120px,1fr\) auto auto max-content max-content max-content max-content;/,
  "The reduced Maya Scene bar must reserve eight columns for path, actions, Original, Mask, Depth, and Motion Guide.",
);
assert.match(videoSource, /\.scene-path-input\{height:25px;/);
assert.match(videoSource, /\.scene-load-bar button\{height:25px;/);
assert.match(
  videoSource,
  /\.palette-button\{width:20px;height:20px[\s\S]*?\.palette-pattern-chip\{[^}]*width:20px;height:20px;flex:0 0 20px\}[\s\S]*?\.palette-pattern-visual\{[^}]*transform:scale\(1\.1\)[^}]*pointer-events:none\}/,
  "Only the four Object pattern visuals must paint 10% larger while the button and flex hitbox remain 20px.",
);
assert.match(
  videoSource,
  /objectOptions\.map\(\(name\) => `<span class="palette-pattern-chip"><button[\s\S]*?<span class="palette-pattern-visual" aria-hidden="true" style=/,
  "Each Object option must retain one interactive button and add one non-interactive visual layer.",
);
assert.doesNotMatch(videoSource, /\.palette-pattern-chip>\.palette-button\{[^}]*transform:/);
assert.match(videoSource, /id="depth-playblast-toggle"/);
assert.match(videoSource, /id="mask-playblast-toggle"/);
assert.match(videoSource, /id="motion-guide-toggle"/);
assert.doesNotMatch(videoSource, /Unassigned polygon geometry is rendered pure black\./, "The removed black-unassigned render policy must not return to the Picker UI.");
assert.match(
  videoSource,
  /const liveSlot = 1;/,
  "Generate keeps the canonical initial @video1 Color destination without turning Color Pick bindings into a prerequisite.",
);
assert.doesNotMatch(
  videoSource,
  /const playblastSlot = \(state\.depth_enabled \|\| state\.motion_guide_enabled\)/,
  "Color-only generation must not fall back to whichever auxiliary video is selected.",
);
assert.doesNotMatch(
  videoSource,
  /playblastBindingReady|bindingReady/,
  "Button availability must not create a Color Pick prerequisite.",
);
assert.match(
  videoSource,
  /playblastEnabled:[\s\S]*?&& readSnapshotReady[\s\S]*?&& cameraReady[\s\S]*?&& outputReady/,
);
assert.match(
  videoSource,
  /snapshotEnabled:\s*!operationBusy[\s\S]*?&& snapshotReadReady[\s\S]*?&& cameraReady[\s\S]*?&& outputReady/,
  "Snapshot availability keeps completed READ, camera, frame, and output technical conditions, including retry after capture failure.",
);
assert.match(videoSource,
  /const snapshotReadReady = readSnapshotReady \|\| \([\s\S]*?!!state\.native_read_ready && validFile && !sceneChanged[\s\S]*?\["FAILED", "CANCELLED"\]\.includes\(sceneStage\)/,
  "Snapshot failure recovery must never bypass completed READ or the unchanged valid Maya scene requirement.");
assert.doesNotMatch(videoSource, /PLAYBLAST requires[^\n]*Color Pick binding/);
assert.doesNotMatch(videoSource, /SNAPSHOT requires[^\n]*Color Pick binding/);
assert.match(videoSource, /const HMB_PICKER_MAX_SELECTED_VIDEOS = 10;/);
assert.match(videoSource, /export function hmbSelectedVideoAssets/);
assert.match(videoSource, /export function hmbToggleVideoAssetSelection/);
assert.match(videoSource, /export function hmbMoveSelectedVideoAsset/);
assert.match(videoSource, /export function hmbApplySelectedVideoAssetOrderToDom/);
assert.match(videoSource, /export function hmbInstallVideoAssetDragReorder/);
assert.match(videoSource, /export function hmbPreviewVideoAsset/);
assert.match(videoSource, /export function hmbDeleteVideoAsset/);
assert.match(
  videoSource,
  /<video class="video-asset-thumb-media"[^>]*draggable="false"[^>]*aria-hidden="true"><\/video>/,
  "Catalog videos remain static thumbnail media and cannot steal the selected-card drag.",
);
assert.match(
  videoSource,
  /<button type="button" class="video-asset-play" data-play-video-uid=/,
  "Only the centered button owns catalog play/pause routing.",
);
assert.match(
  videoSource,
  /class="video-asset-copy" data-toggle-video-uid=[^>]*role="button"[^>]*aria-disabled=/,
  "The complete lower copy region owns selection and its accessible disabled state.",
);
assert.doesNotMatch(videoSource, /syncInlineVideoIndicator|toggleInlineVideo/);
assert.match(
  videoSource,
  /\.video-asset-card\.selected\{border-width:2px;[^}]*box-shadow:0 0 0 2px rgba\(var\(--selection-rgb\),\.82\),0 0 28px rgba\(var\(--selection-rgb\),\.62\)/,
  "Video selection uses the stronger two-pixel neon treatment.",
);
const pickerMoveContract = videoSource.slice(
  videoSource.indexOf("export function hmbMoveSelectedVideoAsset"),
  videoSource.indexOf("export function hmbPreviewVideoAsset"),
);
assert.match(pickerMoveContract, /ordered\.splice\(currentIndex, 1\)/);
assert.match(
  pickerMoveContract,
  /const retainedPreviewUid = clean\(state\?\.preview_video_uid \|\| state\?\.selected_video_uid\)/,
  "Reordering keeps the current preview/playback target independent of @video order.",
);
assert.match(
  pickerMoveContract,
  /hmbApplyVideoAssetSelection\(state, ordered, retainedPreviewUid\)/,
);
const pickerDragContract = videoSource.slice(
  videoSource.indexOf("export function hmbInstallVideoAssetDragReorder"),
  videoSource.indexOf("export function hmbPreviewVideoAsset"),
);
assert.match(
  pickerDragContract,
  /closest\?\.\("\[data-play-video-uid\], \[data-delete-video-uid\]"\)/,
);
assert.doesNotMatch(pickerDragContract, /data-toggle-video-uid/);
assert.match(pickerDragContract, /container\.__hmbSuppressVideoSelectionClick = true/);
assert.match(
  pickerDragContract,
  /container\.addEventListener\(eventName, handler, true\)/,
  "Video reorder events must survive card morphs through capture-phase delegation.",
);
assert.match(
  pickerDragContract,
  /setTimeout\(\(\) => \{ delete container\.__hmbSuppressVideoSelectionClick; \}, 0\)/,
);
assert.match(
  pickerDragContract,
  /hmbMoveSelectedVideoAssetInWorkspace\([\s\S]*?liveState,[\s\S]*?session\.workspaceUuid,[\s\S]*?sourceUid,[\s\S]*?targetIndex/,
  "Compact and expanded drag commits must preserve the card's exact Shot owner.",
);
assert.match(
  pickerDragContract,
  /session\.targetUid = targetUid[\s\S]*?finalize\("drop"\)[\s\S]*?finalize\("dragend"\)/,
  "Dragend must commit the last valid target if the embedded host swallows drop.",
);
assert.match(pickerDragContract, /hmbApplySelectedVideoAssetOrderToDom\(container, nextState\)/);
assert.doesNotMatch(videoSource, /on\(card, "(?:dragstart|dragover|drop|dragend)"/);
const pickerDeleteContract = videoSource.slice(
  videoSource.indexOf("export function hmbDeleteVideoAsset"),
  videoSource.indexOf("\nfunction defaultState"),
);
assert.match(pickerDeleteContract, /videos: remaining/);
assert.doesNotMatch(pickerDeleteContract, /unlink|removeItem|deleteFile/);
assert.match(videoSource, /function hmbVideoAssetRole/);
assert.match(videoSource, /if \(role\.includes\("motion"\)\) return "Motion Guide"/);
assert.match(videoSource, /if \(role\.includes\("depth"\)\) return "Depth"/);
const pickerGenerateContract = videoSource.slice(
  videoSource.indexOf('on(container.querySelector("#run-video")'),
  videoSource.indexOf('on(container.querySelector("#playblast-resolution")'),
);
assert.match(pickerGenerateContract, /const liveSlot = 1;/);
assert.match(pickerGenerateContract, /include_original: originalEnabled/);
assert.match(pickerGenerateContract, /include_mask: maskEnabled/);
assert.match(pickerGenerateContract, /include_depth: depthEnabled/);
assert.match(pickerGenerateContract, /include_motion_guide: motionGuideEnabled/);
assert.doesNotMatch(pickerGenerateContract, /Generate requested for new history assets:/,
  "Only the accepted worker operation publishes generation start");
assert.match(pickerGenerateContract, /PLAYBLAST could not be delivered/,
  "A failed command delivery still reports its error");
assert.match(
  videoSource,
  /\.snapshot-toolbar\{[^}]*display:grid;grid-template-columns:3fr 3fr minmax\(112px,2fr\);align-items:center;gap:8px/,
  "Snapshot buttons are equally wide and reserve the last quarter for the camera.",
);
assert.match(videoSource, /\.snapshot-toolbar>button\{[\s\S]*?white-space:nowrap;overflow:hidden;text-overflow:ellipsis/);
assert.match(videoSource, /\.snapshot-toolbar #delete-snapshot\{width:auto;min-width:0/);
assert.match(
  videoSource,
  /\.snapshot-toolbar \.output-camera-inline\{width:100%;height:29px;[^}]*grid-template-columns:max-content minmax\(0,1fr\);align-items:center/,
  "The camera control keeps its menu accessible in the narrow column.",
);
assert.match(videoSource, /\.snapshot-toolbar \.output-camera-label\{white-space:nowrap;line-height:29px\}/);
assert.match(
  videoSource,
  /\.snapshot-toolbar \.camera-fixed,\.snapshot-toolbar \.camera-dropdown\{[\s\S]*?min-height:29px;max-height:29px/,
);
assert.match(
  videoSource,
  /\.generate-playblast-toolbar\{[^}]*min-height:42px;flex:0 0 42px;[^}]*display:flex;[^}]*border-bottom:/,
  "Generate Playblast must occupy one dedicated 42px row immediately below Snapshot/CAM.",
);
assert.doesNotMatch(videoSource, /class="(?:playblast-settings-toolbar|settings-grid-inline|settings-compact-row)"/);
const frameStripMarkup = videoSource.slice(
  videoSource.indexOf('<div class="frame-info-strip">'),
  videoSource.indexOf('<div class="snapshot-toolbar">'),
);
assert.match(frameStripMarkup, /<select[^>]*id="playblast-resolution"/);
assert.match(frameStripMarkup, /<input[^>]*id="playblast-custom-resolution"/);
assert.match(frameStripMarkup, /frame-output-format[\s\S]*?H\.264/);
assert.doesNotMatch(videoSource, /playblast-settings-heading|tr\.playblastSettings|PLAYBLAST SETTINGS/);
assert.doesNotMatch(videoSource, /settings-action-inline/);
const viewportSizing = videoSource.slice(
  videoSource.indexOf("function hmbPickerViewportPanelRequiredHeight("),
  videoSource.indexOf("function hmbPickerOutlinerPanelRequiredHeight("),
);
assert.match(viewportSizing, /\["\.snapshot-toolbar", 42\]/);
assert.match(viewportSizing, /\["\.generate-playblast-toolbar", 42\]/);
assert.match(viewportSizing, /\["\.frame-info-strip", 36\]/);
assert.doesNotMatch(viewportSizing, /playblast-settings-toolbar/, "The deleted settings row must not reserve space.");
assert.match(
  videoSource,
  /const HMB_RIGHT_SECTION_DEFAULT_HEIGHTS = \{ settings: 217, color: 628, log: 208 \};/,
  "Merging output settings must preserve the existing video assets and log heights.",
);
assert.match(videoSource, /querySelector\?\.\("#playblast-resolution"\)/);
assert.match(videoSource, /value: "1280x720", width: 1280, height: 720/);
assert.match(videoSource, /value: "1920x1080", width: 1920, height: 1080/);
assert.match(videoSource, /id="playblast-resolution"/);
assert.match(videoSource, /output_width: Number\(currentLocal\.output_width \|\| 1280\)/);
assert.match(videoSource, /output_height: Number\(currentLocal\.output_height \|\| 720\)/);
assert.match(videoSource, /function hmbApplyPickerInitialNodeSizeOnce\(container\)/);
assert.match(
  videoSource,
  /stopDelegatedInteraction/,
  "Picker delegated interior clicks must not select or resize the node; the native title bar owns activation.",
);
assert.match(
  videoSource,
  /container\.classList\?\.remove\("nodrag", "nopan"\);/,
  "Picker must clear stale canvas-gesture blockers from its persistent host.",
);
assert.match(videoSource, /clip\?\.classList\?\.add\("nodrag"\);/);
assert.doesNotMatch(
  videoSource,
  /const scrollSelectors = /,
  "Picker broad panels must not consume the wheel that Griptape uses for zoom.",
);
assert.match(
  promptSource,
  /const canvasPanRoots = \[\s*container\.querySelector\?\.\("\.hmb-dashboard-clip"\),\s*container\.querySelector\?\.\("\.hmb-dashboard"\),\s*\]\.filter\(Boolean\);/,
  "Prompt must identify the persistent roots whose stale pan/wheel guards need clearing.",
);
assert.match(
  promptSource,
  /canvasPanRoots\.forEach\(\(element\) => element\.classList\?\.remove\("nopan", "nowheel"\)\);/,
);
assert.match(
  promptSource,
  /stopInteriorNodeSelection/,
  "Prompt interior clicks must not select or resize the node; the native title bar owns activation.",
);
assertNativeHeaderInteriorGuard(promptSource, {
  name: "Prompt", handlerName: "stopInteriorNodeSelection", nativeTargetName: "hmbPromptNativeHeaderTarget",
  activeProperty: "__hmbPromptNativeHeaderActive", headerSelector: ".topbar",
});
assertNativeHeaderInteriorGuard(seedanceSource, {
  name: "Seedance", handlerName: "stopInteriorSelection", nativeTargetName: "hmbNativeHeaderTarget",
  activeProperty: "unused", headerSelector: "",
});
assert.match(promptSource, /container\.querySelector\?\.\("\.image-card"\)/);
assert.match(
  promptSource,
  /imageSourceBinding\?\.classList\?\.remove\("nodrag", "nopan", "nowheel"\);/,
  "IMAGE SOURCE BINDING must release its former full-card gesture isolation.",
);
assert.match(
  promptSource,
  /for \(const event of \["pointerdown", "mousedown", "click", "dblclick"\]\)\s*\{\s*container\.addEventListener\(event, stopControlPointer\)/,
  "Prompt controls must still stop node/canvas pointer gestures.",
);
assert.match(
  videoSource,
  /delegatedEvents\.forEach\(\(eventName\) => \{/,
  "Picker controls must keep delegated node/canvas pointer isolation.",
);
assert.match(
  pickerModule.hmbInstallPickerInteractionIsolation.toString(),
  /element\.classList\?\.add\("nodrag", "nopan"\);/,
  "Picker concrete controls retain their native pointer and wheel behavior.",
);
assert.match(
  promptModule.hmbInstallPromptInteractionIsolation.toString(),
  /const missing = \["nodrag", "nopan"\]\.filter\(name => !element\.classList\?\.contains\?\.\(name\)\);\s*if \(missing\.length\) element\.classList\?\.add\(\.\.\.missing\);/,
  "Prompt preserves native click and drag isolation without rewriting classes already present.",
);
const promptIsolationClasses = new Set(["nodrag"]);
const promptIsolationClassWrites = [];
const promptIsolationControl = {
  classList: {
    contains(name) { return promptIsolationClasses.has(name); },
    add(...names) { promptIsolationClassWrites.push(names); names.forEach(name => promptIsolationClasses.add(name)); },
  },
  closest() { return null; },
  addEventListener() {},
};
const promptIsolationContainer = {
  classList: { remove() {} }, querySelector() { return null; },
  querySelectorAll(selector) { return selector.split(",").includes("input") ? [promptIsolationControl] : []; },
};
const promptIsolationListeners = [];
promptModule.hmbInstallPromptInteractionIsolation(promptIsolationContainer, promptIsolationListeners, false);
promptModule.hmbInstallPromptInteractionIsolation(promptIsolationContainer, promptIsolationListeners, false);
assert.deepEqual([...promptIsolationClasses].sort(), ["nodrag", "nopan"].sort());
assert.deepEqual(promptIsolationClassWrites, [["nopan"]], "Only the missing gesture classes are written once.");
assert.equal(promptIsolationListeners.length, 0, "Refreshing controls must not add delegated listeners.");
assert.match(videoSource, /class="hmbvp-clip nodrag"/);
assert.ok(
  (promptSource.match(/"lostpointercapture", (?:cancelHandler|cancelDrag)/g) || []).length >= 3,
  "Every Prompt pointer-capture gesture needs a lostpointercapture cancel path.",
);
assert.ok(
  (promptSource.match(/"blur", (?:cancelHandler|cancelDrag), true/g) || []).length >= 6,
  "Prompt gesture setup and teardown must both cover window blur.",
);
assert.ok(
  (promptSource.match(/"visibilitychange", visibilityHandler/g) || []).length >= 6,
  "Prompt gesture setup and teardown must both cover document visibility loss.",
);
assert.match(
  promptSource,
  /function hmbSnapshotPromptGroupHeightStorage\(container, key\)/,
  "Prompt resize cancellation must snapshot the pre-gesture stored group height.",
);
assert.match(
  promptSource,
  /function hmbRestorePromptGroupHeightStorage\(container, key, snapshot\)/,
  "Prompt resize cancellation must restore the exact stored-height presence and value.",
);
assert.ok(
  (promptSource.match(/const groupLayoutBefore = hmbSnapshotPromptGroupLayout\(container, state\)/g) || []).length >= 2,
  "Both Prompt group and keep-out resize gestures must snapshot the complete group layout before mutation.",
);
assert.ok(
  (promptSource.match(/hmbRestorePromptGroupLayout\(container, state, groupLayoutBefore\)/g) || []).length >= 2,
  "Both Prompt cancellation paths must roll back the complete group layout without emitting.",
);
assert.match(
  promptSource,
  /function hmbSnapshotPromptGroupLayout\(container, state\)[\s\S]*?storage: Object\.fromEntries\(HMB_GROUP_KEYS\.map[\s\S]*?cards: HMB_GROUP_KEYS\.map/,
  "A Prompt resize snapshot must cover every group storage entry and every group card DOM geometry.",
);
assert.match(
  promptSource,
  /function hmbRestorePromptGroupLayout\(container, state, snapshot\)[\s\S]*?HMB_GROUP_KEYS\.forEach[\s\S]*?hmbRestorePromptGroupHeightStorage[\s\S]*?snapshot\.cards/,
  "Prompt cancellation must restore all group state, memory, dataset, and card geometry changed by fit normalization.",
);
assert.ok(
  (promptSource.match(/hmbRestorePromptInlineStyles\(nodeShell, outerNodeStylesBefore\)/g) || []).length >= 2,
  "Both Prompt cancellation paths must restore the outer node's pre-gesture geometry.",
);
assert.match(
  promptSource,
  /const textareaStateBefore = hmbSnapshotPromptObjectEntry\([\s\S]*?hmbRestorePromptObjectEntry\(state\.ui\.textarea_heights, key, textareaStateBefore\)/,
  "Keep-out cancellation must restore its raw textarea-height entry as well as group geometry.",
);
assert.match(
  videoSource,
  /handle\.addEventListener\?\.\("lostpointercapture", cancel\)/,
  "Picker section resizing must cancel when pointer capture is lost.",
);
assert.match(
  videoSource,
  /window\.addEventListener\("blur", cancel, true\)/,
  "Picker section resizing must cancel when the app loses focus.",
);
const pickerSectionResizeStart = videoSource.indexOf(
  'container.querySelectorAll("[data-resize-section]").forEach((handle) => {',
);
const pickerSectionResizeEnd = videoSource.indexOf("  let resizeFrame = 0;", pickerSectionResizeStart);
assert.ok(
  pickerSectionResizeStart >= 0 && pickerSectionResizeEnd > pickerSectionResizeStart,
  "Picker section-resize controller must remain discoverable as one bounded source region.",
);
const pickerSectionResizeSource = videoSource.slice(pickerSectionResizeStart, pickerSectionResizeEnd);
assert.equal(
  (pickerSectionResizeSource.match(/activeCleanup\.push\(cancelOwnedSectionResize\)/g) || []).length,
  1,
  "Each section handle must own one mutable teardown slot instead of retaining one cleanup per drag.",
);
assert.doesNotMatch(
  pickerSectionResizeSource,
  /activeCleanup\.push\(cancel\)/,
  "A completed section drag must not accumulate its cancel closure in factory cleanup.",
);
assert.match(
  pickerSectionResizeSource,
  /const originalInlineHeight = \{[\s\S]*?const originalInlineFlexBasis = \{[\s\S]*?const restoreSectionInlineSize = \(\) => \{/,
  "A cancelled section resize must retain both pre-gesture inline dimensions for rollback.",
);
assert.match(
  pickerSectionResizeSource,
  /const cancel = \(\) => \{[\s\S]*?pointerInteractionActive = false;[\s\S]*?restoreSectionInlineSize\(\);[\s\S]*?schedulePickerFit\(true, true\);/,
  "Lost capture, blur, visibility loss, and teardown must restore geometry and resume forced fitting.",
);
assert.match(
  pickerSectionResizeSource,
  /handle\.releasePointerCapture\?\.\(pointerId\)[\s\S]*?cancelActiveSectionResize === cancel[\s\S]*?cancelActiveSectionResize = null/,
  "Gesture cleanup must release the exact pointer and clear the handle-owned active cancel slot.",
);
assert.match(promptSource, /class="hmb-dashboard-clip nodrag"/);
assert.match(videoSource, /hmbRememberVideoPickerViewMode\(container, storedViewMode === true\)/);
assert.match(videoSource, /export function hmbBindVideoPickerRuntimeIdentity\(/);
assert.doesNotMatch(videoSource, /<dialog\b|\.showModal\s*\(/);
assert.match(videoSource, /const desiredPickerExpanded = container\.__hmbVideoPickerExpanded === true;/);
assert.match(videoSource, /const pickerExpanded = true;/);
assert.match(videoSource, /hmbSetVideoPickerHybridView\(container, false, compactPickerMarkup\)/);
assert.match(videoSource, /hmbSetVideoPickerHybridView\(container, true, compactPickerMarkup\)/);
assert.match(
  videoSource,
  /const expanded = typeof forcedExpanded === "boolean"[\s\S]*?const measurementHeight = measuredHeight \?\? \(expanded/,
);
assert.match(videoSource, /export function hmbRequestVideoPickerNodeInternalsUpdate\([^)]*\) \{\s*return false;/);
assert.match(videoSource, /export function hmbScheduleVideoPickerNodeInternalsUpdate\([\s\S]*?\) \{\s*container\?\.removeAttribute\?\.\("data-hmb-video-picker-node-internals-pending"\);\s*return false;/);
assert.match(videoSource, /let resizeApplying = false;/);
assert.match(videoSource, /let pointerInteractionActive = false;/);
assert.match(
  videoSource,
  /let nativeNodeResizeActive = false;/,
  "Native expanded resize completion must persist the exact expanded_node_size.",
);
assert.doesNotMatch(commandSource, /HMB_PICKER_BOOTSTRAP_(?:WIDTH|HEIGHT)|hmbEnsurePickerBootstrapNode/);
assert.doesNotMatch(commandSource, /window\.setTimeout/);
assert.match(commandSource, /export function hmbCollapseCommandBridgeLayoutRow\(container\)/);
assert.match(videoSource, /hmbApplyPickerCommandRowReclaim\(container\)/);
assert.match(
  videoSource,
  /!hmbPickerBranchContainsVideoOutputs\(parameterBranch\.parentElement\)/,
  "MAYA_SCENE row concealment must never collapse an ancestor that owns VIDEO output handles.",
);
assert.doesNotMatch(commandSource, /branchContainsVideoOutputs/);
assert.match(videoSource, /VIDEO_OUT/);

assert.match(videoSource, /const HMB_PICKER_CONTENT_FALLBACK_HEIGHT = 960;/);
assert.match(
  videoSource,
  /const exactShell = hmbVideoPickerExactReactFlowNode\(container\);[\s\S]*?const availableHeight = exactShell[\s\S]*?Math\.ceil\(hmbPickerAvailableHeightToShell\(container, exactShell\)\)[\s\S]*?const localRequired = Math\.max\([\s\S]*?naturalRequired,[\s\S]*?availableHeight/,
  "Expanded Picker-owned clip/root must fill the exact shell before its exact state row is propagated.",
);
assert.match(videoSource, /\.hmbvp-clip\{width:100%;height:100%;/);
assert.match(videoSource, /\.hmbvp\{--safe-x:16px;position:relative;width:100%;height:100%;/);
assert.match(videoSource, /border-radius:11px/);
assert.match(videoSource, /\.panel\{[\s\S]*?border-radius:10px/);
assert.match(videoSource, /\.side-section\{[\s\S]*?border-radius:10px/);
assert.doesNotMatch(videoSource, /class="statusbar"|\.statusbar\{|class="warnings"|\.warnings\{/,
  "Picker notifications must live only in Activity Log; no footer status bar or warning overlay may return.");
assert.match(
  videoSource,
  /for \(const element of \[[\s\S]*?container\?\.querySelector\?\.\("\.hmbvp-clip"\)[\s\S]*?container\?\.querySelector\?\.\("\.hmbvp"\)[\s\S]*?hmbSetPickerStyleIfChanged\(element, "height", `\$\{localRequired\}px`\)/,
);
assert.match(videoSource, /export function hmbApplyVideoPickerExpandedHostHeightPropagation\(/);
assert.match(videoSource, /export function hmbRestoreVideoPickerExpandedHostHeightPropagation\(/);
const exactStateRowTargetSource = videoSource.slice(
  videoSource.indexOf("function hmbVideoPickerExactStateRowTargets"),
  videoSource.indexOf("function hmbVideoPickerCompactTailTargets"),
);
assert.match(
  exactStateRowTargetSource,
  /HMB_PICKER_STATE/,
  "Expanded propagation must fail closed unless the exact Editor state-row signature is present.",
);
assert.match(exactStateRowTargetSource, /\["flex-shrink-0", "overflow-hidden"\]/);
assert.match(exactStateRowTargetSource, /\["min-h-0", "grow", "shrink-0", "basis-0"\]/);
assert.match(exactStateRowTargetSource, /\["absolute", "left-0", "right-0", "pointer-events-none"\]/);
assert.match(
  videoSource,
  /function hmbVideoPickerExpandedHostAppliedValues\(rowHeight, containerHeight = rowHeight\)[\s\S]*?row:[\s\S]*?flex: `0 0 \$\{rowPixels\}`[\s\S]*?spacer:[\s\S]*?flex: "0 0 0px"[\s\S]*?container:[\s\S]*?height: containerPixels[\s\S]*?flex: `0 0 \$\{containerPixels\}`[\s\S]*?"box-sizing": "border-box"/,
  "Only the exact state row, spacer, and widget container may join expanded height propagation.",
);
assert.match(
  videoSource,
  /function hmbApplyPickerHostSizing\([\s\S]*?hmbApplyVideoPickerExpandedHostHeightPropagation\(\s*container,\s*localRequired,\s*exactShell/,
  "Every expanded sizing pass must propagate through the exact state row.",
);
assert.match(
  videoSource,
  /function hmbPickerFitMeasurementSignature\([\s\S]*?const hostTargets = hmbVideoPickerExactStateRowTargets\(container\)[\s\S]*?dimension\(hostTargets\?\.layoutRow, "height"\)[\s\S]*?dimension\(hostTargets\?\.trailingSpacer, "height"\)[\s\S]*?hostStyleSignature/,
  "Fit deduplication must include live state-row/spacer geometry and inline ownership values.",
);
assert.match(
  videoSource,
  /hostStyleSignature\(\s*container,\s*HMB_VIDEO_PICKER_EXPANDED_HOST_CONTAINER_PROPERTIES/,
  "Fit deduplication must detect a late inline overwrite on the exact widget container.",
);
assert.match(
  videoSource,
  /const cleanup = \(\) => \{[\s\S]*?hmbRestoreVideoPickerExpandedHostHeightPropagation\(container\)[\s\S]*?hmbRestoreVideoPickerCompactTailReclaim\(container\)/,
  "Factory cleanup must restore the exact state row before releasing the widget.",
);
assert.match(
  videoSource,
  /schedulePickerFit\(true, true\);\s*let renderedPickerReceipt = null;\s*container\.__hmbVideoPickerControllerUpdate/,
  "The factory must use the shared fit frame for the bounded settled post-mount reconciliation.",
);
assert.doesNotMatch(videoSource, /element\.style\.setProperty\("flex", `0 0 \$\{height\}px`, "important"\)/);
assert.match(videoSource, /resizeObserver = new ResizeObserverClass\(\(\) => schedulePickerFit\(false\)\)/);
assert.match(videoSource, /resizeObserver\.observe\(rightStackForResizeSync\)/);
assert.match(videoSource, /resizeObserver\.observe\(centerStackForResizeSync\)/);
assert.doesNotMatch(
  videoSource,
  /resizeObserver\.observe\((?:container|shellForResizeSync|hostTargetsForResizeSync\.(?:layoutRow|trailingSpacer))\)/,
  "Automatic fit may observe Picker-owned inner stacks only; host geometry must not feed React updates back into HMB.",
);
assert.match(videoSource, /export function hmbApplyVideoPickerExpandedGeometryFloor/);
assert.match(videoSource, /const HMB_EXPANDED_NODE_MIN_WIDTH = HMB_DEFAULT_NODE_WIDTH;/, "The expanded Picker width must stay at or above its 1600px starting width.");
assert.match(videoSource, /const HMB_EXPANDED_NODE_MIN_HEIGHT = HMB_DEFAULT_NODE_HEIGHT;/);
assert.match(videoSource, /hmbCollapseNativeMayaLayoutRows\(container, hosts\)/);
assert.doesNotMatch(videoSource, /transition-property:height,flex-basis/);
assert.doesNotMatch(
  videoSource,
  /layoutRow\.style\.setProperty\("position", "absolute", "important"\)/,
);
assert.match(videoSource, /trailingSpacer\.style\.setProperty\("flex", "0 0 0px", "important"\)/);
assert.doesNotMatch(videoSource, /hmbPickerReclaimAppliedHeight|hmbPickerReclaimBaseHeight/);
assert.doesNotMatch(videoSource, /hmbAdjustPickerNodeHeightForVideoSlots/,
  "Slot changes must not write React Flow height from the frontend.");
assert.equal(
  (videoSource.match(/hmbApplyPickerDominoResizeFrame\(container, startNodeHeight, startRequiredHeight\)/g) || []).length,
  0,
  "The retired outer-node domino resize implementation must be removed, not left behind as dead code.",
);
assert.doesNotMatch(videoSource, /outerBottomAlignTimer/);
assert.match(videoSource, /const HMB_PICKER_MAX_SELECTED_VIDEOS = 10;/);
assert.doesNotMatch(videoSource, /hmbPreparePickerSlotTransition\(container, [+-]?1\)/);
assert.doesNotMatch(videoSource, /data-hmb-picker-slot-transition="true"/);
assert.doesNotMatch(videoSource, /hmb-picker-native-row-in/);
assert.doesNotMatch(videoSource, /transition:height 180ms/);
assert.match(videoSource, /hmbRenderPickerMarkup\([\s\S]*?container,[\s\S]*?hmbScopeWidgetStyleMarkup\(pickerMarkup, "\.hmbvp"\),[\s\S]*?\)/);
assert.doesNotMatch(videoSource, /container\.innerHTML = `\s*<style>/);
assert.match(videoSource, /hmbApplyPickerHostSizing\(container, measuredInnerHeight\)/);
assert.match(
  videoSource,
  /const renderedDelta = hmbVideoPickerExpandedRenderedResizeDelta\([\s\S]*?const synchronizedAvailableHeight = Math\.max\([\s\S]*?session\.availableHeight \|\| 0\) \+ renderedDelta/,
  "Native outer resize must apply the rendered shell delta to the Picker-owned root.",
);
assert.match(
  videoSource,
  /const scheduleNativeNodeResizeRepair = \(finalize = false\) => \{[\s\S]*?if \(shouldFinalize\) \{[\s\S]*?expanded_node_size:\s*\{[\s\S]*?width: shellSize\.width,[\s\S]*?height: shellSize\.height/,
  "Native outer-resize completion must persist the repaired rendered shell geometry.",
);
assert.match(videoSource, /scheduleNativeNodeResizeRepair\(true\)/);
assert.doesNotMatch(videoSource, /initialFitTimers|\[80,\s*250,\s*750\]/);
assert.match(agentSource, /compactAgentWidgetHost\(container, state\)/);
assert.match(agentSource, /const values = \{height:`\$\{height\}px`[\s\S]*?if \(container\.style\.getPropertyValue\?\.\(name\) !== value\) container\.style\.setProperty\(name,value,"important"\)/,
  "Agent header geometry must skip redundant host style writes on unchanged props.");
assert.equal(agentModule.hmbAgentWidgetHeight({ shot_manager: false }), 64,
  "The native Agent title header stays compact for saved state.");
assert.equal(agentModule.hmbAgentWidgetHeight({ shot_manager: true, shot_catalog: { shots: [{}, {}, {}, {}, {}] } }), 64,
  "Shot rows have separate SDK widget hosts and must not inflate the title header.");
assert.match(agentSource, /\["height","42px"\],\["min-height","42px"\],\["max-height","42px"\],\["flex","0 0 42px"\]/,
  "Each independent accordion row must reserve its real 42px height.");

assert.doesNotMatch(videoSource, /data-resize-panel|panel-resize-handle/);
assert.match(videoSource, /right_section_heights:\s*heights/);
assert.doesNotMatch(videoSource, /node_height:\s*latestNodeHeight/);
assert.equal(
  (videoSource.match(/hmbApplyPickerHostSizing\(container, hmbPickerInnerRequiredHeight\(container\)\)/g) || []).length >= 2,
  true,
  "Expanded mount and retained right-section resizing must size widget content and its exact state row together.",
);
assert.doesNotMatch(videoSource, /data-resize-section="log"/);
assert.match(videoSource, /data-resize-section="color"/);
assert.doesNotMatch(
  videoSource,
  /data-resize-section="settings"/,
  "Playblast Settings belongs below the viewport and must not reserve a separate right-column panel.",
);
assert.ok(
  videoSource.indexOf('<div class="panel-title viewport-title">')
    < videoSource.indexOf('<div class="viewport-stage">')
    && videoSource.indexOf('<div class="viewport-stage">')
      < videoSource.indexOf('<div class="frame-info-strip">')
    && videoSource.indexOf('<div class="frame-info-strip">')
      < videoSource.indexOf('<div class="snapshot-toolbar">')
    && videoSource.indexOf('<div class="snapshot-toolbar">')
      < videoSource.indexOf('<div class="generate-playblast-toolbar"')
    && videoSource.indexOf('<div class="generate-playblast-toolbar"')
      < videoSource.indexOf('<section class="picker-tools-panel '),
  "The center column must keep all mode controls below the shared viewport and transport while Current Cut Videos owns the right column.",
);
assert.equal((videoSource.match(/id="run-video"/g) || []).length, 1);
assert.match(
  videoSource,
  /class="generate-playblast-toolbar" role="group" aria-label="\$\{escapeHtml\(tr\.generate\)\}"[\s\S]*?id="run-video" aria-label="\$\{escapeHtml\(runAction\.label\)\}"/,
  "Moving Generate must preserve the existing control ID and add explicit accessible naming.",
);
assert.doesNotMatch(videoSource, /HMB_RIGHT_SECTION_HEIGHTS_KEY|hmbWriteRightSectionHeights/);
assert.doesNotMatch(promptSource, /state\.ui\.theme\s*=\s*theme|data-theme-choice/);
assert.equal((videoSource.match(/data-section-key="log"/g) || []).length, 1);
assert.ok(
  videoSource.indexOf('<div class="center-stack">') < videoSource.indexOf('data-section-key="log"')
    && videoSource.indexOf('data-section-key="log"') < videoSource.indexOf('<aside class="right-stack">'),
  "Activity Log must be below the video preview in the center column.",
);
assert.match(
  videoSource,
  /\.center-stack>\.viewport-panel\{height:auto;min-height:\$\{HMB_PICKER_VIEWPORT_PANEL_MIN_HEIGHT\}px;flex:1 1 0\}\.center-stack>\.picker-bottom-row\{height:\$\{HMB_RIGHT_SECTION_DEFAULT_HEIGHTS\.log\}px;flex:0 0 \$\{HMB_RIGHT_SECTION_DEFAULT_HEIGHTS\.log\}px;min-height:\$\{HMB_RIGHT_SECTION_DEFAULT_HEIGHTS\.log\}px;max-height:\$\{HMB_RIGHT_SECTION_DEFAULT_HEIGHTS\.log\}px\}/,
  "Viewport alone absorbs expanded outer-height deltas; the mask copy and log row stays fixed at 208px.",
);
assert.doesNotMatch(videoSource, /const statusHeight = hmbPickerCssHeight|class="statusbar"|\.status-message|\.status-meta/,
  "Removing the footer must also remove its reserved height and message/meta render path.");
assert.match(videoSource, /id="activity-log-view" class="activity-log-view" role="log" aria-live="polite"/,
  "Activity Log must be the single accessible notification surface.");
assert.match(videoSource, /\.activity-log-row\[data-level="ERROR"\]\{color:#fb7185\}/,
  "Activity Log errors must render as red text.");
assert.match(videoSource, /\.activity-log-row\[data-level="WARNING"\]\{color:#fbbf24\}/,
  "Activity Log warnings must render with a distinct warning color.");
assert.match(videoSource, /\.activity-log-view\{[^}]*overflow-x:auto;overflow-y:auto;scrollbar-gutter:stable both-edges/,
  "Long log messages must expose a stable horizontal scrollbar.");
assert.match(videoSource, /\.activity-log-row\{[^}]*width:max-content;min-width:100%;[^}]*white-space:nowrap/,
  "Long log messages must remain one intrinsically wide row.");
assert.match(videoSource, /\.activity-log-message\{[^}]*min-width:max-content;max-width:none;[^}]*text-overflow:clip;white-space:nowrap/,
  "Long log messages must remain horizontally inspectable instead of being ellipsized.");
assert.match(videoSource, /\.outliner-palette\{padding:8px;border-bottom:/);
assert.ok(
  videoSource.indexOf('<div class="outliner-palette">')
    < videoSource.indexOf('<div class="outliner-toolbar">'),
  "The compact actor/ghost/object palette must sit directly above the Outliner controls.",
);
const actorPaletteIndex = videoSource.indexOf('<div class="palette-grid" data-palette-kind="actor"');
const ghostPaletteIndex = videoSource.indexOf('<div class="palette-grid" data-palette-kind="ghost"');
const objectPaletteIndex = videoSource.indexOf('<div class="palette-grid" data-palette-kind="object"');
assert.ok(
  actorPaletteIndex >= 0
    && actorPaletteIndex < ghostPaletteIndex
    && ghostPaletteIndex < objectPaletteIndex,
  "Picker palette rows must render as 20 colors, 10 ghosts and 5 patterns.",
);
assert.match(videoSource, /presetGhost: "Ghost"/);
assert.match(videoSource, /presetGhost: "고스트"/);
assert.match(videoSource, /data-palette-kind="ghost" data-palette-scope="actor-background"/);
assert.doesNotMatch(videoSource, /id="apply-color"|class="selected-target"|\.apply-button/);
assert.match(
  videoSource,
  /hmbInstallPickerValueControlDelegation\([\s\S]*?container\.querySelector\("\.palette-head"\)[\s\S]*?"\[data-color\]"[\s\S]*?"data-color"[\s\S]*?\(color\) => applyColor\(color\)/,
  "A delegated palette click must immediately assign its color through the healed Outliner target after removing the redundant Target/APPLY row.",
);
assert.match(videoSource, /export function hmbEnsurePickerOutlinerSelection/);
assert.match(videoSource, /export function hmbPickerApplyColorToSelection\(stateValue, colorValue\) \{\s+const state = hmbEnsurePickerOutlinerSelection\(stateValue\)/);
assert.match(videoSource, /const applyColor = \(color\) => \{\s+const liveState = currentWidgetState\(false\)/);
assert.doesNotMatch(videoSource, /assignmentHtml\(|id="clear-colors"|No color assignments/);
assert.doesNotMatch(videoSource, /id="node-(?:width|height)-handle"/);

console.log("HMB custom-widget lifecycle, command bridge, cleanup, and update contract: PASS");
