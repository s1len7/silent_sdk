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
set /p TOOL_NAME=Tool name (blank = all): 
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if "%TOOL_NAME%"=="" (
  if /i "%MODE%"=="apply" (
    %PYTHON_CMD% migrate.py --apply
  ) else (
    %PYTHON_CMD% migrate.py
  )
) else (
  if /i "%MODE%"=="apply" (
    %PYTHON_CMD% migrate.py --tool "%TOOL_NAME%" --apply
  ) else (
    %PYTHON_CMD% migrate.py --tool "%TOOL_NAME%"
  )
)
pause
