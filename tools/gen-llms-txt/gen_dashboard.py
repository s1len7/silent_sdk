#!/usr/bin/env python3
# silent-log-exception: generator CLI summary and drift stderr message
"""Generate (or verify with --check) docs/dashboard.html from repository source documents.

Reads only the canonical documents in the repository (config/*.md, devices/README.md,
docs/guides/*-oss.md, .agents/skills/README.md, silent-hub docs and config) and renders one
self-contained static page: inline CSS, inline SVG charts, vanilla JS, no external requests.
"""
from __future__ import annotations

import html
import json
import math
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "dashboard.html"
GITHUB_REPO = "https://github.com/s1len7/silent_sdk"
GITHUB_BLOB = GITHUB_REPO + "/blob/main/"

CLASS_ORDER = [("oss", "OSS"), ("non_oss", "비OSS"), ("mixed", "혼합"), ("unknown", "미확인")]
CAUTION_WORDS = (
    "비OSS", "비OSI", "독점", "EULA", "약관", "Commercial", "Community License",
    "Pre-Release", "Commons Clause", "Bitwarden License", "Open WebUI License",
    "CC BY-NC", "enterprise", "GitHub Software License", "OpenAI Terms", "비상업",
)
OS_BUCKETS = ["Windows", "Linux", "macOS", "Linux·macOS", "크로스플랫폼", "기타"]


# ---------------------------------------------------------------------------
# Markdown helpers
# ---------------------------------------------------------------------------

