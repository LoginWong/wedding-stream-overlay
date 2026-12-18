#!/bin/bash
# Drink/Kiss/Toast cam control server - macOS, LAN mode.
#
# Binds 0.0.0.0 so a phone or tablet on the same network can open the console.
# A token is generated at startup and printed ONCE - open that URL on the phone.
#
# macOS will ask "Do you want the application python3 to accept incoming
# network connections?" the first time. Allow it. If you decline, the phone
# cannot connect and you must re-allow it in
# System Settings > Network > Firewall > Options.
#
# LAN mode is plain HTTP. Prefer your own phone hotspot over venue Wi-Fi, and
# quit this window when the event is over.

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
echo "note        : OBS should still point at http://127.0.0.1:${PORT}/overlay.html"
echo "              (loopback), not the LAN address below."
echo

PYTHONDONTWRITEBYTECODE=1 "$PY" server.py --lan --port "$PORT" ${1+"$@"}

echo
echo "Server stopped. Press any key to close."
read -r -n 1
