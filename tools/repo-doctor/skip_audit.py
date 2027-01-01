#!/usr/bin/env python3
# silent-log-exception: markdown audit table stdout output
"""셋업 모듈의 SKIP 판정 근거를 표로 뽑는다.

판정 근거 신호: 실행 파일 존재(Test-Path/Get-Command), 레지스트리,
예약 작업, 서비스, 버전 비교. 근거 없이 SetupStepSkipped만 세우는
모듈과, SKIP 자체가 없는 모듈을 표시한다.
"""
import pathlib
import re
import sys

SIGNALS = {
    "path": r"Test-Path|Get-Command|Get-Item",
    "registry": r"Get-ItemProperty|HKCU:|HKLM:",
    "task": r"Get-ScheduledTask",
    "service": r"Get-Service|systemctl|sc\.exe query",
    "version": r"Version|--version|-version",
}

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
modules = sorted(root.glob("devices/*/scripts/setup-*.ps1")) + sorted(
    root.glob("devices/*/scripts/setup-*.sh")
)
print(f"| 모듈 | SKIP | 근거 신호 |")
print("|---|---|---|")
suspects = []
for m in modules:
    text = m.read_text(encoding="utf-8-sig", errors="ignore")
    has_skip = "SetupStepSkipped" in text or "SKIP" in text
    signals = [name for name, pat in SIGNALS.items() if re.search(pat, text)]
    rel = m.relative_to(root).as_posix()
    print(f"| {rel} | {'있음' if has_skip else '없음'} | {', '.join(signals) or '-'} |")
    if has_skip and not signals:
        suspects.append(rel)
print(f"\n모듈 {len(modules)}개, 근거 신호 없는 SKIP {len(suspects)}개")
for s in suspects:
    print(f"- 점검 필요: {s}")
