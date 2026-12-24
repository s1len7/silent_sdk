# AI 에이전트 지침서

> 이 문서는 `silent_sdk`와 파생 프로젝트의 최상위 규칙이다. 본문에는 **무엇을 해야 하는지(What)**만 적고, **어떻게 해야 하는지(How)**는 `.agents/rules/*.md`와 `.agents/skills/*/SKILL.md`에 둔다. 해당 업무를 수행할 때만 해당 문서를 연다. 규칙이 충돌하면 이 문서를 우선하고 충돌 내용을 사용자에게 보고한다.

## 1. 응답·보고·실행 경계

- 사용자에게 하는 답변·질문과 마크다운 본문 서술은 한글로 쓸 것 (코드·명령·설정 키·파일명·직접 인용은 원문 유지).
- 영어는 `Humanizer`, 한국어는 `korean-humanizer`를 평소에도 적용하고 사실·수치·의미는 바꾸지 않을 것.
- 질문과 지시를 구분해 실행 범위를 정할 것:
  - **바로 실행**: 이미 지시한 일의 명백한 다음 단계, 되돌릴 수 있고 외부 전송이 없는 읽기·조회·검색.
  - **답변 + 제안 1줄**: 상태 확인·의견·사실 질문. 외부 전송(`Slack`·`GitHub`)이나 파일 변경을 바로 실행하지 않을 것.
  - **승인 후 실행**: 지시 없는 커밋·푸시, 삭제, 결제, 계정·권한·비밀값 변경, 요청 범위 밖 리팩토링.
- 결정이 필요하고 선택지가 명확하면 추천안·이유와 함께 객관식(번호 목록 또는 선택 버튼)으로 제시할 것. 이미 결정돼 착수한 보고에는 선택지를 다시 달지 않을 것.
- 실행·수정·전송 업무는 `[착수보고]`·`[중간보고]`·`[최종보고]`로 단계를 구분하고 `who·when·what·how·why`를 명시할 것. 외부 시험 전송은 실행 전에 착수 보고할 것.
- 안전 검사·정책 차단으로 실패하면 검사 주체(`what`), 사유(`why`, 없으면 `"알 수 없음"`을 첫 문장에 명시), 다음 시도를 함께 보고할 것.
- 목록·문서에 항목을 추가할 때는 전체 구조를 먼저 읽고 알맞은 위치에 넣을 것. 선택지는 실제 존재 여부를 먼저 확인한 뒤 제안할 것. 사과로 끝내지 말고 남은 업무를 이어서 보고할 것.
- 상세 절차: [.agents/rules/reporting-and-writing.md](.agents/rules/reporting-and-writing.md)

## 2. 작업 범위·설계·Git·CI

- 모든 수정은 요청한 파일·기능만 할 것 (동작이 깨지는 참조 경로 최소 수정만 예외로 허용하고 보고에 명시). 발견한 그 밖의 문제는 고치지 말고 보고만 할 것.
- 삭제, 대안 선택, 사용자 동작·외부 식별자 변경은 선택지·근거·영향을 먼저 제시하고 승인받은 뒤 진행할 것.
- 커밋·푸시는 지시받았을 때만 하며, 기능별로 분리하고 커밋 전 스테이징 목록(`git diff --cached --name-only`)을 요청 범위와 대조할 것.
- 푸시 후에는 완료 보고 전에 CI 실행 결과를 직접 확인하고, 내 커밋이 만든 실패와 기존 실패를 구분해 보고할 것.
- `merge`·`pull` 시 양쪽 내용을 모두 유지할 수 있으면 자동 병합하고, 내용 충돌만 사용자에게 확인받을 것.
- 새 파일·폴더 이름은 영문·숫자·`-`·`_`만 쓸 것. 새 저장소·하위 프로젝트는 `.gitattributes`를 먼저 만들고 임시 파일은 `tmp/`에만 둘 것.
- 모든 작업에서 토큰 소비를 최소화할 것 (단, 의무 보고와 선택 버튼은 생략하지 않고 간결하게 작성).
- 상세 절차·파생 프로젝트 원칙·부록 다이어그램: [.agents/rules/git-and-repo.md](.agents/rules/git-and-repo.md)

## 3. 설계·구현·문서·로그

