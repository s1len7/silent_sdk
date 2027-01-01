# .agents

AI 에이전트 작업 공간의 진입점 폴더다. 업계 표준 위치인 실행 절차(스킬)와 루트 지침 로더만 두고, 규칙·서브에이전트·출력 스타일·스킬 장부 같은 저장소 전용 에이전트 설정 원본은 [`.silent/`](../.silent/README.md)에, 설계 근거·가이드와 사람이 읽는 문서는 [`docs/`](../docs/README.md) 아래에 둔다.

## 구성

| 항목 | 역할 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | 루트 [AGENTS.md](../AGENTS.md)를 불러오는 로더 (`@../AGENTS.md`) |
| [skills/](skills/) | 작업별 실행 절차 `<이름>/SKILL.md` (에이전트 표준 위치). 전체 목록·출처·라이선스는 [skills/README.md](skills/README.md). 직접 읽는 에이전트: Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI·Junie (Claude Code는 `.claude/skills` 정션, OpenClaw 등은 setup 복사) |
| `README.md` | 이 문서 — `.agents/` 구조와 진입점 안내 |

```text
.agents/
├─ AGENTS.md   # 루트 AGENTS.md 로더
├─ README.md   # 이 문서
└─ skills/     # 작업별 실행 절차 <이름>/SKILL.md
   └─ <이름>/
      ├─ SKILL.md      # 필수: frontmatter(name, description, metadata) + 절차
      ├─ scripts/      # 선택: 실행 코드
      ├─ references/   # 선택: 참고 문서
      └─ assets/       # 선택: 템플릿·리소스
```

- 각 스킬은 [agentskills.io 명세](https://agentskills.io/specification)의 `SKILL.md` 진입점을 쓴다. 같은 도메인의 절차가 여러 개면 묶음 스킬 하나에 `SKILL.md`(색인)와 `steps/`·`references/`를 둔다.
- 슬래시 명령(`/<명령>`)은 모두 `.agents/skills/` 스킬로 통합했다. `.agents/skills/<명령>/SKILL.md`를 부르며 별칭(`/18` → `prevent`, `/pend` → `pending-commits` 등)도 별칭 스킬로 남아 있다.
- 외부 원본을 고치지 않고 두는 스킬은 `upstream/`에 원문을 둔다.
- 스킬을 쓰는 스크립트는 `.agents/skills/`가 없어도 실패하지 않게 만든다.

## 스킬 목록

스킬별 쓰는 때·출처·라이선스 표는 [skills/README.md](skills/README.md)가 단일 정본이다. 이 문서는 `python3 tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 `.silent/skills-lock.json`, 루트 `skills-lock.json`에서 생성한다(조회: `python3 tools/list-skills/list_skills.py --origin <origin>`, 최신성 검사: `--check`). 직접 고치지 말고 원본을 고친 뒤 다시 생성한다.

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

`mattpocock/skills`에서 가져온 8개 스킬은 desktop 셀업([`setup-mattpocock-skills.ps1`](../devices/desktop/scripts/setup-mattpocock-skills.ps1))이 원본 플러그인 27종을 전역에도 설치하므로 전역 `~/.agents/skills/`와 저장소 `.agents/skills/`에 같은 이름이 함께 있을 수 있다. silent_sdk 안에서는 저장소 사본을 정본으로 본다.

## 새 스킬을 추가할 때

새 스킬 규칙(원본 위치, frontmatter, 묶음 스킬 구조, `skills-lock`·`upstream/` 배치, `description` 범위, 목록 생성)은 [device-and-setup.md §3](../.silent/rules/device-and-setup.md#3-silent_sdk-구조-및-에이전트-파일)에, 만드는 절차는 [skill-creator](skills/skill-creator/SKILL.md)에 있다.

## 관련 문서

- 규칙(`.silent/rules/`)·서브에이전트(`.silent/agents/`)·출력 스타일(`.silent/output-styles/`)·공용 메모리(`.silent/memory/`)·`skills-lock.json` 구성: [.silent/README.md](../.silent/README.md)
- 3분할(`.agents/`·`.silent/`·`docs/agent/`) 개념과 폴더 배치 안내: [docs/agent/README.md](../docs/agent/README.md)
- 에이전트별 로딩 방식과 `.claude/` 정션 설계: [agent-workspace-structure.md](../docs/architecture/agent-workspace-structure.md)
- 규칙·스킬·지침의 상하관계: [docs/agent/README.md](../docs/agent/README.md#지침규칙스킬-상하관계)
