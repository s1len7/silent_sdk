# silent-hub 웹 서브모듈: TUI 웹 페이지(Nexus·Services·Storage·M11·Macros·Settings 등 탭).
# 모니터 서버(monitor-server.py)가 /tui 경로로 이 페이지를 서빙하고,
# /api/frame·/api/names도 같은 서버·같은 인증으로 제공한다.
# 탭 순서·라벨은 core.VIEW_ORDER·tui.APP_SHELL_TABS 정본에서 그대로 파생한다.
# 전환 호환: 구 Monitor 탭(main·monitor)은 Services로, 구 Storage 하위 뷰(repo·repo_size)는 Storage로 이어진다.
import functools
import json
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

TRAY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAY))
sys.path.insert(0, str(TRAY.parent / "silent-log"))
import silent_log  # noqa: E402
import core  # noqa: E402
import macros  # noqa: E402
import tui  # noqa: E402
import tui_m11  # noqa: E402
import tui_pages  # noqa: E402

WEB_DIR = Path(__file__).parent
# page.html은 셸이고, 스타일은 page.css, 스크립트는 아래 page_*.js에 나뉘어 있다.
# 나열 순서가 실행 순서다. <script> 하나 안에 이어 붙는 원래 스크립트와 같은 텍스트가 된다.
PAGE_JS_FILES = (
    "page_core.js",
    "page_controls.js",
    "page_monitor.js",
    "page_settings.js",
    "page_m11.js",
    "page_macros.js",
    "page_boot.js",
)


