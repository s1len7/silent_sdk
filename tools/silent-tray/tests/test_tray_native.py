"""트레이 메뉴 네이티브 기본 검사.

항목 여백을 커스텀하면 메뉴 크기 재계산으로 두 번 그려진다.
네이티브 기본 여백을 유지하는지 검사한다.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class TrayNativeTest(unittest.TestCase):
    def test_no_custom_item_padding(self):
        text = (ROOT / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8-sig")
        self.assertNotIn("$item.Padding", text)


    def test_no_full_screen_clear_per_frame(self):
        # 프레임마다 전체 지우기(2J)를 하면 화면이 깜빡인다. 덮어쓰기만 허용.
        text = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn("\\x1b[2J", text)

    def test_no_legacy_monitor_page(self):
        # 대체된 레거시 모니터 페이지와 참조가 남아 있으면 실패
        self.assertFalse((ROOT / "web" / "monitor.html").exists())
        for f in [ROOT / "monitor-server.py", ROOT / "web" / "README.md"]:
            self.assertNotIn("monitor.html", f.read_text(encoding="utf-8"))

    def test_nexus_uses_single_render(self):
        # 공통 규칙: TUI 화면 렌더링은 tui.py 한 곳에서만. Nexus도 예외 없음
        text = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("render_nexus_frame", text)

    def test_web_canvas_not_stretched_and_input_focused(self):
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        self.assertNotIn("scr.style.width", page)
        self.assertIn("chatInput.focus()", page)

    def test_console_web_parity_all(self):
        # 동등화 전수: 렌더·입력·상태가 콘솔/웹 양쪽에 있어야 한다
        tui = (ROOT / "tui.py").read_text(encoding="utf-8")
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        tui_page = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        for fn in ["render_nexus_frame", "render_screensaver_frame", "render_frame"]:
            self.assertIn(fn, tui)
        self.assertIn("render_nexus_frame", tui_page)
        self.assertIn("render_screensaver_frame", tui_page)
        self.assertIn("render_frame", tui_page)
        # 클릭 오브 토글 양쪽
        self.assertIn('"click"', tui)
        self.assertIn("orb", page)
        # 입력 포커스, 캔버스 늘림 금지
        self.assertIn("chatInput.focus()", page)
        self.assertNotIn("scr.style.width", page)
        # 전체 지우기 금지, 레거시 없음
        self.assertNotIn("\\x1b[2J", tui)
        self.assertFalse((ROOT / "web" / "monitor.html").exists())

    def test_no_legacy_renamed_folders(self):
        # 개명 후 옛 폴더 잔여 금지
        for old in ["pickle-remote-bridge"]:
            self.assertFalse((ROOT / old).exists(), old)

    def test_no_legacy_scheduled_tasks(self):
        # 찌꺼기 예약 작업 잔여 금지 (desktop에서만 검사)
        import subprocess, os
        if os.name != "nt":
            self.skipTest("windows only")
        out = subprocess.run(["schtasks", "/query", "/fo", "csv"], capture_output=True, text=True).stdout
        for old in ["control-chat-ui worker", "pickle-chat worker", "Wakeword Test", "junie-mset-diff"]:
            self.assertNotIn(old, out)

    def test_config_tasks_exist(self):
        # 설정의 task 이름이 실제 예약 작업에 있어야 한다 (desktop에서만)
        import json, subprocess, os
        if os.name != "nt":
            self.skipTest("windows only")
        cfg = json.loads((ROOT / "tray-config.json").read_text(encoding="utf-8-sig"))
        out = subprocess.run(["schtasks", "/query", "/fo", "csv"], capture_output=True, text=True).stdout
        for svc in cfg.get("services", []):
            t = svc.get("task", "")
            if t:
                self.assertIn(t, out, svc["name"])

    def test_web_does_not_render_screensaver_itself(self):
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        self.assertNotIn("drawScreensaver(now)", page)


if __name__ == "__main__":
    unittest.main()
