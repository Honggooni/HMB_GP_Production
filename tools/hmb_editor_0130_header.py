"""Shared HMB header transformation for the pinned Editor 0.130 bundle."""
from pathlib import Path
import re


HEADER_SOURCE = Path(__file__).resolve().parents[1] / "resources/editor/hmb-header-0130.js"


def integrate_header(source, replace_once, *, artwork=False):
    art = "hmb130HeaderArtwork(e,hmbLibrary)" if artwork else "void 0"
    source = replace_once(source, "onDoubleClick:b,children:x,color:S})=>{let{settings:C}",
        "onDoubleClick:b,children:x,color:S,hmbLibrary})=>{const hmbHeaderNodeName=e,hmbHeaderHost=Y.useRef(null),"
        f"hmbArtworkRef={art},hmbHeaderSlots=hmbUse130IntegratedHeader(hmbHeaderHost,e,t,hmbLibrary,v,hmbArtworkRef);"
        "let{settings:C}")
    source = replace_once(source, 'let e=C.nodeHeaderItems||[`lock`,`run`,`startFlow`];return fIe.filter',
                          'let e=hmb130HeaderItems(t,hmbHeaderSlots||t===`HMBImageLoader`?hmbLibrary:null,C.nodeHeaderItems);return fIe.filter')
    source = replace_once(source, '},[C.nodeHeaderItems,W]),ge=', '},[C.nodeHeaderItems,W,t,hmbLibrary,hmbHeaderSlots]),ge=')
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


