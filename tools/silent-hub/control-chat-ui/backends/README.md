# backends

전송 방식별 워커 스크립트 모음이다. 앱별 셀렉터·규칙은 [`../profiles/`](../profiles/)에 JSON으로 분리하고, 전송 메커니즘이 실제로 다른 경우에만 여기에 백엔드를 둔다.

| 파일 | 방식 | 대상 |
| --- | --- | --- |
| `legacy_focus.ps1` | 창 포커스 + 클립보드 붙여넣기 (`Enter`) | 기존 `Pickle` 세션 워커 (`remote-mcp/chat_session.py` 호출) |
| `../control_chat_ui.ps1` | 프로필 기반 통합 워커 (`uia_patterns` 비포커스 + `legacy`) | `Muse` 등 `control-chat-ui` 프로필 전반 |
| `kakao_win32.py` | Win32 창 클래스 + 채팅 목록 검색 + Ctrl+A/Ctrl+C 복사 파싱 (읽기 전용) | 카카오톡 PC (`profiles/kakao.json`) |
| `muse_cli.py` | 헤드리스 `muse-cli` 명령(JSON) 안전 호출 (`shell=False`, 창 포커스·클립보드 없음) | Muse 프로필 플랜 B (`--backend muse-cli` / `auto`) |
