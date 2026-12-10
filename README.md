# HMB GP Production

Team **v1.0.61**는 Griptape Desktop **0.32.0과 0.33.0**을 지원하는 HMB 노드 라이브러리입니다.

- Super Wings RULESETS v9.3과 샷별 Sound Library 구간을 지원합니다. Prompt 창의 하단 크기 조절과 스크롤바 표시를 수정했습니다.
- Kling HDR은 영상 스트림과 색 정보를 보존해 MOV로 저장합니다. 공급자가 종료한 429 작업의 원인을 표시하고, 실제 저장 실패는 같은 작업 ID로 복구할 수 있습니다.
- Reset 상태는 연결 결과에 따라 구분합니다. Only에서 바인딩 가능한 샷을 확인할 수 있고, HMB Flow에서 활성 노드가 없는 샷은 회색으로 표시합니다.
- Seedance와 Kling의 결과는 로컬에서 변환·검증한 뒤 완성 MOV를 공유 폴더에 저장합니다. 공유 저장에 실패하면 기존 작업의 저장을 다시 시도할 수 있습니다.
- 시트 순서가 바뀌면 음원 구간에 연결된 참조 번호가 함께 바뀝니다. 인용한 화면 글자는 보존합니다. Kling 실행 길이는 Agent와 영상 요청에 동일하게 전달하며, 검증된 Depth는 Mask를 선택 해제해도 공간 정렬에 계속 사용됩니다.
- Griptape 엔진보다 낮은 HTTPX와 Pydantic AI를 설치하던 의존성 고정을 수정했습니다. HMB 관리형 편집기에서 라이브러리 상태, 초기화와 재시작 안내를 한국어로 표시합니다.

## 샷 실행과 재시도

- 사운드·이미지·비디오 피커가 현재 샷의 선택을 Prompt에 제공합니다. Prompt 앞에 있는 분석기는 Prompt로, 뒤에 있는 분석기는 `To Agent`로 결과를 전달합니다. 사용 중인 분석 원본을 바꾸면 해당 분석을 마친 뒤 다음 단계로 넘어갑니다.
- 샷 번호의 초록 체크는 자체 검사와 다음 단계의 수신 확인이 모두 끝나면 켜집니다. Prompt가 같은 샷의 선택과 순서를 읽고 문서를 구성하면 각 피커에 체크를 줍니다. Agent가 최신 문서를 받으면 Prompt에, Generator가 실제 입력과 Agent의 최종 지시문을 대조하면 Agent에 체크를 줍니다.
- 앞쪽 분석기는 Prompt가 분석 필드를 적용하면, 뒤쪽 분석기는 Agent가 선택한 분석 입력을 받으면 체크됩니다. Finish Look은 Generator가 같은 샷의 룩을 읽으면 체크됩니다. Generator는 해당 작업의 결과 영상을 받아 검증하고 저장한 뒤, Color LUT는 해당 샷의 웹 게시가 확인된 뒤 체크됩니다.
- 이미지 선택이나 순서를 바꾸면 해당 샷의 Prompt, Agent, Generator가 다시 확인 대상이 됩니다. VideoPicker와 Sound의 완료 상태는 유지됩니다. 영상을 바꾸거나 재분석하면 그 분석 결과를 사용하는 단계가 다시 확인 대상이 됩니다.
- Agent에서 샷을 실행하면 현재 Prompt와 뒤쪽 분석기의 결과를 읽습니다. Agent 단독 실행으로 영상 렌더가 접수되지는 않습니다. Generator에서 실행을 누른 샷만 렌더하며, 그 샷의 입력이 바뀌었으면 Agent가 다시 분석합니다. 나머지 샷은 각자의 편집·렌더 상태를 유지합니다.
- 480p Draft가 완료되면 `1080p Final`과 `4K Final`이 나타납니다. 해상도를 누르면 `준비 중…`을 표시하고 해당 Draft의 제출 조건을 확인합니다. 설정이나 해상도를 바꾸면 일반 실행이 열리고, 원래 샷 입력과 Draft 설정으로 돌아오면 사용 가능한 기존 Draft의 Final 버튼이 다시 표시됩니다. Only 모드에서 탐색기로 원본을 덮어썼다면 해당 파일을 다시 선택하세요.
- 브로커 연결이 끊기면 같은 작업 ID를 먼저 조회합니다. 최종 실패가 확인되면 사유를 표시하고 종료합니다.
- 새 브로커에서는 480p Draft 생성 후 13일이 되기 전까지 Final을 신청할 수 있습니다. 원본별 만료 시각을 우선하며, 기간 확장을 지원하지 않는 브로커에서는 기존 7일을 적용합니다.

