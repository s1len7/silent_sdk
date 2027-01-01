"""Discord REST 클라이언트(429·5xx 재시도, 첨부 multipart).

기존 discord/bridge.py에서 분리한 모듈이다.
"""

from __future__ import annotations

import json
import mimetypes
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import split_text  # noqa: E402

from bridge_config import (  # noqa: E402
    DEFAULT_API_BASE,
    MESSAGE_LIMIT,
    USER_AGENT,
    log_line,
)


class DiscordAPIError(Exception):
    """Discord REST 오류. 토큰은 담지 않는다."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"Discord API HTTP {status}: {detail}")
        self.status = status
        self.detail = detail


class DiscordRestClient:
    """봇 토큰 하나로 Discord REST를 호출한다. 429는 retry_after만큼 쉰다."""

    def __init__(
        self,
        token: str,
        *,
        api_base: str = DEFAULT_API_BASE,
        timeout_sec: int = 30,
        max_retries: int = 3,
        sleep=time.sleep,
    ):
        self.token = token
        self.api_base = api_base.rstrip("/")
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._sleep = sleep

    def _request_once(self, method: str, path: str, *, body=None, raw_body=None, content_type=None):
        data = raw_body
        headers = {
            "Authorization": f"Bot {self.token}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(
            f"{self.api_base}{path}", data=data, headers=headers, method=method
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}

    def request(
        self, method: str, path: str, *, body=None, raw_body=None, content_type=None,
        max_retries: int | None = None,
    ):
        """429·5xx·네트워크 오류는 제한 횟수만큼 재시도하고, 그 밖의 오류는 올린다."""
        retries = self.max_retries if max_retries is None else max_retries
        attempt = 0
        while True:
            attempt += 1
            try:
                return self._request_once(
                    method, path, body=body, raw_body=raw_body, content_type=content_type
                )
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace").strip()
                except OSError:  # 오류 본문을 못 읽어도 상태 코드로 처리한다
                    pass
                if exc.code == 429 and attempt <= retries:
                    wait = self._retry_after(detail, exc.headers)
                    log_line(f"rate limited on {method} {path}, waiting {wait:.2f}s")
                    self._sleep(wait)
                    continue
                if exc.code >= 500 and attempt <= retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise DiscordAPIError(exc.code, detail[:300] or str(exc.reason)) from exc
            except (urllib.error.URLError, OSError):
                if attempt <= retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise

    @staticmethod
    def _retry_after(detail: str, headers) -> float:
        try:
            value = float(json.loads(detail).get("retry_after"))
            if value >= 0:
                return min(value, 60.0)
        except (ValueError, TypeError, AttributeError):  # JSON 본문이 아니면 Retry-After 헤더로 넘어간다
            pass
        try:
            return min(60.0, max(0.0, float(headers.get("Retry-After"))))
        except (TypeError, ValueError, AttributeError):
            return 1.0

    def get_my_roles(self, guild_id: str, my_id: str) -> list[str]:
        """이 서버에서 내 봇 계정이 가진 역할 ID 목록을 가져온다."""
        _, data = self.request("GET", f"/guilds/{guild_id}/members/{my_id}")
        return [str(role_id) for role_id in (data.get("roles") or [])]

    def get_guild_channels(self, guild_id: str) -> list[dict]:
        _, data = self.request("GET", f"/guilds/{guild_id}/channels")
        return data if isinstance(data, list) else []

    def get_channel_messages(
        self, channel_id: str, limit: int = 50,
        after: str | None = None, before: str | None = None,
    ) -> list[dict]:
        query = f"limit={limit}"
        if after:
            query += f"&after={after}"
        elif before:
            query += f"&before={before}"
        _, data = self.request("GET", f"/channels/{channel_id}/messages?{query}")
        return data if isinstance(data, list) else []

    def get_gateway_bot(self) -> dict:
        _, data = self.request("GET", "/gateway/bot")
        return data

    def send_typing(self, channel_id: str) -> None:
        # 타이핑 표시는 재시도 없이 한 번만 보내고 실패하면 버린다
        self.request("POST", f"/channels/{channel_id}/typing", body={}, max_retries=0)

    def interaction_callback(self, interaction_id: str, token: str, content: str) -> None:
        """버튼 클릭에 임시 메시지로 답한다."""
        self.request(
            "POST",
            f"/interactions/{interaction_id}/{token}/callback",
            body={"type": 4, "data": {"content": content, "flags": 64}},
        )

    def interaction_update_components(
        self, interaction_id: str, token: str, components: list[dict]
    ) -> None:
        """원본 메시지의 버튼 컴포넌트를 갱신(비활성화 등)한다."""
        self.request(
            "POST",
            f"/interactions/{interaction_id}/{token}/callback",
            body={"type": 7, "data": {"components": components}},
        )

    def send_message(
        self,
        channel_id: str,
        content: str,
        *,
        reply_to: str | None = None,
        attachment_path: Path | None = None,
        reply_ping: bool = True,
        components: list[dict] | None = None,
    ) -> list[dict]:
        """2,000자 단위로 나눠 보내고 보낸 메시지 목록을 반환한다.

        첫 조각만 답글 참조를 달고, 첨부는 마지막 조각에 붙인다.
        @everyone·역할 멘션은 막고 사용자·봇 멘션만 허용한다.
        """
        chunks = split_text(content, MESSAGE_LIMIT)
        if not chunks and attachment_path is None:
            chunks = ["(empty reply)"]
        if not chunks:
            chunks = [""]
        sent: list[dict] = []
        for index, chunk in enumerate(chunks):
            payload: dict = {
                "content": chunk,
                "allowed_mentions": {"parse": ["users"], "replied_user": reply_ping},
                # 재시도해도 같은 조각이 두 번 게시되지 않게 멱등 키를 단다
                "nonce": uuid.uuid4().hex[:25],
                "enforce_nonce": True,
            }
            if index == 0 and reply_to:
                payload["message_reference"] = {
                    "message_id": reply_to,
                    "fail_if_not_exists": False,
                }
            if components and index == len(chunks) - 1:
                payload["components"] = components
            attach = attachment_path if index == len(chunks) - 1 else None
            try:
                if attach is not None:
                    _, data = self._send_with_attachment(channel_id, payload, attach)
                else:
                    _, data = self.request(
                        "POST", f"/channels/{channel_id}/messages", body=payload
                    )
            except Exception:
                log_line(
                    f"send failed at chunk {index + 1}/{len(chunks)} channel={channel_id}",
                    stream=sys.stderr,
                )
                raise
            sent.append(data)
        return sent

    def _send_with_attachment(self, channel_id: str, payload: dict, path: Path):
        boundary = f"silent-sdk-{uuid.uuid4().hex}"
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        file_bytes = path.read_bytes()
        parts = [
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="payload_json"\r\n',
            b"Content-Type: application/json\r\n\r\n",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            b"\r\n",
            f"--{boundary}\r\n".encode(),
            (
                'Content-Disposition: form-data; name="files[0]"; '
                f'filename="{path.name.replace(chr(34), chr(39))}"\r\n'
            ).encode("utf-8"),
            f"Content-Type: {mime}\r\n\r\n".encode(),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        return self.request(
            "POST",
            f"/channels/{channel_id}/messages",
            raw_body=b"".join(parts),
            content_type=f"multipart/form-data; boundary={boundary}",
        )
