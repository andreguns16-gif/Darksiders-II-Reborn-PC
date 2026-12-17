@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Run INSTALAR.bat first or use Python 3.13 directly.& pause & exit /b 1)
.venv\Scripts\python.exe native_audit.py "%~dp0..\Darksiders2.exe" > native-audit.json
if errorlevel 1 (echo Audit failed. Verify game path and original hash.) else (echo Done: native-audit.json)
pause
