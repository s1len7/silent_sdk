#!/bin/sh
# Every copied silent_log.py in the repository must match the canonical
# tools/silent-log/silent_log.py byte-for-byte.
set -eu

canon="tools/silent-log/silent_log.py"
[ -f "$canon" ] || { echo "missing canonical module: $canon"; exit 1; }

fail=0
for f in $(git ls-files -- '*silent_log.py'); do
    [ "$f" = "$canon" ] && continue
    [ -f "$f" ] || continue
    if ! diff -q "$canon" "$f" >/dev/null 2>&1; then
        echo "silent_log.py drift: $f differs from $canon (copy canonical file over it)"
        fail=1
    fi
done

exit "$fail"
