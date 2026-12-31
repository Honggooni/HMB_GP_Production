"""Build the HMB header and Rodong Mart overlay for the reviewed stock editors."""
from __future__ import annotations

import base64
import re
from hashlib import sha256
from pathlib import Path

if __package__:
    from .hmb_editor_0130_header import HEADER_SOURCE, integrate_header, integrate_header_0133
    from .restore_rodong_local_editor import EDITOR_1302, EDITOR_1303, EDITOR_1320, EDITOR_1330, EDITOR_1350, EDITOR_1360, editor_profile, entry_for_overlay, stock_entry_from_active
else:
    from hmb_editor_0130_header import HEADER_SOURCE, integrate_header, integrate_header_0133
    from restore_rodong_local_editor import EDITOR_1302, EDITOR_1303, EDITOR_1320, EDITOR_1330, EDITOR_1350, EDITOR_1360, editor_profile, entry_for_overlay, stock_entry_from_active
EDITOR = Path(__file__).resolve().parents[1] / "resources/editor"
STOCK_SHA256 = "841b879c94cd6bb18601f5b360daf094508bdfbfa0ec88b830a1caaf0df5871e"


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"Editor anchor changed: {old}")
    return source.replace(old, new, 1)


def connection_ui(helper: str | None = None) -> str:
    """Reuse the chain icon and refresh contract with the scoped editor."""
    source = helper if helper is not None else (EDITOR / "hmb-color-lut-native-header.js").read_text(encoding="utf-8")
    open_action = source[source.index("function hmbNativeOpenFlowMap("):source.index("function hmbNativeConnectionDeletionNotice(")]
    icon = source[source.index("function hmbNativeConnectionActions("):source.index("function hmbNativeConnectionSnapshot(")]
    icon = icon.replace("hmbNativeConnectionActions(nodeName, library, actions, className, style)", "hmb130ConnectionIcon(nodeName, library)")
    icon = icon.replace("if (!hmbNativeConnectionManaged(library) || !actions) return actions;", 'if (library !== "HMB_GP_Production") return null;')
    icon = icon.replace('${className || ""} nodrag', "nodrag hover:bg-white/10 rounded")
    icon = icon.replace("...style, width:", "width:")
    icon = replace_once(icon, "return (0, S.cloneElement)(actions, { children: [button, actions.props.children] });", "return button;")
    refresh = source[source.index("function hmbNativeConnectionSnapshot("):source.index("// HMB_DELETE_CONFIRM_END")]
    # Keep the legacy header intact. The scoped editor summarizes one checked
    # selection, without changing the engine's connection witnesses.
    begin = refresh.index("  if (!simple || nodes.length>1) for (const node of nodes) {")
    end = refresh.index('  const actions=add("div","");', begin)
    refresh = refresh[:begin] + "  hmb130DeleteSummary(nodes, impact, simple, add);\n" + refresh[end:]
    refresh = replace_once(refresh, 'if (typeof kq !== "undefined") kq.getState().setDirty(true);',
                          "fO.getState().setIsSaved(false);")
    return "\n".join((open_action, icon, refresh)).replace(
        "(0, R.", "(0, Z.").replace("(0, S.", "(0, Y.").replace(
        "(0, T.createPortal)", "(0, Cm.createPortal)").replace(
        "Xd.request(", "hmb130ConnectionRequest(").replace("vg(", "hmb130ConnectionError(")


def continue_artwork() -> str:
    source = (EDITOR / "hmb-continue-work-art.js").read_text(encoding="utf-8")
    for group in ("01-10", "11-20", "21-30"):
        artwork = (EDITOR / f"hmb-continue-work-{group}.webp").read_bytes()
        source = replace_once(source, "__HMB_CONTINUE_WORK_" + group.replace("-", "_") + "__",
                              "data:image/webp;base64," + base64.b64encode(artwork).decode("ascii"))
    return source


# The vendor compiler renamed these bindings between the reviewed bundles.
# Adapt only our insertion points and references, never the vendor source itself.
EDITOR_1302_BINDINGS = {
    "hFn":"CFn", "fO":"NE", "T1":"kQ", "ajn":"pjn", "R$t":"SX",
    "THt":"IWt", "VMn":"YMn", "gFn":"wFn", "ijn":"fjn", "QWt":"nqt",
    "bIe":"vLe", "fIe":"uLe", "UT":"fT", "mIe":"fLe", "tO":"hE",
    "xIe":"yLe", "$D":"pE", "Cm":"Pm",
}
EDITOR_1302_STOCK = EDITOR_1302.stock_digest
EDITOR_1303_BINDINGS = {
    "hFn":"EFn", "fO":"rD", "T1":"kQ", "ajn":"gjn", "R$t":"SX",
    "THt":"NWt", "VMn":"QMn", "gFn":"DFn", "ijn":"hjn", "QWt":"$Kt",
    "bIe":"NIe", "fIe":"TIe", "UT":"Dw", "mIe":"DIe", "tO":"BE",
    "xIe":"PIe", "$D":"RE", "Cm":"Tm", "yn":"Kn",
}


def editor_patch_fragment(fragment, bindings):
    if bindings is EDITOR_1303_BINDINGS:
        for old, new in (
            ("z.warning(", "Rn.warning("), ("z.error(", "Rn.error("), ("z.success(", "Rn.success("),
            ("_e=(0,Y.useCallback)(async", "ge=(0,Y.useCallback)(async"),
            ("hmbMart.enter(_e)", "hmbMart.enter(ge)"),
            ("[C.nodeHeaderItems,W", "[C.nodeHeaderItems,ee"),
            ("]),ge=", "]),he="),
            ("style:U,type:", "style:H,type:"),
            ("[_,G,te,u,c,l,d,f,p,m,h,H,U,ee,pe,ue,de,fe,me,ge",
             "[_,W,K,u,c,l,d,f,p,m,h,V,H,U,fe,le,ue,de,pe,he"),
            ("ye=mIe(t,!!ve.backgroundColor,N)", "ve=mIe(t,!!_e.backgroundColor,N)"),
            ("onDoubleClick:ce,", "onDoubleClick:se,"),
            ("style:tO(t)?ve:R", "style:tO(t)?_e:R"),
            ("he.map(e=>_e(e)),te?", "me.map(e=>ge(e)),K?"),
        ):
            fragment = fragment.replace(old, new)
    else:
        fragment = fragment.replace("[_,G,te,u,", "[_,G,ne,u,").replace("he.map(e=>_e(e)),te?", "he.map(e=>_e(e)),ne?")
    pattern = r"(?<![\w$])(" + "|".join(map(re.escape, bindings)) + r")(?![\w$])"
    return re.sub(pattern, lambda match: bindings[match.group()], fragment)


IMAGE_CANVAS_DROP = """
const hmbImageCanvasDrops = new Map();
const hmbImageCanvasLatestDrop = new WeakMap();
const hmbPendingImageDrops = new Map();
const hmbImageCanvasSelectionSelector = ".react-flow__node.selected,.react-flow__edge.selected";

// Reuse only decoded pixels. No file read, image encoding or SDK request on drag.
function hmbDropThumbnail(image) {
  const width = image?.naturalWidth || image?.videoWidth;
  const height = image?.naturalHeight || image?.videoHeight;
  if (!width || !height) return;
  try {
    const thumb = image.ownerDocument.createElement("canvas");
    const scale = Math.min(128 / width, 96 / height, 1);
    thumb.width = Math.max(1, Math.round(width * scale));
    thumb.height = Math.max(1, Math.round(height * scale));
    const context = thumb.getContext("2d");
    if (!context) return;
    context.drawImage(image, 0, 0, thumb.width, thumb.height);
    return thumb;
  } catch { /* Keep the native preview when a decoder is switching source. */ }
}

window.__hmbImageDragPreview = (event, image) => {
  const thumb = hmbDropThumbnail(image);
  if (thumb) event.dataTransfer?.setDragImage?.(thumb, 4, 4);
};

function hmbShowImageDrop(canvas, ticket, point) {
  if (!Number.isFinite(point?.x) || !Number.isFinite(point?.y)) return;
  const viewport = canvas.querySelector(".react-flow__viewport");
  if (!viewport || viewport.closest(".react-flow") !== canvas) return;
  const card = canvas.ownerDocument.createElement("div");
  card.dataset.hmbPendingImageLoader = ticket;
  card.setAttribute("role", "status");
  card.setAttribute("aria-busy", "true");
  Object.assign(card.style, {
    position:"absolute", left:point.x+"px", top:point.y+"px", zIndex:"10", pointerEvents:"none",
    display:"grid", justifyItems:"center", gap:"6px", padding:"10px", borderRadius:"9px",
    background:"#101626", border:"1px solid #5e96cd", color:"#dceaff",
    font:'13px/1.4 "HMB Hangul UI","Malgun Gothic",system-ui,sans-serif'
  });
  const thumb = hmbDropThumbnail(point.image);
  if (thumb) card.append(thumb);
  card.append("이미지 불러오는 중…");
  const remove = () => {
    clearTimeout(timer);
    hmbPendingImageDrops.delete(ticket);
    viewport.removeEventListener("hmb-image-loader-mounted", mounted);
    card.remove();
  };
  const mounted = event => { if (event.detail?.ticket === ticket) remove(); };
  const timer = setTimeout(remove, 30000);
  viewport.addEventListener("hmb-image-loader-mounted", mounted);
  hmbPendingImageDrops.set(ticket, remove);
  viewport.append(card);
  return remove;
}

async function hmbSingleImageDrop(handler, options) {
  const canvases = Array.from(document.querySelectorAll(".react-flow")).filter(node => node.getClientRects().length);
  const remove = canvases.length === 1 && options.tempId
    ? hmbShowImageDrop(canvases[0], options.tempId, options.position) : null;
  try { return await handler(options); }
  finally { remove?.(); }
}

function hmbImageCanvasSelection(canvas) {
  return Array.from(canvas.querySelectorAll(hmbImageCanvasSelectionSelector))
    .filter(element => element.closest(".react-flow") === canvas);
}

function hmbCancelImageCanvasDrop(ticket) {
  const drop = hmbImageCanvasDrops.get(ticket);
  if (!drop) return;
  hmbImageCanvasDrops.delete(ticket);
  hmbImageCanvasLatestDrop.delete(drop.canvas);
  drop.observer.disconnect();
  clearTimeout(drop.timeout);
}

window.__hmbBeginImageCanvasDrop = (canvas, point) => {
  hmbCancelImageCanvasDrop(hmbImageCanvasLatestDrop.get(canvas));
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("");
  const ticket = `hmb-image-canvas-drop-${id}`;
  const selection = new Set(hmbImageCanvasSelection(canvas));
  const selectionChanged = records => records.some(({target, oldValue}) =>
    target.matches(".react-flow__node,.react-flow__edge") && target.closest(".react-flow") === canvas &&
    (oldValue?.split(/\\s+/).includes("selected") ?? false) !== target.classList.contains("selected"));
  const observer = new MutationObserver(records => {
    if (selectionChanged(records)) hmbCancelImageCanvasDrop(ticket);
  });
  observer.observe(canvas, {subtree:true, attributes:true, attributeFilter:["class"], attributeOldValue:true});
  const current = () => {
    const selected = hmbImageCanvasSelection(canvas);
    return !selectionChanged(observer.takeRecords()) && selected.length === selection.size &&
      selected.every(element => selection.has(element));
  };
  hmbImageCanvasDrops.set(ticket, {canvas, observer, current, timeout:setTimeout(() => hmbCancelImageCanvasDrop(ticket), 120000)});
  hmbImageCanvasLatestDrop.set(canvas, ticket);
  // Selection belongs to the last drop. Each in-flight image keeps its own preview.
  hmbShowImageDrop(canvas, ticket, point);
  return ticket;
};
window.__hmbCancelImageCanvasDrop = ticket => {
  hmbPendingImageDrops.get(ticket)?.();
  hmbCancelImageCanvasDrop(ticket);
};

function hmbImageCanvasDropTicket(result, request) {
  return result.node_type === "HMBImageLoader" && result.specific_library_name === "HMB_GP_Production" &&
    typeof request?.request_id === "string" && request.request_id.startsWith("hmb-image-canvas-drop-") ? request.request_id : null;
}

function hmbSelectImageCanvasDrop(ticket, name, selectExactly, setEdges) {
  const drop = hmbImageCanvasDrops.get(ticket);
  if (!drop) return;
  const canSelect = drop.canvas.isConnected && drop.canvas.getClientRects().length && drop.current();
  hmbCancelImageCanvasDrop(ticket);
  if (!canSelect) return;
  selectExactly([name]);
  setEdges(edges => edges.some(edge => edge.selected) ? edges.map(edge => edge.selected ? {...edge, selected:false} : edge) : edges);
}
"""

