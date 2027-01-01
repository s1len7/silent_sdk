# Repository Storage 용량 뷰: core_repo_size.py 스캔 결과의 목록·요약·드릴다운 렌더.


from __future__ import annotations

from pathlib import Path

from tui_style import _clamp_size, _clip


def _load_repo_size_module():
    """Load sibling core_repo_size.py dynamically without duplicating scan/fmt logic."""
    import importlib.util
    path = Path(__file__).resolve().parent / "core_repo_size.py"
    spec = importlib.util.spec_from_file_location("silent_hub_repo_size", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def repo_size_root():
    """Repository root scanned by the repo-size view (TUI·Nexus·web single source)."""
    return Path(__file__).resolve().parents[2]


def _repo_node_at(tree, rel_parts):
    """Return (total_bytes, children_dict) at rel_parts inside scan() tree."""
    total, children = tree
    for part in rel_parts:
        entry = children.get(part)
        if not entry:
            return 0, {}
        total, children = entry
    return total, children


def repo_size_listing(tree, rel_parts=(), include_git=False, sort_by="size"):
    """Drilldown listing shared by the TUI frame, TUI key navigation and web API.

    Returns (display_total, cur_total, items, git_size). items are
    (name, size, is_dir) tuples in the requested order; .git is hidden at the
    root unless include_git is set.
    """
    root_total, root_children = tree if tree else (0, {})
    git_size = root_children.get(".git", (0, {}))[0]
    display_total = root_total if include_git else max(0, root_total - git_size)
    cur_total, cur_children = _repo_node_at((root_total, root_children), rel_parts)
    if not rel_parts and not include_git:
        cur_total = display_total
    items = []
    for name, (sz, sub) in cur_children.items():
        if not rel_parts and not include_git and name == ".git":
            continue
        items.append((name, sz, bool(sub)))
    if sort_by == "name":
        items.sort(key=lambda it: it[0].lower())
    else:
        items.sort(key=lambda it: (-it[1], it[0].lower()))
    return display_total, cur_total, items, git_size


def repo_size_summary(tree, fmt_fn=None, repo_name="repo", scanning=False):
    """저장소 용량 요약 1줄용 데이터(TUI·웹·API 공통 단일 정본, 전환 호환으로 유지)."""
    if fmt_fn is None:
        fmt_fn = lambda n: f"{n}B"
    display_total, cur_total, items, git_size = repo_size_listing(
        tree, rel_parts=(), include_git=False, sort_by="size")
    top = [{"name": name, "size": size, "text": fmt_fn(size)}
           for name, size, _is_dir in items[:3]]
    return {
        "repo": repo_name,
        "total": display_total,
        "total_text": fmt_fn(display_total),
        "git": git_size,
        "git_text": fmt_fn(git_size),
        "top": top,
        "scanning": bool(scanning),
    }


def render_repo_size_frame(
    tree,
    rel_parts=(),
    selected=0,
    include_git=False,
    sort_by="size",
    scanning=False,
    error="",
    repo_name="repo",
    fmt_fn=None,
    width=78,
    height=24,
):
    """Render an ncdu-style drilldown frame for repository size."""
    if fmt_fn is None:
        fmt_fn = lambda n: f"{n}B"
    width, height = _clamp_size(width, height)
    inner_w = max(40, width - 2)
    display_total, cur_total, items, git_size = repo_size_listing(
        tree, rel_parts=rel_parts, include_git=include_git, sort_by=sort_by)

    if items:
        selected = max(0, min(selected, len(items) - 1))
    else:
        selected = 0

    lines = []
    git_note = f".git {fmt_fn(git_size)} 포함" if include_git else f".git {fmt_fn(git_size)} 별도"
    title = f" silent-hub · Storage   {repo_name} ({fmt_fn(display_total)} · {git_note})"
    lines.append(_clip(title, inner_w))
    lines.append("─" * inner_w)

    path_str = "/".join(rel_parts) if rel_parts else "/"
    status_str = "Scanning..." if scanning else (f"ERR: {error}" if error else f"sort:{sort_by}")
    lines.append(_clip(f" Path: {path_str}   [{status_str}]", inner_w))

    body_h = max(3, height - 5)
    start = 0
    if selected >= body_h:
        start = selected - body_h + 1
    visible = items[start:start + body_h]

    bar_w = max(8, min(16, inner_w - 44))
    name_w = max(12, inner_w - bar_w - 22)
    denom = cur_total if cur_total > 0 else 1

    if not visible:
        empty_msg = "  (스캔 중...)" if scanning else "  (표시할 항목 없음)"
        lines.append(_clip(empty_msg, inner_w))
    else:
        for idx, (name, sz, is_dir) in enumerate(visible, start=start):
            ratio = (sz / denom * 100.0) if denom else 0.0
            filled = int(round(bar_w * min(1.0, sz / denom)))
            bar = "█" * filled + "░" * (bar_w - filled)
            marker = "▸" if idx == selected else " "
            label = f"{name}/" if is_dir and name != "(files)" else name
            row = f"{marker} {label:<{name_w}} {bar} {fmt_fn(sz):>7} {ratio:5.1f}%"
            lines.append(_clip(row, inner_w))

    while len(lines) < height - 2:
        lines.append("")
    lines.append("─" * inner_w)
    if inner_w >= 104:
        hint = " [↑↓/jk] 이동  [Enter/l] 열기  [Bksp/h] 상위  [←→] 화면  [g] .git  [t] 정렬  [r] 스캔  [Esc/q] Services"
    elif inner_w >= 86:
        hint = " [↑↓/jk] 이동 [Enter/l] 열기 [Bksp/h] 상위 [g] .git [t] 정렬 [r] 스캔 [Esc/q] Services"
    else:
        hint = "[↑↓] 이동 [Enter] 열기 [Bksp] 상위 [g] .git [t] 정렬 [r] 스캔 [Esc/q] Services"
    lines.append(_clip(hint, inner_w))
    return "\n".join(lines)
