"""Cutucadas: o que a agenda diz quando aparece "do nada" (data/cutucadas.json),
e as birras do post-it "Ei! Espera aí." (data/birras.json).

Quem decide quando é agenda/reminders.py. Aqui só a escolha da frase: um contador
(guardado nas preferências, para não recomeçar a cada abertura) anda pela lista com um
passo primo com o total, então todas aparecem antes de qualquer repetição e duas
seguidas caem longe uma da outra.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QObject, Slot

STRIDE = 17


class Nudges:
    def __init__(self, path: str | Path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self._items: list[str] = [s.strip() for s in data.get("cutucadas", []) if s.strip()]
        except (OSError, ValueError):
            self._items = []          # sem arquivo, sem cutucada; o app segue
        n = len(self._items)
        self._stride = STRIDE
        while n > 1 and math.gcd(self._stride, n) != 1:
            self._stride += 1

    def __len__(self) -> int:
        return len(self._items)

    def pick(self, n: int) -> str:
        """A n-ésima cutucada (n = quantas já apareceram)."""
        if not self._items:
            return ""
        return self._items[(n * self._stride) % len(self._items)]


# ---- birras: o post-it "Ei! Espera aí." (qml/NeverAsk.qml) --------------------

SULK_COUNT_KEY = "never/count"


class Sulks(QObject):
    """Objeto `sulks` do QML: a próxima birra (data/birras.json), revezando como as
    cutucadas. As que sugerem desinstalar só entram quando dá para desinstalar."""

    def __init__(self, path: str | Path, store=None, parent=None):
        super().__init__(parent)
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            items = data.get("birras", [])
        except (OSError, ValueError):
            items = []
        self._items = [{"title": str(b.get("titulo", "")).strip(), "text": str(b.get("texto", "")).strip(),
                        "uninstall": bool(b.get("desinstalar"))}
                       for b in items if isinstance(b, dict) and str(b.get("texto", "")).strip()]
        self._store = store
        self._count = int(store.value(SULK_COUNT_KEY, 0) or 0) if store is not None else 0

    def __len__(self) -> int:
        return len(self._items)

    def pick(self, n: int, with_uninstall: bool) -> dict:
        pool = [b for b in self._items if with_uninstall or not b["uninstall"]]
        if not pool:
            return {"title": "Ei! Espera aí.", "text": "Tem certeza?", "uninstall": False}
        stride = STRIDE
        while len(pool) > 1 and math.gcd(stride, len(pool)) != 1:
            stride += 1
        return dict(pool[(n * stride) % len(pool)])

    @Slot(bool, result="QVariant")
    def next(self, with_uninstall: bool) -> dict:
        b = self.pick(self._count, with_uninstall)
        self._count += 1
        if self._store is not None:
            self._store.setValue(SULK_COUNT_KEY, self._count)
        return b
