@echo off
setlocal
cd /d "%~dp0"
call RUN-REBORN.bat --verify-package
if errorlevel 1 echo Package verification failed. Do not run an incomplete or changed build.
pause
