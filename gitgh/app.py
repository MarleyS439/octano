"""Inicialização da aplicação Qt."""
from __future__ import annotations

import os
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .core.i18n import translate_tree
from .core.state import AppState
from .ui.main_window import MainWindow
from .ui.theme import app_icon


def _detect_initial_repo(argv: list[str]) -> str:
    """Determina qual repositório abrir ao iniciar."""
    for arg in argv[1:]:
        if os.path.isdir(arg):
            return os.path.abspath(arg)
    # Diretório de trabalho atual, se for um repositório.
    return os.getcwd()


def main() -> int:
    # Integração com o tema do KDE (Breeze) apenas quando a sessão é KDE;
    # em outros ambientes (GNOME, Windows, macOS) deixamos o Qt decidir.
    if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        os.environ.setdefault("QT_QPA_PLATFORMTHEME", "kde")

    app = QApplication(sys.argv)
    # Nome interno/dados mantidos (preserva recentes e configurações);
    # a marca visível é "Octano".
    app.setApplicationName("gitgh-manager")
    app.setApplicationDisplayName("Octano")
    app.setOrganizationName("gitgh")
    app.setDesktopFileName("octano")
    app.setWindowIcon(app_icon())

    state = AppState()
    window = MainWindow(state)
    translate_tree(window)  # traduz a interface se o sistema estiver em inglês
    window.show()

    # Abre o repositório inicial (argumento ou diretório atual), se houver um.
    initial = _detect_initial_repo(sys.argv)
    QTimer.singleShot(0, lambda: state.open_repo(initial) if _looks_like_repo(state, initial) else None)

    # Permite encerrar com Ctrl+C no terminal.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    return app.exec()


def _looks_like_repo(state: AppState, path: str) -> bool:
    """Checa rapidamente, fora do pool, se vale a pena tentar abrir ``path``."""
    probe = path
    for _ in range(40):
        if os.path.isdir(os.path.join(probe, ".git")):
            return True
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    return False
