"""easyocr_adapter.py - 선택형 세 번째 OCR 모델 어댑터."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from . import OCRAdapter, OCRResult

logger = logging.getLogger(__name__)


class EasyOCRAdapter(OCRAdapter):
    """EasyOCR korean_g2 모델 어댑터."""

    def __init__(self, model_dir: str | Path, languages: tuple[str, ...] = ("ko", "en")) -> None:
        self._model_dir = Path(model_dir)
        required_models = ("craft_mlt_25k.pth", "korean_g2.pth")
        if any(not (self._model_dir / name).is_file() for name in required_models):
            raise FileNotFoundError("EasyOCR models are missing; run scripts/download_easyocr_models.py.")

        try:
            import easyocr  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "EasyOCR is optional. Install it with uv pip install --torch-backend cpu easyocr==1.7.2."
            ) from exc

        self._reader = easyocr.Reader(
            list(languages),
            gpu=False,
            model_storage_directory=str(self._model_dir),
            user_network_directory=str(self._model_dir / "user_network"),
            download_enabled=False,
        )
        self._model_name = "EasyOCR korean_g2"
        logger.info("EasyOCR engine initialized: model=korean_g2")

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_path(self) -> Path:
        return self._model_dir / "korean_g2.pth"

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
