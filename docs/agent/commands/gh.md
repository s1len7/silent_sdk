---
description: gh CLI로 GitHub 이슈·PR을 조회·처리한다
---

# `/gh`

GitHub 작업은 `gh` CLI를 먼저 쓴다. 없으면 GitHub MCP, 그다음 브라우저 순서이다. 명령은 실제 `gh` 패턴으로 쓴다.

1. 조회: `gh issue list`, `gh issue view <번호>`, `gh pr list`, `gh pr view <번호>`, `gh pr checks <번호>`, `gh run list`, `gh run view <id> --log-failed`
2. 댓글: `gh issue comment <번호> --body-file <파일>`, `gh pr comment <번호> --body-file <파일>`. 본문은 파일로 넘겨 인코딩 깨짐을 막는다.
3. 닫기·병합: `gh issue close <번호>`, `gh pr merge <번호>`. 되돌리기 어려운 동작은 승인 후에만 한다.
4. 중복 확인: 새 이슈를 만들기 전에 `gh issue list --search <키워드>`로 같은 내용이 있는지 본다.
5. 보고: 이슈·PR 번호와 링크, 처리 결과, 남은 항목을 적는다.
