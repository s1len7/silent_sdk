# M11 탭(듀얼 패널): 웹 M11 탭과 같은 web/tui_page.m11_listing() 목록을 그린다.
# 크롬·테두리·머리글·상태줄·단축키줄은 활성 테마 팔레트(core.THEMES)를 따르고,
# 파일명 확장자색은 오리지날 Mdir III 색(tui_page.M11_EXT_COLORS, theme.ts 정본)을 그대로 쓴다.
# 2단계 파일 쓰기(복사·이동·폴더 만들기·확인 후 삭제)의 핵심 로직도 이 모듈에 둔다.


from __future__ import annotations

from pathlib import Path
import errno
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error

import core
from tui_repo import repo_size_root
from tui_style import (
    _bg_code,
    _bg_fg_code,
    _c,
    _clip,
    _disp_width,
    _pad,
    _theme_palette,
    _use_color,
)


M11_TUI_SORTS = ("name", "ext", "size", "date", "none")
M11_TUI_SORT_LABELS = {"name": "Name", "ext": "Ext", "size": "Size", "date": "Date", "none": "None"}
M11_MENU_ITEMS = (
    ("Enter/l", "열기"), ("Bksp/h", "상위"), ("↑↓/jk", "이동"), ("Space", "선택"),
    ("c/F5", "복사"), ("m/F6", "이동"), ("K/F7", "폴더"), ("R/F2", "이름"), ("d/F8", "삭제"),
    ("v/F3", "보기"), ("e", "에이전트"), ("[ ]", "루트"), ("/·영문", "찾기"), ("^L/n", "다음"),
    ("t", "정렬"), ("o", "방향"), ("x", "숨김"), ("a", "전체"), ("*", "반전"),
    ("r", "새로고침"), ("b", "터미널 m11"), ("Esc/q", "복귀"),
)
M11_PREVIEW_MENU_ITEMS = (
    ("v/Esc", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지"),
)
M11_OP_MENU_ITEMS = (("Enter", "실행"), ("Esc", "취소"), ("Bksp", "지우기"))
M11_DELETE_MENU_ITEMS = (("y", "삭제 확인"), ("그 외", "취소"))
M11_AGENT_MENU_ITEMS = (("Esc", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지"))
M11_AGENT_OP_MENU_ITEMS = (("Enter", "실행"), ("Tab", "에이전트"), ("Esc", "취소"))
# 2단계 파일 쓰기: 허용 루트 경계 안에서만 복사·이동·이름 변경·폴더 만들기·삭제를 한다.
M11_WRITE_OPS = ("copy", "move", "rename", "mkdir", "delete")
# 3단계 CLI 에이전트 연동: 새 셸 실행기를 만들지 않고 agent-bridge(/v1/chat/completions)만 쓴다.
M11_AGENT_MAX_PATHS = 20
M11_AGENT_PROMPT_MAX = 2000
M11_AGENT_MESSAGE_MAX_BYTES = 8 * 1024
M11_AGENT_REPLY_MAX_BYTES = 32 * 1024
M11_AGENT_REPLY_MAX_LINES = 200
M11_AGENT_TIMEOUT = 120
M11_AGENT_ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# 서버 프로세스 전역 실행 락: 동시에 1건만 실행하고 점유 중이면 409.
M11_AGENT_LOCK = threading.Lock()
M11_FALLBACK_FILE_RGB = (170, 170, 170)  # theme.ts gray (#AAAAAA) — listing.color가 없을 때만
M11_FALLBACK_DIR_RGB = (170, 85, 0)      # theme.ts brown (#AA5500)


def _load_tui_page_module():
    """web/tui_page.py를 늦게 불러온다(tui_page가 tui를 import하므로 순환 import 방지)."""
    base = str(Path(__file__).resolve().parent)
    if base not in sys.path:
        sys.path.insert(0, base)
    try:
        from web import tui_page as mod  # type: ignore
        return mod
    except Exception:
        import tui_page as mod  # type: ignore
        return mod


def find_m11_launcher(root=None):
    """터미널에서 실행할 외부 m11을 찾는다: m11-opentui(bun) → tools/m11 Go 바이너리/스크립트."""
    root_path = Path(root) if root is not None else repo_size_root()
    open_dir = root_path / "tools" / "m11-opentui"
    if (open_dir / "package.json").is_file():
        bun = shutil.which("bun")
        if bun:
            return {"kind": "m11-opentui", "cmd": [bun, "run", "start"], "cwd": str(open_dir)}
    m11_dir = root_path / "tools" / "m11"
    for rel in ("m11.exe", "m11", "m.exe", "m", "bin/m11.exe", "bin/m11", "bin/m.exe", "bin/m"):
        cand = m11_dir / rel
        if cand.is_file():
            return {"kind": "m11-go", "cmd": [str(cand)], "cwd": str(root_path)}
    script_groups = (("run.ps1", "m11.ps1"), ("run.sh", "m11.sh"))
    if os.name != "nt":
        script_groups = (("run.sh", "m11.sh"), ("run.ps1", "m11.ps1"))
    for group in script_groups:
        for rel in group:
            cand = m11_dir / rel
            if not cand.is_file():
                continue
            if rel.endswith(".ps1"):
                cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(cand)]
            else:
                cmd = ["sh", str(cand)]
            return {"kind": "m11-script", "cmd": cmd, "cwd": str(root_path)}
    return None


def launch_m11(root=None, *, run=False):
    """M11 탭에서 외부 m11을 실행한다. 없으면 None을 돌려주고 내장 읽기 전용 화면으로 폴백한다."""
    spec = find_m11_launcher(root)
    if spec is None:
        return None
    if run:
        try:
            subprocess.call(spec["cmd"], cwd=spec.get("cwd"))
        except OSError:
            return None
        spec = dict(spec)
        spec["launched"] = True
    return spec


def m11_quick_indices(entries, query):
    """이름에 query가 부분일치(대소문자 무시)하는 항목 인덱스. '..' 상위 항목은 제외."""
    needle = str(query or "").strip().lower()
    if not needle:
        return []
    out = []
    for idx, entry in enumerate(entries or []):
        if not isinstance(entry, dict) or entry.get("is_up"):
            continue
        if needle in str(entry.get("name") or "").lower():
            out.append(idx)
    return out


def m11_quick_jump(entries, query, start=0):
    """start(포함)부터 순환하며 query와 맞는 첫 항목 인덱스. 없으면 -1."""
    hits = m11_quick_indices(entries, query)
    if not hits or not entries:
        return -1
    hit_set = set(hits)
    total = len(entries)
    start = int(start) % total
    for offset in range(total):
        idx = (start + offset) % total
        if idx in hit_set:
            return idx
    return -1


def _m11_selectable_rels(entries):
    out = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("is_up"):
            continue
        rel = str(entry.get("rel") or entry.get("name") or "")
        if rel:
            out.append(rel)
    return out


def m11_select_all(entries, selected):
    """전체 선택/해제 토글('..' 제외). 모두 선택돼 있으면 해제, 아니면 전체 선택."""
    picked = set(selected or ())
    rels = _m11_selectable_rels(entries)
    if rels and all(rel in picked for rel in rels):
        for rel in rels:
            picked.discard(rel)
    else:
        for rel in rels:
            picked.add(rel)
    return picked


def m11_invert_selection(entries, selected):
    """선택 반전('..' 제외)."""
    picked = set(selected or ())
    for rel in _m11_selectable_rels(entries):
        if rel in picked:
            picked.discard(rel)
        else:
            picked.add(rel)
    return picked


def m11_toggle_reverse(reverse):
    """정렬 오름/내림차순 전환."""
    return not bool(reverse)


def m11_sort_indicator(sort, reverse):
    """상태줄 정렬 표시(예: 'Name ↓')."""
    label = M11_TUI_SORT_LABELS.get(str(sort or "name"), str(sort or "name"))
    return label + (" ↓" if reverse else " ↑")


def m11_op_targets(entries, cursor, selected):
    """파일 작업 대상 rel 목록: 선택 항목이 있으면 선택, 없으면 커서 항목('..' 제외)."""
    entries = list(entries or [])
    valid = {str(e.get("rel") or "") for e in entries
             if isinstance(e, dict) and not e.get("is_up")}
    valid.discard("")
    picked = [str(r) for r in (selected or ()) if str(r) in valid]
    if picked:
        return picked
    try:
        idx = int(cursor)
    except (TypeError, ValueError):
        idx = -1
    if 0 <= idx < len(entries):
        entry = entries[idx]
        if isinstance(entry, dict) and not entry.get("is_up"):
            rel = str(entry.get("rel") or "")
            if rel in valid:
                return [rel]
    return []


def m11_dir_input(panel_path=""):
    """복사·이동·폴더 만들기 입력칸 기본값: 현재 패널 경로(끝에 '/')."""
    text = str(panel_path or "").replace("\\", "/").strip("/")
    return (text + "/") if text else "./"


def m11_rename_target(rel, new_name):
    """같은 폴더 안에서 이름만 바꾼 대상 rel 경로. 이름에 경로 구분자는 허용하지 않는다."""
    name = str(new_name or "").strip()
    if (not name or name in (".", "..") or "/" in name or "\\" in name
            or ":" in name or "\0" in name):
        raise _m11_error(400, "invalid name")
    base = str(rel or "").replace("\\", "/").strip("/")
    if "/" in base:
        return base.rsplit("/", 1)[0] + "/" + name
    return name


def m11_cycle_root(roots, current, step):
    """roots 목록에서 current의 앞/뒤 루트로 순환한다. 반환은 (index, root)."""
    items = list(roots or [])
    if not items:
        return 0, current
    try:
        idx = items.index(current)
    except ValueError:
        idx = 0
    idx = (idx + (1 if int(step) >= 0 else -1)) % len(items)
    return idx, items[idx]


def m11_agent_targets(entries, cursor, selected):
    """에이전트에게 보낼 대상 rel 목록: Phase 2 m11_op_targets와 같은 규칙(선택 우선, 없으면 커서)."""
    return m11_op_targets(entries, cursor, selected)


def _m11_agent_prompt_text(prompt):
    if not isinstance(prompt, str):
        raise _m11_error(400, "prompt must be a string")
    text = prompt.strip()
    if not text:
        raise _m11_error(400, "prompt is required")
    if len(text) > M11_AGENT_PROMPT_MAX:
        raise _m11_error(413, "prompt is too long")
    return text


def _m11_agent_path_items(paths):
    if isinstance(paths, str) or not isinstance(paths, (list, tuple)):
        raise _m11_error(400, "paths must be a list of strings")
    items = list(paths)
    if not items:
        raise _m11_error(400, "paths are required")
    if len(items) > M11_AGENT_MAX_PATHS:
        raise _m11_error(413, "too many paths")
    for value in items:
        if not isinstance(value, str):
            raise _m11_error(400, "paths must be a list of strings")
    return items


def _m11_agent_check_path_text(raw):
    """경로 문자열에 NUL·제어문자·백틱이 있으면 400(원시 문자열을 펜스에 넣지 않는다)."""
    text = str(raw if raw is not None else "")
    if not text.strip():
        raise _m11_error(400, "path is required")
    if "`" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise _m11_error(400, "invalid path")
    return text


def _m11_agent_paths(paths, root):
    """paths를 1·2단계 경계(_m11_resolve_inside)로 검증해 루트 상대 POSIX 경로로 정규화한다.

    '..' 400, 루트 이탈·심볼릭 링크 탈출 403, 없음 404, 루트 자체·빈 값 400.
    """
    root_path = Path(root) if root is not None else _m11_root_path(None)
    page = _m11_page_mod()
    out = []
    for raw in _m11_agent_path_items(paths):
        text = _m11_agent_check_path_text(raw)
        resolved = page._m11_resolve_inside(text, root_path)
        if resolved == root_path:
            raise _m11_error(400, "repository root cannot be attached")
        rel = _m11_agent_check_path_text(resolved.relative_to(root_path).as_posix())
        if rel not in out:
            out.append(rel)
    return out


def m11_agent_message(prompt, paths):
    """프롬프트와 정규화된 경로 목록으로 최종 메시지를 만든다(경로는 코드 펜스 안에 줄당 하나)."""
    text = _m11_agent_prompt_text(prompt)
    items = [str(p) for p in (paths or [])]
    if not items:
        raise _m11_error(400, "paths are required")
    message = (text + "\n\n"
               + "Attached paths (relative to the allowed root):\n"
               + "```text\n" + "\n".join(items) + "\n```")
    if len(message.encode("utf-8")) > M11_AGENT_MESSAGE_MAX_BYTES:
        raise _m11_error(413, "message is too large")
    return message


def _m11_agent_normalize(raw):
    """agents_fn 결과(문자열·dict 목록)를 {alias, id, label} 목록으로 정규화한다."""
    agents = []
    seen = set()
    for item in raw or []:
        if isinstance(item, str):
            alias, model_id = item.strip(), item.strip()
        elif isinstance(item, dict):
            alias = str(item.get("alias") or item.get("id") or "").strip()
            model_id = str(item.get("id") or alias).strip()
        else:
            continue
        if not alias or alias in seen or not M11_AGENT_ALIAS_RE.fullmatch(alias):
            continue
        seen.add(alias)
        agents.append({"alias": alias, "id": model_id or alias, "label": alias})
    return agents


def _m11_agent_raw_aliases(raw):
    """agents_fn 결과에서 M11 표시용 형식 필터 전의 활성 별칭(=bridge가 실행할 수 있는 별칭)을 모은다."""
    out = []
    for item in raw or []:
        if isinstance(item, str):
            alias = item.strip()
        elif isinstance(item, dict):
            alias = str(item.get("alias") or item.get("id") or "").strip()
        else:
            continue
        if alias and alias not in out:
            out.append(alias)
    return out


def m11_list_agents(base_dir=None, agents_fn=None):
    """agent-bridge /v1/models의 활성 별칭 목록. 브리지가 없으면 bridge:false로 화면을 유지한다."""
    fn = agents_fn or core.list_agent_models
    try:
        raw = fn(base_dir)
    except Exception:  # 설정 없음·연결 실패·인증 실패는 모두 '브리지 없음'으로 안내한다
        return {"bridge": False, "agents": [], "default": "", "active_aliases": [],
                "error": "agent bridge unavailable"}
    if isinstance(raw, dict) and isinstance(raw.get("agents"), list):
        raw_items = raw.get("agents")
        agents = _m11_agent_normalize(raw_items)
        active = raw.get("active_aliases")
        active_aliases = ([str(a).strip() for a in active if str(a).strip()]
                          if isinstance(active, list) else _m11_agent_raw_aliases(raw_items))
        default = str(raw.get("default") or "").strip()
        return {"bridge": bool(raw.get("bridge", True)), "agents": agents,
                "default": default or (agents[0]["alias"] if agents else ""),
                "active_aliases": active_aliases}
    agents = _m11_agent_normalize(raw)
    return {"bridge": True, "agents": agents,
            "default": agents[0]["alias"] if agents else "",
            "active_aliases": _m11_agent_raw_aliases(raw)}


def m11_clip_reply(text):
    """에이전트 답변을 32KB·200줄로 자른다(truncated·line_count·bytes 포함)."""
    raw = "" if text is None else str(text)
    truncated = False
    data = raw.encode("utf-8")
    if len(data) > M11_AGENT_REPLY_MAX_BYTES:
        raw = data[:M11_AGENT_REPLY_MAX_BYTES].decode("utf-8", "ignore")
        truncated = True
    lines = raw.splitlines()
    if len(lines) > M11_AGENT_REPLY_MAX_LINES:
        lines = lines[:M11_AGENT_REPLY_MAX_LINES]
        raw = "\n".join(lines)
        truncated = True
    return {"text": raw, "truncated": truncated,
            "line_count": len(lines), "bytes": len(raw.encode("utf-8"))}


def m11_run_agent(agent, prompt, paths, *, root=None, base_dir=None,
                  timeout=M11_AGENT_TIMEOUT, chat_fn=None, agents_fn=None):
    """허용된 별칭·경로로 agent-bridge에 프롬프트 하나를 보내고 답변을 클램프해 돌려준다.

    실행 경로는 agent-bridge 하나뿐이다(hub는 셸 명령을 만들지 않는다).
    전역 락으로 동시 1건만 실행하며 점유 중이면 409다. 프롬프트·답변 본문은 로그에 남기지 않는다.
    """
    root_path = _m11_root_path(root)
    if not isinstance(agent, str) or not M11_AGENT_ALIAS_RE.fullmatch(agent.strip()):
        raise _m11_error(400, "invalid agent alias")
    agent = agent.strip()
    text = _m11_agent_prompt_text(prompt)
    normalized = _m11_agent_paths(paths, root_path)
    message = m11_agent_message(text, normalized)
    info = m11_list_agents(base_dir=base_dir, agents_fn=agents_fn)
    if not info.get("bridge"):
        raise _m11_error(503, "agent bridge unavailable")
    allowed = {str(a.get("alias") or "") for a in info.get("agents") or []}
    if agent not in allowed:
        raise _m11_error(400, "agent is not available: " + agent)
    # 표시 목록은 M11 형식만 남기지만, fallback 실행 가능 여부는 bridge의 전체 활성 별칭으로 판단한다
    active_aliases = set(info.get("active_aliases") or allowed)
    expected_dirs = core.agent_bridge_working_directories(
        agent, base_dir=base_dir, active_aliases=active_aliases)
    if any(os.path.normcase(d) != os.path.normcase(str(root_path)) for d in expected_dirs):
        raise _m11_error(400, "root does not match the agent working directory")
    fn = chat_fn or core.send_agent_chat
    if not M11_AGENT_LOCK.acquire(blocking=False):
        raise _m11_error(409, "agent is already running")
    started = time.monotonic()
    path_error = _m11_page_mod().M11PathError
    try:
        try:
            res = fn(message, model=agent, base_dir=base_dir, timeout=timeout)
        except path_error:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise _m11_error(429, "agent bridge is busy")
            raise _m11_error(502, "agent bridge error (HTTP %d)" % int(exc.code or 502))
        except (TimeoutError, socket.timeout):
            raise _m11_error(504, "agent timed out")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise _m11_error(504, "agent timed out")
            raise _m11_error(502, "agent bridge unavailable")
        except Exception:
            raise _m11_error(502, "agent failed")
    finally:
        M11_AGENT_LOCK.release()
    elapsed_ms = int(round((time.monotonic() - started) * 1000))
    reply = res.get("reply") if isinstance(res, dict) else res
    if reply is None:
        raise _m11_error(502, "invalid agent reply")
    clipped = m11_clip_reply(reply)
    return {
        "ok": True, "agent": agent, "reply": clipped["text"],
        "truncated": clipped["truncated"], "line_count": clipped["line_count"],
        "bytes": clipped["bytes"], "paths": normalized,
        "elapsed_ms": elapsed_ms, "root": str(root_path),
    }


def _m11_page_mod():
    return _load_tui_page_module()


def _m11_error(status, message):
    return _m11_page_mod().M11PathError(status, message)


def _m11_root_path(root=None):
    return _m11_page_mod().m11_root(root)


def _m11_raw_parts(raw, *, label="path", allow_current=False):
    """쓰기 경로 문자열을 '/' 구분 조각으로 나눈다. '..' 400, 빈 경로 400."""
    text = "" if raw is None else str(raw)
    if not text.strip():
        raise _m11_error(400, "%s is required" % label)
    if "\0" in text:
        raise _m11_error(400, "invalid path")
    text = text.replace("\\", "/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise _m11_error(400, "parent traversal is not allowed")
    if not parts and not allow_current:
        raise _m11_error(400, "%s is required" % label)
    return text, parts


def _m11_candidate(text, parts, root):
    if text.startswith("/") or (len(text) > 1 and text[1] == ":"):
        return Path(text)
    return root.joinpath(*parts)


def _m11_inside(path, root):
    return path == root or root in path.parents


def _m11_rel_label(path, root):
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return Path(path).name


def _m11_source_path(raw, root):
    """쓰기 원본 경로 하나를 검증한다. 반환은 (작업용 경로, 해석된 실제 경로)."""
    page = _m11_page_mod()
    text, parts = _m11_raw_parts(raw)
    lexical = _m11_candidate(text, parts, root)
    if lexical.is_symlink():
        # 끊어진 심볼릭 링크도 링크 자체는 지우거나 이름을 바꿀 수 있다(경계만 검사).
        real = Path(os.path.realpath(str(lexical)))
        if not _m11_inside(real, root):
            raise _m11_error(403, "path escapes repository root")
        return lexical, real
    resolved = page._m11_resolve_inside(raw, root)  # '..' 400, 경계 이탈 403, 없음 404
    if resolved == root:
        raise _m11_error(400, "repository root cannot be modified")
    return lexical, resolved


def _m11_dest_info(raw, root):
    """쓰기 대상 경로(아직 없어도 됨)를 검증한다.

    반환은 (작업용 경로, 이미 존재하는지, 존재하는 디렉터리인지, 끝 슬래시 여부).
    """
    text, parts = _m11_raw_parts(raw, label="destination", allow_current=True)
    trailing = text.endswith("/")
    if not parts:
        # '.' 또는 './'는 현재 루트 디렉터리 자체를 가리킨다. '/' 등은 아래 부모 검사에서 403.
        return (root, True, True, True) if text in (".", "./") else _m11_check_dest(Path(text), root, trailing)
    return _m11_check_dest(_m11_candidate(text, parts, root), root, trailing)


def _m11_check_dest(candidate, root, trailing):
    parent_real = Path(os.path.realpath(str(candidate.parent)))
    if not _m11_inside(parent_real, root):
        raise _m11_error(403, "path escapes repository root")
    if not parent_real.is_dir():
        raise _m11_error(404, "destination directory not found")
    exists = candidate.exists() or candidate.is_symlink()
    if exists and not _m11_inside(Path(os.path.realpath(str(candidate))), root):
        raise _m11_error(403, "path escapes repository root")
    is_dir = bool(exists and candidate.is_dir())
    return candidate, exists, is_dir, trailing


def _m11_src_list(src):
    if isinstance(src, str):
        raw = [src]
    elif isinstance(src, (list, tuple)):
        raw = list(src)
    else:
        raise _m11_error(400, "src is required")
    if not raw:
        raise _m11_error(400, "src is required")
    items = []
    for value in raw:
        if not isinstance(value, str):
            raise _m11_error(400, "src must be a string or list of strings")
        if value not in items:
            items.append(value)
    return items


def _m11_fs_error(exc, action, rel=""):
    """OSError를 HTTP 상태가 있는 M11PathError로 바꾼다."""
    code = getattr(exc, "errno", None)
    label = (" " + rel) if rel else ""
    if isinstance(exc, FileExistsError) or code == errno.EEXIST:
        return _m11_error(409, "destination already exists:" + label)
    if isinstance(exc, PermissionError) or code in (errno.EACCES, errno.EPERM, errno.EROFS):
        return _m11_error(403, "permission denied:" + label)
    if code == errno.ENOTEMPTY:
        return _m11_error(409, "directory is not empty:" + label)
    if code == errno.ENOENT:
        return _m11_error(404, "path not found:" + label)
    if isinstance(exc, (IsADirectoryError, NotADirectoryError)) or code in (
            errno.EISDIR, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG):
        return _m11_error(400, "%s failed: invalid target" % action + label)
    return _m11_error(500, "%s failed:" % action + label + " " + str(exc)[:160])


def _m11_plan_sources(src, dest_raw, root):
    """copy/move 계획을 검증한다. 덮어쓰기는 하지 않는다(대상이 있으면 409)."""
    items = _m11_src_list(src)
    dest_candidate, dest_exists, dest_is_dir, dest_trailing = _m11_dest_info(dest_raw, root)
    into_dir = bool(dest_exists and dest_is_dir)
    if len(items) > 1 and not into_dir:
        raise _m11_error(400, "destination must be an existing directory for multiple sources")
    if dest_trailing and not into_dir:
        raise _m11_error(404, "destination directory not found")
    plan = []
    seen_targets = set()
    for raw in items:
        src_lex, src_res = _m11_source_path(raw, root)
        target = (dest_candidate / src_lex.name) if into_dir else dest_candidate
        target_rel = _m11_rel_label(target, root)
        target_key = os.path.normcase(os.path.abspath(str(target)))
        if target_key in seen_targets:
            raise _m11_error(409, "duplicate destination: " + target_rel)
        if target.exists() or target.is_symlink():
            raise _m11_error(409, "destination already exists: " + target_rel)
        if src_res.is_dir() and not src_lex.is_symlink():
            target_parent_real = Path(os.path.realpath(str(target.parent)))
            if target_parent_real == src_res or src_res in target_parent_real.parents:
                raise _m11_error(400, "cannot copy or move a directory into itself")
        seen_targets.add(target_key)
        plan.append((src_lex, src_res, target, target_rel))
    return plan


def _m11_copy_file_exclusive(src, target):
    """대상 파일을 O_EXCL로 새로 만들어 복사한다(이미 있으면 FileExistsError)."""
    fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, "wb") as dst, open(str(src), "rb") as fsrc:
            shutil.copyfileobj(fsrc, dst)
    except Exception:
        try:
            os.unlink(str(target))
        except OSError:  # cleanup failure must not hide the original copy error
            pass
        raise
    shutil.copystat(str(src), str(target))


def _m11_copy_tree_exclusive(src, target):
    """같은 부모의 임시 폴더에 복사한 뒤 rename해 실패 시 반쪽 대상이 남지 않게 한다."""
    tmp = Path(tempfile.mkdtemp(prefix=".m11copy-", dir=str(target.parent)))
    try:
        shutil.copytree(str(src), str(tmp), symlinks=True, dirs_exist_ok=True)
        os.rename(str(tmp), str(target))
    except Exception:
        shutil.rmtree(str(tmp), ignore_errors=True)
        raise


def m11_copy(src, dest, *, root=None):
    """허용 루트 안에서 파일·폴더를 복사한다(덮어쓰기 없음)."""
    root_path = _m11_root_path(root)
    plan = _m11_plan_sources(src, dest, root_path)
    copied = []
    for src_lex, src_res, target, target_rel in plan:
        try:
            if src_lex.is_symlink():
                os.symlink(os.readlink(str(src_lex)), str(target))
            elif src_res.is_dir():
                _m11_copy_tree_exclusive(src_lex, target)
            else:
                mode = os.stat(str(src_lex)).st_mode
                if not stat.S_ISREG(mode):
                    raise _m11_error(400, "not a regular file: " + target_rel)
                _m11_copy_file_exclusive(src_lex, target)
        except OSError as exc:
            raise _m11_fs_error(exc, "copy", target_rel)
        copied.append(target_rel)
    return {"ok": True, "op": "copy", "copied": copied, "count": len(copied),
            "root": str(root_path)}


def m11_move(src, dest, *, root=None):
    """허용 루트 안에서 파일·폴더를 이동·이름 변경한다(덮어쓰기 없음)."""
    root_path = _m11_root_path(root)
    plan = _m11_plan_sources(src, dest, root_path)
    moved = []
    for src_lex, src_res, target, target_rel in plan:
        try:
            shutil.move(str(src_lex), str(target))
        except OSError as exc:
            raise _m11_fs_error(exc, "move", target_rel)
        except shutil.Error as exc:
            raise _m11_error(400, "move failed: " + str(exc)[:160])
        moved.append(target_rel)
    return {"ok": True, "op": "move", "moved": moved, "count": len(moved),
            "root": str(root_path)}


def m11_rename(src, new_name, *, root=None):
    """같은 폴더 안에서 이름만 바꿔다. 새 이름이 이미 있으면 409(컨테이너 해석 안 함)."""
    if not isinstance(src, str):
        raise _m11_error(400, "src must be a single path")
    root_path = _m11_root_path(root)
    src_lex, src_res = _m11_source_path(src, root_path)
    src_rel = _m11_rel_label(src_lex, root_path)
    dest_rel = m11_rename_target(src_rel, new_name)
    target = root_path.joinpath(*dest_rel.split("/"))
    parent_real = Path(os.path.realpath(str(target.parent)))
    if not _m11_inside(parent_real, root_path):
        raise _m11_error(403, "path escapes repository root")
    if target.exists() or target.is_symlink():
        raise _m11_error(409, "destination already exists: " + dest_rel)
    if src_res.is_dir() and not src_lex.is_symlink():
        if parent_real == src_res or src_res in parent_real.parents:
            raise _m11_error(400, "cannot copy or move a directory into itself")
    try:
        shutil.move(str(src_lex), str(target))
    except OSError as exc:
        raise _m11_fs_error(exc, "rename", dest_rel)
    except shutil.Error as exc:
        raise _m11_error(400, "rename failed: " + str(exc)[:160])
    return {"ok": True, "op": "rename", "from": src_rel, "moved": [dest_rel],
            "count": 1, "root": str(root_path)}


def m11_mkdir(dest, *, root=None):
    """허용 루트 안에 새 폴더 하나를 만든다(부모 폴더는 이미 있어야 한다)."""
    root_path = _m11_root_path(root)
    candidate, exists, _is_dir, _trailing = _m11_dest_info(dest, root_path)
    rel = _m11_rel_label(candidate, root_path)
    if candidate == root_path or exists:
        raise _m11_error(409, "destination already exists: " + (rel or "."))
    try:
        os.mkdir(str(candidate))
    except OSError as exc:
        raise _m11_fs_error(exc, "mkdir", rel)
    return {"ok": True, "op": "mkdir", "path": rel, "root": str(root_path)}


def m11_delete(src, *, root=None, confirm=False, recursive=False):
    """확인(confirm=True)을 받은 뒤에만 삭제한다. 비어 있지 않은 폴더는 recursive=True가 필요하다."""
    if confirm is not True:
        raise _m11_error(400, "delete requires explicit confirmation")
    root_path = _m11_root_path(root)
    items = []
    resolved_paths = []
    for raw in _m11_src_list(src):
        src_lex, src_res = _m11_source_path(raw, root_path)
        rel = _m11_rel_label(src_lex, root_path)
        key = Path(os.path.abspath(str(src_lex))) if src_lex.is_symlink() else src_res
        if any(key == other or other in key.parents or key in other.parents
               for other in resolved_paths):
            raise _m11_error(400, "overlapping delete targets")
        resolved_paths.append(key)
        if not src_lex.is_symlink() and src_res.is_dir():
            try:
                non_empty = any(src_lex.iterdir())
            except OSError as exc:
                raise _m11_fs_error(exc, "delete", rel)
            if non_empty and not recursive:
                raise _m11_error(409, "directory is not empty: " + rel)
        items.append((src_lex, rel))
    deleted = []
    for src_lex, rel in items:
        try:
            if src_lex.is_symlink() or not src_lex.is_dir():
                os.unlink(str(src_lex))
            elif recursive:
                shutil.rmtree(str(src_lex))
            else:
                os.rmdir(str(src_lex))
        except OSError as exc:
            raise _m11_fs_error(exc, "delete", rel)
        deleted.append(rel)
    return {"ok": True, "op": "delete", "deleted": deleted, "count": len(deleted),
            "root": str(root_path)}


def _m11_left_pad(text, width):
    return (" " * max(0, width - _disp_width(text))) + text


def _m11_hex_rgb(value, fallback):
    """'#RRGGBB' 색 문자열을 RGB 튜플로 바꾼다. 형식이 다르면 fallback."""
    text = str(value or "")
    if len(text) == 7 and text.startswith("#"):
        try:
            return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
        except ValueError:
            return fallback
    return fallback


def _m11_paint(text, bg, fg, color_on, bold=False):
    if not color_on:
        return text
    return _c(text, _bg_fg_code(bg, fg, bold), True)


def _m11_bg_fill(count, bg, color_on):
    if count <= 0:
        return ""
    return _c(" " * count, _bg_code(bg), True) if color_on else " " * count


def _m11_fit(content, width, bg, color_on):
    """ANSI가 섞인 content를 width칸에 맞추고 남는 칸을 패널 배경색으로 채운다."""
    clipped = _clip(content, width)
    gap = max(0, width - _disp_width(clipped))
    return clipped + _m11_bg_fill(gap, bg, color_on)


def _m11_panel_side(lines, entries, *, panel_w, cursor, selected, show_cursor, title_text,
                    error="", pal=None, color_on=False, active=False,
                    default_file_rgb=M11_FALLBACK_FILE_RGB, default_dir_rgb=M11_FALLBACK_DIR_RGB,
                    start=0):
    """M11 듀얼 패널 한 쪽(테두리 포함 panel_w칸)을 테마 색으로 채운다."""
    pal = pal or _theme_palette(None)
    bg = pal["bg"]
    border_rgb = pal["border_bright"] if active else pal["border"]
    inner = max(4, panel_w - 2)
    left_part = _clip(f"═ {title_text} ", inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", panel_w), panel_w)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", panel_w), panel_w)
    name_w = max(6, inner - 32)
    head = (" " + _pad(_clip("Name", name_w), name_w) + " " + _pad("Ext", 4) + " "
            + _m11_left_pad("Size", 10) + " " + _pad("Modified", 14))

    def box_row(content):
        bar = _m11_paint("║", bg, border_rgb, color_on, active)
        return bar + _m11_fit(content, inner, bg, color_on) + bar

    lines.append(_m11_paint(top, bg, border_rgb, color_on, active))
    lines.append(box_row(_m11_paint(_pad(_clip(head, inner), inner), bg, pal["accent"], color_on, True)))
    if error and not entries:
        msg = _pad(_clip("  오류: " + str(error), inner), inner)
        lines.append(box_row(_m11_paint(msg, bg, pal["down"], color_on, True)))
    for offset, entry in enumerate(entries):
        is_cursor = bool(show_cursor) and (start + offset) == cursor
        mark = "▸" if is_cursor else " "
        is_selected = bool(selected) and entry.get("rel") in selected
        if is_selected:
            mark = "*"
        name = ".." if entry.get("is_up") else str(entry.get("name") or "")
        ext = "" if entry.get("is_up") else str(entry.get("ext") or "")
        size_text = str(entry.get("size_text") or "")
        time_text = str(entry.get("time") or "")
        name_area = (mark + _pad(_clip(name, name_w), name_w) + " "
                     + _pad(_clip(ext, 4), 4))
        meta_area = (" " + _m11_left_pad(_clip(size_text, 10), 10)
                     + " " + _pad(_clip(time_text, 14), 14))
        entry_fallback = default_dir_rgb if (entry.get("is_dir") or entry.get("is_up")) else default_file_rgb
        entry_rgb = _m11_hex_rgb(entry.get("color"), entry_fallback)
        if is_cursor:
            # 현재 커서 행만 테마 선택 막대 색으로 강조한다(다른 행까지 칠하지 않는다)
            row = _m11_paint(name_area + meta_area, pal["sel_bg"], pal["sel_fg"], color_on, True)
        elif is_selected:
            row = (_m11_paint(name_area, bg, entry_rgb, color_on, True)
                   + _m11_paint(meta_area, bg, pal["text_bright"], color_on, True))
        else:
            row = (_m11_paint(name_area, bg, entry_rgb, color_on)
                   + _m11_paint(meta_area, bg, pal["text_dim"], color_on))
        lines.append(box_row(row))
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, active))


