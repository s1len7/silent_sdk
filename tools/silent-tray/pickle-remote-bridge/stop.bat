@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0..\..\silent-log\silent-log.ps1'; Stop-ScheduledTask -TaskName 'remote-bridge' -ErrorAction SilentlyContinue; $pids = @(); Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $pids += $_.OwningProcess }; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*pickle-remote-bridge*run.ps1*' -or ($_.Name -in @('python.exe','pythonw.exe') -and $_.CommandLine -like '*server.py*') } | ForEach-Object { $pids += $_.ProcessId }; $pids | Select-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-LogConsole 'pickle-remote-bridge' ('Stopped PID ' + $_) }; Write-LogConsole 'pickle-remote-bridge' 'remote-bridge stopped.'"
echo.
pause
