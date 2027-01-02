---
name: git-commit-push
description: silent_sdk(또는 그 파생 저장소)에서 커밋·푸시(`/commit`)를 요청받았을 때 사용. 작성자 설정, 여러 작업이 섞인 파일에서 일부만 커밋하는 법, 작업 브랜치 푸시와 PR 절차를 담음.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-11-05 · 갱신일: 2027-01-03 · 기준 도구: git 2.47.3, GitHub CLI gh 2.102.0, Python 3.12.16 · 검증 환경: Linux 컨테이너(git·gh·Python 확인), 이번 갱신은 문서 검토만

# 커밋과 푸시

> 규칙(승인 경계·자동 진행 조건·커밋 대기 리스트 형식·비밀값 처리·작성자·공동 작성자 줄·충돌 처리)은 루트 `AGENTS.md`와 [.silent/rules/git-and-repo.md](../../../.silent/rules/git-and-repo.md)를 따른다. 이 문서는 **실행 절차**만 담는다.

- `/commit` 묶음 커밋·푸시 빠른 고정 절차: [references/commit-fast-path.md](references/commit-fast-path.md)
- 커밋 대기 목록(`/pending-commits`, `/pend`): [pending-commits 스킬](../pending-commits/SKILL.md)

## 작성자 지정

- 작성자와 커미터를 함께 지정: `git -c user.name=silent -c user.email=20176737+s1len7@users.noreply.github.com commit ...`
- 커밋 메시지는 영어로 쓴다 (`.githooks/commit-msg` 검사). 형식은 `git log --oneline -5`로 기존 커밋을 보고 맞춘다
- 커밋 후 `git log -1 --format='%an <%ae> | %cn <%ce>%n%B'`로 작성자와 메시지를 확인한다

## 커밋 전 확인

1. `git status --short`와 `git diff --cached --stat`로 이미 staged된 다른 작업이 있는지 본다
2. 요청 범위의 파일·변경을 고른다 (`git diff -- <path>`로 파일마다 다른 작업이 섞였는지 확인)
3. 스테이징 목록을 지시 범위와 대조한다. 범위 밖 파일이 있으면 빼거나 먼저 확인받는다
4. `git diff --cached`로 담길 내용을 마지막으로 확인한다. 이름 변경은 `R` 표시인지 본다

## 이름 변경

- 추적 중인 파일·폴더 이름 변경은 `git mv <옛 경로> <새 경로>`로 한다. 일반 이동 후 삭제·신규로 남기지 않는다.
- 참조하는 문서·링크도 같은 커밋에서 새 이름으로 고치고, 옛 이름 잔여를 검색해 0건인지 확인한다.

## 한 파일에 여러 작업이 섞였을 때

대화형 `git add -p`는 쓸 수 없으므로 임시 index를 쓴다. 사용자의 staged 상태는 그대로 둔다. 아래 `GIT_INDEX_FILE=<임시 경로> git ...` 표기는 bash 기준이며, PowerShell에서는 `$env:GIT_INDEX_FILE`에 임시 경로를 먼저 지정하고 명령을 실행한 뒤 지운다.

1. 담을 내용만 반영한 파일 내용을 만들어 `git hash-object -w --no-filters --stdin`으로 blob을 만든다 (LF 기준)
2. `GIT_INDEX_FILE=<임시 경로> git read-tree HEAD` 후 `git update-index --add --cacheinfo 100644,<sha>,<path>`
3. 같은 `GIT_INDEX_FILE`로 `git diff --cached HEAD`를 확인하고 커밋한다
4. 원래 index에서 이번에 커밋한 파일을 새 HEAD 기준으로 맞춘다
   - 원래 staged가 없던 파일: `git reset -q -- <path>`
   - staged 내용이 있던 파일: 그 staged 내용에 이번 변경을 더한 blob으로 `git update-index --cacheinfo`
5. `git diff --cached --stat`이 커밋 전의 staged 상태와 같은지 확인한다

여러 기능을 차례로 커밋할 때는 원래 index를 그대로 쓰고(staged가 비어 있을 때), 파일마다 index 내용에 이번 기능의 줄만 끼워 넣는 Python 도우미를 `tmp/`에 만들어 쓴다

