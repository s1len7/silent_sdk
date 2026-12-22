"""verify.py - 검산 모듈.

잔액 연결 검산, 페이지 간 잔액 연결, 날짜 순서, 중복 행 검출 등을 담당.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class VerifyResult:
    """단일 행 검산 결과."""

    row_index: int
    passed: bool
    difference: float | None
    reason: str | None


@dataclass
class PageVerifyResult:
    """페이지 단위 검산 결과."""

    page_number: int
    row_results: list[VerifyResult]
    page_balance_diff: float | None
    page_balance_reason: str | None


def verify_balance_row(
    prev_balance: float,
    deposit: float,
    withdrawal: float,
    current_balance: float,
) -> VerifyResult:
    """단일 행 잔액 검산: prev_balance + deposit - withdrawal == current_balance.

    Args:
        prev_balance: 이전 잔액
        deposit: 입금액
        withdrawal: 출금액
        current_balance: 현재 잔액

    Returns:
        VerifyResult: 검산 결과.
    """
    expected = prev_balance + deposit - withdrawal
    diff = current_balance - expected
    passed = abs(diff) < 0.01  # 부동소수점 오차 허용

    reason = None
    if not passed:
        reason = f"balance mismatch: expected={expected:.2f}, got={current_balance:.2f}, diff={diff:.2f}"

    return VerifyResult(
        row_index=-1,  # 호출자가 설정
        passed=passed,
        difference=diff,
        reason=reason,
    )


def verify_transaction_sign(
    deposit: float,
    withdrawal: float,
    signed_amount: float | None,
) -> VerifyResult:
    """입금/출금 부호 검증.

    부호 있는 거래금액이 있으면 입금은 양수, 출금은 음수여야 함.
    """
    if signed_amount is None:
        return VerifyResult(
            row_index=-1,
            passed=True,
            difference=None,
            reason=None,
        )

    if deposit > 0 and withdrawal == 0:
        expected_sign = 1
    elif withdrawal > 0 and deposit == 0:
        expected_sign = -1
    else:
        return VerifyResult(
            row_index=-1,
            passed=True,
            difference=None,
            reason=None,
        )

    passed = (signed_amount > 0) == (expected_sign > 0)
    reason = None
    if not passed:
        reason = f"sign mismatch: expected {expected_sign}, got {signed_amount}"

    return VerifyResult(
        row_index=-1,
        passed=passed,
        difference=None,
        reason=reason,
    )


def verify_page_connection(
    prev_page_last_balance: float | None,
    curr_page_first_balance: float | None,
) -> tuple[bool, str | None]:
    """페이지 간 잔액 연결 검사.

    이전 페이지 마지막 잔액과 현재 페이지 첫 거래 잔액이 일치해야 함.
    """
    if prev_page_last_balance is None or curr_page_first_balance is None:
        return True, None  # 검사할 데이터가 없으면 통과

    passed = abs(prev_page_last_balance - curr_page_first_balance) < 0.01
    reason = None
    if not passed:
        reason = (
            f"page connection mismatch: "
            f"prev_last={prev_page_last_balance:.2f}, "
            f"curr_first={curr_page_first_balance:.2f}"
        )
    return passed, reason


def verify_date_order(dates: list[str]) -> list[VerifyResult]:
    """날짜 순서 검사. 날짜가 오름차순인지 확인.

    Args:
        dates: 날짜 문자열 목록 (YYYY-MM-DD 형식 권장)

    Returns:
        list[VerifyResult]: 각 행의 순서 검사 결과.
    """
    results: list[VerifyResult] = []
    prev_date: str | None = None

    for i, date_str in enumerate(dates):
        passed = True
        reason = None
        if prev_date is not None and date_str < prev_date:
            passed = False
            reason = f"date order violation: {prev_date} > {date_str}"
        results.append(
            VerifyResult(
                row_index=i,
                passed=passed,
                difference=None,
                reason=reason,
            )
        )
        if passed:
            prev_date = date_str

    return results


def detect_duplicate_rows(
    row_signatures: list[tuple],
) -> list[int]:
    """중복 행 감지.

    Args:
        row_signatures: 각 행의 시그니처 튜플 목록 (날짜, 적요, 금액 등)

    Returns:
        list[int]: 중복된 행의 인덱스 목록.
    """
    seen: dict[tuple, int] = {}
    duplicates: list[int] = []

    for i, sig in enumerate(row_signatures):
        if sig in seen:
            duplicates.append(i)
        else:
            seen[sig] = i

    return duplicates