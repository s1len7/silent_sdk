@echo off
setlocal
cd /d "%~dp0"
set /p TOOL_NAME=Tool name (blank = all): 
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if "%TOOL_NAME%"=="" (
  if /i "%MODE%"=="apply" (
    python migrate.py --apply
  ) else (
    python migrate.py
  )
) else (
  if /i "%MODE%"=="apply" (
    python migrate.py --tool "%TOOL_NAME%" --apply
  ) else (
    python migrate.py --tool "%TOOL_NAME%"
  )
)
pause
