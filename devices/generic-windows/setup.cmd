@echo off
rem silent_sdk generic-windows core setup (setup.cmd)
rem
rem Core is the profile below lite: core < lite < standard < complete.
rem lite/standard/complete run from setup.ps1 (PowerShell); core runs from
rem this file in Command Prompt only, for machines where PowerShell does
rem not start. No administrator rights are needed; everything installs
rem per-user. Steps: MinGit, Zed, OpenCode, DuckChat and Explorer settings.
rem RDP, OpenSSH, UPnP, time sync, power, Tailscale, RaiDrive, Korean
rem language and VS Code stay in lite and above (setup.ps1).
rem
rem Usage:
rem   setup.cmd            install or repair the core steps
rem   setup.cmd /dryrun    check only, change no settings
rem   setup.cmd /nopause   do not pause at the end when double-clicked
rem
rem JSON settings are merged with a pinned jq helper downloaded to TEMP
rem and deleted afterwards, because cmd has no JSON parser. A settings
rem file jq cannot parse (for example JSONC comments) is left untouched
rem and that step fails instead of overwriting user settings.
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title silent_sdk generic-windows core setup

set "DRYRUN=0"
set "NOPAUSE=0"
if /i "%~1"=="/dryrun" set "DRYRUN=1"
if /i "%~1"=="/nopause" set "NOPAUSE=1"
if /i "%~2"=="/dryrun" set "DRYRUN=1"
if /i "%~2"=="/nopause" set "NOPAUSE=1"
if /i "%~1"=="/?" goto :usage
if /i "%~1"=="/help" goto :usage
if not "%~1"=="" if /i not "%~1"=="/dryrun" if /i not "%~1"=="/nopause" goto :usage_error
if not "%~2"=="" if /i not "%~2"=="/dryrun" if /i not "%~2"=="/nopause" goto :usage_error
if not "%~3"=="" goto :usage_error

set "WORK=%TEMP%\silent-sdk-core-%RANDOM%-%RANDOM%"
set "LOG=%TEMP%\silent-sdk-core-setup.log"
set "SUMMARY=%WORK%\summary.txt"
set "JQ=%WORK%\jq.exe"
set "JQ_READY=0"
set "OK_COUNT=0"
set "SKIP_COUNT=0"
set "FAIL_COUNT=0"
set "DRY_COUNT=0"
set "EXPLORER_RESTART=0"
if "%DRYRUN%"=="0" (
    if not exist "%WORK%" mkdir "%WORK%" >nul 2>&1
    type nul > "%SUMMARY%"
    >>"%LOG%" echo ==== %DATE% %TIME% core setup start, user=%USERNAME%, computer=%COMPUTERNAME% ====
)

set "ARCH=x64"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "ARCH=arm64"
if /i "%PROCESSOR_ARCHITEW6432%"=="ARM64" set "ARCH=arm64"
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 (
    echo [silent_sdk][core] FAIL: 32-bit Windows is not supported, core needs 64-bit Windows 10 or later
    exit /b 1
)
set "CURL=%SystemRoot%\System32\curl.exe"
set "TAR=%SystemRoot%\System32\tar.exe"
set "CERTUTIL=%SystemRoot%\System32\certutil.exe"

call :log core "generic-windows core setup, user %USERNAME%, architecture %ARCH%, dryrun %DRYRUN%"
if "%DRYRUN%"=="0" call :log core "Log file: %LOG%"
if not exist "%CURL%" call :log core "WARNING: curl.exe not found, download steps will fail"
if not exist "%TAR%" call :log core "WARNING: tar.exe not found, zip steps will fail"

call :step_git
call :step_zed
call :step_opencode
call :step_duckchat
call :step_desktop_icons
call :step_explorer_startup
call :step_hidden_files
call :step_file_extensions
call :step_terminal_here
call :restart_explorer_if_needed

echo.
echo ===== core setup summary =====
if "%DRYRUN%"=="0" type "%SUMMARY%"
echo OK %OK_COUNT%, SKIP %SKIP_COUNT%, FAIL %FAIL_COUNT%, DRYRUN %DRY_COUNT%
if "%DRYRUN%"=="0" echo Log file: %LOG%
if "%DRYRUN%"=="1" echo Dry run only. No settings were changed.
if not "%DRYRUN%"=="1" echo Open a new terminal so PATH changes take effect.
if not "%DRYRUN%"=="1" echo Next steps: in Zed, open the agent panel and start an OpenCode thread. Run duckchat in the Zed terminal. Set a DuckChat dashboard password before using the dashboard.
if "%DRYRUN%"=="0" >>"%LOG%" echo ==== core setup done, OK %OK_COUNT%, SKIP %SKIP_COUNT%, FAIL %FAIL_COUNT%, DRYRUN %DRY_COUNT% ====
if "%DRYRUN%"=="0" if exist "%WORK%" rd /s /q "%WORK%" >nul 2>&1
call :maybe_pause
if %FAIL_COUNT% GTR 0 exit /b 1
exit /b 0

