@echo off
rem Double-click launcher for connect-scrcpy.ps1 (args pass through,
rem e.g. connect-scrcpy.bat -Serial R3KL -Name dan-s26)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0connect-scrcpy.ps1" %*
pause
