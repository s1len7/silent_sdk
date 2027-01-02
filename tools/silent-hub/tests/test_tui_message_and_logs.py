"""TUI 알림(message) 표시 복구 · Services 로그 꼬리(tmp/logs) · 상태바 탭 수 회귀 테스트.

- run_tui()의 message가 Settings 알림 줄·페이지/Storage/Macros 안내 줄·M11 notice·Nexus 상태바에
  실제로 보인다(Settings 변경·실패, 스크린세이버 종료).
- Services 로그 패널(_read_tail_logs)은 옛 tray-status.log·monitor-server.log 대신
  저장소 tmp/logs/*.log의 최근 꼬리를 ts 순으로 합쳐 돌려준다.
- 상태바 숫자키 안내는 TUI가 실제로 처리하는 1~9만 가리킨다(1-11 탭 아님).
- 죽은 상수/함수·그리지 않던 screensaverImage/art_lines 잔재가 사라졌다.
"""
import contextlib
import io
import json
import os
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
import tui  # noqa: E402
import tui_monitor  # noqa: E402
import tui_repo  # noqa: E402
import tui_screensaver  # noqa: E402
import tui_style  # noqa: E402
import tui_voice  # noqa: E402

STATUS_STUB = {"services": [], "ssh": {}, "version": {"label": "v1"}, "appName": "silent-hub"}
UPDATE_STUB = {"update_available": False, "fetch_error": None,
               "running": {"label": "v1"}, "remote": {"label": "v1"}}


class _FakeOut:
    def write(self, s):
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return True


