#!/bin/sh
# 문서 안의 ```text 구조 목록에 실제로 없는 항목을 막는다.
# "(아직 없음)" 또는 "(예시)"가 붙은 항목은 예외로 둔다.
# 사용법: check-doc-trees.sh [파일...]  (생략하면 추적 중인 .md 전체)

PYBIN=python3
python3 -c "pass" >/dev/null 2>&1 || PYBIN="py -3"
$PYBIN - "$@" <<'PY'
import os
import re
import subprocess
import sys

files = sys.argv[1:]
if not files:
    files = subprocess.run(["git", "ls-files", "--", "*.md"], capture_output=True, text=True).stdout.split()

bad = 0
for f in files:
    if "/upstream/" in f or f.startswith("tmp/"):
        continue
    try:
        text = open(f, encoding="utf-8", errors="ignore").read()
    except OSError:
        continue
    for block in re.findall(r"```text\n(.*?)```", text, flags=re.S):
        for line in block.splitlines():
            if "├" not in line and "└" not in line:
                continue
            if "(아직 없음)" in line or "(예시" in line:
                continue
            m = re.search(r"\[[^\]]*\]\(([^)]+)\)", line)
            if m:
                path = m.group(1).split("#")[0]
            else:
                m2 = re.search(r'<a href="([^"]+)"', line)
                if not m2:
                    # 링크가 없는 항목은 검사하지 않는다(경로 기준이 블록마다 다를 수 있음).
                    continue
                path = m2.group(1)
            if not path or "..." in path or re.match(r"^(https?|mailto):", path):
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(f), path))
            if not os.path.exists(target):
                print(f"missing tree entry: {f}: {path}")
                bad = 1
sys.exit(bad)
PY