- index 내용은 `git show :<path>`로 읽는다. 이 저장소의 기존 blob은 CRLF인 파일이 있으므로 index 내용의 줄바꿈을 그대로 유지하고 `git hash-object -w --no-filters --stdin`으로 쓴다
- 끼워 넣을 줄은 작업 트리 파일에서 표시 문자열(고유한 문장 일부)로 찾아 가져온다. 표시 문자열이 한 번만 나오는지 assert로 확인한다
- `git update-index --cacheinfo 100644,<sha>,<path>` 후 `git diff --cached`로 담긴 줄을 보고 커밋한다
- 기능 하나만 바뀐 파일은 그냥 `git add`
- 마지막 커밋 뒤 `git status --short`에 남은 변경이 사용자 작업뿐인지 확인하고 도우미를 지운다
- Python 문자열에 Windows 경로·`\` 가 들어가면 `\U`, `\s` 같은 이스케이프 오류가 나므로 heredoc(`<<'EOF'`)으로 파일을 만들고 문자열은 raw로 쓰거나 `\\`로 적는다

## 푸시

`main`에는 직접 푸시하지 않는다. 작업 브랜치(`<기여자 GitHub 아이디>/<기능명>`, 예: `yushan610131/skill-slimming`)에 푸시하고 PR로 합친다.

1. `git branch --show-current`로 현재 브랜치를 본다. `main`이거나 비어 있으면 작업 브랜치를 만든다 (`git switch -c <브랜치>`). 그때 `main`이 `origin/main`보다 앞서 있으면 커밋이 작업 브랜치에 보존됐는지 확인하고 `git branch -f main origin/main`으로 로컬 `main`을 되돌린다(미커밋 변경이 있으면 먼저 보고한다)
2. `git fetch origin` 후 `git log --oneline HEAD..origin/main`으로 원격에 새 커밋이 있는지 본다
3. 새 커밋이 있으면 `git merge origin/main` (또는 `git pull origin main`). 충돌 파일은 `git diff --name-only --diff-filter=U`로 확인한다
4. `git push -u origin <브랜치>`로 푸시한다
5. 열린 PR이 있는지 `gh pr list --head <브랜치> --state open`으로 확인한다. 없으면 만든다 (`gh pr create --base main --head <브랜치> --title "<영어 제목>" --body-file <본문 파일>`). 머지·닫힌 PR만 있으면 `origin/main`에서 새 작업 브랜치를 만들고 미머지 커밋을 그 브랜치로 옮겨(cherry-pick 등) 푸시한다
6. 푸시 후 CI와 PR 리뷰(CodeRabbit 등)를 확인한다. 실패하면 신규 실패와 기존 실패를 구분해 보고하고, 고칠 수 있으면 고쳐 다시 푸시한다. 머지는 사용자가 지시·승인한 경우에만 한다. 지시가 없으면 PR 주소와 CI 결과를 보고하고 머지하지 않는다
7. 보고: 브랜치·PR 주소, 커밋 해시, 담긴 파일, 일부러 뺀 변경, 남은 미커밋 변경, CI 결과

## 훅 실패 시

- `--no-verify`로 우회하지 않는다. 실패 원인을 고치고 다시 커밋한다.
- `python3`가 Microsoft Store 스텁을 잡으면 실제 Python 경로를 PATH 앞에 두고 다시 실행한다. 검사를 조용히 건너뛰게 만들지 않는다.
- PSScriptAnalyzer 등 정적 검사 경고는 코드에서 고친다. 경고 억제는 사유를 남길 때만 한다.

## VM에서 GitHub 직접 커밋할 때 파일 권한

- GitHub 스냅샷 푸시는 파일 실행 권한(모드)을 보내지 못한다. 실행 권한이 있는 파일(`.sh`, `.githooks/` 훅 등)을 이 방식으로 올리면 모드가 `100755`에서 `100644`로 바뀔 수 있다(2026-12-23 `.githooks/pre-commit` 사례).
- 커밋 전에 대상 파일의 현재 모드를 확인한다. 실행 권한이 필요한 파일이면 처음부터 진짜 `git push`가 가능한 곳(desktop 등)에서 로컬 커밋으로 올리는 것을 검토한다.
- 부득이하게 모드가 바뀌었으면 숨기지 말고 보고하고, 진짜 `git push`가 가능한 곳에서 `git update-index --chmod=+x <파일>`로 권한을 복원해 커밋·푸시한다.
