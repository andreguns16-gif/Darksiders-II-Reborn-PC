@echo off
setlocal
cd /d "%~dp0"
py -3.13 -m venv .build-venv || goto fail
set "PY=.build-venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-build.txt || goto fail
"%PY%" build_portable.py || goto fail
echo Build verified. See dist032\Reborn and the ZIP beside it.
pause
exit /b 0
:fail
echo Build failed. Do not distribute partial output.
pause
exit /b 1
