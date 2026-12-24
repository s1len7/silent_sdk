@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
if "%PROFILE%"=="" set "PROFILE=relay"

set "CONFIG=%~2"
if "%CONFIG%"=="" set "CONFIG=config.json"

echo [silent_sdk][peerchat-relay] profile=%PROFILE% config=%CONFIG%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -BotProfile "%PROFILE%" -ConfigPath "%CONFIG%"
echo.
pause
