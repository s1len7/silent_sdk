"""TUI 키 힌트 정본(tui_keys) · 폭 제한 축약 · 2단 포커스(M11) · PID 우측 잘림 회귀 테스트.

- 모든 탭·모드의 힌트가 `[Key] Label` 꼴로 통일되는지
- 터미널 폭을 넘지 않고, 낮은 우선순위 항목이 압축·생략되며 단어 중간에서 잘리지 않는지
  (생략 시 [?] 도움말 / M11은 [F1] 도움말 표시)
- M11 Shell ↔ Inner 포커스: Shell은 허브 전환키·Enter 조작 진입, Inner는 M11 전용 키·Esc 허브로
- 힌트 표의 공통/허브 키 충돌 감지
- Services PID 줄의 우측 잘림 수정(남은 폭에 맞춘 PID 축약·+N, ellipsis)
"""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402
import tui_keys  # noqa: E402
import tui_macros  # noqa: E402
import tui_pages  # noqa: E402
import tui_repo  # noqa: E402
import tui_style  # noqa: E402

ITEM_RE = re.compile(r"^\[[^\]\[]+\] .+$")
TABS = ("services", "storage", "ssh", "tasks", "agents", "reason", "scrcpy",
        "m11", "macros", "settings")


def _items_in(text):
    """`[Key] Label` 항목을 공백 기준으로 되살리기보다, 대괄호 키 개수로 항목 수를 센다."""
    return re.findall(r"\[[^\]\[]+\]", text)


class CanonicalHintFormatTest(unittest.TestCase):
    def test_every_tab_full_hint_uses_canonical_bracket_format(self):
        for tab in TABS:
            for web in (False, True):
                hint = tui_keys.format_key_hints(tab, "shell", None, web=web)
                if not hint:
                    continue
                with self.subTest(tab=tab, web=web):
                    self.assertNotIn("=", hint)
                    self.assertNotIn("[...", hint)
                    self.assertEqual(hint.count("["), hint.count("]"), hint)
                    # 항목 시작은 모두 `[Key] ` 꼴이다
                    self.assertTrue(hint.startswith("["), hint)
                    # 키 대괄호 뒤에는 반드시 공백+라벨이 온다
                    self.assertRegex(hint, r"^\[[^\]]+\] .*")

    def test_every_item_matches_bracket_label_shape(self):
        for tab in TABS:
            for mode in ("shell", "inner"):
                items = tui_keys.hint_items(tab, mode)
                if not items:
                    continue
                for it in items:
                    text = f"[{it['keys']}] {it['label']}"
                    with self.subTest(tab=tab, mode=mode, item=text):
                        self.assertRegex(text, ITEM_RE)

    def test_common_hint_items_are_derived_from_control_keys(self):
        tokens = set()
        for keys in tui_keys.CONTROL_KEYS.values():
            tokens.update(keys)
        select = tui_keys.hint_key_tokens(tui_keys.COMMON_HINT_ITEMS["select"]["keys"])
        self.assertTrue(set(select) <= tokens, select)
        self.assertEqual(tui_keys.hint_key_tokens(tui_keys.COMMON_HINT_ITEMS["enter"]["keys"]),
                         tui_keys.CONTROL_KEYS["enter"])
        self.assertEqual(tui_keys.hint_key_tokens(tui_keys.COMMON_HINT_ITEMS["refresh"]["keys"]),
                         tui_keys.CONTROL_KEYS["refresh"])
        self.assertEqual(tui_keys.hint_key_tokens(tui_keys.COMMON_HINT_ITEMS["search"]["keys"]),
                         tui_keys.CONTROL_KEYS["search"])
        back = tui_keys.hint_key_tokens(tui_keys.COMMON_HINT_ITEMS["back"]["keys"])
        self.assertEqual(set(back), set(tui_keys.CONTROL_KEYS["back"]) | set(tui_keys.CONTROL_KEYS["quit"]))

    def test_two_arg_tab_width_form_matches_three_arg_form(self):
        self.assertEqual(tui_keys.format_key_hints("services", 80),
                         tui_keys.format_key_hints("services", "shell", 80))


