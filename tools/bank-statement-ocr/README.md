# bank-statement-ocr

은행 거래내역 스캔 PDF/이미지를 로컬 Windows에서만 처리해 엑셀로 변환하는 프로그램이다.
기본은 RapidOCR(한국어 PP-OCRv5)과 Tesseract(kor+eng, tessdata_best) 두 엔진을 사용한다. 선택 설정에서 EasyOCR를 추가하면 정규화된 세 엔진 중 둘 이상이 일치하고 잔액 검산을 통과한 셀만 `거래내역` 시트에 입력한다. 불일치·검산 실패 셀은 비워 두고 `검수필요` 시트에 후보와 예상값을 남긴다.

## 인식 전략

- 주 엔진은 RapidOCR(한국어 PP-OCRv5)이다. 한국어와 숫자 인식률이 세 엔진 중 가장 높으므로, 셀 값은 RapidOCR 결과를 기본으로 채택한다.
- EasyOCR와 Tesseract는 검증 역할이다. 주 엔진과 다르게 읽은 셀은 검수 대상으로 표시한다.
- 약한 엔진이 늘면 일치 판정이 정답 입력을 막거나, 약한 엔진끼리 같은 오답으로 일치해 정답을 밀어낼 수 있다. 엔진 수로 인식률을 올리는 방식은 쓰지 않는다.
- 금액과 잔액은 잔액 검산을 최종 판정으로 삼는다.

## 셀 후처리 규칙

- OCR 실행 뒤 셀마다 인식 결과에 후처리를 적용한다.
- 후처리 규칙은 은행, OCR 엔진, 열마다 다르다. 규칙을 추가할 때는 적용 대상을 함께 적는다.

### 신한은행, RapidOCR 공통

- 모든 셀에서 문자열 사이에 공백이 없어야 한다. 공백이 있으면 제거한다.

### 신한은행, RapidOCR, 찾으신금액 열(3열), 맡기신금액 열(4열), 잔액 열(6열)

- 셀 값의 첫 글자가 숫자가 아니면 원화기호(\\)의 오인식으로 보고 원화기호로 바꾼다. 주로 `w`, `W`, `#`로 오인식되며, 이 글자이면 원화기호가 거의 확실하다.
- 첫 글자를 제외한 나머지에서 알파벳 `O`, `o`는 숫자 `0`의 오인식으로 보고 `0`으로 바꾼다.
- 첫 글자를 제외한 나머지에서 공백은 제거한다.

## 파일 구조

```text
tools/bank-statement-ocr/
├─ README.md
├─ pyproject.toml
├─ uv.lock
├─ config.yaml                    # 열 스키마, 임계값, OCR 엔진 목록, 모델 경로
├─ scripts/
│  ├─ download-models.ps1       # OCR 모델 및 tessdata 다운로드 (Modelscope, GitHub)
│  ├─ generate_fake_samples.ps1      # 가짜 샘플 5장과 정답 생성 (UTF-8 BOM + CRLF)
│  ├─ analyze_real_samples.ps1       # 실제 샘플 구조 분석 보조 스크립트
│  ├─ download_easyocr_models.py     # EasyOCR 한국어 모델 사전 다운로드
│  └─ evaluate_confirmed.py          # 사람 확정값 기반 오류율 집계
├─ evaluate_fake.py               # 결과 엑셀과 정답 대조 측정
├─ models/                      # 다운로드 스크립트로 받음 (git 미포함, .gitignore)
│  ├─ korean_PP-OCRv5_rec_mobile.onnx
│  ├─ ppocrv5_korean_dict.txt
│  └─ tessdata/                   # kor, eng, osd (tessdata_best)
├─ src/bank_statement_ocr/
│  ├─ main.py                     # 파이프라인 진입점, CLI, 검산·검수 조립
│  ├─ evaluation.py               # 확정값 정답 평가, 집계 전용
│  ├─ config.py                   # 설정 로더
│  ├─ dataset.py                  # 해상도별 이미지 페이지 조회
│  ├─ pdf_input.py                # pypdfium2 PDF 렌더링, 텍스트 레이어 후보
│  ├─ preprocess.py               # 방향·기울기 보정, 워터마크 분석·제거
│  ├─ grid.py                     # 격자선/머리글 기반 행·열 경계 검출
│  ├─ judge.py                    # 정규화(날짜·금액·텍스트)와 일치 판정
│  ├─ verify.py                   # 잔액 연결·날짜 순서·중복·페이지 연결 검산
│  ├─ export.py                   # 엑셀 4시트 출력
│  └─ ocr/
│     ├─ __init__.py              # OCR 공통 인터페이스, tight_crop
│     ├─ rapidocr_adapter.py      # OCR 엔진 1
│     ├─ tesseract_adapter.py     # OCR 엔진 2
│     └─ easyocr_adapter.py       # 선택형 세 번째 OCR 엔진
├─ tests/test_unit.py             # 자동 시험 (pytest)
└─ .venv/                         # 로컬 가상환경 (git 미포함)
```

## 사용법

실제 PDF 변환 명령 (desktop, 300dpi 기본):

```powershell
cd C:\Users\<user>\silent_sdk\tools\bank-statement-ocr
.\.venv\Scripts\bank-statement-ocr.exe --input "D:\은행\거래내역.pdf" --output "D:\은행\거래내역.xlsx"
```

진단 모드 (거래값을 출력하지 않고 페이지만 분석):

```powershell
.\.venv\Scripts\bank-statement-ocr.exe --input "D:\은행\거래내역.pdf" --output "D:\은행\미사용.xlsx" --diagnose --diagnose-json "D:\은행\진단.json"
```

