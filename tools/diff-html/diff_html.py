#!/usr/bin/env python3
# silent-log-exception: CLI diff summary and HTML path stdout output
"""git diff를 폰에서 보는 색상 HTML 파일로 만든다.

추적 파일 변경(스테이징 포함)과 신규(untracked) 파일을 함께 담는다.
신규 파일은 인덱스를 건드리지 않고 `git diff --no-index`로 비교하므로
사용자의 스테이징 상태를 오염시키지 않는다. 생성 HTML에는 폰 화면 폭에
맞추는 viewport 설정을 넣는다.

사용법:
    py -3 tools/diff-html/diff_html.py [--repo 경로] [--base HEAD]
                                       [--output 파일] [경로 ...]
"""

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_TASK_SLUG = 40

VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1">'


def run_git(repo: Path, args: list[str]) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
    )
    if result.returncode not in (0, 1):  # diff는 차이 있으면 1
        sys.stderr.write(result.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"git {' '.join(args)} failed: {result.returncode}")
    return result.stdout


def collect_patch(repo: Path, base: str, paths: list[str]) -> bytes:
    patch = run_git(repo, ["diff", "--binary", "-M", base, "--", *paths])
    untracked = run_git(
        repo, ["ls-files", "--others", "--exclude-standard", "-z", "--", *paths]
    ).split(b"\0")
    for name in untracked:
        if not name:
            continue
        patch += run_git(
            repo,
            ["diff", "--no-index", "--binary", "--", "/dev/null", name.decode("utf-8", "surrogateescape")],
        )
    return patch


def diff2html_command() -> list[str]:
    for name in ("diff2html.cmd", "diff2html.exe", "diff2html"):
        found = shutil.which(name)
        if found:
            return [found]
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if npx:
        return [npx, "-y", "diff2html-cli"]
    raise SystemExit("diff2html not found. Run setup-diff2html.ps1 or install diff2html-cli")


def default_task(repo: Path) -> str:
    """현재 브랜치(분리 HEAD·커밋 없는 저장소는 짧은 해시)에서 작업별 출력 폴더 이름을 만든다."""
    ref = ""
    for git_args in (["symbolic-ref", "--quiet", "--short", "HEAD"], ["rev-parse", "--short", "HEAD"]):
        result = subprocess.run(["git", "-C", str(repo), *git_args], capture_output=True)
        if result.returncode == 0:
            ref = result.stdout.decode("utf-8", "replace").strip()
            if ref:
                break
    raw = ref or "task"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-")[:MAX_TASK_SLUG].strip("-") or "task"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    return f"{slug}-{digest}"


def main() -> int:
    parser = argparse.ArgumentParser(description="git diff를 색상 HTML로 만든다")
    parser.add_argument("--repo", default=".", help="저장소 경로 (기본: 현재 폴더)")
    parser.add_argument("--base", default="HEAD", help="비교 기준 (기본: HEAD)")
    parser.add_argument(
        "--output",
        help="출력 HTML (기본: <repo>/tmp/diff-html-<작업명>/diff-preview.html, 작업명은 현재 브랜치)",
    )
    parser.add_argument("paths", nargs="*", help="대상 경로 (기본: 전체)")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    if args.output:
        output = Path(args.output).resolve()
    else:
        output = repo / "tmp" / f"diff-html-{default_task(repo)}" / "diff-preview.html"

    patch = collect_patch(repo, args.base, args.paths)
    if not patch.strip():
        output.unlink(missing_ok=True)  # 옛 결과를 새 결과로 오인하지 않게
        print("no changes")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    command = diff2html_command() + [
        "-s", "line", "--wrapLines", "true", "-i", "stdin", "-F", str(output),
    ]
    result = subprocess.run(command, input=patch, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"diff2html failed: {result.returncode}")

    html = output.read_text(encoding="utf-8", errors="replace")
    if VIEWPORT not in html:
        html = html.replace("<head>", "<head>\n" + VIEWPORT, 1)
        output.write_text(html, encoding="utf-8")

    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
