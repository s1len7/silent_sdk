---
name: muse-resync
description: /muse-resync 명령. GitHub 정본에서 silent_sdk를 최신화하고 지침을 다시 읽어 현재 방에 적용한 뒤, 바뀐 규칙을 요약 보고한다. 지침 갱신, 규칙 다시 읽기, 맥락 재동기화 요청에 사용.
metadata:
  author: silent
  origin: custom
---

# muse-resync

적용 대상은 Muse이다. 사용자가 `/muse-resync`를 보내면 아래를 순서대로 모두 실행한다.

## 실행 순서

1. **최신화**: `~/silent_sdk`를 GitHub 정본 최신으로 맞춘다. 로컬 수정이 겹치면 자동병합하고, 멈추거나 롤백하지 않는다.
2. **지침 다시 읽기**: `AGENTS.md`와 `.silent/rules/agents/muse.md`를 다시 읽는다.
3. **변경 요약**: 이전과 달라진 규칙만 골라 요약 보고한다. 바뀐 게 없으면 그 사실을 보고한다.

## 종료 조건

- 정본 최신화와 지침 재독이 끝났고, 변경 요약이 보고됐다.
