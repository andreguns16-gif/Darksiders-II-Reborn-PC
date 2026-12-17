@echo off
cd /d "%~dp0"
Reborn.exe --audit > native-audit.json
if errorlevel 1 echo Audit failed; check game path and original hash.
pause
