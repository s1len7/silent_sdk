# AI 에이전트 문서 구조 (`docs/agent/`)

사람(`silent`님·지시자)이 에이전트 문서와 설정이 **어디에, 왜 나뉘어 있는지** 이해하기 위한 안내 문서다. 규칙 본문·도구 설정 파일은 이 폴더에 두지 않는다.

## 3분할 경계

에이전트 자산은 성격에 따라 세 곳에 나눠 둔다.

| 위치 | 분류 | 무엇을 두나 | 시작점 |
| --- | --- | --- | --- |
| `.agents/` | de-jure (업계 표준) | 다른 도구가 기본으로 탐색하는 `AGENTS.md` 로더와 `skills/<이름>/SKILL.md` | [.agents/README.md](../../.agents/README.md) |
| `.silent/` | de-facto (저장소 자체 규약 · 업계 표준 아님) | 비표준 에이전트 설정 원본: `rules/`(상세 규칙), `agents/`(Claude Code 서브에이전트), `output-styles/`(Claude Code 출력 스타일), `skills-lock.json`(adapted/external 스킬 장부), `memory/`(저장소 공용 메모리 — 정제 공용 파일만 추적, 로컬 누적은 git 제외) | [.silent/README.md](../../.silent/README.md) |
| `docs/agent/` | 사람이 읽는 설명 | 이 문서(3분할 개념·진입점 안내)만 둔다 | 이 문서 |

핵심 원칙(`What`)은 루트 [AGENTS.md](../../AGENTS.md), 공통 성격(`Who`)은 루트 [SOUL.md](../../SOUL.md), 공통 정체성 사실값은 루트 [IDENTITY.md](../../IDENTITY.md)에 있다. 설계 근거(`Why`)는 [docs/architecture/](../../docs/architecture/README.md), 실무 가이드·템플릿은 [docs/guides/](../../docs/guides/README.md), 사람·지시자만 읽는 문서는 `docs/` 직속에 둔다.

```text
.agents/              # de-jure: AGENTS.md 로더 + skills/ — 안내 .agents/README.md
.silent/              # de-facto: 저장소 전용 에이전트 설정 원본 — 안내 .silent/README.md
├─ rules/             # 주제별 상세 규칙 (How) + rules/agents/ (에이전트별 전용 지침)
├─ agents/            # 서브에이전트 정의 — Claude Code 전용
├─ output-styles/     # 출력 스타일 정의(silent-report.md) — Claude Code 전용
├─ memory/            # 저장소 공용 메모리 (정제 공용 파일만 추적, 로컬 누적은 git 제외)
└─ skills-lock.json   # adapted/external 스킬 장부 (루트 skills-lock.json과 별개)
docs/
├─ agent/             # 이 문서 — 사람이 읽는 3분할 안내
├─ architecture/      # 설계 근거·시스템 구조·프로토콜 규격 (Why) — 공통
└─ guides/            # 실무 가이드·템플릿 + 사람용 학습 가이드 — 공통
```

- **`.silent/`도 업계 표준이 아니다.** `rules`·`agents`·`output-styles`·`skills-lock.json`은 도구 제품 관례(de-facto)이거나 저장소 자체 규약이라 `.silent/`에 모았을 뿐이며, 다른 도구가 이 폴더를 기본으로 탐색하지는 않는다.
- **도구 공통 진입점은 루트 `AGENTS.md` 하나다.** 문서 라우팅 표가 `.silent/rules/...`를 가리키므로 6개 도구(Claude Code·Codex·Gemini CLI·Cursor·Windsurf·Copilot)가 모두 같은 규칙에 도달한다. Claude Code만 `.claude/{rules,agents,output-styles}` 정션으로 `.silent/`를 자동 로딩한다.
- **루트 `skills-lock.json`과 `.silent/skills-lock.json`은 다르다.** 루트 파일은 `skills` CLI 프로젝트 설치 잠금, `.silent/skills-lock.json`은 adapted/external 스킬 장부다.
- `.agents/skills/`의 스킬 구조·목록·추가 절차는 [`.agents/README.md`](../../.agents/README.md)를 본다.
- 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 [AI 에이전트 워크스페이스 문서 구조](../architecture/agent-workspace-structure.md)를 본다.

## 지침·규칙·스킬 상하관계

`지침(AGENTS.md)` 아래 `규칙(.silent/rules/)`과 `스킬(.agents/skills/)`이 병렬로 놓인다. 지침 라우팅 표가 상황에 맞는 규칙과 작업용 스킬을 각각 가리키며, 스킬은 특정 규칙 하나에만 종속되지 않고 여러 규칙의 제약을 동시에 받는다.

충돌 시 우선순위와 "가능한데 미확인으로 끝난" 문제의 진단 기준은 [verification-and-security.md §6](../../.silent/rules/verification-and-security.md#6-규칙-기록-판단-및-상주-프로세스-수명)에, 문서 계층 정의와 공통 성격·정체성 기준은 [AGENTS.md](../../AGENTS.md)·[SOUL.md](../../SOUL.md)·[IDENTITY.md](../../IDENTITY.md)에 있다.

```mermaid
flowchart TB
    G["지침 (AGENTS.md)<br/>최상위 라우팅 · 전역 불변 원칙"]
    subgraph RULES["규칙 (.silent/rules/) — 무엇이 되고 / 안 되는지"]
        R1["R1 보고 · 표기 · 선택지"]
        R2["R2 검증 · 보안 · 실장비"]
        R3["R3 커밋 · 저장소"]
    end
    subgraph SKILLS["스킬 (.agents/skills/) — 어떻게 하는지"]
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

규칙 파일과 주제 목록은 [.silent/rules/README.md](../../.silent/rules/README.md)가 단일 정본이다.

## 스킬 목록

스킬별 쓰는 때·출처·라이선스 표는 [`.agents/skills/README.md`](../../.agents/skills/README.md)가 단일 정본이고, `.agents/` 구조·새 스킬 추가 안내는 [`.agents/README.md`](../../.agents/README.md)에 있다.

## 관련 문서

- [`.silent/README.md`](../../.silent/README.md) — 규칙·서브에이전트(`.silent/agents/docs-reviewer.md`)·출력 스타일(`.silent/output-styles/silent-report.md`)·공용 메모리(`.silent/memory/`)·`skills-lock.json` 구성
- [`.agents/README.md`](../../.agents/README.md) — 표준 위치 진입점
- [agent-workspace-structure.md](../architecture/agent-workspace-structure.md) — 3계층 구조·도구별 로딩 설계
