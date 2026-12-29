@echo off
setlocal
cd /d "%~dp0"
set /p CHANNEL_ID=Discord channel ID: 
if "%CHANNEL_ID%"=="" (
  echo canceled: empty channel ID
  pause
  exit /b 1
)
set /p MODE=Mode [dry-run / apply] (default dry-run): 
if /i "%MODE%"=="apply" (
  python purge_channel.py --channel "%CHANNEL_ID%" --apply
) else (
  python purge_channel.py --channel "%CHANNEL_ID%"
)
pause
