import assert from "node:assert/strict";

// The stock stack renders a 40px measurement row and a separate 1px handle
// copy for the same field. Neither is the editable row, even when mounted first.
export async function checkPostWidgetStartup(page, parameter) {
  const result = await page.evaluate(async parameter => {
    const mount = window.widget?.default ?? (await import("/widget.js")).default;
    const node = document.createElement("article");
    node.className = "react-flow__node";
    node.style.cssText = "width:980px;height:800px;position:relative";
    document.body.append(node);
    let ready = 0, retired = 0, outputs = 0, target;
    function claim(event) { ready++; target = event.detail.container; }
    function retire() { retired++; }
    document.addEventListener("hmb-color-lut-header-ready", claim);
    document.addEventListener("hmb-color-lut-header-retire", retire);
    const hosts = [];
    try {
      for (const kind of ["measure", "footer", "live"]) {
        const row = document.createElement("div");
        row.className = "absolute left-0 right-0 pointer-events-none";
        if (kind === "measure") row.style.visibility = "hidden";
        if (kind === "footer") {
          row.className = "absolute opacity-0 pointer-events-none";
          row.dataset.handleParam = parameter;
          row.style.height = "1px";
        }
        if (kind === "live") row.dataset.stackRow = "";
        const field = row.appendChild(document.createElement("div"));
        field.dataset.parameterName = parameter;
        const host = field.appendChild(document.createElement("div"));
        host.className = "widget-container nodrag nowheel";
        host.style.height = kind === "live" ? "700px" : "40px";
        node.append(row);
        const props = {parameterName: parameter, value: {}, onChange() { outputs++; }};
        const handle = mount(host, props);
        handle.update({...props, value: {}});
        if (kind === "live") {
          const notify = active => target.dispatchEvent(new CustomEvent("hmb-color-lut-header-state", {detail:{active}}));
          notify(true);
          const observer = new MutationObserver(() => {});
          observer.observe(host, {attributes:true, subtree:true, attributeFilter:["data-hmb-native-header"]});
          for (let i=0; i<10; i++) notify(true);
          const duplicateWrites = observer.takeRecords().length;
          observer.disconnect();
          notify(false);
          hosts.push({live:host.contains(target), duplicateWrites});
        } else {
          hosts.push({children:host.childElementCount, height:host.offsetHeight});
        }
        handle.cleanup();
        row.remove();
      }
      await Promise.resolve();
      return {hosts, ready, retired, outputs};
    } finally {
      node.remove();
      document.removeEventListener("hmb-color-lut-header-ready", claim);
      document.removeEventListener("hmb-color-lut-header-retire", retire);
    }
  }, parameter);
  assert.deepEqual(result, {
    hosts:[{children:0, height:40}, {children:0, height:40}, {live:true, duplicateWrites:0}],
    ready:1, retired:1, outputs:0,
  }, parameter);
}
