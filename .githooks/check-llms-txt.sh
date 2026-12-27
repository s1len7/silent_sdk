#!/usr/bin/env sh
# Verify root llms.txt matches tools/gen-llms-txt/gen_llms_txt.py output.
set -eu

if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    echo "check-llms-txt: python not found, skipping" >&2
    exit 0
fi

if [ ! -f tools/gen-llms-txt/gen_llms_txt.py ]; then
    exit 0
fi

"$PY" tools/gen-llms-txt/gen_llms_txt.py --check
