"""Google Agenda na tela: estado da conexão, escolha das agendas e sincronização.

Mão dupla (agenda/gtwoway.py): as tarefas vão e voltam pela agenda própria
("Agenda Insistente"); as outras agendas são só leitura (agenda/gcal.py).
- ciclo rápido a cada 2 min: só a mão dupla (o que mudou no Google, desde o syncToken,
  e o que mudou aqui);
- ciclo lento a cada 15 min: também as outras agendas e os dias das repetições que
  só o Google sabe calcular;
- logo depois de gravar na tela (3 s, para juntar várias mudanças seguidas).

A conversa com o Google roda numa thread, com conexão própria ao banco (SQLite em
WAL): a janela não trava esperando a rede nem o navegador do login. Ao terminar,
a tela recarrega (controller.refreshExternal), como quando a linha de comando grava.
Uma trava de arquivo (gcal.sync_lock) impede o app e a linha de comando de
sincronizarem ao mesmo tempo.
"""
from __future__ import annotations

import logging

log = logging.getLogger("agenda.gsync")

import threading
import time
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from . import gcal, gtwoway
from .data import Repository

FAST_EVERY_MS = 2 * 60 * 1000       # mão dupla
SLOW_EVERY_S = 15 * 60               # + leitura das outras agendas
FIRST_SYNC_MS = 4000                 # logo depois de abrir (sem atrasar o 1º quadro)
PUSH_DELAY_MS = 3000                 # depois de gravar na tela


