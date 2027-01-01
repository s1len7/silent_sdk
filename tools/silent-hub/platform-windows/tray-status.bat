@echo off
title silent-hub Launcher
echo [silent-hub] Starting system tray indicator in the background...
echo [silent-hub] Check the taskbar notification area (^ icon, bottom-right).
start "" conhost.exe --headless powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tray-status.ps1"
echo.
pause
