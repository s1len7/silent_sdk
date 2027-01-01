"""Regression guard for JavaScript inside ``actions/github-script`` steps.

A YAML ``#`` comment line placed inside a ``script: |`` block is *not* a
JavaScript comment: YAML block scalars keep it as literal text, so the script
fails at runtime with ``SyntaxError`` even though ``actionlint`` accepts the
workflow.  This test extracts every ``actions/github-script`` ``script:``
block from ``.github/workflows/*.yml`` using only the standard library and
checks it two ways:

1. Python check (always runs, no ``node`` needed): a line whose first
   non-whitespace character is ``#`` outside of JavaScript strings, template
   literals, block comments and private class fields (``#name``) is reported.
2. ``node --check`` (only when ``node`` is on ``PATH``): verifies the whole
   script parses as the body of an async function, the way
   ``actions/github-script`` evaluates it.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

USES_GITHUB_SCRIPT = re.compile(r"^(?P<indent>\s*)(?:-\s+)?uses:\s*['\"]?actions/github-script@")
SCRIPT_KEY = re.compile(r"^(?P<indent>\s*)script:\s*(?P<value>.*)$")
BLOCK_STYLE = re.compile(r"^(?P<style>[|>])(?P<mod>[+-]?\d*|\d*[+-]?)\s*(?:#.*)?$")
PRIVATE_FIELD = re.compile(
    r"^#[A-Za-z_$][A-Za-z0-9_$]*(?=\s*(?:=|;|\(|\)|\{|\}|\[|\]|\.|,|\?|:|in\b))"
)
REGEX_PRECEDING_KEYWORDS = {
    "return",
    "case",
    "throw",
    "typeof",
    "void",
    "delete",
    "in",
    "of",
    "instanceof",
    "new",
    "yield",
    "await",
    "else",
    "do",
}


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _fold_block(lines):
    """Fold a YAML ``>`` block scalar (simplified but sufficient for scripts)."""
    out = []
    prev_more = False
    pending_empty = 0
    for line in lines:
        if line == "":
            pending_empty += 1
            continue
        more = line[0] in " \t"
        if out:
            if more or prev_more:
                out.append("\n" * (pending_empty + 1))
            elif pending_empty:
                out.append("\n" * pending_empty)
            else:
                out.append(" ")
        elif pending_empty:
            out.append("\n" * pending_empty)
        out.append(line)
        prev_more = more
        pending_empty = 0
    return ["".join(out)] if out else []


def parse_github_script_blocks(text, filename="<workflow>"):
    """Return every ``actions/github-script`` script block in a workflow text.

    Each item is a dict with ``file``, ``key_line`` (1-based line of the
    ``script:`` key), ``style`` (``|`` or ``>``), ``lines`` (list of
    ``(workflow_line_number, text)``) and ``content`` (the JavaScript text).
    """
    lines = text.splitlines()
    blocks = []
    for i, line in enumerate(lines):
        match = USES_GITHUB_SCRIPT.match(line)
        if not match:
            continue
        key_indent = line.index("uses:")
        # Find the end of this step: the next non-blank line indented less
        # than the step's key indentation.
        end = len(lines)
        for j in range(i + 1, len(lines)):
            candidate = lines[j]
            if candidate.strip() == "":
                continue
            if _indent(candidate) < key_indent:
                end = j
                break
        for k in range(i + 1, end):
            key_match = SCRIPT_KEY.match(lines[k])
            if not key_match:
                continue
            if _indent(lines[k]) < key_indent:
                continue
            value = key_match.group("value").strip()
            style_match = BLOCK_STYLE.match(value)
            if not style_match:
                continue
            style = style_match.group("style")
            modifier = style_match.group("mod")
            explicit_indent = next((int(c) for c in modifier if c.isdigit()), None)
            script_indent = _indent(lines[k])
            block_start = k + 1
            block_indent = script_indent + explicit_indent if explicit_indent else None
            extracted = []
            lineno = block_start
            while lineno < len(lines):
                raw = lines[lineno]
                if raw.strip() == "":
                    extracted.append((lineno + 1, ""))
                    lineno += 1
                    continue
                ind = _indent(raw)
                if ind <= script_indent:
                    break
                if block_indent is None:
                    block_indent = ind
                text_line = raw[block_indent:] if len(raw) >= block_indent else raw.lstrip()
                extracted.append((lineno + 1, text_line))
                lineno += 1
            # Drop trailing blank lines that belong to the block chomping.
            while extracted and extracted[-1][1] == "":
                extracted.pop()
            raw_lines = [text for _, text in extracted]
            if style == ">":
                folded = _fold_block(raw_lines)
                content_lines = [(extracted[0][0] if extracted else k + 1, folded[0])] if folded else []
                content = folded[0] if folded else ""
            else:
                content_lines = extracted
                content = "\n".join(raw_lines)
            blocks.append(
                {
                    "file": filename,
                    "key_line": k + 1,
                    "style": style,
                    "lines": extracted,
                    "content_lines": content_lines,
                    "content": content,
                }
            )
            break
    return blocks


def _is_private_field(stripped):
    return bool(PRIVATE_FIELD.match(stripped))


def find_yaml_comment_lines(content_lines):
    """Return JS lines that begin with a stray YAML ``#`` comment.

    Tracks enough JavaScript lexical state (strings, template literals with
    ``${...}`` expressions, block comments, regex literals) to avoid false
    positives on ``#`` text inside literals.  ``#privateField`` at the start
    of a class member and a first-line ``#!`` hashbang are allowed.
    """
    violations = []
    stack = [{"type": "code", "expr": False, "braces": 0}]
    state = {
        "block_comment": False,
        "string": None,
        "regex": None,  # None or {"in_class": bool}
        "prev": None,  # "value" | "op" | None
    }

    def at_code_start():
        return stack[-1]["type"] == "code" and not state["block_comment"] and state["string"] is None

    first_content_lineno = next((lineno for lineno, line in content_lines if line.strip()), None)
    for index, (lineno, line) in enumerate(content_lines):
        stripped = line.lstrip(" \t")
        if at_code_start() and stripped.startswith("#"):
            allowed = _is_private_field(stripped) or (
                lineno == first_content_lineno and stripped.startswith("#!")
            )
            if not allowed:
                violations.append((lineno, line))

        pos = 0
        length = len(line)
        while pos < length:
            top = stack[-1]
            char = line[pos]

            if state["block_comment"]:
                if line.startswith("*/", pos):
                    state["block_comment"] = False
                    pos += 2
                else:
                    pos += 1
                continue

            if state["string"] is not None:
                quote = state["string"]
                if char == "\\":
                    pos += 2
                    continue
                if char == quote:
                    state["string"] = None
                    state["prev"] = "value"
                pos += 1
                continue

            if state["regex"] is not None:
                regex = state["regex"]
                if char == "\\":
                    pos += 2
                    continue
                if char == "[":
                    regex["in_class"] = True
                elif char == "]":
                    regex["in_class"] = False
                elif char == "/" and not regex["in_class"]:
                    state["regex"] = None
                    state["prev"] = "value"
                pos += 1
                continue

            if top["type"] == "template":
                if char == "\\":
                    pos += 2
                    continue
                if char == "`":
                    stack.pop()
                    state["prev"] = "value"
                    pos += 1
                    continue
                if char == "$" and pos + 1 < length and line[pos + 1] == "{":
                    stack.append({"type": "code", "expr": True, "braces": 1})
                    state["prev"] = None
                    pos += 2
                    continue
                pos += 1
                continue

            # Code context.
            if line.startswith("//", pos):
                break  # rest of line is a line comment
            if line.startswith("/*", pos):
                state["block_comment"] = True
                pos += 2
                continue
            if char in ("'", '"'):
                state["string"] = char
                pos += 1
                continue
            if char == "`":
                stack.append({"type": "template"})
                pos += 1
                continue
            if char == "/":
                if state["prev"] in (None, "op"):
                    state["regex"] = {"in_class": False}
                else:
                    state["prev"] = "op"
                pos += 1
                continue
            if char == "{" and top["expr"]:
                top["braces"] += 1
                state["prev"] = "op"
                pos += 1
                continue
            if char == "}" and top["expr"]:
                top["braces"] -= 1
                pos += 1
                if top["braces"] == 0 and len(stack) > 1:
                    stack.pop()  # back into the enclosing template literal
                    state["prev"] = "value"
                else:
                    state["prev"] = "value"
                continue
            if char.isalpha() or char in "_$":
                start = pos
                while pos < length and (line[pos].isalnum() or line[pos] in "_$"):
                    pos += 1
                word = line[start:pos]
                state["prev"] = "op" if word in REGEX_PRECEDING_KEYWORDS else "value"
                continue
            if char.isdigit():
                while pos < length and (line[pos].isalnum() or line[pos] in "._"):
                    pos += 1
                state["prev"] = "value"
                continue
            if char in ")]":
                state["prev"] = "value"
                pos += 1
                continue
            if char.isspace():
                pos += 1
                continue
            state["prev"] = "op"
            pos += 1

        # Single/double quoted strings cannot span an unescaped newline in JS.
        if state["string"] is not None:
            backslashes = len(line) - len(line.rstrip("\\"))
            if backslashes % 2 == 0:
                state["string"] = None
        # A regex literal also cannot span a newline.
        if state["regex"] is not None:
            state["regex"] = None

    return violations


def _wrap_for_node_check(content):
    return "async function __workflow_script_check() {\n" + content + "\n}\n"


def check_js_syntax_with_node(content, node_bin=None):
    """Run ``node --check`` on a github-script body; return error text or None.

    Returns the string ``"unavailable"`` when no ``node`` binary is found so
    callers can tell "not checked" apart from "passed".
    """
    node = node_bin or shutil.which("node")
    if not node:
        return "unavailable"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "workflow-script.js")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(_wrap_for_node_check(content))
        proc = subprocess.run(
            [node, "--check", path],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    if proc.returncode != 0:
        return (proc.stderr or proc.stdout or "node --check failed").strip()
    return None


def check_workflow_text(text, filename="<workflow>", use_node=True, node_bin=None):
    """Return a list of human-readable problems for one workflow text."""
    problems = []
    for block in parse_github_script_blocks(text, filename):
        for lineno, line in find_yaml_comment_lines(block["lines"]):
            problems.append(
                f"{filename}:{lineno}: YAML '#' comment inside github-script script: block "
                f"(use // for JavaScript comments): {line.strip()}"
            )
        if use_node:
            result = check_js_syntax_with_node(block["content"], node_bin=node_bin)
            if result not in (None, "unavailable"):
                first_line = result.splitlines()[0] if result else "syntax error"
                problems.append(
                    f"{filename}:{block['key_line']}: node --check failed for github-script "
                    f"script block: {first_line}"
                )
    return problems


def check_workflows(workflow_dir=WORKFLOWS, use_node=True, node_bin=None):
    """Check every ``*.yml`` workflow in ``workflow_dir``."""
    problems = []
    for path in sorted(Path(workflow_dir).glob("*.yml")):
        problems.extend(
            check_workflow_text(
                path.read_text(encoding="utf-8"),
                filename=str(path),
                use_node=use_node,
                node_bin=node_bin,
            )
        )
    return problems


class WorkflowScriptParsingTests(unittest.TestCase):
    def test_extracts_literal_block_from_github_script_step(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@f28e40c7f34bde8b3046d885e986cb6290c5673b # v7",
                "        with:",
                "          script: |",
                "            const x = 1;",
                "            console.log(x);",
                "      - uses: actions/checkout@v7",
            ]
        )
        blocks = parse_github_script_blocks(text, "sample.yml")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["style"], "|")
        self.assertEqual(blocks[0]["key_line"], 6)
        self.assertEqual([text for _, text in blocks[0]["lines"]], ["const x = 1;", "console.log(x);"])

    def test_extracts_folded_block(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - name: greet",
                "        uses: actions/github-script@v7",
                "        with:",
                "          script: >",
                "            const x = 1;",
                "            console.log(x);",
            ]
        )
        blocks = parse_github_script_blocks(text, "folded.yml")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["style"], ">")
        self.assertEqual(blocks[0]["content"], "const x = 1; console.log(x);")

    def test_ignores_scripts_of_other_actions(self):
        text = "\n".join(
            [
                "jobs:",
                "  build:",
                "    steps:",
                "      - uses: actions/setup-python@v5",
                "        with:",
                "          python-version: '3.12'",
            ]
        )
        self.assertEqual(parse_github_script_blocks(text, "other.yml"), [])


class YamlCommentGuardTests(unittest.TestCase):
    def test_flags_yaml_hash_comment_in_script_block(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            const isPr = !!context.payload.pull_request;",
                "            # await github.rest.issues.createComment({",
                "            #   owner: context.repo.owner,",
                "            // });",
            ]
        )
        problems = check_workflow_text(text, "broken.yml", use_node=False)
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("broken.yml:8", problems[0])
        self.assertIn("broken.yml:9", problems[1])

    def test_flags_hash_comment_without_space(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            #await github.rest.issues.addLabels({});",
            ]
        )
        problems = check_workflow_text(text, "nospace.yml", use_node=False)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("nospace.yml:7", problems[0])

    def test_normal_slash_comments_pass(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            const isPr = !!context.payload.pull_request;",
                "            // await github.rest.issues.createComment({",
                "            //   owner: context.repo.owner,",
                "            // });",
            ]
        )
        self.assertEqual(check_workflow_text(text, "fixed.yml", use_node=False), [])

    def test_hash_inside_template_literal_is_not_flagged(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            const body = `line 1",
                "            # not a comment",
                "            line 3`;",
                "            console.log(body);",
            ]
        )
        self.assertEqual(check_workflow_text(text, "template.yml", use_node=False), [])

    def test_hash_inside_template_expression_is_flagged(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            const body = `value: ${",
                "            # bad",
                "            1}`;",
            ]
        )
        problems = check_workflow_text(text, "expr.yml", use_node=False)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("expr.yml:8", problems[0])

    def test_hash_inside_string_and_block_comment_is_not_flagged(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            const label = \"# not a comment\";",
                "            /*",
                "            # inside block comment",
                "            */",
                "            const regex = /['\"#]/;",
                "            console.log(label, regex);",
            ]
        )
        self.assertEqual(check_workflow_text(text, "strings.yml", use_node=False), [])

    def test_private_field_at_line_start_is_not_flagged(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            class Counter {",
                "              #count = 0;",
                "              increment() { this.#count += 1; }",
                "            }",
                "            console.log(new Counter().increment());",
            ]
        )
        self.assertEqual(check_workflow_text(text, "private.yml", use_node=False), [])

    def test_hashbang_on_first_line_is_allowed(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: |",
                "            #!/usr/bin/env node",
                "            console.log('ok');",
            ]
        )
        self.assertEqual(check_workflow_text(text, "hashbang.yml", use_node=False), [])

    def test_folded_block_with_hash_comment_is_flagged(self):
        text = "\n".join(
            [
                "jobs:",
                "  greet:",
                "    steps:",
                "      - uses: actions/github-script@v7",
                "        with:",
                "          script: >",
                "            const x = 1;",
                "            # await github.rest.issues.addLabels({});",
            ]
        )
        problems = check_workflow_text(text, "folded-bad.yml", use_node=False)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("folded-bad.yml:8", problems[0])


class NodeSyntaxCheckTests(unittest.TestCase):
    def _stub_node(self, tmp, body):
        path = Path(tmp) / "node"
        path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)
        return str(path)

    def test_missing_node_reports_unavailable(self):
        with unittest.mock.patch.object(shutil, "which", return_value=None):
            self.assertEqual(check_js_syntax_with_node("const x = 1;"), "unavailable")

    def test_node_syntax_error_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = self._stub_node(
                tmp,
                'case "$*" in *workflow-script.js*) echo "SyntaxError: Unexpected token" >&2; exit 1;; esac\nexit 0',
            )
            result = check_js_syntax_with_node("const x = ;", node_bin=stub)
            self.assertIsInstance(result, str)
            self.assertIn("SyntaxError", result)

    def test_node_valid_script_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = self._stub_node(tmp, "exit 0")
            self.assertIsNone(check_js_syntax_with_node("const x = 1;", node_bin=stub))

    def test_node_check_wraps_script_in_async_function(self):
        with tempfile.TemporaryDirectory() as tmp:
            capture = Path(tmp) / "seen.js"
            stub = self._stub_node(tmp, f'cp "$2" "{capture}" 2>/dev/null; exit 0')
            check_js_syntax_with_node("await Promise.resolve();", node_bin=stub)
            wrapped = capture.read_text(encoding="utf-8")
            self.assertIn("async function", wrapped)
            self.assertIn("await Promise.resolve();", wrapped)

    def test_invalid_js_fails_node_check_when_node_available(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        result = check_js_syntax_with_node("const x = ;")
        self.assertIsInstance(result, str)
        self.assertNotEqual(result, "unavailable")


class RepositoryWorkflowTests(unittest.TestCase):
    def test_all_repository_github_script_blocks_pass(self):
        workflow_files = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(workflow_files, "no workflow files found")
        problems = check_workflows(WORKFLOWS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_at_least_one_github_script_block_is_checked(self):
        count = 0
        for path in WORKFLOWS.glob("*.yml"):
            count += len(parse_github_script_blocks(path.read_text(encoding="utf-8"), path.name))
        self.assertGreaterEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