class WidthAwareHintTest(unittest.TestCase):
    def test_hints_never_exceed_width_and_never_clip_mid_token(self):
        for tab in TABS:
            for mode in ("shell", "inner"):
                for width in (36, 40, 50, 60, 72, 78, 80, 100, 120, 160):
                    hint = tui_keys.format_key_hints(tab, mode, width)
                    with self.subTest(tab=tab, mode=mode, width=width):
                        self.assertLessEqual(tui_style._disp_width(hint), width, hint)
                        self.assertEqual(hint.count("["), hint.count("]"), hint)
                        self.assertNotIn("...", hint)
                        # 잘린 대괄호 조각이 없고, 헬프 표시는 완전한 항목이어야 한다
                        for key in _items_in(hint):
                            self.assertNotIn(" ", key)
                            self.assertGreater(len(key), 2, key)

    def test_services_80_columns_keeps_all_absorbed_keys(self):
        hint = tui_keys.format_key_hints("services", "shell", 80)
        self.assertLessEqual(tui_style._disp_width(hint), 80)
        for token in ("[Enter] 실행", "[R] 새로고침", "[/] 필터", "[L] 로그",
                      "[U] 업데이트", "[D] Storage"):
            self.assertIn(token, hint)
        # 종료는 공통 Esc/Q 키라 80칼럼에서는 떨어지고, 넓은 폭에서는 다시 보인다
        self.assertNotIn("[Esc/Q] 종료", hint)
        wide = tui_keys.format_key_hints("services", "shell", 120)
        self.assertIn("[Esc/Q] 종료", wide)

    def test_narrow_width_drops_low_priority_items_into_help_indicator(self):
        narrow = tui_keys.format_key_hints("services", "shell", 40)
        self.assertLessEqual(tui_style._disp_width(narrow), 40)
        self.assertIn("[?] 도움말", narrow)
        self.assertIn("[Enter] 실행", narrow)
        # 생략된 항목을 단어 중간에서 자른 흔적이 없다
        self.assertNotIn("업데", narrow)
        self.assertNotIn("Stor", narrow)

    def test_m11_inner_help_uses_f1_indicator_and_keeps_f1_item(self):
        narrow = tui_keys.format_key_hints("m11", "inner", 40)
        self.assertLessEqual(tui_style._disp_width(narrow), 40)
        self.assertIn("[F1] 도움말", narrow)
        self.assertIn("[Esc] 허브로", narrow)
        self.assertNotIn("[?]", narrow)

    def test_help_lines_cover_every_item_and_fit_width(self):
        items = tui_keys.hint_items("services", "shell")
        lines = tui_keys.hint_help_lines("services", "shell", width=36)
        for line in lines:
            self.assertLessEqual(tui_style._disp_width(line), 36, line)
        joined = " ".join(lines)
        for it in items:
            self.assertIn(f"[{it['keys']}] {it['label']}", joined)


class HintTableCollisionTest(unittest.TestCase):
    def test_default_table_has_no_collisions(self):
        self.assertEqual(tui_keys.detect_hint_collisions(), [])

    def test_detects_shell_hub_collision_without_override(self):
        table = {"m11": {"shell": {"extra": (
            {"keys": "←/→", "label": "그리드", "priority": 50},
        )}}}
        conflicts = tui_keys.detect_hint_collisions(table)
        self.assertTrue(any(c[0] == "m11" and c[3] == "hub" for c in conflicts), conflicts)

    def test_detects_common_key_collision_without_override(self):
        table = {"services": {"shell": {"extra": (
            {"keys": "R", "label": "리프레시", "priority": 50},
        )}}}
        conflicts = tui_keys.detect_hint_collisions(table)
        self.assertTrue(any(c[0] == "services" and c[3] == "common" for c in conflicts), conflicts)

    def test_declared_override_and_hub_items_are_allowed(self):
        table = {"m11": {"shell": {"extra": (
            {"keys": "←/→", "label": "탭", "priority": 50, "hub": True},
            {"keys": "Enter", "label": "조작 진입", "priority": 50, "override": True},
        )}, "inner": {"extra": (
            {"keys": "←/→", "label": "그리드", "priority": 50, "override": True},
        )}}}
        self.assertEqual(tui_keys.detect_hint_collisions(table), [])

    def test_detects_inner_hub_key_without_override(self):
        table = {"m11": {"inner": {"extra": (
            {"keys": "←/→", "label": "그리드", "priority": 50},
        )}}}
        conflicts = tui_keys.detect_hint_collisions(table)
        self.assertTrue(any(c[0] == "m11" and c[1] == "inner" for c in conflicts), conflicts)

    def test_m11_inner_declares_left_right_override(self):
        inner = tui_keys.TAB_EXTRA_KEYS["m11"]["inner"]["extra"]
        arrow = next(it for it in inner if it["keys"] == "←/→")
        self.assertTrue(arrow.get("override"))


