@echo off
title Claude Code (Aclide)
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Invoke-ClaudeAclide"
echo.
pause
