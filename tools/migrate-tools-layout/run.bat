@echo off
setlocal
cd /d "%~dp0"
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "migrate-tools-layout" "Migrate tools folders to the standard layout"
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
if exist "%BAT_LOG%" call "%BAT_LOG%" step 2 3 "Reading tool name and mode from input"
set /p TOOL_NAME=Tool name (blank = all): 
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if exist "%BAT_LOG%" call "%BAT_LOG%" step 3 3 "Running migrate.py"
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
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "migrate.py finished"
pause
