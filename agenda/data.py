"""Persistência local em SQLite.

Decisões do modelo:
- id UUID, updated_at e exclusão lógica (deleted_at): deixam a porta aberta
  para sincronização sem implementá-la agora.
- date é a data LOCAL ('YYYY-MM-DD'); start_time é 'HH:MM' ou NULL.
- Cada linha da página vale meia hora: a 1ª linha da hora é HH:00 e a 2ª é
  HH:30. start_time é a verdade; position (0/1) só espelha a linha.
  "Uma tarefa por linha" é limitação da interface: o banco aceita várias.
- end_time ('HH:MM' ou NULL = 30 min). Mais de uma linha vira bloco na página.
- A página é o dia do calendário (00:00–24:00; migração 9, 2026-12-12). Uma tarefa
  não passa da meia-noite: fim '00:00' é a meia-noite do fim do dia.
- Migrações por PRAGMA user_version desde a primeira versão.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
    CREATE TABLE items (
        id           TEXT PRIMARY KEY,
        kind         TEXT NOT NULL CHECK (kind IN ('task', 'day_priority')),
        date         TEXT NOT NULL,
        start_time   TEXT,
        title        TEXT NOT NULL,
        important    INTEGER NOT NULL DEFAULT 0,
        done         INTEGER NOT NULL DEFAULT 0,
        completed_at TEXT,
        created_at   TEXT NOT NULL,
        updated_at   TEXT NOT NULL,
        deleted_at   TEXT
    );
    CREATE INDEX ix_items_date ON items(date) WHERE deleted_at IS NULL;
    CREATE INDEX ix_items_important ON items(date) WHERE important = 1 AND deleted_at IS NULL;
    """),
    (2, """
    ALTER TABLE items ADD COLUMN position INTEGER NOT NULL DEFAULT 0;
    """),
    # A 2ª linha da hora passou a significar meia hora (2026-12-11).
    (3, """
    UPDATE items
       SET start_time = substr(start_time, 1, 3) || '30',
           updated_at = strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')
     WHERE kind = 'task' AND position = 1 AND start_time LIKE '__:00';
    """),
    # Eventos longos (2026-12-11): NULL = meia hora a partir do início.
    (4, """
    ALTER TABLE items ADD COLUMN end_time TEXT;
    """),
    # Repetição (2026-12-12): a série guarda a regra; os dias são calculados.
    # Um dia que o usuário mexeu (concluiu, editou, apagou) vira um item com
    # series_id e series_date (o dia da série que ele substitui, mesmo se foi
    # movido para outra data). Item apagado com series_date = "esse dia não acontece".
    (5, """
    CREATE TABLE series (
        id          TEXT PRIMARY KEY,
        title       TEXT NOT NULL,
        start_time  TEXT,
        end_time    TEXT,
        important   INTEGER NOT NULL DEFAULT 0,
        freq        TEXT NOT NULL CHECK (freq IN ('daily', 'weekly', 'monthly', 'yearly')),
        interval    INTEGER NOT NULL DEFAULT 1,
        weekdays    TEXT,
        month_day   INTEGER,
        start_date  TEXT NOT NULL,
        until_date  TEXT,
        count       INTEGER,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        deleted_at  TEXT
    );
    ALTER TABLE items ADD COLUMN series_id TEXT;
    ALTER TABLE items ADD COLUMN series_date TEXT;
    CREATE INDEX ix_items_series ON items(series_id, series_date);
    """),
    # Google Agenda (2026-12-12): cópia local, só leitura, das agendas escolhidas.
    # Mão única (Google → agenda); a sincronização troca tudo o que está na janela.
    # start/end em horário de Brasília: 'AAAA-MM-DDTHH:MM', ou 'AAAA-MM-DD' no dia
    # inteiro (fim exclusivo, como no Google).
    (6, """
    CREATE TABLE gcal_calendars (
        id          TEXT PRIMARY KEY,
        summary     TEXT NOT NULL,
        color       TEXT,
        is_primary  INTEGER NOT NULL DEFAULT 0,
        access_role TEXT,
        selected    INTEGER NOT NULL DEFAULT 0,
        position    INTEGER NOT NULL DEFAULT 0,
        synced_at   TEXT,
        last_error  TEXT
    );
    CREATE TABLE gcal_events (
        uid          TEXT PRIMARY KEY,
        calendar_id  TEXT NOT NULL,
        event_id     TEXT NOT NULL,
        summary      TEXT NOT NULL,
        all_day      INTEGER NOT NULL,
        start        TEXT NOT NULL,
        end          TEXT NOT NULL,
        location     TEXT,
        html_link    TEXT,
        recurring_id TEXT,
        updated      TEXT
    );
    CREATE INDEX ix_gcal_events_start ON gcal_events(start);
    CREATE INDEX ix_gcal_events_cal ON gcal_events(calendar_id);
    """),
    # Google Agenda de mão dupla (2026-12-12): as tarefas vão para uma agenda própria
    # no Google ("Agenda Insistente") e voltam de lá. g_rev sobe a cada gravação local;
    # g_pushed é a revisão que o Google já tem (g_rev > g_pushed = falta enviar).
    # g_id: id do evento no Google; g_parent: o evento repetido de que ele é um dia;
    # g_etag: a versão que o Google devolveu (para reconhecer o próprio eco).
    # series ganha freq 'dates' (repetição que só o Google sabe calcular: os dias vêm
    # prontos em dates) e é recriada para o CHECK aceitar o valor novo.
    (7, """
    CREATE TABLE series_new (
        id          TEXT PRIMARY KEY,
        title       TEXT NOT NULL,
        start_time  TEXT,
        end_time    TEXT,
        important   INTEGER NOT NULL DEFAULT 0,
        freq        TEXT NOT NULL CHECK (freq IN ('daily', 'weekly', 'monthly', 'yearly', 'dates')),
        interval    INTEGER NOT NULL DEFAULT 1,
        weekdays    TEXT,
        month_day   INTEGER,
        start_date  TEXT NOT NULL,
        until_date  TEXT,
        count       INTEGER,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL,
        deleted_at  TEXT,
        dates       TEXT,
        g_id        TEXT,
        g_rev       INTEGER NOT NULL DEFAULT 1,
        g_pushed    INTEGER NOT NULL DEFAULT 0,
        g_etag      TEXT
    );
    INSERT INTO series_new (id, title, start_time, end_time, important, freq, interval, weekdays,
                            month_day, start_date, until_date, count, created_at, updated_at, deleted_at)
         SELECT id, title, start_time, end_time, important, freq, interval, weekdays,
                month_day, start_date, until_date, count, created_at, updated_at, deleted_at FROM series;
    DROP TABLE series;
    ALTER TABLE series_new RENAME TO series;
    CREATE INDEX ix_series_gid ON series(g_id);
    ALTER TABLE items ADD COLUMN g_id TEXT;
    ALTER TABLE items ADD COLUMN g_parent TEXT;
    ALTER TABLE items ADD COLUMN g_rev INTEGER NOT NULL DEFAULT 1;
    ALTER TABLE items ADD COLUMN g_pushed INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE items ADD COLUMN g_etag TEXT;
    CREATE INDEX ix_items_gid ON items(g_id);
    ALTER TABLE gcal_calendars ADD COLUMN is_own INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE gsync_meta (key TEXT PRIMARY KEY, value TEXT);
    """),
    # Feriados e "Próximas" (2026-12-12, pedido do usuário). holiday: 1 = feriado (risca o
    # dia no calendário, como o fim de semana), 2 = data comemorativa (só aparece no dia),
    # 0 = evento comum. in_upcoming: a agenda aparece nas "Próximas tarefas".
    (8, """
    ALTER TABLE gcal_events ADD COLUMN holiday INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE gcal_calendars ADD COLUMN in_upcoming INTEGER NOT NULL DEFAULT 1;
    """),
    # A página vira o dia do calendário (2026-12-12, pedido do usuário: horário do dia
    # configurável de 00:00 a 24:00). Antes ela ia das 06:00 à 01:00, e o que começava
    # antes das 06:00 (só 00:xx existia) era o fim da página da véspera: o dia real é o
    # seguinte. Função em Python, abaixo (_m9_calendar_day).
    (9, "_m9_calendar_day"),
    # Local e detalhes da tarefa (2026-12-16, pedido do usuário: a ficha da tarefa). No
    # Google são location e description. NULL = nunca lido nem escrito aqui ('' = vazio):
    # um NULL não é enviado, senão apagaria o que alguém escreveu no celular antes desta
    # versão. Pelo mesmo motivo a próxima sincronização lê tudo de novo (sem syncToken e
    # sem os etags, que fariam o evento ser pulado como eco).
    (10, """
    ALTER TABLE items ADD COLUMN location TEXT;
    ALTER TABLE items ADD COLUMN details TEXT;
    ALTER TABLE series ADD COLUMN location TEXT;
    ALTER TABLE series ADD COLUMN details TEXT;
    ALTER TABLE gcal_events ADD COLUMN details TEXT;
    UPDATE items SET g_etag = NULL WHERE g_id IS NOT NULL;
    UPDATE series SET g_etag = NULL WHERE g_id IS NOT NULL;
    DELETE FROM gsync_meta WHERE key = 'sync_token';
    """),
]

