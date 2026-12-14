#!/usr/bin/env bash
# Face PWK intelligent - installer for Linux / macOS
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m facepwk.models
echo "✅ ติดตั้งเสร็จ - รัน ./start.sh เพื่อเริ่มใช้งาน"
