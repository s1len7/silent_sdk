@echo off
chcp 65001 >nul
title Claude Code Settings -> FreeLLMAPI
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "set-claude-freellmapi" "Switch Claude Code settings to the FreeLLMAPI profile"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Updating settings via claude-profiles.ps1 Set-ClaudeFreellmapiSetting"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeFreellmapiSetting"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code settings updated to FreeLLMAPI"
echo.
pause
