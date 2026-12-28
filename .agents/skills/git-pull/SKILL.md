---
name: git-pull
description: /git-sync 명령어의 최신화 단계로만 사용. 뒤처짐 fast-forward와 갈렸을 때 병합 시도, 막히면 멈추는 절차.
metadata:
  author: silent
  origin: custom
---

# 원격 최신화와 병합

> 안전 등급: git (병합 커밋이 생길 수 있음)
> 전제: `git-state` 스킬을 마쳤고, 병합 진행 중이 아니다.
> 넘기는 값: 병합 결과, 미병합 파일 목록(충돌 시)

1. 뒤처짐만 있으면 `git merge origin/main`(또는 `git pull --ff-only`)으로 fast-forward 최신화한다.
2. 앞섬·뒤처짐이 갈렸으면, 먼저 스테이징된 변경이 없는지 확인한다. 있으면 병합 커밋에 쓸려 들어갈 수 있으므로 멈추고 목록과 함께 보고한다. 없으면 `git merge origin/main`으로 병합을 시도한다. 병합 커밋 메시지는 기본값을 쓴다.
3. 미커밋 변경이 들어오는 파일과 겹쳐 병합이 막히면, 자동 `stash`를 하지 말고 멈춰서 겹치는 파일 목록과 함께 보고한다.
4. 충돌이 나면 `git diff --name-only --diff-filter=U`로 미병합 파일을 확인하고 `git-resolve-conflict` 스킬로 넘어간다.
5. 강제 푸시와 로컬 커밋 삭제는 금지한다.
