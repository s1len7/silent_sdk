# 공용 코어 네트워크 연결 — 폰 페어링 주소(Tailscale·LAN)와 agent-bridge 채팅 HTTP 호출.
# Python standard library only. core.py가 모든 공개 이름을 재수출한다.
import json
import os
import subprocess
import urllib.error
import urllib.request


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def get_pair_urls(port=8777, token=None, tailscale_ip=None, lan_ip=None):
    """Return Tailscale/LAN pairing URLs for opening the mobile web UI from a phone."""
    import socket
    from urllib.parse import quote

    urls = []
    seen = set()
    suffix = f"/?t={quote(token, safe='')}" if token else "/"

    ts_ip = tailscale_ip
    if ts_ip is None:
        exe = shutil.which("tailscale") if "shutil" in globals() else None
        if exe is None:
            import shutil as _sh
            exe = _sh.which("tailscale")
        if exe:
            try:
                kwargs = {"capture_output": True, "text": True, "timeout": 3}
                if os.name == "nt":
                    kwargs["creationflags"] = 0x08000000
                res = subprocess.run([exe, "ip", "-4"], **kwargs)
                if res.returncode == 0:
                    first = (res.stdout or "").strip().splitlines()
                    if first:
                        ts_ip = first[0].strip()
            except Exception:
                ts_ip = None

    if ts_ip and ts_ip not in seen:
        seen.add(ts_ip)
        urls.append({"kind": "tailscale", "ip": ts_ip, "url": f"http://{ts_ip}:{int(port)}{suffix}"})

    l_ip = lan_ip
    if l_ip is None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("10.255.255.255", 1))
            l_ip = sock.getsockname()[0]
        except Exception:
            l_ip = None
        finally:
            sock.close()

    if l_ip and l_ip not in seen and not l_ip.startswith("127."):
        seen.add(l_ip)
        urls.append({"kind": "lan", "ip": l_ip, "url": f"http://{l_ip}:{int(port)}{suffix}"})

    return urls


DEFAULT_AGENT_CHAT_MODEL = "agent-bridge.local/junie-lite"


def load_agent_bridge_target(base_dir=None):
    """Return (chat_url, token, default_model) for the local agent-bridge.

    Token priority matches agent-bridge/middleware.py and remote-mcp/hermes_session.py:
    AGENT_BRIDGE_TOKEN env, agent-bridge/secrets.local.json token, then config.json token.
    """
    bridge_dir = os.path.join(os.path.abspath(base_dir or _core().HERE), "agent-bridge")
    config_path = os.path.join(bridge_dir, "config.json")
    with open(config_path, encoding="utf-8-sig") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError("agent-bridge config.json must be a JSON object")
    try:
        port = int(raw.get("port") or 0)
    except (TypeError, ValueError):
        port = 0
    if not port:
        raise RuntimeError("agent-bridge port is not set in config.json")
    token = os.environ.get("AGENT_BRIDGE_TOKEN", "").strip()
    if not token:
        secrets_path = os.path.join(bridge_dir, "secrets.local.json")
        if os.path.isfile(secrets_path):
            with open(secrets_path, encoding="utf-8-sig") as fh:
                secrets = json.load(fh)
            if isinstance(secrets, dict):
                token = str(secrets.get("token") or "").strip()
    if not token:
        token = str(raw.get("token") or "").strip()
    if not token:
        raise RuntimeError("agent-bridge token is not available")
    default_model = str(raw.get("default_model") or "").strip() or DEFAULT_AGENT_CHAT_MODEL
    return f"http://127.0.0.1:{port}/v1/chat/completions", token, default_model


def send_agent_chat(message, model=None, base_dir=None, timeout=180):
    """Send one chat message to agent-bridge and return {'reply', 'model'}.

    HTTP and network errors propagate unchanged so callers can show the cause.
    """
    text = str(message or "").strip()
    if not text:
        raise ValueError("empty message")
    url, token, default_model = load_agent_bridge_target(base_dir=base_dir)
    used_model = str(model or default_model)
    body = json.dumps(
        {
            "model": used_model,
            "messages": [{"role": "user", "content": text}],
            "stream": False,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    reply = data["choices"][0]["message"]["content"]
    return {"reply": reply, "model": used_model}
