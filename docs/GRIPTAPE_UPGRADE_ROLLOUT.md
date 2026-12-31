# Griptape Desktop 업데이트 검증

Desktop 호환성은 실제 SDK·Engine·Editor 및 Standard Library 조합으로 기록한다. Local 설치 버전은 승인 매니페스트와 설치 영수증으로 확인한다. 팀원은 Git Update로 갱신한다.

### 새 기능을 HMB에 반영하는 절차

1. 공식 Windows Stable 업데이트 목록과 Standard의 정식 릴리스 목록을 내려받아 검토할 때만 `python tools/hmb_review_upstream.py --desktop-feed <Windows Stable JSON> --standard-releases <GitHub Releases JSON>`을 실행한다. 이 도구는 두 파일에서 새 버전·공식 설명과 같은 번호의 Windows 패키지 변경 여부를 출력한다. 실행 중인 라이브러리는 이 목록을 조회하지 않는다. [Windows Stable](https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json) · [Standard 릴리스 API](https://api.github.com/repos/griptape-ai/griptape-nodes-library-standard/releases?per_page=100)
2. 후보마다 사용할 기능, 영향받는 HMB 노드·저장본과 검증 방법을 기록한다. 예를 들어 새 Seedance 해상도는 Draft 다음 선택, 중복 접수, 기존 샷 복원을 함께 검사한다. 브로커의 모델 식별자, 권한, 접수 또는 영수증 계약이 달라져야 하면 서버 작업으로 분리해 먼저 보고한다.
3. 채택한 기능만 HMB 소스에 반영해 HMB 버전으로 배포한다. 실제 SDK에서 등록·실행·저장·재열기를, 실제 편집기 코드에서 12개 노드의 위젯·헤더와 로동마트 진입을 확인한다. 필수 검사가 건너뛰어지거나 새 번들·엔진의 식별값이 바뀌면 해당 조합은 추가 검토 대상으로 남긴다. [공식 버전 이력 및 HMB 영향](HMB_GRIPTAPE_RELEASE_HISTORY_KO.md)

### Team 전용 바로가기

팀원은 기존 Git Update로 승인된 커밋을 받은 뒤, 관리자가 다음 명령으로 해당 PC의 전용 바로가기를 등록할 수 있다. PowerShell에서 각 변수에는 이 커밋의 승인 자료와 Windows Stable 원본 패키지 경로를 지정한다. `$approvalSha256`에는 별도로 전달받은 승인 파일의 SHA-256을 지정한다.

```powershell
python -B tools/hmb_team_managed_update.py --approval $approval --approval-sha256 $approvalSha256 --team-manifest $teamManifest --library $teamLibrary --standard $standard --protect-packages $previousPackage $candidatePackage
```

이 명령은 Team 커밋, GitHub 검사, Standard 라이브러리, 두 Desktop의 패키지와 편집기를 승인 자료에 대조한다. 기존 Desktop과 Local 설치본을 유지하며 시작 메뉴에 **HMB Griptape Team**을 만든다. 같은 링크는 `%LOCALAPPDATA%\HMB_GP_Production\Start-HMB-Team.lnk`에도 있다. 팀원 PC마다 이 등록 과정이 필요하다. 일반 Griptape 아이콘으로 시작하면 해당 PC의 기본 Desktop이 열린다.

Windows 로그인 시 Team을 오른쪽 알림 영역에 미리 준비하려면 위 등록 명령에 `--login-start`를 추가한다. Local과 동일하게 동작하며 Griptape 자체 업데이트는 Team에서 계속 제한된다. 한 Windows 계정에는 한쪽만 등록한다. 다른 쪽으로 바꾸려면 시작프로그램 폴더에서 기존 HMB 로그인 바로가기를 먼저 제거한다. 등록을 갱신하면 기존 선택이 유지된다. 미리 준비하는 기능을 끄려면 시작프로그램 폴더의 `HMB Griptape Team.lnk`를 제거한다.

전용 실행기는 시작할 때 검증된 Team 파일을 다시 대조한다. 다음 실행에서 승인된 후보로 전환하고 실패하면 직전 검증본으로 복귀한다. 현재 사용 중인 창은 유지한다. 이후 Git Update로 런타임 파일이 달라지면 새 승인 자료로 등록을 갱신한다. 등록이 완료된 뒤 전용 실행기 자체는 시작할 때마다 GitHub를 조회하지 않는다.

### Local 독립 실행본

새 Desktop에서 HMB 노드와 위젯을 먼저 검증할 때는 검증된 Local 패키지를 풀고 Desktop을 종료한 뒤 `./Install_HMB_GP_Production.ps1 -EditorIntegration LibraryOnly`로 설치할 수 있다. 설치기는 SDK와 패키지 파일을 확인하고 현재 편집기 파일을 보존한다. 이후 같은 설치기로 라이브러리만 갱신해도 이 선택을 유지한다. 로동마트 시작 화면과 통합 헤더까지 적용하려면 해당 Desktop용 확장 검증 후 `-EditorIntegration Managed`로 설치한다.

Windows에서 **HMB Griptape Local** 또는 `%LOCALAPPDATA%\HMB_GP_Production\Start-HMB.lnk`로 실행한다. 바로가기는 검증된 호스트의 `pythonw.exe`로 실행기를 직접 호출한다. `Start-HMB.cmd`는 명령줄 검사와 구버전 도구 호환용으로 유지한다. Desktop 0.35.0에서는 오른쪽 알림 영역에서 엔진을 준비한다. 편집기에 연결된 뒤 열린 작업을 확인할 때 로동마트가 먼저 보인다. 세이브를 확인하는 동안에는 배너를 눌러 새 작업을 시작할 수 없다. 빈 작업으로 확인되면 같은 배너에서 바로 시작할 수 있다. 기존 작업을 복원하거나 직접 열면 해당 작업으로 이어진다. 로그인 요청이나 실제 엔진 종료, 연결 시간 초과가 발생하면 상태 창을 표시한다.

1. 승인된 Local 라이브러리를 설치한 뒤, Desktop을 종료한 상태에서 `tools/set_hmb_local_launcher.py --gold <검증된 호스트> --library <설치한 라이브러리> --archive <승인 ZIP> --archive-sha256 <승인 SHA256> --private-editor --all-versions --local-updates --start-menu`로 등록한다. Windows 시작 메뉴에서 사용자 소유의 다른 바로가기가 발견되면 기존 파일을 유지한다.
2. 전용 실행기는 공식 설치와 패키지 폴더를 분리한 `isolated` 아래에 Desktop과 엔진을 보관한다. 승인된 HMB 편집기, 실행기, 설치 영수증과 라이브러리 파일을 확인한다. 일반 Griptape 업데이트가 진행돼도 전용 실행기의 호스트는 그대로 유지된다. Local 실행기는 사용자 메뉴에서 공식 Desktop 업데이트를 확인하고 받을 수 있다. 업데이트 차단은 Team 전용 프로세스에만 적용한다. 두 실행기는 서로 다른 폴더를 쓴다. Local에서 받은 새 버전과 대기 패키지는 검증용으로 보존한다. 새 버전을 검증하는 동안 HMB 바로가기는 승인된 환경을 사용하고, 아래 절차로 검증한 새 조합만 다음 실행에 전환한다. Team에는 관리자 승인 후 별도로 반영한다.
   - 두 환경 모두 시작 메뉴 바로가기로 다시 열면 같은 환경의 기존 편집기 창을 복원한다. 새 실행 시에는 모든 파일의 무결성을 검사한다.
   - 엔진 준비와 편집기 연결을 따로 확인한다. HMB 등록 확인 후 편집기 연결이 지연되면 해당 창의 `Try again`을 한 번만 시도한다. `Engine failed to start` 문구는 현재 실행의 엔진 준비 기록과 해당 Desktop이 시작한 동일 경로의 엔진 프로세스 한 개가 모두 확인될 때만 재시도한다. 실제 엔진 종료나 인증·업데이트 요청에는 개입하지 않는다. 직접 확인하려면 트레이 아이콘을 우클릭해 **시작 상태 보기**를 선택한다.
   - 업데이트 후에는 작업을 저장하고 트레이에서 **종료…**를 선택해 Desktop 종료를 확인한다. Desktop과 엔진이 모두 종료된 뒤 새 실행기로 연다. 재시작 전용 `--restart-after-quit` 경로는 창 복귀를 생략하고 종료가 확인되어야 시작한다. 설치 중에는 로그인 자동 실행을 건너뛴다.
   - Local에서 Windows 로그인 직후 미리 준비하려면 등록 명령에 `--login-start`를 추가한다. 이 옵션은 현재 사용자 시작프로그램에 알림 영역 실행 바로가기를 만든다. 오른쪽 알림 영역의 Griptape 아이콘을 클릭하면 준비가 끝난 창을 연다. 준비 중 클릭은 열기 요청 한 건으로 유지한다. 직접 실행하면 연결 확인 후 편집기가 열린다. 마우스 오른쪽 메뉴에서 시작 상태를 보거나 종료할 수 있다. Windows가 알림 영역을 제공하지 못하면 일반 창을 표시한다. 기존 Griptape 로그인 세션을 사용하며 별도 인증 정보를 저장하지 않는다. 해제하려면 시작프로그램 폴더의 `HMB Griptape Local.lnk`만 제거한다. Quit 후에는 다음 로그인까지 자동으로 다시 시작하지 않는다.
3. 신규 호스트를 검증할 때는 분리한 사용자 프로필과 임시 작업 폴더에서 테스트 세이브만 사용한다. 로동마트·위젯·12개 노드·복원·삭제 보호를 확인한다. 등록 명령에 `--next-gold <새 호스트> --next-package <공식 nupkg> --next-preflight <upgrade-check.json> --next-desktop-evidence <실동작 증빙> --standard <검사한 Standard 라이브러리>`를 함께 전달한다. 동일한 Local 매니페스트, 런타임, 편집기, SDK와 공식 패키지에 대해 전체 필수 검사 및 Desktop 실동작 검사를 통과한 후보만 등록한다.
4. 다음 HMB 실행에서 승인된 새 조합을 선택한다. 후보 검증이나 등록에 실패하면 기존 환경으로 돌아간다. 새 창이 이미 떠 있으면 사용자가 종료한 다음 실행에서 기존 환경을 연다. 실패한 후보는 같은 증빙으로 반복 실행하지 않는다. 원래 Desktop, 대기 업데이트, 세이브를 복구 대상으로 덮어쓰지 않는다. 검증 대상은 Desktop 0.34.0과 0.35.0이다.

대기 다운로드를 다시 받으려면 작업을 저장하고 Desktop을 Quit한 뒤 Local 실행기 폴더의 `Reset-Desktop-Download.cmd`를 실행한다. 이 명령은 현재 버전보다 새 Stable 업데이트 다운로드를 보관 폴더로 옮긴다. 이후 Desktop의 공식 업데이트에서 다시 다운로드할 수 있다.

승인된 Desktop을 HMB 바로가기로 실행할 때 사용자 설정에서 HMB 등록이 빠졌으면 복구 확인창을 표시한다. 확인하면 검증된 로컬 매니페스트의 등록 항목을 복원하고, 취소하면 다음 실행 때 다시 묻는다. 시작 후 엔진에서 등록 목록, 매니페스트 경로, 노드 목록을 대조한다. 파일이 누락됐거나 등록 후 엔진 로딩에 실패하면 확인창에 해당 상태를 표시한다. 오류 대체 노드로 열린 워크플로는 저장을 피하고 HMB가 정상 로드된 뒤 기존 파일을 다시 연다.

전용 런처를 `all` 모드로 전환할 때는 `tools/set_hmb_local_launcher.py --all-versions`에 현재 설치에 사용한 승인 ZIP, SHA-256, 라이브러리 위치와 검증된 호스트 폴더를 전달한다. 이후 공식 설치기는 설치를 검증한 뒤 해당 릴리스 원본 매니페스트를 별도 폴더에 등록한다. 동일한 바로가기로 실행하면 런처가 현재 설치 영수증과 등록된 매니페스트 및 실제 파일을 대조한다. 이전 설치기로 설치한 릴리스도 승인 ZIP으로 처음 한 번 등록하면 된다. 매니페스트가 없거나 Git 동기화로 승인본과 달라졌으면 런처에서 중단 사유를 표시한다.

### 별도 PC에서 새 공식 Desktop을 검토할 때

1. 검증 PC 또는 별도 스테이지에 새 Desktop을 준비한다. 지원 조합과 원본 Editor 파일을 `tools/hmb_griptape_update_preflight.py --candidate <별도 Desktop> --standard <Standard 폴더> --output <새 검사 폴더>`로 검사한다. 현재 지원 조합과 새 후보의 결과를 함께 보관한다.
2. 확인할 Desktop에 포함된 Python으로 `tools/check_griptape_upgrade.py --report-dir <새 검사 폴더>`를 실행한다. `--desktop-root`를 쓰면 검사 대상과 실제 Python 경로가 일치해야 한다. 전용 바로가기도 검사하려면 `--launcher-home "$env:LOCALAPPDATA/HMB_GP_Production"`을 추가한다. 보고서에 Desktop·SDK·Engine·Editor·Standard 버전, 바이너리·라이브러리 해시, 설치된 HMB 버전과 `all` 바로가기 검증을 기록한다.
3. 검증 PC의 실제 Desktop에서 동일한 바로가기로 실행하고 별도 시험 워크플로를 사용한다. 노드 11종 등록과 각 위젯 입력, 저장·닫기·다시 열기, 연결 복원과 연결된 노드의 삭제 보호를 확인한다. 검증 PC에서 복원본을 적용한 뒤 같은 바로가기가 다시 실행되는지 확인한다. 이 검사는 생성 호출 없이 진행한다.
4. 화면 검사 영수증에 검사 보고서의 `desktop_evidence_scope`를 그대로 `scope`에 넣고, `schema`를 `hmb-griptape-desktop-smoke/v1`로 기록한다. `registered_node_types`에는 등록 노드 클래스, `tested_widgets`에는 직접 조작한 위젯 이름, `installation`에는 `all` 런처의 `mode`, `manifest_sha256`, `runtime_source_sha256`을 넣는다. `checks`에 실행·저장/복원·삭제 보호·복원 후 바로가기의 실제 결과를 기록하며 키는 `DESKTOP_SMOKE_CHECKS`와 같다. `paid_calls`는 0이다.
5. 스테이지 검사에 `--desktop-evidence <영수증 JSON>`을 추가해 `release_ready: true`를 확인한 뒤 Team 승격을 검토한다. `AUTOMATED_CHECKS_PASSED`와 `INSTALLED_CHECKS_PASSED`는 각각 격리 자동 검사와 설치 환경 검사까지 확인한 상태다. 실제 화면 검사를 완료하면 `desktop_interaction_checked`가 true로 기록된다. 적용 전 Desktop 설치본과 HMB 태그를 함께 보관한다.

릴리스 보고서에는 등록된 HMB 노드 수와 실제로 실행한 연결 경로를 각각 기록한다. 연결 오류를 수정하면 재현한 입력, 기존 샷 선택, 반복 실행, 다음 노드가 받은 결과를 해당 경로의 필수 회귀 검사에 포함한다. 예를 들어 ImageAsset 검사는 합성 JPEG를 Standard LoadImage로 열고 기존 프로젝트 이미지와 함께 HMBPrompt에 전달된 순서를 확인한다. 사용한 SDK와 Standard 버전, 실제 Desktop 화면에서 확인한 범위, 미실행 항목을 함께 남긴다.

### Team 태그 게시 전 검사

### Team PC 설정과 업데이트

검증 대상은 Desktop 0.34.0과 0.35.0이다. 두 버전에서 HMB와 Desktop의 갱신 순서는 자유롭다. Git Update는 Desktop 설치를 제안하거나 실행하지 않는다. 기존에 관리자 정책이 적용된 PC는 해당 설정을 유지한다. Desktop 0.33 이하는 지원하지 않는다.

작업을 저장하고 렌더가 끝난 뒤 Desktop을 완전히 종료하고 다시 연다. 로동마트와 통합 헤더, 샷별 입력 및 미리보기가 표시되는지 확인한다. 오류 노드가 나타난 경우 해당 상태에서 원본을 덮어쓰지 않는다. 새 Desktop의 SDK나 편집기 검사가 실패하면 검증된 버전에서 다시 열고 새 버전의 호환성 검사를 진행한다.

관리 도구는 승인된 커밋의 배포 검사와 Local에서 확보한 두 Desktop의 검사 기록을 사용한다. 설치 경로와 승인 지문을 확인한 뒤 Desktop을 닫고 실행한다.

```powershell
python tools/hmb_team_managed_update.py --approval <승인파일> --approval-sha256 <승인SHA256> --team-manifest <Team매니페스트>
```

일반 갱신은 현재 Desktop과 대기 다운로드를 유지한다. 승인된 Desktop 설치도 요청할 때만 `--desktop-package <공식패키지>`를 지정한다.


이전 HMB 버전에서 만들어진 Python 환경은 Git Update 뒤에도 남을 수 있다. 엔진보다 이전 패키지 경고가 남아 있으면 의존성 수정이 포함된 HMB를 먼저 설치한 뒤, **라이브러리 → HMB_GP_Production → 초기화**에서 해당 라이브러리의 Python 환경을 다시 준비한다. 이미 패키지가 로드됐다는 안내가 나오면 작업을 저장한 뒤 엔진을 재시작한다. 초기화가 끝나면 HMB 행의 문제 목록을 다시 확인한다.

Team 관리 업데이트는 Git 파일을 검증한 뒤 HMB의 사용자 설정 등록도 확인한다. 승인된 HMB 파일이 이미 설치돼 있고 시작 등록만 빠졌다면, Desktop을 종료하고 같은 인수에 `--repair-registration`을 추가한다. 이 모드는 설치 파일의 해시를 검증해 등록을 복원하며 Desktop, 대기 업데이트, Git 작업 트리와 저장본을 유지한다. 오래된 HMB 파일이 설치돼 있다면 승인 커밋을 확보한 뒤 일반 관리 업데이트를 사용한다. 의도적으로 비활성화한 설정이나 다른 HMB 경로는 기존 값을 보존하고 오류를 표시한다.

후보 커밋을 `main`에 푸시한 뒤, 같은 커밋의 Windows 배포 검사가 끝나면 아래 도구로 새 Team 태그를 올린다. 도구는 GitHub에서 해당 커밋의 브라우저·Python 회귀 검사, ZIP 검사, Team/Local 일치 검사 성공을 확인한다. 이미 원격에 있는 태그는 보존한다.

```powershell
python tools/publish_team_tag.py <Team버전> --push --desktop-approval <Local승인파일> --desktop-approval-sha256 <승인SHA256>
```

Team은 Git으로 배포한다. 공개 Releases의 기존 v1.0.31이 마지막 Runtime ZIP이다. Team 소스의 기능 지문과 실제 Local 설치 매니페스트 및 파일 해시를 비교한다.

별도 워크트리에서 배포할 때는 Team 게시물과 Local 설치 검증이 끝난 뒤 개발 PC의 배포 완료 절차에서 다음 명령을 실행한다. 팀원 PC의 일반 설치 절차는 이 명령을 사용하지 않는다.

```powershell
python tools/sync_published_workspace.py --workspace D:\Codex_AI\HMB_GP_Production --tag <Team태그> --verified-stage <검증폴더>
```

검증 폴더의 `publication/verified.json`, `local-verified.json`과 실제 설치 영수증이 같은 배포를 가리켜야 한다. 채팅 작업 폴더의 `main`이 깨끗하고 원격 `main`과 Team 태그가 검증 커밋을 가리키면 fast-forward한다. 작업 중인 변경이나 분기된 커밋이 있으면 보존하고 중단한다. 출력의 `fast_forwarded` 또는 `already_current`와 함께 완료를 기록한다.
동기화할 때 실제 설치된 Local 버전이 게시된 Team 버전보다 높은지도 확인한다.

Team v0.8.59는 SDK 0.104의 연결과 저장 경로를 복구한다. Editor 0.130 전용 헤더 연동과 실제 화면 검증은 별도로 남아 있다.

## Team v0.8.59 compatibility check

The Team runtime stays on v0.8.59. On SDK 0.104.0, the installed-SDK checks passed for connected-node deletion protection and Prompt workflow save/reopen. The Editor 0.130.0 stock deletion regression also passed. Native Editor integration and interactive Team Desktop use are outside this evidence, so the upgrade preflight still rejects promotion of this editor profile. The Local Rodong Mart overlay is outside the Team runtime.
