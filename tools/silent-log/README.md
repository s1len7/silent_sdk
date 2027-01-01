# silent-log

silent_sdk 공통 로그 라이브러리다. 설계는 `.agents/architecture/setup-log-format.md`를 따른다.
파일 원본은 `logfmt` 한 줄로 두고, 사람용 표시는 콘솔 형식이 맡는다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `silent-log.sh` | bash 구현. `source`해서 `logfmt`, `log_step_start`, `log_step_finish`를 쓴다 |
| `silent-log.ps1` | PowerShell 구현. dot-source해서 `Write-Logfmt`, `Write-LogfmtFile`, `Invoke-Step`을 쓴다 |
| `silent_log.py` | Python 구현. 파일 하나를 복사해 `log(level, msg, **fields)`를 쓴다 |
| `bat-log.bat` | Windows `.bat` 래퍼용 진행 로그 공통 헬퍼. `start`·`step`·`info`·`ok`·`warn`·`err`·`end` |
| `test_log_golden.py` | 세 구현이 같은 이스케이프 결과를 내는지 검사하는 골든 테스트 |
| `../tests/test_bat_log.py` | `tools/**/*.bat`가 `bat-log.bat`를 쓰는지, 경로·인코딩·레이블을 정적으로 검사 |

## 사용

- 앱 이름은 환경변수 `SILENT_LOG_APP`으로 바꾸고, 없으면 `silent_sdk`다.
- 콘솔 형식은 `YYYY-MM-DD HH:MM:SS.mmm [<app>][<module>] <msg>`다.
- 다른 프로그램에서는 언어별 파일 하나를 복사해 쓴다. 복사본 첫머리의 버전과 원본 주소로 낡았는지 확인한다.
- `.bat`에서는 `%~dp0` 기준 상대 경로로 헬퍼를 찾고, 없으면 로그 없이 원래 동작만 하도록 `if exist`로 감싼다. 시각은 호출할 때마다 PowerShell로 구해 한국어·영어 로케일과 무관하게 같은 형식을 낸다. `end`의 인자는 직전 명령의 `%ERRORLEVEL%`을 넘긴다.

  ```bat
  set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
  if exist "%BAT_LOG%" call "%BAT_LOG%" start "restart-tray" "Restart the silent-hub tray"
  if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running restart-tray.ps1"
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart-tray.ps1"
  set "BAT_RC=%ERRORLEVEL%"
  if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "restart-tray.ps1 finished"
  ```

## 골든 테스트

```bash
python3 -m unittest tools/silent-log/test_log_golden.py
```

CI `static-checks`의 PowerShell job에서도 돈다.
