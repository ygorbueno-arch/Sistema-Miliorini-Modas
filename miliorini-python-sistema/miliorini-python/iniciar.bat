@echo off
chcp 65001 >nul
title Miliorini Modas
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
  echo Python nao encontrado. Instale Python 3 em https://www.python.org/downloads/
  pause
  exit /b 1
)

python -c "import flask" >nul 2>&1
if errorlevel 1 (
  echo Instalando Flask...
  python -m pip install -r requirements.txt
)

echo.
echo  Iniciando Miliorini Modas...
echo  Abra no navegador: http://127.0.0.1:5000
echo  Login: admin / admin123
echo.
python app.py
pause