def localize_libraries_ko(source, replace_once, *, editor_1350, editor_1360=False):
    """Keep the native manager intact and localize labels owned by the HMB row."""
    start = source.index(",hxn=({libraries:e" if editor_1360 else ",len=({libraries:e" if editor_1350 else ",f7t=({libraries:e")
    end = source.index(",gxn=({isOpen:e" if editor_1360 else ",uen=({isOpen:e" if editor_1350 else ",p7t=({isOpen:e", start)
    row = source[start:end]
    row_owner = "hmbOwnsLibrary(e.name)"
    name_owner = "hmbOwnsLibrary(e)"

    def labels(component, owner, entries):
        for english, korean in entries.items():
            if editor_1360:
                english = english.replace("${y(e.", "${v(e.")
                korean = korean.replace("${y(e.", "${v(e.")
            original = f"`{english}`"
            if original not in component:
                raise ValueError(f"Missing pinned library manager label: {english}")
            component = component.replace(original, f"({owner}?`{korean}`:{original})")
        return component

    age = "Z8n" if editor_1360 else "G9t" if editor_1350 else "I2"
    row_age = age + "(e.targetCommitAgeHours,e.minimumReleaseAgeHours)"
    toast_age = age + "(t.target_commit_age_hours,t.minimum_release_age_hours)"
    row = labels(row, row_owner, {
        "Up to date": "최신 버전", "Update": "업데이트", "Update available": "업데이트 가능",
        "Checking...": "확인 중...", "Updating...": "업데이트 중...", "Reset": "초기화", "Resetting...": "초기화 중...",
        "Save": "저장", "Cancel": "취소", "Install Dependencies": "필수 패키지 설치", "Installing...": "설치 중...",
        "Check for Updates": "업데이트 확인", "Show details": "자세히 보기", "Collapse": "접기",
        "Git repository": "Git 저장소", "Local library": "로컬 라이브러리",
        "Branch/tag/commit": "브랜치/태그/커밋", "Switching...": "전환 중...", "Click to change branch/tag/commit": "브랜치, 태그 또는 커밋 변경",
        "(unknown)": "(알 수 없음)", "Update to ${e.latestVersion}": "${e.latestVersion} 버전으로 업데이트",
        "Update from ${e.currentVersion} to ${e.latestVersion}": "${e.currentVersion} → ${e.latestVersion} 업데이트",
        "Update from ${y(e.localCommit)} to ${y(e.remoteCommit)}": "${y(e.localCommit)} → ${y(e.remoteCommit)} 업데이트",
        "to ${e.latestVersion} ": "${e.latestVersion} ",
        "Update ${t}is held until the release is old enough (${" + row_age + "}). New releases must age before they can be applied.":
            "${t}업데이트는 배포 대기 기간이 지나면 적용할 수 있습니다. ${hmbLibraryDiagnosticKo(" + row_age + ")}",
        "Duplicate": "중복", "Not loaded: another copy of this library is already loaded from ": "다른 경로에서 이 라이브러리를 이미 불러왔습니다. ",
        "Pending refresh": "새로고침 대기",
        "Registered in configuration but not loaded yet. Refresh libraries to load it.": "설정에 등록되어 있습니다. 라이브러리를 새로고침하면 불러옵니다.",
        "Open": "열기", "Open ": "열기 · ", "Open: ${e.filePath}": "열기 · ${e.filePath}", " nodes": "개 노드",
        "Remote:": "원격 저장소", "Ref:": "브랜치/태그/커밋", "Local: ": "로컬 ", "Remote: ": "원격 ", "Commit: ": "커밋 ",
    })
    row = replace_once(row, "buttonText:" + row_age,
                       "buttonText:(" + row_owner + "?hmbLibraryDiagnosticKo(" + row_age + "):" + row_age + ")")
    row = replace_once(row, "e.map(e=>{let a=e.filePath||e.name",
                       "e.map(e=>{const hmbRow=" + row_owner + ";let a=e.filePath||e.name")
    row = replace_once(row, "className:c||d?`opacity-60`:void 0,children:",
                       '"data-hmb-library-row":hmbRow?"":void 0,className:c||d?`opacity-60`:void 0,children:')
    for attribute in ("label", "tagline", "tooltip"):
        row = row.replace("children:t." + attribute + "}", "children:hmbRow?hmbLibraryDiagnosticKo(t." + attribute + "):t." + attribute + "}")
    row = replace_once(row, "icon:g.icon,label:g.label,subject:e.name",
                       "icon:g.icon,hmbLibraryKo:hmbRow,label:hmbRow?hmbLibraryDiagnosticKo(g.label):g.label,subject:e.name")
    row = replace_once(row, "children:g.summary", "children:hmbRow?hmbLibraryDiagnosticKo(g.summary):g.summary")
    renderer = "$8n" if editor_1360 else "q9t" if editor_1350 else "X5t"
    row = replace_once(row, renderer + ",{text:e})", renderer + ",{text:hmbRow?hmbLibraryDiagnosticKo(e):e})")
    row = replace_once(row, "children:[`• `,e]},t)", "children:[`• `,hmbRow?hmbLibraryDiagnosticKo(e):e]},t)")
    source = source[:start] + row + source[end:]

    # Scope the native shared controls through explicit optional props. The raw copyText still belongs to the SDK.
    source = replace_once(source, "copyText:s,icon:i,onClose:m,role:`group`", "hmbLibraryKo:e.hmbLibraryKo,copyText:s,icon:i,onClose:m,role:`group`")
    source = replace_once(source, "subject:r,copyText:i,onClose:a,footer:o,children:s,className:c,...l",
                          "subject:r,copyText:i,onClose:a,footer:o,children:s,className:c,hmbLibraryKo,...l")
    source = replace_once(source, 'hmbLibraryKo,...l}){return(0,Z.jsxs)(`div`,{"aria-label":',
                          'hmbLibraryKo,...l}){return(0,Z.jsxs)(`div`,{"data-hmb-library-row":hmbLibraryKo?"":void 0,"aria-label":')
    source = replace_once(source, "label:n===`error`?`Copy full error`:`Copy details`",
                          "label:hmbLibraryKo?(n===`error`?`오류 원문 복사`:`상세 내용 복사`):(n===`error`?`Copy full error`:`Copy details`)")
    source = replace_once(source, "i,n===`error`?`Error copied`:`Details copied`",
                          "i,hmbLibraryKo?(n===`error`?`오류 원문을 복사했습니다.`:`상세 내용을 복사했습니다.`):(n===`error`?`Error copied`:`Details copied`)")
    source = replace_once(source, "label:`Close`,onClick:a", "label:hmbLibraryKo?`닫기`:`Close`,onClick:a")
    source = replace_once(source, "actionLabel:l=`Overwrite`,actionInProgressLabel:u=`Overwriting...`",
                          "actionLabel:l=`Overwrite`,actionInProgressLabel:u=`Overwriting...`,cancelLabel:hmbCancelLabel=`Cancel`")
    cancel = "let d=a||c,f=(0,Z.jsx)(J,{disabled:d,onClick:i,variant:`outline`,children:"
    source = replace_once(source, cancel + "`Cancel`", cancel + "hmbCancelLabel")
    start = source.index("function xxn({libraryName:e" if editor_1360 else "function hen({libraryName:e" if editor_1350 else "function _7t({libraryName:e")
    end = source.index("}var ", start) + 1
    reset = labels(source[start:end], name_owner, {
        "Reset Library": "라이브러리 초기화", "Reset": "초기화", "Resetting...": "초기화 중...",
        "Its files and settings are kept. Packages are downloaded again, so this can take a while.":
            "라이브러리 파일과 설정은 유지됩니다. 패키지를 다시 다운로드하므로 시간이 걸릴 수 있습니다.",
        "The engine has already loaded this library's packages, so the reset finishes the next time the engine restarts. You need to restart the engine afterwards.":
            "엔진에서 이 라이브러리의 패키지를 사용 중입니다. 작업을 저장하고 엔진을 다시 시작하면 초기화가 완료됩니다.",
        "Resetting ": "라이브러리 ", " deletes and rebuilds its Python environments (its ": "의 파이썬 환경 폴더 ",
        " and ": " 및 ", "folders).": "폴더를 삭제한 뒤 다시 만듭니다.",
    })
    reset = replace_once(reset, "handleCancel:n,handleOverwrite:t", "cancelLabel:hmbOwnsLibrary(e)?`취소`:void 0,handleCancel:n,handleOverwrite:t")
    source = source[:start] + reset + source[end:]
    start = source.index("var wxn=(e,t=``" if editor_1360 else "var ven=(e,t=``" if editor_1350 else "var b7t=(e,t=``", start)
    end = source.index("resetRequiresRestart:", start)
    error = "g9" if editor_1360 else "_O" if editor_1350 else "gD"
    notices = labels(source[start:end], name_owner, {
        "Update available for ${e}: ${t.latest_version}": "${e} 업데이트 가능 · ${t.latest_version}",
        "${e} is up to date": "${e}은(는) 최신 버전입니다.",
        "Updated ${e} from ${n.old_version} to ${n.new_version}": "${e} 업데이트 완료 · ${n.old_version} → ${n.new_version}",
        "Update for ${e} is held until the release is old enough. Check back later.": "${e}의 새 버전은 배포 대기 기간이 지나면 업데이트할 수 있습니다.",
        "Update for ${e} (${t.latest_version}) is held until the release is old enough (${" + toast_age + "}).":
            "${e} (${t.latest_version}) 업데이트는 배포 대기 기간이 지나면 적용할 수 있습니다. ${hmbLibraryDiagnosticKo(" + toast_age + ")}",
        "Switched ${e} to ref: ${t}": "${e}의 브랜치/태그/커밋을 ${t}(으)로 변경했습니다.",
        "Successfully installed dependencies for ${e}": "${e}의 필수 패키지를 설치했습니다.",
        "Failed to install dependencies for ${e}": "${e}의 필수 패키지를 설치하지 못했습니다.",
        "${e} will finish resetting when the engine next restarts. Restart the engine to finish.": "${e} 초기화를 마치려면 작업을 저장하고 엔진을 다시 시작하세요.",
        "Reset ${e}. Its Python environments were rebuilt.": "${e} 초기화가 완료되었습니다. 파이썬 환경을 다시 구성했습니다.",
        "Failed to reset ${e}: ${" + error + "(t)}": "${e} 초기화 실패 · ${" + error + "(t)}",
    })
    source = source[:start] + notices + source[end:]
    # The SDK emits this diagnosis with a list of package/version triplets followed by an optional documentation URL.
    diagnostic = r"""
function hmbOwnsLibrary(name){return name==="HMB_GP_Production";}
function hmbLibraryDiagnosticKo(text){
    switch(text){
        case "Problems": return "문제 있음";
        case "Failed to load": return "불러오기 실패";
        case "This library loaded, but the engine reported problems with it.": return "라이브러리를 불러왔지만 엔진에서 문제를 발견했습니다.";
        case "This library did not load.": return "라이브러리를 불러오지 못했습니다.";
        case "This library did not load. Reset rebuilds its Python environments if they are the cause.": return "라이브러리를 불러오지 못했습니다. 파이썬 환경 문제라면 초기화하여 환경을 다시 구성할 수 있습니다.";
        case "This library is deprecated and no longer maintained. You can remove it.": return "지원이 종료된 라이브러리입니다. 더 이상 유지보수되지 않으며 삭제할 수 있습니다.";
        case "Deprecated": return "지원 종료";
        case "No Longer Maintained": return "유지보수 종료";
        case "This is deprecated and no longer maintained. It may be removed in a future release.": return "지원이 종료되어 더 이상 유지보수되지 않습니다. 이후 버전에서 제거될 수 있습니다.";
        case "held until the release is old enough": return "배포 대기 기간 중";
        case "ready in under an hour": return "1시간 이내 업데이트 가능";
    }
    if(typeof text!=="string")return text;
    const ready=/^ready in ~(\d+) (hour|hours|day|days)$/.exec(text);
    if(ready)return "약 "+ready[1]+(ready[2].startsWith("hour")?"시간":"일")+" 후 업데이트 가능";
    if(/^Encountered \d+ deprecated nodes:/.test(text))return text
        .replace(/^Encountered (\d+) deprecated nodes:/,"지원이 종료된 노드 $1개")
        .replace(/^  Nodes that may be removed in future versions:$/gm,"  이후 버전에서 제거될 수 있는 노드")
        .replace(/^  Nodes to be removed in version (.+):$/gm,"  $1 버전에서 제거 예정인 노드");
    const lead="Installs components older than the ones Griptape Nodes runs on: ";
    const explanation=". This library still works, but Griptape Nodes uses those older versions in place of its own, so features unrelated to this library may break. If they are left over from an earlier install, resetting the library rebuilds its environment without them. If they come back after a reset, the library requires them.";
    if(!text.startsWith(lead))return text;
    const end=text.indexOf(explanation,lead.length);
    if(end<0)return text;
    const packages=text.slice(lead.length,end).split(", ").map(entry=>entry.replace(/^(\S+) (\S+) instead of (\S+)$/,"$1 $2 (엔진 $3)"));
    const more=text.slice(end+explanation.length).replace(/^(\s*)More: /,"$1자세히 보기 · ");
    return "엔진보다 낮은 버전의 패키지가 설치되어 있습니다. "+packages.join(", ")+"\n\n이 라이브러리는 작동하지만 Griptape Nodes도 이 버전을 사용하므로 다른 기능에 문제가 생길 수 있습니다. 이전 설치에서 남은 패키지라면 라이브러리를 초기화해 제거할 수 있습니다. 초기화 후에도 같은 경고가 나타나면 이 라이브러리에 해당 버전이 필요합니다."+more;
}
"""
    return source + "\n" + diagnostic


