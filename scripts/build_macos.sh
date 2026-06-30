#!/usr/bin/env bash
set -e

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --windowed --onedir \
  --name FastSamplerDownloaderEditor \
  --add-data "assets:assets" \
  --add-data "models:models" \
  app.py

echo "Build macOS generado en dist/FastSamplerDownloaderEditor"
echo "Para distribuir públicamente revisa firma/notarización de Apple."
