@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
set "CODE=%~2"

if "%PROFILE%"=="" (
    set /p "PROFILE=Profile name (e.g. junie, cline): "
)

set "PYTHON_CMD=python"
python --version >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
    ) else (
        py -3 --version >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -3"
    )
)

echo [silent_sdk][peerchat-relay][pair] profile=%PROFILE%
if "%CODE%"=="" (
    %PYTHON_CMD% pair.py --profile "%PROFILE%"
) else (
    %PYTHON_CMD% pair.py --profile "%PROFILE%" --code "%CODE%"
)
echo.
pause
