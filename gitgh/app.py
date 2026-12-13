"""Inicialização da aplicação Qt e interface de linha de comando (CLI).

O comando `octano` serve tanto para abrir a janela quanto para rodar
algumas tarefas rápidas direto pelo shell:

    octano                  abre o repositório do diretório atual (se houver)
    octano CAMINHO          abre a janela já no repositório indicado
    octano open [CAMINHO]   idem (forma explícita)
    octano recent           lista os repositórios recentes
    octano doctor           verifica git e GitHub CLI (gh)
    octano --version        mostra a versão
    octano --lang pt|en     força o idioma da interface
    octano -f, --foreground mantém a janela presa ao terminal (depuração)
    octano --help           mostra esta ajuda

Por padrão, ao ser chamado de um terminal, o `octano` se desacopla dele
(o shell volta na hora e a janela continua viva mesmo que o terminal feche).
"""
from __future__ import annotations

import os
import signal
import sys

from . import __version__

_DEVELOPER = "MarleyS439"
_REPOSITORY = "https://github.com/MarleyS439/octano"
_LICENSE = "MIT"

_USAGE_PT = """\
Octano — gerenciador git + GitHub (KDE Plasma / PySide6)
Versão: {version}
Desenvolvedor: {developer}
Repositório: {repository}
Licença: {license}

Uso:
  octano [CAMINHO]        Abre a janela no repositório indicado
                          (ou no diretório atual, se for um repositório)
  octano open [CAMINHO]   Forma explícita de abrir a janela
  octano recent           Lista os repositórios recentes
  octano doctor           Verifica git, GitHub CLI (gh), autenticação e tema Qt

Opções:
  --lang pt|en            Força o idioma desta execução
  -f, --foreground        Mantém a janela presa ao terminal (depuração)
  --setup-desktop         (Re)registra o lançador no menu e atualiza os caches
  -V, --version           Mostra a versão, o desenvolvedor e a licença
  -h, --help              Mostra esta ajuda e sai

Por padrão, quando chamado de um terminal, o Octano se desacopla dele:
volta imediatamente ao shell e a janela continua viva após fechar o terminal.
"""

_USAGE_EN = """\
Octano — git + GitHub manager (KDE Plasma / PySide6)
Version: {version}
Developer: {developer}
Repository: {repository}
License: {license}

Usage:
  octano [PATH]           Opens the window for the given repository
                          (or for the current directory if it is a repository)
  octano open [PATH]      Explicit form for opening the window
  octano recent           Lists recent repositories
  octano doctor           Checks git, GitHub CLI (gh), authentication and Qt theme

Options:
  --lang pt|en            Forces the language for this run
  -f, --foreground        Keeps the window attached to the terminal (debugging)
  --setup-desktop         (Re)registers the launcher in the applications menu
  -V, --version           Shows version, developer and license
  -h, --help              Shows this help and exits

By default, when launched from a terminal, Octano detaches from it:
the shell prompt returns immediately and the window remains alive.
"""


def _usage_text(lang: str = "") -> str:
    """Devolve o texto de ajuda no idioma solicitado ou no idioma do sistema.

    Args:
        `lang`: Idioma explícito (`pt` ou `en`). O idioma do sistema é usado
            quando vazio.

    Returns:
        Texto completo de ajuda já formatado com a versão atual.
    """
    if not lang:
        lang = os.environ.get("GITGH_LANG", "")
    if not lang:
        from locale import getlocale
        locale_name = getlocale()[0] or ""
        lang = "pt" if locale_name.lower().startswith("pt") else "en"
    template = _USAGE_PT if lang.lower().startswith("pt") else _USAGE_EN
    return template.format(
        version=__version__,
        developer=_DEVELOPER,
        repository=_REPOSITORY,
        license=_LICENSE,
    )


def _detect_initial_repo(paths: list[str]) -> str:
    """Devolve o primeiro diretório de `paths` ou o diretório atual."""
    for arg in paths:
        if os.path.isdir(arg):
            return os.path.abspath(arg)
    return os.getcwd()


def _looks_like_repo(path: str) -> bool:
    """Checa rapidamente, fora do pool, se `path` está dentro de um repositório."""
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
    """Troca o prefixo da pasta pessoal por `~`, para exibição."""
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
    app.setApplicationName("octano")
    app.setOrganizationName("octano")

    from .core.logger import ProjectStore, migrate_legacy

    migrate_legacy()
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

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    print("  desktop:", desktop or "não informado")
    print("  QT_QPA_PLATFORMTHEME:", os.environ.get("QT_QPA_PLATFORMTHEME") or "não definido")
    print("  QT_STYLE_OVERRIDE:", os.environ.get("QT_STYLE_OVERRIDE") or "não definido")

    try:
        from PySide6.QtWidgets import QStyleFactory
        styles = QStyleFactory.keys()
        print("  estilos Qt:", ", ".join(styles) if styles else "nenhum")
        print("  Breeze disponível:", "sim" if "breeze" in {s.lower() for s in styles} else "não")
    except Exception as exc:
        print("  diagnóstico Qt:", f"não disponível ({exc})")

    return 0 if ok else 1


