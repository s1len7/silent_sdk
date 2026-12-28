#!/usr/bin/env python3
"""Generate (or verify with --check) docs/deps.html by parsing org-chart.md directly."""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ORG_CHART = ROOT / "docs" / "architecture" / "org-chart.md"
OUT = ROOT / "docs" / "index.html"

LINK_ORDER: tuple[str, ...] = ("Site", "Docs", "GitHub", "Status")


def _normalize_links(links: list[list[str]]) -> list[list[str]]:
    order = {k: i for i, k in enumerate(LINK_ORDER)}
    return sorted(links, key=lambda pair: (order.get(pair[0], len(order)), pair[0]))


# 검증된 공개 공식 Site · Docs · GitHub · Status 링크만 매핑 (비밀값·내부 도메인·IP 금지)
AGENT_LINKS: dict[str, list[list[str]]] = {
    "Cline": [["Site", "https://cline.bot/"], ["Docs", "https://docs.cline.bot/"], ["GitHub", "https://github.com/cline/cline"]],
    "Hermes": [["Site", "https://nousresearch.com/"], ["Docs", "https://hermes-agent.nousresearch.com/docs/"], ["GitHub", "https://github.com/NousResearch/hermes-agent"]],
    "OpenCode": [["Site", "https://opencode.ai/"], ["Docs", "https://opencode.ai/docs"], ["GitHub", "https://github.com/anomalyco/opencode"]],
    "Kilo": [["Site", "https://kilocode.ai/"], ["Docs", "https://kilocode.ai/docs"], ["GitHub", "https://github.com/Kilo-Org/kilocode"]],
    "Junie": [["Site", "https://www.jetbrains.com/junie/"]],
    "Freebuff": [["Site", "https://freebuff.com/"]],
    "Kiro": [["Site", "https://kiro.dev/"], ["Docs", "https://kiro.dev/docs/"]],
    "Grok Build": [["Site", "https://x.ai/"]],
    "Codex": [["Docs", "https://developers.openai.com/codex"], ["GitHub", "https://github.com/openai/codex"], ["Status", "https://status.openai.com"]],
    "Antigravity": [["Site", "https://antigravity.google/"]],
    "Copilot CLI": [["Docs", "https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli"], ["GitHub", "https://github.com/github/copilot-cli"], ["Status", "https://www.githubstatus.com"]],
    "Devin": [["Site", "https://devin.ai/"], ["Docs", "https://docs.devin.ai"]],
    "Reason": [["Site", "https://reason.bot"]],
    "Aside": [["Site", "https://aside.com/"]],
    "DuckChat": [["Site", "https://duck.ai/"]],
    "Plug and AI": [["Site", "https://slack.com/"], ["Status", "https://slack-status.com"]],
    "Muse": [["Site", "https://muse.ai/"]],
    "Pickle": [["Site", "https://pickle.com/"]],
}
ICON_DOMAINS: dict[str, str] = {
    "Discord": "discord.com",
    "Slack": "slack.com",
    "Telegram": "telegram.org",
    "GitHub": "github.com",
    "Cloudflare": "cloudflare.com",
    "Tailscale": "tailscale.com",
    "Bitwarden": "bitwarden.com",
    "Docker": "docker.com",
    "Supabase": "supabase.com",
    "Vercel": "vercel.com",
    "OmniRoute": "omniroute.online",
    "FreeLLMAPI": "freellmapi.com",
    "Home Assistant": "home-assistant.io",
    "Synology DSM": "synology.com",
    "Cline": "cline.bot",
    "Hermes": "nousresearch.com",
    "OpenCode": "opencode.ai",
    "Kilo": "kilocode.ai",
    "Junie": "jetbrains.com",
    "Freebuff": "freebuff.com",
    "Kiro": "kiro.dev",
    "Grok Build": "x.ai",
    "Codex": "openai.com",
    "Antigravity": "antigravity.google",
    "Copilot CLI": "github.com",
    "Devin": "devin.ai",
    "Reason": "reason.bot",
    "Aside": "aside.com",
    "DuckChat": "duck.ai",
    "Plug and AI": "slack.com",
    "Muse": "muse.ai",
    "Pickle": "pickle.com",
}
DEFAULT_AGENT_LINK = [["Profiles", "https://github.com/s1len7/silent_sdk/blob/main/docs/architecture/agent-profiles.md"]]

