"""터미널 이미지 프로토콜 감지·미리보기(term_image.py, cli.py image-preview) 단위 테스트."""
import base64
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cli  # noqa: E402
import term_image  # noqa: E402

if term_image.HAS_PILLOW:
    from PIL import Image
else:  # pragma: no cover - Pillow가 없는 환경
    Image = None

KITTY_RE = re.compile(r"\x1b_G([^;]*);([A-Za-z0-9+/=]*)\x1b\\")
ITERM2_RE = re.compile(r"^\x1b\]1337;File=inline=1;width=(\d+);height=(\d+):([A-Za-z0-9+/=]+)\x07$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def make_png(path, size=(40, 40), noise=True):
    """테스트용 PNG를 만든다. noise=True면 청크 분할을 유도할 만큼 커진다."""
    if noise:
        raw = os.urandom(size[0] * size[1] * 3)
        img = Image.frombytes("RGB", size, raw)
    else:
        img = Image.new("RGB", size, (0, 0, 0))
    img.save(path, format="PNG")
    return path


class DetectProtocolTest(unittest.TestCase):
    def test_kitty_env_variants(self):
        cases = [
            {"KITTY_WINDOW_ID": "1"},
            {"GHOSTTY_RESOURCES_DIR": "/usr/share/ghostty"},
            {"TERM": "xterm-kitty"},
            {"TERM": "xterm-ghostty"},
        ]
        for env in cases:
            self.assertEqual(term_image.detect_protocol(env=env), "kitty", env)

    def test_iterm2_env_variants(self):
        cases = [{"ITERM_SESSION_ID": "w0t0p0"}]
        cases += [{"TERM_PROGRAM": name} for name in ("iTerm.app", "WezTerm", "vscode", "Tabby")]
        for env in cases:
            self.assertEqual(term_image.detect_protocol(env=env), "iterm2", env)

    def test_sixel_env_variants(self):
        cases = [
            {"WT_SESSION": "00000000-0000-0000-0000-000000000000"},
            {"TERM": "foot"},
            {"TERM": "xterm-sixel"},
            {"TERM": "mlterm-3-9"},
        ]
        for env in cases:
            self.assertEqual(term_image.detect_protocol(env=env), "sixel", env)

    def test_halfblock_fallback_for_unknown_or_plain_tty(self):
        for env in ({}, {"TERM": "xterm-256color"}, {"TERM": "screen-256color"}):
            for is_tty in (None, True, False):
                self.assertEqual(
                    term_image.detect_protocol(env=env, is_tty=is_tty), "halfblock", (env, is_tty))

    def test_precedence_kitty_then_iterm2_then_sixel(self):
        env = {
            "KITTY_WINDOW_ID": "1",
            "ITERM_SESSION_ID": "w0t0p0",
            "WT_SESSION": "abc",
        }
        self.assertEqual(term_image.detect_protocol(env=env), "kitty")
        env.pop("KITTY_WINDOW_ID")
        self.assertEqual(term_image.detect_protocol(env=env), "iterm2")
        env.pop("ITERM_SESSION_ID")
        self.assertEqual(term_image.detect_protocol(env=env), "sixel")
        env.pop("WT_SESSION")
        self.assertEqual(term_image.detect_protocol(env=env), "halfblock")

    def test_default_env_comes_from_os_environ(self):
        with mock.patch.dict(os.environ, {"KITTY_WINDOW_ID": "7"}, clear=True):
            self.assertEqual(term_image.detect_protocol(), "kitty")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(term_image.detect_protocol(), "halfblock")


class RenderImageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.png_path = self.dir / "sample.png"

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_kitty_chunk_headers_and_base64_roundtrip(self):
        make_png(self.png_path, size=(40, 40), noise=True)
        out = term_image.render_image(
            self.png_path, protocol="kitty", max_cols=40, max_rows=20)
        self.assertTrue(out.startswith("\x1b_G"))
        chunks = KITTY_RE.findall(out)
        self.assertGreaterEqual(len(chunks), 2, "expected multiple 4096-byte chunks")
        first_header, first_data = chunks[0]
        self.assertIn("f=100", first_header)
        self.assertIn("a=T", first_header)
        self.assertIn("c=40", first_header)
        self.assertIn("r=20", first_header)
        self.assertIn("m=1", first_header)
        payload_parts = []
        for index, (header, data) in enumerate(chunks):
            self.assertLessEqual(len(data), term_image.KITTY_CHUNK_BYTES)
            payload_parts.append(data)
            if index == 0:
                continue
            if index < len(chunks) - 1:
                self.assertEqual(header, "m=1")
            else:
                self.assertEqual(header, "m=0")
        # 마지막 청크의 m=0 확인 (단일 청크가 아닌 경우)
        self.assertIn("m=0", chunks[-1][0])
        raw = base64.b64decode("".join(payload_parts))
        self.assertTrue(raw.startswith(PNG_SIGNATURE))
        with Image.open(io.BytesIO(raw)) as decoded:
            # 40칸 x 20행 -> 픽셀 40 x 40 (한 칸 세로 2픽셀)
            self.assertEqual(decoded.size, (40, 40))

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_kitty_single_chunk_has_m0(self):
        make_png(self.png_path, size=(2, 2), noise=False)
        out = term_image.render_image(
            self.png_path, protocol="kitty", max_cols=2, max_rows=1)
        chunks = KITTY_RE.findall(out)
        self.assertEqual(len(chunks), 1)
        self.assertIn("m=0", chunks[0][0])
        self.assertNotIn("m=1", chunks[0][0])
        raw = base64.b64decode(chunks[0][1])
        self.assertTrue(raw.startswith(PNG_SIGNATURE))

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_kitty_without_pillow_sends_png_bytes_directly(self):
        make_png(self.png_path, size=(40, 40), noise=False)
        original = self.png_path.read_bytes()
        with mock.patch.object(term_image, "HAS_PILLOW", False):
            out = term_image.render_image(
                self.png_path, protocol="kitty", max_cols=20, max_rows=10)
        chunks = KITTY_RE.findall(out)
        self.assertTrue(chunks)
        self.assertIn("c=20", chunks[0][0])
        self.assertIn("r=10", chunks[0][0])
        raw = base64.b64decode("".join(c[1] for c in chunks))
        self.assertEqual(raw, original)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_kitty_without_pillow_rejects_jpeg_with_guidance(self):
        jpg = self.dir / "sample.jpg"
        Image.new("RGB", (8, 8), (10, 20, 30)).save(jpg, format="JPEG")
        with mock.patch.object(term_image, "HAS_PILLOW", False):
            out = term_image.render_image(jpg, protocol="kitty", max_cols=10, max_rows=10)
        self.assertIn("Pillow", out)
        self.assertFalse(out.startswith("\x1b_G"))

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_iterm2_format_and_base64(self):
        make_png(self.png_path, size=(40, 40), noise=False)
        out = term_image.render_image(
            self.png_path, protocol="iterm2", max_cols=20, max_rows=10)
        m = ITERM2_RE.match(out)
        self.assertIsNotNone(m, out[:80])
        self.assertEqual(m.group(1), "20")
        self.assertEqual(m.group(2), "10")
        raw = base64.b64decode(m.group(3))
        self.assertTrue(raw.startswith(PNG_SIGNATURE))
        with Image.open(io.BytesIO(raw)) as decoded:
            self.assertEqual(decoded.size, (20, 20))

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_iterm2_without_pillow_sends_original_bytes(self):
        make_png(self.png_path, size=(4, 4), noise=False)
        original = self.png_path.read_bytes()
        with mock.patch.object(term_image, "HAS_PILLOW", False):
            out = term_image.render_image(
                self.png_path, protocol="iterm2", max_cols=2, max_rows=1)
        m = ITERM2_RE.match(out)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "2")
        self.assertEqual(m.group(2), "1")
        self.assertEqual(base64.b64decode(m.group(3)), original)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_halfblock_uses_upper_half_block_with_24bit_colors(self):
        img = Image.new("RGB", (2, 2), (0, 0, 0))
        img.putpixel((0, 0), (255, 0, 0))
        img.putpixel((1, 0), (255, 0, 0))
        img.putpixel((0, 1), (0, 0, 255))
        img.putpixel((1, 1), (0, 0, 255))
        img.save(self.png_path, format="PNG")
        out = term_image.render_image(
            self.png_path, protocol="halfblock", max_cols=2, max_rows=1)
        self.assertNotIn("\n", out)
        self.assertEqual(out.count("▀"), 2)
        self.assertIn("38;2;255;0;0", out)   # 위 픽셀 전경색
        self.assertIn("48;2;0;0;255", out)   # 아래 픽셀 배경색
        self.assertTrue(out.startswith("\x1b[38;2;"))
        self.assertTrue(out.endswith("\x1b[0m"))

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_halfblock_respects_col_and_row_limits(self):
        make_png(self.png_path, size=(200, 200), noise=True)
        out = term_image.render_image(
            self.png_path, protocol="halfblock", max_cols=10, max_rows=5)
        lines = out.split("\n")
        self.assertEqual(len(lines), 5)
        for line in lines:
            self.assertEqual(line.count("▀"), 10)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_sixel_falls_back_to_halfblock(self):
        make_png(self.png_path, size=(8, 8), noise=True)
        sixel = term_image.render_image(
            self.png_path, protocol="sixel", max_cols=4, max_rows=2)
        half = term_image.render_image(
            self.png_path, protocol="halfblock", max_cols=4, max_rows=2)
        self.assertEqual(sixel, half)
        self.assertIn("▀", sixel)

    def test_halfblock_without_pillow_returns_guidance(self):
        self.png_path.write_bytes(b"not an image")
        with mock.patch.object(term_image, "HAS_PILLOW", False):
            out = term_image.render_image(self.png_path, protocol="halfblock")
        self.assertEqual(out, term_image.PILLOW_REQUIRED_MESSAGE)
        self.assertIn("Pillow", out)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_auto_protocol_uses_detection(self):
        make_png(self.png_path, size=(4, 4), noise=False)
        with mock.patch.dict(os.environ, {"KITTY_WINDOW_ID": "1"}, clear=True):
            out = term_image.render_image(self.png_path, max_cols=2, max_rows=1)
        self.assertTrue(out.startswith("\x1b_G"))
        with mock.patch.dict(os.environ, {}, clear=True):
            out = term_image.render_image(self.png_path, max_cols=2, max_rows=1)
        self.assertIn("▀", out)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_accepts_pathlike_and_validates_arguments(self):
        make_png(self.png_path, size=(4, 4), noise=False)
        out = term_image.render_image(
            Path(self.png_path), protocol="halfblock", max_cols=2, max_rows=1)
        self.assertIn("▀", out)
        with self.assertRaises(ValueError):
            term_image.render_image(self.png_path, protocol="bogus")
        with self.assertRaises(ValueError):
            term_image.render_image(self.png_path, protocol="halfblock", max_cols=0)
        with self.assertRaises(FileNotFoundError):
            term_image.render_image(self.dir / "missing.png", protocol="halfblock")


class TermImageCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.png_path = self.dir / "sample.png"
        if term_image.HAS_PILLOW:
            make_png(self.png_path, size=(4, 4), noise=False)

    def _run(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = term_image.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_detect_flag(self):
        with mock.patch.dict(os.environ, {"TERM_PROGRAM": "WezTerm"}, clear=True):
            rc, out, _ = self._run(["--detect"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "iterm2")

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_render_halfblock_main(self):
        rc, out, _ = self._run([
            str(self.png_path), "--protocol", "halfblock", "--cols", "2", "--rows", "1"])
        self.assertEqual(rc, 0)
        self.assertIn("▀", out)
        self.assertTrue(out.endswith("\n"))

    def test_requires_path_without_detect(self):
        rc, out, err = self._run([])
        self.assertEqual(rc, 2)
        self.assertIn("image path is required", err)

    def test_missing_file_reports_error(self):
        rc, out, err = self._run([str(self.dir / "nope.png"), "--protocol", "halfblock"])
        self.assertEqual(rc, 1)
        self.assertIn("image not found", err)


class ImagePreviewCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.png_path = self.dir / "sample.png"
        if term_image.HAS_PILLOW:
            make_png(self.png_path, size=(4, 4), noise=False)

    def _run_cli(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_image_preview_detect_flag(self):
        with mock.patch.dict(os.environ, {"KITTY_WINDOW_ID": "1"}, clear=True):
            rc, out, _ = self._run_cli(["image-preview", "--detect"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "kitty")

    def test_image_preview_detect_json(self):
        with mock.patch.dict(os.environ, {"WT_SESSION": "1"}, clear=True):
            rc, out, _ = self._run_cli(["--json", "image-preview", "--detect"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), {"protocol": "sixel"})

    def test_detect_protocol_subcommand(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            rc, out, _ = self._run_cli(["detect-protocol"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "halfblock")

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_image_preview_halfblock_render(self):
        rc, out, _ = self._run_cli([
            "image-preview", str(self.png_path), "--protocol", "halfblock",
            "--cols", "2", "--rows", "1"])
        self.assertEqual(rc, 0)
        self.assertIn("▀", out)
        self.assertIn("38;2;", out)

    @unittest.skipUnless(term_image.HAS_PILLOW, "Pillow required")
    def test_image_preview_kitty_render(self):
        rc, out, _ = self._run_cli([
            "image-preview", str(self.png_path), "--protocol", "kitty",
            "--cols", "2", "--rows", "1"])
        self.assertEqual(rc, 0)
        self.assertIn("\x1b_Gf=100,a=T,c=2,r=1,m=0;", out)

    def test_image_preview_missing_path(self):
        rc, out, err = self._run_cli(["image-preview"])
        self.assertEqual(rc, 2)
        self.assertIn("image path is required", err)


class ReadmeReflectionTest(unittest.TestCase):
    def test_readme_mentions_term_image_and_protocols(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        for needle in (
            "term_image.py",
            "image-preview",
            "detect-protocol",
            "--detect",
            "kitty",
            "iterm2",
            "sixel",
            "halfblock",
            "Windows Terminal 1.22",
            "Pillow",
        ):
            self.assertIn(needle, readme, f"README.md missing: {needle}")


if __name__ == "__main__":
    unittest.main()
