"""main.py - 은행 거래내역 OCR 변환 진입점.

입력(PDF 또는 이미지 폴더) → 페이지 렌더링 → 전처리 → 격자 검출 →
셀 다중 OCR → 일치 판정 → 잔액 검산 → 엑셀(4시트) 출력 파이프라인.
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
import time
from typing import Callable

import cv2
import numpy as np

from .config import AppConfig, CellType, ColumnSpec, load_config
from .dataset import load_dataset
from .export import export_excel
from .grid import GridCell, GridResult, detect_grid
from .judge import (
    CellJudgment,
    judge_cell,
    judge_cell_majority,
    normalize_date,
    normalize_money,
    normalize_text,
)
from .ocr import EasyOCRAdapter, OCRAdapter, OCRResult, RapidOCRAdapter, TesseractAdapter
from .pdf_input import render_pdf, text_layer_cell
from .preprocess import load_image, preprocess
from .progress import progress
from .verify import detect_duplicate_rows, verify_balance_row, verify_date_order
from . import silent_log

logger = logging.getLogger(__name__)

HIGH_RESOLUTION_DPI = 400
GRID_ALIGNMENT_MAX_CELL_RATIO = 0.1
CELL_ALIGNMENT_MIN_IOU = 0.8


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


def _match_high_resolution_sources(
    sources: list[PageSource], high_resolution_sources: list[PageSource]
) -> dict[str, PageSource]:
    source_accounts = {source.source_name.partition("/")[0] for source in sources}
    high_accounts = {source.source_name.partition("/")[0] for source in high_resolution_sources}
    high_by_account_page = {
        (source.source_name.partition("/")[0], source.page_number): source
        for source in high_resolution_sources
    }
    if source_accounts == high_accounts:
        return {
            source.source_name: high_by_account_page[(source.source_name.partition("/")[0], source.page_number)]
            for source in sources
            if (source.source_name.partition("/")[0], source.page_number) in high_by_account_page
        }

    source_pages = [source.page_number for source in sources]
    high_pages = [source.page_number for source in high_resolution_sources]
    if (
        len(source_accounts) == 1
        and len(high_accounts) == 1
        and len(set(source_pages)) == len(source_pages)
        and set(source_pages) == set(high_pages)
        and len(set(high_pages)) == len(high_pages)
    ):
        high_by_page = {source.page_number: source for source in high_resolution_sources}
        return {source.source_name: high_by_page[source.page_number] for source in sources}
    return {}


def _normalize_cell(text: str, cell_type: str) -> str | None:
    if cell_type == "date":
        return normalize_date(text)
    if cell_type == "money":
        return normalize_money(text)
    return normalize_text(text) or None


def _choose_unique_candidate(candidates: list[str], is_valid: Callable[[str], bool]) -> str | None:
    valid = [candidate for candidate in dict.fromkeys(candidates) if is_valid(candidate)]
    return valid[0] if len(valid) == 1 else None


def _candidate_group_id(
    column: ColumnSpec,
    raw1: str,
    raw2: str,
    raw3: str | None = None,
) -> str:
    candidates = [
        candidate
        for raw in (raw1, raw2, raw3)
        if raw is not None
        if (candidate := (_normalize_cell(raw, column.type) or normalize_text(raw)))
    ]
    unique_candidates = sorted(set(candidates))
    if len(unique_candidates) < 2:
        return ""
    group_key = "\0".join((column.name, column.type, *unique_candidates))
    return hashlib.sha256(group_key.encode("utf-8")).hexdigest()[:16]


def _correction_for_cell(
    corrections: dict[tuple[int, int, str], str],
    group_corrections: dict[str, str],
    key: tuple[int, int, str],
    group_id: str,
) -> str | None:
    correction = corrections.get(key)
    return correction if correction is not None else group_corrections.get(group_id)


def _normalized_grid_errors(
    lower_size: tuple[int, int],
    lower_grid: GridResult,
    higher_size: tuple[int, int],
    higher_grid: GridResult,
) -> tuple[float, float] | None:
    if (
        lower_grid.structure_error
        or higher_grid.structure_error
        or lower_grid.n_rows != higher_grid.n_rows
        or lower_grid.n_cols != higher_grid.n_cols
        or len(lower_grid.row_boundaries) != len(higher_grid.row_boundaries)
        or len(lower_grid.col_boundaries) != len(higher_grid.col_boundaries)
        or len(lower_grid.row_boundaries) < 2
        or len(lower_grid.col_boundaries) < 2
    ):
        return None

    lower_width, lower_height = lower_size
    higher_width, higher_height = higher_size
    row_height = float(np.median(np.diff(lower_grid.row_boundaries)))
    col_width = float(np.median(np.diff(lower_grid.col_boundaries)))
    if min(lower_width, lower_height, higher_width, higher_height, row_height, col_width) <= 0:
        return None

    y_error = max(
        abs(a / lower_height - b / higher_height)
        for a, b in zip(lower_grid.row_boundaries, higher_grid.row_boundaries)
    ) * lower_height / row_height
    x_error = max(
        abs(a / lower_width - b / higher_width)
        for a, b in zip(lower_grid.col_boundaries, higher_grid.col_boundaries)
    ) * lower_width / col_width
    return y_error, x_error


def _map_cell_to_high_resolution(
    cell: GridCell,
    lower_size: tuple[int, int],
    higher_size: tuple[int, int],
    higher_grid: GridResult,
    min_iou: float = 0.8,
) -> GridCell | None:
    lower_width, lower_height = lower_size
    higher_width, higher_height = higher_size
    if min(lower_width, lower_height) <= 0:
        return None
    target = (
        cell.x1 * higher_width / lower_width,
        cell.y1 * higher_height / lower_height,
        cell.x2 * higher_width / lower_width,
        cell.y2 * higher_height / lower_height,
    )
    candidates = [candidate for candidate in higher_grid.cells if (candidate.row, candidate.col) == (cell.row, cell.col)]
    if len(candidates) != 1:
        return None
    candidate = candidates[0]
    intersection_width = max(0.0, min(target[2], candidate.x2) - max(target[0], candidate.x1))
    intersection_height = max(0.0, min(target[3], candidate.y2) - max(target[1], candidate.y1))
    intersection = intersection_width * intersection_height
    target_area = max(0.0, target[2] - target[0]) * max(0.0, target[3] - target[1])
    candidate_area = max(0, candidate.x2 - candidate.x1) * max(0, candidate.y2 - candidate.y1)
    union = target_area + candidate_area - intersection
    if union <= 0 or intersection / union < min_iou:
        return None
    return candidate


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


def _load_correction_data(
    path: str | Path | None,
) -> tuple[dict[tuple[int, int, str], str], dict[str, str]]:
    """행별·후보 그룹별 사람이 확정한 값 파일(JSON)을 읽는다."""
    if not path:
        return {}, {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    result: dict[tuple[int, int, str], str] = {}
    correction_items = data if isinstance(data, list) else data.get("corrections", [])
    for item in correction_items:
        key = (int(item["page"]), int(item["row"]), str(item["column"]))
        result[key] = str(item["value"])
    group_items = [] if isinstance(data, list) else data.get("candidate_groups", [])
    groups = {str(item["id"]): str(item["value"]) for item in group_items}
    return result, groups


def _load_corrections(path: str | Path | None) -> dict[tuple[int, int, str], str]:
    """사람이 확정한 행별 값 파일(JSON)을 읽는다."""
    return _load_correction_data(path)[0]


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_info(
    cfg: AppConfig,
    ocr1: OCRAdapter,
    ocr2: OCRAdapter | None,
    ocr3: OCRAdapter | None = None,
) -> list[tuple[str, str]]:
    def pkg_version(name: str) -> str:
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            return "n/a"

    if len(cfg.models.ocr_engines) == 1:
        engine = cfg.models.ocr_engines[0]
        if engine == "rapidocr":
            return [
                ("RapidOCR 모델", ocr1.model_name),
                ("RapidOCR 모델 SHA256", _file_sha256(cfg.models.rapidocr_rec_model)),
                ("RapidOCR 사전 SHA256", _file_sha256(cfg.models.rapidocr_rec_keys)),
                ("패키지 rapidocr_onnxruntime", pkg_version("rapidocr_onnxruntime")),
                ("패키지 onnxruntime", pkg_version("onnxruntime")),
            ]
        if engine == "tesseract":
            info = [
                ("Tesseract 언어", cfg.models.tesseract_lang),
                ("Tesseract tessdata", str(cfg.models.tesseract_tessdata_dir)),
                ("패키지 pytesseract", pkg_version("pytesseract")),
            ]
            for name in ("kor", "eng", "osd"):
                path = cfg.models.tesseract_tessdata_dir / f"{name}.traineddata"
                if path.is_file():
                    info.append((f"tessdata_best {name} SHA256", _file_sha256(path)))
            return info
        return [
            ("EasyOCR 모델", ocr1.model_name),
            ("EasyOCR 모델 SHA256", _file_sha256(cfg.models.easyocr_model_dir / "korean_g2.pth")),
            ("패키지 easyocr", pkg_version("easyocr")),
            ("패키지 torch", pkg_version("torch")),
        ]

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
    if ocr3 is not None:
        info.extend(
            [
                ("EasyOCR 모델", ocr3.model_name),
                ("EasyOCR 모델 SHA256", _file_sha256(ocr3.model_path)),
                ("패키지 easyocr", pkg_version("easyocr")),
                ("패키지 torch", pkg_version("torch")),
            ]
        )
    try:
        import pytesseract

        version = str(pytesseract.get_tesseract_version())
        info.append(("Tesseract 버전", version.splitlines()[0]))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Tesseract version unavailable: %s", exc)
        info.append(("Tesseract 버전", "unavailable"))
    try:
        from .ocr.tesseract_adapter import find_tesseract

        exe = find_tesseract()
        output = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=10, check=False
        ).stdout
        info.append(("tesseract.exe", output.splitlines()[0] if output else "unavailable"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Tesseract executable version unavailable: %s", exc)
    return info


def _log_page_completion(
    page_number: int,
    elapsed_seconds: float,
    rows: int,
    auto_rows: int,
    total_rows: int,
    auto_cells: int,
    reviews: int,
    status: str,
) -> None:
    logger.info(
        "Page completed: page=%s elapsed_seconds=%.3f rows=%s auto_rows=%s total_rows=%s auto_cells=%s reviews=%s status=%s",
        page_number,
        elapsed_seconds,
        rows,
        auto_rows,
        total_rows,
        auto_cells,
        reviews,
        status,
    )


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
    pipeline_started = time.monotonic()
    stage_started = time.monotonic()
    logger.info("Stage started: stage=configuration")
    cfg = load_config(config_path)
    logger.info("Stage completed: stage=configuration elapsed_seconds=%.3f", time.monotonic() - stage_started)
    if tuple(cfg.models.ocr_engines) not in (
        ("rapidocr",),
        ("tesseract",),
        ("easyocr",),
        ("rapidocr", "tesseract"),
        ("rapidocr", "tesseract", "easyocr"),
    ):
        raise ValueError(
            f"unsupported ocr_engines: {cfg.models.ocr_engines}"
        )
    single_engine = len(cfg.models.ocr_engines) == 1
    thresholds = cfg.thresholds
    columns = cfg.columns
    header_names = [c.name for c in columns]
    role_dep = cfg.role_index("deposit")
    role_wd = cfg.role_index("withdrawal")
    role_bal = cfg.role_index("balance")
    role_date = cfg.role_index("date")

    stage_started = time.monotonic()
    logger.info("Stage started: stage=ocr_engine_setup")
    if single_engine:
        engine = cfg.models.ocr_engines[0]
        if engine == "rapidocr":
            ocr1 = RapidOCRAdapter(cfg.models.rapidocr_rec_model, cfg.models.rapidocr_rec_keys)
        elif engine == "tesseract":
            ocr1 = TesseractAdapter(cfg.models.tesseract_tessdata_dir, cfg.models.tesseract_lang)
        else:
            ocr1 = EasyOCRAdapter(cfg.models.easyocr_model_dir)
        ocr2 = None
        ocr3 = None
    else:
        ocr1 = RapidOCRAdapter(cfg.models.rapidocr_rec_model, cfg.models.rapidocr_rec_keys)
        ocr2 = TesseractAdapter(cfg.models.tesseract_tessdata_dir, cfg.models.tesseract_lang)
        ocr3 = EasyOCRAdapter(cfg.models.easyocr_model_dir) if len(cfg.models.ocr_engines) == 3 else None
    logger.info("Stage completed: stage=ocr_engine_setup elapsed_seconds=%.3f", time.monotonic() - stage_started)

    input_p = Path(input_path)
    pdf_document = None
    high_res_pdf_document = None
    stage_started = time.monotonic()
    logger.info("Stage started: stage=load_pages dpi=%s", dpi)
    if input_p.is_file() and input_p.suffix.lower() == ".pdf":
        pdf_document, sources = _load_pdf_pages(input_p, dpi)
        if dpi < HIGH_RESOLUTION_DPI:
            high_res_pdf_document, high_res_sources = _load_pdf_pages(input_p, HIGH_RESOLUTION_DPI)
        else:
            high_res_sources = []
    else:
        sources = _load_image_pages(input_p, dpi, account_id)
        if dpi < HIGH_RESOLUTION_DPI:
            try:
                high_res_sources = _load_image_pages(input_p, HIGH_RESOLUTION_DPI, account_id)
            except ValueError:
                high_res_sources = []
        else:
            high_res_sources = []
    high_res_source_map = _match_high_resolution_sources(sources, high_res_sources)
    logger.info("Pages loaded: count=%s dpi=%s", len(sources), dpi)
    logger.info("High-resolution pages loaded: count=%s dpi=%s", len(high_res_sources), HIGH_RESOLUTION_DPI)
    logger.info(
        "Stage completed: stage=load_pages pages=%s high_resolution_pages=%s elapsed_seconds=%.3f",
        len(sources),
        len(high_res_sources),
        time.monotonic() - stage_started,
    )

    corrections, candidate_group_corrections = _load_correction_data(corrections_path)

    transaction_rows: list[list] = []
    mismatch_cells: set[tuple[int, int]] = set()
    review_rows: list[list] = []
    verify_rows: list[list] = []
    diagnostics: list[dict] = []

    col_cell_counts = {c.name: 0 for c in columns}
    col_mismatch_counts = {c.name: 0 for c in columns}
    auto_cell_count = 0
    review_count = 0
    if single_engine:
        review_headers = ["페이지", "행", "열", "OCR 후보", "처리상태"]
    else:
        review_headers = ["페이지", "행", "열", "OCR1 후보", "OCR2 후보"]
        if ocr3 is not None:
            review_headers.append("OCR3 후보")
        review_headers.extend(
            [
                "OCR1 400dpi 후보",
                "OCR2 400dpi 후보",
                "텍스트레이어 후보",
                "검산 예상값",
                "확정값",
                "처리상태",
                "후보그룹ID",
            ]
        )
    prev_balance: float | None = None
    prev_date: str | None = None
    high_res_aligned_pages = 0
    high_res_skipped_pages = 0
    high_res_review_cells = 0

    page_processing_started = time.monotonic()
    logger.info("Stage started: stage=process_pages pages=%s", len(sources))
    for source in progress(sources, total=len(sources), description="Pages", unit="page"):
        page_no = source.page_number
        page_started = time.monotonic()
        page_transaction_start = len(transaction_rows)
        page_auto_cell_start = auto_cell_count
        page_review_start = review_count
        logger.info("Page started: page=%s dpi=%s", page_no, source.dpi)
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
        high_res_source = high_res_source_map.get(source.source_name)
        high_res_prep = None
        high_res_grid = None
        high_res_size = None
        high_res_alignment_error = None
        if high_res_source is not None:
            high_res_prep = preprocess(
                high_res_source.image,
                tessdata_dir=cfg.models.tesseract_tessdata_dir,
                thresholds=thresholds,
            )
            high_res_grid = detect_grid(
                high_res_prep.image,
                expected_cols=len(columns),
                thresholds=thresholds,
                ocr=ocr1,
                header_names=header_names,
            )
            high_res_size = (high_res_prep.image.shape[1], high_res_prep.image.shape[0])
            high_res_alignment_error = _normalized_grid_errors(
                (prep.image.shape[1], prep.image.shape[0]),
                grid,
                high_res_size,
                high_res_grid,
            )
            if (
                high_res_prep.structure_error
                or high_res_grid.structure_error
                or high_res_prep.dark_pixel_loss_ratio > thresholds.watermark_dark_loss_max
                or high_res_alignment_error is None
                or max(high_res_alignment_error) > GRID_ALIGNMENT_MAX_CELL_RATIO
            ):
                high_res_grid = None
                high_res_skipped_pages += 1
                logger.warning("High-resolution page skipped: page=%s reason=unaligned grid", page_no)
            else:
                high_res_aligned_pages += 1
        else:
            high_res_skipped_pages += 1
        lines = ocr1.recognize_lines(prep.image)
        diag = {
            "page": page_no,
            "source": f"page-{page_no}",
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
            "high_resolution_aligned": high_res_grid is not None,
            "high_resolution_error_ratio": (
                round(max(high_res_alignment_error), 4) if high_res_alignment_error is not None else None
            ),
        }
        diagnostics.append(diag)

        if diagnose:
            _log_page_completion(
                page_no,
                time.monotonic() - page_started,
                0,
                0,
                0,
                0,
                0,
                "diagnose",
            )
            continue

        if prep.structure_error or grid.structure_error:
            reason = prep.structure_error or grid.structure_error
            verify_rows.append([page_no, "", "구조 오류", "", reason])
            logger.warning("Page skipped: page=%s reason=%s", page_no, reason)
            _log_page_completion(
                page_no,
                time.monotonic() - page_started,
                0,
                0,
                0,
                0,
                0,
                "skipped",
            )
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
            _log_page_completion(
                page_no,
                time.monotonic() - page_started,
                0,
                0,
                0,
                0,
                0,
                "skipped",
            )
            continue

        if not grid.cells:
            verify_rows.append([page_no, "", "구조 오류", "", "no cells detected"])
            _log_page_completion(
                page_no,
                time.monotonic() - page_started,
                0,
                0,
                0,
                0,
                0,
                "skipped",
            )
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

        for row_no, grid_row in enumerate(
            progress(
                data_rows,
                total=len(data_rows),
                description=f"Page {page_no} rows",
                unit="row",
                leave=False,
                position=1,
            ),
            start=1,
        ):
            row_cells = sorted((c for c in grid.cells if c.row == grid_row), key=lambda c: c.col)
            if len(row_cells) != len(columns):
                verify_rows.append([page_no, row_no, "구조 오류", "", "row column count mismatch"])
                continue

            # 셀별 이중 OCR 및 판정
            judgments: list[CellJudgment] = []
            text_layer: list[str] = []
            raw1: list[str] = []
            raw2: list[str] = []
            raw3: list[str] = []
            for cell, column in progress(
                zip(row_cells, columns),
                total=len(row_cells),
                description=f"Page {page_no} row {row_no} cells",
                unit="cell",
                leave=False,
                position=2,
            ):
                crop = _crop_cell(prep.image, cell)
                has_ink = _cell_has_ink(crop, thresholds.empty_ink_ratio)
                if not has_ink:
                    r1 = OCRResult("", 1.0)
                    r2 = OCRResult("", 1.0)
                    r3 = OCRResult("", 1.0)
                elif single_engine:
                    r1 = ocr1.recognize(crop, column.type)
                    r2 = OCRResult("", 0.0)
                    r3 = OCRResult("", 0.0)
                else:
                    r1 = ocr1.recognize(crop, column.type)
                    r2 = ocr2.recognize(crop, column.type)
                    r3 = ocr3.recognize(crop, column.type) if ocr3 is not None else OCRResult("", 0.0)
                if single_engine:
                    judgment = CellJudgment(
                        is_match=True,
                        value1=r1.text,
                        value2="",
                        normalized_value=r1.text,
                        cell_type=column.type,
                        reason="single engine",
                    )
                else:
                    judgment = (
                        judge_cell_majority([r1.text, r2.text, r3.text], cell_type=column.type)
                        if ocr3 is not None and has_ink
                        else judge_cell(r1.text, r2.text, cell_type=column.type)
                    )
                judgments.append(judgment)
                raw1.append(r1.text)
                raw2.append(r2.text)
                raw3.append(r3.text)
                if source.pdf_page is not None:
                    text_layer.append(
                        text_layer_cell(source.pdf_page, cell.x1, cell.y1, cell.x2, cell.y2, column.type)
                    )
                else:
                    text_layer.append("")

                if not single_engine:
                    group_id = _candidate_group_id(
                        column,
                        r1.text,
                        r2.text,
                        r3.text if ocr3 is not None else None,
                    )
                    correction = _correction_for_cell(
                        corrections,
                        candidate_group_corrections,
                        (page_no, row_no, column.name),
                        group_id,
                    )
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
            if all(
                j.normalized_value in (None, "")
                and not raw1[i].strip()
                and not raw2[i].strip()
                and not raw3[i].strip()
                for i, j in enumerate(judgments)
            ):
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

            money_roles = [idx for idx in (role_dep, role_wd, role_bal) if idx is not None]
            for idx, judgment in enumerate(judgments):
                if ocr3 is not None or judgment.is_match:
                    continue
                candidates = [
                    _normalize_cell(raw1[idx], columns[idx].type),
                    _normalize_cell(raw2[idx], columns[idx].type),
                ]
                candidates = [candidate for candidate in candidates if candidate is not None]
                if len(set(candidates)) != 2:
                    continue

                selected: str | None = None
                if idx == role_date and prev_date is not None:
                    selected = _choose_unique_candidate(candidates, lambda value: value >= prev_date)
                elif len(money_roles) == 3 and idx in money_roles and prev_balance is not None and all(
                    judgments[role].is_match for role in money_roles if role != idx
                ):
                    def satisfies_balance(candidate: str) -> bool:
                        amounts: dict[int, float] = {}
                        for role in money_roles:
                            value = candidate if role == idx else judgments[role].normalized_value
                            if value is None:
                                return False
                            amounts[role] = 0.0 if value == "" else float(value)
                        result = verify_balance_row(
                            prev_balance,
                            amounts[role_dep],
                            amounts[role_wd],
                            amounts[role_bal],
                        )
                        return result.passed

                    selected = _choose_unique_candidate(candidates, satisfies_balance)

                if selected is not None:
                    judgments[idx] = CellJudgment(
                        is_match=True,
                        value1=judgment.value1,
                        value2=judgment.value2,
                        normalized_value=selected,
                        cell_type=columns[idx].type,
                        reason="constraint selected",
                    )
                    values[idx] = selected

            def money_value(idx: int | None) -> float | None:
                if idx is None or values[idx] is None:
                    return None
                if values[idx] == "":
                    return 0.0
                value = _normalize_cell(values[idx], "money") if single_engine else values[idx]
                if value is None:
                    return None
                return float(value)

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
            if role_date is not None and not single_engine:
                date_val = values[role_date]
                if date_val:
                    order_results = verify_date_order([prev_date, date_val]) if prev_date else []
                    if order_results and not order_results[-1].passed:
                        date_ok = False
                        verify_rows.append([page_no, row_no, "날짜 순서", "", order_results[-1].reason])

            # 거래내역 행에 입력할 값 결정
            row_out: list = [page_no, row_no]
            entered = 0
            for idx, (column, j) in progress(
                enumerate(zip(columns, judgments)),
                total=len(columns),
                description=f"Page {page_no} row {row_no} review cells",
                unit="cell",
                leave=False,
                position=2,
            ):
                value = values[idx]
                should_review = False
                review_reason = j.reason
                cell_expected = expected.get(idx, "")

                if not single_engine:
                    if value is None:
                        should_review = True
                    elif value == "":
                        # 두 모델 모두 빈 값을 읽은 셀은 검산 실패 행이어도 검수 대상이 아니다.
                        should_review = False
                    elif column.type == "money" and (
                        row_verify_passed is False or (ocr3 is not None and row_verify_passed is None)
                    ):
                        should_review = True
                        review_reason = verify_reason or (
                            "잔액 검산 실패" if row_verify_passed is False else "잔액 검산 미확인"
                        )
                        if j.reason == "confirmed":
                            review_reason = (
                                "확정값 검산 실패"
                                if row_verify_passed is False
                                else "확정값 검산 미확인"
                            )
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
                    status = (
                        "확정(검산 실패)"
                        if row_verify_passed is False
                        else "확정(검산 미확인)"
                    ) if j.reason == "confirmed" else "미확정"
                    high_raw1 = ""
                    high_raw2 = ""
                    if high_res_grid is not None and high_res_prep is not None and high_res_size is not None:
                        high_cell = _map_cell_to_high_resolution(
                            row_cells[idx],
                            (prep.image.shape[1], prep.image.shape[0]),
                            high_res_size,
                            high_res_grid,
                            min_iou=CELL_ALIGNMENT_MIN_IOU,
                        )
                        if high_cell is not None:
                            high_crop = _crop_cell(high_res_prep.image, high_cell)
                            if _cell_has_ink(high_crop, thresholds.empty_ink_ratio):
                                high_raw1 = ocr1.recognize(high_crop, column.type).text
                                high_raw2 = ocr2.recognize(high_crop, column.type).text
                            high_res_review_cells += 1
                    review_rows.append(
                        [
                            page_no,
                            row_no,
                            column.name,
                            raw1[idx].strip(),
                            raw2[idx].strip(),
                            *([raw3[idx].strip()] if ocr3 is not None else []),
                            high_raw1.strip(),
                            high_raw2.strip(),
                            text_layer[idx],
                            cell_expected,
                            value if j.reason == "confirmed" else "",
                            status,
                            _candidate_group_id(
                                column,
                                raw1[idx],
                                raw2[idx],
                                raw3[idx] if ocr3 is not None else None,
                            ),
                        ]
                    )
                    row_out.append(None)
                elif value == "":
                    row_out.append(None)
                else:
                    auto_cell_count += 1
                    entered += 1
                    if single_engine:
                        row_out.append(value)
                    elif column.type == "money":
                        row_out.append(int(float(value)))
                    elif column.type == "date":
                        row_out.append(datetime.strptime(value, "%Y-%m-%d").date())
                    else:
                        row_out.append(value)

            transaction_rows.append(row_out)
            if entered > 0:
                # 입력된 행 기준으로 날짜/페이지 합계 갱신
                if role_date is not None and values[role_date] and date_ok and not single_engine:
                    prev_date = values[role_date]
                if role_dep is not None and not single_engine:
                    dep_val = money_value(role_dep)
                    if dep_val is None:
                        page_dep_known = False
                    else:
                        page_dep_sum += int(dep_val)
                if role_wd is not None and not single_engine:
                    wd_val = money_value(role_wd)
                    if wd_val is None:
                        page_wd_known = False
                    else:
                        page_wd_sum += int(wd_val)
                page_auto_rows += 1

        # 페이지 합계 검사
        if role_dep is not None and role_wd is not None and not single_engine:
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

        _log_page_completion(
            page_no,
            time.monotonic() - page_started,
            len(transaction_rows) - page_transaction_start,
            page_auto_rows,
            len(data_rows),
            auto_cell_count - page_auto_cell_start,
            review_count - page_review_start,
            "completed",
        )

    logger.info(
        "Stage completed: stage=process_pages pages=%s reviews=%s elapsed_seconds=%.3f",
        len(sources),
        review_count,
        time.monotonic() - page_processing_started,
    )

    if diagnose:
        if pdf_document is not None:
            pdf_document.close()
        if high_res_pdf_document is not None:
            high_res_pdf_document.close()
        return {"diagnostics": diagnostics}

    if pdf_document is not None:
        pdf_document.close()
    if high_res_pdf_document is not None:
        high_res_pdf_document.close()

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
    for column_index, column in enumerate(columns, start=1):
        total = col_cell_counts[column.name]
        mismatch = col_mismatch_counts[column.name]
        rate = round(mismatch / total, 4) if total else 0.0
        column_stats.append({"column": column.name, "cells": total, "mismatch": mismatch, "mismatch_rate": rate})
        logger.info(
            "Column stats: index=%s cells=%s mismatch=%s rate=%.4f",
            column_index,
            total,
            mismatch,
            rate,
        )
    total_cells = sum(col_cell_counts.values())
    total_mismatch = sum(col_mismatch_counts.values())

    if single_engine:
        engine = cfg.models.ocr_engines[0]
        if engine == "rapidocr":
            engine_name = f"RapidOCR ({ocr1.model_name})"
        elif engine == "tesseract":
            engine_name = f"Tesseract ({cfg.models.tesseract_lang})"
        else:
            engine_name = ocr1.model_name
        engine_2_name = "미사용"
    else:
        engine_name = f"RapidOCR ({ocr1.model_name})"
        engine_2_name = f"Tesseract ({cfg.models.tesseract_lang})"

    exec_info = {
        "page_count": len(sources),
        "row_count": len(transaction_rows),
        "ocr_engine_1": engine_name,
        "ocr_engine_2": engine_2_name,
        "ocr_engine_3": ocr3.model_name if ocr3 is not None else "미사용",
        "auto_input_count": auto_cell_count,
        "review_count": review_count,
        "dpi": dpi,
        "high_resolution_dpi": HIGH_RESOLUTION_DPI if high_res_sources else None,
        "high_resolution_aligned_pages": high_res_aligned_pages,
        "high_resolution_skipped_pages": high_res_skipped_pages,
        "high_resolution_review_cells": high_res_review_cells,
        "input": str(input_path),
        "total_cells": total_cells,
        "total_mismatch": total_mismatch,
        "cell_mismatch_rate": round((total_mismatch / total_cells) if total_cells else 0.0, 4),
        "column_stats": column_stats,
        "extra": _model_info(cfg, ocr1, ocr2, ocr3),
    }

    formats: list[str | None] = [None, None]
    formats += [
        "yyyy-mm-dd" if c.type == "date" else "#,##0" if c.type == "money" else None
        for c in columns
    ]

    stage_started = time.monotonic()
    logger.info("Stage started: stage=export")
    export_excel(
        output_path=output_path,
        sheet_transaction={
            "headers": ["페이지", "원본 행"] + header_names,
            "rows": transaction_rows,
            "highlight": mismatch_cells,
            "formats": formats,
        },
        sheet_review={
            "headers": review_headers,
            "rows": review_rows,
        },
        sheet_verify={
            "headers": ["페이지", "행", "구분", "차이", "실패 사유"],
            "rows": verify_rows,
        },
        sheet_exec_info=exec_info,
    )
    logger.info(
        "Stage completed: stage=export rows=%s reviews=%s elapsed_seconds=%.3f",
        len(transaction_rows),
        review_count,
        time.monotonic() - stage_started,
    )
    logger.info(
        "Pipeline complete: pages=%s rows=%s auto_cells=%s reviews=%s cell_mismatch_rate=%.4f elapsed_seconds=%.3f",
        len(sources),
        len(transaction_rows),
        auto_cell_count,
        review_count,
        (total_mismatch / total_cells) if total_cells else 0.0,
        time.monotonic() - pipeline_started,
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
    parser.add_argument("--corrections", default=None, help="사람이 확정한 값·후보 그룹 JSON 경로")
    args = parser.parse_args()

    logging.addLevelName(logging.WARNING, "WARN")
    silent_log.configure(module="bank-statement-ocr", console=False)
    handler = logging.StreamHandler()
    handler.setFormatter(silent_log.LogfmtFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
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
