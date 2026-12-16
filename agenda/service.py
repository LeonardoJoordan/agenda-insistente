"""Regras de negócio da agenda, sem Qt: o que se pode fazer com as tarefas.

Usado pela interface (controller), pela linha de comando e pelo servidor MCP,
para que a tela e uma IA sigam exatamente as mesmas regras:
- a página é o dia do calendário, 00:00–24:00 (agenda/layout.py); uma tarefa não
  passa da meia-noite (fim "00:00" = 24:00). A faixa que aparece na tela é preferência;
- até 30 min é tarefa de linha; mais é evento longo (bloco);
- um horário no começo do texto vira o horário ("7:15 Remédio", "13:00-14:30 Reunião");
- excluir é lógico (deleted_at) e pode ser desfeito com restore;
- Google Agenda (agenda/gcal.py): eventos com id "g:<agenda>/<evento>", só leitura
  (gravar neles levanta AgendaError); entram no dia, nas próximas, no calendário,
  na busca e nos lembretes, nunca nas pendentes;
- repetição (agenda/recurrence.py): a série guarda a regra e os dias são
  calculados. Um dia ainda não tocado tem id virtual "r:<série>:<AAAA-MM-DD>";
  qualquer gravação nele cria o item de verdade ("materializa") e segue com o id
  novo (veja `renamed`). Editar com scope="following" muda este dia e os
  seguintes: a série é dividida no dia, e a parte nova leva a mudança.

Horários aqui são texto "HH:MM"; datas, "AAAA-MM-DD". Erros de uso levantam
AgendaError com uma mensagem em português, pronta para mostrar.
"""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import date, datetime, timedelta

from .data import Repository, now_utc
from .links import find_links, safe_url
from .layout import (LINE_COUNT, MIN_PER_LINE, PAGE_MINUTES, clock, is_block, page_minute,
                     parse_time_prefix, span)
from . import gcal
from .recurrence import count_before, describe, last_day, normalize, occurrences, occurs_on

LINES_PER_HOUR = 60 // MIN_PER_LINE
SNAP_MINUTES = 5
_UNSET = object()
MAX_TITLE = 500                    # era 120: um link colado no texto ficava cortado, e não abria
MAX_LOCATION = 300
MAX_DETAILS = 8000                 # a descrição do Google aceita 8192

WEEKDAYS_PT = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


class AgendaError(ValueError):
    """Pedido inválido (data, horário, tarefa inexistente…); a mensagem explica."""


SCOPES = ("day", "following")      # editar só este dia / este e os próximos


def virtual_id(sid: str, iso: str) -> str:
    return f"r:{sid}:{iso}"


def parse_virtual(item_id: str) -> tuple[str, str] | None:
    m = re.fullmatch(r"r:([0-9a-fA-F-]{36}):(\d{4}-\d{2}-\d{2})", item_id or "")
    return (m.group(1), m.group(2)) if m else None


def series_rule(s: dict) -> dict:
    """Linha da tabela series → regra de agenda/recurrence.py."""
    rule = {"freq": s["freq"], "interval": s["interval"],
            "weekdays": [int(x) for x in s["weekdays"].split(",")] if s["weekdays"] else None,
            "month_day": s["month_day"], "start": date.fromisoformat(s["start_date"]),
            "until": date.fromisoformat(s["until_date"]) if s["until_date"] else None,
            "count": s["count"]}
    if s["freq"] == "dates":                  # repetição do Google: os dias vêm prontos
        rule["dates"] = [date.fromisoformat(x) for x in (s.get("dates") or "").split(",") if x]
    return rule


GOOGLE_RULE = ("Esta repetição foi criada no Google Agenda e a agenda não sabe refazer a regra: "
               "aqui dá para mudar só este dia. Para mudar todos, mude no Google.")


# ---------------------------------------------------------------- datas e horas

