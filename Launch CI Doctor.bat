@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -e ".[dev]"
)
echo Starting CI Doctor Web UI...
.venv\Scripts\ci-doctor.exe ui
pause
