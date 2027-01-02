"""M11 1단계(읽기 전용 확장) 테스트: 빠른 찾기·선택 일괄/반전·정렬 방향·루트 전환·파일 미리보기."""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tui  # noqa: E402
import tui_m11  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_m11_phase1", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-m11-phase1-token"  # secret-ok


def _entries():
    return [
        {"name": "..", "is_up": True, "is_dir": True, "rel": ""},
        {"name": "docs", "is_dir": True, "rel": "docs"},
        {"name": "README.md", "is_dir": False, "rel": "README.md"},
        {"name": "readme.txt", "is_dir": False, "rel": "readme.txt"},
        {"name": "App.py", "is_dir": False, "rel": "App.py"},
        {"name": "zeta.log", "is_dir": False, "rel": "zeta.log"},
    ]


def _write_config(path):
    path.write_text(json.dumps({
        "appName": "silent-hub",
        "services": [],
        "tui": {"theme": "crt-green", "keybindings": {"prevView": "left", "nextView": "right"}},
    }, ensure_ascii=False, indent=2), encoding="utf-8")


class M11QuickSearchTest(unittest.TestCase):
    def setUp(self):
        self.entries = _entries()

    def test_quick_search_is_case_insensitive_and_skips_up_entry(self):
        hits = tui_m11.m11_quick_indices(self.entries, "read")
        self.assertEqual(hits, [2, 3])
        hits = tui_m11.m11_quick_indices(self.entries, "APP")
        self.assertEqual(hits, [4])
        # '..' 상위 항목은 점이 들어가도 검색 대상이 아니다
        self.assertEqual(tui_m11.m11_quick_indices(self.entries, "."), [
            i for i, e in enumerate(self.entries) if not e.get("is_up") and "." in e["name"]
        ])
        self.assertEqual(tui_m11.m11_quick_indices(self.entries, ""), [])

    def test_quick_jump_moves_to_first_then_next_with_wrap(self):
        self.assertEqual(tui_m11.m11_quick_jump(self.entries, "read", 0), 2)
        self.assertEqual(tui_m11.m11_quick_jump(self.entries, "read", 3), 3)
        # 마지막 일치 다음은 처음으로 순환
        self.assertEqual(tui_m11.m11_quick_jump(self.entries, "read", 4), 2)
        self.assertEqual(tui_m11.m11_quick_jump(self.entries, "nothing", 0), -1)
        self.assertEqual(tui_m11.m11_quick_jump([], "a", 0), -1)

    def test_tui_render_shows_search_and_sort_direction(self):
        listing = {
            "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
            "reverse": True, "show_hidden": False,
            "counts": {"files": 1, "dirs": 0, "bytes_text": "5", "free_text": "1K"},
            "entries": [{"name": "a.txt", "ext": "TXT", "size_text": "5", "time": "27-01-01 00:00",
                         "is_dir": False, "is_up": False, "rel": "a.txt"}],
        }
        frame = tui.render_m11_frame(listing, width=120, height=18, color=False,
                                     reverse=True, search="read", root_label="~")
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("Sort:Name ↓", plain)
        self.assertIn("Find:read", plain)
        self.assertIn("Root:~", plain)


class M11SelectionTest(unittest.TestCase):
    def setUp(self):
        self.entries = _entries()
        self.rels = ["docs", "README.md", "readme.txt", "App.py", "zeta.log"]

    def test_select_all_toggles_and_skips_up_entry(self):
        picked = tui_m11.m11_select_all(self.entries, set())
        self.assertEqual(picked, set(self.rels))
        self.assertNotIn("", picked)
        # 모두 선택된 상태에서 한 번 더 누르면 전체 해제
        self.assertEqual(tui_m11.m11_select_all(self.entries, picked), set())
        # 일부만 선택돼 있으면 전체 선택으로 채운다
        partial = tui_m11.m11_select_all(self.entries, {"docs"})
        self.assertEqual(partial, set(self.rels))

    def test_invert_selection_skips_up_entry(self):
        picked = tui_m11.m11_invert_selection(self.entries, {"docs", "App.py"})
        self.assertEqual(picked, {"README.md", "readme.txt", "zeta.log"})
        self.assertNotIn("", picked)
        self.assertEqual(tui_m11.m11_invert_selection(self.entries, picked),
                         {"docs", "App.py"})


