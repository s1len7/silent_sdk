@echo off
chcp 65001 >nul
title remote-bridge
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
echo.
pause
