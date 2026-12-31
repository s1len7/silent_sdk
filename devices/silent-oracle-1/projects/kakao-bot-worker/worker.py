#!/usr/bin/env python3
# 카카오 단톡봇 워커: Supabase bot_events 큐를 폴링해 명령을 처리하고 콜백 답장을 보낸다.
# 비밀값은 환경 파일에서만 읽고 로그에 남기지 않는다. 콜백 토큰과 원문 전체도 마찬가지다.
import hashlib
import html
import ipaddress
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

CALLBACK_URL = "https://kapi.kakao.com/v1/bot/callback"
CALLBACK_TTL_SECONDS = 5 * 60

# 권한 등급: 조회 명령은 누구나, 실행·승인 계열은 소유자만.
# 실행 계열 명령은 아직 없고 틀만 둔다. 추가할 때 EXEC_COMMANDS에 넣으면
# 소유자 검사가 자동으로 걸린다.
READ_COMMANDS = {"도움말", "에코", "저장", "찾기", "삭제", "질문", "번역"}
EXEC_COMMANDS = set()

HELP_TEXT = (
    "명령 목록\n"
    "- 도움말: 이 목록을 보여 줍니다.\n"
    "- 에코 <문장>: 문장을 그대로 돌려줍니다.\n"
    "- 저장 <링크 또는 메모>: 이 방 지식베이스에 저장합니다.\n"
    "- 찾기 <검색어>: 이 방 지식베이스에서 찾습니다. 결과에 번호가 붙습니다.\n"
    "- 삭제 <번호 또는 검색어>: 이 방 지식베이스 항목을 지웁니다.\n"
    "- 질문 <질문>: 저장된 내용을 근거로 답합니다.\n"
    "- 번역 <문장>: 한국어와 베트남어를 서로 번역합니다."
)

AZURE_TRANSLATOR_URL = "https://api.cognitive.microsofttranslator.com/translate"
URL_RE = re.compile(r"https?://[^\s<>\"']+")
HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")

def _truncate(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def message_button(label, message_text):
    # 버튼을 누르면 messageText가 사용자 발화로 자동 전송된다.
    return {"action": "message", "label": _truncate(label, 14),
            "messageText": message_text}


def web_link_button(label, url):
    return {"action": "webLink", "label": _truncate(label, 14),
            "webLinkUrl": url}


def text_card(title, description, buttons):
    # TextCard: 제목 50자, 설명은 제목 포함 400자, 버튼 세로 최대 3개.
    title = _truncate(title, 50)
    return {"outputs": [{"textCard": {
        "title": title,
        "description": _truncate(description, max(10, 400 - len(title))),
        "buttons": buttons[:3],
        "buttonLayout": "vertical",
    }}]}


def help_template():
    # 퀵리플라이는 채널채팅 전용이라 단체방에서는 카드 버튼으로 대신한다.
    return text_card("명령 목록", HELP_TEXT.split("\n", 1)[1], [
        message_button("저장 예시", "저장 회의 메모: 예시입니다"),
        message_button("찾기 예시", "찾기 예시"),
        message_button("번역 예시", "번역 안녕하세요"),
    ])


def results_template(header, rows, numbered=False):
    # ListCard: 항목 최대 5개, 출처가 링크면 항목 선택과 버튼으로 연다.
    # numbered면 제목 앞에 항목 번호를 붙여 삭제 <번호>와 연결한다.
    items = []
    buttons = []
    for row in rows[:5]:
        source = row["source"] or "-"
        title = row["title"] or "제목 없음"
        if numbered:
            title = f"[{row['id']}] {title}"
        item = {"title": _truncate(title, 50),
                "description": _truncate(row["summary"] or source, 100)}
        if source.startswith(("http://", "https://")):
            item["link"] = {"web": source}
            if len(buttons) < 3:
                buttons.append(web_link_button(f"출처 {len(buttons) + 1} 열기", source))
        items.append(item)
    if not buttons:
        buttons = [message_button("도움말", "도움말")]
    return {"outputs": [{"listCard": {
        "header": {"title": _truncate(header, 50)},
        "items": items,
        "buttons": buttons[:3],
        "buttonLayout": "vertical",
    }}]}


class _TextExtractor(HTMLParser):
    # 제목과 본문 글자만 뽑는다. 스크립트·스타일은 버린다.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.body_parts = []
        self._in_title = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in ("p", "br", "li", "h1", "h2", "h3", "div"):
            self.body_parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.body_parts.append(data)


def extract_page(html_text):
    parser = _TextExtractor()
    try:
        parser.feed(html_text or "")
    except Exception as e:
        log("warn", "html parse failed", error=str(e)[:120])
    title = " ".join("".join(parser.title_parts).split())[:200]
    lines = [" ".join(line.split()) for line in "".join(parser.body_parts).splitlines()]
    body = "\n".join(line for line in lines if len(line) >= 2)
    return title, body[:20000]


def summarize(body, limit=300):
    # 추출식 요약: 본문 앞 문장들을 limit자까지 모은다.
    text = " ".join((body or "").split())
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=[.!?\u3002])\s+", text)
    picked = ""
    for sentence in sentences:
        if picked and len(picked) + len(sentence) + 1 > limit:
            break
        picked = f"{picked} {sentence}".strip()
        if len(picked) >= limit:
            break
    return (picked or text[:limit])[:limit]