class M11SortReverseTest(unittest.TestCase):
    def test_toggle_reverse_and_indicator(self):
        self.assertTrue(tui_m11.m11_toggle_reverse(False))
        self.assertFalse(tui_m11.m11_toggle_reverse(True))
        self.assertEqual(tui_m11.m11_sort_indicator("name", False), "Name ↑")
        self.assertEqual(tui_m11.m11_sort_indicator("size", True), "Size ↓")
        self.assertEqual(tui_m11.m11_sort_indicator(None, False), "Name ↑")

    def test_listing_and_payload_honor_reverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            for name, size in (("a.txt", 3), ("b.txt", 1), ("c.txt", 2)):
                (root / name).write_bytes(b"x" * size)
            asc = tui_page.m11_listing("", root=str(root), sort="size")
            desc = tui_page.m11_listing("", root=str(root), sort="size", reverse=True)
            self.assertEqual([e["name"] for e in asc["entries"]], ["b.txt", "c.txt", "a.txt"])
            self.assertEqual([e["name"] for e in desc["entries"]], ["a.txt", "c.txt", "b.txt"])
            payload = tui_page.m11_payload({"reverse": ["1"], "sort": ["size"]}, root=str(root))
            self.assertTrue(payload["reverse"])
            self.assertEqual([e["name"] for e in payload["entries"]], ["a.txt", "c.txt", "b.txt"])


class M11RootsTest(unittest.TestCase):
    def test_windows_and_posix_root_lists_and_fallback(self):
        self.assertEqual(tui_page._m11_windows_roots(lambda p: p in ("C:\\", "D:\\")),
                         ["C:\\", "D:\\"])
        self.assertEqual(tui_page._m11_windows_roots(lambda p: False), [])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            posix = tui_page._m11_posix_roots(lambda p: p in ("/", str(root)), root)
            self.assertEqual(posix, ["/", str(root)])
            # 존재하는 루트가 하나도 없으면 저장소 루트로 폴백
            self.assertEqual(tui_page.m11_roots(str(root), isdir=lambda p: False),
                             [str(tui_page.m11_root(str(root)))])

    def test_root_labels_and_cycle(self):
        self.assertEqual(tui_page.m11_root_label("C:\\"), "C:")
        self.assertEqual(tui_page.m11_root_label("d:/"), "D:")
        self.assertEqual(tui_page.m11_root_label("/"), "/")
        self.assertEqual(tui_page.m11_root_label("/tmp/repo"), "repo")
        self.assertEqual(tui_m11.m11_cycle_root(["a", "b", "c"], "b", 1), (2, "c"))
        self.assertEqual(tui_m11.m11_cycle_root(["a", "b", "c"], "c", 1), (0, "a"))
        self.assertEqual(tui_m11.m11_cycle_root(["a", "b", "c"], "a", -1), (2, "c"))
        self.assertEqual(tui_m11.m11_cycle_root([], "a", 1), (0, "a"))

    def test_payload_accepts_only_listed_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root1 = Path(tmp) / "repo1"
            root2 = Path(tmp) / "repo2"
            for root in (root1, root2):
                root.mkdir()
                (root / "file.txt").write_text("hello", encoding="utf-8")
            with mock.patch.object(tui_page, "m11_roots", return_value=[str(root1), str(root2)]):
                data = tui_page.m11_payload({"root": [str(root2)]}, root=str(root1))
                self.assertEqual(data["root"], str(tui_page.m11_root(str(root2))))
                self.assertEqual(data["root_index"], 1)
                self.assertEqual(data["root_label"], "repo2")
                self.assertEqual(len(data["roots"]), 2)
                self.assertTrue(data["read_only"])
                with self.assertRaises(tui_page.M11PathError) as ctx:
                    tui_page.m11_payload({"root": [str(Path(tmp) / "elsewhere")]}, root=str(root1))
                self.assertEqual(ctx.exception.status, 403)


