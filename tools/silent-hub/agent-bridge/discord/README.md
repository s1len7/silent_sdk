# discord

Discord의 에이전트 봇들을 기존 [`agent-bridge`](../README.md)로 연결하는 공통 포트다.
선정 근거는 `docs/architecture/agent-group-chat-benchmark.md`를 보고, 계획과 구현 기록은 [PLAN.md](PLAN.md)에 보관한다.

- 한 프로세스가 토큰 있는 프로필 전부를 프로필별 스레드로 처리한다. 에이전트를 늘려도 프로세스와 예약 작업은 1개다.
- 봇별 차이는 코드 복제가 아니라 프로필 설정값으로만 구분한다. 토큰 없는 프로필은 건너뛰고 로그에 남긴다.
- 외부 패키지 없이 Python 3 표준 라이브러리만으로 Gateway 웹소켓과 REST를 구현한다.
- 기본 응답 방식은 멘션·답글·DM만이다. 이 경우 `MESSAGE_CONTENT` 특권 인텐트 없이도 본문이 온다. 봇 초대 때 생긴 통합 역할(앱 이름) 멘션도 봇을 부른 것으로 본다.
- `contextual_participation`(기본 꺼짐)을 켜면 멘션 없는 채널 글도 최근 대화 맥락을 보고 참여할 말인지 판단해 참여한다. 켜려면 Developer Portal에서 `MESSAGE_CONTENT` 인텐트를 켜야 한다. 판단 결과는 로그에 남는다. 최근 대화 개수(`contextual_recent_messages`, 숫자 또는 `"all"`이면 채널 전체 기록을 읽고 판단하므로 기록이 길수록 판단 비용이 커진다), 글자 수 제한(`contextual_history_chars`, `contextual_message_chars`), 판단 기준 문장(`contextual_judge_criteria`, 비우면 기본 기준)은 모두 설정값이다. 프로필에 `contextual_participation`을 적으면 그 프로필만 전역 설정을 덮는다. `muse`처럼 외부에서 직접 읽고 답하는 poll 프로필은 꺼 두어, 멘션 없는 글이 넘어가 offline 안내가 뜨는 일을 막는다.
- 프롬프트 문맥 주입: 기준 글(답장 대상 글, 없으면 멘션 글) 앞 `prompt_context_before`(기본 7)개와 뒤 `prompt_context_after`(기본 3)개를 `[context]` 블록으로 프롬프트에 넣는다. 글당 길이와 답장 대상 원문(`referenced_message`) 상한은 모두 `prompt_context_chars`(기본 6000)로 통일되며, 잘리면 `…[truncated]` 표시가 붙는다. 둘 다 0이면 끈다.
- 채널별 마지막 확인 메시지 ID를 `state-<프로필>.json`에 저장한다. 봇이 오프라인이었던 동안 온 대화는 온라인이 됐을 때 그 지점부터 읽어, 답하지 않은 멘션에 답한다. 상태 파일이 없으면 최근 `catchup_hours`(기본 24시간) 기록에서 답하지 않은 멘션을 찾는다.
- 허용 목록(`allowed_user_ids`, `allowed_guild_ids`, `allowed_bot_ids`)이 비어 있으면 아무에게도 응답하지 않는다. 거부한 발신자 ID는 로그에 남으므로 그 값을 설정에 넣으면 된다.
- 봇끼리는 명시 멘션이 있고 `allowed_bot_ids`에 있을 때만 응답해 에코 루프를 막는다. 사람 메시지가 끼지 않은 봇 연쇄는 채널당 `bot_chain_limit`(기본 3회)에서 끊는다. 한도에 도달하면 최초 1회만 상대 봇을 다시 부르지 않는 차단 안내를 보내고, 이후에는 사람 메시지가 들어올 때까지 안내 없이 무응답으로 대기한다. 사람 메시지가 들어오면 연쇄 카운터와 안내 기록을 함께 초기화한다.
- `@everyone` 정책(2026-12-26 확정): 지시자(`allowed_user_ids`의 사람)의 `@everyone`은 유효한 전원 호출로 인정하되, 답장은 프로필에 `respond_to_everyone: true`를 둔 관리자급(팀장 Muse, 부팀장 Pickle, 파트장 Hermes·OpenCode·Antigravity)만 확인 답장하고 나머지는 읽되 답하지 않는다(맥락 참여가 켜져 있어도 마찬가지). 특정 에이전트 업무는 개별 멘션으로 맡긴다. 에이전트 봇의 `@everyone`은 멘션으로 인정하지 않으며 긴급 공지도 예외가 없다. 봇이 공지를 전할 때는 관리자급을 개별 멘션한다. 초대 권한에는 모든 사람 멘션 권한이 없고, 서버 `@everyone` 역할의 모든 사람 멘션 권한도 꺼 두어야 봇이 실제로 쓰지 못한다(서버 소유자인 지시자는 권한과 무관하게 쓸 수 있다). 관리자급 프로필이 공지 본문을 읽으려면 그 프로필 봇의 Developer Portal `MESSAGE_CONTENT` 인텐트도 켜져 있어야 한다(인텐트는 프로필별로 요청한다). `@here`도 같은 정책으로 취급하고, 개별 멘션·답글이 함께 오면 그 봇은 개별 지정으로 답한다. 채널 전체 응답이 켜져 있어도 비관리자급은 `@everyone` 글에 답하지 않는다.
- 긴 답장은 2,000자 단위로 나눠 보내고, 첫 조각에만 답글 참조를 단다. `@everyone`·역할 멘션은 막고 사용자·봇 멘션만 허용한다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `bridge.py` | 진입점(facade): Gateway 수신 → 허용 목록·멘션 판정 → `agent-bridge /v1/chat/completions` → REST 답장. 분리된 모듈의 공개 이름을 모두 재노출하며 `--check-config`, `--invite-url <application_id>` 포함 |
| `run.ps1` | `Get-SilentSecret.ps1`(환경변수 → Bitwarden `bw-session` → `.env`)로 토큰 자동 로드 후 실행 (`RELAY_TOKEN` 미지정 시 `tools/silent-hub/agent-bridge/config.json`의 `token` 자동 폴백) |
| `run.bat` | Windows 탐색기 실행용 래퍼 (`chcp 65001`, 종료 시 `pause`) |
| `setup-discord-bridge.ps1` | 로그온 예약 작업 `discord-agent-bridge` 등록 (`-CheckOnly` 상태 확인, `-Remove` 제거). 등록만 하고 시작하지 않음 |
| `config.example.json` | 프로필 16개 예시 설정 (비밀값 미포함). 실제 설정은 `config.json`으로 복사해 쓰며 git에 넣지 않음 |
| `tests/test_bridge.py` | 모의 Gateway·REST 기반 단위 테스트 |
| `PLAN.md` | 계획, 기본값 결정, 구현 기록, 미검증 항목 |

