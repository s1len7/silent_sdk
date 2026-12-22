from __future__ import annotations

import importlib
import importlib.util
import json
from dataclasses import replace
from datetime import date
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
from openpyxl import Workbook
import pytest

from bank_statement_ocr.config import ColumnSpec, load_config
from bank_statement_ocr.grid import GridCell, GridResult
import bank_statement_ocr.judge as judge
from bank_statement_ocr.main import PageSource, _candidate_group_id
from bank_statement_ocr.ocr import EasyOCRAdapter, OCRResult


def test_three_engine_vote_uses_normalized_majority():
    assert hasattr(judge, "judge_cell_majority")
    result = judge.judge_cell_majority(["10,000", "10000", "90,000"], "money")
    assert result.is_match
    assert result.normalized_value == "10000"


def test_three_engine_vote_does_not_choose_without_majority():
    assert hasattr(judge, "judge_cell_majority")
    result = judge.judge_cell_majority(["alpha", "beta", "gamma"], "text")
    assert not result.is_match
    assert result.normalized_value is None


def test_three_engine_vote_treats_empty_recognition_as_abstention():
    assert hasattr(judge, "judge_cell_majority")
    result = judge.judge_cell_majority(["", "", "1000"], "money")
    assert not result.is_match
    assert result.normalized_value is None


def test_three_engine_vote_rejects_nonexistent_calendar_dates():
    result = judge.judge_cell_majority(["2026-02-31", "2026-02-31", "2026-03-01"], "date")

    assert not result.is_match
    assert result.normalized_value is None


def test_candidate_group_id_includes_the_third_engine_candidate():
    column = ColumnSpec(name="내용", type="text", role="description")
    group_id = _candidate_group_id(column, "alpha", "alpha", "beta")

    assert group_id
    assert group_id == _candidate_group_id(column, "beta", "alpha", "alpha")


def test_easyocr_missing_models_fail_before_importing_the_optional_package(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "easyocr", None)

    with pytest.raises(FileNotFoundError, match="EasyOCR models are missing"):
        EasyOCRAdapter(tmp_path)


@pytest.mark.parametrize(
    ("engine", "adapter_name"),
    [
        ("rapidocr", "RapidOCRAdapter"),
        ("tesseract", "TesseractAdapter"),
        ("easyocr", "EasyOCRAdapter"),
    ],
)
def test_single_engine_pipeline_writes_raw_values_without_review(
    tmp_path, monkeypatch, engine, adapter_name
):
    main_module = importlib.import_module("bank_statement_ocr.main")
    config = load_config(Path(__file__).parents[1] / "config-fake.yaml")
    config = replace(
        config,
        models=replace(config.models, ocr_engines=(engine,)),
    )
    monkeypatch.setattr(main_module, "load_config", lambda *_args: config)

    image = np.full((20, 60, 3), 255, dtype=np.uint8)
    source = PageSource(1, "synthetic/page-0001.jpg", image, dpi=400)
    prep = SimpleNamespace(
        image=image,
        structure_error=None,
        dark_pixel_loss_ratio=0.0,
        tilt_angle_deg=0.0,
        residual_tilt_deg=0.0,
        is_rotated_90=False,
        is_rotated_180=False,
        watermark_removed=False,
        watermark_info={},
    )
    grid = GridResult(
        1,
        6,
        [0, 20],
        [0, 10, 20, 30, 40, 50, 60],
        [GridCell(0, column, column * 10, 0, (column + 1) * 10, 20) for column in range(6)],
        False,
    )
    raw_values = [
        "date as read",
        "description as read",
        "deposit as read",
        "withdrawal as read",
        "balance as read",
        "text as read",
    ]

    class FakeOCR:
        def __init__(self):
            self.values = iter(raw_values)
            if engine != "tesseract":
                self.model_name = f"fake {engine}"

        def recognize(self, _image, _cell_type):
            return OCRResult(next(self.values), 1.0)

        def recognize_lines(self, _image):
            return []

    created_adapters = []
    for name in ("RapidOCRAdapter", "TesseractAdapter", "EasyOCRAdapter"):
        def create_adapter(*_args, adapter=name):
            created_adapters.append(adapter)
            return FakeOCR()

        monkeypatch.setattr(main_module, name, create_adapter)

    monkeypatch.setattr(main_module, "_load_image_pages", lambda *_args: [source])
    monkeypatch.setattr(main_module, "preprocess", lambda *_args, **_kwargs: prep)
    monkeypatch.setattr(main_module, "detect_grid", lambda *_args, **_kwargs: grid)
    monkeypatch.setattr(main_module, "_cell_has_ink", lambda *_args: True)
    monkeypatch.setattr(main_module, "_model_info", lambda *_args: [])
    exported = {}
    monkeypatch.setattr(main_module, "export_excel", lambda **kwargs: exported.update(kwargs))

    main_module.run_pipeline(tmp_path, tmp_path / "synthetic.xlsx", config_path="unused", dpi=400)

    transaction = exported["sheet_transaction"]
    assert transaction["rows"][0][2:] == raw_values
    assert exported["sheet_review"]["rows"] == []
    assert created_adapters == [adapter_name]
    assert exported["sheet_exec_info"]["ocr_engine_1"] == {
        "rapidocr": "RapidOCR (fake rapidocr)",
        "tesseract": "Tesseract (kor+eng)",
        "easyocr": "fake easyocr",
    }[engine]
    assert exported["sheet_exec_info"]["ocr_engine_2"] == "미사용"
    assert exported["sheet_exec_info"]["review_count"] == 0


