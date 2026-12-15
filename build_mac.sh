#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests
python -m PyInstaller --noconfirm --clean --onedir --windowed --name MediaDownloader --osx-bundle-identifier com.mediadownloader.desktop main.py
ditto -c -k --sequesterRsrc --keepParent dist/MediaDownloader.app dist/MediaDownloader-mac-$(uname -m).zip
echo "Built: dist/MediaDownloader.app"
