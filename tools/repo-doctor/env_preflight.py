# silent-log-exception: repo-doctor --env preflight report stdout output (read by humans)
"""repo-doctor --env: read-only preflight for hooks path, SILENT_SDK_DIR, env keys, and ports.

Secret values never leave this module as text: each env key is reported only as SET or
MISSING. The check is fast (no repository walk) and changes nothing on disk.
"""
from __future__ import annotations

import os
import pathlib
import re
import subprocess

# Common repository-wide keys that scripts read from the process env or root .env.
KNOWN_ENV_KEYS = (
    "OPEN_AGENT_RELAY_URL",
    "OPEN_AGENT_RELAY_TOKEN",
    "SILENT_INBOX_URL",
    "SILENT_INBOX_TOKEN",
)

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CONFLICT_HEADING = "충돌"


def parse_example_keys(path):
    """Active KEY= declarations in an .env.example file, in file order."""
    keys = []
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return keys
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if KEY_RE.match(key) and key not in keys:
            keys.append(key)
    return keys


def load_dotenv_values(path):
    """Read KEY=value pairs from a .env file. Values must never be printed."""
    values = {}
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not KEY_RE.match(key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def _home_for_user(username):
    """Home directory of a local user from the POSIX passwd database; empty if unknown."""
    try:
        import pwd
    except ImportError:
        return ""
    try:
        return pwd.getpwnam(username).pw_dir or ""
    except KeyError:
        return ""


def resolve_silent_sdk_dir(environ=None):
    """Return (path, source): SILENT_SDK_DIR override, then SUDO_USER home, then $HOME."""
    env = os.environ if environ is None else environ
    override = (env.get("SILENT_SDK_DIR") or "").strip()
    if override:
        return pathlib.Path(override), "env override"
    sudo_user = (env.get("SUDO_USER") or "").strip()
    if sudo_user:
        sudo_home = _home_for_user(sudo_user)
        if sudo_home:
            return pathlib.Path(sudo_home) / "silent_sdk", "sudo default"
    home = (env.get("HOME") or env.get("USERPROFILE") or "").strip()
    if not home:
        home = str(pathlib.Path.home())
    return pathlib.Path(home) / "silent_sdk", "default"


def read_hooks_path(root):
    """Return the configured core.hooksPath for the repository, or None."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "config", "--get", "core.hooksPath"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = done.stdout.strip()
    return value or None


def _parse_device_scopes(cell):
    scopes = []
    for part in cell.split("·"):
        name = re.sub(r"\([^)]*\)", "", part).strip()
        if name:
            scopes.append(name)
    return scopes or [cell.strip()]


def _parse_protocols(cell):
    upper = cell.upper()
    protos = set()
    if "TCP" in upper or "HTTP" in upper or "WS" in upper:
        protos.add("TCP")
    if "UDP" in upper:
        protos.add("UDP")
    if not protos:
        protos.add("TCP")
    return protos


def parse_ports_registry(path):
    """Return (rows, documented_ports) from config/ports.md."""
    rows = []
    documented = set()
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return rows, documented
    section = ""
    conflict_lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if section and CONFLICT_HEADING in section:
            conflict_lines.append(line)
            continue
        if "포트" not in section or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5 or not cells[0].isdigit():
            continue
        rows.append(
            {
                "port": int(cells[0]),
                "service": cells[1],
                "scopes": _parse_device_scopes(cells[2]),
                "protocols": _parse_protocols(cells[3]),
                "source": cells[4].strip("`"),
            }
        )
    # 충돌 절의 제목 줄(`###`)에 적힌 포트만 문서화된 충돌로 본다. 본문의 `file.ps1:53` 같은
    # 출처 줄 번호는 포트가 아니므로 제외한다. 숫자만 적힌 인라인 코드(`9100`)는 살리고
    # 파일·줄 참조처럼 보이는 코드 조각만 지운다.
    for line in conflict_lines:
        if not line.startswith("#"):
            continue
        plain = re.sub(r"`([^`]*)`", lambda m: m.group(1) if m.group(1).isdigit() else " ", line)
        for match in re.findall(r"(?<![\w:./-])(\d{2,5})(?![\w.])", plain):
            if 10 <= int(match) <= 65535:
                documented.add(int(match))
    return rows, documented


def find_port_overlaps(rows, documented_ports):
    """Group table rows that share port, device scope, and protocol."""
    groups = {}
    for row in rows:
        for scope in row["scopes"]:
            for proto in row["protocols"]:
                groups.setdefault((row["port"], proto, scope), []).append(row)
    overlaps = []
    for (port, proto, scope), items in sorted(groups.items()):
        if len(items) < 2:
            continue
        overlaps.append(
            {
                "port": port,
                "protocol": proto,
                "scope": scope,
                "services": [(r["service"], r["source"]) for r in items],
                "documented": port in documented_ports,
            }
        )
    return overlaps


def build_report(root, environ=None, git_config=None):
    """Return (lines, error_count) for the --env report. No secret values in lines."""
    root = pathlib.Path(root)
    env = os.environ if environ is None else environ
    getter = read_hooks_path if git_config is None else git_config
    lines = ["env preflight (read-only)"]
    errors = 0

    hooks = getter(root)
    if hooks == ".githooks":
        lines.append("- hooksPath: .githooks (OK)")
    elif hooks:
        lines.append(f"- hooksPath: {hooks} (WARN: expected .githooks; run: git config core.hooksPath .githooks)")
    else:
        lines.append("- hooksPath: MISSING (WARN: expected .githooks; run: git config core.hooksPath .githooks)")

    sdk_dir, source = resolve_silent_sdk_dir(env)
    if sdk_dir.is_dir():
        lines.append(f"- SILENT_SDK_DIR: {sdk_dir} ({source}, OK)")
    else:
        lines.append(f"- SILENT_SDK_DIR: {sdk_dir} ({source}, WARN: directory not found)")

    keys = list(KNOWN_ENV_KEYS)
    for key in parse_example_keys(root / ".env.example"):
        if key not in keys:
            keys.append(key)
    dotenv_values = {}
    candidates = [root / ".env", sdk_dir / ".env"]
    for candidate in candidates:
        if not candidate.is_file():
            continue
        for key, value in load_dotenv_values(candidate).items():
            if value:
                dotenv_values.setdefault(key, value)
    set_count = 0
    for key in keys:
        env_value = (env.get(key) or "").strip()
        is_set = bool(env_value) or bool(dotenv_values.get(key))
        set_count += 1 if is_set else 0
        lines.append(f"- env key {key}: {'SET' if is_set else 'MISSING'}")
    lines.append(f"- env keys: {len(keys)} checked, {set_count} SET, {len(keys) - set_count} MISSING")

    ports_md = root / "config" / "ports.md"
    if ports_md.is_file():
        rows, documented = parse_ports_registry(ports_md)
        overlaps = find_port_overlaps(rows, documented)
        for overlap in overlaps:
            services = ", ".join(service for service, _ in overlap["services"])
            label = "WARN, documented in config/ports.md" if overlap["documented"] else "ERROR, undocumented"
            if not overlap["documented"]:
                errors += 1
            lines.append(
                f"- port overlap ({label}): {overlap['port']}/{overlap['protocol']} "
                f"on {overlap['scope']}: {services}"
            )
        lines.append(f"- ports registry: {len(rows)} entries, {len(overlaps)} overlap(s), {errors} undocumented")
    else:
        lines.append("- ports registry: config/ports.md not found (SKIP)")

    lines.append("env preflight: " + ("ERROR" if errors else "OK"))
    return lines, errors


def main(root, environ=None, git_config=None):
    lines, errors = build_report(root, environ=environ, git_config=git_config)
    for line in lines:
        print(line)
    return 1 if errors else 0
