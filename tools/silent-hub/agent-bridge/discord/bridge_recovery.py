"""오프라인 사유 분류, quota 회복 시각 추정·표시.

기존 discord/bridge.py에서 분리한 모듈이다. 릴레이 실패를 짧은 reason 코드로
분류하고, 에러 본문이나 선언형 quota_reset 규칙으로 회복 예상시각을 계산한다.
"""

from __future__ import annotations

import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 공용 메시지 양식 모듈(tools/message-format)을 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "message-format"))
import message_format  # noqa: E402


def offline_reason_of(exc):
    """실패 예외를 짧은 reason 코드로 분류한다. 모르면 None."""
    text = str(exc)
    low = text.lower()
    if "quota" in low or "usage limit" in low or "limit exceeded" in low or "exceeded your" in low or "resource_exhausted" in low or "insufficient" in low and "credit" in low or "free-usage-exhausted" in low:
        return "quota"
    if "rate limit" in low or "too many requests" in low or "HTTP Error 429" in text:
        return "rate_limited"
    if "invalid_auth" in low or "unauthorized" in low or "HTTP Error 401" in text:
        return "auth"
    if isinstance(exc, TimeoutError) or "timed out" in low or "HTTP Error 504" in text:
        return "timeout"
    if "Connection refused" in text:
        return "conn_refused"
    if "HTTP Error 404" in text:
        return "http_404"
    if "HTTP Error 502" in text:
        return "http_502"
    if "HTTP Error 503" in text:
        return "http_503"
    if isinstance(exc, ConnectionError) or "urlopen error" in text:
        return "unreachable"
    return None


def offline_reply(exc, profile_name, model, message_id=None):
    """에이전트 미가동·지연 실패는 offline으로 답하되, 원인을 reason=으로 구분해 남긴다."""
    # 기존 문구(`relay error`, 본문 300자·말줄임 없음)를 그대로 유지한다.
    return message_format.format_error(
        exc,
        sender=profile_name,
        model=model,
        message_id=message_id if message_id else None,
        reason=offline_reason_of(exc),
        label="relay error",
        single_line=False,
        truncation_suffix="",
    )


KST = timezone(timedelta(hours=9))
_RETRY_AFTER_RE = re.compile(r"retry[-_\s]?after\s*[:=]\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_TRY_AGAIN_RE = re.compile(
    r"try again in\s+(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?",
    re.IGNORECASE,
)
_RESETS_AT_RE = re.compile(
    r"(?:access\s+)?resets?\s+at\s+([0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?:Z|[+-][0-9]{2}:?[0-9]{2})?)",
    re.IGNORECASE,
)


def parse_reset_from_error(exc_text: str, now: datetime) -> datetime | None:
    """에러 본문에서 Retry-After / Try again in / Resets at 시각을 파싱한다."""
    if not exc_text:
        return None
    m = _RETRY_AFTER_RE.search(exc_text)
    if m:
        seconds = float(m.group(1))
        if math.isfinite(seconds) and seconds > 0:
            return now.astimezone(timezone.utc) + timedelta(seconds=seconds)
    m = _TRY_AGAIN_RE.search(exc_text)
    if m and any(m.group(i) for i in range(1, 5)):
        days = int(m.group(1) or 0)
        hours = int(m.group(2) or 0)
        minutes = int(m.group(3) or 0)
        secs = int(m.group(4) or 0)
        delta = timedelta(days=days, hours=hours, minutes=minutes, seconds=secs)
        if delta.total_seconds() > 0:
            return now.astimezone(timezone.utc) + delta
    m = _RESETS_AT_RE.search(exc_text)
    if m:
        raw = m.group(1).strip().replace(" ", "T")
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc) if parsed > now.astimezone(timezone.utc) else None
    return None


