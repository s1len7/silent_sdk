"""tui_m11.py 경계·오류 계약 회귀 테스트.

기존 M11 1·2·3단계/테마 테스트가 다루지 않는 가장자리만 고정한다.
- 선택/찾기/정렬/루트 순환 헬퍼의 빈 입력·비정상 커서·알 수 없는 값 폴백
- _m11_hex_rgb 색 파싱 폴백, 에이전트 별칭 정규화 경계(64자), m11_list_agents dict 분기
- m11_clip_reply 경계(200줄, 32KB, None)
- render_m11_frame의 목록 없음 오류, 커서 클램프, 선택 표시(*), 미리보기 오프셋 클램프
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402
import tui_m11  # noqa: E402


def _entries():
    return [
        {"name": "..", "is_up": True, "is_dir": True, "rel": ""},
        {"name": "docs", "is_dir": True, "rel": "docs"},
        {"name": "README.md", "is_dir": False, "rel": "README.md"},
        {"name": "readme.txt", "is_dir": False, "rel": "readme.txt"},
        {"name": "App.py", "is_dir": False, "rel": "App.py"},
    ]


class M11HelperEdgeTest(unittest.TestCase):
    def test_quick_indices_skips_non_dict_entries(self):
        entries = [None, "str", 5, {"name": "a.txt"}, {"name": "b.md"}]
        self.assertEqual(tui_m11.m11_quick_indices(entries, "txt"), [3])
        self.assertEqual(tui_m11.m11_quick_indices(None, "a"), [])
        self.assertEqual(tui_m11.m11_quick_jump(entries, "b", 0), 4)

    def test_quick_jump_wraps_out_of_range_and_negative_start(self):
        entries = _entries()
        self.assertEqual(tui_m11.m11_quick_jump(entries, "read", 99), 2)
        self.assertEqual(tui_m11.m11_quick_jump(entries, "read", -1), 2)
        self.assertEqual(tui_m11.m11_quick_jump(entries, "read", 3), 3)
        self.assertEqual(tui_m11.m11_quick_jump(entries, "  ", 0), -1)

    def test_selection_helpers_handle_empty_and_name_fallback(self):
        self.assertEqual(tui_m11.m11_select_all([], set()), set())
        self.assertEqual(tui_m11.m11_invert_selection([], set()), set())
        # rel이 비어 있으면 name을 선택 키로 쓴다
        entries = [{"name": "only.txt", "rel": ""}, {"name": "..", "is_up": True, "rel": ""}]
        picked = tui_m11.m11_select_all(entries, set())
        self.assertEqual(picked, {"only.txt"})
        self.assertEqual(tui_m11.m11_select_all(entries, picked), set())
        # 토글 결과는 입력 set을 바꾸지 않는 새 set다
        original = {"docs"}
        result = tui_m11.m11_select_all(_entries(), original)
        self.assertEqual(original, {"docs"})
        self.assertIsNot(result, original)

    def test_sort_indicator_unknown_sort_and_truthy_reverse(self):
        self.assertEqual(tui_m11.m11_sort_indicator("date", True), "Date ↓")
        self.assertEqual(tui_m11.m11_sort_indicator("custom-sort", False), "custom-sort ↑")
        self.assertEqual(tui_m11.m11_sort_indicator("ext", 1), "Ext ↓")
        self.assertTrue(tui_m11.m11_toggle_reverse(None))
        self.assertTrue(tui_m11.m11_toggle_reverse(0))
        self.assertFalse(tui_m11.m11_toggle_reverse("yes"))

    def test_op_targets_tolerates_bad_cursor_and_requires_rel(self):
        entries = _entries()
        for cursor in ("x", None, [], {}):
            with self.subTest(cursor=cursor):
                self.assertEqual(tui_m11.m11_op_targets(entries, cursor, set()), [])
        # 숫자로 바뀌는 float 커서는 int()로 잘라 쓴다
        self.assertEqual(tui_m11.m11_op_targets(entries, 1.9, set()), ["docs"])
        self.assertEqual(tui_m11.m11_op_targets(entries, 99, set()), [])
        self.assertEqual(tui_m11.m11_op_targets(entries, -1, set()), [])
        # rel이 없는 항목은 대상이 될 수 없다
        name_only = [{"name": "a.txt", "rel": ""}]
        self.assertEqual(tui_m11.m11_op_targets(name_only, 0, set()), [])
        self.assertEqual(tui_m11.m11_op_targets(entries, 2, {"docs", "stale"}), ["docs"])

    def test_dir_input_root_and_backslash_paths(self):
        self.assertEqual(tui_m11.m11_dir_input("/"), "./")
        self.assertEqual(tui_m11.m11_dir_input("///"), "./")
        self.assertEqual(tui_m11.m11_dir_input("docs/sub/"), "docs/sub/")
        self.assertEqual(tui_m11.m11_dir_input("\\docs\\sub\\"), "docs/sub/")
        self.assertEqual(tui_m11.m11_dir_input(None), "./")

    def test_cycle_root_unknown_current_and_zero_step(self):
        roots = ["a", "b", "c"]
        # 현재 값이 목록에 없으면 0번에서 시작해 step만큼 이동한다
        self.assertEqual(tui_m11.m11_cycle_root(roots, "zzz", 1), (1, "b"))
        self.assertEqual(tui_m11.m11_cycle_root(roots, "zzz", -1), (2, "c"))
        # step 0은 앞으로(+1)로 본다
        self.assertEqual(tui_m11.m11_cycle_root(roots, "a", 0), (1, "b"))
        self.assertEqual(tui_m11.m11_cycle_root(["only"], "x", 1), (0, "only"))
        self.assertEqual(tui_m11.m11_cycle_root(None, "a", 1), (0, "a"))

    def test_hex_rgb_parses_mixed_case_and_falls_back(self):
        fallback = (1, 2, 3)
        self.assertEqual(tui_m11._m11_hex_rgb("#aAbBcC", fallback), (170, 187, 204))
        self.assertEqual(tui_m11._m11_hex_rgb("#000000", fallback), (0, 0, 0))
        for bad in ("#zzzzzz", "#12345", "#1234567", "aabbcc", "", None, 123):
            with self.subTest(bad=bad):
                self.assertEqual(tui_m11._m11_hex_rgb(bad, fallback), fallback)


class M11AgentEdgeTest(unittest.TestCase):
    def test_agent_normalize_handles_alias_and_id_fallbacks(self):
        agents = tui_m11._m11_agent_normalize([
            {"id": "claude-sonnet"},
            {"alias": "devin"},
            {"alias": "a" * 64, "id": "max-len"},
            {"alias": "b" * 65},
            {"alias": "-dash"},
            {"alias": "devin", "id": "duplicate"},
            {"alias": "1starts-digit", "id": "  spaced-id  "},
            None, 42,
        ])
        self.assertEqual(agents, [
            {"alias": "claude-sonnet", "id": "claude-sonnet", "label": "claude-sonnet"},
            {"alias": "devin", "id": "devin", "label": "devin"},
            {"alias": "a" * 64, "id": "max-len", "label": "a" * 64},
            {"alias": "1starts-digit", "id": "spaced-id", "label": "1starts-digit"},
        ])

    def test_list_agents_dict_branch_active_aliases_and_defaults(self):
        info = tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: {
            "bridge": True,
            "agents": [{"alias": "devin", "id": "devin"}, "claude", {"alias": "bad alias"}],
            "active_aliases": [" devin ", "", "fallback-only"],
            "default": "claude",
        })
        self.assertEqual(info["bridge"], True)
        self.assertEqual([a["alias"] for a in info["agents"]], ["devin", "claude"])
        self.assertEqual(info["active_aliases"], ["devin", "fallback-only"])
        self.assertEqual(info["default"], "claude")

        # active_aliases가 목록이 아니면 형식 필터 전 원시 별칭에서 만든다
        info = tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: {
            "agents": [{"alias": "devin", "id": "d"}, "bad alias", "devin"],
            "active_aliases": "not-a-list",
            "default": "",
        })
        self.assertEqual(info["active_aliases"], ["devin", "bad alias"])
        self.assertEqual(info["default"], "devin")

        # bridge:false와 빈 목록은 그대로 보존한다
        info = tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: {
            "bridge": False, "agents": [], "default": ""})
        self.assertEqual(info, {"bridge": False, "agents": [], "default": "",
                                "active_aliases": []})

    def test_list_agents_non_dict_raw_and_none(self):
        self.assertEqual(tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: None),
                         {"bridge": True, "agents": [], "default": "", "active_aliases": []})
        info = tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: ["z", "y"])
        self.assertEqual(info["default"], "z")
        self.assertEqual(info["active_aliases"], ["z", "y"])

    def test_clip_reply_boundaries(self):
        self.assertEqual(tui_m11.m11_clip_reply(None),
                         {"text": "", "truncated": False, "line_count": 0, "bytes": 0})
        exact_lines = "\n".join("line %d" % i for i in range(200))
        clipped = tui_m11.m11_clip_reply(exact_lines)
        self.assertFalse(clipped["truncated"])
        self.assertEqual(clipped["line_count"], 200)
        over = tui_m11.m11_clip_reply(exact_lines + "\nline 200")
        self.assertTrue(over["truncated"])
        self.assertEqual(over["line_count"], 200)
        self.assertEqual(over["text"], exact_lines)

        limit = tui_m11.M11_AGENT_REPLY_MAX_BYTES
        at_limit = tui_m11.m11_clip_reply("a" * limit)
        self.assertFalse(at_limit["truncated"])
        self.assertEqual(at_limit["bytes"], limit)
        over_limit = tui_m11.m11_clip_reply("a" * (limit + 1))
        self.assertTrue(over_limit["truncated"])
        self.assertEqual(over_limit["bytes"], limit)

    def test_agent_message_strips_prompt_whitespace(self):
        message = tui_m11.m11_agent_message("  hi  \n", ["a.txt"])
        self.assertTrue(message.startswith("hi\n\n"))
        self.assertIn("```text\na.txt\n```", message)


class M11RenderEdgeTest(unittest.TestCase):
    def _listing(self, entries=None):
        return {
            "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
            "counts": {"files": 2, "dirs": 1, "bytes_text": "5", "free_text": "1K"},
            "entries": entries if entries is not None else [
                {"name": "..", "is_up": True, "is_dir": True, "rel": ""},
                {"name": "docs", "is_dir": True, "rel": "docs"},
                {"name": "a.txt", "ext": "TXT", "size_text": "5",
                 "time": "27-01-01 00:00", "is_dir": False, "is_up": False, "rel": "a.txt"},
            ],
        }

    def test_missing_listing_shows_load_error_within_bounds(self):
        frame = tui.render_m11_frame(None, width=78, height=14, color=False)
        lines = frame.split("\n")
        self.assertEqual(len(lines), 14)
        for line in lines:
            self.assertLessEqual(tui._disp_width(line), 78)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("목록을 불러오지 못했습니다.", plain)
        # 목록이 없으면 상태줄은 지표 대신 오류를 보여 준다
        self.assertIn("오류: 목록을 불러오지 못했습니다.", plain.split("\n")[-2])

    def test_cursor_is_clamped_and_selected_marker_is_shown(self):
        listing = self._listing()
        frame = tui.render_m11_frame(listing, width=110, height=14, color=False,
                                     cursor=99, selected={"docs"})
        plain = tui.ANSI_RE.sub("", frame)
        lines = plain.split("\n")
        # 커서는 마지막 항목(a.txt)으로 클램프된다
        marked = [ln for ln in lines if "▸" in ln]
        self.assertEqual(len(marked), 1)
        self.assertIn("▸a.txt", marked[0])
        # 선택된 행은 '*' 표시, 상위 항목은 '..'로 남는다
        self.assertIn("*docs", plain)
        self.assertIn("..", plain)
        self.assertIn("Sel:1", plain)

    def test_preview_offset_is_clamped_for_short_files(self):
        listing = self._listing()
        preview = {"name": "a.txt", "size_text": "5", "line_count": 3, "truncated": False,
                   "lines": ["first", "second", "third"]}
        for offset in (0, -5, 999):
            with self.subTest(offset=offset):
                frame = tui.render_m11_frame(listing, width=90, height=16, color=False,
                                             preview=preview, preview_offset=offset)
                plain = tui.ANSI_RE.sub("", frame)
                lines = plain.split("\n")
                self.assertEqual(len(lines), 16)
                for line in lines:
                    self.assertLessEqual(tui._disp_width(line), 90)
                self.assertIn("1 │ first", plain)
                self.assertIn("3 │ third", plain)
                self.assertIn("Preview: a.txt", plain)
                self.assertIn("Lines:3", plain)

    def test_agent_overlay_with_empty_reply_still_renders_status(self):
        listing = self._listing()
        agent = {"agent": "devin", "paths": [], "reply": "", "truncated": False,
                 "line_count": 0, "bytes": 0, "elapsed_ms": 12}
        frame = tui.render_m11_frame(listing, width=90, height=16, color=False, agent=agent)
        plain = tui.ANSI_RE.sub("", frame)
        lines = plain.split("\n")
        self.assertEqual(len(lines), 16)
        for line in lines:
            self.assertLessEqual(tui._disp_width(line), 90)
        self.assertIn("Agent: devin", plain)
        self.assertIn("Paths:0", plain)
        self.assertIn("Lines:0", plain)
        self.assertIn("Bytes:0", plain)
        self.assertNotIn("Truncated", plain)

    def test_prompt_overrides_error_status_and_error_notice_uses_down_color(self):
        listing = self._listing()
        prompt_frame = tui.render_m11_frame(
            listing, width=90, height=14, color=False, error="old error", prompt="작업 중")
        plain = tui.ANSI_RE.sub("", prompt_frame)
        self.assertIn("작업 중", plain)
        self.assertNotIn("old error", plain)
        color_frame = tui.render_m11_frame(
            listing, width=90, height=14, color=True, theme="crt-green",
            notice="오류: destination already exists: a.txt")
        palette = core.get_theme_palette("crt-green")
        down_code = "%d;%d;%d" % tuple(palette["down"])
        self.assertIn(down_code, color_frame)


if __name__ == "__main__":
    unittest.main()
