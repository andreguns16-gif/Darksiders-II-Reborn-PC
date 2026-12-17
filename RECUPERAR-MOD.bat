@echo off
setlocal
cd /d "%~dp0"
set "GAME=%~dp0..\Darksiders2.exe"
if exist "%~dp0Darksiders2.exe" set "GAME=%~dp0Darksiders2.exe"
.venv\Scripts\python.exe probe.py --restore --exe "%GAME%"
pause
