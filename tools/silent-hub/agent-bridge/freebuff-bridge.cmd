@echo off
rem Freebuff-OWUI bridge launcher. Must run in the interactive session to read the keychain token.
set BRIDGE_STUB=0
set BRIDGE_HOST=127.0.0.1
set BRIDGE_PORT=7799
set BRIDGE_PROFILE_DIR=%USERPROFILE%\.config\manicode
set BRIDGE_PROJECTS_ROOT=%USERPROFILE%
cd /d %USERPROFILE%\Freebuff-OWUI
node src\server.ts
