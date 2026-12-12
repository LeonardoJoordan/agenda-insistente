"""Frase do dia: uma por data, determinística, a partir de data/frases.json.

A escolha anda pela lista com um passo grande e primo com o total, então dias
seguidos caem em frases distantes (o arquivo é agrupado por tema) e todas as
frases aparecem antes de qualquer repetição: com N frases, o ciclo é de N dias.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

EPOCH = date(2026, 1, 1)
STRIDE = 7919          # primo; ajustado se não for coprimo com o total


class DailyQuotes:
    def __init__(self, path: str | Path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self._items: list[str] = [s for s in data.get("frases", []) if s.strip()]
        except (OSError, ValueError):
            self._items = []          # sem arquivo, sem frase; o app segue
        n = len(self._items)
        self._stride = STRIDE
        while n and math.gcd(self._stride, n) != 1:
            self._stride += 1

    def __len__(self) -> int:
        return len(self._items)

    def for_date(self, d: date) -> str:
        n = len(self._items)
        if not n:
            return ""
        return self._items[((d - EPOCH).days * self._stride) % n]