class TwoLevelFocusHintTest(unittest.TestCase):
    def test_only_m11_supports_inner_focus_for_now(self):
        self.assertTrue(tui_keys.tab_supports_inner_focus("m11"))
        for tab in ("services", "storage", "ssh", "macros", "settings"):
            self.assertFalse(tui_keys.tab_supports_inner_focus(tab), tab)

    def test_focus_badges(self):
        self.assertIn("[Enter] 조작 진입", tui_keys.focus_badge("m11", "shell"))
        self.assertIn("SHELL", tui_keys.focus_badge("m11", "shell"))
        self.assertEqual(tui_keys.focus_badge("m11", "inner"), "M11 · [Esc] 허브로")

    def test_m11_shell_hint_is_hub_only_and_advertises_enter(self):
        hint = tui_keys.format_key_hints("m11", "shell", 120)
        for token in ("[←/→] 탭", "[Tab/Shift+Tab] 탭", "[1-9] 탭",
                      "[Enter] 조작 진입", "[Esc/q] Services"):
            self.assertIn(token, hint)
        # Shell에서는 M11 전용 키(그리드·F키·열기)를 안내하지 않는다
        for gone in ("그리드", "도움말", "열기", "[Space]"):
            self.assertNotIn(gone, hint)

    def test_m11_inner_hint_owns_keyboard_and_shows_escape_to_shell(self):
        hint = tui_keys.format_key_hints("m11", "inner", 120)
        for token in ("[Esc] 허브로", "[F1] 도움말", "[←/→] 그리드", "[Enter/L] 열기",
                      "[F10] MCD", "[Alt+X] 나가기"):
            self.assertIn(token, hint)
        # Inner에서는 ←/→가 탭 전환이 아니라 그리드 이동임을 분명히 보여 준다
        self.assertNotIn("[←/→] 탭", hint)


class M11FocusRenderTest(unittest.TestCase):
    LISTING = {
        "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
        "counts": {"files": 1, "dirs": 0, "bytes_text": "5", "free_text": "1K"},
        "entries": [{"name": "a.txt", "ext": "TXT", "size_text": "5",
                     "time": "27-01-01 00:00", "is_dir": False, "is_up": False, "rel": "a.txt"}],
    }

    def test_shell_and_inner_frames_show_distinct_mode_badges_and_hints(self):
        shell = tui.render_m11_frame(self.LISTING, width=100, height=16, color=False,
                                     focus_mode="shell")
        inner = tui.render_m11_frame(self.LISTING, width=100, height=16, color=False,
                                     focus_mode="inner")
        self.assertIn("SHELL · [Enter] 조작 진입", shell)
        self.assertIn("[←/→] 탭", shell)
        self.assertNotIn("[F1] 도움말", shell)
        self.assertIn("M11 · [Esc] 허브로", inner)
        self.assertIn("[F1] 도움말", inner)
        self.assertIn("[←/→] 그리드", inner)

    def test_border_highlight_differs_between_shell_and_inner(self):
        pal = core.THEMES[core.DEFAULT_TUI_THEME]
        shell = tui.render_m11_frame(self.LISTING, width=100, height=16, color=True,
                                     focus_mode="shell")
        inner = tui.render_m11_frame(self.LISTING, width=100, height=16, color=True,
                                     focus_mode="inner")
        border_code = "38;2;%d;%d;%d" % pal["border"]
        bright_code = "38;2;%d;%d;%d" % pal["border_bright"]
        self.assertIn(bright_code, inner)
        self.assertIn(border_code, shell)
        # Shell 테두리는 Inner의 강조 테두리색(border_bright)을 창 테두리에 쓰지 않는다
        shell_top = shell.splitlines()[1]
        self.assertNotIn(bright_code, shell_top)

    def test_frames_fit_width_at_all_sizes(self):
        for width, height in ((40, 12), (60, 16), (78, 16), (120, 24)):
            for mode in ("shell", "inner"):
                frame = tui.render_m11_frame(self.LISTING, width=width, height=height,
                                             color=False, focus_mode=mode)
                lines = frame.split("\n")
                self.assertEqual(len(lines), height)
                for line in lines:
                    self.assertLessEqual(tui_style._disp_width(line), width, (mode, width, line))