def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _plain(text: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    s = s.replace("`", "").replace("**", "")
    return re.sub(r"\s+", " ", s).strip()


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _first_url(text: str) -> str:
    m = re.search(r"\((https?://[^)\s]+)\)", text)
    if m:
        return m.group(1)
    m = re.search(r"(https?://[^\s)]+)", text)
    return m.group(1) if m else ""


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_sep(line: str) -> bool:
    return bool(re.match(r"^\|[\s:|-]+\|$", line.strip()))


def _tables(lines: list[str]) -> list[dict]:
    tables: list[dict] = []
    heading = ""
    cur = None
    for line in lines:
        if line.startswith("#"):
            heading = line.strip()
        if line.startswith("|"):
            if cur is None:
                cur = {"heading": heading, "header": _cells(line), "rows": []}
                tables.append(cur)
            elif _is_sep(line):
                continue
            else:
                cur["rows"].append(_cells(line))
        else:
            cur = None
    return tables


def _sections(lines: list[str], level: int = 2) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    prefix = "#" * level + " "
    cur_heading = None
    cur_lines: list[str] = []
    for line in lines:
        if line.startswith(prefix):
            if cur_heading is not None:
                out.append((cur_heading, cur_lines))
            cur_heading = line[len(prefix):].strip()
            cur_lines = []
        elif cur_heading is not None:
            cur_lines.append(line)
    if cur_heading is not None:
        out.append((cur_heading, cur_lines))
    return out


def _sub_groups(lines: list[str]) -> list[tuple[str, list[str]]]:
    groups: list[tuple[str, list[str]]] = []
    cur_title = ""
    cur: list[str] = []
    for line in lines:
        if line.startswith("### "):
            if cur_title or any(x.strip() for x in cur):
                groups.append((cur_title, cur))
            cur_title = line[4:].strip()
            cur = []
        else:
            cur.append(line)
    if cur_title or any(x.strip() for x in cur):
        groups.append((cur_title, cur))
    return groups


def _table_rows(lines: list[str], header_first: str | None = None) -> list[list[str]]:
    rows: list[list[str]] = []
    for tb in _tables(lines):
        if header_first is not None and tb["header"][0] != header_first:
            continue
        rows.extend(tb["rows"])
    return rows


# ---------------------------------------------------------------------------
# config/ports.md
# ---------------------------------------------------------------------------

def _scope_devices(scope: str, source: str) -> list[str]:
    devs: list[str] = []
    for part in re.split(r"\s*·\s*", scope):
        part = part.strip()
        if not part:
            continue
        if part.startswith("데스크톱"):
            dev = "desktop"
        elif part.startswith("공용"):
            dev = "tools"
        else:
            dev = re.split(r"[\s(]", part)[0]
        if dev and dev not in devs:
            devs.append(dev)
    if not devs:
        m = re.match(r"devices/([^/]+)/", source)
        if m:
            devs.append(m.group(1))
    return devs


def _project_from_source(source: str) -> str:
    for pat in (
        r"devices/[^/]+/projects/([^/]+)/",
        r"devices/[^/]+/vm/[^/]+/projects/([^/]+)/",
        r"devices/[^/]+/docker/([^/]+)/",
        r"devices/[^/]+/(phonebox)/",
    ):
        m = re.match(pat, source)
        if m:
            return m.group(1)
    return ""


def _port_status(service: str, protocol: str, scope: str) -> tuple[str, str]:
    txt = f"{service} {protocol} {scope}"
    if "멈춤" in txt or "미사용" in txt:
        return "stopped", "중지·미사용"
    if "이전 예정" in txt:
        return "moving", "이전 예정"
    if "opt-in" in txt:
        return "optin", "opt-in"
    return "registered", "정본 등록"


def parse_ports() -> dict:
    lines = _read("config/ports.md").splitlines()
    tables = _tables(lines)
    main = next(t for t in tables if t["header"][:2] == ["Port", "Service"])
    rows: list[dict] = []
    for r in main["rows"]:
        if not r[0].strip().isdigit():
            continue
        port = int(r[0])
        service = _plain(r[1])
        scope = _plain(r[2])
        protocol = _plain(r[3])
        source = _plain(r[4])
        base = re.split(r"\s*\(", service)[0].strip() or service
        status, status_label = _port_status(service, protocol, scope)
        rows.append({
            "port": port,
            "service": service,
            "service_base": base,
            "scope": scope,
            "protocol": protocol,
            "source": source,
            "devices": _scope_devices(scope, source),
            "project": _project_from_source(source),
            "status": status,
            "status_label": status_label,
            "collisions": [],
        })

    # Collision / mismatch section
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## 충돌"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    collisions: list[dict] = []
    cur = None
    for ln in lines[start + 1:end]:
        m = re.match(r"^### (\d+)\. (.+)$", ln)
        if m:
            cur = {"n": int(m.group(1)), "title": _plain(m.group(2)), "lines": []}
            collisions.append(cur)
        elif cur is not None and ln.strip():
            if ln.startswith("|"):
                if _is_sep(ln):
                    continue
                cells = _cells(ln)
                if cells and cells[0].strip() == "서비스":
                    continue
                cur["lines"].append(" · ".join(_plain(c) for c in cells if c.strip()))
            elif ln.lstrip().startswith("- "):
                cur["lines"].append(_plain(ln.lstrip()[2:]))
            else:
                cur["lines"].append(_plain(ln))

    dev_labels = {"desktop": "데스크톱 (desktop)", "ds218plus": "NAS (ds218plus)"}
    for b in collisions:
        t = b["title"]
        b["is_note"] = t.startswith("포트는 아니지만")
        if b["is_note"]:
            b["port"] = None
            b["protocol"] = ""
            b["device"] = ""
            b["deviceLabel"] = ""
            b["kind"] = "문서 표기"
            b["headline"] = t
            continue
        head = t.split("—")[0]
        mp = re.search(r"(TCP|UDP)\s+(\d+)", head)
        b["protocol"] = mp.group(1) if mp else ""
        b["port"] = int(mp.group(2)) if mp else None
        if t.startswith("데스크톱"):
            b["device"] = "desktop"
        elif t.startswith("NAS"):
            b["device"] = "ds218plus"
        else:
            b["device"] = ""
        b["deviceLabel"] = dev_labels.get(b["device"], b["device"])
        mk = re.search(r"\(([^()]*(?:충돌|표기)[^()]*)\)\s*$", t)
        b["kind"] = mk.group(1) if mk else ""
        b["headline"] = _plain(re.sub(r"\s*\([^()]*(?:충돌|표기)[^()]*\)\s*$", "", t))
        b["severity"] = "danger" if "실제 충돌" in t else "warn"

    # Client references (not listening ports)
    refs: list[dict] = []
    ref_start = next((i for i, ln in enumerate(lines) if ln.startswith("## 수신 포트가 아닌 참조")), None)
    if ref_start is not None:
        for ln in lines[ref_start + 1:]:
            if ln.startswith("## "):
                break
            if ln.lstrip().startswith("- "):
                text = _plain(ln.lstrip()[2:])
                if " — " in text:
                    target, rest = text.split(" — ", 1)
                else:
                    target, rest = text, ""
                refs.append({"target": target.strip(), "desc": rest.strip()})

    return {"rows": rows, "collisions": collisions, "references": refs}


# ---------------------------------------------------------------------------
# config/bots.md
# ---------------------------------------------------------------------------

def _platform_status_kind(status: str) -> str:
    if "운영 중" in status:
        return "live"
    if "계획" in status:
        return "planned"
    if "미구현" in status:
        return "idea"
    return "other"


def parse_bots() -> dict:
    text = _read("config/bots.md")
    lines = text.splitlines()
    sections = _sections(lines, 2)
    summary_tb = next(t for t in _tables(lines) if t["header"][:2] == ["플랫폼", "봇 · 자동화"])
    numbered: dict[int, tuple[str, list[str]]] = {}
    for heading, body in sections:
        m = re.match(r"^(\d+)\.\s*(.+)$", heading)
        if m:
            numbered[int(m.group(1))] = (heading, body)

    platforms: list[dict] = []
    total_rows = 0
    for idx, r in enumerate(summary_tb["rows"], start=1):
        name = _plain(r[0])
        bots = _plain(r[1])
        status = _plain(r[2])
        source = _plain(r[3])
        sec_body = numbered.get(idx, ("", []))[1]
        tables: list[dict] = []
        for tb in _tables(sec_body):
            rows = []
            for row in tb["rows"]:
                if not any(c.strip() for c in row):
                    continue
                fields = []
                for j in range(1, len(tb["header"])):
                    val = _plain(row[j]) if j < len(row) else ""
                    if val:
                        fields.append([_plain(tb["header"][j]), val])
                rows.append({"name": _plain(row[0]), "fields": fields})
            if not rows:
                continue
            heading = tb["heading"].lstrip("#").strip()
            heading = re.sub(r"^\d+\.\s*", "", heading) or "기본 표"
            tables.append({"title": heading, "header": [_plain(c) for c in tb["header"]], "rows": rows})
            total_rows += len(rows)
        platforms.append({
            "platform": name,
            "bots": bots,
            "status": status,
            "status_kind": _platform_status_kind(status),
            "source": source,
            "tables": tables,
            "row_count": sum(len(t["rows"]) for t in tables),
        })
    return {"platforms": platforms, "total_rows": total_rows}


# ---------------------------------------------------------------------------
# config/env.md
# ---------------------------------------------------------------------------

def parse_env() -> dict:
    text = _read("config/env.md")
    lines = text.splitlines()
    domains: list[dict] = []
    for heading, body in _sections(lines, 2):
        m = re.match(r"^(\d+)\.\s*(.+)$", heading)
        if not m:
            continue
        label = m.group(2).strip()
        subs: list[dict] = []
        total = 0
        for sub_title, sub_body in _sub_groups(body):
            count = sum(1 for r in _table_rows(sub_body, "키") if r)
            if sub_title:
                sub_label = re.sub(r"^\d+(?:\.\d+)?\s*", "", sub_title).strip()
                subs.append({"label": sub_label, "count": count})
            total += count
        domains.append({"label": label, "count": total, "subs": subs})
    stated = None
    defined = None
    os_vars = None
    mm = re.search(r"개수:\s*\*\*(\d+)개\*\*\s*—.*?(\d+)개\s*\+.*?(\d+)개", text)
    if mm:
        stated, defined, os_vars = int(mm.group(1)), int(mm.group(2)), int(mm.group(3))
    return {
        "domains": domains,
        "parsed": sum(d["count"] for d in domains),
        "stated": stated,
        "defined": defined,
        "os_vars": os_vars,
    }


# ---------------------------------------------------------------------------
# config/runners.md
# ---------------------------------------------------------------------------

def _os_bucket(os_name: str) -> str:
    s = os_name
    if "크로스플랫폼" in s or ("Windows" in s and "Linux" in s and "macOS" in s):
        return "크로스플랫폼"
    if "Windows" in s and "Linux" not in s and "macOS" not in s:
        return "Windows"
    if "Linux" in s and "macOS" in s and "Windows" not in s:
        return "Linux·macOS"
    if "Linux" in s and "Windows" not in s and "macOS" not in s:
        return "Linux"
    if "macOS" in s and "Windows" not in s and "Linux" not in s:
        return "macOS"
    return "기타"


def _runner_scope(path: str) -> str:
    m = re.match(r"devices/([^/]+)/", path)
    if m:
        return m.group(1)
    if path.startswith("tools/"):
        return "tools"
    return ""


def parse_runners() -> dict:
    lines = _read("config/runners.md").splitlines()
    tables = [t for t in _tables(lines) if t["header"][0] == "경로" and len(t["header"]) > 1 and t["header"][1] == "OS"]
    entries: list[dict] = []
    per_table: list[int] = []
    for tb in tables:
        per_table.append(len(tb["rows"]))
        for r in tb["rows"]:
            path = _plain(r[0])
            os_name = _plain(r[1])
            entries.append({
                "path": path,
                "os": os_name,
                "os_bucket": _os_bucket(os_name),
                "scope": _runner_scope(path),
                "run": _plain(r[2]) if len(r) > 2 else "",
                "idem": _plain(r[3]) if len(r) > 3 else "",
                "log": _plain(r[4]) if len(r) > 4 else "",
            })
    counts = Counter(e["os_bucket"] for e in entries)
    buckets = [{"label": b, "count": counts.get(b, 0)} for b in OS_BUCKETS if counts.get(b, 0)]
    return {"entries": entries, "buckets": buckets, "per_table": per_table}


# ---------------------------------------------------------------------------
# devices/README.md
# ---------------------------------------------------------------------------

def parse_devices() -> list[dict]:
    lines = _read("devices/README.md").splitlines()
    devices: list[dict] = []
    category = ""
    deprecated = False
    for ln in lines:
        if ln.startswith("## "):
            category = ln[3:].strip()
            deprecated = "사용 중단" in category
            continue
        m = re.match(r"^\s*-\s*\[([^\]]+)\]\(([^)]+)\)\s*—\s*(.+)$", ln)
        if not m:
            continue
        name, rel, desc = m.group(1).strip(), m.group(2).strip(), _plain(m.group(3))
        dev_id = rel.split("/")[0]
        if dev_id.startswith("_"):
            continue
        devices.append({
            "id": dev_id,
            "name": name,
            "desc": desc,
            "category": category,
            "deprecated": deprecated,
            "pseudo": False,
            "bots": [],
        })
    devices.append({
        "id": "tools",
        "name": "공용 (tools)",
        "desc": "장비에 묶이지 않는 저장소 공용 도구의 포트·진입점",
        "category": "공용 도구",
        "deprecated": False,
        "pseudo": True,
        "bots": [],
    })
    return devices


# ---------------------------------------------------------------------------
# OSS license inventory
# ---------------------------------------------------------------------------

def _classify(license_text: str) -> str:
    c = _plain(license_text)
    if "혼합" in c:
        return "mixed"
    if c.startswith("비OSS"):
        return "non_oss"
    if c.startswith("미확인") or c.startswith("미선언") or c.startswith("(저장소 라이선스 미선언"):
        return "unknown"
    if "미기재" in c and not re.search(r"MIT|Apache|BSD|GPL|PSF|Zlib|OFL", c):
        return "unknown"
    if c.startswith("("):
        if "비OSI" in c:
            return "non_oss"
        if "미선언" in c:
            return "unknown"
        return "oss"
    return "oss"


def _family(license_text: str) -> str:
    c = _plain(license_text)
    hits: list[tuple[int, str]] = []
    for name, pat in (
        ("GPL", r"A?L?GPL"),
        ("Apache", r"Apache"),
        ("BSD", r"BSD|OpenSSH"),
        ("MIT", r"\bMIT\b|MIT-CMU|MIT OR|MIT AND"),
    ):
        m = re.search(pat, c)
        if m:
            hits.append((m.start(), name))
    if not hits:
        return "기타 OSS"
    hits.sort(key=lambda x: x[0])
    return hits[0][1]


def _caution(license_text: str) -> bool:
    c = _plain(license_text)
    return any(w in c for w in CAUTION_WORDS)


def parse_oss() -> dict:
    items: list[dict] = []

    def add(name: str, license_text: str, group: str, sub: str, source: str,
            source_group: str, link: str = "", extra: dict | None = None) -> None:
        lic = _plain(license_text)
        cls = _classify(license_text)
        item = {
            "name": name,
            "license": lic,
            "group": group,
            "sub": sub,
            "source": source,
            "source_group": source_group,
            "link": link,
            "cls": cls,
            "family": _family(license_text) if cls == "oss" else "",
            "caution": _caution(license_text) if cls == "oss" else False,
        }
        if extra:
            item.update(extra)
        items.append(item)

    # 1) runtime-requirements.md — two tables
    rt_path = "docs/guides/runtime-requirements.md"
    rt_lines = _read(rt_path).splitlines()
    for heading, body in _sections(rt_lines, 2):
        for tb in _tables(body):
            if tb["header"][0] != "도구" or tb["header"][-1] != "라이선스":
                continue
            site_i = tb["header"].index("공식 사이트") if "공식 사이트" in tb["header"] else -1
            gh_i = tb["header"].index("GitHub") if "GitHub" in tb["header"] else -1
            group = "런타임·도구" if "요구사항" in heading else "CI 전용 도구"
            for r in tb["rows"]:
                link = ""
                if site_i >= 0:
                    link = _first_url(r[site_i])
                if not link and gh_i >= 0:
                    link = _first_url(r[gh_i])
                add(_plain(r[0]), r[-1], group, heading, rt_path, "runtime", link)

    # 2) container-images-oss.md — one table
    ct_path = "docs/guides/container-images-oss.md"
    ct_lines = _read(ct_path).splitlines()
    for tb in _tables(ct_lines):
        if tb["header"][0] != "이미지":
            continue
        site_i = tb["header"].index("공식 사이트") if "공식 사이트" in tb["header"] else -1
        gh_i = tb["header"].index("GitHub 저장소") if "GitHub 저장소" in tb["header"] else -1
        for r in tb["rows"]:
            link = _first_url(r[site_i]) if site_i >= 0 else ""
            if not link and gh_i >= 0:
                link = _first_url(r[gh_i])
            add(_plain(r[0]), r[-1], "컨테이너 이미지", "compose 이미지 53종", ct_path, "containers", link)

    # 3) tools-and-devices-oss.md — D / E / F tables + appendix
    td_path = "docs/guides/tools-and-devices-oss.md"
    td_lines = _read(td_path).splitlines()
    appendix = {"title": "", "rows": 0, "summary": ""}
    for tb in _tables(td_lines):
        if tb["header"][0] != "#":
            continue
        heading = tb["heading"].lstrip("#").strip()
        if "부록" in heading:
            appendix["title"] = heading
            appendix["rows"] = len(tb["rows"])
            continue
        if not re.match(r"^[DEF]\.", heading):
            continue
        site_i = tb["header"].index("공식 사이트") if "공식 사이트" in tb["header"] else -1
        gh_i = tb["header"].index("GitHub") if "GitHub" in tb["header"] else -1
        label = re.sub(r"\s*\(\d+건\)\s*$", "", heading)
        group = "장비 셋업 도구" if heading.startswith("D.") else ("셋업 스킬·애드온" if heading.startswith("E.") else "tools/ 의존성")
        for r in tb["rows"]:
            link = _first_url(r[site_i]) if site_i >= 0 else ""
            if not link and gh_i >= 0:
                link = _first_url(r[gh_i])
            add(_plain(r[1]), r[-1], group, label, td_path, "tools", link)
    m_app = re.search(r"판정 요약:\s*(.+?)(?:\.\s|\n)", _read(td_path))
    if m_app:
        appendix["summary"] = _plain(m_app.group(1))
    for it in items:
        if it["name"] == "VS Code 확장 44종" and appendix["title"]:
            it["appendix"] = appendix

    # 4) .agents/skills/README.md — external + adapted tables
    sk_path = ".agents/skills/README.md"
    sk_text = _read(sk_path)
    sk_lines = sk_text.splitlines()
    for heading, body in _sections(sk_lines, 2):
        if heading.startswith("custom"):
            continue
        m = re.match(r"^(external|adapted)\b", heading)
        if not m:
            continue
        sub = m.group(1)
        for tb in _tables(body):
            if tb["header"][0] != "이름":
                continue
            for r in tb["rows"]:
                name = _plain(r[0])
                lic_part = r[3].split("·")[-1].strip() if "·" in r[3] else r[3]
                link = _first_url(r[3]) or _first_url(r[2])
                add(name, lic_part, "업스트림 스킬", sub, sk_path, "skills", link)

    # skills summary counts
    skills_total = external = adapted = custom = 0
    m_sk = re.search(r"전체\s*(\d+)개\s*—\s*external\s*(\d+)\s*·\s*adapted\s*(\d+)\s*·\s*custom\s*(\d+)", sk_text)
    if m_sk:
        skills_total, external, adapted, custom = (int(m_sk.group(i)) for i in range(1, 5))

    classes = {cid: 0 for cid, _ in CLASS_ORDER}
    for it in items:
        classes[it["cls"]] += 1
    fam_counter = Counter(it["family"] for it in items if it["family"])
    families = [{"label": k, "count": v} for k, v in sorted(fam_counter.items(), key=lambda kv: (-kv[1], kv[0]))]

    source_defs = [
        ("runtime", "런타임·CI 도구", rt_path),
        ("containers", "컨테이너 이미지", ct_path),
        ("tools", "장비·도구 의존성", td_path),
        ("skills", "업스트림 스킬", sk_path),
    ]
    sources = []
    for sid, label, doc in source_defs:
        group_items = [it for it in items if it["source_group"] == sid]
        parts = {cid: sum(1 for it in group_items if it["cls"] == cid) for cid, _ in CLASS_ORDER}
        sources.append({"id": sid, "label": label, "doc": doc, "total": len(group_items), "parts": parts})

    attention = sum(1 for it in items if it["cls"] != "oss" or it["caution"])
    return {
        "items": items,
        "classes": classes,
        "families": families,
        "sources": sources,
        "total": len(items),
        "attention": attention,
        "skills": {"total": skills_total, "external": external, "adapted": adapted, "custom": custom},
    }


# ---------------------------------------------------------------------------
# Architecture flow cards (parsed from live docs)
# ---------------------------------------------------------------------------

def _line_with(lines: list[str], needle: str) -> str:
    for ln in lines:
        if needle in ln:
            return ln
    return ""


def _fact_line(line: str) -> str:
    s = line.lstrip()
    if s.startswith("- "):
        s = s[2:]
    s = _plain(s)
    return re.sub(r"^\d+\.\s*", "", s)


def _bullet_with(lines: list[str], needle: str) -> str:
    for ln in lines:
        if ln.lstrip().startswith("- ") and needle in ln:
            return _fact_line(ln)
    return _fact_line(_line_with(lines, needle))


def parse_flows(ports: list[dict]) -> list[dict]:
    flows: list[dict] = []

    # Flow 1: GitHub push -> Cloudflare Worker -> local update
    gw = _read("devices/cloudflare-worker/projects/github-push-webhook/README.md")
    gw_lines = gw.splitlines()
    cw_lines = _read("devices/cloudflare-worker/README.md").splitlines()
    setup_line = ""
    in_gw = False
    for ln in cw_lines:
        if ln.startswith("### github-push-webhook"):
            in_gw = True
            continue
        if in_gw and ln.startswith("### "):
            break
        if in_gw and ln.startswith("- Setup:"):
            setup_line = _plain(ln[2:])
            break
    cw_status = ""
    if "미배포" in setup_line:
        cw_status = "미배포 뼈대"
    elif setup_line:
        cw_status = "배포됨"
    flow_line = _plain(_line_with(gw_lines, "→"))
    flows.append({
        "id": "github-push",
        "title": "GitHub push → Cloudflare Worker → 로컬 갱신",
        "summary": flow_line or _plain(gw_lines[2]),
        "badge": cw_status or "Worker 문서",
        "badge_kind": "warn" if "미배포" in cw_status else "ok",
        "steps": [
            {"label": "GitHub Webhook", "sub": "Just the push event · ALLOWED_REFS 기본 refs/heads/main"},
            {"label": "Cloudflare Worker", "sub": "github-push-webhook · X-Hub-Signature-256 HMAC-SHA256 검증"},
            {"label": "LOCAL_UPDATE_URL", "sub": "Bearer LOCAL_UPDATE_TOKEN + 서명 POST"},
            {"label": "tools/silent-hub/safe_pull.py", "sub": "깨끗하고 뒤처졌을 때만 fast-forward"},
        ],
        "facts": [
            _bullet_with(gw_lines, "X-Hub-Signature-256"),
            _bullet_with(gw_lines, "X-GitHub-Event: ping"),
            _bullet_with(gw_lines, "ALLOWED_REFS"),
            _bullet_with(gw_lines, "LOCAL_UPDATE_URL"),
            _bullet_with(gw_lines, "FORWARD_TIMEOUT_MS"),
            _bullet_with(gw_lines, "safe_pull.py"),
        ],
        "sources": [
            {"label": "github-push-webhook/README.md", "path": "devices/cloudflare-worker/projects/github-push-webhook/README.md"},
            {"label": "cloudflare-worker/README.md", "path": "devices/cloudflare-worker/README.md"},
            {"label": "safe_pull.py", "path": "tools/silent-hub/safe_pull.py"},
        ],
    })

    # Flow 2: Pickle / Muse -> HTTPS 443 -> remote-mcp
    rm = _read("tools/silent-hub/remote-mcp/README.md")
    rm_lines = rm.splitlines()
    cfg = json.loads(_read("tools/silent-hub/remote-mcp/config.json"))
    n_actions = len(cfg.get("actions", {}))
    m_tools = re.search(r"전체 도구 (\d+)개", rm)
    n_tools = int(m_tools.group(1)) if m_tools else 0
    group_line = _fact_line(_line_with(rm_lines, "**그룹 필터**"))
    groups = re.findall(r"`(muse|core|chat)`\s*=", _line_with(rm_lines, "**그룹 필터**"))
    flows.append({
        "id": "remote-mcp",
        "title": "Pickle · Muse → HTTPS 443 → desktop remote-mcp",
        "summary": _clip(_plain(rm_lines[2]), 200),
        "badge": f"HTTPS 443 → :{cfg.get('port')}",
        "badge_kind": "info",
        "steps": [
            {"label": "Pickle · Muse", "sub": "SSH 클라이언트가 없는 격리 환경 · HTTPS 443만 사용"},
            {"label": "NAS DSM 역방향 프록시 · Caddy · Cloudflare Tunnel", "sub": "TLS 종료 후 desktop 8790으로 전달"},
            {"label": "remote-mcp", "sub": f"바인딩 {cfg.get('host')}:{cfg.get('port')} · {cfg.get('token_env')} 비면 기동 안 함"},
            {"label": "config.json 허용 action", "sub": f"{n_actions}개 · shell=False · 미등록 action 403"},
            {"label": "MCP 도구", "sub": f"전체 도구 {n_tools}개 · group={'|'.join(groups)} · compact=1"},
        ],
        "facts": [
            _bullet_with(rm_lines, "Fail-closed"),
            _bullet_with(rm_lines, "임의 명령 실행 불가"),
            _bullet_with(rm_lines, "바인딩과 노출 범위"),
            _bullet_with(rm_lines, "감사 로그"),
            _clip(group_line, 260),
            _clip(_bullet_with(rm_lines, "Muse 한 턴 안에서"), 180),
            f"config.json actions: {', '.join(sorted(cfg.get('actions', {})))}",
        ],
        "sources": [
            {"label": "remote-mcp/README.md", "path": "tools/silent-hub/remote-mcp/README.md"},
            {"label": "remote-mcp/config.json", "path": "tools/silent-hub/remote-mcp/config.json"},
            {"label": "overview-diagram.md", "path": "docs/architecture/overview-diagram.md"},
        ],
    })

    # Flow 3: TUI <-> Web shared page_items()
    core_py = _read("tools/silent-hub/core.py")
    m_views = re.search(r'VIEW_ORDER = \(([^)]+)\)', core_py)
    views = re.findall(r'"([^"]+)"', m_views.group(1)) if m_views else []
    tui_pages = _read("tools/silent-hub/tui_pages.py")
    pi_start = tui_pages.find("def page_items(")
    pi_body = tui_pages[pi_start:pi_start + 3000] if pi_start >= 0 else ""
    next_def = pi_body.find("\ndef ", 10)
    if next_def > 0:
        pi_body = pi_body[:next_def]
    branches = re.findall(r'if view == "([^"]+)"', pi_body)
    hub_agents = _read("tools/silent-hub/AGENTS.md").splitlines()
    web_readme = _read("tools/silent-hub/web/README.md").splitlines()
    web_port = next((str(p["port"]) for p in ports if p["service"].startswith("silent-hub 모니터")), "")
    flows.append({
        "id": "page-items",
        "title": "TUI ↔ Web 공용 page_items() 모델",
        "summary": _clip(_fact_line(_line_with(hub_agents, "모든 신규 기능은 공용 코어와")), 200),
        "badge": "TUI·웹 단일 정본",
        "badge_kind": "ok",
        "steps": [
            {"label": "core.VIEW_ORDER", "sub": f"{len(views)}개 탭 순서 단일 정본"},
            {"label": "tui_pages.page_items()", "sub": "선택 항목 목록을 렌더링 행과 같은 순서로 반환"},
            {"label": "TUI tui.py", "sub": "터미널 프레임 렌더 · 키 해석 handle_page_key"},
            {"label": "Web monitor-server.py", "sub": (("포트 " + web_port + " · ") if web_port else "") + "서버 렌더 프레임 · JS는 키·선택만"},
            {"label": "POST /api/page/action", "sub": "_origin_ok() 403 → authenticated() 401 → page_action_payload"},
        ],
        "facts": [
            "core.VIEW_ORDER: " + ", ".join(views),
            "page_items() 분기: " + ", ".join(branches) + " (+ 기본 overview.processes)",
            _clip(_fact_line(_line_with(hub_agents, "키는 `Space`")), 220),
            _clip(_fact_line(_line_with(web_readme, "POST /api/page/action")), 240),
            _clip(_fact_line(_line_with(hub_agents, "TUI·웹 동시 반영·단일 정본")), 240),
        ],
        "sources": [
            {"label": "silent-hub/AGENTS.md", "path": "tools/silent-hub/AGENTS.md"},
            {"label": "core.py", "path": "tools/silent-hub/core.py"},
            {"label": "tui_pages.py", "path": "tools/silent-hub/tui_pages.py"},
            {"label": "web/README.md", "path": "tools/silent-hub/web/README.md"},
        ],
    })

    # Flow 4: scrcpy 3 modes
    sc_lines = _read("tools/silent-hub/scrcpy/README.md").splitlines()
    modes: list[dict] = []
    in_modes = False
    for ln in sc_lines:
        if ln.strip().startswith("### 연결 방식 세 가지"):
            in_modes = True
            continue
        if in_modes and ln.startswith("### "):
            break
        if in_modes:
            m = re.match(r"^\*\*(\d+)\.\s*(.+?)\*\*\s*—\s*(.+)$", ln.strip())
            if m:
                modes.append({"n": int(m.group(1)), "title": _plain(m.group(2)), "desc": _plain(m.group(3))})
    sc_files = sorted(p.name for p in (ROOT / "tools/silent-hub/scrcpy").iterdir() if p.name.startswith("connect-scrcpy"))
    flows.append({
        "id": "scrcpy",
        "title": "scrcpy 폰 연결 3가지 모드",
        "summary": _clip(_plain(sc_lines[2]), 200),
        "badge": f"{len(modes)}가지 연결 모드",
        "badge_kind": "ok",
        "steps": [
            {"label": " · ".join(sc_files), "sub": "Windows PowerShell · macOS/Linux bash · 더블클릭 래퍼"},
            {"label": "-ListOnly / --list", "sub": "연결·창 없이 발견 폰을 JSON 배열로"},
            {"label": "core_scrcpy.py", "sub": "shell=False argv · 시리얼 정규식 검증 · 5초 캐시"},
            {"label": "Phones 탭 (view=scrcpy)", "sub": 'page_items("scrcpy") TUI·웹 공용 [x]/[ ]'},
        ],
        "modes": modes,
        "facts": [
            _clip(_fact_line(_line_with(sc_lines, "`-ListOnly`는")), 240),
            _clip(_fact_line(_line_with(hub_agents, "Phones` 탭")), 240),
            "스크립트: " + ", ".join(sc_files),
        ],
        "sources": [
            {"label": "scrcpy/README.md", "path": "tools/silent-hub/scrcpy/README.md"},
            {"label": "silent-hub/AGENTS.md", "path": "tools/silent-hub/AGENTS.md"},
            {"label": "core_scrcpy.py", "path": "tools/silent-hub/core_scrcpy.py"},
        ],
    })
    return flows


# ---------------------------------------------------------------------------
# Data assembly
# ---------------------------------------------------------------------------

def build_data() -> dict:
    ports_data = parse_ports()
    ports = ports_data["rows"]
    collisions = ports_data["collisions"]
    for c in collisions:
        if c.get("is_note") or c.get("port") is None:
            c["portRows"] = []
            continue
        rows = [i for i, p in enumerate(ports) if p["port"] == c["port"] and c["device"] in p["devices"]]
        c["portRows"] = rows
        for i in rows:
            ports[i]["collisions"].append(c["n"])

    svc_map: dict[str, dict] = {}
    for i, p in enumerate(ports):
        e = svc_map.setdefault(p["service_base"], {"name": p["service_base"], "count": 0, "ports": [], "devices": []})
        e["count"] += 1
        e["ports"].append(i)
        for d in p["devices"]:
            if d not in e["devices"]:
                e["devices"].append(d)
    services = sorted(svc_map.values(), key=lambda s: (-s["count"], s["name"]))

    bots = parse_bots()
    env = parse_env()
    runners = parse_runners()
    devices = parse_devices()
    oss = parse_oss()

    # link bots to devices by canonical paths mentioned in bot tables
    for d in devices:
        needle = f"devices/{d['id']}/"
        matched = []
        for plat in bots["platforms"]:
            texts = [plat["source"]]
            for tb in plat["tables"]:
                for row in tb["rows"]:
                    texts.append(row["name"])
                    texts.extend(v for _, v in row["fields"])
            if needle in " ".join(texts):
                matched.append(plat["platform"])
        d["bots"] = matched

    flows = parse_flows(ports)

    real_devices = [d for d in devices if not d["pseudo"]]
    kpi = {
        "devices": len(real_devices),
        "devices_deprecated": sum(1 for d in real_devices if d["deprecated"]),
        "ports": len(ports),
        "unique_ports": len({p["port"] for p in ports}),
        "services": len(services),
        "collisions": sum(1 for c in collisions if not c.get("is_note")),
        "collisions_real": sum(1 for c in collisions if not c.get("is_note") and c.get("severity") == "danger"),
        "collisions_config": sum(1 for c in collisions if not c.get("is_note") and c.get("severity") == "warn"),
        "bot_platforms": len(bots["platforms"]),
        "bot_rows": bots["total_rows"],
        "env_keys": env["parsed"],
        "env_stated": env["stated"] or env["parsed"],
        "env_domains": len(env["domains"]),
        "env_os": env["os_vars"] or 0,
        "runners": len(runners["entries"]),
        "runners_tools": runners["per_table"][0] if runners["per_table"] else 0,
        "runners_devices": runners["per_table"][1] if len(runners["per_table"]) > 1 else 0,
        "oss_total": oss["total"],
        "oss_oss": oss["classes"]["oss"],
        "oss_non_oss": oss["classes"]["non_oss"],
        "oss_mixed": oss["classes"]["mixed"],
        "oss_unknown": oss["classes"]["unknown"],
        "oss_attention": oss["attention"],
        "skills_total": oss["skills"]["total"],
    }

    return {
        "kpi": kpi,
        "devices": devices,
        "ports": ports,
        "services": services,
        "collisions": collisions,
        "references": ports_data["references"],
        "bots": bots,
        "env": env,
        "runners": runners,
        "oss": oss,
        "flows": flows,
    }


# ---------------------------------------------------------------------------
# Inline SVG charts (no external scripts, CSS-variable driven colors)
# ---------------------------------------------------------------------------

def _svg_donut(classes: list[dict]) -> str:
    total = sum(c["count"] for c in classes) or 1
    r = 70.0
    circumference = 2 * math.pi * r
    parts = ['<svg class="chart-donut" viewBox="0 0 200 200" role="img" aria-label="라이선스 분류 비중 도넛 차트">']
    offset = 0.0
    for i, seg in enumerate(classes):
        length = seg["count"] / total * circumference
        gap = 2.0 if length > 6 else 0.0
        dash = max(length - gap, 0.0)
        parts.append(
            f'<circle class="seg sg-{i}" cx="100" cy="100" r="{r:.1f}" fill="none" stroke-width="26" '
            f'stroke-dasharray="{dash:.2f} {circumference - dash:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 100 100)">'
            f'<title>{html.escape(seg["label"])} {seg["count"]}개 ({seg["count"] / total * 100:.1f}%)</title></circle>'
        )
        offset += length
    parts.append(f'<text x="100" y="97" text-anchor="middle" class="donut-total">{total}</text>')
    parts.append('<text x="100" y="117" text-anchor="middle" class="donut-cap">총 항목</text>')
    parts.append('</svg>')
    return "".join(parts)


def _svg_family_bars(families: list[dict]) -> str:
    width, row_h, top = 520, 32, 8
    maxv = max((f["count"] for f in families), default=1) or 1
    height = top * 2 + row_h * len(families)
    out = [f'<svg class="chart-bars" viewBox="0 0 {width} {height}" role="img" aria-label="OSS 라이선스 계열별 항목 수 막대 차트">']
    for i, f in enumerate(families):
        y = top + i * row_h
        bw = 360 * f["count"] / maxv
        out.append(f'<text x="0" y="{y + 21}" class="svg-label">{html.escape(f["label"])}</text>')
        out.append(f'<rect x="82" y="{y + 8}" width="360" height="16" rx="5" class="track"/>')
        out.append(
            f'<rect x="82" y="{y + 8}" width="{max(bw, 2):.1f}" height="16" rx="5" class="fbar fg-{i}">'
            f'<title>{html.escape(f["label"])} {f["count"]}개</title></rect>'
        )
        out.append(f'<text x="{82 + 360 + 12}" y="{y + 21}" class="svg-num">{f["count"]}</text>')
    out.append('</svg>')
    return "".join(out)


def _svg_source_stack(sources: list[dict], classes: list[dict]) -> str:
    width, row_h, top = 1120, 52, 6
    height = top * 2 + row_h * len(sources)
    out = [f'<svg class="chart-stack" viewBox="0 0 {width} {height}" role="img" aria-label="정본 문서별 라이선스 분류 누적 막대 차트">']
    for i, s in enumerate(sources):
        y = top + i * row_h
        out.append(
            f'<text x="0" y="{y + 15}" class="svg-label">{html.escape(s["label"])}'
            f' <tspan class="svg-muted">· {s["total"]}개</tspan></text>'
        )
        x = 0.0
        total = s["total"] or 1
        for ci, c in enumerate(classes):
            n = s["parts"].get(c["id"], 0)
            if not n:
                continue
            full = width * n / total
            wseg = full - 3 if full > 7 else full
            out.append(
                f'<rect x="{x:.1f}" y="{y + 23}" width="{max(wseg, 1):.1f}" height="18" rx="4" class="sbar sg-{ci}">'
                f'<title>{html.escape(s["label"])} · {html.escape(c["label"])} {n}개</title></rect>'
            )
            x += full
    out.append('</svg>')
    return "".join(out)


def _donut_legend(classes: list[dict]) -> str:
    total = sum(c["count"] for c in classes) or 1
    parts = []
    for i, c in enumerate(classes):
        pct = c["count"] / total * 100
        parts.append(
            f'<button type="button" class="leg-item" data-lic-class="{c["id"]}">'
            f'<span class="sw sg-bg-{i}"></span><span class="leg-label">{html.escape(c["label"])}</span>'
            f'<b>{c["count"]}</b><em>{pct:.1f}%</em></button>'
        )
    return "".join(parts)


def _source_legend(classes: list[dict]) -> str:
    return "".join(
        f'<span class="leg-static"><span class="sw sg-bg-{i}"></span>{html.escape(c["label"])}</span>'
        for i, c in enumerate(classes)
    )


# ---------------------------------------------------------------------------
# HTML template
# ---------------------------------------------------------------------------

HTML_TEMPLATE = r'''<!doctype html>
<html lang="ko" data-theme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>silent_sdk · Repository Dashboard</title>
  <script>
    (function () {
      try {
        var saved = localStorage.getItem('silent-dashboard-theme');
        if (saved === 'dark' || saved === 'light') { document.documentElement.dataset.theme = saved; return; }
      } catch (e) { /* storage disabled: fall through to system preference */ }
      var dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    })();
  </script>
  <style>
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; -webkit-text-size-adjust: 100%; }
    :root {
      --bg: #f4f6fa;
      --bg-grad-1: rgba(99, 102, 241, .14);
      --bg-grad-2: rgba(14, 165, 233, .12);
      --surface: #ffffff;
      --surface-2: #f1f4f9;
      --surface-3: #e8eef7;
      --border: #e1e6ee;
      --border-strong: #c9d4e3;
      --text: #0f172a;
      --muted: #5b6b82;
      --faint: #8492a6;
      --accent: #4f46e5;
      --accent-2: #0284c7;
      --accent-soft: rgba(79, 70, 229, .10);
      --topbar-bg: rgba(255, 255, 255, .82);
      --shadow: 0 1px 2px rgba(15, 23, 42, .05), 0 8px 24px rgba(15, 23, 42, .05);
      --shadow-hover: 0 2px 4px rgba(15, 23, 42, .06), 0 14px 34px rgba(15, 23, 42, .10);
      --c-oss: #10b981; --c-non: #ef4444; --c-mixed: #ec4899; --c-unknown: #94a3b8;
      --c-f1: #6366f1; --c-f2: #f59e0b; --c-f3: #0ea5e9; --c-f4: #14b8a6; --c-f5: #a855f7;
      --t-indigo: #6366f1; --t-sky: #0ea5e9; --t-teal: #14b8a6; --t-red: #ef4444;
      --t-violet: #8b5cf6; --t-amber: #f59e0b; --t-emerald: #10b981; --t-pink: #ec4899;
      --danger-soft: rgba(239, 68, 68, .11);
      --warn-soft: rgba(245, 158, 11, .14);
      --ok-soft: rgba(16, 185, 129, .13);
      --info-soft: rgba(14, 165, 233, .13);
    }
    :root[data-theme="dark"] {
      --bg: #0a0f1a;
      --bg-grad-1: rgba(99, 102, 241, .20);
      --bg-grad-2: rgba(14, 165, 233, .14);
      --surface: #111827;
      --surface-2: #182235;
      --surface-3: #1f2b42;
      --border: #243049;
      --border-strong: #33425f;
      --text: #e8eef8;
      --muted: #9aa8bd;
      --faint: #6f7f96;
      --accent: #818cf8;
      --accent-2: #38bdf8;
      --accent-soft: rgba(129, 140, 248, .14);
      --topbar-bg: rgba(10, 15, 26, .80);
      --shadow: 0 1px 2px rgba(0, 0, 0, .40), 0 10px 30px rgba(0, 0, 0, .28);
      --shadow-hover: 0 2px 6px rgba(0, 0, 0, .45), 0 16px 40px rgba(0, 0, 0, .35);
      --danger-soft: rgba(239, 68, 68, .16);
      --warn-soft: rgba(245, 158, 11, .18);
      --ok-soft: rgba(16, 185, 129, .16);
      --info-soft: rgba(56, 189, 248, .16);
    }
    body {
      margin: 0;
      font-family: "Pretendard", "Apple SD Gothic Neo", -apple-system, BlinkMacSystemFont, "Segoe UI", "Malgun Gothic", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.55;
      font-size: 15px;
      letter-spacing: -0.005em;
      background-image: radial-gradient(900px 420px at 10% -8%, var(--bg-grad-1), transparent 62%),
                        radial-gradient(820px 380px at 92% -12%, var(--bg-grad-2), transparent 62%);
      background-repeat: no-repeat;
      -webkit-font-smoothing: antialiased;
    }
    button { font-family: inherit; color: inherit; }
    code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: .86em; }
    a { color: var(--accent); }
    .topbar {
      position: sticky; top: 0; z-index: 40;
      background: var(--topbar-bg);
      backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      max-width: 1180px; margin: 0 auto; padding: 10px 20px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
    }
    .brand { display: flex; align-items: center; gap: 8px; font-weight: 700; letter-spacing: -.02em; text-decoration: none; color: var(--text); font-size: 1rem; white-space: nowrap; }
    .brand-mark { color: var(--accent); font-size: 1.05rem; }
    .brand-sub { font-weight: 500; color: var(--muted); font-size: .8rem; }
    .topnav { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }
    .topnav a {
      text-decoration: none; color: var(--muted); font-size: .82rem; font-weight: 600;
      padding: 6px 10px; border-radius: 8px; transition: background 130ms, color 130ms;
    }
    .topnav a:hover { background: var(--surface-2); color: var(--text); }
    .theme-btn {
      width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--border);
      background: var(--surface); cursor: pointer; font-size: .95rem; line-height: 1;
      display: inline-flex; align-items: center; justify-content: center;
    }
    .theme-btn:hover { border-color: var(--border-strong); }
    main { max-width: 1180px; margin: 0 auto; padding: 0 20px 72px; }
    .hero { padding: 46px 0 26px; }
    .eyebrow { margin: 0 0 10px; font-size: .72rem; font-weight: 700; letter-spacing: .12em; color: var(--accent); text-transform: uppercase; }
    .hero h1 { margin: 0 0 12px; font-size: clamp(1.7rem, 4vw, 2.6rem); line-height: 1.18; letter-spacing: -.035em; font-weight: 800; }
    .grad { background: linear-gradient(100deg, var(--accent), var(--accent-2)); -webkit-background-clip: text; background-clip: text; color: transparent; }
    .lede { margin: 0 0 18px; max-width: 760px; color: var(--muted); font-size: .95rem; }
    .hero-links { display: flex; flex-wrap: wrap; gap: 8px; }
    .btn {
      display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 13px;
      border-radius: 9px; border: 1px solid var(--border); background: var(--surface);
      color: var(--text); text-decoration: none; font-size: .82rem; font-weight: 600;
      transition: border-color 130ms, background 130ms, transform 130ms;
    }
    .btn:hover { border-color: var(--border-strong); background: var(--surface-2); transform: translateY(-1px); }
    .btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
    .btn.primary:hover { filter: brightness(1.06); background: var(--accent); }
    .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(126px, 1fr)); gap: 10px; margin-bottom: 40px; }
    .kpi {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 13px 13px 12px; box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 5px;
      position: relative; overflow: hidden;
    }
    .kpi::after { content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--tone); opacity: .85; }
    .kpi-top { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: .76rem; font-weight: 600; }
    .kpi-top svg { width: 15px; height: 15px; color: var(--tone); flex-shrink: 0; }
    .kpi-val { font-size: 1.65rem; font-weight: 800; letter-spacing: -.03em; line-height: 1.1; font-variant-numeric: tabular-nums; }
    .kpi-sub { color: var(--faint); font-size: .71rem; line-height: 1.35; }
    .section { margin: 46px 0 0; scroll-margin-top: 68px; }
    .sec-head { display: flex; align-items: flex-start; gap: 13px; margin-bottom: 18px; }
    .sec-num {
      flex-shrink: 0; width: 34px; height: 34px; border-radius: 10px; background: var(--accent-soft);
      color: var(--accent); font-weight: 800; font-size: .82rem; display: inline-flex; align-items: center; justify-content: center;
      font-variant-numeric: tabular-nums; margin-top: 2px;
    }
    .sec-head h2 { margin: 0 0 4px; font-size: 1.28rem; letter-spacing: -.025em; font-weight: 800; }
    .sec-head p { margin: 0; color: var(--muted); font-size: .86rem; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }
    .search { position: relative; flex: 1 1 260px; max-width: 400px; }
    .search svg { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); width: 15px; height: 15px; color: var(--faint); pointer-events: none; }
    .search input {
      width: 100%; height: 38px; padding: 0 12px 0 33px; border-radius: 10px;
      border: 1px solid var(--border); background: var(--surface); color: var(--text);
      font-size: .86rem; outline: none; transition: border-color 130ms, box-shadow 130ms;
    }
    .search input::placeholder { color: var(--faint); }
    .search input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .tabs { display: inline-flex; gap: 3px; padding: 3px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--border); flex-wrap: wrap; }
    .tab {
      height: 30px; padding: 0 11px; border-radius: 7px; border: none; background: transparent;
      color: var(--muted); font-size: .79rem; font-weight: 600; cursor: pointer; white-space: nowrap;
      display: inline-flex; align-items: center; gap: 6px; transition: background 120ms, color 120ms;
    }
    .tab b { font-size: .7rem; font-weight: 700; background: var(--surface-3); color: var(--muted); border-radius: 999px; padding: 1px 6px; font-variant-numeric: tabular-nums; }
    .tab:hover { color: var(--text); }
    .tab.active { background: var(--surface); color: var(--text); box-shadow: 0 1px 3px rgba(15, 23, 42, .12); }
    .tab.active b { background: var(--accent-soft); color: var(--accent); }
    .chips { display: inline-flex; gap: 5px; flex-wrap: wrap; align-items: center; }
    .chips-label { font-size: .71rem; color: var(--muted); font-weight: 600; margin-right: 2px; }
    .chip {
      display: inline-flex; align-items: center; height: 21px; padding: 0 8px; border-radius: 999px;
      background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
      font-size: .69rem; font-weight: 600; white-space: nowrap;
    }
    .chip.proto { background: var(--info-soft); color: var(--accent-2); border-color: transparent; }
    .chip.danger { background: var(--danger-soft); color: #dc2626; border-color: transparent; }
    .chip.warn { background: var(--warn-soft); color: #b45309; border-color: transparent; }
    .chip.ok { background: var(--ok-soft); color: #047857; border-color: transparent; }
    .chip.info { background: var(--info-soft); color: var(--accent-2); border-color: transparent; }
    .chip.stopped, .chip.moving { background: var(--warn-soft); color: #b45309; border-color: transparent; }
    .chip.optin { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
    .chip.cat { background: transparent; }
    .chip.cls-oss { background: var(--ok-soft); color: #047857; border-color: transparent; }
    .chip.cls-non_oss { background: var(--danger-soft); color: #dc2626; border-color: transparent; }
    .chip.cls-mixed { background: rgba(236, 72, 153, .13); color: #be185d; border-color: transparent; }
    .chip.cls-unknown { background: var(--surface-3); color: var(--muted); border-color: transparent; }
    .chip.amber { background: var(--warn-soft); color: #b45309; border-color: transparent; }
    .chip.grp { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
    :root[data-theme="dark"] .chip.danger, :root[data-theme="dark"] .chip.cls-non_oss { color: #fca5a5; }
    :root[data-theme="dark"] .chip.warn, :root[data-theme="dark"] .chip.stopped, :root[data-theme="dark"] .chip.moving, :root[data-theme="dark"] .chip.amber { color: #fcd34d; }
    :root[data-theme="dark"] .chip.ok, :root[data-theme="dark"] .chip.cls-oss { color: #6ee7b7; }
    :root[data-theme="dark"] .chip.cls-mixed { color: #f9a8d4; }
    .grid-devices { display: grid; grid-template-columns: repeat(auto-fill, minmax(258px, 1fr)); gap: 12px; }
    .dev-card {
      text-align: left; display: flex; flex-direction: column; gap: 9px; cursor: pointer;
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 15px;
      box-shadow: var(--shadow); transition: transform 140ms, box-shadow 140ms, border-color 140ms;
    }
    .dev-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-hover); border-color: var(--border-strong); }
    .dev-card.pseudo { border-style: dashed; }
    .dev-card.deprecated { opacity: .78; }
    .dev-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .dev-name { flex: 1 1 auto; min-width: 0; font-weight: 700; font-size: .95rem; letter-spacing: -.015em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .dev-top .chip { flex-shrink: 0; }
    .dev-desc { margin: 0; color: var(--muted); font-size: .79rem; line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .stat-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: auto; padding-top: 2px; }
    .stat { font-size: .71rem; color: var(--muted); background: var(--surface-2); border: 1px solid var(--border); border-radius: 7px; padding: 2px 7px; }
    .stat b { color: var(--text); font-variant-numeric: tabular-nums; }
    .stat.danger { background: var(--danger-soft); border-color: transparent; color: #dc2626; }
    .stat.danger b { color: inherit; }
    .stat.muted { opacity: .75; }
    .port-list { display: flex; flex-direction: column; gap: 6px; }
    .port-row {
      width: 100%; text-align: left; cursor: pointer; display: grid;
      grid-template-columns: 68px minmax(0, 1fr) auto; gap: 4px 12px; align-items: center;
      background: var(--surface); border: 1px solid var(--border); border-radius: 11px; padding: 10px 13px;
      transition: border-color 120ms, background 120ms;
    }
    .port-row:hover { border-color: var(--border-strong); background: var(--surface-2); }
    .port-num { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 700; font-size: .88rem; color: var(--accent); font-variant-numeric: tabular-nums; }
    .port-main { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
    .port-main strong { font-size: .86rem; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .sub { color: var(--muted); font-size: .74rem; }
    .port-src { grid-column: 2 / -1; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: .69rem; color: var(--faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .svc-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 9px; }
    .svc-tile {
      text-align: left; cursor: pointer; display: flex; flex-direction: column; gap: 4px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 11px; padding: 11px 12px;
      transition: border-color 120ms, transform 120ms;
    }
    .svc-tile:hover { border-color: var(--border-strong); transform: translateY(-1px); }
    .svc-name { font-weight: 600; font-size: .84rem; }
    .svc-meta { color: var(--muted); font-size: .72rem; }
    .bot-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(285px, 1fr)); gap: 12px; }
    .bot-card {
      text-align: left; cursor: pointer; display: flex; flex-direction: column; gap: 8px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 15px;
      box-shadow: var(--shadow); transition: transform 140ms, box-shadow 140ms, border-color 140ms;
    }
    .bot-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-hover); border-color: var(--border-strong); }
    .bot-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .bot-name { font-weight: 700; font-size: .95rem; display: inline-flex; align-items: center; gap: 7px; }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--faint); display: inline-block; flex-shrink: 0; }
    .dot.live { background: var(--c-oss); box-shadow: 0 0 0 3px var(--ok-soft); }
    .dot.planned { background: var(--t-amber); box-shadow: 0 0 0 3px var(--warn-soft); }
    .bot-bots { margin: 0; color: var(--muted); font-size: .8rem; line-height: 1.45; }
    .bot-src { margin: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: .68rem; color: var(--faint); word-break: break-all; }
    .bot-foot { display: flex; gap: 6px; flex-wrap: wrap; margin-top: auto; }
    .colli-list { display: flex; flex-direction: column; gap: 12px; }
    .colli-card {
      background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--t-amber);
      border-radius: 12px; padding: 15px 17px; box-shadow: var(--shadow);
    }
    .colli-card.sev-danger { border-left-color: var(--t-red); }
    .colli-card.sev-note { border-left-color: var(--t-sky); }
    .colli-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
    .colli-card h3 { margin: 0 0 8px; font-size: .98rem; letter-spacing: -.015em; }
    .colli-card ul { margin: 0; padding-left: 18px; color: var(--muted); font-size: .8rem; line-height: 1.6; }
    .colli-card li { margin-bottom: 3px; }
    .colli-ports { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
    .mini-port {
      text-align: left; cursor: pointer; display: inline-flex; align-items: center; gap: 7px;
      background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 5px 9px; font-size: .76rem;
    }
    .mini-port:hover { border-color: var(--border-strong); }
    .mini-port .sub { display: block; }
    .ref-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; }
    .ref-list li { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 9px 12px; font-size: .79rem; color: var(--muted); }
    .ref-list b { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; color: var(--text); font-size: .86em; }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; margin-top: 22px; }
    .panel { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 16px 17px; box-shadow: var(--shadow); }
    .panel h3 { margin: 0 0 12px; font-size: .92rem; font-weight: 700; display: flex; align-items: center; justify-content: space-between; gap: 10px; letter-spacing: -.015em; }
    .panel-total { font-size: .72rem; font-weight: 600; color: var(--muted); background: var(--surface-2); border: 1px solid var(--border); border-radius: 999px; padding: 1px 8px; }
    .bars { display: flex; flex-direction: column; gap: 10px; }
    .bar-head { display: flex; justify-content: space-between; align-items: baseline; font-size: .78rem; margin-bottom: 4px; }
    .bar-label { color: var(--text); font-weight: 600; }
    .bar-val { font-variant-numeric: tabular-nums; font-weight: 700; color: var(--muted); font-size: .76rem; }
    .bar-track { height: 8px; border-radius: 999px; background: var(--surface-3); overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 999px; background: var(--accent); }
    .bar-fill.tone-indigo { background: var(--t-indigo); }
    .bar-subs { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
    .mini-chip { font-size: .68rem; color: var(--muted); background: var(--surface-2); border: 1px solid var(--border); border-radius: 7px; padding: 1px 6px; }
    .mini-chip b { color: var(--text); font-variant-numeric: tabular-nums; }
    .subsec { margin-top: 28px; }
    .h3 { margin: 0 0 6px; font-size: 1.02rem; letter-spacing: -.02em; font-weight: 800; }
    .muted-count { font-size: .78rem; font-weight: 600; color: var(--muted); margin-left: 6px; }
    .note { margin: 0 0 12px; color: var(--muted); font-size: .79rem; }
    .class-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 16px; }
    .class-tile {
      text-align: left; cursor: pointer; background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 14px 15px; display: flex; flex-direction: column; gap: 4px;
      box-shadow: var(--shadow); position: relative; overflow: hidden; transition: transform 130ms, border-color 130ms;
    }
    .class-tile:hover { transform: translateY(-2px); border-color: var(--border-strong); }
    .class-tile::after { content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--tone); }
    .class-tile .ct-label { font-size: .77rem; font-weight: 600; color: var(--muted); display: inline-flex; align-items: center; gap: 6px; }
    .class-tile .ct-val { font-size: 1.6rem; font-weight: 800; letter-spacing: -.03em; font-variant-numeric: tabular-nums; line-height: 1.15; }
    .class-tile .ct-sub { font-size: .71rem; color: var(--faint); }
    .sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; flex-shrink: 0; }
    .sg-bg-0 { background: var(--c-oss); } .sg-bg-1 { background: var(--c-non); } .sg-bg-2 { background: var(--c-mixed); } .sg-bg-3 { background: var(--c-unknown); }
    .chart-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .chart-panel.wide { grid-column: 1 / -1; }
    .chart-donut { width: 100%; max-width: 220px; height: auto; display: block; margin: 4px auto 10px; }
    .chart-donut .seg { transition: opacity 140ms; }
    .chart-donut:hover .seg { opacity: .45; }
    .chart-donut .seg:hover { opacity: 1; }
    .seg.sg-0 { stroke: var(--c-oss); } .seg.sg-1 { stroke: var(--c-non); } .seg.sg-2 { stroke: var(--c-mixed); } .seg.sg-3 { stroke: var(--c-unknown); }
    .donut-total { fill: var(--text); font-size: 30px; font-weight: 800; letter-spacing: -1px; font-family: inherit; }
    .donut-cap { fill: var(--muted); font-size: 11px; font-weight: 600; font-family: inherit; }
    .chart-bars, .chart-stack { width: 100%; height: auto; display: block; }
    .svg-label { fill: var(--text); font-size: 12.5px; font-weight: 600; font-family: inherit; }
    .svg-muted { fill: var(--muted); font-weight: 500; font-size: 11px; }
    .svg-num { fill: var(--muted); font-size: 12px; font-weight: 700; font-variant-numeric: tabular-nums; font-family: inherit; }
    .track { fill: var(--surface-3); }
    .fbar.fg-0 { fill: var(--c-f1); } .fbar.fg-1 { fill: var(--c-f2); } .fbar.fg-2 { fill: var(--c-f3); }
    .fbar.fg-3 { fill: var(--c-f4); } .fbar.fg-4 { fill: var(--c-f5); }
    .sbar.sg-0 { fill: var(--c-oss); } .sbar.sg-1 { fill: var(--c-non); } .sbar.sg-2 { fill: var(--c-mixed); } .sbar.sg-3 { fill: var(--c-unknown); }
    .legend { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
    .leg-item {
      display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
      background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px;
      padding: 4px 9px; font-size: .75rem; font-weight: 600;
    }
    .leg-item:hover { border-color: var(--border-strong); background: var(--surface-3); }
    .leg-item b { font-variant-numeric: tabular-nums; }
    .leg-item em { font-style: normal; color: var(--faint); font-size: .69rem; font-weight: 500; }
    .leg-static { display: inline-flex; align-items: center; gap: 6px; font-size: .73rem; color: var(--muted); font-weight: 600; padding: 3px 6px; }
    .att-list { display: flex; flex-direction: column; gap: 7px; }
    .att-row {
      width: 100%; text-align: left; cursor: pointer; display: grid;
      grid-template-columns: auto minmax(0, 1fr) auto; gap: 4px 12px; align-items: center;
      background: var(--surface); border: 1px solid var(--border); border-radius: 11px; padding: 10px 13px;
      transition: border-color 120ms, background 120ms;
    }
    .att-row:hover { border-color: var(--border-strong); background: var(--surface-2); }
    .att-name { font-weight: 600; font-size: .86rem; }
    .att-lic { grid-column: 2 / 3; color: var(--muted); font-size: .77rem; line-height: 1.45; }
    .att-side { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
    .oss-list { display: flex; flex-direction: column; gap: 5px; }
    .oss-row {
      width: 100%; text-align: left; cursor: pointer; display: grid;
      grid-template-columns: minmax(140px, 1.05fr) minmax(0, 1.5fr) auto; gap: 4px 10px; align-items: center;
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 9px 12px;
      transition: border-color 110ms, background 110ms;
    }
    .oss-row:hover { border-color: var(--border-strong); background: var(--surface-2); }
    .oss-name { grid-column: 1; font-weight: 600; font-size: .82rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .oss-lic { grid-column: 2; color: var(--muted); font-size: .75rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .oss-badges { grid-column: 3; display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
    .list-meta { color: var(--muted); font-size: .76rem; margin-bottom: 8px; font-variant-numeric: tabular-nums; }
    .more-btn {
      margin-top: 10px; width: 100%; height: 38px; border-radius: 10px; border: 1px dashed var(--border-strong);
      background: var(--surface); color: var(--muted); font-size: .8rem; font-weight: 600; cursor: pointer;
    }
    .more-btn:hover { background: var(--surface-2); color: var(--text); }
    .flows { display: flex; flex-direction: column; gap: 14px; }
    .flow-card { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 18px 19px; box-shadow: var(--shadow); }
    .flow-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
    .flow-head h3 { margin: 0 0 4px; font-size: 1.02rem; letter-spacing: -.02em; font-weight: 800; }
    .flow-sum { margin: 0; color: var(--muted); font-size: .8rem; }
    .badge-ok, .badge-warn, .badge-info { height: 24px; padding: 0 10px; font-size: .72rem; }
    .badge-ok { background: var(--ok-soft); color: #047857; border-color: transparent; }
    .badge-warn { background: var(--warn-soft); color: #b45309; border-color: transparent; }
    .badge-info { background: var(--info-soft); color: var(--accent-2); border-color: transparent; }
    :root[data-theme="dark"] .badge-ok { color: #6ee7b7; }
    :root[data-theme="dark"] .badge-warn { color: #fcd34d; }
    .flow-steps { display: flex; flex-wrap: wrap; align-items: stretch; gap: 6px; margin-bottom: 14px; }
    .flow-step {
      flex: 1 1 150px; min-width: 140px; max-width: 260px; display: flex; gap: 8px; align-items: flex-start;
      background: var(--surface-2); border: 1px solid var(--border); border-radius: 11px; padding: 10px 11px;
    }
    .step-idx {
      flex-shrink: 0; width: 20px; height: 20px; border-radius: 6px; background: var(--accent); color: #fff;
      font-size: .68rem; font-weight: 800; display: inline-flex; align-items: center; justify-content: center;
      font-variant-numeric: tabular-nums;
    }
    .flow-step strong { display: block; font-size: .8rem; font-weight: 700; line-height: 1.3; word-break: break-word; }
    .flow-step span { display: block; color: var(--muted); font-size: .7rem; line-height: 1.4; margin-top: 2px; }
    .flow-arrow { display: flex; align-items: center; color: var(--faint); font-size: .95rem; flex: 0 0 auto; }
    .flow-arrow::before { content: "→"; }
    .mode-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 9px; margin-bottom: 13px; }
    .mode-card { background: var(--accent-soft); border: 1px solid transparent; border-radius: 11px; padding: 11px 12px; }
    .mode-n {
      display: inline-flex; width: 19px; height: 19px; align-items: center; justify-content: center;
      border-radius: 50%; background: var(--accent); color: #fff; font-size: .66rem; font-weight: 800; margin-right: 6px;
    }
    .mode-card strong { font-size: .82rem; }
    .mode-card p { margin: 5px 0 0; color: var(--muted); font-size: .74rem; line-height: 1.5; }
    .flow-facts { margin: 0 0 12px; padding-left: 18px; color: var(--muted); font-size: .77rem; line-height: 1.6; }
    .flow-facts li { margin-bottom: 3px; word-break: break-word; }
    .flow-src { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 10px; border-top: 1px dashed var(--border); }
    .flow-src a {
      font-size: .71rem; font-weight: 600; text-decoration: none; color: var(--text);
      border: 1px solid var(--border); border-radius: 7px; padding: 3px 8px; background: var(--surface-2);
    }
    .flow-src a:hover { border-color: var(--border-strong); background: var(--surface-3); }
    .empty { color: var(--muted); font-size: .84rem; padding: 18px 4px; }
    .footer {
      margin-top: 52px; padding-top: 18px; border-top: 1px solid var(--border);
      display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between;
      color: var(--muted); font-size: .76rem;
    }
    .foot-links { display: flex; gap: 12px; flex-wrap: wrap; }
    .foot-links a { color: var(--text); text-decoration: none; font-weight: 600; }
    .foot-links a:hover { text-decoration: underline; }
    /* modal */
    .modal { position: fixed; inset: 0; z-index: 80; display: flex; align-items: center; justify-content: center; padding: 18px; }
    .modal[hidden] { display: none; }
    .modal-backdrop { position: absolute; inset: 0; background: rgba(2, 6, 16, .55); backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px); }
    .modal-panel {
      position: relative; width: min(780px, 100%); max-height: 86vh; overflow: auto;
      background: var(--surface); border: 1px solid var(--border); border-radius: 16px; box-shadow: 0 24px 60px rgba(0, 0, 0, .35);
    }
    .modal-head {
      position: sticky; top: 0; display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 15px 18px; background: var(--surface); border-bottom: 1px solid var(--border); z-index: 1;
    }
    .modal-head h2 { margin: 0; font-size: 1.05rem; letter-spacing: -.02em; font-weight: 800; }
    .modal-close {
      width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface-2);
      cursor: pointer; font-size: 1rem; line-height: 1; flex-shrink: 0;
    }
    .modal-close:hover { border-color: var(--border-strong); }
    .modal-body { padding: 16px 18px 20px; display: flex; flex-direction: column; gap: 14px; }
    .kv { display: grid; grid-template-columns: 108px minmax(0, 1fr); gap: 5px 12px; font-size: .81rem; margin: 0; }
    .kv dt { color: var(--muted); font-weight: 600; }
    .kv dd { margin: 0; word-break: break-word; }
    .m-sub { margin: 0 0 6px; font-size: .8rem; font-weight: 700; color: var(--muted); letter-spacing: .01em; }
    .m-list { display: flex; flex-direction: column; gap: 5px; }
    .m-item { background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 8px 10px; font-size: .77rem; }
    .m-item strong { font-size: .8rem; }
    .m-item .kv { grid-template-columns: 96px minmax(0, 1fr); margin-top: 4px; font-size: .75rem; }
    .m-runner { display: flex; flex-direction: column; gap: 1px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 7px 10px; font-size: .75rem; }
    .m-runner code { color: var(--text); }
    .m-runner span { color: var(--muted); font-size: .71rem; }
    .m-actions { display: flex; flex-wrap: wrap; gap: 6px; }
    .m-actions button, .m-link {
      display: inline-flex; align-items: center; height: 28px; padding: 0 10px; border-radius: 8px;
      border: 1px solid var(--border); background: var(--surface-2); font-size: .74rem; font-weight: 600;
      cursor: pointer; text-decoration: none; color: var(--text);
    }
    .m-actions button:hover, .m-link:hover { border-color: var(--border-strong); background: var(--surface-3); }
    .noscript { margin: 20px 0; padding: 14px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
    @media (max-width: 760px) {
      main { padding: 0 14px 56px; }
      .topbar-inner { padding: 9px 14px; }
      .brand-sub { display: none; }
      .hero { padding: 30px 0 18px; }
      .chart-grid { grid-template-columns: 1fr; }
      .flow-steps { flex-direction: column; }
      .flow-step { max-width: none; }
      .flow-arrow { justify-content: center; transform: rotate(90deg); }
      .flow-arrow::before { content: "→"; }
      .port-row { grid-template-columns: 60px minmax(0, 1fr); }
      .port-row .chips { grid-column: 1 / -1; justify-content: flex-start; }
      .oss-row { grid-template-columns: minmax(0, 1fr) auto; }
      .oss-name { grid-column: 1; }
      .oss-badges { grid-column: 2; }
      .oss-lic { grid-column: 1 / -1; grid-row: 2; white-space: normal; }
      .kv { grid-template-columns: 92px minmax(0, 1fr); }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="#top"><span class="brand-mark">◈</span>silent_sdk<span class="brand-sub">Repository Dashboard</span></a>
      <nav class="topnav" aria-label="섹션 이동">
        <a href="#map">연결 맵</a>
        <a href="#oss">라이선스</a>
        <a href="#flows">아키텍처</a>
        <a href="index.html">관제판</a>
        <a href="https://github.com/s1len7/silent_sdk" target="_blank" rel="noopener noreferrer">GitHub</a>
        <button id="themeBtn" class="theme-btn" type="button" aria-label="라이트·다크 테마 전환" title="테마 전환">◐</button>
      </nav>
    </div>
  </header>
  <main id="top">
    <section class="hero">
      <p class="eyebrow">Live source dashboard · GitHub Pages</p>
      <h1>저장소의 <span class="grad">연결 지도</span>를 한눈에</h1>
      <p class="lede">정본 문서를 생성기가 직접 파싱해 만든 단일 정적 대시보드입니다. 장비·포트·봇·서비스 연결, 오픈소스 라이선스 분포, 자동화 흐름을 클릭·검색·필터로 살펴보세요. 외부 CDN·추적 스크립트는 쓰지 않습니다.</p>
      <div class="hero-links">
        <a class="btn primary" href="#map">연결 맵 보기</a>
        <a class="btn" href="#oss">라이선스 차트</a>
        <a class="btn" href="#flows">아키텍처 흐름</a>
        <a class="btn" href="index.html">외부 의존성 관제판</a>
      </div>
    </section>
    <section class="kpis" id="kpis" aria-label="핵심 지표"></section>

    <section class="section" id="map">
      <div class="sec-head">
        <span class="sec-num">01</span>
        <div>
          <h2>장비 ↔ 포트 ↔ 봇 ↔ 서비스 연결 맵</h2>
          <p>카드를 누르면 상세가 열립니다. 상단 탭으로 장비·포트·서비스·봇·충돌을 오가고 검색으로 좁혀 보세요. 상태 표기는 정본 문서 기준이며 런타임 실측이 아닙니다.</p>
        </div>
      </div>
      <div class="toolbar">
        <div class="search">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path></svg>
          <input id="mapQ" type="search" placeholder="장비·포트·서비스·봇 검색 (예: 8790, ds218plus, Discord)" autocomplete="off" aria-label="연결 맵 검색">
        </div>
        <div class="tabs" id="mapTabs" role="tablist" aria-label="연결 맵 보기"></div>
      </div>
      <div id="mapView" class="map-view" role="tabpanel"></div>
      <div class="two-col">
        <div class="panel">
          <h3>환경변수 정본 — 영역별 키 수 <span class="panel-total" id="envTotal"></span></h3>
          <div id="envBars" class="bars"></div>
        </div>
        <div class="panel">
          <h3>원샷 진입점 — OS별 분포 <span class="panel-total" id="runnerTotal"></span></h3>
          <div id="runnerBars" class="bars"></div>
        </div>
      </div>
    </section>

    <section class="section" id="oss">
      <div class="sec-head">
        <span class="sec-num">02</span>
        <div>
          <h2>오픈소스 라이선스 분포·주의 항목</h2>
          <p>런타임·컨테이너 이미지·장비 도구·업스트림 스킬 정본 문서의 라이선스 칸을 그대로 집계했습니다. 분류는 문서 표기를 따른 자동 판정입니다.</p>
        </div>
      </div>
      <div class="class-tiles" id="ossClasses"></div>
      <div class="chart-grid">
        <div class="panel chart-panel">
          <h3>분류 비중</h3>
          __DONUT_SVG__
          <div class="legend">__DONUT_LEGEND__</div>
        </div>
        <div class="panel chart-panel">
          <h3>OSS 라이선스 계열 분포</h3>
          __FAMILY_SVG__
        </div>
        <div class="panel chart-panel wide">
          <h3>정본 문서별 구성</h3>
          __SOURCE_SVG__
          <div class="legend">__SOURCE_LEGEND__</div>
        </div>
      </div>
      <div class="subsec">
        <h3 class="h3">주의 항목 <span class="muted-count" id="attCount"></span></h3>
        <p class="note">비OSS·혼합·미확인 항목과, OSS라도 별도 약관·독점 구성요소 주석이 붙은 항목입니다.</p>
        <div id="attentionList" class="att-list"></div>
      </div>
      <div class="subsec">
        <h3 class="h3">전체 인벤토리</h3>
        <div class="toolbar">
          <div class="search">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path></svg>
            <input id="licQ" type="search" placeholder="항목·라이선스·그룹 검색 (예: MIT, GPL, docker)" autocomplete="off" aria-label="라이선스 인벤토리 검색">
          </div>
          <div class="chips" id="licGroups"></div>
          <div class="chips" id="licClasses"></div>
        </div>
        <div class="list-meta" id="licCount"></div>
        <div id="ossList" class="oss-list"></div>
        <button id="ossMore" class="more-btn" type="button" hidden>더 보기</button>
      </div>
    </section>

    <section class="section" id="flows">
      <div class="sec-head">
        <span class="sec-num">03</span>
        <div>
          <h2>자동화 아키텍처 흐름 카드</h2>
          <p>각 카드의 단계·수치는 저장소 문서와 설정 파일에서 파싱했습니다. 오른쪽 아래 근거 링크에서 원문을 확인할 수 있습니다.</p>
        </div>
      </div>
      <div id="flows" class="flows"></div>
    </section>

    <footer class="footer">
      <div>Generated by <code>tools/gen-llms-txt/gen_dashboard.py</code> from live repository documents.</div>
      <div class="foot-links">
        <a href="index.html">관제판</a>
        <a href="https://github.com/s1len7/silent_sdk">GitHub</a>
        <a href="https://github.com/s1len7/silent_sdk/blob/main/docs/README.md">docs/README.md</a>
      </div>
    </footer>
  </main>
  <noscript><div class="noscript">이 대시보드의 카드·검색·차트 상호작용에는 JavaScript가 필요합니다. 차트는 JavaScript 없이도 표시됩니다.</div></noscript>

  <div id="modal" class="modal" hidden>
    <div class="modal-backdrop" data-close></div>
    <div class="modal-panel" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
      <div class="modal-head">
        <h2 id="modalTitle"></h2>
        <button type="button" class="modal-close" data-close aria-label="닫기">✕</button>
      </div>
      <div class="modal-body" id="modalBody"></div>
    </div>
  </div>

  <script>
    const DATA = __DATA_JSON__;
    (function () {
      'use strict';
      var $ = function (sel, el) { return (el || document).querySelector(sel); };
      var $$ = function (sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); };
      function esc(s) {
        return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) {
          return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
        });
      }
      function fmt(n) { return Number(n).toLocaleString('ko-KR'); }
      function ghBlob(p) { return 'https://github.com/s1len7/silent_sdk/blob/main/' + p; }
      var KLASS = {oss: 'OSS', non_oss: '비OSS', mixed: '혼합', unknown: '미확인'};
      var SOURCE_GROUP_LABEL = {runtime: '런타임·CI 도구', containers: '컨테이너 이미지', tools: '장비·도구 의존성', skills: '업스트림 스킬'};

      var ICONS = {
        server: '<rect x="3" y="4" width="18" height="7" rx="2"></rect><rect x="3" y="13" width="18" height="7" rx="2"></rect><path d="M7 7.5h.01M7 16.5h.01"></path>',
        plug: '<path d="M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0zM12 16v5"></path>',
        grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"></rect><rect x="14" y="3" width="7" height="7" rx="1.5"></rect><rect x="3" y="14" width="7" height="7" rx="1.5"></rect><rect x="14" y="14" width="7" height="7" rx="1.5"></rect>',
        warn: '<path d="M12 3 2.5 20h19z"></path><path d="M12 9v5M12 17h.01"></path>',
        bot: '<rect x="4" y="8" width="16" height="11" rx="3"></rect><path d="M12 8V4M8 13h.01M16 13h.01M9 16h6"></path>',
        key: '<circle cx="7.5" cy="15.5" r="3.5"></circle><path d="M10 13 20 3M16 7l3 3"></path>',
        term: '<rect x="3" y="4" width="18" height="16" rx="2"></rect><path d="m7 9 3 3-3 3M13 15h4"></path>',
        scale: '<path d="M12 3v18M5 7h14M7 7l-3 6a3 3 0 0 0 6 0zM17 7l-3 6a3 3 0 0 0 6 0zM8 21h8"></path>'
      };
      function icon(name) {
        return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + '</svg>';
      }

      var portsByDevice = {};
      DATA.ports.forEach(function (p, i) {
        p.devices.forEach(function (d) { (portsByDevice[d] = portsByDevice[d] || []).push(i); });
      });
      var runnersByDevice = {};
      DATA.runners.entries.forEach(function (r, i) {
        if (r.scope) { (runnersByDevice[r.scope] = runnersByDevice[r.scope] || []).push(i); }
      });
      var deviceById = {};
      DATA.devices.forEach(function (d) { deviceById[d.id] = d; });
      function deviceLabel(id) { return deviceById[id] ? deviceById[id].name : id; }

      var state = {tab: 'devices', mapQ: '', licQ: '', licGroup: 'all', licClass: 'all', licLimit: 60};
      var lastFocus = null;

      // ---------- KPI ----------
      function renderKpis() {
        var k = DATA.kpi;
        var items = [
          {tone: 'indigo', icon: 'server', label: '장비', value: k.devices, sub: '사용 중단 ' + k.devices_deprecated + ' · 공용 tools 별도'},
          {tone: 'sky', icon: 'plug', label: '포트 항목', value: k.ports, sub: '고유 번호 ' + k.unique_ports + '개'},
          {tone: 'teal', icon: 'grid', label: '서비스', value: k.services, sub: '포트 표의 서비스 이름 기준'},
          {tone: 'red', icon: 'warn', label: '충돌', value: k.collisions, sub: '실제 ' + k.collisions_real + ' · 설정 ' + k.collisions_config},
          {tone: 'violet', icon: 'bot', label: '봇 플랫폼', value: k.bot_platforms, sub: '상세 표 행 ' + k.bot_rows + '개'},
          {tone: 'amber', icon: 'key', label: '환경변수', value: k.env_keys, sub: k.env_domains + '개 영역 · OS 표준 ' + k.env_os + '개'},
          {tone: 'emerald', icon: 'term', label: '원샷 진입점', value: k.runners, sub: 'tools ' + k.runners_tools + ' · devices ' + k.runners_devices},
          {tone: 'pink', icon: 'scale', label: '오픈소스 항목', value: k.oss_total, sub: 'OSS ' + k.oss_oss + ' · 주의 ' + k.oss_attention}
        ];
        $('#kpis').innerHTML = items.map(function (it) {
          return '<div class="kpi" style="--tone: var(--t-' + it.tone + ')">' +
            '<div class="kpi-top">' + icon(it.icon) + '<span>' + esc(it.label) + '</span></div>' +
            '<div class="kpi-val">' + fmt(it.value) + '</div>' +
            '<div class="kpi-sub">' + esc(it.sub) + '</div>' +
            '</div>';
        }).join('');
      }

      // ---------- Map section ----------
      var MAP_TABS = [
        {id: 'devices', label: '장비'},
        {id: 'ports', label: '포트'},
        {id: 'services', label: '서비스'},
        {id: 'bots', label: '봇'},
        {id: 'collisions', label: '충돌'}
      ];
      function mapCounts() {
        return {
          devices: DATA.devices.length,
          ports: DATA.ports.length,
          services: DATA.services.length,
          bots: DATA.bots.platforms.length,
          collisions: DATA.collisions.filter(function (c) { return !c.is_note; }).length
        };
      }
      function renderMapTabs() {
        var counts = mapCounts();
        $('#mapTabs').innerHTML = MAP_TABS.map(function (t) {
          return '<button type="button" role="tab" class="tab' + (state.tab === t.id ? ' active' : '') + '" aria-selected="' + (state.tab === t.id) + '" data-map-tab="' + t.id + '">' + esc(t.label) + '<b>' + fmt(counts[t.id]) + '</b></button>';
        }).join('');
      }
      function shortCat(c) {
        if (c.indexOf('사용 중단') >= 0) return '사용 중단';
        if (c.indexOf('Windows') >= 0) return 'Windows';
        if (c.indexOf('Linux') >= 0) return 'Linux·서버';
        if (c.indexOf('macOS') >= 0) return 'macOS·Android';
        return c;
      }
      function deviceCard(d) {
        var pIdx = portsByDevice[d.id] || [];
        var svc = {};
        pIdx.forEach(function (i) { svc[DATA.ports[i].service_base] = 1; });
        var rCount = (runnersByDevice[d.id] || []).length;
        var cCount = DATA.collisions.filter(function (c) { return !c.is_note && c.device === d.id; }).length;
        return '<button type="button" class="dev-card' + (d.pseudo ? ' pseudo' : '') + (d.deprecated ? ' deprecated' : '') + '" data-device="' + esc(d.id) + '">' +
          '<div class="dev-top"><span class="dev-name" title="' + esc(d.name) + '">' + esc(d.name) + '</span><span class="chip cat">' + esc(shortCat(d.category)) + '</span></div>' +
          '<p class="dev-desc">' + esc(d.desc) + '</p>' +
          '<div class="stat-row">' +
          '<span class="stat"><b>' + pIdx.length + '</b> 포트</span>' +
          '<span class="stat"><b>' + Object.keys(svc).length + '</b> 서비스</span>' +
          '<span class="stat"><b>' + rCount + '</b> 진입점</span>' +
          (cCount ? '<span class="stat danger"><b>' + cCount + '</b> 충돌</span>' : '') +
          (d.deprecated ? '<span class="stat muted">사용 중단</span>' : '') +
          '</div></button>';
      }
      function portRow(p, i) {
        return '<button type="button" class="port-row" data-port="' + i + '">' +
          '<span class="port-num">:' + p.port + '</span>' +
          '<span class="port-main"><strong>' + esc(p.service) + '</strong><span class="sub">' + esc(p.scope) + (p.project ? ' · ' + esc(p.project) : '') + '</span></span>' +
          '<span class="chips">' +
          (p.collisions.length ? '<span class="chip danger">충돌</span>' : '') +
          '<span class="chip proto">' + esc(p.protocol) + '</span>' +
          '<span class="chip st-' + esc(p.status) + '">' + esc(p.status_label) + '</span>' +
          '</span>' +
          '<span class="port-src">' + esc(p.source) + '</span>' +
          '</button>';
      }
      function svcTile(s) {
        return '<button type="button" class="svc-tile" data-service="' + esc(s.name) + '">' +
          '<span class="svc-name">' + esc(s.name) + '</span>' +
          '<span class="svc-meta"><b>' + s.count + '</b> 포트 · ' + esc(s.devices.map(deviceLabel).join(', ')) + '</span>' +
          '</button>';
      }
      function botCard(plat) {
        return '<button type="button" class="bot-card" data-bot="' + esc(plat.platform) + '">' +
          '<div class="bot-head"><span class="bot-name"><span class="dot ' + esc(plat.status_kind) + '"></span>' + esc(plat.platform) + '</span>' +
          '<span class="chip ' + (plat.status_kind === 'live' ? 'ok' : plat.status_kind === 'planned' ? 'warn' : '') + '">' + esc(plat.status) + '</span></div>' +
          '<p class="bot-bots">' + esc(plat.bots) + '</p>' +
          '<p class="bot-src">정본: ' + esc(plat.source) + '</p>' +
          '<div class="bot-foot"><span class="stat"><b>' + plat.tables.length + '</b> 표</span><span class="stat"><b>' + plat.row_count + '</b> 행</span></div>' +
          '</button>';
      }
      function collisionCard(c) {
        var sev = c.is_note ? 'sev-note' : (c.severity === 'danger' ? 'sev-danger' : '');
        var chipCls = c.is_note ? 'info' : (c.severity === 'danger' ? 'danger' : 'warn');
        var head = '';
        if (!c.is_note) {
          head = '<div class="colli-head"><span class="chip ' + chipCls + '">' + esc(c.kind || '충돌') + '</span>' +
            '<span class="port-num">' + esc(c.deviceLabel) + ' ' + esc(c.protocol) + ' :' + c.port + '</span></div>';
        } else {
          head = '<div class="colli-head"><span class="chip info">문서 표기 참고</span></div>';
        }
        var ports = '';
        if (!c.is_note && c.portRows.length) {
          ports = '<div class="colli-ports">' + c.portRows.map(function (i) {
            var p = DATA.ports[i];
            return '<button type="button" class="mini-port" data-port="' + i + '"><span class="port-num">:' + p.port + '</span><span><strong>' + esc(p.service) + '</strong><span class="sub">' + esc(p.scope) + '</span></span></button>';
          }).join('') + '</div>';
        }
        return '<article class="colli-card ' + sev + '">' + head +
          '<h3>' + esc(c.headline) + '</h3>' +
          '<ul>' + c.lines.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('') + '</ul>' + ports + '</article>';
      }
      function renderMap() {
        renderMapTabs();
        var q = state.mapQ.trim().toLowerCase();
        var out = '';
        if (state.tab === 'devices') {
          var devs = DATA.devices.filter(function (d) {
            if (!q) return true;
            var pServ = (portsByDevice[d.id] || []).map(function (i) { return DATA.ports[i].service + ' ' + DATA.ports[i].port; }).join(' ');
            return (d.name + ' ' + d.id + ' ' + d.desc + ' ' + d.category + ' ' + pServ).toLowerCase().indexOf(q) >= 0;
          });
          out = devs.length ? '<div class="grid-devices">' + devs.map(deviceCard).join('') + '</div>' : '<p class="empty">일치하는 장비가 없어요.</p>';
        } else if (state.tab === 'ports') {
          var portIdx = [];
          DATA.ports.forEach(function (p, i) {
            if (!q || (p.port + ' ' + p.service + ' ' + p.scope + ' ' + p.protocol + ' ' + p.source + ' ' + p.project + ' ' + p.status_label).toLowerCase().indexOf(q) >= 0) portIdx.push(i);
          });
          out = portIdx.length ? '<div class="port-list">' + portIdx.map(function (i) { return portRow(DATA.ports[i], i); }).join('') + '</div>' : '<p class="empty">일치하는 포트가 없어요.</p>';
        } else if (state.tab === 'services') {
          var svcs = DATA.services.filter(function (s) {
            return !q || (s.name + ' ' + s.devices.map(deviceLabel).join(' ')).toLowerCase().indexOf(q) >= 0;
          });
          out = svcs.length ? '<div class="svc-grid">' + svcs.map(svcTile).join('') + '</div>' : '<p class="empty">일치하는 서비스가 없어요.</p>';
        } else if (state.tab === 'bots') {
          var plats = DATA.bots.platforms.filter(function (p) {
            if (!q) return true;
            var txt = p.platform + ' ' + p.bots + ' ' + p.status + ' ' + p.source;
            p.tables.forEach(function (tb) { tb.rows.forEach(function (row) { txt += ' ' + row.name + ' ' + row.fields.map(function (f) { return f[1]; }).join(' '); }); });
            return txt.toLowerCase().indexOf(q) >= 0;
          });
          out = plats.length ? '<div class="bot-grid">' + plats.map(botCard).join('') + '</div>' : '<p class="empty">일치하는 봇 플랫폼이 없어요.</p>';
        } else {
          var colls = DATA.collisions.filter(function (c) {
            return !q || (c.title + ' ' + c.lines.join(' ')).toLowerCase().indexOf(q) >= 0;
          });
          var refs = DATA.references.filter(function (r) {
            return !q || (r.target + ' ' + r.desc).toLowerCase().indexOf(q) >= 0;
          });
          out = '';
          if (colls.length) out += '<div class="colli-list">' + colls.map(collisionCard).join('') + '</div>';
          if (refs.length) {
            out += '<div class="subsec"><h3 class="h3">수신 포트가 아닌 참조 <span class="muted-count">' + refs.length + '건</span></h3>' +
              '<p class="note">클라이언트가 밖으로 붙는 대상입니다(포트 대장의 별도 절).</p>' +
              '<ul class="ref-list">' + refs.map(function (r) { return '<li><b>' + esc(r.target) + '</b> — ' + esc(r.desc) + '</li>'; }).join('') + '</ul></div>';
          }
          if (!out) out = '<p class="empty">일치하는 충돌·참조가 없어요.</p>';
        }
        $('#mapView').innerHTML = out;
      }

      // ---------- Bars: env domains + runner OS ----------
      function renderBars() {
        var env = DATA.env;
        var maxEnv = Math.max.apply(null, env.domains.map(function (d) { return d.count; }).concat([1]));
        $('#envTotal').textContent = '총 ' + fmt(env.parsed) + '개' + (env.defined ? ' · 정의 ' + fmt(env.defined) + ' + OS ' + fmt(env.os_vars) : '');
        $('#envBars').innerHTML = env.domains.map(function (d) {
          return '<div class="bar-row">' +
            '<div class="bar-head"><span class="bar-label">' + esc(d.label) + '</span><span class="bar-val">' + fmt(d.count) + '개</span></div>' +
            '<div class="bar-track"><div class="bar-fill tone-indigo" style="width:' + (d.count / maxEnv * 100).toFixed(1) + '%"></div></div>' +
            (d.subs.length ? '<div class="bar-subs">' + d.subs.map(function (s) { return '<span class="mini-chip">' + esc(s.label) + ' <b>' + s.count + '</b></span>'; }).join('') + '</div>' : '') +
            '</div>';
        }).join('');
        var r = DATA.runners;
        var maxR = Math.max.apply(null, r.buckets.map(function (b) { return b.count; }).concat([1]));
        $('#runnerTotal').textContent = '총 ' + fmt(r.entries.length) + '개 · tools ' + DATA.kpi.runners_tools + ' + devices ' + DATA.kpi.runners_devices;
        $('#runnerBars').innerHTML = r.buckets.map(function (b) {
          return '<div class="bar-row">' +
            '<div class="bar-head"><span class="bar-label">' + esc(b.label) + '</span><span class="bar-val">' + fmt(b.count) + '개</span></div>' +
            '<div class="bar-track"><div class="bar-fill tone-indigo" style="width:' + (b.count / maxR * 100).toFixed(1) + '%"></div></div>' +
            '</div>';
        }).join('');
      }

      // ---------- OSS section ----------
      function classBadge(cls) {
        return '<span class="chip cls-' + esc(cls) + '">' + esc(KLASS[cls] || cls) + '</span>';
      }
      function renderOssClasses() {
        var c = DATA.oss.classes;
        var defs = [
          {id: 'oss', label: 'OSS', value: c.oss, sub: 'SPDX 라이선스 확인', tone: 'emerald'},
          {id: 'non_oss', label: '비OSS', value: c.non_oss, sub: '독점·비OSI·별도 약관', tone: 'red'},
          {id: 'mixed', label: '혼합', value: c.mixed, sub: '항목 안에 OSS·비OSS 혼재', tone: 'pink'},
          {id: 'unknown', label: '미확인', value: c.unknown, sub: '미선언·미기재', tone: 'amber'}
        ];
        $('#ossClasses').innerHTML = defs.map(function (d) {
          return '<button type="button" class="class-tile" style="--tone: var(--t-' + d.tone + ')" data-lic-class="' + d.id + '" data-goto-lic="1">' +
            '<span class="ct-label"><span class="sw sg-bg-' + (d.id === 'oss' ? 0 : d.id === 'non_oss' ? 1 : d.id === 'mixed' ? 2 : 3) + '"></span>' + esc(d.label) + '</span>' +
            '<span class="ct-val">' + fmt(d.value) + '</span><span class="ct-sub">' + esc(d.sub) + '</span></button>';
        }).join('');
      }
      function renderAttention() {
        var order = {non_oss: 0, mixed: 1, unknown: 2, oss: 3};
        var att = DATA.oss.items.map(function (it, i) { return {it: it, i: i}; })
          .filter(function (x) { return x.it.cls !== 'oss' || x.it.caution; })
          .sort(function (a, b) { return (order[a.it.cls] - order[b.it.cls]) || a.i - b.i; });
        $('#attCount').textContent = att.length + '건 / ' + DATA.oss.total + '항목';
        $('#attentionList').innerHTML = att.map(function (x) {
          var it = x.it;
          return '<button type="button" class="att-row" data-oss="' + x.i + '">' +
            '<span>' + classBadge(it.cls) + '</span>' +
            '<span class="att-name">' + esc(it.name) + ' <span class="chip grp">' + esc(it.group) + '</span></span>' +
            '<span class="att-side">' + (it.caution ? '<span class="chip amber">주의 주석</span>' : '') + '</span>' +
            '<span class="att-lic">' + esc(it.license) + '</span>' +
            '</button>';
        }).join('');
      }
      function renderLicFilters() {
        var groups = [{id: 'all', label: '전체'}].concat(DATA.oss.sources.map(function (s) {
          return {id: s.id, label: SOURCE_GROUP_LABEL[s.id] + ' ' + s.total};
        }));
        $('#licGroups').innerHTML = '<span class="chips-label">출처</span>' + groups.map(function (g) {
          return '<button type="button" class="chip' + (state.licGroup === g.id ? ' grp' : '') + '" data-lic-group="' + g.id + '">' + esc(g.label) + '</button>';
        }).join('');
        var classes = [
          {id: 'all', label: '전체'}, {id: 'oss', label: 'OSS'}, {id: 'non_oss', label: '비OSS'},
          {id: 'mixed', label: '혼합'}, {id: 'unknown', label: '미확인'}, {id: 'caution', label: '주의'}
        ];
        $('#licClasses').innerHTML = '<span class="chips-label">분류</span>' + classes.map(function (c) {
          return '<button type="button" class="chip' + (state.licClass === c.id ? ' grp' : '') + '" data-lic-class="' + c.id + '">' + esc(c.label) + '</button>';
        }).join('');
      }
      function filteredOss() {
        var q = state.licQ.trim().toLowerCase();
        var items = DATA.oss.items.map(function (it, i) { return {it: it, i: i}; });
        if (state.licGroup !== 'all') items = items.filter(function (x) { return x.it.source_group === state.licGroup; });
        if (state.licClass === 'caution') items = items.filter(function (x) { return x.it.cls !== 'oss' || x.it.caution; });
        else if (state.licClass !== 'all') items = items.filter(function (x) { return x.it.cls === state.licClass; });
        if (q) {
          items = items.filter(function (x) {
            var it = x.it;
            return (it.name + ' ' + it.license + ' ' + it.group + ' ' + it.sub + ' ' + it.source + ' ' + it.family).toLowerCase().indexOf(q) >= 0;
          });
        }
        return items;
      }
      function renderOssList() {
        var items = filteredOss();
        $('#licCount').textContent = fmt(items.length) + ' / ' + fmt(DATA.oss.total) + ' 항목';
        var shown = items.slice(0, state.licLimit);
        $('#ossList').innerHTML = shown.length ? shown.map(function (x) {
          var it = x.it;
          return '<button type="button" class="oss-row" data-oss="' + x.i + '">' +
            '<span class="oss-name">' + esc(it.name) + '</span>' +
            '<span class="oss-lic">' + esc(it.license) + '</span>' +
            '<span class="oss-badges"><span class="chip grp">' + esc(it.group) + '</span>' + classBadge(it.cls) + (it.caution ? '<span class="chip amber">주의</span>' : '') + '</span>' +
            '</button>';
        }).join('') : '<p class="empty">일치하는 항목이 없어요.</p>';
        var more = $('#ossMore');
        if (items.length > state.licLimit) {
          more.hidden = false;
          more.textContent = '더 보기 (+' + Math.min(60, items.length - state.licLimit) + ' / 남은 ' + (items.length - state.licLimit) + ')';
        } else {
          more.hidden = true;
        }
      }

      // ---------- Architecture flows ----------
      function renderFlows() {
        $('#flows').innerHTML = DATA.flows.map(function (f) {
          var steps = f.steps.map(function (s, idx) {
            return '<div class="flow-step"><span class="step-idx">' + (idx + 1) + '</span><div><strong>' + esc(s.label) + '</strong><span>' + esc(s.sub) + '</span></div></div>';
          }).join('<div class="flow-arrow" aria-hidden="true"></div>');
          var modes = '';
          if (f.modes && f.modes.length) {
            modes = '<div class="mode-grid">' + f.modes.map(function (m) {
              return '<div class="mode-card"><span class="mode-n">' + m.n + '</span><strong>' + esc(m.title) + '</strong><p>' + esc(m.desc) + '</p></div>';
            }).join('') + '</div>';
          }
          return '<article class="flow-card">' +
            '<header class="flow-head"><div><h3>' + esc(f.title) + '</h3><p class="flow-sum">' + esc(f.summary) + '</p></div>' +
            '<span class="chip badge-' + esc(f.badge_kind) + '">' + esc(f.badge) + '</span></header>' +
            '<div class="flow-steps">' + steps + '</div>' + modes +
            '<ul class="flow-facts">' + f.facts.filter(function (x) { return !!x; }).map(function (ft) { return '<li>' + esc(ft) + '</li>'; }).join('') + '</ul>' +
            '<div class="flow-src">' + f.sources.map(function (s) {
              return '<a href="' + ghBlob(s.path) + '" target="_blank" rel="noopener noreferrer">' + esc(s.label) + '</a>';
            }).join('') + '</div></article>';
        }).join('');
      }

      // ---------- Modal ----------
      function openModal(title, bodyHtml) {
        lastFocus = document.activeElement;
        $('#modalTitle').textContent = title;
        $('#modalBody').innerHTML = bodyHtml;
        var modal = $('#modal');
        modal.hidden = false;
        document.body.style.overflow = 'hidden';
        var closeBtn = $('.modal-close', modal);
        if (closeBtn) closeBtn.focus();
      }
      function closeModal() {
        var modal = $('#modal');
        if (modal.hidden) return;
        modal.hidden = true;
        $('#modalBody').innerHTML = '';
        document.body.style.overflow = '';
        if (lastFocus && lastFocus.focus) lastFocus.focus();
      }
      function kvHtml(pairs) {
        var rows = pairs.filter(function (p) { return p[1] !== '' && p[1] !== null && p[1] !== undefined; }).map(function (p) {
          return '<dt>' + esc(p[0]) + '</dt><dd>' + p[1] + '</dd>';
        }).join('');
        return rows ? '<dl class="kv">' + rows + '</dl>' : '';
      }
      function miniPort(p, i) {
        return '<button type="button" class="mini-port" data-port="' + i + '"><span class="port-num">:' + p.port + '</span>' +
          '<span><strong>' + esc(p.service) + '</strong><span class="sub">' + esc(p.scope) + (p.project ? ' · ' + esc(p.project) : '') + ' · ' + esc(p.source) + '</span></span>' +
          (p.collisions.length ? '<span class="chip danger">충돌</span>' : '') + '</button>';
      }
      function openDevice(id) {
        var d = deviceById[id];
        if (!d) return;
        var pIdx = portsByDevice[id] || [];
        var rIdx = runnersByDevice[id] || [];
        var colls = DATA.collisions.filter(function (c) { return !c.is_note && c.device === id; });
        var body = '<div>' + kvHtml([
          ['분류', esc(d.category)],
          ['설명', esc(d.desc)],
          ['상태', d.deprecated ? '사용 중단 장비 (참고용)' : (d.pseudo ? '공용 도구 묶음' : '등록 장비')]
        ]) + '</div>';
        body += '<div class="m-actions">' +
          '<span class="stat"><b>' + pIdx.length + '</b> 포트</span>' +
          '<span class="stat"><b>' + rIdx.length + '</b> 진입점</span>' +
          '<span class="stat"><b>' + colls.length + '</b> 충돌</span>' +
          (d.bots.length ? '<span class="stat muted">관련 봇: ' + esc(d.bots.join(', ')) + '</span>' : '') +
          '</div>';
        if (colls.length) {
          body += '<div><p class="m-sub">충돌·불일치</p>' + colls.map(function (c) {
            return '<div class="m-item"><strong>' + esc(c.headline) + '</strong> <span class="chip danger">' + esc(c.kind || '충돌') + '</span></div>';
          }).join('') + '</div>';
        }
        body += '<div><p class="m-sub">포트 (' + pIdx.length + ')</p>' + (pIdx.length ? '<div class="m-list">' + pIdx.map(function (i) { return miniPort(DATA.ports[i], i); }).join('') + '</div>' : '<p class="empty">등록된 포트가 없어요.</p>') + '</div>';
        body += '<div><p class="m-sub">원샷 진입점 (' + rIdx.length + ')</p>' + (rIdx.length ? '<div class="m-list">' + rIdx.map(function (i) {
          var r = DATA.runners.entries[i];
          return '<div class="m-runner"><code>' + esc(r.path) + '</code><span>' + esc(r.os) + ' · ' + esc(r.idem) + '</span></div>';
        }).join('') + '</div>' : '<p class="empty">등록된 진입점이 없어요.</p>') + '</div>';
        openModal(d.name, body);
      }
      function openPort(i) {
        var p = DATA.ports[i];
        if (!p) return;
        var body = '<div>' + kvHtml([
          ['포트', '<b>:' + p.port + '</b>'],
          ['서비스', esc(p.service)],
          ['범위', esc(p.scope)],
          ['프로토콜', esc(p.protocol)],
          ['프로젝트', esc(p.project) || '—'],
          ['상태 표기', '<span class="chip st-' + esc(p.status) + '">' + esc(p.status_label) + '</span>'],
          ['출처 파일', '<a class="m-link" href="' + ghBlob(p.source.split(':')[0]) + '" target="_blank" rel="noopener noreferrer">' + esc(p.source) + '</a>']
        ]) + '</div>';
        body += '<div class="m-actions">' + p.devices.map(function (id) {
          return '<button type="button" data-godevice="' + esc(id) + '">장비: ' + esc(deviceLabel(id)) + '</button>';
        }).join('') + '</div>';
        if (p.collisions.length) {
          body += '<div><p class="m-sub">관련 충돌</p><div class="m-list">' + p.collisions.map(function (n) {
            var c = DATA.collisions.filter(function (x) { return x.n === n; })[0];
            if (!c) return '';
            return '<div class="m-item"><strong>' + esc(c.title) + '</strong>' + c.lines.map(function (l) { return '<div class="sub">' + esc(l) + '</div>'; }).join('') + '</div>';
          }).join('') + '</div></div>';
        }
        openModal(':' + p.port + ' ' + p.service, body);
      }
      function openService(name) {
        var s = DATA.services.filter(function (x) { return x.name === name; })[0];
        if (!s) return;
        var body = '<div>' + kvHtml([
          ['서비스', esc(s.name)],
          ['포트 항목', s.count + '개'],
          ['장비', esc(s.devices.map(deviceLabel).join(', '))]
        ]) + '</div>';
        body += '<div><p class="m-sub">포트 (' + s.ports.length + ')</p><div class="m-list">' + s.ports.map(function (i) { return miniPort(DATA.ports[i], i); }).join('') + '</div></div>';
        openModal(s.name, body);
      }
      function openBot(name) {
        var plat = DATA.bots.platforms.filter(function (x) { return x.platform === name; })[0];
        if (!plat) return;
        var body = '<div>' + kvHtml([
          ['상태', '<span class="chip ' + (plat.status_kind === 'live' ? 'ok' : plat.status_kind === 'planned' ? 'warn' : '') + '">' + esc(plat.status) + '</span>'],
          ['봇 · 자동화', esc(plat.bots)],
          ['정본 위치', esc(plat.source)]
        ]) + '</div>';
        body += plat.tables.map(function (tb) {
          return '<div><p class="m-sub">' + esc(tb.title) + ' · ' + tb.rows.length + '행</p><div class="m-list">' + tb.rows.map(function (row) {
            return '<div class="m-item"><strong>' + esc(row.name) + '</strong>' + kvHtml(row.fields.map(function (f) { return [f[0], esc(f[1])]; })) + '</div>';
          }).join('') + '</div></div>';
        }).join('');
        openModal(plat.platform, body);
      }
      function openOss(i) {
        var it = DATA.oss.items[i];
        if (!it) return;
        var body = '<div>' + kvHtml([
          ['분류', classBadge(it.cls) + (it.caution ? ' <span class="chip amber">주의 주석</span>' : '')],
          ['그룹', esc(it.group)],
          ['세부', esc(it.sub)],
          ['라이선스', esc(it.license)],
          ['OSS 계열', esc(it.family) || '—'],
          ['정본 문서', '<a class="m-link" href="' + ghBlob(it.source) + '" target="_blank" rel="noopener noreferrer">' + esc(it.source) + '</a>']
        ]) + '</div>';
        body += '<div class="m-actions">' + (it.link ? '<a class="m-link" href="' + esc(it.link) + '" target="_blank" rel="noopener noreferrer">공식 사이트 · 저장소</a>' : '') + '</div>';
        if (it.appendix) {
          body += '<div><p class="m-sub">' + esc(it.appendix.title) + ' · ' + it.appendix.rows + '행</p>' +
            kvHtml([['판정 요약', esc(it.appendix.summary)]]) + '</div>';
        }
        openModal(it.name, body);
      }

      // ---------- Events ----------
      document.addEventListener('click', function (e) {
        var t = e.target.closest('[data-map-tab],[data-device],[data-port],[data-service],[data-bot],[data-oss],[data-lic-group],[data-lic-class],[data-godevice],[data-more-oss],[data-close],[data-goto-lic]');
        if (!t) return;
        if (t.hasAttribute('data-close')) { closeModal(); return; }
        if (t.hasAttribute('data-map-tab')) { state.tab = t.getAttribute('data-map-tab'); renderMap(); return; }
        if (t.hasAttribute('data-godevice')) {
          var gid = t.getAttribute('data-godevice');
          closeModal();
          state.tab = 'devices';
          state.mapQ = deviceLabel(gid);
          $('#mapQ').value = state.mapQ;
          renderMap();
          var mapEl = document.getElementById('map');
          if (mapEl && mapEl.scrollIntoView) mapEl.scrollIntoView({behavior: 'smooth', block: 'start'});
          return;
        }
        if (t.hasAttribute('data-device')) { openDevice(t.getAttribute('data-device')); return; }
        if (t.hasAttribute('data-port')) { openPort(parseInt(t.getAttribute('data-port'), 10)); return; }
        if (t.hasAttribute('data-service')) { openService(t.getAttribute('data-service')); return; }
        if (t.hasAttribute('data-bot')) { openBot(t.getAttribute('data-bot')); return; }
        if (t.hasAttribute('data-oss')) { openOss(parseInt(t.getAttribute('data-oss'), 10)); return; }
        if (t.hasAttribute('data-lic-group')) {
          state.licGroup = t.getAttribute('data-lic-group');
          state.licLimit = 60;
          renderLicFilters();
          renderOssList();
          return;
        }
        if (t.hasAttribute('data-lic-class')) {
          state.licClass = t.getAttribute('data-lic-class');
          state.licLimit = 60;
          renderLicFilters();
          renderOssList();
          if (t.hasAttribute('data-goto-lic')) {
            var licEl = document.getElementById('oss');
            if (licEl && licEl.scrollIntoView) licEl.scrollIntoView({behavior: 'smooth', block: 'start'});
          }
          return;
        }
        if (t.hasAttribute('data-more-oss')) { state.licLimit += 60; renderOssList(); return; }
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closeModal();
      });
      $('#mapQ').addEventListener('input', function (e) { state.mapQ = e.target.value; renderMap(); });
      $('#licQ').addEventListener('input', function (e) { state.licQ = e.target.value; state.licLimit = 60; renderOssList(); });
      $('#ossMore').addEventListener('click', function () { state.licLimit += 60; renderOssList(); });

      // ---------- Theme ----------
      var themeBtn = $('#themeBtn');
      function syncThemeBtn() {
        var dark = document.documentElement.dataset.theme === 'dark';
        themeBtn.textContent = dark ? '☀' : '◐';
        themeBtn.setAttribute('aria-label', dark ? '라이트 테마로 전환' : '다크 테마로 전환');
      }
      themeBtn.addEventListener('click', function () {
        var next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        document.documentElement.dataset.theme = next;
        try { localStorage.setItem('silent-dashboard-theme', next); } catch (e) { /* ignore */ }
        syncThemeBtn();
      });
      if (window.matchMedia) {
        var mq = window.matchMedia('(prefers-color-scheme: dark)');
        var onMq = function (ev) {
          var saved = null;
          try { saved = localStorage.getItem('silent-dashboard-theme'); } catch (e) { saved = null; }
          if (!saved) { document.documentElement.dataset.theme = ev.matches ? 'dark' : 'light'; syncThemeBtn(); }
        };
        if (mq.addEventListener) mq.addEventListener('change', onMq);
      }
      syncThemeBtn();

      // ---------- Boot ----------
      renderKpis();
      renderMap();
      renderBars();
      renderOssClasses();
      renderAttention();
      renderLicFilters();
      renderOssList();
      renderFlows();
    })();
  </script>
</body>
</html>
'''


def build_html(data: dict) -> str:
    classes = [{"id": cid, "label": label, "count": data["oss"]["classes"][cid]} for cid, label in CLASS_ORDER]
    charts = {
        "DONUT_SVG": _svg_donut(classes),
        "DONUT_LEGEND": _donut_legend(classes),
        "FAMILY_SVG": _svg_family_bars(data["oss"]["families"]),
        "SOURCE_SVG": _svg_source_stack(data["oss"]["sources"], classes),
        "SOURCE_LEGEND": _source_legend(classes),
    }
    html_text = HTML_TEMPLATE
    for key, value in charts.items():
        html_text = html_text.replace("__" + key + "__", value)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html_text = html_text.replace("__DATA_JSON__", payload)
    return html_text


def main(argv: list[str]) -> int:
    data = build_data()
    html_text = build_html(data)
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != html_text:
            print("docs/dashboard.html is out of date; run python3 tools/gen-llms-txt/gen_dashboard.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(html_text, encoding="utf-8")
    kpi = data["kpi"]
    print(
        "wrote docs/dashboard.html "
        f"(devices={kpi['devices']}, ports={kpi['ports']}, services={kpi['services']}, "
        f"bots={kpi['bot_platforms']}, env={kpi['env_keys']}, runners={kpi['runners']}, "
        f"oss={kpi['oss_total']}, lines={len(html_text.splitlines())})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
