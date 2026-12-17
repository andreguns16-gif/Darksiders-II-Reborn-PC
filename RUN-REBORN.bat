@echo off
setlocal
cd /d "%~dp0" || goto fail
if exist Reborn.exe goto binary
if not exist .venv\Scripts\python.exe (
  echo Python environment missing. Run INSTALAR.bat in this Reborn folder first.
  exit /b 2
)
if not exist steam_entry.py (
  echo steam_entry.py missing. Extract the full update into Reborn.
  exit /b 2
)
".venv\Scripts\python.exe" steam_entry.py %*
exit /b %errorlevel%
:binary
if not exist _internal\ (
  echo Portable dependencies missing. Extract the entire Reborn folder.
  exit /b 2
)
Reborn.exe %*
exit /b %errorlevel%
:fail
echo Cannot open Reborn folder.
exit /b 2
