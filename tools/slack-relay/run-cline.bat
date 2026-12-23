@echo off
title Slack Relay Bridge (Cline Profile)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -BotProfile cline
echo.
pause