def _m11_menu_line(pal, color_on, items=None):
    """하단 단축키 안내줄을 그린다. 키 이름은 강조색, 설명은 메뉴 배경색."""
    items = M11_MENU_ITEMS if items is None else items
    if not color_on:
        return " " + "  ".join(f"{key}={label}" for key, label in items)
    parts = [_m11_paint(" ", pal["label_bg"], pal["label_fg"], True)]
    for index, (key, label) in enumerate(items):
        if index:
            parts.append(_m11_paint("  ", pal["label_bg"], pal["label_fg"], True))
        parts.append(_m11_paint(key, pal["label_bg"], pal["accent"], True, True))
        parts.append(_m11_paint("=" + label, pal["label_bg"], pal["label_fg"], True))
    return "".join(parts)


def _m11_preview_block(preview, width, height, offset, pal, color_on):
    """파일 미리보기 창을 width칸·height줄로 그린다(테두리 포함)."""
    bg = pal["bg"]
    border_rgb = pal["border_bright"]
    inner = max(4, width - 2)
    name = str(preview.get("name") or preview.get("path") or "")
    if preview.get("error"):
        title_text = "Preview 오류 "
        body_lines = ["  " + str(preview.get("error"))]
        offset = 0
    else:
        title_text = "Preview: %s " % name
        body_lines = [str(line) for line in (preview.get("lines") or [])]
    total = len(body_lines)
    row_count = max(1, height - 2)
    start = max(0, min(int(offset or 0), max(0, total - row_count)))
    left_part = _clip("═ " + title_text, inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", width), width)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", width), width)
    lines = [_m11_paint(top, bg, border_rgb, color_on, True)]
    bar = _m11_paint("║", bg, border_rgb, color_on)
    for i in range(row_count):
        idx = start + i
        if idx < total:
            content = "%4d │ %s" % (idx + 1, body_lines[idx])
            content = _clip(content.replace("\t", "    "), inner)
            content = _pad(content, inner)
            row = bar + _m11_paint(content, bg, pal["text_bright"], color_on) + bar
        else:
            row = bar + _m11_bg_fill(inner, bg, color_on) + bar
        lines.append(row)
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, True))
    return lines[:height]


