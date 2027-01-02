# AI 에이전트 문서 구조 (`docs/agent/`)

사람(`silent`님·지시자)이 에이전트 문서와 설정이 **어디에, 왜 나뉘어 있는지** 이해하기 위한 안내 문서다. 규칙 본문·도구 설정 파일은 이 폴더에 두지 않는다.

## 3분할 경계

에이전트 자산은 성격에 따라 세 곳에 나눠 둔다.

| 위치 | 분류 | 무엇을 두나 | 시작점 |
| --- | --- | --- | --- |
| `.agents/` | de-jure (업계 표준) | 다른 도구가 기본으로 탐색하는 `AGENTS.md` 로더와 `skills/<이름>/SKILL.md` | [.agents/README.md](../../.agents/README.md) |
| `.silent/` | de-facto (저장소 자체 규약 · 업계 표준 아님) | 비표준 에이전트 설정 원본: `rules/`(상세 규칙), `agents/`(Claude Code 서브에이전트), `output-styles/`(Claude Code 출력 스타일), `skills-lock.json`(adapted/external 스킬 장부), `memory/`(저장소 공용 메모리 — 정제 공용 파일만 추적, 로컬 누적은 git 제외) | [.silent/README.md](../../.silent/README.md) |
| `docs/agent/` | 사람이 읽는 설명 | 이 문서(3분할 개념·진입점 안내)만 둔다 | 이 문서 |

핵심 원칙·경계(`What`)는 루트 [AGENTS.md](../../AGENTS.md), 공통 성격(`Who`)은 루트 [SOUL.md](../../SOUL.md), 공통 정체성 사실값은 루트 [IDENTITY.md](../../IDENTITY.md), 공개 가능한 사용자 협업 선호는 [USER.md](../../USER.md), 도구·장비별 호출 규칙은 [TOOLS.md](../../TOOLS.md), 보안 정책은 [SECURITY.md](../../SECURITY.md)에 있다. 설계 근거(`Why`)는 [docs/architecture/](../../docs/architecture/README.md), 실무 가이드·템플릿은 [docs/guides/](../../docs/guides/README.md), 사람·지시자만 읽는 문서는 `docs/` 직속에 둔다.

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
- **도구 공통 진입점은 루트 `AGENTS.md` 하나다.** 핵심 라우팅 표가 `.silent/rules/README.md`·`.agents/skills/README.md`를 가리키고, 아래 상세 라우팅 표가 상황별 정본을 찾아 주므로 6개 도구(Claude Code·Codex·Gemini CLI·Cursor·Windsurf·Copilot)가 모두 같은 규칙에 도달한다. Claude Code만 `.claude/{rules,agents,output-styles}` 정션으로 `.silent/`를 자동 로딩한다.
- **루트 `skills-lock.json`과 `.silent/skills-lock.json`은 다르다.** 루트 파일은 `skills` CLI 프로젝트 설치 잠금, `.silent/skills-lock.json`은 adapted/external 스킬 장부다.
- `.agents/skills/`의 스킬 구조·목록·추가 절차는 [`.agents/README.md`](../../.agents/README.md)를 본다.
- 정션 연결, 전역(`~/`) 연동, 에이전트별 읽기·복사 방식의 전체 설계는 [AI 에이전트 워크스페이스 문서 구조](../architecture/agent-workspace-structure.md)를 본다.

## 문서 계층

