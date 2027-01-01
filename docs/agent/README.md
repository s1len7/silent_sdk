# AI 에이전트 문서 (`docs/agent/`)

특정 에이전트에 묶지 않는 AI 에이전트 공통 자산(규칙 상세·서브에이전트·출력 스타일)의 원본과 에이전트 문서 구조 안내를 두는 폴더다. 핵심 원칙(`What`)은 루트 [AGENTS.md](../../AGENTS.md)에 있고, 공통 성격(`Who`)은 루트 [SOUL.md](../../SOUL.md)에, 공통 정체성 사실값(`Who`)은 루트 [IDENTITY.md](../../IDENTITY.md)에 있으며, 상세 규칙(`How`)은 `docs/agent/rules/`에, 실행 절차는 `.agents/skills/`에, 설계 근거(`Why`)는 `docs/architecture/`에, 실무 가이드·템플릿은 `docs/guides/`에 둔다. 사람·지시자만 읽는 문서도 `docs/`에 둔다. 지침·스킬·서브에이전트·MCP 등록 구조는 AI 에이전트 워크스페이스 문서 구조(`docs/architecture/agent-workspace-structure.md`)를 본다.

## 폴더 배치

에이전트 표준 위치(industry standard)인 스킬만 `.agents/skills/`에 두고, 비표준 폴더·파일은 `docs/` 아래로 옮겼다. 구조는 에이전트 de-jure 표준과 de-facto 표준을 참고하여 정의한다.

