"""agent-bridge 공통 도구 실행 정책 및 비동기 승인 상태머신."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath
import threading
import time
import uuid


DEFAULT_PROTECTED_PATHS = ("AGENTS.md", "CLAUDE.md", "SOUL.md", ".env")
DEFAULT_ALLOW_TOOLS = ("read_file", "list_dir", "grep_search")
DEFAULT_ASK_TOOLS = ("write_file", "patch", "shell_write")
DEFAULT_DENY_TOOLS = ("rm_rf_root", "exfiltrate_env")
DEFAULT_TTL_SEC = 300
# 종료(허용·거부·만료)된 승인 레코드는 만료 시각에서 이만큼 지나면 저장소에서 지운다.
COMPLETED_RETENTION_SEC = 3600


def _iso_from_epoch(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalize_path(target: str) -> str:
    return target.replace("\\", "/").strip()


@dataclass(frozen=True)
class ToolPolicy:
    default: str = "ask"
    allow: tuple[str, ...] = DEFAULT_ALLOW_TOOLS
    ask: tuple[str, ...] = DEFAULT_ASK_TOOLS
    deny: tuple[str, ...] = DEFAULT_DENY_TOOLS
    protected_paths: tuple[str, ...] = DEFAULT_PROTECTED_PATHS
    approval_ttl_sec: int = DEFAULT_TTL_SEC

    def evaluate(self, tool: str, target: str = "") -> str:
        """도구 호출에 대해 'allow' | 'ask' | 'deny'를 반환한다."""
        if tool in self.deny:
            return "deny"
        norm_target = _normalize_path(target)
        if norm_target:
            base = PurePosixPath(norm_target).name
            for protected in self.protected_paths:
                norm_prot = _normalize_path(protected)
                if norm_target == norm_prot or norm_target.endswith("/" + norm_prot) or base == norm_prot:
                    return "ask"
        if tool in self.ask:
            return "ask"
        if tool in self.allow:
            return "allow"
        return self.default if self.default in {"allow", "ask", "deny"} else "ask"

    @classmethod
    def from_dict(cls, data: dict | None) -> "ToolPolicy":
        if not data:
            return cls()
        ttl = int(data.get("approval_ttl_sec", DEFAULT_TTL_SEC))
        if ttl < 1 or ttl > 3600:
            raise ValueError("approval_ttl_sec must be between 1 and 3600.")
        default = str(data.get("default", "ask"))
        if default not in {"allow", "ask", "deny"}:
            raise ValueError("tool_policy.default must be allow, ask, or deny.")
        return cls(
            default=default,
            allow=tuple(str(x) for x in data.get("allow", DEFAULT_ALLOW_TOOLS)),
            ask=tuple(str(x) for x in data.get("ask", DEFAULT_ASK_TOOLS)),
            deny=tuple(str(x) for x in data.get("deny", DEFAULT_DENY_TOOLS)),
            protected_paths=tuple(str(x) for x in data.get("protected_paths", DEFAULT_PROTECTED_PATHS)),
            approval_ttl_sec=ttl,
        )


@dataclass
class ApprovalRecord:
    id: str
    run_id: str
    model: str
    tool: str
    target: str
    summary: str
    status: str  # pending | allowed | denied | expired
    created_at: float
    expires_at: float
    decision: str | None = None
    scope: str | None = None
    actor: str | None = None
    decided_at: float | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "model": self.model,
            "tool": self.tool,
            "target": self.target,
            "summary": self.summary,
            "status": self.status,
            "created_at": _iso_from_epoch(self.created_at),
            "expires_at": _iso_from_epoch(self.expires_at),
            "decision": self.decision,
            "scope": self.scope,
            "actor": self.actor,
            "decided_at": _iso_from_epoch(self.decided_at) if self.decided_at is not None else None,
        }


class ApprovalConflictError(Exception):
    """이미 처리됐거나 만료된 승인 건을 다시 결정하려 할 때 발생한다."""

    def __init__(self, record: ApprovalRecord):
        super().__init__(f"Approval {record.id} is already {record.status}.")
        self.record = record


class ApprovalStore:
    """스레드 안전 비동기 승인 대기·결정 저장소."""

    def __init__(
        self,
        policy: ToolPolicy | None = None,
        clock=time.time,
        retention_sec: float = COMPLETED_RETENTION_SEC,
    ):
        self.policy = policy or ToolPolicy()
        self._clock = clock
        self._lock = threading.Lock()
        self._records: dict[str, ApprovalRecord] = {}
        self._events: dict[str, threading.Event] = {}
        self._retention_sec = max(0.0, float(retention_sec))

    def _expire_locked(self, now: float) -> None:
        for rec in self._records.values():
            if rec.status == "pending" and now >= rec.expires_at:
                rec.status = "expired"
                event = self._events.get(rec.id)
                if event is not None:
                    event.set()
        stale_ids = [
            rec.id
            for rec in self._records.values()
            if rec.status != "pending" and now >= rec.expires_at + self._retention_sec
        ]
        for approval_id in stale_ids:
            self._records.pop(approval_id, None)
            self._events.pop(approval_id, None)

    def create(
        self,
        *,
        run_id: str,
        model: str,
        tool: str,
        target: str = "",
        summary: str = "",
        ttl_sec: int | None = None,
    ) -> ApprovalRecord:
        now = float(self._clock())
        effective_ttl = self.policy.approval_ttl_sec if ttl_sec is None else int(ttl_sec)
        approval_id = f"apr_{uuid.uuid4().hex[:16]}"
        record = ApprovalRecord(
            id=approval_id,
            run_id=run_id,
            model=model,
            tool=tool,
            target=target,
            summary=summary or f"{tool} {target}".strip(),
            status="pending",
            created_at=now,
            expires_at=now + max(1, effective_ttl),
        )
        with self._lock:
            self._expire_locked(now)
            self._records[approval_id] = record
            self._events[approval_id] = threading.Event()
        return record

    def get(self, approval_id: str) -> ApprovalRecord | None:
        with self._lock:
            self._expire_locked(float(self._clock()))
            rec = self._records.get(approval_id)
            return ApprovalRecord(**rec.__dict__) if rec is not None else None

    def list_approvals(self, status: str | None = None) -> list[dict]:
        with self._lock:
            self._expire_locked(float(self._clock()))
            items = [
                rec.to_dict()
                for rec in self._records.values()
                if status is None or rec.status == status
            ]
        items.sort(key=lambda item: item["created_at"])
        return items

    def decide(
        self,
        approval_id: str,
        *,
        decision: str,
        scope: str = "once",
        actor: str = "owner",
    ) -> ApprovalRecord:
        if decision not in {"allow", "deny"}:
            raise ValueError("decision must be 'allow' or 'deny'.")
        # 의도된 제한: 세션 단위 허용(allow_session)은 아직 구현하지 않는다.
        # 한 번 허용한 뒤 같은 요청을 자동 통과시키는 경로는 보안 검토 후 추가한다.
        if scope != "once":
            raise ValueError("Only scope='once' is supported.")
        with self._lock:
            now = float(self._clock())
            self._expire_locked(now)
            rec = self._records.get(approval_id)
            if rec is None:
                raise KeyError(approval_id)
            if rec.status != "pending":
                raise ApprovalConflictError(ApprovalRecord(**rec.__dict__))
            rec.status = "allowed" if decision == "allow" else "denied"
            rec.decision = decision
            rec.scope = scope
            rec.actor = actor
            rec.decided_at = now
            event = self._events.get(approval_id)
            if event is not None:
                event.set()
            return ApprovalRecord(**rec.__dict__)

    def wait_for_decision(self, approval_id: str, timeout_sec: float | None = None) -> ApprovalRecord:
        """승인 결정 또는 만료 시점까지 대기해 최종 상태를 반환한다."""
        with self._lock:
            rec = self._records.get(approval_id)
            event = self._events.get(approval_id)
            if rec is None or event is None:
                raise KeyError(approval_id)
            remaining = max(0.0, rec.expires_at - float(self._clock()))
        wait_time = remaining if timeout_sec is None else min(remaining, max(0.0, float(timeout_sec)))
        event.wait(timeout=wait_time)
        updated = self.get(approval_id)
        if updated is None:
            raise KeyError(approval_id)
        return updated
