# silent-hub tests

Monitor page, SSH status, Nexus SYS resource panel, terminal image preview, safe local pull helper, monitor auth digest (non-ASCII token/cookie), M11 tab (Phase 1 read-only search/preview and Phase 2 safe file writes: copy/move/mkdir/confirmed delete, root boundary and web API auth checks), and Macros tab (API/TUI/web wiring) tests.

Run in CI by the `Python unit tests` job (`.github/workflows/static-checks.yml`) with `python3 -m unittest discover -s tools/silent-hub/tests`.
