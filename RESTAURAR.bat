@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe probe.py --restore
pause
