@echo off
chcp 65001 >nul
title Claude Code Settings -> Codyssey
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeCodysseySetting"
echo.
pause
