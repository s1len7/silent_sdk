"""scrcpy 연결 스크립트 연결 모드 회귀 테스트.

connect-scrcpy.ps1이 요구된 세 가지 연결 방식을 모두 지원하는지 검사한다.
- 전체 연결: mDNS 무선 폰과 USB 폰을 함께 발견하고 USB가 2대 이상이어도 모두 연다
  (예전 `$usb.Count -eq 1` 분기와 "무선 폰이 없을 때만 USB" 분기를 없앤 회귀 테스트)
- 선택적 다중 연결: -Serial 쉼표 구분 문자열 또는 문자열 배열
- 특정 장비 단일 연결: -Serial + -Name (한 대일 때만 창 제목)
- -ListOnly: 연결·창 없이 JSON 목록 출력
- 이미 scrcpy 창이 떠 있는 폰은 건너뛰기

pwsh가 있는 POSIX 환경에서는 가짜 adb/scrcpy를 PATH에 두고 스크립트를 실제로 실행해
발견·필터·목록 출력 계약을 검증한다. 그 밖의 환경에서는 같은 계약을 스크립트 원문에서
정적으로 검사한다.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
SCRIPT = HUB / "scrcpy" / "connect-scrcpy.ps1"
README = HUB / "scrcpy" / "README.md"

POSIX_PWSH = None if os.name == "nt" else (shutil.which("pwsh") or shutil.which("powershell"))

MDNS_FIXTURE = (
    "List of discovered mdns services\n"
    "adb-W1AAA-11111\t_adb-tls-connect._tcp\t192.168.0.11:37001\n"
    "adb-W2BBB-22222\t_adb-tls-connect._tcp\t192.168.0.12:37002\n"
    "adb-W2BBB-22222\t_adb-tls-pairing._tcp\t192.168.0.12:37003\n"
)
DEVICES_FIXTURE = (
    "List of devices attached\n"
    "U3CCC\tdevice\n"
    "U4DDD\tdevice\n"
    "adb-W1AAA-11111._adb-tls-connect._tcp\tdevice\n"
)


def read_script():
    return SCRIPT.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


class StaticContractTests(unittest.TestCase):
    def setUp(self):
        self.script = read_script()

    def test_all_mode_combines_wireless_and_usb(self):
        self.assertIn("$discovered = @($wirelessTargets + $usbTargets)", self.script)
        self.assertIn("Kind = 'wireless'", self.script)
        self.assertIn("Kind = 'usb'", self.script)
        # 예전 버그: 무선이 없을 때만 USB를 찾았고, USB가 정확히 1대일 때만 이어갔다.
        self.assertNotIn("$usb.Count -eq 1", self.script)
        self.assertNotIn("# No wireless phone: fall back to an attached USB device", self.script)
        self.assertNotIn("$usb[", self.script)

    def test_usb_devices_are_not_limited_to_one(self):
        self.assertIn("$usbTargets = @()", self.script)
        self.assertIn("foreach ($device in @(Get-AdbDeviceList))", self.script)
        self.assertNotRegex(self.script, r"\$usbTargets\.Count\s*-eq\s*1")

    def test_serial_accepts_comma_string_or_string_array(self):
        self.assertIn("[string[]]$Serial", self.script)
        self.assertIn("-split ','", self.script)
        self.assertIn("$trimmed = $part.Trim()", self.script)
        self.assertIn('-like "*$pattern*"', self.script)

    def test_serial_filter_covers_wireless_and_usb_together(self):
        self.assertIn("foreach ($candidate in $discovered)", self.script)
        self.assertIn("$targets = @($matched)", self.script)

    def test_single_mode_name_applies_only_to_one_target(self):
        self.assertIn("$Name -and $targets.Count -eq 1", self.script)

    def test_list_only_prints_json_before_any_window(self):
        self.assertIn("[switch]$ListOnly", self.script)
        self.assertIn("ConvertTo-Json -InputObject @($listed) -Depth 4", self.script)
        self.assertIn("Write-Output '[]'", self.script)
        self.assertLess(
            self.script.index("if ($ListOnly)"),
            self.script.index("Start-Process -FilePath $scrcpy"),
        )
        # 목록 조회는 scrcpy 없이 adb만 있으면 된다.
        self.assertIn("-not $ListOnly -and -not $scrcpy", self.script)

    def test_duplicate_window_is_skipped(self):
        self.assertIn("Get-CimInstance Win32_Process -Filter \"Name='scrcpy.exe'\"", self.script)
        self.assertIn("function Get-ScrcpyProcess", self.script)
        self.assertIn('-like "*$candidate*"', self.script)
        self.assertIn("is already running (pid $($running[0].ProcessId)), skipped", self.script)

    def test_old_android_falls_back_to_sdk_input_and_no_audio(self):
        self.assertIn("ro.build.version.sdk", self.script)
        self.assertIn("[int]::TryParse($sdkText, [ref]$sdk)", self.script)
        self.assertIn("$sdk -lt 29", self.script)
        self.assertIn("$sdk -lt 30", self.script)
        self.assertIn("$inputArgs = ' --keyboard=sdk --mouse=sdk'", self.script)
        self.assertIn("$inputArgs = ' --keyboard=uhid'", self.script)
        self.assertIn("$inputArgs += ' --no-audio'", self.script)
        self.assertIn("scrcpyRunning = ($running.Count -gt 0)", self.script)

    def test_wireless_phone_listed_by_ip_port_is_recognized_and_used(self):
        self.assertIn("function Find-AdbDeviceSerial([string]$Target, [string]$Alternate = '')",
                      self.script)
        self.assertIn("$alternate = if ($target.Kind -eq 'usb') { '' } else { $target.Address }",
                      self.script)
        self.assertIn("$adbTarget = $connectedSerial", self.script)
        self.assertIn("Find-AdbDeviceSerial -Target $adbTarget -Alternate $alternate", self.script)

    def test_failure_summary_is_written_plain_before_throw(self):
        self.assertIn("[Console]::Error.WriteLine($summary)", self.script)
        self.assertLess(
            self.script.index("[Console]::Error.WriteLine($summary)"),
            self.script.index("throw $summary"),
        )

    def test_readme_documents_all_modes_and_list_only(self):
        readme = README.read_text(encoding="utf-8")
        for needle in (
            "-ListOnly",
            "-Serial R3KL,R5CM",
            "-Serial @('R3KL', 'R5CM')",
            "-Serial R3KL -Name",
        ):
            self.assertIn(needle, readme)


@unittest.skipUnless(POSIX_PWSH, "pwsh on POSIX is needed to run connect-scrcpy.ps1 with a fake adb")
class ListOnlyBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-connect-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin_dir = self.tmp / "bin"
        self.bin_dir.mkdir()
        self.calls = self.tmp / "calls.txt"
        self.mdns = self.tmp / "mdns.txt"
        self.devices = self.tmp / "devices.txt"
        self.make_fake_tool("adb", (
            '#!/bin/sh\n'
            'case "$1" in\n'
            '  mdns) cat "$FAKE_ADB_MDNS"; exit 0 ;;\n'
            '  devices) cat "$FAKE_ADB_DEVICES"; exit 0 ;;\n'
            'esac\n'
            'printf "%s\\n" "$*" >> "$FAKE_ADB_CALLS"\n'
            "exit 0\n"
        ))
        self.make_fake_tool("scrcpy", "#!/bin/sh\nexit 0\n")
        self.write_fixture()

    def make_fake_tool(self, name, body):
        path = self.bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def write_fixture(self, mdns=MDNS_FIXTURE, devices=DEVICES_FIXTURE):
        self.mdns.write_text(mdns, encoding="utf-8")
        self.devices.write_text(devices, encoding="utf-8")

    def run_script(self, *args, command=None):
        env = os.environ.copy()
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["FAKE_ADB_MDNS"] = str(self.mdns)
        env["FAKE_ADB_DEVICES"] = str(self.devices)
        env["FAKE_ADB_CALLS"] = str(self.calls)
        env["POWERSHELL_TELEMETRY_OPTOUT"] = "1"
        env["POWERSHELL_UPDATECHECK"] = "Off"
        if command is not None:
            argv = [POSIX_PWSH, "-NoProfile", "-NonInteractive", "-Command", command]
        else:
            argv = [POSIX_PWSH, "-NoProfile", "-NonInteractive", "-File", str(SCRIPT), *args]
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=120)

    def listed(self, *args, command=None):
        proc = self.run_script(*args, command=command)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertIsInstance(rows, list)
        return rows

    def test_all_lists_wireless_and_usb_together(self):
        rows = {row["serial"]: row for row in self.listed("-ListOnly")}
        self.assertEqual(
            set(rows),
            {"adb-W1AAA-11111", "adb-W2BBB-22222", "U3CCC", "U4DDD"},
        )
        self.assertEqual(rows["adb-W1AAA-11111"]["kind"], "wireless")
        self.assertEqual(rows["adb-W1AAA-11111"]["adbTarget"], "adb-W1AAA-11111._adb-tls-connect._tcp")
        self.assertEqual(rows["adb-W2BBB-22222"]["kind"], "wireless")
        self.assertEqual(rows["U3CCC"]["kind"], "usb")
        self.assertEqual(rows["U3CCC"]["adbTarget"], "U3CCC")
        # pairing 서비스는 연결 대상이 아니고, 이미 adb에 붙은 무선 폰만 connected다.
        self.assertTrue(rows["adb-W1AAA-11111"]["connected"])
        self.assertFalse(rows["adb-W2BBB-22222"]["connected"])
        self.assertTrue(rows["U3CCC"]["connected"])
        # -ListOnly는 연결하거나 창을 띄우지 않는다.
        self.assertFalse(self.calls.exists())

    def test_comma_separated_serial_selects_every_match(self):
        rows = self.listed("-ListOnly", "-Serial", "W2BBB,U4DDD")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W2BBB-22222", "U4DDD"})

    def test_comma_serial_trims_spaces_around_each_substring(self):
        rows = self.listed("-ListOnly", "-Serial", " W2BBB , U4DDD ")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W2BBB-22222", "U4DDD"})

    def test_string_array_serial_selects_every_match(self):
        command = "& '" + SCRIPT.as_posix() + "' -ListOnly -Serial @('W1AAA','U3CCC')"
        rows = self.listed(command=command)
        self.assertEqual({row["serial"] for row in rows}, {"adb-W1AAA-11111", "U3CCC"})

    def test_single_wireless_serial_selects_one_phone(self):
        rows = self.listed("-ListOnly", "-Serial", "W2BBB")
        self.assertEqual([row["serial"] for row in rows], ["adb-W2BBB-22222"])

    def test_single_usb_serial_is_not_hidden_by_wireless_phones(self):
        rows = self.listed("-ListOnly", "-Serial", "U3CCC")
        self.assertEqual([(row["kind"], row["serial"]) for row in rows], [("usb", "U3CCC")])

    def test_multiple_usb_phones_without_wireless_are_all_listed(self):
        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\nU3CCC\tdevice\nU4DDD\tdevice\n",
        )
        rows = self.listed("-ListOnly")
        self.assertEqual({row["serial"] for row in rows}, {"U3CCC", "U4DDD"})

    def test_duplicate_services_and_usb_duplicates_are_deduplicated(self):
        self.write_fixture(
            mdns=(
                "List of discovered mdns services\n"
                "adb-W9ZZZ-99999\t_adb-tls-connect._tcp\t192.168.0.19:37009\n"
                "adb-W9ZZZ-99999\t_adb-tls-connect._tcp\t192.168.0.19:37010\n"
            ),
            devices="List of devices attached\nW9ZZZ\tdevice\n",
        )
        rows = self.listed("-ListOnly")
        self.assertEqual([(row["kind"], row["serial"]) for row in rows], [("wireless", "adb-W9ZZZ-99999")])

        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\nU3CCC\tdevice\nU3CCC\tdevice\n",
        )
        rows = self.listed("-ListOnly")
        self.assertEqual([row["serial"] for row in rows], ["U3CCC"])

    def test_no_serial_match_lists_empty(self):
        proc = self.run_script("-ListOnly", "-Serial", "NOPE")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [])

    def test_wireless_phone_listed_by_ip_port_is_reported_connected(self):
        self.write_fixture(devices="List of devices attached\n192.168.0.12:37002\tdevice\n")
        rows = {row["serial"]: row for row in self.listed("-ListOnly")}
        self.assertTrue(rows["adb-W2BBB-22222"]["connected"])
        self.assertIn("scrcpyRunning", rows["adb-W2BBB-22222"])
        self.assertFalse(rows["adb-W2BBB-22222"]["scrcpyRunning"])

    def test_connect_mode_reports_detected_phones_when_serial_matches_none(self):
        proc = self.run_script("-Serial", "NOPE")
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("No phone matched -Serial NOPE", output)
        self.assertIn("adb-W1AAA-11111", output)

    def test_connect_mode_throws_no_phone_found_when_nothing_is_detected(self):
        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\n",
        )
        proc = self.run_script()
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("No phone found", output)


if __name__ == "__main__":
    unittest.main()
