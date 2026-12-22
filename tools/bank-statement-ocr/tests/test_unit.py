"""단위 시험 - 판정·검산·설정·출력·전처리 보조 함수."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import numpy as np
import pytest
from openpyxl import load_workbook

from bank_statement_ocr.config import Thresholds, load_config
from bank_statement_ocr.export import export_excel
from bank_statement_ocr.grid import detect_grid
from bank_statement_ocr.judge import (
    judge_cell,
    normalize_date,
    normalize_money,
    normalize_text,
)
from bank_statement_ocr.main import _load_corrections, _normalize_cell, _parse_page_totals
from bank_statement_ocr.preprocess import _normalize_angle, correct_tilt
from bank_statement_ocr.verify import (
    detect_duplicate_rows,
    verify_balance_row,
    verify_date_order,
    verify_page_connection,
)


def test_normalize_date_formats():
    assert normalize_date("2026.11.01") == "2026-11-01"
    assert normalize_date("2026-1-5") == "2026-01-05"
    assert normalize_date("2026/12/31") == "2026-12-31"
    assert normalize_date("11.01") is None
    assert normalize_date("abc") is None


def test_normalize_money_formats():
    assert normalize_money("10,000") == "10000"
    assert normalize_money("10000") == "10000"
    assert normalize_money("-10,000") == "-10000"
    assert normalize_money("(10,000)") == "-10000"
    assert normalize_money("0") == "0"
    # 쉼표를 마침표로 오인식한 경우도 같은 숫자로 본다.
    assert normalize_money("7.838810") == "7838810"
    assert normalize_money("") is None
    assert normalize_money("12,34a") is None


def test_judge_cell_empty_and_mismatch():
    both_empty = judge_cell("", "", cell_type="money")
    assert both_empty.is_match and both_empty.normalized_value == "" and both_empty.cell_type == "empty"

    one_side = judge_cell("500", "", cell_type="money")
    assert not one_side.is_match and one_side.normalized_value is None

    same_money = judge_cell("10,000", "10000", cell_type="money")
    assert same_money.is_match and same_money.normalized_value == "10000"

    diff_money = judge_cell("10,000", "100,000", cell_type="money")
    assert not diff_money.is_match and diff_money.normalized_value is None

    same_date = judge_cell("2026.11.01", "2026-11-01", cell_type="date")
    assert same_date.is_match and same_date.normalized_value == "2026-11-01"

    diff_date = judge_cell("2026.11.01", "2026.11.02", cell_type="date")
    assert not diff_date.is_match

    same_text = judge_cell("두 줄\n적요  설명", "두 줄 적요 설명", cell_type="text")
    assert same_text.is_match and same_text.normalized_value == "두 줄 적요 설명"

    diff_text = judge_cell("카드결제", "카 드 결 제", cell_type="text")
    assert not diff_text.is_match


def test_normalize_text_collapses_whitespace():
    assert normalize_text("  a\n b   c ") == "a b c"


def test_verify_balance_and_helpers():
    ok = verify_balance_row(1000, 500, 0, 1500)
    assert ok.passed and ok.difference == 0
    bad = verify_balance_row(1000, 100, 200, 950)
    assert not bad.passed and bad.difference == 50

    passed, reason = verify_page_connection(1000, 1000)
    assert passed and reason is None
    passed, reason = verify_page_connection(1000, 1200)
    assert not passed and reason is not None

    order = verify_date_order(["2026-11-01", "2026-11-02", "2026-11-01"])
    assert order[0].passed and order[1].passed and not order[2].passed

    assert detect_duplicate_rows([("a", 1), ("b", 2), ("a", 1)]) == [2]


def test_config_columns_and_roles():
    cfg = load_config()
    assert [c.name for c in cfg.columns] == [
        "거래일자",
        "내용",
        "찾으신금액",
        "맡기신금액",
        "비고",
        "잔액",
        "후송",
        "마감후",
        "키",
        "기번",
        "점",
        "점명",
    ]
    assert cfg.role_index("date") == 0
    assert cfg.role_index("withdrawal") == 2
    assert cfg.role_index("deposit") == 3
    assert cfg.role_index("balance") == 5
    assert cfg.models.rapidocr_rec_model.is_file()
    assert (cfg.models.tesseract_tessdata_dir / "kor.traineddata").is_file()

    fake_cfg = load_config(Path(__file__).resolve().parents[1] / "config-fake.yaml")
    assert [c.name for c in fake_cfg.columns] == ["거래일자", "적요", "입금", "출금", "잔액", "거래점"]
    assert fake_cfg.role_index("deposit") == 2
    assert fake_cfg.role_index("withdrawal") == 3
    assert fake_cfg.role_index("balance") == 4


def test_grid_detects_columns_from_header_separators_only():
    # 표 본문에는 내부 세로선이 없고 머리글 행에만 열 구분선이 있는 실제 양식 모양.
    img = np.full((400, 600, 3), 255, dtype=np.uint8)
    for y in (50, 100, 150, 200, 250):
        img[y - 1 : y + 2, 20:581] = 0
    for x in (20, 300, 580):
        img[50:101, x - 1 : x + 2] = 0
    grid = detect_grid(img, expected_cols=2, thresholds=Thresholds(), ocr=None, header_names=None)
    assert grid.structure_error is None
    assert grid.has_grid_lines
    assert grid.n_cols == 2
    assert grid.n_rows == 4
    assert len(grid.row_boundaries) == 5
    assert len(grid.col_boundaries) == 3


def test_main_helpers(tmp_path: Path):
    assert _normalize_cell("2026.11.01", "date") == "2026-11-01"
    assert _normalize_cell("1,000", "money") == "1000"
    assert _normalize_cell(" 입금 ", "text") == "입금"

    lines = [
        {"text": "페이지 합계", "x1": 100, "x2": 200, "y1": 900, "y2": 930},
        {"text": "3,700,000", "x1": 400, "x2": 520, "y1": 900, "y2": 930},
        {"text": "456,500", "x1": 700, "x2": 800, "y1": 902, "y2": 930},
    ]
    assert _parse_page_totals(lines, table_bottom=800) == (3700000, 456500)
    assert _parse_page_totals(lines[:1], table_bottom=800) is None

    path = tmp_path / "corrections.json"
    path.write_text(
        '{"corrections":[{"page":5,"row":5,"column":"출금","value":"50000"}]}',
        encoding="utf-8",
    )
    assert _load_corrections(path) == {(5, 5, "출금"): "50000"}
    assert _load_corrections(None) == {}


def test_preprocess_tilt_sign():
    # 오른쪽으로 내려가는 기울기(+2도) 이미지는 반시계(+2도)로 회전해야 수평이 된다.
    assert _normalize_angle(95) == -85
    assert _normalize_angle(-95) == 85
    img = np.full((400, 600, 3), 255, dtype=np.uint8)
    matrix = cv2_rotate_matrix(600, 400, -2.0)
    line = np.array([[50, 200], [550, 200]], dtype=np.float32).reshape(-1, 1, 2)
    import cv2

    pts = cv2.transform(line, matrix).astype(int)
    cv2.line(img, tuple(pts[0, 0]), tuple(pts[1, 0]), (0, 0, 0), 3)
    corrected = correct_tilt(img, 2.0)
    assert corrected.shape == img.shape


def cv2_rotate_matrix(width: int, height: int, angle_ccw: float):
    import cv2

    return cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle_ccw, 1.0)


def test_export_four_sheets(tmp_path: Path):
    output = tmp_path / "out.xlsx"
    export_excel(
        output_path=output,
        sheet_transaction={
            "headers": ["페이지", "원본 행", "거래일자", "적요", "입금", "출금", "잔액"],
            "rows": [
                [1, 1, date(2026, 11, 1), "입금", 500000, None, 2000000],
                [1, 2, date(2026, 11, 3), None, None, 12500, 1987500],
            ],
            "highlight": {(1, 3)},
            "formats": [None, None, "yyyy-mm-dd", None, "#,##0", "#,##0", "#,##0"],
        },
        sheet_review={
            "headers": ["페이지", "행", "열", "OCR1 후보", "OCR2 후보", "텍스트레이어 후보", "검산 예상값", "확정값", "처리상태"],
            "rows": [[1, 2, "적요", "카드결제", "카 드 결 제", "", "", "", "미확정"]],
        },
        sheet_verify={
            "headers": ["페이지", "행", "구분", "차이", "실패 사유"],
            "rows": [
                [1, None, "페이지 합계", 0, ""],
                [1, 2, "행 잔액", 50, "balance mismatch"],
            ],
        },
        sheet_exec_info={
            "page_count": 1,
            "row_count": 2,
            "ocr_engine_1": "RapidOCR",
            "ocr_engine_2": "Tesseract",
            "auto_input_count": 8,
            "review_count": 1,
            "extra": [("RapidOCR 모델", "korean_PP-OCRv5_rec_mobile")],
        },
    )
    wb = load_workbook(output)
    assert wb.sheetnames == ["거래내역", "검수필요", "검산결과", "실행정보"]
    ws = wb["거래내역"]
    assert ws.freeze_panes == "A2"
    assert ws["E2"].number_format == "#,##0"
    assert ws["C2"].number_format == "yyyy-mm-dd"
    # 불일치 셀(둘째 거래행 적요)은 빈 값 + 강조 색
    assert ws["D3"].value is None
    assert ws["D3"].fill.start_color.rgb.endswith("FCE4EC")
    ws2 = wb["검수필요"]
    assert ws2["A2"].value == 1 and ws2["D2"].value == "카드결제"
    ws3 = wb["검산결과"]
    assert ws3["D3"].value == 50
    ws4 = wb["실행정보"]
    values = {row[0]: row[1] for row in ws4.iter_rows(min_row=2, values_only=True)}
    assert values["페이지 수"] == 1
    assert values["RapidOCR 모델"] == "korean_PP-OCRv5_rec_mobile"
