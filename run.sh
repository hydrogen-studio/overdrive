#!/usr/bin/env bash
# Linux / macOS launcher. For full priority boosting run:  sudo bash run.sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
exec .venv/bin/python backend/server.py
