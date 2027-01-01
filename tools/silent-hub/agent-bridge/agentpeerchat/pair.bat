@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "BAT_LOG=%~dp0..\..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "agentpeerchat-pair" "Pair this agent with AgentPeerChat"

set "PROFILE=%~1"
set "CODE=%~2"

if "%PROFILE%"=="" (
    set /p "PROFILE=Profile name (e.g. junie, cline): "
)

set "PYTHON_CMD="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
) else if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
    set "PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python313\python.exe""
) else if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python311\python.exe""
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py -3"
    ) else (
        set "PYTHON_CMD=python"
    )
)
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 2 "Python runtime detected"

echo [silent_sdk][agentpeerchat][pair] profile=%PROFILE% python=%PYTHON_CMD%
if exist "%BAT_LOG%" call "%BAT_LOG%" step 2 2 "Running pair.py"
if "%CODE%"=="" (
    %PYTHON_CMD% pair.py --profile "%PROFILE%"
) else (
    %PYTHON_CMD% pair.py --profile "%PROFILE%" --code "%CODE%"
)
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "pair.py finished"
echo.
pause