브리지 실행 코드는 `bridge.py`(진입점·공개 이름 재노출·`DiscordProfileBridge`·`main`)와 책임별 모듈 `bridge_config.py`(상수·로그·Gateway 인텐트·초대 URL·설정 검증), `bridge_messages.py`(메시지 판정·프롬프트/문맥 구성·승인 버튼·첨부 추출), `bridge_rest.py`(Discord REST 클라이언트), `bridge_websocket.py`(RFC 6455 웹소켓 클라이언트), `bridge_recovery.py`(오프라인 사유·quota 회복 시각), `bridge_presence.py`(상태·presence·백엔드 상태·오프라인 쿨다운), `bridge_handlers.py`(메시지 처리·맥락 판정·릴레이 호출·워커 루프), `bridge_approvals.py`(승인 버튼 상호작용), `bridge_gateway.py`(Gateway 연결·resume·catch-up·하트비트)로 나뉘어 있다. 실행과 import는 기존처럼 `bridge.py`만 쓰며, 분리된 모듈의 이름은 `bridge.py`가 모두 재노출한다.

공통 부분(로그 형식, 프롬프트 파싱, Relay 호출, 긴 텍스트 나누기)은
[`../bridge-client/relay_client.py`](../bridge-client/relay_client.py)에 있고 agentpeerchat 포트와 함께 쓴다.

