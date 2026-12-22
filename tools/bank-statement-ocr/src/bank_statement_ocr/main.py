"""main.py - 은행 거래내역 OCR 변환 진입점.

입력(PDF 또는 이미지 폴더) → 페이지 렌더링 → 전처리 → 격자 검출 →
셀 이중 OCR → 일치 판정 → 잔액 검산 → 엑셀(4시트) 출력 파이프라인.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import importlib.metadata
import json
import logging
from pathlib import Path
import re
import subprocess

import cv2
import numpy as np

from .config import AppConfig, CellType, ColumnSpec, load_config
from .dataset import load_dataset
from .export import export_excel
from .grid import GridCell, GridResult, detect_grid
from .judge import CellJudgment, judge_cell, normalize_date, normalize_money, normalize_text
from .ocr import OCRAdapter, OCRResult, RapidOCRAdapter, TesseractAdapter
from .pdf_input import render_pdf, text_layer_cell
from .preprocess import load_image, preprocess
from .verify import detect_duplicate_rows, verify_balance_row, verify_date_order

logger = logging.getLogger(__name__)


@dataclass
class PageSource:
    """처리할 페이지 한 장."""

    page_number: int
    source_name: str
    image: np.ndarray
    pdf_page: object | None = None
    dpi: int = 300


def _load_image_pages(data_root: Path, dpi: int, account_id: str | None) -> list[PageSource]:
    dataset = load_dataset(data_root)
    pages = dataset.by_account(account_id) if account_id else dataset.pages
    target = [p for p in pages if p.dpi == dpi]
    if not target:
        available = sorted({p.dpi for p in pages})
        raise ValueError(f"no pages at {dpi}dpi (available: {available})")
    target.sort(key=lambda p: (p.account_id, p.page_number))
    return [
        PageSource(
            page_number=p.page_number,
            source_name=f"{p.account_id}/{p.path.name}",
            image=load_image(str(p.path)),
            dpi=p.dpi,
        )
        for p in target
    ]


def _load_pdf_pages(pdf_path: Path, dpi: int) -> tuple[object, list[PageSource]]:
    document, pdf_pages = render_pdf(pdf_path, dpi=dpi)
    sources = [
        PageSource(
            page_number=p.page_number,
            source_name=f"{pdf_path.name}#p{p.page_number}",
            image=p.image,
            pdf_page=p,
            dpi=p.dpi,
        )
        for p in pdf_pages
    ]
    return document, sources


def _normalize_cell(text: str, cell_type: str) -> str | None:
    if cell_type == "date":
        return normalize_date(text)
    if cell_type == "money":
        return normalize_money(text)
    return normalize_text(text) or None


def _cell_has_ink(image: np.ndarray, ink_ratio_min: float) -> bool:
    if image.size == 0:
        return False
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
    return float(np.mean(gray < 180)) >= ink_ratio_min


def _crop_cell(image: np.ndarray, cell: GridCell, pad: int = 3) -> np.ndarray:
    x1 = min(cell.x1 + pad, cell.x2 - 1)
    y1 = min(cell.y1 + pad, cell.y2 - 1)
    x2 = max(cell.x2 - pad, cell.x1 + 1)
    y2 = max(cell.y2 - pad, cell.y1 + 1)
    return image[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]


def _first_row_is_header(
    image: np.ndarray,
    cells: list[GridCell],
    columns: list[ColumnSpec],
    ocr: OCRAdapter,
    thresholds_empty: float,
) -> bool:
    """첫 행 셀 OCR 결과가 설정된 머리글과 겹치는지 확인."""
    row_cells = sorted((c for c in cells if c.row == 0), key=lambda c: c.col)
    if len(row_cells) != len(columns):
        return False
    matched = 0
    for cell, column in zip(row_cells, columns):
        crop = _crop_cell(image, cell)
        if not _cell_has_ink(crop, thresholds_empty):
            continue
        text = re.sub(r"\s+", "", ocr.recognize(crop, "text").text)
        if re.sub(r"\s+", "", column.name) in text:
            matched += 1
    return matched >= max(2, len(columns) // 2)


def _parse_page_totals(
    lines: list[dict], table_bottom: float
) -> tuple[int, int] | None:
    """표 아래 '페이지 합계' 줄에서 (입금 합계, 출금 합계)를 읽는다."""
    footer = [line for line in lines if line["y1"] >= table_bottom - 5]
    total_line = next(
        (line for line in footer if "합계" in re.sub(r"\s+", "", line["text"])),
        None,
    )
    if total_line is None:
        return None
    center_y = (total_line["y1"] + total_line["y2"]) / 2.0
    same_band = [
        line
        for line in footer
        if abs((line["y1"] + line["y2"]) / 2.0 - center_y) <= max(30.0, total_line["y2"] - total_line["y1"])
    ]
    same_band.sort(key=lambda line: line["x1"])
    numbers: list[int] = []
    for line in same_band:
        for token in re.findall(r"\d[\d,]*", line["text"]):
            value = normalize_money(token)
            if value is not None:
                numbers.append(int(value))
    if len(numbers) < 2:
        return None
    return numbers[0], numbers[1]


def _load_corrections(path: str | Path | None) -> dict[tuple[int, int, str], str]:
    """사람이 확정한 값 파일(JSON)을 읽는다."""
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    result: dict[tuple[int, int, str], str] = {}
    for item in data.get("corrections", data if isinstance(data, list) else []):
        key = (int(item["page"]), int(item["row"]), str(item["column"]))
        result[key] = str(item["value"])
    return result


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_info(cfg: AppConfig, ocr1: OCRAdapter, ocr2: OCRAdapter) -> list[tuple[str, str]]:
    def pkg_version(name: str) -> str:
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            return "n/a"

    info: list[tuple[str, str]] = [
        ("RapidOCR 모델", ocr1.model_name),
        ("RapidOCR 모델 SHA256", _file_sha256(cfg.models.rapidocr_rec_model)),
        ("RapidOCR 사전 SHA256", _file_sha256(cfg.models.rapidocr_rec_keys)),
        ("Tesseract 언어", cfg.models.tesseract_lang),
        ("Tesseract tessdata", str(cfg.models.tesseract_tessdata_dir)),
    ]
    for name in ("kor", "eng", "osd"):
        path = cfg.models.tesseract_tessdata_dir / f"{name}.traineddata"
        if path.is_file():
            info.append((f"tessdata_best {name} SHA256", _file_sha256(path)))
    for package in (
        "rapidocr_onnxruntime",
        "onnxruntime",
        "opencv-python",
        "pytesseract",
        "pypdfium2",
        "openpyxl",
    ):
        info.append((f"패키지 {package}", pkg_version(package)))
    try:
        import pytesseract

        version = str(pytesseract.get_tesseract_version())
        info.append(("Tesseract 버전", version.splitlines()[0]))
    except Exception:  # noqa: BLE001
        info.append(("Tesseract 버전", "unavailable"))
    try:
        from .ocr.tesseract_adapter import find_tesseract

        exe = find_tesseract()
        output = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=10, check=False
        ).stdout
        info.append(("tesseract.exe", output.splitlines()[0] if output else "unavailable"))
    except Exception:  # noqa: BLE001
        pass
    return info


def run_pipeline(
    input_path: str | Path,
    output_path: str | Path,
    config_path: str | Path | None = None,
    account_id: str | None = None,
    dpi: int = 300,
    diagnose: bool = False,
    corrections_path: str | Path | None = None,
) -> dict:
    """전체 OCR 변환 파이프라인을 실행하고 요약 지표를 반환."""
    cfg = load_config(config_path)
    if tuple(cfg.models.ocr_engines) != ("rapidocr", "tesseract"):
        raise ValueError(
            f"unsupported ocr_engines: {cfg.models.ocr_engines} (two-engine consensus supports rapidocr, tesseract)"
        )
    thresholds = cfg.thresholds
    columns = cfg.columns
    header_names = [c.name for c in columns]
    role_dep = cfg.role_index("deposit")
    role_wd = cfg.role_index("withdrawal")
    role_bal = cfg.role_index("balance")
    role_date = cfg.role_index("date")

    ocr1 = RapidOCRAdapter(cfg.models.rapidocr_rec_model, cfg.models.rapidocr_rec_keys)
    ocr2 = TesseractAdapter(cfg.models.tesseract_tessdata_dir, cfg.models.tesseract_lang)

    input_p = Path(input_path)
    pdf_document = None
    if input_p.is_file() and input_p.suffix.lower() == ".pdf":
        pdf_document, sources = _load_pdf_pages(input_p, dpi)
    else:
        sources = _load_image_pages(input_p, dpi, account_id)
    logger.info("Pages loaded: count=%s dpi=%s", len(sources), dpi)

    corrections = _load_corrections(corrections_path)

    transaction_rows: list[list] = []
    mismatch_cells: set[tuple[int, int]] = set()
    review_rows: list[list] = []
    verify_rows: list[list] = []
    diagnostics: list[dict] = []

    col_cell_counts = {c.name: 0 for c in columns}
    col_mismatch_counts = {c.name: 0 for c in columns}
    auto_cell_count = 0
    review_count = 0
    prev_balance: float | None = None
    prev_date: str | None = None

    for source in sources:
        page_no = source.page_number
        prep = preprocess(
            source.image,
            tessdata_dir=cfg.models.tesseract_tessdata_dir,
            thresholds=thresholds,
        )
        grid = detect_grid(
            prep.image,
            expected_cols=len(columns),
            thresholds=thresholds,
            ocr=ocr1,
            header_names=header_names,
        )
        lines = ocr1.recognize_lines(prep.image)
        diag = {
            "page": page_no,
            "source": source.source_name,
            "resolution": [int(source.image.shape[1]), int(source.image.shape[0])],
            "dpi": source.dpi,
            "grid_lines": grid.has_grid_lines,
            "rows": grid.n_rows,
            "cols": grid.n_cols,
            "tilt_deg": round(prep.tilt_angle_deg, 3),
            "residual_tilt_deg": round(prep.residual_tilt_deg, 3),
            "rotated_90": prep.is_rotated_90,
            "rotated_180": prep.is_rotated_180,
            "watermark": {
                "removed": prep.watermark_removed,
                "light_pixel_ratio": round(prep.watermark_info.get("light_pixel_ratio", 0.0), 4),
                "flat_light_ratio": round(prep.watermark_info.get("flat_light_ratio", 0.0), 4),
                "dominant_color": prep.watermark_info.get("dominant_color"),
                "has_diagonal_pattern": prep.watermark_info.get("has_diagonal_pattern", False),
                "dark_pixel_loss_ratio": round(prep.dark_pixel_loss_ratio, 4),
            },
            "preprocess_error": prep.structure_error,
            "grid_error": grid.structure_error,
        }
        diagnostics.append(diag)

        if diagnose:
            continue

        if prep.structure_error or grid.structure_error:
            reason = prep.structure_error or grid.structure_error
            verify_rows.append([page_no, "", "구조 오류", "", reason])
            logger.warning("Page skipped: page=%s reason=%s", page_no, reason)
            continue

        if prep.dark_pixel_loss_ratio > thresholds.watermark_dark_loss_max:
            verify_rows.append(
                [
                    page_no,
                    "",
                    "워터마크 제거 손실 초과",
                    "",
                    f"dark_pixel_loss_ratio={prep.dark_pixel_loss_ratio:.4f}",
                ]
            )
            logger.warning("Page skipped: page=%s watermark loss too large", page_no)
            continue

        if not grid.cells:
            verify_rows.append([page_no, "", "구조 오류", "", "no cells detected"])
            continue

        # 격자 검출은 머리글 행을 첫 행으로 포함하고, 격자 없는 검출은 머리글을 이미 제외한다.
        header_row = 0 if grid.has_grid_lines else None
        data_rows = sorted({c.row for c in grid.cells if c.row != header_row})
        page_auto_rows = 0
        page_dep_sum = 0
        page_wd_sum = 0
        page_dep_known = True
        page_wd_known = True
        footer_y1: float | None = None

        for row_no, grid_row in enumerate(data_rows, start=1):
            row_cells = sorted((c for c in grid.cells if c.row == grid_row), key=lambda c: c.col)
            if len(row_cells) != len(columns):
                verify_rows.append([page_no, row_no, "구조 오류", "", "row column count mismatch"])
                continue

            # 셀별 이중 OCR 및 판정
            judgments: list[CellJudgment] = []
            text_layer: list[str] = []
            raw1: list[str] = []
            raw2: list[str] = []
            for cell, column in zip(row_cells, columns):
                crop = _crop_cell(prep.image, cell)
                if not _cell_has_ink(crop, thresholds.empty_ink_ratio):
                    r1 = OCRResult("", 1.0)
                    r2 = OCRResult("", 1.0)
                else:
                    r1 = ocr1.recognize(crop, column.type)
                    r2 = ocr2.recognize(crop, column.type)
                judgment = judge_cell(r1.text, r2.text, cell_type=column.type)
                judgments.append(judgment)
                raw1.append(r1.text)
                raw2.append(r2.text)
                if source.pdf_page is not None:
                    text_layer.append(
                        text_layer_cell(source.pdf_page, cell.x1, cell.y1, cell.x2, cell.y2, column.type)
                    )
                else:
                    text_layer.append("")

                correction = corrections.get((page_no, row_no, column.name))
                if correction is not None:
                    normalized = _normalize_cell(correction, column.type)
                    if normalized is not None:
                        judgments[-1] = CellJudgment(
                            is_match=True,
                            value1=judgment.value1,
                            value2=judgment.value2,
                            normalized_value=normalized,
                            cell_type=column.type,
                            reason="confirmed",
                        )

            # 완전히 빈 행은 건너뛴다.
            if all(j.normalized_value in (None, "") and not raw1[i].strip() and not raw2[i].strip() for i, j in enumerate(judgments)):
                continue
            # 격자 없는 표에서는 페이지 합계 줄이 마지막 행으로 잡히므로 거래 행에서 제외한다.
            if any("합계" in re.sub(r"\s+", "", raw1[i]) for i in range(len(columns))):
                footer_y1 = float(min(cell.y1 for cell in row_cells))
                continue

            # 값 정리: 일치(또는 확정) 셀은 문자열 값, 불일치는 None, 빈 셀 확정은 ""
            values: list[str | None] = []
            for column, j in zip(columns, judgments):
                if j.is_match and j.normalized_value is not None:
                    values.append(j.normalized_value)
                else:
                    values.append(None)

            def money_value(idx: int | None) -> float | None:
                if idx is None or values[idx] is None:
                    return None
                if values[idx] == "":
                    return 0.0
                return float(values[idx])  # type: ignore[arg-type]

            dep = money_value(role_dep)
            wd = money_value(role_wd)
            bal = money_value(role_bal)

            # 행 잔액 검산
            row_verify_passed: bool | None = None  # None = 검산 불가(기준 행)
            expected: dict[int, str] = {}
            verify_reason: str | None = None
            row_diff: float | None = None

            if role_bal is not None:
                if prev_balance is not None and dep is not None and wd is not None and bal is not None:
                    result = verify_balance_row(prev_balance, dep, wd, bal)
                    row_verify_passed = result.passed
                    row_diff = result.difference
                    if result.passed and page_no > 1 and row_no == 1:
                        verify_rows.append([page_no, row_no, "페이지 연결", 0, ""])
                    if not result.passed:
                        verify_reason = result.reason
                        verify_rows.append([page_no, row_no, "행 잔액", round(result.difference or 0.0, 2), result.reason])
                        if role_bal is not None:
                            expected[role_bal] = f"{prev_balance + dep - wd:.0f}"
                        if role_dep is not None:
                            expected[role_dep] = f"{bal - prev_balance + wd:.0f}"
                        if role_wd is not None:
                            expected[role_wd] = f"{prev_balance + dep - bal:.0f}"
                elif prev_balance is not None and bal is None:
                    verify_reason = "현재 잔액 미확정"
                    row_verify_passed = False
                    verify_rows.append([page_no, row_no, "행 잔액", "", verify_reason])
                    if dep is not None and wd is not None:
                        expected[role_bal] = f"{prev_balance + dep - wd:.0f}"
                elif prev_balance is None:
                    # 문서 첫 행(또는 앞 행 잔액 미확정)은 기준 잔액으로 잡는다.
                    if bal is not None:
                        row_verify_passed = True
                    else:
                        row_verify_passed = False
                        verify_reason = "기준 잔액 미확정"
                        verify_rows.append([page_no, row_no, "행 잔액", "", verify_reason])
                        if dep is not None and wd is not None:
                            expected[role_bal] = f"{dep - wd:.0f}"
                else:
                    # 입금/출금 중 하나가 미확정이면 검산 불가 -> 해당 금액셀은 입력 보류
                    row_verify_passed = False
                    verify_reason = "입출금 미확정으로 검산 불가"
                    verify_rows.append([page_no, row_no, "행 잔액", "", verify_reason])

                # 다음 행 검산을 위한 기준 잔액 갱신
                if bal is not None:
                    prev_balance = bal
                elif prev_balance is not None:
                    verify_rows.append([page_no, row_no, "행 잔액", "", "잔액 미확정으로 다음 행 연결 끊김"])
                    prev_balance = None

            # 날짜 순서 검사
            date_ok = True
            if role_date is not None:
                date_val = values[role_date]
                if date_val:
                    order_results = verify_date_order([prev_date, date_val]) if prev_date else []
                    if order_results and not order_results[-1].passed:
                        date_ok = False
                        verify_rows.append([page_no, row_no, "날짜 순서", "", order_results[-1].reason])

            # 거래내역 행에 입력할 값 결정
            row_out: list = [page_no, row_no]
            entered = 0
            for idx, (column, j) in enumerate(zip(columns, judgments)):
                value = values[idx]
                should_review = False
                review_reason = j.reason
                cell_expected = expected.get(idx, "")

                if value is None:
                    should_review = True
                elif value == "":
                    # 두 모델 모두 빈 값을 읽은 셀은 검산 실패 행이어도 검수 대상이 아니다.
                    should_review = False
                elif column.type == "money" and row_verify_passed is False:
                    should_review = True
                    review_reason = verify_reason or "잔액 검산 실패"
                    if j.reason == "confirmed":
                        review_reason = "확정값 검산 실패"
                elif column.type == "date" and not date_ok:
                    should_review = True
                    review_reason = "날짜 순서 오류"

                col_cell_counts[column.name] += 1
                if value is None:
                    col_mismatch_counts[column.name] += 1

                if should_review:
                    review_count += 1
                    col_offset = 2 + idx
                    mismatch_cells.add((len(transaction_rows), col_offset))
                    status = "확정(검산 실패)" if j.reason == "confirmed" else "미확정"
                    review_rows.append(
                        [
                            page_no,
                            row_no,
                            column.name,
                            raw1[idx].strip(),
                            raw2[idx].strip(),
                            text_layer[idx],
                            cell_expected,
                            value if j.reason == "confirmed" else "",
                            status,
                        ]
                    )
                    row_out.append(None)
                elif value == "":
                    row_out.append(None)
                else:
                    auto_cell_count += 1
                    entered += 1
                    if column.type == "money":
                        row_out.append(int(float(value)))
                    elif column.type == "date":
                        row_out.append(datetime.strptime(value, "%Y-%m-%d").date())
                    else:
                        row_out.append(value)

            transaction_rows.append(row_out)
            if entered > 0:
                # 입력된 행 기준으로 날짜/페이지 합계 갱신
                if role_date is not None and values[role_date] and date_ok:
                    prev_date = values[role_date]
                if role_dep is not None:
                    dep_val = money_value(role_dep)
                    if dep_val is None:
                        page_dep_known = False
                    else:
                        page_dep_sum += int(dep_val)
                if role_wd is not None:
                    wd_val = money_value(role_wd)
                    if wd_val is None:
                        page_wd_known = False
                    else:
                        page_wd_sum += int(wd_val)
                page_auto_rows += 1

        # 페이지 합계 검사
        if role_dep is not None and role_wd is not None:
            table_bottom = (
                footer_y1 - 5.0
                if footer_y1 is not None
                else float(grid.row_boundaries[-1]) if grid.row_boundaries else 0.0
            )
            totals = _parse_page_totals(lines, table_bottom)
            if totals is None:
                verify_rows.append([page_no, "", "페이지 합계", "", "페이지 합계를 읽지 못함"])
            else:
                ocr_dep_sum, ocr_wd_sum = totals
                dep_diff = (page_dep_sum - ocr_dep_sum) if page_dep_known else None
                wd_diff = (page_wd_sum - ocr_wd_sum) if page_wd_known else None
                ok_dep = dep_diff == 0
                ok_wd = wd_diff == 0
                if ok_dep and ok_wd:
                    verify_rows.append([page_no, "", "페이지 합계", 0, ""])
                else:
                    reasons = []
                    if not ok_dep:
                        reasons.append("입금 합계 차이")
                    if not ok_wd:
                        reasons.append("출금 합계 차이")
                    verify_rows.append(
                        [
                            page_no,
                            "",
                            "페이지 합계",
                            dep_diff if dep_diff is not None else "",
                            ", ".join(reasons),
                        ]
                    )

        logger.info(
            "Page processed: page=%s rows_auto=%s rows_total=%s",
            page_no,
            page_auto_rows,
            len(data_rows),
        )

    if diagnose:
        if pdf_document is not None:
            pdf_document.close()
        return {"diagnostics": diagnostics}

    if pdf_document is not None:
        pdf_document.close()

    # 페이지 번호 연속성과 행 중복 검사
    page_numbers = [s.page_number for s in sources]
    expected_numbers = list(range(1, len(page_numbers) + 1))
    if page_numbers != expected_numbers:
        verify_rows.append(
            [None, None, "페이지 누락", "", f"pages={page_numbers}"]
        )
    signatures = [
        (row[2], row[3], row[4], row[5], row[6], row[7] if len(row) > 7 else None)
        for row in transaction_rows
    ]
    for dup_idx in detect_duplicate_rows(signatures):
        verify_rows.append(
            [transaction_rows[dup_idx][0], transaction_rows[dup_idx][1], "행 중복", "", "중복 행 감지"]
        )

    # 열 종류별 불일치율
    column_stats = []
    for column in columns:
        total = col_cell_counts[column.name]
        mismatch = col_mismatch_counts[column.name]
        rate = round(mismatch / total, 4) if total else 0.0
        column_stats.append({"column": column.name, "cells": total, "mismatch": mismatch, "mismatch_rate": rate})
        logger.info(
            "Column stats: column=%s cells=%s mismatch=%s rate=%.4f",
            column.name,
            total,
            mismatch,
            rate,
        )
    total_cells = sum(col_cell_counts.values())
    total_mismatch = sum(col_mismatch_counts.values())
    logger.info(
        "Pipeline complete: pages=%s rows=%s auto_cells=%s reviews=%s cell_mismatch_rate=%.4f",
        len(sources),
        len(transaction_rows),
        auto_cell_count,
        review_count,
        (total_mismatch / total_cells) if total_cells else 0.0,
    )

    exec_info = {
        "page_count": len(sources),
        "row_count": len(transaction_rows),
        "ocr_engine_1": f"RapidOCR ({ocr1.model_name})",
        "ocr_engine_2": f"Tesseract ({cfg.models.tesseract_lang})",
        "auto_input_count": auto_cell_count,
        "review_count": review_count,
        "dpi": dpi,
        "input": str(input_path),
        "total_cells": total_cells,
        "total_mismatch": total_mismatch,
        "cell_mismatch_rate": round((total_mismatch / total_cells) if total_cells else 0.0, 4),
        "column_stats": column_stats,
        "extra": _model_info(cfg, ocr1, ocr2),
    }

    formats: list[str | None] = [None, None]
    formats += [
        "yyyy-mm-dd" if c.type == "date" else "#,##0" if c.type == "money" else None
        for c in columns
    ]

    export_excel(
        output_path=output_path,
        sheet_transaction={
            "headers": ["페이지", "원본 행"] + header_names,
            "rows": transaction_rows,
            "highlight": mismatch_cells,
            "formats": formats,
        },
        sheet_review={
            "headers": [
                "페이지",
                "행",
                "열",
                "OCR1 후보",
                "OCR2 후보",
                "텍스트레이어 후보",
                "검산 예상값",
                "확정값",
                "처리상태",
            ],
            "rows": review_rows,
        },
        sheet_verify={
            "headers": ["페이지", "행", "구분", "차이", "실패 사유"],
            "rows": verify_rows,
        },
        sheet_exec_info=exec_info,
    )
    return {"exec_info": exec_info, "diagnostics": diagnostics, "transaction_rows": transaction_rows}


def main() -> None:
    """CLI 진입점."""
    parser = argparse.ArgumentParser(description="Bank statement OCR converter (local only)")
    parser.add_argument("--input", "--data", dest="input", required=True, help="입력 PDF 파일 또는 이미지 폴더")
    parser.add_argument("--output", required=True, help="출력 .xlsx 파일 경로")
    parser.add_argument("--config", default=None, help="설정 YAML 경로 (기본: config.yaml)")
    parser.add_argument("--account", default=None, help="처리할 계좌 ID (이미지 폴더 입력)")
    parser.add_argument("--dpi", type=int, default=300, help="렌더링/처리 해상도 (기본: 300)")
    parser.add_argument("--diagnose", action="store_true", help="진단 정보만 출력 (거래값 제외)")
    parser.add_argument("--diagnose-json", default=None, help="진단 결과 JSON 저장 경로")
    parser.add_argument("--corrections", default=None, help="사람이 확정한 값 JSON 경로")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.diagnose:
        result = run_pipeline(
            input_path=args.input,
            output_path=args.output,
            config_path=args.config,
            account_id=args.account,
            dpi=args.dpi,
            diagnose=True,
        )
        diagnostics = result["diagnostics"]
        for diag in diagnostics:
            wm = diag["watermark"]
            print(
                f"page={diag['page']} res={diag['resolution'][0]}x{diag['resolution'][1]} "
                f"dpi={diag['dpi']} grid_lines={diag['grid_lines']} rows={diag['rows']} cols={diag['cols']} "
                f"tilt_deg={diag['tilt_deg']} residual_deg={diag['residual_tilt_deg']} "
                f"light_ratio={wm['light_pixel_ratio']} dominant_color={wm['dominant_color']} "
                f"diagonal={wm['has_diagonal_pattern']}"
            )
        if args.diagnose_json:
            Path(args.diagnose_json).write_text(
                json.dumps(diagnostics, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return

    run_pipeline(
        input_path=args.input,
        output_path=args.output,
        config_path=args.config,
        account_id=args.account,
        dpi=args.dpi,
        corrections_path=args.corrections,
    )


if __name__ == "__main__":
    main()
