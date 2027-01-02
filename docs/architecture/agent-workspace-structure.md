# AI 에이전트 워크스페이스 문서 구조

공통 규칙 원본은 루트 진입 문서(`AGENTS.md`·`SOUL.md`·`IDENTITY.md`·`USER.md`·`TOOLS.md`·`SECURITY.md`)와 `.silent/rules/`, 공통 절차 원본은
`.agents/skills/`에 둔다. 에이전트 스킬은 업계 표준 위치인 `.agents/skills/`에
그대로 두고, 표준 위치가 아닌 에이전트 설정(`rules`·`agents`·
`output-styles`·`skills-lock.json`)은 `.silent/`, 설계·가이드 문서와 사람이 읽는
에이전트 운영 안내는 `docs/agent/`·`docs/architecture/`·`docs/guides/`에 둔다.
Claude Code의 `.claude/` 구조는 그대로 다른 에이전트의
공통 구조가 되지 않으므로, 에이전트 전용 파일은 연결 파일이나 설치 모듈의 등록
결과로만 둔다.

## 3계층 구조 (사용자 전역 → 프로젝트 루트 → 서브디렉토리)

```mermaid
flowchart TD
    L1["1. 사용자 전역 (PC 전체 · ~/)<br/>~/.claude · ~/.config/opencode · ~/.codex · ~/.gemini · ~/.junie ...<br/>전역 AGENTS.md / CLAUDE.md + 전역 rules · skills · agents"]
    L2["2. 프로젝트 루트 (저장소 공통 · silent_sdk/)<br/>AGENTS.md (핵심 원칙 What) · SOUL.md · IDENTITY.md · USER.md · TOOLS.md · SECURITY.md (루트 진입 문서)<br/>.agents/skills/ (표준 위치) + .silent/{rules, agents, output-styles} (저장소 전용 설정 원본)<br/>docs/{agent, architecture, guides}/ (사람 안내·설계·가이드)<br/>.claude/{skills, rules, agents, output-styles} → .agents/skills·.silent/* (정션, git 제외)"]
    L3["3. 서브디렉토리 (특정 모듈 전용 · &lt;subdir&gt;/)<br/>&lt;subdir&gt;/AGENTS.md 또는 README.md (모듈 특화 규칙)<br/>&lt;subdir&gt;/.agents/skills/ (해당 모듈 전용 절차)"]

    L1 -->|"lib-agent-rules.ps1<br/>정션/포인터 연결"| L2
    L2 -->|"필요 시 덮어쓰기·구체화"| L3
```

```text
[1. 사용자 전역 ~]
├─ ~/.claude/              ← CLAUDE.md (@import) + {skills, rules, agents} ──┐
├─ ~/.config/opencode/     ← AGENTS.md (참조) + {skills, rules, agents} ────────┤
├─ ~/.codex/               ← AGENTS.md (참조) + {skills, rules, agents} ────────┤
├─ ~/.gemini/              ← GEMINI.md / AGENTS.md + {skills, rules, agents} ───┤ 정션 (Junction)
├─ ~/.junie/               ← AGENTS.md (참조) + {skills, rules, agents} ────────┤ 원본 1곳만 수정
└─ ~/.cline, ~/.kiro, ~/.grok, %APPDATA%\devin ──────────────────────────────────────────┘
                                                                                         │
[2. 프로젝트 루트 silent_sdk/]  ◄─────────────────────────────────────────────────────────┘
├─ AGENTS.md                  ← 핵심 원칙·금지·승인 경계·핵심 라우팅 (What, 모든 에이전트 공통 진입점)
├─ SOUL.md                    ← 공통 성격·태도·말투 (Who, 모든 에이전트 공통)
├─ IDENTITY.md                ← 공통 정체성 사실값 (Who, 이름·Character·Vibe·서명 Emoji)
├─ USER.md                    ← 공개 가능한 사용자 협업 선호 (Who)
├─ TOOLS.md                   ← 도구·장비별 호출 규칙·특이사항 (How)
├─ SECURITY.md                ← 보안 정책·취약점 비공개 제보·권한 경계 요약 (How)
├─ CLAUDE.md / GEMINI.md      ← @./AGENTS.md 불러오기만 함
├─ .agents/                   ← 에이전트 표준 위치 (Git 추적)
│  ├─ README.md               ← .agents/ 구조·스킬 목록 진입점
│  ├─ skills/                 ← 작업별 실행 절차 (SKILL.md, 업계 표준 위치)
│  └─ AGENTS.md               ← 루트 AGENTS.md 로더 (@../AGENTS.md)
├─ .silent/                   ← 저장소 전용 에이전트 설정 원본 (Git 추적, 업계 표준 아님)
│  ├─ rules/                  ← 주제별 상세 규칙 (How) · 법령 참고 포함
│  ├─ agents/                 ← 서브에이전트 정의
│  ├─ output-styles/          ← 출력 스타일
│  ├─ memory/                 ← 저장소 공용 메모리 (정제 공용 파일만 추적, 로컬 누적은 git 제외)
│  └─ skills-lock.json        ← adapted/external 스킬 장부
├─ docs/                      ← 사람·지시자 문서 + 에이전트 운영 안내 (Git 추적)
│  ├─ agent/                  ← 사람이 읽는 3분할 안내
│  ├─ architecture/           ← 설계 근거·시스템 구조·프로토콜 규격 (Why)
│  └─ guides/                 ← 실무 가이드·템플릿 + 사람용 학습 가이드
└─ .claude/                   ← .gitignore (PC 로컬 정션만 존재)
   └─ {skills, rules, agents, output-styles}
        ──► ../.agents/skills · ../.silent/{rules, agents, output-styles}

[3. 서브디렉토리 <subdir>/]  (예: tools/silent-hub/agent-bridge/slack/, devices/desktop/)
├─ AGENTS.md / README.md      ← 해당 폴더·도구에만 해당하는 규칙/실행법
└─ .agents/skills/            ← 해당 모듈 전용 스킬 (필요 시)
```

