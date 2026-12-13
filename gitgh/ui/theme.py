"""Cores adaptáveis à paleta do sistema (Breeze claro/escuro do KDE)."""
from __future__ import annotations

import os
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QHeaderView, QTableWidget


class _ShiftWheelHScroll(QObject):
    """Faz Shift+roda do mouse rolar horizontalmente numa área com scroll."""

    def __init__(self, area) -> None:
        super().__init__(area)
        self._area = area
        area.viewport().installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (event.type() == QEvent.Type.Wheel
                and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)):
            bar = self._area.horizontalScrollBar()
            if bar is not None:
                d = event.angleDelta()
                delta = d.y() if d.y() else d.x()
                if delta:
                    bar.setValue(bar.value() - delta)
                    return True
        return False

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")


def setup_resizable_columns(table: QTableWidget, stretch_col: int,
                            widths) -> None:
    """Deixa TODAS as colunas da tabela redimensionáveis pelo usuário (arraste).

    Todas ficam em modo Interactive — nenhuma em Stretch —, para que qualquer
    coluna possa ser arrastada, inclusive a de conteúdo. A coluna ``stretch_col``
    recebe uma largura inicial mais generosa quando ``widths`` traz 0 para ela,
    preenchendo melhor o painel. As colunas também podem ser reordenadas.
    """
    hh = table.horizontalHeader()
    hh.setStretchLastSection(False)
    hh.setSectionsMovable(True)
    for i in range(table.columnCount()):
        hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
    for i, w in enumerate(widths):
        table.setColumnWidth(i, w if w else (320 if i == stretch_col else 120))
    # Shift+roda do mouse rola horizontalmente (colunas podem transbordar).
    if not table.property("_shift_hscroll"):
        _ShiftWheelHScroll(table)
        table.setProperty("_shift_hscroll", True)


def open_url(url: str) -> bool:
    """Abre uma URL no navegador padrão, com alternativas se o Qt falhar.

    Em alguns ambientes (sessões Wayland/KDE, processo desacoplado do terminal)
    ``QDesktopServices.openUrl`` pode não conseguir abrir; neste caso recorremos
    a abridores externos (xdg-open, gio, kde-open) desacoplados.
    """
    url = (url or "").strip()
    if not url:
        return False
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    if QDesktopServices.openUrl(QUrl(url)):
        return True
    import shutil
    import subprocess
    for opener in ("xdg-open", "gio", "kde-open", "kde-open5", "gnome-open"):
        exe = shutil.which(opener)
        if not exe:
            continue
        argv = [exe, "open", url] if opener == "gio" else [exe, url]
        try:
            subprocess.Popen(argv, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             start_new_session=True)
            return True
        except OSError:
            continue
    return False


def app_icon() -> QIcon:
    """Ícone do aplicativo (SVG empacotado em gitgh/assets)."""
    path = os.path.join(_ASSETS, "app-icon.svg")
    if os.path.exists(path):
        return QIcon(path)
    return QIcon.fromTheme("folder-git")


def tray_icon() -> QIcon:
    """Ícone simbólico (monocromático) para a bandeja do sistema."""
    ic = icon("folder-git-symbolic", "vcs-normal", "folder-git")
    if ic.isNull():            # tema indisponível: usa o ícone do app
        return app_icon()
    return ic


@dataclass
class DiffColors:
    """Paleta de cores usada na renderização de diffs."""

    add_bg: QColor
    add_fg: QColor
    del_bg: QColor
    del_fg: QColor
    add_word: QColor
    del_word: QColor
    hunk_bg: QColor
    hunk_fg: QColor
    header_fg: QColor
    gutter_bg: QColor
    gutter_fg: QColor
    context_fg: QColor


def is_dark() -> bool:
    """Indica se a paleta atual do sistema é escura."""
    app = QApplication.instance()
    if app is None:
        return False
    win = app.palette().color(QPalette.ColorRole.Window)
    return win.lightnessF() < 0.5


def diff_colors() -> DiffColors:
    """Monta a paleta de diff conforme o tema claro ou escuro."""
    app = QApplication.instance()
    pal = app.palette() if app else QPalette()
    text = pal.color(QPalette.ColorRole.Text)
    base = pal.color(QPalette.ColorRole.Base)
    if is_dark():
        return DiffColors(
            add_bg=QColor(46, 80, 54), add_fg=QColor(190, 240, 190),
            del_bg=QColor(90, 48, 54), del_fg=QColor(255, 200, 200),
            add_word=QColor(60, 130, 80), del_word=QColor(150, 60, 70),
            hunk_bg=QColor(40, 54, 74), hunk_fg=QColor(150, 190, 240),
            header_fg=QColor(150, 160, 180),
            gutter_bg=QColor(38, 40, 44), gutter_fg=QColor(120, 126, 136),
            context_fg=text,
        )
    return DiffColors(
        add_bg=QColor(221, 244, 221), add_fg=QColor(0, 90, 0),
        del_bg=QColor(253, 226, 228), del_fg=QColor(140, 0, 0),
        add_word=QColor(170, 222, 170), del_word=QColor(245, 185, 190),
        hunk_bg=QColor(222, 233, 248), hunk_fg=QColor(30, 80, 160),
        header_fg=QColor(110, 120, 135),
        gutter_bg=QColor(240, 240, 242), gutter_fg=QColor(130, 135, 145),
        context_fg=text,
    )


def status_color(kind: str) -> QColor:
    """Devolve a cor de um estado (``ok``, ``error``, ``warn``, ``muted``, ``accent``)."""
    dark = is_dark()
    table = {
        "ok": QColor(110, 200, 120) if dark else QColor(30, 140, 50),
        "error": QColor(240, 120, 120) if dark else QColor(200, 40, 40),
        "warn": QColor(230, 190, 90) if dark else QColor(180, 130, 0),
        "muted": QColor(150, 155, 165) if dark else QColor(120, 125, 135),
        "accent": QColor(120, 170, 240) if dark else QColor(40, 110, 200),
    }
    return table.get(kind, QColor(150, 150, 150))


def icon(*names: str) -> QIcon:
    """Primeiro ícone de tema (Breeze) disponível entre ``names``.

    Devolve um QIcon vazio se nenhum existir — inofensivo (sem ícone).
    """
    for name in names:
        if name and QIcon.hasThemeIcon(name):
            return QIcon.fromTheme(name)
    return QIcon.fromTheme(names[0]) if names else QIcon()


def mono_font(size: int = 10) -> QFont:
    """Devolve a fonte monoespaçada do sistema no tamanho pedido."""
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font
