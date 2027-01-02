# remote-mcp (`HTTPS 443` 화이트리스트 원격 실행 브리지)

SSH 클라이언트(`ssh`/`scp`/`paramiko`)가 없는 격리 환경(`Pickle` 등)에서, **허용 포트 `443`(HTTPS)** 만으로 원격 장비의 **사전 허용된 명령(`actions`)** 만 안전하게 실행하기 위한 경량 브리지다.

## 보안 원칙

- **Fail-closed**: `REMOTE_BRIDGE_TOKEN` 환경변수가 비어 있으면 서버가 기동하지 않는다.
- **임의 명령 실행 불가**: `shell=False` 고정, 요청 본문의 `action`이 `config.json`에 등록돼 있지 않으면 즉시 `403` 거부.
- **바인딩과 노출 범위**: 기본값은 `127.0.0.1:8790`이다(`config.example.json:2`, `server.py:599`). 다만 리버스 프록시가 다른 장비(NAS 등)에 있으면 그 장비가 desktop으로 접속해야 하므로 `config.json`의 `host`를 `0.0.0.0`으로 두고, Windows 방화벽 인바운드 규칙으로 프록시 장비 주소만 허용한다. 저장소에 추적 중인 `tools/silent-hub/remote-mcp/config.json:2`의 `"host": "0.0.0.0"`은 이 배포 형태(NAS 리버스 프록시 → desktop `8790`)를 위한 의도된 값이며 예시 기본값 `127.0.0.1`과의 차이는 실수가 아니다. 방화벽으로 프록시 장비 주소만 허용하지 않으면 같은 LAN의 다른 장비에도 열리므로, 로컬에서만 쓸 때는 `127.0.0.1`로 되돌린다. 외부는 **Synology DSM 리버스 프록시 / Caddy / Cloudflare Tunnel** 등 `HTTPS 443`으로 감싸고, 토큰 인증을 항상 건다.
- **상시 기동**: 예약 작업 `remote-bridge`가 로그온 때 창 없이 `run.ps1`을 띄우고 실패하면 1분 간격으로 다시 시작한다. 등록·활성화 보장은 `devices/desktop/scripts/setup-pickle-remote-bridge.ps1`, 재시작은 `restart-bridge.ps1`이 맡는다. 서버가 종료하면 `run.ps1 -Supervise` 루프가 1s → 5s → 30s 백오프로 최대 3회 다시 띄우고, 3회째 재시작도 실패하면 자동 재시작을 멈추고 실패를 한 번 기록한다(60초 이상 정상 동작하면 실패 횟수를 초기화). 예약 작업 동작인 conhost가 자식 종료 코드를 전파하지 않아 작업의 실패 재시작만으로는 감독이 안 되기 때문이다. `restart-bridge.ps1`은 예약 작업으로 다시 띄우는 것을 우선하고, 작업이 없거나 꺼져 있을 때만 직접 띄우는데 그 경우 다음 재시작까지 작업 감독이 닿지 않는다. 방화벽 규칙과 `host` 값은 셋업 스크립트 범위 밖이라 장비에서 따로 맞춘다.
- **감사 로그**: 실행·거부·타임아웃 이력을 `audit.jsonl`에 남긴다 (토큰 원문은 기록하지 않음). `tmp/remote-mcp-audit.jsonl`도 공용 `silent-log` 상한(1 MB × 3개 보관, 회전본 14일)으로 회전한다.

## 실행 (원격 PC / NAS)

Windows(`run.ps1`)는 공용 `tools/bw-session/Get-SilentSecret.ps1`로 **`환경변수 → Bitwarden CLI(bw-session)`** 순서로 `REMOTE_BRIDGE_TOKEN`을 읽는다.

```bash
cd tools/silent-hub/remote-mcp
cp config.example.json config.json   # 필요한 allowlist action만 등록 (.gitignore 권장)
export REMOTE_BRIDGE_TOKEN="충분히-긴-랜덤-토큰"
python3 server.py
```

## 호출 예시 (`Pickle` 등 클라이언트)

```bash
curl -fsS https://<도메인>/health
curl -fsS -X POST https://<도메인>/run \
  -H "Authorization: Bearer $REMOTE_BRIDGE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action":"status"}'
```

