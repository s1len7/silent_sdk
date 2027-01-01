@echo off
chcp 65001 >nul
title remote-bridge
set "BAT_LOG=%~dp0..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "remote-mcp" "Start remote-bridge"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting remote-bridge via run.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "remote-bridge stopped"
echo.
pause
