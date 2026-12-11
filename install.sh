#!/usr/bin/env bash
# Instala o Octano para o usuário atual (sem sudo) em qualquer distro:
# - instala o pacote Python (pipx se houver, senão pip --user);
# - registra o lançador no menu e o ícone do aplicativo.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

echo ">> Instalando o pacote Python…"
if command -v pipx >/dev/null 2>&1; then
    pipx uninstall octano >/dev/null 2>&1 || true
    # Se o PySide6 já existe no sistema (ex.: pacote da distro com tema Breeze/KDE),
    # usa --system-site-packages + --no-deps para não sobrescrevê-lo com o Qt do PyPI.
    if python3 -c 'import PySide6' 2>/dev/null; then
        pipx install --system-site-packages --force --pip-args="--no-deps" "$here"
    else
        pipx install --force "$here"
    fi
else
    python3 -m pip install --user --upgrade "$here"
fi

echo ">> Instalando lançador e ícone…"
mkdir -p "$apps" "$icons"
install -m644 "$here/octano.desktop" "$apps/octano.desktop"
install -m644 "$here/gitgh/assets/app-icon.svg" "$icons/octano.svg"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps" || true
command -v gtk-update-icon-cache   >/dev/null 2>&1 && \
    gtk-update-icon-cache -qtf "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
# KDE Plasma: reconstrói o cache do menu (senão o lançador só aparece ao relogar).
for kb in kbuildsycoca6 kbuildsycoca5; do
    command -v "$kb" >/dev/null 2>&1 && { "$kb" >/dev/null 2>&1 || true; break; }
done

echo
echo "Pronto! Execute com 'octano' ou pelo menu de aplicativos."
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "Obs.: adicione \$HOME/.local/bin ao PATH para usar o comando no terminal." ;;
esac
