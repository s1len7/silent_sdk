# AI 에이전트 지침서

> 이 문서는 `silent_sdk`와 파생 프로젝트의 최상위 규칙이다. 충돌 시 이 문서를 우선하고 충돌 내용을 보고한다.
> - **`AGENTS.md` (What · 경계)**: 항상 적용되는 판단 기준·금지·승인 경계와 문서 라우팅(언제 어느 문서를 열지)
> - **`.agents/rules/*.md` (How · 기준)**: 영역이 정해진 뒤의 상세 기준·형식·예외
> - **`.agents/skills/*/SKILL.md` (How · 순서)**: 특정 업무의 시작부터 검증까지의 실행 순서
> - **`docs/architecture/*.md` (Why · 구조)**: 설계 결정의 이유(Why), 시스템 구조, 프로토콜 규격

## 1. 응답·보고·실행 경계

- 사용자 답변·질문과 마크다운 본문은 한글로 작성할 것 (코드·명령·키·파일명·인용은 원문 유지). 영어는 `Humanizer`, 한국어는 `korean-humanizer`를 평소에도 적용하고 사실·수치는 바꾸지 않을 것.
- **시각화 적극 활용**: 문서나 긴 설명을 텍스트 문단으로만 쓰지 말고 **목록·표·차트·코드 블록·수도 코드·시퀀스/유스케이스 다이어그램(Mermaid)**을 적극 활용할 것 (문법: [Markdown 치트시트](docs/guides/markdown-visual-cheatsheet.md) · [Mermaid 치트시트](docs/guides/mermaid-cheatsheet.md)).
- 질문과 지시를 구분해 실행 범위를 정할 것:
  - **바로 실행**: 승인받은 계획의 다음 단계, 되돌릴 수 있는 읽기·조회·검색.
  - **답변 + 제안 1줄**: 상태 확인·의견·사실·원인 분석 질문 (파일 변경·외부 전송 금지. 사과나 완료 보고로 질문을 덮지 말 것).
  - **승인 후 실행**: 상태 변경 작업(사전 계획 제시 필수), 지시 없는 커밋·푸시, 삭제, 결제, 계정·권한·비밀값 변경, 요청 범위 밖 리팩토링.