# -------------------------------------------------------------- app gráfico
def _should_detach(foreground: bool) -> bool:
    """Decide se a janela deve se desacoplar do terminal.

    Só em POSIX e quando chamado de um terminal interativo — assim, lançado
    por um atalho/.desktop (sem TTY), nada muda.
    """
    if foreground or os.name != "posix" or os.environ.get("OCTANO_NO_DETACH"):
        return False
    try:
        return bool(sys.stdin.isatty() or sys.stdout.isatty() or sys.stderr.isatty())
    except (ValueError, OSError):
        return False


def _detach_from_terminal() -> None:
    """Desacopla o processo da TTY (duplo fork + setsid).

    Chamado ANTES de iniciar o Qt — fazer fork com o Qt já ativo é inseguro.
    O processo original devolve o prompt ao shell; o neto segue com a janela,
    com os descritores padrão redirecionados para /dev/null.
    """
    try:
        if os.fork() > 0:
            os._exit(0)            # processo original: devolve o prompt
    except OSError:
        return                     # sem fork disponível: segue em primeiro plano
    try:
        os.setsid()                # nova sessão, sem terminal de controle
    except OSError:
        pass
    try:
        if os.fork() > 0:
            os._exit(0)            # impede readquirir um terminal de controle
    except OSError:
        pass
    try:
        devnull = os.open(os.devnull, os.O_RDWR)
        os.dup2(devnull, 0)
        os.dup2(devnull, 1)
        os.dup2(devnull, 2)
        if devnull > 2:
            os.close(devnull)
    except OSError:
        pass


def _configure_kde_theme() -> None:
    """Configura o tema KDE antes da criação da `QApplication`.

    Returns:
        Nenhum retorno; altera `QT_QPA_PLATFORMTHEME` e `QT_STYLE_OVERRIDE`
        apenas em sessões KDE, preservando overrides já definidos pelo usuário.
    """
    desktop = (
        os.environ.get("XDG_CURRENT_DESKTOP", "")
        + " " + os.environ.get("KDE_FULL_SESSION", "")
        + " " + os.environ.get("KDE_SESSION_VERSION", "")
    ).upper()
    is_kde = "KDE" in desktop or "PLASMA" in desktop
    if not is_kde:
        return

    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "kde")

    # Pipx/PySide6 isola os plugins da instalação; KDE Plasma mantém Breeze em
    # /usr/lib/qt6/plugins. Acrescentar esses diretórios permite ao Qt carregar
    # o plugin sem substituir uma configuração QT_PLUGIN_PATH existente.
    system_plugin_roots = (
        "/usr/lib/qt6/plugins",
        "/usr/lib64/qt6/plugins",
        "/usr/lib/x86_64-linux-gnu/qt6/plugins",
    )
    existing_plugin_path = os.environ.get("QT_PLUGIN_PATH", "")
    plugin_paths = [p for p in existing_plugin_path.split(os.pathsep) if p]
    for plugin_root in system_plugin_roots:
        if os.path.isdir(plugin_root) and plugin_root not in plugin_paths:
            plugin_paths.append(plugin_root)
    if plugin_paths:
        os.environ["QT_PLUGIN_PATH"] = os.pathsep.join(plugin_paths)

    # "breeze" só é válido quando o plugin de estilo está disponível no ambiente.
    # Em instalações isoladas/offscreen, um override inexistente pode desativar o
    # estilo automaticamente ou produzir o aviso: invalid style override 'breeze'.
    if not os.environ.get("QT_STYLE_OVERRIDE"):
        try:
            from PySide6.QtWidgets import QStyleFactory
            available = {name.lower() for name in QStyleFactory.keys()}

            # Em instalações pipx, a execução pode usar PySide6 sem o plugin
            # Breeze do sistema. Não definir o override nesses casos evita o
            # aviso “invalid style override 'breeze'” e permite o fallback Qt.
            style_directories = (
                "/usr/lib/qt6/plugins/styles",
                "/usr/lib64/qt6/plugins/styles",
                "/usr/lib/x86_64-linux-gnu/qt6/plugins/styles",
            )
            try:
                from PySide6.QtCore import QLibraryInfo
                plugins_path = QLibraryInfo.path(
                    QLibraryInfo.LibraryPath.PluginsPath
                )
                style_directories += (os.path.join(plugins_path, "styles"),)
            except Exception:
                pass

            breeze_plugin_present = any(
                os.path.isfile(os.path.join(directory, "breeze6.so"))
                or os.path.isfile(os.path.join(directory, "breeze.so"))
                for directory in style_directories
            )
            if "breeze" in available or breeze_plugin_present:
                os.environ["QT_STYLE_OVERRIDE"] = "breeze"
        except Exception:
            pass


