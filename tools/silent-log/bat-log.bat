@echo off
rem Shared progress log helper for Windows .bat launchers.
rem File: tools/silent-log/bat-log.bat
rem Console line format: YYYY-MM-DD HH:MM:SS.mmm [app][module] message
rem app comes from SILENT_LOG_APP and defaults to silent_sdk.
rem
rem Usage from another .bat file:
rem   set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" start "module" "What this script does"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 3 "Step description"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" info "Message"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" ok "Message"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" warn "Message"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" err "Message"
rem   if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Result message"
rem
rem No setlocal here: start and end share BAT_LOG_* state in the caller scope.
rem start, step, info, ok, warn and err return 0; end returns its exit code.

set "BAT_LOG_CMD=%~1"
if not defined BAT_LOG_CMD exit /b 0
if "%BAT_LOG_CMD%"=="start" goto :bl_start
if "%BAT_LOG_CMD%"=="step" goto :bl_step
if "%BAT_LOG_CMD%"=="info" goto :bl_info
if "%BAT_LOG_CMD%"=="ok" goto :bl_ok
if "%BAT_LOG_CMD%"=="warn" goto :bl_warn
if "%BAT_LOG_CMD%"=="err" goto :bl_err
if "%BAT_LOG_CMD%"=="end" goto :bl_end
exit /b 0

:bl_start
set "BAT_LOG_MODULE=%~2"
if not defined BAT_LOG_MODULE set "BAT_LOG_MODULE=bat"
if defined SILENT_LOG_APP (set "BAT_LOG_APP=%SILENT_LOG_APP%") else set "BAT_LOG_APP=silent_sdk"
set "BAT_LOG_DESC=%~3"
call :bl_stamp
set "BAT_LOG_START_EPOCH=%BAT_LOG_EPOCH%"
echo ================================================================
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] start: %BAT_LOG_DESC%
echo ================================================================
exit /b 0

:bl_step
call :bl_stamp
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] [%~2/%~3] %~4
exit /b 0

:bl_info
call :bl_stamp
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] %~2
exit /b 0

:bl_ok
call :bl_stamp
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] [OK] %~2
exit /b 0

:bl_warn
call :bl_stamp
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] [WARN] %~2
exit /b 0

:bl_err
call :bl_stamp
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] [ERR] %~2
exit /b 0

:bl_end
set "BAT_LOG_RC=%~2"
if not defined BAT_LOG_RC set "BAT_LOG_RC=0"
set "BAT_LOG_MSG=%~3"
call :bl_stamp
set "BAT_LOG_SECONDS=0"
if defined BAT_LOG_START_EPOCH set /a BAT_LOG_SECONDS=%BAT_LOG_EPOCH% - %BAT_LOG_START_EPOCH% >nul 2>&1
if not defined BAT_LOG_SECONDS set "BAT_LOG_SECONDS=0"
if %BAT_LOG_SECONDS% LSS 0 set "BAT_LOG_SECONDS=0"
set "BAT_LOG_STATUS=[OK]"
if not "%BAT_LOG_RC%"=="0" set "BAT_LOG_STATUS=[ERR]"
if not defined BAT_LOG_MSG goto :bl_end_plain
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] %BAT_LOG_STATUS% %BAT_LOG_MSG% exit=%BAT_LOG_RC% elapsed=%BAT_LOG_SECONDS%s
goto :bl_end_done
:bl_end_plain
echo %BAT_LOG_NOW% [%BAT_LOG_APP%][%BAT_LOG_MODULE%] %BAT_LOG_STATUS% finished exit=%BAT_LOG_RC% elapsed=%BAT_LOG_SECONDS%s
:bl_end_done
if "%BAT_LOG_RC%"=="0" exit /b 0
exit /b %BAT_LOG_RC%

:bl_stamp
set "BAT_LOG_NOW="
set "BAT_LOG_EPOCH="
for /f "usebackq tokens=1,2 delims=|" %%a in (`powershell -NoProfile -NonInteractive -Command "$n=Get-Date; $inv=[System.Globalization.CultureInfo]::InvariantCulture; $e=[int][Math]::Floor(($n.ToUniversalTime() - [datetime]::new(1970,1,1)).TotalSeconds); $n.ToString('yyyy-MM-dd HH:mm:ss.fff', $inv) + '|' + $e" 2^>nul`) do (
    set "BAT_LOG_NOW=%%a"
    set "BAT_LOG_EPOCH=%%b"
)
if not defined BAT_LOG_NOW set "BAT_LOG_NOW=%DATE% %TIME%"
if not defined BAT_LOG_EPOCH set "BAT_LOG_EPOCH=0"
exit /b 0
