"""세션 저장소와 메시지·이미지 텍스트 변환.

기존 middleware.py에서 분리한 모듈이다.
"""

import base64
import hashlib
import json
import threading
import urllib.request
import uuid
from pathlib import Path


class SessionStore:
    """직전 이력 전체 해시가 일치하는 CLI 세션만 재사용한다.

    Hermes는 세션 식별자를 보내지 않고 전체 이력만 보낸다. 답이 끝나면
    요청 이력에 답을 붙인 해시를 세션에 기록하고, 다음 요청은 마지막
    사용자 메시지를 뺀 이력 해시가 정확히 하나의 세션과 일치할 때만
    그 세션을 이어받는다. 첫 턴(assistant 메시지 없음)은 항상 새
    세션이므로 첫 메시지가 같은 서로 다른 대화가 섞이지 않는다.
    클라이언트가 이력을 자르거나 편집하면 일치하지 않아 새 세션이
    되는 안전한 실패로 끝난다.
    """

    MAX_ENTRIES = 64

    def __init__(self):
        self._entries = []  # {model, session_id, history_hash}
        self._lock = threading.Lock()

    @staticmethod
    def _history_hash(model, messages):
        canonical = json.dumps(
            [{"role": m["role"], "content": m["content"]} for m in messages],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(f"{model}\n{canonical}".encode("utf-8")).hexdigest()

    def lookup(self, request):
        if not any(m["role"] == "assistant" for m in request.messages):
            return None
        prefix_hash = self._history_hash(request.model, request.messages[:-1])
        with self._lock:
            matches = [
                e for e in self._entries
                if e["model"] == request.model and e["history_hash"] == prefix_hash
            ]
            if len(matches) != 1:
                return None
            return matches[0]["session_id"]

    def save(self, request, session_id, answer):
        if not session_id:
            return
        history = list(request.messages) + [{"role": "assistant", "content": answer}]
        entry = {
            "model": request.model,
            "session_id": session_id,
            "history_hash": self._history_hash(request.model, history),
        }
        with self._lock:
            self._entries = [
                e for e in self._entries
                if not (e["model"] == request.model and e["session_id"] == session_id)
            ]
            self._entries.append(entry)
            del self._entries[:-self.MAX_ENTRIES]

    def clear(self, request):
        if not any(m["role"] == "assistant" for m in request.messages):
            return
        prefix_hash = self._history_hash(request.model, request.messages[:-1])
        with self._lock:
            self._entries = [
                e for e in self._entries
                if not (e["model"] == request.model and e["history_hash"] == prefix_hash)
            ]


def _describe_image(path, data):
    """Describe an image via the local headless-duckapi vision model, cached by hash."""
    import hashlib
    digest = hashlib.sha256(data).hexdigest()
    cache = path.parent / f"{digest}.txt"
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    ext = path.suffix.lstrip(".").replace("jpg", "jpeg")
    payload = {
        "model": "gpt-6-luna",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "이 이미지를 자세히 설명하세요. 보이는 텍스트는 그대로 옮기세요."},
            {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64," + base64.b64encode(data).decode()}},
        ]}],
    }
    try:
        request = urllib.request.Request(
            "http://127.0.0.1:14675/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            text = json.load(response)["choices"][0]["message"]["content"].strip()[:2000]
    except Exception:
        return ""
    if text:
        cache.write_text(text, encoding="utf-8")
    return text

def _cleanup_old_images(directory, max_age_seconds=7 * 24 * 3600):
    import time as _time
    cutoff = _time.time() - max_age_seconds
    try:
        for old in directory.iterdir():
            try:
                if old.is_file() and old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _image_part_text(part):
    """Turn an image content part into a local file path line for CLI agents.

    CLI agents cannot receive image parts, so a data URI is saved to a temp
    file and its path is handed over; the agent reads it with its file tools.
    """
    url = ""
    if isinstance(part, dict):
        image_url = part.get("image_url")
        if isinstance(image_url, dict):
            url = str(image_url.get("url", ""))
        elif isinstance(image_url, str):
            url = image_url
        elif part.get("type") == "image":
            url = str(part.get("url", ""))
    if not url:
        return ""
    if url.startswith("data:"):
        header, _, payload = url.partition(",")
        extension = ".png"
        for mime, ext in (("image/jpeg", ".jpg"), ("image/gif", ".gif"), ("image/webp", ".webp")):
            if mime in header:
                extension = ext
        try:
            data = base64.b64decode(payload)
        except Exception:
            return "[첨부 이미지: 디코딩 실패]"
        directory = Path(__file__).resolve().parents[3] / "tmp" / "agent-bridge-images"
        directory.mkdir(parents=True, exist_ok=True)
        _cleanup_old_images(directory)
        path = directory / f"{uuid.uuid4().hex}{extension}"
        path.write_bytes(data)
        description = _describe_image(path, data)
        if description:
            return f"[이미지 내용 설명]\n{description}"
        return f"[첨부 이미지 파일: {path} - 이 파일을 열어 읽으세요]"
    return f"[첨부 이미지: {url}]"


def _content_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        lines = []
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                lines.append(str(part.get("text", "")))
            elif part.get("type") in ("image_url", "image"):
                lines.append(_image_part_text(part))
        return "\n".join(line for line in lines if line)
    return ""

def _latest_user_text(messages):
    for m in reversed(messages):
        if m["role"] == "user":
            content = m.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return _content_text(content)
    if messages:
        content = messages[-1].get("content")
        return content if isinstance(content, str) else ""
    return ""


def _find_session_id(events):
    for event in events:
        if not isinstance(event, dict):
            continue
        for field in ("sessionID", "sessionId", "session_id"):
            value = event.get(field)
            if isinstance(value, str) and value:
                return value
    return None
