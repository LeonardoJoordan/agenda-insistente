"""Geometria "desenhada à mão", determinística.

Regras que garantem estabilidade visual:
- Nada de random() durante a pintura: toda irregularidade vem de seed_of(chave).
- O ruído é função do comprimento de arco em unidades lógicas, não do índice
  do vértice: se uma linha cresce, o trecho que já existia não muda.
"""
from __future__ import annotations

import math
import zlib
from functools import lru_cache

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath

M64 = (1 << 64) - 1
Point = tuple[float, float]


def seed_of(*parts) -> int:
    return zlib.crc32("\x1f".join(str(p) for p in parts).encode("utf-8"))


@lru_cache(maxsize=1 << 16)  # o ruído consulta o mesmo ponto da grade várias vezes
def hash01(seed: int, i: int) -> float:
    x = (seed * 0x9E3779B97F4A7C15 + i * 0xD1B54A32D192ED03 + 0x632BE59BD9B4E019) & M64
    x ^= x >> 30
    x = (x * 0xBF58476D1CE4E5B9) & M64
    x ^= x >> 27
    x = (x * 0x94D049BB133111EB) & M64
    x ^= x >> 31
    return x / M64


def noise1(seed: int, x: float) -> float:
    """Value noise 1D suave em [-1, 1]."""
    i = math.floor(x)
    f = x - i
    a = hash01(seed, i) * 2 - 1
    b = hash01(seed, i + 1) * 2 - 1
    u = f * f * (3 - 2 * f)
    return a + (b - a) * u


def fbm1(seed: int, x: float) -> float:
    return 0.72 * noise1(seed, x) + 0.28 * noise1(seed ^ 0x5BD1E995, x * 2.7 + 11.3)


class Rng:
    """Sequência determinística a partir de uma semente."""

    def __init__(self, seed: int):
        self._seed = seed
        self._n = 0

    def uniform(self, a: float, b: float) -> float:
        self._n += 1
        return a + (b - a) * hash01(self._seed, self._n)


def wobble_line(x0, y0, x1, y1, seed, amp, wavelength=70.0, step=5.0, bow=0.0) -> list[Point]:
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return [(x0, y0), (x1, y1)]
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    n = max(2, int(math.ceil(length / step)))
    pts = []
    for k in range(n + 1):
        s = length * k / n
        t = s / length
        off = amp * fbm1(seed, s / wavelength) + bow * 4 * t * (1 - t)
        pts.append((x0 + ux * s + nx * off, y0 + uy * s + ny * off))
    return pts


def ink_path(pts: list[Point], width: float, seed: int, taper: float = 6.0,
             min_ratio: float = 0.45, var: float = 0.18) -> QPainterPath:
    """Contorno preenchível de um traço com largura variável (ponta fina, 'pressão')."""
    path = QPainterPath()
    n = len(pts)
    if n < 2:
        return path
    cum = [0.0]
    for i in range(1, n):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]
    if total < 1e-6:
        return path
    tl = min(taper, total * 0.45) if taper > 0 else 0.0
    left, right = [], []
    for i in range(n):
        if i == 0:
            ax, ay = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            ax, ay = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            ax, ay = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        al = math.hypot(ax, ay) or 1.0
        nx, ny = -ay / al, ax / al
        if tl > 0:
            e = min(1.0, min(cum[i], total - cum[i]) / tl)
            e = e * e * (3 - 2 * e)
        else:
            e = 1.0
        w = width * (min_ratio + (1 - min_ratio) * e) * (1 + var * noise1(seed, cum[i] / 16.0))
        hw = w / 2
        left.append(QPointF(pts[i][0] + nx * hw, pts[i][1] + ny * hw))
        right.append(QPointF(pts[i][0] - nx * hw, pts[i][1] - ny * hw))
    path.moveTo(left[0])
    for p in left[1:]:
        path.lineTo(p)
    for p in reversed(right):
        path.lineTo(p)
    path.closeSubpath()
    path.setFillRule(Qt.WindingFill)
    return path


def rough_rect(x, y, w, h, seed, amp=0.45, overshoot=1.6, jitter=0.6, wavelength=14.0,
               step=1.5) -> list[list[Point]]:
    """Quatro traços independentes, com leve sobra nos cantos, como um quadrado feito à mão.

    step: distância entre os pontos do traço. Ondas longas aceitam passo maior sem
    diferença visível (o ruído é função do comprimento, não do ponto)."""
    rng = Rng(seed)
    corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    strokes = []
    for k in range(4):
        ax, ay = corners[k]
        bx, by = corners[(k + 1) % 4]
        ax += rng.uniform(-jitter, jitter)
        ay += rng.uniform(-jitter, jitter)
        bx += rng.uniform(-jitter, jitter)
        by += rng.uniform(-jitter, jitter)
        L = math.hypot(bx - ax, by - ay) or 1.0
        ux, uy = (bx - ax) / L, (by - ay) / L
        o0, o1 = rng.uniform(0, overshoot), rng.uniform(0, overshoot)
        strokes.append(wobble_line(ax - ux * o0, ay - uy * o0, bx + ux * o1, by + uy * o1,
                                   seed + 17 * (k + 1), amp, wavelength, step=step))
    return strokes


def sheet_outline(x, y, w, h, seed, amp, fold=0.0, wavelength=90.0) -> QPainterPath:
    """Contorno de folha quase reto, com irregularidade sutil e canto dobrado opcional."""
    r, b = x + w, y + h
    edges = [wobble_line(x, y, r, y, seed + 1, amp, wavelength, step=8),
             wobble_line(r, y, r, b - fold, seed + 2, amp, wavelength, step=8)]
    if fold > 0:
        edges.append(wobble_line(r, b - fold, r - fold, b, seed + 3, amp * 0.5, wavelength, step=6))
    edges.append(wobble_line(r - fold, b, x, b, seed + 4, amp, wavelength, step=8))
    edges.append(wobble_line(x, b, x, y, seed + 5, amp, wavelength, step=8))
    path = QPainterPath(QPointF(*edges[0][0]))
    for e in edges:
        for p in e[1:]:
            path.lineTo(QPointF(*p))
    path.closeSubpath()
    return path


def hand_ellipse(cx, cy, rx, ry, seed, overlap=0.5, wob=0.05, steps=80) -> list[Point]:
    """Círculo feito à mão: não fecha exatamente, as pontas se cruzam."""
    rng = Rng(seed)
    a0 = rng.uniform(-2.6, -1.9)
    tilt = rng.uniform(-0.14, 0.06)
    total = 2 * math.pi + overlap
    ct, st = math.cos(tilt), math.sin(tilt)
    pts = []
    for k in range(steps + 1):
        t = k / steps
        a = a0 + total * t
        grow = 1 + 0.08 * (t - 0.5)
        rr = 1 + wob * fbm1(seed, a * 1.3)
        ex, ey = rx * rr * grow * math.cos(a), ry * rr * grow * math.sin(a)
        pts.append((cx + ex * ct - ey * st, cy + ex * st + ey * ct))
    return pts
