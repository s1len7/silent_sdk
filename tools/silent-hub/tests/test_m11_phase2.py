"""M11 2단계(안전한 파일 쓰기) 테스트: 복사·이동/이름 변경·폴더 만들기·확인 후 삭제,
경계 검증('..' 400, 허용 루트 이탈 403, 심볼릭 링크 realpath 검사), 루트 보호,
웹 쓰기 API 인증 거부와 TUI/웹 배선."""
import importlib.util
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tui  # noqa: E402
import tui_m11  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_m11_phase2", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-m11-phase2-token"  # secret-ok


def _write_config(path):
    path.write_text(json.dumps({
        "appName": "silent-hub",
        "services": [],
        "tui": {"theme": "crt-green", "keybindings": {"prevView": "left", "nextView": "right"}},
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _status_of(fn):
    with unittest.TestCase().assertRaises(tui_page.M11PathError) as ctx:
        fn()
    return ctx.exception.status, ctx.exception.message


class _RootFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs" / "sub").mkdir(parents=True)
        (self.root / "hello.txt").write_text("hello", encoding="utf-8")
        (self.root / "other.txt").write_text("other", encoding="utf-8")
        (self.root / "docs" / "a.txt").write_text("aaa", encoding="utf-8")
        (self.root / "docs" / "sub" / "deep.txt").write_text("deep", encoding="utf-8")
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("secret", encoding="utf-8")
        self.has_symlink = True
        try:
            os.symlink(str(self.outside), str(self.root / "escape"))
            os.symlink(str(self.root / "hello.txt"), str(self.root / "link_in"))
        except (OSError, NotImplementedError):
            self.has_symlink = False


class M11WriteHelpersTest(unittest.TestCase):
    def test_op_targets_uses_selection_then_cursor(self):
        entries = [
            {"name": "..", "is_up": True, "is_dir": True, "rel": ""},
            {"name": "docs", "is_dir": True, "rel": "docs"},
            {"name": "a.txt", "is_dir": False, "rel": "a.txt"},
        ]
        self.assertEqual(tui_m11.m11_op_targets(entries, 2, set()), ["a.txt"])
        # 선택이 있으면 커서보다 선택이 우선이고, 현재 목록에 없는 낡은 선택은 버린다
        self.assertEqual(tui_m11.m11_op_targets(entries, 2, {"docs", "stale.txt"}), ["docs"])
        self.assertEqual(tui_m11.m11_op_targets(entries, 0, set()), [])
        self.assertEqual(tui_m11.m11_op_targets([], 0, {"docs"}), [])

    def test_dir_input_and_rename_target(self):
        self.assertEqual(tui_m11.m11_dir_input(""), "./")
        self.assertEqual(tui_m11.m11_dir_input("docs"), "docs/")
        self.assertEqual(tui_m11.m11_dir_input("docs\\sub"), "docs/sub/")
        self.assertEqual(tui_m11.m11_rename_target("a.txt", "b.txt"), "b.txt")
        self.assertEqual(tui_m11.m11_rename_target("docs/a.txt", " b.txt "), "docs/b.txt")
        for bad in ("", " ", ".", "..", "x/y", "x\\y", "D:escape.txt", "a\0b"):
            self.assertEqual(_status_of(lambda b=bad: tui_m11.m11_rename_target("a.txt", b))[0], 400, bad)

    def test_render_shows_prompt_notice_and_delete_menu(self):
        listing = {
            "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
            "counts": {"files": 1, "dirs": 0, "bytes_text": "5", "free_text": "1K"},
            "entries": [{"name": "a.txt", "ext": "TXT", "size_text": "5", "time": "27-01-01 00:00",
                         "is_dir": False, "is_up": False, "rel": "a.txt"}],
        }
        frame = tui.render_m11_frame(listing, width=120, height=16, color=False,
                                     prompt="삭제 확인: a.txt — y 확인 / 다른 키 취소",
                                     menu_items=tui_m11.M11_DELETE_MENU_ITEMS)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("M11 · WRITE", plain)
        self.assertIn("삭제 확인: a.txt", plain)
        self.assertIn("[y] 삭제 확인", plain)
        frame = tui.render_m11_frame(listing, width=120, height=16, color=False,
                                     notice="복사 1개 완료: b.txt")
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("복사 1개 완료: b.txt", plain)
        # 하단 F키 바: 원작 펑션키만 두고 자세한 단축키는 F1 도움말로 옮겼다
        self.assertIn("[F1] 도움말", plain)
        self.assertIn("[F10] MCD", plain)
        self.assertIn("[F11] QCD", plain)
        self.assertIn("[F12] 메뉴", plain)
        self.assertIn("[Alt+X] 나가기", plain)
        self.assertNotIn("Left", plain)
        self.assertNotIn("Right", plain)
        # 좁은 폭에서도 작업 오류 안내가 지표보다 먼저 보인다
        long_listing = dict(listing, counts={"files": 123, "dirs": 12,
                                             "bytes_text": "12.3M", "free_text": "1.2G"})
        err = tui.render_m11_frame(long_listing, width=78, height=16, color=False,
                                   root_label="silent_sdk",
                                   notice="오류: destination already exists: docs/a.txt")
        self.assertIn("오류: destination already exists", tui.ANSI_RE.sub("", err))


class M11CopyMoveTest(_RootFixture):
    def test_copy_file_and_directory(self):
        res = tui_m11.m11_copy("hello.txt", "hello_copy.txt", root=str(self.root))
        self.assertTrue(res["ok"])
        self.assertEqual(res["copied"], ["hello_copy.txt"])
        self.assertEqual((self.root / "hello_copy.txt").read_text(encoding="utf-8"), "hello")
        self.assertTrue((self.root / "hello.txt").exists())

        # 폴더를 다른 폴더 안으로 복사
        res = tui_m11.m11_copy("docs", "docs2", root=str(self.root))
        self.assertEqual(res["copied"], ["docs2"])
        self.assertEqual((self.root / "docs2" / "sub" / "deep.txt").read_text(encoding="utf-8"), "deep")

        # 여러 원본을 기존 폴더 안으로 복사
        res = tui_m11.m11_copy(["hello.txt", "other.txt"], "docs/", root=str(self.root))
        self.assertEqual(sorted(res["copied"]), ["docs/hello.txt", "docs/other.txt"])
        self.assertTrue((self.root / "docs" / "other.txt").exists())

    def test_copy_to_absolute_path_inside_root(self):
        target = str(self.root / "abs_copy.txt")
        res = tui_m11.m11_copy("hello.txt", target, root=str(self.root))
        self.assertTrue(Path(target).exists())
        self.assertEqual(res["copied"], ["abs_copy.txt"])

    def test_copy_does_not_overwrite(self):
        status, message = _status_of(lambda: tui_m11.m11_copy("hello.txt", "other.txt", root=str(self.root)))
        self.assertEqual(status, 409)
        self.assertIn("already exists", message)
        self.assertEqual((self.root / "other.txt").read_text(encoding="utf-8"), "other")

        # 다중 복사에서 하나라도 대상이 있으면 아무것도 복사하지 않는다
        status, _ = _status_of(lambda: tui_m11.m11_copy(
            ["hello.txt", "docs/a.txt"], "docs/", root=str(self.root)))
        self.assertEqual(status, 409)
        self.assertFalse((self.root / "docs" / "hello.txt").exists())

    def test_duplicate_destinations_are_rejected(self):
        (self.root / "d1").mkdir()
        (self.root / "d2").mkdir()
        (self.root / "out").mkdir()
        (self.root / "d1" / "same.txt").write_text("one", encoding="utf-8")
        (self.root / "d2" / "same.txt").write_text("two", encoding="utf-8")
        for op in (tui_m11.m11_copy, tui_m11.m11_move):
            status, message = _status_of(lambda o=op: o(
                ["d1/same.txt", "d2/same.txt"], "out/", root=str(self.root)))
            self.assertEqual(status, 409)
            self.assertIn("duplicate destination", message)
            self.assertFalse((self.root / "out" / "same.txt").exists())
        self.assertTrue((self.root / "d1" / "same.txt").exists())
        self.assertTrue((self.root / "d2" / "same.txt").exists())

    def test_copy_boundary_and_errors(self):
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("../x", "y.txt", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("hello.txt", "../x.txt", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("missing.txt", "y.txt", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("hello.txt", "nodir/y.txt", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("hello.txt", "nodir/", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("hello.txt", "", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy("", "y.txt", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy([], "docs", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy(
            ["hello.txt", "other.txt"], "new.txt", root=str(self.root)))[0], 400)
        # 허용 루트 밖 절대 경로
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy(
            str(self.outside / "secret.txt"), "y.txt", root=str(self.root)))[0], 403)
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy(
            "hello.txt", str(self.outside / "x.txt"), root=str(self.root)))[0], 403)
        # 디렉터리를 자기 자신 안으로 복사
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy(
            "docs", "docs/sub/copy", root=str(self.root)))[0], 400)
        # 루트 자체는 복사 원본이 될 수 없다
        self.assertEqual(_status_of(lambda: tui_m11.m11_copy(".", "x.txt", root=str(self.root)))[0], 400)

    def test_copy_symlink_escape_is_blocked(self):
        if not self.has_symlink:
            self.skipTest("symlinks unavailable")
        status, _ = _status_of(lambda: tui_m11.m11_copy("escape", "copied_escape", root=str(self.root)))
        self.assertEqual(status, 403)
        status, _ = _status_of(lambda: tui_m11.m11_copy(
            "hello.txt", "escape/out.txt", root=str(self.root)))
        self.assertEqual(status, 403)
        # 루트 안을 가리키는 심볼릭 링크는 복사 가능
        res = tui_m11.m11_copy("link_in", "link_copy", root=str(self.root))
        self.assertEqual(res["copied"], ["link_copy"])

    def test_move_rename_and_directory_move(self):
        res = tui_m11.m11_move("hello.txt", "renamed.txt", root=str(self.root))
        self.assertEqual(res["moved"], ["renamed.txt"])
        self.assertFalse((self.root / "hello.txt").exists())
        self.assertTrue((self.root / "renamed.txt").exists())

        res = tui_m11.m11_move("other.txt", "docs/", root=str(self.root))
        self.assertEqual(res["moved"], ["docs/other.txt"])
        self.assertTrue((self.root / "docs" / "other.txt").exists())

        res = tui_m11.m11_move("docs/sub", "sub_moved", root=str(self.root))
        self.assertEqual(res["moved"], ["sub_moved"])
        self.assertTrue((self.root / "sub_moved" / "deep.txt").exists())
        self.assertFalse((self.root / "docs" / "sub").exists())

    def test_rename_is_exact_target(self):
        res = tui_m11.m11_rename("hello.txt", "renamed.txt", root=str(self.root))
        self.assertEqual(res["moved"], ["renamed.txt"])
        self.assertEqual(res["from"], "hello.txt")
        self.assertTrue((self.root / "renamed.txt").exists())
        self.assertFalse((self.root / "hello.txt").exists())
        # 기존 폴더 이름으로 이름 변경하면 컨테이너로 해석하지 않고 409
        (self.root / "taken").mkdir()
        status, message = _status_of(lambda: tui_m11.m11_rename(
            "renamed.txt", "taken", root=str(self.root)))
        self.assertEqual(status, 409)
        self.assertIn("already exists", message)
        self.assertFalse((self.root / "taken" / "renamed.txt").exists())
        self.assertTrue((self.root / "renamed.txt").exists())
        self.assertEqual(_status_of(lambda: tui_m11.m11_rename(
            "renamed.txt", "bad/name", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_rename(
            ".", "x", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_rename(
            "missing.txt", "x", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_rename(
            ["renamed.txt"], "x", root=str(self.root)))[0], 400)

    def test_move_guards(self):
        # 루트 이동 금지
        for raw in ("", ".", "./"):
            self.assertEqual(_status_of(lambda r=raw: tui_m11.m11_move(r, "x", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_move("docs", "docs/sub/inner", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_move("hello.txt", "other.txt", root=str(self.root)))[0], 409)
        self.assertEqual(_status_of(lambda: tui_m11.m11_move("missing.txt", "x.txt", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_move("../x", "y.txt", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_move(
            "hello.txt", str(self.outside / "x.txt"), root=str(self.root)))[0], 403)
        if self.has_symlink:
            self.assertEqual(_status_of(lambda: tui_m11.m11_move(
                "escape", "moved_escape", root=str(self.root)))[0], 403)
        self.assertTrue((self.root / "hello.txt").exists())


class M11MkdirTest(_RootFixture):
    def test_mkdir_and_conflicts(self):
        res = tui_m11.m11_mkdir("docs/newdir", root=str(self.root))
        self.assertEqual(res["path"], "docs/newdir")
        self.assertTrue((self.root / "docs" / "newdir").is_dir())
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir("docs/newdir", root=str(self.root)))[0], 409)
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir("hello.txt", root=str(self.root)))[0], 409)
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir("", root=str(self.root)))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir(".", root=str(self.root)))[0], 409)
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir("../evil", root=str(self.root)))[0], 400)
        # 부모 폴더가 없으면 만들지 않는다
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir("nodir/child", root=str(self.root)))[0], 404)
        self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir(
            str(self.outside / "evil"), root=str(self.root)))[0], 403)
        if self.has_symlink:
            self.assertEqual(_status_of(lambda: tui_m11.m11_mkdir(
                "escape/evil", root=str(self.root)))[0], 403)


