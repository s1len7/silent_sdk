#!/usr/bin/env python3
# silent-log-exception: CLI skill table/JSON output and drift stderr message
"""스킬 목록을 출처(origin)별로 묶어 표 또는 JSON으로 출력한다.

`.agents/skills/*/SKILL.md` frontmatter와 `docs/agent/skills-lock.json`, 저장소 루트
`skills-lock.json`(skills CLI 프로젝트 범위 설치 기록)만 읽어 값을 만들고,
`.agents/skills/README.md` 생성(`--write`)과 최신성 검사(`--check`)도 맡는다.
frontmatter에 `metadata.origin`이 없어도 루트 `skills-lock.json`에 등록된
스킬은 원본 그대로 설치한 외부 스킬(`external`)로 분류한다.
표준 라이브러리만 사용한다.

사용법:
    python3 tools/list-skills/list_skills.py
    python3 tools/list-skills/list_skills.py --origin adapted
    python3 tools/list-skills/list_skills.py --format json --origin external
    python3 tools/list-skills/list_skills.py --write
    python3 tools/list-skills/list_skills.py --check
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / ".agents" / "skills"
LOCK_PATH = ROOT / "docs" / "agent" / "skills-lock.json"
ROOT_LOCK_PATH = ROOT / "skills-lock.json"
README_PATH = SKILLS_DIR / "README.md"
ORIGINS = ("external", "adapted", "custom")

# 업스트림 스킬의 공식 사이트 열 값. 각 원본 저장소의 GitHub 홈페이지·README에서 2027-01-02 확인했다.
# skills CLI로 설치한 external 스킬은 원본 그대로 두어야 해서(폴더 해시 보존) 공식 사이트를 SKILL.md에
# 넣을 수 없으므로, 이 표가 생성 README의 공식 사이트 열 정본이다. 별도 사이트가 없는 원본은
# "— (GitHub가 공식)"으로 표시하고, 여기 없는 출처는 "—"로 둔다(추정하지 않는다).
OFFICIAL_SITES = {
    "https://github.com/mattpocock/skills": "[aihero.dev/skills](https://www.aihero.dev/skills)",
    "https://github.com/supabase/agent-skills": (
        "[supabase.com/docs/guides/ai-tools/ai-skills]"
        "(https://supabase.com/docs/guides/ai-tools/ai-skills)"
    ),
    "https://github.com/vercel-labs/agent-skills": (
        "[skills.sh/vercel-labs/agent-skills](https://skills.sh/vercel-labs/agent-skills)"
    ),
    "https://github.com/diegomarino/tui-design": (
        "[diegomarino.github.io/tui-design](https://diegomarino.github.io/tui-design/)"
    ),
    "https://github.com/homeassistant-ai/skills": "— (GitHub가 공식)",
    "https://github.com/anthropics/skills": "— (GitHub가 공식)",
    "https://github.com/akari-sora/synology-nas-cli": (
        "— (GitLab 정본 저장소가 공식: "
        "[gitlab.com/aa22396584/synology-nas-cli](https://gitlab.com/aa22396584/synology-nas-cli))"
    ),
}


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        quote = value[0]
        inner = value[1:-1]
        if quote == '"':
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return inner
        return inner
    return value


def parse_frontmatter(text: str) -> dict:
    """SKILL.md 첫 frontmatter 블록에서 name·description·license·metadata를 읽는다."""
    result: dict = {"metadata": {}}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return result
    in_metadata = False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")):
            if in_metadata and ":" in line:
                key, value = line.strip().split(":", 1)
                result["metadata"][key.strip()] = _unquote(value)
            continue
        in_metadata = False
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key == "metadata":
            in_metadata = True
            continue
        result[key] = _unquote(value)
    return result


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_lock() -> dict:
    skills = _read_json(LOCK_PATH).get("skills", [])
    if isinstance(skills, dict):
        return {name: entry for name, entry in skills.items() if name and isinstance(entry, dict)}
    if isinstance(skills, list):
        return {
            entry["name"]: entry
            for entry in skills
            if isinstance(entry, dict) and entry.get("name")
        }
    return {}


def load_root_lock() -> dict:
    """저장소 루트 `skills-lock.json`(skills CLI 프로젝트 범위 설치)을 이름별로 읽는다.

    `skills`가 이름→항목 사전(version 2)이거나 name을 가진 항목 목록인 형식을 모두 받는다.
    """
    skills = _read_json(ROOT_LOCK_PATH).get("skills", {})
    if isinstance(skills, dict):
        return {name: entry for name, entry in skills.items() if name and isinstance(entry, dict)}
    if isinstance(skills, list):
        return {
            entry["name"]: entry
            for entry in skills
            if isinstance(entry, dict) and entry.get("name")
        }
    return {}


def _root_lock_source(entry: dict) -> str:
    source = entry.get("source") or ""
    source_type = entry.get("sourceType") or "github"
    if source and "://" not in source and source_type == "github":
        return f"https://github.com/{source}"
    return source


def collect_skills() -> list[dict]:
    lock = load_lock()
    root_lock = load_root_lock()
    records: list[dict] = []
    if not SKILLS_DIR.is_dir():
        return records
    for folder in sorted(SKILLS_DIR.iterdir()):
        skill_md = folder / "SKILL.md"
        if not folder.is_dir() or not skill_md.is_file():
            continue
        front = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
        meta = front.get("metadata") or {}
        lock_entry = lock.get(folder.name)
        root_entry = root_lock.get(folder.name)
        # skills CLI로 프로젝트 범위에 설치한 스킬은 원본 그대로라 frontmatter에
        # metadata.origin이 없다. 루트 skills-lock.json 기록을 external로 본다.
        origin = meta.get("origin") or ("external" if root_entry is not None else "unknown")
        records.append(
            {
                "name": front.get("name") or folder.name,
                "dir": folder.name,
                "description": front.get("description", ""),
                "origin": origin,
                "author": meta.get("author", ""),
                "source": meta.get("source") or _root_lock_source(root_entry or {}),
                "license": front.get("license") or (lock_entry or {}).get("license", ""),
                "lock_registered": lock_entry is not None or root_entry is not None,
                "lock": lock_entry or root_entry,
            }
        )
    return records


def _source_label(url: str) -> str:
    label = re.sub(r"^[a-z]+://", "", url.strip())
    label = re.sub(r"^www\.", "", label)
    label = label.rstrip("/")
    if label.endswith(".git"):
        label = label[:-4]
    if label.startswith("github.com/"):
        label = label[len("github.com/") :]
    return label


def _official_site_cell(record: dict) -> str:
    return OFFICIAL_SITES.get(record["source"], "—")


def _source_license_cell(record: dict) -> str:
    source = record["source"]
    license_name = record["license"]
    if source:
        cell = f"[{_source_label(source)}]({source})"
        cell += f" · {license_name}" if license_name else " · 라이선스 미기재 (소스 저장소 기준)"
        return cell
    if record["origin"] == "custom":
        cell = "자체 작성"
        if record["author"]:
            cell += f" (author: {record['author']})"
        if license_name:
            cell += f" · {license_name}"
        return cell
    cell = "출처 미기재"
    return f"{cell} · {license_name}" if license_name else cell


def _md_cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _grouped(records: list[dict], origin_filter: str) -> dict[str, list[dict]]:
    names = list(ORIGINS)
    names.extend(sorted({r["origin"] for r in records} - set(names)))
    if origin_filter != "all":
        names = [origin_filter]
    grouped: dict[str, list[dict]] = {}
    for origin in names:
        grouped[origin] = sorted(
            (r for r in records if r["origin"] == origin),
            key=lambda r: r["name"].lower(),
        )
    return grouped


def render_groups_markdown(grouped: dict[str, list[dict]]) -> str:
    sections: list[str] = []
    for origin, items in grouped.items():
        lines = [
            f"## {origin} ({len(items)})",
            "",
            "| 이름 | 설명 | 공식 사이트 | 출처/라이선스 | `skills-lock.json` 등록 여부 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for record in items:
            lines.append(
                "| [{name}]({dir}/SKILL.md) | {desc} | {site} | {source} | {lock} |".format(
                    name=record["name"],
                    dir=record["dir"],
                    desc=_md_cell(record["description"]),
                    site=_md_cell(_official_site_cell(record)),
                    source=_md_cell(_source_license_cell(record)),
                    lock="등록" if record["lock_registered"] else "미등록",
                )
            )
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _summary_text(grouped: dict[str, list[dict]]) -> str:
    total = sum(len(items) for items in grouped.values())
    counts = " · ".join(f"{origin} {len(items)}" for origin, items in grouped.items())
    return f"전체 {total}개 — {counts}"


def build_readme(records: list[dict]) -> str:
    grouped = _grouped(records, "all")
    header = "\n".join(
        [
            "# 스킬 목록",
            "",
            "`.agents/skills/<이름>/SKILL.md` 스킬을 출처(`origin`)별로 묶은 표다. "
            "이 문서는 `tools/list-skills/list_skills.py --write`가 각 `SKILL.md` frontmatter와 "
            "`docs/agent/skills-lock.json`, 루트 `skills-lock.json`에서 생성한다. "
            "직접 고치지 말고 원본을 고친 뒤 다시 생성한다.",
            "",
            "- " + _summary_text(grouped),
            "- 조회: `python3 tools/list-skills/list_skills.py --origin external|adapted|custom|all`",
            "- JSON: `python3 tools/list-skills/list_skills.py --format json`",
            "- 최신성 검사: `python3 tools/list-skills/list_skills.py --check`",
            "- 스킬 추가·관리 규칙: `docs/agent/rules/device-and-setup.md` §3",
        ]
    )
    return header + "\n\n" + render_groups_markdown(grouped) + "\n"


def build_json(grouped: dict[str, list[dict]], origin_filter: str) -> dict:
    groups: dict[str, list[dict]] = {}
    for origin, items in grouped.items():
        groups[origin] = [
            {
                "name": record["name"],
                "dir": record["dir"],
                "path": f".agents/skills/{record['dir']}/SKILL.md",
                "description": record["description"],
                "origin": record["origin"],
                "author": record["author"],
                "source": record["source"],
                "official_site": _official_site_cell(record),
                "license": record["license"],
                "lock_registered": record["lock_registered"],
                "lock": record["lock"],
            }
            for record in items
        ]
    total = sum(len(items) for items in groups.values())
    return {
        "origin": origin_filter,
        "total": total,
        "counts": {origin: len(items) for origin, items in groups.items()},
        "groups": groups,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="List .agents/skills grouped by origin from SKILL.md frontmatter and skills-lock.json."
    )
    parser.add_argument(
        "--origin",
        choices=["all", *ORIGINS],
        default="all",
        help="filter by skill origin (default: all)",
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="output format for listing (default: markdown)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help="regenerate .agents/skills/README.md (always all origins)",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if .agents/skills/README.md is out of date",
    )
    args = parser.parse_args(argv)

    records = collect_skills()

    if args.write:
        if args.origin != "all":
            print("--write always writes all origins; omit --origin", file=sys.stderr)
            return 2
        text = build_readme(records)
        with open(README_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"wrote {README_PATH.relative_to(ROOT)} ({len(text.splitlines())} lines)")
        return 0

    if args.check:
        expected = build_readme(records)
        if not README_PATH.exists():
            print(
                "skills README is missing; run python3 tools/list-skills/list_skills.py --write",
                file=sys.stderr,
            )
            return 1
        if README_PATH.read_text(encoding="utf-8", errors="replace") != expected:
            print(
                "skills README is out of date; run python3 tools/list-skills/list_skills.py --write",
                file=sys.stderr,
            )
            return 1
        return 0

    grouped = _grouped(records, args.origin)
    if args.format == "json":
        print(json.dumps(build_json(grouped, args.origin), ensure_ascii=False, indent=2))
    else:
        print(_summary_text(grouped))
        print()
        print(render_groups_markdown(grouped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
