@echo off
chcp 65001 >nul
title Claude Code Settings -> Default
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "set-claude-default" "Restore the default Claude Code settings"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Updating settings via claude-profiles.ps1 Restore-ClaudeDefaultSetting"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Restore-ClaudeDefaultSetting"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code default settings restored"
echo.
pause
