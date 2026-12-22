"""rapidocr_adapter.py - RapidOCR 한국어 PP-OCRv5 어댑터."""

from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np

from . import OCRAdapter, OCRResult, tight_crop

logger = logging.getLogger(__name__)


def _text_line_bands(gray: np.ndarray) -> list[tuple[int, int]]:
    """가로 잉크 봉우리를 글자 줄 단위로 묶어 (y1, y2) 목록을 반환.

    같은 줄 안의 한글 자모 사이 작은 빈 줄은 합치고, 줄과 줄 사이의 큰 빈 줄만 나눈다.
    """
    dark = (gray < 160).astype(np.uint8)
    row_has_ink = dark.sum(axis=1) > max(2, int(gray.shape[1] * 0.02))
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for y, has_ink in enumerate(row_has_ink):
        if has_ink and start is None:
            start = y
        elif not has_ink and start is not None:
            runs.append((start, y - 1))
            start = None
    if start is not None:
        runs.append((start, len(row_has_ink) - 1))

    merge_gap = max(4, int(gray.shape[0] * 0.08))
    merged: list[tuple[int, int]] = []
    for band in runs:
        if merged and band[0] - merged[-1][1] <= merge_gap:
            merged[-1] = (merged[-1][0], band[1])
        else:
            merged.append(band)
    return merged


def _count_text_lines(gray: np.ndarray) -> int:
    """셀 이미지에서 글자 줄 개수를 추정."""
    return len(_text_line_bands(gray))





class RapidOCRAdapter(OCRAdapter):
    """RapidOCR 한국어 인식 모델 어댑터."""

    def __init__(self, rec_model: str | Path, rec_keys: str | Path) -> None:
        from rapidocr_onnxruntime import RapidOCR

        rec_model_path = Path(rec_model)
        rec_keys_path = Path(rec_keys)
        if not rec_model_path.is_file():
            raise FileNotFoundError(f"RapidOCR model not found: {rec_model_path}")
        if not rec_keys_path.is_file():
            raise FileNotFoundError(f"RapidOCR dict not found: {rec_keys_path}")

        # 필터링은 판정 모듈이 하므로 엔진 단계에서 낮은 점수 결과를 버리지 않는다.
        self._engine = RapidOCR(
            rec_model_path=str(rec_model_path),
            rec_keys_path=str(rec_keys_path),
            text_score=0.0,
        )
        self._model_path = rec_model_path
        self._model_name = "RapidOCR korean_PP-OCRv5_rec_mobile"
        logger.info("RapidOCR engine initialized: model=korean_PP-OCRv5_rec_mobile")

    @property
    def model_path(self) -> Path:
        return self._model_path

    @property
    def model_name(self) -> str:
        return self._model_name

    def _rec_only(self, image: np.ndarray) -> OCRResult:
        """검출 없이 이미지 전체를 한 줄로 인식."""
        try:
            result, _ = self._engine(image, use_det=False, use_cls=False)
        except Exception as exc:  # noqa: BLE001
            logger.error("RapidOCR recognition failed: %s", type(exc).__name__)
            return OCRResult(text="", confidence=0.0)
        if result:
            # use_det=False 결과는 [[text, score], ...] 형태다.
            texts = [str(item[0]) for item in result if item and item[0]]
            scores = [float(item[1]) for item in result if len(item) > 1]
            if texts:
                return OCRResult(
                    text=" ".join(texts).strip(),
                    confidence=float(np.mean(scores)) if scores else 0.0,
                )
        return OCRResult(text="", confidence=0.0)

    def recognize(self, image: np.ndarray, cell_type: str = "text") -> OCRResult:
        """셀 이미지를 OCR로 읽음.

        날짜·금액과 한 줄 텍스트는 검출 단계를 건너뛰고 셀 전체를 바로 인식한다.
        검출기는 짧은 한글 머리글 일부를 잘라 오인식하는 경우가 있어 셀 OCR에는 쓰지 않는다.
        """
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image
        lines = _count_text_lines(gray)
        if cell_type != "text" or lines <= 1:
            return self._rec_only(tight_crop(image))
        bands = _text_line_bands(gray)
        texts: list[str] = []
        scores: list[float] = []
        for y1, y2 in bands:
            band = image[max(0, y1 - 2):min(image.shape[0], y2 + 3), :]
            result = self._rec_only(tight_crop(band))
            if result.text:
                texts.append(result.text)
                scores.append(result.confidence)
        if not texts:
            return OCRResult(text="", confidence=0.0)
        return OCRResult(text=" ".join(texts), confidence=float(np.mean(scores)))

    def _refine_box_text(self, image: np.ndarray, box: np.ndarray, fallback: str, fallback_conf: float) -> tuple[str, float]:
        """검출 상자보다 8px 넓게 잘라 다시 인식해 글자 잘림을 줄인다."""
        height, width = image.shape[:2]
        x1 = max(0, int(box[:, 0].min()) - 8)
        x2 = min(width, int(box[:, 0].max()) + 8)
        y1 = max(0, int(box[:, 1].min()) - 8)
        y2 = min(height, int(box[:, 1].max()) + 8)
        if x2 <= x1 or y2 <= y1:
            return fallback, fallback_conf
        refined = self._rec_only(image[y1:y2, x1:x2])
        if refined.text and refined.confidence > fallback_conf:
            return refined.text, refined.confidence
        return fallback, fallback_conf

    def _detect_and_recognize(self, image: np.ndarray) -> OCRResult:
        try:
            result, _ = self._engine(image)
        except Exception as exc:  # noqa: BLE001
            logger.error("RapidOCR detection failed: %s", type(exc).__name__)
            return OCRResult(text="", confidence=0.0)
        if not result:
            return OCRResult(text="", confidence=0.0)
        texts: list[str] = []
        scores: list[float] = []
        for item in result:
            if len(item) < 3 or not item[0]:
                continue
            box = np.array(item[0], dtype=float).reshape(-1, 2)
            text, conf = self._refine_box_text(image, box, str(item[1] or ""), float(item[2] or 0.0))
            text = text.strip()
            if text:
                texts.append(text)
                scores.append(conf)
        if not texts:
            return OCRResult(text="", confidence=0.0)
        return OCRResult(text=" ".join(texts).strip(), confidence=float(np.mean(scores)))

    def recognize_lines(self, image: np.ndarray) -> list[dict]:
        """페이지 전체에서 텍스트 줄과 외접 사각형을 반환."""
        try:
            result, _ = self._engine(image)
        except Exception as exc:  # noqa: BLE001
            logger.error("RapidOCR line detection failed: %s", type(exc).__name__)
            return []
        lines: list[dict] = []
        for item in result or []:
            if len(item) < 3 or not item[0]:
                continue
            box = np.array(item[0], dtype=float).reshape(-1, 2)
            text, conf = self._refine_box_text(image, box, str(item[1] or ""), float(item[2] or 0.0))
            if not text.strip():
                continue
            lines.append(
                {
                    "text": text.strip(),
                    "confidence": conf,
                    "x1": float(box[:, 0].min()),
                    "y1": float(box[:, 1].min()),
                    "x2": float(box[:, 0].max()),
                    "y2": float(box[:, 1].max()),
                }
            )
        return lines
