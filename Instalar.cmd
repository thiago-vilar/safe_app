@echo off
setlocal
cd /d "%~dp0"
if exist "runtime\python.exe" goto run
where py >nul 2>&1
if errorlevel 1 (
 python -m venv .venv || goto fail
) else (
 py -3 -m venv .venv || goto fail
)
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt || goto fail
:run
call SafeApp.cmd
exit /b
:fail
echo Verifique o Python 3.12 ou 3.13 x64 e o acesso a internet.
pause
