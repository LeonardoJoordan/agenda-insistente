"""Tokens visuais centralizados (cores, fontes, traço, sombra, layout).

Um tema é um JSON em theme/. O Python usa Theme para pintar os itens
do paperkit; o QML recebe `theme` (um mapa simples) como propriedade de contexto.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase

_current: "Theme | None" = None


def current_theme() -> "Theme":
    if _current is None:
        raise RuntimeError("Tema não carregado")
    return _current


class Theme:
    def __init__(self, data: dict, fonts: dict[str, str]):
        self.data = data
        self.seed = int(data.get("seed", 1))
        self.fonts = fonts
        self._colors = {k: QColor(v) for k, v in data["palette"].items()}

    def color(self, key: str, alpha: float | None = None) -> QColor:
        c = QColor(self._colors.get(key) or self._colors["ink"])
        if alpha is not None:
            c.setAlphaF(alpha)
        return c

    def stroke(self, key: str, default: float) -> float:
        return float(self.data.get("stroke", {}).get(key, default))

    def section(self, name: str) -> dict:
        return self.data.get(name, {})

    def base_font_size(self) -> int:
        return int(self.section("type").get("baseSize", 14))

    def to_qml(self, font_size: float | None = None) -> dict:
        """Mapa do tema para o QML. font_size (preferência "tamanho da letra") reescala
        os tokens de type.scaled, que foram desenhados para type.baseSize: letra, ícones
        e altura mínima da linha crescem juntos. Inteiros continuam inteiros
        (font.pixelSize é int)."""
        out = {
            "name": self.data.get("name", ""),
            "palette": dict(self.data["palette"]),
            "fonts": dict(self.fonts),
            "layout": dict(self.data.get("layout", {})),
            "markerChoices": list(self.data.get("marker", {}).get("choices", [])),
            "block": dict(self.data.get("block", {})),
            "zoom": dict(self.data.get("zoom", {})),
            "pending": dict(self.data.get("pending", {})),
            "calendar": dict(self.data.get("calendar", {})),
            "repeat": dict(self.data.get("repeat", {})),
            "scope": dict(self.data.get("scope", {})),
            "card": dict(self.data.get("card", {})),
            "select": dict(self.data.get("select", {})),
            "drag": dict(self.data.get("drag", {})),
            "google": dict(self.data.get("google", {})),
            "sticker": dict(self.data.get("sticker", {})),
            "folder": dict(self.data.get("folder", {})),
            "stamp": dict(self.data.get("stamp", {})),
            "erase": dict(self.data.get("erase", {})),
            "nudge": dict(self.data.get("nudge", {})),
            "never": dict(self.data.get("never", {})),
            "postit": dict(self.data.get("postit", {})),
            "scrub": dict(self.data.get("scrub", {})),
            "cardShadow": dict(self.data.get("cardShadow", self.section("tip").get("shadow", {}))),
            "now": dict(self.data.get("now", {})),
            "tip": dict(self.data.get("tip", {})),
        }
        factor = float(font_size) / self.base_font_size() if font_size else 1.0
        if factor != 1.0:
            for section, keys in self.section("type").get("scaled", {}).items():
                values = out.get(section)
                if values is None:
                    continue
                for key in keys:
                    v = values.get(key)
                    if isinstance(v, bool) or not isinstance(v, (int, float)):
                        continue
                    values[key] = round(v * factor) if isinstance(v, int) else round(v * factor, 2)
        return out


def _load_font_files(fonts_dir: Path) -> None:
    if not fonts_dir.is_dir():
        return
    for f in sorted(fonts_dir.iterdir()):
        if f.suffix.lower() in (".ttf", ".otf"):
            QFontDatabase.addApplicationFont(str(f))


def _resolve(candidates: list[str]) -> str:
    available = {f.lower(): f for f in QFontDatabase.families()}
    for name in candidates:
        if name.lower() in available:
            return available[name.lower()]
    return candidates[-1] if candidates else "Sans"


def load_theme(path: Path, fonts_dir: Path) -> Theme:
    global _current
    data = json.loads(path.read_text(encoding="utf-8"))
    _load_font_files(fonts_dir)
    fonts = {role: _resolve(names) for role, names in data.get("fonts", {}).items()}
    _current = Theme(data, fonts)
    return _current