## 토큰 경량화 · 도구 그룹 필터 (compact 기본 ON)

`/mcp`의 `tools/call` 성공 응답은 **기본이 compact**다(전체 도구 41개, `tools/list`는 축약하지 않음). 원본 전체(`content` + `structuredContent` + 전체 `stderr`·필드)가 필요할 때만 `verbose=true`로 받는다.

| 옵션 | 위치 | 효과 |
|---|---|---|
| (기본값) | 파라미터 없음 | 성공 응답을 한 줄 경량 JSON으로 축약 |
| `verbose=1` | 쿼리 `?verbose=1` 또는 요청 인자 `verbose: true` | 항상 원본 전체 반환(`compact`·기본값보다 우선) |
| `compact=1` | 쿼리 `?compact=1` 또는 요청 인자 `compact: true` | 기존 호환: compact를 명시적으로 켬(기본과 같은 응답) |
| `compact=0\|false\|off\|no` 등 참 값이 아닌 값 | 쿼리 `?compact=false`, 또는 요청 인자 `compact: false` | 옵트아웃: 원본 전체 반환 |
| `group=muse\|core\|chat` | 쿼리 `?group=muse` | `tools/list`에서 해당 그룹 도구만 노출 |

- **우선순위**: `verbose=true` > `compact=true` > `compact=false`(옵트아웃) > 기본 compact. 쿼리 `compact`에 참 값(`1`/`true`/`yes`/`on`)이 하나라도 있으면 켬, 참 값 없이 값만 있으면 옵트아웃이다(`?compact=` 빈 값은 파라미터가 없는 것과 같아 기본 compact). 요청 인자 `compact`/`verbose`는 불리언만 제어 플래그로 본다(문자열 `"true"` 등은 무시).
- **실패 시(항상 전체)**: `ok: false`, `exit_code != 0`, 400/504 오류면 `verbose`와 관계없이 기존과 똑같이 `content` + `structuredContent` + 전체 `stderr`·필드를 돌려준다.

```bash
# 기본 compact 응답 + core 그룹 도구만 조회
curl -fsS -X POST "https://<도메인>/mcp?group=core" \
  -H "Authorization: Bearer $REMOTE_BRIDGE_TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"batch_status"}}'
```

- **compact 성공 시**: `structuredContent` 중복 복사본을 빼고 `content`의 한 줄 JSON에만 `{ok, action, exit_code, ...}`를 싣는다. `stdout`이 JSON이면 본문 필드를 펼치고 `stderr`, `elapsed_ms`, `focus_before`, `focus_after`, `child_windows`, `package_name`, `element_count`, `visible_windows` 같은 디버그 필드를 뺀다. 성공이어도 `stderr`가 비어 있지 않으면 경고일 수 있어 남기되, `control-chat-ui` 워커의 정상 `worker start` / `worker done ... ok=True` 정보 로그 줄만으로 이뤄진 경우에만 `stderr`를 뺀다(다른 경고·오류 줄이 한 줄이라도 섞이면 원본 `stderr` 전체 보존). `stdout` JSON의 `ok`가 `false`면 축약하지 않는다.
- **공통 꼬리 상한(4,000자)**: compact 성공 응답은 `muse-read` 목록뿐 아니라 `test-*`·`hub-status`·`webhook-status`·로그성 응답을 포함한 모든 action에 공통 상한 `COMPACT_TAIL_MAX_CHARS = 4000`을 적용한다(`COMPACT_MUSE_READ_MAX_CHARS`는 같은 값의 기존 이름). `messages`/`rows`/`items`/`errors` 목록은 오래된 행부터 버려 최신 꼬리를 남기고(`truncated` 표시), `stdout`·`stderr`·`logs` 같은 최상위 문자열 필드는 4,000자를 넘으면 `[truncated N chars from start]` 머리말과 함께 최신 꼬리만 남긴다. `verbose=true`(또는 `compact=false`)면 이 상한 없이 원본을 돌려준다(실행 단계의 `max_output_bytes` 상한은 그대로다).
- **요청 인자 `compact` / `verbose`**: JSON-RPC `params.compact`, `params._meta.compact`, 또는 `arguments.compact`(해당 action이 `compact`/`verbose` 이름의 인자를 선언하지 않은 경우만 인자에서 빼서 제어 플래그로 씀)를 받는다.
- **그룹 필터**: `muse` = `muse_*`, `status`, `git_status`, `git_pull` / `core` = `status`, `git_status`, `git_pull`, `relay_health`, `bridge_restart` + 경량 상태 도구 6개(`batch_status`, `hub_status`, `webhook_status`, `git_log_short`, `tailscale_status`, `ports_check`) / `chat` = `kakao_*`, `pickle_chat_*`, `agent_chat_*`, `hermes_chat_*`, `discord_status`, `peerchat_status`. 그룹은 `tools/list` 표시만 거르며(호출은 그대로 허용), 모르는 값이나 빈 값은 안전하게 전체 도구를 돌려준다.
- 이 동작은 데스크톱의 `remote-mcp` 프로세스가 새 `server.py`를 반영해야 실제로 동작한다(`git pull` 후 브리지 재시작).

