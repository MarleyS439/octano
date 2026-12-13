"""Detecção e abertura de editores/IDEs externos no diretório do repositório.

Procura editores de duas formas:

* **PATH** — comandos de linha (``code``, ``zed``, ``kate``, ``idea``…);
* **Flatpak** — aplicativos instalados por Flatpak, pelos seus app IDs.

A abertura usa ``QProcess.startDetached`` (não bloqueia o app e sobrevive a ele).
"""
from __future__ import annotations

import configparser
import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field

from PySide6.QtCore import QProcess
from PySide6.QtGui import QIcon

# Fallbacks genéricos que EXISTEM no tema Breeze (text-editor não existe).
_GENERIC_ICONS = ["accessories-text-editor", "applications-development",
                  "text-x-generic", "application-x-executable"]

_FIELD_CODES = {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N",
                "%i", "%c", "%k", "%v", "%m"}

_APP_DIRS = [
    os.path.expanduser("~/.local/share/applications"),
    "/usr/share/applications",
    "/usr/local/share/applications",
    os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
    "/var/lib/flatpak/exports/share/applications",
]


@dataclass
class Editor:
    """Um editor ou IDE detectado no sistema."""

    key: str
    name: str
    icons: list[str]            # nomes de ícone do tema (com fallback)
    argv: list[str] = field(default_factory=list)   # comando base; o caminho é anexado
    icon_hint: str = ""         # caminho absoluto ou nome de ícone vindo do .desktop


# (key, nome, ícones, comandos de PATH candidatos, app ID Flatpak)
_SPECS: list[tuple[str, str, list[str], list[str], str]] = [
    ("vscode", "VS Code",
     ["visual-studio-code", "com.visualstudio.code", "vscode"],
     ["code"], "com.visualstudio.code"),
    ("vscodium", "VSCodium",
     ["vscodium", "com.vscodium.codium", "code"],
     ["codium", "vscodium"], "com.vscodium.codium"),
    ("zed", "Zed",
     ["dev.zed.Zed", "zed"],
     ["zed", "zeditor"], "dev.zed.Zed"),
    ("kate", "Kate",
     ["kate", "org.kde.kate"],
     ["kate"], "org.kde.kate"),
    ("kwrite", "KWrite",
     ["kwrite", "org.kde.kwrite"],
     ["kwrite"], "org.kde.kwrite"),
    ("intellij", "IntelliJ IDEA",
     ["intellij-idea", "intellij-idea-ultimate", "idea"],
     ["idea", "intellij-idea-ultimate", "intellij-idea-community",
      "intellij-idea-ce"], "com.jetbrains.IntelliJ-IDEA-Ultimate"),
    ("intellij-ce", "IntelliJ IDEA CE",
     ["intellij-idea-ce", "idea"],
     [], "com.jetbrains.IntelliJ-IDEA-Community"),
    ("pycharm", "PyCharm",
     ["pycharm", "pycharm-professional"],
     ["pycharm", "charm", "pycharm-professional"],
     "com.jetbrains.PyCharm-Professional"),
    ("pycharm-ce", "PyCharm CE",
     ["pycharm", "pycharm-community"],
     ["pycharm-community"], "com.jetbrains.PyCharm-Community"),
    ("clion", "CLion", ["clion"], ["clion"], "com.jetbrains.CLion"),
    ("webstorm", "WebStorm", ["webstorm"], ["webstorm"], "com.jetbrains.WebStorm"),
    ("goland", "GoLand", ["goland"], ["goland"], "com.jetbrains.GoLand"),
    ("rider", "Rider", ["rider"], ["rider"], "com.jetbrains.Rider"),
    ("android-studio", "Android Studio",
     ["android-studio", "androidstudio"],
     ["android-studio", "studio.sh"], "com.google.AndroidStudio"),
    ("sublime", "Sublime Text",
     ["sublime-text", "sublime_text"],
     ["subl", "sublime_text"], "com.sublimetext.three"),
    ("qtcreator", "Qt Creator",
     ["qtcreator", "QtProject-qtcreator"],
     ["qtcreator"], "io.qt.QtCreator"),
    ("gnome-text", "Editor de Texto (GNOME)",
     ["org.gnome.TextEditor", "gnome-text-editor", "accessories-text-editor"],
     ["gnome-text-editor"], "org.gnome.TextEditor"),
    ("gedit", "gedit",
     ["org.gnome.gedit", "gedit", "accessories-text-editor"],
     ["gedit"], "org.gnome.gedit"),
    ("emacs", "Emacs",
     ["emacs"], ["emacs"], "org.gnu.emacs"),
]

_cache: list[Editor] | None = None


