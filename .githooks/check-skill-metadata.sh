#!/bin/sh
# 모든 .agents/skills/*/SKILL.md의 머리말 name이 폴더 이름과 같고, metadata(author·origin)와 .agents/skills/README.md 목록 등록이 있는지 검사한다.
set -eu

fail=0
readme=".agents/skills/README.md"

for sk in .agents/skills/*/SKILL.md; do
    [ -f "$sk" ] || continue
    name=$(basename "$(dirname "$sk")")
    # skills CLI로 설치한 외부 스킬(루트 skills-lock.json 기록)은 원본 그대로라 metadata 검사를 건너뛴다.
    if [ -f skills-lock.json ] && grep -q "\"$name\"" skills-lock.json; then continue; fi
    if ! awk -v expected="$name" '
        NR == 1 && $0 == "---" { infm = 1; next }
        infm && $0 == "---" { infm = 0; exit }
        infm && /^name:/ { fm_name = $2; sub(/\r$/, "", fm_name) }
        infm && /^metadata:/ { has_meta = 1 }
        infm && /^  author:/ { has_author = 1 }
        infm && /^  origin:/ { has_origin = 1 }
        END { exit !(fm_name == expected && has_meta && has_author && has_origin) }
    ' "$sk"; then
        echo "skill name mismatch or missing metadata (author/origin): $sk (folder: $name)"
        fail=1
    fi
    if [ -f "$readme" ] && ! grep -qF "($name/SKILL.md)" "$readme"; then
        echo "skill not listed in $readme: $name"
        fail=1
    fi
done

# skills-lock 대조: adapted/external 스킬은 잠금 항목이 있어야 하고,
# 잠금 항목은 실제 폴더와 frontmatter source가 있어야 한다.
# python이 없으면 검사를 건너뛰지 않고 실패로 처리한다.
PYBIN=python3
python3 -c "pass" >/dev/null 2>&1 || PYBIN="py -3"
if ! $PYBIN - <<'PY'
import json
import os
import sys

lock_path = "docs/agent/skills-lock.json"
try:
    lock = json.load(open(lock_path, encoding="utf-8"))
except Exception as e:
    print(f"skills-lock unreadable: {lock_path}: {e}")
    sys.exit(1)
locked = {entry["name"]: entry for entry in lock.get("skills", [])}

bad = 0
for name in sorted(os.listdir(".agents/skills")):
    skill_md = f".agents/skills/{name}/SKILL.md"
    if not os.path.isfile(skill_md):
        continue
    origin = None
    has_source = False
    in_fm = False
    for line in open(skill_md, encoding="utf-8", errors="ignore"):
        if line.strip() == "---":
            if in_fm:
                break
            in_fm = True
            continue
        if in_fm and line.startswith("  origin:"):
            origin = line.split(":", 1)[1].strip()
        if in_fm and line.startswith("  source:"):
            has_source = True
    if origin in ("adapted", "external"):
        if name not in locked:
            print(f"adapted/external skill missing from skills-lock: {name}")
            bad = 1
        if not has_source:
            print(f"adapted/external skill missing frontmatter source: {name}")
            bad = 1
for name in locked:
    if not os.path.isfile(f".agents/skills/{name}/SKILL.md"):
        print(f"skills-lock entry has no skill folder: {name}")
        bad = 1
sys.exit(bad)
PY
then
    fail=1
fi

# .agents/skills/README.md가 SKILL.md frontmatter·skills-lock.json과 일치하는지 검사한다.
if [ -f tools/list-skills/list_skills.py ]; then
    $PYBIN tools/list-skills/list_skills.py --check || fail=1
fi

exit "$fail"
