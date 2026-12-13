"""Painel de histórico: lista de commits, detalhes e diff por commit."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.models import Commit
from ..core.state import AppState
from .diff_view import DiffView
from .theme import icon, setup_resizable_columns, status_color


class HistoryPanel(QWidget):
    """Painel de histórico: lista de commits, detalhes e diff por commit."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._commits: list[Commit] = []
        self._unpushed: set[str] = set()
        self._current: Optional[Commit] = None
        self._build()
        self.state.repo_opened.connect(lambda _p: self.reload())
        self.state.repo_closed.connect(self._clear)
        self.state.refresh_requested.connect(self.reload)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Commits:"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(20, 100000)
        self.count_spin.setValue(200)
        self.count_spin.setSingleStep(100)
        bar.addWidget(self.count_spin)
        self.all_chk = QCheckBox("Todas as branches")
        self.all_chk.setChecked(True)
        self.all_chk.toggled.connect(self.reload)
        bar.addWidget(self.all_chk)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtrar por mensagem, autor ou hash…")
        self.search.textChanged.connect(self._apply_filter)
        bar.addWidget(self.search, 1)
        self.layout_btn = QPushButton()
        self.layout_btn.setToolTip("Alternar disposição: lista acima/abaixo ou lado a lado")
        self.layout_btn.clicked.connect(self._toggle_layout)
        bar.addWidget(self.layout_btn)
        self.reload_btn = QPushButton("Atualizar")
        self.reload_btn.clicked.connect(self.reload)
        bar.addWidget(self.reload_btn)
        root.addLayout(bar)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        splitter = self.splitter
        root.addWidget(splitter, 1)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Hash", "Mensagem", "Autor", "Data"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.itemSelectionChanged.connect(self._on_select)
        # Colunas redimensionáveis (Mensagem preenche o resto).
        setup_resizable_columns(self.table, stretch_col=1,
                                widths=[92, 0, 150, 150])
        hh = self.table.horizontalHeader()
        hh.setSortIndicatorShown(True)
        hh.setSectionsClickable(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3, Qt.SortOrder.DescendingOrder)  # mais recentes no topo
        splitter.addWidget(self.table)

        self.bottom = QWidget()
        bv = QVBoxLayout(self.bottom)
        bv.setContentsMargins(0, 0, 0, 0)
        # Divisor interno: a caixa do commit (detalhes) e o diff resize entre si.
        self.bottom_split = QSplitter(Qt.Orientation.Vertical)
        self.bottom_split.setChildrenCollapsible(True)
        self.bottom_split.setHandleWidth(6)
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(False)
        self.details.setMinimumSize(0, 0)
        self.bottom_split.addWidget(self.details)
        self.diff = DiffView()
        self.diff.set_hunk_context("none")
        self.diff.options_changed.connect(self._show_current)
        self.diff.allow_free_resize()
        self.bottom_split.addWidget(self.diff)
        self.bottom_split.setSizes([150, 460])
        bv.addWidget(self.bottom_split)
        splitter.addWidget(self.bottom)

        # Resize livre: zera os mínimos e permite colapsar cada lado.
        splitter.setChildrenCollapsible(True)
        splitter.setHandleWidth(6)
        for w in (self.table, self.bottom, self.details):
            w.setMinimumSize(0, 0)
        self._apply_layout(Qt.Orientation.Vertical)

    def _toggle_layout(self) -> None:
        new = (Qt.Orientation.Horizontal
               if self.splitter.orientation() == Qt.Orientation.Vertical
               else Qt.Orientation.Vertical)
        self._apply_layout(new)

    def _apply_layout(self, orientation) -> None:
        self.splitter.setOrientation(orientation)
        if orientation == Qt.Orientation.Horizontal:
            # Lista à esquerda, detalhes/diff à direita.
            self.splitter.setSizes([460, 760])
            self.layout_btn.setIcon(icon("view-split-top-bottom", "view-split-left-right"))
            self.layout_btn.setText("Empilhar")
        else:
            # Lista acima, detalhes/diff abaixo.
            self.splitter.setSizes([320, 520])
            self.layout_btn.setIcon(icon("view-split-left-right", "view-split-top-bottom"))
            self.layout_btn.setText("Lado a lado")

    def _clear(self) -> None:
        self.table.setRowCount(0)
        self.details.clear()
        self.diff.clear()
        self._commits = []

    def reload(self) -> None:
        """Recarrega a lista de commits e os hashes ainda não enviados."""
        if not self.state.has_repo:
            return
        git = self.state.git
        count = self.count_spin.value()
        all_b = self.all_chk.isChecked()

        def work():
            commits = git.log(max_count=count, all_branches=all_b)
            unpushed = git.unpushed_shas("--branches" if all_b else "HEAD")
            return commits, unpushed

        self.state.run(work, on_done=self._populate, busy_msg="Carregando histórico…")

    def _populate(self, data) -> None:
        self._commits, self._unpushed = data
        self._apply_filter()

    def _apply_filter(self) -> None:
        """Repopula a tabela aplicando o filtro por mensagem, autor ou hash."""
        term = self.search.text().strip().lower()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for c in self._commits:
            if term and term not in c.subject.lower() and term not in c.author.lower() \
                    and term not in c.sha.lower():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            local = c.sha in self._unpushed
            hash_item = QTableWidgetItem(("↑ " if local else "") + c.short)
            hash_item.setForeground(QBrush(status_color("warn" if local else "accent")))
            if local:
                hash_item.setToolTip("Local — ainda não enviado ao remoto")
            hash_item.setData(Qt.ItemDataRole.UserRole, c)
            self.table.setItem(row, 0, hash_item)
            subject = c.subject
            if c.ref_list:
                subject = "⟦ " + ", ".join(c.ref_list) + " ⟧  " + subject
            msg_item = QTableWidgetItem(subject)
            if c.ref_list:
                msg_item.setForeground(QBrush(status_color("warn")))
            self.table.setItem(row, 1, msg_item)
            self.table.setItem(row, 2, QTableWidgetItem(c.author))
            self.table.setItem(row, 3, QTableWidgetItem(c.commit_date))
        self.table.setSortingEnabled(True)
        if self.table.rowCount():
            self.table.selectRow(0)

    def _selected_commit(self) -> Optional[Commit]:
        items = self.table.selectedItems()
        if not items:
            return None
        return self.table.item(items[0].row(), 0).data(Qt.ItemDataRole.UserRole)

    def _on_select(self) -> None:
        self._current = self._selected_commit()
        self._show_current()

    def _show_current(self) -> None:
        """Renderiza os detalhes do commit selecionado e carrega seu diff."""
        c = self._current
        if not c:
            self.details.clear()
            self.diff.clear()
            return
        parents = " ".join(p[:9] for p in c.parents) or "(raiz)"
        accent = status_color("accent").name()
        muted = status_color("muted").name()
        refs = ""
        if c.ref_list:
            refs = "<br><b>Refs:</b> " + self._esc(", ".join(c.ref_list))
        body = self._esc(c.body.strip()).replace("\n", "<br>")
        self.details.setHtml(
            f"<b style='color:{accent}'>{self._esc(c.sha)}</b> &nbsp; "
            f"<span style='color:{muted}'>pais: {self._esc(parents)}</span><br>"
            f"<b>{self._esc(c.subject)}</b><br>"
            f"<span style='color:{muted}'>{self._esc(c.author)} &lt;{self._esc(c.author_email)}&gt; "
            f"· {c.author_date}</span>{refs}"
            + (f"<br><br>{body}" if body else ""))
        git = self.state.git
        opts = self.diff.options
        sha = c.sha

        def work() -> str:
            return git.show(sha, ignore_ws=opts.ignore_ws, context=opts.context)

        self.state.run(work, on_done=lambda t: self.diff.render_diff(t, title=sha),
                       busy_msg="Carregando commit…")

    @staticmethod
    def _esc(s: str) -> str:
        import html
        return html.escape(s)

    # ------------------------------------------------------------ menu/ações
    def _menu(self, pos) -> None:
        c = self._selected_commit()
        if not c:
            return
        menu = QMenu(self)
        act_checkout = QAction("Checkout deste commit", self)
        act_checkout.triggered.connect(lambda: self._checkout(c))
        act_branch = QAction("Criar branch aqui…", self)
        act_branch.triggered.connect(lambda: self._branch_here(c))
        act_tag = QAction("Criar tag aqui…", self)
        act_tag.triggered.connect(lambda: self._tag_here(c))
        act_cherry = QAction("Cherry-pick", self)
        act_cherry.triggered.connect(lambda: self._cherry(c))
        act_revert = QAction("Reverter", self)
        act_revert.triggered.connect(lambda: self._revert(c))
        menu.addActions([act_checkout, act_branch, act_tag])
        menu.addSeparator()
        menu.addActions([act_cherry, act_revert])
        menu.addSeparator()
        reset_menu = menu.addMenu("Reset para aqui")
        for mode in ("soft", "mixed", "hard"):
            a = QAction(f"--{mode}", self)
            a.triggered.connect(lambda _c=False, m=mode: self._reset(c, m))
            reset_menu.addAction(a)
        menu.addSeparator()
        act_copy = QAction("Copiar hash", self)
        act_copy.triggered.connect(lambda: self._copy(c.sha))
        menu.addAction(act_copy)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _checkout(self, c: Commit) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.checkout(c.sha),
                                success_msg=f"HEAD em {c.short} (detached).",
                                busy_msg="Checkout…")

    def _branch_here(self, c: Commit) -> None:
        name, ok = QInputDialog.getText(self, "Nova branch", "Nome da branch:")
        if ok and name.strip():
            git = self.state.git
            self.state.run_mutation(lambda: git.create_branch(name.strip(), start=c.sha),
                                    success_msg=f"Branch {name} criada.", busy_msg="Criando branch…")

    def _tag_here(self, c: Commit) -> None:
        name, ok = QInputDialog.getText(self, "Nova tag", "Nome da tag:")
        if ok and name.strip():
            git = self.state.git
            self.state.run_mutation(lambda: git.tag_create(name.strip(), rev=c.sha),
                                    success_msg=f"Tag {name} criada.", busy_msg="Criando tag…")

    def _cherry(self, c: Commit) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.cherry_pick(c.sha),
                                success_msg="Cherry-pick aplicado.", busy_msg="Cherry-pick…")

    def _revert(self, c: Commit) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.revert(c.sha),
                                success_msg="Commit revertido.", busy_msg="Revertendo…")

    def _reset(self, c: Commit, mode: str) -> None:
        warn = " ATENÇÃO: --hard descarta alterações locais!" if mode == "hard" else ""
        ret = QMessageBox.warning(
            self, "Reset", f"Reset --{mode} para {c.short}?{warn}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.reset(c.sha, mode=mode),
                                success_msg=f"Reset --{mode} concluído.", busy_msg="Resetando…")

    def _copy(self, text: str) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        self.state.status_message.emit("Hash copiado.", 2000)
