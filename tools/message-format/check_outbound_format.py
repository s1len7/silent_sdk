#!/usr/bin/env python3
"""외부 발신 메시지 양식(`message_format.py`) 정적 검사기.

검사 항목:
1. forbidden_tag: 외부 채널로 나가면 안 되는 방송 멘션 태그(`FORBIDDEN_TAGS`)가
   문자열 리터럴에 들어 있으면 차단한다.
2. missing_prefix_helper: `message_format`을 이미 쓰는(import한) 파일에서
   `split_message`·`truncate_text`로 본문을 만들면서 발신 접두사 헬퍼
   (`add_sender_prefix`·`sender_prefix`·`format_error`)를 하나도 쓰지 않으면 차단한다.
3. invalid_prefix: `add_sender_prefix(text, "Pickle")`처럼 대괄호 없는 접두사
   리터럴을 넘기면 차단한다(`[Pickle]`처럼 대괄호로 감싸야 한다).

범위 경계:
- `tools/silent-hub/`는 아직 공용 모듈로 이관하지 않은 레거시 구현이라
  기본 allowlist(`LEGACY_PREFIXES`)로 제외한다(후속 이관 이슈에서 해제).
- 테스트 파일(`tests/`, `test_*.py`, `*_test.py`)은 검사 데이터로 태그를 쓸 수
  있으므로 제외한다.
- `message_format.py` 자체는 금지 태그 정의원이므로 제외한다.
- 파일 어디든 `message-format-exception: <사유>` 주석이 있으면 그 파일을 건너뛴다.

사용법:
  check_outbound_format.py              스테이징된 파일 검사 (git hook)
  check_outbound_format.py --all        추적 중인 전체 파일 검사 (CI)
  check_outbound_format.py <파일>...    지정한 파일 검사
  check_outbound_format.py --text "..." 외부 발신 메시지 한 건 검사
"""
# silent-log-exception: CLI stdout report lines for the git hook and CI

from __future__ import annotations

import argparse
import ast
import importlib.util
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = Path(__file__).resolve().parent / "message_format.py"
# 아직 message_format으로 이관하지 않은 레거시 경로. 이관 이슈에서 하나씩 뺀다.
LEGACY_PREFIXES = ("tools/silent-hub/",)
EXEMPT_FILES = ("tools/message-format/message_format.py", "tools/message-format/check_outbound_format.py")
EXCEPTION_RE = re.compile(r"message-format-exception:\s*\S")
PREFIX_ARG_RE = re.compile(r"^\[[^\[\]\s][^\[\]]*\]$")
PREFIX_HELPERS = frozenset({"add_sender_prefix", "sender_prefix", "format_error"})
BODY_BUILDERS = frozenset({"split_message", "truncate_text"})


