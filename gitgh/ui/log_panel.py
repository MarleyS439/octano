"""Painel de registro: todos os comandos executados na sessão, com detalhes."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QHBoxLayout, QHeaderView,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core.runner import CommandResult
from ..core.state import AppState
from .theme import mono_font, setup_resizable_columns, status_color
from .widgets import LinkedTextOutput


class _SortItem(QTableWidgetItem):
    """Item de tabela que ordena por uma chave (numérica ou textual) própria."""

    def __init__(self, text: str, key=None) -> None:
        super().__init__(text)
        self._key = text if key is None else key

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _SortItem):
            try:
                return self._key < other._key
            except TypeError:
                return str(self._key) < str(other._key)
        return super().__lt__(other)


class LogPanel(QWidget):
    """Registro da sessão: comandos executados, filtro, detalhes e exportação."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._build()
        self.state.session_log.entry_added.connect(self._on_entry)
        # Reexibe o que já foi registrado antes do painel existir.
        for r in self.state.session_log.entries:
            self._append_row(r)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)

        bar = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por comando…")
        self.filter.textChanged.connect(self._rebuild)
        bar.addWidget(self.filter, 1)
        self.fail_only = QCheckBox("Apenas falhas")
        self.fail_only.toggled.connect(self._rebuild)
        bar.addWidget(self.fail_only)
        self.export_btn = QPushButton("Exportar…")
        self.export_btn.clicked.connect(self._export)
        self.openfile_btn = QPushButton("Abrir log da sessão")
        self.openfile_btn.clicked.connect(self._open_file)
        self.clear_btn = QPushButton("Limpar")
        self.clear_btn.clicked.connect(self._clear)
        for b in (self.export_btn, self.openfile_btn, self.clear_btn):
            bar.addWidget(b)
        root.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Hora", "Dur (s)", "Saída", "Comando", "Diretório"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._on_select)
        # Colunas redimensionáveis (Comando preenche o resto).
        setup_resizable_columns(self.table, stretch_col=3,
                                widths=[90, 70, 80, 0, 220])
        hh = self.table.horizontalHeader()
        hh.setSortIndicatorShown(True)
        hh.setSectionsClickable(True)
        self.table.setSortingEnabled(True)
        self.table.sortItems(0, Qt.SortOrder.AscendingOrder)
        splitter.addWidget(self.table)

        self.detail = LinkedTextOutput()  # URLs clicáveis (Ctrl+clique)
        self.detail.setFont(mono_font())
        splitter.addWidget(self.detail)
        splitter.setSizes([360, 220])
        root.addWidget(splitter, 1)

    # --------------------------------------------------------------- dados
    def _passes(self, r: CommandResult) -> bool:
        if self.fail_only.isChecked() and r.ok:
            return False
        term = self.filter.text().strip().lower()
        if term and term not in r.display.lower():
            return False
        return True

    def _on_entry(self, r: CommandResult) -> None:
        if self._passes(r):
            self._append_row(r)

    def _insert(self, r: CommandResult) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        time_item = _SortItem(r.started_at.strftime("%H:%M:%S"), r.started_at.timestamp())
        time_item.setData(Qt.ItemDataRole.UserRole, r)
        self.table.setItem(row, 0, time_item)
        self.table.setItem(row, 1, _SortItem(f"{r.duration:.2f}", r.duration))
        code = "ok" if r.ok else str(r.returncode)
        code_item = _SortItem(code, 0 if r.ok else (r.returncode or 0))
        code_item.setForeground(QBrush(status_color("ok" if r.ok else "error")))
        self.table.setItem(row, 2, code_item)
        cmd_item = _SortItem(r.display)
        if not r.ok:
            cmd_item.setForeground(QBrush(status_color("error")))
        self.table.setItem(row, 3, cmd_item)
        self.table.setItem(row, 4, _SortItem(r.cwd))

    def _chronological(self) -> bool:
        """Indica se a tabela está ordenada por hora crescente (mais antigos no topo)."""
        hh = self.table.horizontalHeader()
        return (hh.sortIndicatorSection() == 0
                and hh.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder)

    def _append_row(self, r: CommandResult) -> None:
        self.table.setSortingEnabled(False)
        self._insert(r)
        self.table.setSortingEnabled(True)
        if self._chronological():
            self.table.scrollToBottom()

    def _rebuild(self) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for r in self.state.session_log.entries:
            if self._passes(r):
                self._insert(r)
        self.table.setSortingEnabled(True)

    def _on_select(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        r: CommandResult = self.table.item(items[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        if not r:
            return
        header = (f"$ {r.display}\n"
                  f"# diretório: {r.cwd}\n"
                  f"# início: {r.started_at:%Y-%m-%d %H:%M:%S} · "
                  f"duração: {r.duration:.2f}s · saída: {r.returncode}\n")
        parts = [header]
        if r.error:
            parts.append(f"\n[erro] {r.error}")
        if r.stdout:
            parts.append("\n--- stdout ---\n" + r.stdout.rstrip("\n"))
        if r.stderr:
            parts.append("\n--- stderr ---\n" + r.stderr.rstrip("\n"))
        self.detail.setPlainText("\n".join(parts))

    def _clear(self) -> None:
        self.state.session_log.clear()
        self.table.setRowCount(0)
        self.detail.clear()

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exportar registro", "sessao-git.log",
                                              "Arquivos de log (*.log *.txt)")
        if not path:
            return
        try:
            self.state.session_log.export(path)
            self.state.status_message.emit(f"Registro exportado para {path}", 4000)
        except OSError as exc:
            QMessageBox.warning(self, "Exportar", f"Falha ao exportar: {exc}")

    def _open_file(self) -> None:
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.state.session_log.log_path))