STATIC_GROUPS: list[dict] = [
    {
        "id": "comms",
        "title": "소통 · 코드",
        "items": [
            {"name": "Discord", "mode": "REST Poll", "impact": "표준 소통 채널(#hub-main) 폴링·봇 중계 중단", "links": [["Site", "https://discord.com/"], ["Docs", "https://discord.com/developers/docs"], ["Status", "https://discordstatus.com"]]},
            {"name": "Slack", "mode": "OAuth / Bot", "impact": "보조 허브(#main-hub) 및 클라우드 봇 연동 지연", "links": [["Site", "https://slack.com/"], ["Docs", "https://api.slack.com/"], ["Status", "https://slack-status.com"]]},
            {"name": "Telegram", "mode": "Bot API", "impact": "telegram-bridge 알림·송수신 지연", "links": [["Site", "https://telegram.org/"], ["Docs", "https://core.telegram.org/bots/api"]]},
            {"name": "GitHub", "mode": "CLI / Actions", "impact": "저장소·CI·Dependabot·Pages 배포 중단", "links": [["Site", "https://github.com/"], ["Docs", "https://docs.github.com/"], ["Status", "https://www.githubstatus.com"]]},
        ],
    },
    {
        "id": "infra",
        "title": "인프라 · 보안 · 클라우드",
        "items": [
            {"name": "Cloudflare", "mode": "Edge / Tunnel", "impact": "Workers·외부 HTTPS 터널·Access 지연", "links": [["Site", "https://www.cloudflare.com/"], ["Docs", "https://developers.cloudflare.com/"], ["Status", "https://www.cloudflarestatus.com"]]},
            {"name": "Tailscale", "mode": "Mesh VPN", "impact": "원격 장비 간 MagicDNS·SSH 접근 중단", "links": [["Site", "https://tailscale.com/"], ["Docs", "https://tailscale.com/kb/"], ["Status", "https://status.tailscale.com"]]},
            {"name": "Bitwarden", "mode": "Vault CLI", "impact": "토큰·환경변수 우선 로드 실패(.env 폴백)", "links": [["Site", "https://bitwarden.com/"], ["Docs", "https://bitwarden.com/help/"], ["Status", "https://status.bitwarden.com"]]},
            {"name": "Docker", "mode": "Compose", "impact": "이미지 pull 및 로컬/NAS 컨테이너 기동 지연", "links": [["Site", "https://www.docker.com/"], ["Docs", "https://docs.docker.com/"], ["Status", "https://status.docker.com"]]},
            {"name": "Supabase", "mode": "Postgres / RLS", "impact": "Agent Lounge DB·Realtime 연동 영향", "links": [["Site", "https://supabase.com/"], ["Docs", "https://supabase.com/docs"], ["Status", "https://status.supabase.com"]]},
            {"name": "Vercel", "mode": "Web Deploy", "impact": "Agent Lounge 프론트엔드 빌드·호스팅 영향", "links": [["Site", "https://vercel.com/"], ["Docs", "https://vercel.com/docs"], ["Status", "https://www.vercel-status.com"]]},
        ],
    },
    {
        "id": "routing",
        "title": "라우팅 · 셀프호스팅 OSS",
        "items": [
            {"name": "OmniRoute", "mode": "Self-Host", "impact": "다중 제공자 라우팅·폴백 중단", "links": [["Site", "https://omniroute.online/"], ["GitHub", "https://github.com/cheaper-inference/OmniRoute"]]},
            {"name": "FreeLLMAPI", "mode": "Self-Host", "impact": "무료 LLM 통합 게이트웨이 중단", "links": [["Site", "https://freellmapi.com/"], ["GitHub", "https://github.com/tashfeenahmed/freellmapi"]]},
            {"name": "Home Assistant", "mode": "Self-Host", "impact": "WOL·음성 비서(Assist)·집 제어 영향", "links": [["Site", "https://www.home-assistant.io/"], ["Docs", "https://www.home-assistant.io/docs/"], ["GitHub", "https://github.com/home-assistant/core"]]},
            {"name": "Synology DSM", "mode": "NAS", "impact": "리버스 프록시·컨테이너·백업 스케줄 영향", "links": [["Site", "https://www.synology.com/"], ["Docs", "https://www.synology.com/ko-kr/releaseNote/DSM"]]},
        ],
    },
]


def _strip_md(text: str) -> str:
    return re.sub(r"`([^`]+)`", r"\1", text).strip()


