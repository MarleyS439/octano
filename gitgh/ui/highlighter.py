"""Realce combinado: marcação de diff + sintaxe da linguagem do código.

Cada linha recebe o fundo do diff (adição/remoção/contexto) e, por cima, o
realce de sintaxe aplicado à parte de código (após o prefixo +/-/espaço). A
linguagem é detectada por arquivo, rastreando as linhas ``+++ b/caminho`` via
estado de bloco, o que funciona também para diffs com vários arquivos.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat

from . import syntax
from .theme import diff_colors, status_color


class DiffHighlighter(QSyntaxHighlighter):
    """Realce de diff unificado: fundo por linha e sintaxe sobre o código."""

    def __init__(self, document) -> None:
        super().__init__(document)
        self._default_lang: Optional[str] = None
        self._lang_ids: dict[str, int] = {}
        self._id_langs: dict[int, str] = {}
        self.refresh_palette()

    def set_default_language(self, lang: Optional[str]) -> None:
        """Define a linguagem usada quando o diff não indica o arquivo."""
        self._default_lang = lang
        self.rehighlight()

    def _lang_id(self, lang: Optional[str]) -> int:
        """Devolve o identificador de bloco da linguagem, criando-o se preciso."""
        if not lang:
            return 0
        if lang not in self._lang_ids:
            idx = len(self._lang_ids) + 1
            self._lang_ids[lang] = idx
            self._id_langs[idx] = lang
        return self._lang_ids[lang]

    def refresh_palette(self) -> None:
        """Recria os formatos a partir das cores atuais (útil ao trocar de tema)."""
        c = diff_colors()
        self._add = self._fmt(c.add_fg, c.add_bg)
        self._del = self._fmt(c.del_fg, c.del_bg)
        self._hunk = self._fmt(c.hunk_fg, c.hunk_bg, bold=True)
        self._header = self._fmt(c.header_fg, bold=True)
        self._meta = self._fmt(c.header_fg)
        self._file_header = self._fmt(status_color("accent"), c.gutter_bg, bold=True)
        self._syntax_formats = syntax.make_formats()
        self.rehighlight()

    @staticmethod
    def _fmt(fg: QColor, bg: QColor | None = None, bold: bool = False) -> QTextCharFormat:
        """Monta um formato com cor de frente e, opcionalmente, fundo e negrito."""
        f = QTextCharFormat()
        f.setForeground(fg)
        if bg is not None:
            f.setBackground(bg)
        if bold:
            f.setFontWeight(700)
        return f

    def highlightBlock(self, text: str) -> None:  # noqa: N802 - API Qt
        # Propaga a linguagem corrente por meio do estado de bloco.
        prev = self.previousBlockState()
        cur_lang_id = prev if prev > 0 else self._lang_id(self._default_lang)

        if not text:
            self.setCurrentBlockState(cur_lang_id)
            return

        if text.startswith("@@"):
            self.setFormat(0, len(text), self._hunk)
            self.setCurrentBlockState(cur_lang_id)
            return
        if text.startswith("+++ ") or text.startswith("--- "):
            self.setFormat(0, len(text), self._header)
            if text.startswith("+++ "):
                path = text[4:]
                if path.startswith("b/"):
                    path = path[2:]
                lang = syntax.lang_for_path(path) or self._default_lang
                cur_lang_id = self._lang_id(lang)
            self.setCurrentBlockState(cur_lang_id)
            return
        if text.startswith("diff --git") or text.startswith("diff --cc"):
            self.setFormat(0, len(text), self._file_header)
            self.setCurrentBlockState(cur_lang_id)
            return
        if (text.startswith("diff ") or text.startswith("index ")
                or text.startswith("new file") or text.startswith("deleted file")
                or text.startswith("rename ") or text.startswith("similarity ")
                or text.startswith("old mode") or text.startswith("new mode")
                or text.startswith("Binary files") or text.startswith("\\")):
            self.setFormat(0, len(text), self._meta)
            self.setCurrentBlockState(cur_lang_id)
            return

        prefix = text[0]
        line_bg = None
        if prefix == "+":
            self.setFormat(0, len(text), self._add)
            line_bg = self._add.background()
        elif prefix == "-":
            self.setFormat(0, len(text), self._del)
            line_bg = self._del.background()
        # contexto (" ") fica com o fundo padrão.

        # Realce de sintaxe sobre o código (pulando o prefixo de 1 caractere).
        lang = self._id_langs.get(cur_lang_id)
        if lang and prefix in "+- ":
            code = text[1:]
            for start, length, kind in syntax.spans(lang, code):
                fmt = self._syntax_formats.get(kind)
                if fmt is not None:
                    merged = QTextCharFormat(fmt)
                    if line_bg is not None:
                        merged.setBackground(line_bg)
                    self.setFormat(1 + start, length, merged)
        self.setCurrentBlockState(cur_lang_id)
