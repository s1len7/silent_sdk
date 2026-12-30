# silent-log-exception: evaluation report stdout output
"""가짜 샘플 결과(엑셀)와 정답 JSON을 대조해 합격 기준 측정값을 출력하는 스크립트."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook


def evaluate(output_xlsx: str, answer_json: str, report_path: str | None = None) -> dict:
    wb = load_workbook(output_xlsx)
    ws = wb["거래내역"]
    rows = list(ws.iter_rows(values_only=True))
    headers = list(rows[0])
    data = rows[1:]

    answer = json.loads(Path(answer_json).read_text(encoding="utf-8-sig"))
    expected = []
    for page in answer["pages"]:
        for row in page["rows"]:
            expected.append(
                {
                    "page": page["page"],
                    "row": row["row"],
                    "date": row["date"],
                    "deposit": row["deposit"],
                    "withdrawal": row["withdrawal"],
                    "balance": row["balance"],
                }
            )
    exp_map = {(e["page"], e["row"]): e for e in expected}
    seen: set[tuple[int, int]] = set()
    duplicates: list[tuple[int, int]] = []
    wrong_filled: list[dict] = []
    for r in data:
        key = (r[0], r[1])
        if key in seen:
            duplicates.append(key)
        seen.add(key)
        e = exp_map.get(key)
        if e is None:
            wrong_filled.append({"key": key, "field": "row", "got": "extra row"})
            continue
        if r[2] is not None:
            got = r[2].strftime("%Y-%m-%d") if hasattr(r[2], "strftime") else str(r[2])
            want = e["date"].replace(".", "-")
            if got != want:
                wrong_filled.append({"key": key, "field": "date", "got": got, "want": want})
        for idx, name in ((4, "deposit"), (5, "withdrawal"), (6, "balance")):
            got = r[idx]
            want = e[name]
            if got not in (None, "") and (want is None or int(got) != int(want)):
                wrong_filled.append({"key": key, "field": name, "got": got, "want": want})
    missing = [key for key in exp_map if key not in seen]

    ws4 = wb["실행정보"]
    exec_info = {row[0]: row[1] for row in ws4.iter_rows(min_row=2, values_only=True) if row and row[0]}
    ws3 = wb["검산결과"]
    verify_rows = [list(row) for row in ws3.iter_rows(min_row=2, values_only=True)]
    verify_failed = [row for row in verify_rows if row[4]]

    report = {
        "headers": headers,
        "expected_rows": len(expected),
        "output_rows": len(data),
        "missing_rows": missing,
        "duplicate_rows": duplicates,
        "wrong_filled_cells": wrong_filled,
        "review_count": wb["검수필요"].max_row - 1,
        "verify_failed": verify_failed,
        "exec_info": {
            key: exec_info.get(key)
            for key in (
                "페이지 수",
                "행 수",
                "자동 입력 건수",
                "검수 건수",
                "전체 셀 수",
                "불일치 셀 수",
                "전체 셀 불일치율",
                "열 불일치율: 거래일자",
                "열 불일치율: 적요",
                "열 불일치율: 입금",
                "열 불일치율: 출금",
                "열 불일치율: 잔액",
                "열 불일치율: 거래점",
            )
        },
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if report_path:
        Path(report_path).write_text(text, encoding="utf-8")
    print(text)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate fake statement OCR output against answers")
    parser.add_argument("--output", required=True, help="생성된 .xlsx 경로")
    parser.add_argument("--answers", required=True, help="정답 .json 경로")
    parser.add_argument("--report", default=None, help="측정 결과 JSON 저장 경로")
    args = parser.parse_args()
    evaluate(args.output, args.answers, args.report)


if __name__ == "__main__":
    main()
