# pickle-remote-bridge (`HTTPS 443` 화이트리스트 원격 실행 브리지)

SSH 클라이언트(`ssh`/`scp`/`paramiko`)가 없는 격리 환경(`Pickle` 등)에서, **허용 포트 `443`(HTTPS)** 만으로 원격 장비의 **사전 허용된 명령(`actions`)** 만 안전하게 실행하기 위한 경량 브리지다.

## 보안 원칙

- **Fail-closed**: `REMOTE_BRIDGE_TOKEN` 환경변수가 비어 있으면 서버가 기동하지 않는다.
- **임의 명령 실행 불가**: `shell=False` 고정, 요청 본문의 `action`이 `config.json`에 등록돼 있지 않으면 즉시 `403` 거부.
- **로컬 바인딩**: 서버 자체는 `127.0.0.1:8790`에만 붙이고, 외부는 **Synology DSM 리버스 프록시 / Caddy / Cloudflare Tunnel** 등 `HTTPS 443`으로 감싼다.
- **감사 로그**: 실행·거부·타임아웃 이력을 `audit.jsonl`에 남긴다 (토큰 원문은 기록하지 않음).

## 실행 (원격 PC / NAS)

Windows(`run.ps1`)는 공용 `tools/bw-session/Get-SilentSecret.ps1`로 **`환경변수 → Bitwarden CLI(bw-session)`** 순서로 `REMOTE_BRIDGE_TOKEN`을 읽는다.

```bash
cd tools/pickle-remote-bridge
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

## Pickle 세션 대화 도구 (MCP)

`config.json`의 `actions`와 별도로, MCP `tools/list`에 세션형 대화 도구 4개가 항상 붙는다. 실제 UI 조작은 `tools/control-chat-ui/backends/legacy_focus.ps1` 워커를 재사용한다.

| 도구 | 하는 일 |
|---|---|
| `pickle_chat_open` | 세션을 열고 ID 반환. 주제 알림 첫 메시지를 보내고 답을 기다림. 한 번에 1개만 허용 |
| `pickle_chat_send` | 세션 ID+메시지 전송 후 답이 올 때까지 도구 호출 안에서 폴링 대기. 제한 시간 초과 시 세션 유지, `timed_out=true` |
| `pickle_chat_read` | 워터마크 이후 새 메시지만 읽기 |
| `pickle_chat_close` | 종료 메시지 후 세션 닫기. 닫힌 ID 재사용 불가 |

- 세션 상태는 `chat_session.json`(git 제외)에 저장한다.
- 전송은 창 포커스와 클립보드를 건드린다. 사용자가 desktop을 쓰는 중에는 호출하지 않는다.
- 사용량 한도(매일 04:00 KST 충전) 중에는 `quota_limited` 오류를 돌려준다.
- 역방향 프록시가 약 60초에서 끊으므로 도구 호출 전체(상태 확인·기준선 읽기·전송·답 폴링)에 55초 마감 시간을 건다. `timeout_seconds`(기본 30초, 최대 45초)는 그 예산 안에서 답을 기다리는 시간이다. 답이 늦으면 `timed_out=true`로 돌아오고 `pickle_chat_read`로 이어 읽는다. 화면 확인 간격(`poll_seconds`) 기본값은 3초다.
- 세션 상태는 전송 전에 먼저 저장한다. 전송 결과가 불명(워커 제한 시간 초과)이면 `send_unknown=true`로 돌아오고 세션이 유지돼, 다시 열어도 중복 전송되지 않는다. 전송이 확실히 실패한 경우에만 세션을 되돌린다.
- 워커 요청마다 식별자(`request_id`)를 넣고 결과 파일도 식별자별로 나눠 대조하므로, 제한 시간을 넘긴 이전 워커의 낡은 결과가 다음 호출에 섞이지 않는다. 전송은 중복 실행을 막기 위해 다시 깨우지 않는다. 요청·결과 임시 파일은 본문이 남지 않게 사용 후 지우고, 제한 시간 초과 시 요청 파일은 본문 없는 무효 요청으로 덮는다.
- 주의: 로컬 `control-chat-ui` MCP와는 잠금이 공유되지 않는다. 두 통로를 동시에 쓰면 같은 피클 창에 붙여넣기가 끼어들 수 있으니 한 번에 한 통로만 쓴다.
- 입력란에 사용자가 쓰던 글이 있으면 워커가 `input_not_empty`로 중단하고 붙여넣지 않는다.
- 워커 예약 작업 `pickle-chat worker`는 고정 요청 파일(`%TEMP%\pickle-chat\request.json`)을 가리키게 한 번만 등록한다. 브리지 프로세스(Medium 토큰)는 SSH(High)에서 만든 예약 작업을 수정할 수 없어, 요청마다 작업을 다시 등록하는 방식은 통하지 않는다. 등록이 없으면 도구가 등록을 시도하고, 권한이 막히면 `chat worker task not registered` 오류를 돌려준다. 그때는 관리자 권한 또는 SSH 세션에서 아래를 한 번 실행한다.

```powershell
$dir = Join-Path $env:TEMP 'pickle-chat'
New-Item -ItemType Directory -Force $dir | Out-Null
$req = Join-Path $dir 'request.json'
$a = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$PWD\tools\control-chat-ui\backends\legacy_focus.ps1`" -RequestFile `"$req`""
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
Register-ScheduledTask -TaskName 'pickle-chat worker' -Action $a -Principal $p -Force
```

## 테스트

```bash
python3 -m unittest discover -s tools/pickle-remote-bridge -p 'test_*.py'
```
