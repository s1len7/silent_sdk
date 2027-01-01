# git 상태 확인

> 안전 등급: 읽기 전용 + fetch
> 전제: 저장소 루트에서 실행한다.
> 넘기는 값: 현재 브랜치, 앞섬·뒤처짐 개수, 미커밋 변경 목록, 스테이징 목록, 미병합 파일 목록, 파일·내용 기준으로 이번 작업 밖인 변경 여부

1. 현재 브랜치를 `git branch --show-current`로 확인한다. 비어 있으면(분리 HEAD 등) 멈추고 보고한다. `main`이어도 그대로 진행하되, `main`에 직접 푸시하지 않는 규칙은 지킨다(앞선 커밋이 있으면 [git-push-ci](git-push-ci.md) 단계에서 작업 브랜치로 옮긴다).
2. `git fetch origin main`으로 원격 기준을 최신화한다. 작업 브랜치에 원격 업스트림이 있으면 `git fetch origin <브랜치>`도 실행한다.
3. `git rev-list --left-right --count HEAD...origin/main`으로 앞섬·뒤처짐을 확인한다. 작업 브랜치에 업스트림이 있으면 `HEAD...@{upstream}`도 함께 본다.
4. `git status --short --branch`로 스테이징·미스테이징·새 파일을 확인한다.
5. 미커밋 변경 중 파일·내용 기준으로 이번 작업 밖인 것은 따로 표시하고 건드리지 않는다.
6. 병합이 진행 중인지(`git diff --name-only --diff-filter=U`가 비어 있지 않은지) 확인한다. 진행 중이면 다음 단계를 건너뛰고 [git-resolve-conflict](git-resolve-conflict.md) 단계로 바로 간다. 병합이 진행 중이 아닌데 작업 브랜치의 미커밋 변경이 병합 대상(`origin/main`·브랜치 업스트림) 파일과 겹치면 규칙대로 자동 `stash` 없이 멈추고 보고한다.
