@echo off
setlocal
cd /d "%~dp0"
set "GAME=D:\SteamLibrary\steamapps\common\Darksiders 2\Darksiders2.exe"
set /p "GAME=Path to original Darksiders2.exe (Enter for default): "
set "GAME=%GAME:"=%"
choice /c MT /n /m "M = menu, T = Serpent Tome: "
if errorlevel 2 (set "STAGE=tome") else (set "STAGE=menu")
py -3.13 "%~dp0native_runtime_audit.py" "%GAME%" %STAGE%
pause
