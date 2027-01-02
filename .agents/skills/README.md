# 스킬 목록

`.agents/skills/<이름>/SKILL.md` 스킬을 출처(`origin`)별로 묶은 표다. 이 문서는 `tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 `.silent/skills-lock.json`, 루트 `skills-lock.json`에서 생성한다. 직접 고치지 말고 원본을 고친 뒤 다시 생성한다.

- 전체 75개 — external 12 · adapted 3 · custom 60
- 조회: `python3 tools/list-skills/list_skills.py --origin external|adapted|custom|all`
- JSON: `python3 tools/list-skills/list_skills.py --format json`
- 최신성 검사: `python3 tools/list-skills/list_skills.py --check`
- 스킬 추가·관리 규칙: `.silent/rules/device-and-setup.md` §3

## external (12)

| 이름 | 설명 | 공식 사이트 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- | --- |
| [code-review](code-review/SKILL.md) | 기준점(커밋·브랜치·태그) 이후 변경을 Standards(저장소 표준 준수)와 Spec(요구사항 일치) 두 축으로 병렬 리뷰해 나란히 보고할 때 쓴다. '이 브랜치/PR 리뷰해 줘', 'X 이후 리뷰' 요청에 사용. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [codebase-design](codebase-design/SKILL.md) | 모듈을 deep module로 설계·개선할 때 쓰는 공통 어휘(module·interface·depth·seam·adapter·leverage·locality). 모듈 인터페이스 설계, seam 결정, 테스트하기 쉬운 구조 검토에 사용. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [grilling](grilling/SKILL.md) | 계획·결정·아이디어를 질문 라운드로 캐물어 합의에 이르는 인터뷰 절차(grilling). 설계 검토·요구사항 정리에서 '캐묻어·그릴링'이라고 할 때 쓰고, 결정을 질문 트리로 나눠 추천 답과 함께 라운드별로 묻는다. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [pr](pr/SKILL.md) | PR 본문을 작성할 때 쓰는 템플릿. Summary(가장 작은 도식·요약), Evidence(전후 증거), Merge Danger(되돌리기 가능성·영향 범위)로 구성한다. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [prototype](prototype/SKILL.md) | 설계 질문에 답하기 위한 버려질 프로토타입을 만들 때 쓴다. 상태 모델·로직이 자연스러운지(LOGIC.md) 또는 UI 모습(UI.md)을 빠르게 확인하고 버릴 코드로 남긴다. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [supabase-postgres-best-practices](supabase-postgres-best-practices/SKILL.md) | Postgres best practices maintained by Supabase, for Postgres running anywhere. Load this skill BEFORE writing or changing anything that lives in a Postgres database: creating or altering tables and columns (including choosing column types), schema design, migrations and declarative schema files, RLS policies and the tests that verify them, indexes, triggers, database functions, queues and scheduled jobs (pg_cron, pgmq), vector/semantic search (pgvector), and restoring dumps (pg_restore) or importing data. Also load it when diagnosing slow queries, high CPU, timeouts, EXPLAIN plans, connection exhaustion, locking, bloat, or rows visible to the wrong user or tenant. This is not just a performance guide — schema, migration, security, and SQL authoring tasks need these rules too, even for a one-column change or a single query. | [supabase.com/docs/guides/ai-tools/ai-skills](https://supabase.com/docs/guides/ai-tools/ai-skills) | [supabase/agent-skills](https://github.com/supabase/agent-skills) · MIT | 등록 |
| [tdd](tdd/SKILL.md) | 테스트 우선(red-green-refactor)으로 기능을 만들거나 버그를 고칠 때 쓰는 TDD 절차. seam 정하기·테스트 품질·mocking 기준·안티패턴(tests.md·mocking.md) 참고에 사용. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [tui-design](tui-design/SKILL.md) | 터미널 UI(TUI)를 설계·목업·구현·검토할 때 쓴다(전체 화면 TUI, 대화형 CLI·피커, tmux·Neovim·k9s·lazygit 같은 호스트 안의 플러그인 패널·팝업 포함). 레이아웃·키바인딩·상태·색을 코드·실행 캡처·스크린샷에서 리뷰하거나 재설계할 때, .mock 프레임 목업과 HTML 갤러리를 만들 때, Ink·Textual·Bubble Tea·Ratatui·gum으로 구현·수정할 때, Catppuccin·Dracula·Nord·Gruvbox·Tokyo Night·Rosé Pine 같은 색 체계를 토큰에 매핑하고 대비를 검사할 때, 글리프 정렬·깜빡임·NO_COLOR·종료 코드·시그널·파이프 문제를 고칠 때 사용한다. 웹·네이티브 GUI, 터미널 에뮬레이터·에디터·셸 프롬프트 테마에는 쓰지 않는다. | [diegomarino.github.io/tui-design](https://diegomarino.github.io/tui-design/) | [diegomarino/tui-design](https://github.com/diegomarino/tui-design) · MIT | 등록 |
| [vercel-react-best-practices](vercel-react-best-practices/SKILL.md) | React and Next.js performance optimization guidelines from Vercel Engineering. This skill should be used when writing, reviewing, or refactoring React/Next.js code to ensure optimal performance patterns. Triggers on tasks involving React components, Next.js pages, data fetching, bundle optimization, or performance improvements. | [skills.sh/vercel-labs/agent-skills](https://skills.sh/vercel-labs/agent-skills) | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) · MIT | 등록 |
| [web-design-guidelines](web-design-guidelines/SKILL.md) | Review UI code for Web Interface Guidelines compliance. Use when asked to "review my UI", "check accessibility", "audit design", "review UX", or "check my site against best practices". | [skills.sh/vercel-labs/agent-skills](https://skills.sh/vercel-labs/agent-skills) | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) · 라이선스 미기재 (소스 저장소 기준) | 등록 |
| [wizard](wizard/SKILL.md) | 사람만 할 수 있는 수동 절차(자격증명·CI 비밀값·외부 대시보드·마이그레이션)를 단계별 대화형 bash 마법사로 만들 때 쓴다. template.sh 기반으로 단계만 채운다. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [writing-for-agents](writing-for-agents/SKILL.md) | 에이전트가 읽는 문서(SKILL.md·AGENTS.md·포인터 문서)를 쓰거나 고칠 때 쓰는 작성 원칙. 컨텍스트 부담·정보 계층·progressive disclosure·leading word·pruning을 점검할 때 사용. | [aihero.dev/skills](https://www.aihero.dev/skills) | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |

## adapted (3)

| 이름 | 설명 | 공식 사이트 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- | --- |
| [home-assistant](home-assistant/SKILL.md) | NAS(ds218plus)의 Home Assistant를 점검·수정할 때 사용. 자동화·헬퍼·엔티티 생성·수정, .storage 편집, Assist 파이프라인·검색 도구, HA 업데이트·재시작을 다룬다. | — (GitHub가 공식) | [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) · MIT | 등록 |
| [nas-ops](nas-ops/SKILL.md) | Synology NAS(ds218plus, DSM 7.4) 조작·진단·보안 점검과 docker 서비스 신설·이전 배포 절차. DSM 관리 상태는 synowebapi 공식 API로 바꾸고, compose 정본부터 배포, 역프록시·인증서, Homepage 등록, 백업까지 다룬다. | — (GitLab 정본 저장소가 공식: [gitlab.com/aa22396584/synology-nas-cli](https://gitlab.com/aa22396584/synology-nas-cli)) | [akari-sora/synology-nas-cli](https://github.com/akari-sora/synology-nas-cli) · MIT | 등록 |
| [skill-creator](skill-creator/SKILL.md) | 새 스킬(SKILL.md) 작성(`/new-skill`), 원본 스킬 각색, 큰 수정 요청("스킬 만들어줘", "이 워크플로를 스킬로 만들어", 트리거 오류 수정)에 쓴다. 설치 전 다른 에이전트 검토와 시험을 거친다. 기존 스킬 그대로 설치, 사소한 편집은 제외. | — (GitHub가 공식) | [anthropics/skills](https://github.com/anthropics/skills) · Apache-2.0 | 등록 |

## custom (60)

| 이름 | 설명 | 공식 사이트 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- | --- |
| [18](18/SKILL.md) | /18 별칭 — 강한 질책을 받으면 /prevent 스킬을 그대로 수행한다 (/18 → prevent). | — | 자체 작성 (author: silent) | 미등록 |
| [agent-status](agent-status/SKILL.md) | 전 에이전트의 온라인 상태와 사용량·회복 시점을 한 표로 보여 준다 (`/agent-status`). | — | 자체 작성 (author: silent) | 미등록 |
| [answer-scope-first](answer-scope-first/SKILL.md) | 답변 형식·전달 절차 점검 스킬. 결론·범위·질문 유형 원칙, 목록·부분 결과 표기, 원인·설명 구성, 지시 판단과 근거 분리, 명령·선택지 전달, 보내기 전 확인을 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [aside-ops](aside-ops/SKILL.md) | desktop Aside 브라우저 에이전트에게 가입·로그인·API 키 발급 같은 브라우저 작업을 맡길 때 사용. Aside 켜기, 프로필 확인, 작업 지시, 세션 재개, 크레딧 확인, 막힌 단계 보고까지의 실측 절차와 명령을 담는다. "Aside로 가입해", "Aside에 맡겨", "어사이드 파일럿" 지시에 사용. | — | 자체 작성 (author: silent) | 미등록 |
| [audit-docs](audit-docs/SKILL.md) | silent_sdk 문서의 깨진 상대 링크, 계층 배치, 중복, 시각화 누락을 읽기 전용으로 전수 점검한다 (`/audit-docs`). | — | 자체 작성 (author: silent) | 미등록 |
| [audit-readme](audit-readme/SKILL.md) | 장비 README의 형식과 타 장비 문서와의 일치를 대조한다 (`/audit-readme`). | — | 자체 작성 (author: silent) | 미등록 |
| [audit-rules](audit-rules/SKILL.md) | 지침서에서 규칙·스킬로 이어지는 트리거 구멍을 점검한다 (`/audit-rules`). | — | 자체 작성 (author: silent) | 미등록 |
| [audit-secrets](audit-secrets/SKILL.md) | 공개 파일에 비밀값·개인정보가 노출됐는지 감사한다 (`/audit-secrets`). | — | 자체 작성 (author: silent) | 미등록 |
| [audit-telemetry](audit-telemetry/SKILL.md) | 설치 모듈의 텔레메트리·광고 차단 설정이 빠졌는지 점검한다 (`/audit-telemetry`). | — | 자체 작성 (author: silent) | 미등록 |
| [briefing](briefing/SKILL.md) | 아침 브리핑을 수동으로 실행한다 (`/briefing`). | — | 자체 작성 (author: silent) | 미등록 |
| [browser-ops](browser-ops/SKILL.md) | API·CLI가 없어 웹페이지를 직접 보며 조작해야 할 때 토큰·크레딧 비용 우선순위(Aside 위임 포함)로 도구를 고르고 프롬프트·폴백·승인을 다루는 절차. | — | 자체 작성 (author: silent) | 미등록 |
| [ci](ci/SKILL.md) | /ci 별칭 — 최근 실패한 GitHub Actions CI 로그의 핵심 원인만 짧게 요약한다. ci-debug 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [ci-debug](ci-debug/SKILL.md) | silent_sdk CI 실패 분석·해결 절차 (`/ci`: 최근 실패 GitHub Actions 로그 핵심 원인 요약, ci-debug: static-checks PSScriptAnalyzer·BOM·ASCII·baseline 원샷 해결). | — | 자체 작성 (author: silent) | 미등록 |
| [commit](commit/SKILL.md) | /commit 별칭 — 지정한 묶음을 커밋·푸시하고 CI까지 확인한다. git-commit-push 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [config-hygiene](config-hygiene/SKILL.md) | 새 도구·스크립트의 설정·런타임 상태 파일(JSON/YAML/TOML/ENV)을 만들 때 사용. *.example.* 템플릿에는 placeholder만, 실제 설정·상태 파일은 같은 커밋에서 .gitignore에 등록해 검증한다. | — | 자체 작성 (author: silent) | 미등록 |
| [control-chat-ui](control-chat-ui/SKILL.md) | Windows 채팅 앱(Pickle·Muse·카카오톡 등)을 프로필별 UI 자동화 MCP(chat_status·chat_read·chat_send 등)로 읽고 보내는 절차. 앱 직접 지시나 대화·한도 상태 확인에 사용. | — | 자체 작성 (author: silent) | 미등록 |
| [crash-out](crash-out/SKILL.md) | 방금 작성한 답변·설계·보고·PR 요약을 스스로 반박 검증(`/crash-out`)할 때 쓴다. 핵심 주장마다 직접 확인한 근거를 대조해 근거 없는 단정·추측·누락·과장을 삭제하거나 `[미확인]`·`[추정]`으로 표시한다. | — | 자체 작성 (author: silent) | 미등록 |
| [delegate-prompt](delegate-prompt/SKILL.md) | /delegate-prompt 별칭 — 자연어 지시문을 Objective / How / How to report 위임 프롬프트로 다듬는다. team-delegation 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [device-setup](device-setup/SKILL.md) | 장비 셋업 모듈을 새로 만들거나 고치고 새 장비를 등록할 때 쓰는 절차 묶음. 모듈 패턴·등록·검증 기준과 Windows setup-<기능>.ps1 템플릿·PowerShell 5.1 함정을 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [device-status](device-status/SKILL.md) | 전 장비의 접속·부하·핵심 프로세스 상태를 한 표로 보여 준다 (`/device-status`). | — | 자체 작성 (author: silent) | 미등록 |
| [diff-html](diff-html/SKILL.md) | 현재 변경을 폰용 색상 diff HTML로 만들어 첨부한다 (`/diff-html`). | — | 자체 작성 (author: silent) | 미등록 |
| [doc-refactor](doc-refactor/SKILL.md) | silent_sdk 문서 통합·폴더화·분리(4기준) 및 계층 정리, 깨진 링크 전수 검증 절차. | — | 자체 작성 (author: silent) | 미등록 |
| [dotenv-secret](dotenv-secret/SKILL.md) | .env 비밀값(ID·비밀번호·토큰·API 키)을 화면·로그·문서에 남기지 않고 읽어 써야 할 때 사용. scripts/dotenv.ps1·dotenv.sh를 불러 쓰고, 키 존재 확인이나 값을 변수에만 담아 요청에 쓰는 경우도 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [fast-repo-workflow](fast-repo-workflow/SKILL.md) | silent_sdk에서 저장소 작업·테스트·푸시가 느려지지 않게 하는 빠른 작업 흐름. 새 클론·대용량 파일 반복 열람·전체 테스트·쪼갠 연속 푸시를 피하는 4원칙과 푸시 전 체크리스트. | — | 자체 작성 (author: silent) | 미등록 |
| [fix-issue](fix-issue/SKILL.md) | GitHub 이슈를 조회해 근본 원인을 찾고 수정·테스트한 뒤 변경 요약을 보고한다 (`/fix-issue <issue-number>`). | — | 자체 작성 (author: silent) | 미등록 |
| [free-model-check](free-model-check/SKILL.md) | 에이전트(OpenClaw, OpenCode 등)에 쓸 AI 모델을 고르거나 바꾸기 전에 사용(`/quota-check`: 무료 모델·에이전트 한도·종료일·도구 호출 가능 여부 읽기 전용 점검). 무료 응답 여부와 도구 호출 지원을 실제 요청으로 시험하고, 공통 규칙의 "AI 모델 선택" 순서로 비교·보고한다. | — | 자체 작성 (author: silent) | 미등록 |
| [gh](gh/SKILL.md) | /gh 별칭 — gh CLI로 GitHub 이슈·PR을 조회·처리한다. github-control 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [git-commit-push](git-commit-push/SKILL.md) | silent_sdk(또는 그 파생 저장소)에서 커밋·푸시(`/commit`)를 요청받았을 때 사용. 작성자 설정, 여러 작업이 섞인 파일에서 일부만 커밋하는 법, 작업 브랜치 푸시와 PR 절차를 담음. | — | 자체 작성 (author: silent) | 미등록 |
| [git-sync](git-sync/SKILL.md) | /git-sync 명령의 단계별 실행 절차 묶음(`/resolve-conflict`는 3단계 충돌 해결만 단독 실행). 상태 확인, 원격 최신화·병합, 충돌 해결, 브랜치 푸시·PR·CI 확인, (Muse 전용) VM 사본·스킬 대조, 보고 순서로 로컬과 원격 main을 수렴시킬 때 쓴다. | — | 자체 작성 (author: silent) | 미등록 |
| [github-control](github-control/SKILL.md) | GitHub 원격 상태(이슈·댓글, PR 생성·리뷰·머지, Discussion, Actions·CI, 릴리스, 검색)를 읽거나 바꿀 때의 절차와 도구 우선순위(`/gh`). "깃허브에 이슈 등록해", "PR 올려줘", "CI 결과 확인해" 같은 지시와 주소로 내용 확인 요청에 사용. 로컬 커밋·푸시는 git-commit-push, 개념 질문은 제외. | — | 자체 작성 (author: silent) | 미등록 |
| [gmail-inbox-action](gmail-inbox-action/SKILL.md) | Gmail 연결 에이전트가 새 메일을 읽고 판단해 보고하거나 조용히 넘기는 절차. GitHub 알림(PR 리뷰·CI 실패·이슈 답글), 보안 경고, 이용약관 개정·개인정보 이용·제공 내역 안내가 대상. | — | 자체 작성 (author: silent) | 미등록 |
| [init-dir](init-dir/SKILL.md) | silent_sdk 하위 폴더를 초기화(/init-dir)할 때 사용. README.md, 필요 시 AGENTS.md·.gitkeep·.gitignore를 생성하고 check-dir-readme·check-references로 검증한다. | — | 자체 작성 (author: silent) | 미등록 |
| [mermaid-diagram](mermaid-diagram/SKILL.md) | 아키텍처·흐름·시간축 Mermaid 다이어그램을 작성해 PNG와 `mermaid.live` 링크를 함께 제공하고 렌더링 결과를 직접 검수할 때 쓴다. | — | 자체 작성 (author: silent) | 미등록 |
| [messaging-ops](messaging-ops/SKILL.md) | Discord·Slack·Telegram 메시징 채널 운영 절차 묶음. 채널 백업·아카이브·회전, Discord 봇 연결·운영 장애 진단, 텔레그램 메시지 전송·수정·정리·명령 메뉴를 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [muse-refresh](muse-refresh/SKILL.md) | /muse-refresh 명령. 현재 방을 요약하고 ALIGNMENT 등 맥락을 최적화한 뒤, 같은 이름의 새 방을 열어 맥락을 승계하고, 기존 방을 삭제한다. 방 새로고침, 맥락 과부하 해소, 방 재생성 요청에 사용. | — | 자체 작성 (author: silent) | 미등록 |
| [muse-resync](muse-resync/SKILL.md) | /muse-resync 명령. GitHub 정본에서 silent_sdk를 최신화하고 지침을 다시 읽어 현재 방에 적용한 뒤, 바뀐 규칙을 요약 보고한다. 지침 갱신, 규칙 다시 읽기, 맥락 재동기화 요청에 사용. | — | 자체 작성 (author: silent) | 미등록 |
| [network-addressing](network-addressing/SKILL.md) | 장비 이름·주소를 정하거나 주소 충돌·이름 해석 실패를 진단할 때 사용. hostname 원칙, AdGuard 이름 등록, DHCP 고정 예약, 방별 대역, 내부망 우선·Tailscale 보조의 순서와 판단 기준. | — | 자체 작성 (author: silent) | 미등록 |
| [new-skill](new-skill/SKILL.md) | /new-skill 별칭 — metadata 표준을 포함한 새 스킬(SKILL.md) 기본 템플릿을 생성한다. skill-creator 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [open-work](open-work/SKILL.md) | 착수 후 닫히지 않은 열린 업무를 점검한다 (`/open-work`). | — | 자체 작성 (author: silent) | 미등록 |
| [openclaw-ops](openclaw-ops/SKILL.md) | 로컬 OpenClaw Gateway(desktop) 점검·운영 절차. Gateway·텔레그램 상태 확인, 꺼진 작업 복구, 모델·대체 모델 변경, 시험용 대화 생성·삭제, 텔레그램 알림 보내기를 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [oss-review](oss-review/SKILL.md) | 오픈소스(라이브러리·CLI·앱·확장·컨테이너)나 에이전트 스킬을 고르기·비교·도입 제안 전, 이미 쓰는 것을 설치·업데이트·제거하기 전에 쓰는 절차. 공식 여부, 인기, 유지보수, 동명 프로젝트, 공식 설치 방법을 확인한다. | — | 자체 작성 (author: silent) | 미등록 |
| [pend](pend/SKILL.md) | /pend 별칭 — 커밋 대기 목록을 기능별로 묶어 보여 준다. pending-commits 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [pending-commits](pending-commits/SKILL.md) | 커밋 대기 목록을 기능별로 묶어 보여 준다 (`/pending-commits`, 별칭 `/pend`). | — | 자체 작성 (author: silent) | 미등록 |
| [prevent](prevent/SKILL.md) | 실수·장애 지적 시 재발방지대책안을 만들어 승인받는다 (`/prevent`, 강한 질책 별칭 `/18`). | — | 자체 작성 (author: silent) | 미등록 |
| [print-friendly-docs](print-friendly-docs/SKILL.md) | 인쇄·게시용 안내문·장표·슬라이드·문서(사용금지 안내, 게시용 장표, Google Slides/Docs 템플릿, 인쇄용 PDF)를 만들거나 고칠 때 프린터 토너·잉크 소모를 최소로 줄이는 흰 배경·얇은 선·진한 글자 레이아웃과 검증 절차. | — | 자체 작성 (author: silent) | 미등록 |
| [qa](qa/SKILL.md) | /qa 별칭 — 정적(Pickle) / 동적(Muse) 테스트 체크리스트를 실행·정리한다. verification 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [quota-check](quota-check/SKILL.md) | /quota-check 별칭 — 무료 모델·에이전트의 한도·종료일·도구 호출 가능 여부를 점검한다. free-model-check 스킬을 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [reason-network-ops](reason-network-ops/SKILL.md) | Reason Network 원격 MCP/OAuth 연결과 `list_team`의 push/pull tier 확인, `check_inbox`/`send_message` 점검, 회전형 `refresh_token` 보호가 필요할 때 쓴다. | — | 자체 작성 (author: silent) | 미등록 |
| [remote-control](remote-control/SKILL.md) | TailRemote 원격제어 점검·복구 절차. 키 입력이 안 될 때(잠금 화면·UAC, Remote Unlock), 호스트가 Ready가 아닐 때, 방화벽 범위 확인에 사용. 화면·브라우저·데스크톱 도구(skydive, Windows-MCP, OpenCLI Browser, Playwright 등) 선택에도 쓴다. | — | 자체 작성 (author: silent) | 미등록 |
| [remote-mcp](remote-mcp/SKILL.md) | remote-mcp HTTPS MCP 브리지(desktop 허용 목록 원격 실행)에 붙어 도구를 조회·호출하고 상태를 진단할 때 쓴다. /health 무인증 5필드와 Bearer 인증, ?compact=1&group=muse\|core\|chat 토큰 경량화, bridge_restart 직후 끊김, muse_status 필드 해석을 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [resolve-conflict](resolve-conflict/SKILL.md) | /resolve-conflict 별칭 — 진행 중인 병합 충돌만 해결한다. git-sync 스킬의 충돌 해결 단계를 따른다. | — | 자체 작성 (author: silent) | 미등록 |
| [signup-service](signup-service/SKILL.md) | 무료 서비스에 가입하고 키를 발급받아 Vaultwarden에 저장한다 (`/signup-service`). | — | 자체 작성 (author: silent) | 미등록 |
| [skill-update](skill-update/SKILL.md) | 설치된 외부 스킬·플러그인의 업데이트를 확인해 원본으로 덮어써 적용할 때 사용. skills-lock.json·전역 락·Claude 플러그인 목록과 대조하고 커스텀 스킬은 제외. "스킬 업데이트해", "스킬 최신인지 확인해" 요청에 사용. | — | 자체 작성 (author: silent) | 미등록 |
| [ssh-ops](ssh-ops/SKILL.md) | 장비 SSH 접속이 끊겼거나 안 될 때, ~/.ssh/config·ProxyCommand·심볼릭 링크를 만들거나 고칠 때, 이름 변경 별칭 등록에 쓰는 진단·복구 절차. "SSH 끊겼다", scp 실패 보고 시 장비 탓 전에 진단. 일반 SSH 개념 질문은 제외. | — | 자체 작성 (author: silent) | 미등록 |
| [summon](summon/SKILL.md) | Discord 허브에 에이전트를 소집해 작업을 분배하고 취합한다 (`/summon`). | — | 자체 작성 (author: silent) | 미등록 |
| [team-delegation](team-delegation/SKILL.md) | 지시문을 누락·왜곡 없이 다듬어 다른 에이전트에 1왕복 위임 프롬프트로 넘기고(`/delegate-prompt`), 팀원 → 부팀장 → 팀장 → 지시자 순으로 보고를 취합·교차검증할 때 쓴다. | — | 자체 작성 (author: silent) | 미등록 |
| [test-method](test-method/SKILL.md) | 시험, 진단, 원인 찾기를 할 때 쓰는 절차. 후보를 세우고, 후보를 가르는 테스트를 실행해 좁히고, 원인이 확정되면 해결을 시작하고, 시험으로 바꾼 것을 원래대로 정리한 뒤 보고한다. | — | 자체 작성 (author: silent) | 미등록 |
| [todo](todo/SKILL.md) | silent_sdk TODO.md 미완료 항목 조회·추천(/todo), origin/main 실근거와 대조한 완료 후보 점검(/todo sync), 완료 Active 항목을 Completed 맨 밑으로 이동할 때. | — | 자체 작성 (author: silent) | 미등록 |
| [verification](verification/SKILL.md) | 보고 전 검증과 주장 사실 확인 절차 묶음(`/qa`: 정적 Pickle·동적 Muse 테스트 체크리스트). 설치·변경·문서의 실제 사용 검증과 위임·외부 에이전트 감독, AI 도구·서비스 주장 검증, 클론·브리지 검사, 부품 리스팅 검증, 코드 리뷰 피드백 대조를 다룬다. | — | 자체 작성 (author: silent) | 미등록 |
| [windows-headless](windows-headless/SKILL.md) | 장비 작업(특히 Windows)을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행하거나, 상시 서비스·예약 작업·.bat/.ps1 래퍼를 작성·점검할 때 사용. | — | 자체 작성 (author: silent) | 미등록 |
