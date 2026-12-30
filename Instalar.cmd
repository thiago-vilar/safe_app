@echo off
setlocal
if exist "%~dp0instalar\SafeApp-Windows.exe" (
    start "" "%~dp0instalar\SafeApp-Windows.exe"
) else (
    start "" "https://github.com/thiago-vilar/safe_app/tree/main/instalar"
)