class M11DeleteTest(_RootFixture):
    def test_delete_requires_confirmation(self):
        status, message = _status_of(lambda: tui_m11.m11_delete("hello.txt", root=str(self.root)))
        self.assertEqual(status, 400)
        self.assertIn("confirmation", message)
        for fake in ("true", 1, None):
            with self.assertRaises(tui_page.M11PathError) as ctx:
                tui_m11.m11_delete("hello.txt", root=str(self.root), confirm=fake)
            self.assertEqual(ctx.exception.status, 400)
        self.assertTrue((self.root / "hello.txt").exists())

    def test_delete_file_and_directories(self):
        res = tui_m11.m11_delete("hello.txt", root=str(self.root), confirm=True)
        self.assertEqual(res["deleted"], ["hello.txt"])
        self.assertFalse((self.root / "hello.txt").exists())

        # 빈 폴더는 recursive 없이 삭제
        (self.root / "empty").mkdir()
        res = tui_m11.m11_delete("empty", root=str(self.root), confirm=True)
        self.assertEqual(res["deleted"], ["empty"])
        self.assertFalse((self.root / "empty").exists())

        # 비어 있지 않은 폴더는 recursive=True가 필요
        status, message = _status_of(lambda: tui_m11.m11_delete("docs", root=str(self.root), confirm=True))
        self.assertEqual(status, 409)
        self.assertIn("not empty", message)
        self.assertTrue((self.root / "docs" / "a.txt").exists())
        res = tui_m11.m11_delete("docs", root=str(self.root), confirm=True, recursive=True)
        self.assertEqual(res["deleted"], ["docs"])
        self.assertFalse((self.root / "docs").exists())

    def test_delete_root_guard(self):
        for raw in ("", ".", "./"):
            self.assertEqual(_status_of(lambda r=raw: tui_m11.m11_delete(
                r, root=str(self.root), confirm=True))[0], 400)
            self.assertEqual(_status_of(lambda r=raw: tui_m11.m11_delete(
                r, root=str(self.root), confirm=True, recursive=True))[0], 400)
        self.assertTrue(self.root.is_dir())

    def test_delete_boundary_and_partial_safety(self):
        self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
            "../outside/secret.txt", root=str(self.root), confirm=True))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
            str(self.outside / "secret.txt"), root=str(self.root), confirm=True))[0], 403)
        self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
            "missing.txt", root=str(self.root), confirm=True))[0], 404)
        # 한 항목이 잘못되면 먼저 검증 단계에서 막혀 아무것도 지워지지 않는다
        self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
            ["hello.txt", "missing.txt"], root=str(self.root), confirm=True))[0], 404)
        self.assertTrue((self.root / "hello.txt").exists())
        # 부모와 자식을 함께 지우는 중복 대상은 400
        self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
            ["docs", "docs/a.txt"], root=str(self.root), confirm=True, recursive=True))[0], 400)
        self.assertTrue((self.root / "docs" / "a.txt").exists())
        if self.has_symlink:
            # 루트 밖을 가리키는 심볼릭 링크는 403
            self.assertEqual(_status_of(lambda: tui_m11.m11_delete(
                "escape", root=str(self.root), confirm=True))[0], 403)
            self.assertTrue((self.outside / "secret.txt").exists())
            # 링크와 그 링크 대상 파일을 함께 선택해도 서로 다른 항목이라 삭제된다
            res = tui_m11.m11_delete(["link_in", "hello.txt"], root=str(self.root), confirm=True)
            self.assertEqual(sorted(res["deleted"]), ["hello.txt", "link_in"])
            self.assertFalse((self.root / "link_in").is_symlink())
            self.assertFalse((self.root / "hello.txt").exists())
            # 끊어진 심볼릭 링크도 루트 안이면 링크 자체를 지울 수 있다
            dangling = self.root / "dangling"
            os.symlink(str(self.root / "missing-target.txt"), str(dangling))
            res = tui_m11.m11_delete("dangling", root=str(self.root), confirm=True)
            self.assertEqual(res["deleted"], ["dangling"])
            self.assertFalse(dangling.is_symlink())

    def test_copy_special_file_is_rejected(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        fifo = self.root / "pipe.fifo"
        os.mkfifo(str(fifo))
        status, message = _status_of(lambda: tui_m11.m11_copy(
            "pipe.fifo", "pipe_copy", root=str(self.root)))
        self.assertEqual(status, 400)
        self.assertIn("not a regular file", message)
        self.assertFalse((self.root / "pipe_copy").exists())

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "POSIX non-root permission test")
    def test_permission_denied_is_reported_cleanly(self):
        locked = self.root / "locked"
        locked.mkdir()
        (locked / "inside.txt").write_text("keep", encoding="utf-8")
        os.chmod(locked, stat.S_IRUSR | stat.S_IXUSR)
        self.addCleanup(lambda: os.chmod(locked, stat.S_IRWXU))
        status, message = _status_of(lambda: tui_m11.m11_copy(
            "hello.txt", "locked/new.txt", root=str(self.root)))
        self.assertEqual(status, 403)
        self.assertIn("permission denied", message)
        status, _ = _status_of(lambda: tui_m11.m11_mkdir("locked/newdir", root=str(self.root)))
        self.assertEqual(status, 403)
        status, _ = _status_of(lambda: tui_m11.m11_delete(
            "locked/inside.txt", root=str(self.root), confirm=True))
        self.assertEqual(status, 403)
        self.assertTrue((locked / "inside.txt").exists())