IMAGE_OUTPUT_COLOR = """
function hmbImageReferenceList(element) {
  return element?.name === "reference_images" && element.ui_options?.hmb_image_reference_ports === true;
}

function hmbImageWireColor(elements, port) {
  if (port !== "IMAGE_OUT" || !Array.isArray(elements)) return "";
  return elements.some(element => element.name === port && element.ui_options?.hmb_blue_image_output === true)
    ? "#58aaff" : "";
}

function hmbImageDragWireColor(handle, getNode) {
  if (handle?.direction !== "output" || handle.id !== "IMAGE_OUT" || !handle.nodeId) return "";
  return hmbImageWireColor(getNode(handle.nodeId)?.data?.elements, handle.id);
}
"""


def integrate_image_reference_ports(source: str, digest: str) -> str:
    """Let only the opted-in HMB list number and style its native child inputs."""
    name = {
        STOCK_SHA256: "PZ", EDITOR_1302_STOCK: "FY", EDITOR_1303.stock_digest: "FY",
        EDITOR_1320.stock_digest: "WX", EDITOR_1330.stock_digest: "SX", EDITOR_1350.stock_digest: "kQ",
        EDITOR_1360.stock_digest: "S3",
    }[digest]
    modern = digest in (EDITOR_1320.stock_digest, EDITOR_1330.stock_digest, EDITOR_1350.stock_digest, EDITOR_1360.stock_digest)
    args, position = ("e,t,n,r", "n") if modern else ("e,t,r,i", "r")
    label = f"function {name}({args}){{"
    source = replace_once(source, label, label + (
        'if(hmbImageReferenceList(t))return `Image Reference ${' + position + '+1}`;'
    ))

    # Use the authoritative list's option even on an older saved child or a
    # legacy child name. Native row identity and connection types stay intact.
    if digest == EDITOR_1360.stock_digest:
        row = "ui_options:N,settable:P,badge:F,display_name:I"
        selected_list, options, ghost = "r", "N", "D"
    elif modern:
        row = "ui_options:M,settable:N,badge:P,display_name:F"
        selected_list, options, ghost = "r", "M", "T"
    else:
        row = "ui_options:N,settable:P,badge:F,display_name:I"
        selected_list, options, ghost = "i", "N", "E"
    marked = f"hmbImageReferenceList({selected_list})?{{...{options},hmb_image_reference_ports:!0}}:{options}"
    source = replace_once(source, row, row.replace(f"ui_options:{options}", f"ui_options:{marked}"))
    grid = "ui_options:{...t.ui_options,list_entry:!0,..."
    source = replace_once(source, grid, grid.replace("list_entry:!0,", (
        "list_entry:!0,...hmbImageReferenceList(e)&&{hmb_image_reference_ports:!0},"
    )))
    parameter = f'"data-parameter-name":{ghost}?void 0:e.parameter_name,onClick:'
    return replace_once(source, parameter, parameter.replace("onClick:", (
        '"data-hmb-image-reference-port":e.ui_options?.list_entry&&e.ui_options.hmb_image_reference_ports===true?``:void 0,onClick:'
    )))


def integrate_image_output_color(source: str, digest: str) -> str:
    """Color only opted-in image outputs, preserving the native media type."""
    if digest == EDITOR_1360.stock_digest:
        edge = "D=e}let O=D,{deleteElements:k}=bf()"
        drag = "h=e}let g=h,_=l?.id,v=l?.direction,y=l?.nodeId"
        source = replace_once(source, edge, edge.replace("O=D,", "O=hmbImageWireColor(d,T)||D,"))
        return replace_once(source, drag, drag.replace("g=h,", "g=hmbImageDragWireColor(l,f)||h,"))
    if digest in (EDITOR_1330.stock_digest, EDITOR_1350.stock_digest):
        hook = "oh" if digest == EDITOR_1350.stock_digest else "ah"
        edge = f"C=e}}let w=C,{{deleteElements:T}}={hook}()"
        drag = "h=e}let g=h,_=l?.id,v=l?.direction,y=l?.nodeId"
        source = replace_once(source, edge, edge.replace("w=C,", "w=hmbImageWireColor(d,x)||C,"))
        return replace_once(source, drag, drag.replace("g=h,", "g=hmbImageDragWireColor(l,f)||h,"))
    if digest == EDITOR_1320.stock_digest:
        edge = "S=e}let C=S,{deleteElements:w}=gh()"
        drag = "h=e}let g=h,_=l?.id,v=l?.direction,y=l?.nodeId"
        source = replace_once(source, edge, edge.replace("C=S,", "C=hmbImageWireColor(d,b)||S,"))
        return replace_once(source, drag, drag.replace("g=h,", "g=hmbImageDragWireColor(l,f)||h,"))
    flow_hook = "Nm" if digest == STOCK_SHA256 else "Wm" if digest == EDITOR_1302_STOCK else "Fm"
    edge = f"C=e}}let w=C,{{deleteElements:T}}={flow_hook}()"
    drag = "g=e}let _=g,v=u?.id,y=u?.direction,b=u?.nodeId"
    source = replace_once(source, edge, edge.replace("w=C,", "w=hmbImageWireColor(f,x)||C,"))
    return replace_once(source, drag, drag.replace("_=g,", "_=hmbImageDragWireColor(u,p)||g,"))


def integrate_image_canvas_drop(source: str, digest: str) -> str:
    """Preserve selection while a verified image loader is pending on the engine."""
    # Keep the stock metadata decision, upload destination and final image
    # validation. Pass File directly as single-file drops do instead of first
    # materializing a base64 representation of every image in a batch.
    single, upload = {
        STOCK_SHA256: ("gHt", "Nt("), EDITOR_1302_STOCK: ("DWt", "Nt("),
        EDITOR_1303.stock_digest: ("wWt", "Pt("), EDITOR_1320.stock_digest: ("wKt", "rr(r,"),
        EDITOR_1330.stock_digest: ("lXt", "Wt(r,"), EDITOR_1350.stock_digest: ("XXt", "Ut(r,"),
        EDITOR_1360.stock_digest: ("vmn", "PS(r,"),
    }[digest]
    anchor = 'test:e=>e.type.startsWith(`image/`),handler:'
    source = replace_once(source, anchor + single + ',needsUpload:!0',
                          anchor + f'e=>hmbSingleImageDrop({single},e),needsUpload:!0')
    reader = ('(t,n)=>{let r=new FileReader;r.onload=e=>{let r=e.target?.result?.toString();'
              'if(!r)return n(`File could not be read`);t(r)},r.onerror=()=>n(r.error),r.readAsDataURL(e)}'
              if upload.endswith(',') else
              '(t,r)=>{let i=new FileReader;i.onload=e=>{let i=e.target?.result?.toString();'
              'if(!i)return r(`File could not be read`);t(i)},i.onerror=()=>r(i.error),i.readAsDataURL(e)}')
    source = replace_once(source, 'l=await new Promise(' + reader + '),u=await ' + upload + 'l,e.name);return{file:e,',
                          'u=await ' + upload + 'e,e.name);return{file:e,')
    request, node, selected, focus, select, set_edges = {
        EDITOR_1330.stock_digest: ("n", "g", "!b", "E&&!b&&S(E)", "S", "a"),
        EDITOR_1360.stock_digest: ("n", "g", "!b", "D&&!b&&C(D)", "C", "a"),
        EDITOR_1350.stock_digest: ("n", "g", "!b", "E&&!b&&S(E)", "S", "a"),
        EDITOR_1320.stock_digest: ("r", "i", "!_", "E&&!_&&C(E)", "C", "o"),
        EDITOR_1303.stock_digest: ("t", "r", "!m", "C&&!m&&E(C)", "E", "a"),
    }.get(digest, ("t", "r", "!m", "w&&!m&&D(w)", "D", "a"))
    # 0.133 passes the workflow client after the request envelope.
    signature = "e,n,r" if digest in (EDITOR_1330.stock_digest, EDITOR_1350.stock_digest, EDITOR_1360.stock_digest) else f"e,{request}"
    start = f"`CreateNodeResultSuccess`,async({signature})=>{{"
    if source.count(start) != 1:
        raise ValueError("Editor create-node event anchor changed")
    first = source.index(start)
    last = source.index("CreateNodeResultFailure", first)
    handler = source[first:last]
    handler = replace_once(handler, start, start + f"const hmbDrop=hmbImageCanvasDropTicket(e,{request});")
    handler = replace_once(handler, f"selected:{selected},", f"selected:!hmbDrop&&{selected},")
    handler = replace_once(handler, f"),{focus},", f"),hmbSelectImageCanvasDrop(hmbDrop,{node},{select},{set_edges}),{focus},")
    return source[:first] + handler + source[last:]


def build(stock: bytes, *, header_source: Path = HEADER_SOURCE, helper: str | None = None) -> bytes:
    # Embed one reviewed font per editor, after symbol replacement. No remote
    # font request, widget-specific copy or machine-wide installation.
    editor = _build_editor(stock, header_source=header_source, helper=helper)
    token = b"__HMB_UI_FONT_WOFF2__"
    if editor.count(token) != 1:
        raise ValueError("Missing or duplicate HMB Hangul UI font declaration")
    font = EDITOR.parent / "fonts" / "HMBHangulUI" / "HMBHangulUI.woff2"
    if font.is_symlink() or not font.is_file() or font.stat().st_size != 888972:
        raise ValueError("HMB Hangul UI font is missing or has a different size")
    payload = font.read_bytes()
    if sha256(payload).hexdigest() != "04e741bd3991fa75264874044cea9c87a13053911a4914da6a852993bfdbea9c":
        raise ValueError("HMB Hangul UI font differs from the release")
    return editor.replace(token, base64.b64encode(payload), 1)


def previous_header(adapter: str) -> str:
    """Keep the synchronous mount in frozen editor builds byte-for-byte."""
    marker = "      card ??= artwork.next();\n"
    start = adapter.index(marker, adapter.index("function hmb130HeaderArtwork(")) + len(marker)
    end = adapter.index("\n    };\n  }, [nodeName, library]);", start)
    return adapter[:start] + "      return artwork.mount(header, card, true);" + adapter[end:]


