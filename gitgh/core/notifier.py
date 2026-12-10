"""Notificador por polling: avisa sobre pushes nos seus repos e execuções de
workflow.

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

from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .i18n import t
from .state import AppState


class Notifier(QObject):
    notify = Signal(str, str)   # título, corpo

    def __init__(self, state: AppState, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.interval_min = 3
        self.watch_pushes = True
        self.watch_workflows = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._enabled = False
        self._busy = False
        self._pushed: dict[str, str] = {}
        self._push_baseline = False
        self._run_status: dict[int, tuple] = {}
        self._run_baseline = False
        self.state.repo_opened.connect(lambda _p: self._reset_runs())

    # ------------------------------------------------------------- controle
    def is_enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, on: bool) -> None:
        self._enabled = on
        if on:
            self._push_baseline = False
            self._run_baseline = False
            self._timer.start(max(1, self.interval_min) * 60 * 1000)
            self._tick()
        else:
            self._timer.stop()

    def _reset_runs(self) -> None:
        self._run_status = {}
        self._run_baseline = False

    # ----------------------------------------------------------------- ciclo
    def _tick(self) -> None:
        if self._busy or not self._enabled or not self.state.gh.installed():
            return
        self._busy = True
        gh = self.state.gh
        want_pushes = self.watch_pushes
        want_runs = self.watch_workflows and bool(self.state.repo_root)

        def work() -> dict:
            data: dict = {}
            if want_pushes:
                data["repos"] = gh.repo_list(limit=200)
            if want_runs:
                data["runs"] = gh.run_list(limit=20)
            return data

        self.state.run(work, on_done=self._process,
                       on_error=lambda _m, _e: self._done())

    def _done(self) -> None:
        self._busy = False

    def _process(self, data: dict) -> None:
        try:
            if "repos" in data:
                self._process_pushes(data["repos"])
            if "runs" in data:
                self._process_runs(data["runs"])
        finally:
            self._busy = False

    def _process_pushes(self, repos: list) -> None:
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
