@echo off
chcp 65001 >nul
title silent_sdk Repository Updater
set "REPO_ROOT=%~dp0..\.."
cd /d "%REPO_ROOT%"
set "TMP_PS1=%TEMP%\silent-update-repository.ps1"
copy /y "%~dp0update-repo.ps1" "%TMP_PS1%" >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%TMP_PS1%" -RepoRoot "%CD%"
del /f /q "%TMP_PS1%" >nul 2>&1
echo.
pause
