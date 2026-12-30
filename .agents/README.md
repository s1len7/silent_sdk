# .agents

특정 에이전트에 묶지 않는 AI 에이전트 공통 자산(규칙 상세·스킬·커맨드·서브에이전트) 원본을 두는 폴더다. 핵심 원칙(`What`)은 루트 [AGENTS.md](../AGENTS.md)에 있고, 상세 규칙(`How`)은 `.agents/rules/`에, 실행 절차는 `.agents/skills/`에 둔다. 지침·스킬·서브에이전트·MCP 등록 구조는 [AI 에이전트 워크스페이스 문서 구조](../docs/architecture/agent-workspace-structure.md)를 본다.

## 구조

- .agents 구조는 에이전트 de-jure 표준과 de-facto 표준을 참고하여 정의한다.
  - [agents.md](https://agents.md/#examples)
  - [Agentskills.io](https://agentskills.io/specification)
  - [claude.com](https://code.claude.com/docs/en/claude-directory)

```text
.agents/
├─ rules/         # 주제별 상세 규칙 (How)
├─ skills/        # 특정 작업용 실행 절차 (<이름>/SKILL.md)
│  ├── SKILL.md          # Required: metadata + instructions
│  ├── scripts/          # Optional: executable code
│  ├── references/       # Optional: documentation
│  ├── assets/           # Optional: templates, resources
│  └── ...               # Any additional files or directories
├─ AGENTS.md
├─ commands/      # 슬래시 커맨드 정의
├─ agents/        # 서브에이전트 정의
├─ agent-memory/  # 서브에이전트 지속 메모리 (예약)
├─ output-styles/ # 출력 스타일 정의 (예약)
└─ workflows/     # 동적 워크플로 스크립트 (예약)
```

| 폴더 | Git 추적 | 직접 읽는 에이전트 | 비고 |
| --- | --- | --- | --- |
| `rules/` | 추적 | Claude Code (`.claude/rules` 정션) | 타 에이전트는 루트 `AGENTS.md` 포인터로 진입 |
| `skills/` | 추적 | Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI·Junie | Claude Code는 `.claude/skills` 정션, OpenClaw 등은 setup 복사 |
| `commands/` | 추적 | Claude Code (`.claude/commands` 정션) | 슬래시 커맨드 원본 ([`/audit-docs`](commands/audit-docs.md), [`/init-dir`](commands/init-dir.md)) |
| `agents/` | 추적 | Claude Code (`.claude/agents` 정션) | 서브에이전트 정의 원본 ([`docs-reviewer`](agents/docs-reviewer.md)) |
| `agent-memory/` | 무시 (`.gitignore`) | Claude Code (`.claude/agent-memory` 정션) | 로컬 전용 (업로드 차단, `.gitkeep`만 유지) |
| `output-styles/` | 추적 | Claude Code (`.claude/output-styles`) | 출력 스타일 정의 ([`silent-report`](output-styles/silent-report.md)) |
| `workflows/` | 예약 | Claude Code (`.claude/workflows`) | 현재 미사용 |

- `.claude/` 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 [AI 에이전트 워크스페이스 문서 구조](../docs/architecture/agent-workspace-structure.md)를 본다.
- 스킬을 쓰는 스크립트는 이 폴더가 없어도 실패하지 않게 만든다.

## 규칙 목록 (`.agents/rules/`)

| 파일 | 주제 |
| --- | --- |
| [reporting-and-writing.md](rules/reporting-and-writing.md) | 소통·보고 형식·선택지 제시·안전 검사 차단 대응·글쓰기(Humanizer) |
| [team-member-guide.md](rules/team-member-guide.md) | 전 CLI 팀원 공용 업무지침 (내부 코드 경계·호출/스레드·브랜치 격리·UTF-8·보안) |
| [coding-and-logging.md](rules/coding-and-logging.md) | 코드 스타일·주석·UTF-8·`.bat` 래퍼·로그(`logfmt`)·문서화 |
| [verification-and-security.md](rules/verification-and-security.md) | 검증·진단·보안·비밀값·좀비 프로세스 방지 |
| [device-and-setup.md](rules/device-and-setup.md) | 장비 작업·AI 모델·저장소 구조·전체 셋업(PS/bash)·`README` 형식 |
| [git-and-repo.md](rules/git-and-repo.md) | 파생 프로젝트·설계 승인·커밋/푸시/CI·파일명·라이선스·OSS |
| [legal-reference.md](rules/legal-reference.md) | 국내 법령·판례·자치법규·행정규칙 공식 참고 자료 |

## 스킬 목록

| 스킬 | 쓰는 때 | 원본 |
| --- | --- | --- |
| [skill-creator](skills/skill-creator/SKILL.md) | 새 스킬을 만들거나 기존 스킬을 크게 고칠 때 | [anthropics/skills](https://github.com/anthropics/skills) (`skills/skill-creator`, Apache-2.0) |
| [home-assistant](skills/home-assistant/SKILL.md) | NAS(ds218plus)의 Home Assistant를 점검·수정할 때 | 자체 작성 (참고: [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills)) |
| [channel-ops](skills/channel-ops/SKILL.md) | Discord·Slack 채널 일일 백업·아카이브(삭제 금지)·새 채널 생성 자동화 시 | 자체 작성 |
| [ci-debug](skills/ci-debug/SKILL.md) | `static-checks` CI 실패 분석 및 `PSScriptAnalyzer`·BOM·ASCII·`baseline` 수정 시 | 자체 작성 |
| [config-hygiene](skills/config-hygiene/SKILL.md) | 새 설정·상태 파일(`config.json`, `state.json`) 추가 시 placeholder 분리 및 `.gitignore` 동시 등록 | 자체 작성 |
| [device-setup-modules](skills/device-setup-modules/SKILL.md) | 장비 셋업 모듈 추가·수정 및 새 장비 등록 절차 | 자체 작성 |
| [discord-bot-ops](skills/discord-bot-ops/SKILL.md) | Discord 봇 초기 연결(`MESSAGE_CONTENT`, 최소 권한 초대, 허용 목록) 및 운영 장애 점검 시 | 자체 작성 |
| [doc-refactor](skills/doc-refactor/SKILL.md) | 문서 통합·폴더화·분리(4기준), 계층 정리, 상대 링크 전수 검증 시 | 자체 작성 |
| [dotenv-secret](skills/dotenv-secret/SKILL.md) | 스크립트가 `.env` 비밀값을 화면·로그·문서에 남기지 않고 읽어 쓸 때 | 자체 작성 |
| [fast-repo-workflow](skills/fast-repo-workflow/SKILL.md) | 저장소 작업·테스트·푸시가 느려질 때(새 클론·대용량 파일 반복 열람·전체 테스트·쪼갠 연속 푸시 회피) | 자체 작성 |
| [free-model-check](skills/free-model-check/SKILL.md) | 에이전트에 쓸 AI 모델을 고르거나 바꾸기 전에 무료 여부와 도구 호출을 실제 요청으로 시험할 때 | 자체 작성 |
| [git-commit-push](skills/git-commit-push/SKILL.md) | silent_sdk나 파생 저장소에서 커밋·푸시를 요청받았을 때 | 자체 작성 |
| [git-state](skills/git-state/SKILL.md) | `/git-sync` 첫 단계. fetch, 앞섬·뒤처짐, 미커밋 변경 확인 | 자체 작성 |
| [git-pull](skills/git-pull/SKILL.md) | `/git-sync` 최신화 단계. fast-forward, 갈렸으면 병합 | 자체 작성 |
| [git-resolve-conflict](skills/git-resolve-conflict/SKILL.md) | `/git-sync`·`/resolve-conflict` 충돌 해결 단계. 내용 충돌이면 멈춤 | 자체 작성 |
| [git-push-ci](skills/git-push-ci/SKILL.md) | `/git-sync` 푸시 단계. 푸시와 CI 확인 | 자체 작성 |
| [git-report](skills/git-report/SKILL.md) | `/git-sync` 마지막 보고 단계 | 자체 작성 |
| [vm-repo-sync](skills/vm-repo-sync/SKILL.md) | Muse 전용. `/git-sync`에서 VM 사본을 원격 최신으로 맞춤 | 자체 작성 |
| [skill-sync-check](skills/skill-sync-check/SKILL.md) | Muse 전용. `/git-sync`에서 VM 스킬과 정본 대조 | 자체 작성 |
| [github-control](skills/github-control/SKILL.md) | GitHub 제어(이슈·PR·댓글·Actions·릴리스) 시 접근 우선순위: gh CLI, 없으면 GitHub MCP, 없으면 브라우저 | 자체 작성 |
| [init-dir](skills/init-dir/SKILL.md) | 하위 폴더 초기화(`README.md`, 조건부 `AGENTS.md`·`.gitkeep`·`.gitignore`) 및 검증 시 | 자체 작성 |
| [mermaid-diagram](skills/mermaid-diagram/SKILL.md) | Mermaid 작성, PNG·`mermaid.live` 동시 제공, 실물 검수 및 보안 마스킹 절차 | 자체 작성 |
| [nas-service-deploy](skills/nas-service-deploy/SKILL.md) | NAS(ds218plus) docker 프로젝트 신설·이전 및 DSM·역프록시 배포 절차 | 자체 작성 |
| [synology-ops](skills/synology-ops/SKILL.md) | Synology DSM 일상 조작·진단·보안 점검 (`synowebapi` 우선, `synology-nas-cli` 참고) | 각색 (`adapted`) |
| [network-addressing](skills/network-addressing/SKILL.md) | 장비 호스트명·AdGuard·DHCP 예약·내부망 우선 주소 정책 및 진단 시 | 자체 작성 |
| [openclaw-ops](skills/openclaw-ops/SKILL.md) | 로컬 OpenClaw Gateway(desktop)를 점검·운영할 때 | 자체 작성 |
| [org-reporting](skills/org-reporting/SKILL.md) | 다중 에이전트 보고를 팀원 → 부팀장 → 팀장 순으로 취합·교차검증할 때 | 자체 작성 |
| [prompt-trim-and-delegate](skills/prompt-trim-and-delegate/SKILL.md) | 자연어 지시문 트리밍·사전 검토 및 1왕복 묶기 위임 프롬프트 작성 시 | 자체 작성 |
| [oss-review](skills/oss-review/SKILL.md) | 오픈소스를 새로 고르거나 추천·소개·비교·도입 제안할 때, 이미 쓰는 것을 설치·업데이트·제거하기 전 | 자체 작성 |
| [ps-setup-module](skills/ps-setup-module/SKILL.md) | Windows setup 모듈(`setup-<기능>.ps1`)을 새로 만들거나 고칠 때 | 자체 작성 |
| [reason-network-ops](skills/reason-network-ops/SKILL.md) | Reason Network MCP/OAuth 점검, `tier`(`push`/`pull`) 확인, 회전형 토큰 보호 절차 | 자체 작성 |
| [remote-control](skills/remote-control/SKILL.md) | TailRemote 원격제어 점검·복구 및 화면·브라우저 자동화 도구 선택 시 | 자체 작성 |
| [telegram-ops](skills/telegram-ops/SKILL.md) | `tools/silent-tray/agent-bridge/telegram`로 메시지 전송·수정·청소·고정·리액션·파일 전송·명령 메뉴를 다룰 때 | 자체 작성 |
| [test-method](skills/test-method/SKILL.md) | 시험·진단·원인 찾기를 할 때 | 자체 작성 |
| [todo](skills/todo/SKILL.md) | `TODO.md` 현황 조회·추천(`/todo`) 및 `origin/main` 완료 후보 대조(`/todo sync`) 시 | 자체 작성 |
| [control-chat-ui](skills/control-chat-ui/SKILL.md) | Pickle·Muse 등 데스크톱 채팅 앱의 프로필별 UI 자동화 MCP로 읽고 메시지를 보낼 때 | 자체 작성 |
| [windows-headless](skills/windows-headless/SKILL.md) | 장비 작업을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행할 때 | 자체 작성 |
| [verify-before-reporting](skills/verify-before-reporting/SKILL.md) | 설치·변경·문서를 보고 전에 실제 사용으로 검증할 때 | 자체 작성 |
| [verify-ai-tool-claims](skills/verify-ai-tool-claims/SKILL.md) | AI 도구·서비스의 무료 여부·기능 주장을 검증할 때 | 자체 작성 |
| [gmail-inbox-action](skills/gmail-inbox-action/SKILL.md) | Gmail 수신 메일을 읽고 판단해 보고하거나 넘길 때 | 자체 작성 |
| [answer-scope-first](skills/answer-scope-first/SKILL.md) | 답변 결론·범위·선택지 제시 형식을 맞출 때 | 자체 작성 |
| [choice-card-order](skills/choice-card-order/SKILL.md) | 선택지 카드·승인 위젯을 본문 아래에 띄울 때 | 자체 작성 |
| [tui-design](skills/tui-design/SKILL.md) | 터미널 UI(TUI) 설계·목업(.mock 프레임·HTML 갤러리)·구현(Ink·Textual·Bubble Tea·Ratatui·gum)·대비·테마·감사할 때 | [diegomarino/tui-design](https://github.com/diegomarino/tui-design) (`skills/tui-design`, MIT, 커밋 bc81639c) |

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

## 새 스킬을 추가할 때

- 원본은 `.agents/skills/<이름>/SKILL.md`에 둔다. frontmatter에 `name`(폴더 이름과 같게, 영문 소문자·숫자·하이픈), `description`, `metadata`(`author`·`origin`: `custom` / `adapted` / `external`, 외부·참고 시 `source` URL)를 넣고, 본문은 한글로 쓴다.
- 외부에서 가져온 스킬(`adapted`·`external`)은 `.agents/skills-lock.json`에 이름·출처 커밋·라이선스·도입일·로컬 해시를 등록한다(출처 URL은 frontmatter `source`가 정본).
- 외부 원본을 고치지 않고 그대로 두는 스킬은 `.agents/skills/<이름>/upstream/`에 원문을, 같은 폴더의 `SKILL.md`에는 한글 진입점과 `metadata.source`를, `UPSTREAM.md`에는 출처 커밋·라이선스·검토 결과를 둔다. `SKILL_DIR`은 `upstream/`이다.
- `description`은 쓰는 작업을 좁고 구체적으로 적는다. 넓으면 상관없는 작업에서도 본문을 불러와 토큰이 낭비된다.
- 스킬에는 규칙을 다시 적지 말고 절차만 담는다. 스킬과 AGENTS.md가 충돌하면 AGENTS.md를 따르고, 충돌을 보고한 뒤 스킬을 고친다.
- 내용은 실제 작업에서 얻은 것만 담는다. 모델이 이미 아는 일반 지식이나 해보지 않은 추측은 넣지 않는다.
- 만드는 절차는 [skill-creator](skills/skill-creator/SKILL.md)를 따른다.
