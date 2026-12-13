"""Visualizador de diffs: unificado (texto realçado) e lado a lado (HTML).

Oferece opções finas (contexto, ignorar espaços, ignorar linhas em branco,
diff por palavra, quebra de linha) e ações por hunk (stage/unstage/descartar).
"""
from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QSpinBox, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.diffparse import DiffFile, Hunk, build_side_by_side, parse_diff
from ..core.i18n import t
from . import syntax
from .codeedit import DiffCodeEdit, unified_line_meta
from .highlighter import DiffHighlighter
from .theme import diff_colors, mono_font

_MAX_SIDE_ROWS = 8000


@dataclass
class DiffOptions:
    """Opções de exibição do diff, compartilhadas pela barra e pela renderização."""

    mode: str = "unified"   # 'unified' | 'side'
    context: int = 3
    ignore_ws: bool = False
    ignore_blank: bool = False
    word_diff: bool = True
    wrap: bool = False


class DiffView(QWidget):
    """Visualizador de diffs nos modos unificado e lado a lado."""

    options_changed = Signal()
    hunk_stage = Signal(str)     # patch
    hunk_unstage = Signal(str)   # patch
    hunk_discard = Signal(str)   # patch

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.options = DiffOptions()
        self._files: list[DiffFile] = []
        self._hunk_index: list[tuple[DiffFile, Hunk]] = []
        self._hunk_mode = "none"   # 'none' | 'unstaged' | 'staged'
        self._raw = ""
        self._display_text = ""
        self._build()

    # ------------------------------------------------------------------- UI
    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Barra de opções
        bar = QHBoxLayout()
        bar.setContentsMargins(6, 4, 6, 0)
        self.mode_box = QComboBox()
        self.mode_box.addItem(t("Unificado"), "unified")
        self.mode_box.addItem(t("Lado a lado"), "side")
        self.mode_box.currentIndexChanged.connect(self._on_mode)
        bar.addWidget(self.mode_box)

        bar.addWidget(QLabel("Contexto:"))
        self.ctx_spin = QSpinBox()
        self.ctx_spin.setRange(0, 999)
        self.ctx_spin.setValue(3)
        self.ctx_spin.setToolTip("Linhas de contexto ao redor de cada mudança (-U)")
        self.ctx_spin.valueChanged.connect(self._emit_options)
        bar.addWidget(self.ctx_spin)

        self.ws_chk = QCheckBox("Ignorar espaços")
        self.ws_chk.setToolTip("git diff -w")
        self.ws_chk.toggled.connect(self._emit_options)
        bar.addWidget(self.ws_chk)

        self.blank_chk = QCheckBox("Ignorar linhas em branco")
        self.blank_chk.toggled.connect(self._emit_options)
        bar.addWidget(self.blank_chk)

        self.word_chk = QCheckBox("Diff por palavra")
        self.word_chk.setChecked(True)
        self.word_chk.toggled.connect(self._on_word)
        bar.addWidget(self.word_chk)

        self.wrap_chk = QCheckBox("Quebrar linha")
        self.wrap_chk.toggled.connect(self._on_wrap)
        bar.addWidget(self.wrap_chk)

        bar.addStretch(1)
        self.stats_lbl = QLabel("")
        self.stats_lbl.setTextFormat(Qt.TextFormat.RichText)
        bar.addWidget(self.stats_lbl)
        layout.addLayout(bar)

        # Navegador de arquivos (visível com 2+ arquivos, ex.: diff de commit)
        self.file_bar = QWidget()
        fb = QHBoxLayout(self.file_bar)
        fb.setContentsMargins(6, 0, 6, 0)
        fb.addWidget(QLabel("Arquivo:"))
        self.file_box = QComboBox()
        self.file_box.setMinimumWidth(320)
        self.file_box.currentIndexChanged.connect(self._scroll_to_file)
        fb.addWidget(self.file_box, 1)
        layout.addWidget(self.file_bar)
        self.file_bar.setVisible(False)

        # Barra de ações por hunk
        self.hunk_bar = QWidget()
        hb = QHBoxLayout(self.hunk_bar)
        hb.setContentsMargins(6, 0, 6, 0)
        hb.addWidget(QLabel("Hunk:"))
        self.hunk_box = QComboBox()
        self.hunk_box.setMinimumWidth(240)
        self.hunk_box.currentIndexChanged.connect(self._scroll_to_hunk)
        hb.addWidget(self.hunk_box, 1)
        self.stage_btn = QPushButton("Aplicar ao índice")
        self.stage_btn.clicked.connect(self._do_stage)
        hb.addWidget(self.stage_btn)
        self.unstage_btn = QPushButton("Remover do índice")
        self.unstage_btn.clicked.connect(self._do_unstage)
        hb.addWidget(self.unstage_btn)
        self.discard_btn = QPushButton("Descartar")
        self.discard_btn.clicked.connect(self._do_discard)
        hb.addWidget(self.discard_btn)
        layout.addWidget(self.hunk_bar)
        self.hunk_bar.setVisible(False)

        self.stack = QStackedWidget()
        self.unified = DiffCodeEdit()
        self.highlighter = DiffHighlighter(self.unified.document())
        self.stack.addWidget(self.unified)

        self.side = QTextBrowser()
        self.side.setOpenExternalLinks(False)
        self.side.setFont(mono_font())
        self.side.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.side.setLineWrapMode(QTextBrowser.LineWrapMode.NoWrap)
        self.stack.addWidget(self.side)
        layout.addWidget(self.stack, 1)

        self._show_placeholder("Selecione um arquivo ou commit para ver o diff.")

    # --------------------------------------------------------------- opções
    def _emit_options(self) -> None:
        self.options.context = self.ctx_spin.value()
        self.options.ignore_ws = self.ws_chk.isChecked()
        self.options.ignore_blank = self.blank_chk.isChecked()
        self.options_changed.emit()

    def _on_mode(self) -> None:
        self.options.mode = self.mode_box.currentData()
        self._render()

    def _on_word(self, checked: bool) -> None:
        self.options.word_diff = checked
        self._render()

    def _on_wrap(self, checked: bool) -> None:
        self.options.wrap = checked
        self.unified.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if checked
            else QPlainTextEdit.LineWrapMode.NoWrap)
        self.side.setLineWrapMode(
            QTextBrowser.LineWrapMode.WidgetWidth if checked
            else QTextBrowser.LineWrapMode.NoWrap)
        self._render()

    # ----------------------------------------------------------- API pública
    def set_hunk_context(self, mode: str) -> None:
        """Define o contexto dos hunks: 'none', 'unstaged' ou 'staged'."""
        self._hunk_mode = mode
        self._update_hunk_bar()

    def render_diff(self, text: str, title: str = "", is_untracked: bool = False) -> None:
        """Renderiza o texto de diff, com título e marca de arquivo não rastreado."""
        self._raw = text or ""
        self._title = title
        self._is_untracked = is_untracked
        self._files = parse_diff(self._raw)
        self._display_text = self._strip_preamble(self._raw)
        self._render()

    @staticmethod
    def _strip_preamble(raw: str) -> str:
        """Remove o cabeçalho do ``git show`` (commit/autor/mensagem) e mantém só o diff."""
        lines = raw.split("\n")
        for i, ln in enumerate(lines):
            if ln.startswith("diff --git") or ln.startswith("diff --cc") or ln.startswith("--- "):
                return "\n".join(lines[i:])
        return raw

    def clear(self) -> None:
        """Limpa o diff exibido e volta ao estado vazio."""
        self._raw = ""
        self._display_text = ""
        self._files = []
        self.file_bar.setVisible(False)
        self._show_placeholder("Nenhum diff para exibir.")
        self._update_hunk_bar()

    # ------------------------------------------------------------ renderização
    def _render(self) -> None:
        """Redesenha o diff conforme o modo e as opções correntes."""
        if not self._raw.strip():
            self._show_placeholder("Sem alterações neste arquivo.")
            self._update_hunk_bar()
            return
        self._update_stats()
        # Linguagem para o realce de sintaxe (arquivo único; multi-arquivo é
        # resolvido por cabeçalho dentro do realçador/HTML).
        lang = syntax.lang_for_path(self._files[0].path if self._files else self._title)
        self.highlighter.set_default_language(lang)
        if self.options.mode == "unified":
            self.stack.setCurrentWidget(self.unified)
            self.unified.setPlainText(self._display_text)
            self.unified.set_line_meta(unified_line_meta(self._display_text))
        else:
            self.stack.setCurrentWidget(self.side)
            self.side.setHtml(self._build_side_html())
        self._update_file_bar()
        self._update_hunk_bar()

    def _show_placeholder(self, msg: str) -> None:
        """Mostra uma mensagem no lugar do diff."""
        self.stack.setCurrentWidget(self.unified)
        self.unified.setPlainText("")
        self.unified.setPlaceholderText(msg)
        self.stats_lbl.setText("")

    def _update_stats(self) -> None:
        """Atualiza o total de linhas adicionadas e removidas."""
        added = sum(f.added for f in self._files)
        removed = sum(f.removed for f in self._files)
        binary = any(f.is_binary for f in self._files)
        c = diff_colors()
        if binary and not self._files[0].hunks:
            self.stats_lbl.setText(t("<i>arquivo binário</i>"))
            return
        self.stats_lbl.setText(
            f"<span style='color:{c.add_fg.name()}'>+{added}</span> "
            f"<span style='color:{c.del_fg.name()}'>−{removed}</span>")

    def _build_side_html(self) -> str:
        """Monta o HTML da visão lado a lado, com realce de sintaxe e de palavras."""
        c = diff_colors()
        sc = syntax.syntax_colors()
        self._scolors = {
            "keyword": sc.keyword.name(), "string": sc.string.name(),
            "comment": sc.comment.name(), "number": sc.number.name(),
            "decorator": sc.decorator.name(),
        }
        parts: list[str] = [f"""<style>
        table {{ border-collapse: collapse; width: 100%; font-family: monospace; }}
        td {{ padding: 0 6px; vertical-align: top; white-space: {'pre-wrap' if self.options.wrap else 'pre'}; }}
        td.code {{ color: {c.context_fg.name()}; }}
        td.num {{ color: {c.gutter_fg.name()}; background: {c.gutter_bg.name()};
                  text-align: right; width: 48px; user-select: none; }}
        tr.add td.code {{ background: {c.add_bg.name()}; }}
        tr.del td.code {{ background: {c.del_bg.name()}; }}
        tr.mod td.lcode {{ background: {c.del_bg.name()}; }}
        tr.mod td.rcode {{ background: {c.add_bg.name()}; }}
        tr.hunk td {{ background: {c.hunk_bg.name()}; color: {c.hunk_fg.name()}; font-weight: bold; }}
        tr.filehdr td {{ background: {c.hunk_bg.name()}; color: {c.hunk_fg.name()};
                         font-weight: bold; padding: 4px 6px; border-top: 2px solid {c.gutter_bg.name()}; }}
        span.wdel {{ background: {c.del_word.name()}; }}
        span.wadd {{ background: {c.add_word.name()}; }}
        span.badd {{ color: {c.add_fg.name()}; }}
        span.bdel {{ color: {c.del_fg.name()}; }}
        </style><table>"""]
        total = 0
        truncated = False
        for fi, dfile in enumerate(self._files):
            lang = syntax.lang_for_path(dfile.path)
            # Cabeçalho de arquivo (âncora para o navegador + separação visual).
            tag = "novo" if dfile.is_new else ("removido" if dfile.is_deleted
                                               else ("renomeado" if dfile.is_rename else ""))
            name = html.escape(dfile.path)
            if dfile.is_rename and dfile.old_path:
                name = f"{html.escape(dfile.old_path)} → {html.escape(dfile.new_path)}"
            parts.append(
                f"<tr class='filehdr'><td colspan='4'><a name='file{fi}'></a>"
                f"📄 {name}"
                f"{'  · ' + tag if tag else ''}"
                f"  <span class='badd'>+{dfile.added}</span> "
                f"<span class='bdel'>−{dfile.removed}</span></td></tr>")
            if dfile.is_binary and not dfile.hunks:
                parts.append(f"<tr class='hunk'><td colspan='4'>{html.escape(dfile.path)} — binário</td></tr>")
                continue
            rows = build_side_by_side(dfile, word_level=self.options.word_diff)
            for row in rows:
                if total >= _MAX_SIDE_ROWS:
                    truncated = True
                    break
                total += 1
                if row.kind == "hunk":
                    parts.append(
                        f"<tr class='hunk'><td colspan='4'>{html.escape(row.left_text)}</td></tr>")
                    continue
                ln = str(row.left_no) if row.left_no is not None else ""
                rn = str(row.right_no) if row.right_no is not None else ""
                if row.kind == "context":
                    parts.append(
                        f"<tr><td class='num' width='46'>{ln}</td>{self._cell(row.left_text, 'code', lang)}"
                        f"<td class='num' width='46'>{rn}</td>{self._cell(row.right_text, 'code', lang)}</tr>")
                elif row.kind == "mod":
                    lcode = self._segmented(row.left_segments, row.left_text, "wdel", "lcode", lang)
                    rcode = self._segmented(row.right_segments, row.right_text, "wadd", "rcode", lang)
                    parts.append(
                        f"<tr class='mod'><td class='num' width='46'>{ln}</td>{lcode}"
                        f"<td class='num' width='46'>{rn}</td>{rcode}</tr>")
                elif row.kind == "del":
                    parts.append(
                        f"<tr class='del'><td class='num' width='46'>{ln}</td>{self._cell(row.left_text, 'code', lang)}"
                        f"<td class='num' width='46'></td><td class='code' width='50%'></td></tr>")
                elif row.kind == "add":
                    parts.append(
                        f"<tr class='add'><td class='num' width='46'></td><td class='code' width='50%'></td>"
                        f"<td class='num' width='46'>{rn}</td>{self._cell(row.right_text, 'code', lang)}</tr>")
            if truncated:
                break
        parts.append("</table>")
        if truncated:
            parts.append(f"<p style='color:{c.header_fg.name()}'><i>Diff truncado "
                         f"({_MAX_SIDE_ROWS} linhas). Use o modo unificado para ver tudo.</i></p>")
        return "".join(parts)

    @staticmethod
    def _esc(text: str) -> str:
        """Escapa e preserva espaços (o rich text do Qt colapsa espaços)."""
        return html.escape(text).replace(" ", "&nbsp;")

    def _syntax_html(self, lang, text: str) -> str:
        """Monta o HTML do texto com realce de sintaxe."""
        if not text:
            return "&nbsp;"
        if not lang:
            return self._esc(text)
        kinds: list = [None] * len(text)
        for start, length, kind in syntax.spans(lang, text):
            for i in range(start, min(start + length, len(text))):
                kinds[i] = kind
        out = []
        i = 0
        n = len(text)
        while i < n:
            k = kinds[i]
            j = i
            while j < n and kinds[j] == k:
                j += 1
            seg = self._esc(text[i:j])
            if k:
                out.append(f"<span style='color:{self._scolors[k]}'>{seg}</span>")
            else:
                out.append(seg)
            i = j
        return "".join(out) or "&nbsp;"

    def _cell(self, text: str, cls: str, lang=None) -> str:
        """Monta a célula HTML de uma linha, aplicando o realce."""
        return f"<td class='{cls}' width='50%'>{self._syntax_html(lang, text)}</td>"

    def _segmented(self, segments, fallback: str, span_cls: str, td_cls: str, lang=None) -> str:
        """Monta a célula com os trechos alterados destacados."""
        if not segments:
            return f"<td class='{td_cls}' width='50%'>{self._syntax_html(lang, fallback)}</td>"
        out = []
        for txt, changed in segments:
            if changed and txt.strip():
                out.append(f"<span class='{span_cls}'>{self._esc(txt)}</span>")
            else:
                out.append(self._syntax_html(lang, txt))
        return f"<td class='{td_cls}' width='50%'>{''.join(out) or '&nbsp;'}</td>"

    # -------------------------------------------------------- navegador de arquivos
    def _update_file_bar(self) -> None:
        """Preenche o seletor de arquivos quando o diff tem mais de um."""
        multi = len(self._files) > 1
        self.file_bar.setVisible(multi)
        if not multi:
            return
        self.file_box.blockSignals(True)
        self.file_box.clear()
        for f in self._files:
            self.file_box.addItem(f"{f.path}   (+{f.added} −{f.removed})")
        self.file_box.blockSignals(False)

    def _scroll_to_file(self, idx: int) -> None:
        """Rola a visão até o arquivo escolhido no seletor."""
        if idx < 0 or idx >= len(self._files):
            return
        if self.options.mode == "side":
            self.side.scrollToAnchor(f"file{idx}")
            return
        # Unificado: localiza a n-ésima linha 'diff --git'.
        lines = self.unified.toPlainText().split("\n")
        headers = [i for i, ln in enumerate(lines)
                   if ln.startswith("diff --git") or ln.startswith("diff --cc")]
        if not headers:  # diff sem cabeçalho 'diff --git' (ex.: --no-index)
            headers = [i for i, ln in enumerate(lines) if ln.startswith("--- ")]
        if idx < len(headers):
            cursor = self.unified.textCursor()
            block = self.unified.document().findBlockByLineNumber(headers[idx])
            cursor.setPosition(block.position())
            self.unified.setTextCursor(cursor)
            self.unified.centerCursor()

    # ---------------------------------------------------------- ações de hunk
    def _update_hunk_bar(self) -> None:
        """Preenche o seletor de hunks e ajusta os botões de ação."""
        self._hunk_index = [(f, h) for f in self._files for h in f.hunks]
        has_hunks = bool(self._hunk_index) and self._hunk_mode != "none"
        self.hunk_bar.setVisible(has_hunks)
        if not has_hunks:
            return
        self.hunk_box.blockSignals(True)
        self.hunk_box.clear()
        for f, h in self._hunk_index:
            self.hunk_box.addItem(f"{f.path}  {h.summary}")
        self.hunk_box.blockSignals(False)
        staged = self._hunk_mode == "staged"
        self.stage_btn.setVisible(not staged)
        self.discard_btn.setVisible(not staged)
        self.unstage_btn.setVisible(staged)

    def _current_patch(self) -> Optional[str]:
        """Devolve o patch do hunk selecionado, ou None."""
        idx = self.hunk_box.currentIndex()
        if idx < 0 or idx >= len(self._hunk_index):
            return None
        dfile, hunk = self._hunk_index[idx]
        return dfile.patch_for_hunk(hunk)

    def _scroll_to_hunk(self) -> None:
        """Rola até o hunk escolhido no modo unificado."""
        if self.options.mode != "unified":
            return
        idx = self.hunk_box.currentIndex()
        if idx < 0:
            return
        text = self.unified.toPlainText().split("\n")
        hunk_headers = [i for i, ln in enumerate(text) if ln.startswith("@@")]
        if idx < len(hunk_headers):
            cursor = self.unified.textCursor()
            block = self.unified.document().findBlockByLineNumber(hunk_headers[idx])
            cursor.setPosition(block.position())
            self.unified.setTextCursor(cursor)
            self.unified.centerCursor()

    def _do_stage(self) -> None:
        patch = self._current_patch()
        if patch:
            self.hunk_stage.emit(patch)

    def _do_unstage(self) -> None:
        patch = self._current_patch()
        if patch:
            self.hunk_unstage.emit(patch)

    def _do_discard(self) -> None:
        patch = self._current_patch()
        if patch:
            self.hunk_discard.emit(patch)

    def refresh_palette(self) -> None:
        """Reaplica a paleta ao realce e redesenha a visão lado a lado."""
        self.highlighter.refresh_palette()
        if self.options.mode == "side":
            self._render()

    def allow_free_resize(self) -> None:
        """Zera os tamanhos mínimos para o widget poder encolher livremente."""
        for w in (self, self.stack, self.unified, self.side):
            w.setMinimumSize(0, 0)
