@echo off
setlocal
cd /d "%~dp0"
if exist Reborn.exe (Reborn.exe --configure) else (.venv\Scripts\python.exe steam_entry.py --configure)
if errorlevel 1 echo Configuration failed or cancelled.
pause