class ServicesPidClippingTest(unittest.TestCase):
    STATUS = {
        "services": [{
            "name": "slack-mail-bridge-service", "alive": True, "port": 8777, "portOk": True,
            "taskState": "Running", "expectedOff": False, "dependencyDown": False,
            "pids": [17828, 32712, 45678, 99999],
        }],
        "ssh": {"state": "fresh", "devices": []}, "overview": {},
    }

    def _row(self, width):
        frame = tui_pages.render_page_frame("services", self.STATUS, width=width,
                                            height=14, color=False)
        for line in frame.splitlines():
            self.assertLessEqual(tui_style._disp_width(line), width, line)
        return next(ln for ln in frame.splitlines() if "slack-mail-bridge-service" in ln)

    def test_wide_shows_all_pids(self):
        row = self._row(140)
        self.assertIn("PID 17828,32712,45678,99999", row)

    def test_narrow_compacts_pid_list_with_plus_count(self):
        row = self._row(80)
        self.assertIn("PID 17828,32712 +2", row)
        # 잘린 숫자 조각이 줄 끝에 남지 않는다(예: `PID 17828,327`)
        self.assertNotRegex(row.rstrip(), r"PID \d+(,\d+)?$")

    def test_very_narrow_omits_pid_and_ends_cleanly_with_ellipsis(self):
        row = self._row(40)
        self.assertTrue(row.rstrip().endswith("…"), row)
        self.assertNotRegex(row, r"PID \d*$")

    def test_clip_ellipsis_reserves_one_column_and_keeps_ansi(self):
        self.assertEqual(tui_style._clip_ellipsis("abcdefghij", 5), "abcd…")
        self.assertEqual(tui_style._disp_width(tui_style._clip_ellipsis("abcdefghij", 5)), 5)
        colored = "\x1b[38;2;1;2;3mabcdefghij\x1b[0m"
        clipped = tui_style._clip_ellipsis(colored, 5)
        self.assertIn("…", clipped)
        self.assertTrue(clipped.endswith("\x1b[0m"))
        self.assertEqual(tui_style._disp_width(clipped), 5)
        # 한글 폭(2칸)도 깨지지 않는다
        hangul = tui_style._clip_ellipsis("가나다라마바사", 6)
        self.assertLessEqual(tui_style._disp_width(hangul), 6)
        self.assertTrue(hangul.endswith("…"))


class HelpOverlayRenderTest(unittest.TestCase):
    def test_every_tab_renderer_accepts_help_lines_overlay(self):
        page = tui_pages.render_page_frame(
            "services", {"services": []}, width=60, height=16, color=False,
            help_lines=tui_keys.hint_help_lines("services", "shell", width=56))
        self.assertIn("전체 키 안내", page)
        self.assertIn("[L] 로그", page)

        repo = tui.render_repo_size_frame(
            (1000, {"tools": (900, {}), "(files)": (100, {})}),
            repo_name="demo", fmt_fn=lambda n: f"{n}B", width=60, height=16,
            help_lines=tui_keys.hint_help_lines("storage", "shell", width=56))
        self.assertIn("전체 키 안내", repo)
        self.assertIn("[T] 정렬", repo)

        macros = tui_macros.render_macros_frame(
            {"available": True, "macros": []}, width=60, height=16, color=False,
            help_lines=tui_keys.hint_help_lines("macros", "shell", width=56))
        self.assertIn("전체 키 안내", macros)
        self.assertIn("[A] 실행 (y 확인)", macros)

        settings = tui.render_settings_frame(
            width=60, height=16, color=False,
            help_lines=tui_keys.hint_help_lines("settings", "shell", width=56))
        self.assertIn("전체 키 안내", settings)
        self.assertIn("[Enter/Space] 변경", settings)

        # 각 오버레이 프레임도 정해진 폭·높이를 넘지 않는다
        for frame, width, height in ((page, 60, 16), (repo, 60, 16), (macros, 60, 16),
                                     (settings, 60, 16)):
            lines = frame.split("\n")
            self.assertEqual(len(lines), height)
            for line in lines:
                self.assertLessEqual(tui_style._disp_width(line), width, line)


if __name__ == "__main__":
    unittest.main()
