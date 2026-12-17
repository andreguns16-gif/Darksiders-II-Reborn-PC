@echo off
setlocal
cd /d "%~dp0"
if exist Reborn.exe (Reborn.exe --recover) else (.venv\Scripts\python.exe steam_entry.py --recover)
if errorlevel 1 echo Recovery not verified. Keep backup and contact support.
pause
