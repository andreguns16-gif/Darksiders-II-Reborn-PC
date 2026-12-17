@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install cryptography
if errorlevel 1 goto fail
echo Pronto. Execute ANALISAR.bat.
pause
exit /b 0
:fail
echo Falha na instalacao. Verifique Python e conexao para instalar cryptography.
pause
exit /b 1