가짜 샘플로 다시 시험할 때:

```powershell
.\.venv\Scripts\python.exe -m bank_statement_ocr.main --input C:\Users\<user>\silent_sdk\tmp\fake_dataset --output C:\Users\<user>\silent_sdk\tmp\fake_output.xlsx --dpi 200
.\.venv\Scripts\python.exe evaluate_fake.py --output C:\Users\<user>\silent_sdk\tmp\fake_output.xlsx --answers C:\Users\<user>\silent_sdk\tmp\fake_answers\fake-account-answer.json
```

선택형 EasyOCR 엔진을 추가할 때:

```powershell
uv pip install --python .venv\Scripts\python.exe --torch-backend cpu easyocr==1.7.2
.\.venv\Scripts\python.exe scripts\download_easyocr_models.py
```

모델 다운로드가 끝나면 `config.yaml`의 `ocr_engines`에 `easyocr`를 세 번째로 추가한다. 기본 구성은 기존 두 엔진만 쓴다.

사람이 확정한 값으로 자동 입력 오류율을 계산할 때:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_confirmed.py --output "D:\경로\결과.xlsx" --confirmed "D:\경로\확정값.json" --config config.yaml
```

`--confirmed`에는 페이지·원본 행·열·확정값이 든 `corrections` JSON을 전달한다. 스크립트와 선택적 `--report` 파일은 집계 지표만 출력·저장한다.

사람이 확정한 값은 JSON으로 저장해 `--corrections`로 다시 넣는다. 확정값도 잔액 검산과 날짜 순서 검사를 통과해야만 거래내역에 들어간다.

```json
{
  "corrections": [
    {"page": 5, "row": 5, "column": "출금", "value": "50000"}
  ]
}
```

```powershell
.\.venv\Scripts\bank-statement-ocr.exe --input "...\거래내역.pdf" --output "...\거래내역_확정.xlsx" --corrections "...\corrections.json"
```

## 출력 시트

- `거래내역`: 페이지·원본 행과 설정된 열. 불일치·검산 실패 셀은 비우고 강조 색을 칠한다.
- `검수필요`: 페이지, 행, 열, OCR1·OCR2 후보, EasyOCR 사용 시 OCR3 후보, 텍스트레이어 후보, 검산 예상값, 확정값, 처리상태.
- `검산결과`: 행 잔액 차이, 페이지 연결, 페이지 합계 차이, 날짜 순서, 구조 오류·중복 등.
- `실행정보`: 페이지 수, 행 수, 자동 입력·검수 건수, 열별 불일치율, 모델·패키지 버전과 SHA256.

## 실제 열 머리글 확정 후 바꿀 설정

`config.yaml`만 수정한다.

- `columns`: 실제 표의 열 이름, 순서, `type`(date/money/text), `role`(date/description/deposit/withdrawal/balance/text)
- `thresholds`: 기울기 일치·잔차 한계(`tilt_agree_deg`, `residual_tilt_max_deg`), 워터마크 손실 한계(`watermark_dark_loss_max`), 빈 셀 판정(`empty_ink_ratio`), 격자선 비율(`grid_line_min_ratio`, `grid_vertical_min_ratio`)
- `models`: RapidOCR 모델·사전 경로, Tesseract tessdata 경로·언어, EasyOCR 모델 디렉터리
- `ocr_engines`: 기본은 `rapidocr`, `tesseract`; 선택 시 `easyocr`를 세 번째에 추가

## 시험

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 모델·환경 기록

- RapidOCR `korean_PP-OCRv5_rec_mobile.onnx` SHA256 `cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b`
- 사전 `ppocrv5_korean_dict.txt` SHA256 `a88071c68c01707489baa79ebe0405b7beb5cca229f4fc94cc3ef992328802d7`
- Tesseract 5.4.0.20240606, tessdata_best kor `f888d403...`, eng `8280aed0...`, osd `9cf5d576...` (전체 해시는 실행정보 시트 참조)
- 런타임 네트워크를 쓰지 않는다. 모델 파일은 미리 `models/`에 둔 것을 읽는다.

## 알려진 한계 (가짜 샘플 기준으로 확인된 것)

- 날짜·금액 열은 두 엔진 일치율이 높지만, 적요·거래점 텍스트 열은 Tesseract가 한글 글자 사이에 공백을 넣어 불일치가 많다. 불일치 셀은 자동 입력하지 않고 검수필요로 간다.
- EasyOCR는 선택형 CPU 엔진이며 별도 설치·모델 다운로드가 필요하다. 모델이 준비되지 않으면 런타임 다운로드를 시도하지 않고 실패한다.
- 원근 왜곡·페이지 휘어짐 보정과 표 잘림 자동 감지는 구현하지 않았다. 기울기·방향 보정, 워터마크 제거, 구조 오류 표시까지만 한다.
- 워터마크는 옅은 회색·평평한 영역 기준으로 판별하므로 색이 있는 로고 워터마크는 놓칠 수 있다. 제거 뒤 진한 픽셀 손실은 셀별이 아니라 페이지 전체 비율로 검사한다.
- PDF 텍스트 레이어 후보는 참고용으로만 기록하고 입력에 쓰지 않는다.

## 현재까지의 한계 (실제 데이터로 확인된  것)

- 순수 숫자와 일반문자만 들어있는 셀(예: 06.16~09.21)의 인식률은 높은편이나, 복합언어로 구성된 셀의 인식률이 낮음
  - 예1. 타행IB (한글 + 영어)
  - 예2. \300,469 (KRW 원화기호 + 콤마기호 포함 숫자)
