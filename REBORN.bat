@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Execute INSTALAR.bat primeiro.& pause & exit /b 1)
set "GAME=%~dp0..\Darksiders2.exe"
if exist "%~dp0Darksiders2.exe" set "GAME=%~dp0Darksiders2.exe"
if not exist "%GAME%" (echo Coloque a pasta Reborn dentro da pasta original do jogo.& pause & exit /b 1)
.venv\Scripts\python.exe probe.py --auto-local --start-game --exe "%GAME%"
pause