def _build_editor(stock: bytes, *, header_source: Path, helper: str | None) -> bytes:
    digest = sha256(stock).hexdigest()
    if digest not in (STOCK_SHA256, EDITOR_1302_STOCK, EDITOR_1303.stock_digest,
                      EDITOR_1320.stock_digest, EDITOR_1330.stock_digest, EDITOR_1350.stock_digest, EDITOR_1360.stock_digest):
        raise ValueError("Unsupported stock Editor bundle")
    bindings = {EDITOR_1302_STOCK: EDITOR_1302_BINDINGS,
                EDITOR_1303.stock_digest: EDITOR_1303_BINDINGS}.get(digest, {})
    source = stock.decode("utf-8")
    # The host reads result details before individual request handlers run.
    # A nested ResultDetails is not a React child or a string for startsWith.
    # Preserve ordinary strings, the severity filter and the raw SDK payload.
    for old, new in (
        ('if(typeof e!=`string`&&e!==void 0)return Array.isArray(e.result_details)',
         'if(typeof e!=`string`&&e!=null)return Array.isArray(e.result_details)'),
        ('t.some(e=>e.level===`ERROR`||typeof e.level==`number`&&e.level>=40)',
         't.some(e=>e?.level===`ERROR`||typeof e?.level==`number`&&e.level>=40)'),
        ('t.map(e=>e.message).filter', 't.map(e=>hmb130ErrorText(e?.message)).filter'),
        ('e=>typeof e==`string`?e:e.message??JSON.stringify(e)',
         'e=>typeof e==`string`?e:hmb130ErrorText(e?.message??e)'),
        ('({text:e,verbatim:t,fromDump:!1})', '({text:hmb130ErrorText(e),verbatim:t,fromDump:!1})'),
        ('return{text:e.message,fromDump:!1}', 'return{text:hmb130ErrorText(e.message),fromDump:!1}'),
    ):
        source = replace_once(source, old, new)
    # The native failure presenter runs before the request's rejection handler.
    # Keep its original permission and severity checks, and use the unabridged
    # request here because the native formatter retains only its type.
    failure_filter = ".has(t.request.request_type))return;"
    source = replace_once(source, failure_filter, failure_filter
                          + "if(hmb130HandledNodeFailure(e.request,t.result))return;")
    # This is the editor's shared node catalog, after widget registration.
    # Retain Python type registration for saved nodes and canvas drops.
    if digest in (EDITOR_1320.stock_digest, EDITOR_1330.stock_digest, EDITOR_1350.stock_digest, EDITOR_1360.stock_digest):
        row, metadata = "Object.entries(n).forEach(([t,n])=>{", "let a=n.metadata||{},o=a.category"
    else:
        row, metadata = "Object.entries(r).forEach(([t,r])=>{", "let c=r.metadata||{},l=c.category"
    source = replace_once(source, row + metadata, row
        + 'if(e===`HMB_GP_Production`&&t===`HMBImageLoader`)return;' + metadata)
    source = integrate_image_canvas_drop(source, digest)
    source = integrate_image_output_color(source, digest)
    source = integrate_image_reference_ports(source, digest)
    basket = (EDITOR / "hmb-shot-basket.js").read_text(encoding="utf-8")
    basket = replace_once(basket, 'close.textContent = "로동 작업 계속";',
                          'close.textContent = "로동 작업 계속"; window.__hmbDecorateContinueWork(close);')
    # Local 0.130's transport supports workspace-scoped catalog preparation.
    # Keep legacy/team Editor profiles byte-for-byte unchanged.
    basket = replace_once(basket,
        'choose.addEventListener("change", () => { project = choose.value; update(); });',
        '''choose.addEventListener("change", () => {
        project = choose.value; update();
        // Read-only preparation cannot lock submission or change CGT Work.
        if (project) void request("status", { prewarm:true, project_id:project }).catch(() => {});
      });''')
    for suffix, placeholder in (
        ("launcher", "__HMB_RODONG_MART_ARTWORK__"),
        ("launcher-extra", "__HMB_RODONG_MART_EXTRA_ARTWORK__"),
        ("miners", "__HMB_RODONG_MART_MINERS_ARTWORK__"),
        ("dinoster", "__HMB_RODONG_MART_DINOSTER_ARTWORK__"),
        ("header", "__HMB_RODONG_MART_HEADER_ARTWORK__"),
    ):
        artwork = (EDITOR / f"hmb-rodong-mart-{suffix}.webp").read_bytes()
        basket = replace_once(basket, placeholder, "data:image/webp;base64," + base64.b64encode(artwork).decode("ascii"))
    adapter = (EDITOR / "hmb-rodong-editor-0130.js").read_text(encoding="utf-8")
    if digest not in (EDITOR_1350.stock_digest, EDITOR_1360.stock_digest):
        adapter = previous_header(adapter)

    def patch(content, old, new):
        if bindings:
            old, new = editor_patch_fragment(old, bindings), editor_patch_fragment(new, bindings)
        return replace_once(content, old, new)

    entry = bindings.get("hFn", "hFn")
    opening = f"function {entry}(){{"
    components = "\n".join((adapter, connection_ui(helper), header_source.read_text(encoding="utf-8"),
                           IMAGE_CANVAS_DROP, IMAGE_OUTPUT_COLOR))
    if digest in (EDITOR_1320.stock_digest, EDITOR_1330.stock_digest, EDITOR_1350.stock_digest, EDITOR_1360.stock_digest):
        return build_0132(source, components, basket, editor_1330=digest != EDITOR_1320.stock_digest,
                          editor_1350=digest in (EDITOR_1350.stock_digest, EDITOR_1360.stock_digest),
                          editor_1360=digest == EDITOR_1360.stock_digest).encode("utf-8")
    if bindings:
        components = editor_patch_fragment(components, bindings)
    source = replace_once(source, opening, f"{continue_artwork()}\n{basket}\n{components}\n{opening}")
    source = patch(
        source, "(S=e=>{let t=c.current,a=t?e.map",
        "(S=e=>hmb130GuardRemovals(e,i.current,hmbChanges=>{let e=hmbChanges,t=c.current,a=t?e.map",
    )
    source = patch(
        source, "measured:{width:300,height:48}}:e)))},t[0]=g,t[1]=h,t[2]=v,t[3]=_",
        "measured:{width:300,height:48}}:e)))}),t[0]=g,t[1]=h,t[2]=v,t[3]=_",
    )
    source = integrate_header(source, patch, artwork=True)
    source = patch(source, "isVisible:qe,minHeight:Je,minWidth:Ye",
                          "isVisible:qe,handleStyle:hmb130Library(r)===`HMB_GP_Production`?{opacity:0}:void 0,lineStyle:hmb130Library(r)===`HMB_GP_Production`?{opacity:0}:void 0,minHeight:Je,minWidth:Ye")
    source = patch(source, "t[158]!==Ze?(Qe=(0,Z.jsxs)(bIe,{...Te,children:[Ze,d]}),",
                          "t[158]!==Ze||t[159]?.props.hmbLibrary!==hmb130Library(r)?(Qe=(0,Z.jsxs)(bIe,{...Te,hmbLibrary:hmb130Library(r),children:[Ze,d]}),")
    source = patch(
        source, "{isOpen:u,close:d,open:f}=T1(),{isOpen:p,close:m,activeTab:g}=ajn()",
        "{isOpen:u,close:d,open:f}=T1(),hmbMart=hmbUseMartStartup(f,a,u,t,d),{isOpen:p,close:m,activeTab:g}=ajn()",
    )
    source = patch(
        source, 'else S(!1),f()}catch(e){console.error(`Failed to check workflow context:`,e),S(!1),f()}})()},[t,a,l,r,f]);',
        'else S(!1),!fO.getState().workflowName&&hmbMart.show()}catch(e){console.error(`Failed to check workflow context:`,e),S(!1),!fO.getState().workflowName&&hmbMart.show()}})()},[t,a,l,r,hmbMart.show]);',
    )
    source = patch(source, "_e=(0,Y.useCallback)(async()=>{try{let e=await h(),t=R$t(",
                          "_e=(0,Y.useCallback)(async hmbBeforeOpen=>{try{let e=await h(),t=R$t(")
    # All three stock New entry points run after the save/discard gate. Use
    # the checked workflow transition, not the deliberately blocked bulk reset.
    # Keep preview cleanup and ordinary node deletion on their original paths.
    if source.count("await kt();") != 3:
        raise ValueError("Editor New workflow transition anchors changed")
    source = source.replace("await kt();", "await hmb130PrepareNewWorkflow();")
    source = patch(source, "function hFn(){", "async function hmb130PrepareNewWorkflow(){"
        "return fO.getState().workflowName?"
        "hmb130ConnectionRequest(`HMBPrepareWorkflowTransitionRequest`,{}):kt();}function hFn(){")
    source = patch(
        source, 'r(c,{isSaved:!1})}catch(e){console.error(`Failed to create workflow:`,e),',
        'typeof hmbBeforeOpen===`function`&&hmbBeforeOpen(c),r(c,{isSaved:!1});return c}catch(e){console.error(`Failed to create workflow:`,e),',
    )
    source = patch(source, "return(0,Z.jsx)(THt,{initialWorkflowName:t||",
                          "return Z.jsxs(Z.Fragment,{children:[(0,Z.jsx)(THt,{initialWorkflowName:t||")
    source = patch(
        source, "_&&s&&(0,Z.jsx)(VMn,{isOpen:_,onClose:v})]})},t)})}var gFn=",
        "_&&s&&(0,Z.jsx)(VMn,{isOpen:_,onClose:v})]})},t)}),"
        "hmbMart.visible&&(hmbMart.entering||hmbMart.awaitingWorkflow||(!t&&a===`connected`))?"
        "Z.jsx(hmbMartStartup,{onDismiss:hmbMart.dismiss,onEnter:()=>hmbMart.enter(_e)}):null]})}var gFn=",
    )
    source = patch(source, "u?(0,Z.jsx)(ijn,{onClose:d}):null",
                          "u&&!hmbMart.visible?(0,Z.jsx)(ijn,{onClose:d,onRodong:!t?hmbMart.reopen:void 0}):null")
    source = patch(source, "function ijn({onClose:e}={})",
                          "function ijn({onClose:e,onRodong:hmbOnRodong}={})")
    source = patch(
        source, '(0,Z.jsx)(`div`,{className:`mb-4`,children:(0,Z.jsx)(`h2`,{className:`text-xl font-semibold text-foreground`,children:`Workflows`})})',
        'Z.jsxs(`div`,{className:`mb-4 flex items-center gap-3`,children:[Z.jsx(`h2`,{className:`text-xl font-semibold text-foreground`,tabIndex:-1,ref:hmbOnRodong?hmbFocusWorkflowTitle:void 0,children:`Workflows`}),'
        'hmbOnRodong?Z.jsx(J,{variant:`outline`,onClick:hmbOnRodong,children:`HMB 로동마트`}):null]})',
    )
    return patch(
        source, "children:[(0,Z.jsx)(QWt,{isLoading:Lt||!e,workflowReady:e,",
        "children:[Z.jsx(hmbMartCanvas,{ready:e&&!Lt,empty:!b.length,"
        "hasBasket:b.some(n=>Boolean(n.data?.metadata?.hmb_shot_basket_v1)),"
        "flowName:y,workflowName:fO.getState().workflowName,onCreated:async(flow,isCurrent)=>{"
        "const graph=await p(flow);if(!isCurrent())return;"
        "x(current=>Array.from(new Map([...current,...graph.nodes].map(node=>[node.id,node])).values()));"
        "D(current=>Array.from(new Map([...current,...graph.connections].map(edge=>[edge.id,edge])).values()));"
        "await v();}}),(0,Z.jsx)(QWt,{isLoading:Lt||!e,workflowReady:e,",
    ).encode("utf-8")

