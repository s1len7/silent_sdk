# silent-hub tests

Monitor page, SSH status, Nexus SYS resource panel, terminal image preview, safe local pull helper, monitor auth digest (non-ASCII token/cookie), supervised-module stop flag path, UTF-8 BOM tray-config readers, `tray-config.schema.json` contract (`tray-config.json` validation, invalid-value rejection, stdlib-only fallback validator), `/health` 5-field baseline helper (`health_contract.py`), Macros tab (API/TUI/web wiring), M11 Phase 1 read-only file browser (quick search, selection/invert, sort direction, root switcher, preview), M11 Phase 2 safe file writes (copy/move/mkdir/confirmed delete, root boundary and web API auth checks), M11 Phase 3 CLI agent integration (`agent-bridge` only, message/path/reply bounds, alias allowlist, bridge-down fallback, 409/429/502/504 mapping, web API auth/Origin checks, TUI overlay and web modal/overlay wiring, without real CLI calls) tests.

YouTube 위젯 창 실행 경로 공통화(트레이 메뉴·PhoneBox·monitor·remote-mcp가 모두 같은 `youtube-singleton.ps1`과 `open-web-widget.ps1`을 거치는지, 창 탐색 중복이 없는지) 테스트.

Run in CI by the `Python unit tests` job (`.github/workflows/static-checks.yml`) with `python3 -m unittest discover -s tools/silent-hub/tests`.
