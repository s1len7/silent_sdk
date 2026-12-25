@echo off
chcp 65001 >nul
title Claude Code Settings -> FreeLLMAPI
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeFreellmapiSetting"
echo.
pause
