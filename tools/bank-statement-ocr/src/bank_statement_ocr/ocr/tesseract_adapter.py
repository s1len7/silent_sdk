"""tesseract_adapter.py - Tesseract kor+eng 어댑터."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil

import cv2
import numpy as np

from . import OCRAdapter, OCRResult, tight_crop

logger = logging.getLogger(__name__)

_WHITELISTS = {
    "date": "0123456789.-/",
    "money": "0123456789,.-()",
}


def find_tesseract() -> str:
    """tesseract 실행 파일 경로를 찾는다."""
    exe = shutil.which("tesseract")
    if exe:
        return exe
    for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
        base_dir = os.environ.get(env_name)
        if not base_dir:
            continue
        candidate = Path(base_dir) / "Tesseract-OCR" / "tesseract.exe"
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError("tesseract executable not found")


def _count_text_lines(gray: np.ndarray) -> int:
    """셀 이미지에서 가로 방향 잉크 봉우리 개수로 줄 수를 추정."""
    dark = (gray < 160).astype(np.uint8)
    row_has_ink = dark.sum(axis=1) > max(2, int(gray.shape[1] * 0.01))
    lines = 0
    last_ink_y: int | None = None
    merge_gap = max(4, int(gray.shape[0] * 0.08))
    for y, has_ink in enumerate(row_has_ink):
        if not has_ink:
            continue
        if last_ink_y is None or y - last_ink_y > merge_gap:
            lines += 1
        last_ink_y = y
    return lines


class TesseractAdapter(OCRAdapter):
    """Tesseract 한국어+영어 어댑터."""

    def __init__(self, tessdata_dir: str | Path, lang: str = "kor+eng") -> None:
        import pytesseract

        self._pytesseract = pytesseract
        self._pytesseract.pytesseract.tesseract_cmd = find_tesseract()
        self._tessdata_dir = Path(tessdata_dir)
        if not (self._tessdata_dir / "kor.traineddata").is_file():
            raise FileNotFoundError(f"tessdata_best kor not found: {self._tessdata_dir}")
        self._lang = lang
        logger.info("Tesseract adapter initialized: lang=%s", lang)

    def recognize(self, image: np.ndarray, cell_type: str = "text") -> OCRResult:
        """셀 이미지를 OCR로 읽음. 한 줄은 psm 7, 여러 줄은 psm 6을 쓴다."""
        try:
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
            lines = _count_text_lines(gray)
            gray = tight_crop(gray, target_height=48 * max(1, lines))
            # Tesseract는 글자 주변 여백을 좋아하므로 흰 테두리를 붙인다.
            border_y = max(2, round(gray.shape[0] * 0.1))
            border_x = max(2, round(gray.shape[0] * 0.15))
            gray = cv2.copyMakeBorder(
                gray, border_y, border_y, border_x, border_x, cv2.BORDER_CONSTANT, value=255
            )
            lines = _count_text_lines(gray)
            psm = 6 if (lines >= 2 or cell_type == "text" and lines == 0) else 7
            # Windows 경로는 따옴표를 붙이면 Tesseract가 경로 일부로 읽으므로 공백 없는 경로는 그대로 넘긴다.
            tessdata_arg = str(self._tessdata_dir)
            if " " in tessdata_arg:
                tessdata_arg = f'"{tessdata_arg}"'
            config = f"--psm {psm} --tessdata-dir {tessdata_arg}"
            whitelist = _WHITELISTS.get(cell_type)
            if whitelist:
                config += f" -c tessedit_char_whitelist={whitelist}"

            data = self._pytesseract.image_to_data(
                gray,
                lang=self._lang,
                config=config,
                output_type=self._pytesseract.Output.DICT,
            )
            texts: list[str] = []
            confs: list[float] = []
            for i in range(len(data["text"])):
                text = data["text"][i].strip()
                conf = float(data["conf"][i])
                if text and conf >= 0:
                    texts.append(text)
                    confs.append(conf)

            result_text = " ".join(texts).strip()
            # psm 6은 줄bar을 공백으로 합치므로 텍스트 셀은 줄바꿈을 유지한다.
            if psm == 6 and cell_type == "text" and len(texts) > 1:
                result_text = self._pytesseract.image_to_string(
                    gray, lang=self._lang, config=config
                ).strip()
            confidence = float(np.mean(confs)) / 100.0 if confs else 0.0
            return OCRResult(text=result_text, confidence=confidence)
        except Exception as exc:  # noqa: BLE001
            logger.error("Tesseract recognition failed: %s", type(exc).__name__)
            return OCRResult(text="", confidence=0.0)

    def recognize_lines(self, image: np.ndarray) -> list[dict]:
        return []
