"""commit-msg 훅의 영문 전용 커밋 메시지 검사 회귀 테스트."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks" / "commit-msg"
HAVE_SH = shutil.which("sh") is not None
HAVE_GIT = shutil.which("git") is not None


def isolated_env():
    """호스트 git 설정(core.commentChar 등)이 테스트에 끼어들지 않게 한다."""
    env = os.environ.copy()
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    return env


@unittest.skipUnless(HAVE_SH, "sh is required")
class CommitMsgHookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.dir, env=isolated_env(), capture_output=True, text=True
        )

    def run_hook(self, message):
        path = self.dir / "COMMIT_EDITMSG"
        # Windows에서도 줄바꿈이 LF로 유지되도록 바이트로 쓴다 (CRLF면 스커시저 줄이 안 맞는다).
        path.write_bytes(message.encode("utf-8"))
        return subprocess.run(
            ["sh", str(HOOK), str(path)],
            cwd=self.dir,
            env=isolated_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def assert_passes(self, message):
        result = self.run_hook(message)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_blocked(self, message, *expected):
        result = self.run_hook(message)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        for text in expected:
            self.assertIn(text, result.stderr)
        return result

    def test_english_subject_and_body_pass(self):
        self.assert_passes("feat(hooks): add english-only guard\n\nBody in English.\n")

    def test_emoji_in_english_message_passes(self):
        self.assert_passes("fix: stop \U0001f41b crash on empty input\n")

    def test_hangul_subject_is_blocked_with_fix_hint(self):
        self.assert_blocked(
            "docs: 한글 제목\n",
            "must be English only",
            "line 1: docs: 한글 제목",
            "git commit -F",
        )

    def test_hangul_body_line_reports_line_number(self):
        self.assert_blocked(
            "fix: english subject\n\n본문에 한글이 있음\n",
            "line 3: 본문에 한글이 있음",
        )

    def test_hangul_jamo_and_cjk_are_blocked(self):
        for label, message in (
            ("compat jamo", "fix: \u3131\u314f jamo\n"),
            ("enclosed hangul", "fix: x \u321c\n"),
            ("cjk ext a", "fix: x \u3400\n"),
            ("hanzi", "fix: \u6f22\u5b57 subject\n"),
            ("cjk compat ideograph", "fix: x \uf900\n"),
            ("kana", "fix: \u3053\u3093\u306b\u3061\u306f\n"),
            ("halfwidth kana", "fix: x \uff76\n"),
        ):
            with self.subTest(label):
                self.assert_blocked(message, "must be English only")

    def test_verbose_diff_below_scissors_line_is_exempt(self):
        self.assert_passes(
            "fix: english subject\n"
            "\n"
            "# Please enter the commit message. 커밋 메시지를 입력하세요\n"
            "# ------------------------ >8 ------------------------\n"
            "# Do not modify or remove the line above.\n"
            "diff --git a/a.md b/a.md\n"
            "+한글 문서\n"
            "-旧 텍스트\n"
        )

    def test_violation_above_scissors_line_is_still_blocked(self):
        self.assert_blocked(
            "fix: 한글 제목\n"
            "# ------------------------ >8 ------------------------\n"
            "+diff text\n",
            "line 1: fix: 한글 제목",
        )

    def test_comment_lines_are_exempt(self):
        self.assert_passes(
            "# Please enter the commit message. 커밋 메시지를 입력하세요\n"
            "# 한글 주석 줄\n"
            "fix: english subject\n"
        )

    def test_github_merge_and_revert_subjects_are_exempt(self):
        for message in (
            "Merge pull request #24 from s1len7/yushan610131/feature\n",
            "Merge branch 'main' into 기능\n",
            "Revert \"한글 제목\"\n",
        ):
            with self.subTest(message.splitlines()[0]):
                self.assert_passes(message)

    def test_merge_like_body_line_is_not_exempt(self):
        # 1번 줄 전용 예외인지 확인한다: 본문 줄이 Merge 접두사와 같아도 차단되어야 한다.
        self.assert_blocked(
            "fix: english subject\n\nMerge branch 'main' into 기능\n",
            "line 3: Merge branch 'main' into 기능",
        )

    def test_mojibake_check_still_blocks(self):
        # 깨진 한글 샘플은 검사기에 걸리지 않게 escape로 만든다 (원문: `?앹뾽`).
        broken = "fix: ?\uc579\ubfbd broken text\n"
        self.assert_blocked(broken, "mojibake")

    def test_mojibake_in_verbose_diff_is_exempt(self):
        # `git commit -v`가 스커시저 줄 아래에 붙인 diff 줄은 메시지가 아니므로 통과한다.
        self.assert_passes(
            "fix: english subject\n"
            "# ------------------------ >8 ------------------------\n"
            "+?\uc557\ubfbd diff line\n"
            "+const value = a ?? b;\n"
        )

    @unittest.skipUnless(HAVE_GIT, "git is required")
    def test_custom_comment_char_is_used_for_comments_and_scissors(self):
        self.assertEqual(self.git("init", "-q").returncode, 0)
        self.assertEqual(self.git("config", "core.commentChar", ";").returncode, 0)
        self.assert_passes(
            "fix: english subject\n"
            "; Please enter the commit message. 한글 주석\n"
            "; ------------------------ >8 ------------------------\n"
            "+한글 문서\n"
        )
        self.assert_blocked(
            "fix: 한글 제목\n"
            "; ------------------------ >8 ------------------------\n"
            "+diff text\n",
            "line 1: fix: 한글 제목",
        )
        # `;`가 주석 문자일 때는 `#`로 시작하는 줄이 주석이 아니라 본문이다.
        self.assert_blocked("# 한글 주석\nfix: english subject\n", "line 1: # 한글 주석")

    @unittest.skipUnless(HAVE_GIT, "git is required")
    def test_backslash_comment_char_is_passed_verbatim(self):
        # `\\`를 awk -v로 넘기면 이스케이프로 사라지므로 ENVIRON으로 전달한다.
        self.assertEqual(self.git("init", "-q").returncode, 0)
        result = self.git("config", "core.commentChar", "\\")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_blocked("fix: 한글 제목\n", "line 1: fix: 한글 제목")
        self.assert_passes(
            "fix: english subject\n"
            "\\ 한글 주석\n"
            "\\ ------------------------ >8 ------------------------\n"
            "+한글 문서\n"
        )

    @unittest.skipUnless(HAVE_GIT, "git is required")
    def test_auto_comment_char_avoids_hash_used_at_line_start(self):
        self.assertEqual(self.git("init", "-q").returncode, 0)
        self.assertEqual(self.git("config", "core.commentChar", "auto").returncode, 0)
        # `#`이 줄 첫 글자로 있으면 git은 `;`를 고르므로 `;` 주석과 스커시저 줄을 예외로 본다.
        self.assert_passes(
            "fix: english subject\n"
            "#123 issue reference\n"
            "; 한글 주석\n"
            "; ------------------------ >8 ------------------------\n"
            "+한글 문서\n"
        )
        # 고른 주석 문자가 `;`이면 `#`으로 시작하는 줄은 주석이 아니라 본문이다.
        self.assert_blocked("# 한글 텍스트\nfix: english subject\n", "line 1: # 한글 텍스트")
        # `#`이 메시지 어디에도 없으면 git은 `#`을 고르므로 `;` 줄이 본문이 된다.
        self.assert_blocked("; 한글 텍스트\nfix: english subject\n", "line 1: ; 한글 텍스트")


if __name__ == "__main__":
    unittest.main()
