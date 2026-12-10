#!/usr/bin/env bash
# Remove o Octano instalado por install.sh (pacote + lançador + ícone).
set -euo pipefail

apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

echo ">> Removendo o pacote Python…"
if command -v pipx >/dev/null 2>&1 && pipx list 2>/dev/null | grep -q octano; then
    pipx uninstall octano || true
else
    python3 -m pip uninstall -y octano || true
fi

echo ">> Removendo lançador e ícone…"
rm -f "$apps/octano.desktop" "$icons/octano.svg"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps" || true

echo "Removido."