## 경량 상태 명령 (`status_probe.py` · config.json actions)

읽기 전용 상태 조회 6개를 `tools/silent-hub/remote-mcp/status_probe.py --mode <이름>`으로 모았다(`cwd`는 저장소 루트, `python`으로 실행). 결과는 항상 `ok` 필드를 가진 **한 줄 JSON**이고, `ok: false`면 exit 1이다. 조회·소켓 연결·읽기 외의 동작은 하지 않는다.

| action (MCP 도구) | 반환 요약 |
|---|---|
| `batch-status` (`batch_status`) | 5개 핵심 상태 한 번에: `silent_hub`(8777 열림 여부 `up`/`down`), `webhook`(8788 `up`/`down`), `git`(`branch`·`head`·`dirty`·`ahead`·`behind`), `muse_cli`(`ok`/`missing`/`error`/`timeout`), `tailscale`(`state`·`peers_online`·`peers_total`), `ts` |
| `hub-status` (`hub_status`) | `running`(8777 응답 여부), `port`, `errors` — `tmp/logs/*.log`(회전본 `*.log.1~3` 제외)에서 `level=error` 줄만 시간순 마지막 20줄. 줄마다 300자 제한, 공용 `core_chat.mask_chat_secrets`와 32자 이상 긴 토큰 규칙으로 비밀값을 `***`로 가림 |
| `webhook-status` (`webhook_status`) | `port`(8788), `health`(`up`/`down`/`unexpected`), `http_status`, `last_pull`, `last_pull_subject`, `last_fetch`. 헬스는 `GET /update`가 405 `method_not_allowed` JSON을 돌려주면 `up`이다(이 GET 한 번도 수신기 콘솔에 `update_rejected reason=method_not_allowed` warn 줄을 남기지만 파일에는 기록하지 않는다). 수신기는 파일 로그를 남기지 않으므로 마지막 pull은 git reflog의 `pull ...` 항목 시각, 마지막 fetch는 `.git/FETCH_HEAD` 갱신 시각에서 읽는다 |
| `git-log-short` (`git_log_short`) | 최신 커밋 8줄 요약(`짧은 해시 날짜 제목`) |
| `tailscale-status` (`tailscale_status`) | `tailscale status --json`에서 `state`, `self`(`name`·`online`·`ip`), `peers`(`name`·`online`·`ip`, 온라인 우선 정렬). IP는 CGNAT IPv4 하나만 쓰고 NodeKey·PublicKey·DNSName은 내보내지 않는다. 미설치·타임아웃은 `state: "unavailable"` |
| `ports-check` (`ports_check`) | `config/ports.md` 정본의 핵심 로컬 포트(8788 webhook, 8790 remote-mcp, 14674 agent-bridge + silent-hub 모니터 포트, 기본 8777) `ports: {"silent-hub:8777": "open\|closed", ...}`. silent-hub 포트는 하드코딩하지 않고 `tools/silent-hub/tray-config.json`의 `monitorPort`에서 읽는다 |

- `hub-status`·`ports-check` 등은 데스크톱 `config.json`에 등록된 action이므로 `git pull` 뒤 `bridge_restart`로 새 `config.json`과 `status_probe.py`를 함께 반영해야 살아난다.

## Pickle 세션 대화 도구 (MCP)

