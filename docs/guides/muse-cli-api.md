# muse-cli API · 게이트웨이 프로토콜 명세

`muse-cli`는 muse.ai 개인 에이전트를 터미널·스크립트·다른 에이전트에서 다루는 공개 CLI다. 이 문서는 공개 저장소 `nikships/muse-cli`의 실제 소스에서 확인한 API·게이트웨이 프로토콜·CLI 명령·JSON 입출력·오류/재시도 동작을 정리한 것이다. **쿠키·토큰 값, 개인 VM 주소·식별자, 실계정 이메일·스레드 ID는 싣지 않았다.**

## 1. 개요·출처

| 항목 | 값 |
| --- | --- |
| 패키지 | `muse-cli` — PyPI <https://pypi.org/project/muse-cli/> |
| 공개 저장소 | <https://github.com/nikships/muse-cli> |
| 라이선스 | `MIT` (`LICENSE`, `pyproject.toml`의 `license = "MIT"`) |
| 프로젝트 웹사이트 | <https://muse-cli-web.web.app> (README 배지) |
| 업스트림 프로토콜 문서 | <https://github.com/nikships/muse-cli/blob/main/docs/PROTOCOL.md> · <https://github.com/nikships/muse-cli/blob/main/docs/TUI.md> |
| 업스트림 에이전트 스킬 | <https://github.com/nikships/muse-cli/blob/main/skills/muse-cli/SKILL.md> |
| 조사 기준 버전·태그 | `v0.3.44` (`__version__ = "0.3.44"`, PyPI 최신 공개 v0.3.44) |
| 조사 기준 커밋 | `49f4f24f3480bb0685561ac718f44018d05ad794` — 2027-01-01 15:18:54 UTC, `Release v0.3.44` |
| 실행 조건 | Python >= 3.10. 필수 의존성 `curl_cffi>=0.17`, `noiseprotocol>=0.3.1`, `protobuf>=7.36.2`. 선택 `voice` extra(Python 3.11+): `aiortc`, `aioice`, `sounddevice`, (macOS/Windows AMD64) `pywebrtc-audio` |
| 진입점 | 콘솔 스크립트 `muse-cli` = `muse_cli.cli:main`. `muse` 명령은 다른 도구와 겹쳐 쓰지 않는다 |

조사한 소스: `src/muse_cli/cli.py`(명령·JSON 출력), `gateway.py`(인증·Noise 전송·프레이밍), `routes.json`(457개 메서드), `bridge.py`, `acp.py`, `chat.py`, `voice_call.py`, `dictation.py`, `media.py`, `ice_tcp.py`, `devices.py`, `update.py`, `browsers.py`, `skill.py`, `tui.py`, `tui/`, `docs/PROTOCOL.md`, `docs/TUI.md`, `skills/muse-cli/SKILL.md`.

표기 원칙: 소스·업스트림 문서에서 확인하지 못한 필드·동작은 추측하지 않고 `미확인`으로 적었다.

## 2. 통신 아키텍처

### 2.1 계층 요약

```text
muse-cli (CLI / TUI bridge / ACP)
  │ 1) 브라우저 세션 쿠키 → ~/.config/muse-cli/cookies.txt (mode 600)
  │ 2) HTTPS (curl_cffi, Chrome TLS fingerprint, timeout 20s)
  │    GET  /api/session        → vm_id
  │    POST /api/auth/check    → access_token
  │    POST /api/hatch/token   → hatch token (vmAddress·vmName 전달)
  │ 3) wss://hatch.metaaivm.com/v1/noise?vm_id=…&auth_token=…&app_id=hatch-web
  │    Noise_XX_25519_AESGCM_SHA256 (standard, empty payloads)
  │ 4) protobuf 봉투 + NoiseTransportFrame (65535바이트 초과 시 청크 분할)
  │ 5) routes.json 메서드 테이블로 개인 VM 게이트웨이에 요청
  ▼
chat / feed / goals / ideas / tasks / email / spaces / …
```

- 게이트웨이 호스트는 공용 `hatch.metaaivm.com`이다. 개인 VM의 WebSocket 주소는 `/api/hatch/token` 요청의 `vmAddress`·`vmName`으로 넘긴다(개인 주소·식별자 값은 이 문서에 적지 않는다).
- 업스트림 메모: 개인 VM 호스트로의 평문 TLS는 엣지에서 리셋되므로 Chrome 지문(`curl_cffi` `impersonate="chrome"`)이 필요하다.

### 2.2 HTTPS 인증 흐름

| 단계 | 요청 | 입력 | 출력(확인된 키) | 비고 |
| --- | --- | --- | --- | --- |
| 세션 조회 | `GET https://muse.ai/api/session` | 쿠키 | `vm_id` | VM 재시작 중이면 HTTP 200 `{"status":"unavailable","vm_resolution_issue":{"kind":"retryable"}}` → CLI가 GatewayError(`status=-1`)로 안내 |
| 액세스 토큰 | `POST https://muse.ai/api/auth/check` | 쿠키, 빈 본문 | `access_token` | 200이 아니거나 토큰 없음 → AuthError |
| 게이트웨이 토큰 | `POST https://muse.ai/api/hatch/token` | 쿠키, `Authorization: Bearer <access_token>`, JSON `{vmAddress, vmName}` | `token` | 200이 아니거나 토큰 없음 → AuthError |
| VM 깨우기 | `POST https://muse.ai/api/hatch/vm/wake` | 쿠키, Bearer 액세스 토큰, `{vm_id, retry_count}` | HTTP 상태·본문 | `wake` 명령, WebSocket 업그레이드 502/503/504 첫 실패 때 1회 자동 호출 |
| 받아쓰기 토큰 | `POST https://muse.ai/api/hatch/voice/voyager-token` | 쿠키, 빈 본문 | `token` | 401/403 → AuthError, 그 외 실패 → GatewayError |

- 모든 HTTPS 요청은 `curl_cffi` `impersonate="chrome"`, 타임아웃 20초(깨우기 15초), 브라우저 유사 헤더(`User-Agent`, `Referer: https://muse.ai/`, `Origin: https://muse.ai`, `Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`, `Accept: application/json`, `Content-Type: application/json`)를 보낸다. 업스트림 메모: muse.ai로의 POST는 `Sec-Fetch-*` 헤더가 없으면 403.
- 인증값은 아래 로컬 파일에만 있고, 무인증 상태에서는 어떤 명령도 게이트웨이에 연결하지 않는다.

### 2.3 로컬 인증 파일·캐시

| 경로 | 내용 | 권한·보존 |
| --- | --- | --- |
| `~/.config/muse-cli/cookies.txt` | 브라우저 로그인 쿠키. Netscape 쿠키 jar, `k=v; k2=v2` 한 줄, JSON 객체(`{"cookies": {...}}` 또는 평면 객체)를 읽는다. 쓰기 시 Netscape 형식 | mode 600, 원자적 교체, 기존 파일은 `.bak`으로 보관 |
| `~/.config/muse-cli/tokens.json` | 토큰 캐시: `vm_id`, `access_token`, `hatch_token`, `key`(쿠키 문자열의 sha256), `at`(유닉스 시각) | mode 600, `TOKEN_TTL = 15*60`초(900초), 원자적 쓰기 |
| `~/.config/muse-cli/config.json` | `cookies_file`, 선택 `vm_id`, `node_id`(첫 실행 시 임의 16진 16자 생성, `MUSE_NODE_ID`로 지정 가능) | 원자적 쓰기 |
| `~/.config/muse-cli/chat.json` · `chat_history` | 평문 채팅의 마지막 대화 상태·입력 기록 | — |
| `~/.config/muse-cli/update.json` | PyPI 업데이트 확인 상태(`checked_at`, `latest`) | — |
| `~/.config/muse-cli/tui.log` | TUI·브리지 stderr 로그 | — |
| `~/.cache/muse-cli/tui/<hash>` | TUI 앱 복사본·의존성 설치 캐시 | 파일 해시별 1회 |
| `~/Downloads/muse` | TUI 다운로드 기본 폴더 | — |

