"""TUI 공통 제어키 단일 정본(tui_keys) · 전 탭 일관 동작 · 입력/모달 가드 회귀 테스트.

- tui_keys: CONTROL_KEYS/control_action/is_control_key/list_step/common_view_target 판정
- run_tui 실제 루프(가짜 키 입력): 모든 탭에서 Tab/Shift+Tab·화면 전환키·숫자키가 같은 디스패처로 전환
- 탭별 공통 제어키(이동 W/S·j/k, r 새로고침, Esc/q 복귀)가 각 탭 핸들러에 연결됨
- 텍스트 입력·모달 상태(Settings 키 캡처, Phones 페어링 입력, M11 작업/도움말/찾기 모달,
  M11 에이전트 프롬프트 Tab 별칭 순환, Nexus 채팅 포커스, Services 필터)에서는 가로채지 않음
- 하단 안내(footer) 문구가 실제 키 동작과 일치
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
import tui_keys  # noqa: E402
import tui_macros  # noqa: E402
import tui_pages  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

REASON_STUB = {
    "ok": True, "installed": True, "state": "ok", "source": "mcp list_team", "error": "",
    "members": [
        {"name": "r1", "status": "online", "unreachable": 0, "tier": "push"},
        {"name": "r2", "status": "offline", "unreachable": 2, "tier": "pull"},
    ],
}
SCRCPY_STUB = {
    "error": "", "loading": False,
    "devices": [
        {"serial": "adb-W1AAA-11111", "kind": "wireless", "address": "192.168.0.11:37001",
         "connected": True, "checked": False},
        {"serial": "U3CCC", "kind": "usb", "address": "U3CCC", "connected": True, "checked": False},
    ],
}
STATUS_STUB = {
    "services": [
        {"name": "svc-a", "alive": True, "port": 0, "portOk": False, "expectedOff": False},
        {"name": "svc-b", "alive": False, "port": 0, "portOk": False, "expectedOff": False},
    ],
    "ssh": {"state": "fresh", "ageSeconds": 1, "devices": [
        {"name": "dev-a", "ok": True, "ms": 10}, {"name": "dev-b", "ok": False}]},
    "overview": {
        "tasks": [{"name": "task-a", "state": "Ready"}, {"name": "task-b", "state": "Running"}],
        "processes": [{"name": "proc-a", "pid": 1, "mem": 2}, {"name": "proc-b", "pid": 2, "mem": 3}],
    },
    "reason": REASON_STUB,
    "scrcpy": SCRCPY_STUB,
    "version": {"label": "v1"},
    "appName": "silent-hub",
}
UPDATE_STUB = {"update_available": False, "fetch_error": None,
               "running": {"label": "v1"}, "remote": {"label": "v1"}}
LABELS = {t["view"]: t["label"] for t in tui.APP_SHELL_TABS}


def _active_view(frame):
    """앱 쉘 탭 바(둘째 줄)에서 활성 탭 라벨을 찾는다."""
    lines = frame.splitlines()
    bar = lines[1] if len(lines) > 1 else ""
    for view, label in LABELS.items():
        if f"[{label}]" in bar:
            return view
    return None


class _FakeOut:
    def write(self, s):
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return True


class ControlKeyLoopHarness(unittest.TestCase):
    """run_tui를 가짜 키 입력으로 재생하고 렌더된 프레임(ANSI 제거)을 돌려준다."""

    def _run_loop(self, steps, *, prepare=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = tmp_path / "tray-config.json"
            cfg.write_text(json.dumps({
                "appName": "silent-hub", "services": [],
                "tui": {"theme": "crt-green",
                        "keybindings": {"prevView": "left", "nextView": "right"}},
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            repo = tmp_path / "repo"
            (repo / "tools").mkdir(parents=True)
            (repo / "tools" / "a.txt").write_bytes(b"x" * 100)
            runtime_tmp = tmp_path / "runtime_tmp"
            (runtime_tmp / "logs").mkdir(parents=True)
            paths = {"tmp": tmp_path, "cfg": cfg, "repo": repo, "runtime_tmp": runtime_tmp}
            extra_patches, macros_config, after = [], None, None
            if prepare:
                res = prepare(paths) or {}
                extra_patches = res.get("patches", [])
                macros_config = res.get("macros_config")
                after = res.get("after")
            ts = os.terminal_size((120, 34))
            vw, vh = tui._viewport_size(ts)
            lay = tui.app_shell_layout(vw, vh, show_menu_bar=True, show_tab_bar=True,
                                       show_status_bar=True)
            tab_points = {t["view"]: ((t["x0"] + t["x1"]) // 2 + 1, lay["tab_row"] + 1)
                          for t in lay["tabs"]}
            keys, clicks = [], []
            for step in steps:
                kind = step[0]
                if kind == "click":
                    keys.append("click")
                    clicks.append(tab_points[step[1]])
                elif kind == "key":
                    keys.append((step[1], step[2] if len(step) > 2 else None))
            key_it = iter(keys)
            click_it = iter(clicks + [(0, 0)] * 50)

            def next_key(timeout=0.0):
                item = next(key_it)
                if isinstance(item, tuple):
                    key, hook = item
                    if hook:
                        hook()
                    return key
                return item

            frames = []
            real_render = tui._FrameDiffer.render

            def spy_render(differ_self, frame, size=None):
                frames.append(frame)
                return real_render(differ_self, frame, size=size)

            patches = [
                mock.patch.object(tui, "_read_key", side_effect=next_key),
                mock.patch.object(tui, "last_mouse_position", side_effect=lambda: next(click_it)),
                mock.patch.object(tui, "repo_size_root", return_value=repo),
                mock.patch.object(core, "_runtime_tmp_dir", return_value=runtime_tmp),
                mock.patch.object(tui, "_detect_ime_lang", return_value="EN"),
                mock.patch.object(tui.shutil, "get_terminal_size", return_value=ts),
                mock.patch.object(core, "build_status", return_value=STATUS_STUB),
                mock.patch.object(core, "check_update", return_value=UPDATE_STUB),
                mock.patch.object(core, "read_voice_state", return_value="IDLE"),
                mock.patch.object(core, "get_system_resources", return_value=None),
                mock.patch.object(core, "reason_cached_status", return_value=REASON_STUB),
                mock.patch.object(core, "scrcpy_cached_list", return_value=SCRCPY_STUB),
                mock.patch.object(core, "scrcpy_connect_status",
                                  return_value={"running": False, "message": ""}),
                mock.patch.object(core, "scrcpy_pair_status",
                                  return_value={"running": False, "message": ""}),
                mock.patch.object(core, "scrcpy_refresh_async", return_value={"ok": True}),
                mock.patch.object(core, "reason_refresh_async", return_value={"ok": True}),
                mock.patch.object(tui._FrameDiffer, "render", spy_render),
                mock.patch.object(sys, "stdout", _FakeOut()),
                mock.patch.object(sys, "stdin", io.StringIO()),
            ]
            with contextlib.ExitStack() as stack:
                for p in patches + list(extra_patches):
                    stack.enter_context(p)
                tui.run_tui(str(cfg), macros_config=macros_config)
            if after:
                self._after_result = after(paths)
            return [tui.ANSI_RE.sub("", f) for f in frames]

    def _views(self, frames):
        return [_active_view(f) for f in frames]


def _wait_for(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


class CanonicalControlKeysTest(unittest.TestCase):
    def test_control_action_single_table(self):
        for key in ("w", "k", "up", "ㅈ", "ㅏ", "W", "K"):
            self.assertEqual(tui_keys.control_action(key), "up", key)
        for key in ("s", "j", "down", "ㄴ", "ㅓ", "S", "J"):
            self.assertEqual(tui_keys.control_action(key), "down", key)
        self.assertEqual(tui_keys.control_action("enter"), "enter")
        for key in ("r", "R", "ㄱ"):
            self.assertEqual(tui_keys.control_action(key), "refresh", key)
        self.assertEqual(tui_keys.control_action("esc"), "back")
        for key in ("q", "Q", "ㅂ"):
            self.assertEqual(tui_keys.control_action(key), "quit", key)
        self.assertEqual(tui_keys.control_action("/"), "search")
        for key in ("x", "a", "d", "tab", "", None):
            self.assertIsNone(tui_keys.control_action(key), key)

    def test_is_control_key_and_back_or_quit(self):
        self.assertTrue(tui_keys.is_control_key("r", "refresh"))
        self.assertTrue(tui_keys.is_control_key("ㄱ", "refresh"))
        self.assertFalse(tui_keys.is_control_key("x", "refresh"))
        self.assertTrue(tui_keys.is_back_or_quit("esc"))
        self.assertTrue(tui_keys.is_back_or_quit("q"))
        self.assertTrue(tui_keys.is_back_or_quit("ㅂ"))
        self.assertFalse(tui_keys.is_back_or_quit("x"))
        self.assertTrue(tui_keys.is_control_key("enter", "enter"))
        self.assertTrue(tui_keys.is_control_key("/", "search"))
        self.assertFalse(tui_keys.is_control_key("tab", "enter"))

    def test_list_step_includes_jk_and_jamo(self):
        self.assertEqual(tui_keys.list_step("j"), 1)
        self.assertEqual(tui_keys.list_step("k"), -1)
        self.assertEqual(tui_keys.list_step("ㅓ"), 1)
        self.assertEqual(tui_keys.list_step("ㅏ"), -1)
        self.assertEqual(tui_keys.list_step("w"), -1)
        self.assertEqual(tui_keys.list_step("s"), 1)
        self.assertEqual(tui_keys.list_step("up"), -1)
        self.assertEqual(tui_keys.list_step("down"), 1)
        self.assertEqual(tui_keys.list_step("right"), 0)

    def test_tab_digit_index_bounds(self):
        self.assertEqual(tui_keys.tab_digit_index("1"), 0)
        self.assertEqual(tui_keys.tab_digit_index("9"), 8)
        self.assertIsNone(tui_keys.tab_digit_index("0"))
        self.assertIsNone(tui_keys.tab_digit_index("10"))
        self.assertIsNone(tui_keys.tab_digit_index("tab"))
        self.assertIsNone(tui_keys.tab_digit_index("6", 5))
        self.assertEqual(tui_keys.tab_digit_index("5", 5), 4)

    def test_common_view_target_covers_every_view(self):
        order = list(core.VIEW_ORDER)
        for view in order:
            i = order.index(view)
            self.assertEqual(tui_keys.common_view_target("tab", None, view), order[(i + 1) % len(order)], view)
            self.assertEqual(tui_keys.common_view_target("shift+tab", None, view),
                             order[(i - 1) % len(order)], view)
            self.assertEqual(tui_keys.common_view_target("3", None, view), "storage", view)

    def test_common_view_target_guards_and_shell_focus_uniformity(self):
        kb = {"prevView": "left", "nextView": "right"}
        self.assertEqual(tui_keys.common_view_target("left", kb, "services"), "nexus")
        self.assertEqual(tui_keys.common_view_target("shift+right", kb, "services"), "storage")
        self.assertEqual(tui_keys.common_view_target("2", kb, "settings"), "services")
        # Shell 포커스: M11도 다른 탭과 똑같이 ←/→·Tab·숫자가 탭을 바꾼다(탭별 예외 0)
        self.assertEqual(tui_keys.common_view_target("left", kb, "m11"), "scrcpy")
        self.assertEqual(tui_keys.common_view_target("right", kb, "m11"), "macros")
        self.assertEqual(tui_keys.common_view_target("shift+right", kb, "m11"), "macros")
        self.assertEqual(tui_keys.common_view_target("tab", kb, "m11"), "macros")
        self.assertEqual(tui_keys.common_view_target("9", kb, "m11"), "m11")
        # Inner 포커스·입력·모달 가드
        for key in ("tab", "shift+tab", "left", "right", "3"):
            self.assertIsNone(tui_keys.common_view_target(key, kb, "m11", blocked=True), key)
        # 사용자 지정 전환키(h/l)도 같은 디스패처가 읽는다
        custom = {"prevView": "h", "nextView": "l"}
        self.assertEqual(tui_keys.common_view_target("h", custom, "services"), "nexus")
        self.assertEqual(tui_keys.common_view_target("l", custom, "services"), "storage")
        self.assertIsNone(tui_keys.common_view_target("left", custom, "services"))


class TabSwitchEveryTabTest(ControlKeyLoopHarness):
    def test_tab_and_shift_tab_cycle_every_view(self):
        order = list(core.VIEW_ORDER)
        for view in order:
            with self.subTest(view=view):
                nxt = order[(order.index(view) + 1) % len(order)]
                steps = [("click", view), ("key", "tab"), ("key", "shift+tab"),
                         ("key", "esc"), ("key", "q")]
                views = self._views(self._run_loop(steps))
                # 클릭 직후 view → Tab 뒤 nxt → Shift+Tab 뒤 view 로 돌아온다
                self.assertEqual(views[1], view, views[:6])
                self.assertEqual(views[2], nxt, views[:6])
                self.assertEqual(views[3], view, views[:6])
                if view == "services":
                    # Services의 Esc/q는 종료 공통 키다(TUI를 바로 빠져나온다)
                    self.assertEqual(len(views), 4)
                else:
                    # Esc는 Services로 되돌린다(뒤로 공통 키)
                    self.assertEqual(views[4], "services", views[:6])

    def test_arrow_and_number_keys_switch_every_view(self):
        order = list(core.VIEW_ORDER)
        for view in order:
            with self.subTest(view=view):
                nxt = order[(order.index(view) + 1) % len(order)]
                right_key = "right"
                steps = [("click", view), ("key", right_key), ("key", "3"),
                         ("key", "esc"), ("key", "q")]
                views = self._views(self._run_loop(steps))
                self.assertEqual(views[1], view, views[:6])
                self.assertEqual(views[2], nxt, views[:6])
                self.assertEqual(views[3], "storage", views[:6])
                self.assertEqual(views[4], "services", views[:6])

    def test_m11_two_level_focus_shell_then_inner_then_shell(self):
        frames = self._run_loop([
            ("click", "m11"),      # 1: Shell
            ("key", "left"),       # 2: Shell ← → scrcpy
            ("key", "right"),      # 3: m11 (Shell)
            ("key", "enter"),      # 4: Inner 진입
            ("key", "right"),      # 5: Inner 안에서 그리드 이동(탭 유지)
            ("key", "esc"),        # 6: Inner → Shell
            ("key", "left"),       # 7: Shell ← → scrcpy
            ("key", "esc"),        # 8: Services
            ("key", "q")])         # 종료
        views = self._views(frames)
        self.assertEqual(views[1], "m11")
        self.assertEqual(views[2], "scrcpy")
        self.assertEqual(views[3], "m11")
        self.assertEqual(views[4], "m11")
        self.assertEqual(views[5], "m11")
        self.assertEqual(views[6], "m11")
        self.assertEqual(views[7], "scrcpy")
        # 모드 표시: Shell은 조작 진입 안내, Inner는 탭 이름·허브 복귀 안내
        self.assertIn("SHELL", frames[1])
        self.assertIn("[Enter] 조작 진입", frames[1])
        self.assertNotIn("[F1] 도움말", frames[1])
        self.assertIn("M11 · [Esc] 허브로", frames[4])
        self.assertIn("[F1] 도움말", frames[4])
        # Esc로 Inner를 나오면 다시 Shell 표시가 돌아온다
        self.assertIn("SHELL", frames[6])
        self.assertNotIn("[F1] 도움말", frames[6])


class RefreshEveryTabTest(ControlKeyLoopHarness):
    def test_pages_r_triggers_shared_refresh_handler(self):
        for view in tui_pages.PAGE_TITLES:
            with self.subTest(view=view):
                calls = []

                def record(*args, **kwargs):
                    calls.append((kwargs.get("force"), kwargs.get("include_overview")))
                    return STATUS_STUB

                def prepare(paths, record=record):
                    return {"patches": [mock.patch.object(core, "build_status", side_effect=record)]}

                steps = [("click", view), ("key", "r")]
                steps += [("key", "q")] if view == "services" else [("key", "esc"), ("key", "q")]
                frames = self._run_loop(steps, prepare=prepare)
                self.assertTrue(frames)
                self.assertTrue(_wait_for(lambda: any(f is True and ov is True for f, ov in calls)),
                                f"{view}: r 새로고침(include_overview=True) 호출이 없다: {calls}")

    def test_storage_r_rescans(self):
        class FakeRepoMod:
            def __init__(self):
                self.scans = 0

            @staticmethod
            def fmt(n):
                return f"{n}B"

            def scan(self, root):
                self.scans += 1
                return (1000, {"tools": (900, {}), "(files)": (100, {})})

        mod = FakeRepoMod()

        def before_r():
            _wait_for(lambda: mod.scans >= 1)
            time.sleep(0.05)

        with mock.patch.object(tui, "_load_repo_size_module", return_value=mod):
            frames = self._run_loop([
                ("click", "storage"), ("key", "r", before_r), ("key", "esc"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "storage")
        self.assertEqual(_active_view(frames[2]), "storage")
        self.assertIn("tools", frames[2])
        self.assertTrue(_wait_for(lambda: mod.scans >= 2), f"r 재스캔 없음: {mod.scans}")

    def test_macros_r_reloads_macro_list(self):
        def prepare(paths):
            mac = paths["tmp"] / "macros.local.json"
            mac.write_text(json.dumps({"macros": {"first-macro": {
                "description": "first", "steps": [{"type": "sleep", "ms": 10}]}}}),
                encoding="utf-8")

            def before_r():
                mac.write_text(json.dumps({"macros": {
                    "first-macro": {"description": "first",
                                    "steps": [{"type": "sleep", "ms": 10}]},
                    "second-macro": {"description": "second",
                                     "steps": [{"type": "sleep", "ms": 10}]},
                }}), encoding="utf-8")

            return {"macros_config": str(mac), "patches": [], "before_r": before_r}

        holder = {}

        def prepare_wrap(paths):
            res = prepare(paths)
            holder["before_r"] = res["before_r"]
            return res

        frames = self._run_loop(
            [("click", "macros"), ("key", "r", lambda: holder["before_r"]()),
             ("key", "esc"), ("key", "q")],
            prepare=prepare_wrap)
        self.assertEqual(_active_view(frames[1]), "macros")
        self.assertIn("first-macro", frames[1])
        self.assertNotIn("second-macro", frames[1])
        self.assertIn("second-macro", frames[2])
        self.assertIn("목록 새로고침", frames[2])

    def test_m11_r_reloads_listing(self):
        real = tui_page.m11_listing
        calls = []

        def counting(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        with mock.patch.object(tui_page, "m11_listing", side_effect=counting):
            frames = self._run_loop([
                ("click", "m11"), ("key", "enter"), ("key", "r"),
                ("key", "esc"), ("key", "esc"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "m11")
        self.assertEqual(_active_view(frames[3]), "m11")
        self.assertGreaterEqual(len(calls), 2, calls)

    def test_settings_r_reloads_values_from_config(self):
        holder = {}

        def prepare(paths):
            cfg = paths["cfg"]

            def before_r():
                data = json.loads(cfg.read_text(encoding="utf-8"))
                data["tui"]["theme"] = "ega"
                data["tui"]["rain"] = False
                cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            holder["before_r"] = before_r

        frames = self._run_loop([
            ("click", "settings"), ("key", "r", lambda: holder["before_r"]()),
            ("key", "esc"), ("key", "q")], prepare=prepare)
        self.assertEqual(_active_view(frames[1]), "settings")
        self.assertIn("Theme       crt-green", frames[1])
        self.assertIn("Theme       ega", frames[2])
        self.assertIn("Code rain   OFF", frames[2])
        self.assertIn("설정 새로고침", frames[2])
        # footer도 공통 키(r 새로고침·Esc/q)를 실제 동작대로 안내한다
        self.assertIn("[R] 새로고침", frames[2])
        self.assertIn("[Esc/q] Services", frames[2])

    def test_settings_r_reloads_voice_and_keybindings(self):
        holder = {}

        def prepare(paths):
            cfg = paths["cfg"]

            def before_r():
                data = json.loads(cfg.read_text(encoding="utf-8"))
                data["voice"] = {"backend": "glassist"}
                data["tui"]["keybindings"] = {"prevView": "h", "nextView": "l"}
                cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            holder["before_r"] = before_r

        frames = self._run_loop([
            ("click", "settings"), ("key", "r", lambda: holder["before_r"]()),
            ("key", "esc"), ("key", "q")], prepare=prepare)
        self.assertEqual(_active_view(frames[2]), "settings")
        self.assertIn("Voice       builtin", frames[1])
        self.assertIn("Voice       glassist", frames[2])
        self.assertIn("Prev key    h", frames[2])
        self.assertIn("Next key    l", frames[2])
        self.assertIn("설정 새로고침", frames[2])
        self.assertNotIn("설정 새로고침 실패", frames[2])

    def test_settings_r_survives_broken_json_and_keeps_state(self):
        holder = {}

        def prepare(paths):
            cfg = paths["cfg"]
            data = json.loads(cfg.read_text(encoding="utf-8"))
            data["tui"] = {"theme": "ega", "rain": False,
                           "keybindings": {"prevView": "h", "nextView": "l"}}
            data["voice"] = {"backend": "glassist"}
            cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            def before_r():
                cfg.write_text("{ broken json", encoding="utf-8")

            holder["before_r"] = before_r

        frames = self._run_loop([
            ("click", "settings"), ("key", "r", lambda: holder["before_r"]()),
            ("key", "esc"), ("key", "q")], prepare=prepare)
        # 시작 시 읽어 둔 값이 깨진 JSON에서도 그대로 유지되고 실패 메시지만 표시한다
        self.assertIn("Theme       ega", frames[1])
        self.assertEqual(_active_view(frames[2]), "settings")
        self.assertIn("Theme       ega", frames[2])
        self.assertIn("Code rain   OFF", frames[2])
        self.assertIn("Voice       glassist", frames[2])
        self.assertIn("Prev key    h", frames[2])
        self.assertIn("Next key    l", frames[2])
        self.assertIn("설정 새로고침 실패", frames[2])
        # 루프가 살아 남아 다음 키(Esc)로 Services에 복귀한다
        self.assertEqual(_active_view(frames[3]), "services")

    def test_settings_r_survives_invalid_voice_backend_and_keeps_state(self):
        holder = {}

        def prepare(paths):
            cfg = paths["cfg"]
            data = json.loads(cfg.read_text(encoding="utf-8"))
            data["voice"] = {"backend": "builtin"}
            cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            def before_r():
                data = json.loads(cfg.read_text(encoding="utf-8"))
                data["tui"]["theme"] = "ega"
                data["tui"]["rain"] = False
                data["voice"] = {"backend": "bogus"}
                cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            holder["before_r"] = before_r

        frames = self._run_loop([
            ("click", "settings"), ("key", "r", lambda: holder["before_r"]()),
            ("key", "esc"), ("key", "q")], prepare=prepare)
        self.assertEqual(_active_view(frames[2]), "settings")
        self.assertIn("Theme       crt-green", frames[2])
        self.assertIn("Code rain   ON", frames[2])
        self.assertIn("Voice       builtin", frames[2])
        self.assertIn("설정 새로고침 실패", frames[2])
        self.assertIn("unsupported voice.backend", frames[2])
        self.assertEqual(_active_view(frames[3]), "services")


class MovementKeysEveryTabTest(ControlKeyLoopHarness):
    def test_storage_moves_with_ws_jk_and_arrows(self):
        class FakeRepoMod:
            @staticmethod
            def fmt(n):
                return f"{n}B"

            @staticmethod
            def scan(root):
                return (1000, {"tools": (900, {}), "docs": (500, {}), "(files)": (100, {})})

        steps_for = {
            "s": "docs", "j": "docs", "down": "docs",
            "w": "(files)", "k": "(files)", "up": "(files)",
        }
        with mock.patch.object(tui, "_load_repo_size_module", return_value=FakeRepoMod()):
            for key, want in steps_for.items():
                with self.subTest(view="storage", key=key):
                    def hook():
                        time.sleep(0.08)

                    frames = self._run_loop([
                        ("click", "storage"), ("key", key, hook), ("key", "esc"), ("key", "q")])
                    selected = [ln for ln in frames[2].splitlines()
                                if ln.strip().startswith("▸")]
                    self.assertTrue(selected, frames[2])
                    self.assertIn(want, selected[0])

    def test_macros_and_settings_move_with_ws_jk(self):
        def prepare_macros(paths):
            mac = paths["tmp"] / "macros.local.json"
            mac.write_text(json.dumps({"macros": {
                "m-one": {"description": "1", "steps": [{"type": "sleep", "ms": 10}]},
                "m-two": {"description": "2", "steps": [{"type": "sleep", "ms": 10}]},
                "m-three": {"description": "3", "steps": [{"type": "sleep", "ms": 10}]},
            }}), encoding="utf-8")
            return {"macros_config": str(mac)}

        for key, want in (("s", "m-two"), ("j", "m-two"), ("down", "m-two"),
                          ("w", "m-three"), ("k", "m-three"), ("up", "m-three")):
            with self.subTest(view="macros", key=key):
                frames = self._run_loop([
                    ("click", "macros"), ("key", key), ("key", "esc"), ("key", "q")],
                    prepare=prepare_macros)
                marked = [ln for ln in frames[2].splitlines() if "> " in ln]
                self.assertTrue(marked)
                self.assertIn(want, marked[0])

        rows = len(tui.SETTINGS_ROWS)
        for key, delta in (("s", 1), ("j", 1), ("down", 1),
                           ("w", -1), ("k", -1), ("up", -1)):
            with self.subTest(view="settings", key=key):
                frames = self._run_loop([
                    ("click", "settings"), ("key", key), ("key", "esc"), ("key", "q")])
                marked = [ln for ln in frames[2].splitlines() if "> " in ln]
                self.assertTrue(marked)
                want = tui.SETTINGS_ROWS[delta % rows]
                label = {"theme": "Theme", "rain": "Code rain", "voice": "Voice",
                         "prevView": "Prev key", "nextView": "Next key"}[want]
                self.assertIn(label, marked[0])


class InputAndModalGuardTest(ControlKeyLoopHarness):
    def test_settings_capture_consumes_arrow_key_instead_of_switching_tab(self):
        def prepare(paths):
            def after(paths_after):
                # 키 바인딩 변경은 tmp/tui-state.json에 저장된다(추적 설정 미변경)
                state = paths_after["tmp"] / "tmp" / "tui-state.json"
                return json.loads(state.read_text(encoding="utf-8"))
            return {"after": after}

        frames = self._run_loop([
            ("click", "settings"),
            ("key", "s"), ("key", "s"), ("key", "s"),  # prevView 행
            ("key", "enter"),                          # 키 캡처 시작
            ("key", "up"),                             # 화살표도 새 바인딩으로 받아야 한다
            ("key", "esc"), ("key", "q")], prepare=prepare)
        self.assertEqual(_active_view(frames[5]), "settings")
        self.assertIn("새 키를 누르세요", frames[5])
        # 캡처 중 누른 ↑가 탭 전환이 아니라 바인딩으로 저장되고 Settings에 머문다
        self.assertEqual(_active_view(frames[6]), "settings")
        self.assertIn("prevView = up", frames[6])
        saved = self._after_result
        self.assertEqual(saved["keybindings"]["prevView"], "up")
        self.assertEqual(_active_view(frames[7]), "services")

    def test_phones_pairing_input_blocks_tab_and_number_switch(self):
        frames = self._run_loop([
            ("click", "scrcpy"), ("key", "p"),
            ("key", "tab"), ("key", "shift+tab"), ("key", "right"), ("key", "3"),
            ("key", "esc"), ("key", "esc"), ("key", "q")])
        for i in range(1, 7):
            self.assertEqual(_active_view(frames[i]), "scrcpy", (i, self._views(frames)))
        # 입력 모드에서는 탭/숫자키가 전환되지 않고 숫자는 페어링 입력에 들어간다
        self.assertIn("페어링:", frames[6])
        self.assertIn("3_", frames[6])
        self.assertIn("페어링 취소", frames[7])

    def test_m11_op_modal_blocks_tab_and_arrows(self):
        frames = self._run_loop([
            ("click", "m11"), ("key", "enter"), ("key", "K"),
            ("key", "tab"), ("key", "shift+tab"), ("key", "right"), ("key", "3"),
            ("key", "esc"), ("key", "esc"), ("key", "esc"), ("key", "q")])
        for i in range(1, 8):
            self.assertEqual(_active_view(frames[i]), "m11", (i, self._views(frames)))
        self.assertIn("대상 경로", frames[7])
        self.assertIn("3▏", frames[7])
        self.assertIn("취소", frames[8])
        # 모달을 닫은 뒤 Esc 한 번은 Inner → Shell, 다음 Esc는 Services 복귀
        self.assertIn("[Enter] 조작 진입", frames[9])
        self.assertEqual(_active_view(frames[10]), "services")

    def test_m11_help_overlay_blocks_shift_arrow_switch(self):
        frames = self._run_loop([
            ("click", "m11"), ("key", "enter"), ("key", "f1"),
            ("key", "tab"), ("key", "shift+right"), ("key", "right"), ("key", "3"),
            ("key", "esc"), ("key", "esc"), ("key", "esc"), ("key", "q")])
        for i in range(1, 10):
            self.assertEqual(_active_view(frames[i]), "m11", (i, self._views(frames)))
        self.assertIn("Help · M11 키 안내", frames[3])
        # 1st Esc: 도움말 닫기, 2nd Esc: Inner→Shell, 3rd Esc: Services
        self.assertIn("M11 · [Esc] 허브로", frames[8])
        self.assertIn("SHELL", frames[9])
        self.assertEqual(_active_view(frames[10]), "services")

    def test_m11_search_mode_blocks_shift_arrow_switch(self):
        frames = self._run_loop([
            ("click", "m11"), ("key", "enter"), ("key", "/"),
            ("key", "tab"), ("key", "shift+right"), ("key", "a"),
            ("key", "esc"), ("key", "esc"), ("key", "esc"), ("key", "q")])
        for i in range(1, 9):
            self.assertEqual(_active_view(frames[i]), "m11", (i, self._views(frames)))
        # 1st Esc: 찾기 입력 종료, 2nd Esc: Inner→Shell, 3rd Esc: Services
        self.assertIn("SHELL", frames[8])
        self.assertEqual(_active_view(frames[9]), "services")

    def test_m11_agent_prompt_tab_cycles_alias_without_switching_tab(self):
        agents = {"bridge": True, "default": "a",
                  "agents": [{"alias": "a", "id": "a"}, {"alias": "b", "id": "b"}]}
        with mock.patch.object(tui, "m11_list_agents", return_value=agents):
            frames = self._run_loop([
                ("click", "m11"), ("key", "enter"), ("key", "e"), ("key", "tab"),
                ("key", "esc"), ("key", "esc"), ("key", "esc"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "m11")
        self.assertEqual(_active_view(frames[3]), "m11")
        self.assertIn("에이전트[a]", frames[3])
        # 모달 안 Tab은 공통 탭 전환이 아니라 에이전트 별칭 순환이다
        self.assertEqual(_active_view(frames[4]), "m11")
        self.assertIn("에이전트[b]", frames[4])
        self.assertEqual(_active_view(frames[7]), "services")

    def test_nexus_focused_input_keeps_digits_arrows_and_q(self):
        frames = self._run_loop([
            ("key", "1"), ("key", "right"), ("key", "q"),
            ("key", "esc"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "nexus")
        self.assertEqual(_active_view(frames[2]), "nexus")
        self.assertEqual(_active_view(frames[3]), "nexus")
        self.assertIn("1q", frames[3])
        self.assertEqual(_active_view(frames[4]), "services")

    def test_nexus_blurred_uses_common_tab_digit_and_quit_keys(self):
        frames = self._run_loop([
            ("click", "nexus"), ("key", "tab"), ("key", "shift+tab"),
            ("key", "2"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "nexus")
        self.assertEqual(_active_view(frames[2]), "services")
        self.assertEqual(_active_view(frames[3]), "nexus")
        self.assertEqual(_active_view(frames[4]), "services")
        # 블러 상태 q는 종료가 아니라 Services로 돌아가는 공통 뒤로/종료 키다
        frames = self._run_loop([("click", "nexus"), ("key", "q"), ("key", "q")])
        self.assertEqual(_active_view(frames[2]), "services")

    def test_services_filter_input_blocks_tab_and_number_switch(self):
        frames = self._run_loop([
            ("click", "services"), ("key", "/"),
            ("key", "2"), ("key", "tab"), ("key", "esc"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "services")
        self.assertEqual(_active_view(frames[2]), "services")
        self.assertIn("필터 입력 중", frames[2])
        self.assertEqual(_active_view(frames[3]), "services")
        self.assertIn("FILTER /2", frames[3])
        # 입력 중 Tab은 탭을 바꾸지 않고 글자로도 들어가지 않는다
        self.assertEqual(_active_view(frames[4]), "services")
        self.assertIn("FILTER /2", frames[4])
        self.assertEqual(_active_view(frames[5]), "services")
        self.assertIn("필터 해제", frames[5])


class M11ShellGateAndHelpOverlayTest(ControlKeyLoopHarness):
    def test_m11_shell_ignores_tab_keys_until_enter(self):
        frames = self._run_loop([
            ("click", "m11"), ("key", "K"), ("key", "/"), ("key", "f1"),
            ("key", "enter"), ("key", "f1"), ("key", "esc"), ("key", "esc"),
            ("key", "q"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "m11")
        for i in (2, 3, 4):
            self.assertEqual(_active_view(frames[i]), "m11")
            self.assertNotIn("대상 경로", frames[i])
            self.assertNotIn("Help · M11 키 안내", frames[i])
        # Enter로 Inner에 들어가면 M11 전용 키(F1 도움말)가 동작한다
        self.assertEqual(_active_view(frames[5]), "m11")
        self.assertNotIn("Help · M11 키 안내", frames[5])
        self.assertIn("Help · M11 키 안내", frames[6])
        # Esc: 도움말 닫기 → Inner, 다시 Esc: Shell
        self.assertIn("M11 · [Esc] 허브로", frames[7])
        self.assertIn("SHELL", frames[8])

    def test_question_mark_opens_full_key_hint_overlay_and_closes(self):
        frames = self._run_loop([
            ("click", "services"), ("key", "?"), ("key", "?"), ("key", "q")])
        self.assertEqual(_active_view(frames[1]), "services")
        self.assertIn("전체 키 안내", frames[2])
        self.assertIn("[Esc/Q] 종료", frames[2])
        self.assertIn("[U] 업데이트", frames[2])
        # 같은 키를 다시 눌러 닫으면 원래 Services 화면으로 돌아온다
        self.assertNotIn("전체 키 안내", frames[3])
        self.assertIn("[서비스 제어]", frames[3])

    def test_question_mark_overlay_on_storage_lists_storage_keys(self):
        class FakeRepoMod:
            @staticmethod
            def fmt(n):
                return f"{n}B"

            @staticmethod
            def scan(root):
                return (1000, {"tools": (900, {}), "(files)": (100, {})})

        with mock.patch.object(tui, "_load_repo_size_module", return_value=FakeRepoMod()):
            frames = self._run_loop([
                ("click", "storage"), ("key", "?"), ("key", "esc"), ("key", "q"),
                ("key", "q")])
        self.assertIn("전체 키 안내", frames[2])
        self.assertIn("[G] .git", frames[2])
        self.assertIn("[T] 정렬", frames[2])
        self.assertNotIn("전체 키 안내", frames[3])


class FooterConsistencyTest(unittest.TestCase):
    def test_footers_advertise_actual_control_keys(self):
        services_hint = tui_pages.page_hint("services", web=False, width=120)
        self.assertIn("[R] 새로고침", services_hint)
        self.assertIn("[Esc/Q] 종료", services_hint)
        page_hint = tui_pages.page_hint("ssh", web=False, width=120)
        self.assertIn("[R] 새로고침", page_hint)
        self.assertIn("[Esc/q] 복귀", page_hint)
        self.assertIn("W/S", page_hint)
        self.assertIn("j/k", page_hint)

        macros_plain = tui.ANSI_RE.sub("", tui_macros.render_macros_frame(
            {"available": True, "macros": []}, width=120, height=20, color=False))
        self.assertIn("[R] 새로고침", macros_plain)
        self.assertIn("[Esc/q] 복귀", macros_plain)
        self.assertIn("W/S", macros_plain)

        settings_plain = tui.ANSI_RE.sub("", tui.render_settings_frame(
            width=120, height=20, color=False))
        self.assertIn("[R] 새로고침", settings_plain)
        self.assertIn("[Esc/q] Services", settings_plain)
        self.assertIn("W/S", settings_plain)

        repo_plain = tui.ANSI_RE.sub("", tui.render_repo_size_frame(
            (1000, {"tools": (900, {}), "(files)": (100, {})}),
            repo_name="demo", fmt_fn=lambda n: f"{n}B", width=140, height=20))
        self.assertIn("[R] 스캔", repo_plain)
        self.assertIn("[Esc/q] Services", repo_plain)
        self.assertIn("W/S", repo_plain)

        m11_items = dict(__import__("tui_m11").M11_MENU_ITEMS)
        self.assertEqual(m11_items.get("r"), "새로고침")
        self.assertEqual(m11_items.get("Esc"), "허브로")
        self.assertEqual(m11_items.get("Alt+X"), "나가기")


if __name__ == "__main__":
    unittest.main()
