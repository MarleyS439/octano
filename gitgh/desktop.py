"""Integração com o menu de aplicativos (lançador .desktop + ícone).

Tudo é feito no nível do usuário (sem ``sudo``) e de forma tolerante a falhas:
qualquer erro é ignorado para nunca impedir o aplicativo de abrir.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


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
    """Devolve o diretório de dados do usuário (``XDG_DATA_HOME``)."""
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def _icon_source() -> Path:
    """Ícone empacotado junto do pacote (gitgh/assets/app-icon.svg)."""
    return Path(__file__).resolve().parent / "assets" / "app-icon.svg"


def _run(args: list[str]) -> None:
    """Executa um utilitário de cache em silêncio, sem nunca falhar.

    Falhas de execução são ignoradas de propósito: a integração com o menu é
    acessória e não pode impedir a abertura do aplicativo.
    """
    try:
        subprocess.run(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _refresh_caches(apps: Path, icon_root: Path) -> None:
    """Atualiza os caches de lançadores e de ícones do ambiente gráfico."""
    if shutil.which("update-desktop-database"):
        _run(["update-desktop-database", str(apps)])
    if shutil.which("gtk-update-icon-cache"):
        _run(["gtk-update-icon-cache", "-qtf", str(icon_root)])
    for kb in ("kbuildsycoca6", "kbuildsycoca5"):
        if shutil.which(kb):
            _run([kb])
            break


def ensure_integration(force: bool = False) -> bool:
    """Garante o lançador e o ícone do Octano no menu do usuário.

    Só grava quando o conteúdo instalado difere do esperado. Devolve ``True``
    se algo foi criado ou atualizado.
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
    """Configura o lançador e o ícone do Octano no menu do sistema.

    Devolve ``0`` em caso de sucesso (inclusive fora do Linux, onde a
    integração não se aplica).
    """
    if sys.platform != "linux":
        print("Integração com menu disponível apenas no Linux.")
        return 0

    changed = ensure_integration(force=True)
    data = _data_home()

    print("Lançador:", data / "applications" / "octano.desktop")
    print("Ícone:   ", data / "icons" / "hicolor" / "scalable" / "apps" / "octano.svg")

    if changed:
        print("Caches do menu atualizados (inclui KDE kbuildsycoca).")
    else:
        print("Nada a fazer: já estava registrado.")

    print("Deve aparecer no menu em Desenvolvimento.")

    return 0