class M11WritePayloadTest(_RootFixture):
    def test_payload_dispatches_and_uses_allowed_roots(self):
        data = tui_page.m11_write_payload(
            "mkdir", {"dest": "made"}, root=str(self.root))
        self.assertTrue(data["ok"])
        self.assertEqual(data["path"], "made")
        self.assertEqual(data["root_label"], "repo")
        self.assertIn("roots", data)

        data = tui_page.m11_write_payload(
            "copy", {"src": "hello.txt", "dest": "made/copy.txt"}, root=str(self.root))
        self.assertEqual(data["copied"], ["made/copy.txt"])

        data = tui_page.m11_write_payload(
            "move", {"src": "made/copy.txt", "dest": "made/moved.txt"}, root=str(self.root))
        self.assertEqual(data["moved"], ["made/moved.txt"])

        data = tui_page.m11_write_payload(
            "rename", {"src": "made/moved.txt", "name": "final.txt"}, root=str(self.root))
        self.assertEqual(data["moved"], ["made/final.txt"])

        status, _ = _status_of(lambda: tui_page.m11_write_payload(
            "delete", {"src": "made/final.txt", "confirm": False}, root=str(self.root)))
        self.assertEqual(status, 400)
        data = tui_page.m11_write_payload(
            "delete", {"src": "made/final.txt", "confirm": True}, root=str(self.root))
        self.assertEqual(data["deleted"], ["made/final.txt"])

    def test_payload_rejects_bad_root_and_op(self):
        status, _ = _status_of(lambda: tui_page.m11_write_payload(
            "mkdir", {"root": str(self.outside), "dest": "x"}, root=str(self.root)))
        self.assertEqual(status, 403)
        status, _ = _status_of(lambda: tui_page.m11_write_payload(
            "chmod", {"dest": "x"}, root=str(self.root)))
        self.assertEqual(status, 404)
        status, _ = _status_of(lambda: tui_page.m11_write_payload(
            "copy", {"dest": "x"}, root=str(self.root)))
        self.assertEqual(status, 400)
        # 쓰기 불가능한 타입의 확인값은 삭제로 인정하지 않는다
        status, _ = _status_of(lambda: tui_page.m11_write_payload(
            "delete", {"src": "hello.txt", "confirm": "yes"}, root=str(self.root)))
        self.assertEqual(status, 400)
        self.assertTrue((self.root / "hello.txt").exists())
        # 불리언·목록 같은 비문자열 경로값과 잘못된 root는 400
        for op, payload in (
            ("mkdir", {"dest": True}),
            ("mkdir", {"dest": ["x"]}),
            ("copy", {"src": "hello.txt", "dest": 7}),
            ("rename", {"src": "hello.txt", "name": False}),
            ("copy", {"src": ["hello.txt", 5], "dest": "x"}),
            ("mkdir", {"root": False, "dest": "x"}),
            ("mkdir", {"root": "bad\0root", "dest": "x"}),
        ):
            status, _ = _status_of(lambda o=op, p=payload: tui_page.m11_write_payload(
                o, p, root=str(self.root)))
            self.assertEqual(status, 400, (op, payload))


