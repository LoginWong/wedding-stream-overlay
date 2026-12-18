#!/bin/bash
# Drink/Kiss/Toast cam control server - macOS, loopback only.
# Double-click in Finder, or run from Terminal. Use start_console_lan.command
# if you want to drive it from a phone.
#
# Loopback bind means nothing outside this Mac can reach the server, so no
# token is involved. This is the recommended default when OBS and the console
# are both on this machine.

set -u
cd "$(cd "$(dirname "$0")" && pwd)" || exit 1

if [ ! -f ./_find_python.sh ]; then
  echo "ERROR: _find_python.sh is missing from this folder."
  echo "       Copy the whole drinkcam_server folder, not just this launcher."
  echo "Press any key to close."; read -r -n 1; exit 1
fi
# shellcheck source=_find_python.sh
. ./_find_python.sh

PY="$(find_python)" || { python_missing_help; echo "Press any key to close."; read -r -n 1; exit 1; }

PORT="${DRINKCAM_PORT:-8787}"

echo "interpreter : $PY ($("$PY" -V 2>&1))"
echo

# Open the console once the listener is up. Backgrounded so it does not delay
# the server, and harmless if the browser is already on that page.
(
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if /usr/bin/nc -z 127.0.0.1 "$PORT" >/dev/null 2>&1; then
      /usr/bin/open "http://127.0.0.1:${PORT}/console.html"
      exit 0
    fi
    sleep 0.4
  done
) &

# Keep the project folder clean - no __pycache__ next to the show files.
PYTHONDONTWRITEBYTECODE=1 "$PY" server.py --port "$PORT" ${1+"$@"}

echo
echo "Server stopped. Press any key to close."
read -r -n 1
