# Griptape Nodes Desktop 지원 내역

## 2026년 12월 22일 · Team v1.0.95 · Local v1.0.96

Windows Desktop 0.33.0과 0.34.0을 지원한다.

- 저장본 복원 중 늦게 도착한 프롬프트를 같은 샷의 에이전트에 표시한다. 샷 선택은 플로우 노드를 다시 선택하지 않고 해당 샷의 본문과 결과를 함께 표시한다.
- 에이전트와 제네레이터는 샷마다 초기화할 수 있다. 제네레이터의 기존 영상과 설정은 유지한다. 렌더 중인 샷은 보호하고 다른 샷은 독립적으로 실행할 수 있다.
- Seedance 2.5와 Kling 4.0을 유지하고 Seedance 2.6을 별도 모델로 제공한다. Binding과 Only의 작업 목록을 구분한다.
- Color LUT에서 컷 편집, 프레임 이동, 음원 혼합과 색 보정을 지원한다. 웹에 보내는 본편은 MOV로 제한한다. FFV1은 로컬 MKV 저장 전용이다.
- 로동마트 시작 그림을 25장으로 구성했다. 노드가 있는 플로우에는 샷 바구니 열기 버튼을 표시하지 않는다.
- 슈퍼윙스에는 12월 21일 서명본 NEW v1.5를 적용했다. 까투리 정책은 유지했다.

## 2026년 12월 17일 · Windows Stable

HMB Team v1.0.89과 Local v1.0.90은 아래 두 버전을 지원한다. Desktop 0.32 지원은 종료한다. 이전 파일을 확인하고 편집기 변경을 복원할 때 필요한 식별 정보는 유지한다.

### Team v1.0.89 · Local v1.0.90

- 프롬프트 편집 직후 실행해도 최신 문장과 미디어 선택을 같은 샷의 에이전트에 전달한다. 다른 샷의 결과는 유지한다.
- 음원 구간이 겹치거나 같은 파일을 여러 번 선택해도 유효한 구간을 보존한다. 분석 전에 원음의 변경 여부를 확인한다.
- 저장본을 열 때 샷과 에이전트 연결을 먼저 복구한다. Only에서 직접 쓴 문장은 샷을 전환했다 돌아와도 보존한다.
- 제네레이터를 개별 실행하면 실제 실행 및 대기 대상에 맞춰 실행 버튼을 갱신한다. 전체 워크플로 실행과 수동 잠금은 기존 동작을 유지한다.
- 슈퍼윙스에는 12월 17일 서명본 NEW v1.3을 적용했다. 까투리 정책은 유지했다.

### 지원 환경

| Desktop | App (`griptape-nodes`) | Engine | Editor | griptape |
| --- | --- | --- | --- | --- |
| 0.33.0 | 0.109.0 | 0.117.0 | 0.135.0 | 1.14.0 |
| 0.34.0 | 0.110.0 | 0.119.0 | 0.135.0 | 1.14.1 |

[공식 Windows Stable 패키지 목록](https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json)과 두 배포본의 구성 및 SHA-256을 대조했다. 두 버전은 편집기 파일이 같으므로 Desktop과 App, Engine의 조합도 함께 확인한다.

### Desktop 0.34에서 달라진 점

- 같은 이름의 파일을 편집기에 드롭해도 프로젝트 `inputs` 폴더에 있던 파일이 보존된다. 현재 프로젝트 템플릿은 이름 충돌 시 `_001`처럼 자릿수를 맞춘다. 정적 파일 저장은 `create_new`를 선택할 때 이 규칙을 따른다. 기본 덮어쓰기 설정과 기존 `_1` 파일은 유지된다.
- 미리보기와 썸네일은 기본으로 Pillow를 사용한다. OpenImageIO가 함께 설치되며 `image_processing_backend`에서 선택할 수 있다.
- 프로젝트를 연 상태에서 MCP 허용 목록을 사용하면 `InvokeMCPTool` 권한이 필요하다. 기존 정책은 자동으로 변경하지 않는다. 스크립트와 MCP에서 `cmd.frame` 또는 `FrameNodesRequest`로 노드를 화면에 맞추거나 현재 확대율로 가운데에 놓을 수 있다.
- griptape 1.14.1의 웹 스크레이퍼는 공개 HTTP(S) 주소만 가져온다.