:usage
echo Usage: setup.cmd [/dryrun] [/nopause]
echo   core profile below lite, Command Prompt only, per-user, no admin.
echo   /dryrun   check only, change no settings.
echo   /nopause  do not pause at the end when double-clicked.
exit /b 0

:usage_error
echo Usage: setup.cmd [/dryrun] [/nopause]
exit /b 2

:maybe_pause
rem Pause only when double-clicked, so the summary stays readable.
if "%DRYRUN%"=="1" exit /b 0
if "%NOPAUSE%"=="1" exit /b 0
echo %cmdcmdline% | find /i "/c" >nul
if errorlevel 1 exit /b 0
echo %cmdcmdline% | find /i "%~nx0" >nul
if not errorlevel 1 pause
exit /b 0

:log
set "LOG_MSG=%~2"
echo [silent_sdk][%~1] !LOG_MSG!
if "%DRYRUN%"=="0" >>"%LOG%" echo [silent_sdk][%~1] !LOG_MSG!
exit /b 0

:result
rem %1 step, %2 OK/SKIP/FAIL/DRYRUN, %3 message
call :log %~1 "%~2: %~3"
set "RESULT_MSG=%~3"
if "%DRYRUN%"=="0" >>"%SUMMARY%" echo %~1 %~2 !RESULT_MSG!
if /i "%~2"=="OK" set /a OK_COUNT+=1
if /i "%~2"=="SKIP" set /a SKIP_COUNT+=1
if /i "%~2"=="FAIL" set /a FAIL_COUNT+=1
if /i "%~2"=="DRYRUN" set /a DRY_COUNT+=1
exit /b 0

:download
rem %1 url, %2 destination file
if not exist "%CURL%" exit /b 1
"%CURL%" -fL --connect-timeout 15 --proto-redir =https --progress-bar -o "%~2" "%~1"
if errorlevel 1 exit /b 1
if not exist "%~2" exit /b 1
exit /b 0

:github_asset
rem %1 repo owner/name, %2 findstr regex matched against the asset URL.
rem Sets GH_URL, empty when the API or the match fails.
set "GH_URL="
set "GH_JSON=%WORK%\github-release.json"
"%CURL%" -fsSL -o "%GH_JSON%" "https://api.github.com/repos/%~1/releases/latest" >nul 2>&1
if errorlevel 1 exit /b 1
for /f "tokens=2" %%U in ('findstr /i /c:"browser_download_url" "%GH_JSON%"') do (
    if not defined GH_URL (
        set "GH_CANDIDATE=%%U"
        set "GH_CANDIDATE=!GH_CANDIDATE:"=!"
        echo(!GH_CANDIDATE!| findstr /r /c:"%~2$" >nul
        if not errorlevel 1 set "GH_URL=!GH_CANDIDATE!"
    )
)
if not defined GH_URL exit /b 1
exit /b 0

:ensure_jq
if "%JQ_READY%"=="1" exit /b 0
set "JQ_ASSET=jq-windows-amd64.exe"
if "%ARCH%"=="arm64" set "JQ_ASSET=jq-windows-arm64.exe"
call :log core "Downloading pinned jq helper for JSON settings"
call :download "https://github.com/jqlang/jq/releases/download/jq-1.8.2/%JQ_ASSET%" "%JQ%"
if errorlevel 1 exit /b 1
set "JQ_SHA256=a6fc67fedaf9128a3309a1e2ebb8b986aeccf70122ee46d2cb4849e423f0c627"
if "%ARCH%"=="arm64" set "JQ_SHA256=083b5377392bc57cf27052b6d20a2d927770683bca844632901ff38b4b7b0ac7"
call :verify_sha256_value "%JQ%" "!JQ_SHA256!"
if errorlevel 1 (
    del /q "%JQ%" >nul 2>&1
    exit /b 1
)
set "JQ_READY=1"
exit /b 0

:verify_sha256
rem %1 file, %2 checksum file, %3 asset name inside the checksum file.
rem The checksum file may be a sidecar with one hash or a list.
set "EXPECTED="
for /f "tokens=1,2" %%A in ('findstr /i /c:"%~3" "%~2"') do set "EXPECTED=%%A"
if not defined EXPECTED (
    for /f "usebackq tokens=1" %%A in ("%~2") do if not defined EXPECTED set "EXPECTED=%%A"
)
if not defined EXPECTED exit /b 1
set "ACTUAL="
for /f "skip=1 tokens=1" %%A in ('%CERTUTIL% -hashfile "%~1" SHA256') do if not defined ACTUAL set "ACTUAL=%%A"
if not defined ACTUAL exit /b 1
if /i not "%ACTUAL%"=="%EXPECTED%" exit /b 1
exit /b 0

:verify_sha256_value
rem %1 file, %2 expected SHA-256 pinned in this script.
set "ACTUAL="
for /f "skip=1 tokens=1" %%A in ('%CERTUTIL% -hashfile "%~1" SHA256') do if not defined ACTUAL set "ACTUAL=%%A"
if not defined ACTUAL exit /b 1
if /i not "%ACTUAL%"=="%~2" exit /b 1
exit /b 0

:read_user_path
set "USER_PATH="
set "USER_PATH_TYPE=REG_EXPAND_SZ"
for /f "tokens=2,3*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul ^| findstr /i /c:" Path "') do (
    set "USER_PATH_TYPE=%%A"
    set "USER_PATH=%%B %%C"
)
rem reg query separates columns with spaces; trim the join artifact.
if defined USER_PATH if "!USER_PATH:~-1!"==" " set "USER_PATH=!USER_PATH:~0,-1!"
exit /b 0

