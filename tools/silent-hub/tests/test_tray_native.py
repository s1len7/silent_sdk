"""트레이 메뉴 네이티브 기본 검사.

항목 여백을 커스텀하면 메뉴 크기 재계산으로 두 번 그려진다.
네이티브 기본 여백을 유지하는지 검사한다.
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from page_source import page_source  # noqa: E402
import core  # noqa: E402


class TrayNativeTest(unittest.TestCase):
    def test_no_custom_item_padding(self):
        text = (ROOT / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8-sig")
        self.assertNotIn("$item.Padding", text)

    def test_tray_menu_lists_summary_and_warnings_only(self):
        # 개별 프로세스 목록은 TUI로 넘기고, 트레이 메뉴에는 요약 1줄과 이상 경고만 둔다.
        text = (ROOT / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8-sig")
        self.assertIn('"실행 중 $ok / $($counted.Count)"', text)
        self.assertIn(
            "$problemInfos = @($infos | Where-Object { (-not $_.ExpectedOff) -and ((-not $_.Alive) -or (-not $_.PortOk)) })",
            text,
        )
        self.assertIn('$item = $menu.Items.Add("⚠ $($info.Service.Name) - 중지됨 (클릭해 재시작)")', text)
        self.assertNotIn("(click to restart)", text)
        self.assertNotIn("$label = $info.Text", text)
        # 멈춘 서비스 재시작 클릭과 실패한 예약 작업 경고는 남는다.
        self.assertIn("restart-click", text)
        self.assertIn("Get-PeriodicTaskInfo | Where-Object { -not $_.Ok }", text)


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
        page = page_source()
        self.assertNotIn("scr.style.width", page)
        self.assertIn("chatInput.focus()", page)

    def test_console_web_parity_all(self):
        # 동등화 전수: 렌더·입력·상태가 콘솔/웹 양쪽에 있어야 한다
        tui = (ROOT / "tui.py").read_text(encoding="utf-8")
        page = page_source()
        tui_page = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        for fn in ["render_nexus_frame", "render_screensaver_frame", "render_frame"]:
            self.assertIn(fn, tui)
        self.assertIn("render_nexus_frame", tui_page)
        self.assertIn("render_screensaver_frame", tui_page)
        # 웹 Services는 구 Monitor render_frame 대신 공용 페이지 렌더(render_page_frame)를 쓴다
        self.assertIn("render_page_frame", tui_page)
        # 오브 on/off 토글은 스크린세이버·웹 모두에서 제거됐다(마우스 클릭은 Nexus 포커스·최소화만)
        self.assertIn('"click"', tui)
        self.assertNotIn("ss_show_orb", tui)
        self.assertNotIn("orb", page)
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
        page = page_source()
        self.assertNotIn("drawScreensaver(now)", page)

    def test_discord_match_ignores_discord_desktop_app(self):
        # Discord 데스크톱 앱(Discord.exe)이 떠 있어도 python Discord 브리지가 없으면
        # 꺼진 것으로 판정해야 한다 — match는 브리지 모듈 경로로 한정한다.
        cfg = json.loads((ROOT / "tray-config.json").read_text(encoding="utf-8-sig"))
        svc = next(s for s in cfg["services"] if s["name"] == "discord@agent-bridge")
        self.assertIn("agent-bridge\\discord\\", svc["match"].lower())
        procs = [
            {"pid": 1, "name": "Discord.exe",
             "cmd": r'"C:\Users\me\AppData\Local\Discord\app-1.0.9001\Discord.exe" --type=renderer'},
            {"pid": 2, "name": "python.exe",
             "cmd": r"python.exe bridge.py --profile all --config C:\repo\tools\silent-hub\agent-bridge\discord\config.json"},
        ]
        self.assertEqual([m["pid"] for m in core.find_matches(svc, procs)], [2])

    def test_agent_bridge_matches_are_not_bare_words(self):
        # process 필터만 믿지 않고 match도 서비스 경로·스크립트 이름으로 한정한다.
        cfg = json.loads((ROOT / "tray-config.json").read_text(encoding="utf-8-sig"))
        svcs = {s["name"]: s for s in cfg["services"]}
        self.assertNotEqual(svcs["agent-bridge"]["match"].strip().lower(), "middleware")
        self.assertNotEqual(svcs["discord@agent-bridge"]["match"].strip().lower(), "discord")
        self.assertIn("agent-bridge\\agentpeerchat\\",
                      svcs["agentpeerchat@agent-bridge"]["match"].lower())

    def test_tray_module_running_filters_by_process(self):
        # Test-ModuleRunning은 core.find_matches처럼 process(실행 파일 이름)를 먼저
        # 거르고, 포트가 설정된 서비스는 포트 응답도 생존으로 인정해야 한다.
        text = (ROOT / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8-sig")
        body = text[text.index("function Test-ModuleRunning"):text.index("function Invoke-ModuleEnsure")]
        self.assertIn("$Svc.process", body)
        self.assertIn("python.exe", body)
        self.assertIn("pythonw.exe", body)
        self.assertIn("$_.Name", body)
        self.assertIn("monitor-server.py", body)
        self.assertIn("Test-Port", body)


if __name__ == "__main__":
    unittest.main()
