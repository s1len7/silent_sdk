# web

silent-tray 웹 서브모듈입니다. 모니터 서버(`../monitor-server.py`, 8777)가 아래 페이지를 서빙합니다.

- `page.html`: TUI 웹 페이지(Nexus·TUI Monitor·GUI Monitor·Chatting·Repo Size). 상수는 서버가 `../tui.py`에서 주입합니다.
- `tui_page.py`: 페이지 조립, 프레임 렌더링, 상태·시스템 리소스(CPU·RAM·Disk·UP) 스냅샷 배경 갱신 및 `/api/resources` 응답.

인증: 테일넷 안 기기는 로그인 없이 허용하고, 그 밖은 토큰·쿠키·아이디 로그인을 씁니다.
