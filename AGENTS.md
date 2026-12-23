# AI 에이전트 지침서

> 이 문서는 silent_sdk와 파생 프로젝트의 최상위 규칙이다. 본문에는 무엇을 하는지(what)만 적고, 어떻게 하는지(how)는 [상세 절차 문서](docs/agent-procedures/agents-md-how.md)에 원문 그대로 둔다. 해당 업무를 할 때만 그 문서를 연다. 충돌하면 이 문서를 따르고 충돌 내용을 사용자에게 보고한다.

## 공통

### 기본 원칙
근거를 확인한 뒤 제안하고, 요청한 범위만 고치며, 커밋·푸시는 지시받았을 때만 한다. 상세는 [기본 원칙](docs/agent-procedures/agents-md-how.md#기본-원칙)을 따른다.

### 업무 진행·보고
착수·중간·완료 보고를 하고, 결정이 필요할 때만 고를 수 있는 다음 행동에 선택지와 추천안·이유를 함께 제시하며 이미 결정돼 착수한 보고에는 선택지를 달지 않고, 보내기 직전 선택 버튼이 답변에 실제로 들어 있는지 확인하며, 보고에는 who·when·what·how·why를 명시한다. 상세는 [업무 진행·보고](docs/agent-procedures/agents-md-how.md#업무-진행보고)를 따른다.

### 글쓰기
영어는 Humanizer, 한국어는 korean-humanizer를 평소에도 적용하고 의미·사실·수치는 바꾸지 않는다. 상세는 [글쓰기](docs/agent-procedures/agents-md-how.md#글쓰기)를 따른다.

### 설계
삭제·대안 선택·사용자 동작·외부 식별자 변경은 선택지와 근거를 제시하고 확인받은 뒤 진행한다. 상세는 [설계](docs/agent-procedures/agents-md-how.md#설계)를 따른다.

### 구현
가독성을 기본으로 하고, 주소는 호스트명을 기본으로 쓰며, 주석은 한글로 쓴다. 상세는 [구현](docs/agent-procedures/agents-md-how.md#구현)을 따른다.

### 로그
로그와 콘솔 출력은 영어로 쓰고, 파일 로그 원본은 logfmt 그대로 둔다. 상세는 [로그](docs/agent-procedures/agents-md-how.md#로그)를 따른다.

### 검증
결과는 직접 확인한 뒤 제공하고, 확인한 것과 미확인한 것을 구분해 보고하며, 재발방지 대책을 세운다. 상세는 [검증](docs/agent-procedures/agents-md-how.md#검증)을 따른다.

### 장비 작업 방식
사용자가 장비를 쓸 때는 화면·창·키보드 포커스를 뺏지 않고, 위임 지시에도 이 원칙을 명시하며, VM 에이전트는 자기 장비 안에서 일하는 것을 기본으로 한다. 상세는 [장비 작업 방식](docs/agent-procedures/agents-md-how.md#장비-작업-방식)과 [windows-headless 스킬](.agents/skills/windows-headless/SKILL.md)을 따른다.

### AI 모델 선택
새 모델 후보는 무료와 도구 호출 지원을 필수로 하고, 성능·무료 사용량 순으로 고른다. 상세는 [AI 모델 선택](docs/agent-procedures/agents-md-how.md#ai-모델-선택)을 따른다.

## silent_sdk 구조
장비별 설정 자동화를 한 저장소에서 관리하고, 규칙은 AGENTS.md에, 절차는 스킬에 둔다. 상세는 [silent_sdk 구조](docs/agent-procedures/agents-md-how.md#silent_sdk-구조)를 따른다.

## 코딩 규칙(Coding Rule)
언어별 표준 코딩 스타일 가이드를 준수하고, 충돌하면 이 파일과 장비 AGENTS.md를 우선한다. 상세는 [코딩 규칙](docs/agent-procedures/agents-md-how.md#코딩-규칙coding-rule)을 따른다.

## 전체 셋업 공통 동작
스크립트는 기능별 모듈로 나누고, 재실행 시 완료 항목은 SKIP하며, 하나가 실패해도 계속 진행해 끝에 OK/SKIP/FAIL 요약을 보여준다. 상세는 [전체 셋업 공통 동작](docs/agent-procedures/agents-md-how.md#전체-셋업-공통-동작)과 [ps-setup-module 스킬](.agents/skills/ps-setup-module/SKILL.md)을 따른다.

## README 형식
플랫폼 README는 정해진 순서와 줄 형식으로 쓰고, 구현 이유는 스크립트 주석에 적는다. 상세는 [README 형식](docs/agent-procedures/agents-md-how.md#readme-형식)을 따른다.

## 공개 저장소
비밀번호·토큰·키·개인정보를 파일과 로그에 넣지 않고, 버전은 CalVer로 매긴다. 상세는 [공개 저장소](docs/agent-procedures/agents-md-how.md#공개-저장소)를 따른다.

## 부록
수정·커밋 순서 다이어그램은 [상세 절차 문서 부록](docs/agent-procedures/agents-md-how.md#부록-수정커밋-순서-다이어그램-사람-검토용)에 둔다. 에이전트는 평소 읽지 않는다.
