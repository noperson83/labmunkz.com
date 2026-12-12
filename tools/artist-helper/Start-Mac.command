#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
PYTHON="$(command -v python3.11 || true)"
if [ -z "$PYTHON" ] && [ -x /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 ]; then
  PYTHON=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11
fi
if [ -z "$PYTHON" ]; then
  printf 'Python 3.11 is required. Install it from https://www.python.org/downloads/\n'
  read -r -p 'Press Enter to close.'
  exit 1
fi
"$PYTHON" bootstrap.py
