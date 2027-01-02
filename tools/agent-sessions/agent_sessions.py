#!/usr/bin/env python3
# silent-log-exception: CLI session listing and transcript stdout output
"""로컬 에이전트 세션을 읽고 목록화한다. 어댑터는 읽기 전용으로만 연다."""
import argparse, json, os, re, sqlite3, sys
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


def _as_ts(value):
    """유닉스 초/밀리초, ISO 문자열, 숫자 문자열을 모두 초로 바꾼다."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        value = float(value)
        return value / 1000 if value > 10**11 else value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text).timestamp()
        except ValueError:  # ISO 시각이 아니면 숫자 문자열로 다시 시도한다.
            pass
        try:
            number = float(text)
            return number / 1000 if number > 10**11 else number
        except ValueError:
            return 0
    return 0


def _short(text, limit=200):
    """목록 제목용으로 공백과 길이를 정리한다."""
    text = " ".join((text or "").split())
    return text[:limit] + ("..." if len(text) > limit else "")


_SECRET_PATTERNS = (
    re.compile(r"\b(sk-[A-Za-z0-9_-]{16,})\b"),
    re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,})\b"),
    re.compile(r"\b(AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/-]{20,}"),
    re.compile(r"(?i)\b(password|passwd|token|api[_-]?key|secret)\b(\s*[=:]\s*)(\S+)"),
)


def _mask_secrets(text):
    """세션 파일에 섞여 있을 수 있는 토큰·비밀값을 가려서 돌려준다."""
    if not text:
        return text
    for pattern, replacement in (
        (r"\b(sk-[A-Za-z0-9_-]{16,})\b", "sk-***"),
        (r"\b(gh[pousr]_[A-Za-z0-9]{20,})\b", "ghp_***"),
        (r"\b(AKIA[0-9A-Z]{16})\b", "AKIA***"),
        (r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/-]{20,}", r"\1***"),
        (r"(?i)\b(password|passwd|token|api[_-]?key|secret)\b(\s*[=:]\s*)(\S+)", r"\1\2***"),
    ):
        text = re.sub(pattern, replacement, text)
    return text


def _content_text(content):
    """메시지/부품의 text·tool_result 내용을 하나의 문자열로 모은다."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        content = content.get("content") or content.get("text") or ""
    if not isinstance(content, list):
        return str(content)
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        kind = str(block.get("type") or "").lower()
        if kind in ("text", "output_text", "input_text"):
            parts.append(block.get("text") or "")
        elif not kind and "text" in block:
            # Gemini는 type 없이 text만 가진 블록도 쓴다.
            parts.append(block.get("text") or "")
        elif kind == "tool_result":
            result = block.get("content")
            if isinstance(result, str):
                parts.append(result)
            elif isinstance(result, list):
                for item in result:
                    if isinstance(item, dict) and str(item.get("type") or "").lower() in ("text", "input_text"):
                        parts.append(item.get("text") or "")
    return "\n".join(part for part in parts if part).strip()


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