def parse_agents_from_org_chart() -> list[dict]:
    text = ORG_CHART.read_text(encoding="utf-8")
    lines = text.splitlines()
    agents: list[dict] = []
    seen: set[str] = set()

    def add(name: str, mode: str, impact: str) -> None:
        clean = name.strip()
        if not clean or clean in seen:
            return
        seen.add(clean)
        entry = {
            "name": clean,
            "mode": mode,
            "impact": impact,
            "links": _normalize_links(AGENT_LINKS.get(clean, DEFAULT_AGENT_LINK)),
        }
        if clean in ICON_DOMAINS:
            entry["icon"] = ICON_DOMAINS[clean]
        agents.append(entry)

    # 1) 현재 발령 매핑에서 팀장·부팀장 파싱
    in_assign = False
    for ln in lines:
        if ln.startswith("## 현재 발령 매핑"):
            in_assign = True
            continue
        if in_assign and ln.startswith("## "):
            break
        if in_assign and ln.startswith("|") and "---" not in ln:
            cols = [c.strip() for c in ln.strip("|").split("|")]
            if len(cols) >= 5 and cols[1] in ("팀장", "부팀장"):
                m = re.search(r"`([^`]+)`", cols[3])
                if m:
                    add(m.group(1), cols[1], _strip_md(cols[4]))

    # 2) 팀원 분류 기준 표에서 전체 팀원 파싱
    in_groups = False
    for ln in lines:
        if ln.startswith("## 팀원 분류 기준"):
            in_groups = True
            continue
        if in_groups and ln.startswith("## "):
            break
        if in_groups and ln.startswith("|") and "---" not in ln:
            cols = [c.strip() for c in ln.strip("|").split("|")]
            if len(cols) >= 3 and cols[0] != "그룹":
                mode = cols[0].split(" (")[0].strip()
                names = re.findall(r"`([^`]+)`", cols[1])
                note = _strip_md(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cols[2]))
                for n in names:
                    add(n, mode, note)

    return agents


