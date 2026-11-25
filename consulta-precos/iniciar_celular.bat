@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Consulta de Precos (rede / celular)
if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente pela primeira vez...
  python -m venv .venv || py -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
echo.
echo  Abra no celular o endereco "Na rede (celular)" mostrado abaixo.
echo  O navegador vai avisar que o certificado nao e confiavel: toque em
echo  "Avancado" e depois em "Continuar". Isso e necessario para liberar a camera.
echo.
".venv\Scripts\python.exe" app.py --rede --https %*
pause
