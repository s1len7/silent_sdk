@echo off
title Background Tray Launcher
echo [background-tray] Starting system tray indicator in the background...
echo [background-tray] Check the taskbar notification area (^ icon, bottom-right).
start /b "" conhost.exe --headless powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tray-status.ps1"
echo.
pause
