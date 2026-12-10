"""Janela principal: orquestra os painéis e a barra de estado/ações."""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, QEvent, QTimer
from PySide6.QtGui import QAction, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QSystemTrayIcon, QTabWidget, QToolBar,
    QToolButton, QVBoxLayout, QWidget,
)

from ..core.i18n import t, translate_tree
from ..core.state import AppState
from .branch_panel import BranchPanel
from .conflict_dialog import ConflictDialog
from ..core.notifier import Notifier
from .dashboard import DashboardPanel
from .gh_panel import GhPanel
from .guide_dialog import GitGuideDialog
from .repo_browser import RepoBrowserDialog
from .history_panel import HistoryPanel
from .log_panel import LogPanel
from .status_panel import StatusPanel
from .terminal import TerminalPanel
from .theme import app_icon, icon, status_color, tray_icon
from .token_dialog import TokenDialog


class _CloneDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Clonar repositório")
        self.setMinimumWidth(560)
        form = QFormLayout(self)
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://github.com/usuario/repo.git  ou  gh:usuario/repo")
        self.dest = QLineEdit(os.path.expanduser("~"))
        browse = QDialogButtonBox()
        pick = browse.addButton("Escolher pasta…", QDialogButtonBox.ButtonRole.ActionRole)
        pick.clicked.connect(self._pick)
        form.addRow("URL:", self.url)
        form.addRow("Destino (pasta pai):", self.dest)
        form.addRow("", browse)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        translate_tree(self)

    def _pick(self) -> None:
        d = QFileDialog.getExistingDirectory(self, t("Pasta de destino"), self.dest.text())
        if d:
            self.dest.setText(d)


