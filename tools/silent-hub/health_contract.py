"""silent-hub HTTP 서비스의 /health 공통 5필드 기준 계약.

정본 문서: config/health-schema.md
기준 필드: ok, service, version, uptime_s, degraded
서비스별 추가 필드는 그대로 유지한다(하위 호환). 기존 클라이언트가 읽던
필드를 빼지 않는다. Python 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import time

BASELINE_FIELDS = ("ok", "service", "version", "uptime_s", "degraded")


def uptime_seconds(started_at, now=None):
    """time.monotonic() 시작 시각부터 지난 정수 초(음수는 0)."""
    current = time.monotonic() if now is None else now
    return max(0, int(current - started_at))


def build_health(service, *, version="unknown", started_at=None, ok=True, degraded=None, extra=None):
    """기준 5필드 payload를 만들고 서비스별 추가 필드(extra)를 보존한다.

    기준 필드는 extra에 같은 이름이 있어도 계약대로 덮어쓴다.
    """
    payload = dict(extra or {})
    payload.update({
        "ok": bool(ok),
        "service": str(service),
        "version": str(version or "unknown"),
        "uptime_s": uptime_seconds(started_at) if started_at is not None else 0,
        "degraded": [str(item) for item in (degraded or [])],
    })
    return payload


def validate_health_payload(payload):
    """기준 5필드 계약 위반 목록을 돌려준다(위반 없으면 빈 목록)."""
    errors = []
    if not isinstance(payload, dict):
        return ["payload must be a JSON object"]
    for name in BASELINE_FIELDS:
        if name not in payload:
            errors.append(f"missing baseline field: {name}")
    if "ok" in payload and not isinstance(payload["ok"], bool):
        errors.append("ok must be a boolean")
    if "service" in payload and (not isinstance(payload["service"], str) or not payload["service"].strip()):
        errors.append("service must be a non-empty string")
    if "version" in payload and (not isinstance(payload["version"], str) or not payload["version"].strip()):
        errors.append("version must be a non-empty string")
    uptime = payload.get("uptime_s")
    if "uptime_s" in payload and (
        isinstance(uptime, bool) or not isinstance(uptime, int) or uptime < 0
    ):
        errors.append("uptime_s must be a non-negative integer")
    degraded = payload.get("degraded")
    if "degraded" in payload and (
        not isinstance(degraded, list) or not all(isinstance(item, str) for item in degraded)
    ):
        errors.append("degraded must be an array of strings")
    return errors