- `cookies.txt`: `hatch_sess`가 비어 있지 않고 만료되지 않아야 유효한 로그인으로 본다. 비었거나 만료된 쿠키는 이미 있는 파일을 절대 덮어쓰지 않는다. 내보내기는 `muse.ai`·`.muse.ai` 호스트 쿠키만 쓰고 서브도메인 전용 쿠키는 제외한다.
- `auth export`의 쿠키 출처: Firefox(모든 OS, `cookies.sqlite`의 평문 `moz_cookies`), Chromium 계열(Chrome·Brave·Arc·Edge·Chromium)은 macOS에서만 키체인 "Safe Storage" 키로 복호화, 그 밖에는 `agent-browser`로 Chrome 원격 디버깅 연결(Chrome 144+의 `chrome://inspect/#remote-debugging` 필요). Safari는 지원하지 않는다. `--browser auto`는 macOS에서 Chromium 계열 → Firefox → agent-browser 순으로 시도한다.
- `config.json`의 `node_id`는 `send`가 `chat.stream` 본문에 넣는 기기 식별자다. 토큰 캐시는 쿠키 문자열 해시로 묶여, 쿠키가 바뀌면 캐시가 자동으로 무효가 된다.
- 환경변수: `MUSE_VM_ID`(초기 `vm_id`), `MUSE_NODE_ID`(기기 노드 ID), `MUSE_CLI_UI=plain`(bare 실행을 평문 채팅으로), `MUSE_CLI_DEMO=1`, `MUSE_CLI_DEMO_SPEED`, `MUSE_CLI_TUI_DIR`, `MUSE_CLI_PYTHON`, `MUSE_CLI_VOICE_COSMOS=0`(로컬 WebRTC 루프백), `MUSE_ACP_SETTLE`, `MUSE_NO_UPDATE_CHECK=1`, `MUSE_CLI_SKILLS`. 설치 스크립트: `MUSE_CLI_NO_LAUNCH`, `MUSE_CLI_NO_BUN`, `MUSE_CLI_REPO`, `MUSE_CLI_RAW`, `MUSE_CLI_BIN`.

### 2.4 Noise WebSocket·프레이밍

- URL: `wss://hatch.metaaivm.com/v1/noise?vm_id=<vm_id>&auth_token=<hatch_token>&app_id=hatch-web`(토큰은 URL 인코딩). TLS 인증서 검증 켬, Chrome 지문.
- 핸드셰이크: `Noise_XX_25519_AESGCM_SHA256`, initiator, 임의 32바이트 static 키페어. 메시지 1(빈 페이로드) → 서버 메시지 2 → 메시지 3(빈 페이로드) 뒤 `handshake_finished`. 업스트림 문서에 attested/RV 모드(SNP attestation·HMAC proofs) 언급이 있지만 muse-cli `gateway.py` 구현은 standard만 쓴다 → attested/RV 구현·동작은 `미확인`.
- protobuf 메시지(`desc0.bin`·`desc1.bin`의 디스크립터를 `DescriptorPool`에 로드): `ingress_rev_proxy.NoiseTransportFrame`, `hatch.noise.ServiceRequest`, `hatch.noise.ServiceResponse`, `hatch.noise.ServiceFrame`, `hatch.noise.ApplicationRequest`.
- 메시지 구조(필드명은 `gateway.py`·`PROTOCOL.md`에서 확인):

| 메시지 | 필드 |
| --- | --- |
| `NoiseTransportFrame` | `chunk_id`(i64), `chunk_index`, `total_chunks`, `payload` |
| `ServiceRequest` | `service`(정수 서비스 ID), `payload`(`ServiceFrame` 직렬화 바이트) |
| `ServiceFrame` | `stream_id`, oneof `kind`: `request` · `response` · `body_chunk` · `reset` |
| `ApplicationRequest` | `verb`(HTTP 메서드), `path`, `headers[{key, value}]`, `body`(bytes), `end_body` |
| `ApplicationResponse` | `status`, `headers[]`, `body`, `end_body` |
| `ServiceResponse` | `payload`(`ServiceFrame` 직렬화 바이트) |

- 서비스 ID(`SERVICE_IDS`): `daemon=0`, `sentinel=1`, `vault=2`, `authd=3`, `ssh_access=4`, `yolk=5`. 라우트에 `service`가 없으면 daemon(0)으로 보낸다.
- 프레임 분할: 응답이 Noise 메시지 하나(65535바이트)보다 크면 같은 `chunk_id`를 공유하는 여러 `NoiseTransportFrame`으로 나뉜다(`total_chunks > 1`, `chunk_index` 0부터). 다른 `chunk_id`의 프레임이 섞여 올 수 있어 수신 측은 `chunk_id`별로 모은 뒤 이어 붙인다. 한 청크만 파싱하면 `DecodeError`가 난다.
- 요청 헤더: 모든 요청에 `x-request-id`(UUID4), 본문이 있으면 `content-type: application/json`. `voice.calls.media_endpoint`·`voice.calls.join`·`voice.end_call`에는 `x-app-id: hatch-web`을 더한다.
- 요청 조립 규칙(`_open`): 경로의 `{k}`는 `path_params[k]`를 URL 인코딩해 치환하고, `{*k}`는 선행 `/`를 떼고 `/`를 보존해 치환한다. 남은 자리표시자가 있으면 `ValueError`. `GET`은 `body` 딕셔너리를 쿼리로 합치고 쿼리 목록 값은 반복 키(`k=a&k=b`)로 보낸다. `requestBody: "empty"` 라우트는 본문·content-type을 보내지 않는다. 그 밖의 메서드는 본문 딕셔너리를 JSON으로 보낸다.
- 스트림 ID: 연결마다 1에서 시작해 요청마다 1씩 증가한다.
- 타임아웃: `_exchange`·`request`의 기본값 `timeout=None`은 라우트의 `requestTimeoutMs`(없으면 30초)를 쓴다. `raw --timeout`, `space-template tables --timeout`, `export-data --timeout`, `download_file`(기본 300초)이 덮어쓴다.
- 응답 상태: 2xx가 아닌 상태는 오류 본문을 모아 `GatewayError(status, 본문 앞 500자)`로 던진다. `reset` 프레임은 `GatewayError(-1, "stream reset …")`. 시간 안에 응답이 없거나 `end_body` 전에 시간이 끝나면 `TimeoutError`.
- 구독(`streamMode: subscription|records`): 같은 봉투로 서버가 `application/x-ndjson` 레코드를 body chunk로 흘린다. `Gateway.subscribe_raw` 기본값은 `max_records=100`, `idle_timeout=10`s, `overall_timeout=120`s이며, `on_record` 콜백으로 레코드가 올 때마다 처리할 수 있다. `watch`는 `chat.subscribe` 본문에 `capabilities: ["chat_cancel", "delta_stream"]`(선택 `session_id`)을 넣고, `--timeout`을 idle·overall 타임아웃으로, `--n`을 `max_records`로 쓴다.

### 2.5 `raw` escape hatch

`muse-cli raw <method> [--body JSON] [--param k=v …] [--query k=v …] [-o FILE] [--timeout 초]`

- `<method>`가 `routes.json`의 457개 메서드에 없으면 exit 2와 함께 알려진 메서드 수를 stderr에 출력한다.
- `--body`는 JSON으로 파싱(실패 시 exit 2), `--param`·`--query`는 `k=v` 반복(형식 오류 exit 2). 같은 `--query` 키를 여러 번 주면 리스트로 묶여 반복 키로 전달된다.
- 경로 자리표시자가 빠지면 exit 2.
- `-o`가 없으면 응답 바이트를 JSON으로 파싱해 `indent=2, ensure_ascii=False`로 stdout에 출력하고, JSON이 아니면 UTF-8 텍스트로 출력한다. `-o FILE`이면 원자적으로 저장하고 `{"file": 절대경로, "bytes": 길이}`를 출력한다.

## 3. CLI 명령·JSON 스키마

### 3.1 공통 규약

- 대화형(`tui`, `chat`, `acp`, 인자 없는 `muse-cli`)을 제외한 모든 명령은 stdout에 `json.dumps(..., indent=2, ensure_ascii=False)` JSON을 출력한다. 파이프 출력은 UTF-8로 재설정한다(`PYTHONIOENCODING`이 없을 때).
- 오류·진행 문구는 stderr로 나간다(예: `auth error: …`, `gateway error: …`, `timeout: …`, `network error: …`, `error: …`).
- 인자 없는 `muse-cli`: stdin·stdout이 터미널이고 Bun 1.3.14+가 있고 `MUSE_CLI_UI`가 `plain`이 아니면 `tui`, 아니면 `chat`.
- 명령 하나마다 새 `Gateway`를 열고 닫는다(장기 데몬 없음). 그래서 한 명령마다 토큰 캐시(15분)가 없으면 HTTPS 3회 왕복 + Noise 핸드셰이크가 붙는다. `cli.py` 주석 기준 연결 약 2.8초 중 2.3초가 HTTPS 3회 왕복이다.
- `--thread <session-id>`는 사이드 채팅을 지정한다. 생략하면 메인 채팅이다. `history`·`send`·`watch`·`search`·`files`·`download` 등이 받는다.
- `--raw`가 있는 명령은 사람이 읽기용으로 줄인 행 대신 서버 응답 JSON을 그대로 출력한다.
- 시간 표시는 `_when()`이 유닉스 초/밀리초(1e11 초과면 ms로 간주)를 로컬 시각 `YYYY-MM-DD HH:MM`으로 바꾼다.
- 최상위 하위명령은 69개(그중 `auth`는 하위 `export`, `space-template`은 하위 4개 동작)이고, 실제 실행 가능한 명령 조합은 72개다. 아래 표는 모두 `cli.py::build_parser`에서 확인한 것이다.

