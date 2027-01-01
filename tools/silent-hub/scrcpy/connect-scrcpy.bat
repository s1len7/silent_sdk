@echo off
rem Double-click launcher for connect-scrcpy.ps1 (args pass through,
rem e.g. connect-scrcpy.bat -Serial R3KL -Name dan-s26)
set "BAT_LOG=%~dp0..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "connect-scrcpy" "Connect an Android phone over scrcpy"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Running connect-scrcpy.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0connect-scrcpy.ps1" %*
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "connect-scrcpy.ps1 finished"
pause
