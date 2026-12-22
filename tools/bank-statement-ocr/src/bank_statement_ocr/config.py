"""config.py - 열 스키마와 판정 기준 설정을 읽는 모듈."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

CellType = Literal["date", "money", "text"]
ColumnRole = Literal["date", "description", "deposit", "withdrawal", "balance", "text"]


@dataclass(frozen=True)
class ColumnSpec:
    """표의 열 하나에 대한 설정."""

    name: str
    type: CellType
    role: ColumnRole


@dataclass(frozen=True)
class Thresholds:
    """기울기·워터마크·격자 판정 기준."""

    tilt_agree_deg: float = 0.2
    residual_tilt_max_deg: float = 0.1
    watermark_dark_loss_max: float = 0.05
    empty_ink_ratio: float = 0.001
    grid_line_min_ratio: float = 0.3
    grid_vertical_min_ratio: float = 0.6


@dataclass(frozen=True)
class ModelConfig:
    """OCR 모델 파일 경로와 옵션."""

    rapidocr_rec_model: Path
    rapidocr_rec_keys: Path
    tesseract_tessdata_dir: Path
    tesseract_lang: str
    easyocr_model_dir: Path
    ocr_engines: tuple[str, ...] = ("rapidocr", "tesseract")


@dataclass(frozen=True)
class AppConfig:
    """앱 전체 설정."""

    columns: list[ColumnSpec]
    thresholds: Thresholds
    models: ModelConfig

    def role_index(self, role: str) -> int | None:
        for i, col in enumerate(self.columns):
            if col.role == role:
                return i
        return None


def _resolve(path_text: str) -> Path:
    path = Path(path_text)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def load_config(path: str | Path | None = None) -> AppConfig:
    """YAML 설정 파일을 읽어 AppConfig를 반환."""
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    columns = [
        ColumnSpec(name=item["name"], type=item["type"], role=item.get("role", "text"))
        for item in raw["columns"]
    ]
    thresholds = Thresholds(**(raw.get("thresholds") or {}))
    models_raw = raw.get("models") or {}
    rapid = models_raw.get("rapidocr") or {}
    tess = models_raw.get("tesseract") or {}
    easy = models_raw.get("easyocr") or {}
    engines = tuple(raw.get("ocr_engines") or ["rapidocr", "tesseract"])
    models = ModelConfig(
        rapidocr_rec_model=_resolve(rapid.get("rec_model", "models/korean_PP-OCRv5_rec_mobile.onnx")),
        rapidocr_rec_keys=_resolve(rapid.get("rec_keys", "models/ppocrv5_korean_dict.txt")),
        tesseract_tessdata_dir=_resolve(tess.get("tessdata_dir", "models/tessdata")),
        tesseract_lang=tess.get("lang", "kor+eng"),
        easyocr_model_dir=_resolve(easy.get("model_dir", "models/easyocr")),
        ocr_engines=engines,
    )
    return AppConfig(columns=columns, thresholds=thresholds, models=models)
