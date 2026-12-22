"""ocr package - OCR 엔진 어댑터들."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


def tight_crop(image: np.ndarray, pad: int = 8, target_height: int | None = 48) -> np.ndarray:
    """셀 안의 글자 잉크 영역만 남기고 잘라 OCR 모델 입력으로 쓴다."""
    if image.size == 0:
        return image
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image
    mask = gray < 180
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return image
    x1 = max(0, int(xs.min()) - pad)
    x2 = min(image.shape[1], int(xs.max()) + pad + 1)
    y1 = max(0, int(ys.min()) - pad)
    y2 = min(image.shape[0], int(ys.max()) + pad + 1)
    cropped = image[y1:y2, x1:x2]
    if target_height is None or cropped.shape[0] == target_height:
        return cropped
    scale = target_height / cropped.shape[0]
    target_width = max(1, round(cropped.shape[1] * scale))
    interpolation = cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA
    return cv2.resize(cropped, (target_width, target_height), interpolation=interpolation)


@dataclass
class OCRResult:
    """단일 OCR 결과."""

    text: str
    confidence: float


class OCRAdapter:
    """OCR 엔진 공통 인터페이스."""

    def recognize(self, image: np.ndarray, cell_type: str = "text") -> OCRResult:
        """셀 이미지를 받아 텍스트와 신뢰도 점수를 반환."""
        raise NotImplementedError

    def recognize_lines(self, image: np.ndarray) -> list[dict]:
        """페이지 이미지에서 텍스트 줄과 좌표를 찾아 반환."""
        raise NotImplementedError


from .rapidocr_adapter import RapidOCRAdapter  # noqa: E402
from .tesseract_adapter import TesseractAdapter  # noqa: E402
from .easyocr_adapter import EasyOCRAdapter  # noqa: E402

__all__ = ["OCRAdapter", "OCRResult", "RapidOCRAdapter", "TesseractAdapter", "EasyOCRAdapter"]