@pytest.mark.parametrize(
    "ocr_engines",
    [
        pytest.param(("rapidocr", "tesseract"), id="two-engines"),
        pytest.param(("rapidocr", "tesseract", "easyocr"), id="three-engines"),
    ],
)
def test_multi_engine_pipeline_preserves_disagreement_handling(tmp_path, monkeypatch, ocr_engines):
    main_module = importlib.import_module("bank_statement_ocr.main")
    config = load_config(Path(__file__).parents[1] / "config-fake.yaml")
    config = replace(
        config,
        models=replace(config.models, ocr_engines=ocr_engines),
    )
    monkeypatch.setattr(main_module, "load_config", lambda *_args: config)

    image = np.full((20, 60, 3), 255, dtype=np.uint8)
    for row in range(2):
        for column in (0, 1, 2, 4):
            image[row * 10 + 3 : row * 10 + 7, column * 10 + 3 : column * 10 + 7] = 0
    source = PageSource(1, "synthetic/page-0001.jpg", image, dpi=400)
    prep = SimpleNamespace(
        image=image,
        structure_error=None,
        dark_pixel_loss_ratio=0.0,
        tilt_angle_deg=0.0,
        residual_tilt_deg=0.0,
        is_rotated_90=False,
        is_rotated_180=False,
        watermark_removed=False,
        watermark_info={},
    )
    grid = GridResult(
        2,
        6,
        [0, 10, 20],
        [0, 10, 20, 30, 40, 50, 60],
        [
            GridCell(row, column, column * 10, row * 10, (column + 1) * 10, (row + 1) * 10)
            for row in range(2)
            for column in range(6)
        ],
        False,
    )

    class FakeOCR:
        def __init__(self, model_name, values):
            self.model_name = model_name
            self.values = iter(values)

        def recognize(self, _image, _cell_type):
            return OCRResult(next(self.values), 1.0)

        def recognize_lines(self, _image):
            return []

    common = ["2026-01-01", "start", "0", "1000", "2026-01-02", "target"]
    engines = [
        FakeOCR("one", [*common, "10", "1020"]),
        FakeOCR("two", [*common, "20", "1020"]),
        FakeOCR("three", [*common, "30", "1020"]),
    ]
    monkeypatch.setattr(main_module, "RapidOCRAdapter", lambda *_args: engines[0])
    monkeypatch.setattr(main_module, "TesseractAdapter", lambda *_args: engines[1])
    monkeypatch.setattr(main_module, "EasyOCRAdapter", lambda *_args: engines[2])
    monkeypatch.setattr(main_module, "_load_image_pages", lambda *_args: [source])
    monkeypatch.setattr(main_module, "preprocess", lambda *_args, **_kwargs: prep)
    monkeypatch.setattr(main_module, "detect_grid", lambda *_args, **_kwargs: grid)
    monkeypatch.setattr(main_module, "_model_info", lambda *_args: [])
    exported = {}
    monkeypatch.setattr(main_module, "export_excel", lambda **kwargs: exported.update(kwargs))

    main_module.run_pipeline(tmp_path, tmp_path / "synthetic.xlsx", config_path="unused", dpi=400)

    transaction = exported["sheet_transaction"]
    deposit_index = 2 + config.role_index("deposit")
    balance_index = 2 + config.role_index("balance")
    if len(ocr_engines) == 2:
        assert transaction["rows"][1][deposit_index] == 20
        assert transaction["rows"][1][balance_index] == 1020
        assert not any(row[:3] == [1, 2, "입금"] for row in exported["sheet_review"]["rows"])
    else:
        assert transaction["rows"][1][deposit_index] is None
        assert transaction["rows"][1][balance_index] is None
        assert any(row[:3] == [1, 2, "입금"] for row in exported["sheet_review"]["rows"])


