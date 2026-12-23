@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "Stop-ScheduledTask -TaskName 'Remote Bridge' -ErrorAction SilentlyContinue; $pids = @(); Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $pids += $_.OwningProcess }; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*pickle-remote-bridge*run.ps1*' -or ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*server.py*') } | ForEach-Object { $pids += $_.ProcessId }; $pids | Select-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-Host ('Stopped PID ' + $_) }; Write-Host 'Remote Bridge stopped.'"
echo.
pause
