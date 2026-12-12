"""Regra de repetição da agenda (agenda/recurrence.py) ↔ RRULE do Google Agenda.

Sem Qt, sem banco, sem rede. Desde 2026-12-12 a página da agenda é o dia do
calendário (00:00–24:00), igual ao Google: o dia da página é o dia real (shift=0).
Antes a página ia das 06:00 à 01:00, e uma tarefa das 00:xx estava na página da
véspera (shift=1); o mecanismo de shift ficou, com PAGE_BOUNDARY_H = 0, caso a regra
volte a mudar.

Equivalências exatas:
    todo dia / a cada N dias          FREQ=DAILY;INTERVAL=N
    dias da semana                    FREQ=WEEKLY;BYDAY=MO,WE;WKST=MO
    todo mês no dia X (X ≤ 28)        FREQ=MONTHLY;BYMONTHDAY=X
    todo mês no dia 29–31             BYMONTHDAY=28,…,X;BYSETPOS=-1 (mês curto: o último dia,
                                      como a agenda; o BYMONTHDAY=31 sozinho pularia o mês)
    todo ano (29/02)                  BYMONTH=2;BYMONTHDAY=28,29;BYSETPOS=-1
    N vezes / até a data              COUNT=N / UNTIL (fim da página do último dia, em UTC)
Aproximações conhecidas (tarefa das 00:00–00:59, página da véspera): todo mês nos dias
28–30 (o Google pula os meses curtos) e todo ano em 28/02 (em ano bissexto o Google
cai na página de 29/02).

from_rrule devolve None para o que a agenda não sabe repetir ("2ª segunda do mês",
RDATE…): essas séries ficam com os dias calculados pelo próprio Google.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone

WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
PAGE_BOUNDARY_H = 0     # horários antes desta hora pertencem à página da véspera (era 1)


def _until_utc(until: date, tz) -> str:
    """Fim da página do último dia (o último segundo antes da virada) em UTC."""
    end = (datetime.combine(until + timedelta(days=1), datetime.min.time())
           + timedelta(hours=PAGE_BOUNDARY_H, seconds=-1)).replace(tzinfo=tz)
    return end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def to_rrule(rule: dict, shift: int, tz) -> str:
    """Regra normalizada (recurrence.normalize) → linha "RRULE:…" (sem DTSTART)."""
    freq, n = rule["freq"], rule.get("interval") or 1
    parts = [f"FREQ={freq.upper()}"]
    if n > 1:
        parts.append(f"INTERVAL={n}")
    if freq == "weekly":
        parts.append("BYDAY=" + ",".join(WD[(d + shift) % 7] for d in rule["weekdays"]))
        # a semana também anda um: com "a cada 2 semanas", o domingo da página (segunda
        # real) precisa ficar na mesma semana que o sábado da página
        parts.append(f"WKST={WD[shift % 7]}")
    elif freq == "monthly":
        md = rule["month_day"]
        if shift:
            parts.append("BYMONTHDAY=1" if md == 31 else f"BYMONTHDAY={md + 1}")
        elif md <= 28:
            parts.append(f"BYMONTHDAY={md}")
        else:
            parts.append("BYMONTHDAY=" + ",".join(str(x) for x in range(28, md + 1)))
            parts.append("BYSETPOS=-1")
    elif freq == "yearly":
        st = rule["start"]
        if (st.month, st.day) == (2, 29) and not shift:
            parts += ["BYMONTH=2", "BYMONTHDAY=28,29", "BYSETPOS=-1"]
    if rule.get("count"):
        parts.append(f"COUNT={rule['count']}")
    elif rule.get("until"):
        parts.append(f"UNTIL={_until_utc(rule['until'], tz)}")
    return "RRULE:" + ";".join(parts)


def _page_day(dt: datetime) -> date:
    return (dt - timedelta(hours=PAGE_BOUNDARY_H)).date()


def _parse_until(v: str, tz) -> date | None:
    try:
        if len(v) == 8:
            return date(int(v[:4]), int(v[4:6]), int(v[6:8]))
        dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S")
        if v.endswith("Z"):
            dt = dt.replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)
        return _page_day(dt)
    except ValueError:
        return None


def parse_exdates(lines: list[str], tz) -> list[date]:
    """EXDATE (dias tirados da série) → dias de página."""
    out = []
    for ln in lines:
        if not ln.upper().startswith("EXDATE"):
            continue
        head, _, values = ln.partition(":")
        for v in values.split(","):
            v = v.strip()
            if len(v) == 8:
                out.append(date(int(v[:4]), int(v[4:6]), int(v[6:8])))
                continue
            try:
                dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S")
            except ValueError:
                continue
            if v.endswith("Z"):
                dt = dt.replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)
            out.append(_page_day(dt))
    return out


def from_rrule(lines: list[str], dtstart: datetime, tz) -> dict | None:
    """recurrence do Google + início real (horário de Brasília, sem fuso) → regra da
    agenda (sem normalizar; start = dia da página), ou None se ela não souber repetir."""
    rrules = [ln for ln in lines if ln.upper().startswith("RRULE:")]
    others = [ln for ln in lines if not ln.upper().startswith(("RRULE:", "EXDATE"))]
    if len(rrules) != 1 or others:                  # RDATE, EXRULE, várias regras
        return None
    kv = {}
    for part in rrules[0][6:].split(";"):
        k, _, v = part.partition("=")
        kv[k.strip().upper()] = v.strip().upper()
    allowed = {"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS", "COUNT", "UNTIL", "WKST"}
    if set(kv) - allowed:
        return None
    shift = 1 if dtstart.hour < PAGE_BOUNDARY_H else 0
    start = _page_day(dtstart)
    freq = kv.get("FREQ", "").lower()
    try:
        n = int(kv.get("INTERVAL", "1"))
    except ValueError:
        return None
    rule = {"freq": freq, "interval": n, "weekdays": None, "month_day": None,
            "start": start, "until": None, "count": None}
    byday, bymd = kv.get("BYDAY"), kv.get("BYMONTHDAY")
    bymonth, setpos = kv.get("BYMONTH"), kv.get("BYSETPOS")
    if freq == "daily":
        if byday or bymd or bymonth or setpos:
            return None
    elif freq == "weekly":
        if bymd or bymonth or setpos:
            return None
        if n > 1 and kv.get("WKST", "MO") != WD[shift]:
            return None                             # semanas contadas de outro dia: o Google calcula
        if byday:
            codes = byday.split(",")
            if any(c not in WD for c in codes):     # "2MO" e afins: não
                return None
            rule["weekdays"] = sorted({(WD.index(c) - shift) % 7 for c in codes})
        else:
            rule["weekdays"] = [start.weekday()]
    elif freq == "monthly":
        if byday or bymonth:
            return None
        if bymd is None and setpos is None:
            md = dtstart.day
            if md > 28:
                return None                         # o Google pula os meses curtos; a agenda não
            rule["month_day"] = md - shift if md - shift >= 1 else None
            if rule["month_day"] is None:
                return None
        elif setpos is None:
            try:
                md = int(bymd)
            except ValueError:
                return None
            if shift and md == 1:
                rule["month_day"] = 31              # último dia da página = dia 1 real
            elif not 1 <= md - shift <= 28 - shift:
                return None
            else:
                rule["month_day"] = md - shift
        else:
            try:
                days = [int(x) for x in bymd.split(",")]
            except (ValueError, AttributeError):
                return None
            if shift or setpos != "-1" or days != list(range(28, max(days) + 1)) or max(days) > 31:
                return None
            rule["month_day"] = max(days)
    elif freq == "yearly":
        if byday:
            return None
        if bymonth or bymd or setpos:
            if (bymonth, bymd, setpos) != ("2", "28,29", "-1") or shift:
                return None
        elif (dtstart.month, dtstart.day) == (2, 29):
            return None                             # o Google pula os anos comuns
    else:
        return None
    if "COUNT" in kv:
        try:
            rule["count"] = int(kv["COUNT"])
        except ValueError:
            return None
    elif "UNTIL" in kv:
        rule["until"] = _parse_until(kv["UNTIL"], tz)
        if rule["until"] is None:
            return None
    return rule


def days_in(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]
