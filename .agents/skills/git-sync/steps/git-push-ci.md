# 푸시와 CI 확인

> 안전 등급: git (푸시 수행)
> 전제: 앞선 커밋이 있고, 병합이 진행 중이 아니다.
> 넘기는 값: 푸시된 브랜치·PR, 푸시된 커밋 목록, CI 결과

1. 앞선 커밋 목록을 확인한다. 파일·내용 기준으로 이번 작업 밖인 커밋이 섞여 있으면 멈추고 확인받는다.
2. `main`에는 직접 푸시하지 않는다. 현재 브랜치가 `main`이면 작업 브랜치(`<기여자 GitHub 아이디>/<기능명>`)를 만들어 거기에 푸시하고, 작업 브랜치면 그대로 푸시한다. `main`이 `origin/main`보다 앞서 있으면 커밋이 작업 브랜치에 보존됐는지 확인하고 `git branch -f main origin/main`으로 되돌린다(미커밋 변경이 있으면 먼저 보고·보존한다). 첫 푸시는 `git push -u origin <브랜치>`로 한다. 훅이 막으면 내 커밋·내 파일 범위 안의 원인만 고치고 다시 푸시한다. 이번 작업 밖 파일이 원인이면 그 파일을 고치지 말고 멈춰서 보고한다. `--no-verify` 우회는 금지한다. 로컬 `main`이 `origin/main`과 갈려 `--ff-only`가 실패하면(예: `main`의 앞선 커밋이 스쿼시 머지됨) 임의로 리셋하지 말고 상태를 보고한다. 사용자가 승인하고 `git status --porcelain`이 비어 있을 때만, 앞선 커밋이 작업 브랜치·PR에 보존됐는지 확인한 뒤 `git switch main && git reset --hard origin/main`으로 맞춘다.
3. 열린 PR이 있는지 `gh pr list --head <브랜치> --state open`으로 확인한다. 없으면 만든다 (`gh pr create --base main --head <브랜치> --title "<영어 제목>" --body-file <본문 파일>`). 머지·닫힌 PR만 있으면 `origin/main`에서 새 작업 브랜치를 만들고 미머지 커밋을 그 브랜치로 옮겨(cherry-pick 등) 푸시한다.
4. 푸시 거부(non-fast-forward)가 나면 다시 fetch해 [git-state](git-state.md)부터 반복한다. 같은 거부가 3회 반복되면 중단하고 보고한다.
5. 푸시 후 CI와 PR 리뷰를 확인한다. 실패하면 신규 실패와 기존 실패를 구분해 보고한다.
