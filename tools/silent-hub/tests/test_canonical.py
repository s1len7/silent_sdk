import ast
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _docstring_nodes(tree):
    """모듈·클래스·함수 첫 문자열 상수(독스트링) 노드 id 집합."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                ids.add(id(body[0].value))
    return ids


def _py_has_hardcoded_port(src):
    """독스트링·주석을 뺀 코드 리터럴에 8777이 있는지."""
    tree = ast.parse(src)
    docstrings = _docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and id(node) not in docstrings:
            if "8777" in str(node.value):
                return True
    return False


class CanonicalTest(unittest.TestCase):
    def test_no_hardcoded_monitor_port(self):
        bad = []
        for p in ROOT.rglob("*"):
            if p.suffix not in (".py", ".ps1", ".js", ".html") or "tests" in p.parts:
                continue
            if p.name == "core.py":
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            if p.suffix == ".py":
                hit = _py_has_hardcoded_port(text)
            else:
                hit = "8777" in text
            if hit:
                bad.append(str(p.relative_to(ROOT)))
        self.assertEqual(bad, [])

    def test_py_port_scanner_ignores_comments_and_docstrings_but_catches_literals(self):
        self.assertFalse(_py_has_hardcoded_port('"""127.0.0.1:8777 예시"""\nx = 1  # 8777\n'))
        self.assertFalse(_py_has_hardcoded_port('def f():\n    """[::]:8777"""\n    return 1\n'))
        self.assertTrue(_py_has_hardcoded_port("PORT = 8777\n"))
        self.assertTrue(_py_has_hardcoded_port('URL = "http://127.0.0.1:8777/"\n'))

    def test_web_tabs_generated(self):
        html = (ROOT / "web/page.html").read_text(encoding="utf-8")
        self.assertIn("__VIEW_TABS__", html)
        self.assertNotIn('data-view="services"', html)


if __name__ == "__main__":
    unittest.main()