class TuiLoopHarness(unittest.TestCase):
    """run_tui를 가짜 키 입력으로 재생하고 렌더된 프레임(ANSI 제거)을 돌려준다."""

    def _run_loop(self, steps, *, read_voice="IDLE", extra_patches=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = tmp_path / "tray-config.json"
            cfg.write_text(json.dumps({"appName": "silent-hub", "services": [],
                                       "tui": {"theme": "crt-green"}}), encoding="utf-8")
            repo = tmp_path / "repo"
            (repo / "tools").mkdir(parents=True)
            (repo / "tools" / "a.txt").write_bytes(b"x" * 100)
            runtime_tmp = tmp_path / "runtime_tmp"
            (runtime_tmp / "logs").mkdir(parents=True)
            ts = os.terminal_size((100, 30))
            vw, vh = tui._viewport_size(ts)
            lay = tui.app_shell_layout(vw, vh, show_menu_bar=True, show_tab_bar=True,
                                       show_status_bar=True)
            tab_points = {t["view"]: ((t["x0"] + t["x1"]) // 2 + 1, lay["tab_row"] + 1)
                          for t in lay["tabs"]}
            keys, clicks = [], []
            for kind, value in steps:
                if kind == "click":
                    keys.append("click")
                    clicks.append(tab_points[value])
                else:
                    keys.append(value)
            key_it = iter(keys)
            click_it = iter(clicks + [(0, 0)] * 20)
            frames = []
            real_render = tui._FrameDiffer.render

            def spy_render(differ_self, frame, size=None):
                frames.append(frame)
                return real_render(differ_self, frame, size=size)

            patches = [
                mock.patch.object(tui, "_read_key", side_effect=lambda timeout=0.0: next(key_it)),
                mock.patch.object(tui, "last_mouse_position", side_effect=lambda: next(click_it)),
                mock.patch.object(tui, "repo_size_root", return_value=repo),
                mock.patch.object(core, "_runtime_tmp_dir", return_value=runtime_tmp),
                mock.patch.object(tui, "_detect_ime_lang", return_value="EN"),
                mock.patch.object(tui.shutil, "get_terminal_size", return_value=ts),
                mock.patch.object(core, "build_status", return_value=STATUS_STUB),
                mock.patch.object(core, "check_update", return_value=UPDATE_STUB),
                mock.patch.object(core, "read_voice_state", return_value=read_voice),
                mock.patch.object(core, "get_system_resources", return_value=None),
                mock.patch.object(tui._FrameDiffer, "render", spy_render),
                mock.patch.object(sys, "stdout", _FakeOut()),
                mock.patch.object(sys, "stdin", io.StringIO()),
            ]
            with contextlib.ExitStack() as stack:
                for p in patches + list(extra_patches or []):
                    stack.enter_context(p)
                tui.run_tui(str(cfg))
            return [tui.ANSI_RE.sub("", f) for f in frames]


class MessageVisibilityTest(TuiLoopHarness):
    def test_settings_failure_message_is_rendered(self):
        with mock.patch.object(core, "set_tui_theme", side_effect=RuntimeError("disk full")):
            frames = self._run_loop([("click", "settings"), ("key", "enter"),
                                     ("key", "esc"), ("key", "q")])
        self.assertTrue(any("설정 실패: disk full" in f for f in frames),
                        "Settings 실패 안내가 어느 프레임에도 없다")

    def test_settings_change_messages_are_rendered(self):
        frames = self._run_loop([("click", "settings"), ("key", "enter"),
                                 ("key", "j"), ("key", "enter"),
                                 ("key", "esc"), ("key", "q")])
        self.assertTrue(any("테마: ega" in f for f in frames))
        self.assertTrue(any("코드레인 기본값: OFF" in f for f in frames))
        settings_frames = [f for f in frames if "Prev key" in f]
        self.assertTrue(any("테마: ega" in f for f in settings_frames))
        self.assertTrue(any("코드레인 기본값: OFF" in f for f in settings_frames))

    def test_screensaver_exit_message_rendered_and_space_no_longer_cycles_state(self):
        frames = self._run_loop([("click", "services"), ("key", " "),
                                 ("key", " "), ("key", "q")])
        saver_frames = [f for f in frames if "[r]레인 [Esc]복귀" in f]
        self.assertTrue(saver_frames, "스크린세이버 프레임이 없다")
        # 스크린세이버에는 [Space]상태 힌트와 상태 라벨 수동 순환이 남아 있지 않다
        for f in saver_frames:
            self.assertNotIn("[Space]상태", f)
            self.assertNotIn("● LISTENING", f)
        # 두 번째 Space는 상태를 바꾸지 않고 복귀하며 종료 안내가 Services 알림 줄에 보인다
        exited = [f for f in frames if "[서비스 제어]" in f and "스크린세이버 종료" in f]
        self.assertTrue(exited, "스크린세이버 종료 안내가 Services 화면에 보이지 않는다")
        self.assertFalse(any("● LISTENING" in f for f in frames))

    def test_m11_notice_message_is_rendered(self):
        with mock.patch.object(tui, "find_m11_launcher", return_value=None):
            frames = self._run_loop([("click", "m11"), ("key", "enter"), ("key", "b"),
                                     ("key", "esc"), ("key", "esc"), ("key", "q")])
        self.assertTrue(any("M11 · WRITE" in f for f in frames))
        self.assertTrue(any("외부 m11을 찾을 수 없습니다" in f and "M11 · WRITE" in f
                            for f in frames), "M11 안내(notice)가 화면에 보이지 않는다")
        self.assertFalse(any("M11 읽기 전용" in f for f in frames))

    def test_nexus_status_bar_shows_message_hint(self):
        # Nexus 상태바 hint로도 message가 보인다(다른 화면 밖 백스톱)
        frame = tui.render_app_shell(140, 24, active_view="nexus", body_lines=["x"],
                                     state="IDLE", theme="crt-green", hint="설정 실패: boom",
                                     show_menu_bar=True, show_tab_bar=True,
                                     show_status_bar=True, color=False)
        self.assertIn("설정 실패: boom", frame)


class ReadTailLogsTest(unittest.TestCase):
    def _write(self, path, text):
        path.write_text(text, encoding="utf-8")
        return path

    def test_reads_tmp_logs_sorted_by_ts_with_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            logs = tmp_path / "logs"
            logs.mkdir()
            self._write(logs / "wakeword.log",
                        "\n".join([
                            "ts=2027-01-02T08:00:05+09:00 level=info msg=w5",
                            "ts=2027-01-02T08:00:01+09:00 level=info msg=w1",
                        ]) + "\n")
            self._write(logs / "tray-events.log",
                        "\n".join([
                            "ts=2027-01-02T08:00:03+09:00 level=info msg=t3",
                            "ts=2027-01-02T08:00:07+09:00 level=info msg=t7",
                        ]) + "\n")
            # 회전본·비로그 파일·옛 파일은 읽지 않는다
            self._write(logs / "wakeword.log.1", "ts=2099-01-01T00:00:00+09:00 level=info msg=OLD\n")
            self._write(logs / "notes.txt", "ts=2099-01-01T00:00:00+09:00 level=info msg=NOTLOG\n")
            base_dir = tmp_path / "tools" / "silent-hub"
            base_dir.mkdir(parents=True)
            self._write(base_dir / "tray-status.log", "LEGACY\n")
            with mock.patch.object(core, "_runtime_tmp_dir", return_value=tmp_path):
                lines = tui._read_tail_logs(str(base_dir), limit=3)
        # 두 파일을 ts 순으로 합친 마지막 3줄: t3(03) → w5(05) → t7(07), w1(01)은 limit 밖
        self.assertEqual(lines, [
            "[tray-events.log] ts=2027-01-02T08:00:03+09:00 level=info msg=t3",
            "[wakeword.log] ts=2027-01-02T08:00:05+09:00 level=info msg=w5",
            "[tray-events.log] ts=2027-01-02T08:00:07+09:00 level=info msg=t7",
        ])
        self.assertFalse(any("LEGACY" in ln or "OLD" in ln or "NOTLOG" in ln for ln in lines))

    def test_missing_logs_dir_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(core, "_runtime_tmp_dir", return_value=Path(tmp)):
                self.assertEqual(tui._read_tail_logs(str(Path(tmp)), limit=5), [])

    def test_lines_without_ts_keep_file_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            logs = tmp_path / "logs"
            logs.mkdir()
            self._write(logs / "plain.log", "line 1\nline 2\nline 3\nline 4\n")
            with mock.patch.object(core, "_runtime_tmp_dir", return_value=tmp_path):
                lines = tui._read_tail_logs(str(tmp_path), limit=2)
        self.assertEqual(lines, ["[plain.log] line 3", "[plain.log] line 4"])

    def test_tail_reads_only_newest_files_and_respects_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            logs = tmp_path / "logs"
            logs.mkdir()
            for i in range(20):
                path = logs / f"f{i:02d}.log"
                self._write(path, f"ts=2027-01-02T08:{i:02d}:00+09:00 level=info msg=m{i}\n")
                os.utime(path, (time.time() - (20 - i), time.time() - (20 - i)))
            with mock.patch.object(core, "_runtime_tmp_dir", return_value=tmp_path):
                lines = tui_monitor._read_tail_logs(str(tmp_path), limit=4)
        self.assertEqual(len(lines), 4)
        self.assertEqual([ln.split("msg=")[-1] for ln in lines], ["m16", "m17", "m18", "m19"])


class NumberKeyHintTest(TuiLoopHarness):
    def test_status_bar_advertises_only_keypressable_tabs(self):
        status = tui.ANSI_RE.sub("", tui.render_app_shell(
            120, 24, active_view="services", body_lines=["x"], state="IDLE",
            theme="crt-green", color=False, show_menu_bar=True, show_tab_bar=True,
            show_status_bar=True))
        self.assertEqual(len(tui.APP_SHELL_TABS), 11)
        self.assertIn("1-9 탭", status)
        self.assertNotIn("1-11 탭", status)

    def test_numeric_keys_switch_first_nine_tabs(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        keys_src = (HERE / "tui_keys.py").read_text(encoding="utf-8")
        self.assertIn("common_view_target(key, keybindings, cur_view", src)
        self.assertIn('key in "123456789"', keys_src)
        frames = self._run_loop([("click", "services"), ("key", "9"), ("key", "2"),
                                 ("key", "q")])
        m11_frames = [f for f in frames if "M11 · WRITE" in f]
        self.assertTrue(m11_frames)
        self.assertTrue(any("[M11]" in f.splitlines()[1] for f in m11_frames))
        self.assertTrue(any("[Services]" in f.splitlines()[1] for f in frames))


class DeadCleanupTest(unittest.TestCase):
    def test_dead_constants_and_functions_removed_from_modules_and_facade(self):
        removed = {
            tui_repo: ("repo_size_summary",),
            tui_voice: ("VOICE_COLORS",),
            tui_style: ("TALL_MONITOR_H", "ASCII_BANNER"),
            tui_screensaver: ("SS_SIL_ALPHA_MIN", "SS_SIL_EYE_CHARS", "AGENT_SILHOUETTE",
                              "SS_CYCLE_LEN", "SS_FADE_FRAMES", "SS_POS_SEED_STEP",
                              "load_screensaver_art"),
        }
        for mod, names in removed.items():
            for name in names:
                self.assertFalse(hasattr(mod, name), f"{mod.__name__}.{name}")
                self.assertFalse(hasattr(tui, name), f"tui.{name}")
        # 의도된 파사드 재수출·호환 렌더는 유지한다
        for kept in ("render_frame", "render_vui_frame", "render_nexus_frame",
                     "APP_SHELL_VIEW_ALIASES", "SS_HINT_SUFFIX", "VOICE_FOOTER"):
            self.assertTrue(hasattr(tui, kept), kept)
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn('"root_index"', src)

    def test_voice_footer_and_vui_hints_have_no_dead_keys(self):
        self.assertNotIn("[a]", tui_voice.VOICE_FOOTER)
        self.assertNotIn("오브", tui_voice.VOICE_FOOTER)
        self.assertEqual(tui.SS_HINT_SUFFIX, "[r]레인 [Esc]복귀")
        # render_vui_frame 기본 힌트는 스크린세이버용, Nexus는 빈 hint로 그리지 않는다
        saver_last = tui.render_screensaver_frame(width=100, height=24, color=False).splitlines()[-1].strip()
        self.assertEqual(saver_last, tui.SS_HINT_SUFFIX)
        vui_no_hint = tui.ANSI_RE.sub("", tui.render_vui_frame(
            width=100, height=24, frame_no=5, color=False, hint=""))
        self.assertNotIn("[r]레인", vui_no_hint)
        self.assertNotIn("[Esc]복귀", vui_no_hint)
        nexus = tui.ANSI_RE.sub("", tui.render_nexus_frame(
            width=100, height=24, frame_no=5, color=False, chat_log=["hi"]))
        self.assertNotIn("[Space]상태", nexus)
        self.assertNotIn(tui.SS_HINT_SUFFIX, nexus)

    def test_readme_drops_art_claim_and_stale_tab_hint(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("screensaverImage", readme)
        self.assertNotIn("--screensaver-img", readme)
        self.assertNotIn("art_lines", readme)
        self.assertNotIn("1-11 탭", readme)
        self.assertIn("1-9 탭", readme)
        self.assertIn("[r]레인 [Esc]복귀", readme)


if __name__ == "__main__":
    unittest.main()
