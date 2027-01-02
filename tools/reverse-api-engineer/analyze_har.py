#!/usr/bin/env python3
"""Offline analyzer for HAR captures using open-source security rules.

This is a thin adapter, not a home-grown signature engine:

* Request attack detection is delegated to the official OWASP Core Rule Set
  (CRS, Apache-2.0) files vendored under ``upstream/coreruleset/``.  Only the
  PL1 ``SecRule`` subset needed for HTTP request metadata is evaluated with the
  Python standard library.
* Secret/credential exposure detection is delegated to the official gitleaks
  configuration (MIT) vendored under ``upstream/gitleaks/``.
* The only local heuristic is a frequency check for repeated 401/403
  responses on the same path (``AUTH_BRUTE_OR_PROBE``), because brute-force
  correlation is not a pattern-matching rule in CRS.

No network calls are made.  Sensitive values are always masked as
``<redacted>`` in text and JSON output.

silent-log-exception: CLI report output goes to stdout/stderr by design; this
analyzer never writes log files.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import gzip
import html
import json
import math
import posixpath
import re
import sys
import tomllib
import warnings
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

TOOL_DIR = Path(__file__).resolve().parent
DEFAULT_CRS_DIR = TOOL_DIR / "upstream" / "coreruleset" / "rules"
DEFAULT_GITLEAKS_CONFIG = TOOL_DIR / "upstream" / "gitleaks" / "gitleaks.toml"
CRS_VERSION = "4.32.0"
GITLEAKS_VERSION = "8.30.1"

CRS_RULE_FILES = (
    "REQUEST-913-SCANNER-DETECTION.conf",
    "REQUEST-930-APPLICATION-ATTACK-LFI.conf",
    "REQUEST-932-APPLICATION-ATTACK-RCE.conf",
    "REQUEST-934-APPLICATION-ATTACK-GENERIC.conf",
    "REQUEST-941-APPLICATION-ATTACK-XSS.conf",
    "REQUEST-942-APPLICATION-ATTACK-SQLI.conf",
)

SENSITIVE_HEADER_NAMES = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "x-session-token",
    "x-csrf-token",
    "x-xsrf-token",
}

SENSITIVE_QUERY_NAMES = {
    "access_token",
    "api_key",
    "apikey",
    "auth",
    "authorization",
    "bearer",
    "cookie",
    "credential",
    "jwt",
    "key",
    "passwd",
    "password",
    "refresh_token",
    "secret",
    "session",
    "sessionid",
    "sid",
    "token",
}

AUTH_FAILURE_STATUSES = {401, 403}
AUTH_FAILURE_THRESHOLD = 3


class HarAnalyzerError(Exception):
    """Input/parsing error that maps to exit code 2."""


@dataclass
class CrsRule:
    rule_id: str
    source_rule_id: str
    category: str
    severity: str
    message: str
    variables: list[str]
    operator: str
    operator_arg: str
    negated: bool
    transforms: list[str]
    tags: list[str]
    regex: re.Pattern[str] | None = None
    data_file: str | None = None
    data_regex: re.Pattern[str] | None = None
    pattern_label: str = ""


@dataclass
class GitleaksRule:
    rule_id: str
    description: str
    regex: re.Pattern[str]
    keywords: list[str]
    entropy: float | None = None
    allowlist_regexes: list[re.Pattern[str]] = field(default_factory=list)
    stopwords: list[str] = field(default_factory=list)
    secret_group: int | None = None


@dataclass
class EntryContext:
    index: int
    method: str
    url: str
    raw_url: str
    path: str
    query: str
    request_headers: list[tuple[str, str]]
    request_body: str
    response_status: int | None
    response_headers: list[tuple[str, str]]
    response_body: str
    duration_ms: float
    variables: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    transform_cache: dict[tuple[tuple[str, ...], str], str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# OWASP CRS rule loading
# ---------------------------------------------------------------------------


def _join_continuation_lines(text: str) -> list[str]:
    statements: list[str] = []
    current = ""
    for raw_line in text.splitlines():
        line = raw_line.lstrip() if current else raw_line
        if not current and (not line.strip() or line.lstrip().startswith("#")):
            continue
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            current += stripped[:-1]
            continue
        current += stripped
        statements.append(current.strip())
        current = ""
    if current.strip():
        statements.append(current.strip())
    return statements


def _read_quoted(text: str, start: int) -> tuple[str, int]:
    if start >= len(text) or text[start] != '"':
        raise ValueError("expected quoted string")
    i = start + 1
    out: list[str] = []
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] == '"':
            out.append('"')
            i += 2
            continue
        if ch == '"':
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    raise ValueError("unterminated quoted string")


def _parse_secrule(statement: str) -> tuple[str, str, str] | None:
    if not statement.startswith("SecRule "):
        return None
    rest = statement[len("SecRule ") :].lstrip()
    match = re.match(r"\S+", rest)
    if not match:
        return None
    variables = match.group(0)
    rest = rest[match.end() :].lstrip()
    try:
        operator, end = _read_quoted(rest, 0)
    except ValueError:
        return None
    rest = rest[end:].lstrip()
    actions = ""
    if rest.startswith('"'):
        try:
            actions, _ = _read_quoted(rest, 0)
        except ValueError:
            return None
    return variables, operator, actions


def _split_actions(actions: str) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    in_single = False
    for ch in actions:
        if ch == "'":
            in_single = not in_single
            current.append(ch)
        elif ch == "," and not in_single:
            item = "".join(current).strip()
            if item:
                items.append(item)
            current = []
        else:
            current.append(ch)
    tail = "".join(current).strip()
    if tail:
        items.append(tail)
    return items


def _unquote_action_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1]
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1]
    return value


def _parse_actions(actions: str) -> dict[str, Any]:
    parsed: dict[str, Any] = {"tags": [], "transforms": [], "setvars": []}
    for item in _split_actions(actions):
        if item.startswith("t:"):
            parsed["transforms"].append(item[2:].strip())
        elif item.startswith("tag:"):
            parsed["tags"].append(_unquote_action_value(item[4:]))
        elif item.startswith("setvar:"):
            parsed["setvars"].append(_unquote_action_value(item[7:]))
        elif item.startswith("msg:"):
            parsed["msg"] = _unquote_action_value(item[4:])
        elif item.startswith("severity:"):
            parsed["severity"] = _unquote_action_value(item[9:])
        elif item.startswith("id:"):
            parsed["id"] = item[3:].strip()
        else:
            key = item.split(":", 1)[0].strip()
            parsed.setdefault(key, []).append(item.split(":", 1)[1] if ":" in item else "")
    return parsed


def _normalize_pcre(pattern: str) -> str:
    # PCRE2 \x{...} is not accepted by Python's re module.
    def _hex_repl(match: re.Match[str]) -> str:
        try:
            code = int(match.group(1), 16)
        except ValueError:
            return match.group(0)
        if 0 <= code <= 0x10FFFF:
            return chr(code)
        return match.group(0)

    normalized = re.sub(r"\\x\{([0-9A-Fa-f]+)\}", _hex_repl, pattern)
    normalized = normalized.replace(r"\z", r"\Z")
    # Python requires global inline flags at the very start of the pattern.
    # Hoist every inline flag group such as (?i) to the front so RE2-style
    # patterns with a later (?i) still compile.
    flag_letters: set[str] = set()

    def _collect_flag(match: re.Match[str]) -> str:
        flag_letters.update(match.group(1))
        return ""

    normalized = re.sub(r"\(\?([aiLmsux]+)\)", _collect_flag, normalized)
    if flag_letters:
        normalized = "(?" + "".join(sorted(flag_letters)) + ")" + normalized
    return normalized


def _load_data_phrases(path: Path) -> re.Pattern[str] | None:
    phrases: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        phrases.append(line)
    if not phrases:
        return None
    # Longest first so the alternation behaves like phrase matching.
    phrases = sorted(set(phrases), key=len, reverse=True)
    return re.compile("|".join(re.escape(p) for p in phrases))


def _crs_category(tags: list[str], source_rule_id: str) -> str:
    if "attack-sqli" in tags:
        return "SQLI"
    if "attack-xss" in tags:
        return "XSS"
    if "attack-lfi" in tags:
        if source_rule_id in {"930130", "930140"}:
            return "AUTH_BRUTE_OR_PROBE"
        return "PATH_TRAVERSAL"
    if "attack-rce" in tags or "attack-ssrf" in tags:
        return "SSRF_OR_CMDI"
    if "attack-reputation-scanner" in tags:
        return "AUTH_BRUTE_OR_PROBE"
    for tag in tags:
        if tag.startswith("attack-"):
            return tag[len("attack-") :].replace("-", "_").upper()
    return "WEB_ATTACK"


def _is_detection_rule(actions: dict[str, Any]) -> bool:
    tags = actions.get("tags", [])
    if "OWASP_CRS" not in tags:
        return False
    if not any(tag.startswith("attack-") for tag in tags):
        return False
    paranoia_tags = [t for t in tags if t.startswith("paranoia-level/")]
    if paranoia_tags and "paranoia-level/1" not in paranoia_tags:
        return False
    # Keep rules that participate in CRS anomaly scoring or block.  Collector
    # rules (pass, score in auxiliary TX variables) are not findings by
    # themselves.
    scores = any("anomaly_score" in value for value in actions.get("setvars", []))
    blocking = "block" in actions or "deny" in actions
    return scores or blocking


def _parse_rule_operator(operator: str) -> tuple[bool, str, str] | None:
    negated = operator.startswith("!")
    if negated:
        operator = operator[1:]
    if not operator.startswith("@"):
        return None
    parts = operator.split(" ", 1)
    name = parts[0][1:]
    arg = parts[1] if len(parts) > 1 else ""
    return negated, name, arg


def load_crs_rules(crs_dir: Path) -> tuple[list[CrsRule], dict[str, Any]]:
    if not crs_dir.is_dir():
        raise HarAnalyzerError(
            f"OWASP CRS rules directory not found: {crs_dir}. "
            "Vendor the official coreruleset/coreruleset v4.32.0 rules under "
            "tools/reverse-api-engineer/upstream/coreruleset/rules/ or pass --crs-dir."
        )
    missing_files = [name for name in CRS_RULE_FILES if not (crs_dir / name).is_file()]
    if missing_files:
        raise HarAnalyzerError(
            "OWASP CRS rule files missing from " + str(crs_dir) + ": " + ", ".join(missing_files)
        )

    rules: list[CrsRule] = []
    skipped: list[dict[str, str]] = []
    data_cache: dict[str, re.Pattern[str] | None] = {}

    for file_name in CRS_RULE_FILES:
        text = (crs_dir / file_name).read_text(encoding="utf-8", errors="replace")
        for statement in _join_continuation_lines(text):
            parsed = _parse_secrule(statement)
            if parsed is None:
                if statement.startswith("SecRule "):
                    skipped.append({
                        "rule_id": "(unparsed)",
                        "reason": f"unparseable SecRule statement: {statement[:80]}",
                    })
                continue
            variables, operator, actions_text = parsed
            actions = _parse_actions(actions_text)
            if not _is_detection_rule(actions):
                continue
            rule_id = str(actions.get("id", "")).strip()
            if not rule_id:
                continue
            if any(var.startswith("TX:") for var in variables.split("|")):
                continue
            op_parts = _parse_rule_operator(operator)
            if op_parts is None:
                continue
            negated, op_name, op_arg = op_parts
            if op_name == "lt":
                continue
            if any(var.startswith("TX:") for var in op_arg.split("|")):
                continue

            tags = actions.get("tags", [])
            category = _crs_category(tags, rule_id)
            severity = str(actions.get("severity", "WARNING")).lower()
            message = str(actions.get("msg", "")).strip() or rule_id
            transforms = actions.get("transforms", [])

            crs_rule = CrsRule(
                rule_id=rule_id,
                source_rule_id=rule_id,
                category=category,
                severity=severity,
                message=message,
                variables=variables.split("|"),
                operator=op_name,
                operator_arg=op_arg,
                negated=negated,
                transforms=transforms,
                tags=tags,
                pattern_label="@" + op_name,
            )

            if op_name == "rx":
                try:
                    crs_rule.regex = re.compile(_normalize_pcre(op_arg))
                except re.error as exc:
                    skipped.append({"rule_id": rule_id, "reason": f"regex unsupported: {exc}"})
                    continue
            elif op_name == "pmFromFile":
                data_name = op_arg.strip()
                if data_name not in data_cache:
                    data_path = crs_dir / data_name
                    data_cache[data_name] = (
                        _load_data_phrases(data_path) if data_path.is_file() else None
                    )
                compiled = data_cache[data_name]
                if compiled is None:
                    skipped.append({"rule_id": rule_id, "reason": f"data file missing: {data_name}"})
                    continue
                crs_rule.data_file = data_name
                crs_rule.data_regex = compiled
                crs_rule.pattern_label = "@pmFromFile " + data_name
            elif op_name in {"pm", "contains", "beginsWith", "startsWith", "endsWith", "eq", "streq"}:
                pass
            else:
                skipped.append({"rule_id": rule_id, "reason": f"operator unsupported: @{op_name}"})
                continue
            rules.append(crs_rule)

    meta = {
        "version": CRS_VERSION,
        "source": "coreruleset/coreruleset",
        "license": "Apache-2.0",
        "rule_files": list(CRS_RULE_FILES),
        "rules_evaluated": len(rules),
        "rules_skipped": len(skipped),
        "skipped": skipped,
    }
    return rules, meta


# ---------------------------------------------------------------------------
# gitleaks configuration loading
# ---------------------------------------------------------------------------


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def load_gitleaks_rules(config_path: Path) -> tuple[list[GitleaksRule], dict[str, Any]]:
    if not config_path.is_file():
        raise HarAnalyzerError(
            f"gitleaks configuration not found: {config_path}. "
            "Vendor gitleaks v8.30.1 config/gitleaks.toml under "
            "tools/reverse-api-engineer/upstream/gitleaks/ or pass --gitleaks-config."
        )
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise HarAnalyzerError(f"cannot parse gitleaks configuration: {exc}") from exc

    rules: list[GitleaksRule] = []
    skipped: list[dict[str, str]] = []
    for raw in data.get("rules", []):
        rule_id = str(raw.get("id", ""))
        if not rule_id:
            continue
        pattern = raw.get("regex")
        if not pattern or raw.get("path"):
            skipped.append({"rule_id": rule_id, "reason": "path-only rule not applicable to HTTP content"})
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                compiled = re.compile(_normalize_pcre(pattern))
        except re.error as exc:
            skipped.append({"rule_id": rule_id, "reason": f"regex unsupported: {exc}"})
            continue
        allowlist_regexes: list[re.Pattern[str]] = []
        stopwords: list[str] = []
        for allow in raw.get("allowlists", []) or []:
            # Path-only allowlists do not apply to HAR query/body content.
            if allow.get("paths") and not allow.get("regexes"):
                continue
            for allow_re in allow.get("regexes", []) or []:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", FutureWarning)
                        allowlist_regexes.append(re.compile(_normalize_pcre(allow_re)))
                except re.error as exc:
                    skipped.append({
                        "rule_id": rule_id,
                        "reason": f"allowlist regex unsupported: {exc}",
                    })
                    continue
            stopwords.extend(str(word).lower() for word in allow.get("stopwords", []) or [])
        rules.append(
            GitleaksRule(
                rule_id=rule_id,
                description=str(raw.get("description", "")),
                regex=compiled,
                keywords=[str(k).lower() for k in raw.get("keywords", []) or []],
                entropy=float(raw["entropy"]) if "entropy" in raw else None,
                allowlist_regexes=allowlist_regexes,
                stopwords=stopwords,
                secret_group=int(raw["secretGroup"]) if "secretGroup" in raw else None,
            )
        )
    meta = {
        "version": GITLEAKS_VERSION,
        "source": "gitleaks/gitleaks",
        "license": "MIT",
        "rules_evaluated": len(rules),
        "rules_skipped": len(skipped),
        "skipped": skipped,
    }
    return rules, meta


# ---------------------------------------------------------------------------
# HAR loading and request/response variable extraction
# ---------------------------------------------------------------------------


def _header_pairs(raw_headers: Any) -> list[tuple[str, str]]:
    headers: list[tuple[str, str]] = []
    if not isinstance(raw_headers, list):
        return headers
    for item in raw_headers:
        if isinstance(item, dict):
            name = item.get("name")
            value = item.get("value")
            if isinstance(name, str) and isinstance(value, str):
                headers.append((name, value))
    return headers


def _cookie_pairs(cookie_header: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for part in cookie_header.split(";"):
        if "=" in part:
            name, value = part.split("=", 1)
            pairs.append((name.strip(), value.strip()))
    return pairs


def _flatten_json_values(value: Any, prefix: str, out: list[tuple[str, str]]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            _flatten_json_values(child, f"{prefix}.{key}" if prefix else str(key), out)
    elif isinstance(value, list):
        for idx, child in enumerate(value):
            _flatten_json_values(child, f"{prefix}.{idx}", out)
    elif value is not None:
        out.append((prefix or "json", str(value)))


def _build_variables(
    method: str,
    raw_url: str,
    request_headers: list[tuple[str, str]],
    request_body: str,
    content_type: str,
) -> dict[str, list[tuple[str, str]]]:
    split = urllib.parse.urlsplit(raw_url)
    raw_path = split.path or "/"
    decoded_path = urllib.parse.unquote(raw_path)
    raw_uri = raw_path + (("?" + split.query) if split.query else "")
    query_pairs = urllib.parse.parse_qsl(split.query, keep_blank_values=True)

    args: list[tuple[str, str]] = [(name, value) for name, value in query_pairs]
    if request_body:
        lowered_type = content_type.lower()
        if "application/x-www-form-urlencoded" in lowered_type or (
            not lowered_type and "=" in request_body and "&" in request_body
        ):
            args.extend(urllib.parse.parse_qsl(request_body, keep_blank_values=True))
        elif "json" in lowered_type:
            try:
                _flatten_json_values(json.loads(request_body), "", args)
            except (ValueError, TypeError):  # non-JSON body: keep query/form args only
                pass

    cookies: list[tuple[str, str]] = []
    headers_by_name: dict[str, list[str]] = {}
    for name, value in request_headers:
        headers_by_name.setdefault(name.lower(), []).append(value)
        if name.lower() == "cookie":
            cookies.extend(_cookie_pairs(value))

    variables: dict[str, list[tuple[str, str]]] = {
        "REQUEST_METHOD": [("REQUEST_METHOD", method)],
        "REQUEST_URI_RAW": [("REQUEST_URI_RAW", raw_uri)],
        "REQUEST_URI": [("REQUEST_URI", raw_uri)],
        "REQUEST_FILENAME": [("REQUEST_FILENAME", decoded_path)],
        "REQUEST_BASENAME": [("REQUEST_BASENAME", posixpath.basename(decoded_path))],
        "QUERY_STRING": [("QUERY_STRING", split.query)],
        "REQUEST_LINE": [("REQUEST_LINE", f"{method} {raw_uri} HTTP/1.1")],
        "REQUEST_BODY": [("REQUEST_BODY", request_body)],
        "ARGS": [(f"ARGS:{name}", value) for name, value in args],
        "ARGS_NAMES": [(f"ARGS_NAMES:{name}", name) for name, _ in args],
        "REQUEST_COOKIES": [(f"REQUEST_COOKIES:{name}", value) for name, value in cookies],
        "REQUEST_COOKIES_NAMES": [(f"REQUEST_COOKIES_NAMES:{name}", name) for name, _ in cookies],
        "REQUEST_HEADERS": [(f"REQUEST_HEADERS:{name}", value) for name, value in request_headers],
    }
    for header_name, values in headers_by_name.items():
        variables[f"REQUEST_HEADERS:{header_name}"] = [
            (f"REQUEST_HEADERS:{header_name}", value) for value in values
        ]
    return variables


def _select_variables(
    variables: dict[str, list[tuple[str, str]]], expression: str
) -> list[tuple[str, str]]:
    positives: list[str] = []
    negatives: list[str] = []
    for token in expression.split("|"):
        token = token.strip()
        if not token:
            continue
        if token.startswith("!"):
            negatives.append(token[1:])
        else:
            positives.append(token)

    selected: list[tuple[str, str]] = []
    for token in positives:
        token_lower = token.lower()
        if token_lower.startswith("xml:") or token_lower in {"files", "files_names"}:
            continue
        if ":" in token:
            collection, selector = token.split(":", 1)
            if collection.upper() == "REQUEST_HEADERS":
                values = variables.get("REQUEST_HEADERS:" + selector.lower(), [])
            elif collection.upper() in {"REQUEST_COOKIES", "ARGS"}:
                prefix = collection.upper() + ":" + selector
                values = [v for v in variables.get(collection.upper(), []) if v[0] == prefix]
            else:
                values = variables.get(token, [])
        else:
            values = variables.get(token.upper(), [])
        selected.extend(values)

    if not negatives:
        return selected

    filtered: list[tuple[str, str]] = []
    for name, value in selected:
        drop = False
        for negative in negatives:
            neg_lower = negative.lower()
            if neg_lower.startswith("request_headers:"):
                header = neg_lower.split(":", 1)[1]
                if name.lower() == f"request_headers:{header}":
                    drop = True
            elif negative.startswith("ARGS_NAMES:/") and negative.endswith("/"):
                pattern = _normalize_pcre(negative[len("ARGS_NAMES:/") : -1])
                try:
                    if re.search(pattern, name.split(":", 1)[1]):
                        drop = True
                except re.error:  # unsupported exclusion regex is ignored safely
                    pass
        if not drop:
            filtered.append((name, value))
    return filtered


def _load_entries(har_path: Path) -> tuple[list[EntryContext], dict[str, Any], list[str]]:
    try:
        raw_text = har_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HarAnalyzerError(f"cannot read HAR file: {exc}") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise HarAnalyzerError(f"invalid HAR JSON: {exc.msg} at line {exc.lineno} column {exc.colno}") from exc
    if not isinstance(data, dict):
        raise HarAnalyzerError("invalid HAR: top-level JSON value must be an object")
    log = data.get("log")
    if not isinstance(log, dict):
        raise HarAnalyzerError("invalid HAR: missing log object")
    entries_raw = log.get("entries")
    if entries_raw is None:
        raise HarAnalyzerError("invalid HAR: missing log.entries array")
    if not isinstance(entries_raw, list):
        raise HarAnalyzerError("invalid HAR: log.entries must be an array")

    entries: list[EntryContext] = []
    entry_warnings: list[str] = []
    for index, entry in enumerate(entries_raw):
        if not isinstance(entry, dict):
            raise HarAnalyzerError(f"invalid HAR: entry {index} must be an object")
        request = entry.get("request")
        response = entry.get("response")
        if not isinstance(request, dict) or not isinstance(response, dict):
            raise HarAnalyzerError(f"invalid HAR: entry {index} is missing request/response")
        raw_url = request.get("url")
        method = request.get("method")
        if not isinstance(raw_url, str) or not isinstance(method, str):
            raise HarAnalyzerError(f"invalid HAR: entry {index} has invalid request method/url")

        request_headers = _header_pairs(request.get("headers"))
        response_headers = _header_pairs(response.get("headers"))

        post_data = request.get("postData") if isinstance(request.get("postData"), dict) else {}
        request_body = post_data.get("text") if isinstance(post_data.get("text"), str) else ""
        content_type = str(post_data.get("mimeType", ""))

        content = response.get("content") if isinstance(response.get("content"), dict) else {}
        response_body = ""
        if isinstance(content.get("text"), str):
            response_body = content["text"]
            if str(content.get("encoding", "")).lower() == "base64":
                try:
                    decoded = base64.b64decode(response_body, validate=False)
                    if str(content.get("mimeType", "")).lower() == "application/gzip":
                        decoded = gzip.decompress(decoded)
                    response_body = decoded.decode("utf-8", errors="replace")
                except (binascii.Error, OSError, ValueError) as exc:
                    entry_warnings.append(
                        f"entry {index}: response content decode failed "
                        f"({type(exc).__name__}: {exc})"
                    )
                    response_body = ""
        elif content.get("text") is None and isinstance(content.get("size"), int) and content["size"] > 0:
            response_body = ""

        status = response.get("status")
        status_int = status if isinstance(status, int) else None
        duration = entry.get("time")
        if not isinstance(duration, (int, float)):
            timings = entry.get("timings")
            duration = sum(
                v for v in timings.values() if isinstance(v, (int, float)) and v >= 0
            ) if isinstance(timings, dict) else 0.0

        split = urllib.parse.urlsplit(raw_url)
        path = split.path or "/"
        variables = _build_variables(method, raw_url, request_headers, request_body, content_type)
        entries.append(
            EntryContext(
                index=index,
                method=method.upper(),
                url=raw_url,
                raw_url=raw_url,
                path=path,
                query=split.query,
                request_headers=request_headers,
                request_body=request_body,
                response_status=status_int,
                response_headers=response_headers,
                response_body=response_body,
                duration_ms=float(duration),
                variables=variables,
            )
        )

    return entries, log, entry_warnings


# ---------------------------------------------------------------------------
# Transformations (ModSecurity/CRS t: actions)
# ---------------------------------------------------------------------------


def _js_decode(value: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        body = match.group(1)
        if body.startswith("u{"):
            try:
                return chr(int(body[2:].rstrip("}"), 16))
            except (ValueError, OverflowError):
                return match.group(0)
        if body.startswith(("x", "u")):
            try:
                return chr(int(body[1:], 16))
            except (ValueError, OverflowError):
                return match.group(0)
        escapes = {
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "b": "\b",
            "f": "\f",
            "v": "\v",
            "0": "\x00",
            "\\": "\\",
            "'": "'",
            '"': '"',
        }
        return escapes.get(body, match.group(0))

    return re.sub(r"\\(u\{[0-9a-fA-F]+\}|[xu][0-9a-fA-F]{2,4}|[nrtbfv0\\'\"])", _replace, value)


def _css_decode(value: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        try:
            return chr(int(match.group(1), 16))
        except (ValueError, OverflowError):
            return match.group(0)

    return re.sub(r"\\([0-9a-fA-F]{1,6})\s?", _replace, value)


def _url_decode_uni(value: str) -> str:
    def _uni(match: re.Match[str]) -> str:
        try:
            return chr(int(match.group(1), 16))
        except (ValueError, OverflowError):
            return match.group(0)

    value = re.sub(r"%[uU]([0-9a-fA-F]{4})", _uni, value)
    return urllib.parse.unquote(value, errors="replace")


def _escape_seq_decode(value: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        body = match.group(1)
        if body.startswith("x"):
            return chr(int(body[1:], 16))
        if re.fullmatch(r"[0-7]{1,3}", body):
            return chr(int(body, 8))
        mapping = {
            "a": "\a",
            "b": "\b",
            "f": "\f",
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "v": "\v",
            "\\": "\\",
            "'": "'",
            '"': '"',
            "?": "?",
        }
        return mapping.get(body, match.group(0))

    return re.sub(r"\\(x[0-9a-fA-F]{2}|[0-7]{1,3}|[abfnrtv\\'\"?])", _replace, value)


def _base64_decode(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 4 or len(cleaned) % 4 != 0:
        return value
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", cleaned):
        return value
    try:
        raw = base64.b64decode(cleaned, validate=True)
        decoded = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return value
    return decoded


def _normalize_path(value: str) -> str:
    value = value.replace("\\", "/")
    while "//" in value:
        value = value.replace("//", "/")
    normalized = posixpath.normpath(value)
    if value.startswith("/") and not normalized.startswith("/"):
        normalized = "/" + normalized
    return normalized


def _cmd_line(value: str) -> str:
    value = re.sub(r'[\\"\'^]', "", value)
    return value


def _apply_transforms(value: str, transforms: list[str]) -> str:
    result = value
    for name in transforms:
        if name == "none":
            continue
        if name == "lowercase":
            result = result.lower()
        elif name in {"urlDecode", "urlDecodeUni"}:
            result = _url_decode_uni(result)
        elif name == "utf8toUnicode":
            try:
                result = result.encode("latin-1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):  # keep non-UTF-8 bytes unchanged
                pass
        elif name == "htmlEntityDecode":
            result = html.unescape(result)
        elif name == "jsDecode":
            result = _js_decode(result)
        elif name == "cssDecode":
            result = _css_decode(result)
        elif name == "escapeSeqDecode":
            result = _escape_seq_decode(result)
        elif name == "removeNulls":
            result = result.replace("\x00", "")
        elif name == "removeWhitespace":
            result = re.sub(r"\s+", "", result)
        elif name == "compressWhitespace":
            result = re.sub(r"\s+", " ", result).strip()
        elif name == "removeCommentsChar":
            result = re.sub(r"/\*|\*/|<!--|-->|--|#", "", result)
        elif name == "replaceComments":
            result = re.sub(r"/\*.*?\*/", " ", result, flags=re.S)
        elif name == "cmdLine":
            result = _cmd_line(result)
        elif name in {"normalizePath", "normalizePathWin"}:
            result = _normalize_path(result)
        elif name == "base64Decode":
            result = _base64_decode(result)
        else:
            # Unknown transformations conservatively leave the value as is.
            continue
    return result


# ---------------------------------------------------------------------------
# Rule evaluation
# ---------------------------------------------------------------------------


def _evaluate_crs_operator(rule: CrsRule, value: str) -> tuple[bool, re.Match[str] | None]:
    if rule.operator == "rx":
        match = rule.regex.search(value) if rule.regex else None
        matched = match is not None
    elif rule.operator == "pmFromFile":
        match = rule.data_regex.search(value) if rule.data_regex else None
        matched = match is not None
    elif rule.operator == "pm":
        phrases = [p for p in rule.operator_arg.split() if p]
        matched = any(p in value for p in phrases)
        match = None
    elif rule.operator == "contains":
        matched = rule.operator_arg in value
        match = None
    elif rule.operator in {"beginsWith", "startsWith"}:
        matched = value.startswith(rule.operator_arg)
        match = None
    elif rule.operator == "endsWith":
        matched = value.endswith(rule.operator_arg)
        match = None
    elif rule.operator in {"eq", "streq"}:
        matched = value == rule.operator_arg
        match = None
    else:
        matched = False
        match = None
    if rule.negated:
        return (not matched), None
    return matched, match


def _transformed_value(entry: EntryContext, raw: str, transforms: list[str]) -> str:
    key = (tuple(transforms), raw)
    cached = entry.transform_cache.get(key)
    if cached is None:
        cached = _apply_transforms(raw, transforms)
        entry.transform_cache[key] = cached
    return cached


def _scan_crs_entry(entry: EntryContext, rules: list[CrsRule]) -> list[dict[str, Any]]:
    detections: list[dict[str, Any]] = []
    for rule in rules:
        selected = _select_variables(entry.variables, "|".join(rule.variables))
        for location, raw_value in selected:
            value = _transformed_value(entry, raw_value, rule.transforms)
            matched, _ = _evaluate_crs_operator(rule, value)
            if matched:
                detections.append(
                    {
                        "rule_id": rule.category,
                        "source_rule_id": rule.source_rule_id,
                        "source": f"OWASP CRS {CRS_VERSION}",
                        "severity": rule.severity,
                        "message": rule.message,
                        "entry_index": entry.index,
                        "method": entry.method,
                        "url": _sanitize_url(entry.raw_url, sensitive_values=_sensitive_values(entry)),
                        "location": location,
                        "pattern": rule.pattern_label,
                    }
                )
                break
    return detections


def _gitleaks_rule_matches(
    rule: GitleaksRule, text: str, lowered_text: str
) -> list[tuple[int, int, str]]:
    if rule.keywords and not any(keyword in lowered_text for keyword in rule.keywords):
        return []
    matches: list[tuple[int, int, str]] = []
    for match in rule.regex.finditer(text):
        if rule.secret_group is not None and match.lastindex and rule.secret_group <= match.lastindex:
            secret = match.group(rule.secret_group) or match.group(0)
        elif match.lastindex:
            secret = match.group(1) or match.group(0)
        else:
            secret = match.group(0)
        if rule.entropy is not None and _shannon_entropy(secret) < rule.entropy:
            continue
        lowered_secret = secret.lower()
        if any(word in lowered_secret for word in rule.stopwords):
            continue
        if any(allow.search(secret) or allow.search(match.group(0)) for allow in rule.allowlist_regexes):
            continue
        matches.append((match.start(), match.end(), secret))
    return matches


def _scan_gitleaks_text(
    rule_list: list[GitleaksRule], text: str, location: str
) -> list[tuple[str, str, str]]:
    if not text:
        return []
    lowered = text.lower()
    found: list[tuple[str, str, str]] = []
    for rule in rule_list:
        for _, _, _ in _gitleaks_rule_matches(rule, text, lowered):
            found.append((rule.rule_id, rule.description, location))
            break
    return found


def _sensitive_values(entry: EntryContext) -> list[str]:
    values: list[str] = []
    for name, value in entry.request_headers + entry.response_headers:
        lowered = name.lower()
        if lowered in SENSITIVE_HEADER_NAMES:
            values.append(value)
            if lowered in {"authorization", "proxy-authorization"} and " " in value:
                values.append(value.split(" ", 1)[1].strip())
            if lowered == "cookie":
                values.extend(cookie_value for _, cookie_value in _cookie_pairs(value))
        elif lowered == "set-cookie" and "=" in value:
            values.append(value.split("=", 1)[1].split(";", 1)[0].strip())
    return [value for value in values if len(value) >= 4]


def _sanitize_url(
    raw_url: str,
    gitleaks_rules: list[GitleaksRule] | None = None,
    sensitive_values: list[str] | None = None,
) -> str:
    split = urllib.parse.urlsplit(raw_url)
    pairs = urllib.parse.parse_qsl(split.query, keep_blank_values=True)
    sanitized_pairs: list[tuple[str, str]] = []
    for name, value in pairs:
        lowered = name.lower()
        masked = lowered in SENSITIVE_QUERY_NAMES
        if not masked and sensitive_values:
            masked = any(secret in value for secret in sensitive_values)
        if not masked and gitleaks_rules:
            if _scan_gitleaks_text(gitleaks_rules, value, "query"):
                masked = True
        sanitized_pairs.append((name, "<redacted>" if masked else value))
    query = urllib.parse.urlencode(sanitized_pairs, doseq=True, safe="<>")
    sanitized = urllib.parse.urlunsplit(
        (split.scheme, split.netloc, split.path or "/", query, "")
    )
    for secret in sensitive_values or []:
        sanitized = sanitized.replace(secret, "<redacted>")
    return sanitized


def _scan_sensitive_exposure(
    entry: EntryContext, gitleaks_rules: list[GitleaksRule]
) -> list[dict[str, Any]]:
    detections: list[dict[str, Any]] = []
    targets: list[tuple[str, str]] = []
    if entry.query:
        targets.append(("query", entry.query))
    if entry.response_body:
        targets.append(("response.body", entry.response_body))
    for name, value in entry.response_headers:
        if name.lower() in {"set-cookie", "location"}:
            targets.append((f"response.headers:{name}", value))
    if entry.request_body:
        targets.append(("request.body", entry.request_body))

    seen: set[tuple[str, str]] = set()
    for location, text in targets:
        for rule_id, description, _ in _scan_gitleaks_text(gitleaks_rules, text, location):
            key = (location, rule_id)
            if key in seen:
                continue
            seen.add(key)
            detections.append(
                {
                    "rule_id": "SENSITIVE_EXPOSURE",
                    "source_rule_id": rule_id,
                    "source": f"gitleaks {GITLEAKS_VERSION}",
                    "severity": "high",
                    "message": description,
                    "entry_index": entry.index,
                    "method": entry.method,
                    "url": _sanitize_url(entry.raw_url, gitleaks_rules, _sensitive_values(entry)),
                    "location": location,
                    "pattern": "gitleaks.toml regex",
                    "value": "<redacted>",
                }
            )
    return detections


def _scan_auth_failures(entries: list[EntryContext]) -> list[dict[str, Any]]:
    failures: dict[str, list[int]] = {}
    for entry in entries:
        if entry.response_status in AUTH_FAILURE_STATUSES:
            failures.setdefault(entry.path, []).append(entry.index)
    detections: list[dict[str, Any]] = []
    for path, indexes in failures.items():
        if len(indexes) < AUTH_FAILURE_THRESHOLD:
            continue
        first = entries[indexes[0]]
        split = urllib.parse.urlsplit(first.raw_url)
        safe_url = urllib.parse.urlunsplit((split.scheme, split.netloc, split.path or "/", "", ""))
        detections.append(
            {
                "rule_id": "AUTH_BRUTE_OR_PROBE",
                "source_rule_id": "correlation:repeated-401-403",
                "source": "analyze_har correlation heuristic",
                "severity": "medium",
                "message": (
                    f"Repeated 401/403 responses on {path} ({len(indexes)} attempts; "
                    f"threshold {AUTH_FAILURE_THRESHOLD})"
                ),
                "entry_index": indexes[0],
                "method": first.method,
                "url": safe_url,
                "location": "response.status",
                "pattern": f"count>={AUTH_FAILURE_THRESHOLD} of 401/403 on same path",
            }
        )
    return detections


def _summarize(entries: list[EntryContext]) -> dict[str, Any]:
    methods: dict[str, int] = {}
    status_codes: dict[str, int] = {}
    endpoints: dict[tuple[str, str], dict[str, Any]] = {}
    sensitive_headers: dict[tuple[str, str], dict[str, Any]] = {}
    sensitive_cookies: dict[tuple[str, str], dict[str, Any]] = {}

    for entry in entries:
        methods[entry.method] = methods.get(entry.method, 0) + 1
        status_key = str(entry.response_status) if entry.response_status is not None else "unknown"
        status_codes[status_key] = status_codes.get(status_key, 0) + 1

        endpoint_key = (entry.method, entry.path)
        endpoint = endpoints.setdefault(
            endpoint_key,
            {
                "method": entry.method,
                "path": entry.path,
                "count": 0,
                "status_codes": {},
                "total_time_ms": 0.0,
                "max_time_ms": 0.0,
            },
        )
        endpoint["count"] += 1
        endpoint["status_codes"][status_key] = endpoint["status_codes"].get(status_key, 0) + 1
        endpoint["total_time_ms"] += entry.duration_ms
        endpoint["max_time_ms"] = max(endpoint["max_time_ms"], entry.duration_ms)

        for scope, headers in (("request", entry.request_headers), ("response", entry.response_headers)):
            for name, value in headers:
                lowered = name.lower()
                if lowered == "cookie":
                    for cookie_name, _ in _cookie_pairs(value):
                        key = (cookie_name, scope)
                        item = sensitive_cookies.setdefault(
                            key, {"name": cookie_name, "scope": scope, "occurrences": 0, "value": "<redacted>"}
                        )
                        item["occurrences"] += 1
                if lowered == "set-cookie":
                    cookie_name = value.split("=", 1)[0].strip()
                    if cookie_name:
                        key = (cookie_name, scope)
                        item = sensitive_cookies.setdefault(
                            key, {"name": cookie_name, "scope": scope, "occurrences": 0, "value": "<redacted>"}
                        )
                        item["occurrences"] += 1
                if lowered in SENSITIVE_HEADER_NAMES:
                    key = (lowered, scope)
                    item = sensitive_headers.setdefault(
                        key, {"name": lowered, "scope": scope, "occurrences": 0, "value": "<redacted>"}
                    )
                    item["occurrences"] += 1

    endpoint_list = []
    for endpoint in sorted(endpoints.values(), key=lambda item: (item["path"], item["method"])):
        count = endpoint["count"]
        endpoint_list.append(
            {
                "method": endpoint["method"],
                "path": endpoint["path"],
                "count": count,
                "status_codes": dict(sorted(endpoint["status_codes"].items())),
                "avg_response_time_ms": round(endpoint["total_time_ms"] / count, 3) if count else 0.0,
                "max_response_time_ms": round(endpoint["max_time_ms"], 3),
            }
        )

    total_time = sum(entry.duration_ms for entry in entries)
    max_time = max((entry.duration_ms for entry in entries), default=0.0)
    return {
        "entry_count": len(entries),
        "methods": dict(sorted(methods.items())),
        "status_codes": dict(sorted(status_codes.items())),
        "avg_response_time_ms": round(total_time / len(entries), 3) if entries else 0.0,
        "max_response_time_ms": round(max_time, 3),
        "endpoints": endpoint_list,
        "sensitive_headers": sorted(sensitive_headers.values(), key=lambda item: (item["name"], item["scope"])),
        "sensitive_cookies": sorted(sensitive_cookies.values(), key=lambda item: (item["name"], item["scope"])),
    }


def analyze_har_file(
    har_path: Path,
    crs_dir: Path = DEFAULT_CRS_DIR,
    gitleaks_config: Path = DEFAULT_GITLEAKS_CONFIG,
) -> dict[str, Any]:
    crs_rules, crs_meta = load_crs_rules(crs_dir)
    gitleaks_rules, gitleaks_meta = load_gitleaks_rules(gitleaks_config)
    entries, _, entry_warnings = _load_entries(har_path)

    detections: list[dict[str, Any]] = []
    for entry in entries:
        detections.extend(_scan_crs_entry(entry, crs_rules))
        detections.extend(_scan_sensitive_exposure(entry, gitleaks_rules))
    detections.extend(_scan_auth_failures(entries))

    detections.sort(
        key=lambda item: (
            item["entry_index"],
            item["rule_id"],
            item["source_rule_id"],
            item["location"],
        )
    )
    return {
        "schema": "analyze_har.v1",
        "input": har_path.name,
        "summary": _summarize(entries),
        "detections": detections,
        "engine": {
            "mode": "offline-stdlib-adapter",
            "network_calls": 0,
            "crs": crs_meta,
            "gitleaks": gitleaks_meta,
            "warnings": entry_warnings,
        },
    }


def render_text(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "HAR 오프라인 분석 리포트",
        f"- 파일: {report['input']}",
        f"- 요청 수: {summary['entry_count']}",
        f"- 메서드: " + (", ".join(f"{k} {v}" for k, v in summary["methods"].items()) or "없음"),
        f"- 상태코드: " + (", ".join(f"{k} {v}" for k, v in summary["status_codes"].items()) or "없음"),
        f"- 평균 응답시간: {summary['avg_response_time_ms']}ms, 최대: {summary['max_response_time_ms']}ms",
        "",
        "[엔드포인트 요약]",
    ]
    if summary["endpoints"]:
        for endpoint in summary["endpoints"]:
            statuses = ", ".join(f"{k}:{v}" for k, v in endpoint["status_codes"].items())
            lines.append(
                f"- {endpoint['method']} {endpoint['path']} — {endpoint['count']}회, "
                f"상태 {statuses}, 평균 {endpoint['avg_response_time_ms']}ms, "
                f"최대 {endpoint['max_response_time_ms']}ms"
            )
    else:
        lines.append("- 없음")

    lines.extend(["", "[민감 헤더/쿠키 (값은 항상 마스킹)]"])
    sensitive = summary["sensitive_headers"] + summary["sensitive_cookies"]
    if sensitive:
        for item in sensitive:
            lines.append(
                f"- {item['scope']} {item['name']}: {item['occurrences']}회, 값 {item['value']}"
            )
    else:
        lines.append("- 없음")

    detections = report["detections"]
    lines.extend(["", f"[탐지 결과] {len(detections)}건"])
    if not detections:
        lines.append("- 탐지 없음")
    else:
        for detection in detections:
            lines.append(
                f"- [{detection['severity']}] {detection['rule_id']} "
                f"(원본 규칙 {detection['source_rule_id']}, {detection['source']}) "
                f"entry={detection['entry_index']} {detection['method']} {detection['url']} "
                f"위치={detection['location']} 패턴={detection['pattern']}: {detection['message']}"
            )
    engine = report["engine"]
    lines.extend(
        [
            "",
            "[사용한 오픈소스 룰셋]",
            f"- OWASP CRS {engine['crs']['version']} (Apache-2.0): 평가 규칙 {engine['crs']['rules_evaluated']}개, "
            f"건너뜀 {engine['crs']['rules_skipped']}개",
            f"- gitleaks {engine['gitleaks']['version']} (MIT): 평가 규칙 {engine['gitleaks']['rules_evaluated']}개, "
            f"건너뜀 {engine['gitleaks']['rules_skipped']}개",
        ]
    )
    engine_warnings = engine.get("warnings") or []
    if engine_warnings:
        lines.extend(["", f"[처리 경고] {len(engine_warnings)}건"])
        lines.extend(f"- {warning}" for warning in engine_warnings)
    return "\n".join(lines)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze a HAR file offline with OWASP CRS and gitleaks rules."
    )
    parser.add_argument("har", type=Path, help="path to .har file")
    parser.add_argument("--json", action="store_true", help="print JSON report")
    parser.add_argument("--strict", action="store_true", help="exit 1 when detections are found")
    parser.add_argument("--crs-dir", type=Path, default=DEFAULT_CRS_DIR, help="OWASP CRS rules directory")
    parser.add_argument(
        "--gitleaks-config", type=Path, default=DEFAULT_GITLEAKS_CONFIG, help="gitleaks TOML config"
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        report = analyze_har_file(args.har, args.crs_dir, args.gitleaks_config)
    except HarAnalyzerError as exc:
        print(f"analyze_har: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))

    if args.strict and report["detections"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