### 3.2 채팅·세션·파일

| 명령 | 인자·플래그 | 게이트웨이 메서드 | 출력(JSON 키) |
| --- | --- | --- | --- |
| `status` | — | `sessions.list`, `chat.unread_count`, `identity` | `{vm_id, sessions(개수), unread(서버 응답), identity(서버 응답)}` |
| `threads` | `[--all]`(아카이브 포함) | `sessions.list` | 배열 `[{session_id, title, thread(is_thread), pinned, archived, updated}]`. 기본은 `archived` 제외 |
| `history` | `[--thread ID] [--limit N=10] [--raw] [--download DIR]` | `chat.history`(GET, 쿼리 `limit`, 선택 `session_id`) | 배열 `[{seq, role, message_id, text}]`(텍스트 있는 이벤트만). `--raw`는 서버 응답 전체. `--download`면 `{messages, downloads}` |
| `send` | `TEXT [--thread ID] [--wait N=90] [--download DIR]` | `chat.history`(기준 seq), `chat.stream`, 이후 `chat.history` 폴링 | `{sent, stream, reply?, note?, downloads?, download_note?, download_error?}`. `reply`는 `{seq, role, message_id, text}` |
| `watch` | `[--timeout N=60] [--n N=50] [--all] [--thread ID]` | `chat.subscribe`(구독) | 이벤트마다 한 줄 JSON `{event, seq, display_text?|content?|text?|activity_text?|status?}`(값 300자 제한). `--all` 없으면 `agent.status` 생략 |
| `search` | `QUERY [--thread ID] [--limit N=20] [--raw]` | `chat.search`(GET, 쿼리 `query`, `limit`, 선택 `session_id`) | `{has_more, hits: [{seq, message_id, role, session_id, thread, at, snippet, text}]}` |
| `unread` | — | `chat.unread_count` | 서버 응답 그대로(키 구조 `미확인`) |
| `seen` | `THREAD` | `chat.mark_seen`(경로 `thread_id`) | 서버 응답 그대로 |
| `delete-message` | `MESSAGE_ID [--thread ID]` | `chat.delete_message`(본문 `{message_id, session_id?}`) | 서버 응답 그대로 |
| `delete-turn` | `MESSAGE_ID [--thread ID]` | `chat.delete_turn`(본문 `{message_id, session_id?}`) | 서버 응답 그대로 |
| `session-start` | `[--title TITLE]` | `session.start`(본문 `{method: "/api/session/start", params: {origin: "fresh", lifecycle: "persistent"}}`) → 이어서 `session.rename` | 서버 응답 + `title?` + `title_error?`. 서버가 시작 시 제목을 무시해 rename을 따로 보낸다 |
| `session-rename` | `ID TITLE` | `session.rename`(본문 `{session_id, title}`) | 서버 응답 그대로 |
| `session-pin`·`session-unpin`·`session-archive`·`session-unarchive`·`session-delete` | `ID` | `session.<op>`(본문 `{method: "/api/session/<op>", session_id}`) | 서버 응답 그대로 |
| `files` | `[--thread ID] [--limit N=20]` | `chat.history` | 배열 `[{seq, message_id, path, kind, mime?, byte_len?, label?, variants?}]` |
| `download` | `REF [-o DIR=.] [--thread ID] [--limit N=50] [-f]` | `chat.history`(메시지 ID/seq로 찾을 때) 또는 `media.raw`(경로) | 배열 `[{path, file?, bytes?, skipped?, warning?, error?, disconnected?}]` |

- `download`의 `REF`: `sandbox://workspace/…`, `/media/raw/…`가 포함된 URL, 히스토리 `seq` 또는 `message_id`. 히스토리에서 못 찾으면 stderr 안내 후 exit 1, 저장 행 중 하나라도 오류면 exit 3.
- 에이전트 산출물은 `sandbox://workspace/<path>`로 오고, `Gateway.download_file()`이 같은 Noise 터널에 `GET /media/raw/<path>` 요청을 보내 받는다(`routes.json`에 없는 경로라 `media.raw` 가상 라우트를 쓴다). 이 경로의 미디어 URL 문자열에 개인 VM 호스트가 들어가므로 값은 문서화하지 않는다.
- `send`는 보내기 전에 `chat.history`로 현재 최대 `seq`를 기준선으로 읽는다. 이 읽기가 실패하면 메시지를 보내지 않고 끝난다. 응답 판별은 `message.assistant` 이벤트 중 기준선보다 큰 `seq`, 자기 자신을 가리키지 않는 `reply_to_message_id`(능동 푸시는 자기 `message_id`를 `reply_to_message_id`로 달고 온다), `message_kind != commentary`, `display_text` 또는 `content` 존재, `status`가 있고 `display_text_ready is not False`인 것이다.
- `--download`는 텍스트 응답 뒤 미디어가 별도 이벤트로 늦게 오는 것을 기다리기 위해, 기준선 이후 `seq` 변화가 15초(`SETTLE`) 동안 없을 때까지(최대 `--wait`) 기다린 뒤 기준선 이후 이벤트의 파일을 저장한다.
- `history` 행은 `event_name`이 `message.user`/`message.assistant`여도 `payload.display_text`나 `payload.content`가 있어야 포함된다. `role`은 `payload.role`이 없으면 `event_name`을 쓴다.
- 서버 메모: `chat.history`는 GET 쿼리만 받고 `transcript_mode`는 거부한다. `session_id`가 사이드 채팅 범위를 정한다. `limit`·`before_seq`·`has_more`로 최신에서 과거로 페이지를 낸다.

### 3.3 피드·목표·아이디어·활동

| 명령 | 인자·플래그 | 게이트웨이 메서드 | 출력(JSON 키) |
| --- | --- | --- | --- |
| `feed` | `[--limit N] [--raw]` | `feed.list`(GET, 쿼리 `limit?`) | 배열 `[{id(unit_id), title, date(local_date), edition(kind)}]` |
| `feed-status` | — | `feed.status` | 서버 응답 그대로 |
| `feed-react` | `UNIT [REACTION=love]` (`like`·`love`·`dislike`) | `feed.unit.reaction`(경로 `unit_id`, 본문 `{reaction}`) | 서버 응답 그대로 |
| `feed-prompt` | — | `feed.prompt.get` | 서버 응답 그대로 |
| `goals` | — | `goals.list` | 배열 `[{id(id 또는 goal_id), title, status, subtitle(subtitle 또는 summary)}]` |
| `goal` | `ID` | `goals.get`(경로 `id`) | 서버 응답 그대로 |
| `goal-actions` | `ID [--limit N]` | `activity.goal_actions`(경로 `goal_id`, 쿼리 `limit?`) | 서버 응답 그대로 |
| `ideas` | — | `api.idea-cards.list` | 배열 `[{id(id 또는 ideaCardId), title, section(section.title)}]` |
| `idea` | `ID` | `api.idea-cards.detail`(경로 `ideaCardId`) | 서버 응답 그대로 |
| `idea-exec` | `ID [--thread ID]` | `api.idea-cards.execute`(경로 `ideaCardId`, 본문 `{ideaCardId, mode: "full", session_id?}`) | 서버 응답 그대로 |
| `activity` | `[--limit N=20] [--raw]` | `activity.list` | 배열 `[{date, timestamp, type, title, status, message_id, subtitle, task_label}]`(제목·부제의 U+2068/U+2069 제거) |

### 3.4 예약 작업·커넥터·스페이스

