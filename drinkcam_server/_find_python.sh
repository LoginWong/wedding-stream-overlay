#!/bin/bash
# Shared Python 3 locator for the macOS launchers.
#
# Why this is not just "python3": on macOS /usr/bin/python3 is a stub that pops
# a "install Command Line Tools" dialog when the CLT are absent, and Homebrew
# installs to different prefixes on Apple Silicon (/opt/homebrew) and Intel
# (/usr/local). Finder-launched .command files also do not always inherit the
# Homebrew PATH, so absolute paths are probed explicitly.
#
# Prints the interpreter path on stdout, or exits 1.

find_python() {
  local cand p
  for cand in \
      /opt/homebrew/bin/python3 \
      /usr/local/bin/python3 \
      python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python3.8 \
      /usr/bin/python3
  do
    p="$(command -v "$cand" 2>/dev/null)" || continue
    [ -n "$p" ] || continue
    # This also weeds out the CLT stub, which cannot execute anything.
    if "$p" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)' \
         >/dev/null 2>&1; then
      printf '%s\n' "$p"
      return 0
    fi
  done
  return 1
}

python_missing_help() {
  cat <<'MSG'

  Python 3.8 or newer was not found.

  Pick either:

    Homebrew        brew install python
    python.org      https://www.python.org/downloads/macos/
    Xcode CLT       xcode-select --install

  Then run this launcher again.

MSG
}
