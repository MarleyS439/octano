"""Painel de ramos: branches locais e remotas, tags e stashes."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QBrush, QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QInputDialog, QLineEdit, QMenu, QMessageBox, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core.models import BranchInfo, Stash
from ..core.state import AppState
from .theme import status_color

_ROLE_TYPE = Qt.ItemDataRole.UserRole
_ROLE_DATA = Qt.ItemDataRole.UserRole + 1


class _NewBranchDialog(QDialog):
    """Nome da nova branch + branch de origem (start point) + checkout."""

    def __init__(self, current, locals_, remotes, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nova branch")
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText("ex.: feat/minha-tarefa")
        form.addRow("Nome:", self.name)
        self.base = QComboBox()
        self.base.setEditable(True)
        seen: set[str] = set()
        items: list[str] = []
        for n in ([current] if current else []) + list(locals_) + list(remotes):
            if n and n not in seen:
                seen.add(n)
                items.append(n)
        self.base.addItems(items)
        if current:
            i = self.base.findText(current)
            self.base.setCurrentIndex(i if i >= 0 else 0)
        form.addRow("Criar a partir de:", self.base)
        self.checkout = QCheckBox("Fazer checkout na nova branch")
        self.checkout.setChecked(True)
        form.addRow("", self.checkout)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.name.setFocus()

    def values(self) -> tuple[str, str, bool]:
        return (self.name.text().strip(), self.base.currentText().strip(),
                self.checkout.isChecked())


class _NewStashDialog(QDialog):
    """Mensagem + opções do stash (não rastreados, manter preparadas)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Novo stash")
        form = QFormLayout(self)
        self.msg = QLineEdit()
        self.msg.setPlaceholderText("ex.: wip: experimento de layout")
        form.addRow("Mensagem (opcional):", self.msg)
        self.untracked = QCheckBox("Incluir arquivos não rastreados")
        self.untracked.setChecked(True)
        form.addRow("", self.untracked)
        self.keep_index = QCheckBox("Manter alterações preparadas (keep-index)")
        form.addRow("", self.keep_index)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.msg.setFocus()

    def values(self) -> tuple[str, bool, bool]:
        return (self.msg.text().strip(), self.untracked.isChecked(),
                self.keep_index.isChecked())