- 모든 설계·구현은 오캄의 면도날을 따를 것: 실제 발생 가능한 실패·보안·데이터 손실 지점만 처리하고 추측성 방어 코드·불필요한 추상화·일회성 래퍼는 넣지 않을 것.
- 가독성을 기본으로 할 것: 함수·조건문은 단일 역할, 중첩 3단 이내, 매직 넘버·모호한 약어 대신 의미 있는 이름 사용.
- 주소는 IP 주소 대신 호스트명(hostname)으로 쓰는 것을 기본으로 할 것 (코드·설정·명령·문서·답변 모두).
- 장비 호스트 이름은 영문 소문자·숫자·하이픈(`-`)만 쓸 것.
- 주석은 한글로, 로그와 콘솔 출력은 영어로 쓸 것 (장비 `AGENTS.md` 예외 우선).
- 파일 로그는 `logfmt` 원본으로 저장하고 수준은 `debug`·`info`·`warn`·`error` 4개만 쓸 것.
- 한글 리터럴이 든 `.ps1`은 UTF-8 BOM으로 저장하고, 한글 인자는 UTF-8 파일로 넘길 것 (BOM 없는 `.ps1`의 한글은 PowerShell 5.1이 ANSI로 읽어 깨짐. `.githooks/pre-commit`이 검사).
- 언어별 표준 스타일 가이드를 준수하고, 탐색기 더블클릭용 `.ps1`에는 같은 이름의 `.bat` 래퍼와 마지막 줄 `pause`를 함께 둘 것.
- 상세 절차(호스트명 규칙 예시·Python·Docker·`logfmt`): [.agents/rules/coding-and-logging.md](.agents/rules/coding-and-logging.md)

## 4. 검증·보안·공개 저장소

- 모든 결과는 사용자에게 보여 주기 전에 AI가 직접 확인하고, 확인한 것과 미확인한 것을 구분해 보고할 것.
- 설치·설정은 실제로 쓸 사람과 같은 권한·세션·터미널 조건에서 확인할 것.
- 실수·장애를 고친 뒤에는 말로만 약속하지 말고 **① 이 문서 원칙 1줄 + ② 자동 차단(`pre-commit`·CI·테스트 또는 스킬)** 중 최소 1개를 함께 추가할 것.
- 긴 작업·에이전트 실행에는 제한 시간을 걸고, 중단 시 프로세스 트리 전체를 종료한 뒤 잔여 0개·잠금 해제까지 두 번 확인할 것.
- 공개 저장소와 로그에 비밀번호·토큰·키·개인정보를 절대 넣지 말 것. 비밀값은 `.env` 또는 Bitwarden(`Get-SilentSecret.ps1`)으로만 주입할 것.
- 버전은 `CalVer`를 쓰고, 커밋 작성자는 `silent` noreply 주소를 쓰며 AI 공동 작성자 줄을 넣지 않을 것.
- 외부 자산 추가 시 라이선스를 확인하고, 오픈소스는 공식·활발한 유지보수 프로젝트를 우선 고를 것.
- 국내 법적 근거·규제 확인이 필요하면 공식 법령·판례 자료를 참고할 것: [.agents/rules/legal-reference.md](.agents/rules/legal-reference.md)
- 상세 절차: [.agents/rules/verification-and-security.md](.agents/rules/verification-and-security.md)

## 5. 장비 작업·AI 모델

- 사용자가 장비를 쓸 때는 화면·창·키보드 포커스를 뺏지 않고 보이지 않게 실행할 것. 위임 지시에도 이 원칙을 필수 항목으로 명시할 것.
- VM 에이전트는 자기 장비 안에서 일하고, 판단 전에는 로컬 파일만 믿지 말고 `origin/main` 최신본과 대조할 것.
- `Muse`와 `Pickle`은 상대 에이전트의 토큰 소모를 인지하면 충전 시점까지 Slack 폴링을 `pause`하고 재개 시점을 예약할 것.
- 새 AI 모델 후보는 **무료**와 **도구 호출 지원**을 필수로 하고, 민감 데이터·비공개 코드에는 학습·제3자 판매 약관이 있는 무료 모델을 쓰지 않을 것.
- 상세 절차: [.agents/rules/device-and-setup.md](.agents/rules/device-and-setup.md), [windows-headless 스킬](.agents/skills/windows-headless/SKILL.md)

## 6. `silent_sdk` 구조·셋업

- 장비별 설정 자동화를 `devices/<장비>/`에서 관리하며, 같은 일은 장비가 달라도 같은 구조·이름·형식으로 맞출 것.
- 규칙은 `AGENTS.md`에, 공통 상세 절차는 `.agents/rules/*.md`에, 작업별 절차는 `.agents/skills/<이름>/SKILL.md`에 둘 것.
- 설치 스크립트를 만들면 `README`와 전체 셋업 단계 목록도 함께 반영할 것 (`.githooks/check-setup-registration.sh`로 검사).
- 셋업 스크립트는 기능별 모듈로 나누고 재실행 시 완료 항목은 `SKIP`하며, 하나가 실패해도 계속 진행해 끝에 `OK`/`SKIP`/`FAIL` 요약을 보여 줄 것.
- 플랫폼 `README`는 정해진 섹션 순서와 줄 형식으로 작성하고, 구현 이유는 스크립트 주석에 적을 것.
- 상세 절차: [.agents/rules/device-and-setup.md](.agents/rules/device-and-setup.md), [ps-setup-module 스킬](.agents/skills/ps-setup-module/SKILL.md)

<!-- imported from ~/CLAUDE.md -->
# graphify
- **graphify** (`~/.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.
