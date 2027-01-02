# 공용 코어 네트워크 연결 — 폰 페어링 주소(Tailscale·LAN)와 agent-bridge 채팅 HTTP 호출.
# Python standard library only. core.py가 모든 공개 이름을 재수출한다.
import json
import os
import re
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def get_pair_urls(port=None, token=None, tailscale_ip=None, lan_ip=None):
    """Return Tailscale/LAN pairing URLs for opening the mobile web UI from a phone."""
    import socket
    if port is None:
        import core as _c; port=_c.MONITOR_PORT
    from urllib.parse import quote

    urls = []
    seen = set()
    suffix = f"/?t={quote(token, safe='')}" if token else "/"

    ts_ip = tailscale_ip
    if ts_ip is None:
        exe = shutil.which("tailscale")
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
            except Exception:  # 선택적 tailscale 명령 실패·타임아웃은 Tailscale 주소 없음으로 폴백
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
        except Exception:  # 라우팅 없는 환경에서는 LAN 주소 없음으로 폴백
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


def _agent_bridge_config_meta(base_dir=None):
    """agent-bridge config.json에서 (model_id_prefix, 별칭 목록)만 읽는다. 실패 시 빈 값."""
    bridge_dir = os.path.join(os.path.abspath(base_dir or _core().HERE), "agent-bridge")
    try:
        with open(os.path.join(bridge_dir, "config.json"), encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):  # 모델 id 보정용 부가 정보라 설정을 못 읽으면 보정 없이 진행
        return "", []
    if not isinstance(raw, dict):
        return "", []
    prefix = str(raw.get("model_id_prefix") or "").strip().strip("/")
    models = raw.get("models")
    aliases = sorted(models.keys(), key=len, reverse=True) if isinstance(models, dict) else []
    return prefix, aliases


def _agent_model_alias(model_id, prefix, aliases):
    """model_id_prefix 형식 id(prefix/alias-tag)를 별칭으로 접는다(resolve_model_alias 규칙)."""
    text = str(model_id or "").strip()
    if not text:
        return ""
    if text in aliases:
        return text
    if prefix and text.startswith(prefix + "/"):
        rest = text[len(prefix) + 1:]
        for alias in aliases:
            if rest == alias or rest.startswith(alias + "-"):
                return alias
        return ""
    return text


def _agent_bridge_working_dirs(alias, base_dir=None, active_aliases=None):
    """agent-bridge config.json에서 별칭과 실행 가능한 직접 fallback route들의 working_directory 목록.

    bridge의 _complete_response와 같게 직접 fallback_models만 보고(재귀 없음),
    비활성·없는·디렉터리가 없는 fallback은 건너뛴다. active_aliases가 있으면
    /v1/models에 활성으로 노출된(=어댑터가 등록된) 별칭만 실행 가능한 fallback으로 본다.
    """
    bridge_dir = os.path.join(os.path.abspath(base_dir or _core().HERE), "agent-bridge")
    try:
        with open(os.path.join(bridge_dir, "config.json"), encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):  # 설정을 못 읽으면 작업 디렉터리 후보 없음으로 폴백
        return []
    models = raw.get("models") if isinstance(raw, dict) else None
    if not isinstance(models, dict):
        return []

    def resolve(value):
        if not isinstance(value, str) or not value.strip():
            return None
        expanded = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%",
                          lambda m: os.environ.get(m.group(1), m.group(0)), value)
        expanded = os.path.expandvars(os.path.expanduser(expanded))
        path = Path(expanded)
        if not path.is_absolute():
            path = Path(bridge_dir) / path
        return os.path.realpath(str(path))

    route = models.get(alias)
    if not isinstance(route, dict):
        return []
    out = []
    primary = resolve(route.get("working_directory"))
    if primary:
        out.append(primary)
    fallbacks = route.get("fallback_models")
    if isinstance(fallbacks, list):
        for fb_alias in fallbacks:
            if not isinstance(fb_alias, str) or fb_alias == alias:
                continue
            fb_route = models.get(fb_alias)
            if not isinstance(fb_route, dict) or fb_route.get("enabled") is not True:
                continue
            if active_aliases is not None and fb_alias not in active_aliases:
                continue
            resolved = resolve(fb_route.get("working_directory"))
            if resolved and os.path.isdir(resolved) and resolved not in out:
                out.append(resolved)
    return out


def agent_bridge_working_directory(alias, base_dir=None, active_aliases=None):
    """agent-bridge config.json에서 별칭의 유효 working_directory(realpath)를 읽는다. 없으면 None."""
    dirs = _agent_bridge_working_dirs(alias, base_dir=base_dir, active_aliases=active_aliases)
    return dirs[0] if dirs else None


def agent_bridge_working_directories(alias, base_dir=None, active_aliases=None):
    """별칭 route와 실행 가능한 직접 fallback_models route들의 유효 working_directory(realpath) 목록."""
    return _agent_bridge_working_dirs(alias, base_dir=base_dir, active_aliases=active_aliases)


def _agent_models_from_health(base_url, timeout, original):
    """차가운 /v1/models(모델 태그 탐색으로 지연)가 타임아웃되면 /health의 활성 별칭으로 대체한다."""
    try:
        request = urllib.request.Request(base_url + "/health", method="GET")
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            health = json.loads(resp.read().decode("utf-8"))
        models = health.get("models") if isinstance(health, dict) else None
        if not isinstance(models, dict):
            raise ValueError("agent-bridge health response is invalid")
        out = []
        for alias in sorted(models.keys()):
            info = models.get(alias)
            if (not isinstance(info, dict) or not info.get("enabled")
                    or not info.get("registered")):
                continue
            out.append({"alias": alias, "id": alias, "label": alias})
        return out
    except Exception as exc:
        raise original from exc


def list_agent_models(base_dir=None, timeout=3):
    """agent-bridge GET /v1/models의 활성 모델을 [{alias, id, label}]로 돌려준다.

    설정이 없거나 연결/인증이 실패하면 예외를 그대로 올린다(호출자가 브리지 없음으로 처리).
    model_id_prefix가 있으면 id(prefix/alias-tag)를 같은 별칭으로 접어 중복 별칭은 하나만 남긴다.
    차가운 모델 태그 탐색으로 /v1/models가 timeout을 넘기면 /health의 활성 별칭으로 대체한다.
    """
    chat_url, token, _default = load_agent_bridge_target(base_dir=base_dir)
    base_url = (chat_url.rsplit("/chat/completions", 1)[0]
                if chat_url.endswith("/chat/completions") else chat_url.rstrip("/"))
    request = urllib.request.Request(
        base_url + "/models",
        headers={"Authorization": "Bearer " + token},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (TimeoutError, socket.timeout) as exc:
        return _agent_models_from_health(base_url, timeout, exc)
    except urllib.error.URLError as exc:
        if isinstance(getattr(exc, "reason", None), (TimeoutError, socket.timeout)):
            return _agent_models_from_health(base_url, timeout, exc)
        raise
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("agent-bridge models response is invalid")
    prefix, aliases = _agent_bridge_config_meta(base_dir=base_dir)
    out = []
    seen = set()
    for item in items:
        model_id = str(item.get("id") or "").strip() if isinstance(item, dict) else ""
        if not model_id:
            continue
        alias = _agent_model_alias(model_id, prefix, aliases)
        if not alias or alias in seen:
            continue
        seen.add(alias)
        out.append({"alias": alias, "id": model_id, "label": alias})
    return out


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
