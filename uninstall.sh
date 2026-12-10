#!/usr/bin/env bash
# Remove o gitgh-manager instalado por install.sh (pacote + lançador + ícone).
set -euo pipefail

apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

echo ">> Removendo o pacote Python…"
if command -v pipx >/dev/null 2>&1 && pipx list 2>/dev/null | grep -q gitgh-manager; then
    pipx uninstall gitgh-manager || true
else
    python3 -m pip uninstall -y gitgh-manager || true
fi

echo ">> Removendo lançador e ícone…"
rm -f "$apps/gitgh-manager.desktop" "$icons/gitgh-manager.svg"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps" || true

echo "Removido."
