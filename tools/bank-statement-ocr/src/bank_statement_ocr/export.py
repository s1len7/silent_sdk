"""export.py - 엑셀 출력 모듈.

openpyxl을 사용해 4시트(.xlsx)를 생성:
- 거래내역: 원본 순서의 거래 행, 실제 날짜·금액 셀, 필터, 머리글 틀 고정
- 검수필요: 불일치 셀 위치, 두 OCR 후보, 텍스트 레이어 후보, 검산상 예상값, 확정값 입력 칸, 처리 상태
- 검산결과: 행별 잔액 차이, 페이지 합계 차이, 실패 사유
- 실행정보: 페이지 수, 행 수, OCR 엔진과 모델 이름, 실행 시각, 자동 입력 건수, 검수 건수, 모델 버전·해시
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

HEADER_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
HEADER_FONT = Font(bold=True, color="1F3864")
MISMATCH_FILL = PatternFill(start_color="FCE4EC", end_color="FCE4EC", fill_type="solid")
UNVERIFIED_FILL = PatternFill(start_color="FFF3E0", end_color="FFF3E0", fill_type="solid")
OK_FILL = PatternFill(start_color="E8F5E9", end_color="E8F5E9", fill_type="solid")


def _style_header(ws, row: int, n_cols: int) -> None:
    for col in range(1, n_cols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _autofit(ws, n_cols: int, width: int = 16) -> None:
    for col in range(1, n_cols + 1):
        ws.column_dimensions[get_column_letter(col)].width = width


def export_excel(
    output_path: str | Path,
    sheet_transaction: dict,
    sheet_review: dict,
    sheet_verify: dict,
    sheet_exec_info: dict,
) -> None:
    """4시트 엑셀 파일을 생성."""
    wb = Workbook()

    # --- 시트 1: 거래내역 ---
    ws1 = wb.active
    ws1.title = "거래내역"
    headers = sheet_transaction.get("headers", ["페이지", "원본 행", "거래일자", "적요", "입금", "출금", "잔액"])
    ws1.append(headers)
    _style_header(ws1, 1, len(headers))

    formats = sheet_transaction.get("formats") or []
    highlight = sheet_transaction.get("highlight") or set()
    for row_idx, row_data in enumerate(sheet_transaction.get("rows", [])):
        ws1.append(row_data)
        excel_row = ws1.max_row
        for col_idx, value in enumerate(row_data):
            cell = ws1.cell(row=excel_row, column=col_idx + 1)
            if col_idx < len(formats) and formats[col_idx] and value is not None:
                cell.number_format = formats[col_idx]
            if (row_idx, col_idx) in highlight:
                cell.fill = MISMATCH_FILL

    ws1.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, ws1.max_row)}"
    ws1.freeze_panes = "A2"
    _autofit(ws1, len(headers), width=18)

    # --- 시트 2: 검수필요 ---
    ws2 = wb.create_sheet("검수필요")
    headers2 = sheet_review.get(
        "headers",
        ["페이지", "행", "열", "OCR1 후보", "OCR2 후보", "텍스트레이어 후보", "검산 예상값", "확정값", "처리상태"],
    )
    ws2.append(headers2)
    _style_header(ws2, 1, len(headers2))
    for row_data in sheet_review.get("rows", []):
        ws2.append(row_data)
        if row_data and str(row_data[-1]).startswith("미확정"):
            for col in range(1, len(headers2) + 1):
                ws2.cell(row=ws2.max_row, column=col).fill = UNVERIFIED_FILL
    _autofit(ws2, len(headers2), width=20)

    # --- 시트 3: 검산결과 ---
    ws3 = wb.create_sheet("검산결과")
    headers3 = sheet_verify.get("headers", ["페이지", "행", "구분", "차이", "실패 사유"])
    ws3.append(headers3)
    _style_header(ws3, 1, len(headers3))
    for row_data in sheet_verify.get("rows", []):
        ws3.append(row_data)
        reason = row_data[4] if len(row_data) > 4 else None
        difference = row_data[3] if len(row_data) > 3 else None
        failed = bool(reason) or (isinstance(difference, (int, float)) and difference != 0)
        fill = MISMATCH_FILL if failed else OK_FILL
        for col in range(1, len(headers3) + 1):
            ws3.cell(row=ws3.max_row, column=col).fill = fill
    _autofit(ws3, len(headers3), width=22)

    # --- 시트 4: 실행정보 ---
    ws4 = wb.create_sheet("실행정보")
    ws4.append(["항목", "값"])
    _style_header(ws4, 1, 2)
    exec_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    info_rows: list[tuple[str, object]] = [
        ("실행 시각", exec_time),
        ("페이지 수", sheet_exec_info.get("page_count", 0)),
        ("행 수", sheet_exec_info.get("row_count", 0)),
        ("OCR 엔진 1", sheet_exec_info.get("ocr_engine_1", "RapidOCR")),
        ("OCR 엔진 2", sheet_exec_info.get("ocr_engine_2", "Tesseract")),
        ("OCR 엔진 3", sheet_exec_info.get("ocr_engine_3", "미사용")),
        ("자동 입력 건수", sheet_exec_info.get("auto_input_count", 0)),
        ("검수 건수", sheet_exec_info.get("review_count", 0)),
        ("전체 셀 수", sheet_exec_info.get("total_cells", 0)),
        ("불일치 셀 수", sheet_exec_info.get("total_mismatch", 0)),
        ("전체 셀 불일치율", sheet_exec_info.get("cell_mismatch_rate", 0.0)),
    ]
    for stat in sheet_exec_info.get("column_stats", []):
        info_rows.append(
            (
                f"열 불일치율: {stat['column']}",
                f"mismatch={stat['mismatch']}/{stat['cells']} ({stat['mismatch_rate']:.4f})",
            )
        )
    for key, value in sheet_exec_info.get("extra", []):
        info_rows.append((key, value))
    for key, value in info_rows:
        ws4.append([key, value])
    _autofit(ws4, 2, width=34)
    ws4.column_dimensions["B"].width = 70

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    logger.info(
        "Excel exported: rows=%s reviews=%s",
        len(sheet_transaction.get("rows", [])),
        len(sheet_review.get("rows", [])),
    )
