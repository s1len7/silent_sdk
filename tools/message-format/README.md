# message-format

외부 채널로 나가는 메시지의 발신 접두사, 오류·오프라인 답글, 긴 메시지 분할·절단 정책을 모은 공용 라이브러리다. 표준 라이브러리만 쓰는 단일 파일 `message_format.py`로, 다른 도구는 경로를 `sys.path`에 넣어 `import message_format`으로 쓴다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `message_format.py` | 접두사(`sender_prefix`, `add_sender_prefix`), 분할(`split_message`), 절단(`truncate_text`), 오류·오프라인 포맷터(`format_error`), 발신 양식 검증(`outbound_violations`) |
| `check_outbound_format.py` | 외부 발신 메시지 양식 정적 검사기(`[Pickle] ` 접두사 누락·금지 태그). `.githooks/check-message-format.sh` 훅과 CI가 호출 |
| [../../tests/test_message_format.py](../../tests/test_message_format.py) | 위 API의 단위 테스트 (CI `python-tests`의 `tests` 묶음에서 실행) |
| [../../tests/test_message_format_hook.py](../../tests/test_message_format_hook.py) | 검사기·훅 스크립트의 단위 테스트 (같은 묶음에서 실행) |

## API

| 함수 | 하는 일 |
| --- | --- |
| `sender_prefix(agent_name)` | 에이전트 이름을 `[Pickle] ` 형태의 발신 접두사로 만든다 |
| `add_sender_prefix(text, prefix=None)` | 본문 맨 앞에 접두사를 한 번만 붙인다. 기본은 `[Pickle] `이고, 빈 본문은 그대로 돌려준다 |
| `split_message(text, limit, boundary="newline", keep_code_fences=False, reserve=0)` | `limit`(문자 수) 이하 조각으로 나눈다. `boundary`는 `newline`(줄바꿈 우선) 또는 `word`(줄바꿈 → 공백 우선), `keep_code_fences=True`면 코드 펜스를 조각마다 닫고 다시 연다 |
| `truncate_text(text, limit, marker="\n...[truncated]", unit="chars")` | `limit`을 넘으면 잘라내고 끝에 `marker`를 붙인다. `unit="bytes"`면 UTF-8 바이트 경계를 지켜 자른다 |
| `format_error(error, sender="Pickle", model=None, message_id=None, reason=None, detail_limit=300)` | `reason`이 있으면 `[kiro] offline (model=kiro, reason=timeout)`, 없으면 `[Pickle] error: TimeoutError: timed out (model=..., msg=...)` 한 줄을 만든다. 예외 본문은 한 줄로 정리하고 `detail_limit`자로 줄인다 |
| `outbound_violations(text, prefix="[Pickle] ", forbidden_tags=FORBIDDEN_TAGS)` | 외부 발신 메시지 한 건이 양식을 어기는 항목 목록을 돌려준다: 접두사 누락 `missing_prefix`, 금지 태그 `forbidden_tag:<태그>`. `[공지] <제목>` 공지 양식과 빈 본문은 접두사 누락으로 보지 않고, `prefix=None`이면 접두사 검사를 건너뛴다 |
| `FORBIDDEN_TAGS` | 외부 채널로 보내면 안 되는 방송 멘션 태그(`@everyone`·`@here`·`@channel`·`@all`·`<!everyone>`·`<!here>`, 대소문자 무시). 근거: `.silent/rules/team-member-guide.md` `@everyone`·`@here` 금지 |

## 사용

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "message-format"))
import message_format

message_format.add_sender_prefix("보고 드립니다", message_format.sender_prefix("Pickle"))
for chunk in message_format.split_message(long_text, 2000, boundary="word", keep_code_fences=True):
    send(chunk)
```

## 적용 범위

- 접두사 정책의 정본은 [`.silent/rules/agents/pickle.md`](../../.silent/rules/agents/pickle.md)·[`IDENTITY.md`](../../IDENTITY.md), 메시지 규칙은 [`.silent/rules/reporting-and-writing.md`](../../.silent/rules/reporting-and-writing.md)다.
- `tools/silent-hub/`의 기존 구현(`agent-bridge/bridge-client/relay_client.py`의 `split_text`, `agent-bridge/telegram/telegram_bridge.py`의 `split_text`, `agent-bridge/discord/bridge_recovery.py`의 `offline_reply`, `remote-mcp/server.py`의 `_truncate` 등)은 아직 이 모듈을 쓰지 않는다. 호출부 이관은 후속 이슈에서 진행한다(이 라이브러리는 호출부와 독립적으로 먼저 둔다).

## 자동 검사 (재발 방지 훅)

`check_outbound_format.py`가 외부 발신 메시지 양식을 정적으로 점검한다. 커밋 전에는 `.githooks/pre-commit`이 스테이징된 변경 파일만, CI(`sh .githooks/pre-commit --all`)에서는 추적 중인 전체 Python 파일을 검사한다.

| 검사 | 차단 조건 |
| --- | --- |
| `forbidden_tag` | 문자열 리터럴에 금지 태그(`FORBIDDEN_TAGS`)가 들어 있음(함수·클래스 docstring 제외) |
| `missing_prefix_helper` | `message_format`을 import한 파일에서 `split_message`·`truncate_text`로 본문을 만들면서 `add_sender_prefix`·`sender_prefix`·`format_error`를 하나도 쓰지 않음 |
| `invalid_prefix` | `add_sender_prefix(text, "Pickle")`처럼 대괄호 없는 접두사 문자열 리터럴을 넘김 |

- **검사 범위 경계**: `message_format`을 아직 쓰지 않는 파일은 접두사 검사 대상이 아니다(신규·이관 파일만 opt-in). `tools/silent-hub/` 레거시 경로와 테스트 파일(`tests/`, `test_*.py`, `*_test.py`), `message_format.py` 자신은 allowlist로 제외한다.
- **예외 표시**: 불가피한 파일은 어디든 `message-format-exception: <사유>` 주석을 달면 그 파일을 건너뛴다.

```bash
# 스테이징된 파일 검사 (git hook과 같은 모드)
sh .githooks/check-message-format.sh
# 추적 중인 전체 파일 검사 (CI)
sh .githooks/check-message-format.sh --all
# 외부로 보내기 전 메시지 한 건 검사
python3 tools/message-format/check_outbound_format.py --text "[Pickle] 보고 드립니다"
```

## 테스트

```bash
python3 -m unittest tests.test_message_format tests.test_message_format_hook
```