:path_contains
rem %1 directory. Errorlevel 0 when the user PATH already has it.
call :read_user_path
if not defined USER_PATH exit /b 1
rem String substitution, not findstr: a long PATH line breaks the echo pipe.
set "PATH_CHECK=;!USER_PATH!;"
call set "PATH_CHECK=%%PATH_CHECK:;%~1;=%%"
if not "!PATH_CHECK!"==";!USER_PATH!;" exit /b 0
set "PATH_CHECK=;!USER_PATH!;"
call set "PATH_CHECK=%%PATH_CHECK:;%~1\;=%%"
if not "!PATH_CHECK!"==";!USER_PATH!;" exit /b 0
exit /b 1

:path_add
rem %1 directory, %2 front to prepend instead of append.
call :path_contains "%~1"
if not errorlevel 1 (
    if /i not "%~2"=="front" exit /b 0
    call :read_user_path
    set "PATH_FIRST=!USER_PATH!"
    for /f "tokens=1 delims=;" %%F in ("!USER_PATH!") do set "PATH_FIRST=%%F"
    if /i "!PATH_FIRST!"=="%~1" exit /b 0
    if /i "!PATH_FIRST!"=="%~1\" exit /b 0
    set "PATH_REST=;!USER_PATH!;"
    call set "PATH_REST=%%PATH_REST:;%~1;=;%%"
    call set "PATH_REST=%%PATH_REST:;%~1\;=;%%"
    set "NEW_PATH=%~1!PATH_REST!"
    set "NEW_PATH=!NEW_PATH:~0,-1!"
    reg add "HKCU\Environment" /v Path /t !USER_PATH_TYPE! /d "!NEW_PATH!" /f >nul
    if errorlevel 1 exit /b 1
    rundll32 user32.dll,UpdatePerUserSystemParameters >nul 2>&1
    call :log core "Moved to front of user PATH: %~1"
    exit /b 0
)
call :read_user_path
if not defined USER_PATH (
    set "NEW_PATH=%~1"
) else if /i "%~2"=="front" (
    set "NEW_PATH=%~1;!USER_PATH!"
) else (
    set "NEW_PATH=!USER_PATH!;%~1"
)
reg add "HKCU\Environment" /v Path /t !USER_PATH_TYPE! /d "!NEW_PATH!" /f >nul
if errorlevel 1 exit /b 1
rundll32 user32.dll,UpdatePerUserSystemParameters >nul 2>&1
call :log core "Added to user PATH: %~1"
exit /b 0

:json_file_ready
rem %1 file. Creates parent folder and an empty object when missing.
for %%F in ("%~1") do if not exist "%%~dpF" mkdir "%%~dpF" >nul 2>&1
if not exist "%~1" >"%~1" echo {}
exit /b 0


:json_validate
rem %1 file. Fails unless the file holds exactly one JSON object.
call :ensure_jq
if errorlevel 1 exit /b 1
"%JQ%" -s -e "length == 1 and (.[0] | type == $object)" --arg object object "%~1" >nul 2>&1
if errorlevel 1 exit /b 1
exit /b 0

:json_replace
rem %1 merged temp file, %2 target file. Keeps a backup of the target.
for %%F in ("%~1") do if %%~zF EQU 0 exit /b 1
if exist "%~2" copy /y "%~2" "%~2.silent-sdk-bak" >nul
move /y "%~1" "%~2" >nul
if errorlevel 1 exit /b 1
exit /b 0

