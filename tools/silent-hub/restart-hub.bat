@echo off
title silent-hub Restart
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "restart-hub" "Restart the silent-hub tray"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running restart-hub.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart-hub.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "restart-hub.ps1 finished"
pause
