@echo off
chcp 65001 >nul
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "enqueue-task" "Enqueue an agent-auto-resume task"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running enqueue-task.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0enqueue-task.ps1" %*
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "enqueue-task.ps1 finished"
echo.
pause
