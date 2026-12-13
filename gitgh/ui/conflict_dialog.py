"""Diálogo de resolução de conflitos de merge — guiado, por bloco ou por arquivo.

Fluxo facilitado:
- cada bloco mostra lado a lado *nossa* × *deles* (e *base*), com as linhas que
  diferem destacadas;
- um clique em "Usar nossa / deles / ambos" aplica a escolha na hora e o
  resultado é reconstruído ao vivo;
- navegação entre conflitos (◀ ▶) com contador de progresso e avanço
  automático para o próximo pendente.
"""
from __future__ import annotations

import difflib
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QSizePolicy, QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

from ..core.conflicts import ConflictSegment, Segment, TextSegment, parse_conflicts, rebuild
from ..core.i18n import t, translate_tree
from ..core.state import AppState
from .guide_dialog import GitGuideDialog
from .theme import icon, mono_font, status_color


class ConflictDialog(QDialog):
    """Diálogo guiado para resolver conflitos de merge, bloco a bloco ou por arquivo."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Resolver conflitos de merge")
        self.resize(1140, 780)
        self._segments: list[Segment] = []
        self._choices: list[Optional[str]] = []
        self._blocks: list[dict] = []          # {box, state_lbl, group, buttons, edits}
        self._current_path: Optional[str] = None
        self._focus = 0
        self._focus_mode = False
        self._build()
        translate_tree(self)   # traduz os textos estáticos (en)
        self._reload_files()

    # ------------------------------------------------------------- montagem
    def _build(self) -> None:
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.header = QLabel()
        self.header.setWordWrap(True)
        top.addWidget(self.header, 1)
        self.help_btn = QPushButton(icon("help-contents", "help-browser"), " Como resolver")
        self.help_btn.setToolTip("Abrir o Guia do Git no tópico de conflitos")
        self.help_btn.clicked.connect(self._open_help)
        top.addWidget(self.help_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        intro = QLabel(
            "Um conflito acontece quando a mesma parte de um arquivo foi alterada "
            "dos dois lados. Em cada trecho, escolha qual versão manter. "
            "<b>Nada é definitivo até você concluir o merge com um commit</b> — e "
            "você pode cancelar tudo a qualquer momento em “Abortar merge”.")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.TextFormat.RichText)
        intro.setStyleSheet(f"color: {status_color('muted').name()};")
        root.addWidget(intro)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        # Esquerda: arquivos em conflito
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel("Arquivos em conflito:"))
        self.files = QListWidget()
        self.files.currentItemChanged.connect(self._on_file)
        lv.addWidget(self.files, 1)
        splitter.addWidget(left)

        # Direita: resolução
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)

        # Barra de navegação + progresso
        nav = QHBoxLayout()
        self.prev_btn = QPushButton(icon("go-previous", "arrow-left"), " Anterior")
        self.prev_btn.setToolTip("Ir para o conflito anterior")
        self.prev_btn.clicked.connect(lambda: self._step(-1))
        self.next_btn = QPushButton(icon("go-next", "arrow-right"), " Próximo")
        self.next_btn.setToolTip("Ir para o próximo conflito")
        self.next_btn.clicked.connect(lambda: self._step(1))
        self.focus_btn = QPushButton(icon("view-fullscreen", "zoom-in"), " Modo foco")
        self.focus_btn.setCheckable(True)
        self.focus_btn.setToolTip("Mostrar um conflito por vez, grande, navegando com ◀ ▶")
        self.focus_btn.toggled.connect(self._set_focus_mode)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.focus_btn)
        nav.addSpacing(16)
        nav.addWidget(QLabel("Em todos os trechos:"))
        self.all_ours_btn = QPushButton("Ficar com a minha")
        self.all_ours_btn.setToolTip("Usar a sua versão (a que já estava no branch) "
                                     "em todos os trechos")
        self.all_ours_btn.clicked.connect(lambda: self._choose_all("ours"))
        self.all_theirs_btn = QPushButton("Ficar com a recebida")
        self.all_theirs_btn.setToolTip("Usar a versão recebida (a que está entrando) "
                                       "em todos os trechos")
        self.all_theirs_btn.clicked.connect(lambda: self._choose_all("theirs"))
        nav.addWidget(self.all_ours_btn)
        nav.addWidget(self.all_theirs_btn)
        nav.addStretch(1)
        self.progress_lbl = QLabel()
        self.progress_lbl.setStyleSheet("font-weight: bold;")
        nav.addWidget(self.progress_lbl)
        rv.addLayout(nav)

        # Divisor vertical entre a área de blocos e o resultado — tudo resize.
        self.rsplit = QSplitter(Qt.Orientation.Vertical)
        self.rsplit.setChildrenCollapsible(True)
        self.rsplit.setHandleWidth(6)

        blocks_wrap = QWidget()
        bw = QVBoxLayout(blocks_wrap)
        bw.setContentsMargins(0, 0, 0, 0)
        bw.addWidget(QLabel("Blocos de conflito — escolha uma versão em cada um:"))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self._blocks_container = QWidget()
        self._blocks_layout = QVBoxLayout(self._blocks_container)
        self._blocks_layout.addStretch(1)
        self.scroll.setWidget(self._blocks_container)
        bw.addWidget(self.scroll, 1)
        blocks_wrap.setMinimumSize(0, 0)
        self.rsplit.addWidget(blocks_wrap)

        result_wrap = QWidget()
        rw = QVBoxLayout(result_wrap)
        rw.setContentsMargins(0, 0, 0, 0)
        rlbl = QLabel("📄 Prévia do resultado — é assim que o arquivo vai ficar "
                      "(pode editar para o ajuste final):")
        rlbl.setStyleSheet("font-weight: bold;")
        rlbl.setWordWrap(True)
        rw.addWidget(rlbl)
        self.result = QPlainTextEdit()
        self.result.setFont(mono_font())
        self.result.setMinimumSize(0, 0)
        rw.addWidget(self.result, 1)
        result_wrap.setMinimumSize(0, 0)
        self.rsplit.addWidget(result_wrap)
        self.rsplit.setSizes([460, 320])
        rv.addWidget(self.rsplit, 1)

        splitter.addWidget(right)
        splitter.setChildrenCollapsible(True)
        splitter.setHandleWidth(6)
        left.setMinimumSize(0, 0)
        right.setMinimumSize(0, 0)
        splitter.setSizes([250, 850])

        btns = QHBoxLayout()
        self.save_btn = QPushButton("Salvar e marcar resolvido")
        self.save_btn.clicked.connect(self._save)
        self.abort_btn = QPushButton("Abortar merge")
        self.abort_btn.clicked.connect(self._abort)
        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.accept)
        btns.addWidget(self.save_btn)
        btns.addStretch(1)
        btns.addWidget(self.abort_btn)
        btns.addWidget(self.close_btn)
        root.addLayout(btns)

    # ------------------------------------------------------------- arquivos
    def _reload_files(self) -> None:
        """Consulta o status do repositório e lista os arquivos em conflito."""
        if not self.state.has_repo:
            return
        git = self.state.git

        def work():
            status = git.status()
            return {"conflicted": [f.path for f in status.conflicted],
                    "merge": git.merge_in_progress(), "rebase": git.rebase_in_progress()}

        self.state.run(work, on_done=self._fill_files, busy_msg=t("Procurando conflitos…"))

    def _fill_files(self, data: dict) -> None:
        self.files.clear()
        conflicted = data["conflicted"]
        state = "merge" if data["merge"] else ("rebase" if data["rebase"] else "")
        if not conflicted:
            self.header.setText(
                f"<b style='color:{status_color('ok').name()}'>{t('Nenhum conflito pendente.')}</b>"
                + (f"  {t('Você pode concluir o merge com um commit.')}" if state else ""))
        else:
            self.header.setText(
                f"<b style='color:{status_color('warn').name()}'>{len(conflicted)} "
                f"{t('arquivo(s) em conflito.')}</b>  {t('Selecione um arquivo e resolva cada bloco.')}")
        for p in conflicted:
            self.files.addItem(QListWidgetItem("⚠  " + p))
        if conflicted:
            self.files.setCurrentRow(0)
        else:
            self._clear_blocks()
            self.result.clear()
            self._update_progress()

    @staticmethod
    def _path_of(item: QListWidgetItem) -> str:
        """Extrai o caminho do item, sem o marcador de aviso."""
        return item.text().replace("⚠  ", "", 1)

    def _on_file(self, cur: QListWidgetItem, _prev=None) -> None:
        if cur is None:
            return
        path = self._path_of(cur)
        self._current_path = path
        git = self.state.git
        self.state.run(lambda: git.read_worktree_file(path),
                       on_done=self._load_content, busy_msg=t("Lendo arquivo…"))

    def _load_content(self, content: str) -> None:
        """Interpreta os conflitos do arquivo, zera as escolhas e monta os blocos."""
        self._segments = parse_conflicts(content)
        n = sum(1 for s in self._segments if isinstance(s, ConflictSegment))
        self._choices = [None] * n
        self._focus = 0
        self._build_blocks()
        self.result.setPlainText(content)
        self._update_progress()
        if n:
            self._focus_block(0)

    # --------------------------------------------------------------- blocos
    def _clear_blocks(self) -> None:
        while self._blocks_layout.count() > 1:
            item = self._blocks_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._blocks = []

    def _build_blocks(self) -> None:
        """Cria um grupo de painéis e botões para cada conflito do arquivo."""
        self._clear_blocks()
        ci = 0
        for seg in self._segments:
            if not isinstance(seg, ConflictSegment):
                continue
            box = QGroupBox()
            bl = QVBoxLayout(box)

            panes = QSplitter(Qt.Orientation.Horizontal)
            panes.setChildrenCollapsible(True)
            panes.setHandleWidth(6)
            ours_edit = self._pane_edit(seg.ours)
            theirs_edit = self._pane_edit(seg.theirs)
            edits = [ours_edit, theirs_edit]
            panes.addWidget(self._wrap_pane(
                f"{t('A sua versão')}  ·  {seg.ours_label}",
                t("o que já estava no seu branch"),
                status_color("error"), ours_edit))
            panes.addWidget(self._wrap_pane(
                f"{t('A versão recebida')}  ·  {seg.theirs_label or t('entrando')}",
                t("o que está sendo trazido pelo merge"),
                status_color("ok"), theirs_edit))
            if seg.base:  # base vazia (ex.: add/add) não vira painel
                base_edit = self._pane_edit(seg.base)
                edits.append(base_edit)
                panes.addWidget(self._wrap_pane(
                    t("Versão original"),
                    t("como era antes das duas mudanças"),
                    status_color("muted"), base_edit))
            self._highlight_diff(ours_edit, theirs_edit, seg.ours, seg.theirs)
            bl.addWidget(panes, 1)

            actions = QHBoxLayout()
            group = QButtonGroup(box)
            group.setExclusive(True)
            buttons: dict[str, QPushButton] = {}
            options = [
                ("ours", "Ficar com a minha", "Mantém a sua versão deste trecho."),
                ("theirs", "Ficar com a recebida", "Mantém a versão que está entrando."),
                ("both", "Juntar as duas", "Mantém as duas, a sua primeiro e a recebida em seguida."),
                ("both_rev", "Juntar (recebida primeiro)",
                 "Mantém as duas, a recebida primeiro e a sua em seguida."),
            ]
            if seg.base:
                options.append(("base", "Usar a original",
                                "Descarta as duas mudanças e volta ao texto original."))
            for value, label, tip in options:
                btn = QPushButton(t(label))
                btn.setCheckable(True)
                btn.setToolTip(t(tip))
                btn.clicked.connect(lambda _c=False, idx=ci, v=value: self._set_choice(idx, v))
                group.addButton(btn)
                buttons[value] = btn
                actions.addWidget(btn)
            actions.addStretch(1)
            state_lbl = QLabel()
            actions.addWidget(state_lbl)
            bl.addLayout(actions)

            self._blocks.append({"box": box, "state": state_lbl, "group": group,
                                 "buttons": buttons, "edits": edits})
            self._blocks_layout.insertWidget(self._blocks_layout.count() - 1, box)
            self._set_state_label(ci)
            ci += 1
        self._apply_focus_visibility()
        if ci == 0:
            lbl = QLabel(t("Sem marcadores de conflito neste arquivo "
                           "(talvez já resolvido manualmente). Você pode salvar assim mesmo."))
            lbl.setWordWrap(True)
            self._blocks_layout.insertWidget(0, lbl)

    def _pane_edit(self, text: str) -> QPlainTextEdit:
        """Cria um painel somente leitura com altura ajustada ao conteúdo."""
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setFont(mono_font())
        edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        edit.setPlainText(text)
        edit.setMinimumWidth(0)
        # Altura = conteúdo inteiro (até ~40 linhas), sem barra vertical própria:
        # assim a rolagem é só a da área externa, não aninhada e difícil.
        lines = max(1, text.count("\n") + (0 if text.endswith("\n") else 1))
        line_h = edit.fontMetrics().lineSpacing()
        visible = min(lines, 40)
        h = line_h * visible + 12 + edit.horizontalScrollBar().sizeHint().height()
        edit._fit_h = h          # usado para restaurar ao sair do modo foco
        edit._fit_lines = lines
        edit.setFixedHeight(h)
        if lines <= 40:
            edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return edit

    def _wrap_pane(self, title: str, subtitle: str, color, edit: QPlainTextEdit) -> QWidget:
        w = QWidget()
        w.setMinimumSize(0, 0)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(1)
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color: {color.name()}; font-weight: bold;")
        v.addWidget(lbl)
        sub = QLabel(subtitle)
        sub.setStyleSheet(f"color: {status_color('muted').name()}; font-size: 11px;")
        v.addWidget(sub)
        v.addWidget(edit)
        return w

    def _highlight_diff(self, ours_edit: QPlainTextEdit, theirs_edit: QPlainTextEdit,
                        ours: str, theirs: str) -> None:
        """Destaca as linhas que diferem entre as duas versões."""
        a = ours.splitlines()
        b = theirs.splitlines()
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        a_chg: set[int] = set()
        b_chg: set[int] = set()
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != "equal":
                a_chg.update(range(i1, i2))
                b_chg.update(range(j1, j2))
        del_bg = QColor(status_color("error")); del_bg.setAlpha(48)
        add_bg = QColor(status_color("ok")); add_bg.setAlpha(48)
        self._apply_line_bg(ours_edit, a_chg, del_bg)
        self._apply_line_bg(theirs_edit, b_chg, add_bg)

    @staticmethod
    def _apply_line_bg(edit: QPlainTextEdit, lines: set[int], color: QColor) -> None:
        sels = []
        doc = edit.document()
        for ln in lines:
            block = doc.findBlockByNumber(ln)
            if not block.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(color)
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = QTextCursor(block)
            sels.append(sel)
        edit.setExtraSelections(sels)

    # -------------------------------------------------------------- escolhas
    _LABELS = {"ours": "a sua", "theirs": "a recebida", "both": "as duas",
               "both_rev": "as duas", "base": "a original"}

    def _set_state_label(self, idx: int) -> None:
        blk = self._blocks[idx]
        choice = self._choices[idx]
        if choice:
            blk["state"].setText(f"✓ {t('resolvido:')} {t(self._LABELS.get(choice, choice))}")
            blk["state"].setStyleSheet(f"color: {status_color('ok').name()}; font-weight: bold;")
        else:
            blk["state"].setText(f"⚠ {t('pendente')}")
            blk["state"].setStyleSheet(f"color: {status_color('warn').name()}; font-weight: bold;")

    def _set_choice(self, idx: int, value: str, advance: bool = True) -> None:
        """Aplica a escolha do bloco e, por padrão, avança ao próximo pendente."""
        if idx >= len(self._choices):
            return
        self._choices[idx] = value
        btn = self._blocks[idx]["buttons"].get(value)
        if btn and not btn.isChecked():
            btn.setChecked(True)
        self._set_state_label(idx)
        self._regenerate()
        self._update_progress()
        if advance:
            nxt = self._next_pending(idx)
            if nxt is not None:
                self._focus_block(nxt)

    def _choose_all(self, value: str) -> None:
        for i in range(len(self._choices)):
            self._choices[i] = value
            btn = self._blocks[i]["buttons"].get(value)
            if btn:
                btn.setChecked(True)
            self._set_state_label(i)
        self._regenerate()
        self._update_progress()

    def _regenerate(self) -> None:
        self.result.setPlainText(rebuild(self._segments, self._choices))

    # ------------------------------------------------------------ navegação
    def _next_pending(self, after: int) -> Optional[int]:
        """Devolve o próximo bloco sem escolha, em ciclo, ou None."""
        n = len(self._choices)
        for off in range(1, n + 1):
            i = (after + off) % n
            if self._choices[i] is None:
                return i
        return None

    def _step(self, delta: int) -> None:
        if not self._blocks:
            return
        self._focus_block((self._focus + delta) % len(self._blocks))

    def _focus_block(self, idx: int) -> None:
        if not (0 <= idx < len(self._blocks)):
            return
        self._focus = idx
        for i, blk in enumerate(self._blocks):
            cur = i == idx
            blk["box"].setTitle(("▶ " if cur else "") + f"{t('Conflito')} {i + 1}")
        if self._focus_mode:
            self._apply_focus_visibility()
        else:
            self.scroll.ensureWidgetVisible(self._blocks[idx]["box"], 0, 40)

    # --------------------------------------------------------------- modo foco
    def _set_focus_mode(self, on: bool) -> None:
        self._focus_mode = on
        for blk in self._blocks:
            self._size_panes(blk, expand=on)
        self._apply_focus_visibility()
        if on and self._blocks:
            self.scroll.ensureWidgetVisible(self._blocks[self._focus]["box"], 0, 0)

    def _size_panes(self, blk: dict, expand: bool) -> None:
        for e in blk.get("edits", []):
            if expand:
                e.setMinimumHeight(240)
                e.setMaximumHeight(16777215)
                e.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                e.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            else:
                e.setMinimumHeight(0)
                e.setFixedHeight(getattr(e, "_fit_h", 90))
                pol = (Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                       if getattr(e, "_fit_lines", 1) <= 40
                       else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                e.setVerticalScrollBarPolicy(pol)

    def _apply_focus_visibility(self) -> None:
        """No modo foco, deixa visível só o bloco atual; fora dele, mostra todos."""
        n = self._blocks_layout.count()          # inclui o stretch final
        for i, blk in enumerate(self._blocks):
            blk["box"].setVisible((not self._focus_mode) or (i == self._focus))
        if self._focus_mode and self._blocks:
            li = self._blocks_layout.indexOf(self._blocks[self._focus]["box"])
            for i in range(n):
                self._blocks_layout.setStretch(i, 1 if i == li else 0)
        else:
            for i in range(n):
                self._blocks_layout.setStretch(i, 1 if i == n - 1 else 0)

    def _update_progress(self) -> None:
        """Atualiza o contador de resolvidos e o estado dos botões de navegação."""
        total = len(self._choices)
        done = sum(1 for c in self._choices if c is not None)
        pend = total - done
        if total == 0:
            self.progress_lbl.setText(t("Sem blocos de conflito"))
            color = status_color("muted")
        elif pend == 0:
            self.progress_lbl.setText(f"✓ {done}/{total} {t('resolvidos')}")
            color = status_color("ok")
        else:
            self.progress_lbl.setText(f"{done}/{total} {t('resolvidos')} · {pend} {t('pendente(s)')}")
            color = status_color("warn")
        self.progress_lbl.setStyleSheet(f"color: {color.name()}; font-weight: bold;")
        has_nav = total > 1
        self.prev_btn.setEnabled(has_nav)
        self.next_btn.setEnabled(has_nav)
        self.save_btn.setText(t("Salvar e marcar resolvido")
                              + (f"  ({pend} {t('pendente(s)')})" if pend else ""))

    # --------------------------------------------------------------- salvar
    def _save(self) -> None:
        """Grava a resolução, prepara o arquivo e recarrega a lista de conflitos."""
        if not self._current_path:
            return
        content = self.result.toPlainText()
        if "<<<<<<<" in content or ">>>>>>>" in content:
            ret = QMessageBox.warning(
                self, t("Marcadores restantes"),
                t("O resultado ainda contém marcadores de conflito (<<<<<<< / >>>>>>>).\n"
                  "Isso normalmente significa que há blocos sem escolha. Salvar mesmo assim?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                return
        git = self.state.git
        path = self._current_path

        def work():
            git.write_worktree_file(path, content)
            git.stage([path])
            return True

        def done(_r):
            self.state.status_message.emit(f"{path} {t('resolvido e preparado.')}", 4000)
            self.state.refresh_requested.emit()
            self._reload_files()

        self.state.run(work, on_done=done, busy_msg=t("Salvando resolução…"))

    def _open_help(self) -> None:
        dlg = GitGuideDialog(self.state, self)
        dlg.show_topic("conflitos")
        dlg.show()

    def _abort(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(t("Abortar merge"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(t("Cancelar este merge e voltar ao estado anterior?"))
        box.setInformativeText(t(
            "O que acontece:\n"
            "• Os arquivos voltam exatamente como estavam ANTES de iniciar o merge.\n"
            "• Seus commits e seu histórico são preservados — nada deles é perdido.\n"
            "• Apenas as mudanças que este merge tentava trazer (e que ainda não "
            "viraram commit) são descartadas.\n\n"
            "Depois, se quiser, você pode tentar o merge de novo."))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText(t("Abortar merge"))
        box.button(QMessageBox.StandardButton.No).setText(t("Continuar resolvendo"))
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        git = self.state.git

        def done(_r):
            self.state.status_message.emit(t("Merge abortado."), 4000)
            self.state.refresh_requested.emit()
            self.accept()

        self.state.run(git.merge_abort, on_done=done,
                       on_error=lambda m, e: QMessageBox.warning(self, t("Abortar"), m),
                       busy_msg=t("Abortando merge…"))