def build_0132(source: str, components: str, basket: str, *, editor_1330: bool = False, editor_1350: bool = False, editor_1360: bool = False) -> str:
    """Attach HMB views inside the scoped workflow surfaces in Desktop 0.31 and 0.32."""
    def patch(old: str, new: str) -> None:
        nonlocal source
        if editor_1360:
            # WidgetLoader now subscribes to the live store with a different hook.
            symbols = {"f":"v", "p":"y", "d":"_", "Y":"x", "h":"S", "v":"T", "S":"k",
                       "g":"C", "C":"A", "y":"E", "LP":"FO", "pt":"V4", "KO":"WS"}
            old, new = editor_patch_fragment(old, symbols), editor_patch_fragment(new, symbols)
        source = replace_once(source, old, new)

    # Render completion can change only the transient shot locks in ui_options.
    # A native lock toggle changes disabled without changing the value.
    # Update only HMB controls, leaving the vendor widgets' dependencies alone.
    deps = "i.value,N,c.status,P" if editor_1360 else "i.value,E,c.status,D"
    lock = ",t?.startsWith(`HMB`)?a.disabled:void 0" if editor_1350 else ""
    source = replace_once(source, "[" + deps + "]),c.status===`loading`",
        "[" + deps + lock + ",t===`HMBVideoPickerLibraryWidget`&&a.parameterName===`HMB_PICKER_STATE`"
        "?a.ui_options?.picker_shot_status:void 0]),c.status===`loading`")

    if editor_1360:
        # Desktop 0.35 adds an Enlarge row and a modal to every synced
        # widget. The five Agent shot bars use sync for editing the native
        # fields. Image Bash has its own canvas editor. Keep sync intact.
        source = replace_once(source, "L=T.length>0,R=!p&&a.height",
            "L=T.length>0&&!(t===`HMBAgentLibraryWidget`&&/^HMB_AGENT_SHOT_ROW_[1-5]$/.test(a.parameterName))"
            "&&!(t===`HMBImageBashWidget`&&a.parameterName===`bash_image`),"
            "R=!p&&a.height")

    # WidgetLoader's provider owns the request envelope. A previous tab can
    # remain mounted briefly after the active workflow store has switched.
    if editor_1350:
        store, scope, live_values = "KO", "pt()", "LP"
    else:
        store = "oO" if editor_1330 else "nO"
        scope, live_values = ("Kt()", "$N") if editor_1330 else ("pn()", "rP")
    patch(f"let f={scope}.store({live_values}),p=",
          f"let hmbWidgetScope={scope},f=hmbWidgetScope.store({live_values}),p=")
    patch("h=(0,Y.useCallback)(e=>{let t=d.current,{setParameterValue:n}=t",
          "h=(0,Y.useCallback)(e=>{let t=d.current;"
          "if(t.parameterName===`HMB_IMAGE_ASSET_THUMBNAIL_PATCH`&&"
          f"!hmb132ImageAssetWorkflowReady({store}.getState(),hmbWidgetScope))return;"
          "let {setParameterValue:n}=t")
    patch("p.current&&f.getState().clearNode(p.current)},[f])",
          "p.current&&f.getState().clearNode(p.current)},[f,hmbWidgetScope])")
    patch("return{...e,value:n,...v.length>0?{locked:S}:{},onChange:h,onLiveChange:g,setParameterValue:void 0}},[f,v,S,C,y,h,g])",
          "return{...e,value:n,...v.length>0?{locked:S}:{},onChange:h,onLiveChange:g,setParameterValue:void 0,"
          f"hmbWorkflowId:hmbWidgetScope.workflowId,hmbIsWorkflowCurrent:()=>"
          f"hmb132ImageAssetWorkflowReady({store}.getState(),hmbWidgetScope)" + "}},[f,v,S,C,y,h,g,hmbWidgetScope])")

    components = replace_once(
        components, "window.__hmbReadImageAssetAuthority0130 = async (nodeName, value, timeoutMs) => {",
        """function hmb132ImageAssetWorkflowReady(state, scope) {
  return Boolean(scope.workflowId && !scope.disposed && state.workflowId === scope.workflowId
    && state.workflowReady && !state.isOpeningWorkflow && !state.isRestoringWorkflow);
}
window.__hmbImageAssetActiveWorkflow0130 = () => nO.getState().workflowId || "";
window.__hmbReadImageAssetAuthority0130 = async (nodeName, value, timeoutMs, workflowId) => {
  if (!hmb132ImageAssetWorkflowReady(nO.getState(), {workflowId})) {
    throw new Error("Image library connection changed.");
  }""",
    )
    components = replace_once(components, "  }, {timeoutMs});\n  return result.finalized_value;",
                              "  }, {timeoutMs}, workflowId);\n  return result.finalized_value;")
    # 0.132 routes workflow operations by open_workflow_id. Keep engine-only
    # startup prewarm available before the first workflow has been opened.
    components = components.replace("yn.request(", "hmb132Request(").replace("yn.getSessionId?.()", "Nt.getSessionId()")
    components = components.replace("fO.getState().setIsSaved(false)", f"{store}.setState({{isSaved:false}})")
    components = components.replace("fO.getState()", "nO.getState()").replace("Cm.createPortal", "th.createPortal")
    components = components.replace("$D(node)", "DD(node)")
    for level in ("warning", "error", "success"):
        components = components.replace(f"z.{level}(", f"hmb132Toast.{level}(")

    # Capture the id as well as the displayed name for operations that outlive a tab switch.
    components = replace_once(components, "const origin = latest.current;",
                              "const origin = latest.current, originId = nO.getState().workflowId;")
    components = replace_once(components, "const isCurrent = () => controller.current &&",
                              "const isCurrent = () => controller.current && nO.getState().workflowId === originId &&")
    transport = """const hmb132Toast = p;
let hmb132WorkflowSessionWait;
function hmb132BindSession(sessionId) {
  Nt.setSessionId(sessionId);
  if (sessionId) hmb132WorkflowSessionWait?.finish();
}
function Le(fields) {
  if (Nt.getSessionId()) return hmb132ListWorkflows(fields);
  if (!hmb132WorkflowSessionWait) {
    let finish;
    const promise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        hmb132WorkflowSessionWait = undefined;
        reject(new Error("작업공간 세션 연결을 확인해 주세요."));
      }, 15000);
      finish = () => {
        clearTimeout(timer);
        hmb132WorkflowSessionWait = undefined;
        resolve();
      };
    });
    hmb132WorkflowSessionWait = {promise, finish};
  }
  return hmb132WorkflowSessionWait.promise.then(() => {
    if (!Nt.getSessionId()) throw new Error("작업공간 세션 연결이 해제되었습니다.");
    return hmb132ListWorkflows(fields);
  });
}
function hmb132Request(type, payload, options, workflowId = null) {
  const id = workflowId ?? nO.getState().workflowId;
  if (id) return Nt.forWorkflow(id).request(type, payload, options);
  if (type === "HMBShotBasketRequest" && payload.action === "status" && payload.payload?.prewarm) {
    return Nt.request(type, payload, options);
  }
  return Promise.reject(new Error("작업공간 연결을 확인해 주세요."));
}"""
    if editor_1330:
        # The scoped engine interface is retained. Only the reviewed bundle's
        # compiled references and the canvas event envelope have changed.
        components = components.replace("Nt.getSessionId()", "nt.getSessionId()")
        components = components.replace("nO.getState()", "oO.getState()")
        components = components.replace("th.createPortal", "Wm.createPortal").replace("DD(node)", "Hh(node)")
        transport = transport.replace("const hmb132Toast = p;", "const hmb132Toast = Je;")
        transport = transport.replace("function Le(fields)", "function _n(fields)")
        transport = transport.replace("Nt.", "nt.").replace("nO.getState()", "oO.getState()")
        if editor_1350:
            components = editor_patch_fragment(components, {"nt": "De", "oO": "KO", "Wm": "Gm", "Hh": "Uh"})
            transport = editor_patch_fragment(transport, {"nt": "De", "oO": "KO", "Je": "We", "_n": "c"})
        return build_0133(source, components, basket, transport, editor_1350=editor_1350, editor_1360=editor_1360)
    patch("Tn as Le,Tr as Re", "Tn as hmb132ListWorkflows,Tr as Re")
    patch("onSessionState:e=>Nt.setSessionId(e.sessionId)", "onSessionState:e=>hmb132BindSession(e.sessionId)")
    patch("Nt.setSessionId(e.config.sessionId??null),e.config",
          "hmb132BindSession(e.config.sessionId??null),e.config")
    # Invalidate pending deletes and connection actions as soon as the active
    # tab changes, before React can dispose the previous canvas layout.
    root = ("function DBn(){Y.useLayoutEffect(()=>nO.subscribe((next,previous)=>{"
            "if(next.workflowId!==previous.workflowId)hmbNativeStudioFlowEpoch+=1;}),[]);")
    patch("function DBn(){", "\n".join((continue_artwork(), basket, transport, components, root)))

    # React Flow now delivers NodeChangeSet rather than NodeChange[]. Forward
    # its original object for ordinary edits, including high-frequency drags.
    patch("t[19]!==b?(C=e=>{let t=s.current;if(t)for(let n of e.getByType(`select`))",
          "t[19]!==b?(C=hmbSet=>{const hmbApply=e=>{let t=s.current;if(t)for(let n of e.getByType(`select`))")
    patch("measured:{width:300,height:48}}:e)))},t[2]=h,t[3]=m,t[4]=_",
          "measured:{width:300,height:48}}:e)))};if(!hmbSet.getByType(`remove`).length)return hmbApply(hmbSet);"
          "hmb130GuardRemovals(hmbSet.toArray(),r.current,changes=>hmbApply(new Qm(changes)))},t[2]=h,t[3]=m,t[4]=_")

    patch("onDoubleClick:b,children:x,color:S})=>{let C=pn()",
          "onDoubleClick:b,children:x,color:S,hmbLibrary})=>{const hmbHeaderNodeName=e,hmbHeaderHost=Y.useRef(null),"
          "hmbArtworkRef=hmb130HeaderArtwork(e,hmbLibrary),hmbHeaderSlots=hmbUse130IntegratedHeader("
          "hmbHeaderHost,e,t,hmbLibrary,v,hmbArtworkRef);let C=pn()")
    patch("let e=T.nodeHeaderItems||[`lock`,`run`,`startFlow`];return Eze.filter",
          "let e=hmb130HeaderItems(t,hmbHeaderSlots||t===`HMBImageLoader`?hmbLibrary:null,T.nodeHeaderItems);return Eze.filter")
    patch("},[T.nodeHeaderItems,G]),_e=", "},[T.nodeHeaderItems,G,t,hmbLibrary,hmbHeaderSlots]),_e=")
    patch("onClick:e=>{e.preventDefault(),e.stopPropagation(),m()},style:U,type:`button`,children:(0,Z.jsx)(_T",
          "onClick:event=>{event.preventDefault(),event.stopPropagation(),hmbLibrary===`HMB_GP_Production`?"
          "hmb130RefreshConnections(hmbHeaderNodeName):m()},style:U,type:`button`,children:(0,Z.jsx)(_T")
    patch("[_,te,ne,l,s,c,u,d,f,m,h,ee,U,W,me,de,fe,pe,he,_e])",
          "[_,te,ne,l,s,c,u,d,f,m,h,ee,U,W,me,de,fe,pe,he,_e,hmbLibrary,hmbHeaderNodeName])")
    patch("be=Oze(t,!!ye.backgroundColor,F);return(0,Z.jsxs)(`div`,",
          "be=Oze(t,!!ye.backgroundColor,F);return hmb130IntegratedHeader(hmbHeaderSlots,(0,Z.jsxs)(`div`,")
    patch("onDoubleClick:le,style:kD(t)?ye:B", "onDoubleClick:le,ref:hmbHeaderHost,style:kD(t)?ye:B")
    # The pinned editor uses this header for both HMB and ordinary nodes.
    # Omit the Docs action from its children so no button or tooltip slot mounts.
    patch("children:[ge.map(e=>ve(e)),T.showNodeDocsButton!==!1&&(0,Z.jsx)(yOe,{"
          "className:`flex justify-center items-center p-0 w-8 h-8 rounded-md transition-colors "
          "borde-0 focus:outline-none focus:ring-0 active:bg-transparent nodrag select-none ${ee}`,"
          "nodeName:e,nodeType:t,style:U}),ne?",
          "children:[hmb130ConnectionIcon(e,hmbLibrary),ge.map(e=>ve(e)),ne?")
    patch("nodeName:e})]})})]})};function Fze", "nodeName:e})]})})]}))};function Fze")
    patch("isVisible:qe,minHeight:Je,minWidth:Ye",
          "isVisible:qe,handleStyle:hmb130Library(n)===`HMB_GP_Production`?{opacity:0}:void 0,"
          "lineStyle:hmb130Library(n)===`HMB_GP_Production`?{opacity:0}:void 0,minHeight:Je,minWidth:Ye")
    patch("t[159]!==Ze?(Qe=(0,Z.jsxs)(Pze,{...Te,children:[Ze,u]}),",
          "t[159]!==Ze||t[160]?.props.hmbLibrary!==hmb130Library(n)?(Qe=(0,Z.jsxs)(Pze,"
          "{...Te,hmbLibrary:hmb130Library(n),children:[Ze,u]}),")

    # Run through the same new-tab transaction and restoration gating as the
    # stock editor. The standard workflow dialog can always be reopened.
    patch("{isOpen:_,close:v,open:y}=V$(),{isOpen:b,close:x,activeTab:S}",
          "{isOpen:_,close:v,open:y}=V$(),hmbMart=hmbUseMartStartup(y,l,_,n,v),{isOpen:b,close:x,activeTab:S}")
    patch("ge=(0,Y.useCallback)(async()=>{try{let e=await y2(),n=V$.getState().lastPath",
          "ge=(0,Y.useCallback)(async hmbBeforeOpen=>{try{let e=await y2(),n=V$.getState().lastPath")
    patch("await v2(t,e,i)}catch(e){console.error(`Failed to create workflow:`",
          "const created=await v2(t,e,i);if(typeof hmbBeforeOpen===`function`)hmbBeforeOpen(created.workflowName);"
          "return created.workflowName}catch(e){console.error(`Failed to create workflow:`")
    patch("(0,Z.jsxs)(p4t,{children:[r?(0,Z.jsx)(wBn,{}):null,",
          "(0,Z.jsxs)(p4t,{children:[hmbMart.visible&&(hmbMart.entering||hmbMart.awaitingWorkflow||(!n&&l===`connected`))?"
          "Z.jsx(hmbMartStartup,{onDismiss:hmbMart.dismiss,onEnter:()=>hmbMart.enter(ge)}):null,r?(0,Z.jsx)(wBn,{}):null,")
    patch("_?(0,Z.jsx)(uIn,{onClose:v}):null", "_&&!hmbMart.visible?(0,Z.jsx)(uIn,{onClose:v,onRodong:!n?hmbMart.reopen:void 0}):null")
    patch("function uIn({onClose:e}={})", "function uIn({onClose:e,onRodong:hmbOnRodong}={})")
    patch('(0,Z.jsx)(`div`,{className:`mb-4`,children:(0,Z.jsx)(`h2`,{className:`text-xl font-semibold text-foreground`,children:`Workflows`})})',
          'Z.jsxs(`div`,{className:`mb-4 flex items-center gap-3`,children:[Z.jsx(`h2`,{className:`text-xl font-semibold text-foreground`,tabIndex:-1,ref:hmbOnRodong?hmbFocusWorkflowTitle:void 0,children:`Workflows`}),'
          'hmbOnRodong?Z.jsx(`button`,{type:`button`,className:`rounded border px-3 py-1`,onClick:hmbOnRodong,children:`HMB 로동마트`}):null]})')
    patch("children:[(0,Z.jsx)(SYt,{isLoading:Yt||!n,workflowReady:n,",
          "children:[Z.jsx(hmbMartCanvas,{ready:n&&!Yt,empty:!x.length,"
          "hasBasket:x.some(node=>Boolean(node.data?.metadata?.hmb_shot_basket_v1)),flowName:b,workflowName:nO.getState().workflowName,"
          "onCreated:async(flow,isCurrent)=>{const graph=await m(flow);if(!isCurrent())return;"
          "S(current=>Array.from(new Map([...current,...graph.nodes].map(node=>[node.id,node])).values()));"
          "O(current=>Array.from(new Map([...current,...graph.connections].map(edge=>[edge.id,edge])).values()));"
          "await y();}}),(0,Z.jsx)(SYt,{isLoading:Yt||!n,workflowReady:n,")
    return source


