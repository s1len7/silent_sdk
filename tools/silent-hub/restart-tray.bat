@echo off
title silent-hub Restart
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart-tray.ps1"
pause
