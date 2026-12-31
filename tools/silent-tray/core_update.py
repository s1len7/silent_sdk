# 공용 코어 버전·업데이트 — git CalVer 버전 조회와 안전한 fast-forward 자동 업데이트.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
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


def apply_update(target_dir=None, dry_run=False):
    """Safely fast-forward pull origin/main for target_dir if working tree is clean."""
    directory = os.path.abspath(target_dir or _core().HERE)
    before = _read_git_version(directory)
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": 20,
        "cwd": directory,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    try:
        st = subprocess.run(["git", "status", "--porcelain", "--", "."], **kwargs)
        if st.returncode != 0:
            return {
                "ok": False,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": (st.stderr or st.stdout).strip()[:200] or "git status failed",
            }
        has_local_changes = bool(st.stdout.strip())
        if dry_run:
            return {
                "ok": True,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": "dry-run: dirty working tree (would stash -> pull -> pop)" if has_local_changes else "dry-run: clean working tree",
            }
        stashed = False
        if has_local_changes:
            sp = subprocess.run(
                ["git", "stash", "push", "--include-untracked", "-m", "silent-tray-auto-update"],
                **kwargs,
            )
            if sp.returncode != 0:
                return {
                    "ok": False,
                    "updated": False,
                    "restart_needed": False,
                    "before": before,
                    "after": before,
                    "message": (sp.stderr or sp.stdout).strip()[:200] or "git stash failed",
                }
            stashed = True
        pull = subprocess.run(["git", "pull", "--ff-only", "origin", "main"], **kwargs)
        if pull.returncode != 0:
            if stashed:
                subprocess.run(["git", "stash", "pop"], **kwargs)
            return {
                "ok": False,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": (pull.stderr or pull.stdout).strip()[:200] or "git pull failed",
            }
        if stashed:
            pop = subprocess.run(["git", "stash", "pop"], **kwargs)
            if pop.returncode != 0:
                return {
                    "ok": False,
                    "updated": True,
                    "restart_needed": False,
                    "before": before,
                    "after": get_version(directory, fresh=True),
                    "message": "업데이트 후 로컬 변경 충돌이 발생했습니다. git stash에 안전하게 보관되어 있습니다.",
                }
        after = get_version(directory, fresh=True)
        updated = bool(before["commit"] and after["commit"] and before["commit"] != after["commit"])
        suffix = " (로컬 변경 자동 복원)" if stashed else ""
        return {
            "ok": True,
            "updated": updated,
            "restart_needed": updated,
            "before": before,
            "after": after,
            "message": (f"업데이트 완료{suffix} ({before['label']} → {after['label']})" if updated else f"이미 최신 버전{suffix} ({after['label']})"),
        }
    except Exception as err:
        return {
            "ok": False,
            "updated": False,
            "restart_needed": False,
            "before": before,
            "after": before,
            "message": str(err)[:200],
        }
