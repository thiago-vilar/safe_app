@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "runtime\python.exe" set "PY=runtime\python.exe"
if not exist "%PY%" (
 echo Execute Instalar.cmd primeiro.
 pause
 exit /b 1
)
"%PY%" -B -X utf8 main.py
if errorlevel 1 pause
