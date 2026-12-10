# Griptape Desktop 업데이트 검증

Desktop 호환성은 실제 SDK·Engine·Editor 및 Standard Library 조합으로 기록한다. Local 설치 버전은 승인 매니페스트와 설치 영수증으로 확인한다. 팀원은 Git Update로 갱신한다.

### 새 기능을 HMB에 반영하는 절차

1. 공식 Windows Stable 업데이트 목록과 Standard의 정식 릴리스 목록을 내려받아 검토할 때만 `python tools/hmb_review_upstream.py --desktop-feed <Windows Stable JSON> --standard-releases <GitHub Releases JSON>`을 실행한다. 이 도구는 두 파일에서 새 버전·공식 설명과 같은 번호의 Windows 패키지 변경 여부를 출력한다. 실행 중인 라이브러리는 이 목록을 조회하지 않는다. [Windows Stable](https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json) · [Standard 릴리스 API](https://api.github.com/repos/griptape-ai/griptape-nodes-library-standard/releases?per_page=100)
2. 후보마다 사용할 기능, 영향받는 HMB 노드·저장본과 검증 방법을 기록한다. 예를 들어 새 Seedance 해상도는 Draft 다음 선택, 중복 접수, 기존 샷 복원을 함께 검사한다. 브로커의 모델 식별자, 권한, 접수 또는 영수증 계약이 달라져야 하면 서버 작업으로 분리해 먼저 보고한다.
3. 채택한 기능만 HMB 소스에 반영해 HMB 버전으로 배포한다. 실제 SDK에서 등록·실행·저장·재열기를, 실제 편집기 코드에서 11개 노드의 위젯·헤더와 로동마트 진입을 확인한다. 필수 검사가 건너뛰어지거나 새 번들·엔진의 식별값이 바뀌면 해당 조합은 추가 검토 대상으로 남긴다. [공식 버전 이력 및 HMB 영향](HMB_GRIPTAPE_RELEASE_HISTORY_KO.md)

### Local 독립 실행본

Windows 시작 메뉴의 **HMB Griptape Local**은 `%LOCALAPPDATA%\HMB_GP_Production\Start-HMB.cmd`를 연다. `all`은 이 바로가기로 실행할 수 있는 승인된 HMB 라이브러리 버전을 가리킨다. 런처는 현재 라이브러리를 설치 영수증과 대조하고, 공식 Desktop의 셸·엔진·편집기·HMB 편집기 확장의 지문을 승인된 호스트와 비교한다. 지문이 일치하면 공식 설치의 `current` 폴더에서 Desktop을 실행한다. Desktop 0.31.0은 이 위치를 기준으로 상위 폴더의 업데이트 관리자를 찾는다. Desktop 업데이트 비활성 설정은 이 프로세스에서만 적용된다.

Local 선행 검증 PC는 `--private-editor --all-versions --local-updates`로 런처를 등록한다. 검증 대상은 Desktop 0.32.0과 0.33.0이다. 승인된 Desktop에서는 HMB 편집기를 사용하고, 새 Stable Desktop의 파일이 공식 업데이트 캐시와 일치하면 같은 바로가기에서 해당 버전의 공식 편집기와 승인된 HMB 라이브러리를 실행한다. 새 버전용 HMB 편집기 확장 검증을 마치면 같은 바로가기에 등록한다. 승인된 버전 복구가 필요하면 런처의 `--restore-approved`를 사용한다.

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

Team은 Windows 관리자 정책으로 Griptape 업데이트를 보류한다. Local에서 검증한 HMB 버전 하나를 기존 Griptape와 배포 대상 Griptape에서 각각 검사한다. 이전 Griptape에서는 라이브러리만 갱신한 뒤 저장본과 연결을 연다. 새 Griptape에서는 해당 버전에서 HMB 라이브러리를 적용해 동일한 저장본을 연다. Team이 적용하는 Griptape 상한은 Local이 이 검사를 완료하고 승인 기록에 넣은 정확한 Desktop 버전이다. Team 적용 시 공식 설치 패키지와 HMB Git 커밋을 승인 기록에 맞춰 대조한다.

### Team PC 설정과 업데이트

Team v1.0.59의 Desktop 조합은 0.32.0과 0.33.0이다. 팀 PC 관리자는 첫 실행 전에 `tools/Set-GriptapeUpdateHold.ps1`을 관리자 권한으로 실행한다. 이 스크립트는 Griptape의 컴퓨터 정책을 적용해 이후 버전의 공식 자동 업데이트도 계속 보류하고, 현재 Windows 사용자에게 이미 내려받은 대기 패키지를 시작 캐시 밖에 보관한다. 관리자와 작업자가 다른 Windows 계정을 사용하면, 실제 작업자가 Griptape를 열기 전에 아래 명령으로 자신의 캐시를 확인한다. Local 검증 PC에는 Team 정책을 적용하지 않는다.

```powershell
python tools/hmb_team_managed_update.py --quarantine-pending-desktop
```

Griptape 안에서 Git Update로 HMB부터 갱신한 팀원은 작업을 저장하고 Desktop을 완전히 종료한 뒤, 팀에서 받은 승인 파일·SHA-256·Team 매니페스트로 설치 확인창을 연다. 같은 명령을 팀 전용 바로가기에 등록해 사용할 수 있다. Desktop 설치 트리 외부의 Python을 사용한다.

```powershell
python tools/hmb_team_managed_update.py --offer-desktop-upgrade --approval <승인파일> --approval-sha256 <승인SHA256> --team-manifest <Team매니페스트>
```

`--offer-after-hmb-update`는 관리 업데이트로 HMB를 먼저 설치하고 성공한 뒤 같은 확인창을 연다. 도구는 설치된 HMB 파일과 승인된 Git 커밋, `main`에 푸시된 해당 커밋의 배포 감사 성공, Standard 및 Desktop 호환성을 확인한다. 팀원이 설치를 선택하면 승인된 공식 Stable 패키지의 지정 버전만 다운로드하고 SHA-256을 확인한 뒤 관리 설치를 실행한다. 공식 업데이트 보류는 설치 후에도 유지한다. Griptape의 Git Update는 이미 실행 중인 공식 Desktop 배너나 Windows 정책을 바꾸지 않는다. 정책이 아직 없는 팀 PC는 관리자 설정부터 적용한다.

팀 PC의 기본 관리 업데이트는 승인된 현재 Desktop을 유지하고 HMB만 갱신한다. 공식 패키지를 이미 보관한 경우 `--desktop-package <패키지>`를 사용한다. 먼저 같은 HMB 설치·감사를 확인하고, 팀원이 동의하면 승인된 버전과 해시가 일치하는 패키지를 적용한다. 관리 설치 도중 실패하면 이번 적용이 시작되기 전 설치로 복구한다.

Team 관리 업데이트는 Git 파일을 검증한 뒤 HMB의 사용자 설정 등록도 확인한다. 승인된 HMB 파일이 이미 설치돼 있고 시작 등록만 빠졌다면, Desktop을 종료하고 같은 인수에 `--repair-registration`을 추가한다. 이 모드는 설치 파일의 해시를 검증해 등록을 복원하며 Desktop, 대기 업데이트, Git 작업 트리와 저장본을 유지한다. 오래된 HMB 파일이 설치돼 있다면 승인 커밋을 확보한 뒤 일반 관리 업데이트를 사용한다. 의도적으로 비활성화한 설정이나 다른 HMB 경로는 기존 값을 보존하고 오류를 표시한다.

후보 커밋을 `main`에 푸시한 뒤, 같은 커밋의 Windows 배포 검사가 끝나면 아래 도구로 새 Team 태그를 올린다. 도구는 GitHub에서 해당 커밋의 브라우저·Python 회귀 검사, ZIP 검사, Team/Local 일치 검사 성공을 확인한다. 이미 원격에 있는 태그는 보존한다.

```powershell
python tools/publish_team_tag.py <Team버전> --push --desktop-approval <Local승인파일> --desktop-approval-sha256 <승인SHA256>
```

Team은 Git으로 배포한다. 공개 Releases의 기존 v1.0.31이 마지막 Runtime ZIP이다. Team 소스의 기능 지문과 실제 Local 설치 매니페스트 및 파일 해시를 비교한다.

별도 워크트리에서 배포할 때는 Team 게시물과 Local 설치 검증이 끝난 뒤 개발 PC의 배포 완료 절차에서 다음 명령을 실행한다. 팀원 PC의 일반 설치 절차는 이 명령을 사용하지 않는다.

```powershell
python tools/sync_published_workspace.py --workspace C:\HMB_GP_Production --tag <Team태그> --verified-stage <검증폴더>
```

검증 폴더의 `publication/verified.json`, `local-verified.json`과 실제 설치 영수증이 같은 배포를 가리켜야 한다. 채팅 작업 폴더의 `main`이 깨끗하고 원격 `main`과 Team 태그가 검증 커밋을 가리키면 fast-forward한다. 작업 중인 변경이나 분기된 커밋이 있으면 보존하고 중단한다. 출력의 `fast_forwarded` 또는 `already_current`와 함께 완료를 기록한다.
동기화할 때 실제 설치된 Local 버전이 게시된 Team 버전보다 높은지도 확인한다.

Team v0.8.59는 SDK 0.104의 연결과 저장 경로를 복구한다. Editor 0.130 전용 헤더 연동과 실제 화면 검증은 별도로 남아 있다.

## Team v0.8.59 compatibility check

The Team runtime stays on v0.8.59. On SDK 0.104.0, the installed-SDK checks passed for connected-node deletion protection and Prompt workflow save/reopen. The Editor 0.130.0 stock deletion regression also passed. Native Editor integration and interactive Team Desktop use are outside this evidence, so the upgrade preflight still rejects promotion of this editor profile. The Local Rodong Mart overlay is outside the Team runtime.
