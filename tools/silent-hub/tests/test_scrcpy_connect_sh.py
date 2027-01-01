"""connect-scrcpy.sh (macOS/Linux) 회귀 테스트.

connect-scrcpy.ps1과 같은 계약을 connect-scrcpy.sh가 지키는지 검사한다.
- 전체 연결: 무선 mDNS 폰과 USB 폰을 함께 발견하고 USB가 2대 이상이어도 모두 연다
- 선택적 다중 연결: --serial 쉼표 구분 값 또는 반복 지정
- 특정 장비 단일 선택: --serial + --name (한 대일 때만 창 제목)
- --list: 연결·창 없이 JSON 배열 출력 (connect-scrcpy.ps1 -ListOnly와 같은 키/값)
- 중복 서비스·USB 중복·mDNS+USB 중복 정리
- 이미 scrcpy가 실행 중인 폰은 건너뛰기
- 페어링: 대화형 터미널에서 코드 입력, 비대화형이면 안내 메시지로 실패

bash가 있는 POSIX 환경에서는 가짜 adb/scrcpy/ps를 PATH에 두고 스크립트를 실제로
실행해 검증한다. 그 밖의 환경에서도 같은 계약을 스크립트 원문에서 정적으로 검사한다.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

try:
    import pty
except ImportError:  # Windows
    pty = None

HUB = Path(__file__).resolve().parents[1]
SCRIPT = HUB / "scrcpy" / "connect-scrcpy.sh"
README = HUB / "scrcpy" / "README.md"
TESTS_README = HUB / "tests" / "README.md"

POSIX_BASH = None if os.name == "nt" else shutil.which("bash")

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

FAKE_ADB = r"""#!/bin/sh
{
    printf 'CALL'
    for arg in "$@"; do
        printf '\t%s' "$arg"
    done
    printf '\n'
} >> "$FAKE_ADB_CALLS"

case "$1" in
  mdns)
    cat "$FAKE_ADB_MDNS"
    exit 0
    ;;
  devices)
    cat "$FAKE_ADB_DEVICES"
    if [ -f "$FAKE_ADB_CONNECTED" ]; then
        cat "$FAKE_ADB_CONNECTED"
    fi
    exit 0
    ;;
  connect)
    addr=$2
    paired=1
    if [ "${FAKE_ADB_AUTO_CONNECT:-1}" != "1" ] && [ ! -f "$FAKE_ADB_PAIRED" ]; then
        paired=0
    fi
    if [ "$paired" = "1" ]; then
        guid=$(awk -v a="$addr" '$2 == "_adb-tls-connect._tcp" && $3 == a { print $1; exit }' "$FAKE_ADB_MDNS")
        if [ -n "$guid" ]; then
            printf '%s._adb-tls-connect._tcp\tdevice\n' "$guid" >> "$FAKE_ADB_CONNECTED"
        fi
    fi
    exit 0
    ;;
  pair)
    paddr=$2
    pcode=$3
    if [ "$pcode" = "${FAKE_ADB_PAIR_CODE:-}" ]; then
        : > "$FAKE_ADB_PAIRED"
        printf 'Successfully paired to %s [guid=adb-test]\n' "$paddr"
        exit 0
    fi
    printf 'Failed: Wrong password or connection was dropped.\n'
    exit 1
    ;;
  -s)
    if [ "$3" = "shell" ] && [ "$4" = "getprop" ] && [ "$5" = "ro.product.model" ]; then
        printf '%s\n' "${FAKE_ADB_MODEL:-Pixel 7}"
    fi
    if [ "$3" = "shell" ] && [ "$4" = "getprop" ] && [ "$5" = "ro.build.version.sdk" ]; then
        if [ -n "${FAKE_ADB_SDK:-}" ]; then
            printf '%s\n' "$FAKE_ADB_SDK"
        fi
    fi
    exit 0
    ;;
