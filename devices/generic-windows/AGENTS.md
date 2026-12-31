> 이 파일의 규칙은 [desktop 규칙](../desktop/AGENTS.md)과 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (둘 다 함께 읽고 따를 것)

## generic-windows 전용

- 대상: Windows 10 이상 임의 장비 (임시·저사양·최소 설치용), Windows PowerShell 5.1. core 프로필만 예외로 명령 프롬프트 전용 `setup.cmd`를 씀 (PowerShell이 열리지 않는 장비용, lite 아래 단계).
- 기본은 **사용자 범위 설치 우선**. 관리자 권한 기능(예: RDP)은 에디션·권한을 먼저 검사해 불가능하면 실패가 아니라 `SKIP`으로 끝낸다. PATH/프로필 변경은 사용자에게 확인한다.
- 공용 기능 스크립트(`git`/`vscode`/`rdp`/`winget`/`nodejs`/`opencode`)는 `devices/generic-windows/scripts/`에, `silent-log.ps1`은 `tools/silent-log/`에 둔다. `desktop`·`titan-s260`·`thinkpad-s2-2g`도 호출하므로 수정 전 사용자 확인이 필요하며, 장비 차이는 매개변수로 분기한다.
- `irm | iex` 진입점 `setup.ps1`과 부트스트랩이 원격으로 읽는 모듈은 **BOM 없는 ASCII만 사용**한다(주석도 영어). 나머지 `.ps1` 주석은 루트 규칙대로 한글. core `setup.cmd`는 예외로 UTF-8이며 첫 줄에서 `chcp 65001`을 걸고, 한글은 탐색기 메뉴 이름에만 쓴다.
- 최소 도구: `git`, Zed(core·lite) 또는 Visual Studio Code(standard 이상), OpenCode CLI. 다른 장비 폴더는 수정하지 않는다.
- 공통 스크립트 작성 기준은 [ps-setup-module](../../.agents/skills/device-setup/references/ps-setup-module.md)을 따른다.
