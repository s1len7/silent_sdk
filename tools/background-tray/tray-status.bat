@echo off
title Background Tray Status
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tray-status.ps1"
echo.
pause
