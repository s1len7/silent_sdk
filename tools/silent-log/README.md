# silent-log

silent_sdk 공통 로그 라이브러리다. 설계는 `docs/architecture/setup-log-format.md`를 따른다.
파일 원본은 `logfmt` 한 줄로 두고, 사람용 표시는 콘솔 형식이 맡는다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `silent-log.sh` | bash 구현. `source`해서 `logfmt`, `logfmt_file`, `log_step_start`, `log_step_finish`를 쓴다 |
| `silent-log.ps1` | PowerShell 구현. dot-source해서 `Write-Logfmt`, `Write-LogfmtFile`, `Invoke-Step`을 쓴다 |
| `silent_log.py` | Python 구현. 파일 하나를 복사해 `log(level, msg, **fields)`를 쓴다 |
| `bat-log.bat` | Windows `.bat` 래퍼용 진행 로그 공통 헬퍼. `start`·`step`·`info`·`ok`·`warn`·`err`·`end` |
| `test_log_golden.py` | 세 구현이 같은 이스케이프 결과를 내는지 검사하는 골든 테스트와 로그 회전·14일 보관 삭제 테스트 |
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

## 파일 로그 회전·보관

상시 로그가 무한히 커지지 않게 세 구현 모두 같은 상한을 쓴다 (규칙: `docs/agent/rules/device-and-setup.md` §5).

- 파일이 **1 MB**(`1000000` 바이트, `MAX_LOG_BYTES`)에 닿으면 기록을 시작하기 전에 회전한다. 회전본은 `<로그>.1`(가장 최근) ~ `<로그>.3`까지 **3개**(`LOG_KEEP`)를 유지하고, 그보다 오래된 회전본은 밀려나며 사라진다.
- 회전본은 마지막으로 쓰인 지 **14일**(`LOG_KEEP_DAYS`)이 지나면 지운다. 이 확인은 기록할 때마다 하므로 로그가 더 커지지 않아도 오래된 회전본은 정리된다.
- 회전은 파일 이름 변경으로 처리해 원본·회전본을 같은 폴더에 두고, 실패해도 기록 자체는 계속한다.

| 구현 | 쓰는 함수 | 조정 값 |
| --- | --- | --- |
| bash | `logfmt_file <경로> <수준> <메시지> [키=값 ...]` | 환경변수 `SILENT_LOG_MAX_BYTES`·`SILENT_LOG_KEEP`·`SILENT_LOG_KEEP_DAYS`, `log_rotate` 인자 |
| PowerShell | `Write-LogfmtFile -Path ... -Level ... -Msg ... -Fields ...` | `$script:LogMaxBytes`·`$script:LogKeep`·`$script:LogKeepDays`, `Invoke-LogRotation` 인자 |
| Python | `log(...)` (파일 설정 시), `rotate_if_needed`·`prune_rotated` | `MAX_LOG_BYTES`·`LOG_KEEP`·`LOG_KEEP_DAYS`와 함수 인자 |

## 골든·회전 테스트

```bash
python3 -m unittest tools/silent-log/test_log_golden.py
```

CI `static-checks`의 PowerShell job에서도 돈다.
