# 6. 서비스 · 대시보드 · 봇 · API · 알림 (16개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## Obsidian

- Setup: [scripts/setup-obsidian.ps1](../scripts/setup-obsidian.ps1) (desktop 전용. [Obsidian](https://obsidian.md) 앱을 공식 GitHub 릴리스([obsidian-releases](https://github.com/obsidianmd/obsidian-releases))의 per-user EXE로 설치하고, 공식 스킬 묶음 [obsidian-skills](https://github.com/obsidianmd/obsidian-skills)를 `npx skills add obsidianmd/obsidian-skills -a '*' -y`(프로젝트 범위)로 저장소 `.agents\skills`에 설치. Node.js 설치 뒤에 실행)
  - 다시 실행 시: 앱과 스킬 7개가 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 텔레메트리: 앱은 텔레메트리를 수집하지 않음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 마크다운 메모 앱. 메모는 내 컴퓨터 폴더에 `.md` 파일로 저장되고, 이 폴더를 볼트(vault)라고 함. 볼트(vault)는 설치 단계에서 만들지 않으므로 첫 실행 때 직접 만들어야 함
- 스킬 7개: defuddle, json-canvas, knap, obsidian-bases, obsidian-cli, obsidian-headless, obsidian-markdown
- `obsidian` CLI는 앱이 실행 중일 때만 동작함. obsidian-markdown, obsidian-bases, json-canvas 스킬은 파일 문법 안내라 앱 없이 바로 쓸 수 있음
- 업데이트: 앱은 자체 업데이트. 스킬은 저장소 `.agents\skills` 아래 스킬 폴더 중 하나를 지우고 이 단계를 다시 실행


## Discord

- Setup: [scripts/setup-discord.ps1](../scripts/setup-discord.ps1) (desktop 전용. [Discord](https://discord.com) 앱을 공식 배포 경로(`discord.com`)의 설치 파일로 사용자 단위 설치하고 코드 서명을 확인함. 계정 가입·로그인은 사용자가 함)
  - 다시 실행 시: `%LOCALAPPDATA%\Discord` 아래 `Discord.exe`가 있고 자동 실행 항목이 없으면 건너뜀. 자동 실행(HKCU Run `Discord`) 항목이 있으면 제거함
  - 상태만 확인: `setup-discord.ps1 -CheckOnly`는 설치·변경 없이 설치와 자동 실행 상태만 보고함
- 에이전트 단체채팅 봇 브리지는 [`tools/silent-hub/agent-bridge/discord/`](../../../tools/silent-hub/agent-bridge/discord/README.md)에 있음. 봇 생성·토큰·초대·허용 목록 설정 순서는 그 README를 봄
- Copilot CLI 봇: `agent-bridge`의 `copilot` 프로필로 추가하며, 앱·토큰 등록 전에는 offline이다. 멘션·답글·DM에만 응답하고 `MESSAGE_CONTENT` 인텐트는 켜지 않는다. 설정 순서는 그 README의 "Copilot 추가 (멘션 전용)"을 따름
- 업데이트: 앱은 자체 업데이트함


## Aside

- Setup: [scripts/setup-aside.ps1](../scripts/setup-aside.ps1) (desktop 전용. [Aside](https://aside.com) AI 브라우저를 공식 다운로드 API(`aside.com`)의 설치 파일로 설치하고 코드 서명을 확인함. CLI도 함께 설치하고 Aside 개선 돕기(analytics)는 끄며, 기본 목록에 없는 DuckDuckGo 검색엔진을 추가함(Aside가 켜져 있으면 건너뜀). 계정 가입·로그인은 사용자가 함)
  - 다시 실행 시: `Aside.exe`가 있으면 건너뜀
  - 상태만 확인: `setup-aside.ps1 -CheckOnly`는 설치·변경 없이 설치 상태만 보고함
- 브라우저 잡일을 Aside 에이전트에게 넘기면 Muse 토큰 대신 Aside 크레딧을 씀. 무료 플랜은 주 125크레딧이고 작업당 소모는 공식 수치 비공개
- CLI는 `aside` 명령으로 쓰고, MCP는 `aside mcp`로 연결함. 에이전트용 `aside-browser` 스킬도 함께 설치함
- 업데이트: 앱은 자체 업데이트함

## PhoneBox Server (폰 대시보드 서버)

- Setup: [scripts/setup-phonebox-server.ps1](../scripts/setup-phonebox-server.ps1) (공식 설치 스크립트 `ersinkoc/phonebox`를 일반 사용자 권한으로 실행해 설치하고 `config.json`의 `lan.enabled=true`, 날씨 위례, ping 비움, provider `nous`를 보장. 방화벽 규칙 `PhoneBox LAN`(TCP 8766, LocalSubnet)과 포트 예약 8765-8766을 함께 잡음. 폰 페어링은 하지 않음)
  - 다시 실행 시: `PhoneBoxAgent.exe`, `lan.enabled=true`, 날씨·ping·provider 설정, 방화벽 규칙과 포트 예약이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 설정 페이지: `http://localhost:8765`. 기기 페어링은 설정 페이지에서 함
- 공식 설치 스크립트는 관리자 권한 실행을 거부하므로, 모듈이 제한된 예약 작업으로 일반 권한에서 실행함
- 설정 백업: [phonebox/config.json](../phonebox/config.json) (토큰·페어링 정보 제거). 설치·재실행 때 모듈이 이 백업의 페이지 구성·표시 설정·날씨·ping·provider를 현재 설정에 적용하고, 토큰과 페어링 정보는 건드리지 않음


## PhoneBox NAS Tunnel (NAS PhoneBox 관리자 페이지 터널)

- Setup: [scripts/setup-phonebox-nas-tunnel.ps1](../scripts/setup-phonebox-nas-tunnel.ps1) (NAS PhoneBox 관리자 페이지를 `http://localhost:8770`으로 열 수 있게 SSH 터널 예약 작업 `PhoneBox NAS Tunnel`을 보장. 재연결 래퍼 [scripts/run-phonebox-nas-tunnel.ps1](../scripts/run-phonebox-nas-tunnel.ps1)가 `ssh.exe -N -L 8770:127.0.0.1:8770 silent_nas`를 돌리고, ssh가 끝나면 5초 뒤 다시 띄움. conhost가 자식 종료 코드를 버려 작업 스케줄러 재시작이 걸리지 않으므로 래퍼가 대신 복구함. 로그인 시 시작, 창 없음, 종료 기록은 `%LOCALAPPDATA%\silent-sdk\phonebox-nas-tunnel.log`)
  - 다시 실행 시: 예약 작업 설정(실행 파일·래퍼 인자·로그인 트리거·재시작), 실행 상태, `127.0.0.1:8770` 수신과 `http://localhost:8770` 응답 200이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 복구
- 전제: `~/.ssh/config`에 `Host silent_nas`가 있어야 함. 없으면 모듈이 오류로 멈추고 NAS 접속 정보는 만들지 않음
- NAS 쪽 PhoneBox 관리자 포트는 8770이며 NAS localhost에서만 받으므로, 내부망 주소로 직접 열지 않고 이 터널로만 엶


## Win-CodexBar + Nous 사용량 카드

- Setup: [scripts/setup-win-codexbar.ps1](../scripts/setup-win-codexbar.ps1) ([Win-CodexBar](https://github.com/nesszer/Win-CodexBar)의 최신 공식 GitHub 릴리스 설치 파일을 SHA-256 확인 후 `%LOCALAPPDATA%\Programs\CodexBar`에 설치. `HERMES_HOME`을 `%LOCALAPPDATA%\hermes`로 설정하고 Win-CodexBar의 `nous` provider를 켠 뒤 PhoneBox의 AI 쿼터 위젯 providers 목록에 `nous` 추가)
  - 다시 실행 시: Win-CodexBar 실행 파일, 사용자 `HERMES_HOME`, Win-CodexBar `nous` provider 활성 상태, 기존 PhoneBox AI 쿼터 위젯의 유효 providers 목록(위젯 값이 없으면 전역 `codexBar.providers`)에 `nous`가 모두 있으면 건너뜀. 빠진 부분만 복구
- PhoneBox 설정을 바꿀 때는 변경 대상 provider 목록만 `config.json.ai-quotas-backup-<시각>.json`으로 백업함. API 키나 토큰은 백업에 포함하지 않음
- `HERMES_HOME`은 새 터미널과 앱부터 적용됨


## Slack Hermes (Hermes 봇 Slack 연결)

  - 다시 실행 시: 예약 작업 설정과 자동 compact 작업, 게이트웨이 실행 상태, `.env` 토큰 키 이름이 모두 맞고 Hermes 로그인 항목이 없으면 건너뜀. Hermes 업데이트가 로그인 항목을 되돌렸으면 백업하고 지움. Hermes 게이트웨이 런처가 없으면 건너뜀
- 채널에서 `/invite @Hermes_Bot`으로 봇을 초대해야 응답함

## silent-hub (백그라운드 서비스 트레이 표시)

- Setup: [scripts/setup-silent-hub.ps1](../scripts/setup-silent-hub.ps1) (로그온 때 자동 시작하는 백그라운드 서비스 상태를 트레이 신호등 점으로 표시. 예약 작업 `silent-hub`가 `tools/silent-hub/platform-windows/tray-status.ps1`을 창 없이 실행. 메뉴에는 실행 중 개수 요약 1줄과 이상(중지·포트 무응답) 항목 경고만 나오고 중지된 항목은 클릭해 재시작. 서비스별 상세는 TUI·웹에서 확인)
  - 다시 실행 시: 예약 작업 설정과 실행 상태가 모두 있으면 건너뜀
- 검증 폴링 간격은 `tools/silent-hub/tray-config.json`의 `pollSeconds`(기본 60, 0이면 끔)로 바꿈
- 아이폰 모니터 페이지: 같은 와이파이 아이폰에서 서비스 목록을 보고 켜기/끄기 가능. 트레이 메뉴 `Copy iPhone monitor URL`로 토큰 포함 주소를 복사. 포트 8777, 방화벽은 같은 서브넷만 허용(셋업 모듈이 규칙 추가, 관리자 권한 필요)

## remote-mcp (원격 실행 브리지 상시 기동)

- Setup: [scripts/setup-pickle-remote-bridge.ps1](../scripts/setup-pickle-remote-bridge.ps1) (예약 작업 `remote-bridge`를 등록·활성화해 로그온 때 `tools/silent-hub/remote-mcp/run.ps1`을 창 없이 실행. 실패하면 1분 간격으로 다시 시작)
  - 다시 실행 시: 예약 작업 설정·실행 상태·포트 수신이 모두 있으면 건너뜀. 수동 기동 프로세스가 포트를 잡고 있으면 중복 기동하지 않고 알림
- 재시작은 `tools/silent-hub/remote-mcp/restart-bridge.ps1` (분리 실행 뒤 예약 작업으로 다시 띄움)
- 방화벽 규칙과 `config.json`의 `host` 값은 이 셋업 범위 밖이라 장비에서 따로 맞춘다

## Happy CLI (아이폰 원격 제어)

- Setup: [scripts/setup-happy-cli.ps1](../scripts/setup-happy-cli.ps1) (Happy CLI 설치, 로그인 시 데몬 자동시작 등록. 전체 셋업에서는 페어링을 건너뜀)
  - 페어링만 따로:

    ```powershell
    powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\devices\desktop\scripts\setup-happy-cli.ps1" -PairOnly
    ```
  - 다시 실행 시: 이미 설치·페어링돼 있으면 건너뜀

## Vaaya CLI

- Setup: [scripts/setup-vaaya-cli.ps1](../scripts/setup-vaaya-cli.ps1) (Vaaya CLI 설치. 계정·API 키는 설정하지 않음)
  - 무료 LLM API: https://vaaya.ai/free-llm-api
  - 다시 실행 시: 이미 설치돼 있으면 건너뜀

## Codyssey Claude

- Setup: [scripts/setup-codyssey-claude.ps1](../scripts/setup-codyssey-claude.ps1) (`~/.claude/settings.json`의 `env`를 Codyssey 공개 API로 설정: `ANTHROPIC_BASE_URL=https://copa.codyssey.kr`, `ANTHROPIC_MODEL=claude-opus-4-8`, `ANTHROPIC_SMALL_FAST_MODEL=claude-haiku-4`. 다른 키는 그대로 둠)
  - 기존 `ANTHROPIC_API_KEY`가 유효하면(HTTP 200) 다시 입력하지 않고, 없거나 무효(401/403)면 터미널에서 키를 입력받음 (화면에 표시되지 않음)
  - `ANTHROPIC_DEFAULT_*` 모델도 직접 API 모델(`claude-opus-4-8`, `claude-sonnet-4-5`, `claude-haiku-4`)로 맞춤
  - `~/.claude`가 없으면 건너뜀 (Claude Code 먼저 설치)
  - `setup-codyssey-proxy` 다음에 실행되어 프록시 설정을 직접 연결로 덮어씀 (프록시는 OpenAI 도구용으로 남음)
  - 다시 실행 시: 키가 유효하고 `env` 값이 모두 같으면 건너뜀

<!--
## FreeLLM API

- 전체 셋업에서 비활성화됨. FreeLLMAPI는 NAS에서 운영함

- Setup: 삭제된 `setup-freellm-api.ps1` (FreeLLM API Docker Compose 설치, `devices/desktop/docker/freellmapi`에 저장)
  - Docker Desktop이 없으면 건너뜀 (setup-docker 먼저 실행)
  - 저장소를 clone/update하고 `.env`에 `ENCRYPTION_KEY`를 생성 (값은 출력하지 않음)
  - `docker compose up -d`로 컨테이너 실행 후 `http://localhost:3001/api/ping` 준비 대기
  - 재실행 시: 이미 실행 중이면 건너뜀
  - 설치 후 수동 작업: 첫 계정 생성, 프로바이더 키 추가, 통합 키 복사, `FREELLMAPI_API_KEY` 설정, `npx freellmapi setup-claude --url http://localhost:3001 --dry-run` 확인 후 적용
-->

## OpenUltron

- 전체 셋업 마지막 단계로 실행됨. 음성 비서이며 두뇌는 NAS(ds218plus) OmniRoute의 Vaaya 모델을 씀 (2026-12-27 desktop에서 이전)
- 음성 처리 장치 (2026-12-26 실측): 한국어 패치 적용. 웨이크워드는 다국어 `tiny` CPU int8로 "울트론"을 감지하고, 음성 인식은 다국어 `base`를 GPU 우선으로 패치함 (셋업이 NVIDIA GPU가 있을 때 `nvidia-cublas-cu12` 약 600MB 설치, 시험 전사 실패 시 CPU 자동 복귀). GTX 1060에서 4.61초 음성 전사 CPU 0.763초에서 GPU 0.220초로 약 3.5배 빨랐음. 합성 한국어 문장 시험에서 웨이크워드 감지와 인식("울트롬, 오늘 날씨 어때? 계산기 열어줘.", GPU 0.284초)을 확인함. 음성 합성은 Edge 한국어 음성 `ko-KR-InJoonNeural`이라 로컬 GPU를 쓰지 않음
- Setup: [scripts/setup-openultron.ps1](../scripts/setup-openultron.ps1) ([OpenUltron](https://github.com/codeWithNitish01/OpenUltron)을 `%USERPROFILE%\OpenUltron`에 받고 검증한 커밋으로 고정, `uv sync`와 frontend `npm install`까지 재현)
  - git·uv·node·npx가 없으면 건너뜀 (앞 단계 먼저 실행)
  - 두뇌 연결 설정은 `%USERPROFILE%\.openjarvis\cloud-keys.env`에 보장함 (provider·주소·모델 고정값, API 키는 기존 값 유지하고 비어 있으면 OmniRoute 발급 키로 채움)
  - 서버 예약 작업 `OpenUltron Server`는 트리거 없이 등록만 함. 자동 시작은 기본 꺼짐이며 수동으로 시작하거나 `Start Ultron.cmd`로 orb·트레이 앱을 켬. 서버는 사용자 세션(`Interactive`)에서 실행함. 앱·웹 열기와 창 찾기가 실제 화면에서 동작해야 하기 때문이며, 로그인 전에는 시작되지 않음
  - 셋업이 서버를 켜거나 끄지 않음. 주소는 `http://127.0.0.1:8000`으로 desktop 안에서만 열림
  - 텔레메트리 upstream 전송은 꺼져 있고 로컬 기록만 남음
  - 기존 시험 설치(`silent_sdk\tmp\OpenUltron`, 예약 작업 `OpenUltron Test Server`)는 모듈이 건드리지 않음. 새 설치로 옮길 때 수동으로 정리
## GLaSSIST (HA 음성 위성)

- 구성: 음성·오버레이·알람 소리를 모두 GLaSSIST가 맡습니다. 3.14.0부터 ESPHome 모드에서 `media_player` 엔티티를 노출해 Assist Tools 알람 소리를 직접 냅니다. 파이프라인은 `FreeLLMAPI + ElevenLabs`입니다.
- Setup: [scripts/setup-glassist.ps1](../scripts/setup-glassist.ps1) (GLaSSIST 3.14.0을 `%LOCALAPPDATA%\GLaSSIST`에 조용히 설치하고 ESPHome 모드 포트 6054, 애니메이션 포트 8766, 웨이크워드 `ok_nabu`, 업데이트 확인 OFF를 보장합니다. 방화벽 규칙 `GLaSSIST ESPHome 6054`와 로그인 자동 시작(HKCU Run)도 보장합니다)
  - 다시 실행 시: 설치 버전·설정이 같으면 건너뜁니다. 버전이 목표보다 낮으면 조용히 업그레이드하고, 실행 중이었으면 앱을 다시 띄웁니다(SSH 세션에서는 띄우지 않음). `.env`의 보장 키만 맞추고 토큰 등 나머지는 그대로 둡니다
  - 상태만 확인: `setup-glassist.ps1 -CheckOnly`
  - 텔레메트리·광고는 없고, 업데이트 확인은 `HA_UPDATE_CHECK=false`로 끕니다
- HA 쪽 등록(ESPHome 기기 추가, 파이프라인 지정, Assist Tools 플레이어 지정)은 HA 화면에서 한 번 해야 합니다.

## Windows Skydive (컴퓨터 제어 MCP)

- 설치: `setup-skydive.ps1`이 고정 버전 v0.2.3을 해시 검증해 `%USERPROFILE%\Skydive`에 설치하고, Tailscale 어댑터 GUID를 조회해 `settings.json` 바인딩(포트 8766)을 보장한다. 재실행 시 SKIP한다.
- 실행: 로그온 자동 시작(HKCU Run 키)을 보장하며, 앱이 켜지면 저장된 설정으로 서버가 시작된다. Esc로 서버를 멈출 수 있다.
- 접속: Tailscale 주소의 `/mcp`에 Bearer 토큰 인증으로 붙는다. 토큰은 `%LOCALAPPDATA%\GUI-Owl-MCP\hermes-token.txt`에 자동 생성되며 저장소에 넣지 않는다.
- 용도: 에이전트가 화면 스크린샷을 보고 승인 시 클릭·입력한다. 활동 로그는 로컬에만 남는다.

## 텔레그램 알림

- Setup: [scripts/notify-telegram.ps1](../scripts/notify-telegram.ps1) (공용 [`tools/silent-hub/agent-bridge/telegram/telegram_bridge.py`](../../../tools/silent-hub/agent-bridge/telegram/README.md) `--send` 래퍼)
  - 메시지 형식: `[<호스트>][<에이전트>] <내용>` (4096자를 넘으면 자름)
  - 설정: 우선순위 ① Bitwarden 항목 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (`tools/bw-session`) → ② `.env` 파일
  - `getUpdates` 폴링은 `silent-oracle-1` 1곳에서만 실행 (중복 폴링 시 409 충돌)
  - 전송에 실패해도 경고만 남기고 종료 코드 0을 돌려줌 (알림이 작업을 막지 않게)
  - 다시 실행 시: 해당 없음 (보낼 때마다 실행)

```powershell
.\scripts\notify-telegram.ps1 -Text "setup finished" -Agent opencode
```
