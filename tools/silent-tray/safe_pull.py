# silent-tray 안전 로컬 pull 헬퍼 — 깨끗하고 뒤처졌을 때만 fast-forward로 당긴다.
# silent-log-exception: CLI가 결과 JSON을 표준 출력으로 내보낸다
# Python standard library only. 실행 중인 server.py에는 자동 연결하지 않는다(별도 승인 전까지 단독 실행).
"""safe_pull — 세 가지 안전 문을 통과할 때만 git 저장소를 fast-forward로 당긴다.

1. 작업 트리가 깨끗해야 한다(`git status --porcelain`이 비어 있음). 더러우면 `dirty`로 멈춘다.
2. `git fetch <remote> <branch>` 뒤 HEAD와 `<remote>/<branch>`를 비교한다. 같으면 `up_to_date`,
   로컬이 앞서거나 갈라졌으면 `diverged`로 멈춘다(강제 병합·리베이스 없음).
3. 오직 뒤처졌고 깨끗할 때만 `git pull --ff-only <remote> <branch>`한다. 기본은 미리보기(`behind`)이고
   `--apply`를 줘야 실제로 당긴다(`updated`).

reset·stash·clean·force 같은 파괴적 명령은 쓰지 않는다.
"""
import argparse
import json
import os
import subprocess
import sys

DEFAULT_BRANCH = "main"
DEFAULT_REMOTE = "origin"
GIT_TIMEOUT_SECONDS = 30
MAX_MESSAGE_LENGTH = 200


def _git(args, cwd, timeout=GIT_TIMEOUT_SECONDS):
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "cwd": cwd,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    return subprocess.run(["git", *args], **kwargs)


def _short_error(result):
    text = (result.stderr or result.stdout or "").strip()
    return text[:MAX_MESSAGE_LENGTH]


def _rev_parse(cwd, rev, timeout):
    res = _git(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], cwd, timeout)
    if res.returncode != 0:
        return ""
    return res.stdout.strip()


def _report(status, *, repo, branch, remote, before="", after="", **extra):
    report = {
        "status": status,
        "repo": repo,
        "branch": branch,
        "remote": remote,
        "before": before,
        "after": after,
        "updated": status == "updated",
        "applied": status == "updated",
        "target": "",
        "ahead": None,
        "behind": None,
        "relation": None,
        "dirty": False,
        "message": "",
    }
    report.update(extra)
    return report


