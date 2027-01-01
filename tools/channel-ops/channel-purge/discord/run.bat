@echo off
setlocal
cd /d "%~dp0"
set "BAT_LOG=%~dp0..\..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "channel-purge-discord" "Purge messages from a Discord channel"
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
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 3 "Python runtime detected"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 2 3 "Reading channel ID and mode from input"
set /p CHANNEL_ID=Discord channel ID: 
if "%CHANNEL_ID%"=="" (
  echo canceled: empty channel ID
  if exist "%BAT_LOG%" call "%BAT_LOG%" err "canceled: empty channel ID"
  pause
  exit /b 1
)
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if /i "%MODE%"=="apply" (
  if exist "%BAT_LOG%" call "%BAT_LOG%" step 3 3 "Running purge_channel.py with apply"
  %PYTHON_CMD% purge_channel.py --channel "%CHANNEL_ID%" --apply
) else (
  if exist "%BAT_LOG%" call "%BAT_LOG%" step 3 3 "Running purge_channel.py in dry-run"
  %PYTHON_CMD% purge_channel.py --channel "%CHANNEL_ID%"
)
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "purge_channel.py finished"
pause