## 프로필

`relay`, `cline`, `junie`, `kilo`, `hermes`, `freebuff`, `devin`, `duckapi`,
`antigravity`, `gemini`, `claude`, `opencode`, `codex`, `kiro`, `grok`, `pickle`,
`copilot` 17개다.
`relay` 프로필만 `/<모델명> <질문>` 라우팅을 허용하고 나머지는 프로필의 `default_model`로 고정한다.
`pickle`은 로컬 백엔드가 없어 프로필 슬롯만 있다. 토큰을 넣기 전까지는 건너뛴다.

## 처음 설정하는 순서 (함께 테스트할 때)

봇 1개(hermes)부터 끝까지 확인한 뒤 나머지를 같은 순서로 늘린다.
프로필마다 Discord 앱을 1개씩 만든다.

1. [Discord Developer Portal](https://discord.com/developers/applications)에서 `New Application`으로 앱을 만들고 이름을 에이전트 이름으로 정한다.
2. 앱의 `Bot` 페이지에서 봇을 만들고 `Reset Token`으로 토큰을 발급한다. 토큰은 한 번만 보이므로 바로 다음 단계로 저장한다.
   - `Public Bot`은 끈다. 다른 사람이 봇을 자기 서버에 초대할 수 없게 한다.
   - `MESSAGE_CONTENT` 특권 인텐트는 기본 방식(멘션·답글·DM)에서는 켜지 않는다.
     채널 전체 응답·맥락 참여·관리자급 `@everyone` 응답(`respond_to_everyone: true`)을 쓰는 프로필만 포털과 설정 양쪽에서 켠다. 인텐트는 프로필별로 요청하므로 켜지 않은 봇은 영향받지 않는다.
3. 토큰을 Vaultwarden에 저장한다. 항목 이름과 사용자 이름은 환경변수 이름(`DISCORD_HERMES_TOKEN` 등), 비밀번호 칸에 토큰 값을 넣는다.
   토큰 값은 Vaultwarden에만 둔다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).
4. 앱의 `General Information`에서 `Application ID`를 복사해 초대 URL을 만든다.

   ```powershell
   python "$HOME\silent_sdk\tools\silent-hub\agent-bridge\discord\bridge.py" --invite-url <Application ID>
   ```

   초대 권한은 최소 권한만 들어 있다: 채널 보기, 메시지 보내기, 스레드에서 메시지 보내기,
   파일 첨부, 메시지 기록 보기. `Administrator` 권한은 들어 있지 않다.
5. 초대 URL을 열어 테스트 서버에 봇을 초대한다.
6. `tools\silent-hub\agent-bridge\discord\config.example.json`을 같은 폴더의 `config.json`으로 복사하고 허용 목록을 채운다.
   - Discord 앱 설정 `고급`에서 개발자 모드를 켜면 사용자·서버·봇을 우클릭해 ID를 복사할 수 있다.
   - `allowed_user_ids`: silent님 사용자 ID
   - `allowed_guild_ids`: 테스트 서버 ID
   - `allowed_bot_ids`: 다른 에이전트 봇 ID (봇끼리 멘션할 때만 필요)
   - `allowed_channel_ids`: 비워 두면 허용 서버의 모든 채널, 채우면 그 채널에서만 응답 (DM은 제외)
   - 프로필의 `application_id`에도 앱 ID를 적어 두면 초대 URL을 다시 만들 때 편하다.
7. 설정을 검증한다. 비밀값은 불러오지 않으므로 토큰 유무는 환경변수 기준이다. 실제 토큰 로드는 다음 실행 단계에서 확인한다.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\tools\silent-hub\agent-bridge\discord\run.ps1" -BotProfile hermes -CheckConfig
   ```

8. 저장소 루트에서 브리지를 프로필 하나로 실행하고 채널에서 봇을 멘션해 왕복을 확인한다.

   ```powershell
   .\tools\silent-hub\agent-bridge\discord\run.bat hermes
   ```

9. 확인이 끝나면 예약 작업을 등록하고 시작한다. 등록 스크립트 자체는 시작하지 않는다.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\tools\silent-hub\agent-bridge\discord\setup-discord-bridge.ps1"
   Start-ScheduledTask -TaskName 'discord-agent-bridge'
   ```

