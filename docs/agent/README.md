# AI 에이전트 문서 (`docs/agent/`)

특정 에이전트에 묶지 않는 AI 에이전트 공통 자산(규칙 상세·명령·서브에이전트·출력 스타일)의 원본과 에이전트 문서 구조 안내를 두는 폴더다. 핵심 원칙(`What`)은 루트 [AGENTS.md](../../AGENTS.md)에 있고, 공통 성격(`Who`)은 루트 [SOUL.md](../../SOUL.md)에, 공통 정체성 사실값(`Who`)은 루트 [IDENTITY.md](../../IDENTITY.md)에 있으며, 상세 규칙(`How`)은 `docs/agent/rules/`에, 실행 절차는 `.agents/skills/`에, 설계 근거(`Why`)는 `docs/architecture/`에, 실무 가이드·템플릿은 `docs/guides/`에 둔다. 사람·지시자만 읽는 문서도 `docs/`에 둔다. 지침·스킬·서브에이전트·MCP 등록 구조는 AI 에이전트 워크스페이스 문서 구조(`docs/architecture/agent-workspace-structure.md`)를 본다.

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
│  ├─ commands/       # 슬래시 커맨드 정의 — Claude Code 전용
│  ├─ agents/         # 서브에이전트 정의 — Claude Code 전용
│  ├─ output-styles/  # 출력 스타일 정의 (silent-report.md) — Claude Code 전용
│  └─ skills-lock.json # adapted/external 스킬 기록
├─ architecture/      # 설계 근거·시스템 구조·프로토콜 규격 (Why) — 공통
└─ guides/            # 실무 가이드·템플릿 + 사람용 학습 가이드 — 공통
```

`skills/`·`AGENTS.md`·`docs/agent/rules/`·`docs/architecture/`·`docs/guides/`는 모든 에이전트가 함께 쓰는 공통 자산이고, `docs/agent/commands/`·`docs/agent/agents/`·`docs/agent/output-styles/`는 Claude Code 전용 형식의 원본이다(다른 에이전트는 읽지 않는다).

| 경로 | 구분 | Git 추적 | 직접 읽는 에이전트 | 비고 |
| --- | --- | --- | --- | --- |
| `.agents/skills/` | 공통 | 추적 | Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI·Junie | Claude Code는 `.claude/skills` 정션, OpenClaw 등은 setup 복사 |
| `docs/agent/rules/` | 공통 | 추적 | Claude Code (`.claude/rules` 정션) | 타 에이전트는 루트 `AGENTS.md` 포인터로 진입 |
| `docs/architecture/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 설계 근거·구조·프로토콜 규격 (`llms.txt` 색인) |
| `docs/guides/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 실무 가이드·템플릿과 사람용 학습 가이드 (`llms.txt` 색인) |
| `docs/agent/commands/` | Claude Code 전용 | 추적 | Claude Code (`.claude/commands` 정션) | 슬래시 커맨드 원본 (전체 목록 [commands/README.md](commands/README.md), [`/audit-docs`](commands/audit-docs.md), [`/init-dir`](commands/init-dir.md)) |
| `docs/agent/agents/` | Claude Code 전용 | 추적 | Claude Code (`.claude/agents` 정션) | 서브에이전트 정의 원본 ([`docs-reviewer`](agents/docs-reviewer.md)) |
| `docs/agent/output-styles/` | Claude Code 전용 | 추적 | Claude Code (`.claude/output-styles` 정션) | 출력 스타일 정의 ([`silent-report`](output-styles/silent-report.md)) |

- `.claude/` 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 AI 에이전트 워크스페이스 문서 구조(`docs/architecture/agent-workspace-structure.md`)를 본다.
- 스킬을 쓰는 스크립트는 `.agents/skills/`가 없어도 실패하지 않게 만든다.

## 지침·규칙·스킬 상하관계

- **충돌 시 우선순위 (강제력 3단계)**: `지침(AGENTS.md) > 규칙(rules/) > 스킬(skills/)`. 스킬 안의 편의 절차가 규칙·지침과 충돌하면 항상 상위(규칙·지침)가 우선한다.
- **공통 성격(SOUL.md)**: 루트 [SOUL.md](../../SOUL.md)의 `공통 페르소나` 절은 모든 에이전트에 공통으로 적용한다. 에이전트별 페르소나 문서(장비별 `SOUL.md`·`IDENTITY.md` 등)와 어긋나면 루트 `SOUL.md`를 우선한다.
- **공통 정체성(IDENTITY.md)**: 루트 [IDENTITY.md](../../IDENTITY.md)는 이름·`Character`·`Vibe`·서명 `Emoji` 같은 정체성 사실값을 담는다. 이름은 문서에 하드코딩하지 않고 읽는 에이전트가 프로세스명 등 자신이 아는 이름으로 적용한다.
- **폴더·참조 구조 (병렬 N:M)**: `지침(AGENTS.md)` 아래 `(규칙 | 스킬)`이 병렬로 놓인다.
  - 지침 라우팅 표가 상황에 맞는 규칙과 작업용 스킬을 각각 가리킨다.
  - 스킬은 특정 규칙 하나에만 종속되지 않고 여러 규칙의 제약을 동시에 받는다.
- **"가능한데 미확인으로 끝난" 문제 진단 기준**:
  - 방법은 아는데 생략함 → **규칙** 보강 (완료·검증 조건)
  - 도구·우회 경로를 몰라 못 함 → **스킬** 보강 (검증 명령·절차)
  - 어느 규칙·스킬을 읽을지 못 찾음 → **지침** 보강 (`AGENTS.md` 라우팅)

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

스킬별 쓰는 때·출처·라이선스 표는 [skills/README.md](../../.agents/skills/README.md)가 단일 정본이다. `python3 tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 `docs/agent/skills-lock.json`에서 자동 생성하므로 직접 고치지 않는다(조회: `python3 tools/list-skills/list_skills.py --origin <origin>`).

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

