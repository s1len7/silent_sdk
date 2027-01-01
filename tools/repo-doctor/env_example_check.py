# silent-log-exception: repo-doctor --check-env-example report stdout output (read by humans/CI)
"""repo-doctor --check-env-example: env keys read in code vs *.env.example declarations.

Read-only. Scope rules (each *.env.example documents the .env next to it):
- Docker Compose interpolation (${VAR}, ${VAR:?msg}; optional ${VAR:-default} is skipped)
  is checked against the .env.example in the same directory, because Compose loads .env there.
- Python and Node env reads without a fallback are checked against the nearest ancestor
  .env.example; files with no ancestor example (other than the repository root) are skipped.
- PowerShell `Get-SilentSecret -Name 'KEY'` literals are checked against the repository-root
  .env.example, because the helper falls back to <repo>/.env.
"""
from __future__ import annotations

import pathlib
import re

EXAMPLE_SUFFIX = ".env.example"
IGNORED_DIRS = {".git", ".github", ".agents", "node_modules", "__pycache__", "upstream", "tests", "tmp"}
IGNORED_OS_KEYS = {
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR",
    "PATH", "SystemRoot", "windir", "ProgramFiles", "ProgramData",
    "COMPUTERNAME", "USERNAME", "USERDOMAIN", "LANG", "LC_ALL", "TZ",
}
CODE_SUFFIXES = {".ps1", ".yml", ".yaml", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx"}

_EXAMPLE_KEY_LINE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
_COMPOSE_VAR = re.compile(r"(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?[-?+])([^}]*))?\}")
_PY_REQUIRED_READS = (
    re.compile(r"os\.environ\.get\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\)(?!\s*or\b)"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\)(?!\s*or\b)"),
    re.compile(r"os\.environ\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\](?!\s*=(?!=))"),
)
# Assignment, update, and || / ?? fallback expressions do not require the key.
_JS_NOT_REQUIRED = r"(?!\s*(?:[+\-*/%]?=[^=]|\+\+|--|\|\||\?\?))"
_JS_READS = (
    re.compile(r"process\.env\.([A-Za-z_][A-Za-z0-9_]*)\b" + _JS_NOT_REQUIRED),
    re.compile(r"process\.env\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]" + _JS_NOT_REQUIRED),
)
_PS_SECRET_NAME = re.compile(r"Get-SilentSecret\s+-Name\s+[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']")


def _read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def documented_keys(example_path):
    """Keys declared in an example file, including commented-out `# KEY=` entries."""
    keys = set()
    text = pathlib.Path(example_path).read_text(encoding="utf-8", errors="replace")
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            line = line.lstrip("#").strip()
        match = _EXAMPLE_KEY_LINE.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def _iter_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if set(rel.parts) & IGNORED_DIRS:
            continue
        yield path


def find_examples(root):
    return [path for path in _iter_files(root) if path.name.endswith(EXAMPLE_SUFFIX)]


def _nearest_example_dir(path, example_dirs):
    for ancestor in [path.parent, *path.parent.parents]:
        if ancestor in example_dirs:
            return ancestor
    return None


def _compose_required_keys(text):
    keys = set()
    for match in _COMPOSE_VAR.finditer(text):
        key, op = match.group(1), match.group(2)
        if op is None or op in (":?", "?"):
            keys.add(key)
    return keys


def _code_required_keys(path, text):
    keys = set()
    suffix = path.suffix.lower()
    if suffix == ".py":
        for pattern in _PY_REQUIRED_READS:
            keys.update(match.group(1) for match in pattern.finditer(text))
    elif suffix in (".js", ".mjs", ".cjs", ".ts", ".tsx"):
        for pattern in _JS_READS:
            keys.update(match.group(1) for match in pattern.finditer(text))
    return keys - IGNORED_OS_KEYS


def _scope_for(path, suffix, root, example_dirs, sub_example_dirs):
    if suffix == ".ps1":
        return root if root in example_dirs else None
    if suffix in (".yml", ".yaml"):
        return path.parent if path.parent in example_dirs else None
    if path.parent == root:
        return root if root in example_dirs else None
    return _nearest_example_dir(path, sub_example_dirs)


def scan(root):
    """Return (findings, unreadable): findings per example file, skipped unreadable files."""
    root = pathlib.Path(root)
    examples = find_examples(root)
    example_dirs = {example.parent for example in examples}
    sub_example_dirs = example_dirs - {root}
    refs = {example.parent: {} for example in examples}
    unreadable = []
    for path in _iter_files(root):
        if path.name.endswith(EXAMPLE_SUFFIX):
            continue
        if path.name.startswith("test_") or path.name.endswith((".test.mjs", ".test.js")):
            continue
        suffix = path.suffix.lower()
        if suffix not in CODE_SUFFIXES:
            continue
        scope = _scope_for(path, suffix, root, example_dirs, sub_example_dirs)
        if scope is None:
            continue
        try:
            text = _read_text(path)
        except OSError:
            unreadable.append(path.relative_to(root).as_posix())
            continue
        keys = set()
        if suffix == ".ps1":
            keys.update(match.group(1) for match in _PS_SECRET_NAME.finditer(text))
        elif suffix in (".yml", ".yaml"):
            if "services:" in text:
                keys.update(_compose_required_keys(text))
        else:
            keys.update(_code_required_keys(path, text))
        for key in keys:
            refs[scope].setdefault(key, set()).add(path.relative_to(root).as_posix())
    findings = []
    for example in examples:
        documented = documented_keys(example)
        missing = {
            key: sorted(sources)
            for key, sources in refs[example.parent].items()
            if key not in documented
        }
        if missing:
            findings.append({"example": example.relative_to(root).as_posix(), "missing": missing})
    return findings, unreadable


def check(root):
    """Return findings: one dict per example file with keys missing from it."""
    return scan(root)[0]


def main(root):
    root = pathlib.Path(root)
    findings, unreadable = scan(root)
    print("env.example drift check (read-only)")
    total_missing = 0
    for finding in findings:
        missing = finding["missing"]
        total_missing += len(missing)
        print(f"- {finding['example']}: {len(missing)} key(s) referenced in code but not documented")
        for key in sorted(missing):
            sources = missing[key]
            suffix = " ..." if len(sources) > 3 else ""
            print(f"  - {key}: {', '.join(sources[:3])}{suffix}")
    for path in unreadable:
        print(f"- unreadable file skipped: {path}")
    if unreadable:
        print(f"scan incomplete: {len(unreadable)} unreadable file(s)")
    print(f"checked {len(find_examples(root))} example file(s), {total_missing} missing key(s)")
    return 1 if total_missing or unreadable else 0
