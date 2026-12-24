# devices/_shared

여러 장비의 설치·운영 스크립트가 공통으로 참조하는 공용 라이브러리와 훅 폴더다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `lib.sh` | Linux/macOS 셸 스크립트 공용 함수 |
| `run_modules.sh` | 장비 모듈 순차 실행기 |
| `send_setup_log.sh` | 셋업 실패 로그 전송 유틸리티 |
| `lib-log.ps1` | Windows 셋업 로그 공용 함수 |
| `silent_log.py` | Python 공통 로그 라이브러리 (파일 하나 복사해 재사용) |
| `lib-heartbeat.ps1` | Windows 예약 작업·하트비트 공용 함수 |
| `lib-path-verify.ps1` | Windows 경로 검증 공용 함수 |
| `hooks/` | 공용 훅 스크립트 |

## 로그 골든 테스트

bash·PowerShell·Python 로그 이스케이프가 같은 결과를 내는지 검사한다.
CI `static-checks`의 PowerShell job에서도 돈다.

```bash
python3 -m unittest devices/_shared/test_log_golden.py
```
