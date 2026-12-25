# control-chat-ui

Windows 데스크톱 채팅 앱(`Pickle`, `Muse`, `ChatGPT`, `Claude` 등)을 **프로필 JSON 하나**로 붙이는 공통 UI 자동화(UIA) MCP 서버 및 CLI다. 기존 `control-pickle-ui`는 하위 호환을 위해 그대로 유지한다.

## 지원 프로필 (`profiles/`)

| 프로필 | 대상 앱 | 비고 |
| --- | --- | --- |
| `pickle` | `Pickle.Desktop` MSIX (`PickleWindows`) | 기존 `control-pickle-ui` 셀렉터 이관 |
| `muse` | `Facebook.Muse` MSIX | 실기기 `inspect`로 셀렉터 검증 가능 |

새 앱(예: `chatgpt.json`, `claude.json`)을 추가할 때는 `profiles/<이름>.json` 파일 1개만 만들면 된다.

## 도구

| 도구 | 하는 일 |
| --- | --- |
| `chat_status` | 패키지 설치 여부, 실행 창 제목/PID, 한도 상태, 전송 가능 여부 |
| `chat_inspect` | 창 UIA 컨트롤 요약 덤프 (최대 150개, 셀렉터 검증용) |
| `chat_read` | 최근 채팅 텍스트 행 `count`개 읽기 (1~50, 기본 10) |
| `chat_send` | 메시지 전송 후 화면 확인 (창 포커스·클립보드 덮어쓰기 주의) |

## 사용법

```powershell
# CLI 모드 (pickle-remote-bridge /mcp 화이트리스트에서 호출)
python tools/control-chat-ui/server.py --cli profiles
python tools/control-chat-ui/server.py --cli status --profile muse
python tools/control-chat-ui/server.py --cli inspect --profile muse --limit 60
python tools/control-chat-ui/server.py --cli read --profile muse --count 10
python tools/control-chat-ui/server.py --cli send --profile muse --text "hello"
```

## 등록 예시 (로컬 stdio MCP)

```json
{
  "mcpServers": {
    "control-chat-ui": {
      "command": "python",
      "args": ["tools/control-chat-ui/server.py", "--profile", "muse"]
    }
  }
}
```

## 주의

- 현재 기본 동작은 창을 앞으로 가져와 포커스하고 클립보드를 덮는 방식이다 (`ShowWindow(hWnd, 9)` + `SetForegroundWindow` + `SendKeys`). 사용자가 `desktop`을 쓰는 중에는 `chat_send`를 호출하지 않는다.
- **향후 비포커스 대안(참고)**: 최소화 해제는 `ShowWindow(hWnd, 4)`(`SW_SHOWNOACTIVATE`)로 포커스 없이 시도할 수 있고, 전송도 대상 앱이 UIA `ValuePattern.SetValue`·`InvokePattern.Invoke`를 지원하면 포커스·클립보드 없이 처리할 수 있다 (앱별 지원 여부는 `inspect` 실측 필요).
- 앱 업데이트로 UIA 구조가 바뀔 수 있으므로, 전송 실패 시 `inspect`로 실제 컨트롤을 확인한 뒤 해당 `profiles/<이름>.json`만 수정한다.
