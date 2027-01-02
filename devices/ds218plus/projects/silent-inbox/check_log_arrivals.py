#!/usr/bin/env python3
"""NAS 셋업 로그 도착 기록에서 아직 알리지 않은 건만 출력한다.

사용법: check_log_arrivals.py [--seed]
--seed: 현재 도착 기록을 모두 알린 것으로 표시만 하고 출력하지 않는다.
출력은 JSON 한 줄씩이며, 출력한 건은 seen 파일에 기록해 다시 알리지 않는다.
"""
import json
import subprocess
import sys
from pathlib import Path

# silent_log.py 복사본이 같은 폴더에 없으면 기존 print 출력으로 계속한다.
try:
    import silent_log
    silent_log.configure(module="check_log_arrivals", file="")
except ImportError:
    silent_log = None


def log(level, msg):
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        print(msg)

BASE = Path(__file__).resolve().parent
SEEN = BASE / "seen-arrivals.json"
SSH_NAS = Path.home() / "workspace/nas/ssh_nas.sh"
REMOTE = "cat /volume1/homes/silent/silent-inbox/logs/arrivals.jsonl 2>/dev/null"


def main():
    result = subprocess.run([str(SSH_NAS), REMOTE], capture_output=True,
                            text=True, timeout=60)
    arrivals = []
    for lineno, line in enumerate(result.stdout.splitlines(), start=1):
        line = line.strip()
        if line:
            try:
                arrivals.append(json.loads(line))
            except json.JSONDecodeError as exc:
                log("warn", f"arrivals line {lineno} parse failed: {exc}")
    seen = set()
    if SEEN.exists():
        seen = set(json.loads(SEEN.read_text()))
    new = [a for a in arrivals if a.get("receipt") not in seen]
    seen.update(a.get("receipt") for a in arrivals)
    SEEN.write_text(json.dumps(sorted(seen)))
    if "--seed" in sys.argv:
        log("info", f"seeded={len(arrivals)}")
        return
    for item in new:
        print(json.dumps(item, ensure_ascii=False))


if __name__ == "__main__":
    main()
