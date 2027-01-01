# silent-hub tests

Monitor page, SSH status, Nexus SYS resource panel, terminal image preview, safe local pull helper, monitor auth digest (non-ASCII token/cookie), supervised-module stop flag path, UTF-8 BOM tray-config readers, Macros tab (API/TUI/web wiring), M11 Phase 1 read-only file browser (quick search, selection/invert, sort direction, root switcher, preview), M11 Phase 2 safe file writes (copy/move/mkdir/confirmed delete, root boundary and web API auth checks), and M11 Phase 3 CLI agent integration (`agent-bridge` only, message/path/reply bounds, alias allowlist, bridge-down fallback, 409/429/502/504 mapping, web API auth/Origin checks, TUI overlay and web modal/overlay wiring, without real CLI calls) tests.

Run in CI by the `Python unit tests` job (`.github/workflows/static-checks.yml`) with `python3 -m unittest discover -s tools/silent-hub/tests`.
