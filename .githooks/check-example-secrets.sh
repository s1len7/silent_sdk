#!/bin/sh
# Block real personal domains, URLs, user paths, emails, and snowflake IDs in *.example.* files.
# Usage:
#   check-example-secrets.sh              check staged *.example.* files
#   check-example-secrets.sh <file>...    check specified files

if [ $# -gt 0 ]; then
    files="$*"
else
    files=$(git diff --cached --name-only --diff-filter=ACM -- '*.example.*' '*example*.json')
fi

[ -z "$files" ] && exit 0

bad=0
for f in $files; do
    [ -f "$f" ] || continue
    case "$f" in
        *example*) ;;
        *) continue ;;
    esac
    if grep -nE 'synology\.me|workers\.dev|s1l3n7|s1lentium|hyeongil|C:\\\\Users\\\\|/Users/|"[0-9]{17,20}"' "$f"; then
        echo "example file contains real URL, domain, path, email, or numeric ID: $f" >&2
        bad=1
    fi
done

exit $bad