- [agents.md](https://agents.md/#examples)
- [Agentskills.io](https://agentskills.io/specification)
- [claude.com](https://code.claude.com/docs/en/claude-directory)

```text
.agents/
├─ skills/            # 특정 작업용 실행 절차 (<이름>/SKILL.md) — 공통 (에이전트 표준 위치)
│  ├── SKILL.md          # Required: metadata + instructions
│  ├── scripts/          # Optional: executable code
│  ├── references/       # Optional: documentation
│  ├── assets/           # Optional: templates, resources
│  └─ ...               # Any additional files or directories
└─ AGENTS.md          # 루트 AGENTS.md를 불러옴 — 공통

docs/
├─ agent/
│  ├─ rules/          # 주제별 상세 규칙 (How) — 공통
│  ├─ agents/         # 서브에이전트 정의 — Claude Code 전용
│  ├─ output-styles/  # 출력 스타일 정의 (silent-report.md) — Claude Code 전용
│  └─ skills-lock.json # adapted/external 스킬 기록
├─ architecture/      # 설계 근거·시스템 구조·프로토콜 규격 (Why) — 공통
└─ guides/            # 실무 가이드·템플릿 + 사람용 학습 가이드 — 공통
```

`skills/`·`AGENTS.md`·`docs/agent/rules/`·`docs/architecture/`·`docs/guides/`는 모든 에이전트가 함께 쓰는 공통 자산이고, `docs/agent/agents/`·`docs/agent/output-styles/`는 Claude Code 전용 형식의 원본이다(다른 에이전트는 읽지 않는다).

| 경로 | 구분 | Git 추적 | 직접 읽는 에이전트 | 비고 |
| --- | --- | --- | --- | --- |
| `.agents/skills/` | 공통 | 추적 | Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI·Junie | Claude Code는 `.claude/skills` 정션, OpenClaw 등은 setup 복사 |
| `docs/agent/rules/` | 공통 | 추적 | Claude Code (`.claude/rules` 정션) | 타 에이전트는 루트 `AGENTS.md` 포인터로 진입 |
| `docs/architecture/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 설계 근거·구조·프로토콜 규격 (`llms.txt` 색인) |
| `docs/guides/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 실무 가이드·템플릿과 사람용 학습 가이드 (`llms.txt` 색인) |
| `docs/agent/agents/` | Claude Code 전용 | 추적 | Claude Code (`.claude/agents` 정션) | 서브에이전트 정의 원본 ([`docs-reviewer`](agents/docs-reviewer.md)) |
| `docs/agent/output-styles/` | Claude Code 전용 | 추적 | Claude Code (`.claude/output-styles` 정션) | 출력 스타일 정의 ([`silent-report`](output-styles/silent-report.md)) |

- 슬래시 명령(`/<명령>`)은 모두 `.agents/skills/` 스킬로 통합했다. `.agents/skills/<명령>/SKILL.md`를 부르며 별칭(`/18` → `prevent`, `/pend` → `pending-commits` 등)도 별칭 스킬로 남아 있다.
- `.claude/` 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 AI 에이전트 워크스페이스 문서 구조(`docs/architecture/agent-workspace-structure.md`)를 본다.

## 지침·규칙·스킬 상하관계

`지침(AGENTS.md)` 아래 `규칙(docs/agent/rules/)`과 `스킬(.agents/skills/)`이 병렬로 놓인다. 지침 라우팅 표가 상황에 맞는 규칙과 작업용 스킬을 각각 가리키며, 스킬은 특정 규칙 하나에만 종속되지 않고 여러 규칙의 제약을 동시에 받는다.

충돌 시 우선순위와 "가능한데 미확인으로 끝난" 문제의 진단 기준은 [verification-and-security.md §6](rules/verification-and-security.md#6-규칙-기록-판단-및-상주-프로세스-수명)에, 문서 계층 정의와 공통 성격·정체성 기준은 [AGENTS.md](../../AGENTS.md)·[SOUL.md](../../SOUL.md)·[IDENTITY.md](../../IDENTITY.md)에 있다.

```mermaid
flowchart TB
    G["지침 (AGENTS.md)<br/>최상위 라우팅 · 전역 불변 원칙"]
    subgraph RULES["규칙 (rules/) — 무엇이 되고 / 안 되는지"]
        R1["R1 보고 · 표기 · 선택지"]
        R2["R2 검증 · 보안 · 실장비"]
        R3["R3 커밋 · 저장소"]
    end
    subgraph SKILLS["스킬 (skills/) — 어떻게 하는지"]
        S1["S1 git-sync"]
        S2["S2 verification"]
        S3["S3 team-delegation"]
    end
    G -->|라우팅| RULES
    G -->|라우팅| SKILLS
    R1 -.->|제약| S1
    R1 -.->|제약| S2
    R2 -.->|제약| S1
    R2 -.->|제약| S2
    R2 -.->|제약| S3
    R3 -.->|제약| S1
    R3 -.->|제약| S3
```

## 규칙 목록

규칙 파일과 주제 목록은 [rules/README.md](rules/README.md)가 단일 정본이다.

## 스킬 목록

스킬별 쓰는 때·출처·라이선스 표는 [skills/README.md](../../.agents/skills/README.md)가 단일 정본이다. 이 문서는 `python3 tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 `docs/agent/skills-lock.json`, 루트 `skills-lock.json`에서 생성한다(조회: `python3 tools/list-skills/list_skills.py --origin <origin>`).

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

`mattpocock/skills`에서 가져온 8개 스킬은 desktop 셀업([`setup-mattpocock-skills.ps1`](../../devices/desktop/scripts/setup-mattpocock-skills.ps1))이 원본 플러그인 27종을 전역에도 설치하므로 전역 `~/.agents/skills/`와 저장소 `.agents/skills/`에 같은 이름이 함께 있을 수 있다. silent_sdk 안에서는 저장소 사본을 정본으로 본다.

## 새 스킬을 추가할 때

새 스킬 규칙(원본 위치, frontmatter, 묶음 스킬 구조, `skills-lock`·`upstream/` 배치, `description` 범위, 목록 생성)은 [device-and-setup.md §3](rules/device-and-setup.md#3-silent_sdk-구조-및-에이전트-파일)에, 만드는 절차는 [skill-creator](../../.agents/skills/skill-creator/SKILL.md)에 있다.
