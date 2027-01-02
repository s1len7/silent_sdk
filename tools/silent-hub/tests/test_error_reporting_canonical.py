"""silent-hub 오류 표시 정본(core_errors) 회귀 테스트.

- 로그(`[core] <source> failed: ...`)와 TUI 상태 화면(`build_status()["errors"]`·
  상태표시줄·Services 오류 행)이 같은 정본(core_errors)을 읽는지
- 공유 저장소(tmp/hub-errors.json)에 다른 프로세스(트레이·브리지 런처)가 쓴 오류가
  TUI 상태 목록에 합쳐지고, 해소(clear)·TTL·손상 파일에서 안전한지
- 실행 중 설정 변경(테마·코드레인·전환키·음성 백엔드·채팅 높이)이 추적 설정
  tray-config.json을 다시 쓰지 않아 자동 pull이 dirty로 건너뛰어지지 않는지
- 팝업(MessageBox·풍선 알림·오류 창 폼)이 silent-hub 스크립트에 남아 있지 않은지
- Windows 트레이 모듈 감독이 활성 음성 백엔드를 런타임 상태(tmp\voice-backend.json)에서
  읽는지(Get-VoiceBackend), PS 마스킹이 Python 정본과 같은 모양을 가리며, 공유 저장소
  요약을 읽을 때 다시 마스킹하는지, TUI가 기록한 오류가 대응 성공 경로에서
  해소(clear_error)되는지
검증한다.
"""
import ast
import contextlib
import copy
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_errors  # noqa: E402
import core_status  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402

TRAY_SCRIPT = HERE / "platform-windows" / "tray-status.ps1"
HUB_ERRORS_PS1 = HERE / "hub-errors.ps1"
REASON_RUN = HERE / "agent-bridge" / "reason" / "run.ps1"
SLACK_RUN = HERE / "agent-bridge" / "slack" / "run-profile-bridge.ps1"


def _read(path):
    return path.read_text(encoding="utf-8-sig")


class ErrorCanonicalStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.shared = Path(self.tmp.name) / "hub-errors.json"
        patcher = mock.patch.dict(os.environ, {"SILENT_HUB_ERRORS_FILE": str(self.shared)})
        patcher.start()
        self.addCleanup(patcher.stop)
        core_errors.reset()
        self.addCleanup(core_errors.reset)

    def test_record_logs_masked_summary_and_registers_status_entry(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            summary = core_errors.record("voice-switch", RuntimeError("boom token=abc123 Bearer topsecret"))
        line = buf.getvalue()
        self.assertIn("[core] voice-switch failed: RuntimeError: boom", line)
        self.assertNotIn("abc123", line)
        self.assertNotIn("topsecret", line)
        self.assertIn("***", line)
        self.assertEqual(summary, line.split("failed: ", 1)[1].strip())
        items = core_errors.status_errors()
        self.assertEqual(items, [{"source": "voice-switch", "error": summary}])

    def test_repeated_same_error_logs_once_and_keeps_entry(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            core_errors.record("status poll", OSError("disk full"))
            core_errors.record("status poll", OSError("disk full"))
        self.assertEqual(buf.getvalue().count("[core] status poll failed:"), 1)
        self.assertEqual(len(core_errors.status_errors()), 1)
        # 다른 오류로 바뀌면 다시 로그를 남긴다
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            core_errors.record("status poll", OSError("permission denied"))
        self.assertIn("permission denied", buf.getvalue())

    def test_clear_removes_entry_from_registry_and_shared_store(self):
        core_errors.record("voice-switch", RuntimeError("boom"))
        core_errors.record_shared("tray:other", message="other failure")
        self.assertEqual({i["source"] for i in core_errors.status_errors()},
                         {"voice-switch", "tray:other"})
        core_errors.clear("voice-switch")
        core_errors.clear("tray:other")
        self.assertEqual(core_errors.status_errors(), [])
        self.assertEqual(json.loads(self.shared.read_text(encoding="utf-8")), {})

    def test_shared_store_entries_from_other_process_are_merged(self):
        now = time.time()
        self.shared.write_text(json.dumps({
            "task-restart:Sandbox": {
                "source": "task-restart:Sandbox", "error": "시작 실패: access denied", "at": now - 5},
            "voice-switch": {
                "source": "voice-switch", "error": "음성 백엔드 전환 실패", "at": now - 1},
        }, ensure_ascii=False), encoding="utf-8")
        core_errors.record("settings refresh", RuntimeError("bad json"))
        items = core_errors.status_errors()
        self.assertEqual([i["source"] for i in items],
                         ["task-restart:Sandbox", "voice-switch", "settings refresh"])
        self.assertEqual(items[1]["error"], "음성 백엔드 전환 실패")

    def test_shared_store_local_record_wins_for_same_source(self):
        now = time.time()
        self.shared.write_text(json.dumps({
            "voice-switch": {"source": "voice-switch", "error": "old shared error", "at": now},
        }), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            core_errors.record("voice-switch", RuntimeError("new local error"))
        items = core_errors.status_errors()
        self.assertEqual(len(items), 1)
        self.assertIn("new local error", items[0]["error"])

    def test_expired_and_corrupt_shared_store_are_ignored(self):
        old = time.time() - core_errors.ERROR_TTL_SECONDS - 60
        self.shared.write_text(json.dumps({
            "old": {"source": "old", "error": "stale failure", "at": old},
        }), encoding="utf-8")
        self.assertEqual(core_errors.status_errors(), [])
        self.shared.write_text("{broken", encoding="utf-8")
        self.assertEqual(core_errors.status_errors(), [])

    def test_shared_store_is_remasked_on_load(self):
        now = time.time()
        ghp = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        sk = "sk-" + "AbCdEfGhIjKlMnOpQrStUv"
        self.shared.write_text(json.dumps({
            "bridge:reason": {"source": "bridge:reason", "error": f"start failed {ghp}", "at": now},
            "bridge:slack": {"source": "bridge:slack", "error": f"토큰: abc123secret {sk}", "at": now},
        }, ensure_ascii=False), encoding="utf-8")
        loaded = core_errors.load_shared()
        self.assertEqual(loaded["bridge:reason"]["error"], "start failed ***")
        self.assertEqual(loaded["bridge:slack"]["error"], "토큰: *** ***")
        items = {i["source"]: i["error"] for i in core_errors.status_errors()}
        self.assertEqual(items["bridge:reason"], "start failed ***")
        self.assertEqual(items["bridge:slack"], "토큰: *** ***")

    def test_valid_entry_remasks_summary(self):
        now = time.time()
        entry = core_errors._valid_entry(
            "x", {"source": "x", "error": "Bearer supersecretvalue", "at": now}, now, None)
        self.assertEqual(entry["error"], "Bearer ***")

    def test_record_shared_masks_and_keeps_other_entries(self):
        now = time.time()
        self.shared.write_text(json.dumps({
            "tray:other": {"source": "tray:other", "error": "keep me", "at": now},
        }), encoding="utf-8")
        core_errors.record_shared("bridge:reason", message="start failed api_key=xyz987")
        data = json.loads(self.shared.read_text(encoding="utf-8"))
        self.assertEqual(data["tray:other"]["error"], "keep me")
        self.assertIn("bridge:reason", data)
        self.assertNotIn("xyz987", data["bridge:reason"]["error"])
        self.assertIn("***", data["bridge:reason"]["error"])

    def test_core_log_core_failure_uses_same_canonical_record(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            summary = core_config_log_failure("config load", OSError("denied token=abc123"))
        self.assertIn("[core] config load failed: OSError: denied", buf.getvalue())
        self.assertEqual(core_errors.status_errors(),
                         [{"source": "config load", "error": summary}])

    def test_build_status_merges_canonical_errors(self):
        config = Path(self.tmp.name) / "tray-config.json"
        config.write_text(json.dumps({"appName": "silent-hub", "services": []}), encoding="utf-8")
        now = time.time()
        self.shared.write_text(json.dumps({
            "voice-switch": {"source": "voice-switch", "error": "음성 백엔드 전환 실패", "at": now},
        }, ensure_ascii=False), encoding="utf-8")
        saved_cache = copy.deepcopy(core_status._cache)
        saved_tasks = copy.deepcopy(core_status._tasks)
        saved_overview = copy.deepcopy(core_status._overview)
        self.addCleanup(core_status._cache.update, saved_cache)
        self.addCleanup(core_status._tasks.update, saved_tasks)
        self.addCleanup(core_status._overview.update, saved_overview)
        core_status._cache.update({"at": 0.0, "data": None})
        core_status._tasks.update({"at": 0.0, "data": {}, "refreshing": False, "error": ""})
        core_status._overview.update({"at": 0.0, "data": {"tasks": [], "processes": []},
                                      "refreshing": False, "gen": 0, "stored_gen": 0, "error": ""})
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_status, "task_states", return_value={}), \
                mock.patch.object(core_status, "overview",
                                  return_value={"tasks": [], "processes": []}), \
                mock.patch.object(core_status, "read_ssh_status",
                                  return_value={"state": "none", "ageSeconds": None,
                                                "staleSeconds": 180, "devices": []}):
            status = core.build_status(str(config), force=True, base_dir=self.tmp.name,
                                       include_overview=False)
        sources = {item["source"]: item["error"] for item in status["errors"]}
        self.assertEqual(sources.get("voice-switch"), "음성 백엔드 전환 실패")


def core_config_log_failure(event, exc):
    import core_config
    return core_config._log_core_failure(event, exc)


class TuiErrorDisplayTest(unittest.TestCase):
    ERRORS = [
        {"source": "voice-switch", "error": "RuntimeError: 전환 실패"},
        {"source": "task-restart:Sandbox", "error": "시작 실패: access denied"},
    ]

    def test_status_bar_shows_error_count_and_latest_source(self):
        frame = tui.render_app_shell(120, 24, active_view="services", body_lines=["body"],
                                     errors=self.ERRORS, color=False)
        status_line = frame.splitlines()[-1]
        self.assertIn("! 오류 2 (task-restart:Sandbox)", status_line)
        self.assertLess(status_line.index("! 오류 2"), status_line.index("IDLE"))

    def test_status_bar_unchanged_without_errors(self):
        frame = tui.render_app_shell(120, 24, active_view="services", body_lines=["body"],
                                     color=False)
        self.assertNotIn("! 오류", frame.splitlines()[-1])

    def test_status_bar_keeps_error_indicator_in_narrow_window(self):
        frame = tui.render_app_shell(60, 12, active_view="services", body_lines=["body"],
                                     errors=self.ERRORS, color=False)
        status_line = frame.splitlines()[-1]
        self.assertIn("! 오류 2", status_line)
        self.assertEqual(tui._disp_width(status_line), 60)

    def test_services_page_rows_show_canonical_errors_without_shifting_selection(self):
        status = {
            "services": [{"name": "svc-a", "alive": True, "port": 0, "portOk": True,
                          "expectedOff": False}],
            "errors": self.ERRORS,
        }
        items = tui_pages.page_items("services", status)
        self.assertEqual([i["name"] for i in items], ["svc-a"])
        frame = tui_pages.render_page_frame("services", status, width=100, height=24, color=False)
        self.assertIn("[voice-switch] RuntimeError: 전환 실패", frame)
        self.assertIn("[task-restart:Sandbox] 시작 실패: access denied", frame)
        selected = [ln for ln in frame.splitlines() if ln.startswith("> ")]
        self.assertEqual(len(selected), 1)
        self.assertIn("svc-a", selected[0])

    def test_error_rows_cap_with_more_hint(self):
        errors = [{"source": f"src{i}", "error": f"err{i}"} for i in range(5)]
        rows = tui_pages.status_error_rows({"errors": errors}, tui._theme_palette(None), False)
        self.assertEqual(len(rows), 4)
        self.assertIn("... 오류 2건 더", rows[-1])

    def test_core_error_helpers_are_reexported_by_core(self):
        for name in ("record_error", "clear_error", "error_summary", "status_errors", "ERROR_TTL_SECONDS"):
            self.assertTrue(hasattr(core, name), name)


class RuntimeSettingsDoNotDirtyTrackedConfigTest(unittest.TestCase):
    """실행 중 설정 변경이 추적 설정 tray-config.json을 다시 쓰지 않는다(자동 pull dirty 방지)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "tray-config.json"
        self.config.write_text(json.dumps({
            "appName": "silent-hub",
            "services": [
                {"name": "wakeword@control-chat-ui", "process": "python", "match": "wakeword.py",
                 "port": 0, "task": ""},
                {"name": "glassist", "process": "glassist", "match": "glassist",
                 "port": 0, "task": ""},
            ],
            "voice": {"backend": "builtin", "backends": {
                "builtin": {"service": "wakeword@control-chat-ui"},
                "glassist": {"service": "glassist"},
            }},
            "tui": {"theme": "crt-green", "rain": True,
                    "keybindings": {"prevView": "left", "nextView": "right"}},
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.before = self.config.read_bytes()

    def _assert_config_untouched(self):
        self.assertEqual(self.config.read_bytes(), self.before,
                         "runtime setting change must not rewrite tracked tray-config.json")

    def test_theme_change_writes_state_file_only(self):
        self.assertEqual(core.set_tui_theme("ega", config_path=str(self.config)), "ega")
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")
        self._assert_config_untouched()
        state = json.loads((self.root / "tmp" / "tui-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["theme"], "ega")

    def test_save_tui_settings_writes_state_file_only(self):
        out = core.save_tui_settings({
            "theme": "codec", "rain": False,
            "keybindings": {"prevView": "h", "nextView": "l"},
            "chatHeight": 9,
        }, config_path=str(self.config))
        self.assertEqual(out["theme"], "codec")
        self.assertFalse(out["rain"])
        self.assertEqual(out["keybindings"], {"prevView": "h", "nextView": "l"})
        self.assertEqual(out["chatHeight"], 9)
        self._assert_config_untouched()
        state = json.loads((self.root / "tmp" / "tui-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["theme"], "codec")
        self.assertIs(state["rain"], False)
        self.assertEqual(state["keybindings"], {"prevView": "h", "nextView": "l"})
        self.assertEqual(state["chatHeight"], 9)
        self.assertFalse((self.root / "tmp" / "tui-state.json.tmp").exists())

    def test_chat_height_save_writes_state_file_only(self):
        core.save_tui_chat_height(12, config_path=str(self.config))
        self.assertEqual(core.get_tui_chat_height(config_path=str(self.config)), 12)
        self._assert_config_untouched()

    def test_voice_switch_writes_state_file_only(self):
        res = core.switch_voice_backend(self.config, "glassist",
                                        stop_fn=lambda _c, _s: None,
                                        start_fn=lambda _s: None)
        self.assertEqual(res["backend"], "glassist")
        self.assertEqual(core.get_voice_backend(self.config), "glassist")
        self._assert_config_untouched()
        state = json.loads((self.root / "tmp" / "voice-backend.json").read_text(encoding="utf-8"))
        self.assertEqual(state["backend"], "glassist")

    def test_tray_config_value_is_still_used_as_default(self):
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")
        self.assertTrue(core.get_tui_rain(config_path=str(self.config)))
        self.assertEqual(core.load_tui_keybindings(config_path=str(self.config)),
                         {"prevView": "left", "nextView": "right"})
        self.assertEqual(core.get_voice_backend(self.config), "builtin")

    def test_no_save_raw_config_call_targets_trays_config(self):
        calls = []
        real_save = core._save_raw_config

        def spy(path, data):
            calls.append(str(path))
            return real_save(path, data)

        with mock.patch.object(core, "_save_raw_config", side_effect=spy):
            core.set_tui_theme("ega", config_path=str(self.config))
            core.save_tui_settings({"rain": False}, config_path=str(self.config))
            core.save_tui_chat_height(8, config_path=str(self.config))
            core.switch_voice_backend(self.config, "glassist",
                                      stop_fn=lambda _c, _s: None,
                                      start_fn=lambda _s: None)
        self.assertTrue(calls)
        self.assertTrue(all(Path(p) != self.config for p in calls), calls)


class NoPopupStaticContractTest(unittest.TestCase):
    @staticmethod
    def _code_lines(text):
        """PowerShell 주석(# ...)을 뺀 실행 코드만 돌려준다."""
        return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))

    @staticmethod
    def _function_body(text, name):
        start = text.index(f"function {name} {{")
        return text[start:text.index("\n}\n", start)]

    def test_tray_script_has_no_popups_and_uses_error_store(self):
        text = _read(TRAY_SCRIPT)
        code = self._code_lines(text)
        for banned in ("MessageBox", "Show-SilentError"):  # balloon only via Show-TrayNotice (test_no_popup_notices)
            self.assertNotIn(banned, code, banned)
        self.assertIn("hub-errors.ps1", text)
        self.assertIn("Write-HubError", code)
        self.assertIn("Clear-HubError", code)
        self.assertIn("Write-TrayError 'update'", code)
        self.assertIn("자동 pull을 하지 못했습니다", code)
        self.assertIn("Write-TrayError 'voice-switch'", code)
        self.assertIn("Clear-HubError -Source 'voice-switch'", code)
        self.assertIn("task-restart:$taskName", code)
        # Get-VoiceBackend는 런타임 상태(tmp\\voice-backend.json)를 먼저 읽는다
        start = text.index("function Get-VoiceBackend {")
        body = text[start:text.index("\n}\n", start)]
        self.assertIn("tmp\\voice-backend.json", body)
        self.assertIn("$cfg.voice.backend", body)

    def test_ps1_error_files_keep_bom_and_crlf(self):
        for path in (TRAY_SCRIPT, HUB_ERRORS_PS1):
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), path.name)
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), path.name)

    def test_module_ensure_reads_runtime_voice_backend(self):
        """F1: 모듈 감독은 tray-config.json의 voice.backend가 아니라 Get-VoiceBackend를 따른다."""
        text = _read(TRAY_SCRIPT)
        body = self._code_lines(self._function_body(text, "Invoke-ModuleEnsure"))
        self.assertIn("$activeVoice = Get-VoiceBackend", body)
        # voice.backends(백엔드 목록)는 제외하고 voice.backend(기본값 필드) 직접 읽기만 막는다
        self.assertIsNone(re.search(r"\$cfg\.voice\.backend(?!s)", body))

    def test_hub_errors_ps1_masks_like_python(self):
        """F2: PS ConvertTo-HubErrorText가 Python mask_chat_secrets와 같은 비밀값을 가린다."""
        import core_chat
        text = _read(HUB_ERRORS_PS1)
        body = self._function_body(text, "ConvertTo-HubErrorText")
        rules = []
        for line in body.splitlines():
            match = re.match(r"\s*\$clean = \[regex\]::Replace\(\$clean, '(.*)', '(.*)'\)\s*$", line)
            if match:
                rules.append((match.group(1).replace("''", "'"),
                              match.group(2).replace("''", "'")))
        self.assertGreaterEqual(len(rules), 7)
        samples = [
            "토큰: abc123def",
            "비밀번호= hunter2pass",
            "패스워드 : pw123456",
            "시크릿=s3cr3tv4lue",
            "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2",
            "sk-" + "AbCdEfGhIjKlMnOpQrStUv",
            "Bearer topsecretvalue",
            "api_key=xyz987",
        ]
        for sample in samples:
            masked = sample
            for pattern, repl in rules:
                masked = re.sub(pattern, repl.replace("${1}", r"\g<1>"), masked)
            self.assertEqual(masked, core_chat.mask_chat_secrets(sample), sample)
            self.assertIn("***", masked, sample)

    def test_bridge_launchers_log_instead_of_error_form(self):
        for path in (REASON_RUN, SLACK_RUN):
            text = _read(path)
            self.assertNotIn("Show-SilentError", text, path)
            self.assertNotIn("show-silent-error", text, path)
            self.assertIn("Write-HubError", text, path)
            self.assertIn("hub-errors.ps1", text, path)

    def test_hub_errors_ps1_contract(self):
        text = _read(HUB_ERRORS_PS1)
        code = self._code_lines(text)
        for name in ("function Get-HubErrorStorePath", "function ConvertTo-HubErrorText",
                     "function Write-HubError", "function Clear-HubError"):
            self.assertIn(name, text, name)
        self.assertIn("'hub-errors.json'", code)
        self.assertIn("(?i)", code)  # 비밀값 마스킹 정규식
        self.assertIn("[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()", code)
        self.assertNotIn("MessageBox", code)
        self.assertNotIn("ShowBalloonTip", code)


class TuiErrorClearOnSuccessTest(unittest.TestCase):
    """F3: TUI가 record_error로 남긴 오류는 대응 성공 경로에서 clear_error로 해소된다."""

    @staticmethod
    def _core_call_args(tree, attr):
        args = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "core"
                    and node.func.attr == attr and node.args):
                args.append(ast.unparse(node.args[0]))
        return args

    def test_every_tui_record_error_source_is_cleared_on_success(self):
        source = (HERE / "tui.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        recorded = self._core_call_args(tree, "record_error")
        cleared = self._core_call_args(tree, "clear_error")
        self.assertEqual(len(recorded), 13)
        self.assertEqual(sorted(set(recorded) - set(cleared)), [],
                         "성공 경로 clear_error가 없는 record_error source")


if __name__ == "__main__":
    unittest.main()
