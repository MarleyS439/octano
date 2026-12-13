"""Diálogo para configurar o token de autenticação do GitHub (via ``gh``)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core.i18n import t, translate_tree
from ..core.state import AppState


class TokenDialog(QDialog):
    """Pede o token do GitHub e o entrega ao ``gh`` pela entrada padrão."""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("Configurar token do GitHub")
        self.setMinimumWidth(560)
        self._build()
        translate_tree(self)
        self._reload_status()

    def _build(self) -> None:
        v = QVBoxLayout(self)

        if not self.state.gh.installed():
            v.addWidget(QLabel(t(
                "O GitHub CLI (gh) não está instalado.\n"
                "Instale a partir de https://cli.github.com")))
            btn = QPushButton("Fechar")
            btn.clicked.connect(self.reject)
            v.addWidget(btn)
            return

        intro = QLabel(
            "Cole um <b>Personal Access Token</b> do GitHub. Ele é enviado ao "
            "<code>gh</code> pela entrada padrão (não aparece em histórico/log).<br>"
            "Crie um em <a href='https://github.com/settings/tokens'>"
            "github.com/settings/tokens</a> "
            "(escopos recomendados: <code>repo</code>, <code>read:org</code>, "
            "<code>workflow</code>, <code>gist</code>).")
        intro.setOpenExternalLinks(True)
        intro.setWordWrap(True)
        v.addWidget(intro)

        host_row = QHBoxLayout()
        host_row.addWidget(QLabel("Host:"))
        self.host = QLineEdit("github.com")
        host_row.addWidget(self.host, 1)
        v.addLayout(host_row)

        token_row = QHBoxLayout()
        token_row.addWidget(QLabel("Token:"))
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("ghp_… ou github_pat_…")
        token_row.addWidget(self.token, 1)
        self.show_chk = QCheckBox("Mostrar")
        self.show_chk.toggled.connect(
            lambda on: self.token.setEchoMode(
                QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        token_row.addWidget(self.show_chk)
        v.addLayout(token_row)

        self.setup_git_chk = QCheckBox(
            "Configurar o git para usar o gh como credential helper (setup-git)")
        self.setup_git_chk.setChecked(True)
        v.addWidget(self.setup_git_chk)

        v.addWidget(QLabel("Status de autenticação atual:"))
        self.status = QPlainTextEdit()
        self.status.setReadOnly(True)
        self.status.setMaximumHeight(160)
        v.addWidget(self.status)

        btns = QHBoxLayout()
        self.login_btn = QPushButton("Autenticar")
        self.login_btn.clicked.connect(self._login)
        self.logout_btn = QPushButton("Sair (logout)")
        self.logout_btn.clicked.connect(self._logout)
        self.refresh_btn = QPushButton("Atualizar status")
        self.refresh_btn.clicked.connect(self._reload_status)
        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.accept)
        btns.addWidget(self.login_btn)
        btns.addWidget(self.logout_btn)
        btns.addStretch(1)
        btns.addWidget(self.refresh_btn)
        btns.addWidget(self.close_btn)
        v.addLayout(btns)

    def _reload_status(self) -> None:
        """Consulta e exibe o status de autenticação do ``gh``."""
        if not self.state.gh.installed():
            return
        gh = self.state.gh
        self.status.setPlainText(t("Consultando…"))
        self.state.run(gh.auth_status,
                       on_done=lambda txt: self.status.setPlainText(txt),
                       on_error=lambda m, e: self.status.setPlainText(m))

    def _login(self) -> None:
        """Autentica com o token e, se marcado, configura o git como helper."""
        token = self.token.text().strip()
        host = self.host.text().strip() or "github.com"
        if not token:
            QMessageBox.information(self, t("Token"), t("Informe o token."))
            return
        gh = self.state.gh
        setup = self.setup_git_chk.isChecked()

        def work():
            gh.auth_login_token(token, host=host)
            if setup:
                gh.auth_setup_git(host=host)
            return True

        def done(_r):
            self.token.clear()
            self.state.status_message.emit(t("Autenticado no GitHub com sucesso."), 5000)
            self._reload_status()

        def err(msg, _exc):
            QMessageBox.critical(self, t("Falha na autenticação"), msg)

        self.state.run(work, on_done=done, on_error=err, busy_msg=t("Autenticando no GitHub…"))

    def _logout(self) -> None:
        """Encerra a sessão do ``gh`` no host indicado, após confirmação."""
        host = self.host.text().strip() or "github.com"
        ret = QMessageBox.question(
            self, t("Logout"), f"{t('Encerrar a sessão do gh em')} {host}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        gh = self.state.gh
        self.state.run(lambda: gh.auth_logout(host=host),
                       on_done=lambda _r: self._reload_status(),
                       on_error=lambda m, e: QMessageBox.warning(self, t("Logout"), m))
