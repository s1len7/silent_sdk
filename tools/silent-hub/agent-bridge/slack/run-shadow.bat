@echo off
title slack-relay-bridge (Proactive Shadow Mode)
set "RELAY_PROACTIVE_MODE=shadow"
set "BAT_LOG=%~dp0..\..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "slack-relay-shadow" "Start slack-relay-bridge in proactive shadow mode"
echo [slack-relay] Starting with RELAY_PROACTIVE_MODE=shadow ...
echo [slack-relay] Close this window or press Ctrl+C to stop.
echo.
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting slack-relay-bridge via run.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "slack-relay-bridge stopped"
echo.
pause
