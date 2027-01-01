@echo off
title Register Agent Auto-Resume Task
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "register-task" "Register the agent-auto-resume scheduled task"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running register-task.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0register-task.ps1"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "register-task.ps1 finished"
echo.
pause
