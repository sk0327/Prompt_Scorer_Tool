@echo off
cd /d "%~dp0"
if not exist .venv py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
start "" http://127.0.0.1:8000
.venv\Scripts\python app.py
pause