ORDER_IN_DAY = "start_time IS NOT NULL, start_time, position, created_at"


def _next_iso(iso: str | None) -> str | None:
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat() if iso else iso


def _m9_calendar_day(cx: sqlite3.Connection) -> None:
    """Tarefas e séries das 00:xx (página da véspera) passam para o dia real. O horário
    real não muda, então o Google não precisa saber (g_rev fica como está). Um fim
    depois da meia-noite (23:30–01:00) vira a própria meia-noite: esse sim muda o evento,
    então o que já está no Google (g_id) sobe g_rev e updated_at, para ir na próxima
    sincronização e vencer o conflito (senão o evento até 01:00 voltaria e, passando da
    meia-noite, deixaria de ser tarefa)."""
    early = cx.execute("SELECT id, freq, weekdays, month_day, start_date, until_date, dates"
                       " FROM series WHERE start_time IS NOT NULL AND start_time < '06:00'").fetchall()
    for sid, freq, weekdays, month_day, start_date, until_date, dates in early:
        wd = ",".join(str((int(x) + 1) % 7) for x in weekdays.split(",")) if weekdays else weekdays
        md = min(31, month_day + 1) if month_day else month_day     # dia 31 fica (aproximação)
        ds = ",".join(_next_iso(x) for x in dates.split(",") if x) if dates else dates
        cx.execute("UPDATE series SET weekdays = ?, month_day = ?, start_date = ?, until_date = ?,"
                   " dates = ? WHERE id = ?",
                   (wd, md, _next_iso(start_date), _next_iso(until_date), ds, sid))
        cx.execute("UPDATE items SET series_date = date(series_date, '+1 day')"
                   " WHERE series_id = ? AND series_date IS NOT NULL", (sid,))
    cx.execute("UPDATE items SET date = date(date, '+1 day')"
               " WHERE start_time IS NOT NULL AND start_time < '06:00'")
    late = ("start_time >= '06:00' AND end_time IS NOT NULL AND end_time > '00:00'"
            " AND end_time < '06:00'")
    now = now_utc()
    for table in ("items", "series"):
        cx.execute(f"UPDATE {table} SET g_rev = g_rev + 1, updated_at = ?"
                   f" WHERE {late} AND g_id IS NOT NULL", (now,))
        cx.execute(f"UPDATE {table} SET end_time = '00:00' WHERE {late}")


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Repository:
    def __init__(self, path: str):
        # timeout: o app e a linha de comando/MCP podem gravar ao mesmo tempo
        self.cx = sqlite3.connect(path, timeout=10)
        self.cx.row_factory = sqlite3.Row
        self.cx.execute("PRAGMA journal_mode=WAL")
        self.cx.execute("PRAGMA busy_timeout = 10000")
        self._migrate()

    def data_version(self) -> int:
        """Muda quando OUTRA conexão (linha de comando, MCP) grava no banco."""
        return self.cx.execute("PRAGMA data_version").fetchone()[0]

    def _migrate(self) -> None:
        version = self.cx.execute("PRAGMA user_version").fetchone()[0]
        for target, script in MIGRATIONS:
            if version < target:
                if script.startswith("_m"):          # migração em Python, numa transação
                    with self.cx:
                        globals()[script](self.cx)
                        self.cx.execute(f"PRAGMA user_version = {target}")
                else:
                    self.cx.executescript(script)
                    self.cx.execute(f"PRAGMA user_version = {target}")
                self.cx.commit()

    def is_empty(self) -> bool:
        return self.cx.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0

    def items_for_day(self, day: str) -> list[dict]:
        rows = self.cx.execute(
            "SELECT * FROM items WHERE date = ? AND deleted_at IS NULL ORDER BY created_at",
            (day,)).fetchall()
        return [dict(r) for r in rows]

    def get(self, item_id: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM items WHERE id = ? AND deleted_at IS NULL",
                              (item_id,)).fetchone()
        return dict(row) if row else None

    def create(self, kind: str, day: str, start_time: str | None, title: str,
               important: bool = False, done: bool = False, position: int = 0,
               end_time: str | None = None, series_id: str | None = None,
               series_date: str | None = None, created_at: str | None = None,
               location: str | None = None, details: str | None = None) -> str:
        """created_at: um dia da série que vira item herda a data de criação da série
        (a ordem das colunas na página não muda ao concluir ou editar)."""
        item_id = str(uuid.uuid4())
        now = now_utc()
        with self.cx:
            self.cx.execute(
                "INSERT INTO items (id, kind, date, start_time, end_time, position, title, important,"
                " done, completed_at, created_at, updated_at, series_id, series_date, location, details)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (item_id, kind, day, start_time, end_time, position, title, int(important), int(done),
                 now if done else None, created_at or now, now, series_id, series_date,
                 location, details))
        return item_id

    _UPDATABLE = {"title", "important", "done", "completed_at", "date", "start_time", "end_time",
                  "position", "series_id", "series_date", "location", "details"}

    def update(self, item_id: str, **fields) -> None:
        cols = [k for k in fields if k in self._UPDATABLE]
        if not cols:
            return
        sets = ", ".join(f"{c} = ?" for c in cols)
        values = [fields[c] for c in cols] + [now_utc(), item_id]
        with self.cx:
            self.cx.execute(f"UPDATE items SET {sets}, updated_at = ?, g_rev = g_rev + 1 WHERE id = ?",
                            values)

    def get_any(self, item_id: str) -> dict | None:
        """Como get, mas também as excluídas (para restaurar)."""
        row = self.cx.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return dict(row) if row else None

    def restore(self, item_id: str) -> None:
        with self.cx:
            self.cx.execute("UPDATE items SET deleted_at = NULL, updated_at = ?, g_rev = g_rev + 1"
                            " WHERE id = ?", (now_utc(), item_id))

    def search(self, text: str, first: str | None = None, last: str | None = None,
               include_done: bool = True, limit: int = 50) -> list[dict]:
        """Tarefas cujo título contém o texto (sem diferenciar maiúsculas), por data."""
        where = ["kind = 'task'", "deleted_at IS NULL", "title LIKE ? ESCAPE '\\'"]
        esc = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        args: list = [f"%{esc}%"]
        if first:
            where.append("date >= ?"); args.append(first)
        if last:
            where.append("date <= ?"); args.append(last)
        if not include_done:
            where.append("done = 0")
        rows = self.cx.execute(
            f"SELECT * FROM items WHERE {' AND '.join(where)} ORDER BY date, {ORDER_IN_DAY} LIMIT ?",
            args + [limit]).fetchall()
        return [dict(r) for r in rows]

    def soft_delete(self, item_id: str) -> None:
        now = now_utc()
        with self.cx:
            self.cx.execute("UPDATE items SET deleted_at = ?, updated_at = ?, g_rev = g_rev + 1"
                            " WHERE id = ?", (now, now, item_id))

    def upcoming(self, after_day: str, limit: int, important_only: bool = True) -> list[dict]:
        """Tarefas não concluídas depois de after_day (a partir de amanhã)."""
        only = " AND important = 1" if important_only else ""
        rows = self.cx.execute(
            "SELECT * FROM items"
            " WHERE kind = 'task' AND done = 0 AND deleted_at IS NULL AND date > ?" + only +
            f" ORDER BY date, {ORDER_IN_DAY} LIMIT ?",
            (after_day, limit)).fetchall()
        return [dict(r) for r in rows]

    def open_tasks(self, days: list[str]) -> list[dict]:
        """Tarefas com horário, não concluídas, nas datas dadas (para os lembretes)."""
        marks = ",".join("?" * len(days))
        rows = self.cx.execute(
            "SELECT id, date, start_time, title FROM items"
            " WHERE kind = 'task' AND done = 0 AND deleted_at IS NULL"
            f" AND start_time IS NOT NULL AND date IN ({marks})", days).fetchall()
        return [dict(r) for r in rows]

    def overdue(self, before_day: str) -> list[dict]:
        """Tarefas não concluídas de dias anteriores a before_day (as "pendentes")."""
        rows = self.cx.execute(
            "SELECT * FROM items"
            " WHERE kind = 'task' AND done = 0 AND deleted_at IS NULL AND date < ?"
            f" ORDER BY date, {ORDER_IN_DAY}", (before_day,)).fetchall()
        return [dict(r) for r in rows]

    # ---- séries (repetição) -------------------------------------------
    _SERIES_COLS = ("title", "start_time", "end_time", "important", "freq", "interval",
                    "weekdays", "month_day", "start_date", "until_date", "count", "dates",
                    "location", "details")

    def create_series(self, **fields) -> str:
        sid = str(uuid.uuid4())
        now = now_utc()
        cols = [c for c in self._SERIES_COLS if c in fields]
        with self.cx:
            self.cx.execute(
                f"INSERT INTO series (id, {', '.join(cols)}, created_at, updated_at)"
                f" VALUES (?, {', '.join('?' * len(cols))}, ?, ?)",
                [sid] + [fields[c] for c in cols] + [fields.get("created_at") or now, now])
        return sid

    def get_series(self, sid: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM series WHERE id = ? AND deleted_at IS NULL",
                              (sid,)).fetchone()
        return dict(row) if row else None

    def update_series(self, sid: str, **fields) -> None:
        cols = [k for k in fields if k in self._SERIES_COLS]
        if not cols:
            return
        sets = ", ".join(f"{c} = ?" for c in cols)
        with self.cx:
            self.cx.execute(f"UPDATE series SET {sets}, updated_at = ?, g_rev = g_rev + 1 WHERE id = ?",
                            [fields[c] for c in cols] + [now_utc(), sid])

    def delete_series(self, sid: str) -> None:
        now = now_utc()
        with self.cx:
            self.cx.execute("UPDATE series SET deleted_at = ?, updated_at = ?, g_rev = g_rev + 1"
                            " WHERE id = ?", (now, now, sid))

    def series_between(self, first: str, last: str) -> list[dict]:
        """Séries que podem acontecer entre first e last (a regra decide os dias)."""
        rows = self.cx.execute(
            "SELECT * FROM series WHERE deleted_at IS NULL AND start_date <= ?"
            " AND (until_date IS NULL OR until_date >= ?) ORDER BY created_at",
            (last, first)).fetchall()
        return [dict(r) for r in rows]

    def series_items(self, sid: str, first: str | None = None, last: str | None = None,
                     include_deleted: bool = True) -> list[dict]:
        """Os dias da série que viraram item (inclusive os apagados: "não acontece")."""
        where, args = ["series_id = ?"], [sid]
        if first:
            where.append("series_date >= ?"); args.append(first)
        if last:
            where.append("series_date <= ?"); args.append(last)
        if not include_deleted:
            where.append("deleted_at IS NULL")
        rows = self.cx.execute(f"SELECT * FROM items WHERE {' AND '.join(where)}", args).fetchall()
        return [dict(r) for r in rows]

    # ---- Google Agenda (cópia local, só leitura) --------------------------
    def gcal_calendars(self) -> list[dict]:
        rows = self.cx.execute("SELECT * FROM gcal_calendars ORDER BY is_primary DESC, position").fetchall()
        return [dict(r) for r in rows]

    def gcal_store_calendars(self, cals: list[dict]) -> None:
        """Lista de agendas da conta. Mantém a escolha (selected) das que já existiam;
        a principal vem escolhida na primeira vez. Agendas que sumiram saem, com os eventos."""
        old = {r["id"]: r for r in self.gcal_calendars()}
        ids = [c["id"] for c in cals]
        own = self.g_meta("own_calendar")         # a agenda das tarefas: sempre ligada
        with self.cx:
            for k, c in enumerate(cals):
                sel = old[c["id"]]["selected"] if c["id"] in old else int(bool(c.get("primary")))
                is_own = int(c["id"] == own)
                self.cx.execute(
                    "INSERT INTO gcal_calendars (id, summary, color, is_primary, access_role, selected,"
                    " position, is_own) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                    " summary=excluded.summary, color=excluded.color, is_primary=excluded.is_primary,"
                    " access_role=excluded.access_role, position=excluded.position, is_own=excluded.is_own",
                    (c["id"], c["summary"], c.get("color"), int(bool(c.get("primary"))),
                     c.get("access_role"), 1 if is_own else sel, k, is_own))
                if is_own:
                    self.cx.execute("UPDATE gcal_calendars SET selected = 1 WHERE id = ?", (c["id"],))
            for cid in set(old) - set(ids):
                self.cx.execute("DELETE FROM gcal_calendars WHERE id = ?", (cid,))
                self.cx.execute("DELETE FROM gcal_events WHERE calendar_id = ?", (cid,))

    def gcal_select(self, cal_id: str, selected: bool) -> None:
        if cal_id == self.g_meta("own_calendar"):
            return                                  # a agenda das tarefas não se desliga
        with self.cx:
            self.cx.execute("UPDATE gcal_calendars SET selected = ? WHERE id = ?", (int(selected), cal_id))
            if not selected:
                self.cx.execute("DELETE FROM gcal_events WHERE calendar_id = ?", (cal_id,))

    def gcal_replace_window(self, cal_id: str, first: str, last: str, events: list[dict],
                            synced_at: str) -> None:
        """Troca os eventos da agenda que tocam a janela [first, last) pelos que vieram."""
        with self.cx:
            self.cx.execute("DELETE FROM gcal_events WHERE calendar_id = ? AND end > ? AND start < ?",
                            (cal_id, first, last))
            for e in events:
                self.cx.execute(
                    "INSERT OR REPLACE INTO gcal_events (uid, calendar_id, event_id, summary, all_day,"
                    " start, end, location, html_link, recurring_id, updated, holiday, details)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (e["uid"], cal_id, e["event_id"], e["summary"], int(e["all_day"]), e["start"],
                     e["end"], e.get("location"), e.get("html_link"), e.get("recurring_id"), e.get("updated"),
                     e.get("holiday", 0), e.get("details")))
            self.cx.execute("UPDATE gcal_calendars SET synced_at = ?, last_error = NULL WHERE id = ?",
                            (synced_at, cal_id))

    def gcal_set_error(self, cal_id: str, error: str) -> None:
        with self.cx:
            self.cx.execute("UPDATE gcal_calendars SET last_error = ? WHERE id = ?", (error, cal_id))

    def gcal_events_between(self, first: str, last: str) -> list[dict]:
        """Eventos das agendas escolhidas que tocam [first, last) (texto comparável)."""
        rows = self.cx.execute(
            "SELECT e.*, c.summary AS calendar, c.color AS color, c.in_upcoming AS in_upcoming"
            " FROM gcal_events e JOIN gcal_calendars c ON c.id = e.calendar_id AND c.selected = 1"
            " WHERE e.end > ? AND e.start < ? ORDER BY e.start", (first, last)).fetchall()
        return [dict(r) for r in rows]

    def gcal_holidays(self, first: str, last: str) -> set[str]:
        """Dias de feriado (holiday = 1) entre first e last, inclusive, das agendas escolhidas."""
        rows = self.cx.execute(
            "SELECT e.start, e.end FROM gcal_events e"
            " JOIN gcal_calendars c ON c.id = e.calendar_id AND c.selected = 1"
            " WHERE e.holiday = 1 AND e.all_day = 1 AND e.end > ? AND e.start <= ?", (first, last)).fetchall()
        out = set()
        for st, en in rows:
            d, end = date.fromisoformat(st), date.fromisoformat(en)
            while d < end:
                if first <= d.isoformat() <= last:
                    out.add(d.isoformat())
                d += timedelta(days=1)
        return out

    def gcal_set_upcoming(self, cal_id: str, on: bool) -> None:
        with self.cx:
            self.cx.execute("UPDATE gcal_calendars SET in_upcoming = ? WHERE id = ?", (int(on), cal_id))

    def gcal_event(self, uid: str) -> dict | None:
        row = self.cx.execute(
            "SELECT e.*, c.summary AS calendar, c.color AS color FROM gcal_events e"
            " JOIN gcal_calendars c ON c.id = e.calendar_id WHERE e.uid = ?", (uid,)).fetchone()
        return dict(row) if row else None

    def gcal_clear(self) -> None:
        """Desconectou: tira os eventos lidos e para a mão dupla (g_disconnect)."""
        with self.cx:
            self.cx.execute("DELETE FROM gcal_events")
            self.cx.execute("DELETE FROM gcal_calendars")
        self.g_disconnect()

    # ---- Google Agenda de mão dupla (agenda/gtwoway.py) ----------------------
    # Estes métodos gravam o que veio do Google (ou marcam o que já foi enviado)
    # SEM subir g_rev: assim a gravação não volta para o Google como mudança local.
    _G_ITEM_COLS = ("kind", "date", "start_time", "end_time", "position", "title", "important",
                    "done", "completed_at", "series_id", "series_date", "deleted_at",
                    "location", "details")

    def g_meta(self, key: str) -> str | None:
        row = self.cx.execute("SELECT value FROM gsync_meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def g_set_meta(self, key: str, value: str | None) -> None:
        with self.cx:
            if value is None:
                self.cx.execute("DELETE FROM gsync_meta WHERE key = ?", (key,))
            else:
                self.cx.execute("INSERT INTO gsync_meta (key, value) VALUES (?, ?)"
                                " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))

    def g_dirty_items(self) -> list[dict]:
        rows = self.cx.execute("SELECT * FROM items WHERE kind = 'task' AND g_rev > g_pushed"
                               " ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def g_dirty_series(self) -> list[dict]:
        rows = self.cx.execute("SELECT * FROM series WHERE g_rev > g_pushed ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def g_dirty_count(self) -> int:
        a = self.cx.execute("SELECT COUNT(*) FROM items WHERE kind = 'task' AND g_rev > g_pushed").fetchone()[0]
        b = self.cx.execute("SELECT COUNT(*) FROM series WHERE g_rev > g_pushed").fetchone()[0]
        return a + b

    def g_mark_item(self, item_id: str, rev: int, **links) -> None:
        """Enviado: o Google tem a revisão rev (links: g_id, g_parent, g_etag)."""
        cols = [k for k in links if k in ("g_id", "g_parent", "g_etag")]
        sets = "".join(f", {c} = ?" for c in cols)
        with self.cx:
            self.cx.execute(f"UPDATE items SET g_pushed = MAX(g_pushed, ?){sets} WHERE id = ?",
                            [rev] + [links[c] for c in cols] + [item_id])

    def g_mark_series(self, sid: str, rev: int, **links) -> None:
        cols = [k for k in links if k in ("g_id", "g_etag")]
        sets = "".join(f", {c} = ?" for c in cols)
        with self.cx:
            self.cx.execute(f"UPDATE series SET g_pushed = MAX(g_pushed, ?){sets} WHERE id = ?",
                            [rev] + [links[c] for c in cols] + [sid])

    def g_learn(self, table: str, row_id: str, ev: dict) -> None:
        """Local e detalhes que o evento já tinha no Google e nunca foram lidos aqui (NULL)."""
        assert table in ("items", "series")
        with self.cx:
            self.cx.execute(f"UPDATE {table} SET location = COALESCE(location, ?),"
                            f" details = COALESCE(details, ?) WHERE id = ?",
                            (ev.get("location") or "", ev.get("description") or "", row_id))

    def g_mark_all_clean(self, where_items: str, where_series: str | None = None) -> None:
        """Marca como "o Google já tem" (ou "fica só aqui") o que casar com o filtro."""
        with self.cx:
            self.cx.execute(f"UPDATE items SET g_pushed = g_rev WHERE kind = 'task' AND ({where_items})")
            if where_series:
                self.cx.execute(f"UPDATE series SET g_pushed = g_rev WHERE {where_series}")

    def g_item_by_gid(self, gid: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM items WHERE g_id = ? ORDER BY deleted_at IS NOT NULL"
                              " LIMIT 1", (gid,)).fetchone()
        return dict(row) if row else None

    def g_item_of_series_day(self, sid: str, day: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM items WHERE series_id = ? AND series_date = ?"
                              " ORDER BY deleted_at IS NOT NULL LIMIT 1", (sid, day)).fetchone()
        return dict(row) if row else None

    def g_series_by_gid(self, gid: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM series WHERE g_id = ? ORDER BY deleted_at IS NOT NULL"
                              " LIMIT 1", (gid,)).fetchone()
        return dict(row) if row else None

    def g_series_any(self, sid: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM series WHERE id = ?", (sid,)).fetchone()
        return dict(row) if row else None

    def g_apply_item(self, item_id: str | None, fields: dict, **links) -> str:
        """Grava o que veio do Google (cria se item_id é None) e deixa a linha "em dia"."""
        now = now_utc()
        cols = [c for c in self._G_ITEM_COLS if c in fields]
        lcols = [k for k in links if k in ("g_id", "g_parent", "g_etag")]
        with self.cx:
            if item_id is None:
                item_id = str(uuid.uuid4())
                base = {"kind": "task", "position": 0, "important": 0, "done": 0}
                base.update({c: fields[c] for c in cols})
                names = list(base) + lcols
                self.cx.execute(
                    f"INSERT INTO items (id, {', '.join(names)}, created_at, updated_at, g_rev, g_pushed)"
                    f" VALUES (?, {', '.join('?' * len(names))}, ?, ?, 1, 1)",
                    [item_id] + list(base.values()) + [links[k] for k in lcols] + [now, now])
            else:
                sets = ", ".join([f"{c} = ?" for c in cols + lcols] + ["updated_at = ?",
                                                                       "g_rev = g_rev + 1",
                                                                       "g_pushed = g_rev + 1"])
                self.cx.execute(f"UPDATE items SET {sets} WHERE id = ?",
                                [fields[c] for c in cols] + [links[k] for k in lcols] + [now, item_id])
        return item_id

    def g_apply_series(self, sid: str | None, fields: dict, **links) -> str:
        now = now_utc()
        cols = [c for c in self._SERIES_COLS + ("deleted_at",) if c in fields]
        lcols = [k for k in links if k in ("g_id", "g_etag")]
        with self.cx:
            if sid is None:
                sid = str(uuid.uuid4())
                names = cols + lcols
                self.cx.execute(
                    f"INSERT INTO series (id, {', '.join(names)}, created_at, updated_at, g_rev, g_pushed)"
                    f" VALUES (?, {', '.join('?' * len(names))}, ?, ?, 1, 1)",
                    [sid] + [fields[c] for c in cols] + [links[k] for k in lcols] + [now, now])
            else:
                sets = ", ".join([f"{c} = ?" for c in cols + lcols] + ["updated_at = ?",
                                                                       "g_rev = g_rev + 1",
                                                                       "g_pushed = g_rev + 1"])
                self.cx.execute(f"UPDATE series SET {sets} WHERE id = ?",
                                [fields[c] for c in cols] + [links[k] for k in lcols] + [now, sid])
        return sid

    def g_disconnect(self) -> None:
        """Desconectou: a agenda própria deixa de ser usada. Os vínculos ficam (conectar
        de novo à mesma agenda continua de onde parou; last_own diz qual era)."""
        with self.cx:
            self.cx.execute("DELETE FROM gsync_meta WHERE key IN"
                            " ('own_calendar', 'sync_token', 'needs_choice', 'last_two_way')")

    def g_unlink_all(self) -> None:
        """Esquece os vínculos com o Google (a agenda de lá é outra): tudo volta a ser
        "só daqui" e vai de novo, como na primeira conexão."""
        with self.cx:
            self.cx.execute("UPDATE items SET g_id = NULL, g_parent = NULL, g_etag = NULL, g_pushed = 0"
                            " WHERE g_id IS NOT NULL OR g_parent IS NOT NULL OR g_pushed > 0")
            self.cx.execute("UPDATE series SET g_id = NULL, g_etag = NULL, g_pushed = 0"
                            " WHERE g_id IS NOT NULL OR g_pushed > 0")

    def g_linked_alive(self) -> tuple[list[dict], list[dict]]:
        """Itens avulsos e séries ligados ao Google e não apagados (conferência completa)."""
        items = self.cx.execute("SELECT * FROM items WHERE kind = 'task' AND g_id IS NOT NULL"
                                " AND g_parent IS NULL AND deleted_at IS NULL").fetchall()
        series = self.cx.execute("SELECT * FROM series WHERE g_id IS NOT NULL AND deleted_at IS NULL").fetchall()
        return [dict(r) for r in items], [dict(r) for r in series]

    def g_unlinked_count(self, today: str) -> int:
        """Tarefas daqui que nunca foram para o Google e iriam na primeira conexão."""
        a = self.cx.execute(
            "SELECT COUNT(*) FROM items WHERE kind = 'task' AND g_id IS NULL AND deleted_at IS NULL"
            " AND series_id IS NULL AND (date >= ? OR done = 0)", (today,)).fetchone()[0]
        b = self.cx.execute("SELECT COUNT(*) FROM series WHERE g_id IS NULL AND deleted_at IS NULL"
                            ).fetchone()[0]
        return a + b

    def backup_to(self, path: str) -> None:
        """Cópia consistente do banco inteiro (antes da primeira sincronização)."""
        import sqlite3 as _sq
        dst = _sq.connect(path)
        try:
            self.cx.backup(dst)
        finally:
            dst.close()

    def month_flags(self, first: str, last: str) -> dict[str, tuple[bool, bool]]:
        rows = self.cx.execute(
            "SELECT date, COUNT(*) AS n, MAX(important) AS imp FROM items"
            " WHERE deleted_at IS NULL AND date BETWEEN ? AND ? GROUP BY date",
            (first, last)).fetchall()
        return {r["date"]: (r["n"] > 0, bool(r["imp"])) for r in rows}


DEMO_INFO = {                     # local e detalhes (a ficha da tarefa)
    "Alinhamento com cliente": ("Sala 3, 2º andar", "Levar a proposta impressa.\n\nPerguntar:\n"
                                "- prazo da segunda entrega\n- quem aprova o orçamento"),
    "Academia / exercício": ("Academia da praça", "Treino B. Levar a toalha!"),
}


def seed_demo(repo: Repository, today: date) -> None:
    """Dados de exemplo parecidos com o rascunho, relativos a hoje."""
    if not repo.is_empty():
        return
    d = today.isoformat()
    repo.create("day_priority", d, None, "Concluir entrega do projeto", important=False)
    for start, end, title, done, imp in [
        ("06:00", None, "Acordar / alongar matinal", True, False),
        ("07:15", None, "Café da manhã com calma", True, False),
        ("07:30", None, "Preparar mochila / materiais", False, False),
        ("08:00", None, "Revisar tarefas do dia", True, False),
        ("08:30", None, "Responder e-mails urgentes", False, False),
        ("09:00", "09:45", "Reunião de equipe (Daily)", False, False),
        ("10:00", "12:00", "Foco: desenvolvimento e código", False, False),
        ("11:00", None, "Alinhamento com cliente", False, True),
        ("12:00", "13:30", "Almoço & descanso", False, False),
        ("14:00", "16:00", "Trabalho focado (Sprint)", False, True),
        ("16:00", None, "Reunião de status", False, False),
        ("16:30", None, "Testes e correções", False, False),
        ("17:00", None, "Enviar relatório diário", False, False),
        ("18:00", "19:30", "Academia / exercício", False, False),
        ("20:00", None, "Ler livro / hobby", False, False),
        ("22:00", None, "Desconectar das telas", False, False),
        ("22:30", None, "Rotina da noite", False, False),
        ("23:30", None, "Dormir", False, False),
    ]:
        place, details = DEMO_INFO.get(title, (None, None))
        repo.create("task", d, start, title, important=imp, done=done,
                    position=int(start[3:5]) // 30, end_time=end, location=place, details=details)
    for days, hh, end, title, imp in [
        (1, "09:00", None, "Prazo final do relatório trimestral", True),
        (1, "18:00", None, "Comprar pão", False),
        (2, "14:00", None, "Entrega do trabalho de arquitetura", True),
        (3, "19:00", None, "Aniversário da Ana", False),
        (5, "10:00", "12:00", "Reunião geral de planejamento", True),
        (7, "15:00", None, "Apresentação do projeto ao cliente", True),
        (9, "23:00", None, "Prazo final de inscrições", True),
        (12, "08:00", None, "Dentista", False),
    ]:
        repo.create("task", (today + timedelta(days=days)).isoformat(), hh, title, important=imp,
                    position=int(hh[3:5]) // 30, end_time=end)
