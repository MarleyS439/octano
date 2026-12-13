"""Painel de alterações: área de preparo (staging), commit e diff por arquivo."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ..core.git import Git
from ..core.models import FileStatus, RepoStatus
from ..core.state import AppState
from .diff_view import DiffView
from .theme import status_color

_ROLE_KIND = Qt.ItemDataRole.UserRole       # 'staged'|'unstaged'|'untracked'|'conflict'
_ROLE_FILE = Qt.ItemDataRole.UserRole + 1    # FileStatus


class StatusPanel(QWidget):
    """Painel de alterações: seções de arquivos, commit e diff do item selecionado."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._status: Optional[RepoStatus] = None
        self._build()
        self.state.repo_opened.connect(lambda _p: self.reload())
        self.state.repo_closed.connect(self._on_closed)
        self.state.refresh_requested.connect(self.reload)

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter)

        # ------- lado esquerdo: arquivos + commit
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(6, 6, 3, 6)

        btn_row = QHBoxLayout()
        self.stage_btn = QPushButton("Preparar")
        self.stage_btn.clicked.connect(self._stage_selected)
        self.unstage_btn = QPushButton("Remover do índice")
        self.unstage_btn.clicked.connect(self._unstage_selected)
        self.discard_btn = QPushButton("Descartar")
        self.discard_btn.clicked.connect(self._discard_selected)
        for b in (self.stage_btn, self.unstage_btn, self.discard_btn):
            btn_row.addWidget(b)
        lv.addLayout(btn_row)

        btn_row2 = QHBoxLayout()
        self.stage_all_btn = QPushButton("Preparar tudo")
        self.stage_all_btn.clicked.connect(self._stage_all)
        self.unstage_all_btn = QPushButton("Remover tudo")
        self.unstage_all_btn.clicked.connect(self._unstage_all)
        self.refresh_btn = QPushButton("Atualizar")
        self.refresh_btn.clicked.connect(self.reload)
        for b in (self.stage_all_btn, self.unstage_all_btn, self.refresh_btn):
            btn_row2.addWidget(b)
        lv.addLayout(btn_row2)

        self.conflict_btn = QPushButton("⚠ Resolver conflitos…")
        self.conflict_btn.setStyleSheet(
            f"color: {status_color('error').name()}; font-weight: bold;")
        self.conflict_btn.clicked.connect(self._open_conflicts)
        self.conflict_btn.setVisible(False)
        lv.addWidget(self.conflict_btn)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.itemSelectionChanged.connect(self._on_selection)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        lv.addWidget(self.tree, 1)

        lv.addWidget(QLabel("Mensagem de commit:"))
        self.msg = QPlainTextEdit()
        self.msg.setPlaceholderText("Resumo na primeira linha; corpo opcional após uma linha em branco.")
        self.msg.setMaximumHeight(120)
        lv.addWidget(self.msg)

        opt_row = QHBoxLayout()
        self.amend_chk = QCheckBox("Emendar (--amend)")
        self.amend_chk.toggled.connect(self._on_amend)
        self.signoff_chk = QCheckBox("Sign-off")
        self.noverify_chk = QCheckBox("Sem hooks")
        for c in (self.amend_chk, self.signoff_chk, self.noverify_chk):
            opt_row.addWidget(c)
        opt_row.addStretch(1)
        lv.addLayout(opt_row)

        commit_row = QHBoxLayout()
        self.commit_btn = QPushButton("Commit")
        self.commit_btn.clicked.connect(self._commit)
        self.commit_push_btn = QPushButton("Commit && Push")
        self.commit_push_btn.clicked.connect(self._commit_push)
        commit_row.addWidget(self.commit_btn)
        commit_row.addWidget(self.commit_push_btn)
        lv.addLayout(commit_row)

        splitter.addWidget(left)

        # ------- lado direito: diff
        self.diff = DiffView()
        self.diff.options_changed.connect(self._refresh_current_diff)
        self.diff.hunk_stage.connect(self._stage_hunk)
        self.diff.hunk_unstage.connect(self._unstage_hunk)
        self.diff.hunk_discard.connect(self._discard_hunk)
        splitter.addWidget(self.diff)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 820])

    # --------------------------------------------------------------- estado
    def _on_closed(self) -> None:
        self.tree.clear()
        self.diff.clear()

    def reload(self) -> None:
        """Recarrega o status do repositório em segundo plano."""
        if not self.state.has_repo:
            return
        git = self.state.git

        def work() -> RepoStatus:
            return git.status()

        self.state.run(work, on_done=self._apply_status, busy_msg="Lendo status…")

    def _open_conflicts(self) -> None:
        from .conflict_dialog import ConflictDialog
        ConflictDialog(self.state, self).exec()

    def _apply_status(self, status: RepoStatus) -> None:
        """Reconstrói a árvore por seção, preservando a seleção anterior."""
        self._status = status
        self.conflict_btn.setVisible(bool(status.conflicted))
        selected_paths = {self._item_key(i) for i in self.tree.selectedItems()
                          if i.data(0, _ROLE_FILE)}
        self.tree.clear()

        sections = [
            ("conflict", "Em conflito", status.conflicted, "error"),
            ("staged", "Preparado (índice)", status.staged, "ok"),
            ("unstaged", "Modificado", status.unstaged, "warn"),
            ("untracked", "Não rastreado", status.untracked, "muted"),
        ]
        fallback_item = None
        preferred_item = None
        for kind, title, files, color_key in sections:
            if not files:
                continue
            top = QTreeWidgetItem([f"{title}  ({len(files)})"])
            top.setFirstColumnSpanned(True)
            top.setFlags(Qt.ItemFlag.ItemIsEnabled)
            top.setForeground(0, QBrush(status_color(color_key)))
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
            for fs in files:
                staged = kind == "staged"
                label = fs.path
                if fs.is_renamed and fs.orig_path:
                    label = f"{fs.orig_path} → {fs.path}"
                child = QTreeWidgetItem([f"{fs.status_char}  {label}"])
                child.setData(0, _ROLE_KIND, kind)
                child.setData(0, _ROLE_FILE, fs)
                child.setToolTip(0, f"{fs.label(staged)} · X={fs.x} Y={fs.y}")
                child.setForeground(0, QBrush(status_color(color_key)))
                top.addChild(child)
                if fallback_item is None:
                    fallback_item = child
                if self._item_key(child) in selected_paths and preferred_item is None:
                    preferred_item = child

        if self.tree.topLevelItemCount() == 0:
            msg = "Árvore de trabalho limpa ✓"
            if status.ahead:
                msg += f"  ·  {status.ahead} commit(s) a enviar"
            empty = QTreeWidgetItem([msg])
            empty.setForeground(
                0, QBrush(status_color("accent" if status.ahead else "ok")))
            if status.ahead:
                empty.setToolTip(
                    0, "Nada a commitar, mas há commits locais ainda não "
                       "enviados. Use “Ver e enviar” na barra de sugestão ou o "
                       "menu da branch (“Ver o que será enviado…”).")
            self.tree.addTopLevelItem(empty)
            self.diff.clear()
        else:
            target = preferred_item or fallback_item
            if target is not None:
                target.setSelected(True)
                self.tree.setCurrentItem(target)

        self.amend_chk.setChecked(False)

    @staticmethod
    def _item_key(item: QTreeWidgetItem) -> str:
        fs = item.data(0, _ROLE_FILE)
        kind = item.data(0, _ROLE_KIND)
        return f"{kind}:{fs.path}" if fs else ""

    # ------------------------------------------------------------ seleção/diff
    def _selected_files(self) -> list[tuple[str, FileStatus]]:
        out = []
        for item in self.tree.selectedItems():
            fs = item.data(0, _ROLE_FILE)
            kind = item.data(0, _ROLE_KIND)
            if fs:
                out.append((kind, fs))
        return out

    def _on_selection(self) -> None:
        self._refresh_current_diff()

    def _refresh_current_diff(self) -> None:
        """Carrega o diff adequado ao tipo do item (staged, unstaged ou não rastreado)."""
        items = [i for i in self.tree.selectedItems() if i.data(0, _ROLE_FILE)]
        if not items:
            self.diff.clear()
            return
        item = items[0]
        fs: FileStatus = item.data(0, _ROLE_FILE)
        kind = item.data(0, _ROLE_KIND)
        staged = kind == "staged"
        git = self.state.git
        opts = self.diff.options
        path = fs.path

        if kind == "untracked":
            def work_u() -> str:
                return git.diff_untracked(path)
            self.diff.set_hunk_context("none")
            self.state.run(work_u, on_done=lambda t: self.diff.render_diff(
                t, title=path, is_untracked=True))
            return

        def work() -> str:
            return git.diff(path=path, staged=staged, ignore_ws=opts.ignore_ws,
                            ignore_blank=opts.ignore_blank, context=opts.context)

        self.diff.set_hunk_context("staged" if staged else "unstaged")
        self.state.run(work, on_done=lambda t: self.diff.render_diff(t, title=path))

    def _on_double_click(self, item: QTreeWidgetItem) -> None:
        fs = item.data(0, _ROLE_FILE)
        kind = item.data(0, _ROLE_KIND)
        if not fs:
            return
        if kind == "staged":
            self._unstage_paths([fs.path])
        else:
            self._stage_paths([fs.path])

    # -------------------------------------------------------------- operações
    def _stage_selected(self) -> None:
        paths = [fs.path for kind, fs in self._selected_files() if kind != "staged"]
        self._stage_paths(paths)

    def _stage_paths(self, paths: list[str]) -> None:
        if not paths:
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.stage(paths),
                                success_msg=f"{len(paths)} arquivo(s) preparado(s).",
                                busy_msg="Preparando…")

    def _unstage_selected(self) -> None:
        paths = [fs.path for kind, fs in self._selected_files() if kind == "staged"]
        self._unstage_paths(paths)

    def _unstage_paths(self, paths: list[str]) -> None:
        if not paths:
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.unstage(paths),
                                success_msg=f"{len(paths)} arquivo(s) removido(s) do índice.",
                                busy_msg="Removendo do índice…")

    def _stage_all(self) -> None:
        git = self.state.git
        self.state.run_mutation(git.stage_all, success_msg="Tudo preparado.",
                                busy_msg="Preparando tudo…")

    def _unstage_all(self) -> None:
        git = self.state.git
        self.state.run_mutation(git.unstage_all, success_msg="Índice limpo.",
                                busy_msg="Limpando índice…")

    def _discard_selected(self) -> None:
        sel = self._selected_files()
        tracked = [fs.path for kind, fs in sel if kind not in ("untracked",)]
        untracked = [fs.path for kind, fs in sel if kind == "untracked"]
        if not tracked and not untracked:
            return
        n = len(tracked) + len(untracked)
        ret = QMessageBox.warning(
            self, "Descartar alterações",
            f"Descartar permanentemente as alterações de {n} arquivo(s)?\n"
            "Esta ação não pode ser desfeita.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        git = self.state.git

        def work() -> None:
            if tracked:
                git.discard(tracked)
            if untracked:
                git.delete_untracked(untracked)

        self.state.run_mutation(work, success_msg="Alterações descartadas.",
                                busy_msg="Descartando…")

    # ------------------------------------------------------------- hunks
    def _stage_hunk(self, patch: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.apply_patch(patch, cached=True),
                                success_msg="Hunk preparado.", busy_msg="Aplicando hunk…")

    def _unstage_hunk(self, patch: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.apply_patch(patch, cached=True, reverse=True),
                                success_msg="Hunk removido do índice.", busy_msg="Revertendo hunk…")

    def _discard_hunk(self, patch: str) -> None:
        ret = QMessageBox.warning(
            self, "Descartar hunk", "Descartar este hunk da árvore de trabalho?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.apply_patch(patch, cached=False, reverse=True),
                                success_msg="Hunk descartado.", busy_msg="Descartando hunk…")

    # ------------------------------------------------------------- commit
    def _on_amend(self, checked: bool) -> None:
        if checked and not self.msg.toPlainText().strip():
            git = self.state.git
            self.state.run(lambda: git._out(["log", "-1", "--pretty=%B"]),
                           on_done=lambda t: self.msg.setPlainText(t.strip()),
                           on_error=lambda m, e: None)

    def _commit(self) -> None:
        self._do_commit(push=False)

    def _commit_push(self) -> None:
        self._do_commit(push=True)

    def _do_commit(self, push: bool) -> None:
        """Executa o commit (preparando tudo se preciso) e o push quando pedido."""
        message = self.msg.toPlainText().strip()
        amend = self.amend_chk.isChecked()
        if not message and not amend:
            QMessageBox.information(self, "Commit", "Informe uma mensagem de commit.")
            return
        if self._status is not None and not self._status.staged and not amend:
            ret = QMessageBox.question(
                self, "Nada preparado",
                "Não há nada no índice. Deseja preparar tudo e fazer o commit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                return
            stage_all = True
        else:
            stage_all = False

        git = self.state.git
        signoff = self.signoff_chk.isChecked()
        no_verify = self.noverify_chk.isChecked()

        def work():
            if stage_all:
                git.stage_all()
            git.commit(message, amend=amend, signoff=signoff, no_verify=no_verify)
            if push:
                branch = git.current_branch_name()
                status = git.status()
                set_upstream = not status.upstream
                git.push(set_upstream=set_upstream, branch=branch if set_upstream else "")
            return True

        def done(_r):
            self.msg.clear()
            self.amend_chk.setChecked(False)

        self.state.run_mutation(
            work, success_msg="Commit realizado." + (" Push enviado." if push else ""),
            busy_msg="Fazendo commit…", on_done=done)
