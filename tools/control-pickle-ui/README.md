# control-pickle-ui

desktop 피클 Windows 앱(`Pickle.Desktop` MSIX)을 로컬 에이전트가 UI 자동화로 조작하는 MCP 서버다. 피클 앱에는 로컬 API·MCP·CLI가 없어서, UIA(UI Automation) 트리를 읽고 입력란·전송 버튼을 클릭하는 방식이다.

## 도구

| 도구 | 하는 일 |
|---|---|
| `pickle_status` | 앱 실행 여부, 사용량 한도 여부(`quota_limited`), 전송 가능 여부(`can_send`) |
| `pickle_read` | 최근 채팅 메시지 `count`개 읽기 (기본 10) |
| `pickle_send` | 메시지 전송 후 채팅 행에 떴는지 확인. 한도 중이면 `quota_limited` 오류 |

## 구조

- `server.py`: stdio MCP 서버 (의존성 없음). 요청을 `%TEMP%\control-pickle-ui\` JSON 파일로 쓰고 예약 작업 `control-pickle-ui worker`를 깨운 뒤 결과 파일을 기다린다.
- `control_pickle_ui.ps1`: 사용자 세션에서 도는 워커. SSH 세션(세션 0)에서는 창을 만질 수 없어 예약 작업(Interactive)으로 실행한다.

## 등록 예시

```json
{
  "mcpServers": {
    "control-pickle-ui": {
      "command": "python",
      "args": ["C:/Users/silent/silent_sdk/tools/control-pickle-ui/server.py"]
    }
  }
}
```

## 한계와 주의

- 창을 앞으로 가져오고 클립보드를 덮는다. 사용자가 desktop을 쓰는 중에는 호출하지 않는다.
- 사용량 한도는 매일 04:00 KST에 충전된다. 한도 중에는 전송 버튼이 비활성화돼 `pickle_send`가 실패한다.
- 앱 업데이트로 UIA 구조가 바뀌면 깨질 수 있다. 입력란은 `ControlType.Edit`, 전송 버튼은 `AutomationId=trailing`, 채팅 행은 `ClassName=chat_row`로 찾는다.
- 2026-12-25 검증: 앱 실행, 채팅 읽기, 입력란 입력, 한도 판정까지 확인. 전송 성공은 한도 충전 뒤 재시험 필요.
