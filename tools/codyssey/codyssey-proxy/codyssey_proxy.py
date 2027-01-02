"""Unified proxy: Anthropic (Claude Code) + OpenAI compatible endpoints -> Codyssey gateway."""

import json
import logging
import os
import sys
import urllib.request

logger = logging.getLogger(__name__)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# Load .env before validating and selecting the gateway key.
try:
    from dotenv import load_dotenv

    load_dotenv(dotenv_path=os.path.join(os.getcwd(), ".env"))
except ImportError:  # python-dotenv가 없으면 환경변수만 사용한다.
    pass

raw_base = os.environ.get("CODYSSEY_BASE_URL", "https://copa.codyssey.kr")
GATEWAY = raw_base.strip().rstrip("/")
if not GATEWAY.endswith("/v1"):
    GATEWAY += "/v1"

API_KEY = (os.environ.get("CODYSSEY_OPENAI_API_KEY") or "").strip()


def _key_valid(key):
    if not key:
        return False
    try:
        request = urllib.request.Request(
            f"{GATEWAY}/models",
            headers={"Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status == 200
    except Exception as exc:
        logger.warning("Codyssey gateway key validation failed: %s: %s", type(exc).__name__, exc)
        return False


# claude-code-proxy reads these values when it is imported. They are internal
# compatibility variables, not user-facing configuration keys.
os.environ["OPENAI_API_KEY"] = API_KEY
os.environ["OPENAI_API_BASE"] = GATEWAY

import httpx
from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from server.fastapi import app


def _headers():
    return {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}


@app.get("/v1/models")
async def list_models():
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            f"{GATEWAY}/models", headers={"Authorization": f"Bearer {API_KEY}"}
        )
    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type="application/json",
    )


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body = await request.body()
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception as exc:
        logger.warning("chat completions body parse failed; forwarding with defaults: %s", exc)
        payload = {}
    stream = bool(payload.get("stream", False))

    if not stream:
        async with httpx.AsyncClient(timeout=300) as client:
            response = await client.post(
                f"{GATEWAY}/chat/completions", content=body, headers=_headers()
            )
        return Response(
            content=response.content,
            status_code=response.status_code,
            media_type="application/json",
        )

    async def generate():
        async with httpx.AsyncClient(timeout=300) as client:
            async with client.stream(
                "POST", f"{GATEWAY}/chat/completions", content=body, headers=_headers()
            ) as response:
                async for chunk in response.aiter_bytes():
                    yield chunk

    return StreamingResponse(generate(), media_type="text/event-stream")


def run():
    import uvicorn

    if not _key_valid(API_KEY):
        raise RuntimeError("No valid Codyssey OpenAI-compatible API key found")

    host = os.environ.get("PROXY_HOST", "localhost")
    port = int(os.environ.get("PROXY_PORT", "8082"))
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    run()