def build_page_source():
    """page.html 셸에 page.css·page_*.js를 끼워 넣어 서빙용 HTML 원문을 만든다."""
    html = (WEB_DIR / "page.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "page.css").read_text(encoding="utf-8")
    js = "".join((WEB_DIR / name).read_text(encoding="utf-8") for name in PAGE_JS_FILES)
    return html.replace("__PAGE_CSS__", css).replace("__PAGE_JS__", js)


PAGE = build_page_source()

SNAPSHOT_INTERVAL_SECONDS = 5
_status_snapshot = {"services": []}
_started = False
# 마지막으로 프레임을 요청한 탭(웹에서 현재 보고 있는 화면). 이 탭만 상태를 갱신한다.
_view_activity = {"view": None, "at": 0.0}
_view_activity_lock = threading.Lock()


def note_view_request(view, now=None):
    """웹 /api/frame 요청이 온 탭을 '지금 보고 있는 화면'으로 기록한다."""
    name = core.normalize_view(view)
    now = time.monotonic() if now is None else float(now)
    with _view_activity_lock:
        _view_activity["view"] = name
        _view_activity["at"] = now


def active_view(now=None, idle=None):
    """최근 idle초 안에 프레임을 요청한 탭(없으면 None → 웹 상태 폴링 중지)."""
    idle = core.WEB_VIEW_IDLE_SECONDS if idle is None else float(idle)
    now = time.monotonic() if now is None else float(now)
    with _view_activity_lock:
        view = _view_activity.get("view")
        at = float(_view_activity.get("at") or 0.0)
    if not view or at <= 0 or (now - at) > idle:
        return None
    return view


class PageActionError(Exception):
    """웹 페이지 동작 요청이 잘못됐을 때의 HTTP 상태·메시지."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _page_status(view):
    """페이지 렌더·선택 메타가 같은 스냅샷을 쓰게 한다(scrcpy·reason은 공용 캐시를 합친다)."""
    view = core.normalize_view(view)
    snapshot = _status_snapshot
    if view == "scrcpy":
        merged = dict(snapshot or {})
        merged["scrcpy"] = core.scrcpy_cached_list()
        return merged
    if view == "reason":
        merged = dict(snapshot or {})
        merged["reason"] = core.reason_cached_status()
        return merged
    return snapshot


def parse_page_checked(raw):
    """scrcpy 다중 선택 표시(시리얼 목록)를 검증해 돌려준다. 잘못된 토큰은 버린다."""
    if isinstance(raw, (list, tuple, set)):
        parts = [str(x) for x in raw]
    else:
        parts = str(raw or "").split(",")
    out = []
    for part in parts:
        token = part.strip()
        if (token and len(token) <= core.SERIAL_MAX_LEN
                and core.SERIAL_RE.fullmatch(token) and token not in out):
            out.append(token)
    return out


def page_action_payload(body):
    """웹 페이지 키(Enter/A/R/Space)를 공용 tui_pages 모델로 해석해 실행한다.

    웹 JS는 키와 선택 상태만 넘기고, 어떤 폰을 연결할지는 이 함수가
    handle_page_key 한 곳에서 결정한다(웹 전용 연결 로직 없음).
    """
    if not isinstance(body, dict):
        raise PageActionError(400, "invalid body")
    view = str(body.get("view") or "")
    if view != "scrcpy" or view not in tui_pages.PAGE_TITLES:
        raise PageActionError(400, "unsupported page view")
    key = str(body.get("key") or "").strip().lower()
    if key not in ("enter", "a", "r", "space", "pair"):
        raise PageActionError(400, "unsupported page key")
    if key == "pair":
        # 무선 디버깅 페어링: 코드는 여기서만 검증·전달하고 응답·로그에 남기지 않는다.
        target = str(body.get("target") or "").strip()
        code = str(body.get("code") or "").strip()
        started, message = core.scrcpy_start_pair(target, code)
        return {"ok": bool(started), "action": "pair", "message": message}
    try:
        selected = max(0, int(body.get("sel") or 0))
    except (TypeError, ValueError):
        raise PageActionError(400, "invalid sel")
    checked = parse_page_checked(body.get("checked") or [])
    if len(checked) > core.MAX_SERIALS:
        raise PageActionError(400, "too many checked devices")
    _, action = tui_pages.handle_page_key(view, key, selected, _page_status(view), checked=checked)
    if not action:
        raise PageActionError(400, "no action for key")
    kind, value = action
    if kind == "mark":
        serial = str(value or "")
        mark_on = serial not in checked
        message = f"{serial}: {'선택' if mark_on else '선택 해제'}"
        return {"ok": True, "action": "mark", "serial": serial, "checked": mark_on,
                "message": message}
    if kind == "connect":
        serials = list(value or [])
        started, message = core.scrcpy_start_connect(serials)
        return {"ok": bool(started), "action": "connect", "serials": serials,
                "message": message}
    if kind == "connect_all":
        started, message = core.scrcpy_start_connect(None)
        return {"ok": bool(started), "action": "connect_all", "message": message}
    if kind == "refresh":
        core.scrcpy_refresh_async()
        return {"ok": True, "action": "refresh", "message": "새로고침 중"}
    raise PageActionError(400, "unsupported action")


def refresh_snapshot_for_view(view, config_path, base_dir, last_refresh, now):
    """보고 있는 탭(view) 하나에 대해 지금 상태를 갱신할지 판단하고 갱신한다.

    갱신했으면 True. view가 없거나 폴링 없는 탭이거나 아직 주기가 안 됐으면 False.
    """
    global _status_snapshot
    if not view:
        return False
    interval = core.view_refresh_seconds(view)
    if interval is None:
        return False  # storage·m11·macros·settings는 상태 폴링 대상이 아니다
    if not core.refresh_due(interval, last_refresh.get(view, 0.0), now):
        return False
    if view == "reason":
        # 자체 캐시 TTL(5초)이 지나면 백그라운드 갱신을 시작하고 프레임은 캐시를 읽는다
        core.reason_cached_status()
    elif view == "scrcpy":
        core.scrcpy_cached_list()
    else:
        max_age = core.view_overview_max_age(view)
        if view in ("tasks", "agents") and core.overview_stale(max_age):
            core.overview(force=True)
        _status_snapshot = core.build_status(
            str(config_path), base_dir=str(base_dir), include_overview=False,
            overview_max_age=max_age)
    last_refresh[view] = now
    return True


def start_snapshot_loop(config_path, base_dir):
    """상태 조회는 배경 스레드가 갱신하고 프레임 요청은 스냅샷만 읽는다.

    지금 보고 있는 탭(active_view)만 탭별 주기(core.VIEW_REFRESH_SECONDS)로 갱신하고,
    보고 있는 화면이 없거나 폴링이 필요 없는 탭이면 상태 조회를 멈춘다.
    """
    global _started
    if _started:
        return
    _started = True
    start_sys_loop(base_dir)
    last_refresh = {}

    def loop():
        while True:
            time.sleep(core.WEB_LOOP_INTERVAL_SECONDS)
            try:
                refresh_snapshot_for_view(active_view(), config_path, base_dir,
                                          last_refresh, time.monotonic())
            except Exception as exc:  # 스냅샷 실패 시 이전 값 유지, 단 로그는 남김
                silent_log.log("error", "snapshot failed", error=str(exc))

    threading.Thread(target=loop, daemon=True).start()


def alive_names():
    return [s["name"] for s in _status_snapshot.get("services") or [] if s.get("alive")]


# 시스템 리소스(CPU·RAM·Disk·UP) 스냅샷: TUI Nexus와 웹 Nexus가 같은 값을 쓴다.
# 2초(tui.NEXUS_SYS_POLL_SECONDS)마다 배경 스레드가 core.get_system_resources() 단일 정본을 읽는다.
# 프레임·API 요청은 캐시만 읽는다(매 프레임 조회 금지).
_sys_lock = threading.Lock()
_sys_snapshot = {"info": None}
_sys_started = False


def start_sys_loop(base_dir=None):
    """리소스 스냅샷 배경 갱신을 시작한다(한 번만)."""
    global _sys_started
    if _sys_started:
        return
    _sys_started = True
    target = str(base_dir) if base_dir else str(TRAY)

    def loop():
        while True:
            try:
                info = core.get_system_resources(target)
            except Exception as exc:  # 조회 실패 시 이전 값 유지, 로그만 남김
                silent_log.log("error", "resources failed", error=str(exc))
                info = None
            if info is not None:
                with _sys_lock:
                    _sys_snapshot["info"] = info
            time.sleep(tui.NEXUS_SYS_POLL_SECONDS)

    threading.Thread(target=loop, daemon=True).start()


def sys_snapshot():
    """캐시된 리소스 스냅샷(dict 복사본) 또는 아직 없으면 None."""
    with _sys_lock:
        info = _sys_snapshot["info"]
    return dict(info) if info else None


def refresh_sys_snapshot(base_dir=None):
    """지금 한 번 조회해 스냅샷을 갱신하고 값을 돌려준다."""
    target = str(base_dir) if base_dir else str(TRAY)
    try:
        info = core.get_system_resources(target)
    except Exception:
        return sys_snapshot()
    with _sys_lock:
        _sys_snapshot["info"] = info
    return dict(info)


def sys_payload(base_dir=None):
    """/api/resources 응답: 캐시된 스냅샷, 없으면 core.get_system_resources() 단일 정본을 직접 부른다."""
    info = sys_snapshot()
    if info is not None:
        return info
    return refresh_sys_snapshot(base_dir) or core.get_system_resources(
        str(base_dir) if base_dir else str(TRAY))


# 업데이트 배지 스냅샷: 웹 Services 프레임 요약의 ^ UPDATE/* UP TO DATE 배지를 위해
# git 조회(core.check_update, fetch 없음)를 60초에 한 번만 돌린다.
_update_lock = threading.Lock()
_update_cache = {"at": 0.0, "info": None}
_UPDATE_CACHE_SECONDS = 60.0


def update_info_snapshot():
    """캐시된 업데이트 확인 결과(dict) 또는 없으면 지금 조회한 값. 성공 결과는 60초 캐시한다."""
    now = time.time()
    with _update_lock:
        cached = _update_cache["info"]
        if cached is not None and now - _update_cache["at"] < _UPDATE_CACHE_SECONDS:
            return cached
    try:
        info = core.check_update(str(TRAY), fetch=False)
    except Exception as exc:
        silent_log.log("warn", "update snapshot failed", error=str(exc))
        info = None
    with _update_lock:
        _update_cache["info"] = info
        _update_cache["at"] = now
    return info


# 저장소 용량(repo-size) 스캔 상태: TUI와 같은 core_repo_size.py.scan() 결과를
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


def _storage_frame(width, height):
    """Storage 탭의 ANSI 프레임(API 호환). 웹 화면 자체는 #storage DOM 저장소 브라우저가 맡는다."""
    target = str(repo_size_root())
    with _repo_lock:
        tree = _repo_state["tree"] if _repo_state["root"] == target else None
        fmt = _repo_state["fmt"] if _repo_state["root"] == target else None
        scanning = _repo_state["scanning"]
        error = _repo_state["error"] if _repo_state["root"] == target else ""
    if tree is None and not scanning and not error:
        start_repo_scan(target)
        scanning = True
    return tui.render_repo_size_frame(tree, rel_parts=(), selected=0, include_git=False,
                                      sort_by="size", scanning=scanning, error=error,
                                      repo_name=Path(target).name, fmt_fn=fmt,
                                      width=width, height=height)


# --- M11 탭: Mdir III 스타일 듀얼 패널 파일 탐색 ---
# 색·레이아웃·표시 형식의 정본은 tools/m11-opentui/src/{theme,config,fs}.ts 다.
# 허용 루트(REPO_ROOT 기본) 경계 안에서 목록·미리보기와 2단계 파일 쓰기(복사·이동·
# 폴더 만들기·확인 후 삭제)를 제공한다. 경계 검증과 쓰기 로직 정본은 tui_m11.py다.
M11_EXT_COLORS = {
    "com": "#55FF55", "exe": "#55FF55",
    "bat": "#FFFF55", "cmd": "#FFFF55",
    "doc": "#00AAAA", "hlp": "#00AAAA", "md": "#00AAAA", "txt": "#00AAAA",
    "zip": "#AAAAAA", "go": "#AAAAAA", "json": "#AAAAAA", "ts": "#AAAAAA",
}
M11_DIR_COLOR = "#AA5500"
M11_DEFAULT_FILE_COLOR = "#AAAAAA"
M11_SORT_MODES = ("name", "ext", "size", "date", "none")
M11_DEFAULT_SORT = "name"
M11_SORT_LABELS = {"name": "Name", "ext": "Ext", "size": "Size", "date": "Date", "none": "None"}
M11_LAYOUT = {
    "markWidth": 1, "columnGap": 1, "extWidth": 4, "sizeWidth": 10,
    "timeWidth": 14, "nameMinWidth": 6, "nameMaxWidth": 30,
}
# 읽기 전용 파일 미리보기 한도(바이트·줄). 이보다 크면 잘라서 표시한다.
M11_PREVIEW_MAX_BYTES = 64 * 1024
M11_PREVIEW_MAX_LINES = 200


class M11PathError(Exception):
    """M11 경로 검증 실패(status: 400/403/404)를 HTTP 응답으로 전달한다."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = int(status)
        self.message = str(message)


def m11_root(repo_root=None):
    base = str(repo_root) if repo_root is not None else str(Path(__file__).resolve().parents[2])
    return Path(os.path.realpath(base))


def _m11_resolve_inside(raw, root):
    """raw 경로를 root 경계 안으로 해석한다. '..' 400, 경계 이탈 403, 없음 404."""
    text = str(raw if raw is not None else "")
    if "\0" in text:
        raise M11PathError(400, "invalid path")
    text = text.replace("\\", "/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise M11PathError(400, "parent traversal is not allowed")
    if text.startswith("/") or (len(text) > 1 and text[1] == ":"):
        candidate = Path(text)
    else:
        candidate = root.joinpath(*parts)
    resolved = Path(os.path.realpath(str(candidate)))
    if resolved != root and root not in resolved.parents:
        raise M11PathError(403, "path escapes repository root")
    if not resolved.exists():
        raise M11PathError(404, "path not found")
    return resolved


def m11_validate_path(raw, root):
    """REPO_ROOT 경계 안의 디렉터리 경로만 허용한다. '..'는 400, 경계 이탈은 403."""
    resolved = _m11_resolve_inside(raw, root)
    if not resolved.is_dir():
        raise M11PathError(400, "not a directory")
    return resolved


def m11_validate_file(raw, root):
    """REPO_ROOT 경계 안의 일반 파일 경로만 허용한다. 폴더면 400."""
    resolved = _m11_resolve_inside(raw, root)
    if resolved.is_dir():
        raise M11PathError(400, "not a file")
    return resolved


def _m11_windows_roots(check):
    """존재하는 Windows 드라이브 루트 목록(\"C:\\\" 형식). 드라이브 문자가 없으면 빈 목록."""
    found = []
    for code in range(ord("A"), ord("Z") + 1):
        cand = "%s:\\" % chr(code)
        if check(cand):
            found.append(cand)
    return found


def _m11_posix_roots(check, repo):
    """POSIX 루트 목록: /, 홈, 저장소 루트(중복은 뒤에서 제거)."""
    candidates = ["/", str(Path.home())]
    if str(repo) not in candidates:
        candidates.append(str(repo))
    return [p for p in candidates if check(p)]


def m11_roots(root=None, *, isdir=None):
    """드라이브/루트 전환 목록. Windows는 드라이브 문자, POSIX는 /·홈·저장소 루트."""
    repo = m11_root(root)
    check = isdir or (lambda p: os.path.isdir(p))
    if os.name == "nt":
        found = _m11_windows_roots(check)
    else:
        found = _m11_posix_roots(check, repo)
    if not found:
        found = [str(repo)]
    seen, out = set(), []
    for path in found:
        key = os.path.normcase(os.path.realpath(path))
        if key in seen:
            continue
        seen.add(key)
        out.append(path)
    return out


def m11_root_label(path):
    """루트 표시 이름: 'C:', '/', '~'(홈), 그 밖에는 마지막 폴더 이름."""
    text = str(path)
    match = re.match(r"^([A-Za-z]):[\\/]?$", text)
    if match:
        return match.group(1).upper() + ":"
    if text in ("/", "\\"):
        return "/"
    if os.path.realpath(text) == os.path.realpath(str(Path.home())):
        return "~"
    return Path(text).name or text


def _m11_pick_root(query, repo_root):
    """쿼리의 root가 m11_roots 목록에 있을 때만 그 루트를 고른다(임의 경로 403)."""
    roots = m11_roots(repo_root)
    raw_root = str((query.get("root") or [""])[0] or "").strip()
    chosen = repo_root
    if raw_root:
        wanted = os.path.normcase(os.path.realpath(raw_root))
        match = next((p for p in roots
                      if os.path.normcase(os.path.realpath(p)) == wanted), None)
        if match is None:
            raise M11PathError(403, "root is not allowed")
        chosen = Path(os.path.realpath(match))
    return roots, chosen


def _m11_rel(path, root):
    rel = path.relative_to(root)
    text = rel.as_posix()
    return "" if text == "." else text


def m11_split_ext(name):
    """fs.ts splitExt와 같은 규칙: 마지막 점 이전이 이름, 이후가 확장자."""
    idx = str(name).rfind(".")
    if idx <= 0:
        return str(name), ""
    return str(name)[:idx], str(name)[idx + 1:]


def m11_format_size(n):
    """fs.ts formatSize와 같은 표기: 1024 단위 K/M/G/T, 소수 1자리."""
    n = max(0, int(n or 0))
    base = 1024
    if n < base:
        return str(n)
    value = n / base
    units = ("K", "M", "G", "T")
    idx = 0
    while value >= base and idx < len(units) - 1:
        value /= base
        idx += 1
    rounded = float("%.1f" % value)
    if rounded >= base and idx < len(units) - 1:
        rounded = float("%.1f" % (rounded / base))
        idx += 1
    text = ("%.1f" % rounded).rstrip("0").rstrip(".")
    return text + units[idx]


def m11_format_datetime(ts):
    """fs.ts formatDateTime과 같은 YY-MM-DD HH:mm (로컬 시각)."""
    try:
        return time.strftime("%y-%m-%d %H:%M", time.localtime(float(ts)))
    except (TypeError, ValueError, OSError):
        return ""


def m11_ext_color(ext, is_dir=False):
    if is_dir:
        return M11_DIR_COLOR
    return M11_EXT_COLORS.get(str(ext or "").lower(), M11_DEFAULT_FILE_COLOR)


def m11_volume_label(path):
    match = re.match(r"^([A-Za-z]):", str(path))
    if match:
        return "Volume [%s_DRIVE]" % match.group(1).upper()
    return "Volume [ROOT]"


def m11_display_path(dir_path):
    sep = "\\" if os.name == "nt" else "/"
    text = str(dir_path)
    if not text.endswith(sep):
        text += sep
    return "Path %s*.*" % text


def _m11_compare(a, b, sort, reverse):
    # fs.ts compareEntries: 디렉터리는 방향과 무관하게 파일보다 먼저.
    if a["is_dir"] != b["is_dir"]:
        return -1 if a["is_dir"] else 1
    if sort == "none":
        cmp = 0
    elif sort == "ext":
        ea, eb = a.get("ext_raw", ""), b.get("ext_raw", "")
        cmp = -1 if ea < eb else (1 if ea > eb else 0)
    elif sort == "size":
        cmp = a["size"] - b["size"]
    elif sort == "date":
        cmp = a["mtime"] - b["mtime"]
    else:
        an, bn = a["name"].lower(), b["name"].lower()
        cmp = -1 if an < bn else (1 if an > bn else 0)
    if cmp == 0:
        an, bn = a["name"].lower(), b["name"].lower()
        cmp = -1 if an < bn else (1 if an > bn else 0)
    return -cmp if reverse else cmp


def m11_listing(path="", root=None, sort="name", reverse=False, show_hidden=False):
    """M11 읽기 전용 목록 하나를 만든다. 경계 이탈 시 M11PathError."""
    root_path = m11_root(root)
    if not root_path.exists() or not root_path.is_dir():
        raise M11PathError(404, "repository root not found")
    dir_path = m11_validate_path(path, root_path)
    sort = str(sort or M11_DEFAULT_SORT).strip().lower()
    if sort not in M11_SORT_MODES:
        sort = M11_DEFAULT_SORT

    entries = []
    if dir_path != root_path:
        parent = dir_path.parent
        try:
            up_mtime = int(parent.stat().st_mtime)
        except OSError:
            up_mtime = 0
        entries.append({
            "name": "..", "is_up": True, "is_dir": True, "is_symlink": False,
            "hidden": False, "ext": "", "size": 0, "size_text": "[ Up-Dir ]",
            "mtime": up_mtime, "time": m11_format_datetime(up_mtime),
            "rel": _m11_rel(parent, root_path),
            "color": M11_DIR_COLOR,
        })

    try:
        names = os.listdir(dir_path)
    except OSError:
        raise M11PathError(403, "cannot read directory")
    items = []
    for name in names:
        hidden = name.startswith(".")
        if hidden and not show_hidden:
            continue
        full = dir_path / name
        try:
            st = os.lstat(str(full))
        except OSError:
            continue
        is_symlink = os.path.islink(str(full))
        is_dir = os.path.isdir(str(full))
        base, ext_raw = m11_split_ext(name)
        size = 0 if is_dir else int(st.st_size)
        mtime = int(st.st_mtime)
        items.append({
            "name": name, "is_up": False, "is_dir": is_dir, "is_symlink": is_symlink,
            "hidden": hidden, "ext_raw": ext_raw,
            "ext": ext_raw.upper() if not is_dir else ext_raw.upper(),
            "size": size,
            "size_text": "[ SubDir ]" if is_dir else m11_format_size(size),
            "mtime": mtime, "time": m11_format_datetime(mtime),
            "rel": _m11_rel(full, root_path) if full == root_path or root_path in full.parents else name,
            "color": m11_ext_color(ext_raw, is_dir),
        })
    items.sort(key=functools.cmp_to_key(lambda a, b: _m11_compare(a, b, sort, reverse)))
    entries.extend(items)

    files = sum(1 for e in items if not e["is_dir"])
    dirs = sum(1 for e in items if e["is_dir"])
    total_bytes = sum(e["size"] for e in items if not e["is_dir"])
    free = total = 0
    try:
        usage = shutil.disk_usage(str(dir_path))
        free, total = int(usage.free), int(usage.total)
    except OSError:
        pass
    parent_rel = None
    if dir_path != root_path:
        parent_rel = _m11_rel(dir_path.parent, root_path)
    return {
        "root": str(root_path),
        "path": _m11_rel(dir_path, root_path),
        "parent": parent_rel,
        "abs": str(dir_path),
        "display_path": m11_display_path(dir_path),
        "volume": m11_volume_label(dir_path),
        "sort": sort, "reverse": bool(reverse), "show_hidden": bool(show_hidden),
        "default_sort": M11_DEFAULT_SORT,
        "sort_label": M11_SORT_LABELS.get(sort, sort),
        "read_only": True,
        "counts": {
            "files": files, "dirs": dirs, "bytes": total_bytes,
            "bytes_text": m11_format_size(total_bytes),
            "free": free, "free_text": m11_format_size(free),
            "total": total, "total_text": m11_format_size(total),
        },
        "entries": entries,
    }


def _m11_looks_binary(data):
    """NUL 바이트가 있거나 제어문자가 5%를 넘으면 바이너리로 본다."""
    if not data:
        return False
    if b"\0" in data:
        return True
    control = sum(1 for b in data if b < 9 or 13 < b < 32)
    return control * 20 > len(data)


def m11_preview(path, root=None, *, max_bytes=None, max_lines=None):
    """읽기 전용 파일 미리보기: UTF-8(치환 디코드), 최대 64KB·200줄, 바이너리는 415."""
    max_bytes = M11_PREVIEW_MAX_BYTES if max_bytes is None else max(1, int(max_bytes))
    max_lines = M11_PREVIEW_MAX_LINES if max_lines is None else max(1, int(max_lines))
    root_path = m11_root(root)
    if not root_path.exists() or not root_path.is_dir():
        raise M11PathError(404, "root not found")
    file_path = m11_validate_file(path, root_path)
    try:
        size = int(file_path.stat().st_size)
        with open(file_path, "rb") as handle:
            sample = handle.read(max_bytes + 1)
    except OSError:
        raise M11PathError(403, "cannot read file")
    truncated_bytes = len(sample) > max_bytes
    data = sample[:max_bytes]
    if _m11_looks_binary(data):
        raise M11PathError(415, "binary file is not previewable")
    text = data.decode("utf-8", "replace")
    all_lines = text.splitlines()
    truncated_lines = len(all_lines) > max_lines
    lines = all_lines[:max_lines]
    return {
        "path": _m11_rel(file_path, root_path),
        "name": file_path.name,
        "abs": str(file_path),
        "root": str(root_path),
        "size": size,
        "size_text": m11_format_size(size),
        "lines": lines,
        "line_count": len(lines),
        "truncated": bool(truncated_bytes or truncated_lines),
        "truncated_bytes": bool(truncated_bytes),
        "truncated_lines": bool(truncated_lines),
        "max_bytes": max_bytes,
        "max_lines": max_lines,
        "binary": False,
        "read_only": True,
    }


def m11_payload(query, root=None):
    """/api/m11/list 응답(dict). REPO_ROOT 경계는 m11_validate_path가 강제한다."""
    repo_root = m11_root(root)
    roots, chosen = _m11_pick_root(query, repo_root)
    raw_path = (query.get("path") or [""])[0]
    sort = str((query.get("sort") or [M11_DEFAULT_SORT])[0] or M11_DEFAULT_SORT).strip().lower()
    reverse = str((query.get("reverse") or ["0"])[0]).lower() in ("1", "true")
    show_hidden = str((query.get("hidden") or ["0"])[0]).lower() in ("1", "true")
    data = m11_listing(raw_path, root=str(chosen), sort=sort, reverse=reverse, show_hidden=show_hidden)
    chosen_key = os.path.normcase(os.path.realpath(str(chosen)))
    data["roots"] = [{"path": p, "label": m11_root_label(p)} for p in roots]
    data["root_index"] = next((i for i, p in enumerate(roots)
                               if os.path.normcase(os.path.realpath(p)) == chosen_key), 0)
    data["root_label"] = m11_root_label(chosen)
    return data


def m11_preview_payload(query, root=None):
    """/api/m11/preview 응답(dict). 목록과 같은 루트 허용 목록·경계 검증을 쓴다."""
    repo_root = m11_root(root)
    roots, chosen = _m11_pick_root(query, repo_root)
    raw_path = str((query.get("path") or [""])[0] or "")
    data = m11_preview(raw_path, root=str(chosen))
    data["roots"] = [{"path": p, "label": m11_root_label(p)} for p in roots]
    data["root_label"] = m11_root_label(chosen)
    return data


def _m11_validate_write_types(body):
    """쓰기 요청 본문의 타입을 검증한다(불리언·목록이 경로로 변환되지 않게)."""
    src = body.get("src")
    if src is not None and not (isinstance(src, str)
                                or (isinstance(src, list) and all(isinstance(x, str) for x in src))):
        raise M11PathError(400, "src must be a string or list of strings")
    for key in ("dest", "name"):
        value = body.get(key)
        if value is not None and not isinstance(value, str):
            raise M11PathError(400, "%s must be a string" % key)


def m11_write_payload(op, body, root=None):
    """M11 2단계 쓰기(복사·이동·폴더 만들기·삭제) 응답(dict).

    읽기와 같은 허용 루트 목록(_m11_pick_root)·경계 검증을 그대로 쓰고,
    삭제는 confirm=true 없이는 400으로 막힌다.
    """
    op = str(op or "").strip().lower()
    if op not in tui_m11.M11_WRITE_OPS:
        raise M11PathError(404, "unknown operation")
    body = body if isinstance(body, dict) else {}
    repo_root = m11_root(root)
    raw_root = body.get("root")
    if raw_root is None:
        raw_root = ""
    elif not isinstance(raw_root, str) or "\0" in raw_root:
        raise M11PathError(400, "invalid root")
    _m11_validate_write_types(body)
    query = {"root": [raw_root]} if raw_root else {}
    roots, chosen = _m11_pick_root(query, repo_root)
    chosen_s = str(chosen)
    if op == "copy":
        data = tui_m11.m11_copy(body.get("src"), body.get("dest"), root=chosen_s)
    elif op == "move":
        data = tui_m11.m11_move(body.get("src"), body.get("dest"), root=chosen_s)
    elif op == "rename":
        data = tui_m11.m11_rename(body.get("src"), body.get("name"), root=chosen_s)
    elif op == "mkdir":
        data = tui_m11.m11_mkdir(body.get("dest"), root=chosen_s)
    else:
        data = tui_m11.m11_delete(body.get("src"), root=chosen_s,
                                  confirm=body.get("confirm") is True,
                                  recursive=body.get("recursive") is True)
    data["roots"] = [{"path": p, "label": m11_root_label(p)} for p in roots]
    data["root_label"] = m11_root_label(chosen)
    return data


def m11_agents_payload(query, root=None, *, agents_fn=None):
    """/api/m11/agents 응답(dict). 허용 루트를 고르고 agent-bridge의 활성 별칭 목록을 돌려준다.

    브리지가 없거나 설정이 없으면 200 {ok:true, bridge:false, agents:[], error}로 화면을 유지한다.
    """
    repo_root = m11_root(root)
    _roots, chosen = _m11_pick_root(query, repo_root)
    info = tui_m11.m11_list_agents(agents_fn=agents_fn)
    data = {
        "ok": True,
        "bridge": bool(info.get("bridge")),
        "agents": list(info.get("agents") or []),
        "default": info.get("default") or "",
        "root": str(chosen),
        "root_label": m11_root_label(chosen),
        "limits": {
            "maxPaths": tui_m11.M11_AGENT_MAX_PATHS,
            "maxPrompt": tui_m11.M11_AGENT_PROMPT_MAX,
            "timeoutSeconds": tui_m11.M11_AGENT_TIMEOUT,
        },
    }
    if not data["bridge"]:
        data["error"] = info.get("error") or "agent bridge unavailable"
    return data


def m11_agent_payload(body, root=None, *, chat_fn=None, agents_fn=None):
    """/api/m11/agent 응답(dict). 허용 루트 경계·별칭 허용 목록·상한은 m11_run_agent가 강제한다."""
    body = body if isinstance(body, dict) else {}
    repo_root = m11_root(root)
    raw_root = body.get("root")
    if raw_root is None:
        raw_root = ""
    elif not isinstance(raw_root, str) or "\0" in raw_root:
        raise M11PathError(400, "invalid root")
    query = {"root": [raw_root]} if raw_root else {}
    roots, chosen = _m11_pick_root(query, repo_root)
    data = tui_m11.m11_run_agent(
        body.get("agent"), body.get("prompt"), body.get("paths"),
        root=str(chosen), chat_fn=chat_fn, agents_fn=agents_fn)
    data["roots"] = [{"path": p, "label": m11_root_label(p)} for p in roots]
    data["root_label"] = m11_root_label(chosen)
    return data


CHAT_DEFAULT_LINE = "[sys] agent-bridge(junie)에 연결됐습니다."
chat_log = [CHAT_DEFAULT_LINE]
# 서버가 쓰는 채팅 로그 설정 경로(monitor-server.make_handler가 configure_chat_log로 지정)
_chat_config_path = None
_chat_base_dir = None


def configure_chat_log(config_path=None, base_dir=None):
    """영속 채팅 로그(tmp/nexus-chat.jsonl)에서 최근 대화를 불러와 chat_log를 채운다."""
    global _chat_config_path, _chat_base_dir
    _chat_config_path = config_path
    _chat_base_dir = base_dir
    try:
        loaded = core.chat_log_lines(limit=core.CHAT_LOG_DISPLAY_LIMIT,
                                     config_path=config_path, base_dir=base_dir)
    except Exception as exc:  # 로그를 못 읽어도 기본 안내 한 줄로 화면은 계속 그린다
        silent_log.log("warn", "chat log load failed", error=str(exc))
        loaded = []
    chat_log[:] = loaded or [CHAT_DEFAULT_LINE]


def add_chat(line):
    """채팅 줄을 화면 목록에 더하고 영속 로그(tmp/nexus-chat.jsonl)에도 남긴다."""
    text = str(line)
    chat_log.append(text)
    del chat_log[:-core.CHAT_LOG_DISPLAY_LIMIT]
    try:
        core.chat_log_append_line(text, config_path=_chat_config_path, base_dir=_chat_base_dir)
    except OSError as exc:  # 저장에 실패해도 이번 화면 표시는 그대로 유지한다
        silent_log.log("warn", "chat log append failed", error=str(exc))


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

def render(view, frame_no, width, height, state, chat_input="", minimized=False,
           focused=True, show_rain=True, theme=None, sys_minimized=False, chat_height=None,
           page_selected=0, page_checked=None, show_logs=False):
    view = core.normalize_view(view)
    if state not in tui.VOICE_STATES:
        state = "PROCESSING"
    if view in tui.PAGE_TITLES:
        # 페이지 행·안내는 TUI와 같은 tui_pages 정본이 그린다. 웹의 R은 비 토글이지만
        # scrcpy 페이지는 웹에서도 R이 폰 목록 새로고침이라 page_hint가 매체별로 나눈다.
        # Services 페이지는 구 Monitor 탭의 요약·업데이트 배지·로그 꼬리 5줄을 흡수했다.
        extra = {}
        message = ""
        if view == "services":
            extra = dict(update_info=update_info_snapshot(),
                         log_lines=(tui._read_tail_logs(str(TRAY), limit=5) if show_logs else None),
                         show_logs=show_logs, sys_info=sys_snapshot())
        elif view == "scrcpy":
            # TUI와 같은 페어링 상태 안내: 진행 중이면 '페어링 중...', 끝나면 성공/실패 결과.
            # pair_status 메시지는 코드를 가린 값만 담는다(코드 원문은 상태·화면·로그에 남기지 않는다).
            pst = core.scrcpy_pair_status()
            if pst.get("running"):
                message = "페어링 중..."
            else:
                message = str(pst.get("message") or "")
        return tui.render_page_frame(view, _page_status(view), width=width, height=height,
                                     color=True, theme=theme, selected=page_selected,
                                     hint=tui_pages.page_hint(view, web=True),
                                     message=message, checked=page_checked, **extra)
    if view == "storage":
        return _storage_frame(width, height)
    if view == "voice":
        return tui.render_voice_frame(width=width, height=height,
                                      frame_no=frame_no, state=state, color=True, theme=theme)
    if view == "nexus":
        voice_level, voice_bands, _voice_src = core.resolve_voice_energy(state, frame_no)
        frame = tui.render_nexus_frame(width=width, height=height,
                                       frame_no=frame_no, names=alive_names(),
                                       color=True, voice_state=state,
                                       show_rain=show_rain, chat_log=chat_log,
                                       chat_input=chat_input, minimized=minimized,
                                       focused=focused,
                                       version=_status_snapshot.get("version"),
                                       theme=theme,
                                       sys_info=sys_snapshot(),
                                       sys_minimized=sys_minimized,
                                       chat_height=chat_height,
                                       voice_level=voice_level, voice_bands=voice_bands)
        return _collapse(frame)
    frame = tui.render_screensaver_frame(width=width, height=height,
                                        frame_no=frame_no, names=alive_names(),
                                        color=True, voice_state=state,
                                        show_rain=show_rain,
                                        version=_status_snapshot.get("version"),
                                        theme=theme)
    # 같은 색이 이어지면 리셋+재설정을 지워 프레임 크기를 줄인다
    return _collapse(frame)


def page_sel_meta(view, selected=0, checked=None):
    """프레임을 그린 스냅샷과 같은 목록에서 현재 선택 항목을 돌려준다(웹 Enter 대상 일치).

    페이지 뷰가 아니면 None. `count`·`sel`·`item`은 모두 같은 스냅샷 하나에서
    나오므로 화면에 강조된 행과 웹 Enter가 다루는 항목이 같은 스냅샷을 쓴다.
    """
    view = core.normalize_view(view)
    if view not in tui.PAGE_TITLES:
        return None
    items = tui_pages.page_items(view, _page_status(view), checked)
    count = len(items)
    sel = max(0, min(selected, count - 1)) if count else -1
    meta = {"view": view, "count": count, "sel": sel,
            "item": dict(items[sel]) if sel >= 0 else None}
    if view == "reason" and sel >= 0:
        # TUI Enter 상세와 같은 공용 문구(대표 필드 + 비밀값을 제외한 원본 메타데이터)
        meta["detail"] = tui_pages.reason_detail_text(items[sel])
    if view == "scrcpy":
        # Phones 페어링 입력칸 기본값: 마지막 성공 대상(host:port)만. 6자리 코드는 저장·전달하지 않는다.
        meta["pairTarget"] = core.load_last_pair_target()
    return meta


def nexus_button(width, height, minimized=False, chat_height=None):
    """Nexus 최소화/복원 버튼 자리와 채팅 패널 행 범위(0-based). 레이아웃은 tui.py가 유일 기준."""
    lay = tui.nexus_chat_layout(width, height, minimized, chat_height=chat_height)
    return {"row": lay["button_row"], "col": lay["button_col"],
            "w": lay["button_w"], "action": lay["action"],
            "chat_row": lay["vui_h"], "chat_h": lay["chat_h"],
            "height": lay["height"], "minimized": lay["minimized"],
            "min_h": tui.NEXUS_CHAT_MIN_HEIGHT, "reserve_top": tui.NEXUS_CHAT_TOP_RESERVE}


def nexus_height_command(text):
    return tui.nexus_height_command(text)


def nexus_sys_button(width, height, minimized=False, sys_minimized=False, chat_height=None):
    """Nexus SYS 리소스 패널의 버튼 자리와 박스 영역(0-based). 레이아웃은 tui.nexus_sys_layout 정본."""
    lay = tui.nexus_sys_layout(width, height, minimized, sys_minimized, chat_height=chat_height)
    return {"row": lay["button_row"], "col": lay["button_col"],
            "w": lay["button_w"], "action": lay["action"],
            "mode": lay["mode"], "top": lay["row"], "left": lay["col"],
            "box_w": lay["w"], "box_h": lay["h"]}


def nexus_chat_command(text):
    return tui.nexus_chat_command(text)


def page_html(port, config_path=None):
    active_theme = core.get_tui_theme(config_path=config_path, base_dir=TRAY)
    web_views = list(core.VIEW_ORDER)
    ss = {
        "frameMs": tui.SS_FRAME_INTERVAL * 1000,
        "mainMs": tui.MAIN_INTERVAL * 1000,
        "seed": tui.SS_SEED,
        "aspect": tui.SS_ASPECT,
        "rainRowsPerFrame": tui.SS_RAIN_ROWS_PER_SEC * tui.SS_BASE_INTERVAL,
        "baseMs": tui.SS_BASE_INTERVAL * 1000,
        "rainBodyDist": tui.SS_RAIN_BODY_DIST,
        "rainTailDist": tui.SS_RAIN_TAIL_DIST,
        "speed": tui.SS_SPEED,
        "speedDefault": tui.SS_SPEED_DEFAULT,
        "pulseAmp": tui.SS_PULSE_AMP,
        "drift": tui.SS_DRIFT,
        "colors": tui.SS_COLORS,
        "hintSuffix": tui.SS_HINT_SUFFIX,
        "rainHeadRange": tui.SS_RAIN_HEAD_RANGE,
        "rainWrapExtra": tui.SS_RAIN_WRAP_EXTRA,
        "glyphs": tui.SS_GLYPHS,
        "formula": tui.SS_FORMULA,
        "theme": tui.THEME,
        "baseFont": tui.BASE_FONT_PX,
        "states": list(tui.VOICE_STATES),
        "views": web_views,
        "viewAliases": dict(core.VIEW_ALIASES),
        "pageViews": list(tui_pages.PAGE_TITLES),
        # 탭별 실시간 갱신 주기(ms, null이면 폴링 없음) — core_refresh 단일 정본
        "viewRefreshMs": {name: (None if sec is None else int(round(sec * 1000)))
                          for name, sec in core.VIEW_REFRESH_SECONDS.items()},
        "banner": list(tui.COMPACT_BANNER),
        # 저사양 코드레인 기본값(tray-config.json tui.rain)
        "rain": core.get_tui_rain(config_path=config_path, base_dir=TRAY),
        # Nexus 채팅창 높이(tmp/tui-state.json chatHeight, null이면 자동)
        "chatHeight": core.get_tui_chat_height(config_path=config_path, base_dir=TRAY),
        "chatMinH": tui.NEXUS_CHAT_MIN_HEIGHT,
        "chatReserveTop": tui.NEXUS_CHAT_TOP_RESERVE,
        # 웹 Nexus 채팅 이력(GET /api/chat)과 화면 유지 줄 수 — core 채팅 로그 정본
        "chatMax": core.CHAT_LOG_DISPLAY_LIMIT,
        # M11 탭 색 정본(tools/m11-opentui/src/theme.ts)을 그대로 주입한다
        "m11": {
            "extColors": dict(M11_EXT_COLORS),
            "dirColor": M11_DIR_COLOR,
            "defaultFileColor": M11_DEFAULT_FILE_COLOR,
            "sortDefault": M11_DEFAULT_SORT,
            "sortModes": list(M11_SORT_MODES),
            "previewMaxBytes": M11_PREVIEW_MAX_BYTES,
            "previewMaxLines": M11_PREVIEW_MAX_LINES,
            # 3단계 CLI 에이전트 연동 한도(서버 m11_run_agent와 같은 상수를 주입한다)
            "agent": {
                "maxPaths": tui_m11.M11_AGENT_MAX_PATHS,
                "maxPrompt": tui_m11.M11_AGENT_PROMPT_MAX,
                "timeoutSeconds": tui_m11.M11_AGENT_TIMEOUT,
            },
        },
        # Macros 탭: 웹 실행(apply)은 tray-config.json macros.webApply=true일 때만 허용
        "macros": {
            "webApply": macros.web_apply_enabled(config_path or os.path.join(str(TRAY), "tray-config.json")),
        },
        "minW": tui.MIN_TERM_W,
        "minH": tui.MIN_TERM_H,
        "padW": tui.VIEWPORT_PAD_W,
        "padH": tui.VIEWPORT_PAD_H,
        "loadingPulseMs": 1150,
        "loadingFrames": tui.SPINNER_FRAMES,
        "versionLabel": core.get_version(TRAY).get("label", ""),
        # 화면 전환키는 TUI와 같은 tray-config.json(tui.keybindings) 단일 정본을 쓴다
        "keybindings": core.load_tui_keybindings(config_path=config_path, base_dir=TRAY),
        # 테마도 TUI와 같은 tray-config.json(tui.theme) 정본을 쓴다
        "themeName": active_theme,
        "themeNames": list(core.THEME_NAMES),
        "themeLabels": {name: str(pal.get("label") or name) for name, pal in core.THEMES.items()},
        # M11 등 웹 DOM 화면의 크롬·패널 색이 따를 활성 테마 팔레트(core.THEMES 정본 그대로)
        "themePalette": core.get_theme_palette(active_theme),
    }
    # 탭 버튼은 core.VIEW_ORDER → tui.APP_SHELL_TABS 정본에서 파생한다(라벨 드리프트 방지).
    tab_defs = [{"view": wv, "label": t["label"]}
                for wv, t in zip(web_views, tui.APP_SHELL_TABS)]
    tabs = "\n".join(
        f'  <button data-view="{t["view"]}"{" class=\"on\"" if i == 0 else ""}>{t["label"]}</button>'
        for i, t in enumerate(tab_defs))
    theme_btns="\n".join(f'    <button data-set-theme="{n}" aria-pressed="false">{core.THEMES[n].get("label",n)} ({n})</button>' for n in core.THEME_NAMES)
    return (PAGE.replace("__VIEW_TABS__",tabs).replace("__THEME_BUTTONS__",theme_btns)
            .replace("__RAIN_GLYPHS_JSON__", json.dumps(tui.RAIN_GLYPHS))
            .replace("__SS_JSON__", json.dumps(ss, ensure_ascii=False))
            .replace("__MONITOR_PORT__", str(port))
            .replace("__PORT__", str(port))
            .replace("__BASE_FONT__", str(tui.BASE_FONT_PX)))