def _is_public_host(hostname):
    # 내부 주소로 향하는 링크 저장을 막는다.
    if not hostname or hostname.lower() in ("localhost",):
        return False
    try:
        return ipaddress.ip_address(hostname).is_global
    except ValueError:
        return True


def fetch_page(url, timeout=8):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not _is_public_host(parsed.hostname):
        raise ValueError("unsupported url")
    req = urllib.request.Request(url, headers={"User-Agent": "silent-kakao-bot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        raw = res.read(1_000_000)
        charset = res.headers.get_content_charset() or "utf-8"
    return extract_page(raw.decode(charset, "replace"))


class KnowledgeStore:
    # 방별 지식베이스. Oracle 워커 로컬 SQLite 파일 하나를 쓴다.
    def __init__(self, path):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS knowledge ("
            "id INTEGER PRIMARY KEY, group_key TEXT NOT NULL, title TEXT, "
            "summary TEXT, body TEXT, source TEXT, created_at TEXT)")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_knowledge_group ON knowledge(group_key)")
        self._conn.commit()

    def add(self, group_key, title, summary, body, source):
        cur = self._conn.execute(
            "INSERT INTO knowledge (group_key, title, summary, body, source, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (group_key or "unknown", title, summary, body, source,
             datetime.now(timezone.utc).isoformat()))
        self._conn.commit()
        return cur.lastrowid

    def search(self, group_key, query, limit=3):
        terms = [t for t in re.split(r"\s+", (query or "").strip()) if len(t) >= 2]
        if not terms:
            terms = [(query or "").strip()]
        rows = self._conn.execute(
            "SELECT * FROM knowledge WHERE group_key = ? ORDER BY id DESC LIMIT 200",
            (group_key or "unknown",)).fetchall()
        scored = []
        for row in rows:
            haystack = f"{row['title'] or ''} {row['summary'] or ''} {row['body'] or ''}".lower()
            score = sum(haystack.count(term.lower()) for term in terms)
            if score:
                scored.append((score, row))
        scored.sort(key=lambda item: (-item[0], -item[1]["id"]))
        return [row for _, row in scored[:limit]]

    def delete(self, group_key, item_id):
        # 같은 방 항목만 지운다. 지운 행을 돌려주고 없으면 None.
        row = self._conn.execute(
            "SELECT * FROM knowledge WHERE group_key = ? AND id = ?",
            (group_key or "unknown", item_id)).fetchone()
        if row is None:
            return None
        self._conn.execute(
            "DELETE FROM knowledge WHERE group_key = ? AND id = ?",
            (group_key or "unknown", item_id))
        self._conn.commit()
        return row


def parse_command(content):
    # 멘션 뒤 문장을 명령과 인자로 나눈다. 빈 호출은 도움말로 본다.
    text = (content or "").strip()
    # 카드 버튼 발화에 봇 멘션이 붙어 오면 떼고 명령으로 본다.
    text = re.sub(r"^@silent\s+", "", text)
    if not text:
        return "도움말", ""
    parts = text.split(None, 1)
    return parts[0], parts[1].strip() if len(parts) > 1 else ""


def hash_prefix(value):
    # 감사 로그용 식별자 축약. 원본 키는 남기지 않는다.
    if not value:
        return "none"
    return hashlib.sha256(str(value).encode()).hexdigest()[:8]


def log(level, msg, **fields):
    # logfmt 한 줄. 값에 공백이 있으면 따옴표로 감싼다.
    parts = [f"time={datetime.now(timezone.utc).isoformat()}", f"level={level}", f"msg={json.dumps(msg, ensure_ascii=False)}"]
    for key, value in fields.items():
        text = str(value)
        parts.append(f"{key}={json.dumps(text, ensure_ascii=False) if ' ' in text else text}")
    line = " ".join(parts)
    print(line, flush=True)
    log_file = os.environ.get("LOG_FILE")
    if log_file:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def retention_cutoff(now, days):
    # 보관 기간 경계. 이 시각보다 오래된 것만 지우고 경계와 같은 것은 남긴다.
    return now - timedelta(days=days)


def prune_log_lines(lines, cutoff):
    # logfmt 첫 필드 time=ISO8601 기준으로 cutoff보다 오래된 줄만 버린다.
    # 시각을 읽을 수 없는 줄은 임의로 지우지 않고 남긴다.
    kept = []
    removed = 0
    for line in lines:
        stamp = line.split(" ", 1)[0]
        try:
            when = datetime.fromisoformat(stamp.removeprefix("time=").replace("Z", "+00:00"))
        except ValueError:
            kept.append(line)
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when < cutoff:
            removed += 1
        else:
            kept.append(line)
    return kept, removed


def supabase_headers(key):
    headers = {"apikey": key, "Content-Type": "application/json"}
    # 새 형식 키(sb_secret_...)는 JWT가 아니라 Bearer 병용 시 거부될 수 있다.
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def http_json(method, url, headers, body=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            text = res.read().decode("utf-8", "replace")
            return res.status, json.loads(text) if text else None, text
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(text) if text else None
        except json.JSONDecodeError:
            parsed = None
        return e.code, parsed, text


class Worker:
    def __init__(self, env):
        self.supabase_url = env["SUPABASE_URL"].rstrip("/")
        self.service_key = env["SUPABASE_SERVICE_ROLE_KEY"]
        self.bot_token = env["KAKAO_BOT_TOKEN"]
        self.poll_seconds = float(env.get("POLL_SECONDS", "2"))
        # 소유자 botUserKey. 비어 있으면 실행 계열을 전부 거부한다.
        self.owner_bot_user_key = (env.get("OWNER_BOT_USER_KEY") or "").strip()
        self.rate_limit_per_minute = int(env.get("RATE_LIMIT_PER_MINUTE", "10"))
        self._call_times = defaultdict(deque)
        self._now = time.monotonic
        self.store = KnowledgeStore(env.get("KNOWLEDGE_DB") or "knowledge.db")
        self.azure_key = (env.get("AZURE_TRANSLATOR_API_KEY") or "").strip()
        self.azure_region = (env.get("AZURE_TRANSLATOR_REGION") or "koreacentral").strip()
        # 보관·삭제 정책: 큐 이벤트 30일, 감사 로그 90일. 환경변수로 조정한다.
        self.event_retention_days = int(env.get("EVENT_RETENTION_DAYS", "30"))
        self.log_retention_days = int(env.get("LOG_RETENTION_DAYS", "90"))
        self.cleanup_interval_seconds = float(env.get("CLEANUP_INTERVAL_SECONDS", "3600"))
        self.log_file = env.get("LOG_FILE") or ""

    def check_rate_limit(self, bot_user_key):
        # 사용자별 분당 호출 제한. 허용하면 True, 초과하면 False.
        now = self._now()
        times = self._call_times[bot_user_key or "unknown"]
        while times and now - times[0] >= 60:
            times.popleft()
        if len(times) >= self.rate_limit_per_minute:
            return False
        times.append(now)
        return True

    def cmd_save(self, argument, bot_group_key):
        if not argument:
            return "사용법: 저장 <링크 또는 메모>", "save_usage"
        match = URL_RE.search(argument)
        if match:
            url = match.group(0).rstrip(").,]")
            try:
                title, body = fetch_page(url)
            except Exception as e:
                log("warn", "fetch page failed", error=str(e)[:120])
                title, body = "", ""
            title = title or url
            summary = summarize(body) or "본문을 가져오지 못해 링크만 저장했습니다."
            self.store.add(bot_group_key, title, summary, body, url)
            return text_card(f"저장했습니다: {title}", f"{summary}\n출처: {url}", [
                web_link_button("출처 열기", url),
                message_button("찾기 예시", f"찾기 {_truncate(title, 20)}"),
            ]), "saved_link"
        title = argument.splitlines()[0][:80]
        self.store.add(bot_group_key, title, summarize(argument), argument, "메모")
        return text_card("메모를 저장했습니다", title, [
            message_button("찾기 예시", f"찾기 {_truncate(title, 20)}"),
            message_button("도움말", "도움말"),
        ]), "saved_memo"

    def cmd_search(self, argument, bot_group_key):
        if not argument:
            return "사용법: 찾기 <검색어>", "search_usage"
        rows = self.store.search(bot_group_key, argument, limit=3)
        if not rows:
            return f"'{argument}'에 맞는 저장 내용이 없습니다.", "search_empty"
        return results_template(
            f"'{argument}' 검색 결과 {len(rows)}건 (삭제는 삭제 <번호>)",
            rows, numbered=True), "search"

    def cmd_delete(self, argument, bot_group_key):
        if not argument:
            return "사용법: 삭제 <번호 또는 검색어>\n'찾기 <검색어>' 결과의 번호로 지울 수 있습니다.", "delete_usage"
        if argument.isdigit():
            row = self.store.delete(bot_group_key, int(argument))
            if row is None:
                return f"[{argument}] 항목이 이 방 지식베이스에 없습니다.", "delete_empty"
            return f"삭제했습니다: [{row['id']}] {row['title'] or '제목 없음'}", "deleted"
        rows = self.store.search(bot_group_key, argument, limit=5)
        if not rows:
            return f"'{argument}'에 맞는 저장 내용이 없어 지울 것이 없습니다.", "delete_empty"
        if len(rows) > 1:
            # 여러 건이 걸리면 임의로 지우지 않고 번호로 고르게 한다.
            return results_template(
                f"'{argument}' {len(rows)}건이 걸립니다. 삭제 <번호>로 골라 주세요",
                rows, numbered=True), "delete_ambiguous"
        row = self.store.delete(bot_group_key, rows[0]["id"])
        return f"삭제했습니다: [{row['id']}] {row['title'] or '제목 없음'}", "deleted"

    def cmd_question(self, argument, bot_group_key):
        if not argument:
            return "사용법: 질문 <질문>", "question_usage"
        rows = self.store.search(bot_group_key, argument, limit=3)
        if not rows:
            return "저장된 내용에서 근거를 찾지 못했습니다. 먼저 '저장 <링크 또는 메모>'로 넣어 주세요.", "question_empty"
        return results_template("저장된 내용을 근거로 답합니다", rows), "question"

    def cmd_translate(self, argument):
        if not argument:
            return "사용법: 번역 <문장>", "translate_usage"
        if not self.azure_key:
            return "번역 키가 아직 설정되지 않았습니다.", "translate_no_key"
        # 한글이 있으면 베트남어로, 없으면 한국어로 본다.
        target = "vi" if HANGUL_RE.search(argument) else "ko"
        query = urllib.parse.urlencode({"api-version": "3.0", "to": target})
        headers = {
            "Ocp-Apim-Subscription-Key": self.azure_key,
            "Ocp-Apim-Subscription-Region": self.azure_region,
            "Content-Type": "application/json",
        }
        status, parsed, text = http_json(
            "POST", f"{AZURE_TRANSLATOR_URL}?{query}", headers,
            [{"text": argument[:1000]}], timeout=10)
        if status != 200 or not parsed:
            log("warn", "translate failed", status=status, error=text[:120])
            return "번역에 실패했습니다. 잠시 뒤 다시 시도해 주세요.", "translate_failed"
        try:
            translated = parsed[0]["translations"][0]["text"]
            detected = parsed[0].get("detectedLanguage", {}).get("language", "")
        except (KeyError, IndexError, TypeError):
            return "번역 결과를 읽지 못했습니다.", "translate_bad_response"
        return f"[{detected}→{target}] {translated}", "translated"

    def route(self, content, bot_user_key, bot_group_key=None):
        # (답장 문장, 결과 이름)을 돌려준다.
        command, argument = parse_command(content)
        if command in EXEC_COMMANDS:
            if not self.owner_bot_user_key:
                log("warn", "exec command denied: owner not configured",
                    command=command, user_hash=hash_prefix(bot_user_key))
                return "실행 명령은 아직 사용할 수 없습니다.", "denied_no_owner"
            if bot_user_key != self.owner_bot_user_key:
                log("warn", "exec command denied: not owner",
                    command=command, user_hash=hash_prefix(bot_user_key))
                return "실행 명령은 소유자만 사용할 수 있습니다.", "denied_not_owner"
            return "아직 준비 중인 명령입니다.", "exec_not_implemented"
        if command == "도움말":
            return help_template(), "help"
        if command == "에코":
            if not argument:
                return "사용법: 에코 <문장>", "echo_usage"
            return argument, "echo"
        if command == "저장":
            return self.cmd_save(argument, bot_group_key)
        if command == "찾기":
            return self.cmd_search(argument, bot_group_key)
        if command == "삭제":
            return self.cmd_delete(argument, bot_group_key)
        if command == "질문":
            return self.cmd_question(argument, bot_group_key)
        if command == "번역":
            return self.cmd_translate(argument)
        return f"알 수 없는 명령입니다: {command}\n'도움말'을 입력하면 명령 목록을 볼 수 있습니다.", "unknown"

    def fetch_pending(self, limit=10):
        query = urllib.parse.urlencode({
            "status": "eq.pending",
            "order": "received_at.asc",
            "limit": str(limit),
            "select": "event_id,event_type,payload,attempts,received_at",
        })
        status, body, text = http_json(
            "GET", f"{self.supabase_url}/rest/v1/bot_events?{query}",
            supabase_headers(self.service_key))
        if status != 200:
            raise RuntimeError(f"fetch pending failed: {status} {text[:200]}")
        return body or []

    def update_event(self, event_id, fields):
        query = urllib.parse.urlencode({"event_id": f"eq.{event_id}"})
        headers = supabase_headers(self.service_key)
        headers["Prefer"] = "return=minimal"
        status, _, text = http_json(
            "PATCH", f"{self.supabase_url}/rest/v1/bot_events?{query}", headers, fields)
        if status not in (200, 204):
            raise RuntimeError(f"update event failed: {status} {text[:200]}")

    def send_reply(self, callback_token, content):
        # 답장은 simpleText 문자열이거나 outputs를 담은 템플릿 dict다.
        template = content if isinstance(content, dict) else {
            "outputs": [{"simpleText": {"text": content[:1000]}}]}
        body = {"skillResponse": {"version": "2.0", "template": template}}
        headers = {
            "Authorization": f"KakaoAK {self.bot_token}",
            "X-Bot-Callback-Token": callback_token,
            "Content-Type": "application/json",
        }
        status, parsed, text = http_json("POST", CALLBACK_URL, headers, body)
        if status != 200 or not parsed or parsed.get("errorCount", 1) != 0:
            raise RuntimeError(f"callback failed: {status} {text[:200]}")
        return parsed

    def process(self, row):
        event_id = row["event_id"]
        started = time.monotonic()
        command = "none"
        result = "error"
        bot_user_key = None
        bot_group_key = None
        try:
            if row["event_type"] != "MESSAGE_CREATE":
                self.update_event(event_id, {
                    "status": "done",
                    "processed_at": datetime.now(timezone.utc).isoformat(),
                })
                log("info", "skipped non-message event", event_id=event_id, event_type=row["event_type"])
                result = "skipped"
                return
            received = datetime.fromisoformat(row["received_at"].replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - received).total_seconds()
            if age > CALLBACK_TTL_SECONDS:
                self.update_event(event_id, {
                    "status": "failed",
                    "attempts": row.get("attempts", 0) + 1,
                    "last_error": "callback token expired",
                    "processed_at": datetime.now(timezone.utc).isoformat(),
                })
                log("warn", "expired event marked failed", event_id=event_id, age_seconds=int(age))
                result = "expired"
                return
            payload = row.get("payload") or {}
            # Cloudflare Worker는 body.d만 저장해 callbackToken이 최상위에 있다.
            data = payload.get("d") or payload
            callback_token = data.get("callbackToken")
            content = data.get("content") or ""
            bot_user_key = data.get("botUserKey")
            bot_group_key = data.get("botGroupKey")
            command, _ = parse_command(content)
            if not callback_token:
                raise RuntimeError("missing callbackToken")
            if not self.check_rate_limit(bot_user_key):
                reply = f"호출이 너무 잦습니다. 분당 {self.rate_limit_per_minute}회까지만 답합니다. 잠시 뒤 다시 불러 주세요."
                result = "rate_limited"
            else:
                reply, result = self.route(content, bot_user_key, bot_group_key)
            self.send_reply(callback_token, reply)
            self.update_event(event_id, {
                "status": "done",
                "processed_at": datetime.now(timezone.utc).isoformat(),
            })
            log("info", "reply sent", event_id=event_id, command=command, result=result)
        except Exception as e:
            result = "error"
            log("error", "process failed", event_id=event_id, error=str(e)[:200])
            try:
                self.update_event(event_id, {
                    "status": "failed",
                    "attempts": row.get("attempts", 0) + 1,
                    "last_error": str(e)[:500],
                    "processed_at": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as update_error:
                log("error", "mark failed also failed", event_id=event_id, error=str(update_error)[:200])
        finally:
            # 감사 로그: 명령·사용자/방 해시 앞부분·결과·소요 시간만 남긴다.
            log("info", "audit", event_id=event_id, command=command,
                user_hash=hash_prefix(bot_user_key), group_hash=hash_prefix(bot_group_key),
                result=result, elapsed_ms=int((time.monotonic() - started) * 1000))

    def cleanup(self, now=None):
        # 보관 기간이 지난 큐 이벤트와 워커 로그를 지운다. 실패해도 워커는 계속 돈다.
        now = now or datetime.now(timezone.utc)
        removed_events = 0
        removed_log_lines = 0
        cutoff = retention_cutoff(now, self.event_retention_days)
        query = urllib.parse.urlencode({"received_at": f"lt.{cutoff.isoformat()}"})
        headers = supabase_headers(self.service_key)
        headers["Prefer"] = "return=representation"
        status, body, text = http_json(
            "DELETE", f"{self.supabase_url}/rest/v1/bot_events?{query}", headers)
        if status not in (200, 204):
            raise RuntimeError(f"cleanup events failed: {status} {text[:200]}")
        removed_events = len(body) if isinstance(body, list) else 0
        if self.log_file and os.path.exists(self.log_file):
            with open(self.log_file, encoding="utf-8") as f:
                lines = f.readlines()
            kept, removed_log_lines = prune_log_lines(
                lines, retention_cutoff(now, self.log_retention_days))
            if removed_log_lines:
                tmp_path = self.log_file + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    f.writelines(kept)
                os.replace(tmp_path, self.log_file)
        log("info", "cleanup done", removed_events=removed_events,
            removed_log_lines=removed_log_lines,
            event_retention_days=self.event_retention_days,
            log_retention_days=self.log_retention_days)
        return removed_events, removed_log_lines

    def run_forever(self):
        log("info", "worker started", poll_seconds=self.poll_seconds,
            event_retention_days=self.event_retention_days,
            log_retention_days=self.log_retention_days,
            cleanup_interval_seconds=self.cleanup_interval_seconds)
        next_cleanup = 0.0
        while True:
            try:
                if time.monotonic() >= next_cleanup:
                    try:
                        self.cleanup()
                    except Exception as e:
                        log("error", "cleanup failed", error=str(e)[:200])
                    next_cleanup = time.monotonic() + self.cleanup_interval_seconds
                rows = self.fetch_pending()
                for row in rows:
                    self.process(row)
                if not rows:
                    time.sleep(self.poll_seconds)
            except Exception as e:
                log("error", "poll failed", error=str(e)[:200])
                time.sleep(max(self.poll_seconds, 5))


def main():
    missing = [k for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "KAKAO_BOT_TOKEN")
               if not os.environ.get(k)]
    if missing:
        log("error", "missing env", keys=",".join(missing))
        return 1
    Worker(os.environ).run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
