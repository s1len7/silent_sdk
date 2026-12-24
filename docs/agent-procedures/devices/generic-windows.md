# generic-windows 전용 상세 절차 (how)

> 이 문서는 [devices/generic-windows/AGENTS.md](../../../devices/generic-windows/AGENTS.md)의 how 원문이다. 본문에는 what만 남기고, 해당 업무를 할 때만 이 문서를 연다. 충돌하면 AGENTS.md를 따른다.

---

> 이 파일의 규칙은 [desktop 규칙](../desktop/AGENTS.md)과 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (둘 다 함께 읽고 따를 것)

## generic-windows 전용

- 대상: Windows 10 이상 임의 장비 (사용 사례: 빌려 쓰는 PC, 잠깐 쓰는 장비, 저사양 장비의 최소 설치, 내 장비의 최소 설치), Windows PowerShell 5.1
- 기본은 사용자 범위 설치를 우선하고 도구에 필요한 최소한만 설정할 것. 관리자 권한이 필요한 기능(예: RDP)은 권한이 가능한 장비에서만 적용하고, 불가능하면 실패가 아니라 SKIP으로 끝낼 것 (레지스트리 등 시스템 설정을 건드리기 전에 에디션·권한부터 검사)
- Windows 공통 스크립트(git/vscode/rdp/winget/nodejs/opencode)는 `devices/generic-windows/scripts/`에, 로깅 `lib-log.ps1`은 `devices/_shared/`에 두고 desktop·titan-s260·thinkpad-s2-2g도 이 파일을 사용 (수정은 사용자 확인 후 진행)
- Windows 장비 공용 기능 스크립트는 `devices/generic-windows/scripts/setup-<기능>.ps1`에 두고 desktop 등 각 장비 전체 셋업이 호출하는 구조로 할 것. 장비 차이는 매개변수로 분기하고, desktop 전용 기능만 desktop 스크립트에 둘 것
- 새 모듈은 `devices/generic-windows/setup.ps1`에 순서대로 추가하고, `devices/generic-windows/README.md`에도 해당 기능 섹션을 추가할 것
- `.ps1` 파일은 ASCII만 사용할 것 (주석 포함). `irm | iex` 및 BOM 없는 실행(PowerShell 5.1) 때문
- desktop 형식 따름: `$ErrorActionPreference = 'Stop'`, TLS 1.2, 이미 설정돼 있으면 `$global:SetupStepSkipped = $true` 후 `return`, 설치 로그는 `$env:SILENT_SDK_LOG_DIR` 또는 `$env:TEMP`에 기록
- 사용자 범위 설치 우선. PATH/프로필 변경이 필요하면 사용자에게 확인할 것
- 최소 도구: git, Visual Studio Code, OpenCode CLI
- 다른 장비 폴더는 수정하지 말 것

- `irm | iex`로 받아 실행되는 진입점 `setup.ps1`과 부트스트랩이 원격으로 읽는 모듈은 BOM 없이 ASCII만 사용할 것 (주석도 영어). 나머지 `.ps1` 주석은 루트 규칙대로 한글로 쓸 것
