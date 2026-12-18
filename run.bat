@echo off
REM Windows launcher. Right-click > Run as administrator for full priority boosting.
cd /d "%~dp0"
if not exist .venv python -m venv .venv
.venv\Scripts\pip install -q -r requirements.txt
.venv\Scripts\python backend\server.py
