#!/usr/bin/env python3
# silent-log-exception: 캡션 오버레이는 데스크톱 창으로 표시하고 로그 파일을 쓰지 않는다
"""POSIX 데스크톱용 공용 캡션 오버레이 (caption.ps1의 크로스플랫폼 대응).

Windows의 `caption.ps1`과 같은 공유 상태 파일(`tmp/voice-caption.json`)을 읽어
테두리 없는 항상-위 창으로 캡션 한 줄을 표시한다. 문구·점 색(`tone`)·표시 시간
(`expires_at`)은 `core_voice.py` 캡션 계약이 정본이며 여기서 다시 정하지 않는다.

tkinter가 없거나 디스플레이에 닿지 못하는 헤드리스 환경에서는 조용히 종료한다
(공유 상태 기록과 TUI Nexus 캡션은 그대로 남아 있다).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

BG_COLOR = "#18181c"
DOT_COLOR_RECORDING = "#ff3030"
DOT_COLOR_NORMAL = "#60ff90"
TEXT_COLOR = "#f0f0f0"
BOTTOM_MARGIN = 64


def load_state(path):
    """공유 캡션 상태를 읽어 표시 가능한 상태로 돌려준다. 없거나 만료면 None."""
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    label = str(state.get("label") or "").strip()
    if not label:
        return None
    try:
        remaining = float(state.get("expires_at") or 0) - time.time()
    except (TypeError, ValueError):
        return None
    if remaining <= 0:
        return None
    return {
        "label": label,
        "tone": str(state.get("tone") or "normal"),
        "remaining": remaining,
    }


def run_overlay(state):
    """tkinter 창을 띄워 만료 시각까지 캡션을 보여 준다. 실패해도 예외를 내지 않는다."""
    try:
        import tkinter as tk
    except Exception:  # tkinter 미설치 환경은 조용히 종료한다
        return 0
    try:
        root = tk.Tk()
    except Exception:  # 디스플레이 없는 헤드리스 환경은 조용히 종료한다
        return 0
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.94)
    except Exception:  # 알파 투명도를 지원하지 않는 WM은 불투명으로 표시한다
        pass
    root.configure(bg=BG_COLOR)
    tone = state.get("tone")
    dot_color = DOT_COLOR_RECORDING if tone == "recording" else DOT_COLOR_NORMAL
    dot = tk.Label(root, text="\u25cf", fg=dot_color, bg=BG_COLOR,
                   font=("TkDefaultFont", 12))
    dot.pack(side="left", padx=(16, 6), pady=(10, 10))
    label = tk.Label(root, text=str(state.get("label") or ""), fg=TEXT_COLOR,
                     bg=BG_COLOR, font=("TkDefaultFont", 14, "bold"))
    label.pack(side="left", padx=(0, 18), pady=(10, 10))
    root.update_idletasks()
    width = max(1, root.winfo_reqwidth())
    height = max(1, root.winfo_reqheight())
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    x = max(0, (screen_w - width) // 2)
    y = max(0, screen_h - height - BOTTOM_MARGIN)
    root.geometry(f"+{x}+{y}")
    delay_ms = max(100, int(float(state.get("remaining") or 0) * 1000))
    root.after(delay_ms, root.destroy)
    try:
        root.mainloop()
    except Exception:  # 창이 도중에 닫혀도 프로세스는 정상 종료한다
        return 0
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shared caption overlay for POSIX desktops")
    parser.add_argument("--state-path", required=True,
                        help="Path to the shared voice-caption.json state file")
    args = parser.parse_args(argv)
    state = load_state(args.state_path)
    if state is None:
        return 0
    return run_overlay(state)


if __name__ == "__main__":
    raise SystemExit(main())
