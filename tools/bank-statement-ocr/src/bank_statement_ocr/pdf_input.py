"""pdf_input.py - PDF 페이지 렌더링과 텍스트 레이어 후보 조회."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

import cv2
import numpy as np

from .config import CellType

logger = logging.getLogger(__name__)


@dataclass
class PdfPage:
    """렌더링한 PDF 페이지 이미지와 텍스트 레이어 정보."""

    page_number: int
    image: np.ndarray
    text_page: object
    width_pt: float
    height_pt: float
    dpi: int


def render_pdf(pdf_path: str | Path, dpi: int = 300) -> tuple[object, list[PdfPage]]:
    """PDF를 페이지별 BGR 이미지로 렌더링한다. (문서 객체, 페이지 목록) 반환."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf_path))
    scale = dpi / 72.0
    pages: list[PdfPage] = []
    for index in range(len(document)):
        page = document[index]
        bitmap = page.render(scale=scale)
        rgb = bitmap.to_pil().convert("RGB")
        image = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)
        width_pt, height_pt = page.get_size()
        pages.append(
            PdfPage(
                page_number=index + 1,
                image=image,
                text_page=page.get_textpage(),
                width_pt=float(width_pt),
                height_pt=float(height_pt),
                dpi=dpi,
            )
        )
        bitmap.close()
        page.close()
    return document, pages


def text_layer_cell(
    page: PdfPage,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    cell_type: CellType,
) -> str:
    """페이지 이미지 픽셀 사각형에 해당하는 PDF 텍스트 레이어 값을 반환 (참고 후보용)."""
    try:
        scale = 72.0 / page.dpi
        left = x1 * scale
        right = x2 * scale
        # PDF 좌표는 아래에서 위로 증가하므로 y축을 뒤집는다.
        bottom = page.height_pt - y2 * scale
        top = page.height_pt - y1 * scale
        text = page.text_page.get_text_bounded(
            left=left, bottom=bottom, right=right, top=top, errors="ignore"
        )
        text = " ".join(str(text or "").split())
        if not text:
            return ""
        if cell_type == "money":
            from .judge import normalize_money

            normalized = normalize_money(text)
            return normalized or text
        if cell_type == "date":
            from .judge import normalize_date

            normalized = normalize_date(text)
            return normalized or text
        return text
    except Exception as exc:  # noqa: BLE001
        logger.warning("PDF text layer cell extraction failed: %s", exc)
        return ""
