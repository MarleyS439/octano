"""Detecção e abertura de editores/IDEs externos no diretório do repositório.

Procura editores de duas formas:

* **PATH** — comandos de linha (``code``, ``zed``, ``kate``, ``idea``…);
* **Flatpak** — aplicativos instalados por Flatpak, pelos seus app IDs.

A abertura usa ``QProcess.startDetached`` (não bloqueia o app e sobrevive a ele).
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field

from PySide6.QtCore import QProcess


@dataclass
class Editor:
    key: str
    name: str
    icons: list[str]            # nomes de ícone do tema (com fallback)
    argv: list[str] = field(default_factory=list)   # comando base; o caminho é anexado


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


def _flatpak_apps() -> set[str]:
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
            found.append(Editor(key=key, name=name, icons=icons, argv=argv))
    _cache = found
    return found


def open_in_editor(editor: Editor, path: str) -> bool:
    """Abre ``path`` (diretório do repositório) no ``editor``. Retorna sucesso."""
    if not editor.argv:
        return False
    program = editor.argv[0]
    arguments = editor.argv[1:] + [path]
    ok, _pid = QProcess.startDetached(program, arguments, path)
    return bool(ok)