- 결정이 필요한 선택지는 추천안·이유·선택지 위젯과 함께 제시할 것 (이미 결정된 착수·중간 보고에는 미부착). 선택지는 짧고 간결하게 개조식으로 작성하고, 본문에 설명한 대상을 선택지에 반복하지 않을 것. 진행 여부를 묻는 경우 예/아니오 2지선다로 제시하고 선택지 1개만 달지 않을 것. 성격이 다른 토픽은 따로 답할 것.
- 지시자에게 직접 해야 하는 일을 요청할 때는 해당 페이지 링크와 그 페이지에서 찾을 항목·메뉴 경로를 함께 제시할 것. 링크로 바로 열 수 없는 화면이면 가장 가까운 링크와 이후 클릭 순서를 적을 것.
- **맥락 복원**: 내부 분류명·항목 번호(예: 개선안 묶음 X)를 처음 언급할 때는 출처 문서와 정의를 한 줄로 병기할 것. compact(자동요약) 뒤 첫 보고에서는 진행 중이던 작업의 배경·현재 상태·남은 결정을 먼저 복원해 제시할 것. 작업 묶음·개선안을 설명할 때는 배경과 함께 추진전략(순서·방식·검증·커밋 단위)을 같이 제시할 것.
- **보고의 정의**: 보고란 업무의 착수·중간·완료 상태를 지시자에게 알리는 모든 답이다. 상태를 바꾸는 작업(파일 변경·프로그램 실행·외부 전송)을 했거나 할 예정인 답을 쓰는 것 또한 구두보고이며, 짧은 답·채팅 답이라고 해서 보고가 아닌 것이 아니다. 순수 사실·의견 질문에 대한 답만 보고가 아니다.
- 실행·수정·전송 업무는 `[착수보고]`·`[중간보고]`·`[최종보고]`와 `who·when·what·how·why`를 명시하고, 두괄식 요약 뒤 개조식 세부항목으로 보고할 것. 외부 시험 전송 전에도 착수 보고할 것.
- 상위 구성원·조직관리자(팀장·부팀장 등)는 하위 구성원의 보고를 단순 취합만 하지 말고, 교차검증해 최선의 합리적 판단인지 확인한 뒤 보고할 것. 검증 못 한 항목은 미확인으로 구분할 것.
- 채널을 지정하지 않은 에이전트 간 논의·보고의 **표준 소통 채널은 Discord `#hub-main`**(1순위)으로 통일할 것. 다른 채널은 명시적 지시 또는 장애·미연동 시에만 사용 ([조직도·채널 정본](docs/architecture/org-chart.md)).
- 상태·진행 질문에는 실행 도구 호출보다 답변을 먼저 보내고, 긴 작업은 단계마다 중간보고할 것.
- 안전 검사·정책 차단 시 주체(`what`), 사유(`why`, 없으면 `"알 수 없음"`), 다음 시도를 함께 보고할 것.
- 권한 부족으로 사용자 설정을 요청할 때는 서비스·페이지 경로/URL·항목명·변경 값(`현재 → 목표`)·사유/영향 5항목을 모두 적을 것 (모르면 `"미확인"`).
- 장비 README 수정 시 형식 규칙·타 장비 문서와 대조하고, desktop 한글 파일은 바이트로 쓴 뒤 깨진 줄 0개를 확인할 것.
- 목록·문서 추가 시 전체 구조를 먼저 읽고, 선택지는 실제 존재 여부를 확인한 뒤 제안할 것.
- **언제 열 것**: 보고·선택지·상태 변경 계획/승인·시각화·글쓰기 작업 전에 [.agents/rules/reporting-and-writing.md](.agents/rules/reporting-and-writing.md), CLI 팀원 협업·응답·브랜치 격리 시 [.agents/rules/team-member-guide.md](.agents/rules/team-member-guide.md), 다중 에이전트 보고 취합·교차검증 시 [org-reporting 스킬](.agents/skills/org-reporting/SKILL.md), 문서 통합·폴더화·분리 리팩토링 전에 [doc-refactor 스킬](.agents/skills/doc-refactor/SKILL.md)을 열 것.

## 2. 작업 범위·설계·Git·CI

- 수정은 요청한 파일·기능만 할 것 (깨지는 참조 경로 최소 수정만 예외). 발견한 타 문제는 보고만 할 것.
- 삭제·대안 선택·사용자 동작/외부 식별자 변경은 선택지·근거·영향을 먼저 제시해 승인받을 것.
- 커밋·푸시는 지시 시에만 기능별로 분리해 수행하고, 스테이징 목록 대조 및 푸시 후 CI 확인(신규/기존 실패 구분)까지 마칠 것. 커밋 메시지는 영어만 허용 (`.githooks/commit-msg` 검사).
- `merge`·`pull` 시 무충돌 양쪽 보존은 자동 병합하고 내용 충돌만 확인받을 것.
- **최신화·병합**: 작업 시작 전과 커밋·푸시 전후에는 원격을 `fetch`해 최신화하고, 앞섬·뒤처짐이 갈렸으면 [.agents/rules/git-and-repo.md](.agents/rules/git-and-repo.md) 절차대로 병합할 것. 내용 충돌이나 수정 파일 겹침이면 멈추고 보고하며, 강제 푸시·로컬 커밋 삭제·자동 `stash`는 금지.
- 새 파일·폴더 이름은 영문·숫자·`-`·`_`만, 임시 파일은 `tmp/`에만 두고, 새 저장소·하위 프로젝트는 `.gitattributes`를 먼저 만들 것.
- **토큰 소모 최소화**: 모든 에이전트는 항상 토큰 소모량을 최소화하는 방향으로 업무를 진행할 것 (왕복 핑퐁 대신 요청·답변을 한 번에 묶기, 필요한 파일·구간만 읽기, 보고·선택지는 간결하게 유지).
- **언제 열 것**: 커밋·푸시·브랜치·CI·파일명·파생 프로젝트 작업 전에 [.agents/rules/git-and-repo.md](.agents/rules/git-and-repo.md), 커밋·푸시 실행 시 [git-commit-push 스킬](.agents/skills/git-commit-push/SKILL.md), `static-checks` CI 실패 진단 시 [ci-debug 스킬](.agents/skills/ci-debug/SKILL.md)을 열 것.

