"""승인 버튼 상호작용 처리(approve·ext_approve).

기존 discord/bridge.py의 DiscordProfileBridge에서 분리한 믹스인이다.
bridge.py의 DiscordProfileBridge가 이 믹스인을 상속한다.
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from bridge_config import log_line
from bridge_messages import approve_components, extract_approve, ext_approve_components
from bridge_recovery import estimate_quota_reset, offline_reason_of, offline_reply


class BridgeApprovalMixin:
    """승인 버튼 클릭을 검증·기록하고 에이전트에게 결과를 전달한다."""

    def _handle_ext_approve_interaction(self, data: dict, approval_id: str, decision: str) -> None:
        """외부 승인 버튼(ext_approve:<id>:<yes|no>) 클릭을 검증·기록·답글 처리한다."""
        if decision not in ("yes", "no"):
            return
        member = data.get("member") or {}
        user = member.get("user") or data.get("user") or {}
        user_id = str(user.get("id") or "")
        interaction_id = str(data.get("id") or "")
        token = str(data.get("token") or "")
        if user_id not in self.config.allowed_user_ids:
            log_line(f"[{self.profile_name}] ext_approve rejected user={user_id}")
            return
        if approval_id in self._handled_ext_approvals:
            if interaction_id and token:
                try:
                    self.rest.interaction_callback(interaction_id, token, "이미 처리된 승인 요청입니다.")
                except Exception as exc:
                    log_line(f"[{self.profile_name}] interaction callback error {type(exc).__name__}: {exc}", stream=sys.stderr)
            return
        self._handled_ext_approvals.add(approval_id)
        approved = decision == "yes"
        label = "승인됨" if approved else "거절됨"
        msg = data.get("message") or {}
        channel_id = str(data.get("channel_id") or msg.get("channel_id") or "")
        message_id = str(msg.get("id") or "")
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "profile": self.profile_name,
            "approval_id": approval_id,
            "decision": "approve" if approved else "reject",
            "user_id": user_id,
            "channel_id": channel_id,
            "message_id": message_id,
        }
        approvals_path = (
            self._state_path.with_name("approvals.jsonl")
            if self._state_path
            else Path(__file__).resolve().parent / "approvals.jsonl"
        )
        try:
            approvals_path.parent.mkdir(parents=True, exist_ok=True)
            with approvals_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            log_line(f"[{self.profile_name}] ext_approve log write error {type(exc).__name__}: {exc}", stream=sys.stderr)
        log_line(f"[{self.profile_name}] ext_approve {label} id={approval_id} user={user_id}")
        if interaction_id and token:
            try:
                self.rest.interaction_update_components(
                    interaction_id, token, ext_approve_components(approval_id, disabled=True)
                )
            except Exception as exc:
                log_line(f"[{self.profile_name}] ext_approve button disable error {type(exc).__name__}: {exc}", stream=sys.stderr)
                try:
                    self.rest.interaction_callback(interaction_id, token, f"{label}.")
                except Exception as exc:  # 콜백 재시도 실패는 무시하되 로그는 남김
                    log_line(f"[{self.profile_name}] interaction callback retry failed: {exc}", stream=sys.stderr)
        if channel_id:
            try:
                self.rest.send_message(
                    channel_id,
                    f"[{self.profile_name}] [{label}] id={approval_id}",
                    reply_to=message_id or None,
                    reply_ping=False,
                )
            except Exception as exc:
                log_line(f"[{self.profile_name}] ext_approve reply error {type(exc).__name__}: {exc}", stream=sys.stderr)

    def handle_interaction(self, data: dict) -> None:
        """승인 버튼 클릭을 받아 에이전트에게 결과를 전달한다."""
        custom_id = str((data.get("data") or {}).get("custom_id") or "")
        parts = custom_id.split(":")
        if len(parts) == 3 and parts[0] == "ext_approve":
            self._handle_ext_approve_interaction(data, parts[1], parts[2])
            return
        if len(parts) != 3 or parts[0] != "approve":
            return
        approval_id, decision = parts[1], parts[2]
        member = data.get("member") or {}
        user = member.get("user") or data.get("user") or {}
        user_id = str(user.get("id") or "")
        interaction_id = str(data.get("id") or "")
        token = str(data.get("token") or "")
        pending = self._pending_approvals.pop(approval_id, None)
        if user_id not in self.config.allowed_user_ids:
            log_line(f"[{self.profile_name}] approval rejected user={user_id}")
            return
        if pending is None:
            if interaction_id and token:
                self.rest.interaction_callback(interaction_id, token, "이미 처리된 승인 요청입니다.")
            return
        if self._is_disabled():
            until = self.disabled_until
            until_text = (
                until.astimezone().strftime("%Y-%m-%d %H:%M %Z") if until else "-"
            )
            self._refresh_presence()
            self.rest.send_message(
                pending["channel_id"],
                self._offline_text(pending["model"], f"disabled_until={until_text}"),
            )
            self._mark_offline_reply(pending["channel_id"])
            return
        approved = decision == "yes"
        label = "허락" if approved else "취소"
        log_line(f"[{self.profile_name}] approval {label} id={approval_id} user={user_id}")
        if interaction_id and token:
            try:
                self.rest.interaction_callback(interaction_id, token, f"{label}했습니다.")
            except Exception as exc:
                log_line(f"[{self.profile_name}] interaction callback error {type(exc).__name__}: {exc}", stream=sys.stderr)
        prompt = (
            f"[Approval result] The user {'approved' if approved else 'rejected'}: "
            f"{pending['question']}\n"
            + ("Continue with the approved action." if approved else "Do not do it. Explain what you will do instead.")
        )
        self._busy_start()
        try:
            reply_text = self._relay_call_queued(pending["model"], prompt)
            if pending["model"] == self.default_model:
                self._record_backend_success()
        except Exception as exc:
            reply_text = offline_reply(exc, self.profile_name, pending["model"])
            if "offline" in reply_text:
                exc_reason = offline_reason_of(exc)
                effective_reason = self.offline_reason or exc_reason
                if effective_reason in ("quota", "rate_limited"):
                    reset_at, _ = estimate_quota_reset(str(exc), self.quota_reset)
                    self._apply_quota_backoff(reset_at)
                reply_text = self._offline_text(pending["model"], reason=exc_reason, exc_text=str(exc))
            if pending["model"] == self.default_model:
                self._record_backend_failure("offline" in reply_text)
        try:
            cleaned, approve_question = extract_approve(reply_text)
            components = None
            if approve_question:
                new_id = uuid.uuid4().hex[:16]
                self._pending_approvals[new_id] = {**pending, "question": approve_question}
                cleaned = (cleaned + f"\n승인 요청: {approve_question}").strip()
                components = approve_components(new_id)
            self.rest.send_message(pending["channel_id"], cleaned, components=components)
            if cleaned.startswith(f"[{self.profile_name}] offline"):
                self._mark_offline_reply(pending["channel_id"])
        finally:
            self._busy_end()
