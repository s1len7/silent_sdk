# 공용 코어 버전·업데이트 — git CalVer 버전 조회와 안전한 fast-forward 자동 업데이트.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import importlib.util
import os
import subprocess
import sys

_version_cache = {}


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def _read_git_version(directory, ref=None):
    info = {"version": "unknown", "commit": "", "label": "unknown"}
    try:
        env = dict(os.environ)
        env["TZ"] = "Asia/Seoul"
        cmd = ["git", "log", "-1"]
        if ref:
            cmd.append(ref)
        cmd.extend(["--format=%cd %h", "--date=format-local:%Y.%m.%d.%H%M", "--", "."])
        kwargs = {
            "capture_output": True,
            "text": True,
            "timeout": 5,
            "env": env,
            "cwd": directory,
        }
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000
        res = subprocess.run(cmd, **kwargs)
        if res.returncode == 0:
            parts = res.stdout.strip().split()
            if len(parts) == 2:
                calver, sha = parts
                info = {
                    "version": calver,
                    "commit": sha,
                    "label": f"v{calver} ({sha})",
                }
    except Exception as exc:  # 버전 정보는 부가 정보, 실패 시 로그만 남김
        print(f"[core] version info failed: {exc}", file=sys.stderr)
    return info


def get_version(target_dir=None, fresh=False):
    """Return CalVer + short hash from git history for target_dir (matches version-tag.yml)."""
    directory = os.path.abspath(target_dir or _core().HERE)
    if not fresh:
        with _core()._lock:
            if directory in _version_cache:
                return _version_cache[directory]
    info = _read_git_version(directory)
    if not fresh:
        with _core()._lock:
            _version_cache[directory] = info
    return info


def check_update(target_dir=None, fetch=False, running_commit=None):
    """Compare running commit against local HEAD and origin/main for target_dir."""
    directory = os.path.abspath(target_dir or _core().HERE)
    fetch_error = ""
    if fetch:
        try:
            kwargs = {
                "capture_output": True,
                "text": True,
                "timeout": 15,
                "cwd": directory,
            }
            if os.name == "nt":
                kwargs["creationflags"] = 0x08000000
            res = subprocess.run(["git", "fetch", "origin", "main"], **kwargs)
            if res.returncode != 0:
                fetch_error = (res.stderr or res.stdout).strip()[:200]
        except Exception as err:
            fetch_error = str(err)[:200]

    running = get_version(directory, fresh=False)
    active_commit = running_commit if running_commit is not None else running["commit"]
    local = _read_git_version(directory)
    remote = _read_git_version(directory, ref="origin/main")
    local_differs = bool(active_commit and local["commit"] and local["commit"] != active_commit)
    remote_differs = bool(active_commit and remote["commit"] and remote["commit"] != active_commit)
    return {
        "running": {"version": running["version"], "commit": active_commit, "label": running["label"]},
        "local": local,
        "remote": remote,
        "local_differs": local_differs,
        "remote_differs": remote_differs,
        "update_available": local_differs or remote_differs,
        "fetch_error": fetch_error,
    }



def _load_safe_pull():
    """자동 pull 정본 safe_pull.py를 불러온다. 트레이·webhook 수신기와 같은 구현을 쓴다."""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "safe_pull.py")
    spec = importlib.util.spec_from_file_location("silent_hub_safe_pull", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_update(target_dir=None, dry_run=False):
    """safe_pull 정본으로 origin/main을 fast-forward pull한다.

    로컬 변경이 들어올 변경과 겹치지 않으면 그대로 두고, 겹치면 보관·복원한다.
    복원 충돌이면 원래 상태로 되돌리고 ok=False로 보고한다.
    """
    directory = os.path.abspath(target_dir or _core().HERE)
    before = _read_git_version(directory)
    try:
        report = _load_safe_pull().safe_pull(directory, apply=not dry_run)
    except Exception as err:
        return {
            "ok": False,
            "updated": False,
            "restart_needed": False,
            "before": before,
            "after": before,
            "message": str(err)[:200],
        }
    after = get_version(directory, fresh=True)
    status = report.get("status", "error")
    updated = bool(report.get("updated"))
    # 재시작은 silent-hub 자체 버전이 바뀐 경우에만 필요하다.
    restart_needed = bool(
        updated
        and before["commit"]
        and after["commit"]
        and before["commit"] != after["commit"]
    )
    if dry_run:
        ok = status in ("behind", "up_to_date")
        message = f"dry-run: {status} ({report.get('message', '')})"
    elif status == "updated":
        ok = True
        suffix = " (로컬 변경 자동 복원)" if report.get("restored") else ""
        message = f"업데이트 완료{suffix} ({before['label']} → {after['label']})"
    elif status == "up_to_date":
        ok = True
        message = f"이미 최신 버전 ({after['label']})"
    elif status == "conflict":
        ok = False
        message = "로컬 변경이 들어올 변경과 충돌해 원래 상태로 되돌렸습니다. 로컬 변경은 그대로 있습니다."
    else:
        ok = False
        message = str(report.get("message") or status)[:200]
    return {
        "ok": ok,
        "updated": updated,
        "restart_needed": restart_needed,
        "before": before,
        "after": after,
        "status": status,
        "dirty": bool(report.get("dirty")),
        "overlap_files": report.get("overlap_files", []),
        "message": message,
    }
