"""Estado da interface e casos de uso, expostos ao QML.

Nada aqui sabe como as folhas são desenhadas; o QML não sabe de SQL.
"""
from __future__ import annotations

import logging

log = logging.getLogger("agenda.controller")

import calendar
from datetime import date, datetime, timedelta

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, Property, Qt,
                            QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices

from .data import Repository
from .layout import (DEFAULT_VIEW, MAX_COLUMNS, MIN_PER_LINE, PAGE_MINUTES, clock, layout_day,
                     line_limit, lines_per_hour, page_minute, span, time_range_label)
from .links import find_links, safe_url
from .prefs import Preferences, day_view
from .quotes import DailyQuotes
from .service import MAX_TITLE, AgendaError, AgendaService, plain_details

WEEKDAYS = ["SEGUNDA-FEIRA", "TERÇA-FEIRA", "QUARTA-FEIRA", "QUINTA-FEIRA",
            "SEXTA-FEIRA", "SÁBADO", "DOMINGO"]
MONTHS = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO",
          "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]

# position (0/1) no banco espelha a meia hora, qualquer que seja a página na tela
HALF_HOURS = 60 // MIN_PER_LINE
from .service import SNAP_MINUTES  # noqa: E402  arrastar/esticar anda de 5 em 5 minutos
UPCOMING_LIMIT = 6        # padrão; o bilhete ajusta pelo número de linhas que cabem


def _google_fields(it: dict, off: bool = False) -> dict:
    """O que a tela precisa saber de um item: só leitura e cor da agenda (Google), e se
    o horário está fora do lugar (fora da faixa do dia, ou cortado na meia-noite)."""
    g = it.get("source") == "google"
    return {"readonly": g, "off": off or (bool(it.get("off")) if g else False),
            "color": (it.get("color") or "") if g else "", "calendar": (it.get("calendar") or "") if g else ""}


def _all_day_note(a: dict, iso: str) -> str:
    """Post-it de dia inteiro: "desde 18:00" / "até 14:00" (vem do lugar na página) ou,
    em evento de vários dias, até quando vai."""
    if a.get("note"):
        return a["note"]
    last = a.get("last_page") or iso
    if last > iso:
        d = date.fromisoformat(last)
        return f"até {d.day:02d}/{d.month:02d}"
    return ""


def _upcoming_time(it: dict) -> str:
    if it.get("source") == "google":
        return "" if it.get("all_day") else (it.get("when") or it.get("label") or "")
    return time_range_label(it["start_time"], it.get("end_time")) if it["start_time"] else ""