class ClaudeAdapter:
    """Claude Code의 ~/.claude/projects/<프로젝트>/<세션>.jsonl을 읽는다."""

    name = "claude"

    def __init__(self, projects_dir=None):
        self.projects = Path(projects_dir) if projects_dir else Path.home() / ".claude" / "projects"

    def _files(self):
        if not self.projects.exists():
            return []
        return sorted(path for path in self.projects.rglob("*.jsonl") if path.is_file())

    @staticmethod
    def _blocks(content):
        """Claude JSONL의 content 문자열/블록에서 텍스트와 도구 이름을 꺼낸다."""
        if isinstance(content, str):
            return content, ""
        if not isinstance(content, list):
            return "", ""
        texts = []
        tool = ""
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text":
                texts.append(block.get("text") or "")
            elif kind == "tool_result":
                result = block.get("content")
                if isinstance(result, str):
                    texts.append(result)
                elif isinstance(result, list):
                    for item in result:
                        if isinstance(item, dict) and item.get("type") in ("text", "input_text"):
                            texts.append(item.get("text") or "")
                if not tool:
                    tool = block.get("name") or ""
            elif kind == "tool_use" and not tool:
                tool = block.get("name") or ""
        return "\n".join(text for text in texts if text).strip(), tool

    def _scan(self, path):
        """목록용 메타데이터만 읽고 본문은 버린다."""
        count = 0
        started = 0
        ended = 0
        title = ""
        model = ""
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") not in ("user", "assistant"):
                    continue
                message = event.get("message") or {}
                text, tool = self._blocks(message.get("content"))
                if not text and not tool:
                    continue
                ts = _as_ts(event.get("timestamp"))
                if ts:
                    started = min(started, ts) if started else ts
                    ended = max(ended, ts)
                if not title and message.get("role") == "user" and text:
                    title = _short(text)
                if not model:
                    model = message.get("model") or event.get("model") or ""
                count += 1
        return count, started, ended, title, model

    def list_sessions(self, limit=20):
        sessions = []
        for path in self._files():
            count, started, ended, title, model = self._scan(path)
            sessions.append(Session(self.name, path.stem, path.parent.name, model, title,
                                   started, ended, count))
        sessions.sort(key=lambda session: (session.started_at, session.id), reverse=True)
        return sessions[:limit]

    def read_session(self, session_id, limit=50):
        path = self.projects / f"{session_id}.jsonl"
        if not path.exists():
            matches = list(self.projects.rglob(f"{session_id}.jsonl"))
            if not matches:
                raise FileNotFoundError(f"claude session not found: {session_id}")
            path = matches[0]
        messages = []
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") not in ("user", "assistant"):
                    continue
                message = event.get("message") or {}
                text, tool = self._blocks(message.get("content"))
                if not text and not tool:
                    continue
                messages.append(Message(message.get("role") or event.get("type") or "",
                                        _mask_secrets(text), _as_ts(event.get("timestamp")), tool))
                if len(messages) >= limit:
                    break
        return messages


