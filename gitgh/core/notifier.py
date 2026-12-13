"""Notifica pushes e execuções de workflow consultando o ``gh`` periodicamente.

Um app local não recebe webhooks do GitHub (não há servidor público), então a
estratégia é consultar o ``gh`` periodicamente e comparar com o estado anterior:

* **pushes**: ``gh repo list`` traz ``pushedAt`` de cada repo numa única chamada;
  quando esse carimbo avança, houve um push (de qualquer pessoa).
* **workflows**: ``gh run list`` no repositório aberto; novas execuções e as que
  passam a ``completed`` geram aviso.

O primeiro ciclo após ativar apenas estabelece a linha de base (não dispara
avisos sobre o que já existia).
"""
from __future__ import annotations

import os
import subprocess
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .i18n import t
from .state import AppState

_SEP = "\x1f"


def _head_commit(path: str) -> Optional[tuple[str, int, str]]:
    """Devolve ``(hash, data do commit, assunto)`` do HEAD; ``None`` se não for repo."""
    try:
        r = subprocess.run(
            ["git", "-C", path, "log", "-1", f"--format=%H{_SEP}%ct{_SEP}%s"],
            capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        h, ct, subj = r.stdout.strip().split(_SEP, 2)
        return h, int(ct), subj
    except ValueError:
        return None


def _git(path: str, args: list[str], timeout: int = 10) -> Optional[str]:
    """Executa ``git -C path`` e devolve o stdout, ou ``None`` em falha."""
    try:
        r = subprocess.run(["git", "-C", path] + args,
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _fetch(path: str) -> None:
    """Busca refs do remoto (não mexe no working tree). Falhas são ignoradas."""
    try:
        subprocess.run(["git", "-C", path, "fetch", "--quiet", "--all"],
                       capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def _remote_status(path: str) -> Optional[tuple[str, int, int]]:
    """Devolve ``(branch, behind, ahead)`` em relação ao upstream."""
    branch = _git(path, ["rev-parse", "--abbrev-ref", "HEAD"])
    if branch is None:
        return None
    up = _git(path, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
    if not up:
        return (branch, 0, 0)
    counts = _git(path, ["rev-list", "--left-right", "--count", f"{up}...HEAD"])
    behind = ahead = 0
    if counts:
        try:
            left, right = counts.split()
            behind, ahead = int(left), int(right)
        except ValueError:
            pass
    return (branch, behind, ahead)


class Notifier(QObject):
    """Compara o estado do GitHub num timer e emite os avisos."""

    notify = Signal(str, str)   # título, corpo

    def __init__(self, state: AppState, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.interval_min = 3
        self.watch_pushes = True
        self.watch_workflows = True
        self.watch_commits = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._enabled = False
        self._busy = False
        self._sync_busy = False
        self._sync_quiet = False
        self.sync_periodic = False
        self.sync_interval_min = 30
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_tick)
        self._pushed: dict[str, str] = {}
        self._push_baseline = False
        self._run_status: dict[int, tuple] = {}
        self._run_baseline = False
        self._head: dict[str, tuple[str, int]] = {}
        self._head_baseline = False
        self.state.repo_opened.connect(lambda _p: self._reset_runs())

    # ------------------------------------------------------------- controle
    def is_enabled(self) -> bool:
        """Indica se o polling periódico está ativo."""
        return self._enabled

    def set_enabled(self, on: bool) -> None:
        """Liga/desliga o polling; ao ligar, refaz a linha de base."""
        self._enabled = on
        if on:
            self._push_baseline = False
            self._run_baseline = False
            self._head_baseline = False
            self._timer.start(max(1, self.interval_min) * 60 * 1000)
            self._run()
        else:
            self._timer.stop()

    def check_now(self) -> None:
        """Verificação manual imediata (funciona mesmo com o periódico desligado)."""
        self._run()

    # ------------------------------------------------------ sync periódico
    def set_sync_periodic(self, on: bool) -> None:
        """Liga/desliga o sync periódico dos repositórios monitorados."""
        self.sync_periodic = bool(on)
        if self.sync_periodic and self.sync_interval_min > 0:
            self._sync_timer.start(self.sync_interval_min * 60 * 1000)
        else:
            self._sync_timer.stop()

    def set_sync_interval(self, minutes: int) -> None:
        """Define o intervalo do sync periódico em minutos (mínimo 1)."""
        self.sync_interval_min = max(1, int(minutes))
        if self.sync_periodic:
            self._sync_timer.start(self.sync_interval_min * 60 * 1000)

    def _sync_tick(self) -> None:
        """Dispara o sync periódico em modo silencioso."""
        # No automático, só avisa quando há novidade (não repete "tudo em dia").
        self.sync_now(quiet_when_empty=True)

    # -------------------------------------------------- sync sob demanda (tray)
    def sync_now(self, quiet_when_empty: bool = False) -> None:
        """Faz ``git fetch`` nos repositórios monitorados e resume o que trazer.

        ``quiet_when_empty``: no modo periódico, não notifica quando não há
        repositório monitorado nem quando está tudo atualizado.
        """
        if self._sync_busy:
            return
        watched = [p for p in self.state.project_store.watched()
                   if p.get("path") and os.path.isdir(p["path"])]
        if not watched:
            if not quiet_when_empty:
                self.notify.emit(
                    t("Sincronizar repositórios"),
                    t("Nenhum repositório monitorado. Marque em Notificações › "
                      "Repositórios monitorados…"))
            return
        self._sync_busy = True
        self._sync_quiet = quiet_when_empty
        self.state.status_message.emit(
            t("Sincronizando repositórios monitorados…"), 4000)
        items = [(p["path"], p.get("name") or os.path.basename(p["path"].rstrip("/")))
                 for p in watched]

        def work() -> list:
            out = []
            for path, name in items:
                _fetch(path)
                st = _remote_status(path)
                if st is not None:
                    out.append((name, st[0], st[1], st[2]))  # name, branch, behind, ahead
            return out

        self.state.run(work, on_done=self._summarize_sync,
                       on_error=lambda _m, _e: setattr(self, "_sync_busy", False))

    def _summarize_sync(self, results: list) -> None:
        """Publica o resumo do sync, ordenado por quantidade de commits atrás."""
        self._sync_busy = False
        updated = [(name, behind) for (name, _branch, behind, _ahead) in results if behind]
        if not updated:
            if not self._sync_quiet:
                self.notify.emit(t("Repositórios sincronizados"),
                                 t("Tudo atualizado — nada novo para trazer."))
            return
        updated.sort(key=lambda x: x[1], reverse=True)
        body = ", ".join(f"{name} ↓{behind}" for name, behind in updated)
        self.notify.emit(
            t("Novidades para trazer"),
            f"{len(updated)} {t('repo(s) com novidades:')} {body}")

    def _reset_runs(self) -> None:
        """Zera o estado das execuções ao abrir outro repositório."""
        self._run_status = {}
        self._run_baseline = False

    # ----------------------------------------------------------------- ciclo
    def _tick(self) -> None:
        """Executa um ciclo de polling, se o notificador estiver ligado."""
        if not self._enabled:
            return
        self._run()

    def _run(self) -> None:
        """Coleta dados do ``gh``/git no pool e agenda o processamento."""
        if self._busy:
            return
        self._busy = True
        gh = self.state.gh
        gh_ok = gh.installed()
        want_pushes = self.watch_pushes and gh_ok
        want_runs = self.watch_workflows and gh_ok and bool(self.state.repo_root)
        want_commits = self.watch_commits
        recents = ([p.get("path") for p in self.state.project_store.recent()]
                   if want_commits else [])
        current = self.state.repo_root

        def work() -> dict:
            data: dict = {}
            if want_pushes:
                data["repos"] = gh.repo_list(limit=200)
            if want_runs:
                data["runs"] = gh.run_list(limit=20)
            if want_commits:
                heads = {}
                for path in recents[:20]:
                    if not path or path == current or not os.path.isdir(path):
                        continue
                    info = _head_commit(path)
                    if info:
                        heads[path] = (os.path.basename(path), *info)
                data["heads"] = heads
            return data

        self.state.run(work, on_done=self._process,
                       on_error=lambda _m, _e: self._done())

    def _done(self) -> None:
        """Marca o ciclo como concluído."""
        self._busy = False

    def _process(self, data: dict) -> None:
        """Processa os dados coletados e libera o ciclo."""
        try:
            if "repos" in data:
                self._process_pushes(data["repos"])
            if "runs" in data:
                self._process_runs(data["runs"])
            if "heads" in data:
                self._process_commits(data["heads"])
        finally:
            self._busy = False

    def _process_commits(self, heads: dict) -> None:
        """Compara os HEADs recentes e avisa sobre commits novos."""
        for path, (name, h, ct, subj) in (heads or {}).items():
            if self._head_baseline:
                old = self._head.get(path)
                if old and old[0] != h and ct >= old[1]:
                    self.notify.emit(t("Novos commits"), f"{name}: {subj}")
        self._head = {path: (h, ct) for path, (name, h, ct, subj) in (heads or {}).items()}
        self._head_baseline = True

    def _process_pushes(self, repos: list) -> None:
        """Compara o ``pushedAt`` de cada repo e avisa sobre pushes novos."""
        new: dict[str, str] = {}
        for r in repos or []:
            name = r.get("nameWithOwner") or r.get("name")
            pushed = r.get("pushedAt")
            if not name:
                continue
            new[name] = pushed
            if self._push_baseline and pushed:
                old = self._pushed.get(name)
                if old and pushed > old:
                    self.notify.emit(t("Novo push"), f"{name} {t('recebeu um push.')}")
        self._pushed = new
        self._push_baseline = True

    def _process_runs(self, runs: list) -> None:
        """Avisa sobre workflows iniciados ou concluídos."""
        for run in runs or []:
            rid = run.get("databaseId")
            if rid is None:
                continue
            status = run.get("status")
            concl = run.get("conclusion")
            prev = self._run_status.get(rid)
            if self._run_baseline:
                wf = run.get("workflowName") or run.get("name") or "workflow"
                title = run.get("displayTitle") or ""
                if prev is None and status != "completed":
                    self.notify.emit(t("Workflow iniciado"), f"{wf} — {title}")
                elif prev is not None and prev[0] != "completed" and status == "completed":
                    self.notify.emit(f"Workflow: {concl or t('concluído')}", f"{wf} — {title}")
            self._run_status[rid] = (status, concl)
        self._run_baseline = True
