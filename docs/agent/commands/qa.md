---
description: 정적(Pickle) / 동적(Muse) 테스트 체크리스트를 실행·정리한다
---

# `/qa`

[docs/agent/rules/verification-and-security.md](../rules/verification-and-security.md) §1과 [.agents/skills/verification/references/verify-before-reporting.md](../../../.agents/skills/verification/references/verify-before-reporting.md) 절차에 따라 대상 변경을 검증한다.

- **정적 (`Pickle`)**: 문법·훅 8종·단위 테스트·`.gitignore`·비밀값 미노출 확인
- **동적 (`Muse`)**: `git pull` → **실행 중 서비스 종료·재시작** → 실 사용 시나리오 확인
- 결과는 항목별 `PASS / FAIL / 미확인` + 한 줄 근거로 아이폰 1화면 안에 요약한다.