class CodexAdapter:
    """Codex CLI의 SQLite thread 목록과 rollout JSONL 본문을 읽는다."""

    name = "codex"

    def __init__(self, state_db=None, sessions_dir=None):
        self.state_db = Path(state_db) if state_db else self._default_state_db()
        self.sessions_dir = Path(sessions_dir) if sessions_dir else Path.home() / ".codex" / "sessions"

    @staticmethod
    def _default_state_db():
        root = Path.home() / ".codex"
        candidates = [path for path in root.glob("state_*.sqlite") if path.is_file()]
        for path in sorted(candidates, key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
                has_threads = con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='threads'").fetchone()
                con.close()
            except sqlite3.DatabaseError:
                has_threads = None
            if has_threads:
                return path
        raise FileNotFoundError(f"codex state db not found under {root}")

    def _threads(self):
        if not self.state_db.exists():
            raise FileNotFoundError(f"codex state.db not found: {self.state_db}")
        with closing(sqlite3.connect(f"file:{self.state_db}?mode=ro", uri=True)) as con:
            return con.execute(
                "SELECT id,title,created_at,updated_at,rollout_path,source,model_provider,cwd "
                "FROM threads ORDER BY updated_at DESC").fetchall()

    def _rollout(self, thread_id, rollout_path):
        if rollout_path:
            path = Path(rollout_path)
            if path.exists():
                return path
        matches = list(self.sessions_dir.rglob(f"*{thread_id}*.jsonl")) if self.sessions_dir.exists() else []
        if not matches:
            raise FileNotFoundError(f"codex rollout not found: {thread_id}")
        return matches[0]

    def _read_rollout(self, path):
        messages = []
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") != "event_msg":
                    continue
                payload = event.get("payload") or {}
                if payload.get("type") != "item_completed":
                    continue
                item = payload.get("item") or {}
                kind = item.get("type")
                ts = _as_ts(item.get("started_at_ms") or payload.get("started_at_ms")
                            or _as_ts(event.get("timestamp")))
                if kind == "UserMessage":
                    messages.append(Message("user", _content_text(item.get("content")), ts, ""))
                elif kind == "AgentMessage":
                    messages.append(Message("assistant", _content_text(item.get("content")), ts, ""))
                elif kind in ("function_call", "custom_tool_call", "McpToolCall"):
                    name = item.get("name") or item.get("tool") or ""
                    if name:
                        messages.append(Message("assistant", f"tool: {name}", ts, name))
        return messages

    def list_sessions(self, limit=20):
        sessions = []
        for thread_id, title, created, updated, rollout, source, model, _cwd in self._threads():
            try:
                messages = self._read_rollout(self._rollout(thread_id, rollout))
            except (FileNotFoundError, OSError):  # 읽을 수 없는 롤아웃은 빈 메시지로 목록에 남긴다.
                messages = []
            sessions.append(Session(self.name, thread_id, source or "", model or "", title or "",
                                   _as_ts(created), _as_ts(updated), len(messages)))
        sessions.sort(key=lambda session: session.started_at, reverse=True)
        return sessions[:limit]

    def read_session(self, session_id, limit=50):
        for row in self._threads():
            if row[0] != session_id:
                continue
            try:
                return self._read_rollout(self._rollout(session_id, row[4]))[:limit]
            except (FileNotFoundError, OSError):
                break
        raise FileNotFoundError(f"codex session not found: {session_id}")


class GeminiAdapter:
    """Gemini CLI의 ~/.gemini/tmp/<프로젝트>/chats/*.jsonl을 읽는다."""

    name = "gemini"

    def __init__(self, root=None):
        self.root = Path(root) if root else Path.home() / ".gemini" / "tmp"

    def _files(self):
        if not self.root.exists():
            return []
        return sorted(self.root.rglob("chats/*.jsonl"))

    def _scan(self, path):
        count = 0
        started = 0
        ended = 0
        title = ""
        session_id = path.stem
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not event.get("type"):
                                    # `$set` 같은 메타데이터 줄은 세션 머리말이 아니므로 건드리지 않는다.
                                    if not any(key in event for key in ("sessionId", "startTime", "lastUpdated")):
                                        continue
                                    session_id = event.get("sessionId") or session_id
                                    header_ts = _as_ts(event.get("startTime") or event.get("lastUpdated"))
                                    if header_ts:
                                        started = header_ts
                                    continue
                text = _content_text(event.get("content"))
                if not text:
                    continue
                ts = _as_ts(event.get("timestamp"))
                if ts:
                    started = min(started, ts) if started else ts
                    ended = max(ended, ts)
                if not title and event.get("type") == "user":
                    title = _short(text)
                count += 1
        return count, started, ended, title, session_id

    def list_sessions(self, limit=20):
        sessions = []
        for path in self._files():
            count, started, ended, title, session_id = self._scan(path)
            sessions.append(Session(self.name, session_id, "gemini", "", title, started, ended, count))
        sessions.sort(key=lambda session: session.started_at, reverse=True)
        return sessions[:limit]

    def read_session(self, session_id, limit=50):
        path = None
        for candidate in self._files():
            _count, _started, _ended, _title, sid = self._scan(candidate)
            if sid == session_id:
                path = candidate
                break
        if path is None:
            raise FileNotFoundError(f"gemini session not found: {session_id}")
        messages = []
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not event.get("type"):
                    continue
                text = _content_text(event.get("content"))
                if not text:
                    continue
                role = "user" if event.get("type") == "user" else "assistant"
                messages.append(Message(role, _mask_secrets(text), _as_ts(event.get("timestamp")), ""))
                if len(messages) >= limit:
                    break
        return messages


class CopilotAdapter:
    """GitHub Copilot CLI의 ~/.copilot/session-store.db를 읽는다."""

    name = "copilot"

    def __init__(self, db_path=None):
        self.db = Path(db_path) if db_path else Path.home() / ".copilot" / "session-store.db"

    def _con(self):
        if not self.db.exists():
            raise FileNotFoundError(f"copilot session-store.db not found: {self.db}")
        return sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)

    def list_sessions(self, limit=20):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT id,summary,created_at,updated_at FROM sessions "
                "ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
            sessions = []
            for session_id, summary, created, updated in rows:
                count = con.execute("SELECT COUNT(*) FROM turns WHERE session_id=?",
                                    (session_id,)).fetchone()[0]
                sessions.append(Session(self.name, session_id, "copilot", "", summary or "",
                                       _as_ts(created), _as_ts(updated), count))
            return sessions

    def read_session(self, session_id, limit=50):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT turn_index,user_message,assistant_response,timestamp FROM turns "
                "WHERE session_id=? ORDER BY turn_index", (session_id,)).fetchall()
        messages = []
        for _index, user, assistant, timestamp in rows:
            if user:
                messages.append(Message("user", _mask_secrets(user), _as_ts(timestamp), ""))
            if assistant:
                messages.append(Message("assistant", _mask_secrets(assistant), _as_ts(timestamp), ""))
        return messages[:limit]


