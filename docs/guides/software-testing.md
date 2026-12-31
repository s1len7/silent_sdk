# 소프트웨어 테스팅 기초 (`Verification` · `Validation`)

`silent_sdk`에서 테스트·검증을 **정적 테스트**와 **동적 테스트**로 나눠 부르고 맡기는 기준이다.
담당 에이전트 배정은 [agent-profiles.md](../../.agents/architecture/agent-profiles.md#한눈에-보는-역할)를 따른다.

## 1. 정적 vs 동적 한눈 비교

| 구분 | 정적 테스트 (`Static` · `Verification`) | 동적 테스트 (`Dynamic` · `Validation`) |
| --- | --- | --- |
| 핵심 질문 | 규칙·설계대로 제대로 만들었나? | 실제 환경에서 돌렸을 때 잘 되나? |
| 실행 여부 | 코드를 **실행하지 않음** | 코드를 **실제 실행**함 |
| 대상 | 문법, 링크, 보안 패턴, 메타데이터, 설정·문서 정합성 | 기동, API 응답, 포트, UI·음성·실장비 동작 |
| `silent_sdk` 예시 | `.githooks/*` 훅, `ShellCheck`, `PSScriptAnalyzer`, `Bandit`, `Semgrep`, `cargo deny` | `unittest`, `docker compose up`, API `/api/tags`, `OpenUltron` 발화 시험 |
| 비용·속도 | 아주 빠름 · 싸고 반복 쉬움 | 상대적으로 느림 · 실장비·환경 필요 |
| 주 담당 | **Pickle** (`Pickle_Bot`) | **Muse** (`Muse_Bot`) |

## 2. 용어 정리

- **소프트웨어 테스팅(Software Testing) / QA(품질 보증)**: 정적·동적 테스트를 묶어 부르는 실무 용어다.
- **V&V (`Verification & Validation`)**: 정적 검증(`Verification`)과 동적 확인(`Validation`)을 함께 일컫는 표준 용어다.
- **참고**: 코드·문서를 작성·이동하는 작업 자체는 **구현/리팩토링**이고, 그 결과를 훅이나 실행으로 확인하는 단계가 **테스트**다.

## 3. `silent_sdk` 권장 흐름

```mermaid
flowchart LR
    A["구현 · 리팩토링"] --> B["정적 테스트 (Pickle)<br/>훅 · 린트 · 보안 · 링크 · CI"]
    B -->|통과| C["동적 테스트 (Muse)<br/>실장비 실행 · 응답 · 실데이터 검증"]
    C -->|통과| D["완료 보고"]
    B -->|실패| A
    C -->|실패| A
```

## 4. 관련 문서

- 담당 역할 정본: [.agents/architecture/agent-profiles.md](../../.agents/architecture/agent-profiles.md)
- 시험·진단 절차: [`.agents/skills/test-method/SKILL.md`](../../.agents/skills/test-method/SKILL.md)
- 검증·보안 규칙: [`.agents/rules/verification-and-security.md`](../../.agents/rules/verification-and-security.md)
