# TUI Monitor 반응형(세로·가변 해상도) 레이아웃 검사.
# - 좁은 세로 화면: 2줄 카드형(포트·태스크 보존), 높이 부족 시 1줄 압축 폴백
# - 넓은 화면: 긴 서비스명(name_w 상한 48) 보존, 컬럼 정렬, 폭 초과 없음
# - 세로로 긴 화면: 남는 줄을 요약/로그 꼬리 패널로 정확히 채움(오버플로 금지)
# - tui_page.page_html() SS JSON: minW/minH/padW/padH 주입
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tui  # noqa: E402


def _svc(name, alive=True, port=8777, task="Running", pending=False, pids=None):
    return {
        "name": name,
        "alive": alive,
        "port": port,
        "portOk": alive and port > 0,
        "taskState": task,
        "expectedOff": False,
        "pending": pending,
        "pids": pids or [],
    }


def _status(services=None):
    return {
        "services": services if services is not None else [
            _svc("Dummy Service", True, 8777, "Running", pids=[1234]),
            _svc("agent-bridge-long-service", True, 9100, "Running"),
            _svc("tray-status", False, 0, "-"),
        ],
        "ssh": {"state": "fresh", "ageSeconds": 3,
                "devices": [{"name": "desk", "ok": True, "ms": 12}]},
        "version": {"label": "v1.2.3"},
        "appName": "silent-tray",
    }


def _plain(frame):
    return [tui.ANSI_RE.sub("", ln) for ln in frame.splitlines()]


