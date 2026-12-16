"""Google Agenda de mão dupla (decisões do usuário, 2026-12-12).

As tarefas vão para uma agenda própria na conta Google ("Agenda Insistente") e voltam
de lá: outro computador conectado à mesma conta vê e edita as mesmas tarefas, e o
celular também. As outras agendas continuam só leitura (agenda/gcal.py).

Correspondência:
    tarefa avulsa          evento (id = id da tarefa sem hífens: criar duas vezes não duplica)
    série (repetição)      evento repetido com RRULE (agenda/rrule.py)
    dia mexido da série    exceção daquele dia (instância alterada ou cancelada)
    importante (✱)         cor "Banana" (amarelo); pintar de amarelo no celular também marca
    local / detalhes       location / description (um campo nunca lido aqui, NULL, não é enviado)
    concluída              extendedProperties.private.agendaDone = "1" (o celular não mostra)
Repetição que a agenda não sabe refazer (criada no celular): série freq "dates" com os
dias que o Google calcula; aqui só se muda um dia de cada vez.
Evento que não cabe na página (dia inteiro, sem duração, passa da meia-noite) não vira
tarefa: aparece pela leitura, como os das outras agendas.

Ciclo (sync): primeiro LÊ o que mudou no Google (syncToken), depois ENVIA o que mudou
aqui (g_rev > g_pushed). Conflito (os dois lados mudaram): vale a mudança mais recente.
O eco do próprio envio é reconhecido pelo etag e ignorado.

Sem Qt; a api e o relógio são injetáveis (testes com um Google falso).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import gcal, rrule
from .data import now_utc
from .layout import span
from .recurrence import next_on_or_after, normalize
from .service import MAX_TITLE, AgendaService, series_rule

OWN_NAME = "Agenda Insistente"
OWN_MARK = "agenda-insistente/v1"          # na descrição: é assim que o 2º computador a acha
OWN_DESCRIPTION = ("Tarefas da Agenda Insistente, sincronizadas com o app. "
                   "Não apague esta marca: agenda-insistente/v1")
IMPORTANT_COLOR = "5"                      # "Banana" (amarelo) no Google Agenda
DONE_KEY = "agendaDone"
TZNAME = "America/Sao_Paulo"
CHOICES = ("merge", "discard")


class NeedsChoice(gcal.GoogleError):
    """Já existe a agenda no Google e este computador tem tarefas próprias: juntar ou descartar?"""

    def __init__(self, count: int):
        super().__init__(f"Este computador tem {count} tarefa(s) que ainda não estão no Google. "
                         "Escolha: juntar com o Google ou usar só o que está lá.")
        self.count = count


class NotStarted(gcal.GoogleError):
    pass


def gid_of(local_id: str) -> str:
    """UUID sem hífens: só 0-9 e a-f, dentro do que o Google aceita como id (base32hex)."""
    return local_id.replace("-", "")


def real_start(page_iso: str, hhmm: str) -> datetime:
    """Horário real de um horário de página (desde 2026-12-12 a página é o dia do
    calendário, então só muda se PAGE_START_H voltar a ser > 0)."""
    d = date.fromisoformat(page_iso)
    h, m = map(int, hhmm.split(":"))
    dt = datetime(d.year, d.month, d.day, h, m)
    return dt + timedelta(days=1) if h < gcal.PAGE_START_H else dt


def event_body(title: str, page_iso: str, start_time: str, end_time: str | None,
               important: bool, done: bool, location: str | None = None,
               details: str | None = None) -> dict:
    s_pm, e_pm = span(start_time, end_time)
    s = real_start(page_iso, start_time)
    e = s + timedelta(minutes=e_pm - s_pm)          # fim "00:00" = meia-noite do fim do dia
    body = {"summary": title,
            "start": {"dateTime": s.isoformat(timespec="seconds"), "timeZone": TZNAME},
            "end": {"dateTime": e.isoformat(timespec="seconds"), "timeZone": TZNAME},
            "extendedProperties": {"private": {DONE_KEY: "1" if done else "0"}}}
    if important:
        body["colorId"] = IMPORTANT_COLOR
    if location is not None:            # None: nunca lido nem escrito aqui; "" apaga lá
        body["location"] = location
    if details is not None:
        body["description"] = details
    return body


def _utc(stamp: str | None) -> datetime:
    if not stamp:
        return datetime.min.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class TwoWay:
    def __init__(self, repo, api: gcal.GoogleCalendarApi, today: date, log=print):
        self.repo = repo
        self.api = api
        self.today = today
        self.log = log
        self.errors: list[str] = []

    # ---- agenda própria -------------------------------------------------
    @property
    def own(self) -> str | None:
        return self.repo.g_meta("own_calendar")

    def find_own(self) -> str | None:
        for c in self.api.calendars():
            if OWN_MARK in (c.get("description") or ""):
                return c["id"]
        return None

    def start(self, choice: str | None = None, backup=None) -> dict:
        """Primeira conexão deste computador. Sem a agenda no Google: cria e envia as
        tarefas (de hoje em diante e as pendentes; as concluídas do passado ficam só
        aqui). Com a agenda já lá (outro computador): traz o que está lá; se este tiver
        tarefas próprias, pede choice: "merge" (junta) ou "discard" (descarta as daqui).
        backup(): chamado antes de mexer em qualquer coisa."""
        if self.own:
            return {"first": False}
        found = self.find_own()
        if found is None or found != self.repo.g_meta("last_own"):
            # agenda nova (apagada no Google?) ou de outra conta: os vínculos antigos não
            # valem mais; sem isso a conferência completa apagaria aqui o que tinha vínculo
            self.repo.g_unlink_all()
        unlinked = self.repo.g_unlinked_count(self.today.isoformat())
        if found and unlinked and choice not in CHOICES:
            raise NeedsChoice(unlinked)
        if backup:
            backup()
        cal = found or self.api.create_calendar(OWN_NAME, OWN_DESCRIPTION)["id"]
        if found and choice == "discard":
            self._discard_local()
        else:
            self._classify_for_upload()
        self.repo.g_set_meta("sync_token", None)
        self.repo.g_set_meta("own_calendar", cal)
        self.repo.g_set_meta("last_own", cal)
        return {"first": True, "created": not found}

    def _classify_for_upload(self) -> None:
        t = self.today.isoformat()
        # avulsas que nunca foram: as do passado já concluídas e as apagadas ficam só aqui
        self.repo.g_mark_all_clean(
            f"g_id IS NULL AND series_id IS NULL AND (deleted_at IS NOT NULL OR (date < '{t}' AND done = 1))",
            "g_id IS NULL AND deleted_at IS NOT NULL")
        self.repo.g_mark_all_clean(
            "g_id IS NULL AND series_id IN (SELECT id FROM series WHERE deleted_at IS NOT NULL)")

    def _discard_local(self) -> None:
        now = now_utc()
        cx = self.repo.cx
        for (iid,) in cx.execute("SELECT id FROM items WHERE kind = 'task' AND g_id IS NULL"
                                 " AND deleted_at IS NULL").fetchall():
            self.repo.g_apply_item(iid, {"deleted_at": now})
        for (sid,) in cx.execute("SELECT id FROM series WHERE g_id IS NULL AND deleted_at IS NULL").fetchall():
            self.repo.g_apply_series(sid, {"deleted_at": now})
        self.repo.g_mark_all_clean("g_id IS NULL", "g_id IS NULL")

    # ---- ciclo ----------------------------------------------------------
    def sync(self) -> dict:
        own = self.own
        if not own:
            raise NotStarted("A agenda ainda não foi ligada ao Google neste computador.")
        self.errors = []
        pulled = self.pull(own)
        pushed = self.push(own)
        return {"pulled": pulled, "pushed": pushed, "errors": list(self.errors)}

    # ---- Google → agenda ------------------------------------------------
    def pull(self, own: str) -> int:
        token = self.repo.g_meta("sync_token")
        try:
            events, nxt = self.api.changes(own, token)
        except gcal.FullSyncRequired:
            token = None
            events, nxt = self.api.changes(own, None)
        # repetições antes das exceções (o dia precisa da série)
        events.sort(key=lambda e: 0 if e.get("recurrence") else 2 if e.get("recurringEventId") else 1)
        seen = set()
        for e in events:
            seen.add(e["id"])
            try:
                self._apply(own, e)
            except gcal.ApiError as err:
                self.errors.append(f"{e.get('summary') or e['id']}: {err}")
        if token is None:
            self._reconcile(seen)
        self.repo.g_set_meta("sync_token", nxt)
        return len(events)

    def _reconcile(self, seen: set) -> None:
        """Leitura completa: o que estava ligado e não veio foi apagado no Google."""
        items, series = self.repo.g_linked_alive()
        now = now_utc()
        for s in series:
            if s["g_id"] not in seen and s["g_rev"] <= s["g_pushed"]:
                self._delete_series_local(s)
        for it in items:
            if it["g_id"] not in seen and it["g_rev"] <= it["g_pushed"]:
                self.repo.g_apply_item(it["id"], {"deleted_at": now})

    def _skip(self, row: dict | None, e: dict) -> bool:
        if row is None:
            return False
        if row["g_etag"] and row["g_etag"] == e.get("etag"):
            return True                                   # eco do que enviamos
        if row["g_rev"] > row["g_pushed"] and _utc(row["updated_at"]) > _utc(e.get("updated")):
            return True                                   # mudou aqui depois: vale o daqui
        return False

    def _apply(self, own: str, e: dict) -> None:
        if e.get("recurringEventId"):
            self._apply_instance(own, e)
        elif e.get("recurrence") or (e.get("status") == "cancelled" and self.repo.g_series_by_gid(e["id"])):
            self._apply_master(own, e)
        else:
            self._apply_single(e)

    @staticmethod
    def _fields(e: dict, slot, row: dict | None) -> dict:
        pd, st, et = slot
        done = ((e.get("extendedProperties") or {}).get("private") or {}).get(DONE_KEY) == "1"
        was_done = bool(row and row["done"])
        return {"date": pd, "start_time": st, "end_time": et,
                "position": AgendaService._position(st),
                "title": (e.get("summary") or "(sem título)").strip()[:MAX_TITLE] or "(sem título)",
                "important": int(e.get("colorId") == IMPORTANT_COLOR), "done": int(done),
                "completed_at": (row["completed_at"] if was_done else now_utc()) if done else None,
                "location": e.get("location") or "", "details": e.get("description") or "",
                "deleted_at": None}

    def _apply_single(self, e: dict) -> None:
        row = self.repo.g_item_by_gid(e["id"])
        if self._skip(row, e):
            return
        slot = gcal.task_slot(e) if e.get("status") != "cancelled" else None
        if slot is None:          # apagado, ou não cabe na página (aparece pela leitura)
            if row and not row["deleted_at"]:
                self.repo.g_apply_item(row["id"], {"deleted_at": now_utc()}, g_etag=e.get("etag"))
            return
        f = self._fields(e, slot, row)
        f.update(series_id=None, series_date=None)
        self.repo.g_apply_item(row["id"] if row else None, f, g_id=e["id"], g_parent=None,
                               g_etag=e.get("etag"))

    def _delete_series_local(self, srow: dict) -> None:
        now = now_utc()
        self.repo.g_apply_series(srow["id"], {"deleted_at": now})
        for it in self.repo.series_items(srow["id"], include_deleted=False):
            self.repo.g_apply_item(it["id"], {"deleted_at": now})

    def _apply_master(self, own: str, e: dict) -> None:
        srow = self.repo.g_series_by_gid(e["id"])
        if self._skip(srow, e):
            return
        slot = gcal.task_slot(e) if e.get("status") != "cancelled" else None
        if slot is None:
            if srow and not srow["deleted_at"]:
                self._delete_series_local(srow)
            return
        pd, st, et = slot
        dtstart = gcal._local(e["start"]["dateTime"])
        fields = {"title": (e.get("summary") or "(sem título)").strip()[:MAX_TITLE] or "(sem título)",
                  "start_time": st, "end_time": et, "important": int(e.get("colorId") == IMPORTANT_COLOR),
                  "location": e.get("location") or "", "details": e.get("description") or "",
                  "deleted_at": None}
        rule = rrule.from_rrule(e.get("recurrence") or [], dtstart, gcal.TZ)
        if rule is not None:
            try:
                rule = normalize(rule, rule["start"])
            except (ValueError, TypeError):
                rule = None
        if rule is not None:
            fields.update(AgendaService._rule_fields(rule), dates=None)
        else:
            fields.update(self._dates_fields(own, e["id"], date.fromisoformat(pd)))
        sid = self.repo.g_apply_series(srow["id"] if srow else None, fields, g_id=e["id"],
                                       g_etag=e.get("etag"))
        for d in rrule.parse_exdates(e.get("recurrence") or [], gcal.TZ):
            self._day_gone(sid, d.isoformat(), self.repo.g_item_of_series_day(sid, d.isoformat()),
                           None, None)

    def _dates_fields(self, own: str, gid: str, first: date) -> dict:
        """Repetição que só o Google sabe calcular: os dias, prontos, na janela de leitura."""
        lo, hi = gcal.window(self.today)
        tmin = datetime.combine(lo, datetime.min.time(), gcal.TZ)
        tmax = datetime.combine(hi, datetime.min.time(), gcal.TZ)
        days = set()
        for inst in self.api.instances(own, gid, tmin, tmax):
            o = (inst.get("originalStartTime") or inst.get("start") or {}).get("dateTime")
            if o:
                days.add(gcal.page_day(gcal._local(o)))
        days = sorted(days) or [first]
        return {"freq": "dates", "interval": 1, "weekdays": None, "month_day": None,
                "start_date": days[0].isoformat(), "until_date": days[-1].isoformat(), "count": None,
                "dates": ",".join(d.isoformat() for d in days)}

    def refresh_dates(self) -> None:
        """De tempos em tempos: os dias das repetições do Google andam com a janela."""
        own = self.own
        if not own:
            return
        rows = self.repo.cx.execute("SELECT * FROM series WHERE freq = 'dates' AND g_id IS NOT NULL"
                                    " AND deleted_at IS NULL").fetchall()
        for s in map(dict, rows):
            f = self._dates_fields(own, s["g_id"], date.fromisoformat(s["start_date"]))
            if f["dates"] != s["dates"]:
                self.repo.g_apply_series(s["id"], f)

    def _day_gone(self, sid: str, day: str, row: dict | None, gid: str | None, etag: str | None) -> None:
        """O dia da série não acontece (cancelado no Google, ou não cabe na página)."""
        if row is not None:
            if not row["deleted_at"]:
                links = {"g_etag": etag} if etag else {}
                if gid:
                    links.update(g_id=gid)
                self.repo.g_apply_item(row["id"], {"deleted_at": now_utc()}, **links)
            return
        srow = self.repo.g_series_any(sid)
        f = {"date": day, "start_time": srow["start_time"], "end_time": srow["end_time"],
             "position": AgendaService._position(srow["start_time"]), "title": srow["title"],
             "important": srow["important"], "location": srow["location"], "details": srow["details"],
             "series_id": sid, "series_date": day, "deleted_at": now_utc()}
        links = {"g_parent": srow["g_id"]}
        if gid:
            links.update(g_id=gid, g_etag=etag)
        self.repo.g_apply_item(None, f, **links)

    def _apply_instance(self, own: str, e: dict) -> None:
        parent = e["recurringEventId"]
        srow = self.repo.g_series_by_gid(parent)
        if srow is None:                       # a série ainda não chegou: busca
            try:
                self._apply(own, self.api.get_event(own, parent))
            except gcal.ApiError:
                return
            srow = self.repo.g_series_by_gid(parent)
        if srow is None or srow["deleted_at"]:
            return                             # série que não cabe na página: só leitura
        o = (e.get("originalStartTime") or {}).get("dateTime")
        if not o:
            return
        sd = gcal.page_day(gcal._local(o)).isoformat()
        row = self.repo.g_item_by_gid(e["id"]) or self.repo.g_item_of_series_day(srow["id"], sd)
        if self._skip(row, e):
            return
        slot = gcal.task_slot(e) if e.get("status") != "cancelled" else None
        if slot is None:
            self._day_gone(srow["id"], sd, row, e["id"], e.get("etag"))
            return
        f = self._fields(e, slot, row)
        f.update(series_id=srow["id"], series_date=sd)
        self.repo.g_apply_item(row["id"] if row else None, f, g_id=e["id"], g_parent=parent,
                               g_etag=e.get("etag"))

    # ---- agenda → Google ------------------------------------------------
    def push(self, own: str) -> int:
        n = 0
        for s in self.repo.g_dirty_series():
            try:
                self._push_series(own, s)
                n += 1
            except gcal.NotConnected:
                raise
            except gcal.GoogleError as err:
                self.errors.append(f"{s['title']}: {err}")
        for it in self.repo.g_dirty_items():
            try:
                self._push_item(own, it)
                n += 1
            except gcal.NotConnected:
                raise
            except gcal.GoogleError as err:
                self.errors.append(f"{it['title']}: {err}")
        return n

    def _upsert(self, own: str, gid: str, body: dict, important: bool, existing: bool) -> dict:
        """Cria ou atualiza; id próprio torna a criação repetível (409 = já existe)."""
        ev = None
        try:
            ev = (self.api.patch_event(own, gid, body) if existing
                  else self.api.insert_event(own, dict(body, id=gid)))
        except gcal.ApiError as e:
            if not existing and e.status == 409:
                try:                          # já existe (ou existiu: volta a valer)
                    ev = self.api.patch_event(own, gid, dict(body, status="confirmed"))
                except gcal.ApiError as e2:
                    if e2.status not in (403, 404, 410):
                        raise
            elif not (existing and e.status in (404, 410)):
                raise
        if ev is None:                        # o id antigo não serve mais: o Google escolhe outro
            ev = self.api.insert_event(own, body)
        if not important and ev.get("colorId"):
            # tirar o "importante": o patch não apaga um campo; regrava o evento inteiro sem a cor
            full = self.api.get_event(own, ev["id"])
            full.pop("colorId", None)
            ev = self.api.update_event(own, ev["id"], full)
        return ev

    def _push_series(self, own: str, s: dict) -> None:
        rev = s["g_rev"]
        if s["freq"] == "dates":              # regra do Google: aqui ela não muda
            self.repo.g_mark_series(s["id"], rev)
            return
        if s["deleted_at"]:
            if s["g_id"]:
                self.api.delete_event(own, s["g_id"])
            self.repo.g_mark_series(s["id"], rev)
            return
        rule = series_rule(s)
        first = (next_on_or_after(rule, rule["start"])
                 or next_on_or_after(rule, rule["start"], 366 * rule["interval"] + 800))
        if first is None:                     # não sobrou nenhum dia
            if s["g_id"]:
                self.api.delete_event(own, s["g_id"])
            self.repo.g_mark_series(s["id"], rev)
            return
        shift = 1 if s["start_time"] < f"{gcal.PAGE_START_H:02d}:00" else 0
        body = event_body(s["title"], first.isoformat(), s["start_time"], s["end_time"],
                          bool(s["important"]), False, s["location"], s["details"])
        body["recurrence"] = [rrule.to_rrule(dict(rule, start=first), shift, gcal.TZ)]
        ev = self._upsert(own, s["g_id"] or gid_of(s["id"]), body, bool(s["important"]),
                          existing=bool(s["g_id"]))
        self.repo.g_mark_series(s["id"], rev, g_id=ev["id"], g_etag=ev.get("etag"))
        self.repo.g_learn("series", s["id"], ev)

    def _find_instance(self, own: str, parent: str, day: str) -> str | None:
        d = date.fromisoformat(day)
        tmin = datetime.combine(d - timedelta(days=1), datetime.min.time(), gcal.TZ)
        tmax = datetime.combine(d + timedelta(days=2), datetime.min.time(), gcal.TZ)
        for inst in self.api.instances(own, parent, tmin, tmax, show_deleted=True):
            o = (inst.get("originalStartTime") or {}).get("dateTime")
            if o and gcal.page_day(gcal._local(o)).isoformat() == day:
                return inst["id"]
        return None

    def _push_item(self, own: str, it: dict) -> None:
        rev = it["g_rev"]
        srow = self.repo.g_series_any(it["series_id"]) if it["series_id"] else None
        if srow and srow["deleted_at"]:
            # a série saiu do Google com todos os dias; se este já foi avulso, sai também
            if it["g_id"] and it["g_parent"] is None:
                self.api.delete_event(own, it["g_id"])
            self.repo.g_mark_item(it["id"], rev)
            return
        parent = srow["g_id"] if srow else None
        if srow and not parent:
            return                            # a série ainda não foi: este dia espera
        gid = it["g_id"]
        if gid and it["g_parent"] != parent:
            # mudou de lugar (avulsa ↔ dia de série, ou série dividida): sai do lugar antigo
            self.api.delete_event(own, gid)
            gid = None
        if parent:
            iid = gid or self._find_instance(own, parent, it["series_date"])
            if it["deleted_at"]:
                if iid:
                    self.api.delete_event(own, iid)
                self.repo.g_mark_item(it["id"], rev, g_id=iid, g_parent=parent)
                return
            if not iid:
                self.errors.append(f"{it['title']} ({it['series_date']}): o Google não tem esse dia "
                                   "na repetição; ficou só aqui.")
                self.repo.g_mark_item(it["id"], rev)
                return
            body = event_body(it["title"], it["date"], it["start_time"], it["end_time"],
                              bool(it["important"]), bool(it["done"]), it["location"], it["details"])
            try:
                ev = self.api.patch_event(own, iid, body)
            except gcal.ApiError as e:
                if e.status not in (404, 410):
                    raise
                self.errors.append(f"{it['title']} ({it['series_date']}): o dia sumiu do Google.")
                self.repo.g_mark_item(it["id"], rev)
                return
            if not it["important"] and ev.get("colorId"):
                full = self.api.get_event(own, iid)
                full.pop("colorId", None)
                ev = self.api.update_event(own, iid, full)
            self.repo.g_mark_item(it["id"], rev, g_id=ev["id"], g_parent=parent, g_etag=ev.get("etag"))
            self.repo.g_learn("items", it["id"], ev)
            return
        if it["deleted_at"]:
            if gid:
                self.api.delete_event(own, gid)
            self.repo.g_mark_item(it["id"], rev, g_id=gid, g_parent=None)
            return
        if not it["start_time"]:
            self.repo.g_mark_item(it["id"], rev)     # sem horário não vai (fora da v1)
            return
        body = event_body(it["title"], it["date"], it["start_time"], it["end_time"],
                          bool(it["important"]), bool(it["done"]), it["location"], it["details"])
        ev = self._upsert(own, gid or gid_of(it["id"]), body, bool(it["important"]), existing=bool(gid))
        self.repo.g_mark_item(it["id"], rev, g_id=ev["id"], g_parent=None, g_etag=ev.get("etag"))
        self.repo.g_learn("items", it["id"], ev)


# ---------------------------------------------------------------- o ciclo inteiro
def _backup(repo) -> None:
    """Cópia do banco antes da primeira sincronização (ao lado dele)."""
    row = repo.cx.execute("PRAGMA database_list").fetchone()
    if not row or not row[2]:
        return
    db = Path(row[2])
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    repo.backup_to(str(db.with_name(f"{db.stem}-antes-do-google-{stamp}{db.suffix}")))


def cycle(repo, auth: gcal.GoogleAuth, api: gcal.GoogleCalendarApi, today: date, now_iso: str,
          *, choice: str | None = None, slow: bool = True) -> dict:
    """Uma sincronização completa, como o app e a linha de comando fazem: a mão dupla
    (se a autorização permite) e, no ciclo lento, a leitura das outras agendas.
    Precisa estar dentro de gcal.sync_lock."""
    out = {"two_way": "off", "pulled": 0, "pushed": 0, "errors": [], "needs_choice": 0}
    first = False
    if auth.can_write():
        tw = TwoWay(repo, api, today)
        try:
            first = tw.start(choice, backup=lambda: _backup(repo)).get("first", False)
            repo.g_set_meta("needs_choice", None)
            r = tw.sync()
            if slow or first:
                tw.refresh_dates()
            out.update(r, two_way="on")
            repo.g_set_meta("last_two_way", now_iso)
        except NeedsChoice as e:
            repo.g_set_meta("needs_choice", str(e.count))
            out.update(two_way="choice", needs_choice=e.count, choice_message=str(e))
    elif auth.connected():
        out["two_way"] = "reconnect"
    if slow or first:
        r2 = gcal.sync(repo, api, today, now_iso)
        out["events"] = r2["events"]
        out["errors"] += r2["errors"]
    return out
