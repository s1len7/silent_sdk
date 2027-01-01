import ast, pathlib, unittest

SRC = pathlib.Path(__file__).resolve().parent.parent / "wakeword.py"


class WakewordConstantsTest(unittest.TestCase):
    def test_no_magic_numbers_in_record_and_level(self):
        tree = ast.parse(SRC.read_text(encoding="utf-8"))
        allowed = {0, 1, 2, -1}
        bad = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in ("record_utterance", "write_voice_level"):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, (int, float)):
                        if sub.value not in allowed:
                            bad.append((node.name, sub.value, sub.lineno))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
