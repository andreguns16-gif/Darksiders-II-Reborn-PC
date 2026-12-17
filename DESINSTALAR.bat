@echo off
setlocal
cd /d "%~dp0" || goto fail
call RUN-REBORN.bat --uninstall
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Removal blocked. Keep Reborn and backups; run DIAGNOSTICO.bat.
pause
exit /b 1