- 규칙은 폴더마다 `AGENTS.md`에 쓴다. 하위 폴더 파일을 읽는 시점은 에이전트마다 다르므로, 하위 폴더 규칙만으로 공통 규칙을 대신하지 않는다.
- `CLAUDE.md`와 `GEMINI.md`에는 규칙 본문을 복사하지 않는다. 불러오기만 두어 원본이 하나로 유지되게 한다.
- `.claude/`는 이 저장소에서 git에 올리지 않으며, `devices/desktop/scripts/lib-agent-rules.ps1`이 `.claude/skills` → `.agents/skills`, `.claude/{rules,agents,output-styles}` → `.silent/{rules,agents,output-styles}` 정션(junction)을 자동 생성하고, 옛 `.claude/commands` 정션이 끊어졌으면 제거한다. 슬래시 명령은 모두 `.agents/skills/` 스킬로 통합했다. Claude Code 전용 설정을 공유해야 할 일이 생기면 올릴 파일과 이유를 먼저 확인한다.
- 저장소 밖에서 일하는 에이전트(예: OpenClaw)에는 장비 setup이 그 에이전트의 스킬 폴더로 복사한다.
- 폴더별 추적 여부, 전체 규칙 카탈로그, 새 스킬 추가 체크리스트는 [docs/agent/README.md](../agent/README.md)와 [.agents/README.md](../../.agents/README.md)를 본다.

## Claude Code 구조

Claude Code 워크스페이스 문서는 읽는 시점과 강제 여부로 나뉜다.

### 지침 문서

- `CLAUDE.md` 또는 `.claude/CLAUDE.md`: 매 세션 읽는 프로젝트 지침이다.
  상위 폴더 파일부터 작업 폴더 파일까지 합쳐 읽고, 하위 폴더 파일은 그
  폴더의 파일을 다룰 때 추가로 읽는다.
- `AGENTS.md`: v2.1.277부터 직접 읽는다. 다만 기본 설정에서는 작업
  폴더나 상위 폴더에 `CLAUDE.md`, `.claude/CLAUDE.md`,
  `CLAUDE.local.md` 중 하나가 있으면
  `AGENTS.md`를 읽지 않는다. 둘 다 읽게 하려면 `/config`의 Project
  instructions를 `claude-md-and-agents-md`로 바꿔야 한다.
- `CLAUDE.local.md`: 이 프로젝트에서만 쓰는 개인 지침이다. git에 올리지 않는다.
- `.claude/rules/*.md`: 주제별로 나눈 지침이다. `paths:` 조건이 없으면
  세션 시작 때 읽고, `paths: ["**/*.ps1"]`처럼 적으면 맞는 파일을
  읽거나 수정할 때만 읽는다.
- `@파일경로`: 다른 문서를 지침에 불러온다. 파일을 나눠도 함께 읽히므로
  토큰이 줄지는 않는다.

일반 `README.md`와 `docs/*.md`는 이름만으로 자동 로딩되지 않는다.
불러오기로 연결하거나 에이전트가 작업 중 직접 열어야 읽는다.

### 필요할 때 읽는 절차와 역할

