"""Registro de sessão e rastreamento persistente de projetos.

- :class:`SessionLog` mantém todos os comandos executados em memória e os
  espelha em disco (um arquivo por sessão).
- :class:`ProjectStore` guarda os repositórios conhecidos, com estatísticas de
  uso, em ``~/.local/share/octano/projects.json``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QObject, Signal

from .runner import CommandResult


_SECRET_RE = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{16,}"              # tokens clássicos do GitHub
    r"|github_pat_[A-Za-z0-9_]{16,}"           # PAT fine-grained
    r"|(?<=://)[^\s/:@]+:[^\s/@]+(?=@)",        # user:senha embutidos numa URL
)


def _redact(text: str) -> str:
    """Mascara segredos (tokens, credenciais em URL) antes de persistir."""
    return _SECRET_RE.sub("«oculto»", text)


def _data_home() -> str:
    """Devolve o diretório de dados do usuário (``XDG_DATA_HOME``)."""
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def _config_home() -> str:
    """Devolve o diretório de configuração do usuário (``XDG_CONFIG_HOME``)."""
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def _data_dir() -> str:
    """Devolve (e cria) o diretório de dados do Octano."""
    path = os.path.join(_data_home(), "octano")
    os.makedirs(path, exist_ok=True)
    return path


# Locais antigos (antes do rename gitgh-manager → Octano), para migração única.
_LEGACY_DATA_DIRS = ("gitgh/gitgh-manager", "gitgh-manager")
_LEGACY_SETTINGS = ("gitgh/gitgh-manager.conf",)


def migrate_legacy() -> list[str]:
    """Migra dados e configurações do nome antigo (``gitgh-manager``).

    Copia (mantendo o original como backup) apenas quando o destino ainda não
    tem conteúdo; é idempotente, então rodar de novo não faz nada. Deve ser
    chamada no início, antes de abrir ``SessionLog``/``ProjectStore``/``QSettings``.
    Retorna uma lista legível do que foi migrado.
    """
    done: list[str] = []

    # 1) Dados: logs/ e projects.json
    new_data = os.path.join(_data_home(), "octano")
    has_new = (os.path.exists(os.path.join(new_data, "projects.json"))
               or os.path.isdir(os.path.join(new_data, "logs")))
    if not has_new:
        for rel in _LEGACY_DATA_DIRS:
            old = os.path.join(_data_home(), rel)
            if os.path.isdir(old) and os.listdir(old):
                os.makedirs(new_data, exist_ok=True)
                for entry in os.listdir(old):
                    src = os.path.join(old, entry)
                    dst = os.path.join(new_data, entry)
                    if os.path.exists(dst):
                        continue
                    try:
                        if os.path.isdir(src):
                            shutil.copytree(src, dst)
                        else:
                            shutil.copy2(src, dst)
                    except OSError:
                        pass
                done.append(f"dados → {new_data}")
                break

    # 2) Configurações: arquivo .conf do QSettings
    new_cfg = os.path.join(_config_home(), "octano", "octano.conf")
    if not os.path.exists(new_cfg):
        for rel in _LEGACY_SETTINGS:
            old_cfg = os.path.join(_config_home(), rel)
            if os.path.isfile(old_cfg):
                try:
                    os.makedirs(os.path.dirname(new_cfg), exist_ok=True)
                    shutil.copy2(old_cfg, new_cfg)
                    done.append(f"configurações → {new_cfg}")
                except OSError:
                    pass
                break
    return done


class SessionLog(QObject):
    """Acumula :class:`CommandResult` e grava um log textual da sessão."""

    entry_added = Signal(object)  # CommandResult

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.entries: list[CommandResult] = []
        self.log_dir = os.path.join(_data_dir(), "logs")
        os.makedirs(self.log_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.log_path = os.path.join(self.log_dir, f"session-{stamp}.log")
        self._fh = None
        try:
            # 0600: o log pode conter caminhos e saída de comandos; só o dono lê.
            fd = os.open(self.log_path,
                         os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
            self._fh = os.fdopen(fd, "a", encoding="utf-8")
            self._write_header()
        except OSError:
            self._fh = None

    def _write_header(self) -> None:
        """Grava o cabeçalho de início de sessão no arquivo."""
        if self._fh:
            self._fh.write(f"# Sessão iniciada em {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            self._fh.flush()

    def record(self, result: CommandResult) -> None:
        """Registra o resultado, emite o sinal e espelha no arquivo."""
        self.entries.append(result)
        self.entry_added.emit(result)
        if self._fh:
            try:
                ts = result.started_at.strftime("%H:%M:%S")
                status = "OK" if result.ok else f"FALHA({result.returncode})"
                self._fh.write(
                    f"\n[{ts}] ({result.duration:.2f}s) {status} cwd={result.cwd}\n"
                    f"$ {_redact(result.display)}\n"
                )
                if result.output:
                    self._fh.write(_redact(result.output) + "\n")
                self._fh.flush()
            except (OSError, ValueError):
                pass

    def clear(self) -> None:
        """Esvazia a lista de entradas em memória."""
        self.entries.clear()

    def export(self, path: str) -> None:
        """Exporta as entradas em memória para ``path``."""
        with open(path, "w", encoding="utf-8") as fh:
            for r in self.entries:
                ts = r.started_at.strftime("%Y-%m-%d %H:%M:%S")
                status = "OK" if r.ok else f"FALHA({r.returncode})"
                fh.write(f"[{ts}] ({r.duration:.2f}s) {status}\n$ {_redact(r.display)}\n")
                if r.output:
                    fh.write(_redact(r.output) + "\n")
                fh.write("\n")

    def close(self) -> None:
        """Fecha o arquivo de log, se estiver aberto."""
        if self._fh:
            try:
                self._fh.write(f"\n# Sessão encerrada em {datetime.now():%Y-%m-%d %H:%M:%S}\n")
                self._fh.close()
            except (OSError, ValueError):
                pass
            self._fh = None


class ProjectStore(QObject):
    """Persiste os repositórios conhecidos e suas estatísticas de uso."""

    changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.path = os.path.join(_data_dir(), "projects.json")
        self.projects: list[dict] = []
        self._load()

    def _load(self) -> None:
        """Carrega ``projects.json``, ignorando conteúdo inválido."""
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                self.projects = [p for p in data if isinstance(p, dict) and p.get("path")]
        except (OSError, json.JSONDecodeError):
            self.projects = []

    def _save(self) -> None:
        """Grava ``projects.json`` de forma atômica e emite ``changed``."""
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.projects, fh, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass
        self.changed.emit()

    def record_open(self, path: str) -> None:
        """Atualiza a data, o contador de uso e a ordem dos recentes."""
        path = os.path.abspath(path)
        now = datetime.now().isoformat(timespec="seconds")
        for p in self.projects:
            if p.get("path") == path:
                p["last_opened"] = now
                p["open_count"] = int(p.get("open_count", 0)) + 1
                self.projects.sort(key=lambda x: x.get("last_opened", ""), reverse=True)
                self._save()
                return
        self.projects.insert(0, {
            "path": path,
            "name": os.path.basename(path.rstrip("/")) or path,
            "added": now,
            "last_opened": now,
            "open_count": 1,
        })
        self._save()

    def remove(self, path: str) -> None:
        """Remove um caminho da lista de recentes."""
        path = os.path.abspath(path)
        self.projects = [p for p in self.projects if p.get("path") != path]
        self._save()

    def recent(self, limit: int = 20) -> list[dict]:
        """Devolve até ``limit`` repositórios recentes."""
        return self.projects[:limit]

    def set_watch(self, path: str, on: bool) -> None:
        """Liga/desliga o monitoramento de atualizações (sync) de um repo."""
        path = os.path.abspath(path)
        for p in self.projects:
            if p.get("path") == path:
                p["watch"] = bool(on)
                self._save()
                return

    def is_watched(self, path: str) -> bool:
        """Indica se o repositório está marcado para sync."""
        path = os.path.abspath(path)
        return any(p.get("path") == path and p.get("watch") for p in self.projects)

    def watched(self) -> list[dict]:
        """Devolve os projetos marcados para sync."""
        return [p for p in self.projects if p.get("watch")]