class SlotsModel(QAbstractListModel):
    """Linhas horárias do dia. Atualiza só as linhas que mudaram, para não
    recriar os campos de texto (o foco e o cursor sobrevivem às gravações)."""

    # entries: tarefas que começam na linha, lado a lado ({itemId, title, important,
    # done, timeLabel, extra, col, startMin, endMin}); ncols: em quantas colunas a
    # linha está dividida; freeCol: coluna livre para escrever uma tarefa nova (-1:
    # nenhuma); covered: nada começa ali e não sobra coluna (sob blocos); canAdd: o "+"
    # na frente da tarefa abre mais uma coluna (openLine) para escrever outra no horário.
    ROLES = ["slotTime", "hourLabel", "lineInHour", "entries", "ncols", "freeCol", "covered",
             "canAdd"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def roleNames(self):
        return {Qt.UserRole + 1 + i: name.encode() for i, name in enumerate(self.ROLES)}

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        i = role - Qt.UserRole - 1
        if 0 <= i < len(self.ROLES):
            return self._rows[index.row()][self.ROLES[i]]
        return None

    def row(self, i: int) -> dict:
        return self._rows[i]

    def set_rows(self, rows: list[dict]) -> None:
        if len(rows) != len(self._rows):
            self.beginResetModel()
            self._rows = rows
            self.endResetModel()
            return
        for i, (old, new) in enumerate(zip(self._rows, rows)):
            if old != new:
                self._rows[i] = new
                idx = self.index(i)
                self.dataChanged.emit(idx, idx)


class AgendaController(QObject):
    dayChanged = Signal()
    blocksChanged = Signal()
    allDayChanged = Signal()
    calendarChanged = Signal()
    upcomingChanged = Signal()
    upcomingLimitChanged = Signal()
    pendingChanged = Signal()
    externalRefreshed = Signal()     # o banco mudou por fora (CLI, MCP, Google)
    localChanged = Signal()          # a tela gravou (o Google envia logo depois)
    viewChanged = Signal()           # faixa do dia ou linhas por hora mudaram

    def __init__(self, repo: Repository, quotes: DailyQuotes | None = None,
                 prefs: Preferences | None = None, parent=None):
        super().__init__(parent)
        self._repo = repo
        self._svc = AgendaService(repo, today=lambda: self._today)   # regras (também da CLI/MCP)
        self._quotes = quotes
        self._prefs = prefs
        if prefs is not None:
            prefs.upcomingModeChanged.connect(self._load_upcoming)
            prefs.upcomingDaysChanged.connect(self._load_upcoming)
            for sig in (prefs.dayStartChanged, prefs.dayEndChanged, prefs.linesPerHourChanged):
                sig.connect(self._update_view)
        self._today = date.today()
        self._selected = self._today
        self._view = (self._today.year, self._today.month)
        self._slots = SlotsModel(self)
        self._blocks: list[dict] = []
        self._all_day: list[dict] = []    # post-its do cabeçalho: Google de dia inteiro / vários dias
        self._split: set[str] = set()   # blocos abertos pelo "+" (só nesta sessão e neste dia)
        self._open_line = -1              # linha aberta pelo "+" na frente da tarefa
        self._priority: dict = {}
        self._cells: list[dict] = []
        self._rows = 5
        self._upcoming: list[dict] = []
        self._upcoming_limit = UPCOMING_LIMIT
        self._pending: list[dict] = []
        # faixa do dia e linhas por hora (agenda/layout.py); a altura da linha é da tela
        self._view_range = DEFAULT_VIEW
        self._lph = 2
        self._compute_view()
        self._midnight = QTimer(self)
        self._midnight.setSingleShot(True)
        self._midnight.timeout.connect(self._on_midnight)
        self._refresh_all()
        self._arm_midnight()

    # ---- propriedades -------------------------------------------------
    def _selected_iso(self):
        return self._selected.isoformat()

    def _day_title(self):
        d = self._selected
        return f"{WEEKDAYS[d.weekday()]}, {d.day} DE {MONTHS[d.month - 1]}"

    def _daily_quote(self):
        return self._quotes.for_date(self._selected) if self._quotes else ""

    def _year_label(self):
        return str(self._selected.year)

    def _get_priority(self):
        return self._priority

    def _get_slots(self):
        return self._slots

    def _get_blocks(self):
        return self._blocks

    def _month_label(self):
        return MONTHS[self._view[1] - 1]

    def _get_cells(self):
        return self._cells

    def _get_rows(self):
        return self._rows

    def _get_upcoming(self):
        return self._upcoming

    def _get_upcoming_limit(self):
        return self._upcoming_limit

    def _set_upcoming_limit(self, n):
        n = max(1, int(n))
        if n != self._upcoming_limit:
            self._upcoming_limit = n
            self.upcomingLimitChanged.emit()
            self._load_upcoming()

    def _is_today_selected(self):
        return self._selected == self._today

    def _lines_per_hour(self):
        return self._lph

    def _compute_view(self) -> bool:
        """Recalcula a faixa e as linhas por hora; True se mudou algo."""
        if self._prefs is not None:
            view = day_view(self._prefs.get("dayStart"), self._prefs.get("dayEnd"))
            choice = self._prefs.get("linesPerHour")
        else:
            view, choice = DEFAULT_VIEW, 0
        lph = lines_per_hour(choice)
        if (view, lph) == (self._view_range, self._lph):
            return False
        self._view_range, self._lph = view, lph
        return True

    def _update_view(self) -> None:
        if self._compute_view():
            self._open_line = -1
            self._split = set()
            self.viewChanged.emit()
            self._load_day()

    selectedDate = Property(str, _selected_iso, notify=dayChanged)
    dayTitle = Property(str, _day_title, notify=dayChanged)
    yearLabel = Property(str, _year_label, notify=dayChanged)
    dailyQuote = Property(str, _daily_quote, notify=dayChanged)
    dayNumber = Property(str, lambda self: f"{self._selected.day:02d}", notify=dayChanged)
    weekdayLabel = Property(str, lambda self: WEEKDAYS[self._selected.weekday()], notify=dayChanged)
    dayMonthLabel = Property(str, lambda self: MONTHS[self._selected.month - 1].capitalize(), notify=dayChanged)
    isToday = Property(bool, _is_today_selected, notify=dayChanged)
    priority = Property("QVariantMap", _get_priority, notify=dayChanged)
    slots = Property(QObject, _get_slots, constant=True)
    # eventos de mais de uma linha: {itemId, title, important, done, start, end
    # (minutos desde as 00:00, já cortados à faixa), timeLabel, column, ncols, extra,
    # split, canSplit, off}
    blocks = Property("QVariantList", _get_blocks, notify=blocksChanged)
    # [{itemId, title, note, color, calendar}]: com eventos, as linhas e blocos usam 3/4
    allDay = Property("QVariantList", lambda self: self._all_day, notify=allDayChanged)
    minutesPerLine = Property(int, lambda self: 60 // self._lph, notify=viewChanged)
    # até esta duração é tarefa de linha (só o início aparece); mais que isso, bloco
    lineLimit = Property(int, lambda self: line_limit(60 // self._lph), notify=viewChanged)
    snapMinutes = Property(int, lambda self: SNAP_MINUTES, constant=True)
    pageMinutes = Property(int, lambda self: PAGE_MINUTES, constant=True)     # 24:00
    linesPerHour = Property(int, _lines_per_hour, notify=viewChanged)
    viewStart = Property(int, lambda self: self._view_range[0], notify=viewChanged)
    viewEnd = Property(int, lambda self: self._view_range[1], notify=viewChanged)
    lineCount = Property(int, lambda self: (self._view_range[1] - self._view_range[0]) * self._lph // 60,
                         notify=viewChanged)
    monthLabel = Property(str, _month_label, notify=calendarChanged)
    calendarYear = Property(str, lambda self: str(self._view[0]), notify=calendarChanged)
    calendarCells = Property("QVariantList", _get_cells, notify=calendarChanged)
    calendarRows = Property(int, _get_rows, notify=calendarChanged)
    upcoming = Property("QVariantList", _get_upcoming, notify=upcomingChanged)
    upcomingLimit = Property(int, _get_upcoming_limit, _set_upcoming_limit, notify=upcomingLimitChanged)
    # pendentes: não concluídas de dias anteriores, inclusive os eventos longos; lista no
    # formato das próximas tarefas, mais itemId, start e end (pm)
    pending = Property("QVariantList", lambda self: self._pending, notify=pendingChanged)
    pendingCount = Property(int, lambda self: len(self._pending), notify=pendingChanged)
    todayIso = Property(str, lambda self: self._today.isoformat(), notify=dayChanged)

    # ---- navegação ----------------------------------------------------
    @Slot(str)
    def selectDate(self, iso: str) -> None:
        self._select(date.fromisoformat(iso))

    @Slot(int)
    def shiftDay(self, n: int) -> None:
        self._select(self._selected + timedelta(days=n))

    @Slot(int)
    def shiftMonth(self, n: int) -> None:
        y, m = self._view
        m += n
        y += (m - 1) // 12
        m = (m - 1) % 12 + 1
        self._view = (y, m)
        self._load_calendar()

    @Slot()
    def goToday(self) -> None:
        self._select(self._today)

    def _select(self, d: date) -> None:
        self._split.clear()
        self._svc.renamed.clear()
        self._open_line = -1
        self._selected = d
        self._view = (d.year, d.month)
        self._load_day()
        self._load_calendar()

    # ---- edição -------------------------------------------------------
    @Slot(int, str)
    def setSlotTitle(self, index: int, title: str) -> None:
        """Tarefa nova escrita no espaço livre de uma linha. Um horário no começo
        ("7:15 Remédio", "13:00-14:30 Reunião") vira o horário, mesmo de outra linha."""
        row = self._slots.row(index)
        if not title.strip():
            return
        try:
            self._svc.add(self._selected.isoformat(), title, default_start=row["slotTime"])
        except AgendaError as e:
            log.info("recusado: %s", e)
            return
        if index == self._open_line:
            self._open_line = -1          # a coluna aberta virou a tarefa nova
        self._after_change()

    # scope (tarefas que repetem): "day" = só este dia, "following" = este e os
    # próximos. A tela pergunta antes de editar (ScopeAsk.qml) e passa a resposta.
    @Slot(str, str)
    @Slot(str, str, str)
    def setItemTitle(self, item_id: str, title: str, scope: str = "day") -> None:
        """Texto de uma tarefa existente (linha ou bloco); vazio apaga. Um horário no
        começo move a tarefa; num bloco, um horário sozinho mantém a duração."""
        self._run(lambda: self._svc.set_title(item_id, title, scope))

    def _run(self, fn) -> None:
        try:
            fn()
        except AgendaError as e:
            log.info("recusado: %s", e)
        self._after_change()

    @Slot(str, result=str)
    def resolveId(self, item_id: str) -> str:
        """O id que a tarefa tem agora (um dia de série vira item ao ser gravado)."""
        seen = set()
        while item_id in self._svc.renamed and item_id not in seen:
            seen.add(item_id)
            item_id = self._svc.renamed[item_id]
        return item_id

    @Slot(str, result="QVariantMap")
    def itemInfo(self, item_id: str) -> dict:
        """O que a ficha da tarefa mostra (TaskCard.qml): título, marcas, local, detalhes e o
        intervalo em minutos da página (tarefa curta sem fim: meia hora)."""
        try:
            it = self._svc.task(self.resolveId(item_id))
        except AgendaError:
            return {}
        sp = span(it["start_time"], it["end_time"]) or (0, MIN_PER_LINE)
        info = {"itemId": it["id"], "title": it["title"], "important": bool(it["important"]),
                "start": sp[0], "end": sp[1], "recurring": bool(it.get("repeat")),
                "date": it["date"], "readonly": False, "done": bool(it["done"]),
                "repeatText": it.get("repeat") or "", "location": it.get("location") or "",
                "details": plain_details(it.get("details")),
                # repetição que só o Google sabe calcular: aqui se muda um dia de cada vez
                "canFollow": bool(it.get("repeat")) and self._svc.repeat_info(it["id"])["freq"] != "dates"}
        if it.get("source") == "google":   # só leitura: o post-it mostra quando e de onde
            info.update(readonly=True, when=it.get("when") or "", calendar=it.get("calendar") or "",
                        color=it.get("color") or "")
        return info

    maxTitle = Property(int, lambda self: MAX_TITLE, constant=True)

    @Slot(str, result="QVariantList")
    def links(self, text: str) -> list:
        """Endereços da web no texto: [{start, end, url, host}]."""
        return find_links(text)

    @Slot(str, result=bool)
    def openLink(self, url: str) -> bool:
        """Abre no navegador padrão. Só http e https (links.safe_url)."""
        url = safe_url(url)
        if not url:
            return False
        ok = QDesktopServices.openUrl(QUrl(url))
        if not ok:
            log.warning("o sistema não abriu o link")       # sem o endereço: pode ser pessoal
        return True

    @Slot(str, str, str)
    @Slot(str, str, str, str)
    def setItemInfo(self, item_id: str, field: str, text: str, scope: str = "day") -> None:
        """Local ("location") ou detalhes ("details") da tarefa; vazio apaga."""
        if field not in ("location", "details"):
            return
        self._run(lambda: self._svc.update(item_id, scope=scope, **{field: text}))

    @Slot(str, result="QVariantMap")
    def repeatInfo(self, item_id: str) -> dict:
        """Para o post-it "Repetir": a regra atual (ou vazia) e a data do dia clicado."""
        try:
            it = self._svc.task(self.resolveId(item_id))
            info = self._svc.repeat_info(it["id"]) or {}
        except AgendaError:
            return {}
        return {"itemId": it["id"], "title": it["title"],
                "date": it.get("series_date") or it["date"], "rule": info}

    @Slot(str, "QVariantMap", result=str)
    def setRepeat(self, item_id: str, rule: dict) -> str:
        """Grava a repetição (vazia = não repetir mais). Devolve "" ou a mensagem de erro."""
        rule = dict(rule or {})
        try:
            if not rule.get("freq"):
                self._svc.set_repeat(self.resolveId(item_id), None)
            else:
                clean = {"freq": rule["freq"], "interval": int(rule.get("interval") or 1)}
                if rule.get("weekdays"):
                    clean["weekdays"] = [int(d) for d in rule["weekdays"]]
                if rule.get("month_day"):
                    clean["month_day"] = int(rule["month_day"])
                if rule.get("until"):
                    clean["until"] = str(rule["until"])
                if rule.get("count"):
                    clean["count"] = int(rule["count"])
                self._svc.set_repeat(self.resolveId(item_id), clean)
        except AgendaError as e:
            return str(e)
        finally:
            self._after_change()
        return ""

    @Slot(str, bool)
    def setSplit(self, item_id: str, on: bool) -> None:
        """O "+" ao lado do bloco abre (manda o bloco para a metade direita e libera
        as linhas da esquerda); clicar fora recolhe. Com tarefa escrita ao lado, o
        bloco continua na metade pela regra normal de sobreposição."""
        if on == (item_id in self._split):
            return
        if on:
            self._split.add(item_id)
        else:
            self._split.discard(item_id)
        self._load_day()

    @Slot(int)
    def setOpenLine(self, index: int) -> None:
        """O "+" na frente da tarefa abre mais uma coluna vazia na linha (os blocos
        do mesmo horário estreitam); -1 recolhe. Escrever ali cria a tarefa e fecha."""
        if index == self._open_line:
            return
        self._open_line = index
        self._load_day()

    @Slot(str, int, int)
    @Slot(str, int, int, str)
    def setItemTimes(self, item_id: str, start: int, end: int, scope: str = "day") -> None:
        """Novo intervalo em minutos da página (arrastar ou esticar um bloco).
        Até 30 min, a tarefa volta a ser de linha."""
        self._run(lambda: self._svc.set_times_pm(item_id, start, end, scope))

    @staticmethod
    def _line_in_hour(start: str) -> int:
        return (page_minute(start) or 0) // MIN_PER_LINE % HALF_HOURS

    @Slot(str, bool)
    def setDone(self, item_id: str, done: bool) -> None:
        self._set_done(item_id, done)

    @Slot(str, bool)
    @Slot(str, bool, str)
    def setImportant(self, item_id: str, important: bool, scope: str = "day") -> None:
        self._run(lambda: self._svc.set_important(item_id, important, scope))

    @Slot(str)
    def setPriorityTitle(self, title: str) -> None:
        title = title.strip()
        pid = self._priority.get("itemId", "")
        if pid:
            if title:
                self._repo.update(pid, title=title)
            else:
                self._repo.soft_delete(pid)
        elif title:
            self._repo.create("day_priority", self._selected.isoformat(), None, title)
        self._after_change()

    @Slot()
    def togglePriorityDone(self) -> None:
        if self._priority.get("itemId"):
            self._set_done(self._priority["itemId"], not self._priority["done"])

    @Slot()
    def togglePriorityImportant(self) -> None:
        if self._priority.get("itemId"):
            self._repo.update(self._priority["itemId"], important=int(not self._priority["important"]))
            self._after_change()

    def _set_done(self, item_id: str, done: bool) -> None:
        self._run(lambda: self._svc.set_done(item_id, done))

    # ---- carregamento -------------------------------------------------
    def _after_change(self) -> None:
        self._reload()
        self.localChanged.emit()

    def _reload(self) -> None:
        self._load_pending()              # antes do calendário, que marca os dias pendentes
        self._load_day()
        self._load_calendar()
        self._load_upcoming()

    def _refresh_all(self) -> None:
        self._reload()

    def _load_day(self) -> None:
        iso = self._selected.isoformat()
        prio = next((it for it in self._repo.items_for_day(iso) if it["kind"] == "day_priority"), None)
        tasks, all_day = self._svc.page(iso)        # com os dias das séries e o Google
        self._split = {self.resolveId(i) for i in self._split} & {it["id"] for it in tasks}  # apagados saem
        # eventos de dia inteiro viram post-its no cabeçalho: a página fica inteira
        v0 = self._view_range[0]
        mpl = 60 // self._lph
        lines, blocks = layout_day(tasks, self._split, self._open_line, max_columns=MAX_COLUMNS,
                                   view=self._view_range, mpl=mpl)
        rows = []
        for i, ln in enumerate(lines):
            slot = clock(v0 + i * mpl)
            rows.append({
                "slotTime": slot,
                "hourLabel": slot if i % self._lph == 0 else "",
                "lineInHour": i % self._lph,
                "entries": [{
                    "itemId": e["item"]["id"], "title": e["item"]["title"],
                    "important": bool(e["item"]["important"]), "done": bool(e["item"]["done"]),
                    "timeLabel": e["item"].get("label") or e["timeLabel"], "extra": e["extra"],
                    "col": e["col"], "startMin": e["start"], "endMin": e["end"],
                    "recurring": bool(e["item"].get("repeat")),
                    "repeatText": e["item"].get("repeat") or "",
                    **_google_fields(e["item"], e["off"]),
                } for e in ln["entries"]],
                "ncols": ln["ncols"],
                "freeCol": ln["freeCol"],
                "covered": ln["covered"],
                "canAdd": ln["canAdd"],
            })
        self._slots.set_rows(rows)
        new_blocks = [{
            "itemId": b["item"]["id"], "title": b["item"]["title"],
            "important": bool(b["item"]["important"]), "done": bool(b["item"]["done"]),
            "start": b["start"], "end": b["end"],
            "timeLabel": b["item"].get("label") or b["timeLabel"],
            "column": b["column"], "ncols": b["ncols"], "extra": b["extra"],
            "split": b["item"]["id"] in self._split,
            "recurring": bool(b["item"].get("repeat")),
            "repeatText": b["item"].get("repeat") or "",
            **_google_fields(b["item"], b["off"]),
            # o "+" só aparece no bloco sozinho, de largura inteira
            "canSplit": b["ncols"] == 1,
        } for b in blocks]
        new_all_day = [{"itemId": a["id"], "title": a["title"], "note": _all_day_note(a, iso),
                        "color": a.get("color") or "", "calendar": a.get("calendar") or "",
                        "holiday": int(a.get("holiday") or 0)}
                       for a in all_day]
        if new_all_day != self._all_day:
            self._all_day = new_all_day
            self.allDayChanged.emit()
        if new_blocks != self._blocks:
            # o Repeater recria os blocos quando a lista muda: só troca se mudou
            self._blocks = new_blocks
            self.blocksChanged.emit()
        self._priority = {
            "itemId": prio["id"] if prio else "",
            "title": prio["title"] if prio else "",
            "important": bool(prio and prio["important"]),
            "done": bool(prio and prio["done"]),
        }
        self.dayChanged.emit()

    def _load_calendar(self) -> None:
        y, m = self._view
        first = date(y, m, 1)
        days = calendar.monthrange(y, m)[1]
        offset = (first.weekday() + 1) % 7          # semana começa no domingo
        rows = (offset + days + 6) // 7
        flags = self._svc.month_flags(first.isoformat(), date(y, m, days).isoformat())
        pending_days = {p["iso"] for p in self._pending}
        holidays = self._repo.gcal_holidays(first.isoformat(), date(y, m, days).isoformat())
        cells = []
        for i in range(rows * 7):
            dn = i - offset + 1
            if 1 <= dn <= days:
                d = date(y, m, dn)
                has, imp = flags.get(d.isoformat(), (False, False))
                cells.append({"day": dn, "iso": d.isoformat(), "today": d == self._today,
                              "selected": d == self._selected, "hasItems": has, "hasImportant": imp,
                              "hasPending": d.isoformat() in pending_days,
                              "holiday": d.isoformat() in holidays})
            else:
                cells.append({"day": 0, "iso": "", "today": False, "selected": False,
                              "hasItems": False, "hasImportant": False, "hasPending": False,
                              "holiday": False})
        self._cells = cells
        self._rows = rows
        self.calendarChanged.emit()

    def _load_upcoming(self) -> None:
        # Regra: tarefas não concluídas a partir de amanhã; só as importantes ou
        # todas, conforme a preferência. Agrupadas por dia, como as horas na
        # agenda: a data aparece só na 1ª linha do grupo, que sabe quantas ocupa.
        only_important = self._prefs is None or self._prefs.get("upcomingMode") != "all"
        days = int(self._prefs.get("upcomingDays")) if self._prefs is not None else 0
        items = self._svc.upcoming_items(self._upcoming_limit, only_important, days)
        out = []
        for it in items:
            d = date.fromisoformat(it["date"])
            label = f"{d.day:02d}/{d.month:02d}"
            if d.year != self._today.year:
                label += f"/{d.year % 100:02d}"
            first = not out or out[-1]["iso"] != it["date"]
            out.append({"iso": it["date"], "dateLabel": label, "title": it["title"],
                        "timeLabel": _upcoming_time(it), "important": bool(it["important"]),
                        "readonly": it.get("source") == "google",
                        "color": (it.get("color") or "") if it.get("source") == "google" else "",
                        "recurring": bool(it.get("repeat")),
                        "firstOfDay": first, "dayRows": 1})
            if not first:
                head = next(e for e in reversed(out) if e["firstOfDay"])
                head["dayRows"] += 1
        self._upcoming = out
        self.upcomingChanged.emit()

    def _load_pending(self) -> None:
        out = []
        for it in self._svc.overdue_items():
            d = date.fromisoformat(it["date"])
            label = f"{d.day:02d}/{d.month:02d}"
            if d.year != self._today.year:
                label += f"/{d.year % 100:02d}"
            sp = span(it["start_time"], it.get("end_time")) or (0, MIN_PER_LINE)
            first = not out or out[-1]["iso"] != it["date"]
            out.append({"itemId": it["id"], "iso": it["date"], "dateLabel": label,
                        "title": it["title"],
                        "timeLabel": time_range_label(it["start_time"], it.get("end_time"))
                                     if it["start_time"] else "",
                        "important": bool(it["important"]), "start": sp[0], "end": sp[1],
                        "recurring": bool(it.get("repeat")),
                        "firstOfDay": first, "dayRows": 1})
            if not first:
                head = next(e for e in reversed(out) if e["firstOfDay"])
                head["dayRows"] += 1
        if out != self._pending:
            self._pending = out
            self.pendingChanged.emit()

    @Slot(str)
    @Slot(str, str)
    def deleteItem(self, item_id: str, scope: str = "day") -> None:
        self._split.discard(item_id)
        self._run(lambda: self._svc.delete(item_id, scope))

    @Slot(str, str, int, int)
    def reschedule(self, item_id: str, iso: str, start: int, end: int) -> None:
        """Reagendar (pendentes): outro dia e horário (minutos da página); move, não copia.
        Evento longo continua longo (início e fim)."""
        self._run(lambda: self._svc.move(item_id, iso, start, end))

    @Slot(str, str)
    def moveToDay(self, item_id: str, iso: str) -> None:
        """Outro dia, no mesmo horário (arrastar até o calendário). Move, não copia;
        num dia de série, só aquele dia."""
        self._run(lambda: self._svc.move(self.resolveId(item_id), iso))

    @Slot()
    def completeAllPending(self) -> None:
        self._svc.complete_all_pending()
        self._after_change()

    @Slot()
    def bringAllPendingToday(self) -> None:
        """Todas as pendentes para hoje, cada uma no seu horário."""
        self._svc.bring_pending_today()
        self._after_change()

    def shown_counts(self) -> dict:
        """O que a tela mostra agora (para o "status" da linha de comando)."""
        rows = [self._slots.row(i) for i in range(self._slots.rowCount())]
        return {"day_tasks": sum(len(r["entries"]) for r in rows) + len(self._blocks),
                "all_day": len(self._all_day), "pending": len(self._pending)}

    def refreshExternal(self) -> None:
        """O banco mudou por fora (linha de comando, MCP): recarrega tudo."""
        self._split = {i for i in self._split if self._exists(i)}
        self._reload()
        self.externalRefreshed.emit()

    def _exists(self, item_id: str) -> bool:
        try:
            self._svc.task(item_id)
            return True
        except AgendaError:
            return False

    # ---- virada do dia ------------------------------------------------
    def _arm_midnight(self) -> None:
        now = datetime.now()
        nxt = datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
        self._midnight.start(int((nxt - now).total_seconds() * 1000) + 1000)

    def _on_midnight(self) -> None:
        was_today = self._selected == self._today
        self._today = date.today()
        if was_today:
            self._selected = self._today
            self._view = (self._today.year, self._today.month)
        self._refresh_all()
        self._arm_midnight()
