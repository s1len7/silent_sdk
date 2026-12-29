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
3. 미커밋 변경이 들어오는 파일과 겹쳐도 멈추지 않는다. 겹침은 병합을 막는 이유가 아니라 처리 절차를 바꾸는 조건이다.
   1. 먼저 미커밋 변경 전체를 패치 파일로 백업한다 (`git diff --output=tmp/uncommitted-before-sync-<시각>.patch`, PowerShell 리다이렉트는 인코딩이 깨지므로 쓰지 않는다).
   2. `git stash push -m sync-<시각>`으로 미커밋 변경을 치우고 병합한다. 다른 방 변경도 같은 방식으로 보존한다.
   3. 병합 뒤 `git stash pop`으로 되살린다. 충돌이 나면 내용을 확인해 양쪽을 살리는 방향으로 해결하고, 판단이 꼭 필요한 내용 충돌만 선택지를 제시하고 멈춘다.
   4. 되살린 뒤 미커밋 파일 목록이 백업 전과 같은지 대조한다. 다르면 백업 패치로 복구하고 보고한다.
4. 충돌이 나면 `git diff --name-only --diff-filter=U`로 미병합 파일을 확인하고 `git-resolve-conflict` 스킬로 넘어간다.
5. 강제 푸시와 로컬 커밋 삭제는 금지한다.
