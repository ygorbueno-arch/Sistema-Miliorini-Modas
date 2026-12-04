#!/usr/bin/env bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 não encontrado."
  exit 1
fi
python3 -c "import flask" 2>/dev/null || python3 -m pip install -r requirements.txt
echo ""
echo "  Iniciando Miliorini Modas..."
echo "  Abra: http://127.0.0.1:5000"
echo "  Login: admin / admin123"
echo ""
python3 app.py
