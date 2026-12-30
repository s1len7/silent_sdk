@echo off
title silent-tray Restart
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart-tray.ps1"
pause
