"""Cores adaptáveis à paleta do sistema (Breeze claro/escuro do KDE)."""
from __future__ import annotations

import os
from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QHeaderView, QTableWidget

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")


def setup_resizable_columns(table: QTableWidget, stretch_col: int,
                            widths) -> None:
    """Deixa todas as colunas da tabela redimensionáveis pelo usuário (arraste).

    A coluna ``stretch_col`` (de conteúdo) preenche o espaço restante, mas
    todas as bordas continuam arrastáveis — arrastar uma borda vizinha
    também ajusta a coluna de conteúdo. ``widths`` é a largura inicial de
    cada coluna (0/None para ignorar; a coluna stretch ignora a largura).
    """
    hh = table.horizontalHeader()
    hh.setStretchLastSection(False)
    hh.setSectionsMovable(True)  # permite também reordenar as colunas
    for i in range(table.columnCount()):
        mode = (QHeaderView.ResizeMode.Stretch if i == stretch_col
                else QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(i, mode)
    for i, w in enumerate(widths):
        if w and i != stretch_col:
            table.setColumnWidth(i, w)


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
    app = QApplication.instance()
    if app is None:
        return False
    win = app.palette().color(QPalette.ColorRole.Window)
    return win.lightnessF() < 0.5


def diff_colors() -> DiffColors:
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
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font
