"""Instância única do Octano via socket local do Qt.

A segunda execução não abre outra janela nem outro ícone de bandeja: ela pede
que a instância já aberta apareça (e abra o repositório indicado) e encerra.

O socket cuida da comunicação; um :class:`QLockFile` evita a corrida quando
duas execuções começam ao mesmo tempo (login, clique duplo no menu).
"""
from __future__ import annotations

import hashlib
import os
import time
from typing import Optional

from PySide6.QtCore import QLockFile, QObject, QStandardPaths, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

# Quantas vezes uma execução concorrente espera a instância primária subir.
_RETRIES = 10
_RETRY_DELAY = 0.1


def _session_key() -> str:
    """Identifica a sessão gráfica, para não misturar bandejas de sessões distintas."""
    raw = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or "|".join((
        os.environ.get("WAYLAND_DISPLAY", ""), os.environ.get("DISPLAY", "")))
    if not raw:
        return "local"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _server_name() -> str:
    """Nome do socket local desta sessão."""
    return f"octano-{_session_key()}"


def _lock_path() -> str:
    """Devolve o arquivo de trava, no diretório de runtime do usuário."""
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.RuntimeLocation)
    if not base:
        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.TempLocation) or "/tmp"
    uid = os.getuid() if hasattr(os, "getuid") else "user"
    return os.path.join(base, f"octano-{uid}-{_session_key()}.lock")


class SingleInstance(QObject):
    """Escuta pedidos de ativação e os repassa para a janela principal."""

    activation_requested = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._lock = QLockFile(_lock_path())
        # Só considera a trava órfã quando o processo dono não existe mais;
        # nunca por idade, para não abrir duplicata depois de horas em execução.
        self._lock.setStaleLockTime(0)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._accept)

    def acquire_lock(self, timeout_ms: int = 300) -> bool:
        """Tenta assumir a trava de instância primária."""
        return self._lock.tryLock(timeout_ms)

    def listen(self) -> bool:
        """Ouve o socket, descartando um arquivo órfão de execução anterior."""
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        QLocalServer.removeServer(_server_name())
        return self._server.listen(_server_name())

    def _accept(self) -> None:
        """Lê o caminho enviado pela nova execução e emite o pedido."""
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn is None:
                continue
            conn.waitForReadyRead(300)
            payload = bytes(conn.readAll()).decode("utf-8", "replace").strip()
            conn.disconnectFromServer()
            conn.deleteLater()
            self.activation_requested.emit(payload)


def notify_running_instance(path: str = "") -> bool:
    """Pede à instância aberta que apareça e abra ``path``, se informado."""
    sock = QLocalSocket()
    sock.connectToServer(_server_name())
    if not sock.waitForConnected(500):
        return False
    sock.write(f"{path}\n".encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def acquire(app: QObject, path: str = "") -> Optional[SingleInstance]:
    """Registra esta execução como a instância única do aplicativo.

    Devolve o servidor quando esta é a primeira instância. Quando já existe
    uma aberta, pede que ela apareça e devolve ``None`` — o chamador deve
    encerrar sem criar janela nem ícone de bandeja.
    """
    if notify_running_instance(path):
        return None

    instance = SingleInstance(app)
    if instance.acquire_lock():
        instance.listen()
        return instance

    # Corrida na inicialização: a outra execução ainda estava subindo.
    for _ in range(_RETRIES):
        time.sleep(_RETRY_DELAY)
        if notify_running_instance(path):
            return None

    # Trava presa por um processo que não responde: segue como primária para
    # não deixar o usuário sem janela.
    if instance.acquire_lock(0):
        instance.listen()
        return instance
    return None
