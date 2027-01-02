"""웹 공용 busy 헬퍼(`withBusy`/`runBusy`) 회귀 테스트(이슈 #209 Batch 0).

`web/page_core.js`에 추가한 공용 busy 래퍼가 기존 버튼·상태 자리에 즉시
disabled + Braille 스피너 문구를 쓰고, 80ms 간격으로 프레임만 갱신하며,
3초가 지나면 경과 초를 붙이고, `finally`에서 원래 문구·disabled를 복원하는지
`page_source()` 조립 원문으로 정적으로 검증한다. 중복 실행은 key별로
건너뛰고 `console.debug`와 상태 문구로 skip을 남긴다.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
for p in (str(HERE), str(TESTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from page_source import page_source  # noqa: E402

PAGE = page_source()
CORE_JS = (HERE / "web" / "page_core.js").read_text(encoding="utf-8")
CSS = (HERE / "web" / "page.css").read_text(encoding="utf-8")


class WebBusyHelperTest(unittest.TestCase):
    def test_page_source_exposes_with_busy_and_run_busy(self):
        for needle in (
            "async function withBusy(el, label, fn, opts = {})",
            "async function runBusy(key, label, fn, opts = {})",
            "function busyText(label, frame, elapsedMs)",
            "function busyFrames()",
            "function busyIsControl(el)",
            "function busySkip(key, label, opts)",
        ):
            self.assertIn(needle, PAGE, needle)
            self.assertIn(needle, CORE_JS, needle)

    def test_spinner_uses_shared_loading_frames_and_slow_elapsed(self):
        self.assertIn("const BUSY_FRAME_MS = 80, BUSY_SLOW_MS = 3000;", CORE_JS)
        self.assertIn("SS.loadingFrames", CORE_JS)
        self.assertIn("frames[frame % frames.length]", CORE_JS)
        self.assertIn("setInterval(paint, BUSY_FRAME_MS)", CORE_JS)
        self.assertIn("clearInterval(timer)", CORE_JS)
        self.assertIn("elapsedMs >= BUSY_SLOW_MS", CORE_JS)
        self.assertIn("Math.floor(elapsedMs / 1000) + 's)'", CORE_JS)

    def test_with_busy_disables_and_restores_in_finally(self):
        self.assertIn("s.node.disabled = true;", CORE_JS)
        self.assertIn("s.node.disabled = s.disabled;", CORE_JS)
        self.assertIn("if (s.text !== null) s.node.textContent = s.text;", CORE_JS)
        self.assertIn("if (status) status.textContent = statusSaved;", CORE_JS)
        self.assertIn("opts.keepButtonText", CORE_JS)
        self.assertIn("try {\n    return await fn();\n  } finally {", CORE_JS)

    def test_run_busy_skips_duplicate_with_debug_and_status_text(self):
        self.assertIn("if (busyActive.has(key)) { busySkip(key, label, opts); return undefined; }", CORE_JS)
        self.assertIn("busyActive.add(key);", CORE_JS)
        self.assertIn("busyActive.delete(key);", CORE_JS)
        self.assertIn("console.debug('[busy] skip', key, label || '');", CORE_JS)
        self.assertIn("const target = (opts && opts.status) || msg;", CORE_JS)
        self.assertIn("target.textContent = text;", CORE_JS)

    def test_generic_disabled_css_shows_busy_state(self):
        rule = "button:disabled, select:disabled, input:disabled { opacity:.45; cursor:default; }"
        self.assertIn(rule, CSS)
        self.assertIn(rule, PAGE)

    def test_existing_loading_banner_helpers_unchanged(self):
        for needle in (
            "function showLoading()",
            "function hideLoading()",
            "el.classList.remove('hide')",
            "el.classList.add('hide')",
        ):
            self.assertIn(needle, CORE_JS, needle)


if __name__ == "__main__":
    unittest.main()
