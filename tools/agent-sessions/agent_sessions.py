#!/usr/bin/env python3
"""List and read local agent sessions. Hermes adapter first; add adapters per agent."""
import argparse, json, os, sqlite3, sys
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

@dataclass
class Session:
    agent: str; id: str; source: str = ""; model: str = ""; title: str = ""
    started_at: float = 0; ended_at: float = 0; message_count: int = 0

@dataclass
class Message:
    role: str; content: str; timestamp: float = 0; tool_name: str = ""

class HermesAdapter:
    name = "hermes"
    def __init__(self, db_path=None):
        if db_path: self.db = Path(db_path)
        elif os.name == "nt": self.db = Path(os.environ.get("LOCALAPPDATA", Path.home()/"AppData/Local"))/"hermes/state.db"
        else: self.db = Path.home()/".hermes/state.db"
    def _con(self):
        if not self.db.exists(): raise FileNotFoundError(f"hermes state.db not found: {self.db}")
        return sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
    def list_sessions(self, limit=20):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT id,source,model,title,started_at,ended_at,message_count "
                "FROM sessions ORDER BY started_at DESC LIMIT ?", (limit,))
            return [Session(self.name, r[0], r[1] or "", r[2] or "", r[3] or "",
                            r[4] or 0, r[5] or 0, r[6] or 0) for r in rows]
    def read_session(self, session_id, limit=50):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT role,content,timestamp,tool_name FROM messages "
                "WHERE session_id=? ORDER BY id LIMIT ?", (session_id, limit))
            return [Message(r[0] or "", r[1] or "", r[2] or 0, r[3] or "") for r in rows]

ADAPTERS = {"hermes": HermesAdapter}

def fmt_ts(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M") if ts else "-"

def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("agent", choices=sorted(ADAPTERS))
    sub = p.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("list"); lp.add_argument("--limit", type=int, default=20); lp.add_argument("--json", action="store_true")
    sp = sub.add_parser("show"); sp.add_argument("session_id"); sp.add_argument("--limit", type=int, default=50); sp.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    adapter = ADAPTERS[a.agent]()
    if a.cmd == "list":
        sessions = adapter.list_sessions(a.limit)
        if a.json: print(json.dumps([asdict(s) for s in sessions], ensure_ascii=False, indent=2))
        else:
            for s in sessions:
                print(f"{fmt_ts(s.started_at)}  msgs={s.message_count:<4} {s.source:<8} {s.model:<28} {s.id}  {s.title}")
    else:
        msgs = adapter.read_session(a.session_id, a.limit)
        if a.json: print(json.dumps([asdict(m) for m in msgs], ensure_ascii=False, indent=2))
        else:
            for m in msgs:
                head = f"[{fmt_ts(m.timestamp)}] {m.role}" + (f" ({m.tool_name})" if m.tool_name else "")
                print(head); print(m.content); print()
    return 0

if __name__ == "__main__":
    sys.exit(main())
