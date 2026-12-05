"""Shared HMB header transformation for the pinned Editor 0.130 bundle."""
from pathlib import Path


HEADER_SOURCE = Path(__file__).resolve().parents[1] / "resources/editor/hmb-header-0130.js"


def integrate_header(source, replace_once, *, artwork=False):
    art = "hmb130HeaderArtwork(e,hmbLibrary)" if artwork else "void 0"
    source = replace_once(source, "onDoubleClick:b,children:x,color:S})=>{let{settings:C}",
        "onDoubleClick:b,children:x,color:S,hmbLibrary})=>{const hmbHeaderNodeName=e,hmbHeaderHost=Y.useRef(null),"
        f"hmbArtworkRef={art},hmbHeaderSlots=hmbUse130IntegratedHeader(hmbHeaderHost,e,t,hmbLibrary,v,hmbArtworkRef);"
        "let{settings:C}")
    source = replace_once(source, 'let e=C.nodeHeaderItems||[`lock`,`run`,`startFlow`];return fIe.filter',
                          'let e=hmb130HeaderItems(t,hmbLibrary,C.nodeHeaderItems);return fIe.filter')
    source = replace_once(source, '},[C.nodeHeaderItems,W]),ge=', '},[C.nodeHeaderItems,W,t,hmbLibrary]),ge=')
    source = replace_once(source, 'onClick:e=>{e.preventDefault(),e.stopPropagation(),m()},style:U,type:`button`,children:(0,Z.jsx)(UT',
                          'onClick:hmbEvent=>{hmbEvent.preventDefault(),hmbEvent.stopPropagation(),hmbLibrary===`HMB_GP_Production`?hmb130RefreshConnections(hmbHeaderNodeName):m()},style:U,type:`button`,children:(0,Z.jsx)(UT')
    source = replace_once(source, '[_,G,te,u,c,l,d,f,p,m,h,H,U,ee,pe,ue,de,fe,me,ge])',
                          '[_,G,te,u,c,l,d,f,p,m,h,H,U,ee,pe,ue,de,fe,me,ge,hmbLibrary,hmbHeaderNodeName])')
    source = replace_once(source, "ye=mIe(t,!!ve.backgroundColor,N);return(0,Z.jsxs)(`div`,",
                          "ye=mIe(t,!!ve.backgroundColor,N);return hmb130IntegratedHeader(hmbHeaderSlots,(0,Z.jsxs)(`div`,")
    source = replace_once(source, "onDoubleClick:ce,style:tO(t)?ve:R,children:",
                          "onDoubleClick:ce,ref:hmbHeaderHost,style:tO(t)?ve:R,children:")
    source = replace_once(source, "children:[he.map(e=>_e(e)),te?",
                          "children:[hmb130ConnectionIcon(e,hmbLibrary),he.map(e=>_e(e)),te?")
    return replace_once(source, 'nodeName:e})]})})]})};function xIe', 'nodeName:e})]})})]}))};function xIe')


def integrate_header_0133(source, replace_once):
    """Mount the same HMB header actions in the reviewed Editor 0.133 node renderer."""
    source = replace_once(
        source, "onDoubleClick:x,children:S,color:C})=>{let w=Kt()",
        "onDoubleClick:x,children:S,color:C,hmbLibrary})=>{const hmbHeaderNodeName=e,hmbHeaderHost=Y.useRef(null),"
        "hmbArtworkRef=hmb130HeaderArtwork(e,hmbLibrary),hmbHeaderSlots=hmbUse130IntegratedHeader("
        "hmbHeaderHost,e,t,hmbLibrary,y,hmbArtworkRef);let w=Kt()",
    )
    source = replace_once(
        source, "let e=E.nodeHeaderItems||[`lock`,`run`,`startFlow`];return NBe.filter",
        "let e=hmb130HeaderItems(t,hmbLibrary,E.nodeHeaderItems);return NBe.filter",
    )
    source = replace_once(
        source, "},[E.nodeHeaderItems,te]),ve=", "},[E.nodeHeaderItems,te,t,hmbLibrary]),ve=",
    )
    source = replace_once(
        source, "onClick:e=>{e.preventDefault(),e.stopPropagation(),h()},style:W,type:`button`,children:(0,Z.jsx)(gT",
        "onClick:event=>{event.preventDefault(),event.stopPropagation(),hmbLibrary===`HMB_GP_Production`?"
        "hmb130RefreshConnections(hmbHeaderNodeName):h()},style:W,type:`button`,children:(0,Z.jsx)(gT",
    )
    source = replace_once(
        source, "[v,K,re,d,l,u,f,p,m,h,g,U,W,G,he,fe,pe,me,ge,ve])",
        "[v,K,re,d,l,u,f,p,m,h,g,U,W,G,he,fe,pe,me,ge,ve,hmbLibrary,hmbHeaderNodeName])",
    )
    source = replace_once(
        source, "xe=FBe(t,!!be.backgroundColor,I);return(0,Z.jsxs)(`div`,",
        "xe=FBe(t,!!be.backgroundColor,I);return hmb130IntegratedHeader(hmbHeaderSlots,(0,Z.jsxs)(`div`,",
    )
    source = replace_once(
        source, "onDoubleClick:ue,style:Wh(t)?be:V", "onDoubleClick:ue,ref:hmbHeaderHost,style:Wh(t)?be:V",
    )
    source = replace_once(
        source, "children:[_e.map(e=>ye(e)),E.showNodeDocsButton!==!1&&(0,Z.jsx)(tke,{"
        "className:`flex justify-center items-center p-0 w-8 h-8 rounded-md transition-colors "
        "borde-0 focus:outline-none focus:ring-0 active:bg-transparent nodrag select-none ${U}`,"
        "nodeName:e,nodeType:t,style:W}),re?",
        "children:[hmb130ConnectionIcon(e,hmbLibrary),_e.map(e=>ye(e)),re?",
    )
    source = replace_once(
        source, "nodeName:e})]})})]})};function HBe", "nodeName:e})]})})]}))};function HBe",
    )
    source = replace_once(
        source, "t[159]!==$e?(et=(0,Z.jsx)(Eh,{isVisible:Ze,minHeight:Qe,minWidth:$e,",
        "t[159]!==$e||Boolean(t[160]?.props.handleStyle)!==(hmb130Library(n)===`HMB_GP_Production`)?"
        "(et=(0,Z.jsx)(Eh,{isVisible:Ze,"
        "handleStyle:hmb130Library(n)===`HMB_GP_Production`?{opacity:0}:void 0,"
        "lineStyle:hmb130Library(n)===`HMB_GP_Production`?{opacity:0}:void 0,minHeight:Qe,minWidth:$e,",
    )
    return replace_once(
        source, "t[165]!==tt?(nt=(0,Z.jsxs)(VBe,{...ke,children:[tt,u]}),",
        "t[165]!==tt||t[166]?.props.hmbLibrary!==hmb130Library(n)?"
        "(nt=(0,Z.jsxs)(VBe,{...ke,hmbLibrary:hmb130Library(n),children:[tt,u]}),",
    )