class MainWindow(QMainWindow):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.setWindowTitle("Git + GitHub — Gerenciador")
        self.setWindowIcon(app_icon())
        self.resize(1360, 860)
        self._build_panels()
        self._build_toolbar()
        self._build_notifications()
        self._build_menu()
        self._build_statusbar()
        self._connect_state()

    # ------------------------------------------------------------- montagem
    def _build_panels(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.dashboard = DashboardPanel(self.state)
        self.status_panel = StatusPanel(self.state)
        self.history_panel = HistoryPanel(self.state)
        self.branch_panel = BranchPanel(self.state)
        self.gh_panel = GhPanel(self.state)
        self.terminal = TerminalPanel(self.state)
        self.log_panel = LogPanel(self.state)
        self.tabs.addTab(self.dashboard, icon("dashboard-show", "view-statistics"), "Visão geral")
        self.tabs.addTab(self.status_panel, icon("vcs-commit", "document-edit"), "Alterações")
        self.tabs.addTab(self.history_panel, icon("vcs-branch", "view-history"), "Histórico")
        self.tabs.addTab(self.branch_panel, icon("vcs-branch", "network-workgroup"), "Ramos")
        self.tabs.addTab(self.gh_panel, icon("github", "applications-internet"), "GitHub")
        self.tabs.addTab(self.terminal, icon("utilities-terminal", "terminal"), "Terminal")
        self.tabs.addTab(self.log_panel, icon("view-list-text", "text-x-log"), "Registro")

        # Botão de ajuda contextual, sempre visível no canto das abas.
        self.tab_help_btn = QToolButton()
        self.tab_help_btn.setAutoRaise(True)
        self.tab_help_btn.setIcon(icon("help-contextual", "help-contents", "help-browser"))
        self.tab_help_btn.setText("Ajuda")
        self.tab_help_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.tab_help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_help_btn.clicked.connect(self._help_for_current_tab)
        self.tabs.setCornerWidget(self.tab_help_btn, Qt.Corner.TopRightCorner)
        self.tabs.currentChanged.connect(self._update_tab_help)
        self._update_tab_help(self.tabs.currentIndex())

        container = QWidget()
        cv = QVBoxLayout(container)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        cv.addWidget(self._build_repo_header())
        cv.addWidget(self._build_conflict_banner())
        cv.addWidget(self.tabs, 1)
        self.setCentralWidget(container)

    def _build_repo_header(self) -> QFrame:
        """Faixa no topo indicando, em destaque, o repositório aberto."""
        hi = self.palette().color(QPalette.ColorRole.Highlight)
        rgb = f"{hi.red()}, {hi.green()}, {hi.blue()}"
        self.repo_header = QFrame()
        self.repo_header.setObjectName("repoHeader")
        self.repo_header.setStyleSheet(
            f"#repoHeader {{ background: rgba({rgb}, 26); "
            f"border-bottom: 1px solid rgba({rgb}, 90); }}")
        h = QHBoxLayout(self.repo_header)
        h.setContentsMargins(12, 7, 12, 7)
        h.setSpacing(10)
        self.repo_icon = QLabel()
        self.repo_icon.setPixmap(icon("folder-git", "folder").pixmap(22, 22))
        h.addWidget(self.repo_icon)
        self.repo_title_lbl = QLabel(t("Nenhum repositório aberto"))
        self.repo_title_lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
        h.addWidget(self.repo_title_lbl)
        self.repo_branch_lbl = QLabel("")
        self.repo_branch_lbl.setStyleSheet(
            f"color: {hi.name()}; font-weight: bold; padding: 1px 9px; "
            f"border: 1px solid rgba({rgb}, 120); border-radius: 9px;")
        self.repo_branch_lbl.setVisible(False)
        h.addWidget(self.repo_branch_lbl)
        h.addStretch(1)
        self.repo_path_lbl = QLabel("")
        self.repo_path_lbl.setStyleSheet(
            f"color: {status_color('muted').name()}; font-size: 11px;")
        h.addWidget(self.repo_path_lbl)
        return self.repo_header

    def _build_conflict_banner(self) -> QFrame:
        warn = status_color("warn")
        bg = f"rgba({warn.red()}, {warn.green()}, {warn.blue()}, 36)"
        self.banner = QFrame()
        self.banner.setObjectName("conflictBanner")
        self.banner.setStyleSheet(
            f"#conflictBanner {{ background: {bg}; "
            f"border-left: 3px solid {warn.name()}; }}")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 5, 10, 5)
        self.banner_label = QLabel()
        bl.addWidget(self.banner_label, 1)
        resolve = QPushButton("Resolver conflitos")
        resolve.clicked.connect(self._resolve_conflicts)
        abort = QPushButton("Abortar merge")
        abort.clicked.connect(self._abort_merge)
        dismiss = QPushButton("Dispensar")
        dismiss.clicked.connect(lambda: self.banner.setVisible(False))
        for b in (resolve, abort, dismiss):
            bl.addWidget(b)
        self.banner.setVisible(False)
        return self.banner

    def _build_toolbar(self) -> None:
        tb = QToolBar("Principal")
        tb.setMovable(False)
        self.addToolBar(tb)

        self.open_action = QAction(icon("folder-open", "document-open"), "Abrir", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.setToolTip("Abrir repositório (Ctrl+O)")
        self.open_action.triggered.connect(self._open_dialog)
        tb.addAction(self.open_action)

        tb.addWidget(QLabel("  Recentes: "))
        self.recent_combo = QComboBox()
        self.recent_combo.setMinimumWidth(320)
        self.recent_combo.activated.connect(self._open_recent)
        tb.addWidget(self.recent_combo)
        self._refill_recent()
        self.state.project_store.changed.connect(self._refill_recent)

        tb.addSeparator()
        act_fetch = QAction(icon("cloud-download", "download", "go-down"), "Fetch", self)
        act_fetch.setShortcut(QKeySequence("Ctrl+Shift+F"))
        act_fetch.setToolTip("Buscar do remoto — git fetch (Ctrl+Shift+F)")
        act_fetch.triggered.connect(lambda: self._quick("fetch"))
        act_pull = QAction(icon("go-down", "arrow-down"), "Pull", self)
        act_pull.setShortcut(QKeySequence("Ctrl+Shift+L"))
        act_pull.setToolTip("Atualizar — git pull (Ctrl+Shift+L)")
        act_pull.triggered.connect(lambda: self._quick("pull"))
        act_push = QAction(icon("go-up", "arrow-up"), "Push", self)
        act_push.setShortcut(QKeySequence("Ctrl+Shift+P"))
        act_push.setToolTip("Enviar — git push (Ctrl+Shift+P)")
        act_push.triggered.connect(lambda: self._quick("push"))
        tb.addAction(act_fetch)
        tb.addAction(act_pull)
        tb.addAction(act_push)
        tb.addSeparator()
        act_refresh = QAction(icon("view-refresh"), "Atualizar", self)
        act_refresh.setShortcut(QKeySequence("F5"))
        act_refresh.setToolTip("Atualizar tudo (F5)")
        act_refresh.triggered.connect(self.state.refresh_requested.emit)
        tb.addAction(act_refresh)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def _build_menu(self) -> None:
        bar = self.menuBar()
        m_repo = bar.addMenu("&Repositório")
        a_open = QAction(icon("folder-open", "document-open"), "Abrir…", self)
        a_open.setShortcut(QKeySequence.StandardKey.Open)
        a_open.triggered.connect(self._open_dialog)
        a_clone = QAction(icon("folder-download", "download"), "Clonar…", self)
        a_clone.triggered.connect(self._clone_dialog)
        a_init = QAction(icon("folder-new", "list-add"), "Inicializar aqui…", self)
        a_init.triggered.connect(self._init_dialog)
        m_repo.addActions([a_open, a_clone, a_init])
        m_repo.addSeparator()
        a_browse = QAction(icon("github", "applications-internet"),
                           "Meus repositórios (GitHub)…", self)
        a_browse.setShortcut(QKeySequence("Ctrl+Shift+R"))
        a_browse.triggered.connect(self._open_repo_browser)
        m_repo.addAction(a_browse)
        self.recent_menu = m_repo.addMenu("Recentes")
        self._refill_recent_menu()
        m_repo.addSeparator()
        a_quit = QAction("Sair", self)
        a_quit.setShortcut(QKeySequence.StandardKey.Quit)
        a_quit.triggered.connect(self.close)
        m_repo.addAction(a_quit)

        m_act = bar.addMenu("&Ações")
        for text, key, ic in (("Fetch", "fetch", "cloud-download"),
                              ("Pull", "pull", "go-down"),
                              ("Pull --rebase", "pull-rebase", "go-down"),
                              ("Push", "push", "go-up"),
                              ("Push --force-with-lease", "push-force", "go-up")):
            a = QAction(icon(ic), text, self)
            a.triggered.connect(lambda _c=False, k=key: self._quick(k))
            m_act.addAction(a)
        m_act.addSeparator()
        a_conflicts = QAction(icon("vcs-conflicting", "dialog-warning"), "Resolver conflitos…", self)
        a_conflicts.triggered.connect(self._resolve_conflicts)
        m_act.addAction(a_conflicts)

        m_account = bar.addMenu("&Conta")
        a_token = QAction(icon("security-high", "dialog-password"),
                          "Configurar token do GitHub…", self)
        a_token.triggered.connect(self._configure_token)
        m_account.addAction(a_token)
        a_identity = QAction(icon("user-identity", "contact-new"),
                             "Configurar identidade (nome/e-mail)…", self)
        a_identity.triggered.connect(self._configure_identity)
        m_account.addAction(a_identity)

        m_view = bar.addMenu("&Ver")
        for i, name in enumerate(["Visão geral", "Alterações", "Histórico",
                                  "Ramos", "GitHub", "Terminal", "Registro"]):
            a = QAction(name, self)
            a.setShortcut(QKeySequence(f"Ctrl+{i+1}"))
            a.triggered.connect(lambda _c=False, idx=i: self.tabs.setCurrentIndex(idx))
            m_view.addAction(a)

        m_notif = bar.addMenu("&Notificações")
        self.notif_enable_act = QAction("Ativar notificações", self)
        self.notif_enable_act.setCheckable(True)
        self.notif_enable_act.toggled.connect(self._toggle_notifications)
        m_notif.addAction(self.notif_enable_act)
        m_notif.addSeparator()
        self.notif_push_act = QAction("Avisar sobre pushes nos meus repositórios", self)
        self.notif_push_act.setCheckable(True)
        self.notif_push_act.setChecked(True)
        self.notif_push_act.toggled.connect(
            lambda on: setattr(self.notifier, "watch_pushes", on))
        m_notif.addAction(self.notif_push_act)
        self.notif_wf_act = QAction("Avisar sobre workflows (repositório atual)", self)
        self.notif_wf_act.setCheckable(True)
        self.notif_wf_act.setChecked(True)
        self.notif_wf_act.toggled.connect(
            lambda on: setattr(self.notifier, "watch_workflows", on))
        m_notif.addAction(self.notif_wf_act)
        m_notif.addSeparator()
        a_check = QAction("Verificar agora", self)
        a_check.triggered.connect(lambda: self.notifier._tick())
        m_notif.addAction(a_check)

        m_help = bar.addMenu("A&juda")
        a_guide = QAction(icon("help-contents", "help-browser"), "Guia do Git…", self)
        a_guide.setShortcut(QKeySequence.StandardKey.HelpContents)  # F1
        a_guide.triggered.connect(lambda: self._open_guide())
        m_help.addAction(a_guide)
        m_help.addSeparator()
        a_about = QAction("Sobre", self)
        a_about.triggered.connect(self._about)
        m_help.addAction(a_about)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self.repo_label = QLabel("Nenhum repositório aberto")
        self.repo_label.setStyleSheet("font-weight: bold;")
        sb.addWidget(self.repo_label)
        self.branch_label = QLabel("")
        sb.addWidget(self.branch_label)
        self.busy_label = QLabel("")
        self.busy_label.setStyleSheet(f"color: {status_color('accent').name()};")
        sb.addPermanentWidget(self.busy_label)
        self.spinner = QProgressBar()
        self.spinner.setRange(0, 0)
        self.spinner.setMaximumWidth(140)
        self.spinner.setVisible(False)
        sb.addPermanentWidget(self.spinner)

    def _connect_state(self) -> None:
        self.state.repo_opened.connect(self._on_repo_opened)
        self.state.repo_invalid.connect(self._on_repo_invalid)
        self.state.refresh_requested.connect(self._update_header)
        self.state.busy_changed.connect(self._on_busy)
        self.state.status_message.connect(lambda t, ms: self.statusBar().showMessage(t, ms))
        self.state.error.connect(self._on_error)

    # ------------------------------------------------------------- repositório
    def _open_dialog(self) -> None:
        start = self.state.repo_root or os.path.expanduser("~")
        d = QFileDialog.getExistingDirectory(self, "Abrir repositório git", start)
        if d:
            self.state.open_repo(d)

    def _open_recent(self, index: int) -> None:
        path = self.recent_combo.itemData(index)
        if not path:
            return
        # Abre fora do sinal 'activated': abrir o repo dispara _refill_recent,
        # que recria o combo — recriá-lo durante o próprio sinal bagunça a seleção.
        self.recent_combo.setCurrentIndex(0)
        QTimer.singleShot(0, lambda p=path: self.state.open_repo(p))

    def _clone_dialog(self) -> None:
        dlg = _CloneDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        url = dlg.url.text().strip()
        parent_dir = dlg.dest.text().strip()
        if not url or not parent_dir:
            return
        name = url.rstrip("/").split("/")[-1]
        if name.endswith(".git"):
            name = name[:-4]
        dest = os.path.join(parent_dir, name)
        git = self.state.git

        def work():
            return git.clone(url, dest)

        def done(_r):
            self.state.status_message.emit(t("Clone concluído."), 4000)
            self.state.open_repo(dest)

        self.state.run(work, on_done=done, busy_msg=f"{t('Clonando')} {url}…")

    def _init_dialog(self) -> None:
        d = QFileDialog.getExistingDirectory(self, t("Pasta para inicializar"),
                                             os.path.expanduser("~"))
        if not d:
            return
        git = self.state.git

        def work():
            return git.init(d)

        def done(_r):
            self.state.open_repo(d)

        self.state.run(work, on_done=done, busy_msg=t("Inicializando repositório…"))

    def _on_repo_opened(self, root: str) -> None:
        name = os.path.basename(root) or root
        self.repo_label.setText(name)
        self.repo_label.setToolTip(root)
        self.repo_title_lbl.setText(name)
        self.repo_title_lbl.setToolTip(root)
        self.repo_path_lbl.setText(root)
        self.repo_path_lbl.setToolTip(root)
        self.setWindowTitle(f"{name} — Git + GitHub")
        self._update_header()

    def _on_repo_invalid(self, path: str) -> None:
        ret = QMessageBox.question(
            self, t("Não é um repositório"),
            f"'{path}' {t('não é um repositório git.')}\n{t('Deseja inicializar um aqui?')}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret == QMessageBox.StandardButton.Yes:
            git = self.state.git
            self.state.run(lambda: git.init(path),
                           on_done=lambda _r: self.state.open_repo(path),
                           busy_msg=t("Inicializando…"))

    def _update_header(self) -> None:
        if not self.state.has_repo:
            return
        git = self.state.git

        def work():
            s = git.status()
            return s

        def done(s):
            txt = f"  ⎇ {s.branch or '(detached)'}"
            if s.upstream:
                tr = []
                if s.ahead:
                    tr.append(f"↑{s.ahead}")
                if s.behind:
                    tr.append(f"↓{s.behind}")
                if tr:
                    txt += "  " + " ".join(tr)
            if s.files:
                txt += f"  ·  {len(s.files)} {t('alteração(ões)')}"
            self.branch_label.setText(txt)
            self.repo_branch_lbl.setText(f"⎇ {s.branch or '(detached)'}")
            self.repo_branch_lbl.setVisible(True)
            self._update_conflict_banner(len(s.conflicted))

        self.state.run(work, on_done=done)

    def _update_conflict_banner(self, count: int) -> None:
        if count > 0:
            self.banner_label.setText(
                f"{t('Merge com conflitos:')} {count} "
                + t("arquivo(s) a resolver antes de concluir."))
            self.banner.setVisible(True)
            self.tabs.setTabIcon(1, icon("vcs-conflicting", "dialog-warning"))
            self.tabs.setTabToolTip(1, f"{count} {t('conflito(s) a resolver')}")
        else:
            self.banner.setVisible(False)
            self.tabs.setTabIcon(1, icon("vcs-commit", "document-edit"))
            self.tabs.setTabToolTip(1, "")

    def _abort_merge(self) -> None:
        if not self._require_repo():
            return
        ret = QMessageBox.warning(
            self, t("Abortar merge"),
            t("Abortar o merge e voltar ao estado anterior? As alterações do merge "
              "serão perdidas."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        git = self.state.git
        self.state.run_mutation(git.merge_abort, t("Merge abortado."), t("Abortando merge…"))

    # ------------------------------------------------------------- ações
    def _quick(self, kind: str) -> None:
        if not self.state.has_repo:
            QMessageBox.information(self, t("Sem repositório"), t("Abra um repositório primeiro."))
            return
        git = self.state.git
        if kind == "fetch":
            self.state.run_mutation(lambda: git.fetch(), t("Fetch concluído."), t("Buscando…"))
        elif kind == "pull":
            self.state.run_mutation(lambda: git.pull(), t("Pull concluído."), t("Atualizando…"))
        elif kind == "pull-rebase":
            self.state.run_mutation(lambda: git.pull(rebase=True), t("Pull --rebase concluído."),
                                    t("Atualizando…"))
        elif kind in ("push", "push-force"):
            force = kind == "push-force"

            def work():
                s = git.status()
                up = not s.upstream
                branch = git.current_branch() if up else ""
                return git.push(set_upstream=up, force_lease=force, branch=branch)

            self.state.run_mutation(work, t("Push enviado."), t("Enviando…"))

    # ------------------------------------------------------------- feedback
    def _on_busy(self, busy: bool, msg: str) -> None:
        self.spinner.setVisible(busy)
        self.busy_label.setText(msg if busy else "")

    def _on_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    def _resolve_conflicts(self) -> None:
        if not self._require_repo():
            return
        ConflictDialog(self.state, self).exec()

    def _configure_token(self) -> None:
        TokenDialog(self.state, self).exec()

    def _configure_identity(self) -> None:
        if not self._require_repo():
            return
        git = self.state.git

        def load():
            return {
                "name": git.config_get("user.name"),
                "email": git.config_get("user.email"),
            }

        def show(cur):
            dlg = QDialog(self)
            dlg.setWindowTitle("Configurar identidade")
            dlg.setMinimumWidth(460)
            form = QFormLayout(dlg)
            name = QLineEdit(cur.get("name", ""))
            email = QLineEdit(cur.get("email", ""))
            glob = QCheckBox("Aplicar globalmente (todos os repositórios)")
            form.addRow("Nome:", name)
            form.addRow("E-mail:", email)
            form.addRow("", glob)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                  | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            form.addRow(bb)
            translate_tree(dlg)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            gname, gemail, is_global = name.text().strip(), email.text().strip(), glob.isChecked()

            def work():
                if gname:
                    git.config_set("user.name", gname, global_scope=is_global)
                if gemail:
                    git.config_set("user.email", gemail, global_scope=is_global)
                return True

            self.state.run_mutation(work, t("Identidade atualizada."), t("Salvando identidade…"))

        self.state.run(load, on_done=show, busy_msg=t("Lendo configuração…"))

    def _require_repo(self) -> bool:
        if not self.state.has_repo:
            QMessageBox.information(self, t("Sem repositório"), t("Abra um repositório primeiro."))
            return False
        return True

    def _about(self) -> None:
        QMessageBox.about(
            self, t("Sobre"),
            t("<h3>Git + GitHub — Gerenciador</h3>"
              "<p>Aplicativo PySide6 para KDE Plasma: gerenciamento completo de "
              "git e GitHub CLI, com diffs finos, histórico, ramos, terminal "
              "interativo e registro de comandos.</p>"))

    def _open_guide(self, topic: Optional[str] = None) -> None:
        if getattr(self, "_guide", None) is None:
            self._guide = GitGuideDialog(self.state, self)
        if topic:
            self._guide.show_topic(topic)
        self._guide.show()
        self._guide.raise_()
        self._guide.activateWindow()

    # Para cada aba: (rótulo da seção, tópico do guia a abrir).
    _TAB_HELP = [
        ("Visão geral", "conceitos"),
        ("Alterações", "dia-a-dia"),
        ("Histórico", "desfazer"),
        ("Ramos", "branches"),
        ("GitHub", "remoto"),
        ("Terminal", "dia-a-dia"),
        ("Registro", "dia-a-dia"),
    ]

    def _update_tab_help(self, index: int) -> None:
        if 0 <= index < len(self._TAB_HELP):
            name, _topic = self._TAB_HELP[index]
            self.tab_help_btn.setToolTip(f"{t('Ajuda sobre:')} {t(name)}")

    def _help_for_current_tab(self) -> None:
        idx = self.tabs.currentIndex()
        topic = self._TAB_HELP[idx][1] if 0 <= idx < len(self._TAB_HELP) else None
        self._open_guide(topic)

    def _open_repo_browser(self) -> None:
        if getattr(self, "_repo_browser", None) is None:
            self._repo_browser = RepoBrowserDialog(self.state, self)
        self._repo_browser.show()
        self._repo_browser.raise_()
        self._repo_browser.activateWindow()

    # ---------------------------------------------------------- notificações
    def _build_notifications(self) -> None:
        self.notifier = Notifier(self.state, self)
        self.notifier.notify.connect(self._show_notification)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(tray_icon(), self)
            self.tray.setToolTip(t("Git + GitHub — Gerenciador"))
            self.tray.show()

    def _toggle_notifications(self, on: bool) -> None:
        self.notifier.set_enabled(on)
        if on:
            msg = t("Notificações ativadas: avisaremos sobre pushes nos seus "
                    "repositórios e execuções de workflow (verificação a cada "
                    "{n} min).").format(n=self.notifier.interval_min)
        else:
            msg = t("Notificações desativadas.")
        self.state.status_message.emit(msg, 5000)

    def _show_notification(self, title: str, body: str) -> None:
        if self.tray is not None:
            self.tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 8000)
        else:
            self.state.status_message.emit(f"{title}: {body}", 8000)

    # ------------------------------------------------------------- recentes
    def _refill_recent(self) -> None:
        self.recent_combo.blockSignals(True)
        self.recent_combo.clear()
        self.recent_combo.addItem(t("— selecionar —"), None)
        for p in self.state.project_store.recent():
            if not os.path.isdir(p["path"]):
                continue
            self.recent_combo.addItem(f"{p['name']}  ({p['path']})", p["path"])
        self.recent_combo.setCurrentIndex(0)
        self.recent_combo.blockSignals(False)
        if hasattr(self, "recent_menu"):
            self._refill_recent_menu()

    def _refill_recent_menu(self) -> None:
        self.recent_menu.clear()
        recents = self.state.project_store.recent()
        if not recents:
            a = QAction(t("(vazio)"), self)
            a.setEnabled(False)
            self.recent_menu.addAction(a)
            return
        for p in recents:
            if not os.path.isdir(p["path"]):
                continue
            a = QAction(p["path"], self)
            a.triggered.connect(lambda _c=False, path=p["path"]: self.state.open_repo(path))
            self.recent_menu.addAction(a)

    # ------------------------------------------------------------- sistema
    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - API Qt
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self.status_panel.diff.refresh_palette()
            self.history_panel.diff.refresh_palette()
        super().changeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        self.notifier.set_enabled(False)
        if self.tray is not None:
            self.tray.hide()
        self.terminal.shutdown()
        self.state.session_log.close()
        super().closeEvent(event)