`mattpocock/skills`에서 가져온 8개 스킬은 desktop 셀업([`setup-mattpocock-skills.ps1`](../../devices/desktop/scripts/setup-mattpocock-skills.ps1))이 원본 플러그인 27종을 전역에도 설치하므로 전역 `~/.agents/skills/`와 저장소 `.agents/skills/`에 같은 이름이 함께 있을 수 있다. silent_sdk 안에서는 저장소 사본을 정본으로 본다.

## 새 스킬을 추가할 때

- 같은 도메인의 절차가 여러 개면 도메인 묶음 스킬 하나에 `SKILL.md`(색인)와 `steps/`·`references/`로 나눠 두고, 묶음 `SKILL.md`의 표에서 각 파일로 링크한다. 단계·참고 파일은 `SKILL.md`가 아니므로 frontmatter `name` 일치 검사 대상이 아니다.
- 원본은 `.agents/skills/<이름>/SKILL.md`에 둔다. frontmatter에 `name`(폴더 이름과 같게, 영문 소문자·숫자·하이픈), `description`, `metadata`(`author`·`origin`: `custom` / `adapted` / `external`, 외부·참고 시 `source` URL)를 넣고, 본문은 한글로 쓴다.
- 외부에서 가져온 스킬(`adapted`·`external`)은 `docs/agent/skills-lock.json`에 이름·출처 커밋·라이선스·도입일·로컬 해시를 등록한다(출처 URL은 frontmatter `source`가 정본).
- skills CLI로 프로젝트 범위에 설치한 외부 스킬은 원본 그대로 두고 루트 `skills-lock.json`에만 기록한다(frontmatter `metadata`를 고치지 않는다). `list-skills`는 이 기록을 `external`(락 등록)로 분류한다.
- 외부 원본을 고치지 않고 그대로 두는 스킬은 `.agents/skills/<이름>/upstream/`에 원문을, 같은 폴더의 `SKILL.md`에는 한글 진입점과 `metadata.source`를, `UPSTREAM.md`에는 출처 커밋·라이선스·검토 결과를 둔다. `SKILL_DIR`은 `upstream/`이다.
- `description`은 쓰는 작업을 좁고 구체적으로 적는다. 넓으면 상관없는 작업에서도 본문을 불러와 토큰이 낭비된다.
- 스킬에는 규칙을 다시 적지 말고 절차만 담는다. 스킬과 규칙·지침이 충돌하면 위 `지침·규칙·스킬 상하관계`의 우선순위를 따르고, 충돌을 보고한 뒤 스킬을 고친다.
- 내용은 실제 작업에서 얻은 것만 담는다. 모델이 이미 아는 일반 지식이나 해보지 않은 추측은 넣지 않는다.
- 만드는 절차는 [skill-creator](../../.agents/skills/skill-creator/SKILL.md)를 따른다.
