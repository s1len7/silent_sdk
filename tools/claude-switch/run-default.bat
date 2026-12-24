@echo off
title Claude Code (Default)
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Invoke-ClaudeDefault"
echo.
pause
