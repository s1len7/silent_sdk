"""TUI·Nexus·웹 Repo Size 공통화 회귀 테스트.

- tui.py: /repo·/disk·/디스크 슬래시 명령 → command "repo_size", repo_size_listing 단일 정본
- monitor-server.py: /api/repo-size (read_allowed 인증 + core_repo_size.py 단일 정본 스캔)
- web/tui_page.py: repo_size_payload가 tui.repo_size_listing을 재사용
- web/page.html: 독립 Storage 탭(data-view="storage", #storage)·/api/repo-size 연동
"""
import importlib.util
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402


def _tui_source(base):
    """tui.py 진입점과 화면 모듈(tui_*.py)의 소스를 합친다.

    화면 렌더링이 모듈로 나뉘어도 같은 회귀 검사를 유지하려고 계층 전체를 읽는다.
    """
    files = [base / "tui.py"] + sorted(base.glob("tui_*.py"))
    return "\n".join(path.read_text(encoding="utf-8") for path in files)

spec = importlib.util.spec_from_file_location(
    "monitor_server_repo_size", ROOT / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-repo-size-token"  # secret-ok


class NexusRepoCommandTest(unittest.TestCase):
    def test_slash_commands_return_repo_size_without_sending(self):
        for cmd in ("/storage", "/용량", "/repo", "/disk", "/디스크", "/REPO", "  /디스크 "):
            r = tui.nexus_handle_key("enter", cmd, False, True, 80, 24)
            self.assertEqual(r["command"], "repo_size", cmd)
            self.assertEqual(r["chat_input"], "", cmd)
            self.assertEqual(r["append"], [], cmd)
            self.assertNotIn("send", r, cmd)

    def test_chat_command_helper(self):
        for cmd in ("/storage", "/용량", "/repo", "/disk", "/디스크"):
            self.assertEqual(tui.nexus_chat_command(cmd), "repo_size", cmd)
        self.assertIsNone(tui.nexus_chat_command("/unknown"))
        self.assertIsNone(tui.nexus_chat_command("/repositories"))

    def test_normal_message_still_sends(self):
        r = tui.nexus_handle_key("enter", "repo size?", False, True, 80, 24)
        self.assertIsNone(r["command"])
        self.assertEqual(r["send"], "repo size?")

    def test_tui_run_loop_wires_repo_size_command(self):
        src = _tui_source(ROOT)
        self.assertIn('elif r["command"] == "repo_size":', src)
        # 슬래시 명령(/storage·/용량·/repo·/disk·/디스크)은 독립 Storage 탭으로 이동한다
        self.assertIn('apply_view("storage")', src)
        self.assertIn("storage_view = view_name == \"storage\"", src)
        self.assertIn("start_repo_scan()", src)
        # 렌더 프레임과 TUI 키 이동이 같은 목록 함수를 쓴다
        self.assertIn("repo_size_listing(", src)
        self.assertGreaterEqual(src.count("repo_size_listing("), 3)


class RepoSizeListingTest(unittest.TestCase):
    def setUp(self):
        self.tree = (
            1500,
            {
                ".git": (500, {"objects": (500, {})}),
                "tools": (600, {"silent-hub": (600, {"(files)": (600, {})})}),
                "docs": (300, {"(files)": (300, {})}),
                "(files)": (100, {}),
            },
        )

    def test_listing_matches_rendered_frame(self):
        display_total, cur_total, items, git_size = tui.repo_size_listing(
            self.tree, rel_parts=(), include_git=False, sort_by="size")
        self.assertEqual(display_total, 1000)
        self.assertEqual(cur_total, 1000)
        self.assertEqual(git_size, 500)
        self.assertEqual([it[0] for it in items], ["tools", "docs", "(files)"])
        self.assertTrue(items[0][2])
        self.assertFalse(items[2][2])  # (files)는 파일 묶음이라 폴더가 아니다
        frame = tui.render_repo_size_frame(
            self.tree, rel_parts=(), include_git=False, repo_name="demo",
            fmt_fn=lambda n: f"{n}B", width=80, height=20)
        self.assertIn("1000B", frame)
        self.assertIn("tools/", frame)
        self.assertIn(".git 500B 별도", frame)

    def test_include_git_and_name_sort(self):
        _, cur_total, items, _ = tui.repo_size_listing(
            self.tree, rel_parts=(), include_git=True, sort_by="name")
        self.assertEqual(cur_total, 1500)
        self.assertEqual([it[0] for it in items], ["(files)", ".git", "docs", "tools"])
        _, sub_total, sub_items, _ = tui.repo_size_listing(
            self.tree, rel_parts=("tools",), include_git=False, sort_by="size")
        self.assertEqual(sub_total, 600)
        self.assertEqual([it[0] for it in sub_items], ["silent-hub"])


class RepoSizeFixtureMixin:
    def _make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "docs").mkdir()
        (root / "docs" / "readme.txt").write_bytes(b"b" * 300)
        (root / "tools" / "silent-hub").mkdir(parents=True)
        (root / "tools" / "silent-hub" / "data.bin").write_bytes(b"c" * 600)
        (root / ".git" / "objects").mkdir(parents=True)
        (root / ".git" / "objects" / "obj").write_bytes(b"d" * 500)
        (root / "root.txt").write_bytes(b"a" * 100)
        return root


