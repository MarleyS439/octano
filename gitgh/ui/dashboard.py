"""Painel de visão geral: resumo do repositório e ações rápidas."""
from __future__ import annotations

import html
import os
from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox, QHBoxLayout, QLabel, QPushButton, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget,
)

from ..core.state import AppState
from .theme import status_color


def _tilde(path: str) -> str:
    """Abrevia o diretório home como ``~`` (omite o nome do usuário)."""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


class DashboardPanel(QWidget):
    """Visão geral: resumo do repositório, commits recentes e ações rápidas."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._build()
        self.state.repo_opened.connect(lambda _p: self.reload())
        self.state.repo_closed.connect(self._clear)
        self.state.refresh_requested.connect(self.reload)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)

        actions = QGroupBox("Ações rápidas")
        al = QHBoxLayout(actions)
        self.fetch_btn = QPushButton("Fetch")
        self.fetch_btn.clicked.connect(self._fetch)
        self.pull_btn = QPushButton("Pull")
        self.pull_btn.clicked.connect(lambda: self._pull(rebase=False))
        self.pull_rebase_btn = QPushButton("Pull --rebase")
        self.pull_rebase_btn.clicked.connect(lambda: self._pull(rebase=True))
        self.push_btn = QPushButton("Push")
        self.push_btn.clicked.connect(lambda: self._push(force=False))
        self.push_force_btn = QPushButton("Push --force-with-lease")
        self.push_force_btn.clicked.connect(lambda: self._push(force=True))
        self.refresh_btn = QPushButton("Atualizar")
        self.refresh_btn.clicked.connect(self.reload)
        for b in (self.fetch_btn, self.pull_btn, self.pull_rebase_btn,
                  self.push_btn, self.push_force_btn):
            al.addWidget(b)
        al.addStretch(1)
        al.addWidget(self.refresh_btn)
        root.addWidget(actions)

        self.panels = QSplitter(Qt.Orientation.Horizontal)
        self.panels.setChildrenCollapsible(False)
        self.summary = QTextBrowser()
        self.summary.setOpenExternalLinks(True)
        self.panels.addWidget(self.summary)
        self.commits = QTextBrowser()
        self.commits.setOpenExternalLinks(False)
        self.panels.addWidget(self.commits)
        self.panels.setStretchFactor(0, 1)
        self.panels.setStretchFactor(1, 1)
        self.panels.setSizes([500, 500])
        root.addWidget(self.panels, 1)

    def _clear(self) -> None:
        self.summary.clear()
        self.commits.clear()

    def reload(self) -> None:
        """Recarrega o resumo do repositório e os commits recentes."""
        if not self.state.has_repo:
            self.summary.setHtml("<p>Nenhum repositório aberto.</p>")
            return
        git = self.state.git

        def work() -> dict:
            status = git.status()
            return {
                "status": status,
                "branch": git.current_branch(),
                "remotes": git.remotes(),
                "stashes": git.stashes(),
                "tags": git.tags(),
                "last_fetch": git.last_fetch_time(),
                "commits": git.log(max_count=10, all_branches=False),
                "root": self.state.repo_root,
            }

        self.state.run(work, on_done=self._render, busy_msg="Atualizando visão geral…")

    def _render(self, data: dict) -> None:
        """Monta o HTML do resumo e da lista de commits recentes."""
        status = data["status"]
        accent = status_color("accent").name()
        ok = status_color("ok").name()
        warn = status_color("warn").name()
        err = status_color("error").name()
        muted = status_color("muted").name()

        ahead_behind = ""
        if status.upstream:
            parts = []
            if status.ahead:
                parts.append(f"<span style='color:{ok}'>↑{status.ahead}</span>")
            if status.behind:
                parts.append(f"<span style='color:{warn}'>↓{status.behind}</span>")
            ahead_behind = (" ".join(parts)) or "em dia"
        else:
            ahead_behind = "<i>sem upstream</i>"

        fetch_txt = "nunca"
        if data["last_fetch"]:
            fetch_txt = datetime.fromtimestamp(data["last_fetch"]).strftime("%Y-%m-%d %H:%M")

        remotes_html = "".join(
            f"<li><b>{html.escape(r.name)}</b>: {html.escape(r.url)}</li>"
            for r in data["remotes"]) or "<li><i>nenhum</i></li>"

        clean = status.is_clean
        tree_state = (f"<span style='color:{ok}'>limpa ✓</span>" if clean else
                      f"<span style='color:{warn}'>com alterações</span>")

        self.summary.setHtml(f"""
        <h2 style='color:{accent}'>{html.escape(os.path.basename(data['root'] or ''))}</h2>
        <p style='color:{muted}'>{html.escape(_tilde(data['root'] or ''))}</p>
        <table cellspacing='6'>
          <tr><td><b>Branch</b></td><td>{html.escape(data['branch'])} &nbsp; {ahead_behind}</td></tr>
          <tr><td><b>Upstream</b></td><td>{html.escape(status.upstream or '—')}</td></tr>
          <tr><td><b>HEAD</b></td><td>{html.escape(status.oid[:12])}</td></tr>
          <tr><td><b>Árvore</b></td><td>{tree_state}</td></tr>
          <tr><td><b>Preparado</b></td><td style='color:{ok}'>{len(status.staged)}</td></tr>
          <tr><td><b>Modificado</b></td><td style='color:{warn}'>{len(status.unstaged)}</td></tr>
          <tr><td><b>Não rastreado</b></td><td style='color:{muted}'>{len(status.untracked)}</td></tr>
          <tr><td><b>Em conflito</b></td><td style='color:{err}'>{len(status.conflicted)}</td></tr>
          <tr><td><b>Stashes</b></td><td>{len(data['stashes'])}</td></tr>
          <tr><td><b>Tags</b></td><td>{len(data['tags'])}</td></tr>
          <tr><td><b>Último fetch</b></td><td>{fetch_txt}</td></tr>
        </table>
        <h4>Remotos</h4><ul>{remotes_html}</ul>
        """)

        rows = []
        for c in data["commits"]:
            rows.append(
                f"<tr><td style='color:{accent}'><code>{c.short}</code></td>"
                f"<td>{html.escape(c.subject)}</td>"
                f"<td style='color:{muted}'>{html.escape(c.author)}</td>"
                f"<td style='color:{muted}'>{c.commit_date}</td></tr>")
        self.commits.setHtml(
            "<h4>Commits recentes</h4><table cellspacing='4'>" + "".join(rows) + "</table>")

    # ------------------------------------------------------------- ações
    def _fetch(self) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.fetch(), success_msg="Fetch concluído.",
                                busy_msg="Buscando do remoto…")

    def _pull(self, rebase: bool) -> None:
        git = self.state.git
        self.state.run_mutation(lambda: git.pull(rebase=rebase),
                                success_msg="Pull concluído.", busy_msg="Atualizando…")

    def _push(self, force: bool) -> None:
        git = self.state.git

        def work():
            status = git.status()
            set_upstream = not status.upstream
            branch = git.current_branch() if set_upstream else ""
            return git.push(set_upstream=set_upstream, force_lease=force, branch=branch)

        self.state.run_mutation(work, success_msg="Push enviado.", busy_msg="Enviando…")
