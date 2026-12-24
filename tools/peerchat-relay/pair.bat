@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
set "CODE=%~2"

if "%PROFILE%"=="" (
    set /p "PROFILE=Profile name (e.g. junie, cline): "
)

echo [silent_sdk][peerchat-relay][pair] profile=%PROFILE%
if "%CODE%"=="" (
    python pair.py --profile "%PROFILE%"
) else (
    python pair.py --profile "%PROFILE%" --code "%CODE%"
)
echo.
pause
