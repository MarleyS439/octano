"""Estado global da aplicação e barramento de sinais.

Um único :class:`AppState` é criado pela janela principal e injetado em todos
os painéis. Ele concentra os serviços compartilhados (runner, git, gh, pool de
threads, logs) e os sinais que coordenam a atualização da interface.
"""
from __future__ import annotations

import os
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QThreadPool, Signal

from .gh import Gh
from .git import Git
from .logger import ProjectStore, SessionLog
from .runner import CommandRunner
from .tasks import submit


class AppState(QObject):
    """Serviços compartilhados e sinais que coordenam a interface."""

    # Ciclo de vida do repositório
    repo_opened = Signal(str)       # caminho raiz
    repo_closed = Signal()
    repo_invalid = Signal(str)      # caminho tentado

    # Coordenação de atualização
    refresh_requested = Signal()    # algo mudou; painéis devem recarregar

    # Feedback ao usuário
    busy_changed = Signal(bool, str)
    status_message = Signal(str, int)    # texto, timeout ms
    error = Signal(str, str)             # título, mensagem

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.runner = CommandRunner(self)
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(max(4, self.pool.maxThreadCount()))
        self.session_log = SessionLog(self)
        self.project_store = ProjectStore(self)
        self.git = Git(self.runner, os.getcwd())
        self.gh = Gh(self.runner, os.getcwd())
        self.repo_root: Optional[str] = None
        self._busy = 0

        # Todo comando executado alimenta o log de sessão.
        self.runner.command_logged.connect(self.session_log.record)

    # ------------------------------------------------------------- repositório
    def open_repo(self, path: str) -> bool:
        """Abre `path` como o repositório atual.

        Args:
            `path`: Caminho local que pode apontar para a raiz ou subdiretório.

        Returns:
            `True` quando o repositório é válido e foi aberto; `False` caso contrário.

        Emits:
            `repo_invalid` quando `path` não existe ou não pertence a um repositório.
            `repo_opened` com a raiz real após uma abertura bem-sucedida.
        """
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            self.repo_invalid.emit(path)
            return False
        self.git.cwd = path
        root = self.git.repo_root()
        if not root:
            self.repo_invalid.emit(path)
            return False
        self.repo_root = root
        self.git.cwd = root
        self.gh.cwd = root
        self.project_store.record_open(root)
        self.repo_opened.emit(root)
        self.status_message.emit(f"Repositório aberto: {root}", 5000)
        return True

    # --------------------------------------------------------------- execução
    def run(
        self,
        fn: Callable[..., Any],
        on_done: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[str, Exception], None]] = None,
        busy_msg: str = "",
    ) -> None:
        """Executa `fn` no pool de trabalho com indicador de ocupado automático.

        Args:
            `fn`: Função executada em segundo plano.
            `on_done`: Callback chamado com o valor retornado por `fn`.
            `on_error`: Callback chamado com uma mensagem e a exceção original.
            `busy_msg`: Texto exibido enquanto a tarefa estiver em andamento.

        Emits:
            `busy_changed` ao iniciar e concluir a tarefa.
            `error` com uma mensagem quando `on_error` não é informado.
        """
        self._push_busy(busy_msg)

        def done(result: Any) -> None:
            self._pop_busy()
            if on_done:
                on_done(result)

        def err(msg: str, exc: Exception) -> None:
            self._pop_busy()
            if on_error:
                on_error(msg, exc)
            else:
                self.error.emit("Erro", msg)

        submit(self.pool, fn, done, err)

    def run_mutation(self, fn: Callable[..., Any], success_msg: str = "",
                     busy_msg: str = "", on_done: Optional[Callable[[Any], None]] = None) -> None:
        """Executa uma operação que modifica o repositório e dispara refresh."""
        def done(result: Any) -> None:
            if success_msg:
                self.status_message.emit(success_msg, 4000)
            if on_done:
                on_done(result)
            self.refresh_requested.emit()
        self.run(fn, on_done=done, busy_msg=busy_msg)

    def _push_busy(self, msg: str) -> None:
        """Incrementa o contador de tarefas ocupadas e avisa a interface."""
        self._busy += 1
        self.busy_changed.emit(True, msg)

    def _pop_busy(self) -> None:
        """Decrementa o contador e avisa quando não resta tarefa."""
        self._busy = max(0, self._busy - 1)
        if self._busy == 0:
            self.busy_changed.emit(False, "")

    @property
    def has_repo(self) -> bool:
        """Indica se há um repositório aberto."""
        return self.repo_root is not None
