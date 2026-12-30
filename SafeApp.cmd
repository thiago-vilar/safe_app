@echo off
setlocal
cd /d "%~dp0"
if exist "runtime\pythonw.exe" (
    start "" "runtime\pythonw.exe" -B -X utf8 main.py
) else (
    if exist "%LOCALAPPDATA%\SafeApp\app031\runtime\pythonw.exe" (
        cd /d "%LOCALAPPDATA%\SafeApp\app031"
        start "" "runtime\pythonw.exe" -B -X utf8 main.py
    ) else (
        call "%~dp0Instalar.cmd"
    )
)
