@echo off
setlocal
cd /d "%~dp0"
call RUN-REBORN.bat --assist-recovery
if errorlevel 1 echo Operation failed. Read the message above; do not remove backups.
pause
