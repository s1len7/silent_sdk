"""grid.py - 행·열 경계 검출 모듈.

격자선이 있으면 형태학 연산으로 선을 찾고, 없으면 머리글 OCR 좌표와
세로 잉크 투영으로 열 경계를 추정한다.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re

import cv2
import numpy as np

from .config import Thresholds

logger = logging.getLogger(__name__)


@dataclass
class GridCell:
    """단일 셀 경계 정보."""

    row: int
    col: int
    x1: int
    y1: int
    x2: int
    y2: int


@dataclass
class GridResult:
    """격자 검출 결과."""

    n_rows: int
    n_cols: int
    row_boundaries: list[int]
    col_boundaries: list[int]
    cells: list[GridCell]
    has_grid_lines: bool
    structure_error: str | None = None


def to_gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def binarize(gray: np.ndarray) -> np.ndarray:
    """그레이스케일을 이진화 (반전: 선이 흰색, 배경이 검정).

    Otsu 값만 쓰면 저해상도·보정 이미지의 옅은 격자선이 배경으로 빠지므로
    임계값 하한을 200으로 올린다.
    """
    otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    threshold = min(max(int(otsu), 200), 230)
    _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY_INV)
    return binary


def _cluster_indices(indices: np.ndarray, gap: int = 6) -> list[int]:
    if len(indices) == 0:
        return []
    boundaries: list[int] = []
    start = int(indices[0])
    prev = int(indices[0])
    for idx in indices[1:]:
        idx = int(idx)
        if idx - prev > gap:
            boundaries.append((start + prev) // 2)
            start = idx
        prev = idx
    boundaries.append((start + prev) // 2)
    return boundaries


def _detect_horizontal_lines(binary: np.ndarray, thresholds: Thresholds) -> list[int]:
    """표 전체 너비에 걸친 가로선의 y 좌표를 반환."""
    height, width = binary.shape
    h_kernel_len = max(25, width // 35)
    horizontal = cv2.morphologyEx(
        binary,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (h_kernel_len, 1)),
    )
    row_frac = horizontal.sum(axis=1) / 255.0 / max(1, width)
    h_rows = np.where(row_frac >= thresholds.grid_line_min_ratio)[0]
    return _cluster_indices(h_rows)


def _detect_header_band(
    binary: np.ndarray,
    h_lines: list[int],
    expected_cols: int | None,
) -> tuple[int, list[int]] | None:
    """가로선 사이 밴드 중 세로 구분선이 가장 많은 머리글 행과 열 경계를 찾는다.

    실제 스캔 양식은 표 본문에 내부 세로선이 없고 머리글 행에만 열 구분선이 있는
    경우가 있다. 밴드 높이의 절반 이상 이어지는 세로선을 찾아 머리글 행을 고른다.
    """
    best: tuple[int, int, list[int]] | None = None
    for idx in range(len(h_lines) - 1):
        a, b = h_lines[idx], h_lines[idx + 1]
        band_height = b - a
        if band_height < 15 or band_height > 400:
            continue
        band = binary[a + 2 : b - 2, :]
        if band.size == 0:
            continue
        v_kernel_len = max(10, int(band_height * 0.5))
        vertical = cv2.morphologyEx(
            band,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_kernel_len)),
        )
        col_frac = vertical.sum(axis=0) / 255.0 / max(1, band.shape[0])
        xs = _cluster_indices(np.where(col_frac >= 0.5)[0], gap=10)
        if len(xs) < 3:
            continue
        if expected_cols is not None and len(xs) - 1 != expected_cols:
            continue
        if best is None or len(xs) > best[0]:
            best = (len(xs), idx, xs)
    if best is None:
        return None
    return best[1], best[2]


def _build_cells(
    row_boundaries: list[int], col_boundaries: list[int]
) -> list[GridCell]:
    cells: list[GridCell] = []
    for row_idx in range(len(row_boundaries) - 1):
        for col_idx in range(len(col_boundaries) - 1):
            cells.append(
                GridCell(
                    row=row_idx,
                    col=col_idx,
                    x1=int(col_boundaries[col_idx]),
                    y1=int(row_boundaries[row_idx]),
                    x2=int(col_boundaries[col_idx + 1]),
                    y2=int(row_boundaries[row_idx + 1]),
                )
            )
    return cells


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _find_header_columns(
    lines: list[dict], header_names: list[str]
) -> tuple[float, list[float], list[int]] | None:
    """OCR 텍스트 줄에서 머리글 행과 열 시작 x좌표를 찾는다."""
    if not lines:
        return None
    norm_names = [_normalize_text(name) for name in header_names]
    matched: dict[int, dict] = {}
    for line in lines:
        text = _normalize_text(line["text"])
        for col_idx, name in enumerate(norm_names):
            if col_idx in matched:
                continue
            if name and name in text:
                matched[col_idx] = line
    if len(matched) < len(norm_names):
        return None

    ys = [line["y1"] for line in matched.values()]
    y_center = float(np.median([(line["y1"] + line["y2"]) / 2 for line in matched.values()]))
    y_tol = max(40.0, (max(line["y2"] for line in matched.values()) - min(ys)) * 0.8)
    # 같은 높이에 있는 머리글만 인정한다.
    for line in matched.values():
        cy = (line["y1"] + line["y2"]) / 2
        if abs(cy - y_center) > y_tol:
            return None
    header_x1 = [float(matched[i]["x1"]) for i in range(len(norm_names))]
    header_y1 = float(min(matched[i]["y1"] for i in range(len(norm_names))))
    header_y2 = float(max(matched[i]["y2"] for i in range(len(norm_names))))
    order = np.argsort(header_x1)
    if list(order) != list(range(len(norm_names))):
        return None
    return y_center, header_x1, [int(round(header_y1)), int(round(header_y2))]


def detect_no_grid(
    img: np.ndarray,
    ocr,
    header_names: list[str],
    thresholds: Thresholds,
) -> GridResult:
    """격자선이 없는 표를 머리글 OCR과 잉크 투영으로 분리."""
    gray = to_gray(img)
    binary = binarize(gray)
    lines = ocr.recognize_lines(img)
    found = _find_header_columns(lines, header_names)
    if found is None:
        return GridResult(
            n_rows=0,
            n_cols=0,
            row_boundaries=[],
            col_boundaries=[],
            cells=[],
            has_grid_lines=False,
            structure_error="header row not found",
        )
    _, _, (header_y1, header_y2) = found

    # 머리글 아래 표 영역만 남긴다.
    table_top = header_y2 + 4
    below = binary[table_top:, :]
    if below.size == 0 or not np.any(below):
        return GridResult(
            n_rows=0,
            n_cols=0,
            row_boundaries=[],
            col_boundaries=[],
            cells=[],
            has_grid_lines=False,
            structure_error="table body empty",
        )

    row_has_ink = below.sum(axis=1) > 2
    bands: list[tuple[int, int]] = []
    in_band = False
    start = 0
    for y, has_ink in enumerate(row_has_ink):
        if has_ink and not in_band:
            start = y
            in_band = True
        elif not has_ink and in_band:
            if y - start >= 4:
                bands.append((start + table_top, y - 1 + table_top))
            in_band = False
    if in_band:
        bands.append((start + table_top, len(row_has_ink) - 1 + table_top))
    # 글자 내부의 작은 빈 줄은 같은 행으로 합친다.
    merged: list[tuple[int, int]] = []
    for band in bands:
        if merged and band[0] - merged[-1][1] <= 12:
            merged[-1] = (merged[-1][0], band[1])
        else:
            merged.append(band)
    if not merged:
        return GridResult(
            n_rows=0,
            n_cols=0,
            row_boundaries=[],
            col_boundaries=[],
            cells=[],
            has_grid_lines=False,
            structure_error="no text rows found",
        )

    # 열 경계: 표 전체(머리글 포함)의 세로 방향 잉크 투영에서 빈 골짜기를 찾는다.
    table_bottom = merged[-1][1] + 10
    region = binary[header_y1 : table_bottom + 1, :]
    col_has_ink = region.sum(axis=0) > 0
    ink_xs = np.nonzero(col_has_ink)[0]
    if len(ink_xs) == 0:
        return GridResult(
            n_rows=0,
            n_cols=0,
            row_boundaries=[],
            col_boundaries=[],
            cells=[],
            has_grid_lines=False,
            structure_error="no column ink found",
        )
    left_x = int(ink_xs[0])
    right_x = int(ink_xs[-1])

    # 빈 골짜기(연속으로 잉크가 없는 열) 찾기
    gaps: list[tuple[int, int, int]] = []
    x = left_x
    while x <= right_x:
        if not col_has_ink[x]:
            gap_start = x
            while x <= right_x and not col_has_ink[x]:
                x += 1
            gap_end = x - 1
            gaps.append((gap_end - gap_start + 1, gap_start, gap_end))
        else:
            x += 1
    expected_cols = len(header_names)
    # 표 내부 골짜기만 후보 (양끝 여백 제외)
    internal = [g for g in gaps if g[1] > left_x + 5 and g[2] < right_x - 5]
    internal.sort(reverse=True)
    chosen = sorted(internal[: max(0, expected_cols - 1)], key=lambda g: g[1])
    if len(chosen) < expected_cols - 1:
        return GridResult(
            n_rows=0,
            n_cols=0,
            row_boundaries=[],
            col_boundaries=[],
            cells=[],
            has_grid_lines=False,
            structure_error="insufficient column gaps",
        )
    col_boundaries = [max(0, left_x - 10)]
    for _, gap_start, gap_end in chosen:
        col_boundaries.append((gap_start + gap_end) // 2)
    col_boundaries.append(min(img.shape[1], right_x + 10))

    row_boundaries: list[int] = []
    prev_end = header_y2
    for i, (band_start, band_end) in enumerate(merged):
        if i == 0:
            row_boundaries.append(prev_end + (band_start - prev_end) // 2)
        else:
            prev_end = merged[i - 1][1]
            row_boundaries.append((prev_end + band_start) // 2)
    row_boundaries.append(merged[-1][1] + (merged[-1][1] - merged[-2][1]) // 2 if len(merged) > 1 else merged[-1][1] + 30)
    row_boundaries = sorted(set(int(v) for v in row_boundaries))

    cells = _build_cells(row_boundaries, col_boundaries)
    return GridResult(
        n_rows=len(row_boundaries) - 1,
        n_cols=len(col_boundaries) - 1,
        row_boundaries=row_boundaries,
        col_boundaries=col_boundaries,
        cells=cells,
        has_grid_lines=False,
    )


def detect_grid(
    img: np.ndarray,
    expected_cols: int | None = None,
    thresholds: Thresholds | None = None,
    ocr=None,
    header_names: list[str] | None = None,
) -> GridResult:
    """이미지에서 행·열 경계를 검출."""
    if thresholds is None:
        thresholds = Thresholds()
    gray = to_gray(img)
    binary = binarize(gray)
    h_lines = _detect_horizontal_lines(binary, thresholds)
    header = _detect_header_band(binary, h_lines, expected_cols)

    if header is not None:
        header_idx, col_boundaries = header
        row_boundaries = sorted(h_lines[header_idx:])
        n_cols = len(col_boundaries) - 1
        if expected_cols is not None and n_cols != expected_cols:
            return GridResult(
                n_rows=len(row_boundaries) - 1,
                n_cols=n_cols,
                row_boundaries=row_boundaries,
                col_boundaries=col_boundaries,
                cells=[],
                has_grid_lines=True,
                structure_error=f"column count mismatch: expected={expected_cols}, got={n_cols}",
            )
        cells = _build_cells(row_boundaries, col_boundaries)
        logger.info(
            "Grid detected: %s rows, %s cols",
            len(row_boundaries) - 1,
            n_cols,
        )
        return GridResult(
            n_rows=len(row_boundaries) - 1,
            n_cols=n_cols,
            row_boundaries=row_boundaries,
            col_boundaries=col_boundaries,
            cells=cells,
            has_grid_lines=True,
        )

    if ocr is not None and header_names:
        return detect_no_grid(img, ocr, header_names, thresholds)

    return GridResult(
        n_rows=0,
        n_cols=0,
        row_boundaries=[],
        col_boundaries=[],
        cells=[],
        has_grid_lines=False,
        structure_error="grid lines not detected",
    )
