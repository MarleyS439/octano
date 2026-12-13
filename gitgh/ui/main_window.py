"""Janela principal: orquestra os painéis e a barra de estado/ações."""
from __future__ import annotations

import json
import os
import time
from typing import Optional

from PySide6.QtCore import Qt, QEvent, QFileSystemWatcher, QSettings, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCursor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QProgressBar, QPushButton, QSystemTrayIcon, QTabWidget, QToolBar,
    QToolButton, QVBoxLayout, QWidget,
)

from ..core.editors import (
    Editor, detect_editors, editor_from_path, editor_icon, open_in_editor,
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
from .widgets import SuggestionBar, set_tab_badge

# Ramos tratados como "base" (não sugerimos abrir PR a partir deles).
_BASE_BRANCHES = {"main", "master", "develop", "trunk", "stable"}


def _tilde_path(path: str) -> str:
    """Abrevia o diretório home como `~` (omite o nome do usuário)."""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


class _CloneDialog(QDialog):
    """Diálogo para clonar um repositório: URL de origem e pasta de destino."""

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
    """Janela principal: abas, barra de ferramentas, menu e bandeja do sistema."""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.setWindowTitle("Octano")
        self.setWindowIcon(app_icon())
        self._fit_initial_size()
        self._build_panels()
        self._build_toolbar()
        self._build_notifications()
        self._build_menu()
        self._build_statusbar()
        self._init_auto_refresh()
        self._connect_state()

    # ------------------------------------------------------------- montagem
    def _fit_initial_size(self) -> None:
        """Abre a janela em ~70% da tela, centralizada e sem encostar nas bordas.

        Usa a área disponível (sem barra de tarefas/painéis) e a tela sob o
        cursor, em vez de um tamanho fixo: em telas de 1366×768, 1360×860
        acabava ocupando a tela inteira mesmo sem estar maximizada.
        """
        screen = (QGuiApplication.screenAt(QCursor.pos())
                  or QGuiApplication.primaryScreen())
        if screen is None:
            self.resize(1280, 760)
            return
        self.setScreen(screen)
        avail = screen.availableGeometry()
        width = min(1280, max(900, int(avail.width() * 0.75)))
        height = min(800, max(560, int(avail.height() * 0.72)))
        width = min(width, avail.width())
        height = min(height, avail.height())
        self.resize(width, height)
        self.move(avail.x() + (avail.width() - width) // 2,
                  avail.y() + (avail.height() - height) // 2)

    def _build_panels(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.dashboard = DashboardPanel(self.state)
        self.status_panel = StatusPanel(self.state)
        self.history_panel = HistoryPanel(self.state)
        self.branch_panel = BranchPanel(self.state)
        self.gh_panel = GhPanel(self.state)
        self.gh_panel.open_history.connect(self._show_history_tab)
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
        cv.addWidget(self._build_conflict_banner())
        cv.addWidget(self._build_suggestion_bar())
        cv.addWidget(self.tabs, 1)
        self.setCentralWidget(container)

    def _build_suggestion_bar(self) -> QWidget:
        self.suggestion_bar = SuggestionBar()
        self.suggestion_bar.dismissed.connect(self._on_suggestion_dismissed)
        self.suggestion_bar.help_requested.connect(
            lambda: self._open_guide("fluxo"))
        self._last_push_ts = 0.0
        self._suggestion_key = ""
        self._dismissed_key = ""
        self._wf_recent_run = False  # run detectado no GitHub após o último push
        self._last_status = None     # último RepoStatus, p/ reavaliar a sugestão
        return self.suggestion_bar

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

        self.browse_action = QAction(icon("github", "applications-internet"),
                                     "Meus repositórios", self)
        self.browse_action.setToolTip(
            "Ver todos os seus repositórios do GitHub e clonar (Ctrl+Shift+R)")
        self.browse_action.triggered.connect(self._open_repo_browser)
        tb.addAction(self.browse_action)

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

        tb.addSeparator()
        self._build_editor_button(tb)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    # ----------------------------------------------------- abrir no editor
    def _build_editor_button(self, tb: QToolBar) -> None:
        """Botão 'Abrir no editor' com menu dos editores/IDEs detectados."""
        self._editors = detect_editors() + self._load_custom_editors()
        self.editor_btn = QToolButton()
        self.editor_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.editor_btn.setIcon(icon("applications-development",
                                     "accessories-text-editor"))
        self.editor_btn.setText(t("Abrir no editor"))
        self.editor_btn.setEnabled(False)
        self.editor_btn.setToolTip(t("Abrir o repositório atual em um editor de código"))
        self.editor_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.editor_menu = QMenu(self.editor_btn)
        self.editor_btn.setMenu(self.editor_menu)
        self.editor_btn.clicked.connect(self._editor_main_click)
        self._populate_editor_menu(self.editor_menu)
        tb.addWidget(self.editor_btn)

    def _populate_editor_menu(self, menu: QMenu) -> None:
        menu.clear()
        for ed in self._editors:
            a = QAction(editor_icon(ed), ed.name, self)
            a.triggered.connect(lambda _c=False, e=ed: self._open_in_editor(e))
            menu.addAction(a)
        if self._editors:
            menu.addSeparator()
        other = QAction(icon("list-add", "application-x-executable"),
                        t("Outro aplicativo…"), self)
        other.triggered.connect(self._choose_other_app)
        menu.addAction(other)

    def _refresh_editor_menus(self) -> None:
        self._populate_editor_menu(self.editor_menu)
        if getattr(self, "editor_submenu", None) is not None:
            self._populate_editor_menu(self.editor_submenu)

    def _preferred_editor(self) -> Optional[Editor]:
        if not self._editors:
            return None
        key = QSettings().value("editor/preferred", "")
        for ed in self._editors:
            if ed.key == key:
                return ed
        return self._editors[0]

    def _editor_main_click(self) -> None:
        ed = self._preferred_editor()
        if ed is not None:
            self._open_in_editor(ed)
        else:
            self._choose_other_app()

    def _open_in_editor(self, ed: Editor) -> None:
        if not self.state.has_repo:
            QMessageBox.information(self, t("Sem repositório"), t("Abra um repositório primeiro."))
            return
        QSettings().setValue("editor/preferred", ed.key)
        if open_in_editor(ed, self.state.repo_root):
            self.state.status_message.emit(f"{t('Abrindo no')} {ed.name}…", 4000)
        else:
            QMessageBox.warning(
                self, t("Abrir no editor"),
                f"{t('Não foi possível abrir o editor')}: {ed.name}")

    # -- editores personalizados ("Outro aplicativo…") --
    def _load_custom_editors(self) -> list[Editor]:
        raw = QSettings().value("editor/custom", "")
        out: list[Editor] = []
        if raw:
            try:
                for d in json.loads(raw):
                    out.append(Editor(key=d.get("key", ""), name=d.get("name", ""),
                                      icons=[], argv=list(d.get("argv", [])),
                                      icon_hint=d.get("icon_hint", "")))
            except (ValueError, TypeError):
                pass
        return [e for e in out if e.argv]

    def _save_custom_editor(self, ed: Editor) -> None:
        customs = self._load_custom_editors()
        if any(c.key == ed.key for c in customs):
            return
        customs.append(ed)
        QSettings().setValue("editor/custom", json.dumps(
            [{"key": c.key, "name": c.name, "argv": c.argv, "icon_hint": c.icon_hint}
             for c in customs]))

    def _choose_other_app(self) -> None:
        if not self._require_repo():
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Escolher aplicativo"))
        dlg.setMinimumWidth(520)
        form = QFormLayout(dlg)
        row = QHBoxLayout()
        line = QLineEdit()
        line.setPlaceholderText(t("ex.: code, subl, /usr/bin/gedit ou um arquivo .desktop"))
        browse = QPushButton(t("Procurar…"))
        row.addWidget(line, 1)
        row.addWidget(browse)
        rroww = QWidget()
        rroww.setLayout(row)
        form.addRow(t("Comando, executável ou .desktop:"), rroww)
        remember = QCheckBox(t("Adicionar ao menu (lembrar deste aplicativo)"))
        remember.setChecked(True)
        form.addRow("", remember)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Open
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Open).setText(t("Abrir"))
        form.addRow(bb)

        def pick():
            path, _f = QFileDialog.getOpenFileName(
                dlg, t("Selecionar aplicativo"), "/usr/share/applications",
                t("Aplicativos (*.desktop);;Todos os arquivos (*)"))
            if path:
                line.setText(path)

        browse.clicked.connect(pick)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        translate_tree(dlg)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        ed = editor_from_path(line.text())
        if ed is None:
            QMessageBox.warning(self, t("Escolher aplicativo"),
                                t("Aplicativo inválido ou não encontrado."))
            return
        if remember.isChecked():
            self._save_custom_editor(ed)
            self._editors = detect_editors() + self._load_custom_editors()
            self._refresh_editor_menus()
        self._open_in_editor(ed)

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
        self.editor_submenu = m_repo.addMenu(
            icon("applications-development", "accessories-text-editor"),
            "Abrir no editor")
        self._populate_editor_menu(self.editor_submenu)
        self.editor_submenu.menuAction().setEnabled(False)
        m_repo.addSeparator()
        a_quit = QAction("Sair", self)
        a_quit.setShortcut(QKeySequence.StandardKey.Quit)
        a_quit.triggered.connect(self._quit_app)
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
        m_account.addSeparator()
        a_logout = QAction(icon("system-log-out", "edit-delete-remove", "edit-delete"),
                           "Sair / limpar credenciais…", self)
        a_logout.setToolTip("Sai do GitHub (gh) e/ou remove a identidade do git "
                            "(nome/e-mail). Não apaga repositórios.")
        a_logout.triggered.connect(self._logout_unset)
        m_account.addAction(a_logout)

        m_view = bar.addMenu("&Ver")
        for i, name in enumerate(["Visão geral", "Alterações", "Histórico",
                                  "Ramos", "GitHub", "Terminal", "Registro"]):
            a = QAction(name, self)
            a.setShortcut(QKeySequence(f"Ctrl+{i+1}"))
            a.triggered.connect(lambda _c=False, idx=i: self.tabs.setCurrentIndex(idx))
            m_view.addAction(a)
        m_view.addSeparator()
        self.suggest_act = QAction("Sugerir próximos passos", self)
        self.suggest_act.setCheckable(True)
        self._suggestions_on = bool(
            QSettings().value("flow/suggestions", True, type=bool))
        self.suggest_act.setChecked(self._suggestions_on)
        self.suggest_act.setToolTip(
            "Mostra uma barra com o próximo passo sugerido do fluxo "
            "(commitar, enviar, acompanhar workflow, abrir PR…)")
        self.suggest_act.toggled.connect(self._toggle_suggestions)
        m_view.addAction(self.suggest_act)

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
        self.notif_commits_act = QAction(
            "Avisar sobre novos commits (repositórios recentes)", self)
        self.notif_commits_act.setCheckable(True)
        self.notif_commits_act.setChecked(True)
        self.notif_commits_act.toggled.connect(
            lambda on: setattr(self.notifier, "watch_commits", on))
        m_notif.addAction(self.notif_commits_act)
        m_notif.addSeparator()
        self.tray_close_act = QAction("Minimizar para a bandeja ao fechar", self)
        self.tray_close_act.setCheckable(True)
        self.tray_close_act.setChecked(self._tray_on_close)
        self.tray_close_act.setEnabled(self.tray is not None)
        self.tray_close_act.setToolTip(
            "Ao fechar a janela, o Octano continua rodando na bandeja do sistema "
            "para manter as notificações. Use 'Sair' para encerrar de vez.")
        self.tray_close_act.toggled.connect(self._toggle_tray_on_close)
        m_notif.addAction(self.tray_close_act)
        m_notif.addSeparator()
        a_watch = QAction(icon("view-list-tree", "folder"),
                          "Repositórios monitorados…", self)
        a_watch.setToolTip("Escolha quais repositórios o Octano acompanha para "
                           "avisar sobre novidades para trazer (fetch).")
        a_watch.triggered.connect(self._open_watched_repos)
        m_notif.addAction(a_watch)
        a_sync = QAction(icon("cloud-download", "download", "view-refresh"),
                         "Atualizar repositórios agora", self)
        a_sync.triggered.connect(lambda: self.notifier.sync_now())
        m_notif.addAction(a_sync)
        self.sync_auto_act = QAction("Sincronizar repositórios automaticamente", self)
        self.sync_auto_act.setCheckable(True)
        self.sync_auto_act.setChecked(
            bool(QSettings().value("sync/periodic", False, type=bool)))
        self.sync_auto_act.setToolTip(
            "Faz o sync (fetch + resumo) em segundo plano no intervalo escolhido. "
            "No automático, só avisa quando há novidade.")
        self.sync_auto_act.toggled.connect(self._toggle_sync_periodic)
        m_notif.addAction(self.sync_auto_act)
        sync_int = m_notif.addMenu("Intervalo do sync")
        grp = QActionGroup(self)
        grp.setExclusive(True)
        cur_int = int(QSettings().value("sync/interval_min", 30, type=int))
        for mins in (15, 30, 60, 120):
            a = QAction(f"{mins} min", self)
            a.setCheckable(True)
            a.setChecked(mins == cur_int)
            a.triggered.connect(lambda _c=False, m=mins: self._set_sync_interval(m))
            grp.addAction(a)
            sync_int.addAction(a)
        m_notif.addSeparator()
        a_check = QAction("Verificar agora", self)
        a_check.triggered.connect(self.notifier.check_now)
        m_notif.addAction(a_check)

        m_help = bar.addMenu("A&juda")
        a_guide = QAction(icon("help-contents", "help-browser"), "Guia do Git…", self)
        a_guide.setShortcut(QKeySequence.StandardKey.HelpContents)  # F1
        a_guide.triggered.connect(lambda: self._open_guide())
        m_help.addAction(a_guide)
        a_flow = QAction(icon("help-hint", "help-about"),
                         "Fluxo de desenvolvimento…", self)
        a_flow.triggered.connect(lambda: self._open_guide("fluxo"))
        m_help.addAction(a_flow)
        m_help.addSeparator()
        a_about = QAction("Sobre", self)
        a_about.triggered.connect(self._about)
        m_help.addAction(a_about)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self._current_branch_name = ""
        self.repo_label = QLabel(t("Nenhum repositório aberto"))
        self.repo_label.setStyleSheet("font-weight: bold;")
        sb.addWidget(self.repo_label)

        # Branch no rodapé, com botão para trocar de ramo.
        self.branch_btn = QToolButton()
        self.branch_btn.setText("⎇ —")
        self.branch_btn.setAutoRaise(True)
        self.branch_btn.setEnabled(False)
        self.branch_btn.setToolTip(t("Trocar de branch"))
        self.branch_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.branch_menu = QMenu(self.branch_btn)
        self.branch_menu.aboutToShow.connect(self._populate_branch_menu)
        self.branch_btn.setMenu(self.branch_menu)
        sb.addWidget(self.branch_btn)

        self.branch_label = QLabel("")
        self.branch_label.setStyleSheet(f"color: {status_color('muted').name()};")
        sb.addWidget(self.branch_label)
        self.busy_label = QLabel("")
        self.busy_label.setStyleSheet(f"color: {status_color('accent').name()};")
        sb.addPermanentWidget(self.busy_label)
        self.spinner = QProgressBar()
        self.spinner.setRange(0, 0)
        self.spinner.setMaximumWidth(140)
        self.spinner.setVisible(False)
        sb.addPermanentWidget(self.spinner)

    def _populate_branch_menu(self) -> None:
        """Monta o menu de troca de branch a partir dos ramos locais."""
        self.branch_menu.clear()
        if not self.state.has_repo:
            return
        try:
            local, _remote = self.state.git.branches()
        except Exception:
            local = []
        current = self._current_branch_name
        if not local:
            a = self.branch_menu.addAction(t("(sem ramos locais)"))
            a.setEnabled(False)
        for b in local:
            a = self.branch_menu.addAction(f"⎇ {b.name}")
            a.setCheckable(True)
            if b.name == current:
                a.setChecked(True)
                a.setEnabled(False)
            else:
                a.triggered.connect(
                    lambda _c=False, name=b.name: self._switch_branch(name))
        self.branch_menu.addSeparator()
        manage = self.branch_menu.addAction(t("Gerenciar ramos…"))
        manage.triggered.connect(
            lambda: self.tabs.setCurrentWidget(self.branch_panel))

    def _switch_branch(self, name: str) -> None:
        """Faz checkout do branch escolhido no rodapé."""
        git = self.state.git
        self.state.run_mutation(
            lambda: git.checkout(name),
            success_msg=f"{t('Checkout')}: {name}",
            busy_msg=t("Trocando de branch…"))

    def _show_history_tab(self) -> None:
        """Abre a aba Histórico (usado após mesclar um PR)."""
        self.tabs.setCurrentWidget(self.history_panel)

    # --------------------------------------------- barra de "próximo passo"
    def _on_command_logged(self, result) -> None:
        """Detecta um 'git push' bem-sucedido para então sugerir o CI."""
        args = list(getattr(result, "args", []) or [])
        if (getattr(result, "ok", False) and len(args) >= 2
                and args[0] == "git" and args[1] == "push"
                and "--delete" not in args):
            self._last_push_ts = time.monotonic()
            self._wf_recent_run = False
            if self._dismissed_key == "workflow":
                self._dismissed_key = ""
            # O run só aparece no GitHub alguns segundos depois do push e pode
            # ser um workflow implícito (ex.: GitHub Pages), sem arquivo local.
            # Checamos algumas vezes, pois alguns completam em poucos segundos.
            for ms in (4000, 12000, 25000):
                QTimer.singleShot(ms, self._check_recent_run)

    def _repo_has_workflows(self) -> bool:
        root = self.state.repo_root
        return bool(root and os.path.isdir(
            os.path.join(root, ".github", "workflows")))

    def _check_recent_run(self) -> None:
        """Pergunta ao GitHub se há um run ativo/recente após o push."""
        if (self._wf_recent_run or not self.state.has_repo
                or not self.state.gh.installed()):
            return
        gh = self.state.gh
        self.state.run(lambda: gh.run_list(limit=10),
                       on_done=self._on_recent_runs)

    def _on_recent_runs(self, runs) -> None:
        import datetime as _dt
        now = _dt.datetime.now(_dt.timezone.utc)
        found = False
        for r in (runs or []):
            status = (r.get("status") or "").lower()
            if status and status != "completed":   # queued / in_progress …
                found = True
                break
            created = r.get("createdAt") or ""
            try:
                ts = _dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
                if (now - ts).total_seconds() < 180:  # criado agora há pouco
                    found = True
                    break
            except ValueError:
                pass
        if found and not self._wf_recent_run:
            self._wf_recent_run = True
            self._update_header()  # recomputa a sugestão → mostra "workflow"

    def _toggle_suggestions(self, on: bool) -> None:
        self._suggestions_on = on
        QSettings().setValue("flow/suggestions", on)
        if not on:
            self.suggestion_bar.dismiss()
            self._suggestion_key = ""
        elif self.state.has_repo:
            self._update_header()

    def _on_suggestion_dismissed(self) -> None:
        """Usuário fechou a sugestão: não reexibe a mesma até o estado mudar."""
        self._dismissed_key = self._suggestion_key

    def _refresh_suggestion(self, s) -> None:
        """Calcula e mostra o próximo passo do fluxo a partir do estado atual.

        Todas as sugestões (commitar, enviar, acompanhar workflow, abrir PR)
        passam pela MESMA barra, com a mesma aparência e comportamento.
        """
        if (not getattr(self, "_suggestions_on", True)
                or not self.state.has_repo or s.conflicted):
            # Conflitos têm o banner dedicado acima da barra.
            self._suggestion_key = ""
            self.suggestion_bar.dismiss()
            return
        key, text, action, cb = self._compute_suggestion(s)
        self._suggestion_key = key
        if not key or key == self._dismissed_key:
            self.suggestion_bar.dismiss()
            return
        self.suggestion_bar.show_suggestion(text, action, cb)

    def _compute_suggestion(self, s):
        """Retorna (chave, texto, rótulo_do_botão, callback) do próximo passo."""
        gh_ok = self.state.gh.installed()
        recent_push = (time.monotonic() - self._last_push_ts) < 120
        if s.files:
            n = len(s.files)
            return ("commit",
                    f"{n} {t('arquivo(s) com alterações.')}",
                    t("Revisar e commitar"),
                    lambda: self.tabs.setCurrentWidget(self.status_panel))
        if s.behind:
            # Trabalho em equipe: integre o que já está no remoto antes de seguir.
            return ("pull",
                    f"{s.behind} {t('commit(s) novo(s) no remoto.')}",
                    t("Atualizar (pull)"),
                    lambda: self._quick("pull"))
        if s.ahead:
            return ("push",
                    f"{s.ahead} {t('commit(s) ainda não enviados.')}",
                    t("Ver e enviar"),
                    self._show_outgoing)
        branch0 = s.branch or ""
        if (not s.upstream and branch0 and branch0 not in _BASE_BRANCHES
                and not recent_push):
            return ("publish",
                    t("Esta branch ainda não foi publicada."),
                    t("Publicar (push -u)"),
                    lambda: self._quick("push"))
        if (recent_push and gh_ok
                and (self._wf_recent_run or self._repo_has_workflows())):
            return ("workflow",
                    t("Push enviado. Um workflow pode ter sido disparado."),
                    t("Ver Workflows"), self._goto_workflows)
        branch = s.branch or ""
        if gh_ok and s.upstream and branch and branch not in _BASE_BRANCHES:
            pr = self.gh_panel.open_pr_for(branch)
            if pr:
                num = pr.get("number")
                suffix = f" (#{num})" if num else ""
                return ("pr-open",
                        t("Já existe um PR aberto para esta branch.") + suffix,
                        t("Ver PR"), lambda: self._show_pr(pr))
            return ("pr",
                    t("Branch publicada. Abrir um Pull Request?"),
                    t("Abrir PR"), self._start_create_pr)
        return ("", "", "", None)

    def _goto_workflows(self) -> None:
        """Vai para a aba Workflows e acompanha o run recém-disparado."""
        self._dismissed_key = "workflow"
        self.suggestion_bar.dismiss()
        self.tabs.setCurrentWidget(self.gh_panel)
        self.gh_panel.show_runs()
        # O run demora alguns segundos para aparecer no GitHub; recarrega depois.
        QTimer.singleShot(6000, self.gh_panel.reload_runs)
        QTimer.singleShot(16000, self.gh_panel.reload_runs)

    def _start_create_pr(self) -> None:
        """Vai para a aba GitHub → Pull Requests e inicia a criação de um PR."""
        self.tabs.setCurrentWidget(self.gh_panel)
        self.gh_panel.start_create_pr()

    def _show_pr(self, pr) -> None:
        """Vai para a aba GitHub → Pull Requests e seleciona o PR existente."""
        self.tabs.setCurrentWidget(self.gh_panel)
        self.gh_panel.show_pr(pr)

    def _show_outgoing(self) -> None:
        """Mostra o que será enviado (commits não enviados) e permite enviar."""
        if not self.state.has_repo:
            return
        from .outgoing_dialog import OutgoingDialog
        label = self._current_branch_name or "HEAD"
        dlg = OutgoingDialog(self.state, ref="HEAD", label=label,
                             push_cb=lambda: self._quick("push"), parent=self)
        dlg.exec()

    def _connect_state(self) -> None:
        self.state.repo_opened.connect(self._on_repo_opened)
        self.state.repo_invalid.connect(self._on_repo_invalid)
        self.state.refresh_requested.connect(self._update_header)
        self.state.busy_changed.connect(self._on_busy)
        self.state.status_message.connect(lambda t, ms: self.statusBar().showMessage(t, ms))
        self.state.error.connect(self._on_error)
        self.state.runner.command_logged.connect(self._on_command_logged)
        self.gh_panel.counts_changed.connect(self._on_gh_counts)
        self.state.repo_closed.connect(lambda: self._set_changes_badge(0))
        self.state.repo_closed.connect(lambda: self._watch_repo(None))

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
        # Ao concluir, o combo passa a exibir o repositório aberto (não o filtro).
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
        self.setWindowTitle(f"{name} — Octano")
        if getattr(self, "_editors", None) is not None:
            self.editor_btn.setEnabled(True)
            self.editor_submenu.menuAction().setEnabled(True)
        self._select_current_recent()
        self._watch_repo(root)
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
        """Atualiza o rodapé, o banner de conflitos e a sugestão de próximo passo."""
        if not self.state.has_repo:
            return
        self._last_auto_refresh_ts = time.monotonic()
        git = self.state.git

        def work():
            s = git.status()
            return s

        def done(s):
            self._last_status = s
            self._current_branch_name = s.branch or ""
            self.branch_btn.setText(f"⎇ {s.branch or '(detached)'}")
            self.branch_btn.setEnabled(True)
            extras = []
            if s.upstream:
                if s.ahead:
                    extras.append(f"↑{s.ahead}")
                if s.behind:
                    extras.append(f"↓{s.behind}")
            if s.files:
                extras.append(f"{len(s.files)} {t('alteração(ões)')}")
            self.branch_label.setText(("  ·  ".join(extras)) if extras else "")
            self._update_conflict_banner(len(s.conflicted))
            self._set_changes_badge(len(s.files))
            self._refresh_suggestion(s)

        self.state.run(work, on_done=done)

    def _set_changes_badge(self, count: int) -> None:
        set_tab_badge(self.tabs, self.tabs.indexOf(self.status_panel),
                      t("Alterações"), count)

    def _on_gh_counts(self, prs: int, issues: int, runs: int) -> None:
        # PRs recém-carregados podem mudar a sugestão (ex.: já há PR aberto).
        if getattr(self, "_last_status", None) is not None:
            self._refresh_suggestion(self._last_status)
        total = prs + issues + runs
        idx = self.tabs.indexOf(self.gh_panel)
        set_tab_badge(self.tabs, idx, t("GitHub"), total)
        if total:
            self.tabs.setTabToolTip(
                idx, f"{prs} PR · {issues} issue(s) · {runs} "
                     + t("execução(ões) ativa(s)"))
        else:
            self.tabs.setTabToolTip(idx, "")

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
        """Executa fetch/pull/push em segundo plano e atualiza o estado."""
        if not self.state.has_repo:
            QMessageBox.information(self, t("Sem repositório"), t("Abra um repositório primeiro."))
            return
        git = self.state.git
        if kind == "fetch":
            self.state.run_mutation(lambda: git.fetch(), t("Fetch concluído."), t("Buscando…"))
        elif kind == "pull":
            self._pull_flow(rebase=False)
        elif kind == "pull-rebase":
            self._pull_flow(rebase=True)
        elif kind in ("push", "push-force"):
            force = kind == "push-force"

            def work():
                s = git.status()
                up = not s.upstream
                branch = git.current_branch_name() if up else ""
                return git.push(set_upstream=up, force_lease=force, branch=branch)

            self.state.run_mutation(work, t("Push enviado."), t("Enviando…"))

    # ------------------------------------------------------- pull com stash
    def _pull_flow(self, rebase: bool = False) -> None:
        """Antes do pull, verifica alterações locais e oferece guardar no stash."""
        git = self.state.git

        def check():
            s = git.status()
            # Alterações rastreadas (staged/unstaged) são o que trava o pull.
            return bool(s.staged or s.unstaged)

        self.state.run(
            check, busy_msg=t("Verificando alterações…"),
            on_done=lambda dirty: (self._ask_pull_with_stash(rebase) if dirty
                                   else self._do_pull(rebase, False)))

    def _ask_pull_with_stash(self, rebase: bool) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(t("Atualizar com alterações locais"))
        box.setText(t("Você tem alterações não salvas."))
        box.setInformativeText(t(
            "Um pull pode falhar ou gerar conflitos. Deseja guardar suas "
            "alterações no stash antes e restaurá-las logo depois?"))
        stash_btn = box.addButton(t("Guardar no stash e atualizar"),
                                  QMessageBox.ButtonRole.AcceptRole)
        anyway_btn = box.addButton(t("Atualizar assim mesmo"),
                                   QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(t("Cancelar"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(stash_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is stash_btn:
            self._do_pull(rebase, True)
        elif clicked is anyway_btn:
            self._do_pull(rebase, False)

    def _do_pull(self, rebase: bool, stash: bool) -> None:
        """Faz o pull, guardando as alterações locais no stash quando pedido."""
        git = self.state.git

        def work():
            did_stash = False
            if stash:
                git.stash_push(message="octano: auto antes do pull",
                               include_untracked=True)
                did_stash = True
            try:
                git.pull(rebase=rebase)
            except Exception:
                if did_stash:  # pull falhou: devolve as alterações ao usuário
                    try:
                        git.stash_apply("stash@{0}", pop=True)
                    except Exception:
                        pass
                raise
            if did_stash:
                try:
                    git.stash_apply("stash@{0}", pop=True)
                except Exception:  # conflito ao reaplicar; stash é mantido
                    return "stash-conflict"
            return "ok"

        if stash:
            def done(res):
                if res == "stash-conflict":
                    self.state.error.emit(
                        t("Stash reaplicado com conflitos"),
                        t("O pull foi concluído, mas ao restaurar o stash houve "
                          "conflitos. Resolva-os na aba Alterações; o stash foi "
                          "mantido por segurança."))
                else:
                    self.state.status_message.emit(
                        t("Atualizado e alterações restauradas do stash."), 6000)
            self.state.run_mutation(work, busy_msg=t("Atualizando…"), on_done=done)
        else:
            ok = t("Pull --rebase concluído.") if rebase else t("Pull concluído.")
            self.state.run_mutation(work, success_msg=ok, busy_msg=t("Atualizando…"))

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

    def _toggle_sync_periodic(self, on: bool) -> None:
        QSettings().setValue("sync/periodic", on)
        self.notifier.set_sync_periodic(on)
        if on:
            msg = t("Sincronização automática ativada (a cada {n} min).").format(
                n=self.notifier.sync_interval_min)
        else:
            msg = t("Sincronização automática desativada.")
        self.state.status_message.emit(msg, 5000)

    def _set_sync_interval(self, minutes: int) -> None:
        QSettings().setValue("sync/interval_min", minutes)
        self.notifier.set_sync_interval(minutes)
        if self.notifier.sync_periodic:
            self.state.status_message.emit(
                t("Intervalo do sync: {n} min.").format(n=minutes), 4000)

    def _logout_unset(self) -> None:
        git = self.state.git
        gh_ok = self.state.gh.installed()
        has_repo = self.state.has_repo
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Sair / limpar credenciais"))
        dlg.setMinimumWidth(500)
        v = QVBoxLayout(dlg)
        lbl = QLabel(t("Escolha o que remover. Isso não apaga seus repositórios — "
                       "apenas desconecta do GitHub e/ou limpa a identidade do git."))
        lbl.setWordWrap(True)
        v.addWidget(lbl)
        cb_gh = QCheckBox(t("Sair do GitHub (gh auth logout)"))
        cb_gh.setChecked(gh_ok)
        cb_gh.setEnabled(gh_ok)
        cb_global = QCheckBox(t("Limpar identidade global (nome e e-mail)"))
        cb_global.setChecked(True)
        cb_local = QCheckBox(t("Limpar identidade deste repositório"))
        cb_local.setEnabled(has_repo)
        for c in (cb_gh, cb_global, cb_local):
            v.addWidget(c)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        translate_tree(dlg)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        do_gh, do_global, do_local = (cb_gh.isChecked(), cb_global.isChecked(),
                                      cb_local.isChecked())
        if not (do_gh or do_global or do_local):
            return
        gh = self.state.gh

        def work():
            done = []
            if do_gh:
                try:
                    gh.auth_logout()
                    done.append("GitHub (gh)")
                except Exception:
                    done.append("GitHub (gh) — já estava desconectado")
            if do_global:
                git.config_unset("user.name", global_scope=True)
                git.config_unset("user.email", global_scope=True)
                done.append("identidade global")
            if do_local:
                git.config_unset("user.name")
                git.config_unset("user.email")
                done.append("identidade local")
            return done

        self.state.run_mutation(
            work, success_msg=t("Credenciais/identidade removidas."),
            busy_msg=t("Saindo e limpando…"))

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
        from .. import __version__

        about_text = t(
            "<h3>Octano</h3>"
            "<p>Aplicativo PySide6 para KDE Plasma: gerenciamento completo de "
            "git e GitHub CLI, com diffs finos, histórico, ramos, terminal "
            "interativo e registro de comandos.</p>")
        about_text += (
            f"<hr><p><b>{t('Versão')}:</b> {__version__}<br>"
            f"<b>{t('Desenvolvedor')}:</b> MarleyS439<br>"
            f"<b>{t('Repositório')}:</b> "
            f"<a href='https://github.com/MarleyS439/octano'>"
            f"github.com/MarleyS439/octano</a><br>"
            f"<b>{t('Licença')}:</b> MIT</p>"
        )
        QMessageBox.about(self, t("Sobre"), about_text)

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
        # Sincronização periódica (opcional), conforme as configurações salvas.
        self.notifier.set_sync_interval(
            int(QSettings().value("sync/interval_min", 30, type=int)))
        self.notifier.set_sync_periodic(
            bool(QSettings().value("sync/periodic", False, type=bool)))
        self._force_quit = False
        self._tray_hint_shown = False
        self._tray_on_close = bool(
            QSettings().value("tray/minimize_on_close", True, type=bool))
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(tray_icon(), self)
            self.tray.setToolTip("Octano")
            menu = QMenu()
            act_show = menu.addAction(icon("window", "view-restore"),
                                      t("Abrir janela"))
            act_show.triggered.connect(self._show_from_tray)
            menu.addSeparator()
            act_sync = menu.addAction(icon("cloud-download", "download", "view-refresh"),
                                      t("Atualizar repositórios"))
            act_sync.setToolTip(t("Faz fetch nos repositórios monitorados e "
                                  "resume o que há de novo para trazer."))
            act_sync.triggered.connect(self.notifier.sync_now)
            act_watch = menu.addAction(icon("view-list-tree", "folder"),
                                       t("Repositórios monitorados…"))
            act_watch.triggered.connect(self._open_watched_repos)
            act_check = menu.addAction(icon("view-refresh"), t("Verificar agora"))
            act_check.triggered.connect(self.notifier.check_now)
            menu.addSeparator()
            act_quit = menu.addAction(icon("application-exit", "window-close"),
                                      t("Sair"))
            act_quit.triggered.connect(self._quit_app)
            self.tray.setContextMenu(menu)
            self._tray_menu = menu
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()

    def present(self) -> None:
        """Traz a janela para frente, restaurando-a da bandeja se necessário."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _show_from_tray(self) -> None:
        self.present()

    def _open_watched_repos(self) -> None:
        from .watched_repos_dialog import WatchedReposDialog
        WatchedReposDialog(self.state, self).exec()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_from_tray()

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
            name = p.get("name") or os.path.basename(p["path"].rstrip("/")) or p["path"]
            self.recent_combo.addItem(f"{name}  ({_tilde_path(p['path'])})", p["path"])
        self._select_current_recent()
        self.recent_combo.blockSignals(False)
        if hasattr(self, "recent_menu"):
            self._refill_recent_menu()

    def _select_current_recent(self) -> None:
        """Deixa o combo exibindo o repositório atual (ou o filtro, se nenhum)."""
        root = self.state.repo_root if self.state.has_repo else None
        idx = 0
        if root:
            for i in range(self.recent_combo.count()):
                if self.recent_combo.itemData(i) == root:
                    idx = i
                    break
        self.recent_combo.setCurrentIndex(idx)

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
            a = QAction(_tilde_path(p["path"]), self)
            a.setToolTip(p["path"])
            a.triggered.connect(lambda _c=False, path=p["path"]: self.state.open_repo(path))
            self.recent_menu.addAction(a)

    # ------------------------------------------------------------- sistema
    def _init_auto_refresh(self) -> None:
        """Observa alterações externas no repositório (.git) e ao focar a janela."""
        self._fs_watcher = QFileSystemWatcher(self)
        self._fs_watcher.fileChanged.connect(self._on_repo_fs_changed)
        self._fs_watcher.directoryChanged.connect(self._on_repo_fs_changed)
        self._auto_refresh_timer = QTimer(self)
        self._auto_refresh_timer.setSingleShot(True)
        self._auto_refresh_timer.setInterval(450)
        self._auto_refresh_timer.timeout.connect(self._run_auto_refresh)
        self._last_auto_refresh_ts = 0.0

    def _watch_repo(self, root: Optional[str]) -> None:
        """Passa a observar o .git do repositório para disparar a atualização automática."""
        files = self._fs_watcher.files()
        if files:
            self._fs_watcher.removePaths(files)
        dirs = self._fs_watcher.directories()
        if dirs:
            self._fs_watcher.removePaths(dirs)
        if not root:
            return
        git_dir = os.path.join(root, ".git")
        if os.path.isdir(git_dir):
            for d in (git_dir, os.path.join(git_dir, "refs", "heads")):
                if os.path.isdir(d):
                    self._fs_watcher.addPath(d)
            for f in (os.path.join(git_dir, "HEAD"), os.path.join(git_dir, "index")):
                if os.path.isfile(f):
                    self._fs_watcher.addPath(f)

    def _on_repo_fs_changed(self, _path: str) -> None:
        if (time.monotonic() - self._last_auto_refresh_ts) < 1.0:
            return
        self._schedule_auto_refresh()

    def _schedule_auto_refresh(self) -> None:
        if self.state.has_repo:
            self._auto_refresh_timer.start()

    def _run_auto_refresh(self) -> None:
        if not self.state.has_repo:
            return
        self._last_auto_refresh_ts = time.monotonic()
        self._watch_repo(self.state.repo_root)
        self.state.refresh_requested.emit()

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - API Qt
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self.status_panel.diff.refresh_palette()
            self.history_panel.diff.refresh_palette()
        elif event.type() == QEvent.Type.WindowActivate and self.state.has_repo:
            if (time.monotonic() - self._last_auto_refresh_ts) >= 1.5:
                self._schedule_auto_refresh()
        super().changeEvent(event)

    def _toggle_tray_on_close(self, on: bool) -> None:
        self._tray_on_close = on
        QSettings().setValue("tray/minimize_on_close", on)

    def _quit_app(self) -> None:
        """Encerra de verdade (ignora a minimização para a bandeja)."""
        self._force_quit = True
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        # Fechar a janela apenas a esconde na bandeja; o app segue rodando para
        # as notificações. Só encerra de fato via 'Sair' (ou sem bandeja).
        if (not self._force_quit and self._tray_on_close
                and self.tray is not None and self.tray.isVisible()):
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(
                    t("Octano continua na bandeja"),
                    t("A janela foi fechada, mas o Octano segue rodando aqui "
                      "para as notificações. Use o ícone da bandeja para abrir "
                      "ou sair."),
                    QSystemTrayIcon.MessageIcon.Information, 6000)
            return
        self.notifier.set_enabled(False)
        try:
            from ..core.media import cleanup
            cleanup()
        except Exception:
            pass
        if self.tray is not None:
            self.tray.hide()
        self.terminal.shutdown()
        self.state.session_log.close()
        super().closeEvent(event)
