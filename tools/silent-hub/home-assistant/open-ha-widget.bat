@echo off
set "BAT_LOG=%~dp0..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "open-ha-widget" "Open the Home Assistant widget"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running open-ha-widget.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0open-ha-widget.ps1" %*
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "open-ha-widget.ps1 finished"
pause