VIEWPORT_ZOOM_HINT = """
function hmbUseViewportMotion(marker) {
    const ref = Y.useRef(null);
    const handlers = Y.useMemo(() => {
        let root = null;
        let startZoom = null;
        let zoomHandled = false;
        let releaseHint = null;
        let startedAt = 0;
        let lastMoveWasFit = false;
        function end() {
            root?.removeAttribute(marker);
            releaseHint?.();
            root = null;
            startZoom = null;
            zoomHandled = false;
            releaseHint = null;
        }
        return {
            ref,
            onMoveStart(_event, viewport) {
                end();
                root = ref.current;
                startedAt = Number.isFinite(_event?.timeStamp) ? _event.timeStamp : 0;
                lastMoveWasFit = !_event;
                root?.setAttribute(marker, "");
                startZoom = Number.isFinite(viewport?.zoom) ? viewport.zoom : null;
            },
            onMove(_event, viewport) {
                if (root) lastMoveWasFit = !_event;
                if (!root || root !== ref.current || zoomHandled || !Number.isFinite(viewport?.zoom)) return;
                if (startZoom === null) startZoom = viewport.zoom;
                if (Math.abs(viewport.zoom - startZoom) < 0.00001) return;
                const target = root.querySelector(".react-flow__viewport");
                if (!target) return;
                zoomHandled = true;
                // A temporary canvas layer makes Chromium rasterize the
                // entire HMB dashboard twice on a cold zoom. Keep the
                // native marker, but leave layer selection to Chromium.
                if (target.querySelector("[data-hmb-size-floor],[data-hmb-native-node-type]")) return;
                const style = target.style;
                const property = "will-change";
                const prior = style.getPropertyValue(property);
                if (prior.split(",").some(value => value.trim() === "transform")) return;
                const priority = style.getPropertyPriority(property);
                const hint = prior && prior !== "auto" ? prior + ", transform" : "transform";
                style.setProperty(property, hint, priority);
                releaseHint = () => {
                    if (style.getPropertyValue(property) !== hint || style.getPropertyPriority(property) !== priority) return;
                    if (prior) style.setProperty(property, prior, priority);
                    else style.removeProperty(property);
                };
            },
            onMoveEnd(event, viewport) {
                // XYFlow may deliver a previous wheel/fit completion after a new
                // gesture. A fit that actually moved last owns the final zoom.
                if (root && viewport && ((!event && !lastMoveWasFit) ||
                        (Number.isFinite(event?.timeStamp) && event.timeStamp > 0 && event.timeStamp < startedAt))) return;
                if (Number.isFinite(viewport?.zoom)) {
                    const canvas = ref.current?.querySelector(".react-flow__viewport");
                    if (canvas) {
                        const detail = canvas.hasAttribute("data-hmb-detail");
                        if (viewport.zoom >= 0.85 && !detail) canvas.setAttribute("data-hmb-detail", "");
                        if (viewport.zoom < 0.70 && detail) canvas.removeAttribute("data-hmb-detail");
                    }
                }

                end();
            },
        };
    }, [marker]);
    Y.useEffect(() => {
        const onVisibility = () => { if (document.hidden) handlers.onMoveEnd(); };
        window.addEventListener("blur", handlers.onMoveEnd);
        document.addEventListener("visibilitychange", onVisibility);
        return () => {
            window.removeEventListener("blur", handlers.onMoveEnd);
            document.removeEventListener("visibilitychange", onVisibility);
            handlers.onMoveEnd();
        };
    }, [handlers]);
    return handlers;
}
"""


def integrate_viewport_zoom_hint(source: str, *, editor_1350: bool, editor_1360=False) -> str:
    """Keep the stock viewport motion marker while hinting only scaling."""
    hook, marker, root, begin, end = (
        ("zbe", "Rbe", "er", "tr", "nr") if editor_1350 else ("ube", "lbe", "Zn", "Qn", "$n")
    )
    if editor_1360:
        hook, marker, root, begin, end = "RLe", "LLe", "Kt", "qt", "Jt"
    stock = (
        f"function {hook}(){{let e=(0,X.c)(3),t=(0,Y.useRef)(null),n;"
        f"e[0]===Symbol.for(`react.memo_cache_sentinel`)?(n=()=>t.current?.setAttribute({marker},``),e[0]=n):n=e[0];"
        f"let r=n,i;e[1]===Symbol.for(`react.memo_cache_sentinel`)?(i=()=>t.current?.removeAttribute({marker}),e[1]=i):i=e[1];"
        "let a=i,o;return e[2]===Symbol.for(`react.memo_cache_sentinel`)?(o={ref:t,onMoveStart:r,onMoveEnd:a},e[2]=o):o=e[2],o}"
    )
    hint = VIEWPORT_ZOOM_HINT
    if editor_1360:
        stock = editor_patch_fragment(stock, {"X":"S", "Y":"x"})
        hint = hint.replace("Y.use", "hmbReact136.use")
    source = replace_once(source, stock, hint + f"function {hook}(){{return hmbUseViewportMotion({marker})}}")
    motion = f"ref:{root},onMoveStart:{begin},onMoveEnd:{end}"
    source = replace_once(source, "{" + motion + "}=" + hook + "()", "{" + motion + ",onMove:hmbViewportMove}=" + hook + "()")
    return replace_once(source, "{" + motion + ",className:", "{" + motion + ",onMove:hmbViewportMove,className:")


def integrate_initial_canvas(source: str, components: str, *, editor_1360: bool) -> tuple[str, str]:
    """Skip only stale HMB mounts in the initial empty list of a new workflow."""
    # Preserve the identities of nodeTypes and React Flow's shared store.
    # The context wraps only the main controlled canvas, never a subflow.
    if editor_1360:
        canvas, factory, dynamic = "qne,{ref:Kt,", "(0,Y.jsxs)", "xt=(0,x.useMemo)(()=>({[r3.dynamic]:e=>"
    else:
        canvas, factory, dynamic = "gse,{ref:er,", "(0,Z.jsxs)", "xt=(0,Y.useMemo)(()=>({[Lh.dynamic]:e=>"
    source = replace_once(source, factory + "(" + canvas, "hmbRenderCanvas(" + canvas)
    source = replace_once(source, dynamic, dynamic + "useHmbRetiredNode(e.data)?null:")
    return source, components + """
// A keyed canvas initially has an empty controlled list. The enclosing
// React Flow store can still render the previous tab's nodes until its
// effects run. Avoid mounting those obsolete HMB widgets against the new
// workflow. Keep all real nodes, previews and later edits on the stock path.
const HmbOpeningEmpty = Y.createContext(false);
function HmbCanvasStart({nodes, children}) {
  const [initialEmpty] = Y.useState(() => nodes?.length === 0 ? nodes : null);
  return Z.jsx(HmbOpeningEmpty.Provider, {value: initialEmpty !== null && nodes === initialEmpty && !nodes.length, children});
}
function hmbRenderCanvas(Flow, props, key) {
  return Z.jsx(HmbCanvasStart, {nodes: props.nodes, children: Z.jsxs(Flow, props, key)});
}
function useHmbRetiredNode(data) {
  return Y.useContext(HmbOpeningEmpty) && hmb130Library(data) === "HMB_GP_Production";
}
"""


def integrate_hmb_resize_outline(components: str) -> str:
    """Retain one hidden outline per viewport on the reviewed media-resize path.

    Adding and removing a viewport child for each drag invalidates styles on
    every sibling node. Release it with the last expanded HMB header.
    """
    bind = "function hmb130BindResizeFloor(node, type) {"
    components = replace_once(components, bind, """
function hmb130ParkOutline(viewport, outline) {
  outline.removeAttribute("data-hmb-resize-preview");
  const spare = viewport.querySelector(":scope > [data-hmb-resize-spare]");
  if (spare && spare !== outline) {
    outline.remove();
    return;
  }
  outline.setAttribute("aria-hidden", "true");
  outline.setAttribute("data-hmb-resize-spare", "");
  outline.style.cssText = "display:none;pointer-events:none";
  if (outline.parentNode !== viewport) viewport.appendChild(outline);
}
""" + bind)
    mounted = '  node.setAttribute("data-hmb-size-floor",type);'
    components = replace_once(components, mounted, mounted + """
  const ownerView = node.closest(".react-flow__viewport");
  if (ownerView && !ownerView.querySelector(":scope > [data-hmb-resize-spare], :scope > [data-hmb-resize-preview]")) {
    hmb130ParkOutline(ownerView, doc.createElement("div"));
  }""")
    teardown = '    node.removeAttribute("data-hmb-size-floor");'
    components = replace_once(components, teardown, teardown + """
    if (ownerView && !ownerView.querySelector("[data-hmb-size-floor]")) {
      ownerView.querySelector(":scope > [data-hmb-resize-spare]")?.remove();
    }""")
    components = replace_once(components, '  const outline = doc.createElement("div");', """
  const outline = viewport.querySelector(":scope > [data-hmb-resize-spare]") || doc.createElement("div");
  outline.removeAttribute("data-hmb-resize-spare");""")
    return replace_once(components, "    pending = null;\n    outline.remove();",
                        "    pending = null;\n    hmb130ParkOutline(viewport, outline);")


_replace_editor_fragment = replace_once