def _plain(s: str) -> str:
    """Minúsculas e sem acentos, para comparar ("Sábado" == "sabado")."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))


def parse_date(text: str | None, today: date | None = None) -> str:
    """Data em vários formatos → 'AAAA-MM-DD'.

    Aceita: AAAA-MM-DD, DD/MM, DD/MM/AAAA, hoje, amanhã, ontem, depois de amanhã,
    anteontem, +N / -N (dias a partir de hoje) e dias da semana ("sexta" = a
    próxima sexta, ou hoje se hoje for sexta)."""
    today = today or date.today()
    if text is None or str(text).strip() == "":
        return today.isoformat()
    raw = str(text).strip()
    t = _plain(raw)
    named = {"hoje": 0, "today": 0, "amanha": 1, "tomorrow": 1, "ontem": -1, "yesterday": -1,
             "depois de amanha": 2, "anteontem": -2}
    if t in named:
        return (today + timedelta(days=named[t])).isoformat()
    if re.fullmatch(r"[+-]\d{1,4}", t):
        return (today + timedelta(days=int(t))).isoformat()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            return date.fromisoformat(t).isoformat()
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?", t)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
            year = today.year if not y else (int(y) + 2000 if len(y) == 2 else int(y))
            return date(year, mo, d).isoformat()
    except ValueError:
        raise AgendaError(f"Data inexistente: {raw!r}.") from None
    for k, name in enumerate(WEEKDAYS_PT):
        p = _plain(name)
        if t in (p, p + "-feira", p + " feira", p[:3]):
            return (today + timedelta(days=(k - today.weekday()) % 7)).isoformat()
    raise AgendaError(f"Não entendi a data {raw!r}. Use AAAA-MM-DD, DD/MM, hoje, amanhã, "
                      "ontem, +N/-N ou o dia da semana.")


def parse_clock(text: str | None, *, as_end: bool = False) -> str:
    """Horário → 'HH:MM'. Aceita 7, 07, 7:15, 07:15, 7h, 7h15; como fim, 24 (ou 24:00)
    vira '00:00', a meia-noite do fim do dia."""
    raw = str(text or "").strip()
    m = re.fullmatch(r"(\d{1,2})(?:[:h](\d{2})?)?", raw.lower())
    if not m:
        raise AgendaError(f"Horário inválido: {raw!r}. Use HH:MM (ex.: 07:15).")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if as_end and (h, mi) == (24, 0):
        h = 0
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise AgendaError(f"Horário inválido: {raw!r}.")
    hhmm = f"{h:02d}:{mi:02d}"
    if page_minute(hhmm, as_end=as_end) is None:
        what = "fim" if as_end else "início"
        raise AgendaError(f"Horário inválido como {what}: {hhmm}.")
    return hhmm


_HTML = re.compile(r"</?(?:a|b|br|div|em|font|h\d|html-blob|i|li|ol|p|span|strong|u|ul)\b[^<>]*>|&(?:nbsp|amp|lt|gt|quot|#\d+);",
                   re.IGNORECASE)


_ANCHOR = re.compile(r"<a\b[^<>]*?\bhref\s*=\s*[\"']([^\"'<>]+)[\"'][^<>]*>(.*?)</a\s*>", re.IGNORECASE | re.DOTALL)


def _anchor(m: re.Match) -> str:
    """"clique aqui" com link vira "clique aqui (https://…)"; um endereço já à vista, só ele."""
    url, shown = m.group(1), m.group(2)
    if find_links(html.unescape(_HTML.sub("", shown))) or not safe_url(html.unescape(url)):
        return shown
    return f"{shown} ({url})"


def plain_details(raw: str | None) -> str:
    """Detalhes como texto simples. O Google guarda a descrição editada na página dele em
    HTML; o banco guarda como veio (a formatação só se perde se o texto for mudado aqui)."""
    s = (raw or "").replace("\r\n", "\n")
    if _HTML.search(s):
        s = _ANCHOR.sub(_anchor, s)
        s = re.sub(r"<li\b[^<>]*>", "\n- ", s, flags=re.IGNORECASE)
        s = re.sub(r"<br\b[^<>]*>|</(?:p|div|ul|ol|h\d)>", "\n", s, flags=re.IGNORECASE)
        s = html.unescape(_HTML.sub(lambda m: m.group(0) if m.group(0)[0] == "&" else "", s))
        s = re.sub(r"\n{3,}", "\n\n", s.replace("\xa0", " "))
    return s.strip()


def task_view(it: dict) -> dict:
    """Tarefa como as ferramentas a mostram: fim real (sem fim = início + 30 min).
    repeat: a regra da série em palavras ("todo dia"), ou None."""
    if it.get("source") == "google":
        return {"id": it["id"], "date": it["date"], "start": it.get("real_start"),
                "end": it.get("real_end"), "title": it["title"], "important": False, "done": False,
                "kind": "all_day" if it.get("all_day") else "google", "repeat": None,
                "source": "google", "calendar": it.get("calendar"), "note": it.get("note") or None,
                "location": it.get("location") or None, "details": plain_details(it.get("details")) or None}
    sp = span(it.get("start_time"), it.get("end_time"))
    return {
        "id": it["id"],
        "date": it["date"],
        "start": it.get("start_time"),
        "end": clock(sp[1]) if sp else None,
        "title": it["title"],
        "important": bool(it["important"]),
        "done": bool(it["done"]),
        "kind": "block" if sp and sp[1] - sp[0] > MIN_PER_LINE else "line",
        "repeat": it.get("repeat"),
        "location": it.get("location") or None,
        "details": plain_details(it.get("details")) or None,
        "source": "local",
    }


def _sort_key(it: dict):
    if it.get("all_day") or it.get("kind") == "all_day":
        return (it["date"], -1, it.get("title") or "")      # dia inteiro abre o dia
    pm = page_minute(it.get("start_time"))
    return (it["date"], pm if pm is not None else 10_000, it.get("created_at") or "")


def _google_when(e: dict) -> str:
    """Quando o evento do Google acontece, por extenso curto (horário de Brasília):
    "dia todo", "14/12 a 16/12", "09:00–10:00" ou "14/12 22:00 – 15/12 02:00"."""
    s, en = e["start"], e["end"]
    dm = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
    if e["all_day"]:
        last = (date.fromisoformat(en[:10]) - timedelta(days=1)).isoformat()
        return "dia todo" if last <= s[:10] else f"{dm(s)} a {dm(last)}"
    if s == en:
        return s[11:16]
    if s[:10] == en[:10]:
        return f"{s[11:16]}–{en[11:16]}"
    return f"{dm(s)} {s[11:16]} – {dm(en)} {en[11:16]}"


# ---------------------------------------------------------------- serviço

class AgendaService:
    def __init__(self, repo: Repository, today=date.today):
        self.repo = repo
        self._today = today        # função: a data muda à meia-noite
        # id virtual (ou de antes de dividir a série) → id que vale agora; a tela usa
        # para devolver o cursor à tarefa depois de gravar
        self.renamed: dict[str, str] = {}

    def today(self) -> date:
        return self._today()

    # ---- séries --------------------------------------------------------
    def _virtual(self, s: dict, iso: str) -> dict:
        """Um dia da série ainda não tocado, no formato de um item."""
        return {"id": virtual_id(s["id"], iso), "kind": "task", "date": iso,
                "start_time": s["start_time"], "end_time": s["end_time"], "title": s["title"],
                "important": s["important"], "done": 0, "completed_at": None,
                "position": self._position(s["start_time"]) if s["start_time"] else 0,
                "created_at": s["created_at"], "updated_at": s["updated_at"], "deleted_at": None,
                "series_id": s["id"], "series_date": iso, "location": s["location"], "details": s["details"]}

    def _virtuals(self, first: date, last: date) -> list[dict]:
        """Os dias de série ainda não tocados entre first e last."""
        out = []
        for s in self.repo.series_between(first.isoformat(), last.isoformat()):
            days = occurrences(series_rule(s), first, last)
            if not days:
                continue
            taken = {it["series_date"] for it in
                     self.repo.series_items(s["id"], first.isoformat(), last.isoformat())}
            out += [self._virtual(s, d.isoformat()) for d in days if d.isoformat() not in taken]
        return out

    def _mark(self, items: list[dict]) -> list[dict]:
        """Põe em cada item a regra da série em palavras (repeat) ou None."""
        cache: dict[str, str | None] = {}
        for it in items:
            sid = it.get("series_id")
            if sid and sid not in cache:
                srow = self.repo.get_series(sid)
                cache[sid] = describe(series_rule(srow)) if srow else None
            it["repeat"] = cache.get(sid) if sid else None
        return items

    def _series_of(self, it: dict) -> dict | None:
        return self.repo.get_series(it["series_id"]) if it.get("series_id") else None

    def repeat_info(self, item_id: str) -> dict | None:
        """A regra da série desta tarefa (para o post-it "Repetir" e o get_task)."""
        it = self.task(item_id)
        srow = self._series_of(it)
        if not srow:
            return None
        r = series_rule(srow)
        end = last_day(r)
        return {"freq": r["freq"], "interval": r["interval"], "weekdays": r["weekdays"],
                "month_day": r["month_day"], "start": r["start"].isoformat(),
                "until": r["until"].isoformat() if r["until"] else None, "count": r["count"],
                "last": end.isoformat() if end else None, "text": describe(r)}

    # ---- leitura -------------------------------------------------------
    def task(self, item_id: str) -> dict:
        if item_id.startswith("g:"):
            e = self.repo.gcal_event(item_id[2:])
            if not e:
                raise AgendaError(f"Evento do Google não encontrado: {item_id}.")
            pages = gcal.pages_of(e)
            return self._google_item(e, pages[0].isoformat(), None)
        v = parse_virtual(item_id)
        if v:
            sid, iso = v
            touched = self.repo.series_items(sid, iso, iso)
            if touched:                                  # esse dia já virou item
                it = touched[0]
                if it["deleted_at"]:
                    raise AgendaError(f"Tarefa não encontrada: {item_id}.")
                return self._mark([it])[0]
            srow = self.repo.get_series(sid)
            if not srow or not occurs_on(series_rule(srow), date.fromisoformat(iso)):
                raise AgendaError(f"Tarefa não encontrada: {item_id}.")
            return self._mark([self._virtual(srow, iso)])[0]
        it = self.repo.get(item_id)
        if not it or it["kind"] != "task":
            raise AgendaError(f"Tarefa não encontrada: {item_id}.")
        return self._mark([it])[0]

    def view(self, item_id: str) -> dict:
        return task_view(self.task(item_id))

    def day_items(self, iso: str, google: bool = True) -> list[dict]:
        """Itens do dia como estão no banco, mais os dias de série não tocados e os
        eventos com horário do Google (os de dia inteiro: all_day_items)."""
        d = date.fromisoformat(iso)
        items = [it for it in self.repo.items_for_day(iso) if it["kind"] == "task"]
        items = self._mark(items + self._virtuals(d, d))
        return items + (self._google_day(iso)[0] if google else [])

    def page(self, iso: str) -> tuple[list[dict], list[dict]]:
        """Para a tela: (itens com horário, inclusive Google; dia inteiro, os post-its)."""
        timed, allday = self._google_day(iso)
        return self.day_items(iso, google=False) + timed, allday

    def all_day_items(self, iso: str) -> list[dict]:
        """Eventos do Google de dia inteiro (e de vários dias) na página: os post-its do cabeçalho."""
        return self._google_day(iso)[1]

    def day(self, iso: str) -> list[dict]:
        timed = sorted(self.day_items(iso), key=_sort_key)
        return [task_view(it) for it in self.all_day_items(iso) + timed]

    # ---- Google Agenda (só leitura) -------------------------------------
    def _google_item(self, e: dict, iso: str, place: dict | None) -> dict:
        s, en = e["start"], e["end"]
        it = {"id": "g:" + e["uid"], "kind": "google", "source": "google", "readonly": True,
              "date": iso, "title": e["summary"], "important": 0, "done": 0, "created_at": "",
              "series_id": None, "repeat": None, "calendar": e.get("calendar"), "color": e.get("color"),
              "location": e.get("location"), "details": e.get("details"), "link": e.get("html_link"),
              "recurring_id": e.get("recurring_id"), "all_day": bool(e["all_day"]),
              "real_start": None if e["all_day"] else s[11:16],
              "real_end": None if e["all_day"] else en[11:16],
              "start_time": None, "end_time": None, "note": "", "off": False, "label": "",
              "moment": None if e["all_day"] else datetime.strptime(s, "%Y-%m-%dT%H:%M"),
              "first_page": gcal.pages_of(e)[0].isoformat(), "_start": s,
              "last_page": gcal.pages_of(e)[-1].isoformat(),
              "holiday": int(e.get("holiday") or 0), "in_upcoming": bool(e.get("in_upcoming", 1))}
        if place and place["kind"] == "timed":
            it.update(start_time=clock(place["start"]),
                      end_time=None if place["end"] - place["start"] == MIN_PER_LINE else clock(place["end"]),
                      label=place["label"], off=place["off"])
        elif place:
            it.update(note=place["note"])
        timed_one_page = place and place["kind"] == "timed" and len(gcal.pages_of(e)) == 1
        it["when"] = place["label"] if timed_one_page else _google_when(e)
        if not place:
            it["label"] = it["when"]
        return it

    def _google_day(self, iso: str) -> tuple[list[dict], list[dict]]:
        d = date.fromisoformat(iso)
        rows = self.repo.gcal_events_between((d - timedelta(days=1)).isoformat(),
                                             (d + timedelta(days=2)).isoformat())
        timed, allday = [], []
        for e in rows:
            place = gcal.place_on_page(e, iso)
            if place:
                (allday if place["kind"] == "allday" else timed).append(self._google_item(e, iso, place))
        # post-its: feriado primeiro, datas comemorativas por último; no meio, o que
        # começou antes vem antes (não troca de lugar de um dia para o outro)
        rank = {1: 0, 0: 1, 2: 2}
        allday.sort(key=lambda it: (rank.get(it["holiday"], 1), it["_start"], it["title"].lower()))
        return timed, allday

    def _google_between(self, first: date, last: date) -> list[dict]:
        """Eventos do Google por página, de first a last (cada página que ocupam)."""
        out = []
        for e in self.repo.gcal_events_between(first.isoformat(), (last + timedelta(days=2)).isoformat()):
            for pg in gcal.pages_of(e):
                if first <= pg <= last:
                    out.append(self._google_item(e, pg.isoformat(), gcal.place_on_page(e, pg.isoformat())))
        return out

    def overdue_items(self) -> list[dict]:
        """Pendentes: não concluídas de dias anteriores, inclusive cada dia perdido
        de uma série (decisão do usuário: entram todos, agrupados por dia)."""
        today = self.today()
        yesterday = today - timedelta(days=1)
        out = list(self.repo.overdue(today.isoformat()))
        for srow in self.repo.series_between("0001-01-01", yesterday.isoformat()):
            r = series_rule(srow)
            days = occurrences(r, r["start"], yesterday)
            if not days:
                continue
            taken = {it["series_date"] for it in
                     self.repo.series_items(srow["id"], last=yesterday.isoformat())}
            out += [self._virtual(srow, d.isoformat()) for d in days if d.isoformat() not in taken]
        return self._mark(sorted(out, key=_sort_key))

    def pending(self) -> list[dict]:
        return [task_view(it) for it in self.overdue_items()]

    def upcoming_items(self, limit: int = 20, important_only: bool = False,
                       days: int = 0) -> list[dict]:
        """Não concluídas a partir de amanhã; de cada série, só a próxima vez. days > 0:
        só até hoje + days (pedido do usuário: um bilhete cheio de coisa distante, como
        os feriados do semestre, ensina o olho a ignorá-lo). Do Google, só as agendas
        marcadas para as próximas, e nunca as datas comemorativas."""
        tomorrow = self.today() + timedelta(days=1)
        horizon = self.today() + timedelta(days=days) if days > 0 else tomorrow + timedelta(days=800)
        cands = [it for it in self.repo.upcoming(self.today().isoformat(), 1_000_000, important_only)
                 if it["date"] <= horizon.isoformat()]
        if not important_only:               # Google não tem "importante": só no modo "todas"
            seen_g = set()
            for g in self._google_between(tomorrow, horizon):
                key = g["recurring_id"] or g["id"]
                # só o que começa a partir de amanhã; de cada repetição, só a próxima vez
                if key in seen_g or g["first_page"] < tomorrow.isoformat():
                    continue
                if not g["in_upcoming"] or g["holiday"] == 2:
                    continue
                seen_g.add(key)
                cands.append(g)
        for srow in self.repo.series_between(tomorrow.isoformat(), horizon.isoformat()):
            if important_only and not srow["important"]:
                continue
            taken = {it["series_date"] for it in self.repo.series_items(srow["id"], tomorrow.isoformat())}
            for d in occurrences(series_rule(srow), tomorrow, horizon):
                if d.isoformat() not in taken:
                    cands.append(self._virtual(srow, d.isoformat()))
                    break
        out, seen = [], set()
        for it in sorted(cands, key=_sort_key):
            if it.get("source") == "google":
                out.append(it)
                if len(out) >= limit:
                    break
                continue
            sid = it.get("series_id")
            if sid and self.repo.get_series(sid):
                if sid in seen:
                    continue
                seen.add(sid)
            out.append(it)
            if len(out) >= limit:
                break
        return self._mark(out)

    def upcoming(self, limit: int = 20, important_only: bool = False, days: int = 0) -> list[dict]:
        return [task_view(it) for it in self.upcoming_items(limit, important_only, days)]

    def month_flags(self, first: str, last: str) -> dict[str, tuple[bool, bool]]:
        """Para o calendário: dia com tarefas e dia com importante, contando as séries."""
        flags = dict(self.repo.month_flags(first, last))
        lo, hi = date.fromisoformat(first), date.fromisoformat(last)
        for v in self._virtuals(lo, hi) + self._google_between(lo, hi):
            has, imp = flags.get(v["date"], (False, False))
            flags[v["date"]] = (True, imp or bool(v["important"]))
        return flags

    def search(self, text: str, first: str | None = None, last: str | None = None,
               include_done: bool = True, limit: int = 50) -> list[dict]:
        """Título contém o texto, sem diferenciar maiúsculas nem acentos. De uma série
        repetida entra a próxima vez (a partir de hoje ou de first)."""
        needle = _plain(text.strip())
        if not needle:
            raise AgendaError("Diga o que procurar.")
        rows = self.repo.search("", first, last, include_done, limit=1_000_000)
        hits = [r for r in rows if needle in _plain(r["title"])]
        lo = max(self.today(), date.fromisoformat(first)) if first else self.today()
        hi = date.fromisoformat(last) if last else lo + timedelta(days=800)
        for srow in self.repo.series_between(lo.isoformat(), hi.isoformat()):
            if needle not in _plain(srow["title"]):
                continue
            taken = {it["series_date"] for it in self.repo.series_items(srow["id"], lo.isoformat())}
            for d in occurrences(series_rule(srow), lo, hi):
                if d.isoformat() not in taken:
                    hits.append(self._virtual(srow, d.isoformat()))
                    break
        glo = date.fromisoformat(first) if first else self.today() - timedelta(days=gcal.WINDOW_PAST_DAYS)
        seen_g = set()
        for g in self._google_between(glo, hi):
            if needle in _plain(g["title"]) and g["id"] not in seen_g:
                seen_g.add(g["id"])
                hits.append(g)
        hits.sort(key=_sort_key)
        return [task_view(r) for r in self._mark(hits[:max(1, limit)])]

    def month(self, year: int, month: int) -> list[dict]:
        """Resumo de cada dia do mês: quantas tarefas, concluídas, importantes, pendentes."""
        first = date(year, month, 1)
        nxt = date(year + (month == 12), month % 12 + 1, 1)
        today = self.today().isoformat()
        out = []
        d = first
        while d < nxt:
            iso = d.isoformat()
            tasks = self.day(iso)
            if tasks:
                out.append({"date": iso, "tasks": len(tasks),
                            "done": sum(t["done"] for t in tasks),
                            "important": sum(t["important"] for t in tasks),
                            "pending": sum(1 for t in tasks if not t["done"] and t["source"] == "local")
                                       if iso < today else 0})
            d += timedelta(days=1)
        return out

    def open_tasks(self, days: list[str]) -> list[dict]:
        """Não concluídas, com horário, nos dias dados (lembretes), séries e eventos
        com horário do Google inclusive (moment: o horário real do evento)."""
        return [it for iso in days for it in self.day_items(iso)
                if not it["done"] and it["start_time"]]

    # ---- escrita -------------------------------------------------------
    @staticmethod
    def _position(start: str) -> int:
        return (page_minute(start) or 0) // MIN_PER_LINE % LINES_PER_HOUR

    @staticmethod
    def _end_field(start_pm: int, end_pm: int) -> str | None:
        return None if end_pm - start_pm == MIN_PER_LINE else clock(end_pm)

    def add(self, iso: str, text: str, start: str | None = None, end: str | None = None,
            important: bool = False, default_start: str | None = None,
            location: str | None = None, details: str | None = None) -> str:
        """Cria uma tarefa. O horário vem de start/end, ou do começo do texto
        ("13:00-14:30 Reunião"), ou de default_start (a linha onde se escreveu)."""
        text = (text or "").strip()
        if not text:
            raise AgendaError("A tarefa precisa de um texto.")
        parsed = parse_time_prefix(text) if start is None else None
        if parsed:
            start, end, text = parsed
        elif start is not None:
            start = parse_clock(start)
            end = parse_clock(end, as_end=True) if end else None
        elif default_start is not None:
            start, end = default_start, None
        elif re.match(r"\s*\d{1,2}(:\d{2}|h)", text, re.IGNORECASE):
            raise AgendaError("O horário no começo do texto é inválido ou o fim vem antes do "
                              "início (a tarefa não pode passar da meia-noite).")
        else:
            raise AgendaError("Falta o horário: passe start (HH:MM) ou comece o texto com ele "
                              "(\"07:15 Remédio\", \"13:00-14:30 Reunião\").")
        s = page_minute(start)
        if end is not None:
            e = page_minute(end, as_end=True)
            if e is None or e <= s:
                raise AgendaError(f"O fim ({end}) precisa ser depois do início ({start}).")
            end = self._end_field(s, e)
        if len(text) > MAX_TITLE:
            raise AgendaError(f"Texto longo demais (máximo {MAX_TITLE} caracteres, como na agenda). "
                              "O resto cabe em detalhes.")
        return self.repo.create("task", iso, start, text, important=important,
                                position=self._position(start), end_time=end,
                                location=self._info("location", location or ""),
                                details=self._info("details", details or ""))

    @staticmethod
    def _info(field: str, text: str) -> str:
        """Local (uma linha) ou detalhes, conferidos e prontos para gravar."""
        text = str(text or "").replace("\r\n", "\n").strip()
        if field == "location":
            text = " ".join(text.split())
        limit = MAX_LOCATION if field == "location" else MAX_DETAILS
        if len(text) > limit:
            raise AgendaError(f"{'Local longo' if field == 'location' else 'Detalhes longos'} demais "
                              f"(máximo {limit} caracteres).")
        return text

    # ---- dias de série -------------------------------------------------
    @staticmethod
    def _writable(item_id: str) -> None:
        if str(item_id).startswith("g:"):
            raise AgendaError("Evento do Google Agenda: aqui é só leitura. Mude no Google; "
                              "a agenda atualiza na próxima sincronização.")

    def _real(self, item_id: str) -> str:
        """O id de verdade da tarefa; um dia de série ainda virtual vira item agora."""
        self._writable(item_id)
        it = self.task(item_id)
        if parse_virtual(it["id"]) is None:
            return it["id"]
        new = self.repo.create("task", it["date"], it["start_time"], it["title"],
                               important=bool(it["important"]), position=it["position"],
                               end_time=it["end_time"], series_id=it["series_id"],
                               series_date=it["series_date"], created_at=it["created_at"],
                               location=it["location"], details=it["details"])
        self.renamed[item_id] = new
        return new

    @staticmethod
    def _check_scope(scope: str) -> str:
        scope = scope or "day"
        if scope not in SCOPES:
            raise AgendaError("scope precisa ser day (só este dia) ou following (este e os próximos).")
        return scope

    def _split_at(self, srow: dict, d: date) -> str:
        """Divide a série em d: a antiga termina em d-1 e uma cópia (mesma regra) começa
        em d, levando os dias já tocados de d em diante. Devolve a série que vale a
        partir de d (a própria, se d é o começo)."""
        r = series_rule(srow)
        if d <= r["start"]:
            return srow["id"]
        before = count_before(r, d)
        fields = {k: srow[k] for k in Repository._SERIES_COLS}
        fields["start_date"] = d.isoformat()
        if srow["count"] is not None:
            fields["count"] = max(1, srow["count"] - before)
        new = self.repo.create_series(**fields, created_at=srow["created_at"])
        self.repo.update_series(srow["id"], until_date=(d - timedelta(days=1)).isoformat(),
                                count=before if srow["count"] is not None else None)
        for it in self.repo.series_items(srow["id"], first=d.isoformat()):
            self.repo.update(it["id"], series_id=new)
        return new

    def _change_following(self, it: dict, changes: dict) -> None:
        """Muda este dia e os seguintes da série. Os dias já tocados recebem a mudança
        só no que ainda seguia a série (um horário ajustado à mão continua o dele);
        o dia clicado recebe sempre."""
        srow = self._series_of(it)
        if srow is None:                       # não é (mais) de série: só ela mesma
            self._apply(self._real(it["id"]), changes)
            return
        if srow["freq"] == "dates":
            raise AgendaError(GOOGLE_RULE)
        d = date.fromisoformat(it["series_date"])
        sid = self._split_at(srow, d)
        tmpl = self.repo.get_series(sid)
        groups = [("title",), ("important",), ("start_time", "end_time"), ("location",), ("details",)]
        # local e detalhes: nunca escrito (NULL) e vazio são a mesma coisa
        same = lambda a, b, k: (a[k] or "") == (b[k] or "") if k in ("location", "details") else a[k] == b[k]  # noqa: E731
        for ex in self.repo.series_items(sid, include_deleted=False):
            upd = {}
            for g in groups:
                if not all(k in changes for k in g):
                    continue
                if ex["series_date"] == it["series_date"] or all(same(ex, tmpl, k) for k in g):
                    upd.update({k: changes[k] for k in g})
            if upd:
                self._apply(ex["id"], upd)
        self.repo.update_series(sid, **changes)
        if parse_virtual(it["id"]):
            self.renamed[it["id"]] = virtual_id(sid, it["series_date"])

    def _apply(self, item_id: str, changes: dict) -> None:
        upd = dict(changes)
        if upd.get("start_time"):
            upd["position"] = self._position(upd["start_time"])
        if "important" in upd:
            upd["important"] = int(upd["important"])
        self.repo.update(item_id, **upd)

    def _end_series_from(self, it: dict) -> None:
        """Apaga este dia e os seguintes da série."""
        srow = self._series_of(it)
        if srow is None:
            self.repo.soft_delete(self._real(it["id"]))
            return
        if srow["freq"] == "dates":
            raise AgendaError(GOOGLE_RULE)
        d = date.fromisoformat(it["series_date"])
        r = series_rule(srow)
        if d <= r["start"]:
            self.repo.delete_series(srow["id"])
        else:
            self.repo.update_series(srow["id"], until_date=(d - timedelta(days=1)).isoformat(),
                                    count=count_before(r, d) if srow["count"] is not None else None)
        for ex in self.repo.series_items(srow["id"], first=d.isoformat(), include_deleted=False):
            self.repo.soft_delete(ex["id"])

    def set_repeat(self, item_id: str, rule: dict | None) -> str | None:
        """Repetir esta tarefa (rule: freq, interval, weekdays, month_day, until, count;
        until em AAAA-MM-DD). Numa tarefa que já repete, a regra nova vale deste dia em
        diante. rule=None: para de repetir daqui para a frente (os dias seguintes somem,
        inclusive os já mexidos); este dia fica como tarefa avulsa.
        Devolve o id da série (ou None)."""
        self._writable(item_id)
        it = self.task(item_id)
        srow = self._series_of(it)
        if rule is not None:
            rule = dict(rule)
            if isinstance(rule.get("until"), str):
                rule["until"] = date.fromisoformat(parse_date(rule["until"], self.today()))
        if srow is None:
            if rule is None:
                return None
            d = date.fromisoformat(it["date"])
            r = self._normalize(rule, d)
            sid = self.repo.create_series(title=it["title"], start_time=it["start_time"],
                                          end_time=it["end_time"], important=it["important"],
                                          location=it["location"], details=it["details"],
                                          created_at=it["created_at"], **self._rule_fields(r))
            self.repo.update(it["id"], series_id=sid, series_date=it["date"])
            return sid
        if srow["freq"] == "dates":
            raise AgendaError(GOOGLE_RULE)
        d = date.fromisoformat(it["series_date"])
        real = self._real(it["id"])                 # este dia fica, mesmo se a regra nova o pular
        if rule is None:
            self._end_series_from(dict(it, id=real))
            self.repo.restore(real)
            self.repo.update(real, series_id=None, series_date=None)
            return None
        r = self._normalize(rule, d)
        sid = self._split_at(srow, d)
        self.repo.update_series(sid, **self._rule_fields(r))
        return sid

    @staticmethod
    def _normalize(rule: dict, d: date) -> dict:
        try:
            return normalize(rule, d)
        except (ValueError, TypeError) as e:
            raise AgendaError(str(e)) from None

    @staticmethod
    def _rule_fields(r: dict) -> dict:
        return {"freq": r["freq"], "interval": r["interval"],
                "weekdays": ",".join(map(str, r["weekdays"])) if r["weekdays"] else None,
                "month_day": r["month_day"], "start_date": r["start"].isoformat(),
                "until_date": r["until"].isoformat() if r["until"] else None, "count": r["count"]}

    # ---- edição --------------------------------------------------------
    def set_title(self, item_id: str, text: str, scope: str = "day") -> None:
        """Texto novo, como digitado na agenda: vazio apaga; um horário no começo move
        a tarefa (num evento longo, um horário sozinho mantém a duração)."""
        self._writable(item_id)
        scope = self._check_scope(scope)
        it = self.task(item_id)
        text = (text or "").strip()
        if not text:
            self.delete(item_id, scope)
            return
        parsed = parse_time_prefix(text)
        changes: dict = {"title": text}
        if parsed:
            start, end, text = parsed
            old = span(it["start_time"], it["end_time"])
            if end is None and old is not None and old[1] - old[0] > MIN_PER_LINE:
                end = clock(min(page_minute(start) + old[1] - old[0], PAGE_MINUTES))
            changes = {"title": text, "start_time": start, "end_time": end}
        if scope == "following":
            self._change_following(it, changes)
        else:
            self._apply(self._real(item_id), changes)

    def set_times_pm(self, item_id: str, start_pm: int, end_pm: int, scope: str = "day") -> None:
        """Novo intervalo em minutos da página (arrastar/esticar na tela), ajustado
        para caber na página."""
        self._writable(item_id)
        scope = self._check_scope(scope)
        dur = max(SNAP_MINUTES, end_pm - start_pm)
        start_pm = max(0, min(start_pm, PAGE_MINUTES - SNAP_MINUTES))
        end_pm = min(PAGE_MINUTES, start_pm + dur)
        changes = {"start_time": clock(start_pm), "end_time": self._end_field(start_pm, end_pm)}
        if scope == "following":
            self._change_following(self.task(item_id), changes)
        else:
            self._apply(self._real(item_id), changes)

    def update(self, item_id: str, *, title: str | None = None, iso: str | None = None,
               start: str | None = None, end=_UNSET, important: bool | None = None,
               done: bool | None = None, location: str | None = None, details: str | None = None,
               scope: str = "day") -> None:
        """Muda só o que for dado ("" em location ou details apaga). start sozinho move e mantém a duração; end ""
        ou None volta a meia hora. scope="following": este dia e os próximos da série
        (data e concluída valem só para um dia)."""
        self._writable(item_id)
        scope = self._check_scope(scope)
        it = self.task(item_id)
        fields: dict = {}
        if title is not None:
            title = title.strip()
            if not title:
                raise AgendaError("O texto não pode ficar vazio (para apagar, use delete).")
            if len(title) > MAX_TITLE:
                raise AgendaError(f"Texto longo demais (máximo {MAX_TITLE} caracteres). O resto cabe em detalhes.")
            fields["title"] = title
        if start is not None or end is not _UNSET:
            old = span(it["start_time"], it["end_time"]) or (0, MIN_PER_LINE)
            s = page_minute(parse_clock(start)) if start is not None else old[0]
            if end is _UNSET:
                e = s + (old[1] - old[0])
                if e > PAGE_MINUTES:
                    raise AgendaError(f"Com a duração atual, a tarefa passaria da meia-noite "
                                      f"começando às {clock(s)}. Diga também o fim.")
            elif end in (None, ""):
                e = s + MIN_PER_LINE
            else:
                e = page_minute(parse_clock(end, as_end=True), as_end=True)
                if e <= s:
                    raise AgendaError(f"O fim ({clock(e)}) precisa ser depois do início ({clock(s)}).")
            fields.update(start_time=clock(s), end_time=self._end_field(s, e))
        if important is not None:
            fields["important"] = bool(important)
        if location is not None:
            location = self._info("location", location)
            if location != (it["location"] or ""):
                fields["location"] = location
        if details is not None:
            details = self._info("details", details)
            if details != plain_details(it["details"]):     # igual: fica a formatação do Google
                fields["details"] = details
        if scope == "following" and it.get("series_id"):
            if iso is not None or done is not None:
                raise AgendaError("Mudar a data ou concluir vale só para um dia (scope day).")
            if fields:
                self._change_following(it, fields)
            return
        if iso is not None:
            fields["date"] = iso
        if done is not None:
            fields["done"] = int(done)
            fields["completed_at"] = now_utc() if done else None
        if fields:
            self._apply(self._real(item_id), fields)

    def set_done(self, item_id: str, done: bool) -> None:
        self.repo.update(self._real(item_id), done=int(done),
                         completed_at=now_utc() if done else None)

    def set_important(self, item_id: str, important: bool, scope: str = "day") -> None:
        self._writable(item_id)
        if self._check_scope(scope) == "following":
            self._change_following(self.task(item_id), {"important": bool(important)})
        else:
            self.repo.update(self._real(item_id), important=int(important))

    def delete(self, item_id: str, scope: str = "day") -> None:
        self._writable(item_id)
        if self._check_scope(scope) == "following":
            self._end_series_from(self.task(item_id))
        else:
            self.repo.soft_delete(self._real(item_id))

    def restore(self, item_id: str) -> None:
        it = self.repo.get_any(item_id)
        if not it or it["kind"] != "task":
            raise AgendaError(f"Tarefa não encontrada: {item_id}.")
        self.repo.restore(item_id)

    def move(self, item_id: str, iso: str, start_pm: int | None = None,
             end_pm: int | None = None) -> None:
        """Outro dia (e horário, se dado). Sem fim, mantém a duração (reagendar).
        Num dia de série, só aquele dia se move."""
        try:
            item_id = self._real(item_id)
        except AgendaError:
            return
        it = self.repo.get(item_id)
        sp = span(it["start_time"], it["end_time"])
        fields: dict = {"date": iso}
        if sp is not None:
            dur = sp[1] - sp[0]
            if start_pm is not None and end_pm is not None and end_pm > start_pm:
                dur = end_pm - start_pm
            s = sp[0] if start_pm is None else max(0, min(start_pm, PAGE_MINUTES - dur))
            st = clock(s)
            fields.update(start_time=st, position=self._position(st),
                          end_time=self._end_field(s, s + dur))
        self.repo.update(item_id, **fields)

    def complete_all_pending(self) -> int:
        items = self.overdue_items()
        for it in items:
            self.set_done(it["id"], True)
        return len(items)

    def bring_pending_today(self) -> int:
        """Todas as pendentes para hoje, cada uma no seu horário."""
        items = self.overdue_items()
        for it in items:
            self.move(it["id"], self.today().isoformat())
        return len(items)


__all__ = ["AgendaError", "AgendaService", "parse_date", "parse_clock", "task_view", "plain_details",
           "SCOPES", "virtual_id", "parse_virtual", "series_rule",
           "LINE_COUNT", "is_block"]
