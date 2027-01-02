# TOOLS.md

도구·장비별 호출 규칙과 특이사항을 모은다. 실제 IP·도메인·토큰·비밀값·개인 경로는 적지 않고 `<placeholder>`를 쓴다. 상세 절차는 링크한 정본을 따른다.

## 공통 도구

- **경로 표기**: 장비와 경로를 함께 적고 길면 `...`로 축약한다. 메뉴 위치는 접근 순서와 클릭 링크를 함께 준다.
- **슬래시 명령**: 사용자가 `/<명령>`을 보내면 추측하지 않고 `.agents/skills/<명령>/SKILL.md`를 먼저 읽는다(`/18` → `prevent`).
- **외부 CLI 헤드리스 호출**: SSH·파이프로 부를 때는 stdin을 닫고(`< NUL` 등) 외부 타임아웃을 걸며, 중단 시 프로세스 트리 잔여 0개를 확인한다. ([device-and-setup.md §1](.silent/rules/device-and-setup.md#1-장비-작업-방식) · [windows-headless](.agents/skills/windows-headless/SKILL.md))
- **desktop 앱 설정·경로**: 앱 설정은 설정 파일로 미리 맞춰 두고 사용자에게 화면 조작을 시키지 않는다. 확정 경로가 앱 기본 경로와 다르면 실행 전에 확정 경로로 바꾼다.
- **화면·포커스 비방해**: 사용 중에는 포커스·창·클립보드를 뺏지 않는 숨김 실행을 쓴다. `control-chat-ui`(로컬 MCP)와 `remote-mcp`는 잠금을 공유하지 않으므로 동시에 쓰지 않는다. ([device-and-setup.md §1](.silent/rules/device-and-setup.md#1-장비-작업-방식))
- **`remote-mcp`**: `desktop`의 `tools/silent-hub/remote-mcp/`가 여는 HTTPS MCP 브리지다. 허용 목록(`config.json`의 `actions`) 밖 호출은 `HTTP 403 action_not_allowed`이며, 주소·토큰은 문서·커밋·대화에 적지 않는다. ([remote-mcp 스킬](.agents/skills/remote-mcp/SKILL.md))
- **`Muse` 호출**: `remote-mcp`의 `muse_cli`(`status`·`threads`·`history`·`send`·`search` 등)를 먼저 쓰고, 미설치·인증 만료·미지원 하위 명령·오류처럼 불가할 때만 GUI 자동화 `muse_send`·`muse_read`로 폴백한다. ([muse-cli-api.md](docs/guides/muse-cli-api.md))
- **GitHub (`gh`)**: 이슈·PR·Actions 조회·등록은 `gh` CLI를 쓰고, 상태를 말하거나 추천·위임하기 전에 `gh api`·`gh pr view` 등으로 현재 실상태를 1회 확인한다. 저장소·PR 절차는 [git-and-repo.md](.silent/rules/git-and-repo.md) · [github-control](.agents/skills/github-control/SKILL.md) · [pr](.agents/skills/pr/SKILL.md)을 따른다.
- **비밀값 조회**: Bitwarden 비밀값이 없다고 판단하기 전에 `bw sync`로 동기화한 뒤 다시 조회한다. 스크립트는 `Get-SilentSecret.ps1`·`dotenv-secret` 로더를 먼저 쓰고 값을 콘솔·로그·채팅에 남기지 않는다. ([SECURITY.md](SECURITY.md) · [verification-and-security.md §5](.silent/rules/verification-and-security.md))

## 장비·플랫폼

- **정본 작업 경로**: 수정 정본은 `desktop`의 `~\silent_sdk`, 모든 에이전트는 자기 장비 `~/silent_sdk`에서만 작업한다. 없으면 클론하고 작업 전 `git fetch origin main`으로 최신화한다. ([team-member-guide.md §1](.silent/rules/team-member-guide.md))
- **장비명·모델 코드**: 장비명은 모델명 우선(`550xda`, `ct1102`, `ki1100`, `gmk87`), 없으면 역할·종류(`pi4-display`, `ds218plus`)이며 영문 소문자·숫자·하이픈만 쓴다. `sm-t330`(Galaxy Tab 4 8.0)·`sm-a256n`(Galaxy A25 5G)처럼 모델 코드를 장비명·폴더명으로 쓰고, 추정이면 README에 미확인으로 명시한다. ([device-and-setup.md](.silent/rules/device-and-setup.md))
- **주소·Tailscale 별칭**: IP 대신 호스트명(`<hostname>`, `<hostname>.local`, Tailscale MagicDNS `<hostname>.<tailnet>.ts.net`)을 기본으로 쓰고, SSH `Host` 별칭은 대소문자를 구분하므로 영문 소문자·숫자·하이픈만 쓴다. Tailscale 계정·초대·기기 등록·콘솔 상태는 [tailscale.md](.silent/rules/tailscale.md)를 따르고, 접속은 내부망 우선·실패 시 Tailscale이다. ([coding-and-logging.md §2](.silent/rules/coding-and-logging.md))
- **PowerShell·BOM·인코딩**: 한글 리터럴이 있는 `.ps1`은 UTF-8 BOM으로 저장하고(훅 검사) 한글 인자는 UTF-8 파일로 전달한다. `desktop` 한글 파일은 PowerShell 텍스트 명령(`Add-Content`·`Set-Content` 등)으로 쓰지 말고 UTF-8 파일 전송이나 바이트 쓰기로만 수정하며 수정 후 깨진 글자 0개를 확인한다. 탐색기 더블클릭용 `.ps1`에는 같은 이름의 `.bat` 래퍼와 마지막 줄 `pause`를 둔다. ([coding-and-logging.md §4](.silent/rules/coding-and-logging.md))
- **Android (`adb`·`scrcpy`)**: 안드로이드 기기를 찾을 때는 USB 연결과 무선 디버깅(`adb mdns services`)을 둘 다 확인한 뒤에야 사용자에게 연결을 요청한다. 폰 화면 확인·제어는 `scrcpy`(`tools/silent-hub/scrcpy/connect-scrcpy.ps1`)를 쓰고, 장비 온보딩은 USB 디버깅 연결까지만 사용자에게 요청하고 무선 디버깅·Tailscale·무선 전환은 에이전트가 수행한다. ([device-and-setup.md](.silent/rules/device-and-setup.md))
- **장비별 동기화**: 클라우드·VM 작업 후 로컬 장비 정본 동기화 규칙은 각 장비 `AGENTS.md`를 따른다(예: [muse.md](.silent/rules/agents/muse.md)).
