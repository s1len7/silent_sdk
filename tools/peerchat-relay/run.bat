@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
if "%PROFILE%"=="" set "PROFILE=relay"

set "CONFIG=%~2"
if "%CONFIG%"=="" set "CONFIG=config.json"
if not exist "%CONFIG%" set "CONFIG=config.example.json"

echo [silent_sdk][peerchat-relay] profile=%PROFILE% config=%CONFIG%
python bridge.py --profile "%PROFILE%" --config "%CONFIG%"
echo.
pause
