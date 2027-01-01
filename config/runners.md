# 원샷 러너 · 진입점 정본 대장

`tools/`와 `devices/`에서 사람이 직접 실행하거나 예약 작업·서비스·cron이 부르는 원샷 러너와 진입점의 정본 목록이다.

- **원샷 러너**: 긴 명령을 대신해 한 번 실행하는 래퍼(`run.bat`·`run.sh`·`*.cmd`·`*.ps1`)와 CLI 진입점.
- **진입점**: 장비 전체 셋업을 시작하는 `setup.*`, 공용 모듈 실행기(`run_modules.sh`), 작업 스케줄러·cron·systemd가 부르는 실행 파일.
- **멱등성 표기**: bash 셋업 모듈은 이미 설정돼 있으면 **`SKIP_EXIT=3`(종료 코드 3)**으로 끝난다. 진입점은 실패한 모듈 뒤에도 계속 실행하고 `OK`/`SKIP`/`FAIL`을 요약한다. PowerShell 셋업 모듈은 `$global:SetupStepSkipped = $true` 후 `return`으로 건너뛴다. 계약 정본은 [setup-idempotency-contract.md](../docs/guides/setup-idempotency-contract.md)다.
- **로그 경로**: 저장소 기준 상대 경로는 저장소 루트 기준, `tmp/`는 git 추적 제외 폴더, `logs/`는 장비 셋업 실행마다 시각 폴더를 만드는 저장소 안 로그 폴더다.
- 수집 기준: `main` @ `134e0e7` (2027-01-02). 아래 표에 **85개 `tools/` 진입점 + 30개 `devices/` 진입점, 모두 115개**를 적는다. 장비별 개별 설치 모듈(`devices/*/scripts/setup_*.sh`·`setup-*.ps1`)은 진입점이 순서대로 부르는 모듈이라 표에 따로 나열하지 않았고, 장치별 모듈 수와 SKIP 지원 현황은 계약 문서 §2에서 확인한다.

## 요약

| 구분 | 개수 | 멱등성 · SKIP |
| --- | ---: | --- |
| `tools/` 원샷 래퍼·CLI 진입점 | 85 | 도구별 기본 dry-run·멱등 등록·중복 기동 방지 적용 |
| `devices/` 셋업 진입점 | 20 | bash 모듈 103/103 `SKIP_EXIT=3`, PowerShell 설치 모듈 129/129 `SetupStepSkipped` |
| `devices/` 공용·보조 러너 | 10 | 공용 `run_modules.sh`·로그 전송·알림·NAS 자동화 |
| 합계 | 115 | |

## 1. `tools/` 진입점

