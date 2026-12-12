"""O diferencial da agenda: ela aparece sozinha na tela.

Regras (todas configuráveis em Preferences):
- Pendências: se há tarefas por fazer, aparece a cada nagIntervalMin minutos
  (contados da última vez que apareceu ou que o usuário a abriu).
  nagScope = "today": qualquer tarefa não concluída de hoje;
             "overdue": só as que o horário já passou, de hoje e as pendentes de
             dias anteriores (as mesmas do post-it das pendentes).
- Aviso de tarefa: reminderLeadMin minutos antes do horário (0 = na hora).
- Não incomodar: com app em tela cheia ou com um programa da lista aberto, não
  aparece; se showAfterBlocked, aparece assim que o bloqueio acabar.

A página é o dia do calendário (00:00–24:00): o horário de uma tarefa é o real.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from . import blockers
from .apps import parse_selection
from .data import Repository
from .prefs import Preferences
from .service import AgendaService

TICK_MS = 20_000
GRACE = timedelta(minutes=10)      # aviso ainda vale até 10 min depois do horário
def task_moment(day: str, start: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), time.fromisoformat(start))


class Reminders(QObject):
    popRequested = Signal(str)          # motivo, para depuração

    def __init__(self, repo: Repository, prefs: Preferences, *, clock=datetime.now,
                 why_blocked=None, parent=None):
        super().__init__(parent)
        self._repo = repo
        # o serviço conta também os dias das tarefas que repetem
        self._svc = AgendaService(repo, today=lambda: self._clock().date())
        self._prefs = prefs
        self._clock = clock
        self._why_blocked = why_blocked or (lambda: blockers.why_blocked(
            prefs.get("blockFullscreen"), parse_selection(prefs.get("blockedApps"))))
        self._last_seen = clock()       # não aparece logo ao abrir: o usuário acabou de ver
        self._notified: set[tuple] = set()
        self._deferred = ""             # motivo de um aviso segurado por bloqueio
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.tick)

    def start(self) -> None:
        self._timer.start()

    @Slot()
    def noteSeen(self) -> None:
        """O usuário abriu/usou a agenda: reinicia a contagem das pendências."""
        self._last_seen = self._clock()

    @Slot(int)
    def testIn(self, seconds: int) -> None:
        """Simula um aviso daqui a N segundos, passando pelas regras de bloqueio."""
        QTimer.singleShot(seconds * 1000, lambda: self._request("teste"))

    # ---- regras -------------------------------------------------------
    def _open_tasks(self, now: datetime) -> list[dict]:
        # véspera (tolerância depois do horário) e dia seguinte (aviso antes das 00:xx)
        days = [(now.date() + timedelta(days=k)).isoformat() for k in (-1, 0, 1)]
        return self._svc.open_tasks(days)

    def due_reasons(self, now: datetime) -> tuple[list[str], list[tuple]]:
        reasons, keys = [], []
        tasks = self._open_tasks(now)
        lead = self._prefs.get("reminderLeadMin")
        if lead >= 0:
            for t in tasks:
                # evento do Google: o horário real (o que fica fora da faixa aparece na borda)
                m = t.get("moment") or task_moment(t["date"], t["start_time"])
                shown = t.get("real_start") or t["start_time"]
                # dia de série: a chave não muda quando ele vira item (id novo); o evento do
                # Google que passa da meia-noite aparece nos dois dias, mas avisa uma vez
                key = (t.get("series_id") or t["id"], m.isoformat(timespec="minutes"), shown)
                if key not in self._notified and m - timedelta(minutes=lead) <= now <= m + GRACE:
                    reasons.append(f"tarefa {shown}: {t['title']}")
                    keys.append(key)
        every = self._prefs.get("nagIntervalMin")
        if every > 0 and now - self._last_seen >= timedelta(minutes=every):
            if self._prefs.get("nagScope") == "overdue":
                today = now.date().isoformat()
                pending = [t for t in tasks if t.get("source") != "google"
                           and t["date"] == today and task_moment(t["date"], t["start_time"]) <= now]
                pending += self._svc.overdue_items()
            else:
                pending = [t for t in tasks if t["date"] == now.date().isoformat()
                           and t.get("source") != "google"]
            if pending:
                reasons.append(f"{len(pending)} pendente(s)")
        return reasons, keys

    @Slot()
    def tick(self) -> None:
        if not self._prefs.get("nagEnabled"):
            self._deferred = ""
            return
        now = self._clock()
        reasons, keys = self.due_reasons(now)
        self._notified.update(keys)
        if self._deferred:
            if not self._why_blocked():
                why, self._deferred = self._deferred, ""
                if self._prefs.get("showAfterBlocked"):
                    self._fire(f"depois do bloqueio ({why})")
            return
        if reasons:
            self._request("; ".join(reasons))

    def _request(self, why: str) -> None:
        if self._why_blocked():
            self._last_seen = self._clock()     # não acumula avisos enquanto bloqueado
            self._deferred = why
            return
        self._fire(why)

    def _fire(self, why: str) -> None:
        self._last_seen = self._clock()
        self.popRequested.emit(why)