class MonitorResponsiveTest(unittest.TestCase):
    def _assert_fits(self, frame, width, height):
        lines = frame.splitlines()
        max_w = max(tui._disp_width(ln) for ln in lines)
        self.assertLessEqual(max_w, width, f"line width {max_w} > {width}")
        self.assertLessEqual(len(lines), height, f"line count {len(lines)} > {height}")
        return lines

    def test_shared_viewport_constants_are_single_source(self):
        self.assertEqual((tui.VIEWPORT_PAD_W, tui.VIEWPORT_PAD_H), (1, 2))
        self.assertEqual(tui.NARROW_MONITOR_W, 54)
        # _viewport_size는 공통 여백 상수를 그대로 뺀다.
        vw, vh = tui._viewport_size(type("TS", (), {"columns": 80, "lines": 24})())
        self.assertEqual((vw, vh), (80 - tui.VIEWPORT_PAD_W, 24 - tui.VIEWPORT_PAD_H))

    def test_narrow_portrait_uses_two_line_cards_with_port_and_task(self):
        w, h = 44, 40
        frame = tui.render_frame(_status(), color=False, max_width=w, max_height=h)
        lines = self._assert_fits(frame, w, h)
        plain = _plain(frame)
        # 1행: 상태 배지 + 서비스명, 2행: 포트·태스크 보존 (좁은 화면에서도 유지)
        self.assertTrue(any("Dummy Service" in ln for ln in plain))
        self.assertTrue(any("port: :8777" in ln and "task: Running" in ln for ln in plain))
        self.assertTrue(any("port: :9100" in ln and "task: Running" in ln for ln in plain))
        self.assertTrue(any("port: -" in ln and "task: -" in ln for ln in plain))
        # 선택 강조는 첫 카드의 이름 줄에만 > 포인터
        first_svc = next(i for i, ln in enumerate(plain) if "Dummy Service" in ln)
        self.assertIn(">", plain[first_svc])
        # 세로로 긴 화면이므로 남는 줄은 요약 패널로 채워진다.
        self.assertIn("SUMMARY", frame)
        # 상태 열 헤더가 카드 모드에서도 유지된다.
        self.assertTrue(any("STATE" in ln and "SERVICE" in ln for ln in plain))

    def test_narrow_short_screen_falls_back_to_one_line_compressed(self):
        w, h = 44, 14
        frame = tui.render_frame(_status(), color=False, max_width=w, max_height=h)
        lines = self._assert_fits(frame, w, h)
        plain = _plain(frame)
        self.assertTrue(any("Dummy Service" in ln for ln in plain))
        # 높이가 부족하면(CARD_MIN_H 미만) 포트·태스크 세부 줄 없이 1줄 압축
        self.assertFalse(any("port:" in ln for ln in plain))
        self.assertLess(len(lines), tui.CARD_MIN_H)
        # 상·하단 테두리가 남아 있어야 한다 (잘려서 사라지지 않음)
        self.assertTrue(any(ln.startswith("╭") for ln in plain))
        self.assertTrue(any(ln.startswith("╰") for ln in plain))

    def test_wide_screen_preserves_long_service_names_and_columns_align(self):
        w, h = 140, 36
        long_name = "agent-bridge-super-long-service-name"  # 38자 (> 28)
        self.assertGreater(len(long_name), 28)
        status = _status([
            _svc(long_name, True, 8777, "Running"),
            _svc("tray-status", False, 0, "-"),
        ])
        frame = tui.render_frame(status, color=False, max_width=w, max_height=h)
        lines = self._assert_fits(frame, w, h)
        plain = _plain(frame)
        # name_w 상한이 48로 완화돼 28자 넘는 이름도 잘리지 않는다.
        self.assertTrue(any(long_name in ln for ln in plain), "long name was clipped")
        # 컬럼 정렬: 헤더의 PORT/TASK 위치가 값 컬럼과 맞는다 (상자 테두리 제외한 본문).
        head = next(ln for ln in plain if "SERVICE" in ln and "PORT" in ln)
        row = next(ln for ln in plain if long_name in ln)
        head_body = head[2:2 + (w - 4)]
        row_body = row[2:2 + (w - 4)]
        col = lambda s, tok: tui._disp_width(s[:s.index(tok)])
        self.assertEqual(col(head_body, "PORT"), col(row_body, ":8777"))
        self.assertEqual(col(head_body, "TASK"), col(row_body, "Running"))
        # 좌우 테두리가 한 열도 어긋나지 않는다.
        box_lines = [ln for ln in plain if ln.startswith(("╭", "│", "├", "╰"))]
        self.assertTrue(box_lines)
        self.assertTrue(all(tui._disp_width(ln) == w for ln in box_lines))

    def test_tall_screen_fills_within_eff_max_h(self):
        w, h = 60, 50
        frame = tui.render_frame(_status(), color=False, max_width=w, max_height=h)
        lines = self._assert_fits(frame, w, h)
        plain = _plain(frame)
        _, eff_max_h = tui._clamp_size(w, h)
        self.assertLessEqual(len(lines), eff_max_h)
        self.assertEqual(len(lines), eff_max_h, "tall screen should fill exactly")
        # 추가 패널 줄이 테두리/푸터를 깨지 않는다.
        box_idx = max(i for i, ln in enumerate(plain) if ln.startswith("╰"))
        self.assertEqual(plain[box_idx], "╰" + "─" * (w - 2) + "╯")
        self.assertTrue(plain[box_idx + 1].startswith(" [j/k] Move"))
        self.assertIn("SUMMARY", frame)
        # 모든 상자 줄의 폭이 정확히 w로 맞는다.
        for ln in plain:
            if ln.startswith(("╭", "│", "├", "╰")):
                self.assertEqual(tui._disp_width(ln), w, ln)

    def test_tall_screen_expands_log_tail_when_log_lines_given(self):
        w, h = 60, 50
        logs = [f"log-line-{i:02d}" for i in range(40)]
        frame = tui.render_frame(_status(), color=False, max_width=w, max_height=h,
                                 log_lines=logs)
        lines = self._assert_fits(frame, w, h)
        plain = _plain(frame)
        self.assertEqual(len(lines), h)
        self.assertIn("LOGS (tail)", frame)
        # 가장 최근 로그가 마지막에 보이고, 오래된 로그는 잘려 나간다.
        self.assertTrue(any("log-line-39" in ln for ln in plain))
        self.assertFalse(any("log-line-00" in ln for ln in plain))
        self.assertTrue(any(ln.startswith("╰") for ln in plain))

    def test_color_frame_never_exceeds_bounds(self):
        for w, h in ((44, 40), (44, 14), (140, 36), (60, 50), (56, 24)):
            frame = tui.render_frame(_status(), color=True, max_width=w, max_height=h)
            self._assert_fits(frame, w, h)

    def test_tui_page_injects_shared_viewport_constants_into_ss_json(self):
        spec = importlib.util.spec_from_file_location("tui_page_responsive", HERE / "web" / "tui_page.py")
        tui_page = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tui_page)
        html = tui_page.page_html(8777)
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        self.assertEqual(ss["minW"], tui.MIN_TERM_W)
        self.assertEqual(ss["minH"], tui.MIN_TERM_H)
        self.assertEqual(ss["padW"], tui.VIEWPORT_PAD_W)
        self.assertEqual(ss["padH"], tui.VIEWPORT_PAD_H)
        # page.html은 하드코딩 대신 SS의 공통 값을 참조한다.
        page = (HERE / "web" / "page.html").read_text(encoding="utf-8")
        self.assertIn("SS.minW", page)
        self.assertIn("SS.minH", page)
        self.assertIn("SS.padW", page)
        self.assertIn("SS.padH", page)


if __name__ == "__main__":
    unittest.main()
