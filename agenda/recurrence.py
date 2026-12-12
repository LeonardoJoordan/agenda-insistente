"""Regras de repetição (sem Qt e sem banco): em que dias uma série acontece.

Uma série guarda a regra uma vez só; os dias são calculados na hora de mostrar
(como no Google Agenda). Um dia só vira registro no banco quando o usuário mexe
nele (conclui, edita, apaga): é a "exceção" daquele dia.

Regra (dict):
    freq      "daily" | "weekly" | "monthly" | "yearly"
    interval  a cada quantos (dias, semanas, meses, anos); 1 = todo
    weekdays  dias da semana (0 = segunda … 6 = domingo), só em "weekly"
    month_day dia do mês (1–31), só em "monthly"; mês curto usa o último dia
    start     primeiro dia possível (date)
    until     último dia possível, inclusive (date ou None)
    count     número total de vezes, contado desde start (int ou None)
    dates     só em "dates": os dias prontos, calculados pelo Google Agenda para uma
              repetição que a agenda não sabe fazer ("2ª segunda do mês"); não se cria aqui
No "yearly", o dia e o mês vêm de start (29/02 cai em 28/02 nos anos comuns).
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

FREQS = ("daily", "weekly", "monthly", "yearly")
WEEKDAY_SHORT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
WEEKDAY_LONG = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MAX_INTERVAL = 366
MAX_COUNT = 1000


def _clamped(y: int, m: int, d: int) -> date:
    return date(y, m, min(d, calendar.monthrange(y, m)[1]))


def normalize(rule: dict, start: date) -> dict:
    """Confere e completa uma regra vinda da tela, da linha de comando ou do MCP.
    Erros em ValueError, com a mensagem para o usuário."""
    freq = rule.get("freq")
    if freq not in FREQS:
        raise ValueError("Repetição inválida: use daily (todo dia / a cada N dias), weekly "
                         "(dias da semana), monthly (dia do mês) ou yearly (todo ano).")
    interval = int(rule["interval"]) if rule.get("interval") is not None else 1
    if not 1 <= interval <= MAX_INTERVAL:
        raise ValueError(f"O intervalo precisa estar entre 1 e {MAX_INTERVAL}.")
    out = {"freq": freq, "interval": interval, "weekdays": None, "month_day": None,
           "start": start, "until": rule.get("until"), "count": rule.get("count")}
    if freq == "weekly":
        days = sorted({int(d) for d in (rule.get("weekdays") or [start.weekday()])})
        if not days or any(not 0 <= d <= 6 for d in days):
            raise ValueError("Dias da semana inválidos (0 = segunda … 6 = domingo).")
        out["weekdays"] = days
    if freq == "monthly":
        md = int(rule["month_day"]) if rule.get("month_day") is not None else start.day
        if not 1 <= md <= 31:
            raise ValueError("O dia do mês precisa estar entre 1 e 31.")
        out["month_day"] = md
    if out["until"] is not None and out["count"] is not None:
        raise ValueError("Escolha um fim só: uma data ou um número de vezes.")
    if out["until"] is not None and out["until"] < start:
        raise ValueError("A data final da repetição vem antes do início.")
    if out["count"] is not None:
        out["count"] = int(out["count"])
        if not 1 <= out["count"] <= MAX_COUNT:
            raise ValueError(f"O número de vezes precisa estar entre 1 e {MAX_COUNT}.")
    return out


def _candidates(rule: dict):
    """Os dias da regra, em ordem, a partir de start (sem until/count)."""
    start, n, freq = rule["start"], rule["interval"], rule["freq"]
    if freq == "daily":
        d = start
        while True:
            yield d
            d += timedelta(days=n)
    elif freq == "weekly":
        monday = start - timedelta(days=start.weekday())
        while True:
            for wd in rule["weekdays"]:
                d = monday + timedelta(days=wd)
                if d >= start:
                    yield d
            monday += timedelta(weeks=n)
    elif freq == "monthly":
        y, m = start.year, start.month
        while True:
            d = _clamped(y, m, rule["month_day"])
            if d >= start:
                yield d
            m += n
            y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    elif freq == "dates":                     # dias prontos (Google)
        for d in sorted(rule.get("dates") or []):
            if d >= start:
                yield d
        return
    else:                                     # yearly
        y = start.year
        while True:
            yield _clamped(y, start.month, start.day)
            y += n


def occurrences(rule: dict, first: date, last: date) -> list[date]:
    """Dias da série entre first e last (inclusive)."""
    if last < first:
        return []
    stop = last if rule.get("until") is None else min(last, rule["until"])
    count = rule.get("count")
    out = []
    if rule["freq"] == "daily" and count is None:
        # salto direto: séries diárias antigas não percorrem anos de dias
        n = rule["interval"]
        k = max(0, -(-(first - rule["start"]).days // n))
        d = rule["start"] + timedelta(days=k * n)
        while d <= stop:
            out.append(d)
            d += timedelta(days=n)
        return out
    for i, d in enumerate(_candidates(rule)):
        if d > stop or (count is not None and i >= count):
            break
        if d >= first:
            out.append(d)
    return out


def occurs_on(rule: dict, d: date) -> bool:
    return bool(occurrences(rule, d, d))


def count_before(rule: dict, d: date) -> int:
    """Quantas vezes a série acontece antes de d (para dividir uma série com "N vezes")."""
    return len(occurrences(rule, rule["start"], d - timedelta(days=1)))


def next_on_or_after(rule: dict, d: date, horizon_days: int = 800) -> date | None:
    got = occurrences(rule, d, d + timedelta(days=horizon_days))
    return got[0] if got else None


def last_day(rule: dict) -> date | None:
    """Último dia da série (None: não termina)."""
    if rule.get("count") is not None:
        for i, d in enumerate(_candidates(rule)):
            if i == rule["count"] - 1 or (rule.get("until") and d > rule["until"]):
                return d
    return rule.get("until")


def _join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " e " + words[-1]


def describe(rule: dict) -> str:
    """"todo dia", "a cada 15 dias", "de segunda a sexta", "todo dia 10", "todo ano em 25/12"…"""
    n, freq = rule["interval"], rule["freq"]
    if freq == "dates":
        return "repetição do Google Agenda"
    if freq == "daily":
        s = "todo dia" if n == 1 else f"a cada {n} dias"
    elif freq == "weekly":
        days = rule["weekdays"]
        if days == list(range(7)):
            s = "todo dia"
        elif days == [0, 1, 2, 3, 4]:
            s = "de segunda a sexta"
        elif days == [5, 6]:
            s = "sábado e domingo"
        elif len(days) == 1:
            s = ("todo " if days[0] in (5, 6) else "toda ") + WEEKDAY_LONG[days[0]]
        else:
            s = "toda " + _join([WEEKDAY_SHORT[d] for d in days])
        if n > 1:
            s += f" (a cada {n} semanas)"
    elif freq == "monthly":
        s = f"todo dia {rule['month_day']}" if n == 1 else f"a cada {n} meses, no dia {rule['month_day']}"
    else:
        st = rule["start"]
        s = f"todo ano em {st.day:02d}/{st.month:02d}" if n == 1 else \
            f"a cada {n} anos em {st.day:02d}/{st.month:02d}"
    if rule.get("until") is not None:
        u = rule["until"]
        s += f", até {u.day:02d}/{u.month:02d}/{u.year}"
    elif rule.get("count") is not None:
        s += f", {rule['count']} vezes"
    return s
