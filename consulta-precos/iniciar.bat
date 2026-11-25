@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Consulta de Precos
if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente pela primeira vez...
  python -m venv .venv || py -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
start "" "http://localhost:5000"
".venv\Scripts\python.exe" app.py %*
pause
