"""Widgets reutilizáveis da interface."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from .theme import open_url, status_color

# Apenas http(s): não transformamos file://, ftp:// etc. em links clicáveis.
_URL_RE = re.compile(r"https?://[^\s'\"<>()\[\]{}]+")


class LinkedTextOutput(QPlainTextEdit):
    """Saída de texto só-leitura que destaca URLs http(s) e as abre com
    Ctrl+clique — assim não é preciso copiar o link inteiro.

    Pensado para as saídas de dados (ex.: detalhe de workflow, registro de
    comandos), onde o GitHub costuma imprimir URLs.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self._spans: list[tuple[int, int, str]] = []
        self.setMouseTracking(True)
        self.textChanged.connect(self._rescan_links)

    def _rescan_links(self) -> None:
        text = self.toPlainText()
        self._spans = []
        selections = []
        fmt = QTextCharFormat()
        fmt.setForeground(status_color("accent"))
        fmt.setFontUnderline(True)
        doc = self.document()
        for m in _URL_RE.finditer(text):
            url = m.group(0).rstrip(".,;:)")
            start, end = m.start(), m.start() + len(url)
            self._spans.append((start, end, url))
            sel = QTextEdit.ExtraSelection()
            cur = QTextCursor(doc)
            cur.setPosition(start)
            cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = cur
            sel.format = fmt
            selections.append(sel)
        self.setExtraSelections(selections)

    def _url_at(self, pos) -> str:
        cursor = self.cursorForPosition(pos)
        idx = cursor.position()
        for start, end, url in self._spans:
            if start <= idx < end:
                return url
        return ""

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        url = self._url_at(event.position().toPoint())
        if url:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(f"Ctrl+clique para abrir:\n{url}")
        else:
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
            self.setToolTip("")
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            url = self._url_at(event.position().toPoint())
            if url:
                open_url(url)
                return
        super().mousePressEvent(event)