| 문서 | 성격 | 역할 |
| --- | --- | --- |
| `AGENTS.md` | What · 경계 | 항상 적용되는 절대 금지·승인 경계·핵심 라우팅 |
| `SOUL.md` | Who · 페르소나 | 모든 에이전트 공통 성격·태도·판단 철학·말투 (에이전트별 `SOUL.md`·`IDENTITY.md`와 어긋나면 이 문서를 우선) |
| `IDENTITY.md` | Who · 정체성 | 루트 공통 정체성 사실값(이름·`Character`·`Vibe`·서명 `Emoji`). 행동 원칙은 `SOUL.md`, 고정값은 이 문서이며 이름은 하드코딩하지 않고 읽는 에이전트가 프로세스명 등 자신이 아는 이름으로 적용 |
| `USER.md` | Who · 사용자 | `silent`님의 공개 가능한 협업 선호만 적는다(개인정보·비밀값 금지) |
| `TOOLS.md` | How · 도구 | 도구·장비별 호출 규칙과 특이사항 |
| `SECURITY.md` | How · 보안 정책 | 취약점 비공개 제보, 비밀값 처리, 공개 저장소·권한 경계, 외부 입력 방어 요약 — 상세 기준은 [verification-and-security.md](../../.silent/rules/verification-and-security.md)·[git-and-repo.md](../../.silent/rules/git-and-repo.md) |
| `README.md` | 무엇이 있나 · 사용법 | 사람과 에이전트가 읽는 사양·구성·설치·실행 안내·목차 (규칙·금지·승인 경계는 `AGENTS.md`에 두고 여기선 링크만 건다) |
| `.silent/rules/*.md` | How · 기준 | 영역이 정해진 뒤의 상세 기준·형식·예외 |
| `.agents/skills/*/SKILL.md` | How · 순서 | 특정 업무의 시작부터 검증까지의 실행 순서 |
| `docs/architecture/*.md` | Why · 구조 | 설계 결정의 이유(Why), 시스템 구조, 프로토콜 규격 (`docs/guides/*.md`는 실무 가이드·템플릿, `docs/agent/`는 사람이 읽는 3분할 안내, `docs/` 직속은 사람·지시자만 읽는 문서) |

