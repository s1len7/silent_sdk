@echo off
title Claude Code (Default)
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "run-claude-default" "Launch Claude Code with the Default profile"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting Claude Code via claude-profiles.ps1 Invoke-ClaudeDefault"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Invoke-ClaudeDefault"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code session ended"
echo.
pause