:step_git
set "GIT_EXE="
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" set "GIT_EXE=%LOCALAPPDATA%\Programs\Git\cmd\git.exe"
if not defined GIT_EXE if exist "%ProgramFiles%\Git\cmd\git.exe" set "GIT_EXE=%ProgramFiles%\Git\cmd\git.exe"
if not defined GIT_EXE for /f "delims=" %%G in ('where git 2^>nul') do if not defined GIT_EXE if /i "%%~xG"==".exe" set "GIT_EXE=%%G"
if defined GIT_EXE (
    "!GIT_EXE!" --version >nul 2>&1
    if errorlevel 1 set "GIT_EXE="
)
set "GIT_PENDING=0"
if defined GIT_EXE (
    call :git_config_pending
    for %%G in ("!GIT_EXE!") do set "GIT_CMD_DIR=%%~dpG"
    set "GIT_CMD_DIR=!GIT_CMD_DIR:~0,-1!"
    call :path_contains "!GIT_CMD_DIR!"
    if errorlevel 1 set "GIT_PENDING=1"
)
if defined GIT_EXE if "!GIT_PENDING!"=="0" (
    call :result git SKIP "already installed with global settings and on PATH: !GIT_EXE!"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    if defined GIT_EXE (
        call :result git DRYRUN "would repair PATH or global settings for !GIT_EXE!"
    ) else (
        call :result git DRYRUN "would install MinGit to %LOCALAPPDATA%\Programs\Git"
    )
    exit /b 0
)
if not defined GIT_EXE (
    if "%ARCH%"=="arm64" (
        call :github_asset "git-for-windows/git" "MinGit-[0-9.]*-arm64.zip"
        set "GIT_FALLBACK=https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-arm64.zip"
    ) else (
        call :github_asset "git-for-windows/git" "MinGit-[0-9.]*-64-bit.zip"
        set "GIT_FALLBACK=https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip"
    )
    if not defined GH_URL set "GH_URL=!GIT_FALLBACK!"
    call :log git "Downloading MinGit: !GH_URL!"
    call :download "!GH_URL!" "%WORK%\mingit.zip"
    if errorlevel 1 (
        call :result git FAIL "MinGit download failed"
        exit /b 0
    )
    if not exist "%LOCALAPPDATA%\Programs\Git" mkdir "%LOCALAPPDATA%\Programs\Git" >nul 2>&1
    "%TAR%" -xf "%WORK%\mingit.zip" -C "%LOCALAPPDATA%\Programs\Git"
    if errorlevel 1 (
        call :result git FAIL "MinGit extract failed"
        exit /b 0
    )
    set "GIT_EXE=%LOCALAPPDATA%\Programs\Git\cmd\git.exe"
    if not exist "!GIT_EXE!" (
        call :result git FAIL "git.exe not found after extract: !GIT_EXE!"
        exit /b 0
    )
)
for %%G in ("!GIT_EXE!") do set "GIT_CMD_DIR=%%~dpG"
set "GIT_CMD_DIR=!GIT_CMD_DIR:~0,-1!"
call :path_add "!GIT_CMD_DIR!"
if errorlevel 1 (
    call :result git FAIL "could not add !GIT_CMD_DIR! to user PATH"
    exit /b 0
)
call :git_config_apply
if errorlevel 1 (
    call :result git FAIL "git global settings failed"
    exit /b 0
)
rem Remove per-user Explorer Git menu entries, same intent as setup-git.ps1.
reg delete "HKCU\Software\Classes\Directory\shell\git_gui" /f >nul 2>&1
reg delete "HKCU\Software\Classes\Directory\shell\git_shell" /f >nul 2>&1
reg delete "HKCU\Software\Classes\Directory\Background\shell\git_gui" /f >nul 2>&1
reg delete "HKCU\Software\Classes\Directory\Background\shell\git_shell" /f >nul 2>&1
for /f "delims=" %%V in ('"!GIT_EXE!" --version') do set "GIT_VERSION=%%V"
call :result git OK "!GIT_VERSION! at !GIT_EXE!"
exit /b 0

:git_config_pending
set "GIT_PENDING=0"
call :git_config_check user.name silent
call :git_config_check user.email 20176737+s1len7@users.noreply.github.com
call :git_config_check init.defaultBranch main
call :git_config_check fetch.prune true
call :git_config_check pull.rebase true
call :git_config_check rebase.autoStash true
exit /b 0

:git_config_check
set "GIT_CURRENT="
for /f "delims=" %%V in ('"!GIT_EXE!" config --global %~1 2^>nul') do set "GIT_CURRENT=%%V"
if not "!GIT_CURRENT!"=="%~2" set "GIT_PENDING=1"
exit /b 0

:git_config_apply
call :git_config_set user.name silent
if errorlevel 1 exit /b 1
call :git_config_set user.email 20176737+s1len7@users.noreply.github.com
if errorlevel 1 exit /b 1
call :git_config_set init.defaultBranch main
if errorlevel 1 exit /b 1
call :git_config_set fetch.prune true
if errorlevel 1 exit /b 1
call :git_config_set pull.rebase true
if errorlevel 1 exit /b 1
call :git_config_set rebase.autoStash true
if errorlevel 1 exit /b 1
exit /b 0

:git_config_set
set "GIT_CURRENT="
for /f "delims=" %%V in ('"!GIT_EXE!" config --global %~1 2^>nul') do set "GIT_CURRENT=%%V"
if "!GIT_CURRENT!"=="%~2" exit /b 0
"!GIT_EXE!" config --global %~1 "%~2"
if errorlevel 1 exit /b 1
call :log git "Git global setting %~1 = %~2"
exit /b 0

