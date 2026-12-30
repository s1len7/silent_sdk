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


# 저장소 용량(repo-size) 스캔 상태: TUI와 같은 repo-size.py.scan() 결과를
# 배경 스레드로 캐시해 /api/repo-size 요청이 스캔을 기다리지 않게 한다.
_repo_lock = threading.Lock()
_repo_state = {"tree": None, "fmt": None, "root": None, "scanning": False, "error": ""}


def repo_size_root():
    return tui.repo_size_root()


def start_repo_scan(root=None):
    """배경 스캔을 시작한다. 이미 스캔 중이면 False."""
    target = str(root) if root is not None else str(repo_size_root())
    with _repo_lock:
        if _repo_state["scanning"]:
            return False
        if _repo_state["root"] != target:
            _repo_state["tree"] = None
            _repo_state["fmt"] = None
        _repo_state["root"] = target
        _repo_state["scanning"] = True
        _repo_state["error"] = ""

    def work():
        try:
            mod = tui._load_repo_size_module()
            tree = mod.scan(target)
            with _repo_lock:
                _repo_state["tree"] = tree
                _repo_state["fmt"] = mod.fmt
        except Exception as exc:
            with _repo_lock:
                _repo_state["error"] = str(exc)
        finally:
            with _repo_lock:
                _repo_state["scanning"] = False

    threading.Thread(target=work, daemon=True).start()
    return True


def _parse_repo_rel(query):
    raw = str((query.get("rel") or [""])[0])
    parts = []
    for part in raw.replace("\\", "/").split("/"):
        if part in ("", ".", ".."):
            continue
        parts.append(part)
    return parts


def repo_size_payload(query, root=None):
    """/api/repo-size 응답(dict). tui.repo_size_listing 단일 정본을 그대로 쓴다."""
    rel_parts = _parse_repo_rel(query)
    include_git = (query.get("git") or ["0"])[0] == "1"
    sort_raw = str((query.get("sort") or ["size"])[0] or "size").lower()
    sort_by = "name" if sort_raw == "name" else "size"
    rescan = (query.get("rescan") or ["0"])[0] == "1"
    target = str(root) if root is not None else str(repo_size_root())
    with _repo_lock:
        need_scan = rescan or _repo_state["root"] != target
    if need_scan:
        start_repo_scan(target)
    with _repo_lock:
        tree = _repo_state["tree"] if _repo_state["root"] == target else None
        fmt = _repo_state["fmt"]
        scanning = _repo_state["scanning"]
        error = _repo_state["error"]
    if tree is not None:
        display_total, cur_total, items, git_size = tui.repo_size_listing(
            tree, rel_parts=rel_parts, include_git=include_git, sort_by=sort_by)
        fmt_fn = fmt or (lambda n: str(n))
        entries = [{
            "name": name,
            "size": size,
            "pretty": fmt_fn(size),
            "dir": is_dir and name != "(files)",
            "ratio": round(size / cur_total * 100.0, 1) if cur_total > 0 else 0.0,
        } for name, size, is_dir in items]
        total_text = fmt_fn(cur_total)
        repo_total_text = fmt_fn(display_total)
        git_text = fmt_fn(git_size)
    else:
        display_total = cur_total = git_size = 0
        entries = []
        total_text = repo_total_text = git_text = ""
    return {
        "repo": Path(target).name,
        "rel": "/".join(rel_parts),
        "entries": entries,
        "total": cur_total,
        "total_pretty": total_text,
        "repo_total": display_total,
        "repo_total_pretty": repo_total_text,
        "git_size": git_size,
        "git_pretty": git_text,
        "include_git": include_git,
        "sort_by": sort_by,
        "scanning": scanning,
        "error": error,
    }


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
           focused=True, show_rain=True, theme=None):
    if state not in tui.VOICE_STATES:
        state = "PROCESSING"
    if view == "main":
        return tui.render_frame(_status_snapshot, color=True,
                                max_width=width, max_height=height, theme=theme)
    if view == "voice":
        return tui.render_voice_frame(width=width, height=height,
                                      frame_no=frame_no, state=state, color=True, theme=theme)
    if view == "nexus":
        frame = tui.render_nexus_frame(width=width, height=height,
                                       frame_no=frame_no, names=alive_names(),
                                       color=True, voice_state=state,
                                       show_orb=show_orb, show_rain=show_rain, chat_log=chat_log,
                                       chat_input=chat_input, minimized=minimized,
                                       focused=focused,
                                       version=_status_snapshot.get("version"),
                                       theme=theme)
        return _collapse(frame)
    frame = tui.render_screensaver_frame(width=width, height=height,
                                        frame_no=frame_no, names=alive_names(),
                                        color=True, voice_state=state,
                                        show_orb=show_orb, show_rain=show_rain,
                                        version=_status_snapshot.get("version"),
                                        theme=theme)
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


def page_html(port, config_path=None):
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
        "speed": tui.SS_SPEED,
        "speedDefault": tui.SS_SPEED_DEFAULT,
        "pulseAmp": tui.SS_PULSE_AMP,
        "drift": tui.SS_DRIFT,
        "orb": tui.SS_ORB,
        "colors": tui.SS_COLORS,
        "hintSuffix": tui.SS_HINT_SUFFIX,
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
        "views": ["nexus", "main", "monitor", "chat", "repo"],
        "minW": tui.MIN_TERM_W,
        "minH": tui.MIN_TERM_H,
        "padW": tui.VIEWPORT_PAD_W,
        "padH": tui.VIEWPORT_PAD_H,
        # 화면 전환키는 TUI와 같은 tray-config.json(tui.keybindings) 단일 정본을 쓴다
        "keybindings": core.load_tui_keybindings(config_path=config_path, base_dir=TRAY),
        # 테마도 TUI와 같은 tray-config.json(tui.theme) 정본을 쓴다
        "themeName": core.get_tui_theme(config_path=config_path, base_dir=TRAY),
        "themeNames": list(core.THEME_NAMES),
        "themeLabels": {name: str(pal.get("label") or name) for name, pal in core.THEMES.items()},
    }
    return (PAGE
            .replace("__RAIN_GLYPHS_JSON__", json.dumps(tui.RAIN_GLYPHS))
            .replace("__SILHOUETTE_JSON__", json.dumps(tui.AGENT_SILHOUETTE, ensure_ascii=False))
            .replace("__SS_JSON__", json.dumps(ss, ensure_ascii=False))
            .replace("__MONITOR_PORT__", str(port))
            .replace("__PORT__", str(port))
            .replace("__BASE_FONT__", str(tui.BASE_FONT_PX)))