def integrate_hmb_alignment_guides(source: str, *, editor_1350: bool, editor_1360=False) -> str:
    """Avoid invalidating the entire graph when an alignment guide appears or disappears."""
    name, props, nodes = (("Kbe", "horizontal:ge,vertical:ve", "St") if editor_1350 else
                          ("_be", "horizontal:he,vertical:_e", "xt"))
    if editor_1360:
        name, props, nodes = "VLe", "horizontal:he,vertical:_e", "C"
        def replace_once(text, old, new):
            symbols = {"X":"S", "Z":"Y", "qbe":"HLe"}
            return _replace_editor_fragment(text, editor_patch_fragment(old, symbols), editor_patch_fragment(new, symbols))
    else:
        replace_once = _replace_editor_fragment
    start = name + ",{" + props
    keep = nodes + '?.some(item=>item?.data?.metadata?.library==="HMB_GP_Production")'
    source = replace_once(source, start + "}", start + ",hmbKeep:" + keep + "}")
    component = "function " + name + "(e){let t=(0,X.c)(3),{horizontal:n,vertical:r}=e;"
    source = replace_once(source, component + "if(typeof n", component + "if(!e.hmbKeep&&typeof n")
    # Leave stock guide visibility, DPR, coordinates and pointer handling intact.
    # No line to draw means no backing bitmap, even if the viewport moves.
    context = "t=e?.getContext(`2d`);if(!t||!e)return;let c=window.devicePixelRatio;"
    draw = context + "e.width=i*c,e.height=a*c"
    source = replace_once(
        source, "let e=s.current," + draw,
        'let e=s.current;if(typeof n!=="number"&&typeof r!=="number"){'
        'if(e&&(e.width||e.height))e.width=e.height=0;return}let ' + draw,
    )
    if not editor_1350:
        return source
    # Carry the HMB flag through both React memo caches and the drawing
    # effect, including transitions with unchanged guide coordinates.
    source = replace_once(source,
        "t[0]!==n||t[1]!==r?(i=(0,Z.jsx)(qbe,{horizontal:n,vertical:r})",
        "t[0]!==n||t[1]!==r||t[2]?.props?.hmbKeep!==e.hmbKeep?"
        "(i=(0,Z.jsx)(qbe,{horizontal:n,vertical:r,hmbKeep:e.hmbKeep})")
    source = replace_once(source,
        "function qbe(e){let t=(0,X.c)(8),",
        "function qbe(e){const hmbKeep=e.hmbKeep;let t=(0,X.c)(8),")
    source = replace_once(source,
        "t[4]!==i?(c=()=>{let e=s.current;if(typeof n",
        "t[4]!==i||t[6]?.[5]!==hmbKeep?(c=()=>{let e=s.current;if(typeof n")
    source = replace_once(source, "l=[i,a,o,n,r],t[0]=a", "l=[i,a,o,n,r,hmbKeep],t[0]=a")
    # Canvas dimensions truncate fractional CSS pixels times DPR. A write
    # resets the context even for an identical size. Reset the transform
    # and default stroke explicitly on reuse (an invalid CSS colour is ignored).
    return replace_once(source,
        draw + ",t.scale(c,c),t.clearRect(0,0,i,a)",
        context + "if(hmbKeep){"
        "const w=Math.trunc(i*c),h=Math.trunc(a*c);"
        "if(e.width!==w)e.width=w;if(e.height!==h)e.height=h;"
        't.setTransform(c,0,0,c,0,0);t.strokeStyle="#000"'
        "}else{e.width=i*c,e.height=a*c,t.scale(c,c)}t.clearRect(0,0,i,a)")


def integrate_header_first_paint(components: str) -> str:
    """Join the widget header before paint in the supported Desktops."""
    components = replace_once(components, "  doc.head.append(face, style);", """  doc.head.append(face, style);
  // Decode the embedded face before widgets start measuring labels.
  doc.fonts?.load?.('14px "HMB Hangul UI"')?.catch(() => {});""")
    components = replace_once(components, "  const [slots, setSlots] = Y.useState(null);", """  // Widget mount and retire events occur outside React. The external store
  // commits a changed portal synchronously without forcing unrelated updates.
  const [store] = Y.useState(() => {
    let snapshot = null, listener;
    return {
      read: () => snapshot,
      subscribe(callback) { listener = callback; return () => { listener = undefined; }; },
      set(value) { if (snapshot !== value) { snapshot = value; listener?.(); } },
    };
  });
  const slots = Y.useSyncExternalStore(store.subscribe, store.read);
  const [primed, primeHeader] = Y.useState(false);""")
    # On first mount React may not have subscribed to the store yet. Flush
    # once in layout even when a sibling populates the slots in a passive
    # effect. The stock-only loader and other libraries need no extra commit.
    components = replace_once(components, """    discover();
    return () => {
      owner.cancel?.();""", """    discover();
    if (!primed && nodeType !== "HMBImageLoader") primeHeader(true);
    return () => {
      owner.cancel?.();""")
    components = replace_once(components, """    let active, frame = null, retired = null;
    const discover = () => {
      frame = null;""", """    let active, queued = false, disposed = false, retired = null;
    const discover = () => {
      queued = false;
      if (disposed) return;""")
    # compactHost() and its dedicated row change height on shot switches.
    # Ignore only this known set of heights on the live pair. Retain every
    # other inline property, priority and unexpected height in the key.
    components = replace_once(components,
        "    let active, queued = false, disposed = false, retired = null;",
        """    let active, queued = false, disposed = false, retired = null;
    let lastShotStyle;
    const shotStyles = nodeType === "HMBSeedanceGeneration" ? new Map() : null;
    const shotStyleKey = (element, widget) => {
      const style = element.style;
      return JSON.stringify([...style].map(name => {
        const size = widget ? ["height","min-height","max-height","flex-basis"].includes(name)
                            : name === "--hmb-generator-head-height";
        const value = style.getPropertyValue(name);
        const rowHeight = size && /^(64|106|148|190|232|274)px$/.test(value);
        return [name, rowHeight ? "" : value, style.getPropertyPriority(name)];
      }));
    };""")
    components = replace_once(components, "      if (candidate === active ||", """      if (shotStyles) {
        shotStyles.clear();
        const row = candidate?.container.closest("[data-hmb-generator-head]");
        if (row && node.contains(row)) {
          shotStyles.set(candidate.container, shotStyleKey(candidate.container, true));
          shotStyles.set(row, shotStyleKey(row, false));
        }
      }
      if (candidate === active ||""")
    components = replace_once(components, '      if (change.target === node && change.attributeName === "style") {',
        """      if (change.attributeName === "style" && active && shotStyles?.has(change.target)) {
        // A batch exposes the final style even for its first mutation.
        if (lastShotStyle === change.target) return false;
        lastShotStyle = change.target;
        return shotStyles.get(change.target) !== shotStyleKey(change.target, change.target === active.container);
      }
      if (change.target === node && change.attributeName === "style") {""")
    components = replace_once(components, "      if (changes.some(needsHeader)) schedule();",
        "      lastShotStyle = undefined;\n      if (changes.some(needsHeader)) schedule();")
    components = replace_once(components,
        'attributeFilter:["hidden", "style", "class", "data-hmb-color-lut-widget"',
        'attributeFilter:["hidden", "style", "class", "data-hmb-generator-head", "data-hmb-color-lut-widget"')
    components = replace_once(components, "      setSlots(candidate);", "      store.set(candidate);")
    components = replace_once(components,
        "    const schedule = () => { if (frame === null) frame = view.requestAnimationFrame(discover); };",
        """    // One discovery per commit, after sibling widgets have mounted.
    // Waiting for the next frame would paint both titles and shift the rows.
    const schedule = () => {
      if (!queued && !disposed) {
        queued = true;
        view.queueMicrotask(discover);
      }
    };""")
    components = replace_once(components, "retired = active.container; active = null; setSlots(null); schedule();",
                              "retired = active.container; active = undefined; schedule();")
    components = replace_once(components, """      if (frame !== null) view.cancelAnimationFrame(frame);
      doc.removeEventListener("hmb-color-lut-header-ready", ready);""",
                              """      disposed = true;
      doc.removeEventListener("hmb-color-lut-header-ready", ready);""")
    components = replace_once(components, "[host, nodeName, nodeType, library, collapsed]);",
                              "[host, nodeName, nodeType, library, collapsed, store]);")
    # Generic parameter rows animate geometry and opacity for 300ms, clipping
    # restored content while it is already at its final size. Keep colour feedback.
    return replace_once(components, '      "{min-height:1200px!important}";',
        '''      "{min-height:1200px!important}" +
      rule + " [data-parameter-name].transition-all" +
      "{transition-property:color,background-color,border-color,box-shadow!important}";''')


def integrate_basket_reentry_0135(basket: str) -> str:
    """Keep pending-dialog reentry and let the canvas own launcher visibility."""
    # The in-flight operation already painted the dialog. Let its own
    # response finish that view without starting a second request.
    basket = replace_once(basket,
        "      if (!context.ready || dialog.open || imagePicker || pending || destroyed) return false;",
        """      if (!context.ready || dialog.open || imagePicker || destroyed) return false;
      if (pending) {
        if (prepare) return false;
        entry.hidden = true;
        dialog.showModal();
        return true;
      }""")
    # A closed dialog can still own focus while its close event runs.
    # Leave an already restored Only picker trigger alone.
    return replace_once(basket,
        "      if (!destroyed && !entry.hidden) launcher.focus();",
        """      if (!destroyed && !entry.hidden &&
          (context.empty || doc.activeElement === doc.body || dialog.contains(doc.activeElement))) {
        launcher.focus({preventScroll:true});
      }""")


def integrate_file_dialog_history_0135(source: str, *, editor_1360=False) -> str:
    # run_workspace() removes its hmb-qa-<8 chars> directory on exit. The
    # stock browser remembers navigation before ListDirectory even responds.
    # Filter the history only, leaving explicit navigation and errors intact.
    def names(fragment):
        if editor_1360:
            return editor_patch_fragment(fragment, {"tin":"uSn", "nin":"dSn", "Ot":"Y4", "jh":"e3", "kn":"Z4"})
        return fragment
    return replace_once(source, names(
        "function tin(){return Ot.getJson(jh.fileSystemModalLastDirectory,kn,null)}"
        "function nin(e){Ot.setJson(jh.fileSystemModalLastDirectory,e)}"), names(r"""
function hmbTemporaryQaDirectory(path) {
    return typeof path === "string" && /(?:^|[\\/])(?:temp|tmp)[\\/]+hmb-qa-[a-z0-9_]{8}(?:[\\/]|$)/i.test(path);
}
function tin() {
    const path = Ot.getJson(jh.fileSystemModalLastDirectory,kn,null);
    return hmbTemporaryQaDirectory(path) ? null : path;
}
function nin(path) {
    if (!hmbTemporaryQaDirectory(path)) Ot.setJson(jh.fileSystemModalLastDirectory,path);
}
"""))


