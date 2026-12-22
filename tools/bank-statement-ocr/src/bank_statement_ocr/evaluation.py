"""사람이 확정한 셀 값으로 자동 입력 오류율을 집계한다."""

from __future__ import annotations

from datetime import date, datetime
import json
import math
from pathlib import Path

from openpyxl import load_workbook

from .config import load_config
from .judge import normalize_date, normalize_money, normalize_text


def _normalize_value(value: object, cell_type: str) -> str | None:
    if value is None:
        return None
    if cell_type == "date":
        text = value.strftime("%Y-%m-%d") if isinstance(value, (date, datetime)) else str(value)
        return normalize_date(text)
    if cell_type == "money":
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            text = str(value)
        elif isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                return None
            text = str(int(value))
        else:
            text = str(value)
        return normalize_money(text)
    return normalize_text(str(value))


def _is_filled(value: object) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def validate_report_path(
    report_path: str | Path,
    *input_paths: str | Path | None,
) -> Path:
    report = Path(report_path).resolve()
    if any(Path(path).resolve() == report for path in input_paths if path is not None):
        raise ValueError("report path must differ from every input path")
    return report


def evaluate_confirmed(
    output_xlsx: str | Path,
    confirmations_json: str | Path,
    config_path: str | Path | None = None,
) -> dict[str, int | float | None]:
    """확정값 좌표와 거래내역 시트를 비교해 집계 지표만 반환."""
    columns = {column.name: column.type for column in load_config(config_path).columns}
    document = json.loads(Path(confirmations_json).read_text(encoding="utf-8-sig"))
    items = document if isinstance(document, list) else document.get("corrections") if isinstance(document, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("confirmed values must be a non-empty list")

    labels: dict[tuple[int, int, str], str] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("confirmed entries must contain page, row, column, and value")
        try:
            key = (int(item["page"]), int(item["row"]), str(item["column"]))
            truth = item["value"]
        except (KeyError, TypeError, ValueError):
            raise ValueError("confirmed entries must contain page, row, column, and value") from None
        if key[2] not in columns or key in labels:
            raise ValueError("confirmed entry has an unknown column or duplicate cell")
        normalized_truth = _normalize_value(truth, columns[key[2]])
        if normalized_truth is None:
            raise ValueError("confirmed entry has an invalid value")
        labels[key] = normalized_truth

    workbook = load_workbook(output_xlsx, data_only=True, read_only=True)
    try:
        if "거래내역" not in workbook.sheetnames:
            raise ValueError("output workbook has no transaction sheet")
        sheet = workbook["거래내역"]
        header = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if header is None:
            raise ValueError("transaction sheet is empty")
        try:
            page_index = header.index("페이지")
            row_index = header.index("원본 행")
        except ValueError:
            raise ValueError("transaction sheet has no row coordinates") from None
        column_indexes = {name: header.index(name) for name in columns if name in header}
        if any(column not in column_indexes for _, _, column in labels):
            raise ValueError("transaction sheet is missing a confirmed column")

        output_rows: dict[tuple[int, int], tuple] = {}
        for values in sheet.iter_rows(min_row=2, values_only=True):
            if page_index >= len(values) or row_index >= len(values):
                continue
            if values[page_index] is None or values[row_index] is None:
                continue
            key = (int(values[page_index]), int(values[row_index]))
            if key in output_rows:
                raise ValueError("transaction sheet has duplicate row coordinates")
            output_rows[key] = values
    finally:
        workbook.close()

    auto_filled = 0
    correct = 0
    for (page, row, column), truth in labels.items():
        output_row = output_rows.get((page, row))
        index = column_indexes[column]
        prediction = output_row[index] if output_row is not None and index < len(output_row) else None
        if not _is_filled(prediction):
            continue
        auto_filled += 1
        if _normalize_value(prediction, columns[column]) == truth:
            correct += 1

    incorrect = auto_filled - correct
    labeled = len(labels)
    return {
        "labeled_cells": labeled,
        "auto_filled_labeled_cells": auto_filled,
        "correct_auto_filled_cells": correct,
        "incorrect_auto_filled_cells": incorrect,
        "abstained_labeled_cells": labeled - auto_filled,
        "auto_input_error_rate": round(incorrect / auto_filled, 4) if auto_filled else None,
        "coverage_rate": round(auto_filled / labeled, 4),
    }