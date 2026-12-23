@echo off
title silent_sdk Repository Updater
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\update-repo\update-repo.ps1"
echo.
pause
