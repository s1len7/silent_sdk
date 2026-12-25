@echo off
title Claude Code (Codyssey)
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Invoke-ClaudeCodyssey"
echo.
pause
