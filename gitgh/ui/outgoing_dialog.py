"""Diálogo "O que será enviado": commits ainda não enviados + diff por commit.

Mostra exatamente o que um ``push`` enviaria (commits alcançáveis pela ref e
ausentes de todos os remotos) e, ao selecionar um commit, exibe suas alterações.
Opcionalmente oferece um botão para enviar na hora.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QLabel, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core.i18n import t, translate_tree
from ..core.models import Commit
from ..core.state import AppState
from .diff_view import DiffView
from .theme import setup_resizable_columns, status_color

_ROLE = Qt.ItemDataRole.UserRole


class OutgoingDialog(QDialog):
    """Mostra os commits que um ``push`` enviaria e o diff de cada um."""

    def __init__(self, state: AppState, ref: str = "HEAD", label: str = "",
                 push_cb: Optional[Callable[[], None]] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._ref = ref
        self._label = label or ref
        self._push_cb = push_cb
        self._commits: list[Commit] = []
        self.push_btn: Optional[QPushButton] = None
        self.setWindowTitle("O que será enviado")
        self.resize(920, 660)
        self._build()
        translate_tree(self)
        self._load()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        self.header = QLabel("…")
        self.header.setWordWrap(True)
        root.addWidget(self.header)

        split = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Hash", "Mensagem", "Autor", "Data"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        setup_resizable_columns(self.table, stretch_col=1, widths=[92, 0, 150, 150])
        self.table.itemSelectionChanged.connect(self._show_current)
        split.addWidget(self.table)

        self.diff = DiffView()
        self.diff.set_hunk_context("none")
        self.diff.options_changed.connect(self._show_current)
        self.diff.allow_free_resize()
        split.addWidget(self.diff)
        split.setSizes([240, 400])
        root.addWidget(split, 1)

        btns = QHBoxLayout()
        self.reload_btn = QPushButton("Recarregar")
        self.reload_btn.clicked.connect(self._load)
        btns.addWidget(self.reload_btn)
        btns.addStretch(1)
        if self._push_cb is not None:
            self.push_btn = QPushButton("Enviar agora (push)")
            self.push_btn.clicked.connect(self._do_push)
            btns.addWidget(self.push_btn)
        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.accept)
        btns.addWidget(self.close_btn)
        root.addLayout(btns)

    def _load(self) -> None:
        """Busca os commits ainda não enviados ao remoto."""
        git = self.state.git
        self.state.run(lambda: git.unpushed(self._ref), on_done=self._fill,
                       busy_msg="Verificando o que será enviado…")

    def _fill(self, commits: list[Commit]) -> None:
        """Preenche o cabeçalho e a tabela com os commits recebidos."""
        self._commits = commits or []
        n = len(self._commits)
        if n == 0:
            self.header.setText(t("Nada a enviar: tudo já está no remoto."))
            if self.push_btn is not None:
                self.push_btn.setEnabled(False)
        else:
            self.header.setText(
                f"{n} {t('commit(s) serão enviados')} ({self._label}). "
                + t("Selecione um commit para ver as alterações."))
            if self.push_btn is not None:
                self.push_btn.setEnabled(True)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for c in self._commits:
            row = self.table.rowCount()
            self.table.insertRow(row)
            it = QTableWidgetItem(c.short)
            it.setForeground(QBrush(status_color("accent")))
            it.setData(_ROLE, c)
            self.table.setItem(row, 0, it)
            self.table.setItem(row, 1, QTableWidgetItem(c.subject))
            self.table.setItem(row, 2, QTableWidgetItem(c.author))
            self.table.setItem(row, 3, QTableWidgetItem(c.commit_date))
        self.table.setSortingEnabled(True)
        if self.table.rowCount():
            self.table.selectRow(0)
        else:
            self.diff.clear()

    def _selected(self) -> Optional[Commit]:
        """Devolve o commit selecionado, ou ``None`` se não houver."""
        items = self.table.selectedItems()
        if not items:
            return None
        return self.table.item(items[0].row(), 0).data(_ROLE)

    def _show_current(self) -> None:
        """Carrega e exibe o diff do commit selecionado."""
        c = self._selected()
        if not c:
            self.diff.clear()
            return
        git = self.state.git
        opts = self.diff.options
        sha = c.sha
        self.state.run(
            lambda: git.show(sha, ignore_ws=opts.ignore_ws, context=opts.context),
            on_done=lambda text: self.diff.render_diff(text, title=sha),
            busy_msg="Carregando commit…")

    def _do_push(self) -> None:
        """Aciona o callback de push e fecha o diálogo."""
        if self._push_cb is not None:
            self._push_cb()
        self.accept()
