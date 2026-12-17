@echo off
setlocal
cd /d "%~dp0" || goto fail
if exist Reborn.exe goto binary
if not exist .venv\Scripts\python.exe (
  echo Python environment missing. Build with COMPILAR-033.bat or run INSTALAR.bat for source mode.
  exit /b 2
)
".venv\Scripts\python.exe" cli_entry.py %*
exit /b %errorlevel%
:binary
if not exist Tools\RebornCLI.exe goto incomplete
if not exist Tools\_internal\ goto incomplete
if not exist Admin\RebornAdmin.exe goto incomplete
if not exist Admin\_internal\ goto incomplete
if not exist _internal\ goto incomplete
Tools\RebornCLI.exe %*
exit /b %errorlevel%
:incomplete
echo Portable components missing. Extract the entire Reborn folder. Do not mix versions.
exit /b 2
:fail
echo Cannot open Reborn folder.
exit /b 2
