"""숨은 이스터 에그(`iddqd` → doom-ascii 런처) 단위 테스트.

- IddqdDetector: 정상·대소문자 무시·오타 리셋·겹친 입력·타임아웃·특수 키 리셋
- 에셋 탐색: 환경변수 우선순위, 대소문자 무시 WAD 탐색, PATH 폴백, 누락 시 None
- build_doom_command: 인자 구성, 환경변수 scaling 오버라이드, Windows 레거시 기본값
- launch_doom: 누락 시 안내 화면(다운로드 없음), y opt-in 다운로드, subprocess.run 호출과
  터미널 suspend/resume 순서, 예외(FileNotFoundError·KeyboardInterrupt) 시에도 복귀
- download_doom_ascii: 공식 릴리스 자산 선택·zip 안전 추출·실패 처리(mock opener)
- tui.py 연동: 일반 명령 키 지점에서만 감지기가 불리는지 정적 확인
"""
from io import BytesIO
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.error import URLError
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tui  # noqa: E402
import tui_doom  # noqa: E402


class _Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


class IddqdDetectorTest(unittest.TestCase):
    def test_plain_sequence_triggers_and_resets(self):
        det = tui_doom.IddqdDetector()
        results = [det.feed(ch, now=100 + i * 0.2) for i, ch in enumerate("iddqd")]
        self.assertEqual([False, False, False, False, True], results)
        self.assertEqual("", det.pending)
        self.assertFalse(det.feed("d", now=102.0))

    def test_uppercase_triggers(self):
        det = tui_doom.IddqdDetector()
        results = [det.feed(ch, now=100 + i * 0.1) for i, ch in enumerate("IDDQD")]
        self.assertTrue(results[-1])

    def test_korean_jamo_uses_same_physical_keys(self):
        det = tui_doom.IddqdDetector()
        results = [det.feed(ch, now=100 + i * 0.1) for i, ch in enumerate("ㅑㅇㅇㅂㅇ")]
        self.assertTrue(results[-1])

    def test_typo_in_the_middle_resets_progress(self):
        det = tui_doom.IddqdDetector()
        for ch in "iddx":
            self.assertFalse(det.feed(ch, now=100.0))
        self.assertEqual("", det.pending)
        # 오타 뒤에는 새 시퀀스만 발동한다(앞의 i·d·d가 이어지지 않는다)
        self.assertFalse(det.feed("q", now=100.1))
        self.assertFalse(det.feed("d", now=100.2))
        for ch in "iddq":
            self.assertFalse(det.feed(ch, now=100.3))
        self.assertTrue(det.feed("d", now=100.4))

    def test_q_mismatch_resets_instead_of_quitting_sequence(self):
        det = tui_doom.IddqdDetector()
        for ch in "idq":
            self.assertFalse(det.feed(ch, now=100.0))
        self.assertEqual("", det.pending)

    def test_overlapping_sequence_is_not_missed(self):
        det = tui_doom.IddqdDetector()
        results = [det.feed(ch, now=100 + i * 0.1) for i, ch in enumerate("iiddqd")]
        self.assertEqual([False, False, False, False, False, True], results)

    def test_timeout_resets_progress(self):
        clock = _Clock(100.0)
        det = tui_doom.IddqdDetector(timeout_s=3.0, clock=clock)
        self.assertFalse(det.feed("i"))
        self.assertEqual("i", det.pending)
        clock.now = 104.0  # 마지막 입력에서 3초 초과
        self.assertFalse(det.feed("d"))
        self.assertEqual("", det.pending)
        clock.now = 104.1
        self.assertFalse(det.feed("d"))
        self.assertFalse(det.feed("q"))
        self.assertFalse(det.feed("d"))

    def test_pending_tracks_prefix(self):
        clock = _Clock(100.0)
        det = tui_doom.IddqdDetector(clock=clock)
        det.feed("i")
        self.assertEqual("i", det.pending)
        det.feed("d")
        self.assertEqual("id", det.pending)
        clock.now = 110.0
        det.feed("d")
        self.assertEqual("", det.pending)

    def test_special_keys_reset_progress(self):
        det = tui_doom.IddqdDetector(clock=_Clock(100.0))
        det.feed("i")
        self.assertFalse(det.feed("enter"))
        self.assertEqual("", det.pending)
        for ch in "ddqd":
            self.assertFalse(det.feed(ch))
        self.assertEqual("", det.pending)

    def test_empty_key_is_ignored(self):
        det = tui_doom.IddqdDetector(clock=_Clock(100.0))
        det.feed("i")
        self.assertFalse(det.feed(""))
        self.assertEqual("i", det.pending)


class AssetDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home_doom = self.home / ".silent-hub" / "doom"
        self.home_doom.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _touch(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        return path

    def test_search_dirs_env_first_then_home_and_deduplicated(self):
        env_dir = str(self.tmp / "custom")
        self.assertEqual([env_dir, str(self.home_doom)],
                         tui_doom.doom_search_dirs(env={tui_doom.ENV_DOOM_DIR: env_dir}, home=str(self.home)))
        self.assertEqual([str(self.home_doom)],
                         tui_doom.doom_search_dirs(env={}, home=str(self.home)))
        same = tui_doom.doom_search_dirs(env={tui_doom.ENV_DOOM_DIR: str(self.home_doom)}, home=str(self.home))
        self.assertEqual([str(self.home_doom)], same)

    def test_env_dir_wins_over_home_dir(self):
        env_dir = self.tmp / "custom"
        self._touch(self.home_doom / "doom_ascii")
        self._touch(self.home_doom / "DOOM.WAD")
        self._touch(env_dir / "doom_ascii")
        self._touch(env_dir / "doom2.wad")
        assets = tui_doom.find_doom_assets(env={tui_doom.ENV_DOOM_DIR: str(env_dir)},
                                           home=str(self.home), which=lambda name: None)
        self.assertEqual(str(env_dir / "doom_ascii"), assets["binary"])
        self.assertEqual(str(env_dir / "doom2.wad"), assets["wad"])
        self.assertEqual([], assets["missing"])

    def test_home_dir_is_default_location(self):
        self._touch(self.home_doom / "doom_ascii")
        self._touch(self.home_doom / "DOOM.WAD")
        assets = tui_doom.find_doom_assets(env={}, home=str(self.home), which=lambda name: None)
        self.assertEqual(str(self.home_doom / "doom_ascii"), assets["binary"])
        self.assertEqual(str(self.home_doom / "DOOM.WAD"), assets["wad"])
        self.assertEqual(str(self.home_doom), assets["dir"])

    def test_wad_search_is_case_insensitive(self):
        self._touch(self.home_doom / "Doom.WaD")
        self.assertEqual(str(self.home_doom / "Doom.WaD"),
                         tui_doom.find_doom_wad(env={}, home=str(self.home)))

    def test_wad_priority_order(self):
        self._touch(self.home_doom / "freedoom2.wad")
        self._touch(self.home_doom / "doom1.wad")
        self.assertEqual(str(self.home_doom / "doom1.wad"),
                         tui_doom.find_doom_wad(env={}, home=str(self.home)))
        self._touch(self.home_doom / "doom2.wad")
        self.assertEqual(str(self.home_doom / "doom2.wad"),
                         tui_doom.find_doom_wad(env={}, home=str(self.home)))
        self._touch(self.home_doom / "DOOM.WAD")
        self.assertEqual(str(self.home_doom / "DOOM.WAD"),
                         tui_doom.find_doom_wad(env={}, home=str(self.home)))
        (self.home_doom / "DOOM.WAD").unlink()
        (self.home_doom / "doom2.wad").unlink()
        (self.home_doom / "doom1.wad").unlink()
        self.assertEqual(str(self.home_doom / "freedoom2.wad"),
                         tui_doom.find_doom_wad(env={}, home=str(self.home)))

    def test_wad_env_override_has_top_priority(self):
        override = self._touch(self.tmp / "elsewhere" / "my.wad")
        self._touch(self.home_doom / "DOOM.WAD")
        env = {tui_doom.ENV_DOOM_WAD: str(override)}
        self.assertEqual(str(override), tui_doom.find_doom_wad(env=env, home=str(self.home)))

    def test_missing_wad_override_falls_back_to_dirs(self):
        self._touch(self.home_doom / "DOOM.WAD")
        env = {tui_doom.ENV_DOOM_WAD: str(self.tmp / "nope.wad")}
        self.assertEqual(str(self.home_doom / "DOOM.WAD"),
                         tui_doom.find_doom_wad(env=env, home=str(self.home)))

    def test_missing_assets_return_none(self):
        assets = tui_doom.find_doom_assets(env={}, home=str(self.home), which=lambda name: None)
        self.assertIsNone(assets["binary"])
        self.assertIsNone(assets["wad"])
        self.assertEqual(["binary", "wad"], assets["missing"])

    def test_binary_name_variants(self):
        self._touch(self.home_doom / "doom_ascii.exe")
        self.assertEqual(str(self.home_doom / "doom_ascii.exe"),
                         tui_doom.find_doom_binary(env={}, home=str(self.home), which=lambda name: None))
        (self.home_doom / "doom_ascii.exe").unlink()
        self._touch(self.home_doom / "doom-ascii")
        self.assertEqual(str(self.home_doom / "doom-ascii"),
                         tui_doom.find_doom_binary(env={}, home=str(self.home), which=lambda name: None))

    def test_path_fallback_uses_doom_ascii_or_alias(self):
        def fake_which(name):
            return "/usr/bin/doom-ascii" if name == "doom-ascii" else None

        self.assertEqual("/usr/bin/doom-ascii",
                         tui_doom.find_doom_binary(env={}, home=str(self.home), which=fake_which))

        def fake_which_exe(name):
            return "/usr/bin/doom_ascii" if name == "doom_ascii" else None

        self.assertEqual("/usr/bin/doom_ascii",
                         tui_doom.find_doom_binary(env={}, home=str(self.home), which=fake_which_exe))


class BuildDoomCommandTest(unittest.TestCase):
    def test_default_arguments(self):
        argv = tui_doom.build_doom_command("/bin/doom_ascii", "/wad/DOOM.WAD", env={}, os_name="posix")
        self.assertEqual(["/bin/doom_ascii", "-iwad", "/wad/DOOM.WAD", "-chars", "block", "-scaling", "3"], argv)

    def test_chars_choice_and_invalid_fallback(self):
        self.assertEqual("braille", tui_doom.build_doom_command("d", "w", chars="braille", env={})[4])
        self.assertEqual("ascii", tui_doom.build_doom_command("d", "w", chars="ascii", env={})[4])
        self.assertEqual("block", tui_doom.build_doom_command("d", "w", chars="nope", env={})[4])

    def test_env_scaling_override(self):
        argv = tui_doom.build_doom_command("d", "w", env={tui_doom.ENV_DOOM_SCALING: "5"})
        self.assertEqual("5", argv[-1])

    def test_invalid_env_scaling_falls_back_to_default(self):
        for raw in ("abc", "0", "-2"):
            with self.subTest(raw=raw):
                argv = tui_doom.build_doom_command("d", "w", env={tui_doom.ENV_DOOM_SCALING: raw}, os_name="posix")
                self.assertEqual("3", argv[-1])

    def test_explicit_scaling_beats_env(self):
        argv = tui_doom.build_doom_command("d", "w", scaling=7,
                                           env={tui_doom.ENV_DOOM_SCALING: "5"})
        self.assertEqual("7", argv[-1])

    def test_invalid_explicit_scaling_falls_back(self):
        self.assertEqual("3", tui_doom.build_doom_command("d", "w", scaling="x", env={})[-1])
        self.assertEqual("3", tui_doom.build_doom_command("d", "w", scaling=0, env={})[-1])

    def test_windows_legacy_cmd_uses_larger_default(self):
        argv = tui_doom.build_doom_command("d.exe", "w", env={}, os_name="nt")
        self.assertEqual("4", argv[-1])

    def test_windows_terminal_keeps_default(self):
        self.assertEqual("3", tui_doom.build_doom_command("d.exe", "w", env={"WT_SESSION": "1"}, os_name="nt")[-1])
        self.assertEqual("3", tui_doom.build_doom_command("d.exe", "w", env={"TERM_PROGRAM": "vscode"},
                                                           os_name="nt")[-1])


def _zip_bytes(entries):
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.closed = False

    def read(self):
        return self._payload

    def close(self):
        self.closed = True


class DownloadDoomAsciiTest(unittest.TestCase):
    RELEASES = [
        {"name": "doom-ascii-0.3.2-i686-w64.zip", "browser_download_url": "https://example.invalid/i686.zip"},
        {"name": "doom-ascii-0.3.2-x86_64-w64.zip", "browser_download_url": "https://example.invalid/win64.zip"},
        {"name": "doom-ascii-0.3.2-x86_64-linux.zip", "browser_download_url": "https://example.invalid/linux64.zip"},
        {"name": "doom-ascii-0.3.2-x86_64.AppImage", "browser_download_url": "https://example.invalid/appimage"},
    ]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.dest = self.tmp / "doom"

    def tearDown(self):
        self._tmp.cleanup()

    def _opener(self, zip_entries, calls):
        release = json.dumps({"assets": self.RELEASES}).encode("utf-8")

        def opener(request, timeout=None):
            url = request.full_url if hasattr(request, "full_url") else str(request)
            calls.append((url, timeout))
            if url == tui_doom.DOOM_RELEASE_API:
                return _FakeResponse(release)
            return _FakeResponse(_zip_bytes(zip_entries))

        return opener

    def test_windows_x86_64_download_and_extract(self):
        calls = []
        opener = self._opener({"doom-ascii-0.3.2/doom_ascii.exe": b"MZ"}, calls)
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="win32",
                                              machine="AMD64", opener=opener)
        self.assertTrue(result["ok"], result)
        self.assertEqual(str(self.dest / "doom_ascii.exe"), result["path"])
        self.assertEqual(b"MZ", (self.dest / "doom_ascii.exe").read_bytes())
        self.assertEqual("https://example.invalid/win64.zip", calls[1][0])

    def test_windows_x86_picks_i686_asset(self):
        calls = []
        opener = self._opener({"doom_ascii.exe": b"MZ"}, calls)
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="win32",
                                              machine="x86", opener=opener)
        self.assertTrue(result["ok"], result)
        self.assertEqual("https://example.invalid/i686.zip", calls[1][0])

    def test_linux_x86_64_download(self):
        calls = []
        opener = self._opener({"doom_ascii": b"ELF"}, calls)
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="linux",
                                              machine="x86_64", opener=opener)
        self.assertTrue(result["ok"], result)
        self.assertEqual("https://example.invalid/linux64.zip", calls[1][0])
        self.assertTrue((self.dest / "doom_ascii").is_file())

    def test_unsupported_platform_is_not_downloaded(self):
        calls = []
        opener = self._opener({}, calls)
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="darwin",
                                              machine="arm64", opener=opener)
        self.assertFalse(result["ok"])
        self.assertIn("릴리스 파일이 없습니다", result["error"])
        self.assertEqual(1, len(calls))  # 릴리스 조회만 하고 내려받지 않는다

        calls.clear()
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="linux",
                                              machine="aarch64", opener=opener)
        self.assertFalse(result["ok"])
        self.assertEqual(1, len(calls))

    def test_network_error_returns_error_without_raising(self):
        def opener(request, timeout=None):
            raise URLError("offline")

        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="linux",
                                              machine="x86_64", opener=opener)
        self.assertFalse(result["ok"])
        self.assertIn("다운로드 실패", result["error"])

    def test_bad_zip_returns_error(self):
        release = json.dumps({"assets": self.RELEASES}).encode("utf-8")

        def opener(request, timeout=None):
            url = request.full_url
            return _FakeResponse(release if url == tui_doom.DOOM_RELEASE_API else b"not a zip")

        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="linux",
                                              machine="x86_64", opener=opener)
        self.assertFalse(result["ok"])

    def test_zip_without_binary_returns_error(self):
        calls = []
        opener = self._opener({"readme.txt": b"hi"}, calls)
        result = tui_doom.download_doom_ascii(str(self.dest), env={}, sys_platform="linux",
                                              machine="x86_64", opener=opener)
        self.assertFalse(result["ok"])
        self.assertIn("doom_ascii 실행 파일이 없습니다", result["error"])

    def test_zip_entries_are_flattened_without_escaping_dest(self):
        payload = _zip_bytes({"../../evil.txt": b"x", "sub/dir/doom_ascii": b"ELF"})
        tui_doom._extract_zip(payload, str(self.dest))
        self.assertTrue((self.dest / "doom_ascii").is_file())
        self.assertTrue((self.dest / "evil.txt").is_file())
        self.assertFalse((self.tmp / "evil.txt").exists())
        self.assertFalse((self.dest.parent.parent / "evil.txt").exists())


class LaunchDoomTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.doom_dir = self.home / ".silent-hub" / "doom"
        self.doom_dir.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _prepare_assets(self, with_wad=True):
        binary = self.doom_dir / "doom_ascii"
        binary.write_bytes(b"bin")
        assets = {"binary": str(binary), "wad": None, "missing": ["wad"], "dir": str(self.doom_dir),
                  "dirs": [str(self.doom_dir)]}
        if with_wad:
            wad = self.doom_dir / "DOOM.WAD"
            wad.write_bytes(b"wad")
            assets["wad"] = str(wad)
            assets["missing"] = []
        return assets

    def _runner(self, result=None, error=None, calls=None):
        def run(argv, *args, **kwargs):
            if calls is not None:
                calls.append(("run", list(argv)))
            if error is not None:
                raise error
            return SimpleNamespace(returncode=0) if result is None else result

        return run

    def test_missing_assets_show_guidance_and_skip_runner(self):
        written = []
        keys = iter(["x"])
        events = []
        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=self._runner(), read_key=lambda timeout=0.5: next(keys),
            write=written.append, env={}, home=str(self.home), which=lambda name: None,
            os_name="posix")
        text = "".join(written)
        self.assertIn("[누락] doom_ascii 실행 파일", text)
        self.assertIn("[누락] WAD 파일", text)
        self.assertIn(tui_doom.DOOM_REPO_URL, text)
        self.assertIn(tui_doom.DOOM_RELEASES_URL, text)
        self.assertIn("소리를 지원하지 않습니다", text)
        self.assertIn("~/.silent-hub/doom/", text)
        self.assertIn("[y] doom_ascii 자동 내려받기", text)
        self.assertIn("[아무 키] silent-hub로 복귀", text)
        self.assertEqual(["resume"], events)  # 안내 화면 뒤에는 화면만 복구한다
        self.assertIn("필요한 파일이 없어", result)

    def test_missing_wad_only_does_not_offer_download(self):
        self._prepare_assets(with_wad=False)
        written = []
        events = []
        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=self._runner(), read_key=lambda timeout=0.5: "x",
            write=written.append, env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        text = "".join(written)
        self.assertIn("[누락] WAD 파일", text)
        self.assertNotIn("[누락] doom_ascii 실행 파일", text)
        self.assertNotIn("[y] doom_ascii 자동 내려받기", text)
        self.assertEqual(["resume"], events)
        self.assertIn("필요한 파일이 없어", result)

    def test_y_key_opts_in_to_download_only_when_binary_missing(self):
        written = []
        events = []
        keys = iter(["Y", "x"])
        download_calls = []

        def fake_download(dest, **kwargs):
            download_calls.append((dest, kwargs))
            (self.doom_dir / "doom_ascii").write_bytes(b"bin")
            (self.doom_dir / "DOOM.WAD").write_bytes(b"wad")
            return {"ok": True, "path": str(self.doom_dir / "doom_ascii"), "error": ""}

        def run(argv, *args, **kwargs):
            events.append(("run", argv))
            return SimpleNamespace(returncode=0)

        with mock.patch.object(tui_doom, "download_doom_ascii", side_effect=fake_download):
            result = tui_doom.launch_doom(
                suspend_terminal=lambda: events.append("suspend"),
                resume_terminal=lambda: events.append("resume"),
                runner=run, read_key=lambda timeout=0.5: next(keys),
                write=written.append, env={}, home=str(self.home), which=lambda name: None,
                os_name="posix", sys_platform="linux", machine="x86_64")
        self.assertEqual(1, len(download_calls))
        self.assertEqual(str(self.doom_dir), download_calls[0][0])
        self.assertEqual("suspend", events[0])
        self.assertEqual("run", events[1][0])
        self.assertEqual("resume", events[2])
        self.assertIn("DOOM 종료", result)

    def test_download_failure_shows_notice_and_returns_to_tui(self):
        written = []
        keys = iter(["y", "x"])
        events = []
        with mock.patch.object(tui_doom, "download_doom_ascii",
                               return_value={"ok": False, "path": None, "error": "boom"}) as download:
            result = tui_doom.launch_doom(
                suspend_terminal=lambda: events.append("suspend"),
                resume_terminal=lambda: events.append("resume"),
                runner=self._runner(), read_key=lambda timeout=0.5: next(keys),
                write=written.append, env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(1, download.call_count)
        text = "".join(written)
        self.assertIn("자동 내려받기 실패: boom", text)
        self.assertIn(tui_doom.DOOM_RELEASES_URL, text)
        self.assertEqual(["resume"], events)
        self.assertIn("필요한 파일이 없어", result)

    def test_other_key_never_downloads(self):
        keys = iter(["n"])
        with mock.patch.object(tui_doom, "download_doom_ascii") as download:
            tui_doom.launch_doom(resume_terminal=lambda: None, runner=self._runner(),
                                 read_key=lambda timeout=0.5: next(keys), write=lambda text: None,
                                 env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        download.assert_not_called()

    def test_ready_assets_run_doom_ascii_with_built_command(self):
        assets = self._prepare_assets()
        env = {tui_doom.ENV_DOOM_SCALING: "5"}
        events = []
        argv_seen = []

        def run(argv, *args, **kwargs):
            events.append("run")
            argv_seen.append(list(argv))
            return SimpleNamespace(returncode=0)

        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=run, read_key=lambda timeout=0.5: "x", write=lambda text: None,
            env=env, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(["suspend", "run", "resume"], events)
        expected = tui_doom.build_doom_command(assets["binary"], assets["wad"], env=env, os_name="posix")
        self.assertEqual(expected, argv_seen[0])
        self.assertEqual([assets["binary"], "-iwad", assets["wad"], "-chars", "block", "-scaling", "5"],
                         argv_seen[0])
        self.assertIn("DOOM 종료", result)

    def test_default_runner_is_subprocess_run(self):
        self._prepare_assets()
        with mock.patch.object(tui_doom.subprocess, "run",
                               return_value=SimpleNamespace(returncode=0)) as run:
            result = tui_doom.launch_doom(
                suspend_terminal=lambda: None, resume_terminal=lambda: None,
                read_key=lambda timeout=0.5: "x", write=lambda text: None,
                env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(1, run.call_count)
        argv = run.call_args[0][0]
        self.assertEqual("doom_ascii", Path(argv[0]).name)
        self.assertEqual(["-iwad", str(self.doom_dir / "DOOM.WAD"), "-chars", "block", "-scaling", "3"],
                         argv[1:])
        self.assertIn("DOOM 종료", result)

    def test_missing_binary_at_run_time_resumes_terminal(self):
        self._prepare_assets()
        events = []
        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=self._runner(error=FileNotFoundError("gone")),
            read_key=lambda timeout=0.5: "x", write=lambda text: None,
            env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(["suspend", "resume"], events)
        self.assertIn("doom_ascii를 실행할 수 없습니다", result)

    def test_keyboard_interrupt_resumes_terminal(self):
        self._prepare_assets()
        events = []
        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=self._runner(error=KeyboardInterrupt()),
            read_key=lambda timeout=0.5: "x", write=lambda text: None,
            env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(["suspend", "resume"], events)
        self.assertIn("DOOM 중단", result)

    def test_nonzero_exit_code_is_reported(self):
        self._prepare_assets()
        events = []
        result = tui_doom.launch_doom(
            suspend_terminal=lambda: events.append("suspend"),
            resume_terminal=lambda: events.append("resume"),
            runner=self._runner(result=SimpleNamespace(returncode=2)),
            read_key=lambda timeout=0.5: "x", write=lambda text: None,
            env={}, home=str(self.home), which=lambda name: None, os_name="posix")
        self.assertEqual(["suspend", "resume"], events)
        self.assertIn("코드 2", result)

    def test_guidance_screen_lists_only_missing_items(self):
        assets = {"binary": "/x/doom_ascii", "wad": None, "missing": ["wad"], "dir": "/x", "dirs": ["/x"]}
        screen = tui_doom.render_guidance_screen(assets)
        self.assertIn("[누락] WAD 파일", screen)
        self.assertNotIn("[누락] doom_ascii", screen)
        self.assertIn("DOOM.WAD → doom2.wad → doom1.wad → freedoom1.wad → freedoom2.wad", screen)


class TuiWiringTest(unittest.TestCase):
    def test_tui_reexports_doom_api(self):
        self.assertIs(tui_doom.IddqdDetector, tui.IddqdDetector)
        self.assertIs(tui_doom.launch_doom, tui.launch_doom)

    def test_detector_is_checked_at_general_command_keys_before_quit(self):
        source = (ROOT / "tui.py").read_text(encoding="utf-8")
        detect_at = source.index("if iddqd.feed(key):")
        quit_at = source.index('if kl == "q" or key == "esc":\n                break')
        self.assertLess(detect_at, quit_at)
        self.assertIn("launch_doom(suspend_terminal=_doom_suspend_terminal", source)
        self.assertIn("resume_terminal=_doom_resume_terminal", source)
        # 검색 입력(filtering)·페이지 분기보다 뒤, 일반 명령 키 자리에서만 부른다
        filtering_at = source.index('if filtering:\n                if key == "esc":')
        page_at = source.index('if page_view:\n                if key == "esc" or kl == "q":')
        self.assertLess(filtering_at, detect_at)
        self.assertLess(page_at, detect_at)
        self.assertEqual(1, source.count("iddqd.feed("))
        self.assertIn("if iddqd.pending:", source)

    def test_terminal_suspend_and_resume_restore_tui_state(self):
        source = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn("def _doom_suspend_terminal():", source)
        self.assertIn("def _doom_resume_terminal():", source)
        resume_block = source[source.index("def _doom_resume_terminal():"):]
        resume_block = resume_block[:resume_block.index("def _poll_status_bg():")]
        self.assertIn("tty.setcbreak", resume_block)
        self.assertIn("\\x1b[?25l", resume_block)
        self.assertIn("differ.reset()", resume_block)


if __name__ == "__main__":
    unittest.main()
