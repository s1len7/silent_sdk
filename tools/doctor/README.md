# silent_sdk doctor

저장소 문서와 구조가 규칙과 어긋난 곳을 읽기 전용으로 검사합니다. 장비 설정은 건드리지 않습니다.

## 사용법

```bash
python tools/doctor/doctor.py
```

저장소 루트를 인자로 줄 수도 있습니다. Windows에서는 `py tools\doctor\doctor.py`로 실행합니다.

## 검사 항목

- 루트 README 장비 표와 `devices/` 폴더 대조, 중복 섹션
- 장비별 README·AGENTS·CLAUDE·GEMINI 존재와 CLAUDE·GEMINI 동일 여부
- README 전체 구조(장비명, 사양표, `## 기능`, 전체 설치 명령 위치, 기능별 Setup·다시 실행 줄)
- 셋업 단계 목록과 문서별 순서 일치(README와 카테고리 `docs/*.md` 각각 안의 순서를 단계 순서와 대조), README에 없는 모듈
- 깨진 상대 링크, 깨진 글자, 줄바꿈(.sh는 LF, .ps1은 CRLF)

## 기준선

의도적인 상태(비활성화 모듈, 사양표 없는 장비 등)는 `doctor-baseline.txt`에 문제 문자열을 한 줄씩 적어 보고에서 제외합니다. 의도적 변경은 doctor 코드를 고치지 않고 기준선 한 줄로 넘깁니다.