def _parse_desktop(path: str) -> tuple[list[str], str, str]:
    """Lê um ``.desktop`` e devolve ``(argv, Icon, Name)`` sem os códigos de campo."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cp.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return [], "", ""
    if not cp.has_section("Desktop Entry"):
        return [], "", ""
    sec = cp["Desktop Entry"]
    exec_str = sec.get("Exec", "")
    icon = sec.get("Icon", "")
    name = sec.get("Name", "")
    try:
        tokens = shlex.split(exec_str)
    except ValueError:
        tokens = exec_str.split()
    argv = [tok for tok in tokens if tok not in _FIELD_CODES]
    return argv, icon, name


def _scan_desktops() -> list[tuple[set[str], str]]:
    """Indexa cada ``.desktop`` por chaves em minúsculas e valor de ``Icon``."""
    index: list[tuple[set[str], str]] = []
    for d in _APP_DIRS:
        if not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for fn in names:
            if not fn.endswith(".desktop"):
                continue
            argv, icon, _name = _parse_desktop(os.path.join(d, fn))
            if not icon:
                continue
            keys: set[str] = {fn[:-len(".desktop")].lower()}
            if argv:
                keys.add(os.path.basename(argv[0]).lower())
                if argv[0] == "flatpak" and "run" in argv:
                    try:
                        keys.add(argv[argv.index("run") + 1].lower())
                    except (ValueError, IndexError):
                        pass
            index.append((keys, icon))
    return index


def _resolve_icon_hint(tokens: set[str], index: list[tuple[set[str], str]]) -> str:
    """Procura no índice de ``.desktop`` o ícone correspondente a ``tokens``."""
    tokens = {tk.lower() for tk in tokens if tk}
    # 1) correspondência exata de chave
    for keys, icon in index:
        if keys & tokens:
            return icon
    # 2) correspondência por conteúdo (ex.: 'idea' dentro de 'jetbrains-idea-...')
    for keys, icon in index:
        for key in keys:
            if any(tk in key for tk in tokens):
                return icon
    return ""


def editor_icon(ed: Editor) -> QIcon:
    """QIcon do editor: ícone real do app (via .desktop) ou fallback genérico."""
    hint = ed.icon_hint
    if hint:
        if os.path.isabs(hint) and os.path.exists(hint):
            return QIcon(hint)
        if QIcon.hasThemeIcon(hint):
            return QIcon.fromTheme(hint)
    for name in list(ed.icons) + _GENERIC_ICONS:
        if name and QIcon.hasThemeIcon(name):
            return QIcon.fromTheme(name)
    return QIcon.fromTheme(_GENERIC_ICONS[0])


def editor_from_path(path_or_cmd: str) -> Editor | None:
    """Cria um Editor a partir de um comando, caminho de executável ou .desktop."""
    s = (path_or_cmd or "").strip()
    if not s:
        return None
    if s.endswith(".desktop") and os.path.isfile(s):
        argv, icon, name = _parse_desktop(s)
        if not argv:
            return None
        name = name or os.path.basename(s)[:-len(".desktop")]
        return Editor(key=f"custom:{s}", name=name, icons=[], argv=argv,
                      icon_hint=icon)
    try:
        argv = shlex.split(s)
    except ValueError:
        argv = s.split()
    if not argv:
        return None
    exe = shutil.which(argv[0]) or argv[0]
    if os.path.sep in argv[0] and not os.path.exists(argv[0]):
        return None
    argv[0] = exe
    name = os.path.basename(argv[0])
    index = _scan_desktops()
    hint = _resolve_icon_hint({name}, index)
    return Editor(key=f"custom:{s}", name=name, icons=[], argv=argv, icon_hint=hint)


def _flatpak_apps() -> set[str]:
    """Devolve os app IDs Flatpak instalados (vazio se o flatpak não existe)."""
    if not shutil.which("flatpak"):
        return set()
    try:
        res = subprocess.run(
            ["flatpak", "list", "--app", "--columns=application"],
            capture_output=True, text=True, timeout=6)
    except (OSError, subprocess.SubprocessError):
        return set()
    if res.returncode != 0:
        return set()
    return {line.strip() for line in res.stdout.splitlines() if line.strip()}


def detect_editors(refresh: bool = False) -> list[Editor]:
    """Lista os editores instalados (PATH tem prioridade sobre Flatpak)."""
    global _cache
    if _cache is not None and not refresh:
        return _cache
    flatpaks = _flatpak_apps()
    index = _scan_desktops()
    found: list[Editor] = []
    for key, name, icons, cmds, appid in _SPECS:
        argv: list[str] | None = None
        for cmd in cmds:
            path = shutil.which(cmd)
            if path:
                argv = [path]
                break
        if argv is None and appid and appid in flatpaks:
            argv = ["flatpak", "run", appid]
        if argv is not None:
            tokens = {os.path.basename(c) for c in cmds} | {appid, key}
            if argv[0] not in ("flatpak",):
                tokens.add(os.path.basename(argv[0]))
            hint = _resolve_icon_hint(tokens, index)
            found.append(Editor(key=key, name=name, icons=icons, argv=argv,
                                 icon_hint=hint))
    _cache = found
    return found


def open_in_editor(editor: Editor, path: str) -> bool:
    """Abre ``path`` no ``editor`` e devolve se o processo iniciou."""
    if not editor.argv:
        return False
    program = editor.argv[0]
    arguments = editor.argv[1:] + [path]
    ok, _pid = QProcess.startDetached(program, arguments, path)
    return bool(ok)