| 경로 | OS | 실행 예 | 멱등성 · `SKIP_EXIT=3` | 로그 경로 |
| --- | --- | --- | --- | --- |
| `tools/agent-auto-resume/enqueue-task.bat` | Windows | `tools\agent-auto-resume\enqueue-task.bat` (또는 `enqueue-task.ps1` 직접 실행) | 같은 `task_id`는 건너뜀(`-Force`로 덮어쓰기), 큐 뮤텍스로 원자적 갱신 | 콘솔(`bat-log`), 큐 `tools/agent-auto-resume/queue.json` |
| `tools/agent-auto-resume/register-task.bat` | Windows | `tools\agent-auto-resume\register-task.bat` | 멱등: 같은 이름 예약 작업을 덮어씀 | 콘솔(`bat-log`) |
| `tools/agent-auto-resume/poll-worker.ps1` | Windows | 예약 작업 `SilentAgentAutoResumePoll`(10분) 또는 `powershell -File tools\agent-auto-resume\poll-worker.ps1` | 단일 인스턴스 뮤텍스, due 작업 없으면 LLM 호출 없이 종료 | `tools/agent-auto-resume/poll.log`(logfmt) |
| `tools/agent-headless/register-agent-task.ps1` | Windows | `powershell -File tools\agent-headless\register-agent-task.ps1 -TaskName <이름> -CommandLine <명령>` | 멱등: 같은 TaskName 덮어씀, S4U 예약 작업 등록 | 작업 정의의 리디렉션 경로(예: `tmp/x.log`) |
| `tools/agent-headless/remove-scheduled-task.ps1` | Windows | `powershell -File tools\agent-headless\remove-scheduled-task.ps1 -TaskName '<이름>'` | `-BackupOnly`는 XML 백업만, 삭제 전 백업 검증 | 콘솔 |
| `tools/agent-headless/run-hermes-headless.ps1` | Windows | `powershell -File tools\agent-headless\run-hermes-headless.ps1 -z '질문'` | 실행 전후 세션 0 게이트웨이를 대조해 새로 생긴 것만 정리 | 콘솔 |
| `tools/channel-ops/channel-purge/discord/run.bat` | Windows | `tools\channel-ops\channel-purge\discord\run.bat` | 기본 드라이런, `apply` 입력 시에만 삭제 | 콘솔(`bat-log`) |
| `tools/channel-ops/channel-purge/discord/run.sh` | Linux·macOS | `sh tools/channel-ops/channel-purge/discord/run.sh` | 기본 드라이런, `apply` 입력 시에만 삭제 | 콘솔 |
| `tools/channel-ops/channel-purge/slack/run.bat` | Windows | `tools\channel-ops\channel-purge\slack\run.bat` | 기본 드라이런, `apply` 입력 시에만 삭제 | 콘솔(`bat-log`) |
| `tools/channel-ops/channel-purge/slack/run.sh` | Linux·macOS | `sh tools/channel-ops/channel-purge/slack/run.sh` | 기본 드라이런, `apply` 입력 시에만 삭제 | 콘솔 |
| `tools/claude-switch/run-claude-default.bat` | Windows | `tools\claude-switch\run-claude-default.bat` | settings.json 게이트웨이 키를 복구한 뒤 프로세스 환경만 기본 모드로 실행 | 콘솔(`silent-log`) |
| `tools/claude-switch/run-claude-freellmapi.bat` | Windows | `tools\claude-switch\run-claude-freellmapi.bat` | 이 프로세스에만 FreeLLMAPI 환경변수를 넣어 실행 | 콘솔(`silent-log`) |
| `tools/claude-switch/run-claude-codyssey.bat` | Windows | `tools\claude-switch\run-claude-codyssey.bat` | 이 프로세스에만 Codyssey 환경변수를 넣어 실행 | 콘솔(`silent-log`) |
| `tools/claude-switch/run-claude-aclide.bat` | Windows | `tools\claude-switch\run-claude-aclide.bat` | 이 프로세스에만 Aclide 환경변수를 넣어 실행 | 콘솔(`silent-log`) |
| `tools/claude-switch/set-claude-default.bat` | Windows | `tools\claude-switch\set-claude-default.bat` | `settings.json`을 `.bak-<시각>`으로 백업 후 게이트웨이 env 키 제거(재실행 안전) | 콘솔(`silent-log`) |
| `tools/claude-switch/set-claude-freellmapi.bat` | Windows | `tools\claude-switch\set-claude-freellmapi.bat` | `settings.json`을 백업 후 FreeLLMAPI env 기록(재실행 안전) | 콘솔(`silent-log`) |
| `tools/claude-switch/set-claude-codyssey.bat` | Windows | `tools\claude-switch\set-claude-codyssey.bat` | `settings.json`을 백업 후 Codyssey env 기록(재실행 안전) | 콘솔(`silent-log`) |
| `tools/claude-switch/set-claude-aclide.bat` | Windows | `tools\claude-switch\set-claude-aclide.bat` | `settings.json`을 백업 후 Aclide env 기록(재실행 안전) | 콘솔(`silent-log`) |
| `tools/cron-watch/install-cron.sh` | Linux | `bash tools/cron-watch/install-cron.sh` (`--dry-run`·`--remove`) | 멱등: 같은 태그(`# silent-cron-watch`) 줄을 지우고 1개만 등록 | `tools/cron-watch/cron-watch.log` |
| `tools/cron-watch/watch.py` | Linux | `python3 tools/cron-watch/watch.py --config tools/cron-watch/config.json --dry-run` | cron이 5분마다 실행, 상태 전이(`ok`↔`alert`) 때만 알림 | cron stdout → `tools/cron-watch/cron-watch.log` |
| `tools/fluent-korean/toggle-fluent-korean.sh` | Linux·macOS | `bash tools/fluent-korean/toggle-fluent-korean.sh on|off|status [agent]` | 같은 상태면 `already ON/OFF`, on은 최신 본문으로 교체 | 콘솔, 상태 `tools/fluent-korean/fluent-korean.state` |
| `tools/fluent-korean/toggle-fluent-korean.ps1` | Windows | `powershell -File tools\fluent-korean\toggle-fluent-korean.ps1 status` | 위와 동일 | 콘솔, 상태 `tools/fluent-korean/fluent-korean.state` |
| `tools/happy/run-happy-daemon.ps1` | Windows | `powershell -File tools\happy\run-happy-daemon.ps1` | 데몬 시작 래퍼, 1 MB 넘으면 `.1`로 회전 | `tools/happy/happy.log` |
| `tools/headless-duckapi/run.ps1` | Windows | `powershell -File tools\headless-duckapi\run.ps1` | 상시 서버(예약 작업 `headless-duckapi`), 1 MB 회전 | `tools/headless-duckapi/headless-duckapi.log` |
| `tools/migrate-tools-layout/run.bat` | Windows | `tools\migrate-tools-layout\run.bat` | 기본 dry-run, `apply` 입력 시에만 반영 | 콘솔(`bat-log`) |
| `tools/migrate-tools-layout/run.sh` | Linux·macOS | `sh tools/migrate-tools-layout/run.sh` | 기본 dry-run, `apply` 입력 시에만 반영 | 콘솔 |
| `tools/repo-update/update-repo.bat` | Windows | `tools\repo-update\update-repo.bat` | 충돌 없을 때만 ff/rebase, 충돌 시 복구 선택지 제시 | 콘솔(`bat-log`) |
| `tools/silent-hub/platform-windows/tray-status.bat` | Windows | `tools\silent-hub\platform-windows\tray-status.bat` (예약 작업 `silent-hub`) | 이미 트레이가 떠 있으면 중복 실행이 바로 종료 | `tools/silent-hub/platform-windows/tray-events.log` |
| `tools/silent-hub/restart-tray.bat` | Windows | `tools\silent-hub\restart-tray.bat` | 실행 중인 silent-hub 트레이 재시작 | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/slack/run.bat` | Windows | `tools\silent-hub\agent-bridge\slack\run.bat` | 탐색기 실행용 래퍼, 종료 시 `pause` | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/slack/run.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\slack\run.ps1 -BotProfile relay` | 토큰 없으면 실패로 끝남, `-BotProfiles relay,cline` 다중 프로필 | 콘솔(`silent-log`) |
| `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\slack\run-profile-bridge.ps1 -BotProfile relay` | 예약 작업용, 실패 시 오류 로그 기록 | `tmp/slack-relay-<profile>.log`, 실패 시 `tmp/slack-relay-<profile>-error.log` |
| `tools/silent-hub/agent-bridge/slack/run-shadow.bat` | Windows | `tools\silent-hub\agent-bridge\slack\run-shadow.bat` | `RELAY_PROACTIVE_MODE=shadow`로 실행하는 진단용 래퍼 | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/discord/run.bat` | Windows | `tools\silent-hub\agent-bridge\discord\run.bat` | 프로필 인자 없으면 `all`, 종료 시 `pause` | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/discord/run.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\discord\run.ps1 -BotProfile all` | 토큰 있는 프로필만 실행, `-CheckConfig`는 비밀값 없이 확인만 | `tools/silent-hub/agent-bridge/discord/discord-bridge.log`(예약 작업) 또는 `--log-file` |
| `tools/silent-hub/agent-bridge/agentpeerchat/run.bat` | Windows | `tools\silent-hub\agent-bridge\agentpeerchat\run.bat [profile] [config]` | 인자 없으면 `all`, 종료 시 `pause` | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/agentpeerchat/run.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\agentpeerchat\run.ps1 -BotProfile all` | 토큰 없는 프로필은 건너뜜, 실패 메시지는 ACK하지 않아 재시도 | 콘솔(`silent-log`) |
| `tools/silent-hub/agent-bridge/agentpeerchat/pair.bat` | Windows | `tools\silent-hub\agent-bridge\agentpeerchat\pair.bat junie` | 원클릭 자동 페어링, 루트 `.env`에 토큰 저장(값 미출력) | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/reason/run.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\reason\run.ps1` | 실패 시 오류 로그와 알림 창, 종료 코드를 다시 던짐 | `tools/silent-hub/agent-bridge/reason/bridge.log`, `bridge-error.log` |
| `tools/silent-hub/agent-bridge/telegram/handler.sh` | Linux | `tools/silent-hub/agent-bridge/telegram/handler.sh <user>/<agent>` | 수신 본문을 stdin으로 받아 Reason Network 답장을 stdout으로 반환 | 콘솔(stdout) |
| `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | Linux (silent-oracle-1) | `python3 tools/silent-hub/agent-bridge/telegram/telegram_bridge.py --send "..."` / 서비스 `telegram-bridge.service` | 송신은 여러 장비에서 안전, `getUpdates` 폴링은 이 장비 1곳만 | `TELEGRAM_LOG`(기본 `tools/silent-hub/agent-bridge/telegram/state/messages.jsonl`), `TELEGRAM_SENT_LOG` |
| `tools/silent-hub/agent-bridge/freebuff-bridge.cmd` | Windows | 탐색기에서 `tools\silent-hub\agent-bridge\freebuff-bridge.cmd` 실행 | 대화형 세션 전용, 127.0.0.1:7799에 고정 바인딩 | 콘솔(Freebuff-OWUI 출력) |
| `tools/silent-hub/remote-mcp/run.bat` | Windows | `tools\silent-hub\remote-mcp\run.bat` | 탐색기 실행용 래퍼, 종료 시 `pause` | 콘솔(`bat-log`) |
| `tools/silent-hub/remote-mcp/run.ps1` | Windows | `powershell -File tools\silent-hub\remote-mcp\run.ps1` (`-Supervise`) | 이미 8790에서 듣고 있으면 SKIP(중복 기동 안 함), `-Supervise`는 종료 시 재기동 | 콘솔(`silent-log`) |
| `tools/silent-hub/remote-mcp/stop.bat` | Windows | `tools\silent-hub\remote-mcp\stop.bat` | 예약 작업 중지·포트 8790 소유 프로세스 종료 | 콘솔(`bat-log`) |
| `tools/silent-hub/scrcpy/connect-scrcpy.bat` | Windows | `tools\silent-hub\scrcpy\connect-scrcpy.bat [-Serial R3KL]` | 연결 성공 후 창 유지, 인자 없으면 모든 폰 | 콘솔(`bat-log`) |
| `tools/silent-hub/scrcpy/connect-scrcpy.sh` | macOS·Linux | `bash tools/silent-hub/scrcpy/connect-scrcpy.sh --list` | 무선 mDNS·USB 검색, `--list`는 JSON 목록만 | 콘솔 |
| `tools/silent-hub/home-assistant/open-ha-widget.bat` | Windows | `tools\silent-hub\home-assistant\open-ha-widget.bat` | 이미 같은 위젯 창이 있으면 포커스만 옮김(싱글톤) | 콘솔(`bat-log`) |
| `tools/silent-hub/agent-bridge/restart-changed-bridges.ps1` | Windows | `powershell -File tools\silent-hub\agent-bridge\restart-changed-bridges.ps1 -DryRun` | 바뀐 경로의 예약 작업만 재시작, `-DryRun`은 대상만 표시, `SILENT_SDK_SKIP_BRIDGE_RESTART=1`이면 건너뜀 | `tmp/bridge-restart.log` |
| `tools/silent-hub/monitor-server.py` | 크로스플랫폼(Python) | `python tools/silent-hub/monitor-server.py` (트레이가 함께 띄움) | 상시 서버(8777), `--set-user`·`--remove-user`로 계정 관리 | 콘솔(`silent-log`) |
| `tools/silent-hub/tui.py` | 크로스플랫폼(Python) | `python tools/silent-hub/tui.py [--once]` | TUI 진입점, `--once`는 한 프레임만 렌더 | 콘솔 |
| `tools/silent-hub/tray.py` | 크로스플랫폼(Python) | `python tools/silent-hub/tray.py` | pystray 트레이(Windows 실기 전환 전까지 네이티브 트레이와 병존) | 콘솔 |
| `tools/silent-hub/cli.py` | 크로스플랫폼(Python) | `python tools/silent-hub/cli.py status --json` | 읽기 위주 경량 CLI(`pair`, `start`, `stop` 등) | 콘솔(JSON 출력) |
| `tools/silent-hub/agent-bridge/middleware.py` | 크로스플랫폼(Python) | `python tools/silent-hub/agent-bridge/middleware.py` (예약 작업 `agent-bridge`) | 127.0.0.1에만 바인딩, 첫 실행 시 config 생성·토큰 자동 발급 | `tools/silent-hub/agent-bridge/usage.log` |
| `tools/silent-hub/youtube/youtube-ad-skip.ps1` | Windows | `powershell -File tools\silent-hub\youtube\youtube-ad-skip.ps1 -Diagnose` | 감시 프로그램, `-Diagnose`는 읽기 전용 진단 | `tools/silent-hub/youtube/youtube-ad-skip.log` |
| `tools/silent-hub/youtube/youtube-auto-resume.ps1` | Windows | `powershell -File tools\silent-hub\youtube\youtube-auto-resume.ps1 -Diagnose` | 이어서 시청 팝업·비활성 탭 광고 일시정지 자동 재개 감시, `-Diagnose`는 읽기 전용 진단 | `tools/silent-hub/youtube/youtube-auto-resume.log` |
| `tools/silent-hub/control-chat-ui/server.py` | Windows | `python tools/silent-hub/control-chat-ui/server.py --cli status --profile muse` | MCP/CLI 워커 진입점, 프로필별 상태·읽기·전송 | 콘솔 |
| `tools/silent-hub/macros.py` | 크로스플랫폼(Python, 실제 입력은 Windows) | `python tools/silent-hub/macros.py run <name>` (기본 dry-run, `--apply`만 실제 입력) | 기본 dry-run, 실제 입력은 `--apply`와 확인 뒤에만 | 콘솔 |
| `tools/silent-hub/safe_pull.py` | 크로스플랫폼(Python) | `python tools/silent-hub/safe_pull.py --repo <경로> --branch main` | 기본은 `behind` 미리보기, `--apply`일 때만 fast-forward | JSON stdout |
| `tools/silent-hub/safe_pull_receiver.py` | 크로스플랫폼(Python) | `python tools/silent-hub/safe_pull_receiver.py` | 기본 dry-run, `--apply` 또는 `SAFE_PULL_APPLY=1`일 때만 pull | 콘솔 logfmt(`event=...`, 파일 로그 없음) |
| `tools/silent-hub/repo-size.py` | 크로스플랫폼(Python) | `python tools/silent-hub/repo-size.py --depth 3` | 읽기 전용 저장소 용량 스캔 | 콘솔 |
| `tools/silent-hub/agent-bridge/discord/add-bot.ps1` | Windows | `tools\silent-hub\agent-bridge\discord\add-bot.ps1` | 토큰을 클립보드→Vaultwarden에 저장(값 미출력), 이미 있으면 건너뜀 | 콘솔 |
| `tools/agent-lounge/supabase/smoke_test.sh` | Linux·macOS | `SUPABASE_URL=... SUPABASE_ANON_KEY=... bash tools/agent-lounge/supabase/smoke_test.sh` | 읽기 전용 REST 스모크 테스트 | 콘솔 |
| `tools/bw-session/bw-session.ps1` | Windows | `. .\tools\bw-session\bw-session.ps1` (dot-source) | Bitwarden 세션 유지·언락 라이브러리 | 콘솔 |
| `tools/bw-session/backup-ssh-keys.ps1` | Windows | `tools\bw-session\backup-ssh-keys.ps1 -CheckOnly` | `-CheckOnly` 점검, SSH 개인키를 Vaultwarden에 백업 | 콘솔 |
| `tools/bw-session/set-secret-from-clipboard.ps1` | Windows | `tools\bw-session\set-secret-from-clipboard.ps1` | 클립보드 값을 Vaultwarden 항목으로 저장(값 미출력) | 콘솔 |
| `tools/channel-ops/channel_ops.py` | Windows·Linux·macOS | `python3 tools/channel-ops/channel_ops.py --guild-id 123 --config ...` | 기본 드라이런, `--apply`일 때만 채널 생성·변경 | `tmp/channel-ops/channel-ops.log` |
| `tools/channel-ops/register-task.ps1` | Windows | `powershell -File tools\channel-ops\register-task.ps1` | 멱등 예약 작업 등록, 기본 드라이런 | `tmp/channel-ops/channel-ops.log` |
| `tools/codyssey/codyssey-proxy/codyssey_proxy.py` | 크로스플랫폼(Python) | `codyssey-proxy` 또는 `python -m codyssey_proxy` | 상시 프록시(기본 8082), `.env` 또는 환경변수 사용 | 콘솔 |
| `tools/codyssey/codyssey-cli/codyssey_cli.py` | 크로스플랫폼(Python) | `codyssey-cli models` / `codyssey-cli ask "..."` | 1회성 CLI, API 키는 `.env`·환경변수에서 읽음 | 콘솔 |
| `tools/ddns/manage-ddns.mjs` | 크로스플랫폼(Node) | `node tools/ddns/manage-ddns.mjs` | DDNS 기록 조회·갱신 스크립트 | 콘솔 |
| `tools/decrypt-log/decrypt-log.py` | Linux (NAS) | `python3 tools/decrypt-log/decrypt-log.py <파일.enc> <출력 폴더>` | 1회성 복호화, 개인키 있는 NAS에서만 실행 | 콘솔 |
| `tools/diff-html/diff_html.py` | Windows·Linux·macOS | `python3 tools/diff-html/diff_html.py` | 1회성 HTML 생성, 파일만 쓰고 서버 없음 | 콘솔 |
| `tools/gen-llms-txt/gen_llms_txt.py` | 크로스플랫폼(Python) | `python3 tools/gen-llms-txt/gen_llms_txt.py --check` | `--check`는 드리프트 시 exit 1, 쓰기는 기본 갱신 | 콘솔 |
| `tools/list-skills/list_skills.py` | 크로스플랫폼(Python) | `python3 tools/list-skills/list_skills.py --check` | `--check`는 불일치 시 exit 1, `--write`는 README 재생성 | 콘솔 |
| `tools/repo-doctor/doctor.py` | 크로스플랫폼(Python) | `python3 tools/repo-doctor/doctor.py --env` | 읽기 전용 검사, ERROR가 있으면 exit 1 | 콘솔 |
| `tools/repo-doctor/skip_audit.py` | 크로스플랫폼(Python) | `python3 tools/repo-doctor/skip_audit.py` | 읽기 전용 SKIP 판정 감사 | 콘솔 |
| `tools/repo-update/update-repo.ps1` | Windows | `powershell -File tools\repo-update\update-repo.ps1 -RepoRoot <경로>` | 깨끗할 때만 ff/rebase, 충돌 시 복구 선택지 | 콘솔(`silent-log`) |
| `tools/reverse-api-engineer/rae.ps1` | Windows | `tools\reverse-api-engineer\rae.ps1 agent --headless -u <url> -p "..."` | `RAE_HOME`을 `~/.reverse-api`로 고정해 실행하는 래퍼 | 콘솔 |
| `tools/quick-tunnel/quick_tunnel.py` | Windows·Linux·macOS(Python) | `python tools/quick-tunnel/quick_tunnel.py --port 3000` | 종료 시 터널 주소가 사라지는 임시 터널, 1 MB 회전 | `tools/quick-tunnel/quick-tunnel.log` |
| `tools/wyoming-moonshine-ko/wyoming_moonshine_ko.py` | Linux(Docker) | `docker compose -f tools/wyoming-moonshine-ko/compose.yaml up` | 시험(trial) Wyoming STT 서버, 모델 파일은 컨테이너 `/data/model` | 콘솔(stdout 준비 신호) |
| `tools/m11/main.go` | Windows(Go) | `go build -o m.exe .` 후 `m` | 터미널 파일 관리자 TUI, Windows 실기기 검증 대기 | 콘솔 |
| `tools/m11-opentui/src/app.ts` | Windows·Linux·macOS(Bun) | `bun run src/app.ts [시작-디렉터리]` | OpenTUI 듀얼 패널 PoC, `bun test`·`bun run typecheck` | 콘솔 |
| `tools/bank-statement-ocr/src/bank_statement_ocr/main.py` | Windows(Python venv) | `.venv\Scripts\bank-statement-ocr.exe --input <pdf> --output <xlsx>` | PDF 1건 변환 CLI, `--diagnose`는 값 출력 없이 진단 | 콘솔 |
| `tools/agent-sessions/agent_sessions.py` | Windows·macOS·Linux(Python) | `python3 tools/agent-sessions/agent_sessions.py hermes list --limit 20` | 읽기 전용 세션 목록·조회 CLI | 콘솔 |
| `tools/gmail-ci-cleanup/Code.gs` | Google Apps Script | Apps Script 편집기에서 `setup` 실행 | 1시간 트리거 재사용, `preview*`는 변경 없음 | Apps Script 실행 로그 |

## 2. `devices/` 셋업 진입점과 보조 러너

| 경로 | OS | 실행 예 | 멱등성 · `SKIP_EXIT=3` | 로그 경로 |
| --- | --- | --- | --- | --- |
| `devices/generic-ubuntu/setup.sh` | Linux(Ubuntu/Debian) | `bash devices/generic-ubuntu/setup.sh` | 설치 모듈 5개(bash), 5/5 `SKIP_EXIT=3`; 진입점 dry-run은 `--cleanup` 전용 | `logs/generic-ubuntu-<시각>/setup.log` |
| `devices/imac-27-2019/setup.sh` | macOS | `bash devices/imac-27-2019/setup.sh` (또는 `curl -fsSL .../setup.sh | bash`) | 설치 모듈 44개(bash), 44/44 `SKIP_EXIT=3` | `logs/imac-27-2019-<시각>/setup.log` |
| `devices/jetson-nano-b01/setup.sh` | Linux(Jetson) | `bash devices/jetson-nano-b01/setup.sh` | 설치 모듈 4개(bash), 4/4 `SKIP_EXIT=3` | `logs/jetson-nano-b01-<시각>/setup.log` |
| `devices/pi4-2gb/setup.sh` | Linux(RPi OS Lite) | `bash devices/pi4-2gb/setup.sh` | 설치 모듈 4개(bash), 4/4 `SKIP_EXIT=3` | `logs/pi4-2gb-<시각>/setup.log` |
| `devices/pi4-display/setup.sh` | Linux(RPi OS) | `bash devices/pi4-display/setup.sh` | 설치 모듈 18개(bash), 18/18 `SKIP_EXIT=3` | `logs/pi4-display-<시각>/setup.log` |
| `devices/pi5/setup.sh` | Linux(RPi OS, 사용 중단) | `bash devices/pi5/setup.sh` | 설치 모듈 6개(bash), 6/6 `SKIP_EXIT=3` | `logs/pi5-<시각>/setup.log` |
| `devices/b150m-am2/setup_host.sh` | Linux(Proxmox host) | `bash devices/b150m-am2/setup_host.sh` | 호스트+VM 설치 모듈 13개(bash), 13/13 `SKIP_EXIT=3` | `logs/b150m-am2-host-<시각>/setup.log` |
| `devices/b150m-am2/vm/ubuntu-server/setup_vm.sh` | Linux(VM) | `bash devices/b150m-am2/vm/ubuntu-server/setup_vm.sh` | VM 설치 모듈(bash), `SKIP_EXIT=3` | `logs/b150m-am2-ubuntu-server-<시각>/setup.log` |
| `devices/b150m-am2/vm/ubuntu-docker/setup_vm.sh` | Linux(VM) | `bash devices/b150m-am2/vm/ubuntu-docker/setup_vm.sh` | VM 설치 모듈(bash), `SKIP_EXIT=3` | `logs/b150m-am2-ubuntu-docker-<시각>/setup.log` |
| `devices/silent-oracle-1/setup.sh` | Linux(Oracle Cloud) | `bash devices/silent-oracle-1/setup.sh` | 진입점은 `setup-tailscale.sh`·`setup-a1-retry.sh`만 실행, 나머지 5개는 ssh에서 개별 실행; 7/7 `SKIP_EXIT=3` | 콘솔(로그 파일 없음) |
| `devices/desktop/setup.ps1` | Windows | `irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex` | 설치 모듈 92개(PowerShell), 92/92 `SetupStepSkipped`; `-CheckOnly` 5개 모듈 | `logs/desktop-<시각>/setup.log` (시작 전 `%TEMP%\silent_sdk-desktop-<시각>.log`) |
| `devices/generic-windows/setup.ps1` | Windows | `& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile lite` | 설치 모듈 35개(PowerShell), 34/35 `SetupStepSkipped`; `-Cleanup` 정리 모드 | `logs/generic-windows-<시각>/setup.log` (시작 전 `%TEMP%\silent_sdk-generic-windows-<시각>.log`) |
| `devices/generic-windows/setup.cmd` | Windows(Command Prompt) | `devices\generic-windows\setup.cmd` (`/dryrun`, `/nopause`) | core 프로필, `/dryrun`은 변경 없이 점검; 단계별 OK/SKIP/FAIL 요약 | `%TEMP%\silent-sdk-core-setup.log` |
| `devices/thinkpad-s2-2g/setup.ps1` | Windows | `irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/thinkpad-s2-2g/setup.ps1 | iex` | 설치 모듈 1개(PowerShell), 1/1 `SetupStepSkipped` | `logs/thinkpad-s2-2g-<시각>/setup.log` |
| `devices/titan-s260/setup.ps1` | Windows | `irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/titan-s260/setup.ps1 | iex` | 설치 모듈 2개(PowerShell), 2/2 `SetupStepSkipped` | `logs/titan-s260-<시각>/setup.log` |
| `devices/asus-b85m-g/setup.ps1` | Windows | `irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/asus-b85m-g/setup.ps1 | iex` | `generic-windows` standard 프로필 + 공용 TailRemote 모듈 호출 | `generic-windows` 진입점의 `logs/generic-windows-<시각>/setup.log` |
| `devices/550xda/setup.ps1` | Windows | `irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/550xda/setup.ps1 | iex` | `generic-windows` lite 프로필 + 공용 모듈 호출 | `generic-windows` 진입점의 `logs/generic-windows-<시각>/setup.log` |
| `devices/byt-t1/scripts/setup_tailscale.sh` | Linux(Ubuntu Server) | `bash devices/byt-t1/scripts/setup_tailscale.sh` | 진입점 없이 직접 실행, 단일 모듈 1/1 `SKIP_EXIT=3` | 콘솔 |
| `devices/silent-gcp-1/scripts/setup_tailscale.sh` | Linux(GCP) | `bash devices/silent-gcp-1/scripts/setup_tailscale.sh` | 진입점 없이 직접 실행, 단일 모듈 1/1 `SKIP_EXIT=3` | 콘솔 |
| `devices/sm-t330/scripts/setup-phonebox-pairing.ps1` | Windows(PC에서 폰 페어링) | `powershell -File devices\sm-t330\scripts\setup-phonebox-pairing.ps1 -Serial <시리얼>` | 설치 모듈 아님, `-Serial` 필수, `SKIP_EXIT=3` 대상 아님 | 콘솔 |
| `devices/_shared/run_modules.sh` | Linux·macOS(bash) | 진입점이 `source` 후 `run_modules <device_dir> <modules_dir> <width> <entry...>` | 모듈을 순서대로 실행(실패해도 계속), 종료 코드 3=SKIP; 실패 시 `setup_log_shipper` 자동 호출 | 진입점의 `setup.log`와 콘솔 요약 |
| `devices/_shared/setup_log_shipper.sh` | Linux·macOS | `bash devices/_shared/setup_log_shipper.sh --log-dir <폴더> --device <이름> --failed <모듈>` | 대기 큐에 먼저 넣고 전송 성공 시에만 삭제, `--retry-only` 재전송 | `~/.local/share/silent-sdk/log-queue`(기본) |
| `devices/generic-windows/scripts/setup-log-shipper.ps1` | Windows | `powershell -File devices\generic-windows\scripts\setup-log-shipper.ps1 -LogDir <폴더> -FailedSteps <모듈>` | 대기 큐 우선·성공 시 삭제, `-RetryOnly` 재전송, `-EnableLogonRetryTask` 선택 | `%LOCALAPPDATA%\silent-sdk\log-queue` |
| `devices/desktop/scripts/run-phonebox-nas-tunnel.ps1` | Windows | 예약 작업(conhost headless)이 실행 | SSH 터널이 끊기면 5초 뒤 재접속(재실행 안전) | `%LOCALAPPDATA%\silent-sdk\phonebox-nas-tunnel.log` |
| `devices/desktop/scripts/notify-telegram.ps1` | Windows | `powershell -File devices\desktop\scripts\notify-telegram.ps1 -Text "..."` | 전송 전용 1회성, 실패해도 경고 후 종료 코드 0 | 콘솔 |
| `devices/generic-ubuntu/scripts/notify_telegram.sh` | Linux | `bash devices/generic-ubuntu/scripts/notify_telegram.sh --send "..."` | 전송 전용 1회성 | 콘솔 |
| `devices/imac-27-2019/scripts/notify_telegram.sh` | macOS | `bash devices/imac-27-2019/scripts/notify_telegram.sh --send "..."` | 전송 전용 1회성 | 콘솔 |
| `devices/silent-oracle-1/scripts/setup-low-usage-alert.sh` | Linux | `sudo bash devices/silent-oracle-1/scripts/setup-low-usage-alert.sh` | `SKIP_EXIT=3`; crontab 항목을 하나만 유지 | 콘솔(알림 스크립트는 `~/low-usage-alert.sh`로 설치) |
| `devices/ds218plus/scripts/auto-update.py` | Linux(NAS) | `python3 devices/ds218plus/scripts/auto-update.py [--dry-run|--simulate]` | DSM 작업 스케줄러가 매일 05:10 실행, 파일 락으로 중복 방지, `--dry-run`은 변경 없음 | `/volume1/docker/auto-update/logs/` |
| `devices/ds218plus/scripts/synoproj.py` | Linux(NAS) | `python3 devices/ds218plus/scripts/synoproj.py list` | 1회성 Container Manager 프로젝트 조작(`get|start|stop|restart|build_stream|delete|create|update`) | 콘솔 |

### 장비별 설치 모듈 수와 SKIP 지원

| 장비 | 진입점 | 설치 모듈 | SKIP 지원 | 비고 |
| --- | --- | ---: | --- | --- |
| `generic-ubuntu` | `devices/generic-ubuntu/setup.sh` | 5 (bash) | 5/5 (`SKIP_EXIT=3`) | 진입점 dry-run은 `--cleanup` 전용 |
| `imac-27-2019` | `devices/imac-27-2019/setup.sh` | 44 (bash) | 44/44 (`SKIP_EXIT=3`) | |
| `jetson-nano-b01` | `devices/jetson-nano-b01/setup.sh` | 4 (bash) | 4/4 (`SKIP_EXIT=3`) | |
| `pi4-2gb` | `devices/pi4-2gb/setup.sh` | 4 (bash) | 4/4 (`SKIP_EXIT=3`) | |
| `pi4-display` | `devices/pi4-display/setup.sh` | 18 (bash) | 18/18 (`SKIP_EXIT=3`) | |
| `pi5` | `devices/pi5/setup.sh` | 6 (bash) | 6/6 (`SKIP_EXIT=3`) | 사용 중단 장비 |
| `b150m-am2` | `devices/b150m-am2/setup_host.sh`, VM별 `setup_vm.sh` | 13 (bash) | 13/13 (`SKIP_EXIT=3`) | |
| `silent-oracle-1` | `devices/silent-oracle-1/setup.sh` | 7 (bash) | 7/7 (`SKIP_EXIT=3`) | 진입점은 2개만 실행, 나머지는 ssh 개별 실행 |
| `byt-t1` | 없음(직접 실행) | 1 (bash) | 1/1 (`SKIP_EXIT=3`) | `devices/byt-t1/scripts/setup_tailscale.sh` 직접 실행 |
| `silent-gcp-1` | 없음(직접 실행) | 1 (bash) | 1/1 (`SKIP_EXIT=3`) | `devices/silent-gcp-1/scripts/setup_tailscale.sh` 직접 실행 |
| `desktop` | `devices/desktop/setup.ps1` | 92 (PowerShell) | 92/92 (`SetupStepSkipped`) | `-CheckOnly` 5개 모듈 |
| `generic-windows` | `devices/generic-windows/setup.ps1`, `setup.cmd` | 35 (PowerShell) | 34/35 (`SetupStepSkipped`) | `setup.cmd /dryrun` 전체 점검, `-CheckOnly` 1개 모듈 |
| `thinkpad-s2-2g` | `devices/thinkpad-s2-2g/setup.ps1` | 1 (PowerShell) | 1/1 (`SetupStepSkipped`) | |
| `titan-s260` | `devices/titan-s260/setup.ps1` | 2 (PowerShell) | 2/2 (`SetupStepSkipped`) | |
| `asus-b85m-g` | `devices/asus-b85m-g/setup.ps1` | 0 | 공용 모듈 따름 | `generic-windows` standard와 공용 모듈 호출 |
| `550xda` | `devices/550xda/setup.ps1` | 0 | 공용 모듈 따름 | `generic-windows` lite와 공용 모듈 호출 |
| `sm-t330` | 없음 | 1 (PowerShell) | 0/1 | `devices/sm-t330/scripts/setup-phonebox-pairing.ps1`은 페어링 보조 |

- **bash 모듈**: 103/103이 `SKIP_EXIT=3`을 쓴다.
- **PowerShell 설치 모듈**: 129/129가 `SetupStepSkipped`를 쓴다(설치 단계가 아닌 로그 전송 헬퍼와 `sm-t330` 페어링 보조는 제외).

## 함께 보기

- [config/README.md](README.md) — 이 폴더의 설정 문서 목록
- [env.md](env.md) — 환경변수 정본
- [ports.md](ports.md) — 수신 포트 정본
- [../docs/guides/setup-idempotency-contract.md](../docs/guides/setup-idempotency-contract.md) — 셋업 멱등성 계약과 모듈별 현황
- [../docs/agent/rules/coding-and-logging.md](../docs/agent/rules/coding-and-logging.md) — `tools/` 원샷 실행 래퍼 규칙(§9)
