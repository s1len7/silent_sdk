# .agents

특정 에이전트에 묶지 않는 AI 에이전트 공통 자산(규칙 상세·스킬·설계 문서)과 Claude Code 전용 자산의 원본을 두는 폴더다. 핵심 원칙(`What`)은 루트 [AGENTS.md](../AGENTS.md)에 있고, 공통 성격(`Who`)은 루트 [SOUL.md](../SOUL.md)에, 공통 정체성 사실값(`Who`)은 루트 [IDENTITY.md](../IDENTITY.md)에 있으며, 상세 규칙(`How`)은 `.agents/rules/`에, 실행 절차는 `.agents/skills/`에, 설계 근거(`Why`)는 `.agents/architecture/`에, 실무 가이드·템플릿은 `.agents/guides/`에 둔다. 사람·지시자만 읽는 문서는 `docs/`에 둔다. 지침·스킬·서브에이전트·MCP 등록 구조는 AI 에이전트 워크스페이스 문서 구조(`.agents/architecture/agent-workspace-structure.md`)를 본다.

## 구조

- .agents 구조는 에이전트 de-jure 표준과 de-facto 표준을 참고하여 정의한다.
  - [agents.md](https://agents.md/#examples)
  - [Agentskills.io](https://agentskills.io/specification)
  - [claude.com](https://code.claude.com/docs/en/claude-directory)

```text
.agents/
├─ architecture/  # 설계 근거·시스템 구조·프로토콜 규격 (Why) — 공통
├─ guides/        # 실무 가이드·템플릿 (작성 가이드·치트시트·디자인 패턴) — 공통
├─ rules/         # 주제별 상세 규칙 (How) — 공통
├─ skills/        # 특정 작업용 실행 절차 (<이름>/SKILL.md) — 공통
│  ├── SKILL.md          # Required: metadata + instructions
│  ├── scripts/          # Optional: executable code
│  ├── references/       # Optional: documentation
│  ├── assets/           # Optional: templates, resources
│  └─ ...               # Any additional files or directories
├─ AGENTS.md      # 루트 AGENTS.md를 불러옴 — 공통
├─ commands/      # 슬래시 커맨드 정의 — Claude Code 전용
├─ agents/        # 서브에이전트 정의 — Claude Code 전용
└─ output-styles/ # 출력 스타일 정의 (silent-report.md) — Claude Code 전용
```

`architecture/`·`guides/`·`rules/`·`skills/`·`AGENTS.md`는 모든 에이전트가 함께 쓰는 공통 자산이고, `commands/`·`agents/`·`output-styles/`는 Claude Code 전용 형식의 원본이다(다른 에이전트는 읽지 않는다).

| 폴더 | 구분 | Git 추적 | 직접 읽는 에이전트 | 비고 |
| --- | --- | --- | --- | --- |
| `architecture/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 설계 근거·구조·프로토콜 규격 (`llms.txt` 색인) |
| `guides/` | 공통 | 추적 | 필요할 때 에이전트가 직접 연다 | 실무 가이드·템플릿 (`llms.txt` 색인) |
| `rules/` | 공통 | 추적 | Claude Code (`.claude/rules` 정션) | 타 에이전트는 루트 `AGENTS.md` 포인터로 진입 |
| `skills/` | 공통 | 추적 | Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI·Junie | Claude Code는 `.claude/skills` 정션, OpenClaw 등은 setup 복사 |
| `commands/` | Claude Code 전용 | 추적 | Claude Code (`.claude/commands` 정션) | 슬래시 커맨드 원본 (전체 목록 [commands/README.md](commands/README.md), [`/audit-docs`](commands/audit-docs.md), [`/init-dir`](commands/init-dir.md)) |
| `agents/` | Claude Code 전용 | 추적 | Claude Code (`.claude/agents` 정션) | 서브에이전트 정의 원본 ([`docs-reviewer`](agents/docs-reviewer.md)) |
| `output-styles/` | Claude Code 전용 | 추적 | Claude Code (`.claude/output-styles`) | 출력 스타일 정의 ([`silent-report`](output-styles/silent-report.md)) |

- `.claude/` 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 AI 에이전트 워크스페이스 문서 구조(`.agents/architecture/agent-workspace-structure.md`)를 본다.
- 스킬을 쓰는 스크립트는 이 폴더가 없어도 실패하지 않게 만든다.

## 지침·규칙·스킬 상하관계

- **충돌 시 우선순위 (강제력 3단계)**: `지침(AGENTS.md) > 규칙(rules/) > 스킬(skills/)`. 스킬 안의 편의 절차가 규칙·지침과 충돌하면 항상 상위(규칙·지침)가 우선한다.
- **공통 성격(SOUL.md)**: 루트 [SOUL.md](../SOUL.md)의 `공통 페르소나` 절은 모든 에이전트에 공통으로 적용한다. 에이전트별 페르소나 문서(장비별 `SOUL.md`·`IDENTITY.md` 등)와 어긋나면 루트 `SOUL.md`를 우선한다.
- **공통 정체성(IDENTITY.md)**: 루트 [IDENTITY.md](../IDENTITY.md)는 이름·`Character`·`Vibe`·서명 `Emoji` 같은 정체성 사실값을 담는다. 이름은 문서에 하드코딩하지 않고 읽는 에이전트가 프로세스명 등 자신이 아는 이름으로 적용한다.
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

## 규칙 목록 (`.agents/rules/`)

| 파일 | 주제 |
| --- | --- |
| [reporting-and-writing.md](rules/reporting-and-writing.md) | 소통·보고 형식·선택지 제시·선택 카드 순서·안전 검사 차단 대응·글쓰기(Humanizer) |
| [team-member-guide.md](rules/team-member-guide.md) | 전 CLI 팀원 공용 업무지침 (내부 코드 경계·호출/스레드·브랜치 격리·UTF-8·보안) |
| [coding-and-logging.md](rules/coding-and-logging.md) | 코드 스타일·주석·UTF-8·`.bat` 래퍼·로그(`logfmt`)·문서화 |
| [verification-and-security.md](rules/verification-and-security.md) | 검증·진단·보안·비밀값·좀비 프로세스 방지 |
| [device-and-setup.md](rules/device-and-setup.md) | 장비 작업·AI 모델·저장소 구조·전체 셋업(PS/bash)·`README` 형식 |
| [git-and-repo.md](rules/git-and-repo.md) | 파생 프로젝트·설계 승인·커밋/푸시/CI·파일명·라이선스·OSS |
| [legal-reference.md](rules/legal-reference.md) | 국내 법령·판례·자치법규·행정규칙 공식 참고 자료 |
| [agents/](rules/agents/README.md) | 에이전트별 전용 지침 단일 정본 (`.agents/agents/`는 서브에이전트 정의용) |

## 스킬 목록

출처(`external`·`adapted`·`custom`)별 요약표는 [skills/README.md](skills/README.md)에 있고, `python3 tools/list-skills/list_skills.py --origin <origin>`로 조회한다. 아래 표는 스킬별 쓰는 때와 원본이다.

| 스킬 | 쓰는 때 | 원본 |
| --- | --- | --- |
| [skill-creator](skills/skill-creator/SKILL.md) | 새 스킬을 만들거나 기존 스킬을 크게 고칠 때 | [anthropics/skills](https://github.com/anthropics/skills) (`skills/skill-creator`, Apache-2.0) |
| [home-assistant](skills/home-assistant/SKILL.md) | NAS(ds218plus)의 Home Assistant를 점검·수정할 때 | 자체 작성 (참고: [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills)) |
| [skill-update](skills/skill-update/SKILL.md) | 설치된 외부 스킬·플러그인 업데이트 확인·적용 | 자체 작성 |
| [web-design-guidelines](skills/web-design-guidelines/SKILL.md) | UI 코드 웹 인터페이스 가이드라인 검토 | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) (MIT) |
| [vercel-react-best-practices](skills/vercel-react-best-practices/SKILL.md) | React·Next.js 성능 가이드라인 | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) (MIT) |
| [supabase-postgres-best-practices](skills/supabase-postgres-best-practices/SKILL.md) | Postgres 모범 사례 | [supabase/agent-skills](https://github.com/supabase/agent-skills) (MIT) |
| [messaging-ops](skills/messaging-ops/SKILL.md) | Discord·Slack 채널 백업·아카이브·새 채널 생성, Discord 봇 연결·장애 진단, 텔레그램 메시지 전송·정리 시 (`references/channel-ops.md`·`discord-bot-ops.md`·`telegram-ops.md`) | 자체 작성 |
| [ci-debug](skills/ci-debug/SKILL.md) | `static-checks` CI 실패 분석 및 `PSScriptAnalyzer`·BOM·ASCII·`baseline` 수정 시 | 자체 작성 |
| [config-hygiene](skills/config-hygiene/SKILL.md) | 새 설정·상태 파일(`config.json`, `state.json`) 추가 시 placeholder 분리 및 `.gitignore` 동시 등록 | 자체 작성 |
| [device-setup](skills/device-setup/SKILL.md) | 장비 셋업 모듈 추가·수정, 새 장비 등록, Windows `setup-<기능>.ps1` 작성 시 (`references/device-setup-modules.md`·`ps-setup-module.md`) | 자체 작성 |
| [doc-refactor](skills/doc-refactor/SKILL.md) | 문서 통합·폴더화·분리(4기준), 계층 정리, 상대 링크 전수 검증 시 | 자체 작성 |
| [dotenv-secret](skills/dotenv-secret/SKILL.md) | 스크립트가 `.env` 비밀값을 화면·로그·문서에 남기지 않고 읽어 쓸 때 | 자체 작성 |
| [fast-repo-workflow](skills/fast-repo-workflow/SKILL.md) | 저장소 작업·테스트·푸시가 느려질 때(새 클론·대용량 파일 반복 열람·전체 테스트·쪼갠 연속 푸시 회피) | 자체 작성 |
| [free-model-check](skills/free-model-check/SKILL.md) | 에이전트에 쓸 AI 모델을 고르거나 바꾸기 전에 무료 여부와 도구 호출을 실제 요청으로 시험할 때 | 자체 작성 |
| [git-commit-push](skills/git-commit-push/SKILL.md) | silent_sdk나 파생 저장소에서 커밋·푸시를 요청받았을 때 | 자체 작성 |
| [git-sync](skills/git-sync/SKILL.md) | `/git-sync` 단계 실행 시. 상태 확인·최신화·충돌 해결·푸시/CI·(Muse 전용) VM 사본 동기화·스킬 대조·결과 보고 (`steps/git-state.md` 외 6개) | 자체 작성 |
| [github-control](skills/github-control/SKILL.md) | GitHub 제어(이슈·PR·댓글·Actions·릴리스) 시 접근 우선순위: gh CLI, 없으면 GitHub MCP, 없으면 브라우저 | 자체 작성 |
| [init-dir](skills/init-dir/SKILL.md) | 하위 폴더 초기화(`README.md`, 조건부 `AGENTS.md`·`.gitkeep`·`.gitignore`) 및 검증 시 | 자체 작성 |
| [mermaid-diagram](skills/mermaid-diagram/SKILL.md) | Mermaid 작성, PNG·`mermaid.live` 동시 제공, 실물 검수 및 보안 마스킹 절차 | 자체 작성 |
| [nas-ops](skills/nas-ops/SKILL.md) | Synology DSM 일상 조작·진단·보안 점검, NAS docker 프로젝트 신설·이전 배포 (`references/synology-ops.md`·`nas-service-deploy.md`) | 각색 (`adapted`) ([akari-sora/synology-nas-cli](https://github.com/akari-sora/synology-nas-cli), MIT) |
| [network-addressing](skills/network-addressing/SKILL.md) | 장비 호스트명·AdGuard·DHCP 예약·내부망 우선 주소 정책 및 진단 시 | 자체 작성 |
| [ssh-ops](skills/ssh-ops/SKILL.md) | SSH 접속 끊김·진단·복구, config·프록시 경로·이름 변경 별칭 등록 시 (Muse VM 접속 기준) | 자체 작성 |
| [openclaw-ops](skills/openclaw-ops/SKILL.md) | 로컬 OpenClaw Gateway(desktop)를 점검·운영할 때 | 자체 작성 |
| [team-delegation](skills/team-delegation/SKILL.md) | 지시문을 다듬어 1왕복 위임 프롬프트로 넘기거나, 팀원 → 부팀장 → 팀장 순으로 보고를 취합·교차검증할 때 (`references/prompt-trim-and-delegate.md`·`org-reporting.md`) | 자체 작성 |
| [oss-review](skills/oss-review/SKILL.md) | 오픈소스를 새로 고르거나 추천·소개·비교·도입 제안할 때, 이미 쓰는 것을 설치·업데이트·제거하기 전 | 자체 작성 |
| [reason-network-ops](skills/reason-network-ops/SKILL.md) | Reason Network MCP/OAuth 점검, `tier`(`push`/`pull`) 확인, 회전형 토큰 보호 절차 | 자체 작성 |
| [remote-control](skills/remote-control/SKILL.md) | TailRemote 원격제어 점검·복구 및 화면·브라우저 자동화 도구 선택 시 | 자체 작성 |
| [test-method](skills/test-method/SKILL.md) | 시험·진단·원인 찾기를 할 때 | 자체 작성 |
| [todo](skills/todo/SKILL.md) | `TODO.md` 현황 조회·추천(`/todo`) 및 `origin/main` 완료 후보 대조(`/todo sync`) 시 | 자체 작성 |
| [control-chat-ui](skills/control-chat-ui/SKILL.md) | Pickle·Muse 등 데스크톱 채팅 앱의 프로필별 UI 자동화 MCP로 읽고 메시지를 보낼 때 | 자체 작성 |
| [windows-headless](skills/windows-headless/SKILL.md) | 장비 작업을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행할 때 | 자체 작성 |
| [verification](skills/verification/SKILL.md) | 보고 전 실제 사용 검증, 위임·외부 에이전트 감독, AI 도구·서비스 주장 검증, 클론·브리지 상세 검사 (`references/verify-before-reporting.md`·`verify-ai-tool-claims.md`·`detail-bridges-and-clones.md`) | 자체 작성 |
| [gmail-inbox-action](skills/gmail-inbox-action/SKILL.md) | Gmail 수신 메일을 읽고 판단해 보고하거나 넘길 때 | 자체 작성 |
| [answer-scope-first](skills/answer-scope-first/SKILL.md) | 답변 결론·범위·선택지 제시 형식을 맞출 때 | 자체 작성 |
| [tui-design](skills/tui-design/SKILL.md) | 터미널 UI(TUI) 설계·목업(.mock 프레임·HTML 갤러리)·구현(Ink·Textual·Bubble Tea·Ratatui·gum)·대비·테마·감사할 때 | [diegomarino/tui-design](https://github.com/diegomarino/tui-design) (`skills/tui-design`, MIT, 커밋 bc81639c) |
| [grilling](skills/grilling/SKILL.md) | 계획·결정·아이디어를 질문 라운드로 캐물어 합의에 이를 때 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/productivity/grilling`, MIT, 커밋 558baad3) |
| [writing-for-agents](skills/writing-for-agents/SKILL.md) | 에이전트가 읽는 문서(SKILL.md·AGENTS.md·포인터) 작성 원칙 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/productivity/writing-for-agents`, MIT, 커밋 558baad3) |
| [codebase-design](skills/codebase-design/SKILL.md) | deep module 설계 어휘(module·interface·seam·adapter) | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/codebase-design`, MIT, 커밋 558baad3) |
| [tdd](skills/tdd/SKILL.md) | 테스트 우선(red-green-refactor) 기능 구현·버그 수정 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/tdd`, MIT, 커밋 558baad3) |
| [code-review](skills/code-review/SKILL.md) | 기준점 이후 변경을 Standards·Spec 두 축으로 리뷰 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/code-review`, MIT, 커밋 558baad3) |
| [prototype](skills/prototype/SKILL.md) | 설계 질문에 답하는 버려질 프로토타입 제작 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/prototype`, MIT, 커밋 558baad3) |
| [wizard](skills/wizard/SKILL.md) | 사람만 하는 수동 절차를 대화형 bash 마법사로 제작 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/wizard`, MIT, 커밋 558baad3) |
| [pr](skills/pr/SKILL.md) | PR 본문(Summary·Evidence·Merge Danger) 작성 템플릿 | [mattpocock/skills](https://github.com/mattpocock/skills) (`skills/engineering/pr`, MIT, 커밋 558baad3) |

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

`mattpocock/skills`에서 가져온 8개 스킬은 desktop 셀업([`setup-mattpocock-skills.ps1`](../devices/desktop/scripts/setup-mattpocock-skills.ps1))이 원본 플러그인 27종을 전역에도 설치하므로 전역 `~/.agents/skills/`와 저장소 `.agents/skills/`에 같은 이름이 함께 있을 수 있다. silent_sdk 안에서는 저장소 사본을 정본으로 본다.

## 새 스킬을 추가할 때

- 같은 도메인의 절차가 여러 개면 도메인 묶음 스킬 하나에 `SKILL.md`(색인)와 `steps/`·`references/`로 나눠 두고, 묶음 `SKILL.md`의 표에서 각 파일로 링크한다. 단계·참고 파일은 `SKILL.md`가 아니므로 frontmatter `name` 일치 검사 대상이 아니다.
- 원본은 `.agents/skills/<이름>/SKILL.md`에 둔다. frontmatter에 `name`(폴더 이름과 같게, 영문 소문자·숫자·하이픈), `description`, `metadata`(`author`·`origin`: `custom` / `adapted` / `external`, 외부·참고 시 `source` URL)를 넣고, 본문은 한글로 쓴다.
- 외부에서 가져온 스킬(`adapted`·`external`)은 `.agents/skills-lock.json`에 이름·출처 커밋·라이선스·도입일·로컬 해시를 등록한다(출처 URL은 frontmatter `source`가 정본).
- skills CLI로 프로젝트 범위에 설치한 외부 스킬은 원본 그대로 두고 루트 `skills-lock.json`에만 기록한다(frontmatter `metadata`를 고치지 않는다). `list-skills`는 이 기록을 `external`(락 등록)로 분류한다.
- 외부 원본을 고치지 않고 그대로 두는 스킬은 `.agents/skills/<이름>/upstream/`에 원문을, 같은 폴더의 `SKILL.md`에는 한글 진입점과 `metadata.source`를, `UPSTREAM.md`에는 출처 커밋·라이선스·검토 결과를 둔다. `SKILL_DIR`은 `upstream/`이다.
- `description`은 쓰는 작업을 좁고 구체적으로 적는다. 넓으면 상관없는 작업에서도 본문을 불러와 토큰이 낭비된다.
- 스킬에는 규칙을 다시 적지 말고 절차만 담는다. 스킬과 규칙·지침이 충돌하면 위 `지침·규칙·스킬 상하관계`의 우선순위를 따르고, 충돌을 보고한 뒤 스킬을 고친다.
- 내용은 실제 작업에서 얻은 것만 담는다. 모델이 이미 아는 일반 지식이나 해보지 않은 추측은 넣지 않는다.
- 만드는 절차는 [skill-creator](skills/skill-creator/SKILL.md)를 따른다.