class BranchPanel(QWidget):
    """Painel de ramos: branches locais/remotas, tags e stashes com menu de ações."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._current_branch = ""
        self._build()
        self.state.repo_opened.connect(lambda _p: self.reload())
        self.state.repo_closed.connect(lambda: self.tree.clear())
        self.state.refresh_requested.connect(self.reload)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        bar = QHBoxLayout()
        self.new_btn = QPushButton("Nova branch…")
        self.new_btn.clicked.connect(self._new_branch)
        self.stash_btn = QPushButton("Novo stash…")
        self.stash_btn.clicked.connect(self._new_stash)
        self.refresh_btn = QPushButton("Atualizar")
        self.refresh_btn.clicked.connect(self.reload)
        bar.addWidget(self.new_btn)
        bar.addWidget(self.stash_btn)
        bar.addStretch(1)
        bar.addWidget(self.refresh_btn)
        root.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        root.addWidget(self.tree, 1)

    def reload(self) -> None:
        """Recarrega branches, tags e stashes em segundo plano."""
        if not self.state.has_repo:
            return
        git = self.state.git

        def work():
            local, remote = git.branches()
            return {
                "local": local, "remote": remote,
                "tags": git.tags(), "stashes": git.stashes(),
                "current": git.current_branch(),
            }

        self.state.run(work, on_done=self._populate, busy_msg="Lendo ramos…")

    def _populate(self, data: dict) -> None:
        self._current_branch = data["current"]
        self.tree.clear()
        self._add_section("Branches locais", "local", data["local"], status_color("ok"))
        self._add_section("Branches remotas", "remote", data["remote"], status_color("accent"))
        self._add_tags(data["tags"])
        self._add_stashes(data["stashes"])

    def _add_section(self, title: str, kind: str, branches: list[BranchInfo],
                     color) -> None:
        top = QTreeWidgetItem([f"{title}  ({len(branches)})"])
        top.setFlags(Qt.ItemFlag.ItemIsEnabled)
        top.setForeground(0, QBrush(color))
        self.tree.addTopLevelItem(top)
        top.setExpanded(True)
        for b in branches:
            label = b.name
            extra = b.tracking
            if b.upstream:
                extra = (extra + f"  → {b.upstream}").strip()
            text = f"{label}    {extra}".rstrip()
            item = QTreeWidgetItem([text])
            item.setData(0, _ROLE_TYPE, kind)
            item.setData(0, _ROLE_DATA, b)
            if kind == "local" and b.name == self._current_branch:
                f = item.font(0)
                f.setBold(True)
                item.setFont(0, f)
                item.setText(0, "● " + text)
                item.setForeground(0, QBrush(status_color("ok")))
            top.addChild(item)

    def _add_tags(self, tags: list[str]) -> None:
        top = QTreeWidgetItem([f"Tags  ({len(tags)})"])
        top.setFlags(Qt.ItemFlag.ItemIsEnabled)
        top.setForeground(0, QBrush(status_color("warn")))
        self.tree.addTopLevelItem(top)
        for t in tags:
            item = QTreeWidgetItem([t])
            item.setData(0, _ROLE_TYPE, "tag")
            item.setData(0, _ROLE_DATA, t)
            top.addChild(item)

    def _add_stashes(self, stashes: list[Stash]) -> None:
        top = QTreeWidgetItem([f"Stashes  ({len(stashes)})"])
        top.setFlags(Qt.ItemFlag.ItemIsEnabled)
        top.setForeground(0, QBrush(status_color("muted")))
        self.tree.addTopLevelItem(top)
        for s in stashes:
            item = QTreeWidgetItem([f"{s.name}: {s.message}"])
            item.setData(0, _ROLE_TYPE, "stash")
            item.setData(0, _ROLE_DATA, s)
            top.addChild(item)

    # --------------------------------------------------------------- ações
    def _selected(self) -> tuple[Optional[str], object]:
        item = self.tree.currentItem()
        if item is None:
            return None, None
        return item.data(0, _ROLE_TYPE), item.data(0, _ROLE_DATA)

    def _on_double_click(self, item: QTreeWidgetItem) -> None:
        kind = item.data(0, _ROLE_TYPE)
        data = item.data(0, _ROLE_DATA)
        if kind == "local" and isinstance(data, BranchInfo):
            self._checkout(data.name)
        elif kind == "remote" and isinstance(data, BranchInfo):
            self._checkout_remote(data)

    def _menu(self, pos) -> None:
        kind, data = self._selected()
        if kind is None:
            return
        menu = QMenu(self)
        if kind == "local" and isinstance(data, BranchInfo):
            self._local_menu(menu, data)
        elif kind == "remote" and isinstance(data, BranchInfo):
            self._remote_menu(menu, data)
        elif kind == "tag":
            self._tag_menu(menu, data)
        elif kind == "stash" and isinstance(data, Stash):
            self._stash_menu(menu, data)
        if not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _local_menu(self, menu: QMenu, b: BranchInfo) -> None:
        is_current = b.name == self._current_branch
        if not is_current:
            self._act(menu, "Checkout", lambda: self._checkout(b.name))
            self._act(menu, f"Mesclar em {self._current_branch}", lambda: self._merge(b.name))
            self._act(menu, f"Rebase de {self._current_branch} sobre esta",
                      lambda: self._rebase(b.name))
        self._act(menu, "Nova branch a partir desta…", lambda: self._branch_from_ref(b.name))
        if not self._is_default_branch(b.name):
            self._act(menu, "Abrir PR…", lambda: self._open_pr_for_branch(b.name))
        menu.addSeparator()
        self._act(menu, "Renomear…", lambda: self._rename(b.name))
        self._act(menu, "Ver o que será enviado…", lambda: self._show_outgoing(b))
        self._act(menu, "Push", lambda: self._push_branch(b))
        # "definir upstream" só faz sentido quando a branch ainda não rastreia.
        if not b.upstream:
            self._act(menu, "Push (definir upstream)", lambda: self._push_branch(b, upstream=True))
        menu.addSeparator()
        self._act(menu, "Copiar nome", lambda: self._copy_name(b.name))
        if not is_current:
            menu.addSeparator()
            self._act(menu, "Excluir", lambda: self._delete_branch(b.name, force=False))
            self._act(menu, "Excluir (forçar)", lambda: self._delete_branch(b.name, force=True))

    def _remote_menu(self, menu: QMenu, b: BranchInfo) -> None:
        self._act(menu, "Checkout (branch de rastreio)", lambda: self._checkout_remote(b))
        self._act(menu, f"Mesclar em {self._current_branch}", lambda: self._merge(b.name))
        self._act(menu, "Nova branch local a partir desta…",
                  lambda: self._branch_from_ref(b.name))
        remote_name = b.name.split("/", 1)[1] if "/" in b.name else b.name
        if not self._is_default_branch(remote_name):
            self._act(menu, "Abrir PR…", lambda: self._open_pr_for_branch(remote_name))
        menu.addSeparator()
        self._act(menu, "Copiar nome", lambda: self._copy_name(b.name))
        menu.addSeparator()
        self._act(menu, "Excluir no remoto", lambda: self._delete_remote(b))

    def _tag_menu(self, menu: QMenu, tag: str) -> None:
        self._act(menu, "Nova branch a partir desta tag…",
                  lambda: self._branch_from_ref(tag))
        self._act(menu, "Checkout (HEAD destacado)", lambda: self._checkout(tag))
        self._act(menu, "Ver alterações (git show)…", lambda: self._show_ref(tag))
        menu.addSeparator()
        self._act(menu, "Copiar nome", lambda: self._copy_name(tag))
        self._act(menu, "Push da tag", lambda: self._push_tag(tag))
        menu.addSeparator()
        self._act(menu, "Excluir tag (local)", lambda: self._delete_tag(tag))
        self._act(menu, "Excluir no remoto (origin)", lambda: self._delete_tag_remote(tag))

    def _stash_menu(self, menu: QMenu, s: Stash) -> None:
        self._act(menu, "Aplicar (apply)", lambda: self._stash_apply(s, pop=False))
        self._act(menu, "Aplicar e remover (pop)", lambda: self._stash_apply(s, pop=True))
        self._act(menu, "Ver alterações (git show)…", lambda: self._show_ref(s.name))
        menu.addSeparator()
        self._act(menu, "Copiar nome", lambda: self._copy_name(s.name))
        menu.addSeparator()
        self._act(menu, "Descartar (drop)", lambda: self._stash_drop(s))

    @staticmethod
    def _act(menu: QMenu, text: str, slot) -> None:
        a = QAction(text, menu)
        a.triggered.connect(lambda: slot())
        menu.addAction(a)

    def _is_default_branch(self, branch: str) -> bool:
        """Indica se a branch é a padrão do GitHub ou uma base convencional."""
        if not branch:
            return False
        repo = self.state.gh.repo_view()
        default_ref = repo.get("defaultBranchRef") if isinstance(repo, dict) else None
        default = default_ref.get("name") if isinstance(default_ref, dict) else ""
        if default:
            return branch == default
        return branch in {"main", "master", "develop", "trunk", "stable"}

    def _open_pr_for_branch(self, branch: str) -> None:
        """Abre o painel GitHub já preparado para criar um PR desta branch."""
        if not self.state.gh.installed():
            QMessageBox.information(
                self, "Novo PR",
                "O GitHub CLI (gh) não foi encontrado no PATH. Instale-o e autentique-se.")
            return

        window = self.window()
        tabs = getattr(window, "tabs", None)
        gh_panel = getattr(window, "gh_panel", None)
        if tabs is not None and gh_panel is not None:
            tabs.setCurrentWidget(gh_panel)
            gh_panel.start_create_pr(head=branch)

    # --------------------------------------------------------- implementações
    def _checkout(self, ref: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.checkout(ref),
                                success_msg=f"Checkout: {ref}", busy_msg="Checkout…")

    def _checkout_remote(self, b: BranchInfo) -> None:
        git = self.state.git
        local = b.name.split("/", 1)[1] if "/" in b.name else b.name

        def work():
            return git.checkout(local)  # git cria rastreio automaticamente

        self.state.run_mutation(work, success_msg=f"Checkout: {local}", busy_msg="Checkout…")

    def _merge(self, ref: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.merge(ref),
                                success_msg=f"Merge de {ref} concluído.", busy_msg="Merge…")

    def _rebase(self, ref: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.rebase(ref),
                                success_msg=f"Rebase sobre {ref} concluído.", busy_msg="Rebase…")

    def _rename(self, old: str) -> None:
        new, ok = QInputDialog.getText(self, "Renomear branch", "Novo nome:", text=old)
        if ok and new.strip() and new.strip() != old:
            git = self.state.git
            self.state.run_mutation(lambda: git.rename_branch(old, new.strip()),
                                    success_msg="Branch renomeada.", busy_msg="Renomeando…")

    def _push_branch(self, b: BranchInfo, upstream: bool = False) -> None:
        git = self.state.git
        self.state.run_mutation(
            lambda: git.push(set_upstream=upstream, branch=b.name),
            success_msg=f"Push de {b.name} enviado.", busy_msg="Enviando push…")

    def _show_outgoing(self, b: BranchInfo) -> None:
        from .outgoing_dialog import OutgoingDialog
        dlg = OutgoingDialog(self.state, ref=b.name, label=b.name,
                             push_cb=lambda: self._push_branch(b), parent=self)
        dlg.exec()

    def _delete_branch(self, name: str, force: bool) -> None:
        if not self._confirm(f"Excluir a branch local {name}?"):
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.delete_branch(name, force=force),
                                success_msg=f"Branch {name} excluída.", busy_msg="Excluindo…")

    def _delete_remote(self, b: BranchInfo) -> None:
        if "/" not in b.name:
            return
        remote, name = b.name.split("/", 1)
        if not self._confirm(f"Excluir {name} no remoto {remote}?"):
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.delete_remote_branch(remote, name),
                                success_msg="Branch remota excluída.", busy_msg="Excluindo remoto…")

    def _push_tag(self, tag: str) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.push(branch=tag),
                                success_msg=f"Tag {tag} enviada.", busy_msg="Enviando tag…")

    def _delete_tag(self, tag: str) -> None:
        if not self._confirm(f"Excluir a tag {tag}?"):
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.tag_delete(tag),
                                success_msg=f"Tag {tag} excluída.", busy_msg="Excluindo tag…")

    def _delete_tag_remote(self, tag: str, remote: str = "origin") -> None:
        if not self._confirm(f"Excluir a tag {tag} no remoto {remote}?"):
            return
        git = self.state.git
        self.state.run_mutation(
            lambda: git.delete_remote_tag(remote, tag),
            success_msg=f"Tag {tag} excluída em {remote}.",
            busy_msg="Excluindo tag no remoto…")

    def _branch_from_ref(self, ref: str) -> None:
        """Cria (e faz checkout de) uma nova branch a partir de um ref qualquer."""
        name, ok = QInputDialog.getText(
            self, f"Nova branch a partir de {ref}", "Nome da nova branch:")
        name = (name or "").strip()
        if not ok or not name:
            return
        git = self.state.git
        self.state.run_mutation(
            lambda: git.create_branch(name, start=ref, checkout=True),
            success_msg=f"Branch {name} criada a partir de {ref}.",
            busy_msg="Criando branch…")

    def _copy_name(self, text: str) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        self.state.status_message.emit(f"Copiado: {text}", 3000)

    def _show_ref(self, ref: str) -> None:
        """Abre um diálogo mostrando as alterações do ref (git show)."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        from .diff_view import DiffView
        git = self.state.git
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{ref} — alterações")
        dlg.resize(840, 600)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(0, 0, 0, 0)
        view = DiffView()
        view.set_hunk_context("none")
        view.allow_free_resize()
        lay.addWidget(view)
        self.state.run(lambda: git.show(ref),
                       on_done=lambda text: view.render_diff(text, title=ref),
                       busy_msg="Carregando…")
        dlg.exec()

    def _stash_apply(self, s: Stash, pop: bool) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.stash_apply(s.name, pop=pop),
                                success_msg="Stash aplicado.", busy_msg="Aplicando stash…")

    def _stash_drop(self, s: Stash) -> None:
        if not self._confirm(f"Descartar {s.name}?"):
            return
        git = self.state.git
        self.state.run_mutation(lambda: git.stash_drop(s.name),
                                success_msg="Stash descartado.", busy_msg="Descartando stash…")

    def _new_branch(self) -> None:
        if not self.state.has_repo:
            return
        git = self.state.git

        def prep():
            local, remote = git.branches()
            return (git.current_branch_name(),
                    [b.name for b in local], [b.name for b in remote])

        self.state.run(prep, on_done=self._ask_new_branch,
                       busy_msg="Carregando ramos…")

    def _ask_new_branch(self, data) -> None:
        current, locals_, remotes = data
        dlg = _NewBranchDialog(current, locals_, remotes, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name, base, checkout = dlg.values()
        if not name:
            return
        git = self.state.git
        base = base or None
        ok_msg = (f"Branch {name} criada a partir de {base}."
                  if base else f"Branch {name} criada.")
        self.state.run_mutation(
            lambda: git.create_branch(name, start=base, checkout=checkout),
            success_msg=ok_msg, busy_msg="Criando branch…")

    def _new_stash(self) -> None:
        if not self.state.has_repo:
            return
        dlg = _NewStashDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        msg, untracked, keep = dlg.values()
        git = self.state.git
        self.state.run_mutation(
            lambda: git.stash_push(message=msg, include_untracked=untracked,
                                   keep_index=keep),
            success_msg="Stash criado.", busy_msg="Criando stash…")

    def _confirm(self, text: str) -> bool:
        ret = QMessageBox.question(self, "Confirmar", text,
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                   QMessageBox.StandardButton.No)
        return ret == QMessageBox.StandardButton.Yes
