# 원격 최신화와 병합

> 안전 등급: git (병합 커밋이 생길 수 있음)
> 전제: [git-state](git-state.md) 단계를 마쳤고, 병합 진행 중이 아니다.
> 넘기는 값: 병합 결과, 미병합 파일 목록(충돌 시)

1. 병합 전 중단 조건을 확인한다. 수정 중인 파일이 병합 대상 파일(`git diff --name-only HEAD...origin/main`, 브랜치 업스트림은 `HEAD...@{upstream}`)과 겹치면 자동 `stash`로 치우지 말고 겹치는 파일 목록과 함께 멈춰 보고한다. 스테이징된 변경(`git diff --cached --name-only`)이 있으면 병합 커밋에 쓸려 들어갈 수 있으므로 그 목록과 함께 멈춰 보고한다.
2. 뒤처짐만 있으면 `git merge origin/main`(또는 `git pull --ff-only`)으로 fast-forward 최신화한다.
3. 작업 브랜치가 업스트림보다 뒤처져 있으면(앞섬·뒤처짐이 갈렸어도) `git merge @{upstream}`로 반영한다. 미커밋 변경이 들어오는 파일과 겹치거나 내용 충돌이 나면 자동 `stash` 없이 멈추고 보고한다.
4. 앞섬·뒤처짐이 갈렸으면 `main`의 앞선 커밋이 이미 머지된 PR의 것(스쿼시 머지 등)으로 확인되는지 본다. 그렇다면 병합하지 말고 [git-push-ci](git-push-ci.md)의 로컬 `main` 정렬 절차를 보고한다. 아니면 `git merge origin/main`으로 병합을 시도한다. 병합 커밋 메시지는 기본값을 쓴다.
5. 충돌이 나면 `git diff --name-only --diff-filter=U`로 미병합 파일을 확인하고 [git-resolve-conflict](git-resolve-conflict.md) 단계로 넘어간다.
6. 강제 푸시와 로컬 커밋 삭제는 금지한다.
