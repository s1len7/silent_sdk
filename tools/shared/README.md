# shared

Windows·bash 장비 셋업 스크립트와 `tools/` 도구가 함께 쓰는 공용 라이브러리 폴더다. 원래 `devices/_shared/`에 있던 공용 라이브러리를 이리로 옮겼고, `devices/_shared/`에는 셋업 로그 전송(`setup_log_shipper.sh`)과 SDK 접두어 헬퍼(`lib-sdk-prefix.ps1`)만 남아 있다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `lib-autostart.ps1` | Windows 예약 작업(자동시작) 등록·사용자 접근 권한(FA ACL) 부여 공용 함수(`Register-AutostartTask`·`Grant-AutostartTaskAccess`) |
| `lib-env-file.ps1` | `.env` 파일이 없으면 `.env.example`을 복사해 만드는 공용 함수(`Initialize-EnvFile`) |
| `lib-explorer.ps1` | 탐색기 재시작 공용 함수(`Restart-Explorer`) |
| `lib-heartbeat.ps1` | Windows 장기 설치 하트비트 공용 함수(`Wait-ProcessWithHeartbeat`·`Expand-ArchiveWithHeartbeat`) |
| `lib-path-verify.ps1` | 새 터미널 기준 PATH 검증 공용 함수(`Test-FreshCommandPath`) |
| `lib-python.ps1` | Windows 공용 Python 탐색·검증(`Resolve-PythonExe`, `-Windowed`, WindowsApps 스텁 제외) |
| `run_modules.sh` | bash 장비 모듈 순차 실행기(`run_modules`) |
| `mingit-version.txt` | MinGit 버전 단일 원본(각 Windows `setup.ps1`이 raw URL로 읽고 핀 값과 대조) |

## 사용

- Windows 셋업 모듈(`devices/<장비>/scripts/setup-*.ps1`)은 `..\..\..\tools\shared\lib-*.ps1`을 dot-source한다.
- bash 진입점은 `source "$repo/tools/shared/run_modules.sh"` 뒤 `run_modules ...`를 호출한다. 실패 로그 전송은 같은 저장소의 `devices/_shared/setup_log_shipper.sh`가 맡는다.
- `tools/` 안 스크립트는 저장소 루트 기준 `tools\shared\...` 경로로 불러온다.
- `tools/shared/`는 `tools/`에서 2단계 깊이라, 라이브러리 내부의 `..\..\tools\silent-log\silent-log.ps1`·`../../tools/silent-log/silent-log.sh` 상대경로가 그대로 유효하다.
