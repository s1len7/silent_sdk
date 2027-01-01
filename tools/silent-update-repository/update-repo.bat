@echo off
chcp 65001 >nul
title silent_sdk Repository Updater
set "BAT_LOG=%~dp0..\silent-log\bat-log.bat"
if exist "%BAT_LOG%" call "%BAT_LOG%" start "update-repo" "Update silent_sdk to origin/main"
set "REPO_ROOT=%~dp0..\.."
cd /d "%REPO_ROOT%"
set "TMP_PS1=%TEMP%\silent-update-repository.ps1"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 1 3 "Copying update-repo.ps1 to TEMP"
copy /y "%~dp0update-repo.ps1" "%TMP_PS1%" >nul
if exist "%BAT_LOG%" call "%BAT_LOG%" step 2 3 "Running the repository updater"
powershell -NoProfile -ExecutionPolicy Bypass -File "%TMP_PS1%" -RepoRoot "%CD%"
set "BAT_RC=%ERRORLEVEL%"
if exist "%BAT_LOG%" call "%BAT_LOG%" step 3 3 "Removing the temporary script"
del /f /q "%TMP_PS1%" >nul 2>&1
if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "repository update finished"
echo.
pause