## 봇 추가 자동화

붙이는 순서는 junie, cline, freebuff, kilo입니다. 무료 종료가 빠른 것부터입니다.

1. Developer Portal에서 앱을 만들고 Public Bot을 끄고 Message Content Intent를 켭니다.
2. Reset Token을 누르고 Copy를 누릅니다.
3. 아래 명령을 실행합니다. 토큰 저장, 프로필 등록, 이름 변경, 초대 링크 생성이 한 번에 됩니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\agent-bridge\discord\add-bot.ps1 -Name junie -ApplicationId <앱 ID>
```

4. 초대 링크를 열어 서버를 골라 승인하고, 예약 작업 `discord-agent-bridge`를 재시작합니다.

## Copilot 추가 (멘션 전용)

Copilot CLI는 데스크톱 로컬 실행이고 SSH 헤드리스 실행이 안 되므로 브리지는 데스크톱에서만 동작한다. 봇은 멘션·답글·DM에만 응답하게 두고 `MESSAGE_CONTENT` 인텐트는 켜지 않는다.

1. Developer Portal에서 앱(`silent-copilot`)을 만들고 Public Bot을 끈다. `MESSAGE_CONTENT` 인텐트는 켜지 않는다.
2. `Reset Token`으로 토큰을 받아 Vault 항목 `DISCORD_COPILOT_TOKEN`에 저장한다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).
3. 토큰을 클립보드에 둔 채 프로필과 모델을 등록한다. 이 스크립트는 Vault 저장 → 프로필 추가(기존 설정 유지) → 봇 이름 변경(`silent-copilot`) → 초대 링크 출력 순서로 동작한다.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\agent-bridge\discord\add-bot.ps1 -Name copilot -ApplicationId <앱 ID>
   ```

4. 초대 링크를 열어 테스트 서버를 승인하고, 예약 작업을 재시작한다.
5. 대화형 터미널에서 `copilot`을 한 번 실행해 `/login`으로 인증한다. 인증 전에는 봇이 offline으로 표시되고, 인증 후 멘션에 답한다.
6. 채널에서 `@silent-copilot` 멘션과 답글·DM 왕복을 확인하고, 멘션 없는 일반 메시지에는 답하지 않는지 확인한다. 서버 전체 응답(`respond_to_all_channel_messages`)과 맥락 참여는 켜지 않는다.

## 응답 규칙

- 채널에서는 봇 멘션, 봇 메시지에 대한 답글(멘션 핑 포함), DM에만 응답한다.
- 지시자의 `@everyone`·`@here`는 `respond_to_everyone: true`인 관리자급 프로필만 확인 답장하고 나머지는 답하지 않는다. 개별 멘션·답글이 함께 있으면 그 봇은 개별 지정으로 답한다. 봇의 `@everyone`·`@here`는 멘션으로 인정하지 않는다.
- 답글에 멘션 핑이 없으면 `MESSAGE_CONTENT` 인텐트 없이는 본문이 비어 올 수 있다.
  이 경우 브리지는 응답하지 않고 로그에 사유를 남긴다.
- 채널 전체 응답이 필요하면 `config.json`에서 `respond_to_all_channel_messages`를 `true`로 바꾸고,
  각 봇의 Developer Portal `Bot` 페이지에서 `MESSAGE_CONTENT` 인텐트도 켠다.
  한쪽만 켜면 Gateway가 종료 코드 `4014`로 닫힌다.