def integrate_mart_boot_0136(source: str) -> str:
    """Use the same artwork while Desktop identifies the first workflow."""
    # No dialog, focus transfer, startup callbacks or new session requests
    # before the existing empty-workspace decision authorizes the launcher.
    source = replace_once(source, '  function mountStartup({ host, onDismiss, onEnter }) {',
        '''  let bootCard;
  function mountStartup({ host, onDismiss, onEnter, preview }) {''')
    source = replace_once(source,
        '''    const dialog = doc.createElement("dialog");
    dialog.className = "hmb-mart-startup-dialog";
    dialog.dataset.hmbRodongStartup = "";''',
        '''    const dialog = doc.createElement(preview ? "div" : "dialog");
    dialog.className = "hmb-mart-startup-dialog";
    if (!preview) dialog.dataset.hmbRodongStartup = "";''')
    source = replace_once(source, '''    previousLauncherCard = nextArtwork(previousLauncherCard);
    launcher.update(previousLauncherCard);''', '''    bootCard ??= nextArtwork(previousLauncherCard);
    launcher.update(bootCard);
    if (preview) {
      disposed = true;
      root.dataset.hmbStartupPreview = "";
      root.style.cssText = "position:fixed;inset:0;transform:none;display:grid;place-items:center;" +
        "pointer-events:auto;z-index:45;background:#10151f radial-gradient(ellipse at 50% 52%,#242d43,transparent 72%)";
      dialog.style.position = "relative";
      const choices = doc.createElement("div");
      choices.className = "hmb-mart-startup-choices";
      choices.inert = true;
      close.disabled = launcher.button.disabled = true;
      close.style.opacity = launcher.button.style.opacity = "1";
      choices.style.setProperty("--hmb-mart-radius", launcher.button.style.getPropertyValue("--hmb-mart-radius"));
      entry.append(launcher.button);
      choices.append(entry, close);
      status.hidden = false;
      status.textContent = preview;
      dialog.append(choices, status);
      root.append(style, dialog);
      host.append(root);
      return () => root.remove();
    }
    previousLauncherCard = bootCard;
    bootCard = undefined;''')
    source = replace_once(source, 'function hmbMartStartup({onDismiss, onEnter}) {',
        '''function hmbBootCard136({preview}) {
  const ref = hmbReact136.useRef(null);
  hmbReact136.useLayoutEffect(() => window.__hmbMountRodongMartStartup({host:ref.current, preview}), [preview]);
  return hmbJsx136.jsx("div", {ref});
}
function hmbMartStartup({onDismiss, onEnter}) {''')
    source = replace_once(source,
        'function d1r(){let e=(0,S.c)(18),{isReady:t,isLoading:n,error:r,config:i}=FK();if(n){',
        'function d1r(){let e=(0,S.c)(18),{isReady:t,isLoading:n,error:r,config:i}=FK();'
        'if(n&&!r&&!location.hash)return Y.jsx(hmbBootCard136,{preview:"Desktop 연결 중…"});if(n){')
    source = replace_once(source,
        '  return {visible:visible || opening, entering, awaitingWorkflow:',
        '''  const initial = hmbReact136.useRef(true);
  hmbReact136.useLayoutEffect(() => {
    if (workflow || visible || opening) initial.current = false;
  }, [workflow, visible, opening]);
  return {preview:initial.current && phase.current === "fresh", visible:visible || opening, entering, awaitingWorkflow:''')
    # Retain the host's own error, login, deep-link and workflow routes.
    # Keep keyboard navigation out of the covered blank canvas.
    source = replace_once(source, 'return(0,Y.jsx)(Omn,{initialWorkflowName:n||``,children:(0,Y.jsx)(AWe,',
        'const hmbBoot=hmbMart.preview&&!hmbShowMart&&!n&&!r&&!a&&!o&&!h&&!y&&!C&&(l===`pending`||l===`connected`);'
        'return(0,Y.jsx)(Omn,{initialWorkflowName:n||``,children:(0,Y.jsx)(AWe,')
    source = replace_once(source, 'children:[hmbShowMart?Y.jsx(hmbMartStartup,',
        'children:[hmbBoot?Y.jsx(hmbBootCard136,{preview:l===`pending`||!p?"엔진 연결 중…":"열린 작업 확인 중…"}):'
        'hmbShowMart?Y.jsx(hmbMartStartup,')
    source = replace_once(source,
        'className:`flex w-full h-screen overflow-hidden`,children:[z?(0,Y.jsx)(qhr,',
        'className:`flex w-full h-screen overflow-hidden`,inert:hmbBoot||void 0,children:[z?(0,Y.jsx)(qhr,')
    return replace_once(source, 'g&&!hmbShowMart&&!(hmbEmpty&&hmbMart.visible)?',
                        'g&&!hmbBoot&&!hmbShowMart&&!(hmbEmpty&&hmbMart.visible)?')


def integrate_motion_0136(source: str, components: str, basket: str) -> tuple[str, str, str]:
    """Subscribe each part of the 0.136 editor only to the geometry it paints."""
    # ann is the stock zoom selector. Neither image quality nor the zoom readout
    # depends on x/y. A hidden toolbar also has no screen position to maintain.
    for old, new in (
        ("{zoom:O}=Qne(),k=(0,x.useRef)(null)", "O=Ld(ann),k=(0,x.useRef)(null)"),
        ("{zoom:t}=Qne(),{zoomTo:n,zoomIn:r,zoomOut:i}=bf()", "t=Ld(ann),{zoomTo:n,zoomIn:r,zoomOut:i}=bf()"),
        ("{getNode:y}=bf(),b=Ld(e=>e.transform),S=(0,x.useMemo)",
         "{getNode:y}=bf(),b=Ld(ann),S=(0,x.useMemo)"),
        ("r=b[2],i=t/r,a=n/r", "r=b,i=t/r,a=n/r"),
        ("let _=Zf(g),v=zd(Jre),{x:y,y:b,zoom:x}=Qne();"
         "if(!(typeof i==`boolean`?i:_.length===1&&_[0].selected&&v===1)||!_.length)return null;",
         "let _=Zf(g),v=zd(Jre),shown=_.length&&(typeof i===`boolean`?i:_.length===1&&_[0].selected&&v===1),"
         "view=Ld(e=>shown?e.transform:null);if(!view)return null;let [y,b,x]=view;"),
        # Keep XYFlow's node transform, edges, group bounds and final move event.
        # Absolute coordinates are unused below the memoized dynamic node shell.
        ("(0,Y.jsx)(kon,{...e,onNodeRename:ot",
         "(0,Y.jsx)(kon,{...e,...(hmb130Library(e.data)?{positionAbsoluteX:void 0,positionAbsoluteY:void 0}:null),"
         "onNodeRename:ot"),
    ):
        source = replace_once(source, old, new)
    # The stock footer also renders two invisible labels, a value subscription
    # and a full parameter editor per hidden property. For HMB's generator
    # retain the locator and original index, and keep every possible socket,
    # controller, connection, widget and measurement on the native path.
    source = replace_once(source, "t[217]!==gt?(_t=(0,Y.jsx)(Dtn,{collapsed:Se,",
        "t[217]!==gt||t[218]?.props.hmbFooter!==(n.node_type==='HMBSeedanceGeneration'&&!!hmb130Library(n))?"
        "(_t=(0,Y.jsx)(Dtn,{hmbFooter:n.node_type==='HMBSeedanceGeneration'&&!!hmb130Library(n),collapsed:Se,")
    source = replace_once(source, "function Dtn(e){let t=(0,S.c)(43)", "function Dtn(e){let t=(0,S.c)(44)")
    source = replace_once(source, "t[38]!==f?(V=F&&", "t[38]!==f||t[43]!==e.hmbFooter?(V=F&&")
    source = replace_once(source, "t[38]=f,t[39]=V):V=t[39]", "t[38]=f,t[43]=e.hmbFooter,t[39]=V):V=t[39]")
    source = replace_once(source, "(btn,{collapsedCount:p,", "(btn,{hmbFooter:e.hmbFooter,collapsedCount:p,")
    source = replace_once(source, "var btn=({nodeName:e,isLocked:t=!1,", "var btn=({hmbFooter,nodeName:e,isLocked:t=!1,")
    # A visible zU can be found by the host's parameter search even inside
    # the opacity-zero footer. Omit its inner control only if the parameter
    # itself is also hidden. Keep the native row, port geometry, subscriptions
    # and all connected, custom, list, badge, drag and ghost behavior.
    source = replace_once(source, 'n.map((n,s)=>{let c=n?.parameter_name||n?.name||n?.id||``;return c?',
        'n.map((n,s)=>{let c=n?.parameter_name||n?.name||n?.id||``;'
        'const ui=n?.ui_options,plain=hmbFooter&&c&&ui?.hide===true&&!ui?.widget&&!ui?.date_picker&&!ui?.list_header'
        '&&!ui?.list_entry&&!ui?.badge&&!n.badge&&!ui?.ghost&&!ui?.grid_item&&!ui?.collapsed_ghost'
        '&&!a.includes(c)&&!o.includes(c);return c?')
    source = replace_once(source, '"data-handle-param":c,children:(0,Y.jsx)(zU,{',
        '"data-handle-param":c,children:plain&&n.modes?.length===1&&n.modes[0]==="property"'
        '?(0,Y.jsx)("div",{"data-param-node":e,"data-parameter-name":c})'
        ':(0,Y.jsx)(zU,{hmbFooterField:plain,')
    source = replace_once(source, "function zU({param:e,nodeName:t,",
        "function zU({hmbFooterField,param:e,nodeName:t,")
    source = replace_once(source, "children:[e.ui_options?.list_header?(0,Y.jsx)(",
        "children:hmbFooterField?null:[e.ui_options?.list_header?(0,Y.jsx)(")
    # No geometry is needed while both alignment guides are off.
    source = replace_once(source, "Ld(Md(BLe))",
        'Ld(Md(typeof n==="number"||typeof r==="number"?BLe:()=>({})))')
    # React Flow creates a hidden copy to size each parameter. Reject that
    # subtree before forcing layout. A visible header can still change owners.
    components = replace_once(components,
        "if (!identity || !actions || !container.getClientRects().length) return null;",
        """if (!identity || !actions) return null;
  const sizing = container.closest(".absolute.pointer-events-none");
  if (sizing?.style.visibility === "hidden" && node.contains(sizing)) return null;
  if (!container.getClientRects().length) return null;""")
    components = replace_once(components, "    let visibility = visibilityKey();",
        """    // Selection and dragging change only the node chrome. Preserve all
    // other class and style changes that may replace or hide a header.
    const headerClasses = () => [...node.classList].filter(c => c !== "selected" && c !== "dragging").join(" ");
    let nodeClasses = headerClasses();
    let visibility = visibilityKey();""")
    components = replace_once(components, '      if (change.target === node && change.attributeName === "style") {',
        """      if (change.target === node && change.attributeName === "class") {
        const next = headerClasses();
        if (next === nodeClasses) return false;
        nodeClasses = next;
        return true;
      }
      if (change.target === node && change.attributeName === "style") {""")
    # Zero specificity supplies a positioning context on otherwise static
    # heads. Existing relative, sticky and absolute declarations stay in force.
    basket = replace_once(basket, "[data-hmb-mart-header-position]{position:relative}",
                          ":where([data-hmb-mart-header-position]){position:relative}")
    basket = replace_once(basket, 'const positioned = doc.defaultView.getComputedStyle(header).position === "static";',
                          'const positioned = !header.hasAttribute("data-hmb-mart-header-position");')
    basket = replace_once(basket, ":has(> .hmb-mart-header-art){isolation:isolate}",
                          "[data-hmb-mart-header-position]{isolation:isolate}")
    return source, components, basket