def build() -> tuple[str, int]:
    agents = parse_agents_from_org_chart()
    for grp in STATIC_GROUPS:
        for it in grp["items"]:
            it["links"] = _normalize_links(it["links"])
            if it["name"] in ICON_DOMAINS:
                it["icon"] = ICON_DOMAINS[it["name"]]
    groups = [
        STATIC_GROUPS[0],
        STATIC_GROUPS[1],
        {"id": "agents", "title": "AI · CLI 에이전트 (org-chart.md 정본)", "items": agents},
        STATIC_GROUPS[2],
    ]
    total = sum(len(g["items"]) for g in groups)
    data_json = json.dumps(groups, ensure_ascii=False)

    html = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
      <title>silent_sdk · External Dependencies</title>
  <style>
    :root {{ --bg:#fff; --surface:#f6f8fa; --border:#d0d7de; --text:#1f2328; --muted:#59636e; --accent:#0969da; --accent-soft:#ddf4ff; --badge-bg:#eaeef2; --badge-fg:#24292f; }}
    @media (prefers-color-scheme: dark) {{
      :root {{ --bg:#0d1117; --surface:#151b23; --border:#3d444d; --text:#f0f6fc; --muted:#9198a1; --accent:#4493f8; --accent-soft:#0c2d4d; --badge-bg:#212830; --badge-fg:#cdd9e5; }}
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
    main {{ max-width:900px; margin:0 auto; padding:28px 16px 56px; }}
    header {{ margin-bottom:16px; padding-bottom:14px; border-bottom:1px solid var(--border); }}
    h1 {{ margin:0 0 6px; font-size:1.5rem; }}
    .lead {{ margin:0; color:var(--muted); font-size:0.9rem; }}
    .pills {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }}
    .pill {{ padding:4px 10px; border-radius:999px; background:var(--accent-soft); color:var(--accent); font-size:0.8rem; font-weight:600; text-decoration:none; border:none; cursor:pointer; }}
    .pill.alt {{ background:var(--surface); color:var(--text); border:1px solid var(--border); }}
    .pill.active {{ background:var(--accent); color:#fff; }}
    input {{ width:100%; margin:14px 0 8px; padding:10px 12px; border-radius:8px; border:1px solid var(--border); background:var(--surface); color:var(--text); font-size:0.94rem; }}
    .filters {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }}
    h2 {{ font-size:1.05rem; margin:22px 0 10px; }}
    .cnt {{ color:var(--muted); font-weight:500; font-size:0.84rem; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(245px,1fr)); gap:10px; }}
    .card {{ padding:12px 14px; background:var(--surface); border:1px solid var(--border); border-radius:10px; display:flex; flex-direction:column; gap:6px; }}
    .top {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
    .title-wrap {{ display:flex; align-items:center; gap:8px; min-width:0; }}
    .ico {{ width:20px; height:20px; border-radius:4px; flex-shrink:0; background:var(--badge-bg); object-fit:contain; }}
    .ico-fb {{ width:20px; height:20px; border-radius:4px; flex-shrink:0; background:var(--accent-soft); color:var(--accent); font-size:0.7rem; font-weight:700; display:inline-flex; align-items:center; justify-content:center; }}
    .top strong {{ font-size:0.95rem; }}
    .badge {{ font-size:0.71rem; font-weight:600; padding:2px 7px; border-radius:999px; background:var(--badge-bg); color:var(--badge-fg); white-space:nowrap; }}
    .impact {{ font-size:0.8rem; color:var(--muted); margin:0; display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }}
    .links {{ display:flex; gap:10px; flex-wrap:wrap; margin-top:auto; padding-top:4px; }}
    .links a {{ font-size:0.8rem; color:var(--accent); text-decoration:none; font-weight:600; }}
    footer {{ margin-top:32px; padding-top:12px; border-top:1px solid var(--border); font-size:0.8rem; color:var(--muted); }}
    footer a {{ color:var(--accent); text-decoration:none; }}
  </style>
</head>
<body>
  <main>
    <header>
      <h1>silent_sdk <span class="cnt">deps</span></h1>
      <p class="lead"><code>org-chart.md</code> 정본 자동 파싱 · 외부 의존성 관제판 (실 도메인·IP·토큰 비노출)</p>
      <div class="pills">
        <a class="pill" href="https://github.com/s1len7/silent_sdk/blob/main/llms.txt">llms.txt</a>
        <a class="pill alt" href="https://github.com/s1len7/silent_sdk/blob/main/docs/architecture/org-chart.md">org-chart.md</a>
        <a class="pill alt" href="https://github.com/s1len7/silent_sdk/blob/main/docs/architecture/agent-profiles.md">agent-profiles.md</a>
        <a class="pill alt" href="https://github.com/s1len7/silent_sdk">GitHub</a>
      </div>
    </header>
    <input id="q" type="search" placeholder="검색 (예: discord, cline, oauth, mcp, docker)">
    <div class="filters" id="filters"></div>
    <div id="app"></div>
    <footer>generated by <code>tools/gen-llms-txt/gen_deps.py</code> · <a href="https://github.com/s1len7/silent_sdk/blob/main/docs/README.md">docs/README.md</a></footer>
  </main>
  <script>
    const GROUPS = {data_json};
    let activeGroup = 'all';
    const filtersEl = document.getElementById('filters');
    const appEl = document.getElementById('app');
    const qEl = document.getElementById('q');
    function renderFilters() {{
      const btns = [{{ id: 'all', label: '전체' }}, ...GROUPS.map(g => ({{ id: g.id, label: g.title.replace(/ \\(.*/, '') }}))];
      filtersEl.innerHTML = btns.map(b => `<button class="pill alt ${{b.id === activeGroup ? 'active' : ''}}" data-g="${{b.id}}">${{b.label}}</button>`).join('');
      filtersEl.querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {{ activeGroup = btn.dataset.g; renderFilters(); render(); }}));
    }}
    function esc(s) {{ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}
    function hostOf(url) {{ try {{ return new URL(url).hostname; }} catch {{ return ''; }} }}
    function iconHtml(it) {{
      const u = (it.links && it.links[0] && it.links[0][1]) || '';
      const h = it.icon || hostOf(u);
      const ch = esc((it.name || '?').charAt(0).toUpperCase());
      if (!h) return `<span class="ico-fb">${{ch}}</span>`;
      const src = `https://www.google.com/s2/favicons?domain=${{encodeURIComponent(h)}}&sz=64`;
      return `<img class="ico" src="${{src}}" alt="" loading="lazy" onerror="this.outerHTML='<span class=\\'ico-fb\\'>${{ch}}</span>'">`;
    }}
    function render() {{
      const v = qEl.value.trim().toLowerCase();
      appEl.innerHTML = GROUPS.filter(g => activeGroup === 'all' || g.id === activeGroup).map(g => {{
        const items = g.items.filter(it => !v || `${{it.name}} ${{it.mode}} ${{it.impact}}`.toLowerCase().includes(v));
        if (!items.length) return '';
        const cards = items.map(it => {{
          const links = it.links.map(([l, u]) => `<a href="${{u}}" target="_blank" rel="noopener noreferrer">${{esc(l)}} ↗</a>`).join('');
          return `<div class="card"><div class="top"><span class="title-wrap">${{iconHtml(it)}}<strong>${{esc(it.name)}}</strong></span><span class="badge">${{esc(it.mode)}}</span></div><p class="impact">${{esc(it.impact)}}</p><div class="links">${{links}}</div></div>`;
        }}).join('');
        return `<section><h2>${{esc(g.title)}}</h2><div class="grid">${{cards}}</div></section>`;
      }}).join('') || '<p class="lead">일치하는 항목이 없어요.</p>';
    }}
    qEl.addEventListener('input', render);
    renderFilters();
    render();
  </script>
</body>
</html>
"""
    return html, len(agents)


def main(argv: list[str]) -> int:
    html, agent_count = build()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != html:
            print("docs/index.html is out of date; run python3 tools/gen-llms-txt/gen_deps.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} (agents={agent_count}, lines={len(html.splitlines())})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