def localize_node_error_0135(source, replace_once, *, editor_1360=False):
    """Translate only the HMB-owned native error popover after SDK parsing."""
    # Separate React keys prevent reusing a compiled memo across owners. The
    # non-HMB branch must still receive the original SDK object.
    stock = "(0,Z.jsx)(rHe,{error:ae,nodeName:e})"
    source = replace_once(source, "ae&&" + stock,
                          "ae&&(hmbOwnsLibrary(hmbLibrary)?"
                          "(0,Z.jsx)(rHe,{error:hmbSafeNodeError(ae),nodeName:e,hmbKo:!0},`hmb-ko`):" + stock + ")")
    start = source.index("function Uet(e){" if editor_1360 else "function tHe(e){")
    end = source.index("function Ket(e){" if editor_1360 else "function iHe(e){", start)
    popup = source[start:end]
    for old, new in (
        ("`More info`", "e.hmbKo?`상세 정보`:`More info`"),
        ("label:`Response`", "label:e.hmbKo?`제공사 응답`:`Response`"),
        ("children:`The provider's response couldn't be included.`",
         "children:e.hmbKo?`제공사 응답을 표시할 수 없습니다.`:`The provider's response couldn't be included.`"),
        ("f=l?`Budget`:`Error`", "f=e.hmbKo?(l?`예산`:`오류`):l?`Budget`:`Error`"),
        ("let b=l?", "let b=e.hmbKo?r+(l?` 예산 초과`:` 오류`):l?"),
        ("(tHe,{parsed:d})", "(tHe,{parsed:d,hmbKo:e.hmbKo})"),
        ("let w=l?`Stopped by a budget`:void 0",
         "let w=e.hmbKo?(l?`예산 한도로 중단됨`:`오류`):l?`Stopped by a budget`:void 0"),
        ("children:d.message", "children:e.hmbKo?hmbNodeErrorKo(d.message,!!l):d.message"),
        ("copyText:n.text", "hmbLibraryKo:e.hmbKo,copyText:n.text"),
    ):
        popup = replace_once(popup, old, new)
    return source[:start] + popup + source[end:] + r"""
function hmbSafeNodeError(error) {
    // Restored failures can bypass the SDK parser. Normalize before the
    // popup reads text.trim(), fields and links, preserving raw strings.
    const details = error?.details;
    const text = hmb130ErrorText(error?.text ?? error);
    if (!details) return typeof error?.text === "string" ? error : {text};
    const message = hmb130ErrorText(details.message ?? details) || text;
    return {...error, text, details:qAe({...details, message})};
}
function hmbNodeErrorKo(message, budget) {
    message = hmb130ErrorText(message);
    if (/[가-힣]/.test(message)) return message;
    const ids = message.match(/\b(?:[A-Z][A-Z0-9]*_[A-Z0-9_]+|[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})\b|\b(?:HTTP(?: status)?[ :]+\d{3}|(?:[Tt]ask|[Jj]ob|[Rr]equest|[Ee]rror|[Tt]race)[ _-]?(?:ID|Id|id|code)[ :#=]+[\w.:-]+)/g);
    const hint = budget ? "설정된 예산 한도에 도달했습니다. 사용량과 남은 예산을 확인하세요."
      : /\b429\b|too many requests|rate limit/i.test(message) ? "요청 한도에 도달했습니다. 잠시 후 기존 작업 상태를 확인하세요."
      : /\b401\b|unauthorized|sign in|login required|authentication failed/i.test(message) ? "로그인이 필요합니다. 계정과 연결 상태를 확인하세요."
      : /\b403\b|permission denied|access denied|forbidden/i.test(message) ? "접근 권한이 없습니다. 계정과 파일 권한을 확인하세요."
      : /timed? ?out|did not respond|network error|failed to fetch|connection (?:refused|reset)|\b50[0234]\b/i.test(message) ? "서버 응답을 받지 못했습니다. 다시 요청하기 전에 기존 작업 상태를 확인하세요."
      : /no space left|disk full|not enough space/i.test(message) ? "저장 공간이 부족합니다. 출력 폴더의 남은 용량을 확인하세요."
      : /file not found|no such file|cannot find the file|missing (?:file|source)/i.test(message) ? "파일을 찾지 못했습니다. 원본 파일과 경로를 확인하세요."
      : /cancelled|canceled|interrupted/i.test(message) ? "작업이 중단되었습니다. 기존 작업 상태를 확인하세요."
      : /invalid|required|must be|missing|not connected|validation/i.test(message) ? "입력값 또는 연결을 확인하세요. 필수 항목이 빠졌거나 형식이 맞지 않을 수 있습니다."
      : "작업을 완료하지 못했습니다. 오류 원문 복사 버튼으로 자세한 내용을 확인하세요.";
    return ids ? hint + "\n\n" + [...new Set(ids)].map(id => "`"+id+"`").join(" · ") : hint;
}
"""


