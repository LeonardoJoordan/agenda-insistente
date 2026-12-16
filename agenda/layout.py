"""Onde cada tarefa do dia aparece na página. Sem Qt, para poder testar.

A página é o dia do calendário, das 00:00 às 24:00 (decisão de 2026-12-12; antes ia
das 06:00 à 01:00 do dia seguinte). "Minuto da página" (pm) = minutos desde as
00:00; como fim, "00:00" vale 24:00 (1440). Uma tarefa não passa da meia-noite.

O que aparece é uma faixa do dia (preferência "horário do dia"; padrão 06:00–24:00),
com 1 a 4 linhas por hora (preferência; padrão 2, meia hora cada):
- Até meia hora (ou até uma linha, se ela for maior): tarefa de linha, na linha do início, com o horário na
  frente do texto ("07:00 Café", "07:15 Remédio"); clicar nele abre o ajuste.
- Mais que isso: bloco, posicionado pelo minuto exato. 07:15–08:45 começa no
  meio da 1ª linha das 7h e termina no meio da 2ª linha das 8h.
- Fora da faixa: antes, na 1ª linha; depois, na última; o que atravessa a borda é
  cortado. Nos três casos o horário real aparece marcado (off).
- Divisão lado a lado só com sobreposição real de horário. A tarefa de linha
  conta como ocupando a linha inteira. Até 4 colunas iguais; texto que não cabe
  termina em "…". Só além de 4 aparece "+N".
"""
from __future__ import annotations

import re

PAGE_START = 0               # a página começa às 00:00 …
PAGE_MINUTES = 24 * 60       # … e termina às 24:00
MIN_PER_LINE = 30            # duração de uma tarefa sem fim; linha no modo de 2 por hora
DEFAULT_VIEW = (6 * 60, 24 * 60)     # faixa padrão: 06:00–24:00
LINE_COUNT = (DEFAULT_VIEW[1] - DEFAULT_VIEW[0]) // MIN_PER_LINE   # 36, na faixa padrão
MAX_COLUMNS = 4              # coisas no mesmo horário lado a lado; além disso, "+N"


def page_minute(hhmm: str | None, *, as_end: bool = False) -> int | None:
    """'HH:MM' → minutos desde as 00:00, ou None se inválido.
    Como fim, '00:00' (e '24:00') é a meia-noite do fim do dia: 1440."""
    if not hhmm:
        return None
    try:
        h, m = int(hhmm[:2]), int(hhmm[3:5])
    except (TypeError, ValueError):
        return None
    if as_end and (h, m) in ((0, 0), (24, 0)):
        return PAGE_MINUTES
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h * 60 + m


def clock(pm: int) -> str:
    """Minuto da página → 'HH:MM' (1440, o fim do dia, vira '00:00')."""
    t = pm % (24 * 60)
    return f"{t // 60:02d}:{t % 60:02d}"


def span(start_time: str | None, end_time: str | None) -> tuple[int, int] | None:
    """Intervalo [s, e) em minutos da página. Sem fim (ou fim inválido) vale 30 min,
    sem passar da meia-noite."""
    s = page_minute(start_time)
    if s is None:
        return None
    e = page_minute(end_time, as_end=True) if end_time else None
    if e is None or e <= s:
        e = s + MIN_PER_LINE
    return s, min(e, PAGE_MINUTES)


def line_limit(mpl: int) -> int:
    """Até esta duração (min) é tarefa de linha; mais que isso, bloco. Com 3 ou 4 linhas por
    hora a linha é menor que a meia hora de uma tarefa sem fim: ela continua sendo de linha
    (ocupa só a linha do início), senão toda tarefa viraria bloco."""
    return max(mpl, MIN_PER_LINE)


def is_block(start_time: str | None, end_time: str | None, mpl: int = MIN_PER_LINE) -> bool:
    sp = span(start_time, end_time)
    return sp is not None and sp[1] - sp[0] > line_limit(mpl)


def time_range_label(start_time: str, end_time: str | None, mpl: int = MIN_PER_LINE) -> str:
    """'13:00–14:30' para blocos; só o início para o resto."""
    sp = span(start_time, end_time)
    if sp and sp[1] - sp[0] > line_limit(mpl):
        return f"{clock(sp[0])}–{clock(sp[1])}"
    return start_time or ""


