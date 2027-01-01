#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -f .venv/ok ]; then
  echo "First start: installing what Jobpilot needs..."
  python3 -m venv .venv && .venv/bin/python -m pip install -q -r requirements.txt && touch .venv/ok || { echo "Python 3.11 or newer is needed."; exit 1; }
fi
exec .venv/bin/python -m jobpilot "${@:-start}"