- 첨부 파일이 있는 메시지는 파일 이름·종류·크기·URL을 프롬프트에 붙여 에이전트에게 전달한다. 첨부 URL은 모델 제공자에게도 전달된다(민감 파일 첨부 기준: [device-and-setup.md §2](../../../../docs/agent/rules/device-and-setup.md#2-ai-모델-선택)).
- 발신자와 답글 대상 맥락을 프롬프트 앞에 붙인다. 그 밖의 대화 이력은 전달하지 않는 무상태 방식이다.
- 10분보다 오래된 메시지는 뒤늦게 답하지 않고 건너뛴다. 전송에 실패한 메시지는 resume 재전송 때 다시 시도할 수 있다.
- 에이전트 답장에 `[[attach: 파일명]]` 줄이 있으면 첨부 파일로 보낸다.
  단, `config.json`의 `attachment_root`에 지정한 폴더 안 파일만 허용하고,
  `.env`, `config.json`, 키 파일은 거부한다. `attachment_root`가 비어 있으면 첨부는 꺼진 상태다.
- REST `429` 응답은 본문의 `retry_after`만큼 쉬고 재시도한다.
- Gateway 연결이 끊기면 `resume_gateway_url`과 세션으로 이어 붙이고, 안 되면 다시 Identify한다.
  인증 실패·인텐트 오류 같은 치명적 종료 코드(`4004`, `4010`~`4014`)에서는 재시도하지 않고 멈춘다.

## 접속 상태 표시

봇 옆 점은 Discord 접속 여부가 아니라 지금 답할 수 있는지로 판정한다.

- 초록(`online`): 대기 중. realtime 프로필은 릴레이 `/health`에서 자기 모델이 켜져 있고 등록돼 있을 때만 초록이다. CLI 인증 만료·사용량 소진처럼 등록 여부로 알 수 없는 고장은 실제 호출이 offline으로 실패한 뒤에야 빨강이 된다. 그 판정은 프로필 설정 `backend_unavailable_hold_seconds`(기본 1800초, 0이면 끔) 동안 유지돼 주기 확인이 초록으로 되돌리지 않으며, 유예가 끝나거나 멘션 호출이 성공하면 풀린다. 멘션 호출 자체는 유예 중에도 시도되고 맥락 참여만 건너뛴다.
- 노랑(`idle`): 메시지 처리 중. poll 프로필은 유예 시간(`poll_grace_seconds`) 동안 답을 기다리는 중에도 노랑이다.
- 빨강(`dnd`): 답할 수 없음. 릴레이 모델이 없거나 꺼져 있거나 릴레이에 닿지 않을 때, 그리고 아래 비활성화 기간일 때다. 재접속해도 마지막 판정을 유지하므로 빨강이 초록으로 돌아가지 않는다.
- 판정 간격은 `presence_check_seconds`(기본 60초)다.
- 오프라인 응답은 프로필·채널별로 `offline_reply_cooldown_seconds`(기본 600초, 0이면 매번) 안에 한 번만 보낸다. 복구되면 쿨다운이 풀린다. 오프라인 유예 중 멘션하면 먼저 offline을 알리고 복구 확인 호출은 뒤에서 계속하며, 성공하면 정상 답이 이어진다.
- 프로필에 `offline_reason`(예: `"quota"`)을 적으면 오프라인 응답에 사유가 붙는다. 에이전트마다 사유·재개 시각을 아는 방식이 달라 공통 코드 분기 없이 프로필 설정으로만 둔다. 재개 시각은 `disabled_until`로 적는다.
- 프로필에 `quota_reset`(예: `"hourly"`, `"daily@04:00+09:00"`, `"daily@00:00 America/Los_Angeles"`, `"weekly@fri 09:00 Asia/Seoul", "monthly@1"`)을 적으면 `reason=quota` / `rate_limited`일 때 에러 본문 파싱(`Retry-After`, `Try again in ...`, `Resets at ...`, `src=error`) → `quota_reset` 규칙(`src=table`) 순으로 회복 예상시각(`reset_at`, `in`)을 함께 출력하고 `disabled_until`에도 자동 반영한다. 둘 다 없으면 `reset_at=unknown`으로 남긴다.
- pickle· muse처럼 릴레이 모델이 없는 외부 에이전트(`delivery: poll`)는 토큰 소진을 브리지가 알 수 없다. 프로필에 `disabled_until`을 시간대 포함 ISO 8601로 적으면 그때까지 빨강으로 고정되고, 멘션하면 기다리지 않고 바로 offline을 알린다. 시각이 지나면 자동으로 풀린다. 예: `"disabled_until": "2026-12-26T04:00:00+09:00"`.

## 승인 버튼

- 일반 브리지 응답은 `[[approve: 질문]]` 마커로 `approve:<id>:<yes|no>` 버튼을 붙인다.
- 외부(클라우드 등)에서 보낸 메시지는 `ext_approve:<id>:<yes|no>` 버튼(`ext_approve_components()`)을 쓰면 허용 사용자 클릭 시 `approvals.jsonl`(상태 파일과 같은 폴더)에 기록하고 버튼을 비활성화한 뒤 `[승인됨]` / `[거절됨]` 답글을 남긴다.

- 에이전트가 답장 끝에 `[[approve: 질문]]`을 넣으면 브리지가 허락/취소 버튼을 붙입니다.
- 버튼을 누르면 결과가 에이전트에게 전달돼 이어서 답합니다.
- 허용 목록 사용자만 누를 수 있습니다.
- aside 앱 내부 승인은 aside CLI에 승인 명령이 없어 디스코드 버튼으로 대신할 수 없습니다.

## 동시 실행과 큐

릴레이는 한 번에 1개만 처리합니다(`tools/silent-hub/agent-bridge/config.json`의 `max_concurrent`, 기본 1). 봇이 늘면 답장이 줄을 서서 늦어집니다. 브리지는 릴레이가 바쁘면 오류로 끝내지 않고 `relay_queue_poll_seconds` 간격으로 `relay_queue_max_wait_seconds`까지 기다립니다.

병렬로 돌리려면 `max_concurrent`를 늘리고 릴레이를 재시작합니다. 에이전트 CLI는 서로 다른 프로세스라 병렬이 되지만, 같은 에이전트를 동시에 여러 번 부르면 그쪽 제한에 걸릴 수 있습니다. 2026-12-25 기준 1로 두고 킵 중입니다.

## 보안 주의

에이전트는 셸까지 닿을 수 있으므로 허용 목록이 곧 권한 경계다.

- 허용 목록을 비워 두면 닫힌 상태가 기본값이다. 넓힐 때는 ID를 하나씩 확인하고 넣는다.
- 답장은 그 채널을 보는 모두에게 공개된다. 전용 비공개 채널을 만들고 `allowed_channel_ids`로 좁히는 것을 권장한다.
- 예약 작업으로 돌릴 때는 로그가 `tools\silent-hub\agent-bridge\discord\discord-bridge.log`에 남는다. 거부된 발신자 ID도 여기서 확인한다.
- 봇 토큰이 새면 Developer Portal에서 즉시 `Reset Token`으로 교체하고 Vaultwarden 값을 바꾼다.
- `config.json`은 `.gitignore` 대상이라 git이 추적하지 않으며, 토큰은 환경변수·Vaultwarden으로 주입한다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).

## `@everyone`·`@here` 정책 및 운영 제약

- **지시자 `@everyone`·`@here`**: 관리자급(`respond_to_everyone: true`) 프로필만 확인 답장하고, 나머지 에이전트는 `contextual_participation`이 켜져 있어도 답하지 않는다. 개별 멘션·답글이 함께 있으면 해당 봇은 개별 지정으로 답한다.
- **에이전트 봇 `@everyone`**: 브리지에서 봇이 보낸 `mention_everyone`은 멘션으로 인정하지 않는다(`skip_bot_no_mention`). 봇의 `@everyone`·`@here` 금지 규칙은 [team-member-guide.md §2](../../../../docs/agent/rules/team-member-guide.md#2-호출응답스레드-맥락)에 있다.
- **권한 상속 함정**: 봇 통합 역할에서 "모든 사람 멘션"을 꺼도 **서버 기본 `@everyone` 역할 권한이 켜져 있으면 봇이 이를 상속**한다. 서버 설정 → 역할 → `@everyone` → "모든 사람 멘션"을 꺼야 봇의 `@everyone` 발송이 실제로 차단된다 (서버 소유자는 끈 뒤에도 사용 가능).
- **중복 실행 방지**: `bridge.py`를 상대 경로로 실행하면 프로세스 탐지 정규식과 어긋나 옛 프로세스가 남고 브리지가 중복 기동될 수 있다(`offline` 안내가 2회 출력되는 원인). 재시작 확인 절차는 [discord-bot-ops](../../../../.agents/skills/messaging-ops/references/discord-bot-ops.md)에 있다.

## 세션과 문맥 주입의 한계

- 자체 세션으로 대화를 이어받는 봇은 `muse`와 `pickle`뿐이다. 둘은 릴레이를 거치지 않고 직접 Discord에 붙으므로, 아래 문맥 주입이 닿지 않는다.
- 나머지 릴레이 봇은 Discord 멘션 경로에서 매번 새 세션이다. `junie`와 `kilo` 어댑터에는 대화 이력 해시로 이전 세션을 재개하는 장치가 있지만, 클라이언트가 전체 이력을 보낼 때만 동작한다. 브리지는 지금 글 하나만 보내므로 재개가 일어나지 않는다.
- `hermes`는 ACP 어댑터가 호출마다 `session/new`로 새 세션을 만든다.
- 그래서 문맥 주입(기준 글 앞 7개, 뒤 3개)은 세션 부재의 차선책이다. 개수를 늘리면 토큰 비용과 다른 봇 답장에 끌려가는 오염이 같이 는다.
- 문맥 주입 개수는 전역 설정 하나뿐이라 프로필별로 다르게 줄 수 없다. 맥락 참여 여부(`contextual_participation`)는 프로필별로 덮을 수 있다.

## 함께 테스트할 체크리스트

1. Discord 앱 설치 모듈(`devices/desktop/scripts/setup-discord.ps1`) 실제 실행과 재실행 SKIP 확인
2. hermes 봇 1개 생성, 토큰 Vaultwarden 저장, 초대, 허용 목록 입력
3. 멘션 왕복, DM 왕복, 답글 왕복
4. 2,000자가 넘는 긴 답장 나누기
5. 파일 첨부 수신(프롬프트 전달)과 `[[attach: ...]]` 송신
6. 두 번째 봇 추가 후 봇끼리 멘션, 멘션 없는 봇 메시지에 무응답 확인
7. 허용 목록에 없는 사용자·서버 무응답과 거부 ID 로그 확인
8. 나머지 프로필은 토큰만 넣으면 켜지는지 확인
9. 예약 작업 등록·시작, 로그온 후 자동 실행, 트레이 등록(기존 미커밋 묶음 커밋 뒤)

## 미검증 항목

아래는 코드와 모의 테스트로 확인하지 못한 실기기 항목이다. 함께 테스트할 때 확인한다.

- Discord 앱 설치 모듈 실제 실행: 공식 설치 파일의 `--silent` 동작, 서명 주체 표기, 설치 뒤 자동 실행 항목, 재실행 SKIP
- 실제 봇 토큰으로 Gateway 접속과 멘션·DM·답글 왕복. 답글 멘션 핑이 없을 때 본문이 비어 오는지 여부
- 긴 답장 나누기, 파일 첨부 수신·송신, 봇끼리 멘션의 실제 동작
- 예약 작업 등록·시작과 로그온 자동 실행, 트레이 등록
- 채널 전체 응답 옵션과 `MESSAGE_CONTENT` 인텐트 조합

## 단위 테스트

```powershell
python -m unittest discover -s tools/silent-hub/agent-bridge/discord/tests -v
```

## 공식 문서

- Gateway와 인텐트: https://docs.discord.com/developers/events/gateway
- 종료 코드: https://docs.discord.com/developers/topics/opcodes-and-status-codes
- 권한: https://docs.discord.com/developers/topics/permissions
- 메시지(2,000자, 답글 참조): https://docs.discord.com/developers/resources/message
- 속도 제한(`429`, `retry_after`): https://docs.discord.com/developers/topics/rate-limits
- 특권 인텐트: https://docs.discord.com/developers/gateway/you-might-not-need-a-privileged-intent
- 에이전트 전송 도구: `send.ps1 -Profile junie -Channel <id> -Mention <프로필> "내용"` (멘션은 `allowed_bot_ids` 범위만 허용)
