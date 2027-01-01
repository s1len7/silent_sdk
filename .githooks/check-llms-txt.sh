#!/usr/bin/env sh
# Verify generated indexes match their generators:
#   root llms.txt      <- tools/gen-llms-txt/gen_llms_txt.py
#   docs/index.html    <- tools/gen-llms-txt/gen_deps.py
#   docs/dashboard.html <- tools/gen-llms-txt/gen_dashboard.py
set -eu

# Windows Store 스텁은 존재 검사만 통과하고 실행하면 실패하므로,
# check-links.sh처럼 실제 실행 가능 여부로 고른다.
if python3 -c "pass" >/dev/null 2>&1; then
    PY=python3
elif py -3 -c "pass" >/dev/null 2>&1; then
    PY="py -3"
elif python -c "pass" >/dev/null 2>&1; then
    PY=python
else
    echo "check-llms-txt: python not found, skipping" >&2
    exit 0
fi

if [ ! -f tools/gen-llms-txt/gen_llms_txt.py ]; then
    exit 0
fi

$PY tools/gen-llms-txt/gen_llms_txt.py --check
$PY tools/gen-llms-txt/gen_deps.py --check
$PY tools/gen-llms-txt/gen_dashboard.py --check