class M11PreviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs").mkdir(parents=True)
        self.text = self.root / "hello.txt"
        self.text.write_text("안녕하세요\nhello\nworld", encoding="utf-8")
        (self.root / "bad.txt").write_bytes(b"\xff\xfeok\nline")
        (self.root / "bin.dat").write_bytes(b"\x00\x01\x02\x03binary")
        (self.root / "many.txt").write_text("\n".join("line %d" % i for i in range(300)), encoding="utf-8")
        (self.root / "big.txt").write_text("a" * 500, encoding="utf-8")
        self.outside = self.base / "outside.txt"
        self.outside.write_text("secret", encoding="utf-8")
        self.link = self.root / "escape.txt"
        try:
            os.symlink(str(self.outside), str(self.link))
            self.has_symlink = True
        except (OSError, NotImplementedError):
            self.has_symlink = False

    def test_text_preview_is_bounded_and_read_only(self):
        data = tui_page.m11_preview("hello.txt", root=str(self.root))
        self.assertTrue(data["read_only"])
        self.assertFalse(data["binary"])
        self.assertEqual(data["lines"], ["안녕하세요", "hello", "world"])
        self.assertEqual(data["line_count"], 3)
        self.assertFalse(data["truncated"])
        self.assertEqual(data["path"], "hello.txt")
        self.assertEqual(data["name"], "hello.txt")
        self.assertEqual(data["size"], self.text.stat().st_size)

    def test_invalid_utf8_is_replaced_not_raised(self):
        data = tui_page.m11_preview("bad.txt", root=str(self.root))
        self.assertTrue(any("\ufffd" in line for line in data["lines"]))
        self.assertFalse(data["binary"])

    def test_binary_is_rejected(self):
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_preview("bin.dat", root=str(self.root))
        self.assertEqual(ctx.exception.status, 415)
        self.assertIn("binary", ctx.exception.message)

    def test_size_and_line_caps(self):
        capped = tui_page.m11_preview("big.txt", root=str(self.root), max_bytes=50)
        self.assertTrue(capped["truncated_bytes"])
        self.assertTrue(capped["truncated"])
        self.assertEqual(capped["line_count"], 1)
        self.assertEqual(len(capped["lines"][0]), 50)
        self.assertEqual(capped["size"], 500)
        lines_capped = tui_page.m11_preview("many.txt", root=str(self.root), max_lines=10)
        self.assertTrue(lines_capped["truncated_lines"])
        self.assertTrue(lines_capped["truncated"])
        self.assertEqual(lines_capped["line_count"], 10)
        self.assertEqual(lines_capped["lines"][0], "line 0")
        self.assertEqual(lines_capped["lines"][-1], "line 9")

    def test_preview_path_safety(self):
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_preview("../outside.txt", root=str(self.root))
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_preview(str(self.outside), root=str(self.root))
        self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_preview("missing.txt", root=str(self.root))
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_preview("docs", root=str(self.root))
        self.assertEqual(ctx.exception.status, 400)
        if self.has_symlink:
            with self.assertRaises(tui_page.M11PathError) as ctx:
                tui_page.m11_preview("escape.txt", root=str(self.root))
            self.assertEqual(ctx.exception.status, 403)

    def test_preview_payload_and_tui_frame(self):
        data = tui_page.m11_preview_payload({"path": ["hello.txt"]}, root=str(self.root))
        self.assertEqual(data["lines"][0], "안녕하세요")
        self.assertIn("roots", data)
        frame = tui.render_m11_frame(
            tui_page.m11_listing("", root=str(self.root)), width=90, height=18, color=False,
            preview=data, preview_offset=0)
        lines = frame.split("\n")
        self.assertEqual(len(lines), 18)
        for line in lines:
            self.assertLessEqual(tui._disp_width(line), 90)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("Preview: hello.txt", plain)
        self.assertIn("안녕하세요", plain)
        self.assertIn("닫기", plain)
        err = tui.render_m11_frame(
            tui_page.m11_listing("", root=str(self.root)), width=80, height=16, color=False,
            preview={"name": "bin.dat", "error": "binary file is not previewable", "lines": []})
        self.assertIn("binary file is not previewable", tui.ANSI_RE.sub("", err))


