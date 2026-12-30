# silent-tray 웹 서브모듈: TUI 웹 페이지(VUI·Process·Chatting·Nexus).
# 모니터 서버(monitor-server.py)가 /tui 경로로 이 페이지를 서빙하고,
# /api/frame·/api/names도 같은 서버·같은 인증으로 제공한다.
# 상수는 tui.py에서 주입받아 콘솔과 어긋나지 않는다.
import json
import re
import sys
import threading
import time
from pathlib import Path

TRAY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAY))
sys.path.insert(0, str(TRAY.parent / "silent-log"))
import silent_log  # noqa: E402
import core  # noqa: E402
import tui  # noqa: E402

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")

SNAPSHOT_INTERVAL_SECONDS = 5
_status_snapshot = {"services": []}
_started = False


def start_snapshot_loop(config_path, base_dir):
    """상태 조회는 배경 스레드가 갱신하고 프레임 요청은 스냅샷만 읽는다."""
    global _started
    if _started:
        return
    _started = True

    def loop():
        global _status_snapshot
        while True:
            try:
                _status_snapshot = core.build_status(
                    str(config_path), base_dir=str(base_dir), include_overview=False)
            except Exception as exc:  # 스냅샷 실패 시 이전 값 유지, 단 로그는 남김
                silent_log.log("error", "snapshot failed", error=str(exc))
            time.sleep(SNAPSHOT_INTERVAL_SECONDS)

    threading.Thread(target=loop, daemon=True).start()


def alive_names():
    return [s["name"] for s in _status_snapshot.get("services") or [] if s.get("alive")]


chat_log = ["[sys] agent-bridge(junie)에 연결됐습니다."]


def add_chat(line):
    chat_log.append(line)
    del chat_log[:-100]


def _collapse(frame):
    """같은 색이 이어지는 셀을 하나로 합쳐 브라우저 span 수를 줄인다."""
    out, cur, buf = [], None, []
    def flush():
        if buf:
            out.append((cur or "") + "".join(buf) + "\x1b[0m")
            buf.clear()
    for part in re.split(r"(\x1b\[[0-9;]*m)", frame):
        if part.startswith("\x1b["):
            if part == "\x1b[0m":
                continue
            if cur is not None and part != cur:
                flush()
            cur = part
        elif part:
            if cur is None:
                out.append(part)
            else:
                buf.append(part)
                if "\n" in part:
                    flush(); cur = None
    flush()
    return "".join(out)

def render(view, frame_no, width, height, state, show_orb, chat_input="", minimized=False,
           focused=True):
    if state not in tui.VOICE_STATES:
        state = "PROCESSING"
    if view == "main":
        return tui.render_frame(_status_snapshot, color=True,
                                max_width=width, max_height=height)
    if view == "voice":
        return tui.render_voice_frame(width=width, height=height,
                                      frame_no=frame_no, state=state, color=True)
    if view == "nexus":
        frame = tui.render_nexus_frame(width=width, height=height,
                                       frame_no=frame_no, names=alive_names(),
                                       color=True, voice_state=state,
                                       show_orb=show_orb, chat_log=chat_log,
                                       chat_input=chat_input, minimized=minimized,
                                       focused=focused,
                                       version=_status_snapshot.get("version"))
        return _collapse(frame)
    frame = tui.render_screensaver_frame(width=width, height=height,
                                        frame_no=frame_no, names=alive_names(),
                                        color=True, voice_state=state,
                                        show_orb=show_orb,
                                        version=_status_snapshot.get("version"))
    # 같은 색이 이어지면 리셋+재설정을 지워 프레임 크기를 줄인다
    return _collapse(frame)


def nexus_button(width, height, minimized=False):
    """Nexus 최소화/복원 버튼 자리와 채팅 패널 행 범위(0-based). 레이아웃은 tui.py가 유일 기준."""
    lay = tui.nexus_chat_layout(width, height, minimized)
    return {"row": lay["button_row"], "col": lay["button_col"],
            "w": lay["button_w"], "action": lay["action"],
            "chat_row": lay["vui_h"], "chat_h": lay["chat_h"],
            "height": lay["height"]}


def nexus_chat_command(text):
    return tui.nexus_chat_command(text)


def page_html(port):
    ss = {
        "frameMs": tui.SS_FRAME_INTERVAL * 1000,
        "mainMs": tui.MAIN_INTERVAL * 1000,
        "seed": tui.SS_SEED,
        "cycleLen": tui.SS_CYCLE_LEN,
        "fadeFrames": tui.SS_FADE_FRAMES,
        "aspect": tui.SS_ASPECT,
        "rainRowsPerFrame": tui.SS_RAIN_ROWS_PER_SEC * tui.SS_BASE_INTERVAL,
        "baseMs": tui.SS_BASE_INTERVAL * 1000,
        "rainBodyDist": tui.SS_RAIN_BODY_DIST,
        "rainTailDist": tui.SS_RAIN_TAIL_DIST,
        "nameLimit": tui.SS_NAME_LIMIT,
        "speed": tui.SS_SPEED,
        "speedDefault": tui.SS_SPEED_DEFAULT,
        "pulseAmp": tui.SS_PULSE_AMP,
        "drift": tui.SS_DRIFT,
        "orb": tui.SS_ORB,
        "colors": tui.SS_COLORS,
        "hintSuffix": tui.SS_HINT_SUFFIX,
        "defaultNameTag": tui.SS_DEFAULT_NAME_TAG,
        "activeMode": tui.SS_ACTIVE_MODE_DEFAULT,
        "posSeedStep": tui.SS_POS_SEED_STEP,
        "rainHeadRange": tui.SS_RAIN_HEAD_RANGE,
        "rainWrapExtra": tui.SS_RAIN_WRAP_EXTRA,
        "silAlphaMin": tui.SS_SIL_ALPHA_MIN,
        "silEyeChars": tui.SS_SIL_EYE_CHARS,
        "glyphs": tui.SS_GLYPHS,
        "formula": tui.SS_FORMULA,
        "theme": tui.THEME,
        "baseFont": tui.BASE_FONT_PX,
        "states": list(tui.VOICE_STATES),
        "views": ["nexus", "main", "monitor", "screensaver", "chat"],
        "minW": tui.MIN_TERM_W,
        "minH": tui.MIN_TERM_H,
        "padW": tui.VIEWPORT_PAD_W,
        "padH": tui.VIEWPORT_PAD_H,
    }
    return (PAGE
            .replace("__RAIN_GLYPHS_JSON__", json.dumps(tui.RAIN_GLYPHS))
            .replace("__SILHOUETTE_JSON__", json.dumps(tui.AGENT_SILHOUETTE, ensure_ascii=False))
            .replace("__SS_JSON__", json.dumps(ss, ensure_ascii=False))
            .replace("__MONITOR_PORT__", str(port))
            .replace("__PORT__", str(port))
            .replace("__BASE_FONT__", str(tui.BASE_FONT_PX)))