def next_reset_from_rule(rule: str, now: datetime) -> datetime | None:
    """선언형 quota_reset 규칙으로 다음 회복 시각(UTC)을 계산한다."""
    raw = (rule or "").strip()
    if not raw:
        return None
    now_utc = now.astimezone(timezone.utc)
    if raw == "hourly":
        return now_utc.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if raw.startswith("monthly@"):
        try:
            day = max(1, min(28, int(raw.split("@", 1)[1].strip())))
        except ValueError:
            return None
        local = now_utc.astimezone(KST)
        candidate = local.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
        if candidate <= local:
            year = local.year + (1 if local.month == 12 else 0)
            month = 1 if local.month == 12 else local.month + 1
            candidate = candidate.replace(year=year, month=month)
        return candidate.astimezone(timezone.utc)
    if raw.startswith("daily@") or raw.startswith("weekly@"):
        # daily@HH:MM <시간대> / weekly@<요일> HH:MM <시간대> (요일은 mon..sun 소문자)
        weekly = raw.startswith("weekly@")
        spec = raw.split("@", 1)[1].strip()
        weekday = None
        if weekly:
            m = re.fullmatch(r"(mon|tue|wed|thu|fri|sat|sun)\s+(.+)", spec)
            if not m:
                return None
            weekday = ("mon", "tue", "wed", "thu", "fri", "sat", "sun").index(m.group(1))
            spec = m.group(2).strip()
        m = re.fullmatch(r"(\d{2}):(\d{2})([+-]\d{2}:\d{2})", spec)
        if m:
            hour, minute, offset_raw = int(m.group(1)), int(m.group(2)), m.group(3)
            sign = 1 if offset_raw[0] == "+" else -1
            oh, om = int(offset_raw[1:3]), int(offset_raw[4:6])
            if oh > 23 or om > 59:
                return None
            tz = timezone(sign * timedelta(hours=oh, minutes=om))
        else:
            m = re.fullmatch(r"(\d{2}):(\d{2})\s+(.+)", spec)
            if not m:
                return None
            hour, minute, tz_name = int(m.group(1)), int(m.group(2)), m.group(3).strip()
            try:
                tz = ZoneInfo(tz_name)
            except (ZoneInfoNotFoundError, ValueError):
                return None
        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None
        local = now_utc.astimezone(tz)
        if weekly:
            # DST 반복 시간대에서 fold가 뒤집히지 않게 날짜로 재구성하고 UTC로 비교한다.
            target = local.date() + timedelta(days=(weekday - local.weekday()) % 7)
            for _ in range(2):
                candidate = datetime(target.year, target.month, target.day, hour, minute, tzinfo=tz)
                # DST 반복 시간대의 두 번째 같은 시각도 후보로 본다.
                for cand in (candidate, candidate.replace(fold=1)):
                    if cand.astimezone(timezone.utc) > now_utc:
                        return cand.astimezone(timezone.utc)
                target += timedelta(days=7)
            return candidate.astimezone(timezone.utc)
        candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)
    return None


def estimate_quota_reset(
    exc_text: str, rule: str, now: datetime | None = None
) -> tuple[datetime | None, str | None]:
    """실측 에러 파싱 우선, 없으면 선언형 규칙 폴백으로 회복 예상시각을 반환한다."""
    ref = now or datetime.now(timezone.utc)
    from_err = parse_reset_from_error(exc_text, ref)
    if from_err is not None:
        return from_err, "error"
    from_rule = next_reset_from_rule(rule, ref)
    if from_rule is not None:
        return from_rule, "table"
    return None, None


def format_reset_feedback(
    reset_at: datetime | None, source: str | None, now: datetime | None = None
) -> str:
    """offline 응답에 붙일 짧은 회복 예상시각 문자열."""
    if reset_at is None:
        return "reset_at=unknown"
    ref = (now or datetime.now(timezone.utc)).astimezone(KST)
    target = reset_at.astimezone(KST)
    remaining = max(0, int((target - ref).total_seconds()))
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    mins = max(1, (rem + 59) // 60) if (days == 0 and hours == 0 and remaining > 0) else rem // 60
    if days:
        in_str = f"{days}d{hours}h"
    elif hours:
        in_str = f"{hours}h{mins}m"
    else:
        in_str = f"{mins}m"
    when = target.strftime("%H:%M KST") if target.date() == ref.date() else target.strftime("%Y-%m-%d %H:%M KST")
    suffix = f", src={source}" if source else ""
    return f"reset_at={when}, in={in_str}{suffix}"