class RepoSizePayloadTest(RepoSizeFixtureMixin, unittest.TestCase):
    def _wait_payload(self, query, root):
        deadline = time.time() + 10
        while True:
            data = tui_page.repo_size_payload(query, root=str(root))
            if not data["scanning"]:
                return data
            if time.time() > deadline:
                self.fail("repo-size scan did not finish")
            time.sleep(0.05)

    def test_payload_uses_repo_size_scan_and_shared_listing(self):
        root = self._make_repo()
        data = self._wait_payload({}, root)
        self.assertEqual(data["rel"], "")
        self.assertEqual(data["total"], 1000)  # .git 별도
        self.assertEqual(data["git_size"], 500)
        self.assertEqual(data["git_pretty"], "500B")
        self.assertFalse(data["include_git"])
        self.assertEqual(data["sort_by"], "size")
        self.assertEqual([e["name"] for e in data["entries"]], ["tools", "docs", "(files)"])
        self.assertTrue(data["entries"][0]["dir"])
        self.assertFalse(data["entries"][2]["dir"])
        # 같은 스캔 트리로 TUI 프레임을 그려도 같은 값이 나온다 (단일 정본)
        mod = tui._load_repo_size_module()
        tree = mod.scan(str(root))
        _, cur_total, items, _ = tui.repo_size_listing(tree, (), False, "size")
        self.assertEqual(cur_total, data["total"])
        self.assertEqual([it[0] for it in items], [e["name"] for e in data["entries"]])

    def test_include_git_sort_name_and_rel(self):
        root = self._make_repo()
        self._wait_payload({}, root)
        with_git = tui_page.repo_size_payload({"git": ["1"]}, root=str(root))
        self.assertEqual(with_git["total"], 1500)
        self.assertTrue(with_git["include_git"])
        self.assertIn(".git", [e["name"] for e in with_git["entries"]])
        by_name = tui_page.repo_size_payload({"sort": ["name"]}, root=str(root))
        self.assertEqual(by_name["sort_by"], "name")
        self.assertEqual([e["name"] for e in by_name["entries"]], ["(files)", "docs", "tools"])
        sub = tui_page.repo_size_payload({"rel": ["tools"]}, root=str(root))
        self.assertEqual(sub["rel"], "tools")
        self.assertEqual(sub["total"], 600)
        self.assertEqual([e["name"] for e in sub["entries"]], ["silent-hub"])
        # 상위 경로 탈출 시도는 경로 구성 요소만 남기고 ..를 버린다
        esc = tui_page.repo_size_payload({"rel": ["../docs"]}, root=str(root))
        self.assertEqual(esc["rel"], "docs")