:step_zed
set "ZED_EXE="
if exist "%LOCALAPPDATA%\Programs\Zed\Zed.exe" set "ZED_EXE=%LOCALAPPDATA%\Programs\Zed\Zed.exe"
if not defined ZED_EXE if exist "%ProgramFiles%\Zed\Zed.exe" set "ZED_EXE=%ProgramFiles%\Zed\Zed.exe"
set "ZED_SETTINGS=%APPDATA%\Zed\settings.json"
call :zed_settings_ok
set "ZED_SETTINGS_OK=!ERRORLEVEL!"
if defined ZED_EXE if "!ZED_SETTINGS_OK!"=="0" (
    call :result zed SKIP "already installed with telemetry off, OpenCode agent and cmd terminal: !ZED_EXE!"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    if defined ZED_EXE (
        call :result zed DRYRUN "would update Zed settings: %ZED_SETTINGS%"
    ) else (
        call :result zed DRYRUN "would install Zed per-user and write settings: %ZED_SETTINGS%"
    )
    exit /b 0
)
if not defined ZED_EXE (
    set "ZED_ASSET=Zed-x86_64.exe"
    if "%ARCH%"=="arm64" set "ZED_ASSET=Zed-aarch64.exe"
    call :log zed "Downloading !ZED_ASSET! from the latest Zed release"
    call :download "https://github.com/zed-industries/zed/releases/latest/download/!ZED_ASSET!" "%WORK%\zed-installer.exe"
    if errorlevel 1 (
        call :result zed FAIL "Zed download failed"
        exit /b 0
    )
    call :log zed "Installing Zed silently, per-user"
    "%WORK%\zed-installer.exe" /CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
    if errorlevel 1 (
        call :result zed FAIL "Zed installer failed"
        exit /b 0
    )
    set "ZED_EXE=%LOCALAPPDATA%\Programs\Zed\Zed.exe"
    if not exist "!ZED_EXE!" if exist "%ProgramFiles%\Zed\Zed.exe" set "ZED_EXE=%ProgramFiles%\Zed\Zed.exe"
    if not exist "!ZED_EXE!" (
        call :result zed FAIL "Zed.exe not found after install: !ZED_EXE!"
        exit /b 0
    )
)
call :zed_settings_apply
if errorlevel 1 (
    call :result zed FAIL "Zed settings update failed, file left untouched: %ZED_SETTINGS%"
    exit /b 0
)
call :result zed OK "installed with telemetry off, OpenCode agent and cmd terminal: !ZED_EXE!"
exit /b 0

:zed_settings_ok
if not exist "%ZED_SETTINGS%" exit /b 1
findstr /r /c:"diagnostics[^,]*false" "%ZED_SETTINGS%" >nul
if errorlevel 1 exit /b 1
findstr /r /c:"metrics[^,]*false" "%ZED_SETTINGS%" >nul
if errorlevel 1 exit /b 1
findstr /i /c:"OpenCode" "%ZED_SETTINGS%" >nul
if errorlevel 1 exit /b 1
findstr /i /c:"acp" "%ZED_SETTINGS%" >nul
if errorlevel 1 exit /b 1
findstr /r /c:"program[^,]*cmd.exe" "%ZED_SETTINGS%" >nul
if errorlevel 1 exit /b 1
exit /b 0

:zed_settings_apply
call :ensure_jq
if errorlevel 1 exit /b 1
call :json_file_ready "%ZED_SETTINGS%"
call :json_validate "%ZED_SETTINGS%"
if errorlevel 1 exit /b 1
set "OPENCODE_EXE=%USERPROFILE%\.opencode\bin\opencode.exe"
"%JQ%" --arg opencode "!OPENCODE_EXE!" --arg acp acp --arg cmd cmd.exe ".telemetry = ((.telemetry // {}) + {diagnostics: false, metrics: false}) | .agent_servers = ((.agent_servers // {}) | .OpenCode = ((.OpenCode // {}) + {command: $opencode, args: [$acp]})) | .terminal = ((.terminal // {}) | .shell = {program: $cmd})" "%ZED_SETTINGS%" > "%WORK%\zed-settings.json"
if errorlevel 1 exit /b 1
call :json_replace "%WORK%\zed-settings.json" "%ZED_SETTINGS%"
if errorlevel 1 exit /b 1
call :log zed "Zed settings updated: %ZED_SETTINGS%"
exit /b 0

:step_opencode
set "OPENCODE_DIR=%USERPROFILE%\.opencode\bin"
set "OPENCODE_EXE=%OPENCODE_DIR%\opencode.exe"
set "OPENCODE_CONFIG=%USERPROFILE%\.config\opencode\opencode.json"
set "OPENCODE_FALLBACK=%USERPROFILE%\.config\opencode\opencode-fallback.json"
call :opencode_ok
set "OPENCODE_OK=!ERRORLEVEL!"
if "!OPENCODE_OK!"=="0" (
    call :result opencode SKIP "already installed with default model, fallback plugin and PATH entry"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    call :result opencode DRYRUN "would install or repair OpenCode v2, config and PATH entry"
    exit /b 0
)
call :opencode_cli_ok
if errorlevel 1 (
    call :log opencode "Downloading OpenCode v2 standalone zip"
    call :download "https://opencode.ai/update/api/latest/cli/opencode/opencode-windows-%ARCH%.zip" "%WORK%\opencode.zip"
    if errorlevel 1 (
        call :result opencode FAIL "OpenCode download failed"
        exit /b 0
    )
    if not exist "%OPENCODE_DIR%" mkdir "%OPENCODE_DIR%" >nul 2>&1
    "%TAR%" -xf "%WORK%\opencode.zip" -C "%OPENCODE_DIR%"
    if errorlevel 1 (
        call :result opencode FAIL "OpenCode extract failed"
        exit /b 0
    )
    call :opencode_cli_ok
    if errorlevel 1 (
        call :result opencode FAIL "opencode v2 not found after install: %OPENCODE_EXE%"
        exit /b 0
    )
)
call :path_add "%OPENCODE_DIR%" front
if errorlevel 1 (
    call :result opencode FAIL "could not add %OPENCODE_DIR% to user PATH"
    exit /b 0
)
call :opencode_config_apply
if errorlevel 1 (
    call :result opencode FAIL "OpenCode config update failed, files left untouched"
    exit /b 0
)
for /f "delims=" %%V in ('"%OPENCODE_EXE%" --version') do set "OPENCODE_VERSION=%%V"
call :result opencode OK "!OPENCODE_VERSION! at %OPENCODE_EXE%, default model opencode/deepseek-v4.1-flash-free"
exit /b 0

