"""Execução robusta de comandos externos (git, gh, shell).

Todos os comandos passam por aqui, de modo que cada execução é cronometrada,
registrada e observável através do sinal `command_logged`.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Sequence

from PySide6.QtCore import QObject, Signal


@dataclass
class CommandResult:
    """Resultado completo de uma execução de comando."""

    args: list[str]
    cwd: str
    returncode: int
    stdout: str
    stderr: str
    duration: float
    started_at: datetime = field(default_factory=datetime.now)
    timed_out: bool = False
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        """Indica sucesso: código 0, sem timeout e sem erro de ambiente."""
        return self.returncode == 0 and not self.timed_out and self.error is None

    @property
    def display(self) -> str:
        """Linha de comando com os argumentos escapados para o shell."""
        return " ".join(shlex.quote(a) for a in self.args)

    @property
    def output(self) -> str:
        """Saída combinada de `stdout` e `stderr`."""
        parts: list[str] = []
        if self.stdout:
            parts.append(self.stdout.rstrip("\n"))
        if self.stderr:
            parts.append(self.stderr.rstrip("\n"))
        return "\n".join(parts)


class CommandError(RuntimeError):
    """Erro lançado quando um comando falha; carrega o resultado completo."""

    def __init__(self, result: CommandResult):
        self.result = result
        msg = result.error or result.stderr.strip() or result.stdout.strip() or "comando falhou"
        super().__init__(f"$ {result.display}\n{msg}")


class CommandRunner(QObject):
    """Executa comandos de forma síncrona (deve ser chamado em worker thread)."""

    command_logged = Signal(object)  # CommandResult

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)

    def run(
        self,
        args: Sequence[str],
        cwd: Optional[str] = None,
        input_text: Optional[str] = None,
        timeout: Optional[float] = 120.0,
        env: Optional[dict] = None,
        check: bool = False,
        sensitive: bool = False,
    ) -> CommandResult:
        """Executa `args` e devolve um `CommandResult`.

        Nunca lança por código de saída diferente de zero, exceto quando
        `check=True`. Falhas de ambiente, como binário ausente ou timeout, são
        representadas no próprio `CommandResult`.

        Args:
            `args`: Sequência contendo o executável e seus argumentos.
            `cwd`: Diretório de trabalho. Usa o diretório atual quando vazio.
            `input_text`: Texto enviado pela entrada padrão do processo.
            `timeout`: Limite da execução em segundos.
            `env`: Variáveis adicionais incorporadas ao ambiente do processo.
            `check`: Quando `True`, lança `CommandError` se o comando falhar.
            `sensitive`: Impede o registro da execução, evitando vazamento de segredos.

        Returns:
            `CommandResult` com `stdout`, `stderr`, código, duração e status.

        Raises:
            `CommandError`: Quando `check=True` e o comando não conclui com sucesso.
        """
        args = [str(a) for a in args]
        cwd = cwd or os.getcwd()
        full_env = dict(os.environ)
        # Mantém a saída do git/gh em inglês e sem paginação/cor, para parsing estável.
        full_env.setdefault("GIT_PAGER", "cat")
        full_env.setdefault("PAGER", "cat")
        full_env.setdefault("GIT_TERMINAL_PROMPT", "0")
        full_env.setdefault("GH_PROMPT_DISABLED", "1")
        full_env.setdefault("GH_NO_UPDATE_NOTIFIER", "1")
        full_env.setdefault("CLICOLOR", "0")
        if env:
            full_env.update(env)

        started = time.monotonic()
        started_at = datetime.now()
        try:
            proc = subprocess.run(
                args,
                cwd=cwd if os.path.isdir(cwd) else None,
                input=input_text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=full_env,
            )
            result = CommandResult(
                args=args,
                cwd=cwd,
                returncode=proc.returncode,
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
                duration=time.monotonic() - started,
                started_at=started_at,
            )
        except subprocess.TimeoutExpired as exc:
            result = CommandResult(
                args=args,
                cwd=cwd,
                returncode=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
                duration=time.monotonic() - started,
                started_at=started_at,
                timed_out=True,
                error=f"tempo limite excedido ({timeout}s)",
            )
        except FileNotFoundError:
            result = CommandResult(
                args=args,
                cwd=cwd,
                returncode=127,
                stdout="",
                stderr="",
                duration=time.monotonic() - started,
                started_at=started_at,
                error=f"executável não encontrado: {args[0]!r}",
            )
        except OSError as exc:
            result = CommandResult(
                args=args,
                cwd=cwd,
                returncode=1,
                stdout="",
                stderr="",
                duration=time.monotonic() - started,
                started_at=started_at,
                error=str(exc),
            )

        # Comandos sensíveis (ex.: leitura de token) não são registrados, para
        # o segredo nunca chegar ao log de sessão nem ao painel de registro.
        if not sensitive:
            try:
                self.command_logged.emit(result)
            except RuntimeError:
                # O objeto Qt pode ter sido destruído durante o shutdown.
                pass

        if check and not result.ok:
            raise CommandError(result)
        return result
