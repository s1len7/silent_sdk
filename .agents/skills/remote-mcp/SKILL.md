---
name: remote-mcp
description: remote-mcp HTTPS MCP 브리지(desktop 허용 목록 원격 실행)에 붙어 도구를 조회·호출하고 상태를 진단할 때 쓴다. /health 무인증 5필드와 Bearer 인증, ?compact=1&group=muse|core|chat 토큰 경량화, bridge_restart 직후 끊김, muse_status 필드 해석을 다룬다.
metadata:
  author: silent
  origin: custom
---

# remote-mcp (HTTPS MCP 브리지)

`desktop`에서 도는 `tools/silent-hub/remote-mcp/server.py`가 허용 목록(`config.json`의 `actions`)의 명령만 HTTPS(443) MCP로 노출하는 브리지다. 목록 밖 호출은 `HTTP 403 action_not_allowed`다. 계약 정본은 [remote-mcp README](../../../tools/silent-hub/remote-mcp/README.md), `/health` 5필드는 [health-schema.md](../../../config/health-schema.md)다.

## 1. 연결 전제와 인증

- 주소는 `<remote-mcp-url>` 자리표시자로만 적는다. 실제 도메인·IP·토큰은 공개 저장소 문서·커밋·로그·채팅에 남기지 않는다.
- `GET <remote-mcp-url>/health`는 **무인증**이다. 기준 5필드 `ok`·`service`(`"remote-mcp"`)·`version`·`uptime_s`·`degraded`(정상 `[]`)에 `actions`(허용 액션 이름 배열)·`mcp: true`가 더해진다. `degraded`가 비어 있지 않으면 `ok: true`여도 일부 기능이 저하된 것이다.
- `POST <remote-mcp-url>/mcp`는 `Authorization: Bearer $REMOTE_BRIDGE_TOKEN`이 필수다. 없거나 틀리면 `HTTP 401 {"ok": false, "error": "unauthorized"}`.
- 토큰은 볼트/환경변수로만 주입한다. `echo`·로그·예외 메시지·문서에 값을 찍지 않고, 대화 컨텍스트로 읽지 않는다.
- 클라우드·CI·격리 컨테이너 에이전트는 사설망(Tailscale·SSH)에 못 붙고 아웃바운드 443·80 등만 연다. 그래서 사설망 내부 게이트웨이를 HTTPS로 감싼 이 브리지가 우회로다.

## 2. MCP 호출 (Streamable HTTP)

- 헤더: `Authorization: Bearer $REMOTE_BRIDGE_TOKEN`, `Content-Type: application/json`, `Accept: application/json, text/event-stream`. MCP Streamable HTTP 규격이 `Accept` 두 타입을 모두 요구하므로, `text/event-stream`을 빼면 엄격한 클라이언트·프록시에서 거부될 수 있다. 이 서버 응답은 SSE가 아닌 `application/json` 한 덩어리다.
- 본문은 JSON-RPC 2.0이다: `initialize` → `notifications/initialized`(202, 본문 없음) → `tools/list` → `tools/call`. `id`와 `"jsonrpc":"2.0"`을 빼먹거나 본문을 도구 인자만으로 보내면 처리되지 않는다.

```sh
curl -fsS "<remote-mcp-url>/health"
curl -fsS -X POST "<remote-mcp-url>/mcp?compact=1&group=muse" \
  -H "Authorization: Bearer $REMOTE_BRIDGE_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"muse_status","arguments":{}}}'
```

- **HTTP 200을 성공으로 보지 않는다**: JSON-RPC 오류도 200에 실린다(`-32602 Unknown tool: …`, `-32601 Method not found: …`). `result.isError`와 본문의 `ok`를 확인한다. HTTP 400은 `invalid_json`·`invalid_content_length`(본문 0B 또는 256KB 초과), 404는 잘못된 경로다.
- 응답 헤더의 `Mcp-Session-Id`는 다음 요청에 그대로 넘기면 되고, 없으면 서버가 새로 발급한다. 캡션 라벨은 `X-Client-Name` 헤더 또는 `initialize`의 `clientInfo.name`으로 정한다.

## 3. 토큰 경량화 — 옵트인 `?compact=1&group=…`

기본 `/mcp`(쿼리·플래그 없음)는 `Muse → Pickle` 방향 호환을 위해 절대 바꾸지 않는다. 호출할 때만 아래를 붙여 옵트인한다.

| 옵션 | 위치 | 효과 |
| --- | --- | --- |
| `compact=1` | 쿼리, 또는 요청 인자 `compact: true`(`params.compact`·`params._meta.compact`·`arguments.compact`) | 성공 응답을 한 줄 JSON으로 축약: `structuredContent` 중복 복사본과 `stderr`·`elapsed_ms`·`focus_before`·`focus_after`·`child_windows`·`package_name`·`element_count`·`visible_windows` 제거 |
| `verbose=1` | 쿼리, 또는 요청 인자 `verbose: true` | `compact`와 함께여도 원본 전체 반환(실패 조사용) |
| `group=muse\|core\|chat` | 쿼리 | `tools/list`에 해당 그룹 도구만 노출(호출은 막지 않음) |

