@echo off
title Slack Relay Bridge (Proactive Shadow Mode)
set "RELAY_PROACTIVE_MODE=shadow"
echo [slack-relay] Starting with RELAY_PROACTIVE_MODE=shadow ...
echo [slack-relay] Close this window or press Ctrl+C to stop.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
echo.
pause