class OpencodeAdapter:
    """opencode/Kilo의 ~/.local/share/<agent>/<agent>.db를 읽는다."""

    name = "opencode"

    def __init__(self, db_path=None):
        self.db = Path(db_path) if db_path else Path.home() / ".local/share/opencode/opencode.db"

    def _con(self):
        if not self.db.exists():
            raise FileNotFoundError(f"opencode db not found: {self.db}")
        return sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)

    def _model(self, con, session_id):
        row = con.execute("SELECT data FROM message WHERE session_id=? "
                          "ORDER BY time_created ASC LIMIT 1", (session_id,)).fetchone()
        if not row:
            return ""
        try:
            data = json.loads(row[0])
        except json.JSONDecodeError:
            return ""
        model = data.get("model") or {}
        provider = model.get("providerID") if isinstance(model, dict) else ""
        model_id = model.get("modelID") if isinstance(model, dict) else ""
        if provider and model_id:
            return f"{provider}/{model_id}"
        return model_id or provider or ""

    def list_sessions(self, limit=20):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT s.id,s.title,s.directory,s.time_created,"
                "(SELECT COUNT(*) FROM message m WHERE m.session_id=s.id) "
                "FROM session s ORDER BY s.time_created DESC LIMIT ?", (limit,)).fetchall()
            sessions = []
            for session_id, title, directory, created, count in rows:
                sessions.append(Session(self.name, session_id, directory or "", self._model(con, session_id),
                                       title or "", _as_ts(created), _as_ts(created), count))
            return sessions

    def read_session(self, session_id, limit=50):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT m.id,m.data,p.data FROM message m "
                "LEFT JOIN part p ON p.message_id=m.id "
                "WHERE m.session_id=? ORDER BY m.time_created,m.id,p.rowid", (session_id,)).fetchall()
        grouped = {}
        order = []
        for message_id, message_data, part_data in rows:
            if message_id not in grouped:
                try:
                    message = json.loads(message_data)
                except json.JSONDecodeError:
                    message = {}
                grouped[message_id] = {
                    "role": message.get("role") or "",
                    "time": _as_ts((message.get("time") or {}).get("created")),
                    "parts": [],
                    "tool": "",
                }
                order.append(message_id)
            if not part_data:
                continue
            try:
                part = json.loads(part_data)
            except json.JSONDecodeError:
                continue
            grouped[message_id]["parts"].append(part)
        messages = []
        for message_id in order:
            item = grouped[message_id]
            texts = []
            for part in item["parts"]:
                kind = str(part.get("type") or "").lower()
                if kind == "text":
                    texts.append(part.get("text") or "")
                elif kind == "tool":
                    state = part.get("state") or {}
                    output = state.get("output") or ""
                    if output:
                        texts.append(f"[tool {part.get('tool') or ''}]\n{output}")
                    if not item["tool"]:
                        item["tool"] = part.get("tool") or ""
            content = "\n".join(text for text in texts if text).strip()
            if content or item["tool"]:
                messages.append(Message(item["role"], _mask_secrets(content), item["time"], item["tool"]))
        return messages[:limit]


class KiloAdapter(OpencodeAdapter):
    """Kilo CLI의 ~/.local/share/kilo/kilo.db를 읽는다."""

    name = "kilo"

    def __init__(self, db_path=None):
        super().__init__(db_path or Path.home() / ".local/share/kilo/kilo.db")


class KilocodeAdapter(KiloAdapter):
    """Kilo Code CLI는 Kilo와 같은 opencode 형식 저장소를 쓴다."""

    name = "kilocode"

    def __init__(self, db_path=None):
        if db_path:
            super().__init__(db_path)
            return
        default = Path.home() / ".local/share/kilo/kilo.db"
        alternate = Path.home() / ".local/share/kilocode/kilo.db"
        super().__init__(alternate if alternate.exists() else default)


