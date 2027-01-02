# silent-hub 안전 로컬 pull 헬퍼 — 뒤처졌을 때만 fast-forward로 당기고 로컬 변경은 자동 보관·복원한다.
# silent-log-exception: CLI가 결과 JSON을 표준 출력으로 내보낸다
# Python standard library only. 트레이·웹 업데이트와 webhook 수신기가 이 모듈 하나를 공용으로 쓴다.
"""safe_pull — 자동 업데이트가 로컬 변경 때문에 영원히 멈추지 않게 하는 fast-forward pull.

순서는 fetch·비교가 먼저다. 이미 최신이거나 앞서거나 갈라졌으면 로컬 변경과 무관하게
그대로 보고한다(옛 코드는 dirty 검사가 먼저라 최신이어도 `dirty`로 거부했다).

뒤처졌고 `--apply`일 때만 당긴다.
- 로컬 변경이 없으면 `git pull --ff-only`만 한다.
- 로컬 변경이 들어올 변경과 겹치지 않으면 건드리지 않고 그대로 둔 채 pull한다.
- 겹치면 로컬 변경 전체를 `git stash push --include-untracked`로 보관하고 pull한 뒤
  `git stash pop --index`로 복원한다. 복원이 충돌하면 pull 전 커밋으로 되돌리고
  보관본을 다시 복원해 원래 상태로 돌려놓은 뒤 `conflict`로 보고한다.
  어느 경우에도 로컬 변경을 버리지 않는다.

`--no-autostash`를 주면 옛 동작대로 로컬 변경이 있으면 `dirty`로 거부한다.
병합·리베이스·force는 하지 않는다.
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
STASH_MESSAGE = "silent-hub-auto-pull"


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
        "dirty_files": [],
        "overlap_files": [],
        "stashed": False,
        "restored": False,
        "message": "",
    }
    report.update(extra)
    return report


def _dirty_files(repo_root, timeout):
    """(경로 목록, 미병합 여부, 오류 문자열). rename은 옛·새 경로를 모두 넣는다."""
    res = _git(
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        repo_root,
        timeout,
    )
    if res.returncode != 0:
        return [], False, "status_failed: " + _short_error(res)
    files = []
    unmerged = False
    entries = res.stdout.split("\0")
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if "U" in code or code in ("AA", "DD"):
            unmerged = True
        if path:
            files.append(path)
        if code[0] in "RC" or code[1] in "RC":
            # -z 형식에서는 rename/copy의 원래 경로가 다음 항목으로 온다.
            if index < len(entries) and entries[index]:
                files.append(entries[index])
            index += 1
    return files, unmerged, ""


def _incoming_files(repo_root, before, target, timeout):
    """before..target에서 바뀌는 경로 목록. rename은 옛·새 경로를 모두 넣는다."""
    res = _git(
        ["diff", "--name-status", "-z", before, target],
        repo_root,
        timeout,
    )
    if res.returncode != 0:
        return [], "diff_failed: " + _short_error(res)
    files = []
    parts = res.stdout.split("\0")
    index = 0
    while index < len(parts):
        status = parts[index]
        index += 1
        if not status:
            continue
        count = 2 if status[0] in "RC" else 1
        for _ in range(count):
            if index < len(parts) and parts[index]:
                files.append(parts[index])
            index += 1
    return files, ""


def _path_key(path):
    # Windows 파일시스템은 대소문자를 구분하지 않으므로 겹침 판정도 맞춘다.
    return path.lower() if os.name == "nt" else path


def _overlap(dirty_files, incoming_files):
    incoming = {_path_key(path) for path in incoming_files}
    return [path for path in dirty_files if _path_key(path) in incoming]


def _stash_push(repo_root, timeout):
    """로컬 변경 전체를 보관한다. (보관했는지, 보관 커밋, 오류 문자열)"""
    before_ref = _rev_parse(repo_root, "refs/stash", timeout)
    res = _git(
        ["stash", "push", "--include-untracked", "-m", STASH_MESSAGE],
        repo_root,
        timeout,
    )
    if res.returncode != 0:
        return False, "", "stash_failed: " + _short_error(res)
    after_ref = _rev_parse(repo_root, "refs/stash", timeout)
    if not after_ref or after_ref == before_ref:
        return False, "", "stash_failed: no stash was created for the dirty working tree"
    return True, after_ref, ""


def _stash_pop(repo_root, stash_ref, timeout):
    """맨 위 보관본이 우리가 만든 것일 때만 복원한다. (복원했는지, 오류 문자열)"""
    top_ref = _rev_parse(repo_root, "refs/stash", timeout)
    if top_ref != stash_ref:
        return False, "stash_top_changed: refusing to pop a stash this run did not create"
    res = _git(["stash", "pop", "--index"], repo_root, timeout)
    if res.returncode != 0:
        return False, "stash_pop_failed: " + _short_error(res)
    return True, ""

def _remove_untracked_copies(repo_root, dirty_files, timeout):
    """충돌한 pop이 먼저 복원해 둔 추적 안 된 파일 사본을 지운다.

    원본은 stash에 그대로 남아 있으므로, 되돌린 뒤 다시 pop하면 그대로 복원된다.
    지우는 대상은 이번 실행이 보관한 경로 중 지금 추적 안 된 상태인 것만이다.
    """
    wanted = {_path_key(path) for path in dirty_files}
    res = _git(
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        repo_root,
        timeout,
    )
    if res.returncode != 0:
        return
    for entry in res.stdout.split("\0"):
        if len(entry) < 4 or entry[:2] != "?" * 2:
            continue
        path = entry[3:]
        if _path_key(path) not in wanted:
            continue
        full = os.path.join(repo_root, path)
        try:
            if os.path.islink(full) or os.path.isfile(full):
                os.remove(full)
        except OSError:  # silent-log-exception: best-effort cleanup of untracked copies
            pass


def safe_pull(
    repo_dir=None,
    branch=DEFAULT_BRANCH,
    remote=DEFAULT_REMOTE,
    apply=False,
    autostash=True,
    timeout=GIT_TIMEOUT_SECONDS,
):
    """repo_dir를 fast-forward로 당기고 결과 보고(dict)를 돌려준다.

    status: error | dirty | conflict | up_to_date | behind | diverged | updated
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

        dirty_files, unmerged, error = _dirty_files(repo_root, timeout)
        if error:
            return _report("error", **base, before=before, after=before, message=error)
        dirty = bool(dirty_files)
        common = {"dirty": dirty, "dirty_files": dirty_files}

        if unmerged:
            return _report(
                "conflict",
                **base,
                before=before,
                after=before,
                **common,
                message="working tree has unmerged paths; refusing to pull",
            )

        # fetch·비교가 먼저다. 최신·앞섬·갈라짐은 로컬 변경과 무관하게 확정된다.
        fetch_res = _git(["fetch", remote, branch], repo_root, timeout)
        if fetch_res.returncode != 0:
            return _report(
                "error", **base, before=before, after=before, **common,
                message="fetch_failed: " + _short_error(fetch_res),
            )

        target_ref = f"refs/remotes/{remote}/{branch}"
        target = _rev_parse(repo_root, target_ref, timeout) or _rev_parse(repo_root, "FETCH_HEAD", timeout)
        if not target:
            return _report(
                "error", **base, before=before, after=before, **common,
                message=f"remote_branch_not_found: {remote}/{branch}",
            )

        count_res = _git(["rev-list", "--left-right", "--count", f"HEAD...{target}"], repo_root, timeout)
        if count_res.returncode != 0:
            return _report(
                "error", **base, before=before, after=before, target=target, **common,
                message="compare_failed: " + _short_error(count_res),
            )
        parts = count_res.stdout.split()
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            return _report(
                "error", **base, before=before, after=before, target=target, **common,
                message="compare_unexpected_output",
            )
        ahead, behind = int(parts[0]), int(parts[1])
        common.update(target=target, ahead=ahead, behind=behind)

        if ahead == 0 and behind == 0:
            return _report(
                "up_to_date", **base, before=before, after=before, **common,
                relation="up_to_date", message="already up to date",
            )

        if ahead > 0:
            relation = "diverged" if behind > 0 else "ahead"
            return _report(
                "diverged", **base, before=before, after=before, **common,
                relation=relation,
                message=f"local branch is {relation} (ahead {ahead}, behind {behind}); refusing to pull",
            )

        # 여기부터는 ahead == 0, behind > 0이다.
        incoming_files, error = _incoming_files(repo_root, before, target, timeout)
        if error:
            return _report("error", **base, before=before, after=before, **common, message=error)
        overlap_files = _overlap(dirty_files, incoming_files)
        common["overlap_files"] = overlap_files

        if not apply:
            return _report(
                "behind", **base, before=before, after=before, **common,
                relation="behind",
                message=f"behind by {behind} commit(s); dry-run (pass --apply to fast-forward)",
            )

        if dirty and not autostash:
            return _report(
                "dirty", **base, before=before, after=before, **common,
                relation="behind",
                message=f"working tree is dirty ({len(dirty_files)} file(s)); refusing to pull",
            )

        # 겹칠 때만 보관한다. 겹치지 않는 로컬 변경은 pull이 건드리지 않는다.
        stashed = False
        stash_ref = ""
        if overlap_files:
            stashed, stash_ref, error = _stash_push(repo_root, timeout)
            if error:
                return _report(
                    "error", **base, before=before, after=before, **common,
                    relation="behind", message=error,
                )

        pull_res = _git(["pull", "--ff-only", remote, branch], repo_root, timeout)
        if pull_res.returncode != 0:
            restored, restore_error = (False, "")
            if stashed:
                restored, restore_error = _stash_pop(repo_root, stash_ref, timeout)
            message = "ff_only_pull_failed: " + _short_error(pull_res)
            if restore_error:
                message += "; " + restore_error + " (local changes kept in git stash)"
            return _report(
                "error", **base, before=before, after=before, **common,
                relation="behind", stashed=stashed, restored=restored, message=message,
            )

        after = _rev_parse(repo_root, "HEAD", timeout)
        if not stashed:
            suffix = " (local changes kept)" if dirty else ""
            return _report(
                "updated", **base, before=before, after=after, **common,
                relation="behind",
                message=f"fast-forwarded {behind} commit(s){suffix}",
            )

        restored, restore_error = _stash_pop(repo_root, stash_ref, timeout)
        if restored:
            return _report(
                "updated", **base, before=before, after=after, **common,
                relation="behind", stashed=True, restored=True,
                message=f"fast-forwarded {behind} commit(s) (local changes restored)",
            )

        # 복원 충돌: pull 전 커밋으로 되돌리고 보관본을 다시 복원해 원래 상태로 돌린다.
        # 보관본은 pop 실패 시에도 stash에 남아 있으므로 로컬 변경은 버려지지 않는다.
        reset_res = _git(["reset", "--hard", before], repo_root, timeout)
        if reset_res.returncode != 0:
            return _report(
                "error", **base, before=before, after=after, **common,
                relation="behind", stashed=True, restored=False,
                message=(
                    restore_error
                    + "; rollback_failed: "
                    + _short_error(reset_res)
                    + " (local changes kept in git stash)"
                ),
            )
        _remove_untracked_copies(repo_root, dirty_files, timeout)
        restored, second_error = _stash_pop(repo_root, stash_ref, timeout)
        if not restored:
            return _report(
                "error", **base, before=before, after=before, **common,
                relation="behind", stashed=True, restored=False,
                message=second_error + " (local changes kept in git stash)",
            )
        return _report(
            "conflict", **base, before=before, after=before, **common,
            relation="behind", stashed=True, restored=True,
            message=(
                "local changes conflict with incoming changes "
                f"({len(overlap_files)} file(s)); rolled back and restored local changes"
            ),
        )
    except subprocess.TimeoutExpired:
        return _report("error", **base, message="git_timeout")
    except OSError as exc:
        return _report("error", **base, message="git_exec_failed: " + str(exc)[:MAX_MESSAGE_LENGTH])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="뒤처졌을 때만 fast-forward로 당기고 로컬 변경은 자동 보관·복원하는 git pull 헬퍼",
    )
    parser.add_argument("--repo", default=os.getcwd(), help="git 저장소 경로 (기본: 현재 폴더)")
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help=f"당길 브랜치 (기본: {DEFAULT_BRANCH})")
    parser.add_argument("--remote", default=DEFAULT_REMOTE, help=f"원격 이름 (기본: {DEFAULT_REMOTE})")
    parser.add_argument("--apply", action="store_true", help="뒤처졌을 때 실제로 fast-forward pull")
    parser.add_argument(
        "--no-autostash",
        action="store_true",
        help="로컬 변경이 있으면 보관하지 않고 dirty로 거부 (옛 동작)",
    )
    args = parser.parse_args(argv)

    report = safe_pull(
        args.repo,
        branch=args.branch,
        remote=args.remote,
        apply=args.apply,
        autostash=not args.no_autostash,
    )
    print(json.dumps(report, ensure_ascii=False))
    return 1 if report["status"] in ("error", "conflict") else 0


if __name__ == "__main__":
    sys.exit(main())
