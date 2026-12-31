@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -B -X utf8 main.py
) else (
    echo SafeCam - configure o ambiente .venv conforme README.md.
    pause
)