def lines_per_hour(choice: int = 0) -> int:
    """De 1 a 4 (uma linha a cada 60, 30, 20 ou 15 min); qualquer outra coisa vale 2.
    Desde a 1.1.0 a altura da linha vem do tamanho da letra e a pauta rola quando não
    cabe na folha: o antigo "automático" (1 por hora em tela pequena) virou 2."""
    return choice if choice in (1, 2, 3, 4) else 2


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def layout_day(items: list[dict], split=(), open_line: int = -1,
               max_columns: int = MAX_COLUMNS, view: tuple[int, int] = DEFAULT_VIEW,
               mpl: int = MIN_PER_LINE) -> tuple[list[dict], list[dict]]:
    """items: dicts com id, start_time, end_time, title, important, done, created_at.
    split: ids de blocos "abertos" pelo usuário (o "+" ao lado do bloco): sozinhos,
    vão para a 2ª de 2 colunas, para liberar a 1ª nas linhas que cobrem.
    open_line: linha aberta pelo "+" na frente da tarefa: ganha uma coluna vazia a
    mais (depois das tarefas dela), que conta como uma tarefa para dividir o espaço.
    view: faixa visível [início, fim) em minutos da página; mpl: minutos por linha.

    Ordem das colunas: as tarefas de linha, da mais cedo para a mais tarde (empate:
    a criada antes); os blocos não entram nessa ordem: vêm depois, cada um na
    primeira coluna livre.

    Tudo o que se cruza no horário divide o espaço em colunas iguais, até
    MAX_COLUMNS (a tarefa de linha ocupa a linha inteira). As tarefas de linha
    escolhem coluna primeiro (ficam à esquerda); depois os blocos, na primeira
    coluna livre. Além do limite, a sobra vira "+N" na última coluna.

    Devolve (lines, blocks):
    - lines: um dict por linha da faixa {entries, ncols, freeCol, covered, canAdd}.
      entries são as tarefas que começam na linha: {item, col, start, end, timeLabel,
      extra, off}; start/end já cortados à faixa (off = o horário real é outro).
      freeCol é a coluna onde cabe escrever uma tarefa nova (-1 se nenhuma);
      covered = nada visível começa ali e não sobra coluna; canAdd = a linha tem
      tarefa, não tem coluna livre e ainda cabe mais uma (o "+" aparece).
    - blocks: dicts {item, start, end, timeLabel, column, ncols, extra, off}.
    """
    v0, v1 = view
    count = max(1, (v1 - v0) // mpl)
    limit = line_limit(mpl)

    def line_span(i: int) -> tuple[int, int]:
        return v0 + i * mpl, v0 + (i + 1) * mpl

    line_items: list[dict] = []
    blocks: list[dict] = []

    def order(it):
        return (span(it["start_time"], it.get("end_time"))[0], it.get("created_at") or "")

    timed = [it for it in items if span(it.get("start_time"), it.get("end_time"))]
    for it in sorted(timed, key=order):
        s, e = span(it["start_time"], it.get("end_time"))
        label = f"{clock(s)}–{clock(e)}" if e - s > limit else clock(s)
        cs, ce = max(s, v0), min(e, v1)
        off = s < v0 or e > v1
        if ce - cs > limit:
            blocks.append({"item": it, "start": cs, "end": ce, "timeLabel": label, "off": off,
                           "column": 0, "ncols": 1, "extra": 0, "hidden": False})
            continue
        if ce <= cs:                       # inteira fora da faixa: 1ª ou última linha
            ln = 0 if e <= v0 else count - 1
            cs, ce = line_span(ln)
        else:
            ln = min(count - 1, (cs - v0) // mpl)
        line_items.append({"item": it, "line": ln, "iv": line_span(ln), "start": cs, "end": ce,
                           "timeLabel": label, "off": off, "column": 0, "ncols": 1, "extra": 0,
                           "hidden": False})
    for b in blocks:
        b["iv"] = (b["start"], b["end"])
    if 0 <= open_line < count:
        # depois das tarefas da própria linha, antes das linhas seguintes
        k = next((k for k, x in enumerate(line_items) if x["line"] > open_line), len(line_items))
        line_items.insert(k, {"item": None, "line": open_line, "iv": line_span(open_line),
                              "column": 0, "ncols": 1, "extra": 0, "hidden": False})

    # grupos de coisas que se cruzam (transitivo)
    allx = line_items + blocks                 # ordem de escolha: linhas antes dos blocos
    parent = list(range(len(allx)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a in range(len(allx)):
        for b in range(a + 1, len(allx)):
            if _overlaps(allx[a]["iv"], allx[b]["iv"]):
                parent[find(a)] = find(b)
    groups: dict[int, list[dict]] = {}
    for k, x in enumerate(allx):
        groups.setdefault(find(k), []).append(x)

    for members in groups.values():
        cols: list[list[dict]] = []
        for x in members:
            c = next((c for c, placed in enumerate(cols)
                      if not any(_overlaps(x["iv"], o["iv"]) for o in placed)), len(cols))
            if c >= max_columns:
                x["hidden"] = True
                if x["item"] is None:              # a coluna vazia não cabe: só some
                    continue
                host = next((o for o in reversed(cols[max_columns - 1])
                            if _overlaps(x["iv"], o["iv"]) and o["item"] is not None), None)
                if host is not None:
                    host["extra"] += 1
                continue
            if c == len(cols):
                cols.append([])
            cols[c].append(x)
            x["column"] = c
        for x in members:
            x["ncols"] = len(cols)
        if len(members) == 1 and members[0] in blocks and members[0]["item"]["id"] in split:
            members[0]["column"], members[0]["ncols"] = 1, 2    # aberto pelo "+"

    phantom = next((x for x in line_items if x["item"] is None and not x["hidden"]), None)
    vis_lines = [x for x in line_items if not x["hidden"] and x["item"] is not None]
    vis_blocks = [b for b in blocks if not b["hidden"]]
    lines = []
    for i in range(count):
        iv = line_span(i)
        mine = sorted((x for x in vis_lines if x["line"] == i), key=lambda x: x["column"])
        crossing = [b for b in vis_blocks if _overlaps(iv, b["iv"])]
        touching = mine + crossing
        n = max((x["ncols"] for x in touching), default=1)
        used = {x["column"] for x in touching}
        if phantom is not None and phantom["line"] == i:
            n = max(n, phantom["ncols"])
            free = phantom["column"]
        else:
            free = next((c for c in range(n) if c not in used), -1)
        lines.append({
            "entries": [{"item": x["item"], "col": x["column"], "start": x["start"], "end": x["end"],
                         "timeLabel": x["timeLabel"], "extra": x["extra"], "off": x["off"]}
                        for x in mine],
            "ncols": n, "freeCol": free, "covered": not mine and free < 0,
            "canAdd": bool(mine) and free < 0 and n < max_columns,
        })
    out_blocks = [{k: b[k] for k in ("item", "start", "end", "timeLabel", "column", "ncols", "extra",
                                     "off")}
                  for b in vis_blocks]
    return lines, out_blocks


# ---- atalho digitado: "13:00-14:30 Reunião", "7:15 Remédio", "13-14 Almoço"

_T = r"(\d{1,2})(?::(\d{2})|h(\d{2})?)?"
_PREFIX = re.compile(r"^\s*" + _T + r"(?:\s*[-–—]\s*" + _T + r")?\s+(\S.*)$", re.IGNORECASE)


def _hhmm(h: str, m1: str | None, m2: str | None) -> str | None:
    hh, mm = int(h), int(m1 or m2 or 0)
    if (hh, mm) == (24, 0):
        return "00:00"                 # só faz sentido como fim: a meia-noite do fim do dia
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"


def parse_time_prefix(text: str) -> tuple[str, str | None, str] | None:
    """Lê um horário no começo do texto. Devolve (início, fim ou None, resto).

    Para não confundir com quantidades ("2 pães"), um horário sozinho precisa
    de ':' ou 'h' ("7:15", "7h", "7h30"); com intervalo, números soltos valem
    ("13-14"). O fim pode ser a meia-noite ("23-24", "23:00-00:00"); fim antes do
    início (passando da meia-noite) não é lido como horário."""
    m = _PREFIX.match(text or "")
    if not m:
        return None
    h1, a1, b1, h2, a2, b2, rest = m.groups()
    marked = bool(a1 or b1 or re.match(r"^\s*\d{1,2}(:|h)", text, re.IGNORECASE))
    if h2 is None and not marked:
        return None
    if int(h1) == 24:
        return None
    start = _hhmm(h1, a1, b1)
    if start is None or page_minute(start) is None:
        return None
    end = None
    if h2 is not None:
        end = _hhmm(h2, a2, b2)
        if end is None:
            return None
        s, e = page_minute(start), page_minute(end, as_end=True)
        if e is None or e <= s:
            return None
    return start, end, rest.strip()
