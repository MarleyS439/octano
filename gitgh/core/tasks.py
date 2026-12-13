"""Execução assíncrona de trabalho pesado fora da thread de interface.

Padrão PySide6 clássico: um :class:`QRunnable` roda a função no pool de threads
e emite sinais de um :class:`QObject` criado na thread da GUI, de modo que os
callbacks de conclusão executam com segurança na thread principal.
"""
from __future__ import annotations

import traceback
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class _TaskSignals(QObject):
    """Sinais emitidos pela tarefa ao terminar ou falhar."""

    finished = Signal(object)
    failed = Signal(str, object)  # mensagem amigável, exceção


class Task(QRunnable):
    """Roda ``fn(*args, **kwargs)`` no pool e emite o resultado."""

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self.signals = _TaskSignals()
        # O pool não deve destruir o QRunnable: a gestão de tempo de vida fica
        # a cargo de quem agenda, para evitar que o objeto de sinais seja
        # coletado antes que o sinal enfileirado chegue à thread principal.
        self.setAutoDelete(False)

    @Slot()
    def run(self) -> None:  # noqa: D401 - callback do QRunnable
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 - isolamos a thread worker
            msg = str(exc) or exc.__class__.__name__
            tb = traceback.format_exc()
            try:
                self.signals.failed.emit(msg, exc)
            except RuntimeError:
                pass
            # Para depuração em terminal:
            import sys
            print(tb, file=sys.stderr)
            return
        try:
            self.signals.finished.emit(result)
        except RuntimeError:
            pass


# Mantém referências fortes às tarefas em execução. Sem isto, o Python pode
# coletar a ``Task`` (e seu ``_TaskSignals``) assim que ``submit`` retorna —
# antes de o sinal enfileirado ser entregue à thread principal —, o que leva a
# acessos a objetos Qt já destruídos (segfault) ou à perda silenciosa do
# callback.
_ALIVE: set[Task] = set()


def submit(
    pool: QThreadPool,
    fn: Callable[..., Any],
    on_done: Optional[Callable[[Any], None]] = None,
    on_error: Optional[Callable[[str, Exception], None]] = None,
    *args: Any,
    **kwargs: Any,
) -> Task:
    """Agenda ``fn`` no ``pool`` e conecta os callbacks.

    ``on_done`` e ``on_error`` executam na thread da GUI. A tarefa é mantida
    viva até a entrega do sinal de conclusão/falha.
    """
    task = Task(fn, *args, **kwargs)
    _ALIVE.add(task)

    def _release(*_a: Any) -> None:
        _ALIVE.discard(task)

    if on_done is not None:
        task.signals.finished.connect(on_done)
    if on_error is not None:
        task.signals.failed.connect(on_error)
    # O release corre depois dos callbacks do usuário (mesma conexão, ordem FIFO).
    task.signals.finished.connect(_release)
    task.signals.failed.connect(_release)
    pool.start(task)
    return task
