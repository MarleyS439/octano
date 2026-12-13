"""Navegador de repositórios do GitHub: listar, abrir na web e clonar."""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QBrush, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from ..core.i18n import t, translate_tree
from ..core.state import AppState
from .theme import icon, open_url, setup_resizable_columns, status_color

_ROLE = Qt.ItemDataRole.UserRole


class RepoBrowserDialog(QDialog):
    """Lista os repositórios da conta, com filtro, abertura na web e clone."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Meus repositórios (GitHub)")
        self.resize(900, 620)
        self._repos: list[dict] = []
        self._build()
        translate_tree(self)
        self._load()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        self.header = QLabel("Repositórios da sua conta do GitHub.")
        self.header.setWordWrap(True)
        root.addWidget(self.header)

        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtrar por nome ou descrição…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)
        bar.addWidget(self.search, 1)
        self.reload_btn = QPushButton(icon("view-refresh"), "Recarregar")
        self.reload_btn.clicked.connect(self._load)
        bar.addWidget(self.reload_btn)
        root.addLayout(bar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Repositório", "Visibilidade",
                                              "Linguagem", "Último push"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(lambda *_: self._clone())
        # Colunas redimensionáveis (Repositório preenche o resto).
        setup_resizable_columns(self.table, stretch_col=0,
                                widths=[0, 110, 120, 110])
        self.table.itemSelectionChanged.connect(self._on_select)
        root.addWidget(self.table, 1)

        self.desc = QLabel("")
        self.desc.setWordWrap(True)
        self.desc.setStyleSheet(f"color: {status_color('muted').name()};")
        root.addWidget(self.desc)

        btns = QHBoxLayout()
        self.clone_btn = QPushButton(icon("folder-download", "download"), "Clonar…")
        self.clone_btn.clicked.connect(self._clone)
        self.web_btn = QPushButton(icon("internet-web-browser", "applications-internet"),
                                   "Abrir no navegador")
        self.web_btn.clicked.connect(self._open_web)
        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.accept)
        btns.addWidget(self.clone_btn)
        btns.addWidget(self.web_btn)
        btns.addStretch(1)
        btns.addWidget(self.close_btn)
        root.addLayout(btns)
        self._set_actions_enabled(False)

    # ------------------------------------------------------------- carregar
    def _load(self) -> None:
        """Carrega a lista de repositórios em segundo plano."""
        if not self.state.gh.installed():
            self.header.setText(t("O GitHub CLI (gh) não está instalado."))
            return
        self.header.setText(t("Carregando repositórios…"))
        self.state.run(lambda: self.state.gh.repo_list(limit=200),
                       on_done=self._fill, busy_msg=t("Listando repositórios…"))

    def _fill(self, repos: list[dict]) -> None:
        """Preenche a tabela com os repositórios devolvidos pelo ``gh``."""
        self._repos = repos or []
        if not self._repos:
            self.header.setText(t("Nenhum repositório encontrado (verifique a autenticação "
                                  "em Conta → Configurar token do GitHub…)."))
        else:
            self.header.setText(f"{len(self._repos)} "
                                + t("repositório(s) na sua conta. "
                                    "Dê um duplo clique ou use “Clonar…”."))
        self._apply_filter()

    def _apply_filter(self) -> None:
        """Recria as linhas da tabela conforme o texto do filtro."""
        term = self.search.text().strip().lower()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for r in self._repos:
            name = r.get("nameWithOwner", r.get("name", ""))
            desc = r.get("description") or ""
            if term and term not in name.lower() and term not in desc.lower():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            it = QTableWidgetItem(name)
            it.setData(_ROLE, r)
            if r.get("isArchived"):
                it.setForeground(QBrush(status_color("muted")))
            self.table.setItem(row, 0, it)
            vis = t("privado") if r.get("isPrivate") else t("público")
            if r.get("isFork"):
                vis += " · " + t("fork")
            self.table.setItem(row, 1, QTableWidgetItem(vis))
            lang = (r.get("primaryLanguage") or {}).get("name", "") if r.get("primaryLanguage") else ""
            self.table.setItem(row, 2, QTableWidgetItem(lang))
            self.table.setItem(row, 3, QTableWidgetItem((r.get("pushedAt") or "")[:10]))
        self.table.setSortingEnabled(True)
        if self.table.rowCount():
            self.table.selectRow(0)
        else:
            self._set_actions_enabled(False)

    # --------------------------------------------------------------- ações
    def _selected(self) -> Optional[dict]:
        """Devolve o repositório selecionado, ou ``None`` se não houver."""
        items = self.table.selectedItems()
        if not items:
            return None
        return self.table.item(items[0].row(), 0).data(_ROLE)

    def _on_select(self) -> None:
        """Atualiza a descrição e habilita as ações para a seleção atual."""
        r = self._selected()
        self._set_actions_enabled(r is not None)
        self.desc.setText((r.get("description") or t("(sem descrição)")) if r else "")

    def _set_actions_enabled(self, on: bool) -> None:
        self.clone_btn.setEnabled(on)
        self.web_btn.setEnabled(on)

    def _open_web(self) -> None:
        r = self._selected()
        if r:
            open_url(r.get("url") or "")

    def _clone(self) -> None:
        """Pede a pasta de destino e clona o repositório selecionado."""
        r = self._selected()
        if not r:
            return
        name_wo = r.get("nameWithOwner") or r.get("name")
        repo_name = r.get("name") or name_wo.split("/")[-1]
        parent = QFileDialog.getExistingDirectory(
            self, f"{t('Escolha a pasta onde clonar')} “{repo_name}”",
            self.state.repo_root or os.path.expanduser("~"))
        if not parent:
            return
        dest = os.path.join(parent, repo_name)
        if os.path.exists(dest):
            QMessageBox.warning(self, t("Clonar"),
                                f"{t('A pasta de destino já existe:')}\n{dest}")
            return

        def work():
            return self.state.gh.repo_clone(name_wo, dest)

        def done(_r):
            self.state.status_message.emit(f"{t('Clonado em')} {dest}", 5000)
            self.state.open_repo(dest)
            self.accept()

        def err(msg, _exc):
            QMessageBox.warning(self, t("Falha ao clonar"), msg)

        self.state.run(work, on_done=done, on_error=err,
                       busy_msg=f"{t('Clonando')} {name_wo}…")
