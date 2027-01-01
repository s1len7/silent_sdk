# silent-log-exception: CLI stdout output is the interface, not a log record
# 저장소 서브디렉토리별 용량 분석 (silent-hub 서브기능).
# Python 표준 라이브러리만 쓴다. 깊이는 사용자가 실행할 때 정하는 값이며
# 코드에 상한을 두지 않는다 (--depth 생략 또는 all = 끝까지).
# .git 히스토리는 작업트리와 섞으면 원인이 가려지므로 따로 표시한다.
# 콘솔 출력은 영어, 주석은 한글 (루트 AGENTS.md 규칙).
import argparse
import os
import sys
from pathlib import Path


def parse_depth(value):
    # 깊이 값: 양의 정수 또는 all(무제한). 전체는 0/-1이 아닌 all로 쓴다.
    if value == "all":
        return None
    depth = int(value)
    if depth < 1:
        raise argparse.ArgumentTypeError("depth must be a positive integer or 'all'")
    return depth


def scan(path):
    # (총 바이트, {자식 이름: (바이트, 자식 dict)}) 재귀 집계.
    # 심볼릭 링크는 따라가지 않고 링크 자체 크기만 센다 (순환 방지).
    total = 0
    file_total = 0
    children = {}
    try:
        entries = list(os.scandir(path))
    except OSError:
        return 0, children
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                size, sub = scan(entry.path)
                children[entry.name] = (size, sub)
                total += size
            else:
                file_total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    # 이 폴더에 직접 있는 파일 합계도 한 줄로 보여줘야 합이 맞는다.
    if file_total:
        children["(files)"] = (file_total, {})
    return total + file_total, children


def fmt(size):
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024


def render(children, root_total, depth_left, top, min_ratio, prefix=""):
    # 큰 순서로 출력하고, top 초과·비율 미달 하위는 한 줄로 접는다.
    items = sorted(children.items(), key=lambda kv: kv[1][0], reverse=True)
    shown, collapsed = [], []
    for name, (size, sub) in items:
        ratio = (size / root_total * 100) if root_total else 0
        if len(shown) < top and ratio >= min_ratio:
            shown.append((name, size, sub, ratio))
        else:
            collapsed.append((name, size))
    for i, (name, size, sub, ratio) in enumerate(shown):
        last = i == len(shown) - 1 and not collapsed
        branch = "`-- " if last else "|-- "
        print(f"{prefix}{branch}{name:<28} {fmt(size):>8}  {ratio:5.1f}%")
        if sub and (depth_left is None or depth_left > 1):
            ext = "    " if last else "|   "
            render(sub, root_total, None if depth_left is None else depth_left - 1,
                   top, min_ratio, prefix + ext)
    if collapsed:
        rest = sum(size for _, size in collapsed)
        ratio = (rest / root_total * 100) if root_total else 0
        print(f"{prefix}`-- ... {len(collapsed)} more{'':<18} {fmt(rest):>8}  {ratio:5.1f}%")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Show repository size by subdirectory, to a user-chosen depth.")
    parser.add_argument("path", nargs="?",
                        default=str(Path(__file__).resolve().parents[2]),
                        help="directory to analyze (default: repository root)")
    parser.add_argument("--depth", type=parse_depth, default=None, metavar="N|all",
                        help="how many subdirectory levels to show (default: all)")
    parser.add_argument("--top", type=int, default=10, metavar="N",
                        help="max entries shown per level (default: 10)")
    parser.add_argument("--min-ratio", type=float, default=1.0, metavar="PCT",
                        help="collapse entries below this %% of the total (default: 1)")
    parser.add_argument("--all", action="store_true",
                        help="show everything: no top limit, no ratio collapse")
    args = parser.parse_args(argv)

    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2
    top = sys.maxsize if args.all else args.top
    min_ratio = 0.0 if args.all else args.min_ratio

    total, children = scan(root)
    # .git은 트리에서 빼고 히스토리 용량으로 따로 표시한다.
    # 사용자가 .git 자체를 경로로 지정한 경우에만 그대로 보여준다.
    git_size = None
    if root.name != ".git" and ".git" in children:
        git_size, _ = children.pop(".git")
        total -= git_size

    print(f"{root}  worktree={fmt(total)}"
          + (f"  .git(history)={fmt(git_size)}" if git_size is not None else ""))
    if args.depth is None or args.depth >= 1:
        render(children, total, args.depth, top, min_ratio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
