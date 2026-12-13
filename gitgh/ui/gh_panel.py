"""Painel GitHub: pull requests, issues, execuções de workflow e repositório."""
from __future__ import annotations

import html
import urllib.parse
from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QInputDialog, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from ..core.i18n import t
from ..core.state import AppState
from .theme import open_url, setup_resizable_columns, status_color
from .widgets import LinkedTextOutput, set_tab_badge


class _RunSortItem(QTableWidgetItem):
    """Item da coluna de estado da execução com chave de ordenação própria.

    Ordena por (em-andamento primeiro, depois mais recente), de modo que o sort
    padrão (coluna 0 ascendente) deixe o workflow em progresso no topo — sem
    perder a ordenação por clique nas demais colunas.
    """

    def __init__(self, text: str, key) -> None:
        super().__init__(text)
        self._key = key

    def __lt__(self, other) -> bool:  # noqa: N802 - API Qt
        try:
            return self._key < other._key
        except AttributeError:
            return super().__lt__(other)


def _login(obj) -> str:
    """Extrai o login de um autor, aceitando dicionário ou texto."""
    if isinstance(obj, dict):
        return obj.get("login") or obj.get("name") or ""
    return str(obj or "")


def _labels(items) -> str:
    """
    Junta os nomes dos rótulos em uma string separada por vírgulas.

    Args:
        items: Lista de
    """
    if not items:
        return ""
    return ", ".join(i.get("name", "") for i in items if isinstance(i, dict))

def _ordered_unique(names, first: str = "") -> list[str]:
    """
    Lista única preservando a ordem, com `first` à frente se informado.
    """
    seen: set[str] = set()
    out: list[str] = []
    for n in ([first] if first else []) + list(names):
        n = (n or "").strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


