"""O diferencial da agenda: ela aparece sozinha na tela.

Regras (todas configuráveis em Preferences):
- Pendências: se há tarefas por fazer, aparece a cada nagIntervalMin minutos
  (contados da última vez que apareceu ou que o usuário a abriu).
  nagScope = "today": qualquer tarefa não concluída de hoje;
             "overdue": só as que o horário já passou, de hoje e as pendentes de
             dias anteriores (as mesmas do post-it das pendentes).
- Aviso de tarefa: reminderLeadMin minutos antes do horário (0 = na hora).
- Não incomodar: com app em tela cheia ou com um programa da lista em uso (janela
  ativa; agenda/blockers.py), não aparece; se showAfterBlocked, aparece assim que o
  bloqueio acabar: fechar, minimizar ou só trocar de janela. Enquanto segura um aviso,
  confere a cada DEFERRED_MS (uma troca rápida de janela cabe entre dois tiques).
- Cutucada (1.1.0, pedido do usuário): mesmo sem nada por fazer, depois de
  NUDGE_FIRST sem a agenda aparecer nem ser usada, ela aparece "do nada" com uma
  frase (agenda/nudges.py), para a pessoa não esquecer que tem agenda. Se continuar
  sem uso, a próxima vem NUDGE_AGAIN depois; no máximo NUDGES_PER_DAY por dia, só
  dentro do horário do dia (dayStart–dayEnd) e nunca com "nunca" (nagIntervalMin 0).
  Usar a agenda (ativar a janela, gravar algo) ou ela aparecer por outro motivo
  recomeça a contagem. Com bloqueio, espera (não conta como aparição).

A página é o dia do calendário (00:00–24:00): o horário de uma tarefa é o real.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from . import blockers
from .apps import parse_selection
from .data import Repository
from .prefs import Preferences, day_view
from .service import AgendaService

TICK_MS = 20_000
DEFERRED_MS = 3_000                # aviso segurado: confere o bloqueio mais vezes
GRACE = timedelta(minutes=10)      # aviso ainda vale até 10 min depois do horário
NUDGE_FIRST = timedelta(hours=4)   # cutucada: sem uso há 4 h …
NUDGE_AGAIN = timedelta(hours=6)   # … e, se seguir sem uso, mais uma 6 h depois
NUDGES_PER_DAY = 2
NUDGE_COUNT_KEY = "nudge/count"    # quantas já apareceram (escolhe a próxima frase)
def task_moment(day: str, start: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), time.fromisoformat(start))


class Reminders(QObject):
    popRequested = Signal(str)          # motivo, para depuração
    nudgeRequested = Signal(str)        # cutucada: a frase do post-it (vem junto de popRequested)

    def __init__(self, repo: Repository, prefs: Preferences, *, clock=datetime.now,
                 why_blocked=None, nudges=None, store=None, parent=None):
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
        # cutucadas: a frase (nudges.Nudges), o contador guardado (QSettings ou parecido;
        # sem ele, só na memória) e o controle do dia
        self._nudges = nudges
        self._store = store
        self._nudge_total = int(store.value(NUDGE_COUNT_KEY, 0) or 0) if store is not None else 0
        self._nudged_since_use = False  # já cutucou desde a última vez que a agenda foi usada
        self._nudge_day: date | None = None
        self._nudge_today = 0
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.tick)
        self._watch = QTimer(self)
        self._watch.setInterval(DEFERRED_MS)
        self._watch.timeout.connect(self.check_deferred)

    def start(self) -> None:
        self._timer.start()

    @Slot()
    def noteSeen(self) -> None:
        """O usuário abriu/usou a agenda: reinicia a contagem das pendências e das cutucadas."""
        self._last_seen = self._clock()
        self._nudged_since_use = False

    @Slot(int)
    def testIn(self, seconds: int) -> None:
        """Simula um aviso daqui a N segundos, passando pelas regras de bloqueio."""
        QTimer.singleShot(seconds * 1000, lambda: self._request("teste"))

    @Slot(int)
    def testNudgeIn(self, seconds: int) -> None:
        """Simula uma cutucada daqui a N segundos (com bloqueio, não aparece)."""
        QTimer.singleShot(seconds * 1000, lambda: None if self._why_blocked() else self._nudge(count=False))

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
            self._set_deferred("")
            return
        now = self._clock()
        reasons, keys = self.due_reasons(now)
        self._notified.update(keys)
        if self._deferred:
            self.check_deferred()
            return
        if reasons:
            self._request("; ".join(reasons))
        elif self.nudge_due(now) and not self._why_blocked():
            self._nudge()

    @Slot()
    def check_deferred(self) -> None:
        """Há um aviso segurado: se o bloqueio acabou, aparece (ou desiste)."""
        if not self._deferred:
            self._watch.stop()
            return
        if not self._prefs.get("nagEnabled"):
            self._set_deferred("")
            return
        if not self._why_blocked():
            why = self._deferred
            self._set_deferred("")
            if self._prefs.get("showAfterBlocked"):
                self._fire(f"depois do bloqueio ({why})")

    def _set_deferred(self, why: str) -> None:
        self._deferred = why
        if why:
            if not self._watch.isActive():
                self._watch.start()
        else:
            self._watch.stop()

    # ---- cutucadas ----------------------------------------------------
    def nudge_due(self, now: datetime) -> bool:
        if not self._nudges or self._prefs.get("nagIntervalMin") == 0:     # "nunca"
            return False
        start, end = day_view(self._prefs.get("dayStart"), self._prefs.get("dayEnd"))
        if not start <= now.hour * 60 + now.minute < end:                   # de madrugada, não
            return False
        if self._nudge_day == now.date() and self._nudge_today >= NUDGES_PER_DAY:
            return False
        wait = NUDGE_AGAIN if self._nudged_since_use else NUDGE_FIRST
        return now - self._last_seen >= wait

    def _nudge(self, count: bool = True) -> None:
        text = self._nudges.pick(self._nudge_total) if self._nudges else ""
        if not text:
            return
        self._nudge_total += 1
        if self._store is not None:
            self._store.setValue(NUDGE_COUNT_KEY, self._nudge_total)
        if count:                       # o teste das preferências não gasta as do dia
            today = self._clock().date()
            if self._nudge_day != today:
                self._nudge_day, self._nudge_today = today, 0
            self._nudge_today += 1
        self._fire("cutucada")
        if count:
            self._nudged_since_use = True
        self.nudgeRequested.emit(text)

    def _request(self, why: str) -> None:
        if self._why_blocked():
            self._last_seen = self._clock()     # não acumula avisos enquanto bloqueado
            self._set_deferred(why)
            return
        self._fire(why)

    def _fire(self, why: str) -> None:
        self._last_seen = self._clock()
        self._nudged_since_use = False      # apareceu por outro motivo: volta a contar 4 h
        self.popRequested.emit(why)