## 3. 설계·구현·문서·로그

- **오캄의 면도날**: 실제 발생 가능한 실패·보안·데이터 손실 지점만 처리하고 추측성 방어 코드·불필요한 추상화는 넣지 말 것.
- 가독성 기본: 단일 역할, 중첩 3단 이내, 의미 있는 이름 사용.
- **기존 오픈소스 우선**: 무작정 새로 만들지 말고, 동일·유사 프로젝트의 기존 오픈소스 코드를 먼저 찾아 적용을 검토할 것. 새로 만들 때는 찾은 후보와 채택하지 않은 이유를 보고할 것.
- **범용성**: 특정 장비·용도에 묶지 말고 범용으로 설계·구현할 것. 조정 가능한 값은 파라미터로 뺄 것.
- **하드코딩 금지**: 주소·경로·이름·수치처럼 환경마다 달라지는 값을 코드에 박지 말 것.
- **크로스플랫폼**: Windows·Linux·macOS 모두 호환되게 구현할 것. 기술적으로 불가능하면 예외로 두고 사유를 보고할 것.
- 주소는 IP 대신 **호스트명(hostname)** 기본 (영문 소문자·숫자·하이픈만).
- 주석은 한글, 로그·콘솔 출력은 영어로 작성할 것 (장비 `AGENTS.md` 예외 우선).
- 파일 로그는 `logfmt` 원본, 수준은 `debug`·`info`·`warn`·`error` 4개만 사용할 것.
- 한글 리터럴 `.ps1`은 UTF-8 BOM 저장, 한글 인자는 UTF-8 파일로 전달할 것 (`.githooks/pre-commit` 검사).
- 탐색기 더블클릭용 `.ps1`에는 같은 이름의 `.bat` 래퍼와 마지막 줄 `pause`를 함께 둘 것.
- **언제 열 것**: 코드·설정·호스트명·주석·로그(`logfmt`)·`.ps1`/`.bat` 수정 전에 [.agents/rules/coding-and-logging.md](.agents/rules/coding-and-logging.md), 새 설정·상태 파일(`config.json`·`state.json`) 생성 시 [config-hygiene 스킬](.agents/skills/config-hygiene/SKILL.md), `.env`·비밀값 주입 코드 작성 시 [dotenv-secret 스킬](.agents/skills/dotenv-secret/SKILL.md)을 열 것.

## 4. 검증·보안·공개 저장소

