@echo off
setlocal
cd /d "%~dp0"
call RUN-REBORN.bat --logs
if errorlevel 1 pause
