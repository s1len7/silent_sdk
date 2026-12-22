"""judge.py - 두 OCR 결과 정규화 및 일치 판정 모듈.

날짜, 금액, 텍스트를 정규화하고 두 모델 결과가 일치하는지 판단.
빈 셀 처리와 형식 검사도 포함.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any
import unicodedata


@dataclass
class CellJudgment:
    """단일 셀 판정 결과."""

    is_match: bool
    value1: str
    value2: str
    normalized_value: str | None
    cell_type: str  # "date", "money", "text", "empty"
    reason: str | None = None


def _normalize_ocr_characters(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return text.translate(
        str.maketrans(
            {
                "\u2010": "-",
                "\u2011": "-",
                "\u2012": "-",
                "\u2013": "-",
                "\u2014": "-",
                "\u2212": "-",
                "\u3001": ",",
                "\u3002": ".",
            }
        )
    )


def normalize_date(text: str) -> str | None:
    """날짜 텍스트를 정규화.

    2026.12.15, 2026-12-15, 2026/12/15 등을 같은 형식으로 변환.
    연도가 생략된 경우 None 반환 (검수 대상).
    """
    text = _normalize_ocr_characters(text).strip()
    if not text:
        return None

    # YYYY.MM.DD, YYYY-MM-DD, YYYY/MM/DD
    m = re.match(r"^(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})$", text)
    if m:
        year, month, day = m.groups()
        try:
            return datetime(int(year), int(month), int(day)).strftime("%Y-%m-%d")
        except ValueError:
            return None

    # MM.DD, MM-DD, MM/DD (연도 없음)
    m = re.match(r"^(\d{1,2})[.\-/](\d{1,2})$", text)
    if m:
        return None  # 연도 없음 -> 검수 대상

    return None


def normalize_money(text: str) -> str | None:
    """금액 텍스트를 정규화.

    쉼표 제거, 괄호와 마이너스를 부호로 변환.
    10,000과 10000은 같은 값.
    """
    text = _normalize_ocr_characters(text).strip()
    if not text:
        return None

    # 괄호 음수: (10,000) -> -10000
    m = re.match(r"^\(([\d,.]+)\)$", text)
    if m:
        return f"-{re.sub(r'[.,]', '', m.group(1))}"

    # 마이너스: -10,000 -> -10000
    m = re.match(r"^-([\d,.]+)$", text)
    if m:
        return f"-{re.sub(r'[.,]', '', m.group(1))}"

    # 일반 숫자: 10,000 -> 10000 (쉼표를 마침표로 잘못 읽은 경우도 같은 숫자로 본다)
    m = re.match(r"^(\d[\d,.]*)$", text)
    if m:
        digits = re.sub(r"[.,]", "", m.group(1))
        return digits if digits.isdigit() else None

    return None


def normalize_text(text: str) -> str:
    """자유 텍스트를 정규화.

    줄바꿈을 공백으로, 연속 공백을 하나로.
    """
    text = _normalize_ocr_characters(text).strip()
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"(?<=[가-힣]) (?=[가-힣])", "", text)
    return text


def classify_cell_type(column_name: str) -> str:
    """열 이름을 기반으로 셀 자료형 분류."""
    name = column_name.lower()
    if any(k in name for k in ["날짜", "일자", "date"]):
        return "date"
    if any(k in name for k in ["입금", "출금", "잔액", "금액", "money", "amount"]):
        return "money"
    return "text"


def judge_cell(
    text1: str,
    text2: str,
    cell_type: str = "text",
) -> CellJudgment:
    """두 OCR 결과를 비교해 일치 여부 판정.

    Args:
        text1: OCR 모델 1의 결과
        text2: OCR 모델 2의 결과
        cell_type: "date", "money", "text", "empty"

    Returns:
        CellJudgment: 판정 결과.
    """
    t1 = text1.strip() if text1 else ""
    t2 = text2.strip() if text2 else ""

    # 둘 다 빈 값 -> 빈 셀로 확정
    if not t1 and not t2:
        return CellJudgment(
            is_match=True,
            value1="",
            value2="",
            normalized_value="",
            cell_type="empty",
            reason="both empty",
        )

    # 한쪽만 빈 값 -> 불일치
    if not t1 or not t2:
        return CellJudgment(
            is_match=False,
            value1=t1,
            value2=t2,
            normalized_value=None,
            cell_type=cell_type,
            reason="one side empty",
        )

    # 자료형별 정규화 및 비교
    if cell_type == "date":
        n1 = normalize_date(t1)
        n2 = normalize_date(t2)
        if n1 is None or n2 is None:
            return CellJudgment(
                is_match=False,
                value1=t1,
                value2=t2,
                normalized_value=None,
                cell_type="date",
                reason="date normalization failed",
            )
        if n1 == n2:
            return CellJudgment(
                is_match=True,
                value1=t1,
                value2=t2,
                normalized_value=n1,
                cell_type="date",
                reason=None,
            )
        return CellJudgment(
            is_match=False,
            value1=t1,
            value2=t2,
            normalized_value=None,
            cell_type="date",
            reason="date mismatch",
        )

    if cell_type == "money":
        n1 = normalize_money(t1)
        n2 = normalize_money(t2)
        if n1 is None or n2 is None:
            return CellJudgment(
                is_match=False,
                value1=t1,
                value2=t2,
                normalized_value=None,
                cell_type="money",
                reason="money normalization failed",
            )
        if n1 == n2:
            return CellJudgment(
                is_match=True,
                value1=t1,
                value2=t2,
                normalized_value=n1,
                cell_type="money",
                reason=None,
            )
        return CellJudgment(
            is_match=False,
            value1=t1,
            value2=t2,
            normalized_value=None,
            cell_type="money",
            reason="money mismatch",
        )

    # 텍스트: 간단한 정규화 비교
    n1 = normalize_text(t1)
    n2 = normalize_text(t2)
    if n1 == n2:
        return CellJudgment(
            is_match=True,
            value1=t1,
            value2=t2,
            normalized_value=n1,
            cell_type="text",
            reason=None,
        )
    return CellJudgment(
        is_match=False,
        value1=t1,
        value2=t2,
        normalized_value=None,
        cell_type="text",
        reason="text mismatch",
    )


def judge_cell_majority(texts: list[str], cell_type: str = "text") -> CellJudgment:
    """세 OCR 결과 중 정규화된 유효값 두 개 이상이 같은 경우에만 확정."""
    if len(texts) != 3:
        raise ValueError("exactly three OCR results are required")

    normalized_values: list[str | None] = []
    for text in texts:
        value = text.strip() if text else ""
        if not value:
            normalized_values.append(None)
        elif cell_type == "date":
            normalized_values.append(normalize_date(value))
        elif cell_type == "money":
            normalized_values.append(normalize_money(value))
        else:
            normalized_values.append(normalize_text(value) or None)

    votes = Counter(value for value in normalized_values if value is not None)
    majority = next((value for value, count in votes.items() if count >= 2), None)
    return CellJudgment(
        is_match=majority is not None,
        value1=texts[0].strip() if texts[0] else "",
        value2=texts[1].strip() if texts[1] else "",
        normalized_value=majority,
        cell_type=cell_type,
        reason=None if majority is not None else "no majority",
    )