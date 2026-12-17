@echo off
setlocal
cd /d "%~dp0"
py -3.13 -m venv .build-venv || goto fail
set "PY=.build-venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-build.txt || goto fail
"%PY%" selftest.py || goto fail
"%PY%" auto_test.py || goto fail
"%PY%" audit_test.py || goto fail
"%PY%" -m PyInstaller --noconfirm --clean --onedir --noupx --uac-admin --name Reborn --distpath dist --workpath build portable.py || goto fail
"%CD%\dist\Reborn\Reborn.exe" --check || goto fail
copy /y LEIA-ME-027.txt dist\Reborn\ >nul || goto fail
copy /y RECUPERAR-PORTATIL.bat dist\Reborn\ >nul || goto fail
copy /y AUDITAR-PORTATIL.bat dist\Reborn\ >nul || goto fail
echo Build created in dist\Reborn. Copy the entire folder, not just the exe.
pause
exit /b 0
:fail
echo Build failed; do not distribute partial output.
pause
exit /b 1
