# devices/_shared

여러 장비의 설치·운영 스크립트가 공통으로 참조하는 공용 라이브러리와 훅 폴더다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `run_modules.sh` | 장비 모듈 순차 실행기 |
| `setup_log_shipper.sh` | 셋업 실패 로그 전송 유틸리티 |
| `lib-heartbeat.ps1` | Windows 예약 작업·하트비트 공용 함수 |
| `lib-path-verify.ps1` | Windows 경로 검증 공용 함수 |
| `lib-python.ps1` | Windows 공용 Python 탐색·검증(`Resolve-PythonExe`, `-Windowed`, WindowsApps 스텁 제외) |
| `lib-autostart.ps1` | Windows 예약 작업(자동시작) 등록·사용자 접근 권한(FA ACL) 부여 공용 함수(`Register-AutostartTask`·`Grant-AutostartTaskAccess`) |
| `hooks/` | 공용 훅 스크립트 |