def test_confirmed_value_evaluation_reports_only_aggregate_counts(tmp_path):
    assert importlib.util.find_spec("bank_statement_ocr.evaluation") is not None
    evaluation = importlib.import_module("bank_statement_ocr.evaluation")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "거래내역"
    sheet.append(["페이지", "원본 행", "거래일자", "적요", "입금", "출금", "잔액", "거래점"])
    sheet.append([1, 1, date(2026, 1, 1), "예시", 1000, None, 1000, None])
    sheet.append([1, 2, date(2026, 1, 2), None, 3000, None, 4000, None])
    output_path = tmp_path / "sample.xlsx"
    workbook.save(output_path)

    labels_path = tmp_path / "confirmed.json"
    labels_path.write_text(
        json.dumps(
            {
                "corrections": [
                    {"page": 1, "row": 1, "column": "입금", "value": "1,000"},
                    {"page": 1, "row": 2, "column": "입금", "value": "2,000"},
                    {"page": 1, "row": 2, "column": "적요", "value": "예시"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    metrics = evaluation.evaluate_confirmed(
        output_path,
        labels_path,
        Path(__file__).parents[1] / "config-fake.yaml",
    )

    assert metrics == {
        "labeled_cells": 3,
        "auto_filled_labeled_cells": 2,
        "correct_auto_filled_cells": 1,
        "incorrect_auto_filled_cells": 1,
        "abstained_labeled_cells": 1,
        "auto_input_error_rate": 0.5,
        "coverage_rate": round(2 / 3, 4),
    }


def test_evaluation_report_cannot_overwrite_input_files(tmp_path):
    assert importlib.util.find_spec("bank_statement_ocr.evaluation") is not None
    evaluation = importlib.import_module("bank_statement_ocr.evaluation")
    assert hasattr(evaluation, "validate_report_path")

    output_path = tmp_path / "output.xlsx"
    labels_path = tmp_path / "confirmed.json"
    output_path.write_bytes(b"synthetic output")
    labels_path.write_text('{"corrections": []}', encoding="utf-8")

    for protected_path in (output_path, labels_path):
        with pytest.raises(ValueError):
            evaluation.validate_report_path(protected_path, output_path, labels_path)

    assert output_path.read_bytes() == b"synthetic output"
    assert labels_path.read_text(encoding="utf-8") == '{"corrections": []}'