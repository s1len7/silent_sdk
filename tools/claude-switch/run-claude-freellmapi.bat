@echo off
chcp 65001 >nul
title Claude Code (FreeLLMAPI)
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "run-claude-freellmapi" "Launch Claude Code with the FreeLLMAPI profile"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting Claude Code via claude-profiles.ps1 Invoke-ClaudeFreellmapi"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Invoke-ClaudeFreellmapi"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code session ended"
echo.
pause
