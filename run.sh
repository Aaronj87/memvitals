#!/bin/sh
# MemVitals: one-command start.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
echo "MemVitals running at http://127.0.0.1:5000"
exec .venv/bin/python app.py