class ClineAdapter:
    """Cline CLI의 ~/.cline/data/db/sessions.db와 세션 JSON을 읽는다."""

    name = "cline"

    def __init__(self, db_path=None, sessions_dir=None):
        self.db = Path(db_path) if db_path else Path.home() / ".cline/data/db/sessions.db"
        self.sessions_dir = Path(sessions_dir) if sessions_dir else Path.home() / ".cline/data/sessions"

    def _con(self):
        if not self.db.exists():
            raise FileNotFoundError(f"cline sessions.db not found: {self.db}")
        return sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)

    @staticmethod
    def _content(content):
        if isinstance(content, str):
            return content, ""
        if not isinstance(content, list):
            return "", ""
        texts = []
        tool = ""
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text":
                texts.append(block.get("text") or "")
            elif kind == "tool_use":
                if not tool:
                    tool = block.get("name") or ""
                texts.append(f"[tool {block.get('name') or ''}]")
            elif kind == "tool_result":
                result = block.get("content")
                if isinstance(result, str):
                    texts.append(result)
                elif isinstance(result, list):
                    for item in result:
                        if isinstance(item, dict) and item.get("type") == "text":
                            texts.append(item.get("text") or "")
                if not tool:
                    tool = block.get("name") or ""
        return "\n".join(text for text in texts if text).strip(), tool

    def _messages_path(self, session_id, messages_path):
        if messages_path:
            path = Path(messages_path)
            if path.exists():
                return path
        matches = list(self.sessions_dir.glob(f"{session_id}/*.messages.json"))
        return matches[0] if matches else None

    def list_sessions(self, limit=20):
        with closing(self._con()) as con:
            rows = con.execute(
                "SELECT session_id,provider,model,cwd,started_at,ended_at,status,prompt,messages_path "
                "FROM sessions ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
            sessions = []
            for session_id, provider, model, cwd, started, ended, status, prompt, messages_path in rows:
                path = self._messages_path(session_id, messages_path)
                count = 0
                if path and path.exists():
                    try:
                        count = len(json.loads(path.read_text(encoding="utf-8")).get("messages") or [])
                    except (json.JSONDecodeError, OSError):
                        count = 0
                sessions.append(Session(self.name, session_id, provider or "", model or "",
                                       _short(prompt or status or ""), _as_ts(started), _as_ts(ended), count))
            return sessions

    def read_session(self, session_id, limit=50):
        with closing(self._con()) as con:
            row = con.execute(
                "SELECT messages_path FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if not row:
            raise FileNotFoundError(f"cline session not found: {session_id}")
        path = self._messages_path(session_id, row[0])
        if path is None or not path.exists():
            raise FileNotFoundError(f"cline messages not found: {session_id}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"cline messages unreadable: {path}") from error
        messages = []
        for item in data.get("messages") or []:
            text, tool = self._content(item.get("content"))
            if not text and not tool:
                continue
            messages.append(Message(item.get("role") or "", _mask_secrets(text),
                                   _as_ts(item.get("ts")), tool))
        return messages[:limit]


class JunieAdapter:
    """Junie CLI의 ~/.junie/sessions/<세션> 체크포인트와 요약을 읽는다."""

    name = "junie"

    def __init__(self, sessions_dir=None):
        self.root = Path(sessions_dir) if sessions_dir else Path.home() / ".junie" / "sessions"

    def _dirs(self):
        if not self.root.exists():
            return []
        return sorted((path for path in self.root.iterdir() if path.is_dir()),
                      key=lambda item: item.stat().st_mtime, reverse=True)

    @staticmethod
    def _summary(directory):
        path = directory / "summary.json"
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _latest_checkpoint(self, directory):
        checkpoints = directory / "checkpoints"
        if not checkpoints.exists():
            return None
        files = [path for path in checkpoints.glob("*.json") if path.is_file()]
        return max(files, key=lambda item: item.stat().st_mtime) if files else None

    def _messages_from_checkpoint(self, directory):
        path = self._latest_checkpoint(directory)
        if path is None:
            return []
        try:
            root = json.loads(path.read_text(encoding="utf-8"))
            blob = root.get("agentState", {}).get("event", {}).get("agentEvent", {}).get("blob")
            if not blob:
                return []
            state = json.loads(blob)
            observations = (state.get("lastAgentState") or {}).get("observations") or []
        except (json.JSONDecodeError, OSError, AttributeError):
            return []
        messages = []
        for observation in observations:
            request = observation.get("assistantRequest") or {}
            content = request.get("content") or ""
            tool_uses = request.get("toolUses") or []
            if content or tool_uses:
                text = content
                if tool_uses:
                    names = ", ".join(
                        str((use.get("toolCallId") or {}).get("name") or "tool") for use in tool_uses)
                    text = f"{text}\ntool: {names}".strip()
                messages.append(Message("assistant", _mask_secrets(text), 0, ""))
            for record in observation.get("records") or []:
                record_request = record.get("request") or {}
                record_result = record.get("result") or {}
                name = record_request.get("name") or ""
                result = record_result.get("content") or ""
                if name == "issue_description" and result:
                    if "## ISSUE DESCRIPTION" in result:
                        result = result.split("## ISSUE DESCRIPTION", 1)[1].strip()
                    messages.append(Message("user", _mask_secrets(result), 0, ""))
                elif result:
                    messages.append(Message("tool", _mask_secrets(result), 0, name))
        return messages

    @staticmethod
    def _messages_from_events(directory):
        path = directory / "events.jsonl"
        if not path.exists():
            return []
        prompts = []
        try:
            with path.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if event.get("kind") == "UserPromptEvent" and event.get("prompt"):
                        prompts.append(event["prompt"])
        except OSError:
            return []
        if not prompts:
            return []
        prompt = prompts[-1]
        marker = "Conversation history (JSON):"
        if marker in prompt:
            tail = prompt.split(marker, 1)[1].strip()
            try:
                history, _ = json.JSONDecoder().raw_decode(tail)
            except json.JSONDecodeError:
                history = None
            if isinstance(history, list) and history:
                return [Message(item.get("role") or "user", _mask_secrets(item.get("content") or ""), 0, "")
                        for item in history if isinstance(item, dict)]
        if "[/context]" in prompt:
            prompt = prompt.split("[/context]", 1)[1].strip()
        return [Message("user", _mask_secrets(prompt), 0, "")]

    def list_sessions(self, limit=20):
        sessions = []
        for directory in self._dirs():
            summary = self._summary(directory)
            model = ""
            main_agent = summary.get("mainAgent") or {}
            usage = main_agent.get("modelUsage") or []
            if usage:
                model = usage[0].get("model") or ""
            tasks = 0
            tasks_path = directory / "tasks.json"
            if tasks_path.exists():
                try:
                    tasks = len(json.loads(tasks_path.read_text(encoding="utf-8")) or [])
                except (json.JSONDecodeError, OSError):
                    tasks = 0
            sessions.append(Session(
                self.name, summary.get("sessionId") or directory.name, directory.name, model,
                summary.get("taskName") or directory.name,
                _as_ts(summary.get("createdAt")), _as_ts(summary.get("updatedAt")), tasks))
        sessions.sort(key=lambda session: session.started_at, reverse=True)
        return sessions[:limit]

    def read_session(self, session_id, limit=50):
        directory = self.root / session_id
        if not directory.exists():
            matches = [path for path in self._dirs() if (self._summary(path).get("sessionId") or path.name) == session_id]
            if not matches:
                raise FileNotFoundError(f"junie session not found: {session_id}")
            directory = matches[0]
        messages = self._messages_from_checkpoint(directory) or self._messages_from_events(directory)
        return messages[:limit]


ADAPTERS = {
    "hermes": HermesAdapter,
    "claude": ClaudeAdapter,
    "codex": CodexAdapter,
    "gemini": GeminiAdapter,
    "copilot": CopilotAdapter,
    "opencode": OpencodeAdapter,
    "kilo": KiloAdapter,
    "kilocode": KilocodeAdapter,
    "cline": ClineAdapter,
    "junie": JunieAdapter,
}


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