## 영상 렌더러 코드

저장된 워크플로의 `HMBSeedanceGeneration` 노드 식별자와 공용 화면을 그대로 사용합니다. Kling은 `_hmb_kling_generation.py`와 `_hmb_kling_native.py`에서 생성과 복구를 담당합니다. Seedance의 BytePlus 실행은 `_hmb_seedance_managed.py`에 있으며, 기존 Seedance 전용 FN AI Broker 경로는 기존 노드에서 호출합니다.

새 모델은 별도 모듈에서 공급자 요청, 작업 ID, 상태 변환과 복구를 구현하고 공용 노드에 모델별 실행·조회 경로를 명시적으로 연결합니다. 기본 Griptape 작업 연결과 검증된 MOV 저장은 공용 함수를 재사용합니다. 모델 변경 후 조회에서 다른 모델의 작업 ID가 사용되지 않는지 회귀 검사에 포함합니다.

## 팀원용 최초 설치

1. 팀 PC 관리자는 Griptape Desktop을 열기 전에 `tools/Set-GriptapeUpdateHold.ps1`을 실행합니다. 이미 내려받은 대기 패키지는 시작 캐시 밖에 보관합니다. [팀 PC 설정](docs/GRIPTAPE_UPGRADE_ROLLOUT.md#team-pc-설정과-업데이트)
2. Griptape Desktop 0.32.0 또는 0.33.0과 Standard 라이브러리를 준비합니다. Griptape에서 HMB Git 라이브러리를 등록한 뒤 작업을 저장하고 Griptape를 완전히 종료·재시작합니다.
3. 재시작 후 통합 헤더, 연결 관리, 로동마트 및 ‘로동 작업 계속’ 이미지가 표시되는지 확인합니다. 운영 서버를 사용하는 기능에는 팀원 본인의 인증이 필요합니다.

## 팀 PC 업데이트 안내

설치된 HMB Git 라이브러리는 Griptape의 **Git Update/Override**로 갱신합니다. 현재 작업을 저장하고 갱신한 뒤 Griptape를 완전히 종료·재시작합니다. 기존 저장본을 열어 샷 바인딩과 이미지·비디오 연결을 확인합니다.

Team 업데이트는 Git으로 배포합니다. GitHub Releases의 기존 v1.0.31은 마지막 Runtime ZIP입니다.

팀 PC는 Griptape의 공식 자동 업데이트를 계속 보류합니다. Team v1.0.61이 설치되고 해당 `main` 커밋의 배포 감사가 통과하면 HMB 업데이트 도구가 검증된 공식 Desktop 0.33.0을 제안합니다. 설치 확인을 누르면 해당 패키지만 다운로드하고 SHA-256을 대조해 설치합니다.

관리자가 해당 릴리스의 승인 파일과 고정 해시를 배치한 Team PC에서는 HMB의 Git Update가 성공한 뒤 승인된 Griptape 설치 안내가 뜹니다. 예를 선택하고 작업을 저장한 뒤 15분 안에 Quit하면 공식 패키지를 검증하고 설치합니다. Local 검증 PC는 Griptape 공식 업데이트를 사용합니다. [Team PC 설정과 업데이트](docs/GRIPTAPE_UPGRADE_ROLLOUT.md#team-pc-설정과-업데이트)

자세한 배포 절차와 확인 범위는 [Griptape Desktop 업데이트 검증](docs/GRIPTAPE_UPGRADE_ROLLOUT.md)에 있습니다.
