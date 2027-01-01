---
name: audit-docs
description: silent_sdk 문서의 깨진 상대 링크, 계층 배치, 중복, 시각화 누락을 읽기 전용으로 전수 점검한다 (`/audit-docs`).
metadata:
  author: silent
  origin: custom
---

# `/audit-docs`

[`docs-reviewer`](../../../docs/agent/agents/docs-reviewer.md) 기준에 따라 현재 저장소 문서를 **읽기 전용**으로 점검한다. 파일을 수정·커밋하지 않는다.

## 실행 순서

1. 대상: `AGENTS.md`, `.agents/**/*.md`, `devices/*/AGENTS.md`, `docs/**/*.md`.
2. 모든 마크다운 상대 링크 `[...](...)`의 실제 파일 존재 여부를 확인한다 (`http://`, `https://`, `mailto:`, 예시 플레이스홀더 `...`·`링크` 제외).
3. 각 문서의 줄 수, 글자 수(임계치 `AGENTS.md` 30,000자 / 기타 20,000자), Mermaid·표·코드 블록 개수, 연속 산문 문단 수를 집계한다.
4. `origin/main`과 로컬 파일이 다르면 그 사실을 먼저 보고한다.
5. 결과를 아래 표로 보고하고, 수정 제안은 승인 전까지 적용하지 않는다.

| 우선순위 | 파일 | 문제 유형 | 근거(줄/개수) | 권장 조치 |
| --- | --- | --- | --- | --- |
| 상/중/하 | `경로` | 깨진 링크 / 중복 / 계층 / 시각화 | 수치 | 구체적 조치 |