class GoogleSync(QObject):
    stateChanged = Signal()
    _finished = Signal(str, str, bool)   # tarefa, erro, desconectou (da thread para a tela)

    def __init__(self, repo: Repository, db_path: str, config_dir: Path, on_change=None,
                 parent=None, auth: gcal.GoogleAuth | None = None):
        super().__init__(parent)
        self._repo = repo
        self._db_path = db_path
        self._auth = auth or gcal.GoogleAuth(config_dir)
        self._on_change = on_change
        self._busy = ""                  # "" | "connect" | "sync"
        self._error = ""
        self._state: dict = {}
        self._last_slow = 0.0
        self._dirty_seen = -1            # pendências de envio ao fim do último ciclo
        self._cancel: threading.Event | None = None
        self._finished.connect(self._done)
        self._timer = QTimer(self)
        self._timer.setInterval(FAST_EVERY_MS)
        self._timer.timeout.connect(self._tick)
        self._push = QTimer(self)
        self._push.setSingleShot(True)
        self._push.setInterval(PUSH_DELAY_MS)
        self._push.timeout.connect(lambda: self._sync(slow=False))
        self.reload()

    def start(self) -> None:
        self._timer.start()
        if self._auth.connected():
            QTimer.singleShot(FIRST_SYNC_MS, self.syncNow)

    # ---- estado ---------------------------------------------------------
    def reload(self) -> None:
        self._state = gcal.status(self._repo, self._auth)
        self.stateChanged.emit()

    @staticmethod
    def _when(s: str) -> str:
        if not s:
            return ""
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return s
        day = "hoje" if dt.date() == date.today() else dt.strftime("%d/%m")
        return f"{day} às {dt.strftime('%H:%M')}"

    def _last_sync_label(self) -> str:
        s = self._state
        return self._when(max(s.get("last_sync") or "", s.get("last_two_way") or ""))

    configured = Property(bool, lambda self: self._state.get("configured", False), notify=stateChanged)
    # de onde vem o cliente OAuth: "bundled" (o do pacote), "own" (arquivo do usuário) ou ""
    clientSource = Property(str, lambda self: self._state.get("client_source", ""), notify=stateChanged)
    connected = Property(bool, lambda self: self._state.get("connected", False), notify=stateChanged)
    account = Property(str, lambda self: self._state.get("account", ""), notify=stateChanged)
    busy = Property(str, lambda self: self._busy, notify=stateChanged)
    lastSync = Property(str, _last_sync_label, notify=stateChanged)
    error = Property(str, lambda self: self._error or "; ".join(self._state.get("errors", [])),
                     notify=stateChanged)
    calendars = Property("QVariantList", lambda self: self._state.get("calendars", []), notify=stateChanged)
    # mão dupla: off | reconnect | choice | starting | on
    twoWay = Property(str, lambda self: self._state.get("two_way", "off"), notify=stateChanged)
    ownCalendar = Property(str, lambda self: self._state.get("own_calendar") or gtwoway.OWN_NAME,
                           notify=stateChanged)
    toSend = Property(int, lambda self: self._state.get("to_send", 0), notify=stateChanged)
    needsChoice = Property(int, lambda self: self._state.get("needs_choice", 0), notify=stateChanged)

    # ---- ações ----------------------------------------------------------
    @Slot(str, result=str)
    def setClientFile(self, path: str) -> str:
        """O JSON do cliente OAuth ("App para computador") baixado do Google Cloud.
        Devolve "" ou a mensagem de erro."""
        if path.startswith("file:"):
            path = QUrl(path).toLocalFile()
        try:
            self._auth.set_client(path)
        except (OSError, ValueError, gcal.GoogleError) as e:
            return f"Não consegui usar esse arquivo: {e}"
        self._error = ""
        self.reload()
        return ""

    @Slot()
    def connectAccount(self) -> None:
        """Abre o navegador para autorizar e, autorizado, sincroniza. Serve também para
        reconectar (autorização antiga, só leitura)."""
        cancel = self._cancel = threading.Event()

        def work(repo):
            self._auth.authorize(cancel=cancel)
            return self._cycle(repo, slow=True)
        self._spawn("connect", work)

    @Slot()
    def cancelConnect(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    @Slot(str)
    def resolveChoice(self, choice: str) -> None:
        """"merge": junta as tarefas daqui com as do Google; "discard": fica só o que
        está no Google (as daqui são apagadas; há cópia do banco antes)."""
        if choice not in gtwoway.CHOICES:
            return
        self._spawn("sync", lambda repo: self._cycle(repo, slow=True, choice=choice))

    @Slot()
    def disconnectAccount(self) -> None:
        """Revoga a autorização, apaga o token e tira os eventos do Google da agenda.
        As tarefas ficam (só aqui) e não vão mais para o Google."""
        if self._busy:
            return
        self._auth.disconnect()
        self._repo.gcal_clear()
        self._error = ""
        self._changed()

    @Slot()
    def syncNow(self) -> None:
        self._sync(slow=True)

    @Slot()
    def localChanged(self) -> None:
        """A tela gravou: envia daqui a pouco (junta várias mudanças seguidas)."""
        if self._state.get("two_way") == "on":
            self._push.start()

    def externalChanged(self) -> None:
        """O banco mudou por fora (linha de comando, MCP, ou a própria sincronização):
        envia se apareceu coisa nova para enviar. Comparar com o fim do último ciclo
        evita repetir a cada 3 s uma tarefa que o Google recusa."""
        if self._busy or self._state.get("two_way") != "on":
            return
        n = self._repo.g_dirty_count()
        if n and n != self._dirty_seen:
            self._push.start()

    @Slot(str, bool)
    def setCalendarSelected(self, cal_id: str, on: bool) -> None:
        """Escolher traz os eventos (sincroniza); desmarcar os tira na hora."""
        self._repo.gcal_select(cal_id, on)
        self._changed()
        if on:
            self.syncNow()

    @Slot(str, bool)
    def setCalendarUpcoming(self, cal_id: str, on: bool) -> None:
        """A agenda aparece (ou não) no bilhete "Próximas tarefas"."""
        self._repo.gcal_set_upcoming(cal_id, on)
        self._changed()

    # ---- ciclo ----------------------------------------------------------
    def _tick(self) -> None:
        self._sync(slow=time.monotonic() - self._last_slow >= SLOW_EVERY_S)

    def _sync(self, slow: bool) -> None:
        if not self._auth.connected():
            return
        if self._busy:                   # já sincronizando: tenta de novo logo depois
            self._push.start()
            return
        self._spawn("sync", lambda repo: self._cycle(repo, slow=slow))

    def _cycle(self, repo, slow: bool, choice: str | None = None) -> dict:
        with gcal.sync_lock(self._auth.dir):
            api = gcal.GoogleCalendarApi(self._auth, http=self._auth.http)
            r = gtwoway.cycle(repo, self._auth, api, date.today(), _now(), choice=choice, slow=slow)
        if slow:
            self._last_slow = time.monotonic()
        self._dirty_seen = repo.g_dirty_count()
        return r

    # ---- thread ---------------------------------------------------------
    def _spawn(self, kind: str, work) -> None:
        if self._busy:
            return
        self._busy = kind
        self._error = ""
        self.stateChanged.emit()

        def run():
            err, lost = "", False
            repo = None
            try:
                repo = Repository(self._db_path)
                result = work(repo)
                if isinstance(result, dict) and result.get("errors"):
                    err = "; ".join(result["errors"])
            except gcal.Busy:
                err = ""                    # a linha de comando está sincronizando: fica para depois
            except gcal.NotConnected as e:
                err, lost = str(e), True
            except gcal.GoogleError as e:
                err = str(e)
            except Exception as e:          # rede, JSON: não derruba a thread em silêncio
                err = f"Falha inesperada: {e}"
            finally:
                if repo is not None:
                    repo.cx.close()
            self._finished.emit(kind, err, lost)

        threading.Thread(target=run, name=f"google-{kind}", daemon=True).start()

    def _done(self, kind: str, err: str, lost: bool) -> None:
        self._busy = ""
        self._cancel = None
        self._error = err
        if lost and self._auth.token():
            # autorização expirada ou revogada: o token não serve mais (conectar de novo)
            self._auth.token_path.unlink(missing_ok=True)
        if err:
            log.warning("google: %s", err)
        self._changed()

    def _changed(self) -> None:
        self.reload()
        if self._on_change:
            self._on_change()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