| 명령 | 인자·플래그 | 게이트웨이 메서드 | 출력(JSON 키) |
| --- | --- | --- | --- |
| `tasks` | `[--raw]` | `tasks.list` | 배열 `[{id, title, mode, enabled, pausable, schedule(schedule_key), next_run, timezone}]` |
| `task-runs` | `[--job ID] [--limit N=10] [--raw]` | `tasks.runs`(GET, 쿼리 `limit`, 선택 `job_id`) | 배열 `[{run_id, job_id, status, trigger(trigger_reason), scheduled(scheduled_for_utc), summary, error}]` |
| `task-run` | `ID` | `tasks.run`(경로·본문 `job_id`) | 서버 응답 그대로 |
| `task-pause` | `ID` | `tasks.pause`(경로 `job_id`, 본문 없음) | 서버 응답 그대로 |
| `task-resume` | `ID` | `tasks.resume`(경로 `job_id`, 본문 없음) | 서버 응답 그대로 |
| `task-delete` | `ID` | `tasks.delete`(경로 `job_id`, 본문 없음) | 서버 응답 그대로 |
| `connectors` | `[--connected] [--search Q] [--raw]` | `connectors.list` | 배열 `[{id, name, state, needs_reauth, supports_multiple_accounts, is_custom, description}]`. `--connected`는 `state == "connected"`만, `--search`는 id·name·description 부분 문자열 |
| `connector` | `ID [--raw]` | `connectors.get`(경로 `id`), 다중 계정이면 `connectors.accounts`(경로 `id`) 추가 | 위 행 + `management_kind` + `accounts?` 또는 `accounts_error?` |
| `connector-webhooks` | `ID [--account ACCOUNT_ID]` | `connectors.webhooks`(경로 `id`, 쿼리 `account_id?`) | 서버 응답 그대로 |
| `connector-reconnect` | `ID [--account ACCOUNT_ID] [--thread SESSION_ID]` | `connectors.reconnect`(경로 `id`) 또는 `--account` 시 `connectors.accounts_reconnect`(경로 `id`, `account_id`). 본문 `{session_id?}` | 서버 응답 그대로 |
| `spaces` | `[--raw]` | `spaces.list`(GET `/spaces/v2`) | 배열 `[{slug, space_id, name, runtime, status(construction_status), shared, published, updated}]` |
| `space-rename` | `SLUG NAME` | `spaces.rename`(본문 `{slug, name}`) | 서버 응답 그대로 |
| `space-side-chat` | `SPACE [--set SESSION_ID | --clear]` | slug를 `spaces.list`로 UUID로 해석한 뒤 `spaces.side_chat.get`(경로 `space_id`) 또는 `spaces.side_chat.set`(PUT, 경로 `space_id`, 본문 `{side_chat_id}`만) | 서버 응답 그대로 |
| `space-share` | `SLUG [--settings | --review]` | `spaces.share.status` / `spaces.share.settings` / `spaces.share.review`(경로 `slug`) | 서버 응답 그대로 |
| `space-export` | `SLUG [-o DIR|FILE=.] [-f]` | `spaces.export_html`(경로 `slug`, 바이너리) | `{slug, file, bytes}`. 대상 파일이 있고 `-f`가 없으면 exit 2 |
| `space-template publish` | `SLUG [--confirmation-token T] [--body JSON]` | `spaces.share.template.publish`(경로 `slug`, 본문 `{}`+옵션) | 서버 응답 그대로 |
| `space-template withdraw` | `SLUG` | `spaces.share.template.withdraw`(경로 `slug`, DELETE) | 서버 응답 그대로 |
| `space-template tables` | `SLUG [--timeout N]` | `spaces.share.template.tables`(경로 `slug`, 본문 `{}`) | 서버 응답 그대로. 기본 타임아웃은 라우트값 110초 |
| `space-template card` | `LINK` | `spaces.templates.card`(본문 `{link}`) | 서버 응답 그대로 |

- `space-side-chat`은 서버가 PUT 본문에 `space_id`가 있으면 400 `unknown field space_id`를 내므로 `side_chat_id`만 보낸다. `--clear`는 `side_chat_id: null`을 보낸다.

### 3.5 음성·메일·신뢰 네트워크·기기·데이터

| 명령 | 인자·플래그 | 게이트웨이 메서드 | 출력(JSON 키) |
| --- | --- | --- | --- |
| `voices` | `[--search Q] [--gender F|M|N] [--accent A] [--tone T] [--limit N=50] [--offset N=0] [--raw]` | `voice.catalog`(GET, 쿼리 `source=library`, `limit`, `offset`, 선택 `query`, `gender[]`, `accent[]`, `tone[]`) | `{total, offset, current, voices: [{id, name, description, selected(is_selected)}]}` |
| `voice` | — | `voice.active_voice` | 서버 응답 그대로 |
| `email` | `[--cursor C] [--raw]` | `email.mailbox.get`, `email.threads.list`(본문 `{cursor?}`) | `{mailbox(서버 응답), threads: [{id, subject, messages, participants, last_from, last_date, preview}], next_cursor(paging.cursors.after)}`. `--raw`면 `{mailbox, threads(서버 응답)}` |
| `email-thread` | `ID [--raw]` | `email.threads.get`(경로 `thread_id`) | 배열 `[{id, thread_id, direction, from, to, cc, subject, date, text, authentication, attachments: [{index, filename, mime, size}]}]` |
| `email-message` | `ID [--raw]` | `email.messages.get`(경로 `message_id`) | 위 메일 메시지 객체 하나 |
| `email-attachment` | `MESSAGE INDEX [-o DIR=.] [-f]` | `email.attachment.get`(경로 `message_id`, `index`) | 응답의 `content_base64`를 디코드해 저장: `{file, bytes, mime}`. 이미 같은 내용이 있으면 `{file, skipped: "exists"}` |
| `peers` | `[--limit N=50] [--raw]` | `peers.status`, 가능하면 `peers.list`(본문 `{limit}`) | `{muse_id(identity.muse_id), supported, availability, features[]}` + `note?`(비활성) + `peers?` 또는 `peers_error?` |
| `peers-suggestions` | `[--purpose P] [--search Q]` | `--search`면 `peers.suggestions.search`(본문 `{query, purpose: P 또는 "add_connection"}`), 아니면 `peers.suggestions`(쿼리 `purpose?`) | 서버 응답 그대로 |
| `peers-inbox` | — | `peers.inbox.list` | 서버 응답 그대로 |
| `peers-accept` | `DELIVERY_ID` | `peers.inbox.acceptById`(경로 `delivery_id`, 본문 없음) | 서버 응답 그대로 |
| `peers-connect` | `CONNECTION_ID` | `peers.connections.connect`(경로 `connection_id`, 본문 없음) | 서버 응답 그대로 |
| `peers-confirm` | `ID` | `peers.requests.confirm`(경로 `relationship_generation_id`, 본문 없음) | 서버 응답 그대로 |
| `peers-invite-link` | `INVITE_ID` | `peers.invites.link`(경로 `invite_id`) | 서버 응답 그대로 |
| `nodes` | `[--raw]` | `node.list`(본문 `{}`) | 배열 `[{node_id, name(display_name), platform, model(model_id 또는 device_family), state(connection_state), online, last_seen, can_rename, can_disconnect}]` |
| `node-rename` | `ID NAME` | `node.rename`(본문 `{node_id, name}`) | 서버 응답 그대로 |
| `travelers` | — | `travelers.list` | 서버 응답 그대로 |
| `avatar` | `[--videos]` | `avatar.assets` 또는 `avatar.videos` | 서버 응답 그대로 |
| `export-data` | `[-o PATH=.] [-f] [--timeout N]` | `dyi.export`(POST, 본문 없음, ZIP 스트림) | `{file, bytes}`. 기본 타임아웃은 라우트값 3900000ms(65분). 대상 파일이 있고 `-f`가 없으면 exit 2 |

- `export-data`는 `content-type: application/zip`과 `content-length`가 있으면 크기 일치를 확인한 뒤에만 파일을 남긴다. 서버가 준 `content-disposition` 파일명을 쓰고, `-f` 없이 같은 이름의 파일이 이미 있으면 타임스탬프를 붙인 새 이름으로 저장한다.
- `email-attachment` 응답은 원시 바이트가 아니라 JSON(`content_base64`, `metadata.mime_type` 등)이다.

### 3.6 인증·시스템·대화형

| 명령 | 인자·플래그 | 동작·출력 |
| --- | --- | --- |
| `auth export` | `[--browser auto|firefox|chrome|brave|arc|edge|chromium|agent-browser]` | 브라우저 쿠키를 `cookies.txt`로 저장. stdout에 사람용 문장(`saved N muse.ai cookies to …`), 실패 시 안내를 stderr에 쓰고 exit 1. 게이트웨이 연결 없음 |
| `wake` | — | 쿠키로 액세스 토큰·vm_id를 얻어 `/api/hatch/vm/wake` 호출. 출력 `{status, body}` |
| `update` | `[--skill]` | `--skill`은 번들 스킬(`~/.agents/skills/muse-cli/SKILL.md`, `MUSE_CLI_SKILLS`)만 갱신. 아니면 설치 방식에 따라 `uv tool upgrade muse-cli`·`pipx upgrade muse-cli`·`pip install -U muse-cli` 실행(하위 프로세스 종료 코드로 종료). JSON 아님 |
| `raw` | `METHOD [--body JSON] [--param k=v]… [--query k=v]… [-o FILE] [--timeout N]` | §2.5 참고 |
| `tui` | `[--demo]` | OpenTUI 전체 화면 앱. Bun 1.3.14+ 필요, `MUSE_CLI_TUI_DIR` 지정 시 체크아웃에서 실행 |
| `chat` | — | 평문 줄 단위 채팅. 슬래시 명령 `/chats`, `/open N`, `/main`, `/new [title]`, `/history [N]`, `/login`, `/<명령>`(임의 muse-cli 명령 실행), `/exit` |
| `acp` | `[--demo]` | ACP v1 JSON-RPC 2.0 stdio 서버(§7.2) |