class M11WriteApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "hello.txt").write_text("hello api", encoding="utf-8")
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("secret", encoding="utf-8")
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

    def _post(self, path, payload, headers=None):
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.api + path, data=data, method="POST",
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.api + path, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_unauthenticated_writes_are_rejected(self):
        for path, payload in (
            ("/api/m11/mkdir", {"dest": "x"}),
            ("/api/m11/copy", {"src": "hello.txt", "dest": "copy.txt"}),
            ("/api/m11/move", {"src": "hello.txt", "dest": "moved.txt"}),
            ("/api/m11/rename", {"src": "hello.txt", "name": "renamed.txt"}),
            ("/api/m11/delete", {"src": "hello.txt", "confirm": True}),
        ):
            status, data = self._post(path, payload)
            self.assertEqual(status, 401, path)
            self.assertIn("unauthorized", data.get("error", ""))
        # 로컬(127.0.0.1)이어도 read_allowed가 아니라 authenticated를 요구하므로 아무것도 바뀌지 않는다
        self.assertFalse((self.root / "x").exists())
        self.assertFalse((self.root / "copy.txt").exists())
        self.assertFalse((self.root / "moved.txt").exists())
        self.assertTrue((self.root / "hello.txt").exists())

    def test_bad_origin_is_rejected(self):
        status, data = self._post("/api/m11/mkdir", {"dest": "x"},
                                  headers={"Origin": "http://evil.example",
                                           "Host": "127.0.0.1"})
        self.assertEqual(status, 403)
        self.assertIn("origin", data.get("error", ""))
        self.assertFalse((self.root / "x").exists())

    def test_authenticated_copy_move_mkdir_delete_flow(self):
        q = "?t=" + TOKEN
        status, data = self._post("/api/m11/mkdir" + q, {"dest": "docs/newdir"})
        self.assertEqual(status, 200, data)
        self.assertTrue((self.root / "docs" / "newdir").is_dir())

        status, data = self._post("/api/m11/copy" + q,
                                  {"src": ["hello.txt"], "dest": "docs/newdir/copy.txt"})
        self.assertEqual(status, 200, data)
        self.assertEqual((self.root / "docs" / "newdir" / "copy.txt").read_text(encoding="utf-8"),
                         "hello api")

        status, data = self._post("/api/m11/move" + q,
                                  {"src": "docs/newdir/copy.txt", "dest": "docs/newdir/renamed.txt"})
        self.assertEqual(status, 200, data)
        self.assertFalse((self.root / "docs" / "newdir" / "copy.txt").exists())
        self.assertTrue((self.root / "docs" / "newdir" / "renamed.txt").exists())

        # 이름 변경은 정확한 대상 경로라 같은 폴더에 이미 있는 이름·폴더면 409
        status, data = self._post("/api/m11/mkdir" + q, {"dest": "docs/newdir/taken"})
        self.assertEqual(status, 200, data)
        status, data = self._post("/api/m11/rename" + q,
                                  {"src": "docs/newdir/renamed.txt", "name": "taken"})
        self.assertEqual(status, 409, data)
        self.assertFalse((self.root / "docs" / "newdir" / "taken" / "renamed.txt").exists())
        status, data = self._post("/api/m11/rename" + q,
                                  {"src": "docs/newdir/renamed.txt", "name": "final.txt"})
        self.assertEqual(status, 200, data)
        self.assertTrue((self.root / "docs" / "newdir" / "final.txt").exists())

        # 확인 없는 삭제는 400이고 파일은 남는다
        status, data = self._post("/api/m11/delete" + q, {"src": "docs/newdir/final.txt"})
        self.assertEqual(status, 400, data)
        self.assertTrue((self.root / "docs" / "newdir" / "final.txt").exists())
        status, data = self._post("/api/m11/delete" + q,
                                  {"src": "docs/newdir/final.txt", "confirm": True})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["deleted"], ["docs/newdir/final.txt"])
        self.assertFalse((self.root / "docs" / "newdir" / "final.txt").exists())

        # 읽기 API는 그대로 동작한다
        status, listed = self._get("/api/m11/list" + q)
        self.assertEqual(status, 200)
        self.assertIn("hello.txt", [e["name"] for e in listed["entries"]])

    def test_authenticated_write_boundary_errors(self):
        q = "?t=" + TOKEN
        status, data = self._post("/api/m11/copy" + q,
                                  {"src": "../outside/secret.txt", "dest": "x.txt"})
        self.assertEqual(status, 400, data)
        status, data = self._post("/api/m11/copy" + q,
                                  {"src": str(self.outside / "secret.txt"), "dest": "x.txt"})
        self.assertEqual(status, 403, data)
        status, data = self._post("/api/m11/delete" + q, {"src": "", "confirm": True})
        self.assertEqual(status, 400, data)
        status, data = self._post("/api/m11/mkdir" + q,
                                  {"root": str(self.outside), "dest": "x"})
        self.assertEqual(status, 403, data)
        self.assertFalse((self.outside / "x").exists())