def _m11_agent_block(agent, width, height, offset, pal, color_on):
    """에이전트 결과 오버레이를 width칸·height줄로 그린다(미리보기와 같은 테두리·줄번호)."""
    bg = pal["bg"]
    border_rgb = pal["border_bright"]
    inner = max(4, width - 2)
    alias = str(agent.get("agent") or "")
    paths = list(agent.get("paths") or [])
    if agent.get("error"):
        title_text = "Agent 오류: %s " % str(agent.get("error"))
        body_lines = []
        offset = 0
    else:
        title_text = "Agent: %s  Paths:%d  %sms%s " % (
            alias, len(paths), agent.get("elapsed_ms", 0),
            "  Truncated" if agent.get("truncated") else "")
        body_lines = str(agent.get("reply") or "").splitlines()
    total = len(body_lines)
    row_count = max(1, height - 2)
    start = max(0, min(int(offset or 0), max(0, total - row_count)))
    left_part = _clip("═ " + title_text, inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", width), width)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", width), width)
    lines = [_m11_paint(top, bg, border_rgb, color_on, True)]
    bar = _m11_paint("║", bg, border_rgb, color_on)
    for i in range(row_count):
        idx = start + i
        if idx < total:
            content = "%4d │ %s" % (idx + 1, body_lines[idx])
            content = _clip(content.replace("\t", "    "), inner)
            content = _pad(content, inner)
            row = bar + _m11_paint(content, bg, pal["text_bright"], color_on) + bar
        else:
            row = bar + _m11_bg_fill(inner, bg, color_on) + bar
        lines.append(row)
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, True))
    return lines[:height]


