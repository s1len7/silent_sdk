@echo off
chcp 65001 >nul
title Remote Bridge
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
echo.
pause
