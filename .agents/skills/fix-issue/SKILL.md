---
name: fix-issue
description: GitHub 이슈를 조회해 근본 원인을 찾고 수정·테스트한 뒤 변경 요약을 보고한다 (`/fix-issue <issue-number>`).
argument-hint: <issue-number>
disable-model-invocation: true
metadata:
  author: silent
  origin: custom
---

> 작성일: 2027-01-01 · 갱신일: 2027-01-03 · 기준 도구: GitHub CLI gh 2.102.0 · 검증 환경: Linux 컨테이너(gh 2.102.0 확인), 이번 갱신은 문서 검토만

# `/fix-issue`

GitHub 이슈 `$ARGUMENTS`를 조사하고 수정한다.

1. `gh issue view`로 이슈를 읽는다.
2. 버그의 근본 원인을 추적한다.
3. 수정을 구현한다.
4. 테스트를 작성하거나 갱신한다.
5. 무엇을 왜 바꿨는지 요약한다.