class _CreatePrDialog(QDialog):
    """
    Formulário para abrir um pull request novo.
    """

    def __init__(self, default_base: str, default_head: str, bases=None, heads=None, parent=None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Novo Pull Request")
        self.setMinimumWidth(520)

        form = QFormLayout(self)

        self.title = QLineEdit()

        # Base e Head são combos (editáveis) com as branches disponíveis.
        self.base = QComboBox()
        self.base.setEditable(True)
        self.base.addItems(_ordered_unique(bases or [], default_base))
        self.base.setCurrentText(default_base)
        self.head = QComboBox()
        self.head.setEditable(True)
        self.head.addItems(_ordered_unique(heads or [], default_head))
        self.head.setCurrentText(default_head)
        self.body = QPlainTextEdit()
        self.body.setMinimumHeight(140)
        self.draft = QComboBox()
        self.draft.addItems(["Normal", "Rascunho (draft)"])

        form.addRow("Título:", self.title)
        form.addRow("Base (destino):", self.base)
        form.addRow("Head (origem):", self.head)
        form.addRow("Tipo:", self.draft)
        form.addRow("Descrição:", self.body)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        form.addRow(buttons)

    def values(self) -> dict:
        """Devolve os campos preenchidos no formulário."""
        return {
            "title": self.title.text().strip(),
            "body": self.body.toPlainText().strip(),
            "base": self.base.currentText().strip(),
            "head": self.head.currentText().strip(),
            "draft": self.draft.currentIndex() == 1,
        }


class _CreateIssueDialog(QDialog):
    """Formulário para abrir uma issue nova."""

    def __init__(self, labels=None, parent=None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Nova Issue")
        self.setMinimumWidth(520)

        form = QFormLayout(self)
        self.title = QLineEdit()

        self.label_button = QToolButton()
        self.label_button.setText("Selecionar rótulos…")
        self.label_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.label_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.label_menu = QMenu(self.label_button)
        self.label_button.setMenu(self.label_menu)
        self.label_actions = []

        available = labels or []
        for label in available:
            name = str(label.get("name", "")).strip()
            if not name:
                continue
            color = str(label.get("color", "cfd3d7")).strip().lstrip("#")
            if len(color) != 6 or any(char not in "0123456789abcdefABCDEF" for char in color):
                color = "cfd3d7"
            description = str(label.get("description", "")).strip()
            swatch = QPixmap(12, 12)
            swatch.fill(QColor(f"#{color}"))
            action = self.label_menu.addAction(QIcon(swatch), name)
            action.setCheckable(True)
            action.setToolTip(description or name)
            action.toggled.connect(self._update_label_selection)
            self.label_actions.append(action)

        if not self.label_actions:
            empty = self.label_menu.addAction("Nenhum rótulo disponível neste repositório.")
            empty.setEnabled(False)
            self.label_button.setEnabled(False)

        self.manual_labels = QLineEdit()
        self.manual_labels.setPlaceholderText("rótulo adicional já existente (opcional)")
        self.body = QPlainTextEdit()
        self.body.setMinimumHeight(140)

        form.addRow("Título:", self.title)
        form.addRow("Rótulos disponíveis:", self.label_button)
        form.addRow("Rótulo manual:", self.manual_labels)
        form.addRow("Descrição:", self.body)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _update_label_selection(self, _checked: bool = False) -> None:
        """Atualiza o resumo do seletor e mantém a lista completa no tooltip."""
        selected = [action for action in self.label_actions if action.isChecked()]
        names = [action.text() for action in selected]
        if not selected:
            self.label_button.setText("Selecionar rótulos…")
            self.label_button.setIcon(QIcon())
        elif len(selected) == 1:
            self.label_button.setText(names[0])
            self.label_button.setIcon(selected[0].icon())
        else:
            self.label_button.setText(f"{len(selected)} rótulos selecionados")
            self.label_button.setIcon(selected[0].icon())
        self.label_button.setToolTip("\n".join(names) or "Selecionar rótulos disponíveis")

    def values(self) -> dict:
        """Devolve os campos preenchidos no formulário."""
        selected = [action.text() for action in self.label_actions if action.isChecked()]
        manual = [name.strip() for name in self.manual_labels.text().split(",") if name.strip()]
        labels = list(dict.fromkeys(selected + manual))
        return {
            "title": self.title.text().strip(),
            "body": self.body.toPlainText().strip(),
            "labels": ", ".join(labels),
        }


class GhPanel(QWidget):
    """Aba GitHub com pull requests, issues, execuções de workflow e repositório."""

    # Pede à janela principal para abrir a aba Histórico (após mesclar um PR).
    open_history = Signal()
    # Totais para badges nas abas: (PRs abertos, issues abertas, execuções ativas).
    counts_changed = Signal(int, int, int)

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._n_pr = 0
        self._n_issue = 0
        self._n_run = 0
        self._open_pr_heads: dict = {}
        self._run_sorted_by_user = False
        self._repo_generation = 0
        self._build()
        self.state.repo_opened.connect(self._on_repo_opened)
        self.state.refresh_requested.connect(self.reload)
        self.state.repo_closed.connect(self._on_repo_closed)

    def _set_subtab_badge(self, index: int, base: str, count: int) -> None:
        set_tab_badge(self.tabs, index, t(base), count)

    def _emit_counts(self) -> None:
        self.counts_changed.emit(self._n_pr, self._n_issue, self._n_run)

    def _on_repo_opened(self, _path: str) -> None:
        """Descarta detalhes antigos e recarrega os dados do novo repositório."""
        self._repo_generation += 1
        self._clear_repo_details()
        self.reload()

    def _on_repo_closed(self) -> None:
        """Limpa todos os dados derivados do repositório que foi fechado."""
        self._repo_generation += 1
        self._clear_repo_details()
        self._reset_counts()

    def _clear_repo_details(self) -> None:
        """Limpa tabelas e caixas de detalhe para não mostrar dados antigos."""
        for table in (self.pr_table, self.issue_table, self.run_table):
            table.setSortingEnabled(False)
            table.clearSelection()
            table.setRowCount(0)
            table.setSortingEnabled(True)
        self.pr_detail.clear()
        self.issue_detail.clear()
        self.run_detail.clear()
        self.repo_info.clear()
        self._open_pr_heads = {}
        self._n_pr = self._n_issue = self._n_run = 0
        self._update_pr_buttons()
        self._update_issue_buttons()
        self._update_run_buttons()

    def _reset_counts(self) -> None:
        self._n_pr = self._n_issue = self._n_run = 0
        self._set_subtab_badge(0, "Pull Requests", 0)
        self._set_subtab_badge(1, "Issues", 0)
        self._set_subtab_badge(2, "Workflows", 0)
        self._emit_counts()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.tabs.addTab(self._build_pr_tab(), "Pull Requests")
        self.tabs.addTab(self._build_issue_tab(), "Issues")
        self.tabs.addTab(self._build_runs_tab(), "Workflows")
        self.tabs.addTab(self._build_repo_tab(), "Repositório")

    # --------------------------------------------------------------- PR tab
    def _build_pr_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.pr_state = QComboBox()
        self.pr_state.addItems(["open", "closed", "merged", "all"])
        self.pr_state.currentIndexChanged.connect(self._load_prs)
        bar.addWidget(QLabel("Estado:"))
        bar.addWidget(self.pr_state)
        bar.addStretch(1)
        self.pr_new = QPushButton("Novo PR…")
        self.pr_new.clicked.connect(self._create_pr)
        self.pr_refresh = QPushButton("Atualizar")
        self.pr_refresh.clicked.connect(self._load_prs)
        bar.addWidget(self.pr_new)
        bar.addWidget(self.pr_refresh)
        v.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.pr_table = QTableWidget(0, 6)
        self.pr_table.setHorizontalHeaderLabels(
            ["#", "Título", "Autor", "base ← head", "Estado", "Revisão"])
        self._init_table(self.pr_table, stretch_col=1,
                         widths=[55, 0, 120, 170, 100, 110])
        self.pr_table.itemSelectionChanged.connect(self._on_pr_select)
        splitter.addWidget(self.pr_table)

        detail = QWidget()
        dv = QVBoxLayout(detail)
        dv.setContentsMargins(0, 0, 0, 0)
        self.pr_detail = QTextBrowser()
        self.pr_detail.setOpenLinks(False)
        self.pr_detail.anchorClicked.connect(lambda u: self._open(u.toString()))
        dv.addWidget(self.pr_detail)
        actions = QHBoxLayout()
        self.pr_checkout_btn = QPushButton("Checkout")
        self.pr_checkout_btn.clicked.connect(self._pr_checkout)
        self.pr_merge_btn = QPushButton("Merge…")
        self.pr_merge_btn.clicked.connect(self._pr_merge)
        self.pr_close_btn = QPushButton("Fechar")
        self.pr_close_btn.clicked.connect(self._pr_close)
        self.pr_web_btn = QPushButton("Abrir no navegador")
        self.pr_web_btn.clicked.connect(self._pr_web)
        for b in (self.pr_checkout_btn, self.pr_merge_btn, self.pr_close_btn, self.pr_web_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        dv.addLayout(actions)
        splitter.addWidget(detail)
        splitter.setSizes([280, 320])
        v.addWidget(splitter, 1)
        self._update_pr_buttons()
        return w

    # ------------------------------------------------------------ Issue tab
    def _build_issue_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.issue_state = QComboBox()
        self.issue_state.addItems(["open", "closed", "all"])
        self.issue_state.currentIndexChanged.connect(self._load_issues)
        bar.addWidget(QLabel("Estado:"))
        bar.addWidget(self.issue_state)
        bar.addStretch(1)
        self.issue_new = QPushButton("Nova issue…")
        self.issue_new.clicked.connect(self._create_issue)
        self.issue_refresh = QPushButton("Atualizar")
        self.issue_refresh.clicked.connect(self._load_issues)
        bar.addWidget(self.issue_new)
        bar.addWidget(self.issue_refresh)
        v.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.issue_table = QTableWidget(0, 5)
        self.issue_table.setHorizontalHeaderLabels(
            ["#", "Título", "Autor", "Rótulos", "Estado"])
        self._init_table(self.issue_table, stretch_col=1,
                         widths=[55, 0, 120, 180, 100])
        self.issue_table.itemSelectionChanged.connect(self._on_issue_select)
        splitter.addWidget(self.issue_table)

        detail = QWidget()
        dv = QVBoxLayout(detail)
        dv.setContentsMargins(0, 0, 0, 0)
        self.issue_detail = QTextBrowser()
        self.issue_detail.setOpenLinks(False)
        self.issue_detail.anchorClicked.connect(self._issue_link_clicked)
        dv.addWidget(self.issue_detail)
        actions = QHBoxLayout()
        self.issue_close_btn = QPushButton("Fechar/Reabrir")
        self.issue_close_btn.clicked.connect(self._issue_toggle)
        self.issue_media_btn = QPushButton("Abrir mídia da issue…")
        self.issue_media_btn.clicked.connect(self._issue_media)
        self.issue_web_btn = QPushButton("Abrir no navegador")
        self.issue_web_btn.clicked.connect(self._issue_web)
        actions.addWidget(self.issue_close_btn)
        actions.addWidget(self.issue_media_btn)
        actions.addWidget(self.issue_web_btn)
        actions.addStretch(1)
        dv.addLayout(actions)
        splitter.addWidget(detail)
        splitter.setSizes([280, 320])
        v.addWidget(splitter, 1)
        self._update_issue_buttons()
        return w

    # ------------------------------------------------------------- Runs tab
    def _build_runs_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.run_refresh = QPushButton("Atualizar")
        self.run_refresh.clicked.connect(self._load_runs)
        bar.addWidget(self.run_refresh)
        v.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.run_table = QTableWidget(0, 6)
        self.run_table.setHorizontalHeaderLabels(
            ["Estado", "Workflow", "Título", "Branch", "Evento", "Data"])
        self._init_table(self.run_table, stretch_col=2,
                         widths=[110, 150, 0, 140, 110, 150])
        self.run_table.itemSelectionChanged.connect(self._on_run_select)
        self.run_table.horizontalHeader().sectionClicked.connect(
            lambda _c: setattr(self, "_run_sorted_by_user", True))
        splitter.addWidget(self.run_table)

        detail = QWidget()
        dv = QVBoxLayout(detail)
        dv.setContentsMargins(0, 0, 0, 0)
        self.run_detail = LinkedTextOutput()  # URLs clicáveis (Ctrl+clique)
        from .theme import mono_font
        self.run_detail.setFont(mono_font())
        dv.addWidget(self.run_detail)
        actions = QHBoxLayout()
        self.run_log_btn = QPushButton("Ver log")
        self.run_log_btn.clicked.connect(self._run_log)
        self.run_failed_btn = QPushButton("Ver falha")
        self.run_failed_btn.setToolTip("Mostra o log apenas dos passos que falharam")
        self.run_failed_btn.clicked.connect(self._run_log_failed)
        self.run_rerun_btn = QPushButton("Reexecutar")
        self.run_rerun_btn.clicked.connect(self._run_rerun)
        self.run_cancel_btn = QPushButton("Cancelar execução")
        self.run_cancel_btn.clicked.connect(self._run_cancel)
        self.run_web_btn = QPushButton("Abrir no navegador")
        self.run_web_btn.clicked.connect(self._run_web)
        for b in (self.run_log_btn, self.run_failed_btn, self.run_rerun_btn,
                  self.run_cancel_btn, self.run_web_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        dv.addLayout(actions)
        splitter.addWidget(detail)
        splitter.setSizes([280, 320])
        v.addWidget(splitter, 1)
        self._update_run_buttons()
        return w

    # ------------------------------------------------------------- Repo tab
    def _build_repo_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.repo_refresh = QPushButton("Atualizar")
        self.repo_refresh.clicked.connect(self._load_repo)
        bar.addWidget(self.repo_refresh)
        v.addLayout(bar)
        self.repo_info = QTextBrowser()
        self.repo_info.setOpenLinks(False)
        self.repo_info.anchorClicked.connect(self._repo_link_clicked)
        v.addWidget(self.repo_info, 1)
        return w

    # ------------------------------------------------------------ utilitário
    @staticmethod
    def _init_table(table: QTableWidget, stretch_col: int, widths) -> None:
        """Configura a tabela como somente leitura, redimensionável e ordenável."""
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        # Colunas redimensionáveis pelo usuário (arraste), com a coluna de
        # conteúdo preenchendo o espaço restante.
        setup_resizable_columns(table, stretch_col, widths)
        # Ordenação ao clicar no cabeçalho (como no Histórico).
        table.setSortingEnabled(True)

    def reload(self) -> None:
        """Recarrega PRs, issues, execuções e dados do repositório."""
        if not self.state.has_repo:
            return
        if not self.state.gh.installed():
            self._show_unavailable(t("O GitHub CLI (gh) não está instalado.\n"
                                     "Instale a partir de https://cli.github.com"))
            return
        self._load_prs()
        self._load_issues()
        self._load_runs()
        self._load_repo()

    def _show_unavailable(self, msg: str) -> None:
        """Mostra a mesma mensagem em todas as áreas de detalhe."""
        self.pr_detail.setPlainText(msg)
        self.issue_detail.setPlainText(msg)
        self.run_detail.setPlainText(msg)
        self.repo_info.setPlainText(msg)

    # --------------------------------------------------------------- PRs
    def _load_prs(self) -> None:
        if not self.state.has_repo or not self.state.gh.installed():
            return
        gh = self.state.gh
        state = self.pr_state.currentText()
        self.state.run(lambda: gh.pr_list(state=state), on_done=self._fill_prs,
                       busy_msg="Carregando PRs…")

    def _fill_prs(self, prs: list) -> None:
        self.pr_table.setSortingEnabled(False)
        self.pr_table.setRowCount(0)
        for pr in prs:
            row = self.pr_table.rowCount()
            self.pr_table.insertRow(row)
            num = QTableWidgetItem()
            num.setData(Qt.ItemDataRole.DisplayRole, int(pr.get("number") or 0))
            num.setData(Qt.ItemDataRole.UserRole, pr)
            self.pr_table.setItem(row, 0, num)
            self.pr_table.setItem(row, 1, QTableWidgetItem(pr.get("title", "")))
            self.pr_table.setItem(row, 2, QTableWidgetItem(_login(pr.get("author"))))
            self.pr_table.setItem(
                row, 3, QTableWidgetItem(f"{pr.get('baseRefName','')} ← {pr.get('headRefName','')}"))
            state = pr.get("state", "")
            if pr.get("isDraft"):
                state += " (draft)"
            st_item = QTableWidgetItem(state)
            st_item.setForeground(QBrush(self._state_color(pr.get("state", ""))))
            self.pr_table.setItem(row, 4, st_item)
            self.pr_table.setItem(row, 5, QTableWidgetItem(pr.get("reviewDecision", "") or "—"))
        self.pr_table.setSortingEnabled(True)
        self._n_pr = sum(1 for pr in prs if str(pr.get("state", "")).upper() == "OPEN")
        self._open_pr_heads = {
            pr.get("headRefName"): pr for pr in prs
            if str(pr.get("state", "")).upper() == "OPEN" and pr.get("headRefName")}
        self._set_subtab_badge(0, "Pull Requests", self._n_pr)
        self._emit_counts()
        self._update_pr_buttons()

    def _on_pr_select(self) -> None:
        self._update_pr_buttons()
        pr = self._current_row(self.pr_table)
        if not pr:
            return
        gh = self.state.gh
        num = pr.get("number")
        self.state.run(lambda: gh.pr_view(num), on_done=self._fill_pr_detail,
                       busy_msg="Carregando PR…")

    def _fill_pr_detail(self, pr: dict) -> None:
        if "error" in pr:
            self.pr_detail.setPlainText(pr["error"])
            return
        c = status_color("accent").name()
        body = html.escape(pr.get("body", "") or "").replace("\n", "<br>")
        checks = self._rollup(pr.get("statusCheckRollup"))
        self.pr_detail.setHtml(
            f"<h3 style='color:{c}'>#{pr.get('number')} — {html.escape(pr.get('title',''))}</h3>"
            f"<p><b>{_login(pr.get('author'))}</b> · {pr.get('baseRefName','')} ← "
            f"{pr.get('headRefName','')} · estado: {pr.get('state','')}"
            f" · <a href='{html.escape(pr.get('url',''))}'>abrir</a></p>"
            f"<p>+{pr.get('additions',0)} −{pr.get('deletions',0)} em "
            f"{pr.get('changedFiles',0)} arquivo(s) · rótulos: {_labels(pr.get('labels'))}</p>"
            f"<p>Checks: {checks}</p><hr>{body}")

    @staticmethod
    def _rollup(rollup) -> str:
        """Resume o statusCheckRollup em contagens por conclusão ou estado."""
        if not rollup:
            return "—"
        counts: dict[str, int] = {}
        for item in rollup:
            if isinstance(item, dict):
                key = item.get("conclusion") or item.get("status") or "?"
                counts[key] = counts.get(key, 0) + 1
        return ", ".join(f"{k}: {v}" for k, v in counts.items()) or "—"

    def _pr_checkout(self) -> None:
        pr = self._current_row(self.pr_table)
        if not pr:
            return
        gh = self.state.gh
        num = pr.get("number")
        self.state.run_mutation(lambda: gh.pr_checkout(num),
                                success_msg=f"PR #{num} em checkout.", busy_msg="Checkout do PR…")

    def _pr_merge(self) -> None:
        pr = self._current_row(self.pr_table)
        if not pr:
            return
        num = pr.get("number")
        base = pr.get("baseRefName", "")
        from PySide6.QtWidgets import QInputDialog
        method, ok = QInputDialog.getItem(
            self, f"Merge PR #{num}", "Método:", ["merge", "squash", "rebase"], 0, False)
        if not ok:
            return
        del_ret = QMessageBox.question(
            self, "Excluir branch?", "Excluir a branch de origem após o merge?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        delete = del_ret == QMessageBox.StandardButton.Yes
        gh = self.state.gh
        msg = f"PR #{num} mesclado em '{base}'." if base else f"PR #{num} mesclado."
        self.state.run_mutation(
            lambda: gh.pr_merge(num, method=method, delete_branch=delete),
            success_msg=msg, busy_msg="Mesclando PR…",
            on_done=lambda _r: self._after_pr_merge(num, base, method, delete))

    def _after_pr_merge(self, num, base: str, method: str, delete: bool) -> None:
        """Mostra o resultado do merge e oferece atualizar a base e ver o Histórico."""
        info = (f"PR #{num} mesclado em '{base}' (método: {method})."
                if base else f"PR #{num} mesclado (método: {method}).")
        if delete:
            info += "\nA branch de origem foi excluída no GitHub."
        box = QMessageBox(self)
        box.setWindowTitle("Merge concluído")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(info)
        box.setInformativeText(
            "O merge aconteceu no GitHub. Quer atualizar a branch "
            f"'{base}' local (checkout + pull) e abrir o Histórico para "
            "acompanhar o commit de merge?" if base else
            "O merge aconteceu no GitHub. Quer atualizar o repositório local "
            "(pull) e abrir o Histórico para acompanhar?")
        yes = box.addButton("Atualizar e ver histórico",
                            QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Agora não", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self._sync_base_and_show_history(base)

    def _sync_base_and_show_history(self, base: str) -> None:
        git = self.state.git

        def work():
            if base:
                git.checkout(base)
            git.pull()
            return True

        self.state.run_mutation(
            work,
            success_msg=(f"'{base}' atualizada com o merge." if base
                         else "Repositório atualizado."),
            busy_msg="Trazendo o merge (checkout + pull)…",
            on_done=lambda _r: self.open_history.emit())

    def _pr_close(self) -> None:
        pr = self._current_row(self.pr_table)
        if not pr:
            return
        num = pr.get("number")
        gh = self.state.gh
        self.state.run_mutation(lambda: gh.pr_close(num),
                                success_msg=f"PR #{num} fechado.", busy_msg="Fechando PR…")

    def _repo_link_clicked(self, url) -> None:
        """Trata links internos de avatar sem executar HTML ou abrir URLs remotas."""
        raw = url.toString() if hasattr(url, "toString") else str(url)
        if raw.startswith("octano-avatar://"):
            login = raw.split("//", 1)[1].strip("/")
            self._open_avatar(login)
            return
        self._open(raw)

    def _open_avatar(self, login: str) -> None:
        """Baixa e abre uma miniatura de avatar somente após confirmação."""
        if not login:
            return
        confirm = QMessageBox.question(
            self, "Abrir miniatura",
            f"Baixar a imagem pública de @{login} para uma pasta temporária privada?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if confirm != QMessageBox.StandardButton.Yes:
            return

        gh = self.state.gh

        def work():
            user = gh.user_view(login)
            avatar_url = user.get("avatar_url", "") if isinstance(user, dict) else ""
            if not avatar_url:
                raise RuntimeError("Avatar não disponível.")
            from ..core.media import download
            path, kind, mime = download(avatar_url)
            return path, kind, mime

        def done(result):
            path, kind, mime = result
            from PySide6.QtGui import QImage, QPixmap
            from PySide6.QtWidgets import QDialog, QLabel

            image = QImage(str(path))
            if image.isNull():
                QMessageBox.warning(self, "Avatar inválido", "Não foi possível decodificar a imagem de forma segura.")
                return

            dialog = QDialog(self)
            dialog.setWindowTitle(f"Avatar de @{login}")
            dialog_layout = QVBoxLayout(dialog)
            label = QLabel(dialog)
            pixmap = QPixmap.fromImage(image).scaled(
                48, 48,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            label.setPixmap(pixmap)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dialog_layout.addWidget(label)
            close_button = QPushButton("Fechar")
            close_button.clicked.connect(dialog.accept)
            dialog_layout.addWidget(close_button)
            dialog.exec()

        def error(message: str, exc: Exception) -> None:
            QMessageBox.warning(self, "Avatar não disponível", str(exc) or message)

        self.state.run(work, on_done=done, on_error=error,
                       busy_msg="Baixando miniatura…")

    def _issue_link_clicked(self, url) -> None:
        """Trata links internos de avatar em detalhes de issue."""
        raw = url.toString() if hasattr(url, "toString") else str(url)
        if raw.startswith("octano-avatar://"):
            login = raw.split("//", 1)[1].strip("/")
            self._open_avatar(login)
            return
        self._open(raw)

    def _open(self, url: Optional[str]) -> None:
        """Abre apenas URLs HTTP(S) no navegador e avisa se não for possível."""
        raw = (url or "").strip()
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            QMessageBox.warning(
                self, "Link recusado",
                "Apenas links HTTP/HTTPS são permitidos pelo Octano.")
            return
        if not open_url(raw):
            self.state.error.emit(
                "Navegador", "Não foi possível abrir o navegador do sistema.")

    def _pr_web(self) -> None:
        pr = self._current_row(self.pr_table)
        if pr:
            self._open(pr.get("url"))

    def _create_pr(self, head: str = "") -> None:
        if not self.state.has_repo:
            QMessageBox.information(self, "Novo PR", "Abra um repositório primeiro.")
            return
        if not self.state.gh.installed():
            QMessageBox.information(
                self, "Novo PR",
                "O GitHub CLI (gh) não foi encontrado no PATH. Instale-o e "
                "autentique-se (Conta → Configurar token do GitHub…) para criar PRs.")
            return
        git = self.state.git
        gh = self.state.gh

        def prep():
            branch = git.current_branch_name()
            repo = gh.repo_view()
            default_ref = repo.get("defaultBranchRef") if isinstance(repo, dict) else None
            default = (default_ref.get("name") if isinstance(default_ref, dict) else "")
            if not default:
                default = git.config_get("init.defaultBranch") or "master"
            local, remote = git.branches()
            heads = [b.name for b in local]
            bases = [b.name for b in local]
            for b in remote:
                bases.append(b.name.split("/", 1)[1] if "/" in b.name else b.name)
            bases = list(dict.fromkeys(bases))
            return branch, default, heads, bases

        def ask(data):
            branch, default, heads, bases = data
            default_head = head or branch or (heads[0] if heads else "")
            if not default_head:
                QMessageBox.information(
                    self, "Novo PR",
                    "Não há uma branch de origem com commits para abrir o PR. "
                    "Crie uma branch e faça seus commits primeiro.")
                return
            dlg = _CreatePrDialog(default, default_head, bases=bases, heads=heads,
                                  parent=self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            vals = dlg.values()
            if not vals["title"]:
                QMessageBox.information(self, "Novo PR", "Informe um título.")
                return
            if vals["head"] and vals["head"] == vals["base"]:
                QMessageBox.information(
                    self, "Novo PR",
                    "A branch de origem (head) e a de destino (base) são a mesma. "
                    "Crie o PR a partir de uma branch diferente da base.")
                return
            self.state.run_mutation(
                lambda: gh.pr_create(vals["title"], vals["body"], base=vals["base"],
                                     head=vals["head"], draft=vals["draft"]),
                success_msg="Pull request criado.", busy_msg="Criando PR…")

        self.state.run(prep, on_done=ask, busy_msg="Preparando…")

    # --------------------------------------------------------------- Issues
    def _load_issues(self) -> None:
        if not self.state.has_repo or not self.state.gh.installed():
            return
        gh = self.state.gh
        state = self.issue_state.currentText()
        generation = self._repo_generation
        def on_done(issues: list) -> None:
            if generation == self._repo_generation:
                self._fill_issues(issues)
        self.state.run(lambda: gh.issue_list(state=state), on_done=on_done,
                       busy_msg="Carregando issues…")

    def _fill_issues(self, issues: list) -> None:
        self.issue_table.setSortingEnabled(False)
        self.issue_table.setRowCount(0)
        for it in issues:
            row = self.issue_table.rowCount()
            self.issue_table.insertRow(row)
            num = QTableWidgetItem()
            num.setData(Qt.ItemDataRole.DisplayRole, int(it.get("number") or 0))
            num.setData(Qt.ItemDataRole.UserRole, it)
            self.issue_table.setItem(row, 0, num)
            self.issue_table.setItem(row, 1, QTableWidgetItem(it.get("title", "")))
            self.issue_table.setItem(row, 2, QTableWidgetItem(_login(it.get("author"))))
            self.issue_table.setItem(row, 3, QTableWidgetItem(_labels(it.get("labels"))))
            st = QTableWidgetItem(it.get("state", ""))
            st.setForeground(QBrush(self._state_color(it.get("state", ""))))
            self.issue_table.setItem(row, 4, st)
        self.issue_table.setSortingEnabled(True)
        self._n_issue = sum(1 for it in issues if str(it.get("state", "")).upper() == "OPEN")
        self._set_subtab_badge(1, "Issues", self._n_issue)
        self._emit_counts()
        self._update_issue_buttons()

    def _on_issue_select(self) -> None:
        self._update_issue_buttons()
        it = self._current_row(self.issue_table)
        if not it:
            self.issue_detail.clear()
            return
        gh = self.state.gh
        num = it.get("number")
        generation = self._repo_generation
        def on_done(detail: dict) -> None:
            if generation == self._repo_generation:
                self._fill_issue_detail(detail)
        self.state.run(lambda: gh.issue_view(num), on_done=on_done,
                       busy_msg="Carregando issue…")

    def _fill_issue_detail(self, it: dict) -> None:
        if "error" in it:
            self.issue_detail.setPlainText(it["error"])
            return
        c = status_color("accent").name()
        body = html.escape(it.get("body", "") or "").replace("\n", "<br>")
        author_login = _login(it.get("author"))
        author_link = (
            f"<a href='octano-avatar://{html.escape(author_login)}'>[avatar]</a> "
            if author_login else ""
        )
        self.issue_detail.setHtml(
            f"<h3 style='color:{c}'>#{it.get('number')} — {html.escape(it.get('title',''))}</h3>"
            f"<p>{author_link}<b>{html.escape(author_login)}</b> · estado: {it.get('state','')}"
            f" · rótulos: {_labels(it.get('labels'))}"
            f" · <a href='{html.escape(it.get('url',''))}'>abrir</a></p><hr>{body}")

    def _issue_toggle(self) -> None:
        it = self._current_row(self.issue_table)
        if not it:
            return
        gh = self.state.gh
        num = it.get("number")
        is_open = (it.get("state", "").upper() == "OPEN")
        fn = (lambda: gh.issue_close(num)) if is_open else (lambda: gh.issue_reopen(num))
        self.state.run_mutation(fn, success_msg=f"Issue #{num} atualizada.",
                                busy_msg="Atualizando issue…")

    def _issue_web(self) -> None:
        it = self._current_row(self.issue_table)
        if it:
            self._open(it.get("url"))

    def _issue_media(self) -> None:
        it = self._current_row(self.issue_table)
        if not it:
            return
        gh = self.state.gh
        num = it.get("number")

        def on_done(detail: dict) -> None:
            if isinstance(detail, dict):
                self._open_media_from_text(detail.get("body", "") or "")

        self.state.run(lambda: gh.issue_view(num), on_done=on_done,
                       busy_msg="Lendo mídia da issue…")

    def _open_media_from_text(self, text: str) -> None:
        """Confirma e abre links de imagem/vídeo como arquivos temporários seguros."""
        import re
        markdown_urls = re.findall(r"!?\[[^\]]*\]\((https?://[^\s)]+)", text or "")
        html_urls = re.findall(r"(?:src|href)=[\"'](https?://[^\"']+)[\"']", text or "", re.I)
        raw_urls = re.findall(r"https?://[^\s)<]+", text or "")
        urls = markdown_urls + html_urls + raw_urls
        candidates = []
        for url in urls:
            url = url.rstrip(".,;:!?)]")
            lower = url.lower()
            if any(lower.endswith(ext) for ext in (
                    ".png", ".jpg", ".jpeg", ".gif", ".webp",
                    ".mp4", ".webm")):
                candidates.append(url)

        candidates = list(dict.fromkeys(candidates))
        if not candidates:
            QMessageBox.information(
                self, "Mídia",
                "Nenhuma imagem ou vídeo seguro foi encontrado nesta issue.")
            return

        url = candidates[0]
        if len(candidates) > 1:
            url, ok = QInputDialog.getItem(
                self, "Abrir mídia", "Mídia encontrada:", candidates, 0, False)
            if not ok:
                return

        confirm = QMessageBox.question(
            self, "Abrir mídia temporária",
            "A mídia será baixada para uma pasta privada temporária e aberta "
            "apenas com um visualizador externo. O arquivo será removido ao fechar "
            "o Octano. Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if confirm != QMessageBox.StandardButton.Yes:
            return

        from ..core.media import UnsafeMediaError, download

        def work():
            return download(url)

        def done(result):
            path, kind, mime = result
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                QMessageBox.warning(
                    self, "Não foi possível abrir",
                    f"A mídia foi baixada em: {path}")

        def error(message: str, exc: Exception) -> None:
            if isinstance(exc, UnsafeMediaError):
                QMessageBox.warning(self, "Mídia recusada", str(exc))
            else:
                QMessageBox.warning(self, "Erro ao baixar mídia", message)

        self.state.run(work, on_done=done, on_error=error,
                       busy_msg="Baixando mídia temporária…")

    def _create_issue(self) -> None:
        if not self.state.has_repo or not self.state.gh.installed():
            return
        gh = self.state.gh

        def ask(labels: list) -> None:
            dlg = _CreateIssueDialog(labels=labels, parent=self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            vals = dlg.values()
            if not vals["title"]:
                QMessageBox.information(self, "Nova issue", "Informe um título.")
                return

            valid_names = {str(label.get("name", "")).strip() for label in labels}
            selected_names = [name.strip() for name in vals["labels"].split(",") if name.strip()]
            invalid = [name for name in selected_names if name not in valid_names]
            if invalid:
                QMessageBox.warning(
                    self, "Rótulo inválido",
                    "Os seguintes rótulos não existem neste repositório:\n- "
                    + "\n- ".join(invalid)
                    + "\n\nSelecione apenas rótulos disponíveis.")
                return

            self.state.run_mutation(
                lambda: gh.issue_create(vals["title"], vals["body"], labels=vals["labels"]),
                success_msg="Issue criada.", busy_msg="Criando issue…")

        self.state.run(lambda: gh.label_list(limit=100), on_done=ask,
                       busy_msg="Consultando rótulos disponíveis…")

    # --------------------------------------------------------------- Runs
    def _load_runs(self) -> None:
        if not self.state.has_repo or not self.state.gh.installed():
            return
        gh = self.state.gh
        self.state.run(gh.run_list, on_done=self._fill_runs, busy_msg="Carregando execuções…")

    def show_runs(self) -> None:
        """Vai para a sub-aba Workflows e recarrega as execuções."""
        self.tabs.setCurrentIndex(2)
        self._load_runs()

    def start_create_pr(self, head: str = "") -> None:
        """Vai para Pull Requests e inicia a criação, opcionalmente com head fixa."""
        self.tabs.setCurrentIndex(0)
        self._create_pr(head=head)

    def open_pr_for(self, branch: str) -> Optional[dict]:
        """PR aberto cuja head é `branch` (dos PRs carregados), ou None."""
        if not branch:
            return None
        return self._open_pr_heads.get(branch)

    def show_pr(self, pr: dict) -> None:
        """Vai para a sub-aba Pull Requests e seleciona o PR informado."""
        self.tabs.setCurrentIndex(0)
        num = (pr or {}).get("number")
        for row in range(self.pr_table.rowCount()):
            item = self.pr_table.item(row, 0)
            data = item.data(Qt.ItemDataRole.UserRole) if item else None
            if data and data.get("number") == num:
                self.pr_table.selectRow(row)
                break

    def reload_runs(self) -> None:
        """Recarrega as execuções sem trocar de aba (para o run novo aparecer)."""
        self._load_runs()

    def _fill_runs(self, runs: list) -> None:
        runs = runs or []
        prev = self._current_row(self.run_table)
        prev_id = prev.get("databaseId") if prev else None

        self.run_table.blockSignals(True)
        self.run_table.setSortingEnabled(False)
        self.run_table.setRowCount(0)
        for r in runs:
            row = self.run_table.rowCount()
            self.run_table.insertRow(row)
            concl = r.get("conclusion") or r.get("status") or ""
            # chave: em-andamento primeiro (rank 0), depois mais recente no topo.
            rank = 0 if self._is_active(r) else 1
            st = _RunSortItem(self._run_icon(r) + " " + concl,
                              (rank, -self._run_time(r)))
            st.setData(Qt.ItemDataRole.UserRole, r)
            st.setForeground(QBrush(self._run_color(r)))
            self.run_table.setItem(row, 0, st)
            self.run_table.setItem(row, 1, QTableWidgetItem(r.get("workflowName", r.get("name", ""))))
            self.run_table.setItem(row, 2, QTableWidgetItem(r.get("displayTitle", "")))
            self.run_table.setItem(row, 3, QTableWidgetItem(r.get("headBranch", "")))
            self.run_table.setItem(row, 4, QTableWidgetItem(r.get("event", "")))
            self.run_table.setItem(row, 5, QTableWidgetItem((r.get("createdAt") or "")[:19].replace("T", " ")))
        self.run_table.setSortingEnabled(True)
        # Enquanto o usuário não escolher uma coluna, força o padrão: em-progresso
        # no topo e, depois, as mais recentes (coluna 0 ascendente + chave custom).
        if not self._run_sorted_by_user:
            self.run_table.sortItems(0, Qt.SortOrder.AscendingOrder)
        self.run_table.blockSignals(False)

        self._n_run = sum(1 for r in runs if self._is_active(r))
        self._set_subtab_badge(2, "Workflows", self._n_run)
        self._emit_counts()
        # Após a ordenação, acha a linha a selecionar: mantém a seleção anterior
        # ou cai no topo (execução em progresso). selectRow dispara _on_run_select,
        # que já exibe o detalhe na tela.
        target = 0
        if prev_id is not None:
            for row in range(self.run_table.rowCount()):
                r = self.run_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
                if r and r.get("databaseId") == prev_id:
                    target = row
                    break
        if self.run_table.rowCount():
            self.run_table.selectRow(target)
        else:
            self.run_detail.clear()
        self._update_run_buttons()

    @staticmethod
    def _is_active(r: dict) -> bool:
        """Indica se a execução ainda está na fila ou em andamento."""
        return str(r.get("status", "")).lower() in (
            "queued", "in_progress", "waiting", "requested", "pending")

    @staticmethod
    def _run_time(r: dict) -> float:
        s = (r.get("createdAt") or "").replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(s).timestamp()
        except ValueError:
            return 0.0

    @staticmethod
    def _run_icon(r: dict) -> str:
        concl = (r.get("conclusion") or "").lower()
        status = (r.get("status") or "").lower()
        if status in ("in_progress", "queued", "waiting", "pending"):
            return "●"
        return {"success": "✔", "failure": "✖", "cancelled": "⊘",
                "skipped": "»"}.get(concl, "•")

    def _run_color(self, r: dict):
        concl = (r.get("conclusion") or "").lower()
        status = (r.get("status") or "").lower()
        if status in ("in_progress", "queued", "waiting", "pending"):
            return status_color("warn")
        if concl == "success":
            return status_color("ok")
        if concl in ("failure", "cancelled", "timed_out"):
            return status_color("error")
        return status_color("muted")

    def _on_run_select(self) -> None:
        self._update_run_buttons()
        r = self._current_row(self.run_table)
        if not r:
            return
        gh = self.state.gh
        rid = r.get("databaseId")
        self.state.run(lambda: gh.run_view(rid),
                       on_done=lambda t: self.run_detail.setPlainText(t),
                       busy_msg="Carregando execução…")

    def _run_log(self) -> None:
        r = self._current_row(self.run_table)
        if not r:
            return
        gh = self.state.gh
        rid = r.get("databaseId")
        self.run_detail.setPlainText("Carregando log…")
        self.state.run(lambda: gh.run_view_log(rid),
                       on_done=lambda t: self.run_detail.setPlainText(t or "(log vazio)"),
                       busy_msg="Baixando log…")

    def _run_log_failed(self) -> None:
        r = self._current_row(self.run_table)
        if not r:
            return
        gh = self.state.gh
        rid = r.get("databaseId")
        self.run_detail.setPlainText("Carregando log da falha…")
        self.state.run(
            lambda: gh.run_view_log_failed(rid),
            on_done=lambda t: self.run_detail.setPlainText(
                t or "(nenhum passo com falha — a execução pode não ter falhado)"),
            busy_msg="Baixando log da falha…")

    def _run_rerun(self) -> None:
        r = self._current_row(self.run_table)
        if not r:
            return
        gh = self.state.gh
        rid = r.get("databaseId")
        self.state.run_mutation(lambda: gh.run_rerun(rid),
                                success_msg="Reexecução solicitada.", busy_msg="Reexecutando…")

    def _run_cancel(self) -> None:
        r = self._current_row(self.run_table)
        if not r:
            return
        gh = self.state.gh
        rid = r.get("databaseId")
        self.state.run_mutation(lambda: gh.run_cancel(rid),
                                success_msg="Execução cancelada.", busy_msg="Cancelando…")

    def _run_web(self) -> None:
        r = self._current_row(self.run_table)
        if r:
            self._open(r.get("url"))

    # --------------------------------------------------------------- Repo
    def _load_repo(self) -> None:
        if not self.state.has_repo or not self.state.gh.installed():
            return
        gh = self.state.gh
        git = self.state.git

        def work():
            return {
                "repo": gh.repo_view(),
                "auth": gh.auth_status(),
                "contributors": gh.repo_contributors(limit=20),
                "remote_commits": gh.repo_commit_count(),
                "overview": git.overview(),
            }

        self.state.run(work, on_done=self._fill_repo, busy_msg="Consultando GitHub…")

    def _fill_repo(self, data: dict) -> None:
        repo = data["repo"]
        auth = html.escape(data["auth"])
        if "error" in repo:
            self.repo_info.setHtml(
                f"<p>Não foi possível ler o repositório remoto:</p>"
                f"<pre>{html.escape(repo['error'])}</pre>"
                f"<h4>Autenticação</h4><pre>{auth}</pre>")
            return

        c = status_color("accent").name()
        owner = _login(repo.get("owner"))
        name = repo.get("name", "")
        default = repo.get("defaultBranchRef") or {}
        overview = data.get("overview") or {}
        contributors = data.get("contributors") or []
        remote_commits = data.get("remote_commits") or 0
        local_commits = int(overview.get("total_commits") or 0)
        displayed_commits = remote_commits or local_commits

        languages = repo.get("languages") or []
        language_names = []
        for item in languages:
            node = item.get("node") if isinstance(item, dict) else None
            if isinstance(node, dict) and node.get("name"):
                language_names.append(node["name"])
        if not language_names:
            primary = repo.get("primaryLanguage") or {}
            if isinstance(primary, dict) and primary.get("name"):
                language_names.append(primary["name"])

        topics = repo.get("repositoryTopics") or []
        topic_names = []
        for item in topics:
            if isinstance(item, dict) and isinstance(item.get("topic"), dict):
                topic_names.append(item["topic"].get("name", ""))
            elif isinstance(item, dict) and item.get("name"):
                topic_names.append(item["name"])

        license_info = repo.get("licenseInfo") or {}
        license_name = license_info.get("name", "") if isinstance(license_info, dict) else ""
        default_name = default.get("name", "") if isinstance(default, dict) else ""

        def short_date(value: str) -> str:
            return html.escape((value or "")[:10]) if value else "—"

        local_authors = overview.get("authors") or []
        author_rows = ""
        for author in local_authors[:12]:
            name_value = html.escape(author.get("name", ""))
            email = html.escape(author.get("email", ""))
            count = int(author.get("commits") or 0)
            author_rows += (
                f"<li><b>{name_value}</b>"
                + (f" <span style='opacity:.7'>&lt;{email}&gt;</span>" if email else "")
                + f" — {count} commit(s)</li>"
            )

        remote_rows = ""
        for contributor in contributors[:12]:
            login = html.escape(contributor.get("login", ""))
            count = int(contributor.get("contributions") or 0)
            profile = html.escape(contributor.get("html_url", ""))
            avatar = html.escape(contributor.get("avatar_url", ""))
            remote_rows += (
                f"<li>"
                + (f"<a href='octano-avatar://{login}' style='text-decoration:none'>[miniatura]</a> "
                   if avatar else "")
                + (f"<a href='{profile}'>{login}</a>" if profile else login)
                + f" — {count} contribuição(ões)</li>"
            )

        self.repo_info.setHtml(
            f"<h2 style='color:{c}'>{html.escape(owner)}/{html.escape(name)}</h2>"
            f"<p>{html.escape(repo.get('description','') or 'Sem descrição.')}</p>"
            f"<p><a href='{html.escape(repo.get('url',''))}'>{html.escape(repo.get('url',''))}</a></p>"

            f"<h3>Visão geral</h3><table width='100%' cellspacing='8'>"
            f"<tr>"
            f"<td><b>Commits</b><br>{displayed_commits}</td>"
            f"<td><b>Commits locais na HEAD</b><br>{int(overview.get('current_commits') or 0)}</td>"
            f"<td><b>Stars</b><br>{repo.get('stargazerCount',0)}</td>"
            f"<td><b>Forks</b><br>{repo.get('forkCount',0)}</td>"
            f"</tr><tr>"
            f"<td><b>Branches</b><br>{int(overview.get('branches') or 0)}</td>"
            f"<td><b>Tags</b><br>{int(overview.get('tags') or 0)}</td>"
            f"<td><b>Stashes</b><br>{int(overview.get('stashes') or 0)}</td>"
            f"<td><b>Arquivos rastreados</b><br>{int(overview.get('tracked_files') or 0)}</td>"
            f"</tr></table>"

            f"<h3>Detalhes do repositório</h3><ul>"
            f"<li>Visibilidade: {html.escape(str(repo.get('visibility','')))}</li>"
            f"<li>Branch padrão: {html.escape(default_name)}</li>"
            f"<li>Fork: {'sim' if repo.get('isFork') else 'não'} · Arquivado: {'sim' if repo.get('isArchived') else 'não'} · Privado: {'sim' if repo.get('isPrivate') else 'não'}</li>"
            f"<li>Linguagens: {html.escape(', '.join(language_names) if language_names else '—')}</li>"
            f"<li>Licença: {html.escape(license_name or '—')}</li>"
            f"<li>Tópicos: {html.escape(', '.join(topic_names) if topic_names else '—')}</li>"
            f"<li>Criado em: {short_date(repo.get('createdAt'))} · Atualizado em: {short_date(repo.get('updatedAt'))} · Último push: {short_date(repo.get('pushedAt'))}</li>"
            f"</ul>"

            f"<h3>Contribuidores no GitHub</h3>"
            f"<ul>{remote_rows or '<li>Não disponível.</li>'}</ul>"

            f"<h3>Autores no histórico local</h3>"
            f"<ul>{author_rows or '<li>Não disponível.</li>'}</ul>"

            f"<h4>Autenticação</h4><pre>{auth}</pre>")

    # ------------------------------------------------------- botões por seleção
    def _update_pr_buttons(self) -> None:
        on = self._current_row(self.pr_table) is not None
        for b in (self.pr_checkout_btn, self.pr_merge_btn,
                  self.pr_close_btn, self.pr_web_btn):
            b.setEnabled(on)

    def _update_issue_buttons(self) -> None:
        on = self._current_row(self.issue_table) is not None
        for b in (self.issue_close_btn, self.issue_media_btn, self.issue_web_btn):
            b.setEnabled(on)

    def _update_run_buttons(self) -> None:
        on = self._current_row(self.run_table) is not None
        for b in (self.run_log_btn, self.run_failed_btn, self.run_rerun_btn,
                  self.run_cancel_btn, self.run_web_btn):
            b.setEnabled(on)

    # ------------------------------------------------------------ utilitário
    @staticmethod
    def _current_row(table: QTableWidget) -> Optional[dict]:
        """Devolve o dicionário associado à linha selecionada."""
        items = table.selectedItems()
        if not items:
            return None
        return table.item(items[0].row(), 0).data(Qt.ItemDataRole.UserRole)

    @staticmethod
    def _state_color(state: str):
        s = state.upper()
        if s == "OPEN":
            return status_color("ok")
        if s == "MERGED":
            return status_color("accent")
        if s == "CLOSED":
            return status_color("error")
        return status_color("muted")
