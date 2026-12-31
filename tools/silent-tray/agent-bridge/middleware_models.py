"""모델 목록과 동적 모델 ID·인증 상태 해석.

기존 middleware.py에서 분리한 모듈이다.
"""

import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from middleware_config import FREEBUFF_DEFAULT_MODEL, facade_attribute


_MODEL_SOURCE_CACHE = {}


def _cached_model(path, extract):
    """Cache only the extracted model string, never the source file contents."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    cached = _MODEL_SOURCE_CACHE.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    model = extract(text)
    _MODEL_SOURCE_CACHE[str(path)] = (mtime, model)
    return model


def _json_model(path, keys):
    def extract(text):
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return None
        for key in keys:
            if not isinstance(value, dict):
                return None
            value = value.get(key)
        return value if isinstance(value, str) and value.strip() else None

    return _cached_model(path, extract)


def _regex_model(path, pattern):
    def extract(text):
        match = re.search(pattern, text, re.M)
        return match.group(1).strip() if match else None

    return _cached_model(path, extract)


def _route_kind(route):
    """Identify the agent by adapter or command executable, not by its config alias."""
    if route.adapter in ("junie", "kilo", "freebuff"):
        return route.adapter
    for part in route.command or ():
        name = re.split(r"[\\/]", str(part))[-1].lower()
        if name.endswith(".exe"):
            name = name[:-4]
        if name in ("cline", "hermes", "opencode", "grok", "devin", "agy", "gemini"):
            return "antigravity" if name == "agy" else name
        if name == "kiro-cli":
            return "kiro"
        if False:
            return name
    return route.adapter


def _actual_model(alias, route):
    """Read the model the agent actually runs from its own config, never a copied label."""
    home = Path.home()
    local_app_data = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    readers = {
        "junie": lambda: _json_model(home / ".junie" / "config.json", ["model"]),
        "cline": lambda: _json_model(
            home / ".cline" / "data" / "settings" / "providers.json",
            ["providers", "cline", "settings", "model"],
        ),
        "opencode": lambda: _json_model(home / ".config" / "opencode" / "opencode.json", ["model"]),
        "kilo": lambda: _regex_model(
            home / ".config" / "kilo" / "kilo.jsonc", r'^\s{0,2}"model"\s*:\s*"([^"]+)"'
        ),
        "hermes": lambda: _regex_model(
            local_app_data / "hermes" / "config.yaml",
            r'^model:\s*\n(?:[ \t]+[^\n]*\n)*?[ \t]+default:\s*"?([^"\n]+)',
        ),
    }
    kind = _route_kind(route)
    if kind in readers:
        model = readers[kind]()
        if model:
            return model
    if route.model:
        return route.model
    if route.adapter == "freebuff":
        return FREEBUFF_DEFAULT_MODEL
    command = list(route.command or ())
    if "--agent" in command:
        index = command.index("--agent")
        if index + 1 < len(command):
            return command[index + 1]
    if "network" in command:
        index = command.index("network")
        if index + 1 < len(command) and "/" in command[index + 1]:
            return command[index + 1]
    return None


def _authenticated(route):
    """Credential-file presence only: True, False, or None when it cannot be judged."""
    home = Path.home()
    app_data = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    credential_files = {
        "grok": home / ".grok" / "auth.json",
        "gemini": home / ".gemini" / "oauth_creds.json",
        "antigravity": home / ".gemini" / "oauth_creds.json",
        "devin": app_data / "devin" / "credentials.toml",
    }
    kind = _route_kind(route)
    if kind in credential_files:
        return credential_files[kind].exists()
    if kind == "kiro":
        identities = home / ".kiro" / "identities"
        return identities.is_dir() and any(identities.iterdir())
    return None


_AUTH_VERIFY_CACHE = {}
_AUTH_VERIFY_TTL_SECONDS = 300


def _verify_credentials(route):
    """Run the agent's own auth check: True, False, or None when it cannot be judged.

    Cached for a few minutes so model listing does not spawn CLIs every call.
    """
    kind = _route_kind(route)
    commands = {
        "grok": (["about"], "User Email"),
        "devin": (["auth", "status"], "Logged in"),
        "kiro": (["whoami"], "Logged in"),
        "antigravity": (["usage"], None),
    }
    if kind not in commands or not route.command:
        return None
    cached = _AUTH_VERIFY_CACHE.get(kind)
    if cached and time.monotonic() - cached[0] < _AUTH_VERIFY_TTL_SECONDS:
        return cached[1]
    args, marker = commands[kind]
    executable = os.path.expandvars(str(route.command[0]))
    try:
        result = subprocess.run(
            [executable, *args],
            capture_output=True,
            timeout=15,
            stdin=subprocess.DEVNULL,
        )
        output = (result.stdout + result.stderr).decode("utf-8", "replace")
        valid = result.returncode == 0 and (marker is None or marker in output)
    except (OSError, subprocess.TimeoutExpired):
        valid = None
    _AUTH_VERIFY_CACHE[kind] = (time.monotonic(), valid)
    return valid


def _tag_from_model(alias, model):
    if not model:
        return ""
    name = model.strip()
    if name.startswith("mix."):
        name = name[len("mix."):]
    elif "/" in name:
        # Drop the provider segment, keep the rest: kilo-free/kilo-auto/free -> kilo-auto-free
        name = "-".join(part for part in name.split("/")[1:] if part)
    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", name.replace(":", "-").replace(".", "-")).strip("-")
    if tag.startswith(f"{alias}-"):
        tag = tag[len(alias) + 1:]
    return tag[:64] if tag != alias else ""


def format_model_id(config, alias, route):
    """Build dynamic OpenAI model ID from config prefix, alias, and the actual model tag."""
    if not config.model_id_prefix:
        return alias
    # No readable model source: say whether it is unauthenticated or just untagged.
    suffix = _tag_from_model(alias, _actual_model(alias, route))
    if not suffix:
        if _authenticated(route) is False:
            suffix = "unauthenticated"
        elif facade_attribute("_verify_credentials", _verify_credentials)(route) is False:
            suffix = "invalid-credentials"
        else:
            suffix = "untagged"
    base = f"{alias}-{suffix}"
    return f"{config.model_id_prefix}/{base}"


def resolve_model_alias(config, requested_id):
    """Resolve either a short alias or a formatted model_id_prefix ID to its config alias.

    Parsing only, no tag derivation: chat requests must not spawn auth checks.
    """
    if requested_id in config.models:
        return requested_id
    prefix = f"{config.model_id_prefix}/" if config.model_id_prefix else ""
    if prefix and requested_id.startswith(prefix):
        rest = requested_id[len(prefix):]
        for alias in sorted(config.models, key=len, reverse=True):
            if rest == alias or rest.startswith(f"{alias}-"):
                return alias
    return None


_SELECTABLE_CACHE = {}
_SELECTABLE_TTL_SECONDS = 300


def _selectable_free_models(alias, route):
    """Free models the agent itself lists as selectable, cached briefly.

    Only agents with a non-interactive model list are expanded; others keep
    their single current-model entry. Paid models are never listed.
    """
    import time as _time

    now = _time.time()
    cached = _SELECTABLE_CACHE.get(alias)
    if cached and now - cached[0] < _SELECTABLE_TTL_SECONDS:
        return cached[1]
    kind = _route_kind(route)
    models = []
    try:
        if kind in ("opencode", "kilo") and route.command:
            exe = os.path.expandvars(route.command[0])
            out = subprocess.run([exe, "models"], capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in out.stdout.splitlines():
                name = line.strip()
                if kind == "opencode" and name.startswith("opencode/") and (
                        name.endswith("-free") or name == "opencode/big-pickle"):
                    models.append(name)
                elif kind == "kilo" and name.startswith("kilo-free/"):
                    models.append(name)
        elif kind == "grok" and route.command:
            exe = os.path.expandvars(route.command[0])
            out = subprocess.run([exe, "models"], capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in out.stdout.splitlines():
                name = line.strip().lstrip("* ").split(" ")[0]
                if name.startswith("grok-"):
                    models.append(name)
        elif route.adapter == "openai_http" and route.bridge_url:
            base = route.bridge_url.rstrip("/")
            url = base + "/models" if base.endswith("/v1") else base + "/v1/models"
            with urllib.request.urlopen(url, timeout=10) as response:
                models = [m["id"] for m in json.load(response).get("data", []) if m.get("id")]
        elif kind == "junie":
            models = ["mix.lite"]
    except Exception:
        models = []
    _SELECTABLE_CACHE[alias] = (now, models)
    return models


def format_model_ids(config, alias, route):
    """One model ID per selectable free model, else the single current entry."""
    if not config.model_id_prefix:
        return [alias]
    models = facade_attribute("_selectable_free_models", _selectable_free_models)(alias, route)
    if not models:
        return [format_model_id(config, alias, route)]
    ids = []
    for model in models:
        tag = _tag_from_model(alias, model)
        if tag:
            ids.append(f"{config.model_id_prefix}/{alias}-{tag}")
    return ids or [format_model_id(config, alias, route)]


def resolve_model_request(config, requested_id):
    """Resolve a requested ID to (alias, selectable model or None)."""
    alias = resolve_model_alias(config, requested_id)
    if alias is None:
        return None, None
    prefix = f"{config.model_id_prefix}/" if config.model_id_prefix else ""
    if prefix and requested_id.startswith(prefix):
        rest = requested_id[len(prefix):]
        if rest.startswith(f"{alias}-"):
            suffix = rest[len(alias) + 1:]
            for model in facade_attribute("_selectable_free_models", _selectable_free_models)(alias, config.models[alias]):
                if _tag_from_model(alias, model) == suffix:
                    return alias, model
    return alias, None

def _model_response(config, adapters):
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": 0,
                "owned_by": config.model_id_prefix or "agent-bridge",
            }
            for alias, route in sorted(config.models.items())
            if route.enabled and route.adapter in adapters
            for model_id in format_model_ids(config, alias, route)
        ],
    }

