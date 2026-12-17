@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python analisar.py
) else (
  py -3 analisar.py
)
pause