def integrate_media_resize(source, replace_once):
    """Defer only the native resize commit, keeping XYFlow's own geometry and callbacks."""
    source = replace_once(
        source, "onResizeEnd:f,shouldResize:p}){let m=",
        "onResizeEnd:f,shouldResize:p}){const hmbBounds=s;let hmbResize,m=",
    )
    source = replace_once(
        source, "}u?.(e,{...m})}).on(`drag`,e=>{let{transform:t,snapGrid:i,",
        "}hmbResize?.cancel?.();hmbResize=hmb130BeginResize(e.sourceEvent.currentTarget,g,m,S,hmbBounds);"
        "u?.(e,{...m})}).on(`drag`,e=>{let{transform:t,snapGrid:i,",
    )
    source = replace_once(
        source, "(h,o.controlDirection,c,o.boundaries,o.keepAspectRatio,T,b,x),",
        "(h,o.controlDirection,c,hmbResize?.bounds??o.boundaries,o.keepAspectRatio,T,b,x),",
    )
    # Keep m and child positions untouched while dragging. A return to the
    # starting point must supersede the previous pending move as well.
    source = replace_once(
        source, "if(!M&&!N&&!A&&!j)return;let P={prevValues:{...m},",
        "if(hmbResize?.preview)return hmbResize.preview(O,k,E,D,hmbCommit);"
        "return hmbCommit();function hmbCommit(){if(!M&&!N&&!A&&!j)return;let P={prevValues:{...m},",
    )
    return replace_once(
        source, "(d?.(e,I),r(w,l))}).on(`end`,e=>{f?.(e,{...m}),i?.({...m})});a.call(S)",
        "(d?.(e,I),r(w,l))}}).on(`end`,e=>{const pending=hmbResize;hmbResize=null;"
        "if(pending?.finish?.(e.sourceEvent)===false)return;f?.(e,{...m}),i?.({...m})});a.call(S)",
    )


