@echo off
chcp 65001 >nul
title Claude Code Settings -> Aclide
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "set-claude-aclide" "Switch Claude Code settings to the Aclide profile"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Updating settings via claude-profiles.ps1 Set-ClaudeAclideSetting"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeAclideSetting"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code settings updated to Aclide"
echo.
pause
