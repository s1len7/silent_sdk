@echo off
chcp 65001 >nul
title Claude Code Settings -> Aclide
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeAclideSetting"
echo.
pause
