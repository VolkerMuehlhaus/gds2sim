#!/usr/bin/env bash
# Install setupSim and gds2sim on Linux. Run it again to update.
# Not needed after install_gds2sim.bat on Windows: that one installs Palace in WSL itself.
#
#   curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.sh
#   bash install_gds2sim.sh
#
#   1. A Python environment of its own (default: ~/venv/gds2sim)
#   2. setupSim, gds2sim and simstackup from PyPI into it
#   3. python -m setupsim.set_up: missing libraries, command and menu entry, and Palace if you want it
#
# Nothing else is changed, also not an installation of setupEM or gds2palace. No sudo is needed, except for missing
# libraries and for Apptainer (the script asks before).
#
# License: GPL-3.0-or-later. Copyright 2026 Volker Muehlhaus and IHP PDK Authors

set -u
unset PYTHONHOME PYTHONPATH

VENV_DIR="$HOME/venv/gds2sim"
YES=0
SETUP=()
MARK=made_by_install_gds2sim        # this file in an environment: made here

usage () {
  cat <<'EOF'
Install or update setupSim and gds2sim.

  --venv-dir FOLDER   Python environment (default: ~/venv/gds2sim)
  --with-palace       set up Palace too, without asking whether to
  --skip-palace       don't set up Palace
  --yes               don't ask, answer all questions with yes
  --help              show this text
EOF
}

stop () { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --venv-dir) [ $# -ge 2 ] || stop "--venv-dir needs a folder."; VENV_DIR="$2"; shift 2 ;;
    --with-palace) SETUP+=(--palace yes); shift ;;
    --skip-palace) SETUP+=(--palace no); shift ;;
    --yes) YES=1; SETUP+=(--yes); shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage; stop "Unknown option: $1" ;;
  esac
done

[ "$(uname -s)" = Linux ] || stop "This script is for Linux. On Windows use install_gds2sim.bat. On macOS: pip install setupsim"
[ "$(id -u)" != 0 ] || echo "Note: you are root. setupSim is installed for root only."
case "$VENV_DIR" in /*) ;; *) VENV_DIR="$PWD/$VENV_DIR" ;; esac
PYTHON="$VENV_DIR/bin/python"

# --- the folder: new, or an environment for gds2sim
THERE=0
if [ -d "$VENV_DIR" ] && [ -n "$(ls -A "$VENV_DIR")" ]; then
  HINT="Choose another folder with --venv-dir."
  [ -f "$VENV_DIR/pyvenv.cfg" ] || stop "$VENV_DIR is not empty and is no Python environment. $HINT"
  NAMES="$("$PYTHON" -c "import importlib.metadata as m; print(' '.join((d.metadata['Name'] or '').lower() for d in m.distributions()))" 2>/dev/null)" \
    || stop "The Python environment $VENV_DIR doesn't work any more, maybe because its Python was removed. Delete this folder and start again."
  for name in setupem gds2palace gds2openems; do
    case " $NAMES " in *" $name "*) stop "The Python environment $VENV_DIR has $name. gds2sim needs an environment of its own. $HINT" ;; esac
  done
  case " $NAMES " in
    *" setupsim "*) ;;
    *) [ -f "$VENV_DIR/$MARK" ] || stop "The Python environment $VENV_DIR was made for something else. $HINT" ;;
  esac
  THERE=1
fi

# --- a Python environment. Without a usable Python: uv, which brings one and needs no sudo
find_python () {
  local name
  for name in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$name" >/dev/null 2>&1 \
       && "$name" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
      echo "$name"; return 0
    fi
  done
  return 1
}

with_uv () {
  local uv reply script
  uv="$(command -v uv || true)"
  [ -n "$uv" ] || uv="$HOME/.local/bin/uv"
  if [ ! -x "$uv" ]; then
    echo "There is no Python 3.10 or newer that can make an environment (on Ubuntu and Debian: package python3-venv)."
    if [ "$YES" = 0 ]; then
      [ -t 0 ] || stop "Install python3 and python3-venv, or start this script with --yes to use uv (https://docs.astral.sh/uv)."
      read -r -p "Use uv (https://docs.astral.sh/uv)? It is installed into ~/.local/bin and brings its own Python. [Y/n] " reply
      case "$reply" in [nN]*) stop "Install python3 and python3-venv, then start this script again." ;; esac
    fi
    script="$(mktemp)"
    if command -v curl >/dev/null 2>&1; then curl -fsSL -o "$script" https://astral.sh/uv/install.sh
    elif command -v wget >/dev/null 2>&1; then wget -q -O "$script" https://astral.sh/uv/install.sh
    else stop "Neither curl nor wget is there to download uv."; fi || stop "uv could not be downloaded. Is there internet access?"
    env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$script" || stop "uv could not be installed, see above."
    rm -f "$script"
  fi
  "$uv" venv --seed --python 3.13 "$VENV_DIR"
}

if [ "$THERE" = 1 ]; then
  echo "Updating setupSim in $VENV_DIR"
else
  echo "Installing setupSim in $VENV_DIR"
  mkdir -p "$(dirname "$VENV_DIR")"
  if NAME="$(find_python)"; then "$NAME" -m venv "$VENV_DIR"; else with_uv; fi \
    || stop "The Python environment could not be made, see above. Delete $VENV_DIR before you try again."
  echo "The installer of gds2sim made this Python environment and updates it." > "$VENV_DIR/$MARK"
fi
echo

"$PYTHON" -m pip install --quiet --upgrade pip
"$PYTHON" -m pip install --upgrade setupsim gds2sim simstackup || stop "The packages could not be installed, see above."
echo
exec "$PYTHON" -m setupsim.set_up ${SETUP[@]+"${SETUP[@]}"}