def safe_pull(repo_dir=None, branch=DEFAULT_BRANCH, remote=DEFAULT_REMOTE, apply=False, timeout=GIT_TIMEOUT_SECONDS):
    """안전 문을 지켜 repo_dir를 당기고 결과 보고(dict)를 돌려준다.

    status: error | dirty | up_to_date | behind | diverged | updated
    """
    repo = os.path.abspath(repo_dir or os.getcwd())
    base = {"repo": repo, "branch": branch, "remote": remote}

    try:
        top = _git(["rev-parse", "--show-toplevel"], repo, timeout)
        if top.returncode != 0 or not top.stdout.strip():
            return _report("error", **base, message="not_a_git_repo: " + _short_error(top))
        repo_root = top.stdout.strip()
        base["repo"] = repo_root

        before = _rev_parse(repo_root, "HEAD", timeout)
        if not before:
            return _report("error", **base, message="head_unavailable")

        # 문 1: 작업 트리가 깨끗해야 한다(추적 변경·스테이징·추적 안 된 파일 모두 포함).
        status_res = _git(["status", "--porcelain"], repo_root, timeout)
        if status_res.returncode != 0:
            return _report("error", **base, before=before, after=before, message="status_failed: " + _short_error(status_res))
        dirty_lines = [line for line in status_res.stdout.splitlines() if line.strip()]
        if dirty_lines:
            return _report(
                "dirty",
                **base,
                before=before,
                after=before,
                dirty=True,
                message=f"working tree is dirty ({len(dirty_lines)} file(s)); refusing to pull",
            )

        # 문 2: 원격을 가져와 HEAD와 비교만 한다. 강제 병합·리베이스는 하지 않는다.
        fetch_res = _git(["fetch", remote, branch], repo_root, timeout)
        if fetch_res.returncode != 0:
            return _report("error", **base, before=before, after=before, message="fetch_failed: " + _short_error(fetch_res))

        target_ref = f"refs/remotes/{remote}/{branch}"
        target = _rev_parse(repo_root, target_ref, timeout) or _rev_parse(repo_root, "FETCH_HEAD", timeout)
        if not target:
            return _report("error", **base, before=before, after=before, message=f"remote_branch_not_found: {remote}/{branch}")

        count_res = _git(["rev-list", "--left-right", "--count", f"HEAD...{target}"], repo_root, timeout)
        if count_res.returncode != 0:
            return _report("error", **base, before=before, after=before, target=target, message="compare_failed: " + _short_error(count_res))
        parts = count_res.stdout.split()
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            return _report("error", **base, before=before, after=before, target=target, message="compare_unexpected_output")
        ahead, behind = int(parts[0]), int(parts[1])

        if ahead == 0 and behind == 0:
            return _report(
                "up_to_date",
                **base,
                before=before,
                after=before,
                target=target,
                ahead=0,
                behind=0,
                relation="up_to_date",
                message="already up to date",
            )

        if ahead > 0:
            relation = "diverged" if behind > 0 else "ahead"
            return _report(
                "diverged",
                **base,
                before=before,
                after=before,
                target=target,
                ahead=ahead,
                behind=behind,
                relation=relation,
                message=f"local branch is {relation} (ahead {ahead}, behind {behind}); refusing to pull",
            )

        # 여기부터는 ahead == 0, behind > 0: 깨끗하고 엄격히 뒤처진 경우뿐이다.
        if not apply:
            return _report(
                "behind",
                **base,
                before=before,
                after=before,
                target=target,
                ahead=0,
                behind=behind,
                relation="behind",
                message=f"behind by {behind} commit(s); dry-run (pass --apply to fast-forward)",
            )

        # 문 3: fast-forward 전용 pull만 한다.
        pull_res = _git(["pull", "--ff-only", remote, branch], repo_root, timeout)
        if pull_res.returncode != 0:
            return _report(
                "error",
                **base,
                before=before,
                after=before,
                target=target,
                ahead=0,
                behind=behind,
                relation="behind",
                message="ff_only_pull_failed: " + _short_error(pull_res),
            )
        after = _rev_parse(repo_root, "HEAD", timeout)
        return _report(
            "updated",
            **base,
            before=before,
            after=after,
            target=target,
            ahead=0,
            behind=behind,
            relation="behind",
            message=f"fast-forwarded {behind} commit(s)",
        )
    except subprocess.TimeoutExpired:
        return _report("error", **base, message="git_timeout")
    except OSError as exc:
        return _report("error", **base, message="git_exec_failed: " + str(exc)[:MAX_MESSAGE_LENGTH])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="깨끗하고 뒤처졌을 때만 fast-forward로 당기는 안전한 git pull 헬퍼",
    )
    parser.add_argument("--repo", default=os.getcwd(), help="git 저장소 경로 (기본: 현재 폴더)")
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help=f"당길 브랜치 (기본: {DEFAULT_BRANCH})")
    parser.add_argument("--remote", default=DEFAULT_REMOTE, help=f"원격 이름 (기본: {DEFAULT_REMOTE})")
    parser.add_argument("--apply", action="store_true", help="뒤처졌고 깨끗할 때 실제로 fast-forward pull")
    args = parser.parse_args(argv)

    report = safe_pull(args.repo, branch=args.branch, remote=args.remote, apply=args.apply)
    print(json.dumps(report, ensure_ascii=False))
    return 1 if report["status"] == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