- 그룹: `muse` = `muse_*` + `status`·`git_status`·`git_pull` / `core` = `status`·`git_status`·`git_pull`·`relay_health`·`bridge_restart` / `chat` = `kakao_*`·`pickle_chat_*`·`agent_chat_*`·`hermes_chat_*`·`discord_status`·`peerchat_status`. 모르는 값은 전체 도구로 조용히 폴백하므로 축소가 안 됐으면 철자를 본다.
- 실측(PR #65·#71): `tools/list` 35개 14,213B → `?compact=1&group=muse` 10개 3,052B(-78.5%), `muse_status` 2,349B → 574B(-75.6%).
- 실패(`ok: false`, `exit_code != 0`, HTTP 400/504)면 compact여도 원본 전체(`content`+`structuredContent`+`stderr`)가 온다. 성공인데 원인을 모르겠을 때만 `verbose: true`(또는 기본 `/mcp`)로 다시 불러 전체 `stderr`를 본다. 평소엔 compact를 유지한다.
- 성공이어도 비어 있지 않은 `stderr`는 경고 신호라 남긴다. 제거되는 건 `control-chat-ui` 워커의 정상 `worker start`·`worker done … ok=True` 두 줄뿐인 stderr다. compact의 `muse_read`는 4000자를 넘으면 오래된 메시지부터 잘라 `truncated`를 붙인다.

## 4. 자주 겪는 함정과 트러블슈팅

- **`git_pull` 뒤 `bridge_restart`는 약 13초 끊긴다.** `bridge_restart`는 "restart scheduled in 2s (detached pid=…)"를 돌려주고 새 프로세스를 띄운다. 그동안 `/health`가 약 7초 타임아웃하다가 약 13초 안에 HTTP 200(`uptime_s` 새로 시작)으로 돌아온다. 첫 타임아웃·연결 실패를 실패로 판정하지 말고 `/health`를 1~2초 간격으로 30초쯤 폴링하고, 같은 재시작을 다시 부르지 않는다.
- **`git_pull`만으로 새 코드가 적용되지 않는다.** 실행 중 프로세스는 옛 코드를 계속 서빙한다. PR #71 코드가 클론에 이미 받아져 있었는데도 재시작 전 실측은 795B였다(재시작 뒤 574B). `git_pull` 후 응답이 기대와 다르면 `bridge_restart`로 반영한다.
- **역방향 프록시가 약 60초에 연결을 끊는다.** 대화 도구(`pickle_chat_*`·`agent_chat_*`)는 도구 호출 전체에 55초 마감이 있고 `timeout_seconds` 최대는 45초다. 답이 늦으면 `timed_out=true`·`status=pending`으로 오니 `pickle_chat_read`·`agent_chat_read`로 이어 읽는다.
- **`muse_status` 필드 해석**:
  - `running`: Muse 프로세스 생존. `login_screen`·`login_state`로 로그인 화면이면 읽기·전송 불가.
  - `can_send`: 지금 전송 가능한 상태(입력란·전송 버튼). `false`면 보내지 않는다.
  - `quota_limited`: 사용량 한도 소진(매일 04:00 KST 충전). `true`면 재시도하지 말고 보고만 하고 충전 뒤로 미룬다.
  - `room_state`: 데스크톱 UI에 떠 있는 활성 방(`main`/`side`). `room_mismatch`·`room_expected`와 함께 봐, 기대는 `main`인데 `side`면 읽은 행은 메인 방 대화가 아니다. "새 메시지 없음"으로 단정하지 말고 방 이름과 함께 보고한다.
  - `focus_stolen`: 호출 전후 포그라운드 창이 바뀌었는지. `false`면 사용자 화면을 뺏지 않았다는 뜻이고, `true`면 사용자가 desktop을 쓰는 중이니 반복 호출을 멈춘다.
- **`Muse` 호출은 `muse_cli` 우선이다.** Muse에게 보내기·읽기는 remote-mcp 도구 `muse_cli`(허용 하위 명령 `status`·`threads`·`history`·`send`·`search` 등)를 먼저 쓴다. `muse_cli`가 불가할 때(미설치·인증 만료·미지원 하위 명령·오류)에만 GUI 자동화 `muse_send`·`muse_read`(UIA)로 폴백한다. `control-chat-ui` 백엔드도 같은 우선순위를 `SILENT_MUSE_BACKEND=muse-cli|auto`로 구현한다(`auto`는 muse-cli 설치·인증이 정상일 때만 쓰고 아니면 UI로 폴백). 인증(`muse-cli auth export`)·응답 스키마·한계는 [muse-cli API](../../../docs/guides/muse-cli-api.md)가 정본이다.

## 5. 안전 경계

- 허용 목록 밖 액션(`403 action_not_allowed`)이나 막힌 경로를 추측으로 우회하지 않는다. 접속 주소·토큰 값은 문서·커밋·대화에 적지 않는다.
- 창 포커스·클립보드를 건드리는 도구(`pickle_chat_*`·`muse_send`·카카오 방 열기)는 사용자가 `desktop`을 쓰는 중에는 호출하지 않는다. 로컬 `control-chat-ui` MCP와 잠금을 공유하지 않으므로 두 통로를 동시에 쓰지 않는다([control-chat-ui 스킬](../control-chat-ui/SKILL.md)).
- 서버를 고칠 때는 기본 `/mcp` 응답을 바이트까지 그대로 두고 옵트인만 늘린다. 실패 시 원본 `stderr` 보존도 유지한다.
