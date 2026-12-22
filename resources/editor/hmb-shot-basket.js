(() => {
  // Full approved card bounds in sheet pixels, including the antialiased edge.
  const pictureSheet = (url, colors) => ({
    url, colors, sheetWidth: 2600, sheetHeight: 592,
    cards: colors.map((_, i) => [4 + i % 5 * 520, 4 + Math.floor(i / 5) * 296, 512, 288]),
  });
  const launcherSheets = [
    { url: "__HMB_RODONG_MART_ARTWORK__", sheetWidth: 1199, sheetHeight: 1312, cards: [
      [24, 68, 568, 210], [607, 68, 569, 210],
      [25, 317, 567, 212], [607, 317, 569, 212],
      [25, 568, 568, 205], [607, 568, 569, 205],
      [25, 812, 568, 197], [607, 812, 569, 197],
      [25, 1048, 568, 221], [607, 1048, 569, 221],
    ] },
    { url: "__HMB_RODONG_MART_EXTRA_ARTWORK__", sheetWidth: 930, sheetHeight: 1692, cards: [
      [11, 48, 908, 297], [11, 387, 909, 290], [11, 721, 909, 293],
      [11, 1055, 909, 274], [11, 1370, 909, 299],
    ] },
    pictureSheet("__HMB_RODONG_MART_MINERS_ARTWORK__", [
      ["#b9e6ff", "#123c66"], ["#ffccad", "#682d1c"], ["#ffe3a3", "#60340c"],
      ["#b6e9df", "#123f45"], ["#cbd5ec", "#273657"], ["#bad5ff", "#18386f"],
      ["#bdedca", "#17482e"], ["#ffdc8b", "#64380e"], ["#e2c5ff", "#4b236e"],
      ["#ffc9cf", "#6c2037"],
    ]),
    pictureSheet("__HMB_RODONG_MART_DINOSTER_ARTWORK__", [
      ["#ffc2af", "#772b24"], ["#b6dbff", "#123967"], ["#caf0ab", "#224922"],
      ["#f8bdda", "#6b2048"], ["#ffe79e", "#613706"], ["#adf2eb", "#103c4a"],
      ["#ffd5a6", "#73381a"], ["#c6c6ff", "#28275b"], ["#b4e5cd", "#0a4d41"],
      ["#ffbbbe", "#701f31"],
    ]),
  ];
  const launcherCards = launcherSheets.flatMap(({ cards, colors, ...sheet }, sheetIndex) =>
    cards.map((rect, i) => ({ ...sheet, sheetIndex, rect, colors: colors?.[i] })));
  // Use the printed card numbers even for cached selections. Retain all source
  // cells, but count each approved replacement only once in the 25-card draw.
  const replacements = new Map([
    [2, 13], [12, 11], [15, 14],
    [19, 18], [21, 20], [22, 18], [23, 20], [25, 24],
    [30, 26], [31, 27],
  ]);
  const artworkIndex = index => {
    const number = Number(index) + 1;
    return (replacements.get(number) ?? number) - 1;
  };
  const artworkPool = [...new Set(launcherCards.map((_, index) => artworkIndex(index)))];
  const headerArtwork = "__HMB_RODONG_MART_HEADER_ARTWORK__";
  // The separate header sheet has fifteen 160px-wide illustrations in padded cells.
  const headerHeights = [112, 112, 114, 113, 106, 105, 101, 101, 114, 114, 92, 90, 91, 85, 92];
  let previousLauncherCard = -1;
  let previousHeaderCard = -1;
  let openActiveFlow;
  // HMB_ONLY_CGT_CUT_BEGIN
  let openOnlyProjectShot;
  let prepareOnlyProjectShot;
  // HMB_ONLY_CGT_CUT_END
  const popupHeaders = new WeakMap();
  function nextArtwork(previous) {
    const skip = artworkPool.indexOf(artworkIndex(previous));
    const draw = Math.floor(Math.random() * (artworkPool.length - Number(skip >= 0)));
    return artworkPool[draw + Number(skip >= 0 && draw >= skip)];
  }
  function setArtworkCrop(node, { sheetWidth, sheetHeight, rect: [x, y, width, height] }) {
    node.style.setProperty("--hmb-mart-ratio", `${width} / ${height}`);
    node.style.setProperty("--hmb-mart-size", `${sheetWidth / width * 100}% ${sheetHeight / height * 100}%`);
    node.style.setProperty("--hmb-mart-position", `${x / (sheetWidth - width) * 100}% ${y / (sheetHeight - height) * 100}%`);
  }
  function applyArtworkSheet(node, { url, sheetIndex }) {
    if (!url.startsWith("data:image/webp;base64,")) return;
    const doc = node.ownerDocument;
    const styleId = `hmb-mart-launcher-art-${sheetIndex}`;
    if (!doc.getElementById(styleId)) {
      const style = doc.createElement("style");
      style.id = styleId;
      style.textContent = `[data-hmb-mart-sheet="${sheetIndex}"]{--hmb-mart-sheet:url("${url}")}`;
      doc.head.append(style);
    }
    node.dataset.hmbMartSheet = String(sheetIndex);
  }
  function applyLauncherArtwork(node, index) {
    const artwork = launcherCards[index];
    setArtworkCrop(node, artwork);
    applyArtworkSheet(node, artwork);
    if (artwork.colors) {
      node.style.setProperty("--hmb-mart-radius", "calc(var(--hmb-mart-width) * .044)");
      node.style.setProperty("--hmb-mart-tint", artwork.colors[0]);
      node.style.setProperty("--hmb-mart-ink", artwork.colors[1]);
      return;
    }
    // Clip the atlas background outside the illustrated rounded card. Keep the
    // button and its hover label unclipped, including on small viewports.
    const [, , width, height] = artwork.rect;
    const inset = artwork.sheetIndex === 0 ? 2 : 3;
    const radius = artwork.sheetIndex === 0 ? 28 : 40;
    node.style.setProperty("--hmb-mart-radius", `calc(var(--hmb-mart-width) * ${radius / width})`);
    node.style.setProperty("--hmb-mart-clip", `inset(${inset / height * 100}% ${inset / width * 100}% round ${radius / width * 100}% / ${radius / height * 100}%)`);
  }
  function mountHeaderArtwork(header, index, native = false) {
    index = artworkIndex(index);
    const picture = launcherCards[index]?.colors ? launcherCards[index] : null;
    const height = headerHeights[index];
    if (!header || (!picture && !height) || !(picture?.url ?? headerArtwork).startsWith("data:image/webp;base64,")) return;
    const doc = header.ownerDocument;
    if (!doc.getElementById("hmb-mart-header-art-style")) {
      const style = doc.createElement("style");
      style.id = "hmb-mart-header-art-style";
      style.textContent = `
        [data-hmb-mart-header-position]{position:relative}
        :has(> .hmb-mart-header-art){isolation:isolate}
        .hmb-mart-header-art:not([data-hmb-mart-sheet]){--hmb-mart-sheet:url("${headerArtwork}")}
        .hmb-mart-header-art{position:absolute;z-index:-1;inset:0 auto 0 0;width:min(320px,76%);display:block;overflow:hidden;border-radius:inherit;pointer-events:none;user-select:none;
          mask-image:linear-gradient(90deg,#000 0%,#000 24%,rgba(0,0,0,.64) 58%,rgba(0,0,0,.21) 83%,transparent 100%)}
        .hmb-mart-header-art::before{content:"";position:absolute;inset:50% 0 auto;width:100%;aspect-ratio:var(--hmb-mart-ratio);transform:translateY(-44%);opacity:.9;
          background-image:var(--hmb-mart-sheet);background-size:var(--hmb-mart-size);background-position:var(--hmb-mart-position)}
        .hmb-mart-header-art[data-hmb-mart-sheet]{width:auto;aspect-ratio:var(--hmb-mart-ratio);mask-image:linear-gradient(90deg,#000 0%,#000 54%,transparent)}
        .hmb-mart-header-art[data-hmb-mart-sheet]::before{inset:0;transform:none}
        .hmb-mart-header-art::after{content:"";position:absolute;inset:0;
          background:linear-gradient(90deg,rgba(10,13,24,.26),rgba(10,13,24,.54) 25%,rgba(10,13,24,.36) 72%,transparent)}
        [data-hmb-mart-node-icon]{display:inline-flex;align-items:center;flex:none}
        [data-hmb-popup-header].hmb-mart-popup-header{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:46px;padding:8px 16px;background:linear-gradient(105deg,#20283c,#131b2b);border-bottom:1px solid #45516c;color:#edf1f9}
        .hmb-mart-popup-header :is(h2,h3,strong){margin:0;font-size:15px;font-weight:650}
        .hmb-mart-popup-header>button:last-child{display:grid;place-items:center;flex:none;width:30px;height:30px;min-height:0;padding:0;border:1px solid #53617b;border-radius:6px;background:#222b3e;color:#edf1f9;font-size:0;cursor:pointer}
        .hmb-mart-popup-header>button:last-child::after{content:"×";font:20px/1 system-ui,sans-serif}
        .hmb-mart-popup-header>button:last-child:hover:not(:disabled){background:#394761}
      `;
      doc.head.append(style);
    }
    const art = doc.createElement("span");
    art.className = "hmb-mart-header-art";
    if (native) art.dataset.hmbMartNative = "";
    art.dataset.hmbMartHeaderArtwork = String(index + 1);
    art.setAttribute("aria-hidden", "true");
    if (picture) applyArtworkSheet(art, picture);
    setArtworkCrop(art, picture ?? { sheetWidth: 840, sheetHeight: 372,
      rect: [4 + index % 5 * 168, 4 + Math.floor(index / 5) * 124, 160, height] });
    const positioned = doc.defaultView.getComputedStyle(header).position === "static";
    const positionMarker = "data-hmb-mart-header-position";
    const retain = () => {
      if (positioned && !header.hasAttribute(positionMarker)) header.setAttribute(positionMarker, "");
      if (art.parentNode !== header) header.append(art);
    };
    retain();
    // Some widgets reconcile the contents of their existing header in place.
    // Reattach only the decoration, without reselecting art or moving controls.
    const observer = new doc.defaultView.MutationObserver(retain);
    observer.observe(header, { childList: true, ...(positioned ? { attributeFilter: [positionMarker] } : {}) });
    return () => {
      observer.disconnect();
      art.remove();
      if (positioned) header.removeAttribute(positionMarker);
    };
  }
  function stylePopupHeader(header, dialog, { artworkOnly = false, enabled = true } = {}) {
    if (!header || !dialog) return;
    let entry = popupHeaders.get(dialog);
    if (!enabled) {
      entry?.cleanup?.();
      popupHeaders.delete(dialog);
      return;
    }
    if (!entry) {
      previousHeaderCard = nextArtwork(previousHeaderCard);
      entry = { index: previousHeaderCard };
      popupHeaders.set(dialog, entry);
    }
    if (!artworkOnly) {
      header.dataset.hmbPopupHeader = "";
      header.classList.add("hmb-mart-popup-header");
    }
    if (entry.header === header) return;
    entry.cleanup?.();
    entry.header = header;
    entry.cleanup = mountHeaderArtwork(header, entry.index);
  }
  const styles = `
.hmb-shot-basket{--hmb-mart-width:min(545px,calc(100vw - 40px),72vh);position:absolute;top:16px;left:16px;z-index:10;pointer-events:none;color:#e9edf5;font:13px/1.45 system-ui,sans-serif}
.hmb-shot-basket *{box-sizing:border-box}
.hmb-shot-basket [hidden]{display:none!important}
.hmb-flow-fallback{position:fixed;inset:0;margin:auto;z-index:101;box-sizing:border-box;width:min(82vw,1420px);height:min(72vh,870px);max-width:none;max-height:none;padding:0;overflow:hidden;border:1px solid #506069;background:#171b1e;color:white}
.hmb-flow-fallback iframe{display:block;border:0;width:100%;height:100%}
.hmb-flow-pending-close{position:absolute;right:8px;top:6px;z-index:1}
.hmb-flow-resize{position:absolute;right:0;bottom:0;z-index:2;width:23px;height:23px;padding:4px;border:0;border-radius:4px 0 0;background:#20292d;color:#a7efce;cursor:nwse-resize;touch-action:none}
.hmb-flow-resize::after{content:"";display:block;margin:3px 0 0 3px;width:10px;height:10px;border-right:2px solid;border-bottom:2px solid}
.hmb-flow-resize:focus-visible{outline:2px solid currentColor;outline-offset:-2px}
.hmb-shot-basket[data-empty-canvas=true]{top:50%;left:50%;transform:translate(-50%,-50%)}
.hmb-shot-basket-launcher,.hmb-shot-basket dialog{pointer-events:auto;background:#151a25;border:1px solid #42465c;border-radius:14px;color:inherit}
.hmb-shot-basket-launcher{display:flex;align-items:center;gap:14px;padding:9px 10px 9px 14px;box-shadow:0 5px 20px #05081188}
.hmb-shot-basket[data-empty-canvas=true] .hmb-shot-basket-launcher{display:grid;justify-items:center;gap:12px;padding:18px 30px}
.hmb-shot-basket[data-empty-canvas=true] .hmb-shot-basket-launcher button{font-size:17px;font-weight:650}
.hmb-shot-basket button,.hmb-shot-basket input,.hmb-shot-basket select{font:inherit;color:inherit;border:1px solid #46516a;border-radius:7px;background:#212838;padding:7px 10px}
.hmb-shot-basket button{cursor:pointer}
.hmb-shot-basket button:hover:not(:disabled){background:#313d53}
.hmb-shot-basket button:disabled{opacity:.55;cursor:default}
.hmb-shot-basket :is(button,input,select):focus-visible{outline:2px solid #d9a5e8;outline-offset:2px}
.hmb-shot-basket .hmb-basket-primary{background:#493453;border-color:#9968a2}
.hmb-shot-basket .hmb-basket-primary:hover:not(:disabled){background:#604169}
.hmb-shot-basket[data-empty-canvas=true] .hmb-shot-basket-launcher:has(.hmb-mart-artwork){padding:0;border:none;background:none;box-shadow:none}
.hmb-shot-basket[data-empty-canvas=true] button.hmb-mart-artwork{display:block;position:relative;isolation:isolate;width:var(--hmb-mart-width);aspect-ratio:var(--hmb-mart-ratio);padding:0;border:0;border-radius:9px;font-size:0;background:none}
.hmb-shot-basket[data-empty-canvas=true] button.hmb-mart-artwork:hover:not(:disabled){background:none}
.hmb-shot-basket button.hmb-mart-artwork::before{content:"";position:absolute;inset:0;background-image:var(--hmb-mart-sheet);background-size:var(--hmb-mart-size);background-position:var(--hmb-mart-position);background-repeat:no-repeat;clip-path:var(--hmb-mart-clip)}
/* A 16:9 picture at 56% of the button width gives the full card a 200:63 ratio. */
.hmb-shot-basket[data-empty-canvas=true] button.hmb-mart-artwork.hmb-mart-captioned{aspect-ratio:200/63;border-radius:var(--hmb-mart-radius)}
.hmb-shot-basket button.hmb-mart-artwork.hmb-mart-captioned::before{right:44%;border-radius:var(--hmb-mart-radius) 0 0 var(--hmb-mart-radius);clip-path:none}
.hmb-shot-basket button.hmb-mart-artwork.hmb-mart-captioned::after{content:"";position:absolute;inset:0;pointer-events:none;border-radius:inherit;box-shadow:inset 0 0 0 1.5px #fff9}
.hmb-shot-basket button.hmb-mart-captioned .hmb-mart-title{position:absolute;inset:0 0 0 56%;display:grid;place-content:center;border-radius:0 var(--hmb-mart-radius) var(--hmb-mart-radius) 0;
  background:linear-gradient(125deg,#fff7,transparent),var(--hmb-mart-tint);color:var(--hmb-mart-ink);font:800 calc(var(--hmb-mart-width) * .088)/1.08 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif;
  -webkit-text-stroke:.045em currentColor;letter-spacing:-.025em;text-align:center;white-space:pre;pointer-events:none}
.hmb-shot-basket .hmb-mart-entry-label{position:absolute;bottom:3px;left:78%;transform:translate(-50%,5px) scale(1.3);transform-origin:50% 100%;opacity:0;pointer-events:none;display:inline-flex;align-items:center;gap:7px;min-height:22px;padding:2px 12px;border:1px solid #fff5;border-radius:6px;background:#1f1727;color:#fff;font-size:11px;line-height:1.2;font-weight:700;white-space:nowrap;box-shadow:0 2px 6px #21152b4d;transition:opacity 120ms ease,transform 120ms ease}
.hmb-shot-basket button.hmb-mart-artwork:is(:hover,:focus-visible):not(:disabled) .hmb-mart-entry-label{opacity:1;transform:translate(-50%,0) scale(1.3)}
@media(max-width:560px),(max-height:695px){.hmb-shot-basket .hmb-mart-entry-label{bottom:-28px}}
@media(prefers-reduced-motion:reduce){.hmb-shot-basket .hmb-mart-entry-label{transition:none}}
.hmb-shot-basket .hmb-mart-startup-dialog{width:min(700px,calc(100vw - 24px));max-height:calc(100vh - 24px);padding:0;border:0;background:transparent;box-shadow:none;overflow:visible}
.hmb-shot-basket .hmb-mart-startup-dialog::backdrop{background:#10151f radial-gradient(ellipse at 50% 52%,#242d43,transparent 72%)}
.hmb-mart-startup-choices{display:flex;align-items:stretch;gap:12px}
.hmb-mart-startup-choices .hmb-shot-basket-launcher{min-width:0}
@media(min-width:581px){.hmb-mart-startup-choices:has(.hmb-mart-captioned){--hmb-mart-width:min(544px,calc(100vw - 188px),72vh)}}
@media(max-width:705px),(max-height:715px){.hmb-shot-basket button.hmb-mart-captioned .hmb-mart-entry-label{bottom:-28px}}
@media(max-width:580px){.hmb-mart-startup-choices:has(.hmb-mart-captioned){gap:36px}}
.hmb-shot-basket .hmb-mart-continue{min-width:144px;font-weight:650}
@media(max-width:580px){.hmb-mart-startup-choices{flex-direction:column}.hmb-shot-basket .hmb-mart-continue{min-height:44px}}
.hmb-mart-startup-status{position:absolute;right:12px;bottom:calc(100% + 12px);left:12px;margin:0;text-align:center;color:#ffd7e2}
.hmb-shot-basket dialog{width:min(700px,calc(100vw - 32px));max-height:calc(100vh - 32px);margin:auto;padding:0;box-shadow:0 20px 80px #0009;color-scheme:dark}
.hmb-shot-basket dialog::backdrop{background:#090b13ad}
.hmb-basket-header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 18px}
.hmb-basket-header{border-bottom:1px solid #343d51;background:#1c2232}
.hmb-basket-header h2{font-size:17px;margin:0}
.hmb-shot-basket dialog[aria-label="샷 바구니"]>.hmb-basket-header>h2[autofocus]:focus{outline:none}
.hmb-basket-main{padding:16px 18px;display:grid;gap:12px}
.hmb-basket-message{padding:0 18px;color:#ffb9c0;overflow-wrap:anywhere}
.hmb-basket-message:empty{display:none}
.hmb-basket-field{display:grid;gap:5px;color:#d9ddec}
.hmb-basket-field select{width:100%;background:#101622}
.hmb-basket-help{color:#b5bfd4;margin:0}
@media(max-width:520px){.hmb-shot-basket{top:10px;left:10px}.hmb-basket-header,.hmb-basket-main{padding-inline:12px}}
`;

  function launcherControl(doc, onOpen) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = "hmb-basket-primary";
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", onOpen);
    const title = doc.createElement("span");
    title.className = "hmb-mart-title";
    const action = doc.createElement("span");
    action.className = "hmb-mart-entry-label";
    action.setAttribute("aria-hidden", "true");
    action.textContent = "들어가기 →";
    button.append(title, action);
    let current = -1;
    return { button, update(index) {
      index = artworkIndex(index);
      if (index >= 0 && current !== index) applyLauncherArtwork(button, index);
      current = index;
      if (index >= 0) button.dataset.hmbLauncherArtwork = String(index + 1);
      else delete button.dataset.hmbLauncherArtwork;
      const art = launcherCards[index]?.url.startsWith("data:image/webp;base64,") === true;
      button.classList.toggle("hmb-mart-artwork", art);
      action.hidden = !art;
      const label = "HMB 로동마트";
      const captioned = art && Boolean(launcherCards[index].colors);
      button.classList.toggle("hmb-mart-captioned", captioned);
      const caption = captioned ? "HMB\n로동마트" : label;
      if (title.textContent !== caption) title.textContent = caption;
      const accessibleLabel = art ? `${label} 들어가기` : label;
      if (button.getAttribute("aria-label") !== accessibleLabel) button.setAttribute("aria-label", accessibleLabel);
    } };
  }

  function mountStartup({ host, onDismiss, onEnter }) {
    const doc = host.ownerDocument;
    const root = doc.createElement("div");
    root.className = "hmb-shot-basket";
    root.dataset.emptyCanvas = "true";
    const style = doc.createElement("style");
    style.textContent = styles;
    const dialog = doc.createElement("dialog");
    dialog.className = "hmb-mart-startup-dialog";
    dialog.dataset.hmbRodongStartup = "";
    dialog.setAttribute("aria-label", "HMB 로동마트");
    const close = doc.createElement("button");
    close.type = "button";
    close.className = "hmb-mart-continue";
    close.textContent = "로동 작업 계속";
    const entry = doc.createElement("div");
    entry.className = "hmb-shot-basket-launcher";
    const status = doc.createElement("p");
    status.className = "hmb-mart-startup-status";
    status.setAttribute("role", "status");
    status.hidden = true;
    let busy = false, disposed = false;
    const dismiss = () => { if (!busy && !disposed) onDismiss(); };
    const launcher = launcherControl(doc, async () => {
      if (busy || disposed) return;
      busy = true;
      close.disabled = launcher.button.disabled = true;
      status.hidden = false;
      status.textContent = "새 작업공간을 준비하고 있습니다…";
      try { if (await onEnter()) return; } catch { /* Retry on the same startup card. */ }
      if (disposed) return;
      busy = false;
      close.disabled = launcher.button.disabled = false;
      status.textContent = "작업공간을 열 수 없습니다. 다시 시도하거나 닫아 주세요.";
      launcher.button.focus();
    });
    previousLauncherCard = nextArtwork(previousLauncherCard);
    launcher.update(previousLauncherCard);
    close.addEventListener("click", dismiss);
    dialog.addEventListener("cancel", event => { event.preventDefault(); dismiss(); });
    const closeForHandoff = () => { if (busy && dialog.open) dialog.close(); };
    doc.defaultView.addEventListener("hmb-rodong-mart-basket-opening", closeForHandoff);
    doc.defaultView.addEventListener("hmb-rodong-mart-basket-opened", closeForHandoff);
    entry.append(launcher.button);
    const choices = doc.createElement("div");
    choices.className = "hmb-mart-startup-choices";
    // Share the illustrated launcher's actual curve, including responsive sizing.
    choices.style.setProperty("--hmb-mart-radius", launcher.button.style.getPropertyValue("--hmb-mart-radius"));
    choices.append(entry, close);
    dialog.append(choices, status);
    root.append(style, dialog);
    host.append(root);
    dialog.showModal();
    launcher.button.focus({ preventScroll: true });
    return () => {
      disposed = true;
      doc.defaultView.removeEventListener("hmb-rodong-mart-basket-opening", closeForHandoff);
      doc.defaultView.removeEventListener("hmb-rodong-mart-basket-opened", closeForHandoff);
      if (dialog.open) dialog.close();
      root.remove();
    };
  }

  function mount({ host, request, context: initialContext = {} }) {
    if (!host?.ownerDocument || typeof request !== "function") return { destroy() {}, setContext() {} };
    const doc = host.ownerDocument;
    const root = doc.createElement("div");
    root.className = "hmb-shot-basket nodrag nopan nowheel";
    root.dataset.hmbShotBasket = "";

    function element(tag, attrs = {}, children = []) {
      const node = doc.createElement(tag);
      for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
      node.append(...children);
      return node;
    }

    function button(label, click, attrs = {}) {
      const node = element("button", { type: "button", ...attrs }, [label]);
      node.addEventListener("click", click);
      return node;
    }

    const { button: launcher, update: updateLauncher } = launcherControl(doc, () => {
      if (entry.parentNode === root && !entry.hidden) open();
    });
    const close = button("닫기", () => dialog.close(), { "aria-label": "샷 바구니 닫기" });
    const heading = element("h2", { tabindex: "-1", autofocus: "" }, ["샷 바구니"]);
    const main = element("div", { class: "hmb-basket-main" });
    const error = element("div", { class: "hmb-basket-message", role: "alert" });
    const dialog = element("dialog", { "aria-label": "샷 바구니" }, [
      element("header", { class: "hmb-basket-header" }, [heading, close]), main, error,
    ]);
    const entry = element("div", { class: "hmb-shot-basket-launcher" }, [launcher]);
    root.append(element("style", {}, [styles]), dialog);
    host.append(root);

    let state;
    let pending;
    let destroyed = false;
    let context = {};
    let launcherCard = -1;
    let statusTimer;
    let statusRetries = 0;
    let visibleView;
    let project = "";
    let imagePicker;
    let imagePickerTimer;
    let imagePickerRetries = 0;
    let mapLink;
    let openWhenReady = null;
    // HMB_ONLY_CGT_CUT_BEGIN
    let onlyProjectShotPicker;

    function prepareForOnlyProjectShot(target) {
      if (!context.ready || !context.workflowName || !context.flowName || destroyed) return false;
      void request("only_shot_prepare", target).catch(() => {});
      return true;
    }

    function openForOnlyProjectShot(source) {
      if (!context.ready || !context.workflowName || !context.flowName || dialog.open || imagePicker || pending || destroyed) return false;
      const {button: trigger, isCurrent, ...target} = source;
      if (!isCurrent()) return false;
      const picker = {trigger, committing:false};
      onlyProjectShotPicker = picker;
      const title = "CGT 샷 선택 · 묶음 구성";
      setText(heading, title);
      dialog.setAttribute("aria-label", title);
      close.setAttribute("aria-label", "취소하고 닫기");
      setText(error, "");
      const projects = element("select", {"aria-label":"프로젝트"});
      const episode = element("select", {"aria-label":"에피소드"});
      const account = element("small");
      const rows = element("tbody");
      const status = element("p", {role:"status", class:"hmb-basket-help"});
      const name = element("output", {"data-hmb-cgt-exact-name":"", "aria-live":"polite"});
      const selectedHeading = element("h3");
      const selectedRows = element("div", {class:"hmb-cgt-selected-rows"});
      const count = element("span");
      const table = element("table", {}, [element("thead", {}, [element("tr", {}, [
        ...["Shot", "Artist", "Task status", "선택"].map(label => element("th", {scope:"col"}, [label])),
      ])]), rows]);
      const maxShots = 5;
      let tasks = [], selected = [], loading = false, serial = 0, projectId = "";
      const active = () => onlyProjectShotPicker === picker && dialog.open && isCurrent();
      const refresh = button("새로고침", () => void load(projectId, selected, true));
      function outputName() {
        const names = selected.map(shot => shot.source_name);
        const codes = names.map(name => /^(e[0-9]{3,})(s[0-9]{3,}c[0-9]{3,})__$/.exec(name));
        if (codes.length > 1 && codes[0] && codes.every(code => code?.[1] === codes[0][1])) {
          return `${codes[0][1]}_${codes.map(code => code[2]).join("-")}__`;
        }
        return names.join("+");
      }
      const confirm = button("확인", async () => {
        if (!active() || loading || confirm.disabled || picker.committing) return;
        const name = outputName();
        picker.committing = true;
        render();
        setText(error, "");
        try {
          const result = await request("only_shot_select", {...target, name});
          if (!result.changed) throw Error("샷 선택을 적용하지 못했습니다.");
          if (onlyProjectShotPicker === picker) dialog.close();
        } catch (reason) {
          if (onlyProjectShotPicker === picker) setText(error, reason.message || "샷 선택을 적용하지 못했습니다.");
        } finally {
          if (onlyProjectShotPicker === picker) {
            picker.committing = false;
            render();
          }
        }
      }, {class:"hmb-basket-primary"});
      const refreshRows = () => {
        rows.replaceChildren(...tasks.filter(shot => shot.episode === episode.value).map(shot => {
          const picked = selected.some(item => item.source_name === shot.source_name);
          const choose = button(picked ? "선택됨" : "선택 추가", () => {
            if (picked || selected.length >= maxShots) return;
            selected = [...selected, shot];
            render();
            selectedRows.lastElementChild?.querySelector("button")?.focus({preventScroll:true});
          }, {"aria-label":`${shot.source_name} ${picked ? "선택됨" : "선택 추가"}`, "aria-pressed":String(picked)});
          choose.disabled = picker.committing || picked || selected.length >= maxShots;
          return element("tr", {"data-selected":String(picked)}, [
            element("td", {}, [shot.source_name]), element("td", {}, [shot.artist]),
            element("td", {}, [shot.status]), element("td", {}, [choose]),
          ]);
        }));
      };
      const render = () => {
        const busy = picker.committing || loading;
        const preview = outputName();
        projects.disabled = busy;
        episode.disabled = busy || !tasks.length;
        refresh.disabled = busy;
        close.disabled = picker.committing;
        confirm.disabled = busy || !selected.length || preview.length > 128;
        setText(selectedHeading, `선택한 샷 · 대표 / 하위 (${selected.length}/${maxShots})`);
        setText(name, preview || "샷을 선택하면 예상 실행명이 표시됩니다.");
        setText(count, `${selected.length ? 1 : 0}개 대표 · ${Math.max(0, selected.length - 1)}개 하위`);
        selectedRows.replaceChildren(...selected.map((shot, index) => {
          const remove = button("선택 해제", () => {
            selected = selected.filter(item => item.source_name !== shot.source_name);
            render();
          }, {"aria-label":`${shot.source_name} 선택 해제`});
          remove.disabled = busy || index === 0 && selected.length > 1;
          if (index === 0 && selected.length > 1) remove.title = "하위 샷을 먼저 선택 해제하세요.";
          return element("article", {class:"hmb-cgt-selected-shot", "data-child":String(index > 0)}, [
            element("div", {}, [element("strong", {}, [`${String(index+1).padStart(2,"0")} · ${index ? "하위" : "대표"}`]),
              element("div", {}, [shot.source_name])]), remove,
          ]);
        }));
        refreshRows();
      };
      async function load(requestedProject, previous = [], refresh = false) {
        const sequence = ++serial;
        const previousEpisode = episode.value;
        loading = true;
        tasks = [];
        selected = [];
        setText(error, "");
        setText(status, "CGT에서 본인에게 배정된 샷을 불러오는 중입니다.");
        render();
        try {
          const data = await request("only_shot_catalog", {...target, project_id:requestedProject, refresh});
          if (!active() || sequence !== serial) return;
          projectId = data.project_id;
          syncOptions(projects, [["", "프로젝트 선택"], ...data.projects.map(project => [project.id, project.label])], projectId);
          tasks = data.tasks;
          const byName = new Map(tasks.map(shot => [shot.source_name, shot]));
          selected = previous.map(prior => byName.get(prior.source_name)).filter(Boolean);
          const episodes = [...new Set(tasks.map(shot => shot.episode))];
          syncOptions(episode, episodes.length ? episodes.map(value => [value, value]) : [["", "에피소드 선택"]],
            (episodes.includes(previousEpisode) ? previousEpisode : selected[0]?.episode || episodes[0] || ""));
          setText(account, data.account ? `${data.account} · AI_Shot · ${tasks.length}건` : "");
          setText(status, !data.available ? "CGT 프로젝트 또는 로그인 상태를 확인해 주세요." : !projectId
            ? "프로젝트를 선택하세요." : !tasks.length ? "이 프로젝트에 본인 배정 샷이 없습니다."
            : data.truncated ? "조회된 배정 샷이 일부만 표시됩니다." : "선택한 에피소드의 본인 배정 작업이 표시됩니다.");
        } catch (reason) {
          if (active() && sequence === serial) setText(status, reason.message || "CGT 목록을 불러오지 못했습니다.");
        } finally {
          if (active() && sequence === serial) {
            loading = false;
            render();
          }
        }
      }
      projects.addEventListener("change", () => { projectId = projects.value; void load(projectId); });
      episode.addEventListener("change", refreshRows);
      showView("only-project-shot", [
        element("style", {}, [`
          .hmb-shot-basket dialog[data-basket-view="only-project-shot"]{display:flex;flex-direction:column;width:min(1000px,94vw);height:min(682px,calc(100dvh - 24px));border-color:#9f4a79;background:#0b1020}
          .hmb-shot-basket dialog[data-basket-view="only-project-shot"]:not([open]){display:none}
          [data-basket-view="only-project-shot"] .hmb-basket-main{display:flex;flex:1;min-height:0;flex-direction:column;gap:14px;padding:14px 18px 0}
          [data-basket-view="only-project-shot"] .hmb-basket-header{flex:none}
          .hmb-cgt-shot-columns{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:14px;flex:1;min-height:0}
          .hmb-cgt-shot-pane{display:flex;flex-direction:column;gap:8px;min-width:0;min-height:0;padding:12px;background:#0e1525;border:1px solid #354058;border-radius:8px}
          .hmb-cgt-shot-heading{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
          .hmb-cgt-shot-pane h3{font-size:15px;margin:0}.hmb-cgt-shot-pane small{color:#9fb0c8}
          .hmb-cgt-shot-tools{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) auto;gap:6px;align-items:end}
          .hmb-cgt-shot-tools label{display:grid;gap:4px;min-width:0}.hmb-cgt-shot-tools select{width:100%;min-width:0;background:#090e1a}
          .hmb-cgt-shot-table{overflow:auto;overscroll-behavior:contain;flex:1}
          .hmb-cgt-shot-table table{width:100%;border-collapse:collapse}.hmb-cgt-shot-table thead{position:sticky;top:0;background:#0e1525}
          .hmb-cgt-shot-table :is(td,th){text-align:left;padding:6px;overflow-wrap:anywhere}.hmb-cgt-shot-table th{border-bottom:1px solid #354058}
          .hmb-cgt-shot-table td:last-child{white-space:nowrap}.hmb-cgt-shot-table tr[data-selected=true]{background:#402039}
          .hmb-cgt-shot-name{display:flex;gap:10px;padding:8px 10px;background:#0b1020;border:1px solid #354058;border-radius:7px}
          .hmb-cgt-shot-name strong{flex:none}.hmb-cgt-shot-name output{min-width:0;overflow-wrap:anywhere;color:#e6edf7}
          .hmb-cgt-selected-rows{display:grid;gap:8px;overflow:auto;overscroll-behavior:contain}
          .hmb-cgt-selected-shot{display:flex;align-items:center;justify-content:space-between;gap:10px;overflow-wrap:anywhere;padding:8px 10px;background:#141a2b;border:1px solid #354058;border-radius:7px}
          .hmb-cgt-selected-shot[data-child=true]{margin-left:14px}.hmb-cgt-selected-shot button{flex:none}
          .hmb-cgt-shot-actions{display:flex;align-items:center;justify-content:space-between;gap:14px;margin:0 -18px;padding:14px 18px;background:linear-gradient(100deg,#402039,#101626 70%)}
          .hmb-cgt-shot-actions button{flex:none;min-width:92px}
          @media(max-width:700px){.hmb-cgt-shot-columns{grid-template-columns:1fr;overflow:auto}.hmb-cgt-shot-table{min-height:130px;max-height:40vh}}
        `]),
        element("div", {class:"hmb-cgt-shot-columns"}, [
          element("section", {class:"hmb-cgt-shot-pane"}, [
            element("div", {class:"hmb-cgt-shot-heading"}, [element("h3", {}, ["CGT 본인 작업 목록"]), account]),
            element("div", {class:"hmb-cgt-shot-tools"}, [element("label", {}, ["프로젝트", projects]),
              element("label", {}, ["에피소드", episode]), refresh]), element("div", {class:"hmb-cgt-shot-table"}, [table]), status,
          ]),
          element("section", {class:"hmb-cgt-shot-pane"}, [selectedHeading,
            element("div", {class:"hmb-cgt-shot-name"}, [element("strong", {}, ["예상 네이밍"]), name]), selectedRows]),
        ]),
        element("footer", {class:"hmb-cgt-shot-actions"}, [count, confirm]),
      ]);
      stylePopupHeader(dialog.querySelector(".hmb-basket-header"), dialog);
      dialog.showModal();
      syncEntry();
      void load(projectId);
      return true;
    }
    // HMB_ONLY_CGT_CUT_END

    function closeFlowMap() {
      const link=mapLink;
      if(!link)return;
      mapLink=null;
      clearTimeout(link.timer);
      if(link.nativeId){
        void request("flow_map",{native_view:"close",view_id:link.nativeId}).catch(()=>{});
        return;
      }
      link.displays?.removeEventListener("screenschange",link.place);
      link.detachDialogGeometry?.();
      if(link.dialog)link.dialog.remove();
      else if(link.win&&!link.win.closed)link.win.close();
    }

    function openFlowMap(button) {
      if (destroyed || !root.isConnected || !context.flowName || !context.workflowName) return false;
      if (context.ready !== true) {
        const node=button?.closest?.(".react-flow__node");
        openWhenReady={button,node,nodeId:node?.getAttribute("data-id")};
        return "queued";
      }
      doc.getElementById("hmb-flow-opening-notice")?.remove();
      if(mapLink?.nativeId){mapLink.reveal();return true;}
      if(mapLink?.win&&!mapLink.win.closed){mapLink.win.focus();return true;}
      closeFlowMap();
      const parent=doc.defaultView;
      const onWindows=/Windows/i.test(parent.navigator.userAgent);
      if(onWindows && /Electron\/|griptape.nodes.desktop/i.test(parent.navigator.userAgent)){
        openNativeFlowMap();
      }else openBrowserFlowMap(true,onWindows);
      return true;
    }

    function openNativeFlowMap() {
      const nativeId=doc.defaultView.crypto?.randomUUID?.();
      if(!nativeId){openBrowserFlowMap(false,false);return}
      const link={nativeId,state:"pending",revealPending:false,inFlight:false,reveal};
      mapLink=link;
      function reveal(){
        if(mapLink!==link||link.state!=="ready"||link.revealPending||link.revealing)return;
        link.revealPending=true;
        void sync();
      }
      async function sync(){
        if(mapLink!==link||destroyed||link.inFlight)return;
        clearTimeout(link.timer);
        const revealing=link.revealPending;
        const operation=link.state==="pending"||revealing?"open":"poll";
        link.revealPending=false;
        link.revealing=revealing;
        link.inFlight=true;
        try{
          const response=await request("flow_map",{native_view:operation,view_id:nativeId});
          if(mapLink!==link||destroyed){
            if(operation==="open")void request("flow_map",{native_view:"close",view_id:nativeId}).catch(()=>{});
            return;
          }
          if(response?.native_view==="closed"){
            mapLink=null;
            if(link.revealPending)openNativeFlowMap();
            else if(revealing)openBrowserFlowMap(false,false);
            return;
          }
          if(response?.native_view!=="starting"&&response?.native_view!=="ready")throw Error();
          link.state=response.native_view;
        }catch{
          if(mapLink!==link||destroyed)return;
          closeFlowMap();
          openBrowserFlowMap(false,false);
        }finally{
          link.inFlight=false;
          link.revealing=false;
          if(mapLink===link&&!destroyed){
            // Polls and an explicit reveal share one request in flight.
            if(link.revealPending)void sync();
            else link.timer=setTimeout(sync,500);
          }
        }
      }
      void sync();
    }

    function enableFlowDialogGeometry(link, grip) {
      const dialog=link.dialog, parent=doc.defaultView;
      const clamp=(value,min,max)=>Math.min(max,Math.max(min,value));
      function apply(left,top,width,height){
        const viewport=doc.documentElement;
        width=Math.round(clamp(width,Math.min(360,viewport.clientWidth),viewport.clientWidth));
        height=Math.round(clamp(height,Math.min(240,viewport.clientHeight),viewport.clientHeight));
        left=Math.round(clamp(left,0,viewport.clientWidth-width));
        top=Math.round(clamp(top,0,viewport.clientHeight-height));
        Object.assign(dialog.style,{inset:"auto",margin:"0",left:`${left}px`,top:`${top}px`,width:`${width}px`,height:`${height}px`});
      }
      function size(rect,dx,dy){
        const viewport=doc.documentElement;
        apply(rect.left,rect.top,Math.min(rect.width+dx,viewport.clientWidth-rect.left),
          Math.min(rect.height+dy,viewport.clientHeight-rect.top));
      }
      function bindPointer(control, move, allow){
        let drag;
        control.addEventListener("pointerdown",event=>{
          if(event.button!==0||event.isPrimary===false||!allow(event))return;
          event.preventDefault();
          control.setPointerCapture(event.pointerId);
          drag={id:event.pointerId,x:event.screenX,y:event.screenY,rect:dialog.getBoundingClientRect()};
        });
        control.addEventListener("pointermove",event=>{
          if(drag?.id===event.pointerId)move(drag.rect,event.screenX-drag.x,event.screenY-drag.y);
        });
        const finish=event=>{if(drag?.id===event.pointerId)drag=null;};
        for(const name of ["pointerup","pointercancel","lostpointercapture"])control.addEventListener(name,finish);
      }
      bindPointer(grip,size,()=>true);
      grip.addEventListener("keydown",event=>{
        const direction={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
        if(!direction)return;
        event.preventDefault();
        const step=event.shiftKey?40:10;
        size(dialog.getBoundingClientRect(),direction[0]*step,direction[1]*step);
      });
      const fit=()=>{
        if(!dialog.style.width)return;
        const {left,top,width,height}=dialog.getBoundingClientRect();
        apply(left,top,width,height);
      };
      parent.addEventListener("resize",fit);
      link.detachDialogGeometry=()=>parent.removeEventListener("resize",fit);
      link.attachDialogHeader=header=>{
        if(!header)return;
        Object.assign(header.style,{cursor:"move",touchAction:"none"});
        bindPointer(header,(rect,dx,dy)=>apply(rect.left+dx,rect.top+dy,rect.width,rect.height),
          event=>!event.target.closest?.("button,input,select,textarea,a,[role=button]"));
      };
    }

    function openBrowserFlowMap(allowPopup,tryNative) {
      const parent=doc.defaultView;
      const link={revision:"",initialized:false};
      const bounds=s=>{
        const width=Math.min(s.availWidth||1280,1420),height=Math.min(s.availHeight||800,870);
        return {width,height,left:Math.round((s.availLeft??parent.screenX??0)+((s.availWidth||width)-width)/2),
          top:Math.round((s.availTop??parent.screenY??0)+((s.availHeight||height)-height)/2)};
      };
      const initial=bounds(parent.screen);
      const features=Object.entries(initial).map(([key,n])=>key+"="+n).join(",");
      // Reserve the browsing context on the click, before the engine round trip.
      if(allowPopup)try{link.win=parent.open("about:blank","_blank","popup=yes,"+features)}catch{}
      if(!link.win&&tryNative){openNativeFlowMap();return}
      if(!link.win){
        const frame=element("iframe",{title:"HMB Flow"});
        link.pendingClose=button("닫기",closeFlowMap,{class:"hmb-flow-pending-close"});
        const grip=element("button",{type:"button",class:"hmb-flow-resize","aria-label":"HMB Flow 창 크기 조정",title:"창 크기 조정 · 방향키"});
        link.dialog=element("dialog",{class:"hmb-flow-fallback","aria-label":"HMB Flow"},[frame,link.pendingClose,grip]);
        doc.body.append(link.dialog);link.dialog.show();link.win=frame.contentWindow;
        link.dialog.addEventListener("close",()=>{if(mapLink===link)closeFlowMap()});
        enableFlowDialogGeometry(link,grip);
      }
      mapLink=link;
      const win=link.win;
      const active=()=>mapLink===link&&!destroyed&&!win.closed;
      if(!link.dialog && typeof parent.getScreenDetails==="function"){
        parent.getScreenDetails().then(details=>{
          if(!active())return;
          link.displays=details;
          link.place=()=>{
            if(!active())return;
            const screen=details.screens.find(s=>s!==details.currentScreen)||details.currentScreen||parent.screen;
            const b=bounds(screen);
            try{win.resizeTo(b.width,b.height);win.moveTo(b.left,b.top)}catch{}
          };
          details.addEventListener("screenschange",link.place);link.place();
        }).catch(()=>{});
      }
      function notice(text){
        const d=win.document;
        let n=d.getElementById("hmb-flow-live-status");
        if(!text){n?.remove();return}
        if(!n){n=d.createElement("div");n.id="hmb-flow-live-status";n.setAttribute("role","status");
          n.style.cssText="position:fixed;top:10px;left:12px;z-index:50;padding:6px 12px;background:#20292d;color:#eef3ef";d.body.append(n)}
        n.textContent=text;
      }
      notice("현재 플로우를 읽는 중입니다.");
      async function sync(){
        if(!active()){if(mapLink===link)closeFlowMap();return}
        try{
          const r=await request("flow_map",{flow_name:context.flowName,include_html:!link.initialized,revision:link.revision});
          if(!active())return;
          if(!r?.ok||r.flow_name!==context.flowName)throw Error(r?.message||"작업공간 연결을 확인하세요.");
          if(!link.initialized){
            if(typeof r.html!=="string"||!r.html.startsWith("<!doctype html>"))throw Error("설치된 HMB Flow 화면을 확인하세요.");
            win.__HMB_FLOW_INSTALLED__=true;
            const d=win.document;d.open();d.write(r.html);d.close();
            link.initialized=true;
            if(link.dialog){
              win.close=()=>{if(mapLink===link)closeFlowMap()};
              link.pendingClose.remove();
              link.attachDialogHeader(d.querySelector(".picBar"));
            }
          }
          if(r.snapshot&&!win.HMBFlowPreview?.connectLive(r.snapshot))throw Error("플로우 연결 정보를 확인하세요.");
          link.revision=r.revision;notice("");
        }catch(e){
          if(!active())return;
          link.revision="";
          win.HMBFlowPreview?.connectLive({shots:[],instances:[],edges:[],slots:[]});
          notice(e.message||"플로우 조회가 지연되고 있습니다.");
        }finally{
          if(active())link.timer=setTimeout(sync,win.document.hidden?4500:1800);
        }
      }
      void sync();
    }
    function setText(node, text) {
      if (node.textContent !== text) node.textContent = text;
    }

    function syncOptions(select, values, current) {
      const signature = JSON.stringify(values);
      if (select.basketOptions !== signature) {
        select.replaceChildren(...values.map(([value, label]) => element("option", { value }, [label])));
        select.basketOptions = signature;
      }
      if (select.value !== current) select.value = current;
    }

    function showView(view, body) {
      if (view === visibleView) return;
      visibleView = view;
      dialog.dataset.basketView = view;
      main.replaceChildren(...body);
    }

    function resetImagePicker() {
      clearTimeout(imagePickerTimer);
      const previous = imagePicker;
      imagePicker = undefined;
      imagePickerRetries = 0;
      previous?.dispose?.();
    }

    function openImageShotPicker() {
      const image = state?.nodes?.image;
      if (!image || pending || imagePicker || destroyed || !dialog.open) return false;
      const imageNodes = [...doc.querySelectorAll(".react-flow__node[data-id]")]
        .filter(node => node.getAttribute("data-id") === image);
      if (imageNodes.length !== 1) return false;
      const trigger = imageNodes[0].querySelector("[data-shot-add]");
      if (!trigger || trigger.disabled) return false;
      const operation = {};
      imagePicker = operation;
      const handoff = dispose => {
        if (imagePicker !== operation) return;
        operation.dispose = dispose;
        if (dialog.open) dialog.close();
        syncEntry();
      };
      const event = new doc.defaultView.CustomEvent("hmb-basket-open-shot-hierarchy", {
        cancelable: true,
        detail: { projectId: state.project_id, beforeOpen: handoff, async onClose(result) {
          if (imagePicker !== operation || operation.returning || destroyed) return;
          operation.returning = true;
          operation.dispose = undefined;
          statusRetries = 0;
          // Cancel returns directly to this project. A committed selection
          // must not bring the old dialog back during the binding refresh.
          if (result?.committed === false && !dialog.open) dialog.showModal();
          await run("status");
          if (destroyed || imagePicker !== operation) return;
          imagePicker = undefined;
          if (!dialog.open && result?.committed === undefined && !shotCreated()) {
            dialog.showModal();
            render();
            if (["discovering", "preparing"].includes(state?.status)) retryStatusWhenReady();
          }
          syncEntry();
        } },
      });
      trigger.dispatchEvent(event);
      if (event.defaultPrevented && dialog.open) handoff();
      if (!event.defaultPrevented && imagePicker === operation && dialog.open) imagePicker = undefined;
      return event.defaultPrevented;
    }

    function tryImageShotPicker() {
      clearTimeout(imagePickerTimer);
      if (!imagePickerRetries) return;
      const attempt = () => {
        if (destroyed || !dialog.open || state?.status !== "ready"
          || state.cgt_required !== true || state.cgt_bound === true) return;
        imagePickerRetries -= 1;
        if (openImageShotPicker()) imagePickerRetries = 0;
        else if (imagePickerRetries) imagePickerTimer = setTimeout(attempt, imagePickerRetries > 12 ? 50 : 250);
      };
      attempt();
    }

    function open(projectsHint = [], prepare = false) {
      if (!context.ready || dialog.open || imagePicker || pending || destroyed) return false;
      if (context.empty && !state && Array.isArray(projectsHint) && projectsHint.length) {
        state = { status: "empty", projects: projectsHint, flow_name: context.flowName, shots: [] };
      }
      entry.hidden = true;
      stylePopupHeader(dialog.querySelector(".hmb-basket-header"), dialog);
      if (prepare) doc.defaultView.dispatchEvent(new doc.defaultView.Event("hmb-rodong-mart-basket-opening"));
      dialog.showModal();
      statusRetries = 0;
      void run(prepare ? "prepare" : "status");
      return true;
    }

    function resetView() {
      pending = undefined;
      state = undefined;
      project = "";
      clearTimeout(statusTimer);
      statusTimer = undefined;
      resetImagePicker();
      if (dialog.open) dialog.close();
    }

    function setContext(next) {
      if (destroyed) return;
      const changedScope = context.flowName !== next.flowName || context.workflowName !== next.workflowName;
      if (changedScope) openWhenReady = null;
      const switched = changedScope || context.epoch !== next.epoch;
      if (switched) {
        closeFlowMap();
        const createInNewFlow = ["create", "prepare"].includes(pending?.action) && !pending.flowName && !!next.flowName
          && (!pending.transitioned || pending.transitioned === next.flowName);
        const createdFlow = !context.flowName && !!next.flowName && state?.flow_name === next.flowName;
        if (createInNewFlow) pending.transitioned = next.flowName;
        else if (!createdFlow) resetView();
      }
      if (switched || !next.empty) launcherCard = -1;
      if (next.empty && next.ready && launcherCard < 0) {
        launcherCard = nextArtwork(previousLauncherCard);
        previousLauncherCard = launcherCard;
      }
      if (next.ready && next.empty && !next.hasBasket) updateLauncher(launcherCard);
      context = { ...next };
      root.dataset.emptyCanvas = String(Boolean(next.empty));
      syncEntry();
      if (context.ready === true && openWhenReady) {
        const {button,node,nodeId}=openWhenReady;
        openWhenReady = null;
        if (!button || (button.isConnected && button.closest(".react-flow__node") === node
            && node?.getAttribute("data-id") === nodeId)) openFlowMap(button);
      }
    }

    function syncEntry() {
      // Never leave a canvas launcher in a populated or loading flow, even
      // when a previous basket preparation finishes after its dialog closes.
      const empty = !destroyed && context.ready === true && context.empty === true && !context.hasBasket;
      entry.hidden = !empty || dialog.open || !!imagePicker;
      if (!empty) entry.remove();
      else if (entry.parentNode !== root) root.insertBefore(entry, dialog);
      if (context.flowName && context.workflowName) openActiveFlow = openFlowMap;
      else if (openActiveFlow === openFlowMap) openActiveFlow = undefined;
      // HMB_ONLY_CGT_CUT_BEGIN
      if (context.ready && context.flowName && context.workflowName) openOnlyProjectShot = openForOnlyProjectShot;
      else if (openOnlyProjectShot === openForOnlyProjectShot) openOnlyProjectShot = undefined;
      if (context.ready && context.flowName && context.workflowName) prepareOnlyProjectShot = prepareForOnlyProjectShot;
      else if (prepareOnlyProjectShot === prepareForOnlyProjectShot) prepareOnlyProjectShot = undefined;
      // HMB_ONLY_CGT_CUT_END
    }

    function retryStatusWhenReady() {
      if (statusRetries >= 18 || !dialog.open) return false;
      const delay = [150, 350, 650][statusRetries] ?? Math.min(650 + statusRetries * 350, 2500);
      statusTimer = setTimeout(() => { if (dialog.open) void run("status"); }, delay);
      statusRetries += 1;
      return true;
    }

    async function run(action, payload = {}) {
      if (pending || destroyed) return;
      clearTimeout(statusTimer);
      statusTimer = undefined;
      if (action === "create" || action === "prepare") statusRetries = 0;
      const operation = { action, flowName: context.flowName };
      pending = operation;
      error.textContent = "";
      render();
      try {
        const flowName = state?.flow_name || operation.flowName || "";
        const result = await request(action, { flow_name: flowName, ...payload });
        if (!result || result.ok === false) throw new Error(result?.message || "요청을 완료하지 못했습니다.");
        if (pending !== operation || destroyed) return;
        if (context.flowName && (operation.transitioned || result.flow_name) && result.flow_name !== context.flowName) {
          resetView();
          return;
        }
        if (!Array.isArray(result.projects) || !Array.isArray(result.shots)) throw new Error("샷 응답을 확인할 수 없습니다.");
        state = result.status === "discovering" && !result.projects.length && state?.projects.length
          ? { ...result, projects: state.projects } : result;
        if (action === "create" && state.cgt_required === true && state.cgt_bound !== true) imagePickerRetries = 16;
        if (["discovering", "preparing"].includes(state.status) && !shotCreated() && !retryStatusWhenReady() && dialog.open) {
          error.textContent = "준비 응답이 지연되고 있습니다. 다시 확인하면 현재 상태를 조회합니다.";
        }
      } catch (failure) {
        if (pending === operation && !destroyed) {
          if (action !== "status" || !retryStatusWhenReady()) error.textContent = failure.message || "샷 준비 상태를 확인하지 못했습니다.";
        }
      } finally {
        if (pending === operation) {
          pending = undefined;
          syncEntry();
          if (!destroyed && dialog.open) render();
        }
      }
    }

    function form() {
      const choose = element("select", { required: "", "aria-label": "프로젝트" });
      const submit = element("button", { type: "submit", class: "hmb-basket-primary" }, ["샷 바구니 들기"]);
      const update = () => { submit.disabled = !!pending || state?.status !== "empty" || !choose.value; };
      choose.addEventListener("change", () => { project = choose.value; update(); });
      const fields = element("form", { class: "hmb-basket-field" }, [
        element("label", { class: "hmb-basket-field" }, ["프로젝트", choose]),
        element("p", { class: "hmb-basket-help" }, ["프로젝트를 정한 뒤 ImageAsset의 CGT 샷 선택에서 본인의 에피소드와 컷을 지정하세요."]),
        submit,
      ]);
      fields.addEventListener("submit", event => {
        event.preventDefault();
        if (!submit.disabled) void run("create", { project_id: project, cgt_setup: true });
      });
      return { fields, paint() {
        const projects = state.projects;
        if (!projects.some(item => item.project_id === project)) project = "";
        syncOptions(choose, [["", "프로젝트 선택"], ...projects.map(item => [item.project_id, item.name || item.project_id])], project);
        choose.disabled = !!pending || state.status !== "empty";
        setText(submit, pending?.action === "create" || pending?.action === "prepare" || state.status !== "empty"
          ? "프로젝트와 샷을 준비 중입니다…" : "샷 바구니 들기");
        update();
      } };
    }

    const projectForm = form();
    const cgtNotice = element("p", { class: "hmb-basket-help", role: "status" });
    const openCgt = button("CGT 샷 선택", () => {
      imagePickerRetries = 0;
      if (!openImageShotPicker()) setText(cgtNotice, "ImageAsset의 샷 선택을 준비 중입니다. 잠시 뒤 다시 눌러 주세요.");
    }, { class: "hmb-basket-primary" });
    const statusNotice = element("p", { role: "status" });
    const retryStatus = button("다시 확인", () => {
      statusRetries = 0;
      void run("status");
    });

    function shotCreated() {
      return state?.shots.length > 0 && (state.cgt_required !== true || state.cgt_bound === true)
        && ["ready", "preparing"].includes(state.status);
    }

    function render() {
      if (!pending && shotCreated()) {
        dialog.close();
        return;
      }
      const requiresCgt = state?.cgt_required === true && state.cgt_bound !== true;
      if (state?.status === "empty" || (state?.status === "discovering" && state.projects.length)) {
        projectForm.paint();
        showView("project", [projectForm.fields]);
      } else if (requiresCgt && state.status === "ready") {
        if (visibleView !== "cgt") setText(cgtNotice, "ImageAsset에서 본인에게 배정된 CGT 에피소드와 컷을 선택하세요.");
        openCgt.disabled = !!pending;
        showView("cgt", [cgtNotice, openCgt]);
        if (!pending) tryImageShotPicker();
      } else {
        const notices = {
          discovering: "프로젝트 목록을 확인하고 있습니다.",
          preparing: "프로젝트와 샷을 준비 중입니다.",
          unavailable: "프로젝트에 연결할 수 없습니다.",
          occupied: "새 빈 작업공간에서 로동마트를 시작하세요.",
        };
        const waiting = ["discovering", "preparing"].includes(state?.status);
        statusNotice.hidden = waiting && !!error.textContent;
        setText(statusNotice, state?.message || notices[state?.status]
          || (pending ? "샷 바구니를 확인하고 있습니다…" : "샷 바구니 상태를 확인하세요."));
        retryStatus.hidden = !!pending || statusTimer !== undefined || (waiting && !error.textContent);
        retryStatus.disabled = !!pending;
        showView("status", [statusNotice, retryStatus]);
      }
    }

    // HMB_ONLY_CGT_CUT_BEGIN
    dialog.addEventListener("cancel", event => { if (onlyProjectShotPicker?.committing) event.preventDefault(); });
    // HMB_ONLY_CGT_CUT_END
    dialog.addEventListener("close", () => {
      if (dialog.open || imagePicker) return;
      // HMB_ONLY_CGT_CUT_BEGIN
      if (onlyProjectShotPicker) {
        const trigger = onlyProjectShotPicker.trigger;
        onlyProjectShotPicker = undefined;
        close.disabled = false;
        close.setAttribute("aria-label", "샷 바구니 닫기");
        setText(heading, "샷 바구니");
        dialog.setAttribute("aria-label", "샷 바구니");
        setText(error, "");
        visibleView = undefined;
        if (trigger?.isConnected) trigger.focus({preventScroll:true});
      }
      // HMB_ONLY_CGT_CUT_END
      syncEntry();
      clearTimeout(statusTimer);
      statusTimer = undefined;
      resetImagePicker();
      if (!destroyed && !entry.hidden) launcher.focus();
    });
    for (const event of ["pointerdown", "mousedown", "click", "dblclick", "wheel", "keydown", "keyup"]) {
      root.addEventListener(event, value => value.stopPropagation());
    }

    setContext(initialContext);
    return {
      setContext, open,
      destroy() {
        destroyed = true;
        if (openActiveFlow === openFlowMap) openActiveFlow = undefined;
        // HMB_ONLY_CGT_CUT_BEGIN
        if (openOnlyProjectShot === openForOnlyProjectShot) openOnlyProjectShot = undefined;
        if (prepareOnlyProjectShot === prepareForOnlyProjectShot) prepareOnlyProjectShot = undefined;
        // HMB_ONLY_CGT_CUT_END
        closeFlowMap();
        resetView();
        root.remove();
      },
    };
  }

  if (typeof window !== "undefined") {
    window.__hmbOpenFlowMap = button => openActiveFlow?.(button) ?? false;
    // HMB_ONLY_CGT_CUT_BEGIN
    window.__hmbOpenOnlyProjectShot = source => openOnlyProjectShot?.(source) ?? false;
    window.__hmbPrepareOnlyProjectShot = target => prepareOnlyProjectShot?.(target) ?? false;
    // HMB_ONLY_CGT_CUT_END
    window.__hmbMountShotBasket = mount;
    window.__hmbMountRodongMartStartup = mountStartup;
    window.__hmbStylePopupHeader = stylePopupHeader;
    window.__hmbRodongMartHeaderArt = { mount: mountHeaderArtwork, next() {
      previousHeaderCard = nextArtwork(previousHeaderCard);
      return previousHeaderCard;
    } };
  }
})();
