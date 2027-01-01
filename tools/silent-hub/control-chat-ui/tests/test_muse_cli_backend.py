"""Regression tests for the headless muse-cli backend and server integration.

The real muse-cli binary and its cookie login are not available in CI, so all
subprocess calls are mocked. The tests cover binary discovery, missing install
and expired-login errors, status/list_rooms/select_room/read_history/send,
timeout and bad-JSON handling, the availability cache, and the default-ui
unchanged plus auto-fallback contracts.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
SERVER_PATH = HERE / "server.py"
SPEC = importlib.util.spec_from_file_location("control_chat_ui_server_muse", SERVER_PATH)
SERVER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(SERVER)

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import backends.muse_cli as MUSE  # noqa: E402


def _proc(stdout="", stderr="", returncode=0, args=None):
    return subprocess.CompletedProcess(args or ["muse-cli"], returncode, stdout=stdout, stderr=stderr)


class MuseCliAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.orig_state_dir = MUSE.STATE_DIR
        MUSE.STATE_DIR = Path(self.tmp.name)
        self.addCleanup(setattr, MUSE, "STATE_DIR", self.orig_state_dir)

    def test_find_binary_prefers_path(self) -> None:
        with mock.patch.object(MUSE.shutil, "which", return_value="/usr/local/bin/muse-cli") as which:
            self.assertEqual(MUSE.find_binary(env={}), "/usr/local/bin/muse-cli")
        self.assertTrue(which.called)

    def test_candidate_paths_cover_userprofile_and_home(self) -> None:
        env = {"USERPROFILE": r"C:\Users\me", "HOME": "/home/me"}
        candidates = MUSE.candidate_paths(env)
        self.assertIn(os.path.join(r"C:\Users\me", ".local", "bin", "muse-cli.exe"), candidates)
        self.assertIn(os.path.join("/home/me", ".local", "bin", "muse-cli"), candidates)

    def test_find_binary_falls_back_to_home_local_bin(self) -> None:
        home = Path(self.tmp.name) / "home"
        candidate = home / ".local" / "bin" / "muse-cli"
        candidate.parent.mkdir(parents=True)
        candidate.write_text("#!/bin/sh\n", encoding="utf-8")
        with mock.patch.object(MUSE.shutil, "which", return_value=None):
            found = MUSE.find_binary(env={"HOME": str(home), "USERPROFILE": ""})
        self.assertEqual(found, str(candidate))

    def test_find_binary_falls_back_to_userprofile_exe(self) -> None:
        profile = Path(self.tmp.name) / "profile"
        candidate = profile / ".local" / "bin" / "muse-cli.exe"
        candidate.parent.mkdir(parents=True)
        candidate.write_text("", encoding="utf-8")
        with mock.patch.object(MUSE.shutil, "which", return_value=None):
            found = MUSE.find_binary(env={"HOME": str(Path(self.tmp.name) / "other"), "USERPROFILE": str(profile)})
        self.assertEqual(found, str(candidate))

    def test_is_available_is_fast_and_safe(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value=None):
            self.assertFalse(MUSE.is_available())
        with mock.patch.object(MUSE, "find_binary", side_effect=OSError("boom")):
            self.assertFalse(MUSE.is_available())

    def test_not_installed_errors_name_auth_export(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value=None):
            results = [
                MUSE.status(),
                MUSE.list_rooms(),
                MUSE.select_room("room"),
                MUSE.read_history(5),
                MUSE.send("hi"),
            ]
        for res in results:
            self.assertFalse(res["ok"], res)
            self.assertEqual(res["error_code"], "muse_cli_not_installed")
            self.assertIn("muse-cli auth export", res["error"])
            self.assertEqual(res["backend"], "muse-cli")
        self.assertFalse(results[0]["installed"])
        self.assertFalse(results[0]["authenticated"])

    def test_status_auth_error_is_reported_and_flags_are_normalized(self) -> None:
        proc = _proc(returncode=2, stderr="auth error: cookies expired; run `muse-cli auth export`")
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=proc) as run:
            res = MUSE.status()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "muse_cli_not_authenticated")
        self.assertTrue(res["installed"])
        self.assertFalse(res["authenticated"])
        self.assertFalse(res["connected"])
        self.assertFalse(res["can_send"])
        self.assertIn("muse-cli auth export", res["error"])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd, ["/usr/bin/muse-cli", "status"])
        kwargs = run.call_args.kwargs
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["timeout"], MUSE.AGENT_TIMEOUT_S)
        self.assertEqual(kwargs["env"]["MUSE_NO_UPDATE_CHECK"], "1")
        self.assertEqual(kwargs["encoding"], "utf-8")

    def test_status_success_normalizes_payload(self) -> None:
        payload = {
            "vm_id": "vm-1",
            "sessions": 4,
            "unread": {"count": 2},
            "identity": {"name": "muse"},
        }
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(payload))):
            res = MUSE.status()
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "status")
        self.assertEqual(res["backend"], "muse-cli")
        self.assertTrue(res["installed"])
        self.assertTrue(res["authenticated"])
        self.assertTrue(res["connected"])
        self.assertTrue(res["can_send"])
        self.assertEqual(res["vm_id"], "vm-1")
        self.assertEqual(res["sessions"], 4)
        self.assertEqual(res["unread"], {"count": 2})
        self.assertEqual(res["identity"], {"name": "muse"})
        self.assertFalse(res["focus_stolen"])

    def test_list_rooms_uses_threads_and_room_schema(self) -> None:
        rows = [
            {"session_id": "main-1", "title": "메인", "thread": False, "pinned": True,
             "archived": False, "updated": "2027-01-01 10:00"},
            {"session_id": "side-2", "title": "silent-sdk", "thread": True, "pinned": False,
             "archived": False, "updated": "2027-01-01 11:00"},
        ]
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(rows))) as run:
            res = MUSE.list_rooms()
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "list_rooms")
        self.assertEqual(run.call_args.args[0], ["/usr/bin/muse-cli", "threads"])
        rooms = res["rooms"]
        self.assertEqual(len(rooms), 2)
        self.assertEqual(rooms[0]["title"], "메인")
        self.assertIs(rooms[0]["unread"], False)
        self.assertEqual(rooms[0]["session_id"], "main-1")
        self.assertIs(rooms[0]["thread"], False)
        self.assertEqual(rooms[1]["title"], "silent-sdk")
        self.assertIs(rooms[1]["thread"], True)
        self.assertEqual(res["room_state"], "main")

    def test_select_room_persists_active_thread_and_read_history_uses_it(self) -> None:
        rows = [
            {"session_id": "main-1", "title": "메인", "thread": False},
            {"session_id": "side-2", "title": "silent-sdk", "thread": True},
        ]
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(rows))):
            selected = MUSE.select_room("silent-sdk")
        self.assertTrue(selected["ok"])
        self.assertEqual(selected["selected"], "silent-sdk")
        self.assertEqual(selected["thread"], "side-2")
        self.assertEqual(selected["room_state"], "side")
        state = json.loads((Path(self.tmp.name) / MUSE.ACTIVE_THREAD_FILE).read_text(encoding="utf-8"))
        self.assertEqual(state["session_id"], "side-2")

        events = [
            {"seq": 1, "role": "user", "text": "안녕"},
            {"seq": 2, "role": "assistant", "text": "네"},
        ]
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(events))) as run:
            read = MUSE.read_history(limit=5)
        self.assertTrue(read["ok"])
        self.assertEqual(read["messages"], ["안녕", "네"])
        self.assertEqual(read["thread"], "side-2")
        self.assertEqual(read["room_state"], "side")
        self.assertEqual(run.call_args.args[0], ["/usr/bin/muse-cli", "history", "--limit", "5", "--thread", "side-2"])

        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(rows))):
            back = MUSE.select_room("__main__")
        self.assertTrue(back["ok"])
        self.assertEqual(back["thread"], "")
        self.assertEqual(back["room_state"], "main")
        state = json.loads((Path(self.tmp.name) / MUSE.ACTIVE_THREAD_FILE).read_text(encoding="utf-8"))
        self.assertEqual(state["session_id"], "")

    def test_select_room_errors(self) -> None:
        self.assertEqual(MUSE.select_room("")["error_code"], "empty_room")
        rows = [{"session_id": "side-2", "title": "silent-sdk", "thread": True}]
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(rows))):
            missing = MUSE.select_room("없는방")
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["error_code"], "room_not_found")
        self.assertIn("silent-sdk", missing["rooms"])

    def test_read_history_parses_thread_option_and_clamps_limit(self) -> None:
        events = [{"seq": 9, "role": "assistant", "text": "답장"}]
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(events))) as run:
            res = MUSE.read_history(limit=999, thread="thread-x")
        self.assertTrue(res["ok"])
        self.assertEqual(run.call_args.args[0], ["/usr/bin/muse-cli", "history", "--limit", "50", "--thread", "thread-x"])
        self.assertEqual(res["messages"], ["답장"])

        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(events))) as run:
            MUSE.read_history(limit=0, thread="__main__")
        self.assertEqual(run.call_args.args[0], ["/usr/bin/muse-cli", "history", "--limit", "1"])

    def test_read_history_rejects_bad_json_shape_and_timeout(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout="not json")):
            bad = MUSE.read_history(3, thread="t")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error_code"], "muse_cli_invalid_json")
        self.assertEqual(bad["messages"], [])

        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps({"not": "a list"}))):
            shape = MUSE.read_history(3, thread="t")
        self.assertFalse(shape["ok"])
        self.assertEqual(shape["error_code"], "muse_cli_invalid_json")

        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run",
                                  side_effect=subprocess.TimeoutExpired(["muse-cli", "history"], 60)):
            timed = MUSE.read_history(3, thread="t")
        self.assertFalse(timed["ok"])
        self.assertEqual(timed["error_code"], "transient_timeout")
        self.assertIn("timed out", timed["error"])

    def test_send_builds_command_with_thread_wait_and_safe_kwargs(self) -> None:
        payload = {"sent": True, "stream": "stream-1",
                   "reply": {"seq": 5, "role": "assistant", "message_id": "m5", "text": "완료"}}
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(payload))) as run:
            res = MUSE.send("hello", thread="abc", wait_seconds=30)
        self.assertTrue(res["ok"])
        self.assertTrue(res["sent"])
        self.assertEqual(res["reply"], "완료")
        self.assertEqual(res["reply_message"]["message_id"], "m5")
        self.assertTrue(res["reply_done"])
        self.assertEqual(res["thread"], "abc")
        self.assertEqual(res["room_state"], "side")
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/muse-cli", "send", "--thread", "abc", "hello", "--wait", "30"],
        )
        kwargs = run.call_args.kwargs
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["env"]["MUSE_NO_UPDATE_CHECK"], "1")
        self.assertEqual(kwargs["timeout"], 60)

    def test_send_wait_zero_timeout_and_active_thread(self) -> None:
        MUSE.STATE_DIR.mkdir(parents=True, exist_ok=True)
        (MUSE.STATE_DIR / MUSE.ACTIVE_THREAD_FILE).write_text(
            json.dumps({"session_id": "side-9", "title": "room"}), encoding="utf-8"
        )
        payload = {"sent": True, "stream": "s", "note": "fire-and-forget"}
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(payload))) as run:
            res = MUSE.send("bye", wait_seconds=0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["thread"], "side-9")
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/muse-cli", "send", "--thread", "side-9", "bye", "--wait", "0"],
        )
        self.assertEqual(run.call_args.kwargs["timeout"], MUSE.AGENT_TIMEOUT_S)

    def test_send_auth_expired_after_message_landed_is_still_sent(self) -> None:
        proc = _proc(
            returncode=2,
            stderr="auth error: login expired",
            stdout=json.dumps({"sent": True, "stream": "s", "note": "login ran out; check history"}),
        )
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=proc):
            res = MUSE.send("hi", thread="t", wait_seconds=10)
        self.assertTrue(res["ok"])
        self.assertTrue(res["sent"])
        self.assertTrue(res["auth_expired"])
        self.assertIn("muse-cli auth export", res["warning"])
        self.assertIn("history", res["note"])

    def test_send_auth_failure_before_send_is_reported(self) -> None:
        proc = _proc(returncode=2, stderr="auth error: no cookies at /tmp/cookies.txt")
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=proc) as run:
            res = MUSE.send("hi", wait_seconds=5)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "muse_cli_not_authenticated")
        self.assertFalse(res["sent"])
        self.assertIn("muse-cli auth export", res["error"])
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/muse-cli", "send", "hi", "--wait", "5"],
        )

    def test_send_timeout_reports_transient_timeout(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run",
                                  side_effect=subprocess.TimeoutExpired(["muse-cli", "send"], 90)):
            res = MUSE.send("hi", thread="t", wait_seconds=60)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "transient_timeout")
        self.assertFalse(res["sent"])
        self.assertIn("timed out", res["error"])

    def test_send_empty_bad_json_and_missing_sent_flag(self) -> None:
        self.assertEqual(MUSE.send("  ")["error_code"], "empty_text")
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout="oops")):
            bad = MUSE.send("hi", wait_seconds=5)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error_code"], "muse_cli_invalid_json")
        self.assertFalse(bad["sent"])
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps({}))):
            missing = MUSE.send("hi", wait_seconds=5)
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["error_code"], "send_failed")

    def test_check_availability_caches_positive_and_negative_results(self) -> None:
        ok_payload = {"vm_id": "v", "sessions": 1, "unread": 0, "identity": {}}
        with mock.patch.object(MUSE.time, "time", return_value=1000.0), \
                mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=_proc(stdout=json.dumps(ok_payload))) as run:
            first = MUSE.check_availability()
            second = MUSE.check_availability()
        self.assertTrue(first["available"])
        self.assertFalse(first["cached"])
        self.assertTrue(second["available"])
        self.assertTrue(second["cached"])
        self.assertEqual(run.call_count, 1)

        auth_proc = _proc(returncode=2, stderr="auth error: cookies expired")
        with mock.patch.object(MUSE.time, "time", return_value=1000.0 + MUSE.AVAILABILITY_CACHE_TTL_S + 1), \
                mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run", return_value=auth_proc) as run:
            third = MUSE.check_availability()
            fourth = MUSE.check_availability()
        self.assertFalse(third["available"])
        self.assertEqual(third["error_code"], "muse_cli_not_authenticated")
        self.assertFalse(third["cached"])
        self.assertTrue(fourth["cached"])
        self.assertFalse(fourth["available"])
        self.assertEqual(run.call_count, 1)

    def test_check_availability_missing_binary_skips_subprocess(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value=None), \
                mock.patch.object(MUSE.subprocess, "run") as run:
            res = MUSE.check_availability()
        self.assertFalse(res["available"])
        self.assertFalse(res["installed"])
        self.assertEqual(res["error_code"], "muse_cli_not_installed")
        self.assertFalse(res["cached"])
        run.assert_not_called()

    def test_check_availability_timeout_is_cached_for_fast_fallback(self) -> None:
        with mock.patch.object(MUSE, "find_binary", return_value="/usr/bin/muse-cli"), \
                mock.patch.object(MUSE.subprocess, "run",
                                  side_effect=subprocess.TimeoutExpired(["muse-cli", "status"], 10)) as run, \
                mock.patch.object(MUSE.time, "time", return_value=3000.0):
            first = MUSE.check_availability()
            second = MUSE.check_availability()
        self.assertFalse(first["available"])
        self.assertEqual(first["error_code"], "transient_timeout")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertFalse(second["available"])
        self.assertEqual(run.call_count, 1)


class ServerMuseBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.orig_state_dir = MUSE.STATE_DIR
        MUSE.STATE_DIR = Path(self.tmp.name)
        self.addCleanup(setattr, MUSE, "STATE_DIR", self.orig_state_dir)
        env_patch = mock.patch.dict(os.environ, {}, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        os.environ.pop("SILENT_MUSE_BACKEND", None)

    def test_default_backend_is_ui_and_unchanged(self) -> None:
        self.assertEqual(SERVER.resolve_backend(""), "ui")
        with mock.patch.object(SERVER.muse_cli, "status", side_effect=AssertionError("must not call muse")), \
                mock.patch.object(SERVER.muse_cli, "check_availability", side_effect=AssertionError("no check")):
            res = SERVER.call_tool("chat_status", {"profile": "muse"})
        self.assertNotEqual(res.get("backend"), "muse-cli")
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("profile"), "muse")

    def test_backend_precedence_flag_env_default(self) -> None:
        with mock.patch.dict(os.environ, {"SILENT_MUSE_BACKEND": "auto"}):
            self.assertEqual(SERVER.resolve_backend(""), "auto")
            self.assertEqual(SERVER.resolve_backend("ui"), "ui")
            self.assertEqual(SERVER.resolve_backend("muse-cli"), "muse-cli")
        with mock.patch.dict(os.environ, {"SILENT_MUSE_BACKEND": "bogus"}), \
                mock.patch.object(SERVER, "_log") as log:
            self.assertEqual(SERVER.resolve_backend(""), "ui")
        self.assertIn("unknown backend", log.call_args.args[0])

    def test_other_profiles_ignore_muse_backend(self) -> None:
        with mock.patch.object(SERVER.muse_cli, "status", side_effect=AssertionError("must not call muse")):
            res = SERVER.call_tool("chat_status", {"profile": "pickle"}, backend="auto")
            ui = SERVER.call_tool("chat_status", {"profile": "pickle"}, backend="ui")
        self.assertEqual(res, ui)

    def test_explicit_muse_cli_status_and_room_contract(self) -> None:
        fake_status = {
            "ok": True, "action": "status", "profile": "muse", "backend": "muse-cli",
            "installed": True, "authenticated": True, "connected": True, "can_send": True,
            "vm_id": "v1", "sessions": 2, "unread": 0, "identity": {},
        }
        with mock.patch.object(SERVER.muse_cli, "status", return_value=fake_status) as status:
            res = SERVER.call_tool("chat_status", {"profile": "muse"}, backend="muse-cli")
        status.assert_called_once()
        self.assertTrue(res["ok"])
        self.assertEqual(res["backend"], "muse-cli")
        self.assertEqual(res["room_state"], "main")
        self.assertEqual(res["room_expected"], "main")
        self.assertFalse(res["room_mismatch"])

    def test_explicit_muse_cli_routes_list_select_read_send_ask(self) -> None:
        with mock.patch.object(SERVER.muse_cli, "list_rooms",
                               return_value={"ok": True, "action": "list_rooms", "rooms": [{"title": "메인"}]}) as lr:
            listed = SERVER.call_tool("chat_list_rooms", {"profile": "muse"}, backend="muse-cli")
        lr.assert_called_once_with()
        self.assertEqual(listed["room_expected"], "main")

        selected_payload = {
            "ok": True, "action": "select_room", "selected": "room-x", "thread": "t1", "room_state": "side",
        }
        with mock.patch.object(SERVER.muse_cli, "select_room", return_value=selected_payload) as sel:
            selected = SERVER.call_tool("chat_select_room", {"profile": "muse", "room": "room-x"}, backend="muse-cli")
        sel.assert_called_once_with("room-x")
        self.assertTrue(selected["room_mismatch"])
        self.assertEqual(selected["room_state"], "side")

        read_payload = {"ok": True, "action": "read", "messages": ["a", "b"], "thread": "t1", "room_state": "side"}
        with mock.patch.object(SERVER.muse_cli, "read_history", return_value=read_payload) as rh:
            read = SERVER.call_tool("chat_read", {"profile": "muse", "count": 2}, backend="muse-cli")
        rh.assert_called_once_with(2, None)
        self.assertEqual(read["messages"], ["a", "b"])
        self.assertTrue(read["room_mismatch"])

        send_payload = {"ok": True, "action": "send", "sent": True, "reply": "ok", "thread": "", "room_state": "main"}
        with mock.patch.object(SERVER.muse_cli, "send", return_value=send_payload) as send:
            sent = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hello"}, backend="muse-cli")
        send.assert_called_once_with("hello", thread=None, wait_seconds=MUSE.DEFAULT_WAIT_SECONDS)
        self.assertTrue(sent["ok"])

        ask_payload = {
            "ok": True, "action": "send", "sent": True, "reply": "답", "reply_message": {"text": "답"},
            "thread": "", "room_state": "main",
        }
        with mock.patch.object(SERVER.muse_cli, "send", return_value=ask_payload) as send:
            asked = SERVER.call_tool("chat_ask", {"profile": "muse", "text": "질문", "timeout": 30}, backend="muse-cli")
        send.assert_called_once_with("질문", thread=None, wait_seconds=30)
        self.assertTrue(asked["ok"])
        self.assertEqual(asked["action"], "ask")
        self.assertEqual(asked["reply"], "답")
        self.assertTrue(asked["reply_done"])

    def test_explicit_muse_cli_rejects_unsupported_action(self) -> None:
        res = SERVER.call_tool("chat_voice", {"profile": "muse"}, backend="muse-cli")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "muse_cli_unsupported_action")
        res2 = SERVER.call_tool("chat_inspect", {"profile": "muse"}, backend="muse-cli")
        self.assertEqual(res2["error_code"], "muse_cli_unsupported_action")

    def test_auto_uses_muse_cli_when_available(self) -> None:
        available = {"available": True, "installed": True, "authenticated": True, "error_code": None, "cached": False}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available) as avail, \
                mock.patch.object(SERVER.muse_cli, "list_rooms",
                                  return_value={"ok": True, "action": "list_rooms", "backend": "muse-cli", "rooms": []}) as lr:
            res = SERVER.call_tool("chat_list_rooms", {"profile": "muse"}, backend="auto")
        avail.assert_called_once_with(timeout_s=MUSE.AVAILABILITY_TIMEOUT_S)
        lr.assert_called_once_with()
        self.assertTrue(res["ok"])
        self.assertEqual(res["backend"], "muse-cli")

    def test_auto_status_uses_muse_cli_when_available_and_short_timeout(self) -> None:
        fake = {"ok": True, "action": "status", "profile": "muse", "backend": "muse-cli",
                "installed": True, "authenticated": True, "connected": True, "can_send": True}
        with mock.patch.object(SERVER.muse_cli, "check_availability",
                               side_effect=AssertionError("status itself is the probe")), \
                mock.patch.object(SERVER.muse_cli, "status", return_value=fake) as status:
            res = SERVER.call_tool("chat_status", {"profile": "muse"}, backend="auto")
        status.assert_called_once_with(timeout_s=MUSE.AVAILABILITY_TIMEOUT_S)
        self.assertTrue(res["ok"])
        self.assertEqual(res["backend"], "muse-cli")

    def test_auto_falls_back_to_exact_ui_result_when_not_installed(self) -> None:
        available = {"available": False, "installed": False, "authenticated": False,
                     "error_code": "muse_cli_not_installed", "cached": False}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER.muse_cli, "list_rooms", side_effect=AssertionError("no muse call")), \
                mock.patch.object(SERVER, "_log") as log:
            res = SERVER.call_tool("chat_list_rooms", {"profile": "muse"}, backend="auto")
        ui = SERVER.call_tool("chat_list_rooms", {"profile": "muse"}, backend="ui")
        self.assertEqual(res, ui)
        self.assertFalse(res.get("ok"))
        fallback_lines = [c.args[0] for c in log.call_args_list if "falling back to ui backend" in c.args[0]]
        self.assertEqual(len(fallback_lines), 1)
        self.assertIn("muse_cli_not_installed", fallback_lines[0])

    def test_auto_falls_back_to_ui_when_logged_out(self) -> None:
        available = {"available": False, "installed": True, "authenticated": False,
                     "error_code": "muse_cli_not_authenticated", "cached": True}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER.muse_cli, "read_history", side_effect=AssertionError("no muse call")), \
                mock.patch.object(SERVER, "_log") as log:
            res = SERVER.call_tool("chat_read", {"profile": "muse", "count": 3}, backend="auto")
        ui = SERVER.call_tool("chat_read", {"profile": "muse", "count": 3}, backend="ui")
        self.assertEqual(res, ui)
        fallback_lines = [c.args[0] for c in log.call_args_list if "falling back to ui backend" in c.args[0]]
        self.assertEqual(len(fallback_lines), 1)
        self.assertIn("muse_cli_not_authenticated", fallback_lines[0])

    def test_auto_status_falls_back_to_ui_when_not_authenticated(self) -> None:
        auth_error = {
            "ok": False, "action": "status", "profile": "muse", "backend": "muse-cli",
            "installed": True, "authenticated": False, "connected": False, "can_send": False,
            "error": "muse-cli authentication failed; run `muse-cli auth export`",
            "error_code": "muse_cli_not_authenticated",
        }
        with mock.patch.object(SERVER.muse_cli, "status", return_value=auth_error) as status, \
                mock.patch.object(SERVER, "_log") as log:
            res = SERVER.call_tool("chat_status", {"profile": "muse"}, backend="auto")
        status.assert_called_once_with(timeout_s=MUSE.AVAILABILITY_TIMEOUT_S)
        ui = SERVER.call_tool("chat_status", {"profile": "muse"}, backend="ui")
        self.assertEqual(res, ui)
        fallback_lines = [c.args[0] for c in log.call_args_list if "falling back to ui backend" in c.args[0]]
        self.assertEqual(len(fallback_lines), 1)

    def test_auto_unsupported_action_falls_back_to_ui_with_log(self) -> None:
        available = {"available": True, "installed": True, "authenticated": True, "error_code": None, "cached": False}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER, "_log") as log:
            res = SERVER.call_tool("chat_voice", {"profile": "muse"}, backend="auto")
        ui = SERVER.call_tool("chat_voice", {"profile": "muse"}, backend="ui")
        self.assertEqual(res, ui)
        fallback_lines = [c.args[0] for c in log.call_args_list if "falling back to ui backend" in c.args[0]]
        self.assertEqual(len(fallback_lines), 1)
        self.assertIn("unsupported action=chat_voice", fallback_lines[0])

    def test_auto_send_falls_back_when_logged_out_but_not_on_timeout(self) -> None:
        available = {"available": False, "installed": True, "authenticated": False,
                     "error_code": "muse_cli_not_authenticated", "cached": False}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER.muse_cli, "send", side_effect=AssertionError("no muse send")), \
                mock.patch.object(SERVER, "_log"):
            res = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hi"}, backend="auto")
        ui = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hi"}, backend="ui")
        self.assertEqual(res, ui)

        available_ok = {"available": True, "installed": True, "authenticated": True, "error_code": None, "cached": False}
        timeout_result = {
            "ok": False, "action": "send", "profile": "muse", "backend": "muse-cli",
            "sent": False, "thread": "", "room_state": "main",
            "error": "muse-cli send timed out after 90s", "error_code": "transient_timeout",
        }
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available_ok), \
                mock.patch.object(SERVER.muse_cli, "send", return_value=timeout_result), \
                mock.patch.object(SERVER, "run_worker", side_effect=AssertionError("must not double send via UI")):
            timed = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hi"}, backend="auto")
        self.assertFalse(timed["ok"])
        self.assertEqual(timed["error_code"], "transient_timeout")
        self.assertFalse(timed["sent"])

    def test_auto_send_falls_back_on_auth_error_from_send(self) -> None:
        available = {"available": True, "installed": True, "authenticated": True, "error_code": None, "cached": False}
        auth_result = {
            "ok": False, "action": "send", "profile": "muse", "backend": "muse-cli",
            "sent": False, "thread": "", "room_state": "main",
            "error": "muse-cli authentication failed; run `muse-cli auth export`",
            "error_code": "muse_cli_not_authenticated",
        }
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER.muse_cli, "send", return_value=auth_result), \
                mock.patch.object(SERVER, "_log") as log:
            res = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hi"}, backend="auto")
        ui = SERVER.call_tool("chat_send", {"profile": "muse", "text": "hi"}, backend="ui")
        self.assertEqual(res, ui)
        fallback_lines = [c.args[0] for c in log.call_args_list if "falling back to ui backend" in c.args[0]]
        self.assertEqual(len(fallback_lines), 1)

    def test_auto_read_select_handles_room_argument(self) -> None:
        available = {"available": True, "installed": True, "authenticated": True, "error_code": None, "cached": False}
        selected = {"ok": True, "action": "select_room", "selected": "room-x", "thread": "t1", "room_state": "side"}
        read_payload = {"ok": True, "action": "read", "messages": ["m"], "thread": "t1", "room_state": "side"}
        with mock.patch.object(SERVER.muse_cli, "check_availability", return_value=available), \
                mock.patch.object(SERVER.muse_cli, "select_room", return_value=selected) as sel, \
                mock.patch.object(SERVER.muse_cli, "read_history", return_value=read_payload) as rh:
            res = SERVER.call_tool("chat_read", {"profile": "muse", "room": "room-x", "count": 1}, backend="auto")
        sel.assert_called_once_with("room-x")
        rh.assert_called_once_with(1, "t1")
        self.assertTrue(res["ok"])
        self.assertTrue(res["room_mismatch"])

    def test_cli_and_handle_pass_backend_flag(self) -> None:
        with mock.patch.object(SERVER, "call_tool", return_value={"ok": True}) as call_tool, \
                contextlib.redirect_stdout(io.StringIO()):
            rc = SERVER.run_cli(["status", "--profile", "muse", "--backend", "auto"])
        self.assertEqual(rc, 0)
        self.assertEqual(call_tool.call_args.kwargs.get("backend"), "auto")

        fake = {"ok": True, "action": "status", "profile": "muse", "backend": "muse-cli"}
        req = {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "chat_status", "arguments": {"profile": "muse"}},
        }
        with mock.patch.object(SERVER.muse_cli, "status", return_value=fake):
            resp = SERVER.handle(req, backend="muse-cli")
        self.assertTrue(resp["result"]["isError"] is False)
        self.assertIn('"backend": "muse-cli"', resp["result"]["content"][0]["text"])

    def test_env_backend_is_used_by_cli(self) -> None:
        with mock.patch.dict(os.environ, {"SILENT_MUSE_BACKEND": "auto"}), \
                mock.patch.object(SERVER, "call_tool", return_value={"ok": True}) as call_tool, \
                contextlib.redirect_stdout(io.StringIO()):
            SERVER.run_cli(["status", "--profile", "muse"])
        self.assertEqual(call_tool.call_args.kwargs.get("backend"), "")


if __name__ == "__main__":
    unittest.main()
