"""easyocr_adapter.py - 세 번째 OCR 모델 자리 (기본 구성에서 사용하지 않음).

두 모델 불일치가 기준을 넘을 때만 PyTorch 기반 EasyOCR korean_g2를 설치해 쓴다.
현재는 어댑터 인터페이스만 제공하며, 필요할 때 main의 불일치 셀 판정에 연결한다.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from . import OCRAdapter, OCRResult

logger = logging.getLogger(__name__)


class EasyOCRAdapter(OCRAdapter):
    """EasyOCR korean_g2 어댑터 자리. easyocr 패키지가 없으면 초기화에 실패한다."""

    def __init__(self, languages: tuple[str, ...] = ("ko", "en")) -> None:
        try:
            import easyocr  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "EasyOCR is an optional third model. Install it separately (pip install easyocr torch) before enabling."
            ) from exc
        self._reader = easyocr.Reader(list(languages), gpu=False)
        self._model_name = "EasyOCR korean_g2"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_path(self) -> Path:
        return Path("easyocr/korean_g2")

    def recognize(self, image: np.ndarray, cell_type: str = "text") -> OCRResult:
        if image.size == 0:
            return OCRResult(text="", confidence=0.0)
        result = self._reader.readtext(image, detail=1, paragraph=False)
        if not result:
            return OCRResult(text="", confidence=0.0)
        texts = [str(item[1]) for item in result if len(item) > 1]
        scores = [float(item[2]) for item in result if len(item) > 2]
        return OCRResult(
            text=" ".join(texts).strip(),
            confidence=float(np.mean(scores)) if scores else 0.0,
        )

    def recognize_lines(self, image: np.ndarray) -> list[dict]:
        return []
