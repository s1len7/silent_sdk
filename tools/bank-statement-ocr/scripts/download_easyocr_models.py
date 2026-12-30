# silent-log-exception: one-shot CLI script stdout status
"""EasyOCR 한국어 인식·탐지 모델을 미리 내려받고 크기·초기화 시간을 출력한다."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import json
import time

from bank_statement_ocr.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Download EasyOCR Korean models for offline use")
    parser.add_argument("--config", default=None, help="모델 경로가 있는 YAML 경로")
    args = parser.parse_args()
    model_dir = load_config(args.config).models.easyocr_model_dir

    try:
        from easyocr import Reader
    except ImportError:
        parser.error("EasyOCR is missing; install it with uv pip install --torch-backend cpu easyocr==1.7.2")

    started = time.perf_counter()
    sink = io.StringIO()
    with redirect_stdout(sink):
        Reader(
            ["ko", "en"],
            gpu=False,
            model_storage_directory=str(model_dir),
            user_network_directory=str(model_dir / "user_network"),
            download_enabled=True,
        )

    model_files = [model_dir / name for name in ("craft_mlt_25k.pth", "korean_g2.pth")]
    if any(not path.is_file() for path in model_files):
        parser.error("EasyOCR did not create all required model files")
    print(
        json.dumps(
            {
                "model_files": len(model_files),
                "model_bytes": sum(path.stat().st_size for path in model_files),
                "initialization_seconds": round(time.perf_counter() - started, 3),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()