`config.json`의 `actions`와 별도로, MCP `tools/list`에 세션형 대화 도구 4개가 항상 붙는다. 실제 UI 조작은 `tools/silent-hub/control-chat-ui/backends/legacy_focus.ps1` 워커를 재사용한다.

| 도구 | 하는 일 |
|---|---|
| `pickle_chat_open` | 세션을 열고 ID 반환. 주제 알림 첫 메시지를 보내고 답을 기다림. 한 번에 1개만 허용 |
| `pickle_chat_send` | 세션 ID+메시지 전송 후 답이 올 때까지 도구 호출 안에서 폴링 대기. 제한 시간 초과 시 세션 유지, `timed_out=true` |
| `pickle_chat_read` | 워터마크 이후 새 메시지만 읽기 |
| `pickle_chat_close` | 종료 메시지 후 세션 닫기. 닫힌 ID 재사용 불가 |

호출 규칙(포커스·클립보드 주의, `desktop` 사용 중 호출 금지, 두 통로 동시 사용 금지)은 [control-chat-ui 스킬](../../../.agents/skills/control-chat-ui/SKILL.md)과 [device-and-setup.md §1](../../../.silent/rules/device-and-setup.md#1-장비-작업-방식)에 있다.

- 세션 상태는 `chat_session.json`(git 제외)에 저장한다.
- 전송은 창 포커스와 클립보드를 건드린다.
- 사용량 한도(매일 04:00 KST 충전) 중에는 `quota_limited` 오류를 돌려준다.
- 역방향 프록시가 약 60초에서 끊으므로 도구 호출 전체(상태 확인·기준선 읽기·전송·답 폴링)에 55초 마감 시간을 건다. `timeout_seconds`(기본 30초, 최대 45초)는 그 예산 안에서 답을 기다리는 시간이다. 답이 늦으면 `timed_out=true`로 돌아오고 `pickle_chat_read`로 이어 읽는다. 화면 확인 간격(`poll_seconds`) 기본값은 3초다.
- 세션 상태는 전송 전에 먼저 저장한다. 전송 결과가 불명(워커 제한 시간 초과)이면 `send_unknown=true`로 돌아오고 세션이 유지돼, 다시 열어도 중복 전송되지 않는다. 전송이 확실히 실패한 경우에만 세션을 되돌린다.
- 워커 요청마다 식별자(`request_id`)를 넣고 결과 파일도 식별자별로 나눠 대조하므로, 제한 시간을 넘긴 이전 워커의 낡은 결과가 다음 호출에 섞이지 않는다. 전송은 중복 실행을 막기 위해 다시 깨우지 않는다. 요청·결과 임시 파일은 본문이 남지 않게 사용 후 지우고, 제한 시간 초과 시 요청 파일은 본문 없는 무효 요청으로 덮는다.
- 주의: 로컬 `control-chat-ui` MCP와는 잠금이 공유되지 않는다. 두 통로를 동시에 쓰면 같은 피클 창에 붙여넣기가 끼어들 수 있다.
- 입력란에 사용자가 쓰던 글이 있으면 워커가 `input_not_empty`로 중단하고 붙여넣지 않는다.
- 워커 예약 작업 `pickle-chat worker`는 고정 요청 파일(`%TEMP%\pickle-chat\request.json`)을 가리키게 한 번만 등록한다. 브리지 프로세스(Medium 토큰)는 SSH(High)에서 만든 예약 작업을 수정할 수 없어, 요청마다 작업을 다시 등록하는 방식은 통하지 않는다. 등록이 없으면 도구가 등록을 시도하고, 권한이 막히면 `chat worker task not registered` 오류를 돌려준다. 그때는 관리자 권한 또는 SSH 세션에서 아래를 한 번 실행한다.

```powershell
$dir = Join-Path $env:TEMP 'pickle-chat'
New-Item -ItemType Directory -Force $dir | Out-Null
$req = Join-Path $dir 'request.json'
$a = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$PWD\tools\silent-hub\control-chat-ui\backends\legacy_focus.ps1`" -RequestFile `"$req`""
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
Register-ScheduledTask -TaskName 'pickle-chat worker' -Action $a -Principal $p -Force
```

## 에이전트 세션 대화 도구 (MCP, half-duplex)

Muse 한 턴 안에서 에이전트와 번갈아 말하기 위한 세션형 도구 `agent_chat_open/send/read/close` 4개가 MCP `tools/list`에 함께 붙는다. `agent_chat_open`의 `agent`에는 `tools/silent-hub/agent-bridge` 설정에서 enabled인 모델 이름을 넣는다(목록은 코드에 하드코딩하지 않고 설정에서 읽으며, 브리지 `config.json`의 `agent_chat_agents` 목록이 있으면 그 교집합만 허용하고, 목록이 깨졌거나 설정 파일이 사라지면 제한을 풀지 않고 `agent_list_unavailable`로 거부한다). 세션에 누적 `messages` 이력을 보관하고, 전송할 때마다 전체 이력을 middleware의 해당 모델(OpenAI 호환 `/v1/chat/completions`, 로컬 전용)에 보내 문맥을 유지한다. 화면·포커스·클립보드는 건드리지 않는다. `hermes_chat_*`는 `agent=hermes`로 고정된 하위호환 별칭이다.

| 도구 | 하는 일 |
|---|---|
| `agent_chat_open` | `agent`를 지정해 세션을 열고 ID 반환. 에이전트를 호출하지 않음. 에이전트별 1개, 전체 최대 4개까지 허용. `topic`은 시스템 메시지로 이력 맨 앞에 들어감 |
| `agent_chat_send` | 메시지 전송 후 답을 제한 시간까지 대기. 늦으면 `status=pending`, `timed_out=true`로 돌아오고 세션 유지 |
| `agent_chat_read` | 진행 중인 턴의 답을 제한 시간까지 기다렸다가 반환. `status=done`이면 `reply`에 답. 마지막 답은 `turn_id`와 함께 반복 읽기 가능 |
| `agent_chat_close` | 세션 닫기. 종료 메시지는 보내지 않음. 진행 중인 턴이 있으면 거부(`force=true`면 강제 종료, 그 턴 결과는 버려짐). 닫힌 ID 재사용 불가 |
| `hermes_chat_*` | 위 4개의 Hermes 고정 별칭 |

half-duplex 흐름은 `open` → `send` → (pending이면 `read` 폴링) → 답 확인 → 다음 `send` → … → `close`다. 역방향 프록시가 약 60초에서 끊으므로 도구 호출 전체는 55초 안에 끝나고, `timeout_seconds`(기본 40초, 최대 45초)는 그 안에서 답을 기다리는 시간이다. 에이전트 응답이 더 오래 걸리면 백그라운드 스레드가 계속 기다리므로, 호출자는 같은 턴 안에서 `agent_chat_read`를 반복해 답을 받는다. 에이전트별 응답 제한 시간은 agent-bridge 설정을 따르고, 그 시간을 넘긴 pending 턴은 `unknown`으로 만료 처리한다.

- 세션 상태와 누적 이력은 `hermes_session.json`(git 제외)에 저장한다. 살아 있는 메시지는 세션당 최대 100개(실패 메시지는 최근 20개까지 추가 보관), 보내는 한 건은 최대 8000자, 에이전트 답은 32000자까지 보관한다. 구 형식 상태 파일의 세션 1개는 Hermes 세션으로 자동 마이그레이션된다.
- 전송 중복 방지: 진행 중인 턴이 있으면 새 전송을 `turn_in_progress`로 거부한다. `client_turn_id`(멱등 키)가 같은 재시도는 재전송 없이 현재 상태를 돌려준다(최근 20개 턴까지 기억). 상태는 전송 전에 먼저 저장한다.
- 브리지가 재시작돼 워커 스레드가 사라진 턴은 `status=unknown`, `error=interrupted_by_restart`로 표시하고 자동 재전송하지 않는다. 실패(error/unknown)한 턴의 사용자 메시지는 다음 전송 이력에서 제외되므로 같은 지시가 두 번 실행되지 않는다. 세션은 유지되므로 다음 메시지를 새로 보낼 수 있다. 에이전트별 제한 시간(agent-bridge 설정, 기본 300초)에 여유를 더한 마감 시간을 넘긴 pending 턴도 `unknown`으로 만료 처리한다. 만료·강제 종료 뒤에는 옛 에이전트 호출이 아직 돌고 있을 수 있어 새 턴과 겹칠 수 있다.
- middleware 토큰은 `tools/silent-hub/agent-bridge`의 기존 값(환경변수 `AGENT_BRIDGE_TOKEN` → `secrets.local.json` → `config.json` 순)을 읽기만 하고, 로그·감사 기록에 남기지 않는다. 감사 로그에는 시각·도구 이름·성공 여부·클라이언트 IP만 남고 본문·토큰은 남지 않는다. `config.json`에 `"agent_chat_enabled": false`를 넣으면 에이전트 도구를 노출하지 않는다. `agent_chat_enabled`가 없으면 옛 이름 `hermes_chat_enabled`를 따르고, 둘 다 있으면 `agent_chat_enabled`가 우선한다.
- Hermes 기본 모델이 `agent-bridge` 모델로 설정돼 있으면 순환 호출이 된다. 기본 모델은 agent-bridge 밖의 모델이어야 한다.

## MCP 클라이언트 캡션(연결·실행·해제)

MCP 요청이 들어오면 `tools/silent-hub/core.py`의 공유 캡션 계약(`tmp/voice-caption.json`)에 기록해 윈도우 하단 오버레이(`control-chat-ui/caption.ps1`)와 TUI Nexus 캡션 줄에 같은 문구를 띄운다. 구현은 `mcp_caption.py`에 있다.

| 이벤트 | 단계 | 표시 예 | 기본 표시 시간 |
|---|---|---|---|
| `initialize` | `mcp_connected` | `Pickle MCP 연결됨 · 로컬 127.0.0.1 · 0s` | 15초 |
| `tools/call` 시작 | `mcp_running` | `Pickle MCP 실행 중 · pickle_chat_send · TS 100.64.*.* · 3m 20s` | 30초 |
| `tools/call` 종료(성공·오류) / `DELETE /mcp` | `mcp_disconnected` | `Pickle MCP 연결 해제 · TS 100.64.*.* · 3m 20s` | 5초(이후 만료로 자동 소멸) |

- **who/what**: 클라이언트 라벨 우선순위 `X-Client-Name` 헤더 → `initialize`의 `clientInfo.name`(세션 ID별로 기억) → `User-Agent` 첫 제품 토큰 → `MCP client`(24자 제한). 실행 중에는 도구 이름(40자 제한)이 붙는다. 토큰·`Authorization` 헤더·요청 본문은 캡션에 넣지 않는다.
- **from where**: 소켓 peer가 로컬·사설(LAN) 프록시일 때만 `X-Forwarded-For` 첫 IP → `X-Real-IP` → peer 순으로 고르고, 공인/Tailscale 클라이언트가 보낸 전달 헤더는 쓰지 않는다. IP는 `로컬`(127.0.0.1·::1 전체), `TS`(Tailscale 100.64.0.0/10·fd7a:115c:a1e0::/48), `LAN`(10/8·172.16/12·192.168/16·링크로컬), `원격`으로 구분하고 호스트 식별 부분은 가려 최소 표기한다(예: `100.64.*.*`, `fd7a:115c:*`). 잘못된 IP는 생략한다 (secret-ok: 100.64.0.0/10은 Tailscale CGNAT 대역 표기).
- **how long**: `initialize`에서 세션 연결 시각을 기억해 경과 시간을 `12s`·`3m 20s`·`1h 05m`로 붙인다. 연결 시각을 모르는 세션(서버 재시작 등)에는 지어내지 않고 생략한다. 표시 중에는 1초마다 문구를 다시 써서 팝업과 TUI의 경과 시간이 같이 늘어난다(만료 시각·TTL은 바꾸지 않는다).
- 음성 대화 캡션(`recording`·`speaking`)이 만료 전까지 살아 있으면 MCP 캡션은 그 단계를 덮어쓰지 않는다(`core.caption_voice_active`).
- 캡션 기록·오버레이 실행이 실패해도 MCP 응답은 그대로 돌아간다(오류는 삼킨다).
- **팝업 지연 최적화**: `core.spawn_caption_window(base_dir=...)` 공용 헬퍼는 한 번 띄운 오버레이(`caption.ps1`, POSIX는 `caption_posix.py`)를 재사용한다. 오버레이가 `tmp/voice-caption.json`을 150ms 간격으로 감시하며 문구·점 색을 바꾸고 만료되면 스스로 숨기며, PID 파일(`tmp/voice-caption.pid`) mtime을 1초마다 하트비트로 갱신한다. 하트비트가 신선하고 프로세스가 살아 있으면 새로 띄우지 않고(요청 스레드를 막는 `taskkill` 없음), 멈춘 이전 오버레이 정리만 백그라운드에서 한다. 서버 시작 시 `prewarm_caption()`이 오버레이를 미리 띄워 첫 요청부터 바로 표시한다. 오버레이는 부모 PID가 끝나면 함께 종료한다.
- `config.json`에 `"caption_enabled": true`(기본 켜짐, `false`면 끔)를 두면 MCP 캡션을 끌 수 있다.

### 연결·해제 트레이 알림(좌하단 풍선·알림음)

캡션과 별도로, 윈도우 트레이(`platform-windows/tray-status.ps1`)가 허브 업데이트 알림과 **같은 정본 `Show-TrayNotice`**(로그 `tmp/logs/tray-events.log` + `NotifyIcon.ShowBalloonTip` 풍선, Windows 기본 알림음)로 MCP 연결/해제를 알린다. 트레이 풍선은 알림 영역이 있는 화면 쪽(왼쪽 정렬 작업 표시줄이면 왼쪽 아래)에 뜬다.

- **이벤트 계약**: `mcp_caption.py`가 의미 있는 세션 전환에만 `tmp/mcp-session-event.json`을 원자적으로 쓴다: `{"seq": 1, "kind": "connected"|"disconnected", "text": "...", "ts": ...}`. `seq`는 파일의 마지막 값 + 1로 단조 증가하고(서버 재시작·캡션 덮어쓰기 뒤에도 유지), 문구는 캡션과 같은 마스킹·정규화를 쓴다(`Pickle MCP 연결됨 · 로컬 127.0.0.1 · 0s`, `Pickle MCP 연결 해제 · TS 100.64.*.* · 3m 20s`). 토큰·`Authorization`·요청 본문은 넣지 않는다.
- **알림 대상**: 새 세션의 `initialize`(연결됨)와 `initialize`로 알던 세션의 `DELETE /mcp`(연결 해제)만. 같은 세션의 반복 `initialize`, 모르는 세션·반복 `DELETE`, 매 `tools/call`의 시작·종료, 1초 경과 시간 갱신 틱은 이 파일을 쓰지 않아 알림·소리가 울리지 않는다.
- **트레이 폴링**: 트레이 1초 타이머가 `Invoke-McpSessionNotice`로 이 파일을 읽어 `seq`가 지난 이벤트만 `Show-TrayNotice -Text <text> -TipIcon Info`로 한 번 띄운다. 트레이 시작 시 현재 `seq`를 기준선으로 잡아 이미 있던 이전 이벤트는 재시작 뒤 다시 울리지 않는다.
- **스팸 방지**: 정본 `Show-TrayNotice`의 같은 문구 60초 dedup을 그대로 쓴다. 연결됨(`…연결됨…`)과 연결 해제(`…연결 해제…`)는 문구가 달라 전환이 서로 막히지 않고, 같은 전환이 60초 안에 반복되면 조용하다.
- **꺼진 환경**: `"caption_enabled": false`면 캡션과 이 이벤트 파일을 모두 쓰지 않는다. Linux/헤드리스에는 `tray-status.ps1`이 없어 이벤트 파일이 남아도 아무것도 띄우지 않고 크래시 없이 동작한다.

## 테스트

```bash
python3 -m unittest discover -s tools/silent-hub/remote-mcp -p 'test_*.py'
python3 -m unittest discover -s tools/silent-hub/remote-mcp/tests
```

`tests/` 7개 파일(인증 다이제스트·MCP 계약 매트릭스·`/health` 계약·포트 기본값·설정 값 주입·토큰 경량화·상태 프로브)과 루트의 세션 도구 테스트를 포함한다. 상태 프로브 테스트는 실제 네트워크·`tailscale`·`muse-cli`·`git` 호출 없이 가짜 실행기·포트 프로브·헬스 프로브를 주입한다.
