@echo off
setlocal
cd /d "%~dp0"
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
set /p CHANNEL_ID=Discord channel ID: 
if "%CHANNEL_ID%"=="" (
  echo canceled: empty channel ID
  pause
  exit /b 1
)
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if /i "%MODE%"=="apply" (
  %PYTHON_CMD% purge_channel.py --channel "%CHANNEL_ID%" --apply
) else (
  %PYTHON_CMD% purge_channel.py --channel "%CHANNEL_ID%"
)
pause