:opencode_cli_ok
if not exist "%OPENCODE_EXE%" exit /b 1
"%OPENCODE_EXE%" --version 2>nul | findstr /r /c:"v[2-9][0-9]*\." >nul
if errorlevel 1 exit /b 1
exit /b 0

:opencode_ok
call :opencode_cli_ok
if errorlevel 1 exit /b 1
call :path_contains "%OPENCODE_DIR%"
if errorlevel 1 exit /b 1
if not exist "%OPENCODE_CONFIG%" exit /b 1
findstr /c:"opencode/deepseek-v4.1-flash-free" "%OPENCODE_CONFIG%" >nul
if errorlevel 1 exit /b 1
findstr /c:"opencode-runtime-fallback@0.3.1" "%OPENCODE_CONFIG%" >nul
if errorlevel 1 exit /b 1
if not exist "%OPENCODE_FALLBACK%" exit /b 1
findstr /c:"opencode/mimo-v2.6-flash-free" "%OPENCODE_FALLBACK%" >nul
if errorlevel 1 exit /b 1
findstr /c:"opencode/nemotron-3.5-super-vl-free" "%OPENCODE_FALLBACK%" >nul
if errorlevel 1 exit /b 1
exit /b 0

:opencode_config_apply
call :ensure_jq
if errorlevel 1 exit /b 1
call :json_file_ready "%OPENCODE_CONFIG%"
call :json_validate "%OPENCODE_CONFIG%"
if errorlevel 1 exit /b 1
"%JQ%" --arg schema "$schema" --arg schema_url "https://opencode.ai/config.json" --arg model "opencode/deepseek-v4.1-flash-free" --arg plugin "opencode-runtime-fallback@0.3.1" --arg pattern "^opencode-runtime-fallback(@|$)" --arg array "array" "if has($schema) then . else . + {($schema): $schema_url} end | .model = $model | .plugins = ((((.plugins // []) + (if (.plugin // null) == null then [] elif (.plugin | type) == $array then .plugin else [.plugin] end)) | map(select(test($pattern) | not))) + [$plugin]) | del(.plugin)" "%OPENCODE_CONFIG%" > "%WORK%\opencode.json"
if errorlevel 1 exit /b 1
call :json_replace "%WORK%\opencode.json" "%OPENCODE_CONFIG%"
if errorlevel 1 exit /b 1
call :json_file_ready "%OPENCODE_FALLBACK%"
call :json_validate "%OPENCODE_FALLBACK%"
if errorlevel 1 exit /b 1
"%JQ%" --arg m1 "opencode/mimo-v2.6-flash-free" --arg m2 "opencode/nemotron-3.5-super-vl-free" ".fallback_models = [$m1, $m2]" "%OPENCODE_FALLBACK%" > "%WORK%\opencode-fallback.json"
if errorlevel 1 exit /b 1
call :json_replace "%WORK%\opencode-fallback.json" "%OPENCODE_FALLBACK%"
if errorlevel 1 exit /b 1
exit /b 0

