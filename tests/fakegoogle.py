"""Um Google Agenda falso, em memória, com a interface de gcal.GoogleCalendarApi.

Imita o que a mão dupla usa: agendas, eventos com id escolhido pelo cliente (409 se
já existe, mesmo apagado), patch que mescla e não apaga campos, PUT que substitui,
delete que deixa o evento "cancelled" (e 410 na 2ª vez), lista com syncToken e
singleEvents=false (repetições + exceções), instances expandidas pela RRULE.

A RRULE é expandida aqui por um código próprio (RFC 5545, só o subconjunto que a
agenda emite e algumas regras do celular), independente de agenda/rrule.py: é ele
que confere se a tradução da regra está certa.
"""
from __future__ import annotations

import calendar
import copy
import itertools
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from agenda import gcal

TZ = ZoneInfo("America/Sao_Paulo")
WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
_ID = re.compile(r"^[a-v0-9]{5,1024}$")


# ---------------------------------------------------------------- RRULE (RFC 5545)
def _kv(line: str) -> dict:
    out = {}
    for part in line.split(":", 1)[1].split(";"):
        k, _, v = part.partition("=")
        out[k.upper()] = v.upper()
    return out


def _until(v: str) -> datetime:
    if len(v) == 8:
        return datetime(int(v[:4]), int(v[4:6]), int(v[6:8]), 23, 59, 59, tzinfo=TZ)
    dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S")
    return dt.replace(tzinfo=timezone.utc if v.endswith("Z") else TZ)