class RepoSizeApiTest(RepoSizeFixtureMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({"services": []}), encoding="utf-8")
        self.repo = self._make_repo()
        handler = monitor_server.make_handler(
            str(self.config), TOKEN, str(self.dir / "monitor-auth.json"), 0,
            repo_root=str(self.repo))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _wait(self, query=""):
        deadline = time.time() + 10
        while True:
            status, data = self._get("/api/repo-size" + query)
            if not data.get("scanning"):
                return status, data
            if time.time() > deadline:
                self.fail("repo-size scan did not finish")
            time.sleep(0.05)

    def test_api_returns_json_entries_from_single_source(self):
        status, data = self._wait()
        self.assertEqual(status, 200)
        for key in ("entries", "total", "rel", "include_git", "sort_by", "scanning"):
            self.assertIn(key, data)
        self.assertEqual(data["total"], 1000)
        self.assertEqual([e["name"] for e in data["entries"]], ["tools", "docs", "(files)"])
        self.assertTrue(data["entries"][0]["dir"])
        self.assertEqual(data["entries"][0]["size"], 600)

    def test_api_query_params_and_rescan(self):
        self._wait()
        _, with_git = self._get("/api/repo-size?git=1&sort=name")
        self.assertEqual(with_git["total"], 1500)
        self.assertEqual(with_git["sort_by"], "name")
        self.assertEqual([e["name"] for e in with_git["entries"]],
                         ["(files)", ".git", "docs", "tools"])
        _, sub = self._get("/api/repo-size?rel=tools")
        self.assertEqual(sub["rel"], "tools")
        self.assertEqual(sub["total"], 600)
        self.assertEqual([e["name"] for e in sub["entries"]], ["silent-hub"])
        status, rescan = self._get("/api/repo-size?rescan=1")
        self.assertEqual(status, 200)
        self._wait()
        self.assertFalse(self._get("/api/repo-size")[1]["scanning"])

    def test_endpoint_requires_read_allowed_and_reuses_tui_page(self):
        server = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        idx = server.index('parsed.path == "/api/repo-size"')
        block = server[idx:idx + 700]
        self.assertIn("self.read_allowed(query)", block)
        self.assertIn("tui_page.repo_size_payload(", block)
        self.assertIn("repo_root", block)
        # 스캔·목록 로직은 tui_page(→ core_repo_size.py·tui.py)에만 있고 서버가 다시 구현하지 않는다
        self.assertNotIn("core_repo_size.py", server)
        page_src = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("tui._load_repo_size_module()", page_src)
        self.assertIn("tui.repo_size_listing(", page_src)
        self.assertNotIn("def scan(", page_src)


class RepoSizePageHtmlTest(unittest.TestCase):
    def test_storage_is_independent_tab_with_repo_browser(self):
        page = tui_page.build_page_source()
        html = tui_page.page_html(8777)
        # 독립 Storage 탭: VIEW_ORDER의 storage가 탭 버튼·SS.views에 그대로 있다
        self.assertIn('<button data-view="storage">Storage</button>', html)
        self.assertNotIn('<button data-view="repo">', html)
        self.assertNotIn('<button data-view="main">', html)
        self.assertNotIn("<div id=\"main\">", html)
        self.assertIn('<div id="storage">', page)
        self.assertIn("refreshRepo", page)
        self.assertIn("renderRepo", page)
        self.assertIn("repoUp", page)
        self.assertIn("repoGit", page)
        self.assertIn("repoSort", page)
        self.assertIn("repoRescan", page)
        # 탭 URL 화이트리스트는 SS.views에서 파생하고, 옛 ?view=repo·repo_size는 Storage로 이어진다
        self.assertIn("SS.views.includes(_pv)", page)
        self.assertIn("const VIEW_ALIASES = SS.viewAliases", page)
        self.assertIn("const FRAME_VIEWS = SS.views.filter(", page)
        self.assertNotIn("['main', 'nexus', 'm11', 'settings']", page)
        self.assertIn("v !== 'storage'", page)
        self.assertNotIn("repoOpen", page)
        self.assertNotIn("toggleStorage", page)
        self.assertNotIn("storageSummary", page)
        self.assertNotIn('data-view="chat"', html)
        self.assertLess(html.index('data-view="services"'), html.index('data-view="storage"'))
        self.assertLess(html.index('data-view="storage"'), html.index('data-view="m11"'))
        # Nexus 슬래시 명령도 TUI와 같은 별칭을 받는다 → 독립 Storage 탭
        for cmd in ("'/storage'", "'/용량'", "'/repo'", "'/disk'", "'/디스크'"):
            self.assertIn(cmd, page)
        self.assertIn("setView('storage')", page)
        # TUI의 d 키와 같은 진입 단축키(서비스 화면 → Storage 탭)
        self.assertIn("view === 'services') setView('storage')", page)
        # 옛 Monitor URL(?view=main·monitor)은 Services로 이어지고 옛 Storage URL은 Storage로 이어진다
        self.assertIn("repo: 'storage'", page)
        self.assertIn("monitor: 'services'", page)


if __name__ == "__main__":
    unittest.main()
