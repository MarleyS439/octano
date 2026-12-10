"""Registro de sessão e rastreamento persistente de projetos.

- :class:`SessionLog` mantém todos os comandos executados em memória e os
  espelha em disco (um arquivo por sessão).
- :class:`ProjectStore` guarda os repositórios conhecidos, com estatísticas de
  uso, em ``~/.local/share/gitgh-manager/projects.json``.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QObject, QStandardPaths, Signal

from .runner import CommandResult


def _data_dir() -> str:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    if not base:
        base = os.path.expanduser("~/.local/share/gitgh-manager")
    os.makedirs(base, exist_ok=True)
    return base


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
            self._fh = open(self.log_path, "a", encoding="utf-8")
            self._write_header()
        except OSError:
            self._fh = None

    def _write_header(self) -> None:
        if self._fh:
            self._fh.write(f"# Sessão iniciada em {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            self._fh.flush()

    def record(self, result: CommandResult) -> None:
        self.entries.append(result)
        self.entry_added.emit(result)
        if self._fh:
            try:
                ts = result.started_at.strftime("%H:%M:%S")
                status = "OK" if result.ok else f"FALHA({result.returncode})"
                self._fh.write(
                    f"\n[{ts}] ({result.duration:.2f}s) {status} cwd={result.cwd}\n"
                    f"$ {result.display}\n"
                )
                if result.output:
                    self._fh.write(result.output + "\n")
                self._fh.flush()
            except (OSError, ValueError):
                pass

    def clear(self) -> None:
        self.entries.clear()

    def export(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            for r in self.entries:
                ts = r.started_at.strftime("%Y-%m-%d %H:%M:%S")
                status = "OK" if r.ok else f"FALHA({r.returncode})"
                fh.write(f"[{ts}] ({r.duration:.2f}s) {status}\n$ {r.display}\n")
                if r.output:
                    fh.write(r.output + "\n")
                fh.write("\n")

    def close(self) -> None:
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
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                self.projects = [p for p in data if isinstance(p, dict) and p.get("path")]
        except (OSError, json.JSONDecodeError):
            self.projects = []

    def _save(self) -> None:
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.projects, fh, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass
        self.changed.emit()

    def record_open(self, path: str) -> None:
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
        path = os.path.abspath(path)
        self.projects = [p for p in self.projects if p.get("path") != path]
        self._save()

    def recent(self, limit: int = 20) -> list[dict]:
        return self.projects[:limit]
