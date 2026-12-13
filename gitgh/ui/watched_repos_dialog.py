"""Diálogo para escolher quais repositórios o Octano monitora (sync/fetch).

Lista os repositórios conhecidos (ProjectStore) com uma caixa de seleção cada.
Marcar liga o acompanhamento de atualizações; ao clicar 'Atualizar' na bandeja,
o Octano faz ``git fetch`` nos marcados e resume o que há de novo para trazer.
"""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem,
    QVBoxLayout, QWidget,
)

from ..core.i18n import t, translate_tree
from ..core.state import AppState

_ROLE_PATH = Qt.ItemDataRole.UserRole


def _tilde(path: str) -> str:
    """Troca o prefixo da pasta pessoal por ``~``."""
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


class WatchedReposDialog(QDialog):
    """Permite marcar quais repositórios conhecidos o Octano acompanha."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Repositórios monitorados")
        self.resize(560, 460)
        self._build()
        translate_tree(self)
        self._load()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        self.header = QLabel(
            "Marque os repositórios cujas atualizações o Octano deve acompanhar. "
            "Em 'Atualizar' na bandeja, ele faz fetch nos marcados e resume o que "
            "há de novo para trazer.")
        self.header.setWordWrap(True)
        root.addWidget(self.header)

        self.list = QListWidget()
        self.list.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.list, 1)

        self.empty = QLabel(
            "Nenhum repositório conhecido ainda. Abra um repositório para ele "
            "aparecer aqui.")
        self.empty.setWordWrap(True)
        self.empty.setVisible(False)
        root.addWidget(self.empty)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

    def _load(self) -> None:
        """Lista os repositórios conhecidos com o estado de acompanhamento atual."""
        self.list.blockSignals(True)
        self.list.clear()
        projects = self.state.project_store.projects
        for p in projects:
            path = p.get("path", "")
            if not path:
                continue
            name = p.get("name") or os.path.basename(path.rstrip("/")) or path
            item = QListWidgetItem(f"{name}    ({_tilde(path)})")
            item.setData(_ROLE_PATH, path)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if p.get("watch") else Qt.CheckState.Unchecked)
            if not os.path.isdir(path):
                item.setForeground(Qt.GlobalColor.gray)
                item.setToolTip(t("Pasta não encontrada no disco."))
            self.list.addItem(item)
        self.list.blockSignals(False)
        has = self.list.count() > 0
        self.list.setVisible(has)
        self.empty.setVisible(not has)

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        """Grava no ProjectStore a nova marcação da caixa de seleção."""
        path = item.data(_ROLE_PATH)
        if path:
            self.state.project_store.set_watch(
                path, item.checkState() == Qt.CheckState.Checked)
