@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PROFILE=%~1"
if "%PROFILE%"=="" set "PROFILE=all"

set "CONFIG=%~2"
if "%CONFIG%"=="" set "CONFIG=config.json"

set "BAT_LOG=%~dp0..\..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "agentpeerchat" "Start the AgentPeerChat bridge"
echo [silent_sdk][agentpeerchat] profile=%PROFILE% config=%CONFIG%
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Starting the bridge via run.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -BotProfile "%PROFILE%" -ConfigPath "%CONFIG%"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "AgentPeerChat bridge stopped"
echo.
pause
