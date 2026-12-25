@echo off
chcp 65001 >nul
title Claude Code Settings -> Default
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Restore-ClaudeDefaultSetting"
echo.
pause
