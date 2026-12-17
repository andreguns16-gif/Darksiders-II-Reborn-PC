@echo off
setlocal
cd /d "%~dp0" || goto fail
if not exist Reborn.exe goto fail
call RUN-REBORN.bat --install
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Install not completed. Use the full compiled ZIP; keep all backups.
pause
exit /b 1
