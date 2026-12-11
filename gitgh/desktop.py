"""Integração com o menu de aplicativos (lançador .desktop + ícone).

O objetivo é que, em QUALQUER forma de instalação (``pip install``, ``pipx`` ou
``install.sh``), o Octano apareça no menu de aplicativos — na categoria
*Desenvolvimento* — sem passos manuais. Para isso:

* o app se auto-registra na primeira inicialização após uma instalação
  (:func:`ensure_integration`), escrevendo o ``.desktop`` e o ícone nas pastas
  XDG do usuário quando estão ausentes ou desatualizados; e
* reconstrói os caches do sistema, inclusive o do **KDE Plasma**
  (``kbuildsycoca``) — sem ele, o lançador só apareceria após relogar.

Tudo é feito no nível do usuário (sem ``sudo``) e de forma tolerante a falhas:
qualquer erro é ignorado para nunca impedir o aplicativo de abrir.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# Conteúdo canônico do lançador. Exec propositalmente sem caminho absoluto
# (``octano``) para ser estável entre execuções e resolver via PATH da sessão.
_DESKTOP = """\
[Desktop Entry]
Type=Application
Name=Octano
Name[pt_BR]=Octano
Comment=Gerenciamento completo de git e GitHub CLI
Comment[pt_BR]=Gerenciamento completo de git e GitHub CLI
Exec=octano %f
Icon=octano
Terminal=false
Categories=Development;RevisionControl;Qt;
Keywords=git;github;gh;diff;vcs;
StartupNotify=true
StartupWMClass=octano
"""


def _data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def _icon_source() -> Path:
    """Ícone empacotado junto do pacote (gitgh/assets/app-icon.svg)."""
    return Path(__file__).resolve().parent / "assets" / "app-icon.svg"


def _run(args: list[str]) -> None:
    """Executa um utilitário de cache em silêncio, sem nunca falhar."""
    try:
        subprocess.run(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _refresh_caches(apps: Path, icon_root: Path) -> None:
    if shutil.which("update-desktop-database"):
        _run(["update-desktop-database", str(apps)])
    if shutil.which("gtk-update-icon-cache"):
        _run(["gtk-update-icon-cache", "-qtf", str(icon_root)])
    # KDE Plasma: reconstrói o cache do menu (Kickoff). Sem isto o lançador
    # só apareceria após o próximo login. Tenta a versão 6, depois a 5.
    for kb in ("kbuildsycoca6", "kbuildsycoca5"):
        if shutil.which(kb):
            _run([kb])
            break


def ensure_integration(force: bool = False) -> bool:
    """Garante o lançador e o ícone no nível do usuário; devolve se mudou algo.

    Só atua em Linux. Defina ``OCTANO_NO_DESKTOP=1`` para desativar (útil em
    ambientes efêmeros ou testes).
    """
    if sys.platform != "linux" or os.environ.get("OCTANO_NO_DESKTOP"):
        return False

    data = _data_home()
    apps = data / "applications"
    icon_root = data / "icons" / "hicolor"
    icons = icon_root / "scalable" / "apps"
    desktop_path = apps / "octano.desktop"
    icon_path = icons / "octano.svg"

    changed = False
    try:
        cur = desktop_path.read_text(encoding="utf-8") if desktop_path.exists() else ""
        if force or cur != _DESKTOP:
            apps.mkdir(parents=True, exist_ok=True)
            desktop_path.write_text(_DESKTOP, encoding="utf-8")
            os.chmod(desktop_path, 0o644)
            changed = True

        src = _icon_source()
        if src.is_file():
            new_icon = src.read_bytes()
            old_icon = icon_path.read_bytes() if icon_path.exists() else b""
            if force or new_icon != old_icon:
                icons.mkdir(parents=True, exist_ok=True)
                icon_path.write_bytes(new_icon)
                changed = True
    except OSError:
        return False

    if changed:
        _refresh_caches(apps, icon_root)
    return changed


def setup_desktop_cli() -> int:
    """Subcomando ``octano --setup-desktop``: força o registro e informa."""
    if sys.platform != "linux":
        print("Integração com menu disponível apenas no Linux.")
        return 0
    changed = ensure_integration(force=True)
    data = _data_home()
    print("Lançador:", data / "applications" / "octano.desktop")
    print("Ícone:   ", data / "icons" / "hicolor" / "scalable" / "apps" / "octano.svg")
    print("Caches do menu atualizados (inclui KDE kbuildsycoca)."
          if changed else "Nada a fazer: já estava registrado.")
    print("Deve aparecer no menu em Desenvolvimento.")
    return 0
