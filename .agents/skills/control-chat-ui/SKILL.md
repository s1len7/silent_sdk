---
name: control-chat-ui
description: Windows 채팅 앱(Pickle·Muse·카카오톡 등)을 프로필별 UI 자동화 MCP(chat_status·chat_read·chat_send 등)로 읽고 보내는 절차. 앱 직접 지시나 대화·한도 상태 확인에 사용.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-27 · 갱신일: 2027-01-03 · 기준 도구: control-chat-ui 워커 MCP(chat_*), Muse 앱 7.19.0.0·Pickle 2026.1225.2347.0·카카오톡 26.11.0.5380(README 동작 테스트 2026-12-29) · 검증 환경: Windows desktop 앱 UI(2026-12-29 기록), 이번 갱신은 문서 검토만

# `control-chat-ui`

`tools/silent-hub/control-chat-ui/`는 앱별 셀렉터·규칙을 `profiles/<이름>.json`에 두고, 전송 방식은 `backends/`와 프로필의 `send_mode`로 나누는 공통 워커다. Pickle은 `profiles/pickle.json`(포커스+클립보드 레거시), Muse는 `profiles/muse.json`(비포커스 UIA 패턴)을 쓴다. 평소 소통은 Slack·Discord 통로를 우선하고, 앱으로 직접 지시해야 할 때만 이 도구의 MCP를 쓴다.

## 1. 순서

1. `chat_status`로 프로필의 한도·입력란·전송 버튼 상태를 확인한다. `can_send=false`면 보내지 않는다. 한도는 매일 04:00 KST에 충전되므로, 급하지 않으면 충전 뒤로 미루고 그 사실을 보고한다.
2. 보내기 전에 `chat_read`로 최근 대화 맥락을 확인한다. 같은 지시가 이미 가 있으면 중복 전송하지 않는다.
3. `chat_send`로 보내고 결과 `sent=true`인지 확인한다. 실패하면 워커가 입력란 초안을 복원하므로 재시도는 1회만 하고, 그래도 안 되면 `chat_inspect`로 실제 컨트롤을 확인한 뒤 해당 프로필만 고친다. 검증 결과가 false여도 앱이 늦게 렌더할 수 있으므로 `chat_read`로 문구를 확인해 판단하되, 입력란에 같은 문구가 남아 있으면 전송으로 보지 않는다.
4. 답을 기다릴 때는 `chat_read`를 간격을 두고 확인한다. 무한 폴링하지 않는다.
5. `chat_read`·`chat_send`·`chat_status` 결과의 `room_state`(`main`/`side`)와 `room_mismatch`를 반드시 확인한다. 프로필이 `chat_room.mode: main`인데 `room_state: side`면 **화면에 사이드 방이 떠 있어 읽은 행은 메인 방 대화가 아니다**. 이때 "새 메시지 없음"으로 단정하지 말고, `chat_select_room`으로 메인(`__main__`)에 돌아갈지 사용자에게 묻거나 방 이름을 함께 보고한다. `rows_dropped`·`items_dropped`·`truncated`가 있으면 결과가 잘린 것이므로 전체 대화로 해석하지 않는다.

## 2. 세션 모델(`session_model`)과 방 선택

프로필마다 `session_model`을 명시한다. 비교표는 [agent-profiles.md](../../../docs/architecture/agent-profiles.md)의 "세션 모델" 절 참고.

- `single`: Pickle. 메인 대화 타임라인 1개(클론 채팅은 별도).
- `main_plus_side`: Muse. 메인 방 + 주제별 사이드 방, 데스크톱 UI에는 활성 방 1개만 보인다.
- `flat_multi`: Hermes·Claude Code·OpenCode·Cline·Codex·Copilot CLI. 메인 방 없이 세션·스레드 ID가 동등(데스크톱 GUI 활성 방 동작은 미확인).
- `messenger`: Discord·Slack(API 병렬 접근), 카카오톡(방을 열면 포커스·읽음 처리 발생).

