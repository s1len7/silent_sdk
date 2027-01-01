# 스킬 목록

`.agents/skills/<이름>/SKILL.md` 스킬을 출처(`origin`)별로 묶은 표다. 이 문서는 `tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 `.agents/skills-lock.json`, 루트 `skills-lock.json`에서 생성한다. 직접 고치지 말고 원본을 고친 뒤 다시 생성한다.

- 전체 43개 — external 12 · adapted 3 · custom 28
- 조회: `python3 tools/list-skills/list_skills.py --origin external|adapted|custom|all`
- JSON: `python3 tools/list-skills/list_skills.py --format json`
- 최신성 검사: `python3 tools/list-skills/list_skills.py --check`
- 스킬 추가·관리 규칙: `.agents/README.md`

## external (12)

| 이름 | 설명 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- |
| [code-review](code-review/SKILL.md) | 기준점(커밋·브랜치·태그) 이후 변경을 Standards(저장소 표준 준수)와 Spec(요구사항 일치) 두 축으로 병렬 리뷰해 나란히 보고할 때 쓴다. '이 브랜치/PR 리뷰해 줘', 'X 이후 리뷰' 요청에 사용. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [codebase-design](codebase-design/SKILL.md) | 모듈을 deep module로 설계·개선할 때 쓰는 공통 어휘(module·interface·depth·seam·adapter·leverage·locality). 모듈 인터페이스 설계, seam 결정, 테스트하기 쉬운 구조 검토에 사용. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [grilling](grilling/SKILL.md) | 계획·결정·아이디어를 질문 라운드로 캐물어 합의에 이르는 인터뷰 절차(grilling). 설계 검토·요구사항 정리에서 '캐묻어·그릴링'이라고 할 때 쓰고, 결정을 질문 트리로 나눠 추천 답과 함께 라운드별로 묻는다. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [pr](pr/SKILL.md) | PR 본문을 작성할 때 쓰는 템플릿. Summary(가장 작은 도식·요약), Evidence(전후 증거), Merge Danger(되돌리기 가능성·영향 범위)로 구성한다. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [prototype](prototype/SKILL.md) | 설계 질문에 답하기 위한 버려질 프로토타입을 만들 때 쓴다. 상태 모델·로직이 자연스러운지(LOGIC.md) 또는 UI 모습(UI.md)을 빠르게 확인하고 버릴 코드로 남긴다. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [supabase-postgres-best-practices](supabase-postgres-best-practices/SKILL.md) | Postgres best practices maintained by Supabase, for Postgres running anywhere. Load this skill BEFORE writing or changing anything that lives in a Postgres database: creating or altering tables and columns (including choosing column types), schema design, migrations and declarative schema files, RLS policies and the tests that verify them, indexes, triggers, database functions, queues and scheduled jobs (pg_cron, pgmq), vector/semantic search (pgvector), and restoring dumps (pg_restore) or importing data. Also load it when diagnosing slow queries, high CPU, timeouts, EXPLAIN plans, connection exhaustion, locking, bloat, or rows visible to the wrong user or tenant. This is not just a performance guide — schema, migration, security, and SQL authoring tasks need these rules too, even for a one-column change or a single query. | [supabase/agent-skills](https://github.com/supabase/agent-skills) · MIT | 등록 |
| [tdd](tdd/SKILL.md) | 테스트 우선(red-green-refactor)으로 기능을 만들거나 버그를 고칠 때 쓰는 TDD 절차. seam 정하기·테스트 품질·mocking 기준·안티패턴(tests.md·mocking.md) 참고에 사용. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [tui-design](tui-design/SKILL.md) | 터미널 UI(TUI)를 설계·목업·구현·검토할 때 쓴다(전체 화면 TUI, 대화형 CLI·피커, tmux·Neovim·k9s·lazygit 같은 호스트 안의 플러그인 패널·팝업 포함). 레이아웃·키바인딩·상태·색을 코드·실행 캡처·스크린샷에서 리뷰하거나 재설계할 때, .mock 프레임 목업과 HTML 갤러리를 만들 때, Ink·Textual·Bubble Tea·Ratatui·gum으로 구현·수정할 때, Catppuccin·Dracula·Nord·Gruvbox·Tokyo Night·Rosé Pine 같은 색 체계를 토큰에 매핑하고 대비를 검사할 때, 글리프 정렬·깜빡임·NO_COLOR·종료 코드·시그널·파이프 문제를 고칠 때 사용한다. 웹·네이티브 GUI, 터미널 에뮬레이터·에디터·셸 프롬프트 테마에는 쓰지 않는다. | [diegomarino/tui-design](https://github.com/diegomarino/tui-design) · MIT | 등록 |
| [vercel-react-best-practices](vercel-react-best-practices/SKILL.md) | React and Next.js performance optimization guidelines from Vercel Engineering. This skill should be used when writing, reviewing, or refactoring React/Next.js code to ensure optimal performance patterns. Triggers on tasks involving React components, Next.js pages, data fetching, bundle optimization, or performance improvements. | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) · MIT | 등록 |
| [web-design-guidelines](web-design-guidelines/SKILL.md) | Review UI code for Web Interface Guidelines compliance. Use when asked to "review my UI", "check accessibility", "audit design", "review UX", or "check my site against best practices". | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) · 라이선스 미기재 | 등록 |
| [wizard](wizard/SKILL.md) | 사람만 할 수 있는 수동 절차(자격증명·CI 비밀값·외부 대시보드·마이그레이션)를 단계별 대화형 bash 마법사로 만들 때 쓴다. template.sh 기반으로 단계만 채운다. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |
| [writing-for-agents](writing-for-agents/SKILL.md) | 에이전트가 읽는 문서(SKILL.md·AGENTS.md·포인터 문서)를 쓰거나 고칠 때 쓰는 작성 원칙. 컨텍스트 부담·정보 계층·progressive disclosure·leading word·pruning을 점검할 때 사용. | [mattpocock/skills](https://github.com/mattpocock/skills) · MIT | 등록 |

## adapted (3)

| 이름 | 설명 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- |
| [home-assistant](home-assistant/SKILL.md) | NAS(ds218plus)의 Home Assistant를 점검·수정할 때 사용. 자동화·헬퍼·엔티티를 만들거나 고칠 때, .storage 파일을 편집할 때, Assist 파이프라인과 검색 도구를 다룰 때, HA 업데이트와 재시작을 할 때. | [homeassistant-ai/skills](https://github.com/homeassistant-ai/skills) · MIT | 등록 |
| [nas-ops](nas-ops/SKILL.md) | Synology NAS(ds218plus, DSM 7.4) 일상 조작·진단·보안 점검과 NAS docker 서비스 신설·이전 배포 절차 묶음. DSM이 관리하는 상태는 synowebapi 공식 API로만 바꾸고, compose 정본 작성부터 DSM API 배포, 역프록시·인증서, Homepage 등록, 백업 확인까지 다룬다. | [akari-sora/synology-nas-cli](https://github.com/akari-sora/synology-nas-cli) · MIT | 등록 |
| [skill-creator](skill-creator/SKILL.md) | 새 에이전트 스킬(SKILL.md)을 만들거나, 원본 스킬을 대상 에이전트용으로 각색하거나, 기존 스킬을 크게 고칠 때 쓴다. 설치 전에 다른 에이전트 검토와 시험을 거친다. "스킬 만들어줘", "이 워크플로를 스킬로 만들어", 트리거가 잘못되는 스킬 수정 요청에 사용한다. 기존 스킬을 찾아 그대로 설치하는 경우(find-skills 담당), 오타·링크 같은 사소한 편집, 새 스킬이 필요 없는 일반 작업에는 쓰지 않는다. | [anthropics/skills](https://github.com/anthropics/skills) · Apache-2.0 | 등록 |

## custom (28)

| 이름 | 설명 | 출처/라이선스 | `skills-lock.json` 등록 여부 |
| --- | --- | --- | --- |
| [answer-scope-first](answer-scope-first/SKILL.md) | 답변의 결론·범위·질문 유형 원칙 위에 목록·부분 결과 표기, 원인·설명 구성, 지시 판단과 근거 분리, 명령·선택지 전달, 문서·규칙 리팩토링 파일럿, 보내기 전 확인 절차를 담은 답변 형식 스킬. 답변 형식·전달 절차를 점검할 때 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [ci-debug](ci-debug/SKILL.md) | silent_sdk static-checks CI 실패 분석 및 PSScriptAnalyzer·BOM·ASCII·baseline 원샷 해결 절차. | 자체 작성 (author: silent) | 미등록 |
| [config-hygiene](config-hygiene/SKILL.md) | 새 도구나 스크립트에 JSON/YAML/TOML/ENV 등 설정 파일·런타임 상태 파일을 만들 때 사용한다. *.example.* 템플릿에 실제 값 대신 placeholder만 넣고, 같은 커밋에서 실제 설정·상태 파일을 .gitignore에 등록하며 검증한다. | 자체 작성 (author: silent) | 미등록 |
| [control-chat-ui](control-chat-ui/SKILL.md) | Windows 데스크톱 채팅 앱(Pickle·Muse·카카오톡 등)의 프로필별 UI 자동화 MCP(chat_status·chat_inspect·chat_read·chat_send)로 읽고 메시지를 보내는 절차. 앱으로 직접 지시하거나 대화·한도 상태를 확인할 때 사용. | 자체 작성 (author: silent) | 미등록 |
| [device-setup](device-setup/SKILL.md) | 장비 셋업 모듈을 새로 만들거나 고치고 새 장비를 등록할 때 쓰는 절차 묶음. 모듈 패턴·등록·검증 기준과 Windows setup-<기능>.ps1 템플릿·PowerShell 5.1 함정을 다룬다. | 자체 작성 (author: silent) | 미등록 |
| [doc-refactor](doc-refactor/SKILL.md) | silent_sdk 문서 통합·폴더화·분리(4기준) 및 계층 정리, 깨진 링크 전수 검증 절차. | 자체 작성 (author: silent) | 미등록 |
| [dotenv-secret](dotenv-secret/SKILL.md) | 스크립트가 .env 파일의 비밀값(ID·비밀번호·토큰·API 키)을 화면·로그·문서에 남기지 않고 읽어 써야 할 때 사용. 매번 파싱 코드를 새로 쓰지 않도록 scripts/dotenv.ps1 또는 scripts/dotenv.sh를 불러 쓴다. 키가 있는지만 확인하거나, 값을 변수에만 담아 요청에 쓰는 경우에 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [fast-repo-workflow](fast-repo-workflow/SKILL.md) | silent_sdk에서 저장소 작업·테스트·푸시가 느려지지 않게 하는 빠른 작업 흐름. 새 클론·대용량 파일 반복 열람·전체 테스트·쪼갠 연속 푸시를 피하는 4원칙과 푸시 전 체크리스트. | 자체 작성 (author: silent) | 미등록 |
| [free-model-check](free-model-check/SKILL.md) | 에이전트(OpenClaw, OpenCode 등)에 쓸 AI 모델을 고르거나 바꾸기 전에 사용. 무료로 답하는지와 도구 호출을 지원하는지 실제 요청으로 시험하고, 공통 규칙의 "AI 모델 선택" 순서로 비교·보고하는 절차. | 자체 작성 (author: silent) | 미등록 |
| [git-commit-push](git-commit-push/SKILL.md) | silent_sdk(또는 그 파생 저장소)에서 커밋·푸시를 요청받았을 때 사용. 작성자 설정, 여러 작업이 섞인 파일에서 일부만 커밋하는 법, 푸시 전 동기화 절차를 담음. | 자체 작성 (author: silent) | 미등록 |
| [git-sync](git-sync/SKILL.md) | /git-sync 명령의 단계별 실행 절차 묶음. git 상태 확인, 원격 최신화·병합, 충돌 해결, 푸시·CI 확인, (Muse 전용) VM 사본 최신화·스킬 대조, 결과 보고 순서로 로컬과 원격 main을 수렴시킬 때 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [github-control](github-control/SKILL.md) | GitHub를 제어할 때 접근 방법과 도구 사용 우선순위를 정하는 절차. 이슈 등록·댓글, PR 생성·리뷰·머지, Discussion 읽기·댓글, Actions 확인, 릴리스, 저장소 검색처럼 GitHub 원격 상태를 읽거나 바꿀 때 쓴다. GitHub 주소(이슈·PR·Discussion 등)를 주고 내용이 뭔지 확인해 달라는 요청도 포함한다. "깃허브에 이슈 등록해", "PR 올려줘", "CI 결과 확인해", "이 Discussion 내용 알려줘" 같은 지시에 사용한다. 로컬 저장소의 커밋·푸시만 하는 작업은 git-commit-push 스킬을 쓴다. GitHub 개념만 묻는 질문과 로컬 git 이력 조회에는 쓰지 않는다. | 자체 작성 (author: silent) | 미등록 |
| [gmail-inbox-action](gmail-inbox-action/SKILL.md) | Gmail이 연결된 에이전트가 새 메일을 받았을 때 읽고 판단해 보고하거나 조용히 넘기는 절차. GitHub 알림(PR 리뷰 요청·CI 실패·이슈 답글), 보안 경고, 이용약관 개정 안내, 개인정보 이용·제공 내역 안내를 대상으로 한다. | 자체 작성 (author: silent) | 미등록 |
| [init-dir](init-dir/SKILL.md) | silent_sdk 하위 폴더를 초기화(/init-dir)할 때 사용한다. README.md, 필요 시 AGENTS.md·.gitkeep·.gitignore(config-hygiene 연계)를 생성하고 check-dir-readme/check-references로 검증한다. | 자체 작성 (author: silent) | 미등록 |
| [mermaid-diagram](mermaid-diagram/SKILL.md) | 아키텍처·흐름·시간축 Mermaid 다이어그램을 작성해 PNG와 `mermaid.live` 링크를 함께 제공하고 렌더링 결과를 직접 검수할 때 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [messaging-ops](messaging-ops/SKILL.md) | Discord·Slack·Telegram 메시징 채널 운영 절차 묶음. 채널 백업·아카이브·회전, Discord 봇 연결·운영 장애 진단, 텔레그램 메시지 전송·수정·정리·명령 메뉴를 다룬다. | 자체 작성 (author: silent) | 미등록 |
| [network-addressing](network-addressing/SKILL.md) | 장비에 이름과 주소를 정하거나 주소 충돌·이름 해석 실패를 진단할 때 사용. hostname 원칙, AdGuard 이름 등록, DHCP 고정 예약, 방별 대역, 내부망 우선·Tailscale 보조의 순서와 판단 기준. | 자체 작성 (author: silent) | 미등록 |
| [openclaw-ops](openclaw-ops/SKILL.md) | 로컬 OpenClaw Gateway(desktop)를 점검·운영할 때 사용. Gateway·텔레그램 상태 확인, 꺼진 작업 복구, 모델·대체 모델 변경, 시험용 대화를 만들고 흔적 없이 지우는 법, 텔레그램 알림 보내기. | 자체 작성 (author: silent) | 미등록 |
| [oss-review](oss-review/SKILL.md) | 오픈소스(라이브러리, CLI, 앱, 확장, 컨테이너 이미지)나 에이전트 스킬(skills.sh)을 새로 고르거나 추천·소개·비교·도입 제안할 때, 이미 쓰는 것을 설치·업데이트·제거하기 전에 사용. 공식 여부, 인기, 유지보수 상태, 같은 이름의 다른 프로젝트, 공식 설치 방법을 확인하는 절차. | 자체 작성 (author: silent) | 미등록 |
| [reason-network-ops](reason-network-ops/SKILL.md) | Reason Network 원격 MCP/OAuth 연결, `list_team`의 `push`/`pull` tier 확인, `check_inbox`/`send_message` 점검, 회전형 `refresh_token` 보호 절차가 필요할 때 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [remote-control](remote-control/SKILL.md) | TailRemote 원격제어를 점검·복구할 때 사용. 연결은 되는데 키 입력이 안 될 때, 잠금 화면·UAC에서 입력이 막힐 때, Remote Unlock 보조 서비스를 켤 때, 호스트가 Ready가 아닐 때, 방화벽 범위를 확인할 때. 화면 확인·브라우저 조작·데스크톱 자동화 도구(skydive, Windows-MCP, OpenCLI Browser, Chrome DevTools MCP, Playwright, agent-browser, Aside 등)를 고를 때도 사용. | 자체 작성 (author: silent) | 미등록 |
| [skill-update](skill-update/SKILL.md) | 설치된 외부 스킬과 플러그인의 업데이트를 확인하고 원본으로 덮어써 적용할 때 사용. skills-lock.json·전역 락·Claude 플러그인 목록을 기준값으로 대조하고, 커스텀 스킬은 업데이트 대상에서 제외한다. "스킬 업데이트해", "스킬 최신인지 확인해" 요청에 사용. | 자체 작성 (author: silent) | 미등록 |
| [ssh-ops](ssh-ops/SKILL.md) | 장비 SSH 접속이 끊겼거나 안 될 때, SSH 경로·설정(~/.ssh/config, ProxyCommand, 심볼릭 링크)을 만들거나 고칠 때, 장비 이름이 바뀌어 접속 별칭을 등록할 때 사용. "SSH 끊겼다", "SSH 접속이 안 돼", "또 끊겼다", scp 실패 같은 보고를 받으면 장비·네트워크·권한 설정을 탓하기 전에 이 절차로 진단한다. 일반 SSH 개념 질문에는 쓰지 않는다. | 자체 작성 (author: silent) | 미등록 |
| [team-delegation](team-delegation/SKILL.md) | 지시문을 누락·왜곡 없이 다듬어 다른 에이전트에 1왕복 위임 프롬프트로 넘기고, 팀원 → 부팀장 → 팀장 → 지시자 순으로 보고를 취합·교차검증할 때 쓴다. | 자체 작성 (author: silent) | 미등록 |
| [test-method](test-method/SKILL.md) | 시험, 진단, 원인 찾기를 할 때 쓰는 절차. 후보를 세우고, 후보를 가르는 테스트를 실행해 좁히고, 원인이 확정되면 해결을 시작하고, 시험으로 바꾼 것을 원래대로 정리한 뒤 보고한다. | 자체 작성 (author: silent) | 미등록 |
| [todo](todo/SKILL.md) | silent_sdk TODO.md의 미완료 항목을 짧게 조회·추천하거나(/todo), origin/main 실근거와 대조해 완료 후보를 점검하거나(/todo sync), 완료된 Active 항목을 Completed 맨 밑으로 옮길 때 | 자체 작성 (author: silent) | 미등록 |
| [verification](verification/SKILL.md) | 보고 전 검증과 주장 사실 확인 절차 묶음. 설치·변경·문서의 실제 사용 검증과 위임·외부 에이전트 감독, AI 도구·서비스의 무료 여부·기능 주장 검증, 클론·브리지 상세 검사, 구매 부품 목록의 실제 리스팅 검증, 코드 리뷰 피드백의 대조 검증을 다룬다. | 자체 작성 (author: silent) | 미등록 |
| [windows-headless](windows-headless/SKILL.md) | 장비 작업(특히 Windows)을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행하거나, 상시 서비스·예약 작업·.bat/.ps1 래퍼를 작성·점검할 때 사용. | 자체 작성 (author: silent) | 미등록 |