- **배치 규칙**: `.silent/`에는 저장소 전용 에이전트 설정 원본(`rules/`·`agents/`·`output-styles/`·`skills-lock.json`)과 저장소 공용 메모리(`memory/`)를 둔다(업계 표준 아님). `.agents/`에는 에이전트 업계 표준 위치인 `skills/`와 루트 `AGENTS.md` 로더만 둔다. 에이전트 관련 새 폴더·파일은 `.silent/`·`docs/agent/`·`docs/architecture/`·`docs/guides/`에 둔다.
- **지침서**: 루트 진입 문서(`AGENTS.md` 판단 기준·경계·라우팅, `SOUL.md` 공통 성격·태도, `IDENTITY.md` 공통 정체성 사실값, `USER.md` 사용자 협업 선호, `TOOLS.md` 도구·장비 호출 규칙, `SECURITY.md` 보안 정책), `.silent/rules/`(상세 기준), `.agents/skills/`(실행 순서)를 통틀어 부르는 말이다. 지침서 추가·수정 요청을 받으면 내용을 분석해 성격에 맞는 기록지(지침, 규칙, 스킬, 메모리)를 판단하고 추천한다. 재발방지 규칙은 메모리에만 두지 말고 지침서에 먼저 반영한다.
- **세션·채팅방 용어**: 세션·채널·요약(`compact`)·아카이브/롤오버·요약 마커의 표준어와 별칭 매핑은 [team-member-guide.md §6](../../.silent/rules/team-member-guide.md#6-세션채팅방-관리-cli-세션-무활동-ttl--롤오버--자동-요약)을 따른다.

## 상황별 문서 라우팅 (상세)

상황에 맞는 정본을 찾을 때 연다. 표에 없는 스킬은 [.agents/skills/README.md](../../.agents/skills/README.md) 전체 목록에서 찾는다. 전체 목차는 이 문서와 [llms.txt](../../llms.txt)(규칙 [.silent/rules/README.md](../../.silent/rules/README.md) · 스킬 [.agents/skills/README.md](../../.agents/skills/README.md) · 구조 [docs/architecture/README.md](../architecture/README.md) · 도구 [tools/README.md](../../tools/README.md))에서 찾는다.

| 상황 | 문서 |
| --- | --- |
| 공통 성격·태도·말투 기준 확인 시 | [SOUL.md](../../SOUL.md) |
| 공통 정체성(이름·`Character`·`Vibe`·서명 `Emoji`) 확인 시 | [IDENTITY.md](../../IDENTITY.md) |
| 사용자 협업 선호·소통 방식 확인 시 | [USER.md](../../USER.md) |
| 도구·장비 호출 규칙·특이사항 확인 시 | [TOOLS.md](../../TOOLS.md) |
| 보안 정책·취약점 제보·비밀값 처리·권한 경계 확인 시 | [SECURITY.md](../../SECURITY.md) |
| 처음 합류해 시작점·정본 레지스트리(`config/`)·슬래시 명령/훅·PR 흐름 확인 시 | [quickstart.md](../guides/quickstart.md) |
| 보고·선택지·답변 범위·상태 변경 계획/승인·시각화·글쓰기·오픈소스 소개 전 | [reporting-and-writing.md](../../.silent/rules/reporting-and-writing.md) |
| 답변 목록·명령·선택지 전달 형식과 문서 리팩토링 파일럿 절차 확인 시 | [answer-scope-first](../../.agents/skills/answer-scope-first/SKILL.md) |
| 답변·설계·보고·PR 요약을 스스로 반박 검증(`/crash-out`)할 때 | [crash-out](../../.agents/skills/crash-out/SKILL.md) |
| CLI 팀원 협업·응답·브랜치 격리 시 | [team-member-guide.md](../../.silent/rules/team-member-guide.md) |
| `Pickle` 전용 규칙(역할·보고·실행 환경·구성원 피클 협업) 확인 시 | [pickle.md](../../.silent/rules/agents/pickle.md) |
| `Muse` 전용 규칙(VM 동기화·채널) 확인 시 | [muse.md](../../.silent/rules/agents/muse.md) |
| 다중 에이전트 보고 취합·교차검증 시 | [team-delegation](../../.agents/skills/team-delegation/SKILL.md) |
| 문서 통합·폴더화·분리 리팩토링 전 | [doc-refactor](../../.agents/skills/doc-refactor/SKILL.md) |
| `silent_sdk` 하위 폴더 초기화(`/init-dir`) 시 | [init-dir](../../.agents/skills/init-dir/SKILL.md) |
| Mermaid 다이어그램 작성·PNG·`mermaid.live` 링크 제공 시 | [mermaid-diagram](../../.agents/skills/mermaid-diagram/SKILL.md) |
| TUI 설계·목업·구현·검토 시 | [tui-design](../../.agents/skills/tui-design/SKILL.md) |
| `silent_sdk` TODO.md 조회·완료 후보 점검·정리(`/todo`) 시 | [todo](../../.agents/skills/todo/SKILL.md) |
| 저장소 공용 메모리(`.silent/memory/`) 조회·기록·정리 시 | [.silent/memory/README.md](../../.silent/memory/README.md) |
| 커밋·푸시·브랜치·CI·파일명·파생 프로젝트 작업 전 | [git-and-repo.md](../../.silent/rules/git-and-repo.md) |
| 커밋·푸시 실행 시 | [git-commit-push](../../.agents/skills/git-commit-push/SKILL.md) |
| `/git-sync`로 로컬·원격 `main` 수렴(원격 최신화·병합·푸시·CI 확인) 시 | [git-sync](../../.agents/skills/git-sync/SKILL.md) |
| 커밋 전 로컬 검사 활성화·훅 안내 | [.githooks/README.md](../../.githooks/README.md) (`git config core.hooksPath .githooks`) |
| GitHub 이슈·PR·Actions 조회·등록 시 | [github-control](../../.agents/skills/github-control/SKILL.md), [pr](../../.agents/skills/pr/SKILL.md) |
| 브랜치·PR 변경 코드 리뷰(Standards·Spec) 시 | [code-review](../../.agents/skills/code-review/SKILL.md) |
| `static-checks` CI 실패 진단 시 | [ci-debug](../../.agents/skills/ci-debug/SKILL.md) |
| 코드·설정·호스트명·주석·로그(`logfmt`)·`.ps1`/`.bat` 수정 전 | [coding-and-logging.md](../../.silent/rules/coding-and-logging.md) |
| 새 설정·상태 파일(`config.json`·`state.json`) 생성 시 | [config-hygiene](../../.agents/skills/config-hygiene/SKILL.md) |
| `.env`·비밀값 주입 코드 작성 시 | [dotenv-secret](../../.agents/skills/dotenv-secret/SKILL.md) |
| 국내 법령·규제 검토 시 | [legal-reference.md](../../.silent/rules/legal-reference.md) |
| 검증·진단·보안·비밀값 사용·OSS 점검 전 | [verification-and-security.md](../../.silent/rules/verification-and-security.md) |
| 보고 전 최종 검증 묶음 실행 시 | [verification](../../.agents/skills/verification/SKILL.md) |
| 테스트 설계 시 | [test-method](../../.agents/skills/test-method/SKILL.md) |
| 테스트 우선(TDD)으로 기능 구현·버그 수정 시 | [tdd](../../.agents/skills/tdd/SKILL.md) |
| 오픈소스 검토 시 | [oss-review](../../.agents/skills/oss-review/SKILL.md) |
| 원격 장비 작업·AI 모델 선정·장비 셋업·`README` 구조 변경 전 | [device-and-setup.md](../../.silent/rules/device-and-setup.md) |
| 창·포커스 없는 백그라운드 실행 전 (Windows 전용 절차 포함) | [windows-headless](../../.agents/skills/windows-headless/SKILL.md) |
| 무료 모델 점검 시 | [free-model-check](../../.agents/skills/free-model-check/SKILL.md) |
| Discord 봇 운영·점검 시 | [messaging-ops](../../.agents/skills/messaging-ops/SKILL.md) |
| Home Assistant 작업 시 | [home-assistant](../../.agents/skills/home-assistant/SKILL.md) |
| OpenClaw 운영 시 | [openclaw-ops](../../.agents/skills/openclaw-ops/SKILL.md) |
| 원격제어(TailRemote) 연결·키 입력·잠금 화면 문제 시 | [remote-control](../../.agents/skills/remote-control/SKILL.md) |
| 데스크톱 채팅 앱(Pickle·Muse·카카오톡) UI 자동화 MCP로 읽기·전송 시 | [control-chat-ui](../../.agents/skills/control-chat-ui/SKILL.md) |
| NAS 서비스 신설·이전, Synology DSM 일상 조작·장애 진단 시 | [nas-ops](../../.agents/skills/nas-ops/SKILL.md) |
| 장비 이름·주소 지정·주소 충돌 진단 시 | [network-addressing](../../.agents/skills/network-addressing/SKILL.md) |
| SSH 접속 끊김·진단·복구 시 (Muse VM 접속 기준) | [ssh-ops](../../.agents/skills/ssh-ops/SKILL.md) |
| Tailscale 계정·초대·기기 등록·콘솔 상태 확인 시 | [tailscale.md](../../.silent/rules/tailscale.md) |
| 장비 셋업 모듈 추가·수정, 새 장비 등록 시 (Windows `setup-*.ps1` 작성 포함) | [device-setup](../../.agents/skills/device-setup/SKILL.md) |
| 새 스킬 작성 시 | [skill-creator](../../.agents/skills/skill-creator/SKILL.md) |

## 지침·규칙·스킬 상하관계

루트 진입 문서 `지침(AGENTS.md·SOUL.md·IDENTITY.md·USER.md·TOOLS.md·SECURITY.md)` 아래 `규칙(.silent/rules/)`과 `스킬(.agents/skills/)`이 병렬로 놓인다. 지침 라우팅 표가 상황에 맞는 규칙과 작업용 스킬을 각각 가리키며, 스킬은 특정 규칙 하나에만 종속되지 않고 여러 규칙의 제약을 동시에 받는다.

충돌 시 우선순위와 "가능한데 미확인으로 끝난" 문제의 진단 기준은 [verification-and-security.md §6](../../.silent/rules/verification-and-security.md#6-규칙-기록-판단-및-상주-프로세스-수명)에, 문서 계층 정의와 공통 성격·정체성·사용자·도구·보안 기준은 [AGENTS.md](../../AGENTS.md)·[SOUL.md](../../SOUL.md)·[IDENTITY.md](../../IDENTITY.md)·[USER.md](../../USER.md)·[TOOLS.md](../../TOOLS.md)·[SECURITY.md](../../SECURITY.md)·이 문서에 있다.

```mermaid
flowchart TB
    G["지침 (AGENTS.md · SOUL.md · IDENTITY.md · USER.md · TOOLS.md · SECURITY.md)<br/>최상위 라우팅 · 전역 불변 원칙"]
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

## 지침 3계층 (대전제 → 하위 AGENTS.md 계약 → 스킬 요리법)

지침을 어디에 두고 얼마나 자세히 쓸지 가르는 분류다. [agent-workspace-structure.md](../architecture/agent-workspace-structure.md)의 "3계층 구조"(사용자 전역 → 프로젝트 루트 → 서브디렉토리)와는 다른 분류다. 강제력 순서는 기존 그대로 `지침(루트 진입 문서) > 규칙(.silent/rules/) > 스킬(.agents/skills/)`([verification-and-security.md §6](../../.silent/rules/verification-and-security.md#6-규칙-기록-판단-및-상주-프로세스-수명))이고, 하위 `AGENTS.md`는 상위 `AGENTS.md`·규칙을 덮지 않고 구체화만 한다.

```mermaid
flowchart TB
    T1["1. 대전제 (Tier 1) — 루트 AGENTS.md · .silent/rules/<br/>모든 폴더·에이전트에 적용되는 불변 원칙 (규칙당 1~2줄)"]
    T2["2. 하위 AGENTS.md 계약 (Tier 2) — 폴더/AGENTS.md<br/>그 폴더 전용: 모듈 경계 · 필드 보존·마스킹 · 이름 규칙 · 테스트 명령 · 함정"]
    T3["3. 스킬 요리법 (Tier 3) — .agents/skills/스킬/SKILL.md<br/>반복 실행 순서 · 명령 · 템플릿"]
    T1 -->|상위 링크 1줄| T2
    T2 -->|규칙은 링크, 절차만| T3
```

- **1. 대전제 (Tier 1, 루트 `AGENTS.md`·`.silent/rules/`)**: 모든 폴더·에이전트에 적용되는 불변 원칙만 규칙당 1~2줄씩 둔다. 폴더별 예외·파일 나열·반복 절차는 두지 않는다.
- **2. 하위 `AGENTS.md` 계약 (Tier 2, `<폴더>/AGENTS.md`)**: 그 폴더에만 해당하는 모듈 경계·필드 보존·마스킹·이름 규칙·테스트 명령·알려진 함정을 적는다. 공통 원칙은 다시 적지 않고 첫 줄에 상위 `AGENTS.md` 링크 1줄로 잇는다. 20~80줄을 권장한다.
- **3. 스킬 요리법 (Tier 3, `.agents/skills/<이름>/SKILL.md` + `references/`·`steps/`)**: 반복 실행 순서·명령·템플릿을 둔다. 규칙을 다시 적지 않고 링크한다. 도구를 쓰는 `custom` 스킬은 frontmatter 직후에 작성일·기준 도구 버전·검증 환경을 적는다.

## 규칙 목록

규칙 파일과 주제 목록은 [.silent/rules/README.md](../../.silent/rules/README.md)가 단일 정본이다.

## 스킬 목록

스킬별 쓰는 때·출처·라이선스 표는 [`.agents/skills/README.md`](../../.agents/skills/README.md)가 단일 정본이고, `.agents/` 구조·새 스킬 추가 안내는 [`.agents/README.md`](../../.agents/README.md)에 있다.

## 관련 문서

- [`.silent/README.md`](../../.silent/README.md) — 규칙·서브에이전트(`.silent/agents/docs-reviewer.md`)·출력 스타일(`.silent/output-styles/silent-report.md`)·공용 메모리(`.silent/memory/`)·`skills-lock.json` 구성
- [`.agents/README.md`](../../.agents/README.md) — 표준 위치 진입점
- [agent-workspace-structure.md](../architecture/agent-workspace-structure.md) — 3계층 구조·도구별 로딩 설계