### 3.7 주요 출력 예시(형태만 확인, 값은 자리표시자)

```json
// muse-cli status
{
  "vm_id": "<vm_id>",
  "sessions": 0,
  "unread": {},
  "identity": {}
}
```

```json
// muse-cli send "hello" --wait 90  (응답이 온 경우)
{
  "sent": true,
  "stream": 1,
  "reply": {"seq": 0, "role": "assistant", "message_id": "<message-id>", "text": "…"},
  "downloads": [
    {"path": "sandbox://workspace/…", "file": "/abs/path", "bytes": 0}
  ]
}
```

```json
// muse-cli send "hello" --wait 0
{
  "sent": true,
  "stream": 1,
  "note": "fire-and-forget; check `muse-cli history` for the reply"
}
```

- 위 예시에서 `{}`·`0`·`"…"`는 값이 아니라 형태를 나타내는 자리표시자다. 실제 응답의 `unread`·`identity` 키 구조는 소스에서 사용하지 않아 `미확인`이다.
- `send` 결과의 `note`는 응답 대기 시간이 지나면 `no assistant reply within <N>s; check \`muse-cli history\``로 바뀐다. 대기 중 로그인이 만료되면 `sent: true`와 함께 기록을 확인하라는 `note`를 출력하고 AuthError를 다시 던진다.

## 4. 오류 코드·종료 코드·재시도

### 4.1 종료 코드

| 코드 | 의미 | 발생 예 |
| --- | --- | --- |
| 0 | 성공 | 정상 완료 |
| 1 | `OSError`·일반 오류 | 디스크 가득·쓰기 권한 없음, `download`가 파일을 못 찾음, `auth export` 실패, `update`가 업그레이드 도구를 못 찾음, 번들 스킬 없음 |
| 2 | 인증 오류·사용법 오류 | `AuthError`, argparse 인자 오류, `raw`의 알 수 없는 메서드·잘못된 `--body`·`--param`·`--query`, `space-export`/`export-data` 대상이 있고 `-f` 없음, `space-template --body` JSON 오류 |
| 3 | 게이트웨이 오류·네트워크 오류 | `GatewayError`, `CurlError`(타임아웃 아님), `download` 행 일부 오류 |
| 4 | 타임아웃 | `TimeoutError`, `CurlError` 타임아웃 |
| 130 | `KeyboardInterrupt` | Ctrl+C |
| 141 | `BrokenPipeError` | `head`·`jq -e` 등 읽는 쪽이 먼저 닫음 |

### 4.2 예외 처리(`cli.main`)

| 예외 | stderr 문구 | 종료 |
| --- | --- | --- |
| `AuthError` | `auth error: …` | 2 |
| `GatewayError` | `gateway error: …` | 3 |
| `TimeoutError` | `timeout: …` | 4 |
| `CurlError`(타임아웃) | `timeout: …` | 4 |
| `CurlError`(그 외) | `network error: …` | 3 |
| `BrokenPipeError` | (stdout을 `/dev/null`로 돌리고 종료) | 141 |
| `OSError` | `error: …` | 1 |
| `KeyboardInterrupt` | (빈 줄) | 130 |

- `error_text()`는 curl 오류 원문을 절대 그대로 쓰지 않는다. 연결 URL에 hatch 토큰이 들어가기 때문이다. 타임아웃이면 `timed out`, 알려진 curl 코드면 코드 이름, 모르면 `connection lost`로 바꾼다.
- 게이트웨이 오류 `GatewayError(status, payload)`의 `payload`는 대개 서버 오류 본문 앞 500자(UTF-8 대체 디코드)다. `call_json()`은 JSON 응답이 `{"ok": false, "error": …}`면 `GatewayError(-1, "api error: …")`를 던지고, 응답이 JSON이 아니면 `GatewayError(-1, "non-JSON response: …")`, 정상이면 `result` 키가 있으면 그 값을 없으면 응답 전체를 반환한다.

### 4.3 재시도·캐시 동작

