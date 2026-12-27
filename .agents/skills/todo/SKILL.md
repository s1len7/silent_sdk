---
name: todo
description: silent_sdk TODO.md의 미완료 항목을 짧게 조회·추천하거나(/todo), origin/main 실근거와 대조해 완료 후보를 점검할 때(/todo sync)
metadata:
  author: silent
  origin: custom
---

# `todo`

저장소 루트 `TODO.md`를 최소 토큰으로 조회·점검하는 절차다.

## 실행 순서

### 1. `/todo` (인자 없음 — 현황 + 추천)

1. `TODO.md`에서 미완료(`- [ ]`) 항목만 읽는다.
2. 상위 5개와 **지금 가장 가볍고 토큰이 적게 드는 1개**만 간결하게 제시한다.
3. 사용자가 고르기 전에는 파일을 수정하지 않는다.

### 2. `/todo sync` (완료 후보 근거 대조)

1. `git fetch origin main -q` 후 `origin/main`의 실제 파일·커밋과 `TODO.md` 미완료 항목을 대조한다.
2. 실제 근거가 확인된 **완료 후보**와 **남은 항목**만 분리해 보고한다. (추측으로 `[x]` 처리하지 않는다.)
3. 사용자 승인 후에만 `TODO.md`를 수정·커밋·푸시한다.

### 3. 명시적 추가·완료 요청

- 사용자가 항목 추가·체크를 직접 지시한 경우에만 `TODO.md` 1줄을 수정하고 관련 훅(`check-links.sh`, `check-references.sh`)을 통과시켜 반영한다.
