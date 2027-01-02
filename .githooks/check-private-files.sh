#!/bin/sh
# 개인 메모리 파일이 커밋에 들어가는 것을 막는다.
# 검사: 스테이징된 파일 중 MEMORY.md, 하위 폴더의 USER.md, wrangler-account.json, .wrangler/ (루트 USER.md는 공개 협업 선호 문서로 허용)
# 사용법: check-private-files.sh            스테이징된 파일 검사
#         check-private-files.sh --all      추적 파일 전체 검사 (CI용)

if [ "$1" = "--all" ]; then
    files=$(git ls-files)
else
    files=$(git diff --cached --name-only --diff-filter=ACM)
fi

bad=0
for f in $files; do
    case "$f" in
        */MEMORY.md|MEMORY.md|*/USER.md|*/wrangler-account.json|wrangler-account.json|*/.wrangler/*|.wrangler/*)
            echo "private file blocked: $f"
            bad=1
            ;;
    esac
done
exit $bad