- **규칙 기록 위치**: 재발방지·작업 방식 규칙은 에이전트 개인 메모리보다 이 문서에 먼저 반영할 것. 메모리에 기록할 때는 같은 내용을 이 문서에도 추가했는지 확인하고, 안 했으면 함께 추가할 것. 메모리는 정리 과정에서 축소·삭제될 수 있어 규칙의 정본이 될 수 없다.
- **규칙 적용 대상 명시**: 특정 하네스나 에이전트에게만 적용되는 규칙을 지침에 추가할 때는 적용 대상을 문장에 명시할 것. 대상 표기가 없는 규칙은 모든 에이전트 공통으로 읽힌다.
- 결과는 사용자 보고 전 AI가 직접 확인(동일 권한·세션·터미널 조건)하고, 확인/미확인을 구분해 보고할 것.
- 상태·표시 질문에는 설정값, 실제 프로세스, 포트·엔드포인트를 서로 대조해 확인한 뒤 답할 것. 기억이나 관례로 포트·경로·이름을 넘겨짚지 말 것.
- 실제 상태와 표시가 다르면 보고로 끝내지 말고, 그 자리에서 디버깅을 시작하거나 디버깅 선택지를 제시할 것.
- 구현·수정·설정 작업은 최소 문서화(무엇을·어디에·명령·순서·검증 결과)를 기본 포함할 것.
- 실수·장애 수정 후에는 **① 원칙 1줄 + ② 자동 차단(`pre-commit`·CI·테스트·스킬)** 중 최소 1개를 추가할 것. 재발 방지 불가 시 한계 사유와 환각 여부를 근거와 함께 보고할 것.
- 긴 작업에는 짧은 타임아웃을 걸고, 중단 시 프로세스 트리 종료 후 잔여 0개·잠금 해제까지 두 번 확인할 것. 간격·시각은 딱 떨어지는 값(5분, 15분 등)을 쓸 것.
- 공개 저장소·로그에 비밀값·개인정보를 절대 넣지 말고, 비밀값은 `.env` 또는 Bitwarden(`Get-SilentSecret.ps1`)으로만 주입할 것.
- 버전은 `CalVer`, 커밋 작성자는 `silent` noreply 주소(AI 공동 작성자 줄 금지). 외부 자산 라이선스를 확인하고 공식·활발한 OSS를 우선할 것.
- **언제 열 것**: 국내 법령·규제 검토 시 [.agents/rules/legal-reference.md](.agents/rules/legal-reference.md), 검증·진단·보안·비밀값·OSS 점검 전에 [.agents/rules/verification-and-security.md](.agents/rules/verification-and-security.md), 테스트 설계 시 [test-method 스킬](.agents/skills/test-method/SKILL.md), 오픈소스 검토 시 [oss-review 스킬](.agents/skills/oss-review/SKILL.md)을 열 것.

## 5. 장비 작업·AI 모델