:step_duckchat
set "DUCK_DIR=%LOCALAPPDATA%\Programs\duckchat"
set "DUCK_EXE=%DUCK_DIR%\duckchat.exe"
set "DUCK_CONFIG=%APPDATA%\duckduckgo-chat-cli\config.json"
set "DUCK_OK=1"
if not exist "%DUCK_EXE%" set "DUCK_OK=0"
if exist "%DUCK_EXE%" (
    "%DUCK_EXE%" --version >nul 2>&1
    if errorlevel 1 set "DUCK_OK=0"
)
call :path_contains "%DUCK_DIR%"
if errorlevel 1 set "DUCK_OK=0"
if not exist "%DUCK_CONFIG%" set "DUCK_OK=0"
if exist "%DUCK_CONFIG%" (
    findstr /r /c:"tos_accepted[^,]*true" "%DUCK_CONFIG%" >nul
    if errorlevel 1 set "DUCK_OK=0"
)
if "!DUCK_OK!"=="1" (
    call :result duckchat SKIP "already installed with PATH entry and terms accepted: %DUCK_EXE%"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    call :result duckchat DRYRUN "would install or repair DuckChat, PATH entry and terms config"
    exit /b 0
)
if not exist "%DUCK_EXE%" (
    set "DUCK_ARCH=amd64"
    if "%ARCH%"=="arm64" set "DUCK_ARCH=arm64"
    call :github_asset "benoitpetit/duckduckgo-chat-cli" "duckduckgo-chat-cli_v[0-9.]*_windows_!DUCK_ARCH!.exe"
    if not defined GH_URL set "GH_URL=https://github.com/benoitpetit/duckduckgo-chat-cli/releases/download/v1.9.9/duckduckgo-chat-cli_v1.9.9_windows_!DUCK_ARCH!.exe"
    for %%U in ("!GH_URL!") do set "DUCK_ASSET=%%~nxU"
    call :log duckchat "Downloading !DUCK_ASSET!"
    call :download "!GH_URL!" "%WORK%\duckchat-download.exe"
    if errorlevel 1 (
        call :result duckchat FAIL "DuckChat download failed"
        exit /b 0
    )
    call :download "!GH_URL!.sha256" "%WORK%\duckchat.sha256"
    if errorlevel 1 (
        call :result duckchat FAIL "DuckChat checksum download failed, not installing"
        exit /b 0
    )
    call :verify_sha256 "%WORK%\duckchat-download.exe" "%WORK%\duckchat.sha256" "!DUCK_ASSET!"
    if errorlevel 1 (
        del /q "%WORK%\duckchat-download.exe" >nul 2>&1
        call :result duckchat FAIL "DuckChat SHA-256 mismatch, not installing"
        exit /b 0
    )
    call :log duckchat "SHA-256 verified"
    if not exist "%DUCK_DIR%" mkdir "%DUCK_DIR%" >nul 2>&1
    move /y "%WORK%\duckchat-download.exe" "%DUCK_EXE%" >nul
    if errorlevel 1 (
        call :result duckchat FAIL "could not move duckchat.exe to %DUCK_EXE%"
        exit /b 0
    )
)
call :path_add "%DUCK_DIR%"
if errorlevel 1 (
    call :result duckchat FAIL "could not add %DUCK_DIR% to user PATH"
    exit /b 0
)
call :duckchat_config_apply
if errorlevel 1 (
    call :result duckchat FAIL "DuckChat config update failed, file left untouched: %DUCK_CONFIG%"
    exit /b 0
)
call :result duckchat OK "installed: %DUCK_EXE%"
exit /b 0

:duckchat_config_apply
call :ensure_jq
if errorlevel 1 exit /b 1
call :json_file_ready "%DUCK_CONFIG%"
call :json_validate "%DUCK_CONFIG%"
if errorlevel 1 exit /b 1
"%JQ%" ".tos_accepted = true" "%DUCK_CONFIG%" > "%WORK%\duckchat-config.json"
if errorlevel 1 exit /b 1
call :json_replace "%WORK%\duckchat-config.json" "%DUCK_CONFIG%"
if errorlevel 1 exit /b 1
exit /b 0

:step_desktop_icons
set "ICON_KEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel"
set "ICON_PENDING=0"
call :icon_check "{20D04FE0-3AEA-1069-A2D8-08002B30309D}"
call :icon_check "{59031a47-3f72-44a7-89c5-5595fe6b30ee}"
call :icon_check "{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}"
call :icon_check "{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}"
call :icon_check "{645FF040-5081-101B-9F08-00AA002F954E}"
if "!ICON_PENDING!"=="0" (
    call :result desktop-icons SKIP "classic desktop icons already shown"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    call :result desktop-icons DRYRUN "would show the classic desktop icons"
    exit /b 0
)
set "REG_FAIL=0"
call :icon_set "{20D04FE0-3AEA-1069-A2D8-08002B30309D}"
call :icon_set "{59031a47-3f72-44a7-89c5-5595fe6b30ee}"
call :icon_set "{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}"
call :icon_set "{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}"
call :icon_set "{645FF040-5081-101B-9F08-00AA002F954E}"
if "!REG_FAIL!"=="1" (
    call :result desktop-icons FAIL "could not write desktop icon settings"
    exit /b 0
)
call :result desktop-icons OK "classic desktop icons shown, refresh the desktop to see them"
exit /b 0

:icon_check
set "REG_VALUE="
for /f "tokens=3" %%V in ('reg query "%ICON_KEY%" /v "%~1" 2^>nul ^| findstr /i /c:"%~1"') do set "REG_VALUE=%%V"
if not "!REG_VALUE!"=="0x0" set "ICON_PENDING=1"
exit /b 0

:icon_set
reg add "%ICON_KEY%" /v "%~1" /t REG_DWORD /d 0 /f >nul
if errorlevel 1 set "REG_FAIL=1"
exit /b 0

:step_explorer_startup
call :explorer_dword explorer-startup LaunchTo 1 "File Explorer opens to This PC"
exit /b 0

:step_hidden_files
call :explorer_dword hidden-files Hidden 1 "hidden files and folders shown"
exit /b 0

:step_file_extensions
call :explorer_dword file-extensions HideFileExt 0 "file extensions shown"
exit /b 0