esac
exit 0
"""

FAKE_SCRCPY = r"""#!/bin/sh
{
    printf 'CALL'
    for arg in "$@"; do
        printf '\t%s' "$arg"
    done
    printf '\n'
} >> "$FAKE_SCRCPY_CALLS"
exit 0
"""

FAKE_PS = r"""#!/bin/sh
cat "$FAKE_PS_OUTPUT"
"""


def read_script():
    return SCRIPT.read_text(encoding="utf-8")


def parse_calls(path):
    if not path.exists():
        return []
    calls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("CALL"):
            continue
        calls.append(line.split("\t")[1:])
    return calls


class StaticContractTests(unittest.TestCase):
    def setUp(self):
        self.script = read_script()

    def test_shebang_strict_mode_and_no_eval(self):
        self.assertTrue(self.script.startswith("#!/usr/bin/env bash\n"))
        self.assertIn("set -euo pipefail", self.script)
        self.assertNotRegex(self.script, r"(^|[\s;&|])eval([\s;&|]|$)")

    def test_script_is_executable_with_lf_endings(self):
        raw = SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        self.assertTrue(SCRIPT.stat().st_mode & stat.S_IXUSR)

    def test_script_supports_all_modes_and_flags(self):
        for needle in (
            "--serial",
            "--name",
            "--list",
            "--stay-awake",
            "--keyboard=uhid",
            "--keyboard=sdk",
            "--mouse=sdk",
            "--no-audio",
            "ro.build.version.sdk",
            "scrcpyRunning",
            "--window-title",
            "show_ime_with_hard_keyboard",
            "_adb-tls-connect._tcp",
            "_adb-tls-(connect|pairing)",
            "scrcpy_running_pid",
            "already running",
            "No phone found",
            "No phone matched --serial",
            "needs pairing, but there is no terminal",
        ):
            self.assertIn(needle, self.script)

    def test_script_discovers_wireless_and_usb_together_without_single_usb_limit(self):
        self.assertIn("mdns services", self.script)
        self.assertIn("_adb-tls-(connect|pairing)", self.script)
        self.assertNotRegex(self.script, r"usb_serials.*Count")

    def test_readme_documents_macos_linux_and_all_options(self):
        readme = README.read_text(encoding="utf-8")
        for needle in (
            "connect-scrcpy.sh",
            "--list",
            "--serial R3KL,R5CM",
            "--serial R3KL --serial R5CM",
            "--serial R3KL --name",
            "adbTarget",
            "connected",
        ):
            self.assertIn(needle, readme)

    def test_tests_readme_mentions_sh_tests(self):
        tests_readme = TESTS_README.read_text(encoding="utf-8")
        self.assertIn("connect-scrcpy.sh", tests_readme)
        self.assertIn("test_scrcpy_connect_sh.py", tests_readme)


@unittest.skipUnless(POSIX_BASH, "bash on POSIX is needed to run connect-scrcpy.sh with fake adb/scrcpy")
class BehaviorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-connect-sh-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin_dir = self.tmp / "bin"
        self.bin_dir.mkdir()
        self.adb_calls = self.tmp / "adb-calls.txt"
        self.scrcpy_calls = self.tmp / "scrcpy-calls.txt"
        self.mdns = self.tmp / "mdns.txt"
        self.devices = self.tmp / "devices.txt"
        self.connected = self.tmp / "connected.txt"
        self.paired = self.tmp / "paired.txt"
        self.ps_output = self.tmp / "ps.txt"
        self.make_fake_tool(self.bin_dir, "adb", FAKE_ADB)
        self.make_fake_tool(self.bin_dir, "scrcpy", FAKE_SCRCPY)
        self.write_fixture()

    def make_fake_tool(self, directory, name, body):
        path = directory / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return path

    def write_fixture(self, mdns=MDNS_FIXTURE, devices=DEVICES_FIXTURE):
        self.mdns.write_text(mdns, encoding="utf-8")
        self.devices.write_text(devices, encoding="utf-8")

    def base_env(self, env_extra=None):
        env = os.environ.copy()
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["FAKE_ADB_MDNS"] = str(self.mdns)
        env["FAKE_ADB_DEVICES"] = str(self.devices)
        env["FAKE_ADB_CALLS"] = str(self.adb_calls)
        env["FAKE_ADB_CONNECTED"] = str(self.connected)
        env["FAKE_ADB_PAIRED"] = str(self.paired)
        env["FAKE_SCRCPY_CALLS"] = str(self.scrcpy_calls)
        env["FAKE_PS_OUTPUT"] = str(self.ps_output)
        if env_extra:
            env.update(env_extra)
        return env

    def run_script(self, *args, env_extra=None):
        return subprocess.run(
            [POSIX_BASH, str(SCRIPT), *args],
            env=self.base_env(env_extra),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def listed(self, *args, env_extra=None):
        proc = self.run_script("--list", *args, env_extra=env_extra)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertIsInstance(rows, list)
        return rows

    def scrcpy_call_lines(self, expected):
        deadline = time.time() + 5.0
        while time.time() < deadline:
            if len(parse_calls(self.scrcpy_calls)) >= expected:
                break
            time.sleep(0.05)
        # Let a stray extra background launch show up before reading.
        time.sleep(0.2)
        return parse_calls(self.scrcpy_calls)

    def test_list_json_parity_all_wireless_and_usb(self):
        proc = self.run_script("--list")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertIsInstance(rows, list)
        self.assertEqual(
            [row["serial"] for row in rows],
            ["adb-W1AAA-11111", "adb-W2BBB-22222", "U3CCC", "U4DDD"],
        )
        for row in rows:
            self.assertEqual(
                list(row.keys()),
                ["serial", "kind", "address", "adbTarget", "connected", "scrcpyRunning"],
            )
        by_serial = {row["serial"]: row for row in rows}
        self.assertEqual(
            by_serial["adb-W1AAA-11111"],
            {
                "serial": "adb-W1AAA-11111",
                "kind": "wireless",
                "address": "192.168.0.11:37001",
                "adbTarget": "adb-W1AAA-11111._adb-tls-connect._tcp",
                "connected": True,
                "scrcpyRunning": False,
            },
        )
        self.assertEqual(
            by_serial["adb-W2BBB-22222"],
            {
                "serial": "adb-W2BBB-22222",
                "kind": "wireless",
                "address": "192.168.0.12:37002",
                "adbTarget": "adb-W2BBB-22222._adb-tls-connect._tcp",
                "connected": False,
                "scrcpyRunning": False,
            },
        )
        self.assertEqual(by_serial["U3CCC"]["kind"], "usb")
        self.assertEqual(by_serial["U3CCC"]["adbTarget"], "U3CCC")
        self.assertTrue(by_serial["U3CCC"]["connected"])
        self.assertTrue(by_serial["U4DDD"]["connected"])
        # --list는 연결하거나 창을 띄우지 않는다.
        self.assertFalse(self.scrcpy_calls.exists())
        adb_calls = parse_calls(self.adb_calls)
        self.assertTrue(adb_calls)
        for call in adb_calls:
            self.assertIn(call[0], ("mdns", "devices"))

    def test_list_only_needs_adb_and_no_scrcpy(self):
        only = self.tmp / "only-adb"
        only.mkdir()
        self.make_fake_tool(only, "adb", FAKE_ADB)
        dirname_path = shutil.which("dirname")
        for tool in ("dirname", "tr", "cat", "date"):
            tool_path = shutil.which(tool)
            if tool_path:
                os.symlink(tool_path, only / tool)
        env = self.base_env()
        env["PATH"] = str(only)
        proc = subprocess.run(
            [POSIX_BASH, str(SCRIPT), "--list"],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertEqual(len(rows), 4)

    def test_comma_separated_serial_selects_every_match(self):
        rows = self.listed("--serial", "W2BBB,U4DDD")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W2BBB-22222", "U4DDD"})
        self.assertEqual([row["serial"] for row in rows], ["adb-W2BBB-22222", "U4DDD"])

    def test_comma_serial_trims_spaces_around_each_substring(self):
        rows = self.listed("--serial", " W2BBB , U4DDD ")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W2BBB-22222", "U4DDD"})

    def test_repeated_serial_option_selects_every_match(self):
        rows = self.listed("--serial", "W1AAA", "--serial", "U3CCC")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W1AAA-11111", "U3CCC"})
        rows = self.listed("--serial=W2BBB", "--serial=U4DDD")
        self.assertEqual({row["serial"] for row in rows}, {"adb-W2BBB-22222", "U4DDD"})

    def test_single_wireless_serial_selects_one_phone(self):
        rows = self.listed("--serial", "W2BBB")
        self.assertEqual([row["serial"] for row in rows], ["adb-W2BBB-22222"])

    def test_single_serial_match_ignores_case(self):
        rows = self.listed("--serial", "w2bbb")
        self.assertEqual([row["serial"] for row in rows], ["adb-W2BBB-22222"])

    def test_single_usb_serial_is_not_hidden_by_wireless_phones(self):
        rows = self.listed("--serial", "U3CCC")
        self.assertEqual([(row["kind"], row["serial"]) for row in rows], [("usb", "U3CCC")])

    def test_multiple_usb_phones_without_wireless_are_all_listed(self):
        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\nU3CCC\tdevice\nU4DDD\tdevice\n",
        )
        rows = self.listed()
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
        rows = self.listed()
        self.assertEqual([(row["kind"], row["serial"]) for row in rows], [("wireless", "adb-W9ZZZ-99999")])

        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\nU3CCC\tdevice\nU3CCC\tdevice\n",
        )
        rows = self.listed()
        self.assertEqual([row["serial"] for row in rows], ["U3CCC"])

    def test_no_serial_match_lists_empty(self):
        proc = self.run_script("--list", "--serial", "NOPE")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout), [])

    def test_connect_all_opens_every_wireless_and_usb_phone(self):
        proc = self.run_script()
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, output)
        calls = self.scrcpy_call_lines(4)
        self.assertEqual(
            calls,
            [
                ["-s", "adb-W1AAA-11111._adb-tls-connect._tcp", "--stay-awake", "--keyboard=uhid", "--window-title", "Pixel 7"],
                ["-s", "adb-W2BBB-22222._adb-tls-connect._tcp", "--stay-awake", "--keyboard=uhid", "--window-title", "Pixel 7"],
                ["-s", "U3CCC", "--stay-awake", "--keyboard=uhid", "--window-title", "Pixel 7"],
                ["-s", "U4DDD", "--stay-awake", "--keyboard=uhid", "--window-title", "Pixel 7"],
            ],
        )
        adb_calls = parse_calls(self.adb_calls)
        self.assertIn(["connect", "192.168.0.12:37002"], adb_calls)
        self.assertNotIn(["connect", "192.168.0.11:37001"], adb_calls)
        self.assertIn(
            ["-s", "adb-W2BBB-22222._adb-tls-connect._tcp", "shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0"],
            adb_calls,
        )
        self.assertIn(
            ["-s", "U3CCC", "shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0"],
            adb_calls,
        )
        self.assertIn("scrcpy window opened for Pixel 7 (adb-W2BBB-22222._adb-tls-connect._tcp)", output)

    def test_connect_comma_and_repeated_serial_select_multiple_phones(self):
        proc = self.run_script("--serial", "W2BBB,U4DDD")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(2)
        self.assertEqual([call[1] for call in calls], ["adb-W2BBB-22222._adb-tls-connect._tcp", "U4DDD"])

        self.scrcpy_calls.unlink()
        proc = self.run_script("--serial", "W2BBB", "--serial", "U4DDD")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(2)
        self.assertEqual([call[1] for call in calls], ["adb-W2BBB-22222._adb-tls-connect._tcp", "U4DDD"])

    def test_connect_single_phone_name_sets_window_title(self):
        proc = self.run_script("--serial", "W2BBB", "--name", "my-phone")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "adb-W2BBB-22222._adb-tls-connect._tcp")
        self.assertEqual(calls[0][-1], "my-phone")
        self.assertEqual(calls[0][-2], "--window-title")

    def test_connect_name_is_ignored_when_multiple_phones_match(self):
        proc = self.run_script("--serial", "adb-W", "--name", "my-phone")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(2)
        self.assertEqual(len(calls), 2)
        self.assertEqual([call[-1] for call in calls], ["Pixel 7", "Pixel 7"])

    def test_already_running_scrcpy_for_target_is_skipped(self):
        self.make_fake_tool(self.bin_dir, "ps", FAKE_PS)
        self.ps_output.write_text(
            "4242 scrcpy -s adb-W2BBB-22222._adb-tls-connect._tcp --stay-awake --keyboard=uhid --window-title Pixel 7\n"
            "7777 /usr/bin/adb -s adb-W2BBB-22222._adb-tls-connect._tcp devices\n",
            encoding="utf-8",
        )
        proc = self.run_script("--serial", "W2BBB", "--serial", "U3CCC")
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, output)
        self.assertIn("scrcpy for Pixel 7 is already running (pid 4242), skipped", output)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "U3CCC")

    def test_non_scrcpy_process_mentioning_target_does_not_skip(self):
        self.make_fake_tool(self.bin_dir, "ps", FAKE_PS)
        self.ps_output.write_text(
            "7777 /usr/bin/adb -s adb-W2BBB-22222._adb-tls-connect._tcp devices\n",
            encoding="utf-8",
        )
        proc = self.run_script("--serial", "W2BBB")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "adb-W2BBB-22222._adb-tls-connect._tcp")

    def test_connect_mode_reports_detected_phones_when_serial_matches_none(self):
        proc = self.run_script("--serial", "NOPE")
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("No phone matched --serial NOPE", output)
        self.assertIn("adb-W1AAA-11111", output)
        self.assertFalse(self.scrcpy_calls.exists())

    def test_connect_mode_reports_no_phone_found_when_nothing_is_detected(self):
        self.write_fixture(
            mdns="List of discovered mdns services\n",
            devices="List of devices attached\n",
        )
        proc = self.run_script()
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("No phone found", output)

    def test_pairing_required_without_terminal_fails_with_crisp_message(self):
        proc = self.run_script(
            "--serial", "W2BBB",
            env_extra={"FAKE_ADB_AUTO_CONNECT": "0"},
        )
        output = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, output)
        self.assertIn("Phone adb-W2BBB-22222 needs pairing, but there is no terminal to type the code in", output)
        self.assertIn("Failed for adb-W2BBB-22222:", output)
        self.assertEqual(parse_calls(self.scrcpy_calls), [])
        adb_calls = parse_calls(self.adb_calls)
        self.assertIn(["connect", "192.168.0.12:37002"], adb_calls)
        self.assertFalse(any(call[0] == "pair" for call in adb_calls))

    @unittest.skipUnless(pty, "pty is needed for the interactive pairing prompt test")
    def test_pairing_prompt_reads_code_from_tty_and_connects(self):
        master, slave = pty.openpty()
        env = self.base_env({
            "FAKE_ADB_AUTO_CONNECT": "0",
            "FAKE_ADB_PAIR_CODE": "123456",
        })
        try:
            proc = subprocess.Popen(
                [POSIX_BASH, str(SCRIPT), "--serial", "W2BBB"],
                env=env,
                stdin=slave,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            os.close(slave)
            slave = None
            os.write(master, b"123456\n")
            out, err = proc.communicate(timeout=60)
        finally:
            if slave is not None:
                os.close(slave)
            os.close(master)
        output = out + err
        self.assertEqual(proc.returncode, 0, output)
        self.assertIn("Paired adb-W2BBB-22222", output)
        adb_calls = parse_calls(self.adb_calls)
        self.assertIn(["pair", "192.168.0.12:37003", "123456"], adb_calls)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "adb-W2BBB-22222._adb-tls-connect._tcp")

    def test_missing_adb_reports_install_hint(self):
        minimal = self.tmp / "minimal"
        minimal.mkdir()
        dirname_path = shutil.which("dirname")
        if dirname_path:
            os.symlink(dirname_path, minimal / "dirname")
        env = self.base_env()
        env["PATH"] = str(minimal)
        proc = subprocess.run(
            [POSIX_BASH, str(SCRIPT), "--list"],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("adb not found", proc.stdout + proc.stderr)

    def test_missing_scrcpy_reports_install_hint_outside_list(self):
        minimal = self.tmp / "minimal-scrcpy"
        minimal.mkdir()
        dirname_path = shutil.which("dirname")
        if dirname_path:
            os.symlink(dirname_path, minimal / "dirname")
        self.make_fake_tool(minimal, "adb", FAKE_ADB)
        env = self.base_env()
        env["PATH"] = str(minimal)
        proc = subprocess.run(
            [POSIX_BASH, str(SCRIPT)],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("adb or scrcpy not found", proc.stdout + proc.stderr)

    def test_help_exits_zero(self):
        proc = self.run_script("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Usage: connect-scrcpy.sh", proc.stdout)

    def test_old_android_api_22_switches_to_sdk_input_and_no_audio(self):
        proc = self.run_script("--serial", "U3CCC", env_extra={"FAKE_ADB_SDK": "22"})
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, output)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(
            calls,
            [["-s", "U3CCC", "--stay-awake", "--keyboard=sdk", "--mouse=sdk",
              "--no-audio", "--window-title", "Pixel 7"]],
        )
        adb_calls = parse_calls(self.adb_calls)
        self.assertIn(["-s", "U3CCC", "shell", "getprop", "ro.build.version.sdk"], adb_calls)
        self.assertIn("UHID needs API 29+", output)

    def test_android_10_api_29_keeps_uhid_and_adds_no_audio(self):
        proc = self.run_script("--serial", "U3CCC", env_extra={"FAKE_ADB_SDK": "29"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(
            calls,
            [["-s", "U3CCC", "--stay-awake", "--keyboard=uhid",
              "--no-audio", "--window-title", "Pixel 7"]],
        )

    def test_modern_android_api_34_keeps_existing_args(self):
        proc = self.run_script("--serial", "U3CCC", env_extra={"FAKE_ADB_SDK": "34"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(
            calls,
            [["-s", "U3CCC", "--stay-awake", "--keyboard=uhid",
              "--window-title", "Pixel 7"]],
        )

    def test_getprop_failure_and_garbage_keep_existing_args(self):
        for sdk in ("", "not-a-number"):
            with self.subTest(sdk=sdk):
                if self.scrcpy_calls.exists():
                    self.scrcpy_calls.unlink()
                proc = self.run_script("--serial", "U3CCC", env_extra={"FAKE_ADB_SDK": sdk})
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                calls = self.scrcpy_call_lines(1)
                self.assertEqual(
                    calls,
                    [["-s", "U3CCC", "--stay-awake", "--keyboard=uhid",
                      "--window-title", "Pixel 7"]],
                )

    def test_wireless_phone_listed_by_ip_port_is_connected_and_used(self):
        self.write_fixture(
            devices=("List of devices attached\n"
                     "192.168.0.12:37002\tdevice\n"),
        )
        rows = self.listed("--serial", "W2BBB")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["connected"])
        proc = self.run_script(
            "--serial", "W2BBB", env_extra={"FAKE_ADB_AUTO_CONNECT": "0"})
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, output)
        self.assertNotIn("not paired", output)
        calls = self.scrcpy_call_lines(1)
        self.assertEqual(calls[0][1], "192.168.0.12:37002")

    def test_list_reports_scrcpy_running_from_process_list(self):
        self.make_fake_tool(self.bin_dir, "ps", FAKE_PS)
        self.ps_output.write_text(
            "4242 scrcpy -s U3CCC --stay-awake --keyboard=uhid --window-title Pixel 7\n",
            encoding="utf-8",
        )
        rows = {row["serial"]: row for row in self.listed()}
        self.assertTrue(rows["U3CCC"]["scrcpyRunning"])
        self.assertFalse(rows["U4DDD"]["scrcpyRunning"])
        self.assertFalse(rows["adb-W1AAA-11111"]["scrcpyRunning"])


if __name__ == "__main__":
    unittest.main()
