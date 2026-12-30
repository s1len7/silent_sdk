---
name: tui-design
description: 터미널 UI(TUI)를 설계·목업·구현·검토할 때 쓴다(전체 화면 TUI, 대화형 CLI·피커, tmux·Neovim·k9s·lazygit 같은 호스트 안의 플러그인 패널·팝업 포함). 레이아웃·키바인딩·상태·색을 코드·실행 캡처·스크린샷에서 리뷰하거나 재설계할 때, .mock 프레임 목업과 HTML 갤러리를 만들 때, Ink·Textual·Bubble Tea·Ratatui·gum으로 구현·수정할 때, Catppuccin·Dracula·Nord·Gruvbox·Tokyo Night·Rosé Pine 같은 색 체계를 토큰에 매핑하고 대비를 검사할 때, 글리프 정렬·깜빡임·NO_COLOR·종료 코드·시그널·파이프 문제를 고칠 때 사용한다. 웹·네이티브 GUI, 터미널 에뮬레이터·에디터·셸 프롬프트 테마에는 쓰지 않는다.
license: MIT
metadata:
  author: diegomarino
  origin: external
  source: https://github.com/diegomarino/tui-design
---

# tui-design

이 스킬은 [diegomarino/tui-design](https://github.com/diegomarino/tui-design)의 `skills/tui-design/`을 커밋 `bc81639c83fb01feb74429454e4ad50706b7bb86`(2026-10-08, main)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문의 `SKILL_DIR/scripts/<name>`, `references/...`, `assets/...`는 모두 `.agents/skills/tui-design/upstream/` 아래 경로다. 예: `python3 .agents/skills/tui-design/upstream/scripts/render_mockup.py FILE --check`.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다. 산출물은 작업 디렉터리나 `tmp/`에 두고, 다른 저장소에 쓰기 전에는 묻는다.
- **의존 도구**: Python 3.11+, 일부 스크립트(`prep_screenshot.py`·`sample_colors.py`·`merge_description.py`)는 `uv`(jsonschema·numpy·pillow), PNG 렌더는 `rsvg-convert`, 캡처는 `tmux`·`fc-match`가 필요하다. 없으면 그 단계만 건너뛰고 사용자에게 알린다.
- `check_versions.py --online`만 외부 레지스트리(npm·PyPI·crates.io·api.github.com·proxy.golang.org)에 접속한다. 환경변수 `GITHUB_TOKEN`이 있으면 api.github.com 요청에만 Bearer로 붙는다. 기본(오프라인) 실행은 저장소 파일만 읽는다.
