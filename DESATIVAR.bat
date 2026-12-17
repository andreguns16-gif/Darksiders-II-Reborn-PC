@echo off
setlocal
cd /d "%~dp0"
if exist Reborn.exe (Reborn.exe --disable) else (.venv\Scripts\python.exe steam_entry.py --disable)
if errorlevel 1 echo Do not remove files. Close game and recover first.
pause
