#!/usr/bin/env python3
"""Read-only skill inventory against the lock files.

External skills are kept pristine and overwritten on update; custom skills
are excluded. This script only reports, it never installs or edits.
"""
import argparse
import json
import pathlib
import re
import sys


def load_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"WARN: cannot read {path}: {exc}", file=sys.stderr)
        return None


def lock_names(data):
    if not isinstance(data, dict):
        return []
    skills = data.get("skills")
    if isinstance(skills, dict):
        return sorted(skills)
    if isinstance(skills, list):
        return sorted(s.get("name", "?") for s in skills if isinstance(s, dict))
    return []


def origin_of(skill_md):
    try:
        head = skill_md.read_text(encoding="utf-8-sig", errors="ignore")[:2000]
    except OSError:
        return "unknown"
    match = re.search(r"^\s*origin:\s*(\S+)", head, re.M)
    return match.group(1) if match else "unknown"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="repository root")
    args = parser.parse_args()
    repo = pathlib.Path(args.repo).resolve()
    home = pathlib.Path.home()

    project_lock = lock_names(load_json(repo / "skills-lock.json"))
    global_lock = lock_names(load_json(home / ".agents" / ".skill-lock.json"))
    own_lock = lock_names(load_json(repo / "docs" / "agent" / "skills-lock.json"))
    print(f"project lock (skills-lock.json): {len(project_lock)} {project_lock}")
    print(f"global lock (~/.agents/.skill-lock.json): {len(global_lock)} {global_lock}")
    print(f"own record (docs/agent/skills-lock.json): {len(own_lock)} {own_lock}")

    skills_dir = repo / ".agents" / "skills"
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir()):
            skill_md = entry / "SKILL.md"
            if entry.is_dir() and skill_md.is_file():
                origin = origin_of(skill_md)
                locked = entry.name in project_lock or entry.name in own_lock
                action = "exclude-custom" if origin == "custom" else (
                    "report-only-adapted" if origin == "adapted" else "update-candidate")
                print(f"{entry.name}: origin={origin} locked={locked} action={action}")

    plugins = load_json(home / ".claude" / "plugins" / "installed_plugins.json")
    if isinstance(plugins, dict):
        entries = plugins.get("plugins", plugins)
        if isinstance(entries, dict):
            for plugin_id, installs in sorted(entries.items()):
                scopes = [i.get("scope", "?") for i in installs if isinstance(i, dict)] \
                    if isinstance(installs, list) else ["?"]
                print(f"plugin {plugin_id}: scopes={scopes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