| 대상 | 동작 |
| --- | --- |
| WebSocket 업그레이드 | 상태 502·503·504(`RETRYABLE_UPGRADE_STATUS`)일 때 20초 전체 데드라인 안에서 2초·3초 간격으로 재시도(그 뒤 마지막 판정). 첫 재시도성 실패에서 `wake_vm`을 1회 호출. 429는 재시도 없이 "too many connections"로 실패. 그 밖의 300 이상은 거부. 연결 타임아웃은 `TimeoutError` |
| 토큰 캐시 | `tokens.json`을 쿠키 해시·15분 TTL로 재사용. 캐시 연결이 429·502·503·504가 아닌 오류(주로 403 만료 토큰)로 실패하면 캐시를 지우고 HTTPS 인증부터 다시 한다. 429·502·503·504는 토큰 문제가 아니므로 캐시를 유지한 채 오류를 그대로 올린다. `TimeoutError`도 그대로 올린다 |
| 토큰 갱신 | 액세스·게이트웨이 토큰은 20초 타임아웃 HTTPS 요청으로 발급받고 성공 시에만 `tokens.json`에 원자적으로 저장 |
| 게이트웨이 요청 | 라우트 `requestTimeoutMs`(기본 30초) 안에서 응답 `end_body`까지 프레임을 읽는다. 응답 없음·미완료는 `TimeoutError`, 2xx 밖 상태는 `GatewayError(status, 본문)`, `reset`은 `GatewayError(-1, …)` |
| 구독 | `idle_timeout` 동안 새 레코드가 없거나 `overall_timeout`·`max_records`에 닿으면 종료. 비2xx 상태는 스트림 끝에서 `GatewayError` |
| `send` 대기 | 1초(`POLL`)마다 `chat.history`(limit 10)를 폴링. `GatewayError`는 1초 쉬고 계속, 연결이 끊기면 1초 뒤 재연결(로그인 만료면 `sent: true`+`note` 출력 후 AuthError). `--wait` 초과 시 `note`로 알림 |
| `send --download` | 응답 뒤 기준선 이후 최대 `seq`가 15초(`SETTLE`) 동안 변하지 않으면 정착으로 보고 파일을 수집. `--wait` 데드라인에 먼저 닿으면 `download_note`를 붙이고, 다운로드 예외는 `download_error`에 담아 응답을 잃지 않는다 |
| `watch` | `--timeout`을 idle·overall 타임아웃, `--n`을 최대 레코드로 구독. 레코드가 오는 즉시 한 줄씩 출력 |
| 업데이트 알림 | TTY·비CI·`MUSE_NO_UPDATE_CHECK` 없음일 때만 24시간에 한 번 PyPI JSON(https://pypi.org/pypi/muse-cli/json, 2초 타임아웃) 확인. 실패하면 1시간 뒤 재시도 예약. 파이프·CI에서는 조용함 |
| TUI 브리지 | 활성 채팅을 `send` 후 `idle`까지 1초, 평소 8초마다 폴링. 연속 3회 실패면 `connection: offline` 방출 후 백오프(최대 60초)로 재연결. 승인은 5초, unread는 30초마다 폴링 |
| ACP | 폴링 실패 3회 연속이면 오프라인 처리 후 백오프 재연결(최대 `bridge.BACKOFF_MAX`=60초). `session/prompt`는 이벤트 루프를 막지 않는다 |

### 4.4 서버 기능·계정 롤아웃 오류(업스트림에서 확인된 것)

| 상황 | 확인된 오류·응답 |
| --- | --- |
| 개인 VM 재시작 중 `/api/session` | HTTP 200 `{"status":"unavailable","vm_resolution_issue":{"kind":"retryable"}}` → `GatewayError(-1, "VM unavailable …")`, 재시도 또는 `MUSE_VM_ID=<id> muse-cli wake` 안내 |
| WebSocket 업그레이드 502·503·504 | "gateway is temporarily unavailable", 자동 재시도 후 실패 시 `GatewayError(status, …)` |
| WebSocket 업그레이드 429 | "got too many connections", 재시도 없음 |
| 쿠키 만료 | `/api/auth/check`·`api/session` 비200 → AuthError("cookies expired? re-export"), 게이트웨이 업그레이드 403이면 `connect()`가 캐시를 버리고 재인증 후 실패 시 AuthError |
| Muse Mail 미활성 | 403 `email_not_enabled`, 또는 404 `email_upstream_rejected`(메시지에 `type: "emailMailboxNotFound"` JSON 포함) |
| Trusted Network 꺼짐 | `peers.status`는 항상 응답(`availability: "disabled"`). 목록 호출은 503 `peer_operation_unavailable`, `peers.connections.list`는 `connections_unavailable` |
| `chat.delete_message` 비활성 | 403 `chat.delete_message is disabled` |
| `connectors.accounts` 단일 계정 | 404 |
| `connectors.reconnect` | 다중 계정이면 409 `account_reconnect_required`(`connectors.accounts_reconnect`에 `account_id` 사용), 이미 정상이면 409 `reauth_not_required` |
| 스페이스 템플릿 | `spaces.share.template.publish`가 `{status: "refused", reason: "gate_closed"}` 반환 가능, `spaces.share.template.tables`는 미배포 VM에서 404 `route not found`, `spaces.templates.card`는 비템플릿 링크에 `reason: "not_a_template_link"` |
| `spaces.side_chat.set` | 본문에 `space_id`까지 보내면 400 `unknown field space_id` |
| `vault.luks_status` | 터널 경유 시 401 `request must come through nginx auth_request` |
| `voice.speak` | 테스트 계정에서 404 `preview_audio_disabled` |
| muse.ai POST | `Sec-Fetch-*` 헤더가 없으면 403 |
| 기능 롤아웃 | 계정마다 일부 기능이 꺼져 있을 수 있고, 그 경우 명령이 기능 이름을 담은 게이트웨이 오류로 종료한다(예: Muse Mail `email_not_enabled`) |

## 5. `silent_sdk` 활용 메모

### 5.1 UI 자동화 대비 장점

- `muse-cli`는 Muse 데스크톱 앱의 창·포커스·클립보드·UIA 컨트롤 트리에 의존하지 않고, Muse 개인 에이전트와 같은 게이트웨이를 JSON으로 직접 다룬다. `control-chat-ui`의 Muse 프로필(`send_mode: uia_patterns`)처럼 데스크톱 화면을 거치지 않아도 읽기·전송·파일 수집이 된다.
- 사이드 채팅 구분이 명확하다: `--thread <session-id>`로 사이드 방을 지정하고, 생략하면 메인 방이다(`session_model: main_plus_side` 규칙과 잘 맞음). UI처럼 활성 방을 바꿀 필요가 없다.
- 전 명령이 기계 판독 JSON이라 `jq`·스크립트·다른 에이전트가 바로 소비할 수 있고, `send`·`history`·`download`·`files`·`watch`가 한 세트로 갖춰져 있다.
- SSH·헤드리스 환경에서 동작하고, `tui`/`chat`/`acp` 외에는 화면이 필요 없다.
- `raw`로 `routes.json`의 457개 메서드 중 명령이 감싸지 않은 것도 호출할 수 있다(단, 경로·본문 스키마는 서버 지식이 필요하고 결과 키는 `미확인`인 경우가 있다).

### 5.2 한계·주의

- **비공식 클라이언트다.** 업스트림 스스로 "내부 API는 버전이 없고 예고 없이 바뀔 수 있다"고 적었다. 이 문서의 계약은 `muse-cli` v0.3.44(커밋 `49f4f24…`) 기준이며, 업스트림 버전이 오르면 `routes.json`·응답 필드·기본 타임아웃·오류 코드가 달라질 수 있다. 버전을 고정하거나 업그레이드 때 차이를 확인해야 한다.
- `raw`는 `routes.json` 스냅샷에 있는 메서드만 받는다. 서버에 새 메서드가 생겼는데 CLI의 `routes.json`이 낡았으면 `unknown method`(exit 2)로 끝난다.
- 로그인은 사용자의 브라우저 세션 쿠키(`hatch_sess`)에 의존한다. 만료되거나 사용자가 로그아웃하면 `auth export`를 다시 해야 하고, Linux/Windows에서 Firefox 로그인이 없으면 Chrome 원격 디버깅 + `agent-browser`가 필요하다.
- 게이트웨이는 개인 VM이 잠들거나 재시작 중이면 업그레이드 502/503/504를 낸다. CLI가 20초 안에서 재시도하고 한 번 깨우지만, 그보다 오래 걸리면 실패한다.
- 기능마다 계정 롤아웃이 있어(§4.4) 같은 명령도 계정에 따라 오류가 날 수 있다.
- 명령 한 번마다 HTTPS 인증 3회 왕복(캐시가 있으면 생략)·Noise 핸드셰이크가 붙는다. 짧은 주기 폴링을 하려면 TUI 브리지·ACP처럼 한 `Gateway` 연결을 유지하는 쪽이 한 번씩 여는 CLI 호출보다 유리하다. 단, `Gateway`는 한 시점에 프레임 소비자가 하나여야 한다(멀티 스레드 동시 수신 시 Noise 복호가 깨진다).
- `voice` extra가 필요한 기능(음성 통화·받아쓰기)은 Python 3.11+와 플랫폼별 오디오 의존성이 필요하다. Windows 통화 경로는 업스트림에서도 테스트되지 않았다.

### 5.3 보안·비밀값 경계

- 쿠키·토큰 파일은 사용자 홈 `~/.config/muse-cli/`에 mode 600으로 있고, `tokens.json`은 `cookies.txt` 해시에 묶인 15분 캐시다. 이 문서에는 값이 없고, `silent_sdk` 저장소·로그·보고서에도 값을 남기지 않는다.
- `muse-cli`를 서브프로세스로 부를 때 stderr에 토큰값이 섞일 수 있는 curl 오류 원문을 그대로 저장하지 않는다. CLI 자체가 `error_text()`로 URL을 가린다.
- `raw`로 승인·메일·스페이스 공유 변경 같은 쓰기 메서드를 호출하면 사용자 계정 상태가 바뀐다. 자동화에서 쓰기 전에 호출 의도와 권한을 확인한다.

### 5.4 확인하지 못한 것

| 항목 | 상태 |
| --- | --- |
| `routes.json`에 없는 메서드의 요청·응답 스키마 | `미확인` — 라우트 표에는 method·http·path·플래그만 있고 본문 스키마는 없다 |
| `unread`·`identity`·`feed.status`·`spaces.share.*` 등 raw 응답의 세부 키 | `미확인` — CLI가 그대로 출력한다 |
| Noise attested/RV 모드 | `gateway.py`는 standard(빈 msg3)만 구현. attested/RV는 업스트림 문서 언급만 있고 CLI 구현은 `미확인` |
| 음성 통화 `voice.calls.join`의 필드 필수 여부·미디어(ICE/DTLS/RTP) | 업스트림 `voice_call.py`도 필드 번호를 웹 번들에서 읽었을 뿐 라이브 JOIN으로 검증되지 않았다고 명시 |
| `widgets.state.set`·`widgets.state.patch` | `routes.json`에는 있으나 CLI 명령 미매핑 |
| `artifacts.fetch_url` | `project_dir`가 필요해 CLI 미매핑 |

## 6. 게이트웨이 메서드 분류 요약

### 6.1 게이트웨이 메서드 테이블(`routes.json`)

- 총 **457개** 메서드, 91개 첫 세그먼트 접두어. 웹 클라이언트 번들에서 `scripts/extract_routes.py`로 추출한다(로그인 쿠키로 `/`를 연 뒤 `static/chunks/*.js`, 2026-12부터 `static/immutable/chunks/*.js` 참조를 따라 약 1500개 청크를 훑는다). 라우트 리터럴은 `{method, httpMethod, path, …}` 배열이고, 디스크립터 `desc0.bin`·`desc1.bin`은 base64 `FileDescriptorProto` 블롭이다.
- 라우트 필드:

| 필드 | 의미 | 관측값(457개 기준) |
| --- | --- | --- |
| `method` | 게이트웨이 메서드 이름 | 예: `chat.history` |
| `http` | HTTP 동사 | `POST` 231, `GET` 176, `PATCH` 24, `DELETE` 22, `PUT` 4 |
| `path` | 게이트웨이 경로 | 예: `/chat/history`, `/api/email/threads/{thread_id}` |
| `service` | 서비스 | 명시 `daemon` 94, `sentinel` 23, `authd` 18, `vault` 2, `ssh_access` 2, `yolk` 1. 생략 317은 daemon(0) |
| `requestBody` | `"empty"`면 본문·content-type 없음 | `"empty"` 22 |
| `requestTimeoutMs` / `responseIdleTimeoutMs` | 라우트별 타임아웃(ms) | `requestTimeoutMs` 30개, `responseIdleTimeoutMs` 2개. 미지정 시 30초. 예: `dyi.export` 3900000, `spaces.share` 600000, `bug_report_logs.create` 900000, `spaces.share.template.tables` 110000 |
| `maxResponseBytes` | 응답 크기 상한 | 20개. 예: `email.attachment.get` 37748736, `peerSpaces.*` 8388608 |
| `responseType` | `binary` 25개 | 예: `spaces.export_html`, `dyi.export` |
| `streamMode` | 구독 스트림 | `subscription` 14, `records` 1(`feed.infinite`) |
| `channel` | 채널 | `media` 21, `main` 3 |
| `noiseOnly` | Noise 터널 전용 표시 | `true` 177 |
| `connectionClass` | 연결 클래스 | `shared_agent` 2 |
| `aliases` | 별칭 | 6개(`node.*`, `custom_connectors.register`) |

### 6.2 핵심 분류(11개 이상)

| 접두어 | 수 | 대표 메서드 |
| --- | --- | --- |
| `peers` | 39 | `peers.status`, `peers.list`, `peers.invites.list`, `peers.connections.connect`, `peers.suggestions.search`, `peers.inbox.acceptById`, `peers.requests.confirm`, `peers.activity.list`, `peers.rules.list`, `peers.discretion.write` |
| `spaces` | 32 | `spaces.list`, `spaces.rename`, `spaces.side_chat.get`, `spaces.side_chat.set`, `spaces.export_html`, `spaces.share.status`, `spaces.share.settings`, `spaces.share.review`, `spaces.share.template.publish`, `spaces.templates.card` |
| `voice` | 25 | `voice.catalog`, `voice.active_voice`, `voice.speak`, `voice.calls.media_endpoint`, `voice.calls.join`, `voice.start_call`, `voice.end_call`, `voice.dictation`, `voice.avatar_video.prepare` |
| `egress` | 21 | `egress.approvals`, `egress.approval`, `egress.approval.decide`, `egress.approval.history`, `egress.approval.edit_message` |
| `email` | 19 | `email.mailbox.get`, `email.mailbox.setup`, `email.threads.list`, `email.threads.get`, `email.messages.get`, `email.attachment.get`, `email.settings.get` |
| `connectors` | 18 | `connectors.list`, `connectors.get`, `connectors.accounts`, `connectors.reconnect`, `connectors.accounts_reconnect`, `connectors.webhooks` |
| `chat` | 16 | `chat.history`, `chat.stream`, `chat.subscribe`, `chat.search`, `chat.mark_seen`, `chat.unread_count`, `chat.delete_message`, `chat.delete_turn`, `chat.cancel`, `chat.message_get` |
| `feed` | 16 | `feed.list`, `feed.infinite`, `feed.status`, `feed.search`, `feed.unit`, `feed.unit.reaction`, `feed.prompt.get` |
| `shared_agents` | 15 | `shared_agents.list`, `shared_agents.capabilities`, `shared_agents.detail`, `shared_agents.state.update`, `shared_agents.remote.open` |
| `fs` | 15 | `fs.list`, `fs.stat`, `fs.read`, `fs.write`, `fs.subscribe`, `fs.thumbnail` |
| `browser_task` | 14 | `browser_task.get`, `browser_task.clipboard.copy`, `browser_task.clipboard.paste`, `browser_task.takeover`, `browser_task.present`, `browser_task.refresh_environment` |
| `peerSpaces` | 14 | `peerSpaces.share`, `peerSpaces.shares.list`, `peerSpaces.sharedWithMe.list`, `peerSpaces.document`, `peerSpaces.asset`, `peerSpaces.get` |
| `artifacts` | 11 | `artifacts.list`, `artifacts.share`, `artifacts.fetch_url`, `artifacts.pin`, `artifacts.slides.rebuild`, `artifacts.subscribe` |
| `credentials` | 11 | `credentials.list`, `credentials.catalog`, `credentials.capture`, `credentials.register`, `credentials.capture.external_provider.request` |

### 6.3 중간 분류(5~9개)

| 접두어 | 수 | 대표 메서드 |
| --- | --- | --- |
| `onboarding` | 9 | `onboarding.variants`, `onboarding.pages.start`, `onboarding.complete`, `onboarding.tasks` |
| `api` | 9 | `api.idea-cards.list`, `api.idea-cards.detail`, `api.idea-cards.execute`, `api.ideas.engagement` |
| `browser` | 8 | `browser.lease`, `browser.lease_overrides.get`, `browser.cookies.clear`, `browser.local_testing.get` |
| `tasks` | 7 | `tasks.list`, `tasks.runs`, `tasks.run`, `tasks.pause`, `tasks.resume`, `tasks.delete` |
| `session` | 7 | `session.start`, `session.rename`, `session.pin`, `session.unpin`, `session.archive`, `session.unarchive`, `session.delete` |
| `goals` | 6 | `goals.list`, `goals.get`, `goals.update`, `goals.reorder`, `goals.delete`, `goals.suggestions.decide` |
| `node` | 6 | `node.list`, `node.register`, `node.heartbeat`, `node.unpair`, `node.rename`, `node.disconnect` |
| `navigation` | 5 | `navigation.subscribe`, `navigation.recents.touch`, `navigation.pinned.set`, `navigation.tab_order.get` |

### 6.4 소분류(1~4개, 69개 접두어·134개 메서드)

- **활동·콘텐츠**: `activity`(4), `memory`(4), `podcasts`(4), `shopping`(4), `travelers`(4), `hotels`(3), `saved`(3), `skills`(3), `subagents`(2), `pin`(2), `search`(2), `goal_prompt`(1), `idea-cards`(1), `link_preview`(1), `reactions`(1), `chats`(1), `sessions`(2)
- **공유·안전·권한**: `sharing`(4), `redteam`(4), `permissions`(3), `widgets`(3), `appeals`(2), `announcements`(2), `product_improvements`(2), `bug_report_logs`(2), `home_link_bug_reports`(1), `professional_consent`(1), `invite`(2), `foa`(1), `foa_auth`(1), `peerGoals`(1)
- **기기·브라우저·연동**: `channels`(3), `client`(3), `computer`(3), `custom_connectors`(3), `nodes`(3), `messenger`(2), `whatsapp`(2), `whatsapp_companion`(2), `phone_call`(2), `browser_stream`(1), `browser_activity`(1), `iframe`(1), `messenger-read`(1), `messenger_companion`(1)
- **인증·설정·운영**: `config`(2), `git`(2), `identity`(2), `model`(2), `rv_migration`(2), `ssh`(2), `subscription`(2), `vm`(2), `avatar`(2), `wallet`(3), `ac_oauth`(1), `ads`(1), `api_key_auth`(1), `bootstrap`(1), `check`(1), `connection`(1), `consent_auth`(1), `dyi`(1), `github`(1), `oauth`(1), `theme`(1), `username_password_auth`(1), `vault`(1), `vm_migrations`(1)

### 6.5 웹 클라이언트 요청 재현 메모(업스트림 확인)

- `Gateway`는 웹 클라이언트와 같은 방식으로 요청을 만든다: GET 라우트는 `{path}` 자리표시자를 params에서 채우고 나머지는 쿼리로, non-GET 라우트는 params 객체 전체(경로 파라미터 포함)를 JSON 본문으로 보내되 `requestBody: "empty"` 라우트는 본문·content-type 없이 보낸다.
- 목록 필터는 반복 쿼리 키다. 예: `voice.catalog?source=library&gender=F&gender=M`.
- 라우트 메타데이터 일부만 CLI가 사용한다: `chat.subscribe`(구독), `chat.stream`(전송), `dyi.export`(스트림), `voice.calls.*`(x-app-id 헤더). 그 밖의 `maxResponseBytes`·`channel`·`connectionClass`·`aliases`는 라우트 테이블에 기록만 되어 있고 CLI가 강제하지 않는다.

## 7. 부록 — TUI 브리지·ACP·음성·승인

### 7.1 TUI 브리지(`muse-cli tui`)

```text
muse-cli tui (Python launcher, tui.py)
  │  ~/.cache/muse-cli/tui/<hash>에 앱 복사·bun install --frozen-lockfile 1회
  ▼
bun src/main.tsx (OpenTUI + React)  ── 터미널 소유
  │  stdin/stdout 파이프로 JSON 줄 주고받기
  ▼
python -m muse_cli.bridge  ── Gateway 소유, 작업자 스레드 1개로 모든 게이트웨이 호출
```

- 프로토콜: UTF-8 한 줄에 JSON 객체 하나. 요청 `{"id": N, "method": "…", "params": {…}}`, 응답 `{"id": N, "result": {…}}` 또는 `{"id": N, "error": {"kind": "auth"|"not_found"|"gateway"|"timeout"|"bad_request"|"internal", "message": "…", "status": 404?}}`, 이벤트 `{"event": "…", "data": {…}}`.
- 브리지 메서드 32개(`bridge.METHODS`): `connect`, `login`, `sessions`, `open`, `history`, `send`, `new_chat`, `session_op`, `status`, `feed`, `feed_react`, `goals`, `goal`, `ideas`, `idea`, `idea_exec`, `tasks`, `task_runs`, `task_pause`, `task_resume`, `email`, `email_thread`, `files`, `download`, `approvals`, `approval_decide`, `dictation_start`, `dictation_stop`, `voice_call_start`, `voice_call_stop`, `ping`, `shutdown`.
- 주요 이벤트: `ready`, `connection`(`connecting|online|offline|auth_needed`), `message`, `draft`, `thinking`, `idle`(마지막 응답 10초 뒤 또는 응답 없이 300초), `unread`, `approvals`, `dictation`, `voice_call`, `log`.
- `send` 응답은 `{sent: true, baseline: seq}`이고 이후 `thinking` → `draft` → `message` → `idle` 이벤트가 온다. `download` 기본 폴더는 `~/Downloads/muse`.
- 브리지는 stdin이 닫히면 종료하고, `shutdown`은 게이트웨이를 닫고 exit 0. 프로토콜 stdout을 원래 fd 1에 고정하고 `sys.stdout`·fd 1은 stderr로 돌려 stray `print()`가 프로토콜을 깨지 않게 한다.
- `muse-cli tui --demo`(또는 `MUSE_CLI_DEMO=1`)는 `demo.py`의 가짜 게이트웨이로 실제 서버 모양을 흉내 내며 muse.ai에 접속하지 않는다. `MUSE_CLI_DEMO_SPEED=N`은 지연을 N배 빠르게 한다.

### 7.2 ACP(`muse-cli acp`)

- ACP(Agent Client Protocol) v1 서버, 새 줄 구분 JSON-RPC 2.0 stdio. 핸들러 7개: `initialize`, `session/list`, `session/new`, `session/load`, `session/delete`, `session/prompt`, `session/cancel`. 알림 `session/update`.
- 기본 세션 ID `main`, 히스토리 1페이지 40개·최대 25페이지, 폴링 1초/유휴 8초, `session/prompt`는 비동기로 처리해 `session/cancel`·다중 세션 폴링을 동시에 처리한다.
- JSON-RPC 오류 코드: `-32700`(parse), `-32600`(invalid request), `-32601`(method not found), `-32602`(invalid params), `-32603`(internal), `-32001`(auth), `-32002`(gateway), `-32003`(timeout).
- `MUSE_ACP_SETTLE` 초(기본 3, 최대 86400)로 응답 정착 대기 시간을 정한다. `--demo`는 가짜 데이터.

### 7.3 받아쓰기(Voyager ASR)

- 서버 토큰: §2.2의 `POST https://muse.ai/api/hatch/voice/voyager-token` → `{"token": …}`.
- WebSocket `wss://shortwave.meta.ai/voyager/v1/asr/duplex?sessionId=<uuid4>`에 연결해 첫 텍스트 프레임으로 `{"mode": "DEFAULT", "authorization": {"accessToken": "<token>"}, "audioEncoding": "PCM_16KHZ", "model": "prod"}`를 보낸다. `audioEncoding`이 없으면 서버가 `invalid_request_error`로 `audioEncoding`을 요구한다. 서버는 `{"sessionId": "…"}`로 응답한다.
- 오디오: 16 kHz 모노 s16le PCM을 2560바이트 프레임(80ms)으로 보낸다. 종료 시 마지막 프레임을 80ms로 채우고 텍스트 프레임 `{"endStream": {}}`를 보낸 뒤 최종 전사까지 최대 20초 기다린다.
- 서버 텍스트 프레임: `{"audioProgress": {"audioProcessedMs": N}}` 또는 `{"transcript": {"transcript": "…", "final": false|true, "audioProcessedMs": N}}`. `final: true`만 메시지 입력란에 넣는다.
- 401/403 토큰 응답은 받아쓰기 인증 오류(`kind: "auth"`), 그 밖의 토큰/마이크 실패는 채팅 게이트웨이 연결을 유지한 채 받아쓰기 오류(`kind: "dictation"`)로 보고한다.

### 7.4 음성 통화

- 게이트웨이 라우트 4개:

| 라우트 | HTTP | 경로 |
| --- | --- | --- |
| `voice.calls.media_endpoint` | `GET` | `/api/voice/calls/media-endpoint` |
| `voice.calls.join` | `POST` | `/voice/calls/join` |
| `voice.start_call` | `POST` | `/api/voice/start-call` |
| `voice.end_call` | `POST` | `/api/voice/end-call` |

- 웹 클라이언트는 Noise WebSocket URL과 요청 헤더에 `app_id`/`x-app-id: hatch-web`을 쓴다. 미디어 엔드포인트 요청은 쿼리 `enable_media_to_cosmos=true`를 붙인다. 응답은 snake_case `host`, `port`, `vip_type`, `ip4_address`, `ip6_address`, `enable_media_to_cosmos`이며 `enable_media_to_cosmos`가 없으면 통화를 시작하지 않는다.
- `voice.calls.join` 본문은 `{…admissionParams, call_id, enable_media_to_cosmos: true, payload_b64}`다. Cosmos 플래그가 없으면 폐기된 사이드카 경로가 410 `call_join_sidecar_retired`를 낸다.
- `payload_b64`는 Compact Thrift 메시지 2개(헤더+JOIN 요청)를 이어 붙여 base64한 것이다. 헤더 필드: `CLIENT_SESSION_ID`(1), `SERVER_INFO_DATA`(2), `TRANSACTION_ID`(3). JOIN 요청 필드: `CLIENT_UFRAG`(1), `SERVER_UFRAG`(2), `SECRETS`(3: `SRTP_KEY` 1, `CLIENT_ICE_PWD` 2, `SERVER_ICE_PWD` 3, `SERVER_PRIVATE_KEY` 4), `CLIENT_DTLS_FINGERPRINT`(4), `SERVER_PUBLIC_KEY`(5, X.509 PEM), `EDGERAY_VIP`(6), `APP_MESSAGES`(7), `CLIENT_DTLS_MODE`(8), `GENAI_TIER`(10), `AUDIO_TRACK_TYPE`(11), `VIDEO_TRACK_TYPE`(12), `VIP_TYPE`(13), `ENABLE_DTLS_IN_STUN`(14), `AI_SESSION_CALLING_PARAMS`(16), `USE_CASE`(17, Hatch는 26), `CLIENT_AUDIO_SSRC`(20). 응답은 `SERVER_UFRAG_UPDATED`(1), `EDGERAY_VIP_UPDATED_IP_V4`(2), `EDGERAY_VIP_UPDATED_IP_V6`(3), `ACCEPTED_CLIENT_AUDIO_SSRC`(5, i64).
- 업스트림은 이 필드 번호를 웹 번들에서 읽었고 라이브 JOIN으로 검증하지 않았다고 적었다 → 서버가 실제로 요구하는 선택 필드와 미디어 동작은 `미확인`. Cosmos 오디오는 Opus payload type 111, 원격 SSRC 200. `MUSE_CLI_VOICE_COSMOS=0`이면 로컬 WebRTC 루프백.

### 7.5 승인(휴먼 인 더 루프)

- 승인 요청은 채팅 이벤트가 아니라 sentinel 서비스 폴링으로 온다. `egress.approvals`(GET `/approvals`, service `sentinel`) → `{"pending_approvals": [Approval…], "recent_approvals": [Approval…]}`(이전 페이로드는 `pending`/`recent`).
- `status: "pending"`이면서 `request_expires_at_ms`가 미래이거나 없는 것만 대기 중이다. 주요 필드: `approval_id`, `requested_at_ms`, `request_expires_at_ms`, `display`(카드: `action_description`/`action_label`, `permission_question.text`, `request_preview_document.blocks[].rows[]`, `detail_rows` 등), `payload.connector_payload`/`payload.type`, `session_scope_id`/`session_id`, `message_revision`, `decision_options[{kind, label_text, label: {kind, scope?}}]`.
- 결정: `egress.approval.decide`(POST `/approvals/{approval_id}/decide`, service `sentinel`) 본문 `{"approval_id", "decision", "notification_channel": "ui", "expected_message_revision"?, "always_scope"?}`. `decision`은 선택한 옵션의 `kind`, `always_scope`는 옵션의 `scope`, `expected_message_revision`은 `message_revision`을 보낸다. `allow_always` 결정은 `allow_always_scope`도 보낸다.
- sentinel 오류(예: 기능 없는 계정의 501)는 채팅 연결을 끊지 않고 나중에 다시 시도한다.

### 7.6 메시지 인용

- 인용은 `chat.stream` 본문에 `in_reply_to: "<target message_id>"`를 `items`, `node_id`, `capabilities`와 함께 넣는다. 서버는 전송을 `1`로 응답하고, `chat.history`의 `message.user` 이벤트에 `reply_to_message_id`로 관계를 되돌려 준다(최상위와 `payload` 양쪽). 웹 클라이언트는 위젯·이미지·메일·목표·피드 대상에 `reply_to_target`도 쓰지만 CLI는 일반 메시지 인용만 다룬다.
