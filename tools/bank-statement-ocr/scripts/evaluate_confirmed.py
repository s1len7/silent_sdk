# silent-log-exception: evaluation report stdout output
"""사람 확정값을 기준으로 자동 입력 오류율을 집계한다."""

from __future__ import annotations

import argparse
import json

from bank_statement_ocr.evaluation import evaluate_confirmed, validate_report_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate OCR auto-filled cells against confirmed values")
    parser.add_argument("--output", required=True, help="생성된 .xlsx 경로")
    parser.add_argument("--confirmed", required=True, help="사람이 확정한 corrections JSON 경로")
    parser.add_argument("--config", default=None, help="열 스키마 YAML 경로")
    parser.add_argument("--report", default=None, help="집계 JSON 저장 경로")
    args = parser.parse_args()

    try:
        report_path = (
            validate_report_path(args.report, args.output, args.confirmed, args.config)
            if args.report
            else None
        )
        metrics = evaluate_confirmed(args.output, args.confirmed, args.config)
        result = json.dumps(metrics, ensure_ascii=False, indent=2)
        if report_path is not None:
            report_path.write_text(result, encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        parser.error(f"Evaluation failed: {type(exc).__name__}")
    print(result)


if __name__ == "__main__":
    main()