class M11PreviewApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        (self.root / "hello.txt").write_text("hello preview", encoding="utf-8")
        (self.root / "bin.dat").write_bytes(b"\x00\x01binary")
        self.config = self.base / "tray-config.json"
        _write_config(self.config)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), monitor_server.make_handler(
            str(self.config), TOKEN, str(self.base / "auth.json"), 0, repo_root=str(self.root)))
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        host, port = self.httpd.server_address[:2]
        self.api = "http://%s:%d" % (host, port)

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.api + path, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_preview_matches_list_auth_and_returns_bounded_text(self):
        # 로컬(127.0.0.1)은 /api/m11/list와 같은 read_allowed 규칙으로 허용된다
        status, local = self._get("/api/m11/preview?path=hello.txt")
        self.assertEqual(status, 200)
        status, data = self._get("/api/m11/preview?t=" + TOKEN + "&path=hello.txt")
        self.assertEqual(status, 200)
        self.assertEqual(data["lines"], ["hello preview"])
        self.assertTrue(data["read_only"])
        self.assertIn("roots", data)
        self.assertEqual(local["lines"], data["lines"])

    def test_preview_http_errors_for_binary_and_traversal(self):
        status, data = self._get("/api/m11/preview?t=" + TOKEN + "&path=bin.dat")
        self.assertEqual(status, 415)
        self.assertIn("binary", data["error"])
        status, data = self._get("/api/m11/preview?t=" + TOKEN + "&path=../outside.txt")
        self.assertEqual(status, 400)
        status, data = self._get("/api/m11/list?t=" + TOKEN)
        self.assertEqual(status, 200)
        for key in ("roots", "root_index", "root_label"):
            self.assertIn(key, data, key)


class M11Phase1WiringTest(unittest.TestCase):
    def test_tui_source_has_phase1_dispatch(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        for needle in ("m11_quick_jump", "m11_select_all", "m11_invert_selection",
                       "m11_toggle_reverse", "switch_m11_root", "open_m11_preview",
                       "m11_ext[\"preview\"]", "key in (\"[\", \"]\")",
                       'is_control_key(key, "search")', "key in (\"\\x0c\", \"ctrl+l\")"):
            self.assertIn(needle, src, needle)
        # 기존 내비게이션 키가 그대로 남아 있다
        for needle in ("kl == \"t\"", "kl == \"x\"", 'is_control_key(key, "refresh")', "kl == \"b\"",
                       "kl in (\"h\", \"backspace\")", 'is_control_key(key, "enter") or kl == "l"',
                       "key == \" \"", "is_back_or_quit(key)"):
            self.assertIn(needle, src, needle)

    def test_web_page_and_js_wire_phase1(self):
        page = tui_page.build_page_source()
        for needle in ("id=\"m11Preview\"", "id=\"m11Search\"", "id=\"m11RootPrev\"",
                       "id=\"m11RootNext\"", "id=\"m11PvBody\"", "id=\"m11Root\""):
            self.assertIn(needle, page, needle)
        js = (HERE / "web" / "page_m11.js").read_text(encoding="utf-8")
        for needle in ("function m11QuickJump", "function m11CycleRoot", "function m11OpenPreview",
                       "function m11ClosePreview", "function m11NextMatch",
                       "'/api/m11/preview?'", "m11.search", "m11.rootPath"):
            self.assertIn(needle, js, needle)
        self.assertIn("/api/m11/preview", page)
        css = (HERE / "web" / "page.css").read_text(encoding="utf-8")
        self.assertIn("#m11Preview", css)
        self.assertIn("#m11Search", css)
        server = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        block = server[server.index('parsed.path == "/api/m11/preview"'):]
        block = block[:500]
        self.assertIn("self.read_allowed(query)", block)
        self.assertIn("tui_page.m11_preview_payload(query, root=repo_root)", block)


if __name__ == "__main__":
    unittest.main()
