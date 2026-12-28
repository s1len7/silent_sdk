---
name: skill-sync-check
description: Muse 전용. /git-sync 명령어의 스킬 대조 단계로만 사용. VM 스킬과 정본 .agents/skills를 대조해 보고만 한다.
metadata:
  author: silent
  origin: custom
---

# 스킬 대조

> 안전 등급: 읽기 전용
> 전제: Muse가 실행한다. 다른 에이전트는 이 스킬을 건너뛴다.
> 넘기는 값: 한쪽에만 있는 스킬, 내용이 다른 스킬 목록

1. VM 커스텀 스킬과 정본 `.agents/skills/`를 대조한다.
2. 한쪽에만 있는 스킬과 내용이 다른 스킬을 보고한다.
3. VM에만 있는 변경은 덮어쓰지 않고 보고만 한다.
