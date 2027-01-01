@echo off
title slack-relay-bridge
set "BAT_LOG=%~dp0..\..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "slack-relay" "Start slack-relay-bridge"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting slack-relay-bridge via run.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "slack-relay-bridge stopped"
echo.
pause