class M11Phase2WiringTest(unittest.TestCase):
    def test_tui_dispatch_wiring(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        for needle in (
            "m11_copy", "m11_move", "m11_mkdir", "m11_delete", "m11_rename", "m11_op_targets",
            "m11_dir_input", "m11_apply_op", "m11_apply_delete",
            "m11_op_prompt", 'm11_ext["op"]', "m11_ext[\"notice\"]",
            "key == \"f5\" or kl == \"c\"", "key == \"f6\" or kl == \"m\"",
            "key == \"f7\" or key == \"K\"", "key == \"f2\" or key == \"R\"",
            "key == \"f8\" or kl == \"d\"", 'if key in ("y", "Y"):',
        ):
            self.assertIn(needle, src, needle)
        # Windows·POSIX 입력 디코더가 F2·F5~F8을 실제 키 이름으로 돌려준다
        self.assertEqual(tui.WIN_VK_TO_KEY[0x71], "f2")
        for code, name in ((0x74, "f5"), (0x75, "f6"), (0x76, "f7"), (0x77, "f8")):
            self.assertEqual(tui.WIN_VK_TO_KEY[code], name)
        for seq, name in (("[12~", "f2"), ("[15~", "f5"), ("[17~", "f6"),
                          ("[18~", "f7"), ("[19~", "f8")):
            self.assertEqual(tui.POSIX_ESC_KEYS[seq], name)

    def test_web_page_js_css_and_server_wiring(self):
        page = tui_page.build_page_source()
        for needle in ('id="m11Op"', 'id="m11OpInput"', 'id="m11OpOk"', 'id="m11OpCancel"',
                       'id="m11OpTitle"', "SAFE WRITE", "m11Note"):
            self.assertIn(needle, page, needle)
        js = (HERE / "web" / "page_m11.js").read_text(encoding="utf-8")
        for needle in ("function m11OpTargets", "function m11DirInput", "function m11OpenOp",
                       "function m11CloseOp", "function m11OpStart", "function m11SubmitOp",
                       "'/api/m11/'", "m11.op", "payload.confirm = true", "; path += 'rename'"):
            self.assertIn(needle, js, needle)
        # 대화상자에 열었던 루트를 고정해 제출하고, 루트를 바꾸면 대화상자를 닫는다
        self.assertIn("root: m11.rootPath || ''", js)
        self.assertIn("const payload = { root: op.root || '' };", js)
        self.assertIn("if (m11.op) m11CloseOp();", js)
        # 늦게 온 목록 응답은 버리고, 첫 두 패널 응답은 루트 세대(rootGen)가 그대로라 둘 다 반영된다
        self.assertIn("seq !== p.seq || gen !== m11.rootGen", js)
        self.assertIn("m11.rootGen = (m11.rootGen || 0) + 1;", js)
        self.assertIn("if (!e.ctrlKey && !e.metaKey && !e.altKey) {", js)
        css = (HERE / "web" / "page.css").read_text(encoding="utf-8")
        self.assertIn("#m11Op {", css)
        server = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        for needle in ("M11_WRITE_ROUTES", '"/api/m11/copy"', '"/api/m11/move"',
                       '"/api/m11/rename"', '"/api/m11/mkdir"', '"/api/m11/delete"'):
            self.assertIn(needle, server, needle)
        block = server[server.index("if parsed.path in M11_WRITE_ROUTES:"):]
        block = block[:800]
        self.assertIn("self._origin_ok()", block)
        self.assertIn("self.authenticated(query)", block)
        self.assertIn("with m11_write_lock:", block)
        self.assertIn("tui_page.m11_write_payload(op, body, root=repo_root)", block)
        self.assertNotIn("self.read_allowed(query)", block)


if __name__ == "__main__":
    unittest.main()