def render_m11_frame(listing, *, width=78, height=24, cursor=0, selected=None,
                     error="", active_panel=0, theme=None, color=None,
                     reverse=False, search="", preview=None, preview_offset=0,
                     root_label="", notice="", prompt=None, menu_items=None,
                     agent=None, agent_offset=0):
    """M11 탭 터미널 본문: tui_page.m11_listing() 결과를 읽기 전용 듀얼 패널로 그린다.

    크롬·테두리·머리글·상태줄·단축키줄은 theme(기본 crt-green) 팔레트를 따르고,
    파일명 확장자색은 entry['color'](오리지널 Mdir III 색)를 그대로 쓴다.
    반환값은 width칸·height줄 안에 맞춘 본문 문자열(앱 쉘 본문 높이에 맞춤).
    """
    width, height = max(20, int(width)), max(10, int(height))
    selected = set(selected or ())
    listing = listing if isinstance(listing, dict) else None
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    try:
        page_mod = _load_tui_page_module()
        default_file_rgb = _m11_hex_rgb(page_mod.M11_DEFAULT_FILE_COLOR, M11_FALLBACK_FILE_RGB)
        default_dir_rgb = _m11_hex_rgb(page_mod.M11_DIR_COLOR, M11_FALLBACK_DIR_RGB)
    except Exception:  # tui_page를 못 읽어도 기본 Mdir III 색으로 계속 그린다
        default_file_rgb, default_dir_rgb = M11_FALLBACK_FILE_RGB, M11_FALLBACK_DIR_RGB
    counts = (listing or {}).get("counts") or {}
    entries = list((listing or {}).get("entries") or [])
    if not error and listing is None:
        error = "목록을 불러오지 못했습니다."
    if entries:
        cursor = max(0, min(int(cursor), len(entries) - 1))
    else:
        cursor = 0

    top_left = " M11 · WRITE  " + str((listing or {}).get("display_path") or "")
    top_right = str((listing or {}).get("volume") or "")
    rw = _disp_width(top_right)
    if rw and _disp_width(top_left) + rw + 1 <= width:
        top_line = _pad(top_left, width - rw) + top_right
    else:
        top_line = top_left
    top_line = _m11_paint(_pad(_clip(top_line, width), width), pal["top_bg"], pal["text_bright"], color_on, True)

    sort_name = str((listing or {}).get("sort") or "name")
    status = (f" {counts.get('files', 0)} File  {counts.get('dirs', 0)} Dir  {counts.get('bytes_text', '0')} Byte"
              f"  {counts.get('free_text', '0')} Free  Sel:{len(selected)}  "
              f"Sort:{m11_sort_indicator(sort_name, reverse)}")
    if (listing or {}).get("show_hidden"):
        status += "  Hidden"
    if root_label:
        status += "  Root:" + str(root_label)
    if search:
        status += "  Find:" + str(search)
    if notice:
        status = " " + str(notice) + "  " + status.lstrip()
    if prompt is not None:
        status = " " + str(prompt)
        status_fg = pal["text_bright"]
    elif error:
        status = " 오류: " + str(error)
        status_fg = pal["down"]
    elif str(notice).startswith("오류"):
        status_fg = pal["down"]
    else:
        status_fg = pal["sel_fg"]
    status_line = _m11_paint(_pad(_clip(status, width), width), pal["sel_bg"], status_fg, color_on, True)
    if preview is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, M11_PREVIEW_MENU_ITEMS),
                             width, pal["label_bg"], color_on)
    elif agent is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, M11_AGENT_MENU_ITEMS),
                             width, pal["label_bg"], color_on)
    elif menu_items is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, menu_items),
                             width, pal["label_bg"], color_on)
    else:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on), width, pal["label_bg"], color_on)

    panel_area_h = max(3, height - 3)  # 위 경로줄 · 아래 상태줄·키안내줄을 뺀 패널 영역
    if preview is not None:
        preview_lines = _m11_preview_block(preview, width, panel_area_h, preview_offset,
                                          pal, color_on)
        if preview.get("error"):
            pv_status = " 미리보기 오류: " + str(preview.get("error"))
            pv_fg = pal["down"]
        else:
            pv_status = (f" Preview: {preview.get('name', '')}  {preview.get('size_text', '')}"
                         f"  Lines:{preview.get('line_count', 0)}")
            if preview.get("truncated"):
                pv_status += "  Truncated"
            pv_fg = pal["sel_fg"]
        pv_status_line = _m11_paint(_pad(_clip(pv_status, width), width), pal["sel_bg"],
                                    pv_fg, color_on, True)
        out = [top_line] + preview_lines + [pv_status_line, menu_line]
        if len(out) > height:
            out = out[:height - 2] + [pv_status_line, menu_line]
        blank_full = _m11_bg_fill(width, pal["bg"], color_on)
        while len(out) < height:
            out.insert(len(out) - 2, blank_full)
        return "\n".join(_pad(_clip(line, width), width) for line in out)
    if agent is not None:
        agent_lines = _m11_agent_block(agent, width, panel_area_h, agent_offset,
                                       pal, color_on)
        if agent.get("error"):
            ag_status = " Agent 오류: " + str(agent.get("error"))
            ag_fg = pal["down"]
        else:
            ag_status = (" Agent: %s  Paths:%d  %sms  Lines:%s  Bytes:%s" % (
                agent.get("agent", ""), len(agent.get("paths") or []),
                agent.get("elapsed_ms", 0), agent.get("line_count", 0), agent.get("bytes", 0)))
            if agent.get("truncated"):
                ag_status += "  Truncated"
            ag_fg = pal["sel_fg"]
        ag_status_line = _m11_paint(_pad(_clip(ag_status, width), width), pal["sel_bg"],
                                    ag_fg, color_on, True)
        out = [top_line] + agent_lines + [ag_status_line, menu_line]
        if len(out) > height:
            out = out[:height - 2] + [ag_status_line, menu_line]
        blank_full = _m11_bg_fill(width, pal["bg"], color_on)
        while len(out) < height:
            out.insert(len(out) - 2, blank_full)
        return "\n".join(_pad(_clip(line, width), width) for line in out)
    dual = width >= 76
    gap = 3 if dual else 0
    panel_w = (width - gap) // 2 if dual else width
    border_h = 3  # 위 테두리 + 머리글 줄 + 아래 테두리
    row_count = max(1, panel_area_h - border_h)
    start = 0
    if cursor >= row_count:
        start = cursor - row_count + 1
    visible = entries[start:start + row_count]

    path_text = str((listing or {}).get("path") or "")
    base_title = path_text or "/"

    def side_block(show_cursor, side_title):
        out = []
        _m11_panel_side(out, visible, panel_w=panel_w, cursor=cursor, selected=selected,
                        show_cursor=show_cursor, title_text=side_title, error=error,
                        pal=pal, color_on=color_on, active=show_cursor,
                        default_file_rgb=default_file_rgb, default_dir_rgb=default_dir_rgb,
                        start=start)
        while len(out) < border_h + row_count:
            out.insert(len(out) - 1, "")
        return out[:border_h + row_count]

    bg = pal["bg"]

    def blank_row(border_rgb=None):
        bar = _m11_paint("║", bg, border_rgb or pal["border_bright"], color_on)
        return bar + _m11_bg_fill(panel_w - 2, bg, color_on) + bar

    if dual:
        left = side_block(active_panel % 2 == 0, "Left  " + base_title)
        right = side_block(active_panel % 2 == 1, "Right " + base_title)
        left_border = pal["border_bright"] if active_panel % 2 == 0 else pal["border"]
        right_border = pal["border_bright"] if active_panel % 2 == 1 else pal["border"]
        blank_left = _m11_paint("║", bg, left_border, color_on) + _m11_bg_fill(panel_w - 2, bg, color_on) + _m11_paint("║", bg, left_border, color_on)
        blank_right = _m11_paint("║", bg, right_border, color_on) + _m11_bg_fill(panel_w - 2, bg, color_on) + _m11_paint("║", bg, right_border, color_on)
        sep = _m11_paint(" │ ", bg, pal["border"], color_on)
        panel_lines = []
        for l_line, r_line in zip(left, right):
            l_text = blank_left if l_line == "" else l_line
            r_text = blank_right if r_line == "" else r_line
            panel_lines.append(_clip(l_text + sep + r_text, width))
    else:
        panel_lines = [blank_row() if line == "" else line for line in side_block(True, "M11  " + base_title)]

    out = [top_line] + panel_lines + [status_line, menu_line]
    if len(out) > height:
        out = out[:height - 2] + [status_line, menu_line]
    blank_full = _m11_bg_fill(width, bg, color_on)
    while len(out) < height:
        out.insert(len(out) - 2, blank_full)
    return "\n".join(_pad(_clip(line, width), width) for line in out)
