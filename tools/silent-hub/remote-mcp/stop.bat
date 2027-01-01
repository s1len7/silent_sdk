@echo off
chcp 65001 >nul
set "BAT_LOG=%~dp0..\..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "remote-mcp-stop" "Stop remote-bridge"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 1 "Stopping the remote-bridge task and processes"
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0..\..\silent-log\silent-log.ps1'; Stop-ScheduledTask -TaskName 'remote-bridge' -ErrorAction SilentlyContinue; $pids = @(); Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $pids += $_.OwningProcess }; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*remote-mcp*run.ps1*' -or ($_.Name -in @('python.exe','pythonw.exe') -and $_.CommandLine -like '*server.py*') } | ForEach-Object { $pids += $_.ProcessId }; $pids | Select-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-LogConsole 'remote-mcp' ('Stopped PID ' + $_) }; Write-LogConsole 'remote-mcp' 'remote-bridge stopped.'"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "remote-bridge stopped"
echo.
pause