- `.agents/skills/<이름>/SKILL.md`: 반복 작업 절차의 공통 원본이다.
  `/이름`으로 부르거나 작업 내용이 맞을 때 읽는다. 보조 스크립트와
  참고 파일을 같은 폴더에 둘 수 있다. Claude Code는 `.agents/`를
  읽지 않으므로 `.claude/skills` 링크를 통해 같은 원본을 읽는다.

아래는 Claude Code 전용이라 공통 에이전트 표준 위치가 없어 원본을 `.silent/`에 둔다(Claude Code는 `.claude/` 정션으로 읽는다).

- `.agents/skills/` 스킬이 슬래시 명령(`/<스킬-이름>`)으로 동작한다. 옛 `commands/*.md` 방식은 쓰지 않으며, 옛 `.claude/commands` 정션은 `lib-agent-rules.ps1`이 정리한다.
- `.claude/agents/*.md`: 서브에이전트 정의다. 역할 설명, 쓸 수 있는 도구,
  모델을 정하고 별도 컨텍스트에서 실행된다.
- `.claude/output-styles/*.md`: 답변 방식과 작업 태도를 바꾸는 문서다.
- `.claude/workflows/*.js`: 여러 서브에이전트를 조율하는 실행 스크립트다.
- `.claude/agent-memory/<이름>/MEMORY.md`: 서브에이전트 전용 메모리다.

워크플로와 서브에이전트 메모리는 Claude Code 자체 기능이라 공통 에이전트 폴더(`.agents/skills/`, `.silent/`)에 같은 이름의 예약 폴더를 두지 않는다(쓰지 않으면 만들지 않는다).

### 강제 설정

- `.claude/settings.json`: 공유하는 권한, 훅, 환경변수, 모델 기본값이다.
- `.claude/settings.local.json`: 개인만 쓰는 프로젝트 설정이다.
- `.mcp.json`: 공유하는 MCP 서버 연결 정보다.
- `.worktreeinclude`: 새 worktree에 복사할 gitignore 파일 목록이다.

`CLAUDE.md`, `AGENTS.md`, `.claude/rules/`는 모델이 따를 지침이라
어길 수 있다. 권한과 훅은 Claude Code 프로그램이 직접 적용하므로
반드시 막아야 하는 동작은 설정으로 강제한다.

### 워크스페이스 밖 문서

- `~/.claude/CLAUDE.md`와 `~/.claude/rules/*.md`: 모든 프로젝트에 적용되는
  개인 지침이다.
- `~/.claude/projects/<프로젝트>/memory/MEMORY.md`: Claude가 스스로 적는
  자동 메모리다. 저장소에 커밋되는 문서가 아니며, 시작할 때 앞부분
  최대 200줄 또는 25KB만 읽는다.

## 다른 에이전트와 공통으로 쓸 수 있는 범위

확인한 주요 에이전트(Codex, OpenCode, Kilo, Gemini CLI, Antigravity,
Kiro, Junie) 기준이다. 새 에이전트를 추가할 때는 그 에이전트의 공식
문서로 다시 확인한다.

### 그대로 공통으로 쓸 수 있는 것

- `AGENTS.md`: 위 에이전트들이 프로젝트 지침으로 읽는다. Gemini CLI는
  기본 파일이 `GEMINI.md`라서 `context.fileName` 설정으로 `AGENTS.md`를
  추가하거나, `GEMINI.md`에서 불러와야 한다.
- `.agents/skills/<이름>/SKILL.md`: 위 에이전트들이 공통 스킬 위치로
  지원한다. Kiro는 CLI 3.7.1 이상에서, Junie는 신뢰한 프로젝트에서
  읽는다. Claude Code만
  `.claude/skills` junction 링크가 따로 필요하다.
- 스킬 frontmatter는 공통 항목인 `name`과 `description`을 중심으로 쓴다.
  에이전트 전용 항목을 넣을 때는 다른 에이전트에서 무시되는지, 오류가
  나는지 확인한다.

### 변환이나 별도 등록이 필요한 것

- 조건부 규칙: Claude Code의 `.claude/rules/`와 `paths:` 조건은 공통
  규격이 아니다. 파일 조건으로 읽는 방식은 Kiro의 `.kiro/steering/`
  `fileMatch`와 Antigravity 규칙의 `trigger: glob`처럼
  에이전트마다 다르다. Junie의 `.junie/rules/*.md`와 Kilo의
  `kilo.jsonc` `instructions`는 규칙 파일을 두는 위치만 다를 뿐 파일
  조건으로 읽지 않는다. 확장자별 규칙이 필요하면 먼저 하위 폴더
  `AGENTS.md`로 되는지 보고, 안 되면 에이전트별 변환 방법을 함께 정한다.