def integrate_header_0133(source, replace_once, *, editor_1350=False, editor_1360=False):
    """Mount HMB header actions in the reviewed node renderers from Editor 0.133 onward."""
    source = integrate_media_resize(source, replace_once)
    if editor_1360:
        native_replace = replace_once

        def native_fragment(fragment):
            return (fragment.replace("let w=l?", "let E=l?").replace("let w=e.hmbKo?", "let E=e.hmbKo?")
                    .replace("(0,Z.", "(0,Y.").replace("jsx)(J,{disabled:d", "jsx)(Z,{disabled:d")
                    .replace("rHe,{error:", "Get,{error:").replace("(tHe,{parsed:", "(Uet,{parsed:"))

        def replace_once(text, old, new):
            return native_replace(text, native_fragment(old), native_fragment(new))
    source = localize_libraries_ko(source, replace_once, editor_1350=editor_1350, editor_1360=editor_1360)
    if editor_1350:
        replace_anchor = replace_once
        symbols = {"Kt": "pt", "NBe": "lHe", "gT": "BD", "FBe": "dHe", "Wh": "Gh",
                   "tke": "Wke", "HBe": "vHe", "Eh": "Dh", "VBe": "_He"}
        if editor_1360:
            symbols = {"Kt":"V4", "NBe":"Qet", "gT":"Q_", "FBe":"ett", "Wh":"d3",
                       "tke":"IBe", "HBe":"stt", "Eh":"Gre", "VBe":"ott", "Y":"x",
                       "x":"S", "S":"C", "C":"w", "E":"D", "te":"ee",
                       "U":"K", "W":"q", "G":"J", "I":"L", "V":"U", "K":"te",
                       "Ze":"Xe", "Qe":"Ze", "$e":"Qe", "et":"$e", "tt":"et", "nt":"tt",
                       "ke":"Oe", "Ce":"Se"}
        pattern = re.compile(r"(?<![\w$])(" + "|".join(map(re.escape, symbols)) + r")(?![\w$])")

        def translate(fragment):
            if editor_1360:
                return pattern.sub(lambda match: symbols[match.group()], fragment.replace("let w=Kt()", "let T=Kt()"))
            fragment = fragment.replace("[v,K,re,", "[v,ne,K,").replace("style:W}),re?", "style:W}),K?")
            fragment = fragment.replace("_e.map(e=>ye(e)),re?", "_e.map(e=>ye(e)),K?")
            return pattern.sub(lambda match: symbols[match.group()], fragment)

        def replace_once(source, old, new):
            return replace_anchor(source, translate(old), translate(new))

    # In 0.135 the body folds for either Collapse or Roll up (Ce). Use
    # that same signal for HMB's size floor without changing native actions
    # that need the narrower collapsed flag (y).
    folded_prop = "hmbHeaderFolded=y," if editor_1350 else ""
    folded_arg = "hmbHeaderFolded" if editor_1350 else "y"
    source = replace_once(
        source, "onDoubleClick:x,children:S,color:C})=>{let w=Kt()",
        f"onDoubleClick:x,children:S,color:C,{folded_prop}hmbLibrary}})=>{{const hmbHeaderNodeName=e,hmbHeaderHost=Y.useRef(null),"
        "hmbArtworkRef=hmb130HeaderArtwork(e,hmbLibrary),hmbHeaderSlots=hmbUse130IntegratedHeader("
        f"hmbHeaderHost,e,t,hmbLibrary,{folded_arg},hmbArtworkRef);let w=Kt()",
    )
    source = replace_once(
        source, "let e=E.nodeHeaderItems||[`lock`,`run`,`startFlow`];return NBe.filter",
        "let e=hmb130HeaderItems(t,hmbHeaderSlots||t===`HMBImageLoader`?hmbLibrary:null,E.nodeHeaderItems);return NBe.filter",
    )
    source = replace_once(
        source, "},[E.nodeHeaderItems,te]),ve=", "},[E.nodeHeaderItems,te,t,hmbLibrary,hmbHeaderSlots]),ve=",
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
    folded_change = "||t[166]?.props.hmbHeaderFolded!==Ce" if editor_1350 else ""
    folded_value = "hmbHeaderFolded:Ce," if editor_1350 else ""
    source = replace_once(
        source, "t[165]!==tt?(nt=(0,Z.jsxs)(VBe,{...ke,children:[tt,u]}),",
        f"t[165]!==tt||t[166]?.props.hmbLibrary!==hmb130Library(n){folded_change}?"
        f"(nt=(0,Z.jsxs)(VBe,{{...ke,{folded_value}hmbLibrary:hmb130Library(n),children:[tt,u]}}),",
    )
    if editor_1350:
        source = localize_node_error_0135(source, replace_anchor, editor_1360=editor_1360)
    if editor_1360:
        source = replace_anchor(source, "details:qAe({...details, message})", "details:CWe({...details, message})")
    return source