공통 원칙:

1. 프로필에 `session_model`을 빠짐없이 적는다.
2. 방 전환은 UI보다 헤드리스·API 경로를 먼저 쓴다(Muse `muse_list_rooms`·`muse_select_room`, 헤드리스 `muse-cli --thread`, Discord·Slack API).
3. UI로 방을 바꿀 때 사용자가 다른 방을 쓰는 중이면 방을 가로채지 말고 중단·보고한다.

`main_plus_side` 확정 규칙: 방을 지정하지 않으면 **메인 방**, 방을 명시하거나 헤드리스 `--thread`를 쓰면 **사이드 방**, 사용자가 다른 방을 쓰는 중이면 **UI 전환 없이 중단·보고**.

데스크톱 UI는 활성 방 1개만 보여 주므로, 워커는 읽은 결과에 실제 방 상태를 남긴다: `room_state`(`main`/`side`), `room_expected`(프로필 `chat_room.mode`), `room_mismatch`(둘이 다름). 판정 근거는 프로필 `rooms.default_button_name_regex`(예: `^기본 채팅으로 돌아가기$`) 버튼의 유무다. 이 필드가 없던 시절 `muse_read`가 사이드 방을 메인 방으로 오독해 회신을 놓쳤다(2026-12-31).

## 3. 프로필별 주의

- `pickle`: `send_mode`를 지정하지 않은 레거시 경로라 창 포커스·클립보드를 건드린다. 사용자가 desktop을 쓰는 중에는 호출하지 않는다. 입력란이 없으면 `input element not found`로 중단되므로, 앱이 채팅 화면이 아니면 보내지 말고 화면 위치를 먼저 확인한다.
- `muse`: `send_mode: uia_patterns`라 포커스·클립보드 없이 `ValuePattern`·`InvokePattern`으로 보낸다. 최소화 상태는 `ShowWindow(hWnd, 4)`로 복원한 뒤 전송한다. 원격의 Muse 호출은 `muse_cli`를 먼저 쓰고, `muse_cli`가 불가할 때만 이 GUI 경로(`muse_send`)로 폴백한다.
- `kakao`: 읽기 전용이다. `chat_status`로 실행·열린 방을 보고, `chat_read`에 `room`(별칭 또는 정확한 제목)을 줘서 허용 목록 방만 읽는다. `room`을 비우면 방 목록을 반환한다. 방 열기는 카카오톡 창을 앞으로 가져오고 읽음 처리되므로, 사용자가 desktop을 쓰는 중에는 호출하지 않는다. 전송은 구현되어 있지 않다.
- 새 앱은 `profiles/<이름>.json` 1개만 추가한다. 카카오톡처럼 UIA를 주지 않는 앱은 `backends/`에 전용 백엔드를 둔다. 창 제목으로 창을 찾을 때는 프로필 이름의 한·영 별칭을 `config/agent-aliases.json`에서 읽으므로 새 프로필의 별칭도 거기에 등록한다(`Pickle`/`피클` 같은 이름을 코드에 직접 비교하지 않는다). 앱 업데이트로 UIA 구조가 바뀌면 `chat_inspect`로 확인 후 해당 프로필만 수정한다.

## 4. 금지·주의

- 사용자가 desktop을 쓰는 중에는 호출하지 않는다. Pickle 레거시 경로는 특히 포커스와 클립보드를 바꾼다.
- 한도 소진 상태에서 반복 전송을 시도하지 않는다.
- 비밀값·개인정보를 앱 메시지에 넣지 않는다.
- 전송 성공이 검증되지 않은 상태에서는 보냈다고 단정하지 말고 `sent` 값을 근거로 보고한다.
- 앱을 실제로 테스트하면 [control-chat-ui README](../../../tools/silent-hub/control-chat-ui/README.md)의 「동작 테스트 기록」 표(버전·일시)를 갱신한다.