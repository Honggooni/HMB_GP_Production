import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let playwright;
try {
  playwright = require("playwright");
} catch {
  playwright = require(path.join(os.homedir(),
    ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
}
const browser = await playwright.chromium.launch({
  executablePath: process.env.HMB_PICKER_TEST_BROWSER || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  headless: true,
});
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 850 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("http*/**", request => request.abort());
  await page.setContent(fs.readFileSync(new URL("../../resources/editor/hmb-flow-map.html", import.meta.url), "utf8"));
  const result = await page.evaluate(() => {
    const graph = {
      shots: [{uuid:"a",label:"Shot A"}, {uuid:"b",label:"Shot B"}, {uuid:"c",label:"Shot C"}],
      instances: [{id:"image",kind:"image"}, {id:"prompt",kind:"prompt"}, {id:"generator",kind:"generator"}],
      slots: ["a", "b"].flatMap(shot => ["image", "prompt", "generator"].map(instance => ({shot, instance}))),
      edges: ["a", "b"].flatMap(shot => [
        {id:"source",shot,from:"image",to:"generator",mediaSupply:true,observed:true},
        {id:"prompt",shot,from:"image",to:"prompt",observed:true},
      ]),
    };
    const flow = window.HMBFlowPreview;
    const update = () => { if (!flow.connectLive(graph)) throw Error("Rejected fixture graph"); };
    const svg = () => document.querySelector("[data-picture-graph]");
    const lane = shot => document.querySelector(`[data-shot-uuid="${shot}"]`);
    const edge = (shot, id) => lane(shot).querySelector(`[data-edge-id="${id}"]`);
    const card = name => document.querySelector(`[data-kind="${name}"]`);
    const pin = shot => document.querySelector(`.picPins [aria-label^="Shot ${shot}"]`);
    update();
    const root = svg();
    const firstLane = lane("a");
    const siblingLane = lane("b");
    const firstEdge = edge("a", "source");
    const siblingEdge = edge("b", "source");
    const siblingPin = pin("B");
    const imageCard = card("image");
    const inactivePin = pin("C");
    graph.edges[0] = {...graph.edges[0], observed: false};
    update();
    const signalOnly = svg() === root && edge("a", "source") === firstEdge
      && edge("b", "source") === siblingEdge && card("image") === imageCard
      && firstEdge.dataset.received === "false" && siblingEdge.dataset.received === "true";
    graph.shots[0].busy = true;
    update();
    const lockOnly = svg() === root && lane("a") === firstLane && lane("b") === siblingLane
      && pin("B") === siblingPin && lane("a").dataset.renderLocked === "true"
      && lane("b").dataset.renderLocked === "false";
    graph.edges = graph.edges.filter(row => row.shot !== "a" || row.id !== "prompt");
    update();
    const disconnectOnly = svg() === root && !edge("a", "prompt")
      && edge("a", "source") === firstEdge && edge("b", "source") === siblingEdge && pin("C") === inactivePin;
    pin("A").click();
    const filterOnly = svg() === root && window.HMBFlowPicture.getFilter() === "a"
      && siblingLane.getAttribute("display") === "none";
    graph.edges = graph.edges.filter(row => row.shot !== "a");
    graph.slots = graph.slots.filter(row => row.shot !== "a");
    update();
    const filterRecovery = svg() === root && window.HMBFlowPicture.getFilter() === null
      && siblingLane.getAttribute("display") === "inline" && edge("b", "source") === siblingEdge;
    return { signalOnly, lockOnly, disconnectOnly, filterOnly, filterRecovery, inactive: inactivePin.disabled };
  });
  assert.deepEqual(errors, []);
  assert.deepEqual(result, {signalOnly:true, lockOnly:true, disconnectOnly:true,
    filterOnly:true, filterRecovery:true, inactive:true});
  console.log("HMB Flow regional paint: PASS (signals, locks, disconnects and filter preserve unrelated DOM)");
} finally {
  await browser.close();
}
