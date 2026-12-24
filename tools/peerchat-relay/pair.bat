@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
set "CODE=%~2"

if "%PROFILE%"=="" (
    set /p "PROFILE=Profile name (e.g. junie, cline): "
)
if "%CODE%"=="" (
    set /p "CODE=One-time pairing code (agp_...): "
)

echo [silent_sdk][peerchat-relay][pair] profile=%PROFILE%
python pair.py --profile "%PROFILE%" --code "%CODE%"
echo.
pause
