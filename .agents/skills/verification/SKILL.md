---
name: verification
description: 보고 전 검증과 주장 사실 확인 절차 묶음(`/qa`: 정적 Pickle·동적 Muse 테스트 체크리스트). 설치·변경·문서의 실제 사용 검증과 위임·외부 에이전트 감독, AI 도구·서비스 주장 검증, 클론·브리지 검사, 부품 리스팅 검증, 코드 리뷰 피드백 대조를 다룬다.
metadata:
  author: silent
  origin: custom
---

# 검증 절차

보고 전 검증과 주장 사실 확인 절차다. 규칙 정본은 [verification-and-security.md](../../../docs/agent/rules/verification-and-security.md), 시험 설계는 [test-method 스킬](../test-method/SKILL.md)을 따른다.

| 문서 | 쓰는 때 |
| --- | --- |
| [references/verify-before-reporting.md](references/verify-before-reporting.md) | 설치·변경·문서가 실제 사용에서 되는지 보고 전에 직접 증명하고, 위임·외부 에이전트 작업을 끝까지 감독할 때 |
| [references/verify-ai-tool-claims.md](references/verify-ai-tool-claims.md) | AI 도구·서비스의 무료 여부·기능·한도를 공식 출처와 실측으로 검증할 때 |
| [references/detail-bridges-and-clones.md](references/detail-bridges-and-clones.md) | 클론·역공학 검사와 브리지 큐·컨텍스트 주입·오프라인 에이전트 처리 (verify-before-reporting의 상세 파일) |
| [references/verify-parts-list.md](references/verify-parts-list.md) | 구매할 부품 목록을 부품별 실제 판매 리스팅·변형·배송·총액으로 확인하고 미확인을 구분할 때 |
| [references/verify-review-feedback.md](references/verify-review-feedback.md) | 코드 리뷰 피드백을 코드베이스에 대조해 검증하고 수용하거나 근거로 반박할 때 |

## `/qa` 테스트 체크리스트

[docs/agent/rules/verification-and-security.md](../../../docs/agent/rules/verification-and-security.md) §1과 [references/verify-before-reporting.md](references/verify-before-reporting.md) 절차에 따라 대상 변경을 검증한다.

- **정적 (`Pickle`)**: 문법·훅 8종·단위 테스트·`.gitignore`·비밀값 미노출 확인
- **동적 (`Muse`)**: `git pull` → **실행 중 서비스 종료·재시작** → 실 사용 시나리오 확인
- 결과는 항목별 `PASS / FAIL / 미확인` + 한 줄 근거로 아이폰 1화면 안에 요약한다.