def build_0133(source: str, components: str, basket: str, transport: str, *, editor_1350: bool = False, editor_1360: bool = False) -> str:
    """Port the HMB surfaces to the separately verified Desktop 0.32 editor."""
    components = integrate_hmb_resize_outline(components)
    if editor_1350:
        # Desktop 0.34 and 0.35 use the same HMB features. Keep older profiles byte-identical.
        source = integrate_file_dialog_history_0135(source, editor_1360=editor_1360)
        if editor_1360:
            # Only the hidden measuring copy of this output is involved.
            # Its geometry is still measured by the host, but it has no
            # on-screen image whose resolution needs a viewport-area probe.
            # Avoid forcing layout on every sibling's zoom effect during
            # tab restoration. The visible copy keeps the stock LOD logic.
            probe = ("if(!C.current)return;let e=C.current.getBoundingClientRect(),"
                     "t=Math.max(0,Math.min(e.right,window.innerWidth)-Math.max(e.left,0)),"
                     "n=Math.max(0,Math.min(e.bottom,window.innerHeight)-Math.max(e.top,0));"
                     "D(t*n/(window.innerWidth*window.innerHeight))")
            source = replace_once(source, probe,
                "if(C.current?.closest('.react-flow__node[data-hmb-size-floor=HMBSeedanceGeneration] "
                ".absolute.pointer-events-none [data-parameter-name=last_frame_url]'))return;" + probe)
        basket = integrate_basket_reentry_0135(basket)
        components = integrate_header_first_paint(components)
        if editor_1360:
            source, components, basket = integrate_motion_0136(source, components, basket)
        source, components = integrate_initial_canvas(source, components, editor_1360=editor_1360)
        components = replace_once(components, "HMBColorLUTLibrary:[1220,1160]", "HMBColorLUTLibrary:[1240,960]")
    # Reuse zoom rasters once several dashboards share the overview. A
    # single node or pair gains little. Count node siblings only, even
    # if the viewport also has edge, background or selection layers.
    # The React Flow node already has a transform, so its contents retain
    # their positioning and clipping. Release the hint for full-size text.
    image_layer = ",[data-hmb-size-floor=HMBImageAssetLibrary]" if editor_1350 else ""
    # At overview scale a generator bank otherwise re-rasterizes when the
    # first pan uncovers a strip of the canvas. Keep the existing 3-node
    # threshold, and release only our hint on the way back to detail scale.
    if editor_1360:
        image_layer = ",[data-hmb-size-floor]"
    components = replace_once(components,
        'style.textContent = rule + "{min-width:var(--hmb-floor-w)!important}" +',
        'style.textContent = ".react-flow__viewport:not([data-hmb-detail]) '
        ':is(:nth-last-child(n+3 of .react-flow__node),'
        ':nth-last-child(3 of .react-flow__node)~.react-flow__node).react-flow__node:is('
        '[data-hmb-size-floor=HMBVideoPickerLibrary],[data-hmb-size-floor=HMBPromptLibrary],'
        '[data-hmb-size-floor=HMBSoundLibrary]' + image_layer + '){will-change:transform}" +\n'
        '      rule + "{min-width:var(--hmb-floor-w)!important}" +')
    def patch(old: str, new: str) -> None:
        nonlocal source
        if editor_1360:
            symbols = {"nt":"yb", "oO":"WS", "q$":"oG", "Y":"x", "Z":"Y", "H2":"Dxn", "V2":"Exn",
                       "W7t":"r5n", "DKn":"bgr", "fHn":"Gdr", "X1t":"w0n"}
            if "workflowReady:n," in old:
                symbols.update({"Qt":"rn", "n":"r", "x":"C", "b":"S", "m":"h", "S":"w", "O":"A", "y":"b"})
            if "getByType" in old:
                symbols["C"] = "w"
            def translate(fragment):
                fragment = fragment.replace("activeTab:x", "activeTab:S")
                fragment = fragment.replace("(e.sessionId)", "(e.sessionId,e.responseTopic??null)")
                fragment = fragment.replace("(e.config.sessionId??null)", "(e.config.sessionId??null,null)")
                return editor_patch_fragment(fragment, symbols)
            old, new = translate(old), translate(new)
        elif editor_1350:
            symbols = {"nt": "De", "AKn": "dXn", "oO": "KO", "q$": "_0", "he": "_e",
                       "H2": "ben", "V2": "yen", "W7t": "Xen", "DKn": "cXn", "fHn": "VGn", "X1t": "n2t"}
            old, new = editor_patch_fragment(old, symbols), editor_patch_fragment(new, symbols)
        source = replace_once(source, old, new)

    if editor_1360:
        # Editor 0.136 inlines the engine context. Preserve the new reply topic
        # on the native session and intercept only calls to ListAllWorkflows.
        source = replace_once(source, "pS=e=>yb.request(`ListAllWorkflowsRequest`,e?{fields:e}:{}),",
            "hmb132ListWorkflows=e=>yb.request(`ListAllWorkflowsRequest`,e?{fields:e}:{}),")
        transport = transport.replace("function c(fields)", "function pS(fields)")
        transport = transport.replace("hmb132BindSession(sessionId)", "hmb132BindSession(sessionId, responseTopic)")
        transport = transport.replace("De.setSessionId(sessionId)", "yb.setSessionId(sessionId, responseTopic)")
        transport = editor_patch_fragment(transport, {"De":"yb","KO":"WS","We":"P4"})
    elif editor_1350:
        patch("An as c,", "An as hmb132ListWorkflows,")
    else:
        patch("lr as _n,lt as vn", "lr as hmb132ListWorkflows,lt as vn")
    patch("onSessionState:e=>nt.setSessionId(e.sessionId)", "onSessionState:e=>hmb132BindSession(e.sessionId)")
    patch("nt.setSessionId(e.config.sessionId??null),e.config",
          "hmb132BindSession(e.config.sessionId??null),e.config")
    root = ("function AKn(){Y.useLayoutEffect(()=>oO.subscribe((next,previous)=>{"
            "if(next.workflowId!==previous.workflowId)hmbNativeStudioFlowEpoch+=1;}),[]);")
    if editor_1360:
        root = editor_patch_fragment(root, {"AKn":"Cgr", "oO":"WS", "Y":"x"})
        components = re.sub(r"(?<![\w$])(Y|Z|KO|De|Gm)(?=\.)",
            lambda m: {"Y":"hmbReact136", "Z":"hmbJsx136", "KO":"WS", "De":"yb", "Gm":"hd"}[m.group()], components)
        components = components.replace("Uh(node)", "l3(node)")
        source = replace_once(source, "function Cgr(){", "\n".join((
            "const hmbReact136=x,hmbJsx136=Y;", continue_artwork(), basket, transport, components, root)))
    elif editor_1350:
        root = editor_patch_fragment(root, {"AKn": "dXn", "oO": "KO"})
        source = replace_once(source, "function dXn(){", "\n".join((continue_artwork(), basket, transport, components, root)))
    else:
        patch("function AKn(){", "\n".join((continue_artwork(), basket, transport, components, root)))

    # Keep ordinary React Flow changes on the original fast path. Rebuild
    # only a removal set that has passed the workflow-scoped deletion guard.
    patch("t[19]!==b?(C=e=>{let t=s.current;if(t)for(let n of e.getByType(`select`))",
          "t[19]!==b?(C=hmbSet=>{const hmbApply=e=>{let t=s.current;if(t)for(let n of e.getByType(`select`))")
    patch("measured:{width:300,height:48}}:e)))},t[2]=h,t[3]=m,t[4]=_",
          "measured:{width:300,height:48}}:e)))};if(!hmbSet.getByType(`remove`).length)return hmbApply(hmbSet);"
          "hmb130GuardRemovals(hmbSet.toArray(),r.current,changes=>hmbApply(new hmbSet.constructor(changes)))},t[2]=h,t[3]=m,t[4]=_")
    source = integrate_header_0133(source, replace_once, editor_1350=editor_1350, editor_1360=editor_1360)
    if editor_1350:
        # XYFlow computes aspect ratio from the actual size at drag start.
        # Apply the same geometry to the media outline and the final commit.
        source = replace_once(source, "hmbResize=hmb130BeginResize(e.sourceEvent.currentTarget,g,m,S,hmbBounds);",
            "hmbResize=hmb130BeginResize(e.sourceEvent.currentTarget,g,m,S,hmbBounds);"
            "if(hmbResize&&g.data?.node_type==='HMBColorLUTLibrary'&&m.width>0&&m.height>0)"
            "hmbResize.keepAspectRatio=true;")
        source = replace_once(source, "hmbResize?.bounds??o.boundaries,o.keepAspectRatio,T,b,x)",
            "hmbResize?.bounds??o.boundaries,hmbResize?.keepAspectRatio||o.keepAspectRatio,T,b,x)")

    # A connected editor may keep the old Workflows dialog open until the new
    # engine finishes restoring tabs. Let the stock empty-workspace decision
    # authorize the welcome each time, including after reconnecting.
    patch("{isOpen:g,close:_,open:v}=q$(),{isOpen:y,close:b,activeTab:x}",
          "{isOpen:g,close:_,open:v}=q$(),[hmbEmpty,hmbSetEmpty]=Y.useState(!1),"
          "hmbReady=hmbEmpty&&!n&&!a&&!o&&!s&&l===`connected`,"
          "hmbMart=hmbUseMartStartup(v,l,g&&hmbReady,n,_),"
          "hmbShowMart=hmbMart.visible&&(hmbMart.entering||hmbMart.awaitingWorkflow||hmbReady),"
          "{isOpen:y,close:b,activeTab:x}")
    patch("let{workflowToOpen:e,isOpeningWorkflow:t,isRestoringWorkflow:r}=oO.getState();n||e||t||r||l!==`connected`||h.startsWith",
          "let{workflowToOpen:e,isOpeningWorkflow:t,isRestoringWorkflow:r}=oO.getState();"
          "if(n||e||t||r||l!==`connected`){"
          "if(hmbEmpty&&g&&hmbMart.visible&&!hmbMart.entering&&!hmbMart.awaitingWorkflow)_();"
          "hmbSetEmpty(!1);return}h.startsWith")
    patch("||v()},[n,a,o,s,l,h,v])","||(hmbSetEmpty(!0),v())},[n,a,o,s,l,h,v])")
    patch("he=(0,Y.useCallback)(async()=>{try{let e=await H2(),n=q$.getState().lastPath",
          "he=(0,Y.useCallback)(async hmbBeforeOpen=>{try{let e=await H2(),n=q$.getState().lastPath")
    patch("await V2(t,e,i)}catch(e){console.error(`Failed to create workflow:`",
          "const created=await V2(t,e,i);if(typeof hmbBeforeOpen===`function`)hmbBeforeOpen(created.workflowName);"
          "return created.workflowName}catch(e){console.error(`Failed to create workflow:`")
    patch("(0,Z.jsxs)(W7t,{children:[r?(0,Z.jsx)(DKn,{}):null,",
          "(0,Z.jsxs)(W7t,{children:[hmbShowMart?"
          "Z.jsx(hmbMartStartup,{onDismiss:hmbMart.dismiss,onEnter:()=>hmbMart.enter(he)}):null,r?(0,Z.jsx)(DKn,{}):null,")
    patch("g?(0,Z.jsx)(fHn,{onClose:_}):null",
          "g&&!hmbShowMart&&!(hmbEmpty&&hmbMart.visible)?(0,Z.jsx)(fHn,{onClose:_,onRodong:hmbReady?hmbMart.reopen:void 0}):null")
    patch("function fHn({onClose:e}={})", "function fHn({onClose:e,onRodong:hmbOnRodong}={})")
    patch('(0,Z.jsx)(`div`,{className:`mb-4`,children:(0,Z.jsx)(`h2`,{className:`text-xl font-semibold text-foreground`,children:`Workflows`})})',
          'Z.jsxs(`div`,{className:`mb-4 flex items-center gap-3`,children:[Z.jsx(`h2`,{className:`text-xl font-semibold text-foreground`,tabIndex:-1,ref:hmbOnRodong?hmbFocusWorkflowTitle:void 0,children:`Workflows`}),'
          'hmbOnRodong?Z.jsx(`button`,{type:`button`,className:`rounded border px-3 py-1`,onClick:hmbOnRodong,children:`HMB 로동마트`}):null]})')
    patch("children:[(0,Z.jsx)(X1t,{isLoading:Qt||!n,workflowReady:n,",
          "children:[Z.jsx(hmbMartCanvas,{ready:n&&!Qt,empty:!x.length,"
          "hasBasket:x.some(node=>Boolean(node.data?.metadata?.hmb_shot_basket_v1)),flowName:b,workflowName:oO.getState().workflowName,"
          "onCreated:async(flow,isCurrent)=>{const graph=await m(flow);if(!isCurrent())return;"
          "S(current=>Array.from(new Map([...current,...graph.nodes].map(node=>[node.id,node])).values()));"
          "O(current=>Array.from(new Map([...current,...graph.connections].map(edge=>[edge.id,edge])).values()));"
          "await y();}}),(0,Z.jsx)(X1t,{isLoading:Qt||!n,workflowReady:n,")
    source = integrate_hmb_alignment_guides(source, editor_1350=editor_1350, editor_1360=editor_1360)
    if editor_1360:
        source = integrate_mart_boot_0136(source)
    return integrate_viewport_zoom_hint(source, editor_1350=editor_1350, editor_1360=editor_1360)


def verify_installed(editor: Path) -> Path:
    """Rebuild from the supported stock bundle and verify the active entry."""
    assets = editor / "assets"
    profile = editor_profile((editor / "index-editor.html").read_bytes())
    stock = (assets / profile.bundle).read_bytes()
    candidate = build(stock)
    digest = sha256(candidate).hexdigest()
    active = assets / f"index-hmb-rodong-{digest[:16]}.js"
    entry = (editor / "index-editor.html").read_bytes()
    if entry != entry_for_overlay(stock_entry_from_active(entry, active.name), active.name):
        raise ValueError("Editor is not serving the verified Rodong Mart entry")
    if not active.is_file() or sha256(active.read_bytes()).hexdigest() != digest:
        raise ValueError("Installed Rodong Mart asset differs from the verified build")
    return active


if __name__ == "__main__":
    import argparse
    from importlib.metadata import distribution

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--editor-dir", type=Path, help="Inspect a staged editor instead of the bundled install.")
    args = parser.parse_args()
    editor = args.editor_dir
    if editor is None:
        package = distribution("griptape-nodes-editor-dist")
        if package.version not in ("0.130.0", "0.130.2", "0.130.3", "0.132.0", "0.133.0", "0.135.0", "0.136.0"):
            parser.exit(1, f"Editor {package.version} needs a compatibility check before local rollout.\n")
        editor = package.locate_file("griptape_nodes_editor_dist/editor")
    try:
        print(f"Editor Rodong Mart verified: {verify_installed(editor)}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
