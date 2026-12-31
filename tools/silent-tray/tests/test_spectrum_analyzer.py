"""Nexus 스펙트럼 애널라이저·음성 반응 오브 단위 테스트.

- core.write_voice_level / read_voice_level: 클램프·원자적 JSON·만료·파손 안전성
- core.resolve_voice_energy: live 우선, IDLE 무음(0.0), LISTENING/PROCESSING/SPEAKING 활성 파형
- tui.render_spectrum_bars: 폭·높이(1~3줄)·빈 값·무음 빈 출력·좌우 가운데 정렬·레인보우 ANSI·테마 팔레트·오버플로 0건
- tui.render_nexus_frame: voice_level=0.0 vs 1.0 오브 밝기·크기·스펙트럼 차이, SYS/채팅 비겹침
- 터미널·웹 1:1 연결(run_tui·web/tui_page.py)과 README 반영
"""
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

SAMPLE_SYS = {
    "cpu_pct": 42.3, "ram_pct": 71.0, "ram_used_gb": 11.4, "ram_total_gb": 16.0,
    "disk_pct": 38.0, "disk_used_gb": 190.0, "disk_total_gb": 500.0,
    "uptime_s": 3 * 86400 + 4 * 3600 + 5 * 60, "source": "psutil",
}


def plain(text):
    return tui.ANSI_RE.sub("", text)


def rgb_tuples(text):
    out = []
    for match in re.finditer(r"38;2;(\d+);(\d+);(\d+)m", text):
        out.append(tuple(int(x) for x in match.groups()))
    return out


class VoiceLevelCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray_dir = self.root / "tools" / "silent-tray"
        self.tray_dir.mkdir(parents=True)
        self.path = self.root / "tmp" / "voice-level.json"

    def test_path_defaults_to_repo_tmp_voice_level_json(self):
        path = core.voice_level_path()
        self.assertIsInstance(path, Path)
        self.assertEqual(path.name, "voice-level.json")
        self.assertEqual(path.parent.name, "tmp")
        self.assertNotIn("..", path.parts)
        self.assertEqual(str(path), os.path.normpath(str(path)))

    def test_write_and_read_roundtrip_clamps_values(self):
        core.write_voice_level(0.8, bands=[0.1, 0.5, 0.9], base_dir=str(self.tray_dir))
        self.assertTrue(self.path.is_file())
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(set(raw.keys()), {"ts", "level", "bands"})
        self.assertAlmostEqual(raw["level"], 0.8)
        self.assertEqual(len(raw["bands"]), 3)
        data = core.read_voice_level(base_dir=str(self.tray_dir))
        self.assertIsNotNone(data)
        self.assertAlmostEqual(data["level"], 0.8)
        self.assertEqual(data["bands"], [0.1, 0.5, 0.9])
        self.assertLessEqual(abs(data["ts"] - time.time()), 5.0)

        # 범위 밖 값은 0.0~1.0으로 클램프
        core.write_voice_level(5.0, bands=[-1.0, 2.5, 0.4], base_dir=str(self.tray_dir))
        data = core.read_voice_level(base_dir=str(self.tray_dir))
        self.assertEqual(data["level"], 1.0)
        self.assertEqual(data["bands"], [0.0, 1.0, 0.4])
        core.write_voice_level(-3.0, base_dir=str(self.tray_dir))
        data = core.read_voice_level(base_dir=str(self.tray_dir))
        self.assertEqual(data["level"], 0.0)
        self.assertEqual(data["bands"], [])

    def test_write_rejects_non_numeric_values(self):
        for bad in ("loud", None, float("nan"), True):
            with self.assertRaises(ValueError):
                core.write_voice_level(bad, base_dir=str(self.tray_dir))
        with self.assertRaises(ValueError):
            core.write_voice_level(0.5, bands=["x"], base_dir=str(self.tray_dir))
        with self.assertRaises(ValueError):
            core.write_voice_level(0.5, bands="abc", base_dir=str(self.tray_dir))

    def test_read_missing_stale_and_corrupt_returns_none(self):
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))

        core.write_voice_level(0.7, base_dir=str(self.tray_dir))
        self.assertIsNotNone(core.read_voice_level(max_age=2.0, base_dir=str(self.tray_dir)))

        # 내용 ts가 오래되면 만료
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        raw["ts"] = time.time() - 10.0
        self.path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertIsNone(core.read_voice_level(max_age=2.0, base_dir=str(self.tray_dir)))

        # 파일 mtime이 오래돼도 만료
        core.write_voice_level(0.7, base_dir=str(self.tray_dir))
        old = time.time() - 10.0
        os.utime(self.path, (old, old))
        self.assertIsNone(core.read_voice_level(max_age=2.0, base_dir=str(self.tray_dir)))

        # 파손된 JSON·형식 오류
        self.path.write_text("{broken json", encoding="utf-8")
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))
        self.path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))
        self.path.write_text(json.dumps({"ts": time.time(), "level": "loud"}), encoding="utf-8")
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))
        self.path.write_text(json.dumps({"ts": time.time(), "level": 0.4, "bands": ["x"]}),
                             encoding="utf-8")
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))

        self.path.unlink()
        self.assertIsNone(core.read_voice_level(base_dir=str(self.tray_dir)))


class ResolveVoiceEnergyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray_dir = self.root / "tools" / "silent-tray"
        self.tray_dir.mkdir(parents=True)

    def test_live_measurement_wins_and_resamples_bands(self):
        core.write_voice_level(0.85, bands=[0.2, 0.9], base_dir=str(self.tray_dir))
        level, bands, source = core.resolve_voice_energy(
            "IDLE", 0, num_bars=8, base_dir=str(self.tray_dir))
        self.assertEqual(source, "live")
        self.assertAlmostEqual(level, 0.85)
        self.assertEqual(len(bands), 8)
        self.assertAlmostEqual(bands[0], 0.2)
        self.assertAlmostEqual(bands[-1], 0.9)
        self.assertTrue(all(0.0 <= b <= 1.0 for b in bands))

    def test_live_level_without_bands_still_returns_num_bars(self):
        core.write_voice_level(0.6, base_dir=str(self.tray_dir))
        level, bands, source = core.resolve_voice_energy(
            "LISTENING", 3, num_bars=12, base_dir=str(self.tray_dir))
        self.assertEqual(source, "live")
        self.assertAlmostEqual(level, 0.6)
        self.assertEqual(len(bands), 12)
        self.assertTrue(all(0.0 <= b <= 1.0 for b in bands))

    def test_live_zero_level_stays_zero(self):
        core.write_voice_level(0.0, bands=[0.0, 0.0], base_dir=str(self.tray_dir))
        level, bands, source = core.resolve_voice_energy(
            "SPEAKING", 5, num_bars=8, base_dir=str(self.tray_dir))
        self.assertEqual(source, "live")
        self.assertEqual(level, 0.0)
        self.assertEqual(bands, [0.0] * 8)
        core.write_voice_level(0.0, base_dir=str(self.tray_dir))
        level, bands, source = core.resolve_voice_energy(
            "LISTENING", 5, num_bars=6, base_dir=str(self.tray_dir))
        self.assertEqual(source, "live")
        self.assertEqual(level, 0.0)
        self.assertEqual(bands, [0.0] * 6)

    def test_idle_simulated_is_silent_zero(self):
        for frame in range(0, 25):
            level, bands, source = core.resolve_voice_energy(
                "IDLE", frame, num_bars=16, base_dir=str(self.tray_dir))
            self.assertEqual(source, "simulated")
            self.assertEqual(level, 0.0)
            self.assertEqual(bands, [0.0] * 16)
            self.assertEqual(core.resolve_voice_energy(
                "IDLE", frame, num_bars=16, base_dir=str(self.tray_dir)),
                (level, bands, source))

    def test_active_states_simulate_lively_deterministic_wave(self):
        for state in ("LISTENING", "PROCESSING", "SPEAKING"):
            levels = []
            for frame in range(0, 8):
                level, bands, source = core.resolve_voice_energy(
                    state, frame, num_bars=16, base_dir=str(self.tray_dir))
                self.assertEqual(source, "simulated", state)
                self.assertEqual(len(bands), 16, state)
                self.assertGreater(level, 0.05, (state, frame))
                self.assertTrue(all(0.0 <= b <= 1.0 for b in bands), (state, frame))
                self.assertGreater(max(bands), 0.05, (state, frame))
                levels.append(level)
            self.assertGreater(max(levels) - min(levels), 0.0001, state)

    def test_stale_live_file_falls_back_to_simulated(self):
        core.write_voice_level(0.99, base_dir=str(self.tray_dir))
        raw = json.loads(core.voice_level_path(str(self.tray_dir)).read_text(encoding="utf-8"))
        raw["ts"] = time.time() - 30.0
        core.voice_level_path(str(self.tray_dir)).write_text(json.dumps(raw), encoding="utf-8")
        level, bands, source = core.resolve_voice_energy(
            "IDLE", 1, num_bars=8, base_dir=str(self.tray_dir))
        self.assertEqual(source, "simulated")
        self.assertEqual(level, 0.0)
        self.assertEqual(bands, [0.0] * 8)


