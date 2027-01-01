#!/bin/sh
# 마크다운 상대 링크가 실제로 존재하는 파일을 가리키는지 검사한다.
# 제외: 외부 URL, 앵커, 코드 블록, HTML 주석, upstream 원본, 자리표시자(한글·...)
# 사용법: check-links.sh [파일...]  (생략하면 추적 중인 .md 전체)

if [ $# -gt 0 ]; then
    files="$*"
else
    files=$(git ls-files -- '*.md')
fi

# Windows에는 python3가 없을 수 있어 py 런처로 대체한다.
PYBIN=python3
python3 -c "pass" >/dev/null 2>&1 || PYBIN="py -3"
# shellcheck disable=SC2086
$PYBIN - $files <<'PY'
import os
import re
import sys
import urllib.parse

bad = 0
import json
try:
    ext = set(json.load(open("skills-lock.json", encoding="utf-8")).get("skills", {}))
except Exception:
    ext = set()
for f in sys.argv[1:]:
    if "/upstream/" in f or f.startswith("tmp/"):
        continue
    parts = f.split("/")
    if len(parts) > 2 and parts[0] == ".agents" and parts[1] == "skills" and parts[2] in ext:
        continue
    try:
        text = open(f, encoding="utf-8", errors="ignore").read()
    except OSError:
        continue
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for m in re.finditer(r"\[[^\]]*\]\(([^)\s]+)\)", text):
        url = m.group(1).strip("<>")
        if re.match(r"^(https?|mailto|data):", url) or url.startswith("#"):
            continue
        path = urllib.parse.unquote(url.split("#")[0])
        if not path or path == "..." or not path.isascii():
            continue
        target = os.path.normpath(os.path.join(os.path.dirname(f), path))
        if not os.path.exists(target):
            print(f"broken link: {f} -> {url}")
            bad = 1
sys.exit(bad)
PY