[공식 Desktop 0.34.0 및 Engine 0.119.0 변경 기록](https://github.com/griptape-ai/griptape-nodes-changelog/blob/0f4b8f683494f1f73a6f0d3ddecca03768cd847c/CHANGELOG.md#2026-12-16) · [Engine 0.118.0 변경 기록](https://github.com/griptape-ai/griptape-nodes-changelog/blob/0f4b8f683494f1f73a6f0d3ddecca03768cd847c/CHANGELOG.md#2026-12-11) · [HMB 설치 및 업데이트](GRIPTAPE_UPGRADE_ROLLOUT.md)

## Griptape Nodes Desktop 0.31.0까지의 공식 배포 이력과 HMB 영향

2026년 11월 24일 조사. 공식 Stable 업데이트 목록 5개에서 Desktop 버전 **114개**를 확인했다. 정식 번호 110개와 목록에 보존된 RC 4개다. 버전별 변경 설명이 확인된 것은 **29개**다. 나머지 **85개**는 배포 식별자는 확인되지만 조사한 공식 피드·통합 변경 기록에 개별 설명이 없다. 아래의 과거 목록은 배포 자료 조사 결과이며 실행 검증 범위는 별도 표에 적었다. [Windows Stable 피드](https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json) · [공식 통합 변경 기록](https://github.com/griptape-ai/griptape-nodes-changelog/blob/09a6a47e43787ff36e751eae6c5015ce8d8b9d94/CHANGELOG.md)

### 0.31.0에서 실제로 바뀐 것

- 작업 PC의 Windows 패키지는 Desktop **0.31.0**, Python 패키지/App **0.106.0**, Engine **0.113.0**, Editor **0.132.0**이다. 이전 Desktop 0.30.4의 조합은 **0.104.3 / 0.108.1 / 0.130.3**이었다. HMB가 관례적으로 SDK라고 부르는 숫자는 Python 배포판 `griptape-nodes`의 버전이다. 실행 요청과 워크플로 계약에는 별도 Engine 버전도 필요하다. [공식 통합 릴리스](https://github.com/griptape-ai/griptape-nodes-changelog/blob/09a6a47e43787ff36e751eae6c5015ce8d8b9d94/CHANGELOG.md) · [설치 정보 확인 위치](https://docs.griptapenodes.com/en/stable/guides/desktop/app_settings/)
- 작업 PC의 Standard Library는 매니페스트에서 **0.91.1**을 선언한다. 실제 체크아웃은 조사 시점의 로컬 `nightly` 태그 `29e91f36`이고, 공식 `v0.91.1` 태그 `3c003e1d`보다 7커밋 앞선다. 추적 파일의 미커밋 변경은 0개였다. 팀 PC도 같다고 단정할 수 없다. Agent 모델과 Seedance 기능을 비교할 때는 매니페스트와 Git 커밋 둘 다 기록해야 한다. [Standard 정식 릴리스](https://github.com/griptape-ai/griptape-nodes-library-standard/releases/tag/v0.91.1) · [작업 PC와 같은 소스](https://github.com/griptape-ai/griptape-nodes-library-standard/tree/29e91f362343e2eba4fb3d2d48ef05d43bb34d53)
- Editor 131은 Engine 0.109.0 이상을 요구하고 워크플로별 탭·상태 표시를 도입했다. Engine 0.109.0이 탭별 워크플로를 열고 닫는 요청을 제공했고, App 0.105.0은 CLI와 진행 이벤트에 워크플로 식별자를 반영했다. Editor 132와 Engine 0.113.0에서는 프로젝트 변경·탭 닫기·미저장 변경을 다루는 동작도 바뀌었다. Desktop 버전 한 개가 여러 독립 릴리스의 변화를 함께 전달한 사례다. [Editor·App 이력](https://github.com/griptape-ai/griptape-nodes-changelog/blob/09a6a47e43787ff36e751eae6c5015ce8d8b9d94/CHANGELOG.md) · [Engine 0.109.0](https://github.com/griptape-ai/griptape-nodes-engine/releases/tag/v0.109.0) · [Engine 0.113.0](https://github.com/griptape-ai/griptape-nodes-engine/releases/tag/v0.113.0)

### HMB 작업자에게 보이는 차이

| 바뀌는 접점 | 실제로 영향받는 작업 | 업데이트 후보에서 구분해 확인할 결과 |
| --- | --- | --- |
| Desktop·Editor 시작 화면과 공통 노드 헤더 | 11개 노드의 본문이 열려도 샷 선택·렌더 버튼 또는 로동마트 시작 카드가 사라질 수 있다 | 같은 Editor 빌드에서 헤더 11개 표시, 시작 카드 클릭, 지정한 새 탭에서 바구니 1회 준비까지 확인한다 |
| App·Engine의 워크플로별 요청 | 두 탭에 같은 노드·플로 이름을 쓰면 Agent 점검, Generator 요청, 재열기와 연결 보호가 서로 간섭할 수 있다 | 동명 A/B 탭에서 실제 SDK 요청으로 대상 탭의 연결·샷만 바뀌는지 확인한다. 저장 탭과 미저장 탭을 닫고 B의 선·원격 바인딩·저장본을 대조한다 |
| Editor 공식 위젯 API와 HMB의 헤더 확장 | 노드 내부 컨트롤과 편집기 상단 버튼의 고장 범위가 다르다 | 네이티브 헤더 없이 위젯 본문을 열어 본문 컨트롤을 확인하고, 새 공식 번들에서 헤더와 시작 화면을 따로 검증한다 |
| Standard Agent의 모델 목록·드라이버·자격 증명 | 공급자/모델 기본값, 연결을 풀었을 때의 드롭다운, 저장본을 다시 열었을 때의 모델이 달라질 수 있다 | 같은 Standard 커밋의 기본 Agent와 HMB Agent에서 선택지·기본값·실제 실행 요청의 모델을 비교한다 |
| Standard Seedance와 HMB Generator | Standard의 해상도·Draft·참조 입력 지원이 늘어나도 HMB 브로커의 접수·중복 방지는 별도로 동작한다 | 표준 기능 표면을 비교한 다음 Only/샷 바인딩, 참조 이미지, 480p Draft와 1080p·4K Final을 HMB 경로에서 검증한다. 화면 표시·무과금 요청 검증·실제 유료 결과를 구분한다 |

HMB에서 검토한 SDK/Engine/Editor 조합은 `0.104.0/0.108.0/0.130.0`, `0.104.2/0.108.1/0.130.2`, `0.104.3/0.108.1/0.130.3`, `0.106.0/0.113.0/0.132.0`이다. 세부 회귀 범위는 각 조합의 검사 결과를 따른다. 0.31.0 진단에서는 새 편집기 시작 경로와 SDK 요청 범위를 각각 확인했다. [HMB 호스트 사전 검사](../tools/hmb_griptape_update_preflight.py) · [Desktop 0.31 장애 보고](HMB_DESKTOP_0_31_HOTFIX.md) · [공식 위젯 작성 안내](https://docs.griptapenodes.com/en/stable/development/custom_nodes/custom_widgets/)

### 언제부터 확인할 수 있는가

Desktop 출시 공지 본문은 **2025-11-17**에 Windows·macOS·Linux용 다운로드를 안내했다. 그 공지에는 패키지 버전이 없다. 현재 Stable 목록에서 확인되는 가장 이른 번호는 **0.2.0-rc.6**, 가장 이른 정식 번호는 **0.2.1**이다. 당시의 최초 공개 빌드 번호·시각, 목록 작성 이전 삭제된 빌드는 이 자료로 특정할 수 없다. 2025년 12월 공식 공지는 Library Manager에서 라이브러리를 추가하는 방법을, 2026년 5월 공지는 노드의 사용자 정의 위젯을 소개한다. 두 기능을 특정 Desktop 패치에 귀속할 자료는 확인하지 못했다. [Desktop 출시 공지](https://www.griptape.ai/blog/introducing-griptape-nodes-desktop) · [Library Manager 공지](https://www.griptape.ai/blog/instantly-extend-griptape-nodes-with-the-new-library-manager) · [사용자 정의 위젯 공지](https://www.griptape.ai/blog/getting-started-with-custom-widget-components-in-foundry-griptape)

| 공식 Stable 피드 | 패키지 행 | 서로 다른 Desktop 버전 | 가장 이른 번호 |
| --- | ---: | ---: | --- |
| [Windows x64](https://downloads.griptapenodes.com/stable/releases.win-x64-stable.json) | 196 | 113 | 0.2.0-rc.6 |
| [macOS ARM64](https://downloads.griptapenodes.com/stable/releases.osx-arm64-stable.json) | 227 | 114 | 0.2.0-rc.6 |
| [macOS Intel](https://downloads.griptapenodes.com/stable/releases.osx-x64-stable.json) | 77 | 39 | 0.16.1 |
| [Linux x64](https://downloads.griptapenodes.com/stable/releases.linux-x64-stable.json) | 227 | 114 | 0.2.0-rc.6 |
| [Linux ARM64](https://downloads.griptapenodes.com/stable/releases.linux-arm64-stable.json) | 155 | 78 | 0.7.0 |

각 피드의 Full·Delta를 버전으로 합쳤다. Windows에는 0.15.0이 빠져 있고 macOS ARM64·Linux x64에는 있다. Stable에 기재된 RC의 원문 표기까지 보존했다. 매일 교체되는 Nightly는 고정 Stable 릴리스 수에서 제외했다.

### Desktop 버전별 이력

날짜는 공식 통합 이력의 발표일이다. **—**는 그 자료에서 날짜·버전을 확정하지 못했다는 뜻이다. 세 구성 번호의 순서는 **App(SDK) / Engine / Editor**다. 공개 패키지의 작은 버전 파일이나 해당 Desktop의 공식 공지에서 확인한 번호만 넣었다. 파이썬 설치 옵션의 의존성 범위와 번호가 가까운 타 릴리스의 사양은 빈칸을 채우는 근거로 쓰지 않았다.

| Desktop | 공식 날짜 | App / Engine / Editor | 확인한 변경 |
| --- | --- | --- | --- |
| 0.2.0-rc.6 · 0.2.0-rc.7 · 0.2.0-rc8 · 0.2.0-rc9 · 0.2.1 · 0.2.2 · 0.2.3 · 0.2.4 · 0.2.5 · 0.2.6 · 0.2.7 · 0.2.8 · 0.2.9 · 0.2.10 · 0.2.11 · 0.2.12 · 0.2.13 · 0.2.14 · 0.2.15 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.3.0 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.4.0 · 0.4.1 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.5.0 · 0.5.1 · 0.5.2 · 0.5.3 · 0.5.4 · 0.5.5 · 0.5.6 · 0.5.7 · 0.5.8 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.6.0 · 0.6.1 · 0.6.2 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.7.0 · 0.7.1 · 0.7.2 · 0.7.3 · 0.7.4 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.8.0 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.9.0 · 0.9.1 · 0.9.2 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.10.0 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.11.0 · 0.11.1 · 0.11.2 · 0.11.3 · 0.11.4 · 0.11.5 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.12.0 · 0.12.1 · 0.12.2 · 0.12.3 · 0.12.4 · 0.12.5 · 0.12.6 · 0.12.7 · 0.12.8 · 0.12.9 · 0.12.10 · 0.12.11 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.13.0 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.14.1 · 0.14.2 · 0.14.3 · 0.14.4 | — | — / — / — | Stable 목록. 버전별 기능 설명 미확인 |
| 0.15.0 | — | — / — / — | macOS ARM64·Linux x64 목록에 있음 |
| 0.15.1 | — | 0.85.0 / — / — | 버전별 기능 설명 미확인 |
| 0.15.2 | — | 0.85.2 / — / — | 버전별 기능 설명 미확인 |
| 0.15.3 | — | 0.85.3 / — / — | 버전별 기능 설명 미확인 |
| 0.15.4 | — | 0.85.3 / — / — | 버전별 기능 설명 미확인 |
| 0.15.5 | — | 0.85.3 / — / — | 버전별 기능 설명 미확인 |
| 0.15.6 | — | 0.85.4 / — / — | 버전별 기능 설명 미확인 |
| 0.16.0 | — | 0.86.0 / — / — | 버전별 기능 설명 미확인 |
| 0.16.1 | — | 0.86.0 / — / — | 버전별 기능 설명 미확인 |
| 0.17.0 | — | 0.87.2 / — / — | 버전별 기능 설명 미확인 |
| 0.17.1 | — | 0.87.2 / — / — | 버전별 기능 설명 미확인 |
| 0.18.0 | — | 0.89.0 / — / — | 버전별 기능 설명 미확인 |
| 0.19.0 | — | 0.90.0 / — / — | 버전별 기능 설명 미확인 |
| 0.20.0 | — | 0.91.0 / — / — | 버전별 기능 설명 미확인 |
| 0.21.0 | — | 0.92.0 / — / — | 버전별 기능 설명 미확인 |
| 0.21.1 | — | 0.93.0 / — / — | 버전별 기능 설명 미확인 |
| 0.21.2 | — | 0.93.0 / — / — | 버전별 기능 설명 미확인 |
| 0.21.3 | 2026-08-03 | 0.93.0 / — / — | 시작 시 라이선스 키 제공, Linux glibc 2.28 지원 |
| 0.21.4 | 2026-08-03 | 0.93.0 / — / — | Git 동봉, 에디터의 Agent 사이드바 연결 수정 |
| 0.21.5 | — | 0.93.0 / — / — | 버전별 기능 설명 미확인 |
| 0.22.0 | 2026-08-04 | 0.94.0 / 0.95.0 / — | 엔진 갱신, Linux 실행 및 선택 조직의 라이선스 과금 수정 |
| 0.22.1 | 2026-08-05 | 0.94.0 / — / — | 에디터 이미지·영상의 오른쪽 클릭 메뉴 복구 |
| 0.22.2 | 2026-08-05 | 0.94.0 / — / — | 상황에 따라 열리지 않던 컨텍스트 메뉴 수정 |
| 0.22.3 | 2026-08-07 | 0.94.0 / — / — | RHEL 8 계열에서도 동봉 Git 실행 |
| 0.23.0 | 2026-08-18 | 0.95.0 / 0.98.0 / — | 조직 전환·멤버 관리·크레딧 표시와 사용자 지정 서버 주소 처리 수정 |
| 0.23.1 | 2026-08-18 | 0.95.0 / — / — | 관리 화면 초기 로딩 중 잘못된 조직 오류 표시 수정 |
| 0.23.2 | 2026-08-19 | 0.95.1 / — / 0.123.1 | App·Editor 갱신 |
| 0.24.0 | 2026-09-01 | 0.96.0 / — / 0.124.0 | 설치 전 변경 내역 보기, 관리자의 업데이트 정책, 알림 무음과 엔진 모니터 수정 |
| 0.25.0 | 2026-09-07 | 0.97.0 / — / — | 웹 링크로 Desktop 열기, Agent 무응답과 창 최소화 후 에디터 연결 끊김 수정 |
| 0.25.1 | 2026-09-11 | 0.97.0 / — / — | 엔진 로컬 소켓 시작 실패와 Documents 폴더를 찾지 못할 때의 실행 실패 수정 |
| 0.26.0 | 2026-09-15 | 0.98.0 / — / 0.125.0 | App·Editor 갱신 |
| 0.27.0 | 2026-09-29 | 0.100.0 / — / 0.127.0 | 관리자 환경변수로 업데이트 제한, 데스크톱에서 시작한 MCP 명령 경로 복구 |
| 0.27.1 | 2026-09-29 | 0.100.0 / — / — | 조직·크레딧 표시 복구 |
| 0.27.2 | 2026-09-30 | 0.100.0 / — / — | 계정 메뉴에 사용자·라이선스·크레딧 표시, 설정 알림 가독성 수정 |
| 0.27.3 | — | 0.100.2 / — / — | App 갱신. 통합 배열에 없는 피드 공지 |
| 0.27.4 | — | 0.100.3 / — / — | App 갱신, 신규 설치에서 의존성 충돌로 라이브러리가 FLAWED로 뜨던 문제 수정. 피드 공지 |
| 0.28.0 | 2026-10-13 | 0.101.1 / 0.104.0 / 0.128.0 | 엔진 직접 연결, 끊긴 에디터의 재연결, 여러 구성요소의 업데이트 내역 표시 |
| 0.28.1 | 2026-10-13 | 0.101.2 / 0.104.1 / 0.128.1 | 워커 노드 실행 중 진행률·로그·미리보기 표시, 잠금 해제 후 실행과 숨긴 미디어 여백 수정 |
| 0.28.2 | 2026-10-20 | 0.101.3 / 0.104.2 / 0.128.1 | PYTHONPATH 검색 순서와 Windows 작업공간 스킬 폴더가 있는 Agent 채팅 수정 |
| 0.29.0 | 2026-10-27 | 0.102.0 / 0.105.0 / 0.129.0 | 연결 재시도와 엔진 기동 실패 진단, 중복 엔진 선택기 수정 |
| 0.29.1 | 2026-11-03 | 0.102.0 / 0.105.0 / — | 세션 복구 후 노드 이미지가 비거나 로딩 중으로 남는 문제 수정 |
| 0.30.0 | 2026-11-10 | 0.104.0 / 0.108.0 / 0.130.0 | 로컬 직접 연결과 엔진에 맞는 Editor 제공, 원격 라이선스 엔진 연결 |
| 0.30.1 | 2026-11-11 | 0.104.0 / 0.108.0 / 0.130.0 | 사용자 지정 서버에서 사용하지 않는 릴레이 재접속 수정 |
| 0.30.2 | 2026-11-17 | 0.104.1 / 0.108.0 / 0.130.0 | 꺼진 원격 엔진의 세션 복구 중 로컬 엔진으로 오인하는 안내 수정 |
| 0.30.3 | 2026-11-18 | 0.104.2 / 0.108.1 / 0.130.2 | App·Engine·Editor 갱신 |
| 0.30.4 | 2026-11-18 | 0.104.3 / 0.108.1 / 0.130.3 | App·Editor 갱신, Engine 0.108.1 |
| 0.31.0 | 2026-11-23 | 0.106.0 / 0.113.0 / 0.132.0 | App·Engine·Editor 갱신, Cloud Library 신규 선택 제거, 재시작·다른 조직 엔진 오인 수정 |

공개 패키지를 실행하지 않고 Windows 우선으로 릴리스당 한 플랫폼의 ZIP 디렉터리와 작은 버전 파일을 읽었다. Windows에 없는 0.15.0은 Linux x64를 조회했다. 114개 중 46개에서 한 가지 이상의 버전 표식을 얻었다. 25개는 조사한 메타데이터 위치에서 표식을 찾지 못했고, 43개는 공식 URL이 HTTP 403을 반환했다. 요청한 바이트 합계는 6,195,691바이트였다. 표식 부재·접근 거절은 해당 버전이 배포되지 않았다는 근거가 아니다.

0.27.0은 Desktop 공지가 Editor 0.127.0을 명시하지만 App 0.100.0의 PyPI `editor` 옵션은 0.126.0을 지정한다. 0.24.0의 App 0.96.0처럼 Engine 의존성에 최솟값만 있는 경우도 있다. Desktop에 포함되거나 제공된 편집기와 CLI 설치 옵션은 따로 해석해야 한다. [App 0.100.0 패키지 메타데이터](https://pypi.org/pypi/griptape-nodes/0.100.0/json) · [App 0.96.0 패키지 메타데이터](https://pypi.org/pypi/griptape-nodes/0.96.0/json)

### 네 구성요소의 통합 기록

공식 통합 JSON의 고정 커밋에는 **66개 릴리스와 변경 항목 725개**가 있다. 설치본의 구조화된 배열은 64개였고, 같은 ID 64개의 모든 필드가 공식 JSON과 일치했다. 추가로 공개 JSON에서만 찾은 행은 Desktop 0.30.4와 0.31.0이다. 0.31.0은 설치본에서도 현재 릴리스 전용 안내에 따로 들어 있다. 이 차이 때문에 설치 화면 하나만으로 수집하면 누락이 생긴다. [공식 데이터와 스키마](https://github.com/griptape-ai/griptape-nodes-changelog/tree/09a6a47e43787ff36e751eae6c5015ce8d8b9d94)

| 구성요소 | 공식 기록 수 / 변경 항목 / Breaking 표식 | 공식 통합 기록에 있는 버전 |
| --- | --- | --- |
| Desktop | 27 / 97 / 0 | Desktop 표의 날짜가 있는 27개 |
| App | 13 / 67 / 3 | 0.100.0, 0.101.0, 0.101.1, 0.101.2, 0.101.3, 0.102.0, 0.103.0, 0.104.0, 0.104.1, 0.104.2, 0.105.0, 0.105.1, 0.106.0 |
| Engine | 16 / 329 / 31 | 0.102.0, 0.103.0, 0.104.0, 0.104.1, 0.104.2, 0.105.0, 0.106.0, 0.107.0, 0.108.0, 0.109.0, 0.110.0, 0.111.0, 0.108.1, 0.111.1, 0.112.0, 0.113.0 |
| Editor | 10 / 232 / 2 | 127, 128, 128.1, 129, 129.1, 130, 130.1, 130.2, 131, 132 |

Desktop의 97개 항목은 추가 19·변경 30·수정 48이다. 두 피드 전용 릴리스에는 추가로 세 항목이 있다. 통합 Editor의 129.1은 ID와 날짜만 있고 개별 변경 항목은 비었다. Editor 표기는 통합 소스의 원문 번호다. 예를 들어 132는 설치용 배포판 0.132.0과 대응한다.

### 별도 배포되는 Standard Library

Standard는 통합 JSON의 4개 구성요소에 포함되지 않는다. 공식 GitHub Releases의 정식 버전은 **70개**, 숫자 버전 태그는 **71개**다. 정식 릴리스의 첫 게시일은 2025-12-04(v0.52.0·v0.52.1), 조사 시점 마지막은 2026-11-18(v0.91.1)이다. 태그 v0.51.2에는 Releases 게시물이 없다. `stable`과 `nightly`는 이동 가능한 이름이다. [공식 Standard 릴리스](https://github.com/griptape-ai/griptape-nodes-library-standard/releases) · [태그 목록](https://github.com/griptape-ai/griptape-nodes-library-standard/tags)

| UTC 게시 월 | 정식 GitHub Release 태그 |
| --- | --- |
| 2025-12 | v0.52.0, v0.52.1, v0.52.3, v0.52.4, v0.52.5, v0.52.10, v0.52.11, v0.53.0, v0.53.2, v0.54.0, v0.54.1, v0.55.0 |
| 2026-01 | v0.56.0, v0.56.1, v0.56.2, v0.56.3, v0.56.4, v0.57.0, v0.57.1, v0.57.4, v0.58.0, v0.60.0, v0.60.2, v0.60.3, v0.60.4 |
| 2026-02 | v0.60.5, v0.61.0, v0.63.1, v0.63.3, v0.63.4, v0.63.6, v0.63.7, v0.63.8, v0.63.9 |
| 2026-03 | v0.67.0, v0.67.1, v0.67.2, v0.68.0, v0.68.1 |
| 2026-04 | v0.69.0, v0.70.0, v0.70.1, v0.70.2, v0.70.3, v0.71.0, v0.72.0, v0.73.0 |
| 2026-05 | v0.74.0, v0.75.0, v0.76.0, v0.77.0, v0.78.0 |
| 2026-06 | v0.79.0, v0.80.0, v0.80.1 |
| 2026-07 | v0.81.0, v0.82.0 |
| 2026-08 | v0.83.0, v0.83.1, v0.84.0 |
| 2026-09 | v0.85.0, v0.87.0 |
| 2026-10 | v0.88.0, v0.89.0, v0.90.0, v0.90.1 |
| 2026-11 | v0.90.2, v0.90.3, v0.91.0, v0.91.1 |

이전 소스 선언도 확인했다. 설치된 공개 소스 커밋까지 매니페스트 변경 커밋 270개에서 서로 다른 버전 선언 94개를 찾았다. 태그·릴리스와 합친 고유 번호는 **102개**다. 아래 31개는 해당 소스 계보에서 선언됐으나 조사한 숫자 태그·Releases에는 없다. 정식 배포 횟수에는 포함하지 않았다. [초기 매니페스트 0.51.1](https://github.com/griptape-ai/griptape-nodes-library-standard/blob/c7436d0c2a6e50d329839fe93231602a611c5d7f/griptape_nodes_library.json) · [조사한 공개 커밋](https://github.com/griptape-ai/griptape-nodes-library-standard/tree/29e91f362343e2eba4fb3d2d48ef05d43bb34d53)

0.51.1, 0.51.3, 0.51.4, 0.52.2, 0.52.6, 0.52.7, 0.52.8, 0.52.9, 0.52.12, 0.53.1, 0.53.3, 0.57.2, 0.57.3, 0.59.0, 0.60.1, 0.62.0, 0.63.0, 0.63.2, 0.63.5, 0.64.0, 0.65.0, 0.65.1, 0.66.0, 0.66.1, 0.67.3, 0.69.1, 0.69.2, 0.71.1, 0.71.2, 0.72.1, 0.86.0.

Standard v0.91.1의 CHANGELOG에는 0.90.1, 0.90.2, 0.90.3, 0.91.0, 0.91.1 다섯 버전 섹션이 있다. 예전 버전 비교에는 GitHub Releases와 해당 태그의 소스를 함께 사용했다. [버전 고정 CHANGELOG](https://github.com/griptape-ai/griptape-nodes-library-standard/blob/v0.91.1/CHANGELOG.md)

| Standard 버전 | Agent·Generator에 의미 있는 변화 |
| --- | --- |
| 0.70.0·0.78.0 | Seedance 2.0 등장 후 1080p 지원이 추가됐다. [2.0](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/148) · [1080p](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/272) |
| 0.80.0·0.80.1·0.81.0 | 참조 에셋과 2.0 4K, 2.0 mini가 추가됐다. Agent·도구 직렬화와 공급자 설정 호환도 이 시기에 수정됐다. [참조](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/343) · [4K](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/347) · [Agent 직렬화](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/318) · [공급자 설정](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/377) |
| 0.82.0·0.83.0 | Agent의 선을 끊은 뒤 모델 선택 옵션을 복구했고, Agent·드라이버의 모델 호출 선언을 추가했다. HMB에서 모델 목록과 실행 권한을 따로 검사하는 이유다. [옵션 복구](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/456) · [모델 호출 선언](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/445) |
| 0.84.0·0.85.0 | Seedance 2.5 전용 노드와 1080p가 추가됐다. 이후 파일 경로로 넘어온 참조 이미지의 업로드와 파라미터 처리가 수정됐다. [2.5 노드](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/520) · [1080p](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/537) · [참조 파일](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/540) |
| 0.91.1 | Standard Seedance 2.5가 480p Draft에서 Final을 만들고, Normal·Final 양쪽에서 4K를 출력하도록 확장됐다. 공식 설명에서 4K는 10비트 HEVC이고 Draft와 Final은 별도 과금이다. HMB는 여기에 자체 브로커 계약과 샷별 재접수 방지를 더한다. [Draft/Final](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/975) · [4K](https://github.com/griptape-ai/griptape-nodes-library-standard/pull/1008) |

### Engine·App·Editor 전체 공개 번호를 다시 찾는 법

통합 CHANGELOG의 시작 시점은 구성요소마다 다르다. 공식 Engine 저장소의 숫자 태그 360개 중 98개에는 GitHub Release가 있다. Python App/SDK 배포판의 PyPI 버전은 220개, Editor 배포판은 12개다. 이 수치는 각 원장의 보존 건수이며 모두 Desktop 동봉을 뜻하지 않는다. 아래에서 같은 접두사 안의 연속 패치는 범위로 압축했다. 양 끝을 포함하며 끊어진 구간은 쉼표로 분리했다. [Engine 태그](https://github.com/griptape-ai/griptape-nodes-engine/tags) · [Engine Releases](https://github.com/griptape-ai/griptape-nodes-engine/releases) · [App/SDK 배포](https://pypi.org/project/griptape-nodes/#history) · [Editor 배포](https://pypi.org/project/griptape-nodes-editor-dist/#history)

<details>
<summary>Engine 정식 릴리스 98개 펼치기</summary>

- 0.70.1, 0.71.0, 0.72.0–0.72.2, 0.73.0–0.73.2, 0.74.0–0.74.5, 0.75.0–0.75.5, 0.76.0–0.76.1, 0.77.0–0.77.5, 0.78.0–0.78.5, 0.79.0
- 0.80.0–0.80.2, 0.81.0–0.81.2, 0.82.0, 0.83.0, 0.84.0–0.84.1, 0.85.0–0.85.5, 0.86.0–0.86.1, 0.87.0–0.87.3, 0.88.0, 0.89.0, 0.90.0, 0.91.0, 0.92.0–0.92.1, 0.93.0, 0.94.0–0.94.4, 0.95.0, 0.96.0, 0.97.0, 0.98.0, 0.99.0
- 0.100.1–0.100.2, 0.101.0, 0.102.0–0.102.1, 0.103.0–0.103.3, 0.104.0–0.104.2, 0.105.0, 0.106.0–0.106.1, 0.107.0, 0.108.0–0.108.1, 0.109.0, 0.110.0, 0.111.0–0.111.1, 0.112.0, 0.113.0

</details>

<details>
<summary>Engine 숫자 태그 중 릴리스 게시물 없음 262개 펼치기</summary>

- 0.1.0, 0.2.0–0.2.3, 0.3.0–0.3.2, 0.4.0, 0.5.0–0.5.7, 0.6.0–0.6.7, 0.7.0–0.7.2, 0.8.0–0.8.2, 0.9.0–0.9.1, 0.10.0–0.10.4, 0.11.0–0.11.2, 0.12.0–0.12.3, 0.13.0–0.13.2, 0.14.0–0.14.1, 0.15.0–0.15.6, 0.16.0–0.16.5, 0.17.0–0.17.3, 0.18.0–0.18.2, 0.19.0–0.19.3
- 0.20.0–0.20.10, 0.21.0–0.21.12, 0.22.0, 0.23.0–0.23.3, 0.24.0–0.24.2, 0.25.0–0.25.4, 0.25.6–0.25.11, 0.26.0–0.26.12, 0.26.15–0.26.16, 0.26.18, 0.27.0, 0.28.0–0.28.1, 0.29.0–0.29.11, 0.30.0–0.30.13, 0.31.0, 0.32.0–0.32.2, 0.33.0–0.33.1, 0.34.0–0.34.3, 0.35.0–0.35.1, 0.36.0–0.36.2, 0.37.0–0.37.1, 0.38.0–0.38.1
- 0.40.0, 0.41.0, 0.42.0, 0.43.0–0.43.1, 0.44.0, 0.45.0–0.45.1, 0.46.0, 0.47.0, 0.48.0, 0.49.0, 0.50.0, 0.51.0–0.51.2, 0.52.0–0.52.1, 0.53.0, 0.54.0–0.54.1, 0.55.0–0.55.1, 0.56.0–0.56.1, 0.57.0–0.57.1, 0.58.0–0.58.1, 0.59.0–0.59.3
- 0.60.0–0.60.4, 0.61.0, 0.62.0–0.62.3, 0.63.0–0.63.10, 0.64.0–0.64.11, 0.65.0–0.65.6, 0.66.0–0.66.2, 0.67.0, 0.68.0–0.68.1, 0.69.0, 0.70.0

</details>

<details>
<summary>Python App/SDK 220개 펼치기</summary>

- 0.26.4, 0.26.6–0.26.12, 0.26.15, 0.26.18, 0.27.0, 0.28.0–0.28.1, 0.29.0–0.29.11, 0.30.0–0.30.13, 0.31.0, 0.32.0–0.32.2, 0.33.0–0.33.1, 0.34.0–0.34.3, 0.35.0–0.35.1, 0.36.0–0.36.2, 0.37.0–0.37.1, 0.38.0–0.38.1
- 0.40.0, 0.41.0, 0.42.0, 0.43.0–0.43.1, 0.44.0, 0.45.0–0.45.1, 0.46.0, 0.47.0, 0.48.0, 0.49.0, 0.50.0, 0.51.0–0.51.2, 0.52.0–0.52.1, 0.53.0, 0.54.0–0.54.1, 0.55.0–0.55.1, 0.56.0–0.56.1, 0.57.0–0.57.1, 0.58.0–0.58.1, 0.59.0–0.59.3
- 0.60.0–0.60.4, 0.61.0, 0.62.0–0.62.3, 0.63.0–0.63.10, 0.64.0–0.64.11, 0.65.0–0.65.6, 0.66.0–0.66.2, 0.67.0, 0.68.0–0.68.1, 0.69.0, 0.70.0–0.70.1, 0.71.0, 0.72.0–0.72.2, 0.73.0–0.73.2, 0.74.0–0.74.5, 0.75.0–0.75.5, 0.76.0–0.76.1, 0.77.0–0.77.5, 0.78.0–0.78.5, 0.79.0
- 0.80.0–0.80.2, 0.81.0–0.81.2, 0.82.0, 0.83.0, 0.85.0–0.85.4, 0.86.0, 0.87.0–0.87.2, 0.89.0, 0.90.0, 0.91.0, 0.92.0, 0.93.0, 0.94.0, 0.95.0–0.95.1, 0.96.0, 0.97.0, 0.98.0, 0.99.0
- 0.100.0–0.100.3, 0.101.0–0.101.3, 0.102.0, 0.103.0, 0.104.0–0.104.3, 0.105.0–0.105.1, 0.106.0

</details>

<details>
<summary>Editor 배포판 12개 펼치기</summary>

- 0.126.0, 0.127.0, 0.128.0–0.128.1, 0.129.0–0.129.1, 0.130.0–0.130.3, 0.131.0, 0.132.0

</details>

### 재현과 근거

1. 위 5개 Stable JSON의 `Assets`에서 `Version`의 집합을 합친다. 정식 번호는 정규식 `^\d+\.\d+\.\d+$`로 고르고 RC 네 개를 따로 센다. `NotesMarkdown`이 있는 버전은 20개이고 그중 18개는 통합 이력과 겹친다. GH 원장의 Desktop 27개와 합치면 설명이 있는 버전은 29개다.
2. 통합 원장은 commit `09a6a47e43787ff36e751eae6c5015ce8d8b9d94`로 고정했다. `releases[].id`로 중복을 제거하고 `component`, `changes[].type`, `changes[].entries[].breaking`을 합산한다. 공식 JSON의 SHA-256은 `d7a259762c8c6b12e3a05e6cae90fc93b4a4814ea1338543a8783f01bba8bd17`이다. [고정 JSON 원본](https://raw.githubusercontent.com/griptape-ai/griptape-nodes-changelog/09a6a47e43787ff36e751eae6c5015ce8d8b9d94/changelog.json)
3. Windows 0.31.0 패키지는 Stable 원장의 Full 자산 SHA-256 `26939b3fa70cf9d355c05b2a86594177e5df6949aa7c5ec2c6f24794f0c748e3`와 로컬 캐시가 일치했다. `resources/app.asar` 해시는 `01749103f8e298d28bd0632a8cd7f57ec1a0aed09e2eeb7f4fcc1ec8208725d3`이다. ASAR의 `package.json`과 `.webpack/main/index.js`에서 현재 릴리스 안내와 구조화된 `changelog.releases`를 읽고 공개 JSON과 ID별 필드를 비교한다. 실행 중인 프로그램을 변경할 필요가 없다.
4. 옛 구성 버전은 각 Stable Full 패키지 URL에서 ZIP 끝 22바이트와 중앙 디렉터리 시작 최대 128 KiB를 범위 조회하고, `resources/engine-bundle/.version`, `.engine-version`, `.editor-version`이 있으면 그 파일만 읽었다. 현재 설치본은 같은 세 파일로 직접 대조했다. 기간 중 모든 OS의 패키지를 설치하거나 과거 릴리스의 HMB 버튼을 실행한 검사는 아니다.
5. GitHub 공개 `releases`와 `tags` API를 저장소별로 `per_page=100`으로 페이지 끝까지 읽는다. 정식 릴리스·숫자 태그·별칭을 구분한다. Standard 71개 게시물 중 1개는 Nightly, 태그 73개 중 2개는 별칭이다. Engine은 태그 4페이지(100·100·100·66)를 읽었다. Standard의 매니페스트 단독 기록은 위에 명시한 커밋까지 `git log --reverse -p -U0 <commit> -- griptape_nodes_library.json`에서 추가된 `library_version`을 중복 제거했다. 다른 배포 브랜치에서만 나온 태그는 태그 원장에서 보완했다. [Standard Releases API](https://api.github.com/repos/griptape-ai/griptape-nodes-library-standard/releases?per_page=100) · [Engine Tags API](https://api.github.com/repos/griptape-ai/griptape-nodes-engine/tags?per_page=100)
6. PyPI JSON의 `releases` 키에서 실제 파일이 하나 이상 있는 버전을 센다. 공식 통합 기록의 App·Editor와 PyPI에만 남은 패치 번호를 구별한다. Early Desktop 패키지, 당시 Standard 체크아웃, 공식 공지에 날짜가 없는 피드 항목의 정확한 게시일은 입증된 경우만 적었다. [App/SDK JSON](https://pypi.org/pypi/griptape-nodes/json) · [Editor JSON](https://pypi.org/pypi/griptape-nodes-editor-dist/json)
