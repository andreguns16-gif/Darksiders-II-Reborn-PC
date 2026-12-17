@echo off
setlocal
cd /d "%~dp0"
py -3.13 -m venv .build-venv || goto fail
set "PY=.build-venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-build.txt || goto fail
"%PY%" selftest.py || goto fail
"%PY%" auto_test.py || goto fail
"%PY%" audit_test.py || goto fail
"%PY%" steam_integration_test.py || goto fail
"%PY%" release_test.py || goto fail
"%PY%" -m PyInstaller --noconfirm --clean --onedir --noupx --name Reborn --distpath dist029 --workpath build029 steam_entry.py || goto fail
"%CD%\dist029\Reborn\Reborn.exe" --check || goto fail
for %%F in (CONFIGURAR.bat DESATIVAR.bat RECUPERAR-029.bat LEIA-ME-029.txt) do (copy /y "%%F" dist029\Reborn\ >nul || goto fail)
echo Build created in dist029\Reborn. Private testing only. Copy entire folder.
pause
exit /b 0
:fail
echo Build failed. Do not distribute partial output.
pause
exit /b 1
