"""QPlainTextEdit com medianiz de números de linha para diffs unificados.

Mostra duas colunas (linha antiga / linha nova), como no GitHub, calculadas a
partir dos cabeçalhos de hunk do próprio diff.
"""
from __future__ import annotations

import re
from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from .theme import diff_colors, mono_font

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def unified_line_meta(text: str) -> list[tuple[Optional[int], Optional[int]]]:
    """Para cada linha do diff bruto, devolve (nº antigo, nº novo) ou (None, None)."""
    meta: list[tuple[Optional[int], Optional[int]]] = []
    old = new = 0
    in_hunk = False
    for line in text.split("\n"):
        if line.startswith("diff ") or line.startswith("index "):
            in_hunk = False
            meta.append((None, None))
            continue
        m = _HUNK_RE.match(line)
        if m:
            old = int(m.group(1))
            new = int(m.group(2))
            in_hunk = True
            meta.append((None, None))
            continue
        if not in_hunk or not line:
            # Cabeçalhos (---, +++, modos) e linhas fora de hunk não têm número.
            meta.append((None, None))
            continue
        c = line[0]
        if c == "+":
            meta.append((None, new))
            new += 1
        elif c == "-":
            meta.append((old, None))
            old += 1
        elif c == " ":
            meta.append((old, new))
            old += 1
            new += 1
        else:
            # "\ No newline at end of file" e afins.
            meta.append((None, None))
    return meta


class _Gutter(QWidget):
    """Faixa lateral que desenha os números de linha antiga e nova."""

    def __init__(self, editor: "DiffCodeEdit") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.gutter_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._editor.paint_gutter(event)


class DiffCodeEdit(QPlainTextEdit):
    """Editor somente-leitura de diff com medianiz de duas colunas de números."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._meta: list[tuple[Optional[int], Optional[int]]] = []
        self._gutter = _Gutter(self)
        self.setReadOnly(True)
        self.setFont(mono_font())
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.blockCountChanged.connect(lambda _n: self._update_margin())
        self.updateRequest.connect(self._on_update_request)
        self._update_margin()

    def set_line_meta(self, meta: list[tuple[Optional[int], Optional[int]]]) -> None:
        """Define os números de linha antigo e novo de cada bloco do diff."""
        self._meta = meta
        self._update_margin()
        self._gutter.update()

    # ------------------------------------------------------------- medianiz
    def _digits(self) -> int:
        """Maior quantidade de dígitos entre os números exibidos."""
        mx = 1
        for old, new in self._meta:
            mx = max(mx, old or 0, new or 0)
        return max(2, len(str(mx)))

    def gutter_width(self) -> int:
        """Largura necessária para as duas colunas de números."""
        digits = self._digits()
        char = self.fontMetrics().horizontalAdvance("9")
        return 12 + 2 * (digits * char) + 10

    def _update_margin(self) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _on_update_request(self, rect: QRect, dy: int) -> None:
        """Reposiciona a medianiz quando o texto rola ou é redesenhado."""
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_margin()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, event) -> None:
        """Desenha os números antigo e novo de cada linha visível na medianiz."""
        colors = diff_colors()
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), colors.gutter_bg)
        painter.setFont(self.font())
        digits = self._digits()
        char = self.fontMetrics().horizontalAdvance("9")
        col_w = digits * char
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                idx = block.blockNumber()
                if idx < len(self._meta):
                    old, new = self._meta[idx]
                    painter.setPen(colors.gutter_fg)
                    if old is not None:
                        painter.drawText(6, int(top), col_w, height,
                                         Qt.AlignmentFlag.AlignRight, str(old))
                    if new is not None:
                        painter.drawText(6 + col_w + 6, int(top), col_w, height,
                                         Qt.AlignmentFlag.AlignRight, str(new))
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
        painter.end()
