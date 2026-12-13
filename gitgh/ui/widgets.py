"""Widgets reutilizáveis da interface."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTextEdit,
    QToolButton,
)

from .theme import open_url, status_color

# Apenas http(s): não transformamos file://, ftp:// etc. em links clicáveis.
_URL_RE = re.compile(r"https?://[^\s'\"<>()\[\]{}]+")


def set_tab_badge(tabs, index: int, label: str, count: int) -> None:
    """Mostra um contador na aba: ``label (n)`` quando ``count`` > 0, senão só ``label``.

    ``label`` já deve vir traduzido (passe ``t("texto")``). Índice inválido é ignorado.
    """
    if index < 0:
        return
    tabs.setTabText(index, f"{label}  ({count})" if count else label)


class LinkedTextOutput(QPlainTextEdit):
    """Saída de texto só-leitura com URLs http(s) abertas por Ctrl+clique.

    Os links são sublinhados no texto, para não ser preciso copiar a URL
    inteira. Pensado para as saídas de dados (detalhe de workflow, registro de
    comandos), onde o GitHub costuma imprimir URLs.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self._spans: list[tuple[int, int, str]] = []
        self.setMouseTracking(True)
        self.textChanged.connect(self._rescan_links)

    def _rescan_links(self) -> None:
        """Localiza as URLs http(s) do texto e as sublinha como links."""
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
        """Devolve a URL sob a posição do mouse, ou string vazia."""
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


class SuggestionBar(QFrame):
    """Barra de 'próximo passo' do fluxo de desenvolvimento.

    Mesma aparência e comportamento para TODAS as sugestões (commitar, enviar
    push, acompanhar workflow, abrir PR, ...): um texto, um botão de ação e um
    botão de dispensar. O controlador decide o que sugerir; este widget só
    apresenta de forma consistente.
    """

    dismissed = Signal()       # emitido só ao clicar em dispensar (✕)
    help_requested = Signal()  # emitido ao clicar em entender o fluxo (ⓘ)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("suggestionBar")
        acc = status_color("accent")
        bg = f"rgba({acc.red()}, {acc.green()}, {acc.blue()}, 30)"
        self.setStyleSheet(
            f"#suggestionBar {{ background: {bg}; "
            f"border-left: 3px solid {acc.name()}; }}")
        self._callback = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 5, 8, 5)
        self._icon = QLabel("💡")
        self._text = QLabel("")
        self._text.setWordWrap(True)
        self._action = QPushButton("")
        self._action.clicked.connect(self._fire)
        self._help = QToolButton()
        self._help.setText("ⓘ")
        self._help.setAutoRaise(True)
        self._help.setToolTip("Entender o fluxo recomendado")
        self._help.clicked.connect(self.help_requested)
        self._close = QToolButton()
        self._close.setText("✕")
        self._close.setAutoRaise(True)
        self._close.setToolTip("Dispensar sugestão")
        self._close.clicked.connect(self._user_dismiss)
        lay.addWidget(self._icon)
        lay.addWidget(self._text, 1)
        lay.addWidget(self._action)
        lay.addWidget(self._help)
        lay.addWidget(self._close)
        self.setVisible(False)

    def show_suggestion(self, text: str, action_text: str, callback) -> None:
        """Preenche a barra e a exibe, guardando o callback do botão de ação."""
        self._text.setText(text)
        self._action.setText(action_text)
        self._callback = callback
        self.setVisible(True)

    def dismiss(self) -> None:
        """Esconde a barra (uso programático, sem emitir 'dismissed')."""
        self._callback = None
        self.setVisible(False)

    def _user_dismiss(self) -> None:
        self.dismiss()
        self.dismissed.emit()

    def _fire(self) -> None:
        cb = self._callback
        self.dismiss()
        if cb:
            cb()
