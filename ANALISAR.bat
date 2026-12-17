@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Execute INSTALAR.bat primeiro.& pause & exit /b 1)
if "%~1"=="" ( .venv\Scripts\python.exe scan.py ) else ( .venv\Scripts\python.exe scan.py "%~1" )
pause
