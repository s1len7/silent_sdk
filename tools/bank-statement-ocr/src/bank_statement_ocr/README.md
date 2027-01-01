# bank_statement_ocr

은행 거래내역 OCR 변환 패키지다. 진입점 [main.py](main.py)(PDF·이미지 → 렌더링 → 전처리 → 격자 검출 → 셀 OCR → 일치 판정 → 잔액 검산 → 엑셀), 설정 `config.py`, 입출력 `pdf_input.py`·`dataset.py`·`export.py`, 판정 `grid.py`·`judge.py`·`verify.py`, 평가 `evaluation.py`, 진행 표시 `progress.py`, OCR 어댑터 [ocr/](ocr/README.md)가 있다.