- 서브에이전트와 명령: 본문은 재사용할 수 있지만 폴더와 frontmatter
  항목이 다르다. Codex 서브에이전트처럼 파일 형식 자체가 다른 경우도 있다.
- MCP, 권한, 훅, 출력 스타일, 워크플로, 자동 메모리: 개념이 비슷해도
  등록 파일과 형식이 에이전트마다 다르다. 설정 파일을 복사해 공유하지
  말고 설치 모듈이 에이전트마다 등록한다.

`.claude/rules/` 같은 에이전트 전용 파일을 다른 에이전트에게 직접
읽으라고 지시하는 방식은 공통 방법으로 쓰지 않는다. 자동 로딩 시점,
조건부 로딩, 권한과 훅의 강제 동작이 같아지지 않기 때문이다. 에이전트
전용 설정은 설치 모듈이 에이전트마다 등록한다.

## silent_sdk 적용 기준

- Claude Code v2.1.277 이상은 `AGENTS.md`를 직접 읽을 수 있지만,
  `CLAUDE.md` 불러오기 파일은 유지한다. `AGENTS.md`를 직접 읽지 않는
  구버전에서도 읽히고, `GEMINI.md`와 같은 형식을 유지할 수 있다.
  없애려면 전 장비의 Claude Code 버전과 Project instructions 설정을
  먼저 확인한다.

## 문서 배치 기준

- `AGENTS.md`: 매 세션 지켜야 하는 규칙만 짧게 쓴다. 배경 설명을 넣으면
  모든 에이전트가 매번 읽어 토큰을 쓴다.
- `SOUL.md`·`IDENTITY.md`·`USER.md`·`TOOLS.md`·`SECURITY.md`: 루트 진입 문서로
  공통 성격·정체성 사실값·사용자 협업 선호·도구 호출 규칙·보안 정책 요약만
  두고, 상세 기준은 `.silent/rules/`·`docs/`에 둔다.
- `docs/README.md`·`docs/admin-checklist.md`·`docs/index.html`·`docs/robots.txt`:
  사람·지시자만 읽는 문서 지도·체크리스트·의존성 관제판.
- 에이전트 자산: 업계 표준 위치인 스킬만 `.agents/skills/`에 두고, 나머지
  설정(`rules`·`agents`·`output-styles`·`skills-lock.json`)은
  `.silent/`, 설계 근거는 `docs/architecture/`, 실무 가이드는 `docs/guides/`에
  둔다(안내: [.agents/README.md](../../.agents/README.md), [.silent/README.md](../../.silent/README.md), [docs/agent/README.md](../agent/README.md)).
- 이 문서(`docs/architecture/agent-workspace-structure.md`): 구조의 배경,
  로딩 방식,
  에이전트별 차이를 설명한다. 필요할 때만 읽는다.
- `README.md`: 구조 설명은 요약과 이 문서 링크만 두고, 설치 명령과
  장비 안내는 README 본문에 둔다.
- 스킬: 반복 작업 절차만 담고, 규칙 본문을 다시 적지 않는다.

## 참고

- [Claude Code .claude 디렉터리 안내](https://code.claude.com/docs/en/claude-directory)
- [Claude Code 메모리 안내](https://code.claude.com/docs/en/memory?os=0)
- [Codex 맞춤 설정 안내](https://learn.chatgpt.com/docs/customization/overview)
- [OpenCode 지침 안내](https://opencode.ai/docs/instructions)
- [OpenCode 스킬 안내](https://opencode.ai/docs/skills/)
- [Gemini CLI GEMINI.md 안내](https://geminicli.com/docs/cli/gemini-md/)
- [Gemini CLI 스킬 안내](https://geminicli.com/docs/cli/skills/)
- [Kilo Code AGENTS.md 안내](https://kilo.ai/docs/customize/agents-md)
- [Kilo Code 스킬 안내](https://kilo.ai/docs/customize/skills)
- [Kilo Code 커스텀 룰 안내](https://kilo.ai/docs/customize/custom-rules)
- [Kiro Steering 안내](https://kiro.dev/docs/steering/)
- [Kiro 스킬 안내](https://kiro.dev/docs/skills/)
- [Junie 지침과 메모리 안내](https://junie.jetbrains.com/docs/guidelines-and-memory.html)
- [Junie 스킬 안내](https://junie.jetbrains.com/docs/agent-skills.html)
- [Antigravity 규칙 안내](https://antigravity.google/docs/rules/)
- [Antigravity 스킬 안내](https://antigravity.google/docs/skills/)

## 관련 문서

- `agent-conversation-storage.md`