def expand(recurrence: list[str], dtstart: datetime, limit: datetime) -> list[datetime]:
    """Ocorrências (com fuso) de dtstart até limit (exclusive), sem as EXDATE."""
    line = next(ln for ln in recurrence if ln.upper().startswith("RRULE:"))
    kv = _kv(line)
    freq, n = kv["FREQ"], int(kv.get("INTERVAL", "1"))
    byday = [WD.index(x) for x in kv["BYDAY"].split(",")] if "BYDAY" in kv else None
    bymd = [int(x) for x in kv["BYMONTHDAY"].split(",")] if "BYMONTHDAY" in kv else None
    bymonth = [int(x) for x in kv["BYMONTH"].split(",")] if "BYMONTH" in kv else None
    setpos = int(kv["BYSETPOS"]) if "BYSETPOS" in kv else None
    if setpos not in (None, -1):
        raise NotImplementedError(setpos)
    count = int(kv["COUNT"]) if "COUNT" in kv else None
    until = _until(kv["UNTIL"]) if "UNTIL" in kv else None
    wkst = WD.index(kv.get("WKST", "MO"))
    d0 = dtstart.date()

    def week_start(d: date) -> date:
        return d - timedelta(days=(d.weekday() - wkst) % 7)

    def month_days(y: int, m: int) -> list[int]:
        last = calendar.monthrange(y, m)[1]
        days = [x for x in (bymd or [d0.day]) if x <= last]
        return [max(days)] if setpos == -1 and days else days

    def member(d: date) -> bool:
        if freq == "DAILY":
            return (d - d0).days % n == 0
        if freq == "WEEKLY":
            return ((week_start(d) - week_start(d0)).days // 7) % n == 0 and \
                d.weekday() in (byday or [d0.weekday()])
        if freq == "MONTHLY":
            months = (d.year - d0.year) * 12 + d.month - d0.month
            return months % n == 0 and d.day in month_days(d.year, d.month) and \
                (byday is None or d.weekday() in byday)
        if freq == "YEARLY":
            if (d.year - d0.year) % n:
                return False
            months = bymonth or [d0.month]
            if setpos == -1:
                cands = [date(d.year, m, x) for m in months for x in
                         [y for y in (bymd or [d0.day]) if y <= calendar.monthrange(d.year, m)[1]]]
                return bool(cands) and d == max(cands)
            return d.month in months and d.day in (bymd or [d0.day])
        raise NotImplementedError(freq)

    ex = set()
    for ln in recurrence:
        if ln.upper().startswith("EXDATE"):
            head, _, vals = ln.partition(":")
            for v in vals.split(","):
                ex.add(_until(v.strip()).astimezone(timezone.utc) if "T" in v else v.strip())
    out, k = [], 0
    for i in itertools.count():
        d = d0 + timedelta(days=i)
        t = datetime.combine(d, dtstart.timetz().replace(tzinfo=None)).replace(tzinfo=TZ)
        if t >= limit or (until and t > until):
            break
        if t < dtstart or not member(d):
            continue
        k += 1
        if count and k > count:
            break
        if t.astimezone(timezone.utc) not in ex:
            out.append(t)
    return out


# ---------------------------------------------------------------- o "Google"
def _aware(when: dict) -> datetime:
    dt = datetime.fromisoformat(when["dateTime"].replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(when.get("timeZone") or "America/Sao_Paulo"))
    return dt.astimezone(TZ)


def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _merge(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = copy.deepcopy(v)


class FakeGoogle:
    """O servidor (compartilhado pelos "computadores" do teste)."""

    def __init__(self):
        self.cals: dict[str, dict] = {"primary@x": {"id": "primary@x", "summary": "Eu",
                                                    "primary": True, "description": ""}}
        self.events: dict[str, dict[str, dict]] = {"primary@x": {}}
        self.seq = 0
        self.now = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
        self.expired_tokens: set[str] = set()
        self.calls: list[tuple] = []

    # relógio e versão de cada gravação
    def _touch(self, ev: dict) -> dict:
        self.seq += 1
        self.now += timedelta(seconds=1)
        ev["updated"] = self.now.isoformat().replace("+00:00", "Z")
        ev["etag"] = f'"{self.seq}"'
        ev["_seq"] = self.seq
        return ev

    @staticmethod
    def _out(ev: dict) -> dict:
        return {k: copy.deepcopy(v) for k, v in ev.items() if not k.startswith("_")}

    @staticmethod
    def _norm_times(ev: dict) -> None:
        for k in ("start", "end"):
            if "dateTime" in ev.get(k, {}):
                ev[k] = {"dateTime": _aware(ev[k]).isoformat(), "timeZone": "America/Sao_Paulo"}

    def api(self) -> "FakeApi":
        return FakeApi(self)

    # ajuda para os testes: "o celular" mexendo direto no Google
    def phone_insert(self, cal: str, body: dict) -> dict:
        return self.api().insert_event(cal, body)

    def own_id(self) -> str:
        return next(c for c in self.cals if "agenda-insistente" in (self.cals[c].get("description") or ""))

    def live(self, cal: str) -> list[dict]:
        return [e for e in self.events[cal].values() if e.get("status") != "cancelled"]


class FakeApi:
    def __init__(self, g: FakeGoogle):
        self.g = g

    def _evs(self, cal: str) -> dict:
        if cal not in self.g.events:
            raise gcal.ApiError(404, "Not Found")
        return self.g.events[cal]

    # ---- agendas
    def calendars(self) -> list[dict]:
        return [dict(c, accessRole="owner", backgroundColor="#9fe1e7") for c in self.g.cals.values()]

    def create_calendar(self, summary: str, description: str) -> dict:
        self.g.seq += 1
        cid = f"cal{self.g.seq}@group.calendar.google.com"
        self.g.cals[cid] = {"id": cid, "summary": summary, "description": description}
        self.g.events[cid] = {}
        self.g.calls.append(("create_calendar", cid))
        return dict(self.g.cals[cid])

    # ---- eventos
    def _instance_of(self, cal: str, eid: str) -> dict | None:
        """Instância ainda não mexida de uma repetição ("<master>_<UTC>")."""
        master_id, _, stamp = eid.rpartition("_")
        master = self._evs(cal).get(master_id)
        if not master or not master.get("recurrence") or master.get("status") == "cancelled":
            return None
        for t in expand(master["recurrence"], _aware(master["start"]),
                        _aware(master["start"]) + timedelta(days=4000)):
            if _stamp(t) == stamp:
                return self._synth(master, t)
            if _stamp(t) > stamp:
                break
        return None

    @staticmethod
    def _synth(master: dict, t: datetime) -> dict:
        dur = _aware(master["end"]) - _aware(master["start"])
        ev = {k: copy.deepcopy(v) for k, v in master.items() if k not in ("recurrence", "id")}
        ev.update(id=f"{master['id']}_{_stamp(t)}", recurringEventId=master["id"],
                  originalStartTime={"dateTime": t.isoformat(), "timeZone": "America/Sao_Paulo"},
                  start={"dateTime": t.isoformat(), "timeZone": "America/Sao_Paulo"},
                  end={"dateTime": (t + dur).isoformat(), "timeZone": "America/Sao_Paulo"},
                  status="confirmed")
        return ev

    def get_event(self, cal: str, eid: str) -> dict:
        ev = self._evs(cal).get(eid) or self._instance_of(cal, eid)
        if ev is None:
            raise gcal.ApiError(404, "Not Found")
        return FakeGoogle._out(ev)

    def insert_event(self, cal: str, body: dict) -> dict:
        evs = self._evs(cal)
        body = copy.deepcopy(body)
        eid = body.get("id")
        if eid is None:
            eid = f"g{self.g.seq + 1:05d}x{len(evs)}"
        elif not _ID.match(eid):
            raise gcal.ApiError(400, "Invalid resource id value.")
        if eid in evs:
            raise gcal.ApiError(409, "The requested identifier already exists.")
        body.update(id=eid, status=body.get("status", "confirmed"))
        FakeGoogle._norm_times(body)
        evs[eid] = self.g._touch(body)
        self.g.calls.append(("insert", eid))
        return FakeGoogle._out(evs[eid])

    def patch_event(self, cal: str, eid: str, body: dict) -> dict:
        evs = self._evs(cal)
        ev = evs.get(eid)
        if ev is None:
            inst = self._instance_of(cal, eid)
            if inst is None:
                raise gcal.ApiError(404, "Not Found")
            ev = evs[eid] = inst                       # vira exceção da repetição
        body = copy.deepcopy(body)
        body.pop("id", None)
        _merge(ev, body)
        FakeGoogle._norm_times(ev)
        self.g._touch(ev)
        self.g.calls.append(("patch", eid))
        return FakeGoogle._out(ev)

    def update_event(self, cal: str, eid: str, body: dict) -> dict:
        evs = self._evs(cal)
        if eid not in evs:
            inst = self._instance_of(cal, eid)
            if inst is None:
                raise gcal.ApiError(404, "Not Found")
            evs[eid] = inst
        keep = {k: evs[eid][k] for k in ("recurringEventId", "originalStartTime") if k in evs[eid]}
        new = copy.deepcopy(body)
        new.update(keep, id=eid)
        new.setdefault("status", "confirmed")
        for k in ("etag", "updated"):
            new.pop(k, None)
        FakeGoogle._norm_times(new)
        evs[eid] = self.g._touch(new)
        self.g.calls.append(("update", eid))
        return FakeGoogle._out(evs[eid])

    def delete_event(self, cal: str, eid: str) -> None:
        evs = self._evs(cal)
        ev = evs.get(eid)
        if ev is None:
            inst = self._instance_of(cal, eid)
            if inst is None:
                return                                  # 404: gcal aceita
            ev = evs[eid] = inst
        if ev.get("status") == "cancelled":
            return                                      # 410: gcal aceita
        ev["status"] = "cancelled"
        self.g._touch(ev)
        if ev.get("recurrence"):                        # a repetição leva as exceções junto
            for x in evs.values():
                if x.get("recurringEventId") == eid and x.get("status") != "cancelled":
                    x["status"] = "cancelled"
                    self.g._touch(x)
        self.g.calls.append(("delete", eid))

    def changes(self, cal: str, sync_token: str | None):
        evs = self._evs(cal)
        if sync_token in self.g.expired_tokens:
            raise gcal.FullSyncRequired("410 Gone")
        since = int(sync_token) if sync_token else 0
        # showDeleted=true: os cancelados vêm também na leitura completa
        out = [FakeGoogle._out(e) for e in sorted(evs.values(), key=lambda e: e["_seq"])
               if e["_seq"] > since]
        self.g.calls.append(("changes", sync_token))
        return out, str(self.g.seq)

    def instances(self, cal: str, eid: str, time_min: datetime, time_max: datetime,
                  show_deleted: bool = False) -> list[dict]:
        evs = self._evs(cal)
        master = evs.get(eid)
        if master is None:
            raise gcal.ApiError(404, "Not Found")
        if master.get("status") == "cancelled":
            return []
        self.g.calls.append(("instances", eid))
        out = []
        for t in expand(master["recurrence"], _aware(master["start"]), time_max.astimezone(TZ)):
            iid = f"{eid}_{_stamp(t)}"
            ev = evs.get(iid) or self._synth(master, t)
            if _aware(ev["end"]) <= time_min.astimezone(TZ):
                continue
            if ev.get("status") == "cancelled" and not show_deleted:
                continue
            out.append(FakeGoogle._out(ev))
        return out

    def events(self, cal: str, time_min: datetime, time_max: datetime) -> list[dict]:
        """Leitura só leitura (gcal.sync): singleEvents=true, sem cancelados."""
        out = []
        for e in list(self._evs(cal).values()):
            if e.get("status") == "cancelled" or e.get("recurringEventId"):
                continue
            if e.get("recurrence"):
                out += self.instances(cal, e["id"], time_min, time_max)
            else:
                out.append(FakeGoogle._out(e))
        return out