def _load_message_format():
    spec = importlib.util.spec_from_file_location("message_format_checked", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


message_format = _load_message_format()


def _norm(path: str) -> str:
    text = path.replace("\\", "/")
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = REPO_ROOT / candidate
    try:
        return candidate.resolve().relative_to(REPO_ROOT).as_posix()
    except (OSError, ValueError):
        return text[2:] if text.startswith("./") else text


def _is_test_file(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return "/tests/" in f"/{rel}" or name.startswith("test_") or name.endswith("_test.py")


def is_exempt(rel: str) -> bool:
    if rel in EXEMPT_FILES or _is_test_file(rel):
        return True
    return any(rel.startswith(prefix) for prefix in LEGACY_PREFIXES)


def _has_exception_comment(source: str) -> bool:
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        return any(tok.type == tokenize.COMMENT and EXCEPTION_RE.search(tok.string) for tok in tokens)
    except (tokenize.TokenError, IndentationError):
        return False


def _canonical_callee(func: ast.expr, module_aliases: set[str], imported: dict[str, str]) -> str | None:
    if isinstance(func, ast.Name):
        return imported.get(func.id)
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in module_aliases:
        return func.attr
    return None


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                if isinstance(body[0].value.value, str):
                    ids.add(id(body[0].value))
    return ids


def _prefix_literal(call: ast.Call) -> ast.Constant | None:
    value = None
    if len(call.args) >= 2:
        value = call.args[1]
    for keyword in call.keywords:
        if keyword.arg == "prefix":
            value = keyword.value
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value
    return None


def check_source(source: str, rel: str) -> list[tuple[int, str, str]]:
    """소스 한 개를 검사해 (줄, 코드, 설명) 목록을 돌려준다."""
    if is_exempt(rel) or _has_exception_comment(source):
        return []
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError:
        return []

    violations: list[tuple[int, str, str]] = []
    docstrings = _docstring_nodes(tree)
    forbidden = tuple(tag.lower() for tag in message_format.FORBIDDEN_TAGS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            lowered = node.value.lower()
            for tag, original in zip(forbidden, message_format.FORBIDDEN_TAGS):
                if tag in lowered:
                    violations.append(
                        (node.lineno, "forbidden_tag", f"forbidden outbound tag {original!r}: remove it from message text")
                    )

    module_aliases: set[str] = set()
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "message_format":
                    module_aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "message_format":
            for alias in node.names:
                imported[alias.asname or alias.name] = alias.name

    body_builder_lines: list[int] = []
    prefix_helper_lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        callee = _canonical_callee(node.func, module_aliases, imported)
        if callee in BODY_BUILDERS:
            body_builder_lines.append(node.lineno)
        elif callee in PREFIX_HELPERS:
            prefix_helper_lines.append(node.lineno)
        if callee == "add_sender_prefix":
            literal = _prefix_literal(node)
            if literal is not None and literal.value.strip() and not PREFIX_ARG_RE.match(literal.value.strip()):
                violations.append(
                    (
                        literal.lineno,
                        "invalid_prefix",
                        f"sender prefix literal {literal.value!r} must be bracketed like '[Pickle]'",
                    )
                )

    if body_builder_lines and not prefix_helper_lines:
        line = min(body_builder_lines)
        violations.append(
            (
                line,
                "missing_prefix_helper",
                "outbound message built with message_format without add_sender_prefix/sender_prefix/format_error",
            )
        )
    violations.sort(key=lambda item: (item[0], item[1]))
    return violations


def check_text(text: str, *, require_prefix: bool = True) -> list[str]:
    """외부 발신 메시지 한 건의 위반 목록(런타임 함수 기준)."""
    prefix = message_format.DEFAULT_SENDER_PREFIX if require_prefix else None
    return message_format.outbound_violations(text, prefix=prefix)


def _git_files(args: list[str]) -> list[str]:
    try:
        output = subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line.strip() for line in output.splitlines() if line.strip()]


def _selected_files(args: list[str], check_all: bool) -> list[str]:
    if args:
        return args
    if check_all:
        return _git_files(["ls-files"])
    return _git_files(["diff", "--cached", "--name-only", "--diff-filter=ACMR"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check outbound message format against message_format.py")
    parser.add_argument("files", nargs="*", help="files to check (default: staged files)")
    parser.add_argument("--all", action="store_true", help="check all tracked files")
    parser.add_argument("--text", help="check one outbound message text")
    parser.add_argument("--no-prefix", action="store_true", help="skip the sender prefix requirement with --text")
    options = parser.parse_args(argv)

    if options.text is not None:
        problems = check_text(options.text, require_prefix=not options.no_prefix)
        for problem in problems:
            print(f"outbound message: {problem}")
        return 1 if problems else 0

    if options.files and options.all:
        parser.error("use either --all or explicit files, not both")

    fail = 0
    for raw in _selected_files(options.files, options.all):
        rel = _norm(raw)
        if not rel.endswith(".py") or is_exempt(rel):
            continue
        path = Path(raw) if Path(raw).is_absolute() else REPO_ROOT / raw
        try:
            source = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line, code, message in check_source(source, rel):
            print(f"{rel}:{line}: {code}: {message}")
            fail = 1
    return fail


if __name__ == "__main__":
    sys.exit(main())