def _run_gui(paths: list[str], foreground: bool = False) -> int:
    """Abre a janela principal — ou reativa a já aberta — e roda o laço do Qt."""
    # Resolve o repositório inicial ANTES de desacoplar (depende do cwd atual).
    initial = _detect_initial_repo(paths)

    # Desacopla do terminal antes de qualquer coisa do Qt.
    if _should_detach(foreground):
        _detach_from_terminal()

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from .core.i18n import translate_tree
    from .core.state import AppState
    from .ui.main_window import MainWindow
    from .ui.theme import app_icon

    # Deve ocorrer antes de importar/criar a QApplication: Qt lê o integration
    # plugin e o estilo durante a inicialização da aplicação.
    _configure_kde_theme()

    app = QApplication(sys.argv)
    app.setApplicationName("octano")
    app.setApplicationDisplayName("Octano")
    app.setOrganizationName("octano")
    app.setDesktopFileName("octano")
    app.setWindowIcon(app_icon())

    # Uma única instância: se já houver uma janela aberta, apenas a traz para
    # frente (e abre o repositório pedido), em vez de criar outra bandeja.
    from .core.single_instance import acquire
    instance = acquire(app, initial if _looks_like_repo(initial) else "")
    if instance is None:
        return 0

    # Auto-registro no menu de aplicativos (idempotente; só age se algo mudou).
    try:
        from .desktop import ensure_integration
        ensure_integration()
    except Exception:
        pass

    # Migra dados/configurações do nome antigo (gitgh-manager) antes de abrir
    # o estado, o log de sessão ou ler qualquer QSettings.
    from .core.logger import migrate_legacy
    migrate_legacy()

    state = AppState()
    window = MainWindow(state)
    translate_tree(window)
    window.show()

    def _activate(path: str) -> None:
        window.present()
        if path and _looks_like_repo(path):
            state.open_repo(path)

    instance.activation_requested.connect(_activate)

    # Abre o repositório inicial (resolvido no topo, antes do desacoplamento).
    QTimer.singleShot(
        0, lambda: state.open_repo(initial) if _looks_like_repo(initial) else None
    )

    # Permite encerrar com Ctrl+C no terminal.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    return app.exec()


def _version_text(lang: str) -> str:
    """Devolve os detalhes da versão no idioma solicitado."""
    if lang.lower().startswith("pt"):
        return (
            f"Octano {_DEVELOPER} {__version__}\n"
            f"Desenvolvedor: {_DEVELOPER}\n"
            f"Repositório: {_REPOSITORY}\n"
            f"Licença: {_LICENSE}"
        )
    return (
        f"Octano {_DEVELOPER} {__version__}\n"
        f"Developer: {_DEVELOPER}\n"
        f"Repository: {_REPOSITORY}\n"
        f"License: {_LICENSE}"
    )


def _cli_lang(args: list[str]) -> str:
    """Extrai `--lang` ou `--lang=pt|en` antes de processar o comando."""
    it = iter(args)
    for arg in it:
        if arg == "--lang":
            value = next(it, "")
            if value in ("pt", "en"):
                return value
        elif arg.startswith("--lang="):
            value = arg.split("=", 1)[1]
            if value in ("pt", "en"):
                return value
    return os.environ.get("GITGH_LANG", "")


def _system_lang() -> str:
    """Detecta português ou inglês a partir das variáveis do sistema."""
    locale_name = (
        os.environ.get("LC_ALL")
        or os.environ.get("LC_MESSAGES")
        or os.environ.get("LANG")
        or ""
    )
    if not locale_name:
        import locale
        locale_name = locale.getlocale()[0] or ""
    return "pt" if locale_name.lower().startswith("pt") else "en"


def main() -> int:
    """Interpreta os argumentos da linha de comando e despacha o subcomando."""
    args = sys.argv[1:]
    cli_lang = _cli_lang(args)
    if cli_lang:
        os.environ["GITGH_LANG"] = cli_lang

    if any(a in ("-h", "--help") for a in args):
        print(_usage_text(cli_lang), end="")
        return 0
    if any(a in ("-V", "--version") for a in args):
        print(_version_text(cli_lang or _system_lang()))
        return 0
    if "--setup-desktop" in args:
        from .desktop import setup_desktop_cli
        return setup_desktop_cli()

    # Extrai --lang [pt|en] e -f/--foreground; separa o resto (subcomando/caminhos).
    rest: list[str] = []
    foreground = False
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
        elif a in ("-f", "--foreground"):
            foreground = True
        else:
            rest.append(a)

    cmd = rest[0] if rest else None
    if cmd == "recent":
        return _cmd_recent()
    if cmd == "doctor":
        return _cmd_doctor()
    if cmd == "open":
        rest = rest[1:]

    return _run_gui(rest, foreground)
