"""Inicialização da aplicação Qt e interface de linha de comando (CLI).

O comando ``octano`` serve tanto para abrir a janela quanto para rodar
algumas tarefas rápidas direto pelo shell:

    octano                  abre o repositório do diretório atual (se houver)
    octano CAMINHO          abre a janela já no repositório indicado
    octano open [CAMINHO]   idem (forma explícita)
    octano recent           lista os repositórios recentes
    octano doctor           verifica git e GitHub CLI (gh)
    octano --version        mostra a versão
    octano --lang pt|en     força o idioma da interface
    octano --help           mostra esta ajuda
"""
from __future__ import annotations

import os
import signal
import sys

from . import __version__

_USAGE = """\
Octano — gerenciador git + GitHub (KDE Plasma / PySide6).

Uso:
  octano [CAMINHO]        Abre a janela no repositório indicado
                          (ou no diretório atual, se for um repositório).
  octano open [CAMINHO]   Forma explícita de abrir a janela.
  octano recent           Lista os repositórios recentes.
  octano doctor           Verifica se git e GitHub CLI (gh) estão disponíveis.

Opções:
  --lang pt|en            Força o idioma da interface nesta execução.
  -V, --version           Mostra a versão e sai.
  -h, --help              Mostra esta ajuda e sai.
"""


def _detect_initial_repo(paths: list[str]) -> str:
    """Determina qual repositório abrir ao iniciar."""
    for arg in paths:
        if os.path.isdir(arg):
            return os.path.abspath(arg)
    # Diretório de trabalho atual, se for um repositório.
    return os.getcwd()


def _looks_like_repo(path: str) -> bool:
    """Checa rapidamente, fora do pool, se ``path`` está dentro de um repositório."""
    probe = path
    for _ in range(40):
        if os.path.isdir(os.path.join(probe, ".git")):
            return True
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    return False


def _tilde(path: str) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


# --------------------------------------------------------------- subcomandos
def _cmd_recent() -> int:
    """Lista os repositórios recentes (sem abrir a interface gráfica)."""
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    # Mesmos nomes do app gráfico, para ler o mesmo projects.json.
    app.setApplicationName("gitgh-manager")
    app.setOrganizationName("gitgh")

    from .core.logger import ProjectStore

    rows = ProjectStore().recent()
    rows = [r for r in rows if os.path.isdir(r.get("path", ""))]
    if not rows:
        print("Nenhum repositório recente.")
        return 0
    for r in rows:
        print(f"{r.get('name', '?'):24}  {_tilde(r.get('path', ''))}")
    return 0


def _cmd_doctor() -> int:
    """Verifica a presença de git e do GitHub CLI (gh)."""
    import shutil
    import subprocess

    ok = True
    for tool in ("git", "gh"):
        found = shutil.which(tool)
        if not found:
            ok = False
            print(f"✗ {tool}: não encontrado no PATH")
            continue
        try:
            out = subprocess.run(
                [tool, "--version"], capture_output=True, text=True, timeout=5
            )
            first = (out.stdout or "").strip().splitlines()
            print(f"✓ {tool}: {first[0] if first else found}")
        except (OSError, subprocess.SubprocessError):
            print(f"✓ {tool}: {found}")

    if shutil.which("gh"):
        try:
            auth = subprocess.run(
                ["gh", "auth", "status"], capture_output=True, text=True, timeout=8
            )
            print("  gh auth:", "autenticado" if auth.returncode == 0 else "não autenticado")
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        print("  Instale o GitHub CLI em https://cli.github.com para os recursos do GitHub.")
    return 0 if ok else 1


# -------------------------------------------------------------- app gráfico
def _run_gui(paths: list[str]) -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from .core.i18n import translate_tree
    from .core.state import AppState
    from .ui.main_window import MainWindow
    from .ui.theme import app_icon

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
    initial = _detect_initial_repo(paths)
    QTimer.singleShot(
        0, lambda: state.open_repo(initial) if _looks_like_repo(initial) else None
    )

    # Permite encerrar com Ctrl+C no terminal.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    return app.exec()


def main() -> int:
    args = sys.argv[1:]

    if any(a in ("-h", "--help") for a in args):
        print(_USAGE, end="")
        return 0
    if any(a in ("-V", "--version") for a in args):
        print(f"Octano {__version__}")
        return 0

    # Extrai --lang [pt|en] e separa o resto (subcomando / caminhos).
    rest: list[str] = []
    it = iter(args)
    for a in it:
        if a == "--lang":
            val = next(it, None)
            if val in ("pt", "en"):
                os.environ["GITGH_LANG"] = val
        elif a.startswith("--lang="):
            val = a.split("=", 1)[1]
            if val in ("pt", "en"):
                os.environ["GITGH_LANG"] = val
        else:
            rest.append(a)

    cmd = rest[0] if rest else None
    if cmd == "recent":
        return _cmd_recent()
    if cmd == "doctor":
        return _cmd_doctor()
    if cmd == "open":
        rest = rest[1:]

    return _run_gui(rest)
