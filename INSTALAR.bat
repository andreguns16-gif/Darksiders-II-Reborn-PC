@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install cryptography
if errorlevel 1 goto fail
echo Pronto. Feche o jogo e execute TESTAR.bat como administrador.
pause
exit /b 0
:fail
echo Falha. Instale Python 3.12 ou 3.13 oficial com o launcher py e tente novamente.
pause
exit /b 1
