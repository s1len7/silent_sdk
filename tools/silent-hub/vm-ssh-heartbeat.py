#!/usr/bin/env python3
# silent-log-exception: CLI stdout output is the interface, not a log record
# Muse VM -> devices SSH heartbeat for tools/silent-hub.
#
# The tray and the monitor page run on desktop, so they cannot tell by
# themselves whether SSH from the Muse VM still reaches desktop. This
# script runs on the VM: every interval it SSHes to each device, then
# writes the result as ssh-status.json on desktop (scp). When the VM ->
# desktop path breaks, the file stops updating, and the tray/monitor
# show the stale file itself as the disconnected signal.
#
# Usage:
#   python3 vm-ssh-heartbeat.py              # loop every 60s
#   python3 vm-ssh-heartbeat.py --interval 0 # one shot
#   python3 vm-ssh-heartbeat.py --device desktop=silent-desktop
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

DEFAULT_DEVICES = [
    ("desktop", "silent-desktop"),
    ("nas", "silent-nas-ts"),
    ("oracle", "silent-oracle-1"),
    # (display name, SSH config alias): the laptop's SSH alias is still samsung-550xda.
    ("550xda", "samsung-550xda"),
]


def check_device(name, alias, timeout):
    start = time.monotonic()
    try:
        result = subprocess.run(
            ["ssh", "-o", "BatchMode=yes",
             "-o", f"ConnectTimeout={timeout}", alias, "hostname"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout + 5)
        ms = int((time.monotonic() - start) * 1000)
        if result.returncode == 0:
            return {"name": name, "ok": True, "ms": ms, "error": ""}
        lines = (result.stderr or result.stdout).strip().splitlines()
        error = lines[-1][:120] if lines else f"exit {result.returncode}"
        return {"name": name, "ok": False, "ms": ms, "error": error}
    except subprocess.TimeoutExpired:
        ms = int((time.monotonic() - start) * 1000)
        return {"name": name, "ok": False, "ms": ms, "error": "timeout"}


def run_once(devices, timeout, target_host, target_path, interval):
    with ThreadPoolExecutor(max_workers=len(devices)) as pool:
        results = list(pool.map(
            lambda d: check_device(d[0], d[1], timeout), devices))
    payload = {
        "source": "muse-vm",
        "updatedAt": int(time.time()),
        "intervalSeconds": interval,
        "devices": results,
    }
    summary = " ".join(
        f"{r['name']}={'ok' if r['ok'] else 'fail'}" for r in results)
    desktop = next((r for r in results if r["name"] == "desktop"), None)
    if desktop is not None and not desktop["ok"]:
        # Cannot deliver the file anyway; the stale file on desktop is
        # the signal. Do not spend another connection attempt on scp.
        print(f"level=warn msg=ssh-heartbeat {summary} write=skipped",
              flush=True)
        return False
    with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
        tmp_path = fh.name
    try:
        result = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes",
             "-o", f"ConnectTimeout={timeout}",
             tmp_path, f"{target_host}:{target_path}"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=timeout + 20)
    finally:
        os.unlink(tmp_path)
    if result.returncode != 0:
        lines = (result.stderr or "").strip().splitlines()
        error = lines[-1][:120] if lines else f"exit {result.returncode}"
        print(f"level=warn msg=ssh-heartbeat {summary} write=fail "
              f"error={error!r}", flush=True)
        return False
    print(f"level=info msg=ssh-heartbeat {summary} write=ok", flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=int, default=60,
                        help="seconds between checks, 0 = one shot")
    parser.add_argument("--timeout", type=int, default=10,
                        help="SSH connect timeout per device")
    parser.add_argument("--target-host", default="silent-desktop",
                        help="SSH alias of the PC running silent-hub")
    parser.add_argument(
        "--target-path",
        default="silent_sdk/tools/silent-hub/ssh-status.json",
        help="status file path on the target, relative to its home")
    parser.add_argument("--device", action="append", default=[],
                        metavar="NAME=ALIAS",
                        help="device to check; repeatable, replaces defaults")
    args = parser.parse_args()

    devices = []
    for spec in args.device:
        name, sep, alias = spec.partition("=")
        if not sep or not name or not alias:
            parser.error(f"--device expects NAME=ALIAS, got {spec!r}")
        devices.append((name, alias))
    if not devices:
        devices = DEFAULT_DEVICES

    # Single instance where flock exists (the VM is Linux): a second
    # daemon would only double the SSH probes.
    try:
        import fcntl
        lock_path = os.path.join(tempfile.gettempdir(),
                                 "vm-ssh-heartbeat.lock")
        lock_fh = open(lock_path, "w")
        try:
            fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("level=info msg=ssh-heartbeat already-running",
                  flush=True)
            return 0
    except ImportError:
        lock_fh = None

    while True:
        started = time.monotonic()
        try:
            run_once(devices, args.timeout, args.target_host,
                     args.target_path, args.interval)
        except Exception as exc:  # keep the heartbeat alive
            print(f"level=error msg=ssh-heartbeat error={exc!r}",
                  flush=True)
        if args.interval <= 0:
            return 0
        # Period is interval from cycle start, not interval after the
        # checks: slow devices must not stretch the update cadence
        # toward the stale threshold.
        time.sleep(max(1, args.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())
