"""Tudo o que se pode fazer na agenda sem a tela, declarado uma vez só.

Cada Command vira, ao mesmo tempo, uma ferramenta do servidor MCP (agenda/mcp_server.py)
e um subcomando da linha de comando (agenda/cli.py). Assim uma IA e um humano no
terminal têm exatamente as mesmas ações, com as mesmas regras da tela (agenda/service.py).

Os dados vão direto ao banco (o app não precisa estar aberto); se o app estiver aberto,
ele é avisado para se atualizar. Ações de tela (mostrar, esconder, encerrar, janela)
usam o canal local (agenda/ipc.py); "show_agenda" abre o app se ele estiver fechado.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

from . import ipc
from .paths import (ROOT, config_dir, default_db_path, legacy_server_names, migrate_legacy,
                    migration_pending, setup_identity)
from .service import AgendaError, AgendaService, parse_date, parse_virtual, task_view, virtual_id

WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
            "sábado", "domingo"]


# ---------------------------------------------------------------- contexto

class Context:
    """Banco, preferências e o app aberto, abertos só quando um comando precisa."""

    def __init__(self, db: str | None = None, demo: bool = False):
        setup_identity()
        self.demo = demo
        self.custom_db = os.path.abspath(db) if db else None
        # 1.0.0-beta.1: pastas novas (AgendaInsistente). Copia as antigas antes de abrir
        # o banco, a menos que a versão antiga ainda esteja aberta (ela gravaria lá).
        self.legacy_open = False
        if not self.custom_db and migration_pending():
            if any(ipc.call(n, "status", timeout_ms=500) for n in legacy_server_names()):
                self.legacy_open = True
            else:
                migrate_legacy(logging.getLogger("agenda.cli").info)
        self.db_path = self.custom_db or default_db_path(demo)
        self._svc: AgendaService | None = None
        self._prefs = None
        self._gauth = None
        self.changed = False                      # gravou algo: avisar o app

    @property
    def svc(self) -> AgendaService:
        if self.legacy_open:
            raise AgendaError("A versão antiga da agenda está aberta e os dados ainda não foram copiados "
                              "para as pastas novas: feche-a (ou abra a versão nova, que a fecha e copia).")
        if self._svc is None:
            from .data import Repository
            self._svc = AgendaService(Repository(self.db_path))
        return self._svc

    @property
    def prefs(self):
        if self._prefs is None:
            from .prefs import Preferences
            self._prefs = Preferences(persist=True)
        return self._prefs

    @property
    def google(self):
        """Credenciais do Google Agenda (as mesmas do app)."""
        if self._gauth is None:
            from .gcal import GoogleAuth
            self._gauth = GoogleAuth(config_dir(self.demo and not self.custom_db))
        return self._gauth

    @property
    def ipc_name(self) -> str:
        return ipc.server_name(self.db_path)

    def app(self, cmd: str, args: dict | None = None, timeout_ms: int = 3000) -> dict | None:
        return ipc.call(self.ipc_name, cmd, args, timeout_ms)

    def notify_app(self) -> None:
        """Depois de gravar: o app aberto recarrega na hora (senão, em alguns segundos)."""
        if self.changed:
            try:
                self.app("refresh", timeout_ms=800)
            except Exception:
                pass

    def resolve(self, ident: str, deleted: bool = False) -> str:
        """Id completo ou o começo dele (os 8 primeiros caracteres que a CLI mostra).
        Dia de série ainda não tocado: "r:<série>:<data>" ou, na forma curta da CLI,
        "<começo da série>@<data>"."""
        ident = (ident or "").strip()
        if ident.startswith("g:"):                # evento do Google (só leitura): id inteiro
            return self.svc.task(ident)["id"]
        ident = ident.lower()
        if parse_virtual(ident):
            return self.svc.task(ident)["id"]
        if "@" in ident:
            prefix, _, day = ident.partition("@")
            day = parse_date(day, self.svc.today())
            if len(prefix) < 4 or not all(c in "0123456789abcdef-" for c in prefix):
                raise AgendaError(f"Id inválido: {ident!r}.")
            rows = self.svc.repo.cx.execute(
                "SELECT id FROM series WHERE deleted_at IS NULL AND id LIKE ?", (prefix + "%",)).fetchall()
            if len(rows) != 1:
                raise AgendaError(f"Repetição não encontrada (ou ambígua): {prefix}.")
            return self.svc.task(virtual_id(rows[0][0], day))["id"]
        if not all(c in "0123456789abcdef-" for c in ident):
            raise AgendaError(f"Id inválido: {ident!r}.")
        if len(ident) < 4:
            raise AgendaError("Id curto demais: use pelo menos 4 caracteres do id da tarefa.")
        cond = "" if deleted else " AND deleted_at IS NULL"
        rows = self.svc.repo.cx.execute(
            f"SELECT id FROM items WHERE kind = 'task' AND id LIKE ?{cond}", (ident + "%",)).fetchall()
        if not rows:
            raise AgendaError(f"Tarefa não encontrada: {ident}.")
        if len(rows) > 1:
            raise AgendaError(f"Id ambíguo: {ident} serve para {len(rows)} tarefas; use mais caracteres.")
        return rows[0][0]

    def current(self, tid: str) -> str:
        """O id depois de gravar (um dia de série vira item; dividir a série muda a série)."""
        seen = set()
        while tid in self.svc.renamed and tid not in seen:
            seen.add(tid)
            tid = self.svc.renamed[tid]
        return tid

    def marker_choices(self) -> list[str]:
        theme = json.loads((ROOT / "theme" / "default.json").read_text(encoding="utf-8"))
        return [c["color"] for c in theme.get("marker", {}).get("choices", [])]


# ---------------------------------------------------------------- declaração

@dataclass
class Param:
    name: str
    type: str                       # string | integer | boolean | array
    desc: str
    required: bool = False
    default: Any = None
    enum: list | None = None
    positional: bool = False        # na CLI, argumento sem --nome
    cli: str | None = None          # nome da opção na CLI (--data); padrão: --nome
    flag: bool = False              # boolean da CLI sem valor (--importante)

    def schema(self) -> dict:
        if self.type == "array":
            s: dict = {"type": "array", "items": {"type": "string"}}
        elif self.type == "any":
            s = {"type": ["string", "number", "boolean"]}
        else:
            s = {"type": self.type}
        s["description"] = self.desc
        if self.enum:
            s["enum"] = self.enum
        if self.default is not None:
            s["default"] = self.default
        return s


@dataclass
class Command:
    name: str                       # ferramenta MCP
    cli: str                        # subcomando da CLI
    title: str
    desc: str
    params: list[Param]
    run: Callable[[Context, dict], Any]
    fmt: Callable[[Any], str] = lambda r: json.dumps(r, ensure_ascii=False, indent=2)
    read_only: bool = False
    destructive: bool = False
    writes: bool = False            # grava no banco/preferências: avisar o app
    aliases: list[str] = field(default_factory=list)
    mcp: bool = True                # False: só na linha de comando (navegador, credenciais)
    open_world: bool = False        # fala com serviços de fora (Google)

    def input_schema(self) -> dict:
        return {"type": "object",
                "properties": {p.name: p.schema() for p in self.params},
                "required": [p.name for p in self.params if p.required],
                "additionalProperties": False}

    def execute(self, ctx: Context, args: dict) -> Any:
        known = {p.name for p in self.params}
        extra = set(args) - known
        if extra:
            raise AgendaError(f"Parâmetro desconhecido: {', '.join(sorted(extra))}.")
        full = {p.name: args.get(p.name, p.default) for p in self.params}
        missing = [p.name for p in self.params if p.required and full.get(p.name) in (None, "")]
        if missing:
            raise AgendaError(f"Falta: {', '.join(missing)}.")
        result = self.run(ctx, full)
        if self.writes:
            ctx.changed = True
            ctx.notify_app()
        return result


# ---------------------------------------------------------------- formatação humana

def _when(t: dict) -> str:
    if not t["start"]:
        return ""
    return f"{t['start']}–{t['end']}" if t["kind"] == "block" else t["start"]


def short_id(tid: str) -> str:
    """Id curto para a CLI: 8 caracteres, ou "<série>@<data>" num dia de série não tocado."""
    v = parse_virtual(tid)
    return f"{v[0][:8]}@{v[1]}" if v else tid[:8]


def fmt_task(t: dict) -> str:
    if t.get("source") == "google":           # só leitura: ponto no lugar da caixa, sem id curto
        when = ("dia todo" if t["kind"] == "all_day"
                else f"{t['start']}–{t['end']}" if t.get("end") and t["end"] != t["start"] else t["start"])
        note = f" ({t['note']})" if t.get("note") else ""
        return f"● {when:>11}  {t['title']}{note}   [Google · {t.get('calendar') or '?'}]"
    box = "☑" if t["done"] else "☐"
    star = " ✱" if t["important"] else ""
    rep = f"  ↻ {t['repeat']}" if t.get("repeat") else ""
    return f"{box} {_when(t):>11}  {t['title']}{star}{rep}   ({short_id(t['id'])})"


def fmt_full(t: dict) -> str:
    """Uma tarefa só ("ver"): a linha de sempre e, embaixo, local e detalhes."""
    out = [fmt_task(t)]
    if t.get("location"):
        out.append(f"   Local: {t['location']}")
    if t.get("details"):
        out += ["   " + ln for ln in t["details"].split("\n")]
    return "\n".join(out)


def _ddmm(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{WEEKDAYS[d.weekday()][:3]} {d.day:02d}/{d.month:02d}/{d.year}"


def fmt_grouped(tasks: list[dict], empty: str) -> str:
    if not tasks:
        return empty
    out, last = [], None
    for t in tasks:
        if t["date"] != last:
            out.append(("" if last is None else "\n") + _ddmm(t["date"]))
            last = t["date"]
        out.append("  " + fmt_task(t))
    return "\n".join(out)


def fmt_day(r: dict) -> str:
    head = f"{r['weekday'].upper()}, {_ddmm(r['date'])[4:]}"
    lines = [head, f"“{r['quote']}”" if r.get("quote") else "", ""]
    lines += [fmt_task(t) for t in r["tasks"]] or ["(nenhuma tarefa)"]
    return "\n".join(lines)


def fmt_msg(r: dict) -> str:
    msg = r.get("message", "")
    if r.get("task"):
        msg += "\n" + fmt_task(r["task"])
    return msg.strip()


# ---------------------------------------------------------------- ações de dados

def _today(ctx):
    return ctx.svc.today()


def run_day(ctx, a):
    iso = parse_date(a["date"], _today(ctx))
    d = date.fromisoformat(iso)
    try:
        from .quotes import DailyQuotes
        quote = DailyQuotes(ROOT / "data" / "frases.json").for_date(d)
    except Exception:
        quote = ""
    return {"date": iso, "weekday": WEEKDAYS[d.weekday()], "quote": quote, "tasks": ctx.svc.day(iso)}


def run_get(ctx, a):
    tid = ctx.resolve(a["id"])
    return dict(ctx.svc.view(tid), repeat_rule=ctx.svc.repeat_info(tid))


def run_add(ctx, a):
    iso = parse_date(a["date"], _today(ctx))
    new_id = ctx.svc.add(iso, a["text"], start=a["start"], end=a["end"], important=bool(a["important"]),
                         location=a["location"], details=a["details"])
    return {"message": "Tarefa criada.", "task": ctx.svc.view(new_id)}


def run_update(ctx, a):
    tid = ctx.resolve(a["id"])
    kw: dict = {}
    if a["title"] is not None:
        kw["title"] = a["title"]
    if a["date"] is not None:
        kw["iso"] = parse_date(a["date"], _today(ctx))
    if a["start"] is not None:
        kw["start"] = a["start"]
    if a["end"] is not None:
        kw["end"] = a["end"]
    for k in ("location", "details"):
        if a[k] is not None:
            kw[k] = a[k]
    for k in ("important", "done"):
        if a[k] is not None:
            kw[k] = _bool(a[k], k)
    if not kw:
        raise AgendaError("Nada para mudar: diga title, date, start, end, location, details, important "
                          "ou done.")
    scope = _scope(a["scope"])
    ctx.svc.update(tid, scope=scope, **kw)
    msg = "Tarefa atualizada" + (" (este dia e os próximos)." if scope == "following" else ".")
    return {"message": msg, "task": ctx.svc.view(ctx.current(tid))}


def _scope(v) -> str:
    t = str(v or "day").strip().lower()
    if t in ("day", "dia", "este", "so-este", "só-este"):
        return "day"
    if t in ("following", "proximos", "próximos", "seguintes", "todos"):
        return "following"
    raise AgendaError("scope: day (só este dia) ou following (este e os próximos).")


def _bool(v, name):
    if isinstance(v, bool):
        return v
    t = str(v).strip().lower()
    if t in ("1", "true", "sim", "s", "yes", "y"):
        return True
    if t in ("0", "false", "nao", "não", "n", "no"):
        return False
    raise AgendaError(f"{name}: use sim/não (true/false).")


def run_complete(ctx, a):
    tid = ctx.resolve(a["id"])
    done = _bool(a["done"], "done")
    ctx.svc.set_done(tid, done)
    return {"message": "Concluída." if done else "Desmarcada.", "task": ctx.svc.view(ctx.current(tid))}


def run_delete(ctx, a):
    tid = ctx.resolve(a["id"])
    t = ctx.svc.view(tid)
    scope = _scope(a["scope"])
    ctx.svc.delete(tid, scope)
    if scope == "following":
        return {"message": "Excluídos este dia e os próximos da repetição.", "task": t}
    real = ctx.current(tid)
    return {"message": f"Excluída (para desfazer: restore_task / agendactl restaurar {real[:8]}).",
            "task": dict(t, id=real)}


def run_restore(ctx, a):
    tid = ctx.resolve(a["id"], deleted=True)
    ctx.svc.restore(tid)
    return {"message": "Restaurada.", "task": ctx.svc.view(tid)}


_FREQ = {"daily": "daily", "diario": "daily", "diário": "daily", "dia": "daily",
         "weekly": "weekly", "semanal": "weekly", "semana": "weekly",
         "monthly": "monthly", "mensal": "monthly", "mes": "monthly", "mês": "monthly",
         "yearly": "yearly", "anual": "yearly", "ano": "yearly",
         "none": None, "nao": None, "não": None, "parar": None}
_WD = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "sáb": 5, "dom": 6}


def _weekdays(v) -> list[int] | None:
    if v in (None, "", []):
        return None
    items = v if isinstance(v, list) else str(v).replace(";", ",").split(",")
    out = []
    for x in items:
        t = str(x).strip().lower()[:3]
        if t.isdigit() and 0 <= int(t) <= 6:
            out.append(int(t))
        elif t in _WD:
            out.append(_WD[t])
        elif t:
            raise AgendaError(f"Dia da semana inválido: {x!r} (use seg, ter, qua, qui, sex, sáb, dom).")
    return out


def run_repeat(ctx, a):
    tid = ctx.resolve(a["id"])
    key = str(a["freq"]).strip().lower()
    if key not in _FREQ:
        raise AgendaError("freq: daily (diário), weekly (semanal), monthly (mensal), yearly (anual) "
                          "ou none (parar de repetir).")
    if _FREQ[key] is None:
        ctx.svc.set_repeat(tid, None)
        return {"message": "Não repete mais daqui em diante; este dia ficou como tarefa avulsa.",
                "task": ctx.svc.view(ctx.current(tid))}
    rule: dict = {"freq": _FREQ[key]}
    if a["interval"] is not None:
        rule["interval"] = int(a["interval"])
    if a["weekdays"] not in (None, "", []):
        rule["weekdays"] = _weekdays(a["weekdays"])
    if a["month_day"] is not None:
        rule["month_day"] = int(a["month_day"])
    if a["until"]:
        rule["until"] = parse_date(a["until"], _today(ctx))
    if a["count"] is not None:
        rule["count"] = int(a["count"])
    ctx.svc.set_repeat(tid, rule)
    tid = ctx.current(tid)
    info = ctx.svc.repeat_info(tid)
    return {"message": f"Repete: {info['text']} (a partir de {info['start']}).",
            "task": ctx.svc.view(tid), "repeat_rule": info}


def run_pending(ctx, a):
    return ctx.svc.pending()


def run_complete_pending(ctx, a):
    n = ctx.svc.complete_all_pending()
    return {"message": f"{n} pendente(s) concluída(s).", "count": n}


def run_pending_today(ctx, a):
    n = ctx.svc.bring_pending_today()
    return {"message": f"{n} pendente(s) trazida(s) para hoje, cada uma no seu horário.", "count": n}


def run_upcoming(ctx, a):
    days = a.get("days")
    days = int(ctx.prefs.get("upcomingDays")) if days is None else int(days)
    return ctx.svc.upcoming(int(a["limit"]), _bool(a["only_important"], "only_important"), days)


def run_search(ctx, a):
    first = parse_date(a["from"], _today(ctx)) if a["from"] else None
    last = parse_date(a["to"], _today(ctx)) if a["to"] else None
    return ctx.svc.search(a["text"], first, last, _bool(a["include_done"], "include_done"), int(a["limit"]))


def run_month(ctx, a):
    m = (a["month"] or "").strip()
    if not m:
        t = _today(ctx)
        y, mo = t.year, t.month
    else:
        try:
            y, mo = (int(x) for x in m.split("-"))
            date(y, mo, 1)
        except ValueError:
            raise AgendaError("Mês no formato AAAA-MM (ex.: 2026-12).") from None
    return {"month": f"{y:04d}-{mo:02d}", "days": ctx.svc.month(y, mo)}


def fmt_month(r):
    if not r["days"]:
        return f"{r['month']}: nenhuma tarefa."
    lines = [r["month"]]
    for d in r["days"]:
        extra = []
        if d["important"]:
            extra.append(f"{d['important']} importante(s)")
        if d["pending"]:
            extra.append(f"{d['pending']} pendente(s)")
        lines.append(f"  {_ddmm(d['date'])}: {d['tasks']} tarefa(s), {d['done']} concluída(s)"
                     + (" — " + ", ".join(extra) if extra else ""))
    return "\n".join(lines)


# ---------------------------------------------------------------- preferências e programas

def run_get_prefs(ctx, a):
    from .prefs import DEFAULTS, PREF_INFO
    out = {}
    for k in DEFAULTS:
        info = PREF_INFO.get(k, {})
        choices = info.get("choices")
        if choices == "marker":
            choices = ctx.marker_choices()
        v = ctx.prefs.get(k)
        if k == "blockedApps":
            from .apps import parse_selection
            v = [x["name"] for x in parse_selection(v)]
        out[k] = {"value": v, "description": info.get("desc", ""), **({"choices": choices} if choices else {})}
    return out


def fmt_prefs(r):
    return "\n".join(f"{k} = {json.dumps(v['value'], ensure_ascii=False)}   # {v['description']}"
                     + (f" [{', '.join(map(str, v['choices']))}]" if v.get("choices") else "")
                     for k, v in r.items())


def run_set_pref(ctx, a):
    from .prefs import validate
    if a["key"] == "blockedApps":
        raise AgendaError("Para os programas com prioridade, use set_priority_apps.")
    try:
        v = validate(a["key"], a["value"], ctx.marker_choices())
    except ValueError as e:
        raise AgendaError(str(e)) from None
    ctx.prefs.set(a["key"], v)
    return {"message": f"{a['key']} = {json.dumps(v, ensure_ascii=False)}"}


def _apps(ctx):
    from .apps import installed_apps, parse_selection
    from .blockers import running_process_names
    chosen = {x["id"]: x for x in parse_selection(ctx.prefs.get("blockedApps"))}
    running = running_process_names()
    apps = installed_apps()
    known = {x["id"] for x in apps}
    apps += [x for x in chosen.values() if x["id"] not in known]
    return apps, chosen, running


def run_list_apps(ctx, a):
    apps, chosen, running = _apps(ctx)
    q = (a["query"] or "").strip().casefold()
    out = []
    for x in apps:
        if q and q not in x["name"].casefold() and q not in x["id"].casefold():
            continue
        sel = x["id"] in chosen
        if a["only_selected"] and not sel:
            continue
        out.append({"id": x["id"], "name": x["name"], "selected": sel,
                    "open": any(k in running for k in x["keys"])})
    out.sort(key=lambda x: (not x["selected"], not x["open"], x["name"].casefold()))
    return out


def fmt_apps(r):
    if not r:
        return "(nenhum programa)"
    return "\n".join(f"{'[x]' if x['selected'] else '[ ]'} {x['name']}"
                     + (" (aberto)" if x["open"] else "") + f"   ({x['id']})" for x in r)


def run_set_apps(ctx, a):
    apps, chosen, _ = _apps(ctx)
    mode = a["mode"]
    picked = []
    for want in a["apps"] or []:
        w = want.strip().casefold()
        hits = [x for x in apps if x["id"].casefold() == w] or \
               [x for x in apps if x["name"].casefold() == w] or \
               [x for x in apps if w in x["name"].casefold()]
        if not hits:
            raise AgendaError(f"Programa não encontrado: {want}. Veja list_apps.")
        if len(hits) > 1 and not any(x["name"].casefold() == w for x in hits):
            raise AgendaError(f"{want!r} serve para vários: {', '.join(x['name'] for x in hits[:6])}.")
        picked.append(hits[0])
    sel = dict(chosen) if mode != "set" else {}
    for x in picked:
        if mode == "remove":
            sel.pop(x["id"], None)
        else:
            sel[x["id"]] = {k: x[k] for k in ("id", "name", "icon", "keys")}
    ctx.prefs.set("blockedApps", json.dumps(list(sel.values()), ensure_ascii=False))
    names = [x["name"] for x in sel.values()]
    return {"message": "Programas com prioridade: " + (", ".join(names) if names else "nenhum."),
            "apps": names}


# ---------------------------------------------------------------- Google Agenda
# Mão dupla para as tarefas (agenda própria "Agenda Insistente", gtwoway.py) e só
# leitura para as outras agendas (gcal.py).

TWO_WAY_TEXT = {
    "on": "tarefas sincronizadas nos dois sentidos (agenda \"{own}\" no Google)",
    "starting": "a agenda das tarefas é ligada na próxima sincronização",
    "choice": "esperando escolha: este computador tem {n} tarefa(s) que não estão no Google "
              "(agendactl google-sincronizar --dados juntar|descartar)",
    "reconnect": "autorização antiga, só leitura: as tarefas não vão para o Google até conectar "
                 "de novo (agendactl google-conectar)",
    "off": "desligada",
}
CHOICE_ARG = {"juntar": "merge", "descartar": "discard"}


def _gstatus(ctx) -> dict:
    from . import gcal
    return gcal.status(ctx.svc.repo, ctx.google)


def run_google_status(ctx, a):
    return _gstatus(ctx)


def fmt_google_status(r):
    if not r["configured"]:
        return ("Google Agenda desligado: falta o arquivo do cliente OAuth "
                "(agendactl google-cliente ARQUIVO.json; passo a passo no README).")
    if not r["connected"]:
        return "Google Agenda não conectado: agendactl google-conectar (abre o navegador)."
    two = TWO_WAY_TEXT[r["two_way"]].format(own=r["own_calendar"] or "Agenda Insistente",
                                            n=r["needs_choice"])
    last = max(r["last_sync"] or "", r["last_two_way"] or "")
    lines = [f"Google Agenda conectado: {r['account'] or '?'}",
             f"Mão dupla: {two}"]
    if r["to_send"]:
        lines.append(f"Esperando envio: {r['to_send']} mudança(s)")
    lines += [f"Última sincronização: {last or 'ainda não'}", "", "Outras agendas (só leitura):"]
    for c in r["calendars"]:
        mark = "☑" if c["selected"] else "☐"
        extra = " (principal)" if c["primary"] else ""
        if c["selected"] and not c.get("in_upcoming", True):
            extra += " — fora das próximas"
        err = f"  — erro: {c['error']}" if c["error"] else ""
        lines.append(f"  {mark} {c['summary']}{extra}{err}")
    return "\n".join(lines)


def _google_cycle(ctx, choice: str | None) -> dict:
    from datetime import datetime
    from . import gcal, gtwoway
    try:
        with gcal.sync_lock(ctx.google.dir, wait=30):
            return gtwoway.cycle(ctx.svc.repo, ctx.google, gcal.GoogleCalendarApi(ctx.google),
                                 ctx.svc.today(), datetime.now().isoformat(timespec="seconds"),
                                 choice=CHOICE_ARG.get(choice or ""), slow=True)
    except gcal.GoogleError as e:
        raise AgendaError(str(e))


def _cycle_message(r: dict) -> str:
    if r["two_way"] == "on":
        msg = (f"Sincronizado: {r['pulled']} mudança(s) recebida(s) e {r['pushed']} enviada(s) "
               f"nas tarefas; {r.get('events', 0)} eventos das outras agendas.")
    elif r["two_way"] == "choice":
        msg = (r.get("choice_message", "") + " Rode de novo com --dados juntar (choice=juntar) "
               "ou --dados descartar (choice=descartar). Antes, o banco é copiado.")
    elif r["two_way"] == "reconnect":
        msg = (f"Lidos {r.get('events', 0)} eventos. A autorização é só de leitura (de antes da "
               "mão dupla): as tarefas só vão para o Google depois de agendactl google-conectar.")
    else:
        msg = f"Sincronizado: {r.get('events', 0)} eventos do Google."
    if r["errors"]:
        msg += " Erros: " + "; ".join(r["errors"])
    return msg


def _pick_calendars(ctx, a, field: str) -> tuple[list[dict], set, set]:
    """Agendas pedidas por nome ou id → (todas, as que ficam ligadas, as que já estavam)."""
    mode = a["mode"] or "set"
    cals = [c for c in ctx.svc.repo.gcal_calendars() if not c.get("is_own")]
    if not cals:
        raise AgendaError("Nenhuma agenda do Google conhecida: conecte e sincronize primeiro.")
    wanted = set()
    for name in a["calendars"] or []:
        key = str(name).strip().lower()
        hit = [c for c in cals if c["id"].lower() == key or c["summary"].lower() == key]
        if not hit:
            hit = [c for c in cals if key in c["summary"].lower()]
        if len(hit) != 1:
            raise AgendaError(f"Agenda {'ambígua' if hit else 'não encontrada'}: {name}. "
                              f"Há: {', '.join(c['summary'] for c in cals)}.")
        wanted.add(hit[0]["id"])
    current = {c["id"] for c in cals if c[field]}
    final = wanted if mode == "set" else current | wanted if mode == "add" else current - wanted
    return cals, final, current


def run_google_select(ctx, a):
    cals, final, current = _pick_calendars(ctx, a, "selected")
    for c in cals:
        on = c["id"] in final
        if on != bool(c["selected"]):
            ctx.svc.repo.gcal_select(c["id"], on)
    names = [c["summary"] for c in cals if c["id"] in final]
    msg = "Agendas do Google na agenda: " + (", ".join(names) if names else "nenhuma.")
    if final - current:
        msg += " Os eventos das novas chegam na próxima sincronização (agendactl google-sincronizar)."
    return {"message": msg, "selected": names}


def run_google_upcoming(ctx, a):
    cals, final, _ = _pick_calendars(ctx, a, "in_upcoming")
    for c in cals:
        on = c["id"] in final
        if on != bool(c["in_upcoming"]):
            ctx.svc.repo.gcal_set_upcoming(c["id"], on)
    names = [c["summary"] for c in cals if c["id"] in final]
    return {"message": "Agendas do Google nas Próximas tarefas: " + (", ".join(names) if names else "nenhuma."),
            "in_upcoming": names}


def run_google_sync(ctx, a):
    r = _google_cycle(ctx, a.get("choice"))
    return {"message": _cycle_message(r), **r}


def run_google_client(ctx, a):
    from . import gcal
    try:
        ctx.google.set_client(a["file"])
    except (OSError, ValueError, gcal.GoogleError) as e:
        raise AgendaError(f"Não consegui usar esse arquivo: {e}")
    return {"message": "Cliente do Google instalado. Agora: agendactl google-conectar."}


def run_google_connect(ctx, a):
    from . import gcal
    try:
        print("Abrindo o navegador para autorizar… esperando até 5 min.", file=sys.stderr)
        ctx.google.authorize()
    except gcal.GoogleError as e:
        raise AgendaError(str(e))
    r = _google_cycle(ctx, a.get("choice"))
    return {"message": "Conectado. " + _cycle_message(r) +
                       " Para escolher outras agendas: agendactl google-escolher NOME…", **r}


def run_google_disconnect(ctx, a):
    ctx.google.disconnect()
    ctx.svc.repo.gcal_clear()
    return {"message": "Google Agenda desconectado: autorização revogada e eventos do Google retirados. "
                       "As tarefas continuam aqui, mas não vão mais para o Google."}


# ---------------------------------------------------------------- tela (app aberto)

def _need_app(ctx, cmd, args=None):
    r = ctx.app(cmd, args)
    if r is None:
        raise AgendaError("A agenda não está aberta. Use show_agenda (agendactl mostrar) para abrir.")
    if not r.get("ok", False):
        raise AgendaError(r.get("error", "o app recusou o pedido"))
    return r


def run_status(ctx, a):
    r = ctx.app("status")
    if r is None:
        return {"running": False, "db": ctx.db_path}
    return {"running": True, "db": ctx.db_path, **{k: v for k, v in r.items() if k != "ok"}}


def fmt_status(r):
    if not r["running"]:
        return f"A agenda está fechada. Banco: {r['db']}"
    where = ("visível" if r.get("visible") else "minimizada" if r.get("minimized")
             else "escondida na bandeja")
    return (f"A agenda está aberta ({where}), "
            f"no dia {r.get('date')}, escala {r.get('scale')}. Banco: {r['db']}")


def run_show(ctx, a):
    args = {}
    if a["date"]:
        args["date"] = parse_date(a["date"], _today(ctx))
    r = ctx.app("show", args)
    if r is not None:
        if not r.get("ok"):
            raise AgendaError(r.get("error", "o app recusou o pedido"))
        return {"message": "A agenda veio para a frente" + (f", em {args['date']}." if args else ".")}
    from .autostart import app_command
    cmd = app_command()
    if ctx.custom_db:
        cmd += ["--db", ctx.custom_db]
    elif ctx.demo:
        cmd += ["--demo"]
    if args.get("date"):
        cmd += ["--date", args["date"]]
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
          "cwd": str(ROOT)}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200        # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)
    for _ in range(40):                                       # até ~10 s para abrir
        time.sleep(0.25)
        if ctx.app("status", timeout_ms=300) is not None:
            return {"message": "A agenda foi aberta" + (f" em {args['date']}." if args else ".")}
    return {"message": "Pedi para abrir a agenda, mas ela ainda não respondeu."}


def run_hide(ctx, a):
    r = _need_app(ctx, "hide")
    if r.get("tray"):
        return {"message": "A agenda foi para a bandeja (continua rodando e lembrando)."}
    return {"message": "A agenda foi minimizada (sem bandeja no sistema; continua rodando e lembrando)."}


def run_quit(ctx, a):
    _need_app(ctx, "quit")
    return {"message": "A agenda foi encerrada (os lembretes param até abrir de novo)."}


def run_window(ctx, a):
    args = {}
    if a["scale"] is not None:
        try:
            args["scale"] = float(a["scale"])
        except ValueError:
            raise AgendaError("scale é um número (0.5 a 1.8).") from None
    if a["always_on_top"] is not None:
        args["always_on_top"] = _bool(a["always_on_top"], "always_on_top")
    if not args:
        raise AgendaError("Diga scale e/ou always_on_top.")
    r = _need_app(ctx, "window", args)
    return {"message": f"Janela: escala {r.get('scale')}, sempre por cima: "
                       f"{'sim' if r.get('always_on_top') else 'não'}."}


# ---------------------------------------------------------------- catálogo

P_DATE = Param("date", "string", "dia: AAAA-MM-DD, DD/MM, hoje, amanhã, ontem, +N/-N ou dia da semana "
               "(padrão: hoje)", cli="--data")
P_ID = Param("id", "string", "id da tarefa (ou os primeiros caracteres, mín. 4); dia de série "
             "não tocado: r:<série>:<data> ou <começo da série>@<data>", required=True, positional=True)
P_SCOPE = Param("scope", "string", "tarefa que repete: day (só este dia, padrão) ou following "
                "(este dia e os próximos)", cli="--escopo")


def _list(r):
    return fmt_grouped(r, "(nenhuma)")


COMMANDS: list[Command] = [
    Command("list_day", "dia", "Tarefas de um dia",
            "Lista as tarefas de um dia (com a frase do dia), em ordem de horário. Cada tarefa tem id, "
            "date, start, end (sem fim definido = início + 30 min), title, important, done e kind "
            "(line = até 30 min, uma linha da agenda; block = evento longo), e location (local) e "
            "details (texto livre) quando houver.",
            [Param("date", "string", P_DATE.desc, positional=True)], run_day, fmt_day, read_only=True),
    Command("get_task", "ver", "Ver uma tarefa", "Mostra uma tarefa pelo id, com local e detalhes.",
            [P_ID], run_get, fmt_full, read_only=True),
    Command("add_task", "nova", "Criar tarefa",
            "Cria uma tarefa. O horário pode vir em start/end ou no começo do texto, como se digita na "
            "agenda: \"07:15 Remédio\", \"7h30 Café\", \"13:00-14:30 Reunião\", \"13-14 Almoço\". "
            "Qualquer horário do dia (00:00 a 23:59); a tarefa termina até a meia-noite (fim 24:00 = "
            "00:00). Mais de 30 min vira evento longo.",
            [Param("text", "string", "texto da tarefa (máx. 500), opcionalmente com o horário na frente",
                   required=True, positional=True),
             P_DATE,
             Param("start", "string", "início HH:MM (se não vier no texto)", cli="--inicio"),
             Param("end", "string", "fim HH:MM (opcional; sem fim = 30 min)", cli="--fim"),
             Param("important", "boolean", "marcar como importante (✱)", default=False,
                   cli="--importante", flag=True),
             Param("location", "string", "local (máx. 300)", cli="--local"),
             Param("details", "string", "detalhes: texto livre, várias linhas (máx. 8000)",
                   cli="--detalhes")],
            run_add, fmt_msg, writes=True),
    Command("update_task", "editar", "Editar tarefa",
            "Muda só o que for passado: title, date (reagendar para outro dia), start (sozinho move e "
            "mantém a duração), end (\"\" volta a 30 min), location e details (\"\" apaga), important, "
            "done. Numa tarefa que repete, "
            "scope=day muda só este dia e scope=following muda este dia e os próximos (title, "
            "start/end, location, details e important; date e done valem só para um dia).",
            [P_ID,
             Param("title", "string", "texto novo", cli="--texto"),
             Param("date", "string", "novo dia (mesmos formatos de list_day)", cli="--data"),
             Param("start", "string", "novo início HH:MM", cli="--inicio"),
             Param("end", "string", "novo fim HH:MM (\"\" = meia hora)", cli="--fim"),
             Param("location", "string", "local (\"\" apaga)", cli="--local"),
             Param("details", "string", "detalhes, texto livre (\"\" apaga)", cli="--detalhes"),
             Param("important", "boolean", "importante (sim/não)", cli="--importante"),
             Param("done", "boolean", "concluída (sim/não)", cli="--concluida"),
             P_SCOPE],
            run_update, fmt_msg, writes=True, aliases=["reagendar"]),
    Command("complete_task", "concluir", "Concluir tarefa",
            "Marca uma tarefa como concluída (done=false desmarca).",
            [P_ID, Param("done", "boolean", "true conclui, false desmarca", default=True, cli="--feita")],
            run_complete, fmt_msg, writes=True),
    Command("delete_task", "apagar", "Excluir tarefa",
            "Exclui uma tarefa (exclusão lógica: dá para desfazer com restore_task). Numa tarefa "
            "que repete, scope=following exclui este dia e todos os próximos.",
            [P_ID, P_SCOPE], run_delete, fmt_msg, writes=True, destructive=True),
    Command("set_repeat", "repetir", "Repetir tarefa",
            "Faz a tarefa se repetir (a agenda calcula os dias sozinha). freq: daily (todo dia ou, com "
            "interval, a cada N dias), weekly (weekdays: seg,qua,sex ou 0–6, 0 = segunda), monthly "
            "(month_day: dia do mês; mês curto usa o último dia), yearly (mesmo dia e mês) ou none "
            "(parar de repetir daqui em diante; este dia fica avulso). Fim opcional: until (data) ou "
            "count (número de vezes). Numa tarefa que já repete, a regra nova vale deste dia em diante. "
            "Os dias de uma série que ninguém mexeu têm id \"r:<série>:<data>\".",
            [P_ID,
             Param("freq", "string", "daily, weekly, monthly, yearly ou none (diario, semanal, mensal, "
                   "anual, nao)", required=True, positional=True),
             Param("interval", "integer", "a cada quantos dias/semanas/meses/anos (padrão 1)", cli="--cada"),
             Param("weekdays", "string", "dias da semana (weekly): seg,qua,sex ou 0,2,4", cli="--dias"),
             Param("month_day", "integer", "dia do mês (monthly; padrão: o dia da tarefa)", cli="--dia"),
             Param("until", "string", "último dia (mesmos formatos de date)", cli="--ate"),
             Param("count", "integer", "número de vezes", cli="--vezes")],
            run_repeat, fmt_msg, writes=True),
    Command("restore_task", "restaurar", "Restaurar tarefa excluída",
            "Desfaz a exclusão de uma tarefa.", [P_ID], run_restore, fmt_msg, writes=True),
    Command("list_pending", "pendentes", "Pendentes",
            "Tarefas não concluídas de dias anteriores (o marcador vermelho da agenda), inclusive "
            "eventos longos. Para resolver: complete_task, delete_task ou update_task com date.",
            [], run_pending, lambda r: fmt_grouped(r, "Nada pendente."), read_only=True),
    Command("complete_all_pending", "concluir-pendentes", "Concluir todas as pendentes",
            "Marca como concluídas todas as pendentes de dias anteriores.", [],
            run_complete_pending, fmt_msg, writes=True, destructive=True),
    Command("bring_pending_today", "pendentes-para-hoje", "Trazer pendentes para hoje",
            "Move todas as pendentes para hoje, cada uma no seu horário.", [],
            run_pending_today, fmt_msg, writes=True),
    Command("list_upcoming", "proximas", "Próximas tarefas",
            "Tarefas não concluídas a partir de amanhã, em ordem, até N dias à frente (padrão: a "
            "preferência upcomingDays, como no bilhete; 0 = sem limite).",
            [Param("limit", "integer", "quantas no máximo", default=20, cli="--limite"),
             Param("days", "integer", "só até N dias à frente (0 = sem limite)", cli="--dias"),
             Param("only_important", "boolean", "só as importantes", default=False,
                   cli="--importantes", flag=True)],
            run_upcoming, _list, read_only=True),
    Command("search_tasks", "buscar", "Buscar tarefas",
            "Procura tarefas pelo texto (sem diferenciar maiúsculas nem acentos), opcionalmente num "
            "intervalo de datas.",
            [Param("text", "string", "o que procurar no título", required=True, positional=True),
             Param("from", "string", "a partir desta data", cli="--de"),
             Param("to", "string", "até esta data", cli="--ate"),
             Param("include_done", "boolean", "incluir concluídas", default=True, cli="--com-concluidas"),
             Param("limit", "integer", "quantas no máximo", default=50, cli="--limite")],
            run_search, lambda r: fmt_grouped(r, "Nada encontrado."), read_only=True),
    Command("month_summary", "mes", "Resumo do mês",
            "Para cada dia do mês com tarefas: quantas, concluídas, importantes e pendentes.",
            [Param("month", "string", "AAAA-MM (padrão: mês atual)", positional=True)],
            run_month, fmt_month, read_only=True),
    Command("get_preferences", "prefs", "Ver preferências",
            "Preferências da agenda (as mesmas da engrenagem), com descrição e valores aceitos.",
            [], run_get_prefs, fmt_prefs, read_only=True),
    Command("set_preference", "pref", "Mudar preferência",
            "Muda uma preferência (veja get_preferences para nomes e valores aceitos).",
            [Param("key", "string", "nome da preferência", required=True, positional=True),
             Param("value", "any", "novo valor", required=True, positional=True)],
            run_set_pref, fmt_msg, writes=True),
    Command("list_apps", "programas", "Programas instalados",
            "Programas instalados (e os escolhidos como \"com prioridade\": com eles abertos, a "
            "agenda não aparece sozinha).",
            [Param("query", "string", "filtrar pelo nome", positional=True),
             Param("only_selected", "boolean", "só os escolhidos", default=False,
                   cli="--escolhidos", flag=True)],
            run_list_apps, fmt_apps, read_only=True),
    Command("set_priority_apps", "prioridade", "Programas com prioridade",
            "Escolhe os programas com prioridade, pelo nome ou id (veja list_apps).",
            [Param("apps", "array", "nomes ou ids dos programas", positional=True),
             Param("mode", "string", "set (trocar a lista), add ou remove", default="set",
                   enum=["set", "add", "remove"], cli="--modo")],
            run_set_apps, fmt_msg, writes=True),
    Command("app_status", "status", "Estado do app",
            "Diz se a agenda está aberta, visível, em que dia e com que escala.", [],
            run_status, fmt_status, read_only=True),
    Command("show_agenda", "mostrar", "Mostrar a agenda",
            "Traz a agenda para a frente (abre o app se estiver fechado), opcionalmente num dia.",
            [Param("date", "string", P_DATE.desc, positional=True)], run_show, fmt_msg),
    Command("hide_agenda", "esconder", "Esconder a agenda",
            "Manda a agenda para a bandeja (continua rodando e lembrando).", [], run_hide, fmt_msg),
    Command("quit_agenda", "encerrar", "Encerrar a agenda",
            "Encerra o app (os lembretes param até abrir de novo).", [], run_quit, fmt_msg,
            destructive=True),
    Command("window_settings", "janela", "Janela",
            "Muda a escala (0.5 a 1.8) e/ou o \"sempre por cima\" da janela aberta.",
            [Param("scale", "string", "escala, ex.: 1.0", cli="--escala"),
             Param("always_on_top", "boolean", "sempre por cima (sim/não)", cli="--por-cima")],
            run_window, fmt_msg),
]

COMMANDS += [
    Command("google_status", "google", "Google Agenda: estado",
            "Mostra se o Google Agenda está ligado, a conta, a mão dupla das tarefas (two_way: on, "
            "starting, choice, reconnect, off), o que espera envio, a última sincronização e quais "
            "outras agendas aparecem (essas, só leitura).", [],
            run_google_status, fmt_google_status, read_only=True),
    Command("google_select_calendars", "google-escolher", "Google Agenda: escolher agendas",
            "Escolhe quais agendas do Google aparecem (por nome ou id). Desmarcar tira os eventos "
            "na hora; marcar traz na próxima sincronização.",
            [Param("calendars", "array", "nomes ou ids das agendas", positional=True),
             Param("mode", "string", "set (trocar a escolha), add ou remove", default="set",
                   enum=["set", "add", "remove"], cli="--modo")],
            run_google_select, fmt_msg, writes=True),
    Command("google_upcoming_calendars", "google-proximas", "Google Agenda: agendas nas próximas",
            "Escolhe quais agendas do Google aparecem no bilhete Próximas tarefas (por nome ou id). "
            "Datas comemorativas das agendas de feriados nunca aparecem lá.",
            [Param("calendars", "array", "nomes ou ids das agendas", positional=True),
             Param("mode", "string", "set (trocar a escolha), add ou remove", default="set",
                   enum=["set", "add", "remove"], cli="--modo")],
            run_google_upcoming, fmt_msg, writes=True),
    Command("google_sync", "google-sincronizar", "Google Agenda: sincronizar",
            "Sincroniza agora: as tarefas nos dois sentidos (agenda própria no Google) e os eventos "
            "das outras agendas escolhidas (só leitura). O app faz isso sozinho a cada 2 min.",
            [Param("choice", "string", "só quando a sincronização pedir: juntar (as tarefas deste "
                   "computador vão para o Google) ou descartar (fica só o que está no Google; as "
                   "daqui são apagadas, com cópia do banco antes). Pergunte ao usuário.",
                   enum=["juntar", "descartar"], cli="--dados")],
            run_google_sync, fmt_msg, writes=True, open_world=True),
    Command("google_set_client", "google-cliente", "Google Agenda: arquivo do cliente",
            "Instala o JSON do cliente OAuth (tipo \"App para computador\") baixado do Google Cloud.",
            [Param("file", "string", "caminho do JSON", required=True, positional=True)],
            run_google_client, fmt_msg, mcp=False),
    Command("google_connect", "google-conectar", "Google Agenda: conectar",
            "Abre o navegador para autorizar (ler as agendas e manter a agenda das tarefas) e "
            "sincroniza. Também serve para reconectar.",
            [Param("choice", "string", "só quando a sincronização pedir: juntar (as tarefas deste "
                   "computador vão para o Google) ou descartar (fica só o que está no Google; as "
                   "daqui são apagadas, com cópia do banco antes). Pergunte ao usuário.",
                   enum=["juntar", "descartar"], cli="--dados")],
            run_google_connect, fmt_msg, writes=True, mcp=False, open_world=True),
    Command("google_disconnect", "google-desconectar", "Google Agenda: desconectar",
            "Revoga a autorização, apaga o token e tira os eventos do Google da agenda.", [],
            run_google_disconnect, fmt_msg, writes=True, mcp=False, destructive=True),
]

BY_NAME = {c.name: c for c in COMMANDS}

INSTRUCTIONS = (
    "Agenda pessoal (caderno desenhado à mão). Cada dia é uma página do dia do calendário "
    "(00:00 a 24:00); a tela mostra só a faixa escolhida nas preferências (dayStart/dayEnd, "
    "padrão 06–24), e o que cai fora aparece na primeira ou na última linha. Uma tarefa não passa "
    "da meia-noite. Tarefas de até 30 min ocupam uma linha; mais que isso são eventos longos. Datas: AAAA-MM-DD (também hoje, amanhã, "
    "ontem, +N/-N, DD/MM, dia da semana). Horários: HH:MM. Ids: o id completo ou os 8 primeiros "
    "caracteres. Excluir é reversível (restore_task). 'Pendentes' são tarefas não concluídas de "
    "dias anteriores (cada dia perdido de uma tarefa que repete conta). Tarefas que repetem "
    "(set_repeat) têm 'repeat' com a regra; ao editar ou excluir uma delas, pergunte ao usuário "
    "se vale só para aquele dia (scope=day) ou para aquele e os próximos (scope=following), como "
    "a agenda faz na tela. A agenda não precisa estar aberta para ler e gravar; show_agenda abre/mostra. "
    "Com o Google Agenda conectado, as tarefas sincronizam sozinhas nos dois sentidos (agenda "
    "'Agenda Insistente' no Google): grave normalmente. Itens com source='google' (id 'g:…') vêm "
    "das OUTRAS agendas do Google (ou são eventos que não cabem numa tarefa, como dia inteiro e "
    "os que passam da meia-noite) e são só leitura: não tente editá-los, concluí-los nem excluí-los aqui; diga ao "
    "usuário para mudar no Google. Uma tarefa que repete por regra criada no Google (repeat "
    "'repetição do Google Agenda') só muda dia a dia aqui. Horários do Google vêm em horário de "
    "Brasília; kind='all_day' é evento de dia inteiro (ou de vários dias)."
)
