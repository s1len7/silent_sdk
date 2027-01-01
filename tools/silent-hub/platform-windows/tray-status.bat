@echo off
title silent-hub Launcher
set "BAT_LOG=%~dp0..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "tray-status" "Start the silent-hub tray indicator"
echo [silent-hub] Starting system tray indicator in the background...
echo [silent-hub] Check the taskbar notification area (^ icon, bottom-right).
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Launching tray-status.ps1 headless"
start "" conhost.exe --headless powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tray-status.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "tray-status.ps1 launched"
echo.
pause