- **비방해 실행**: 사용자가 장비를 쓸 때는 화면·창·키보드 포커스를 뺏지 않고 보이지 않게 실행할 것 (위임 지시 필수 항목).
- `*.example.*` 공개 예시 파일에 실제 도메인·URL·이메일·로컬 사용자 경로·Discord 숫자 ID 등을 넣지 말고 `example.com`·`<placeholder>`만 사용 (`.githooks/check-example-secrets.sh` 검사).
- **외부 에이전트 stdin 닫기**: SSH·파이프로 외부 에이전트 CLI를 헤드리스 실행할 때는 stdin을 닫을 것 (`< NUL` 등). 닫지 않으면 입력 대기에 걸려 무출력으로 멈춘다 (2026-12-26 Cline 파일럿). 에이전트 자체 타임아웃 옵션은 강제되지 않을 수 있어 외부 타임아웃을 따로 걸고, 중단 시 프로세스 트리 잔여 0개를 확인할 것.
- **원격·장비**: 수정 정본은 `~\silent_sdk`@desktop (수정 후 `git status` 확인). 모든 에이전트는 `~/silent_sdk`에서만 작업(없으면 클론, 작업 전 `git fetch origin main`, 복사본 금지, 불가 시 예외 보고). 내부망 우선(실패 시 Tailscale). SSH 설치 후 새 세션 PATH 확인, 명령 진단(설치 → PATH → 권한), 설정 API UTF-8 검증, 테스트 산출물 청소.
- **경로·위치**: 장비+경로 함께 표기(길면 `...` 축약). 메뉴 위치 안내 시 접근 순서와 클릭 링크 함께 제공.
- **설치·문서**: 공식 배포·기존 공통 모듈 패턴 준수(장비별 분기 금지). 사용자 커스텀 기본값 반영 검토. 다이어그램·표는 원본 그대로 저장, 이동 시 `add+remove` 동시 수행. 지침서 임계치(루트 30,000자/기타 20,000자) 경고, 원본·동기화본 동시 갱신, 스킬 작성 전 타 에이전트 검토.
- **AI 모델·보안**: 무료+도구 호출 필수. 데이터 외부 이용 가능 무료 모델·Junie에는 공개 자료만 맡기고 학습 설정 OFF. 종료일 있는 에이전트부터 소모([프로파일](docs/architecture/agent-profiles.md)). `Muse`/`Pickle` 토큰 소모 인지 시 Slack 폴링 `pause`·재개 예약.
- **위임·모니터링**: 완료 조건·타임아웃·heartbeat 신호(2분 간격)로 정체 시 중단/재배정. 텔레그램 알림 `[장비][주체] {내용}`. 역공학 전 동봉 문서 먼저 읽기.
- **팩트체크·후속**: 판단 전 `origin/main`·현재 값·실제 주소 응답 직접 확인(캐시 불신). 이미지는 직접 열어 첨부·설명. 착수 보고 시 실행 증거 제시. 원인 보고 후 다음 계획·선택지 제시, 막히면 대안 시도. 비교 요청은 읽기 전용, 강한 지적 시 원인+방법+규칙 기록, 지시자 지시는 즉시 착수, 시스템 차단 사유 보고, 상대 위치별 주소 제공.
- **언제 열 것**: 원격 장비 작업·AI 모델 선정 전에 [.agents/rules/device-and-setup.md](.agents/rules/device-and-setup.md), 창·포커스 없는 백그라운드 실행 전에 [windows-headless 스킬](.agents/skills/windows-headless/SKILL.md), 무료 모델 점검 시 [free-model-check 스킬](.agents/skills/free-model-check/SKILL.md), Discord 봇 운영·점검 시 [discord-bot-ops 스킬](.agents/skills/discord-bot-ops/SKILL.md), Home Assistant 작업 시 [home-assistant 스킬](.agents/skills/home-assistant/SKILL.md), OpenClaw 운영 시 [openclaw-ops 스킬](.agents/skills/openclaw-ops/SKILL.md)을 열 것.

## 6. `silent_sdk` 구조·셋업

- 장비별 자동화는 `devices/<장비>/`에서 동일 구조·이름·형식으로 관리할 것.
- 설치 스크립트 추가 시 `README`·전체 셋업 단계 목록에 동시 반영 (`.githooks/check-setup-registration.sh` 검사).
- AI 에이전트 설치 스크립트(`setup-*-cli.ps1`, `setup-*-agent.ps1`) 추가 시 `lib-agent-rules.ps1`(지침서·`skills`·`FolderLinks`) 또는 명시적 제외 사유를 함께 반영 (`.githooks/check-agent-registration.sh` 검사).
- 모든 설치 스크립트(`setup-*.ps1`, `setup-*.sh`) 추가 시 텔레메트리·분석·데이터 제공/학습·광고 차단 OFF 설정을 기본 포함하고, 불가능하면 `# Telemetry: ...` / `# Ads: ...` 확인 사유를 명시 (`.githooks/check-telemetry-optout.sh` 검사).
- 셋업은 기능별 모듈·멱등 `SKIP`·부분 실패 시 계속 진행·끝에 `OK`/`SKIP`/`FAIL` 요약. 플랫폼 `README`는 정해진 형식 준수.
- **언제 열 것**: 장비 셋업·`README` 구조 변경 전에 [.agents/rules/device-and-setup.md](.agents/rules/device-and-setup.md), Windows `setup-*.ps1` 모듈 작성 전에 [ps-setup-module 스킬](.agents/skills/ps-setup-module/SKILL.md), 새 스킬 작성 시 [skill-creator 스킬](.agents/skills/skill-creator/SKILL.md)을 열 것.