class RenderSpectrumBarsTest(unittest.TestCase):
    def test_spectrum_glyph_constant(self):
        self.assertEqual(tui.SPECTRUM_GLYPHS, " ▁▂▃▄▅▆▇█")

    def test_empty_and_zero_size_inputs_are_safe(self):
        self.assertEqual(tui.render_spectrum_bars([], 40, 2), "")
        self.assertEqual(tui.render_spectrum_bars([0.5, 0.6], 0, 2), "")
        self.assertEqual(tui.render_spectrum_bars([0.5, 0.6], 40, 0), "")

    def test_fits_width_height_without_overflow(self):
        bands = [i / 15.0 for i in range(16)]
        for width in (8, 16, 24, 36, 40, 60, 78, 120):
            for height in (1, 2, 3):
                out = tui.render_spectrum_bars(bands, width, height)
                rows = out.split("\n")
                self.assertEqual(len(rows), height, (width, height))
                for row in rows:
                    self.assertLessEqual(tui._disp_width(plain(row)), width, (width, height))
                    self.assertLessEqual(tui._disp_width(plain(row)), width)
                    # 값이 있으면 각 줄에 막대 글리프가 들어간다
                    self.assertTrue(all(ch in tui.SPECTRUM_GLYPHS for ch in plain(row)))

    def test_zero_bands_render_nothing(self):
        self.assertEqual(tui.render_spectrum_bars([0.0] * 8, 30, 2), "")
        self.assertEqual(tui.render_spectrum_bars([-0.2, 0.0], 30, 2), "")
        self.assertEqual(tui.render_spectrum_bars([0.0] * 16, 60, 1), "")

    def test_bars_are_centered_horizontally(self):
        out = tui.render_spectrum_bars([0.9] * 3, 40, 1)
        row = plain(out)
        # 대역이 적어도 폭 전체로 보간하므로 막대 20 + 간격 19 = 39칸
        self.assertEqual(tui._disp_width(row.strip()), 39)
        left = len(row) - len(row.lstrip(" "))
        self.assertEqual(left, (40 - 39) // 2)
        self.assertTrue(row.strip().startswith("▇"))
        # 폭을 꽉 채울 때도 오버플로 없이 시작 열이 왼쪽 정렬 기준과 같다
        wide = tui.render_spectrum_bars([0.9] * 16, 60, 1)
        wrow = plain(wide)
        self.assertEqual(tui._disp_width(wrow.strip()), 59)
        self.assertEqual(len(wrow) - len(wrow.lstrip(" ")), (60 - 59) // 2)
        self.assertLessEqual(tui._disp_width(wrow), 60)

    def test_rainbow_gradient_uses_multiple_ansi_colors(self):
        out = tui.render_spectrum_bars([0.9] * 16, 60, 2, rainbow=True)
        self.assertIn("\x1b[38;2;", out)
        colors = rgb_tuples(out)
        self.assertGreater(len(set(colors)), 4)
        self.assertIn("█", plain(out))
        # 기본값은 레인보우가 아니라 현재 테마 팔레트 색을 따른다
        default = tui.render_spectrum_bars([0.9] * 16, 60, 2)
        palette_cols = set(core.THEMES["crt-green"]["orb_shades"])
        self.assertTrue(set(rgb_tuples(default)) <= palette_cols)
        self.assertFalse(set(colors) <= palette_cols)

    def test_palette_mode_stays_within_theme_colors(self):
        palette = core.THEMES["ega"]
        out = tui.render_spectrum_bars([0.9] * 16, 60, 2, palette=palette, rainbow=False)
        self.assertIn("\x1b[38;2;", out)
        self.assertTrue(set(rgb_tuples(out)) <= set(core.EGA_16))
        # 제한 팔레트 테마는 기본값에서도 팔레트 색만 쓴다
        auto = tui.render_spectrum_bars([0.9] * 16, 60, 2, palette=palette)
        self.assertTrue(set(rgb_tuples(auto)) <= set(core.EGA_16))
        # 모든 테마가 기본적으로 테마 팔레트 추종(spectrumRainbow=False)
        for name in core.THEME_NAMES:
            self.assertIs(core.THEMES[name].get("spectrumRainbow"), False, name)


class RenderNexusVoiceReactiveTest(unittest.TestCase):
    def test_orb_brightness_and_size_grow_with_voice_level(self):
        dim = tui.render_screensaver_frame(width=90, height=30, frame_no=5, color=True,
                                            show_rain=False, show_orb=True, voice_level=0.0)
        bright = tui.render_screensaver_frame(width=90, height=30, frame_no=5, color=True,
                                               show_rain=False, show_orb=True, voice_level=1.0)
        self.assertNotEqual(dim, bright)
        core_re = re.compile(r"\x1b\[(?:1;)?38;2;(\d+);(\d+);(\d+)m([@*])")
        dim_core = [tuple(int(x) for x in m[:3]) for m in core_re.findall(dim)]
        bright_core = [tuple(int(x) for x in m[:3]) for m in core_re.findall(bright)]
        self.assertTrue(dim_core and bright_core)
        self.assertGreater(sum(bright_core[0]), sum(dim_core[0]))

        def orb_cells(frame):
            return sum(1 for line in plain(frame).split("\n") for ch in line if ch not in " ")

        # 코어레인을 꺼도 시계·힌트는 같고, 밝은 쪽 오브가 더 크다
        self.assertGreater(orb_cells(bright), orb_cells(dim))

    def test_silent_zero_level_keeps_original_orb_brightness_and_size(self):
        kw = dict(width=90, height=30, frame_no=5, color=True, show_rain=False, show_orb=True)
        zero = tui.render_screensaver_frame(voice_level=0.0, **kw)
        none = tui.render_screensaver_frame(voice_level=None, **kw)
        bright = tui.render_screensaver_frame(voice_level=1.0, **kw)
        core_re = re.compile(r"\x1b\[(?:1;)?38;2;(\d+);(\d+);(\d+)m([@*])")
        zc = [tuple(int(x) for x in m[:3]) for m in core_re.findall(zero)]
        nc = [tuple(int(x) for x in m[:3]) for m in core_re.findall(none)]
        bc = [tuple(int(x) for x in m[:3]) for m in core_re.findall(bright)]
        self.assertTrue(zc and nc and bc)
        self.assertEqual(zc, nc)  # 0.0과 미지정 모두 원래 밝기·크기 유지
        self.assertGreater(sum(bc[0]), sum(zc[0]))
        cells = lambda f: sum(1 for line in plain(f).split("\n") for ch in line if ch not in " ")
        self.assertGreater(cells(bright), cells(zero))

    def test_nexus_frame_differs_for_level_0_vs_1_and_shows_spectrum(self):
        kw = dict(width=78, height=24, frame_no=3, color=False, chat_log=["hi"],
                  show_rain=False, sys_info=SAMPLE_SYS)
        low = tui.render_nexus_frame(voice_level=0.0, **kw)
        high = tui.render_nexus_frame(voice_level=1.0, voice_bands=[0.95] * 16, **kw)
        self.assertNotEqual(low, high)
        spec_lay = tui.nexus_spectrum_layout(78, 24, sys_info=SAMPLE_SYS)
        self.assertIsNotNone(spec_lay)
        low_rows = "\n".join(plain(low).split("\n")[r] for r in spec_lay["rows"])
        high_rows = "\n".join(plain(high).split("\n")[r] for r in spec_lay["rows"])
        self.assertIn("█", high_rows)
        self.assertFalse(any(ch in "▁▂▃▄▅▆▇█" for ch in low_rows))

    def test_idle_without_live_measurement_shows_no_spectrum(self):
        kw = dict(width=78, height=24, frame_no=3, color=False, chat_log=["hi"],
                  show_rain=False, sys_info=SAMPLE_SYS, voice_state="IDLE")
        with mock.patch.object(core, "read_voice_level", return_value=None):
            idle = tui.render_nexus_frame(**kw)
        spec_lay = tui.nexus_spectrum_layout(78, 24, sys_info=SAMPLE_SYS)
        self.assertIsNotNone(spec_lay)
        idle_rows = "\n".join(plain(idle).split("\n")[r] for r in spec_lay["rows"])
        self.assertFalse(any(ch in "▁▂▃▄▅▆▇█" for ch in idle_rows))

    def test_spectrum_row_is_centered_in_its_area(self):
        kw = dict(width=78, height=24, frame_no=3, color=False, chat_log=["hi"],
                  show_rain=False, sys_info=SAMPLE_SYS, voice_state="IDLE")
        frame = tui.render_nexus_frame(voice_level=1.0, voice_bands=[0.9] * 16, **kw)
        spec_lay = tui.nexus_spectrum_layout(78, 24, sys_info=SAMPLE_SYS)
        lines = plain(frame).split("\n")
        for r in spec_lay["rows"]:
            row = lines[r][spec_lay["col"]:spec_lay["col"] + spec_lay["width"]]
            left = len(row) - len(row.lstrip(" "))
            right = len(row) - len(row.rstrip(" "))
            self.assertGreater(tui._disp_width(row.strip()), 0)
            self.assertLessEqual(abs(left - right), 1)
            self.assertEqual(tui._disp_width(row), spec_lay["width"])

    def test_spectrum_never_overlaps_chat_or_sys(self):
        sizes = [(36, 12), (60, 18), (72, 24), (78, 24), (100, 30), (200, 60)]
        for w, h in sizes:
            for minimized in (False, True):
                for sys_minimized in (False, True):
                    with self.subTest(w=w, h=h, minimized=minimized, sys_minimized=sys_minimized):
                        frame = tui.render_nexus_frame(
                            width=w, height=h, frame_no=2, color=False, chat_log=["hi"],
                            chat_input="x", minimized=minimized,
                            sys_info=SAMPLE_SYS, sys_minimized=sys_minimized,
                            voice_level=1.0, voice_bands=[0.8] * 16)
                        lines = plain(frame).split("\n")
                        chat = tui.nexus_chat_layout(w, h, minimized)
                        self.assertEqual(len(lines), h)
                        for line in lines:
                            self.assertLessEqual(tui._disp_width(line), w)
                        # 채팅 패널 첫 줄(제목줄/최소화 바)은 그대로 완전한 박스다
                        self.assertTrue(lines[chat["vui_h"]].startswith("┌"))
                        self.assertTrue(lines[chat["vui_h"]].endswith("┐"))
                        spec_lay = tui.nexus_spectrum_layout(
                            w, h, minimized=minimized, sys_info=SAMPLE_SYS,
                            sys_minimized=sys_minimized)
                        if spec_lay is None:
                            continue
                        for r in spec_lay["rows"]:
                            self.assertLess(r, chat["vui_h"])
                        slay = tui.nexus_sys_layout(w, h, minimized, sys_minimized)
                        overlaps = (
                            spec_lay["row"] < slay["row"] + slay["h"]
                            and spec_lay["row"] + spec_lay["height"] > slay["row"]
                            and spec_lay["col"] < slay["col"] + slay["w"]
                            and spec_lay["col"] + spec_lay["width"] > slay["col"]
                        )
                        self.assertFalse(overlaps, (w, h, minimized, sys_minimized))
                        # SYS 패널 내용도 온전히 남는다
                        text = "\n".join(lines)
                        if not sys_minimized:
                            self.assertIn("CPU", text)
                        self.assertIn("[□]" if sys_minimized else "[_]", text)

    def test_small_height_reduces_to_one_row_and_avoids_clock_and_chat(self):
        # vui_h가 12 미만이면 1줄, 12 이상이면 2줄
        lay = tui.nexus_spectrum_layout(78, 12)
        self.assertEqual(lay["height"], 1)
        chat = tui.nexus_chat_layout(78, 12)
        self.assertTrue(all(1 <= r < chat["vui_h"] - 1 for r in lay["rows"]))
        self.assertEqual(tui.nexus_spectrum_layout(36, 12)["height"], 1)
        self.assertEqual(tui.nexus_spectrum_layout(78, 24)["height"], 2)

    def test_ega_theme_keeps_palette_colors_and_default_follows_theme(self):
        ega = tui.render_nexus_frame(width=90, height=24, frame_no=5, color=True,
                                     chat_log=["hi"], voice_level=1.0,
                                     voice_bands=[0.9] * 16, theme="ega")
        self.assertTrue(set(rgb_tuples(ega)) <= set(core.EGA_16))
        default = tui.render_nexus_frame(width=90, height=24, frame_no=5, color=True,
                                         chat_log=["hi"], voice_level=1.0,
                                         voice_bands=[0.9] * 16, theme="crt-green")
        cols = set(rgb_tuples(default))
        palette_cols = set(core.THEMES["crt-green"]["orb_shades"])
        self.assertTrue(cols & palette_cols, cols)


class SpectrumWiringAndDocsTest(unittest.TestCase):
    def test_tui_and_web_share_resolve_voice_energy(self):
        tui_src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn("core.resolve_voice_energy(", tui_src)
        self.assertIn("voice_level=voice_level, voice_bands=voice_bands", tui_src)
        page_src = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("core.resolve_voice_energy(state, frame_no)", page_src)
        self.assertIn("voice_level=voice_level, voice_bands=voice_bands", page_src)
        # 웹도 터미널과 같은 렌더 결과를 낸다
        with tempfile.TemporaryDirectory() as tmp:
            tray = Path(tmp) / "tools" / "silent-tray"
            tray.mkdir(parents=True)
            with mock.patch.object(core, "HERE", str(tray)):
                ansi = tui_page.render("nexus", 0, 78, 24, "LISTENING", True)
        self.assertIn("\x1b[", ansi)
        self.assertTrue(any(ch in plain(ansi) for ch in "▁▂▃▄▅▆▇█"))

    def test_readme_documents_spectrum_and_voice_reactive_orb(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("write_voice_level", "read_voice_level", "live", "simulated",
                       "▁▂▃▄▅▆▇█", "레인보우 그라데이션", "voice-level.json",
                       "resolve_voice_energy", "render_spectrum_bars",
                       "render_nexus_frame"):
            self.assertIn(needle, readme)


if __name__ == "__main__":
    unittest.main()
