@echo off
chcp 65001 >nul
title Claude Code Settings -> Codyssey
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "set-claude-codyssey" "Switch Claude Code settings to the Codyssey profile"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Updating settings via claude-profiles.ps1 Set-ClaudeCodysseySetting"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0claude-profiles.ps1'; Set-ClaudeCodysseySetting"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "Claude Code settings updated to Codyssey"
echo.
pause
