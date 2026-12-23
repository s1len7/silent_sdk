@echo off
title Register Agent Auto-Resume Task
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0register-task.ps1"
echo.
pause