:explorer_dword
rem %1 step, %2 value name, %3 wanted decimal, %4 message
set "ADV_KEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
set "REG_VALUE="
for /f "tokens=3" %%V in ('reg query "%ADV_KEY%" /v %~2 2^>nul ^| findstr /i /c:" %~2 "') do set "REG_VALUE=%%V"
set /a WANTED_HEX=%~3
if "!REG_VALUE!"=="0x!WANTED_HEX!" (
    call :result %~1 SKIP "%~4, already set"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    call :result %~1 DRYRUN "would set %~2 to %~3, %~4"
    exit /b 0
)
reg add "%ADV_KEY%" /v %~2 /t REG_DWORD /d %~3 /f >nul
if errorlevel 1 (
    call :result %~1 FAIL "could not set %~2 to %~3"
    exit /b 0
)
set "EXPLORER_RESTART=1"
call :result %~1 OK "%~4"
exit /b 0

:step_terminal_here
set "TH_PENDING=0"
call :terminal_here_check "HKCU\Software\Classes\Directory\shell" P1
call :terminal_here_check "HKCU\Software\Classes\Directory\Background\shell" PV
call :terminal_here_check "HKCU\Software\Classes\Drive\shell" P1
if "!TH_PENDING!"=="0" (
    call :result explorer-terminal-here SKIP "PowerShell and Command Prompt menus already registered"
    exit /b 0
)
if "%DRYRUN%"=="1" (
    call :result explorer-terminal-here DRYRUN "would register PowerShell and Command Prompt right-click menus"
    exit /b 0
)
set "REG_FAIL=0"
call :terminal_here_set "HKCU\Software\Classes\Directory\shell" P1
call :terminal_here_set "HKCU\Software\Classes\Directory\Background\shell" PV
call :terminal_here_set "HKCU\Software\Classes\Drive\shell" P1
if "!REG_FAIL!"=="1" (
    call :result explorer-terminal-here FAIL "could not write right-click menu settings"
    exit /b 0
)
call :result explorer-terminal-here OK "PowerShell and Command Prompt right-click menus registered"
exit /b 0

:terminal_here_check
rem %1 base key, %2 placeholder token P1 or PV
set "PLACEHOLDER=%%1"
if "%~2"=="PV" set "PLACEHOLDER=%%V"
call :reg_default "%~1\PowerShellHere"
if not "!REG_DEFAULT!"=="여기서 PowerShell 열기" set "TH_PENDING=1"
call :reg_default "%~1\PowerShellHere\command"
if not "!REG_DEFAULT!"=="cmd.exe /c cd /d \"!PLACEHOLDER!\" && powershell.exe -NoExit" set "TH_PENDING=1"
call :reg_default "%~1\CommandPromptHere"
if not "!REG_DEFAULT!"=="여기서 명령 프롬프트 열기" set "TH_PENDING=1"
call :reg_default "%~1\CommandPromptHere\command"
if not "!REG_DEFAULT!"=="cmd.exe /k cd /d \"!PLACEHOLDER!\"" set "TH_PENDING=1"
exit /b 0

:terminal_here_set
set "PLACEHOLDER=%%1"
if "%~2"=="PV" set "PLACEHOLDER=%%V"
reg add "%~1\PowerShellHere" /ve /t REG_SZ /d "여기서 PowerShell 열기" /f >nul
if errorlevel 1 set "REG_FAIL=1"
reg add "%~1\PowerShellHere" /v Icon /t REG_SZ /d "powershell.exe" /f >nul
if errorlevel 1 set "REG_FAIL=1"
reg add "%~1\PowerShellHere\command" /ve /t REG_SZ /d "cmd.exe /c cd /d \"!PLACEHOLDER!\" && powershell.exe -NoExit" /f >nul
if errorlevel 1 set "REG_FAIL=1"
reg add "%~1\CommandPromptHere" /ve /t REG_SZ /d "여기서 명령 프롬프트 열기" /f >nul
if errorlevel 1 set "REG_FAIL=1"
reg add "%~1\CommandPromptHere" /v Icon /t REG_SZ /d "cmd.exe" /f >nul
if errorlevel 1 set "REG_FAIL=1"
reg add "%~1\CommandPromptHere\command" /ve /t REG_SZ /d "cmd.exe /k cd /d \"!PLACEHOLDER!\"" /f >nul
if errorlevel 1 set "REG_FAIL=1"
exit /b 0

:reg_default
set "REG_DEFAULT="
for /f "tokens=2,3*" %%A in ('reg query "%~1" /ve 2^>nul ^| findstr /i /c:"REG_SZ"') do set "REG_DEFAULT=%%B %%C"
if defined REG_DEFAULT if "!REG_DEFAULT:~-1!"==" " set "REG_DEFAULT=!REG_DEFAULT:~0,-1!"
exit /b 0

:restart_explorer_if_needed
if not "!EXPLORER_RESTART!"=="1" exit /b 0
if "%DRYRUN%"=="1" exit /b 0
call :log core "Restarting Explorer once so Explorer settings apply"
taskkill /im explorer.exe /f >nul 2>&1
if errorlevel 1 call :log core "WARNING: Explorer restart failed, sign in again to apply Explorer settings"
start explorer.exe
exit /b 0
