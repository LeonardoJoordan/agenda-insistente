"""Componentes visuais do "paper kit", registrados no QML como `import PaperKit`.

Cada item pinta em coordenadas lógicas; a textura é gerada em tamanho × escala
de renderização (que só muda quando o redimensionamento termina), então nada é
repintado enquanto a janela está parada.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PySide6.QtCore import Property, QObject, QPointF, QRectF, QSize, Qt, Signal, Slot
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient, QSyntaxHighlighter, QTextCharFormat, QTransform)
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickPaintedItem, QQuickTextDocument

from ..links import find_links
from .ink import (Rng, fbm1, hand_ellipse, noise1, ink_path, rough_rect, seed_of, sheet_outline,
                  wobble_line)
from .theme import current_theme

QML_IMPORT_NAME = "PaperKit"
QML_IMPORT_MAJOR_VERSION = 1

PAD = 4.0  # folga interna dos itens de linhas, para o traço não ser cortado

_render_ctx = None


def set_render_context(ctx) -> None:
    """ctx precisa ter `renderScale` e o sinal `renderScaleChanged`."""
    global _render_ctx
    _render_ctx = ctx


def _prop(attr: str, signal: str, default):
    def getter(self):
        return getattr(self, attr, default)

    def setter(self, value):
        if getattr(self, attr, default) != value:
            setattr(self, attr, value)
            getattr(self, signal).emit()
            self.update()

    return {"fget": getter, "fset": setter}


class InkItem(QQuickPaintedItem):
    seedKeyChanged = Signal()
    toneChanged = Signal()
    veilChanged = Signal()
    DEFAULT_TONE = "ink"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAntialiasing(True)
        self._tone = self.DEFAULT_TONE
        self._stale = False
        self.visibleChanged.connect(self._repaint_if_stale)
        self.widthChanged.connect(self._sync_texture)
        self.heightChanged.connect(self._sync_texture)
        if _render_ctx is not None:
            _render_ctx.renderScaleChanged.connect(self._sync_texture)

    seedKey = Property(str, **_prop("_seed_key", "seedKeyChanged", ""), notify=seedKeyChanged)
    tone = Property(str, **_prop("_tone", "toneChanged", "ink"), notify=toneChanged)
    # "véu" (0–1): embranquece o que o item desenhou, sem mudar o contorno nem a
    # transparência (espiral e fitas, que ficam fora do véu das folhas)
    veil = Property(float, **_prop("_veil", "veilChanged", 0.0), notify=veilChanged)

    # @Slot: sem ele, o PySide procura o método no metaobjeto do objeto, e um item que
    # ganha propriedade no QML (`property real x: …` na declaração) vira um subtipo
    # "Classe_QML_N" em que o método não existe: a ligação fica muda (2026-12-12: a pasta
    # das preferências não ajustava a textura nem repintava ao aparecer).
    @Slot()
    def _sync_texture(self):
        try:
            s = _render_ctx.renderScale if _render_ctx is not None else 1.0
            w, h = self.width(), self.height()
            if w > 0 and h > 0:
                self.setTextureSize(QSize(max(1, math.ceil(w * s)), max(1, math.ceil(h * s))))
            self.update()
        except RuntimeError:
            pass  # item já destruído pelo QML

    @Slot()
    def _repaint_if_stale(self):
        if self._stale and self.isVisible():
            self._stale = False
            self.update()

    def seed(self, *extra) -> int:
        return seed_of(current_theme().seed, self.seedKey, *extra)

    def paint(self, painter: QPainter):
        if self.width() <= 0 or self.height() <= 0:
            return
        # O Qt pinta também itens com visible: false (ícones de hover, células
        # sem marca, post-its fechados): eram ~3/4 do tempo de pintura ao abrir.
        # Pintar só quando o item aparecer (visibleChanged chega também quando
        # é um ancestral que aparece).
        if not self.isVisible():
            self._stale = True
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        t = current_theme()
        self.draw(painter, t)
        if self.veil > 0:
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            painter.fillRect(QRectF(0, 0, self.width(), self.height()), veil_color(t, self.veil))

    def draw(self, p: QPainter, t):
        raise NotImplementedError


# ---------------------------------------------------------------- utilidades

def veil_color(t, amount: float) -> QColor:
    c = QColor(t.section("zoom").get("veilColor", "#FFFFFF"))
    c.setAlphaF(max(0.0, min(1.0, amount)))
    return c


_grain: QImage | None = None


def grain_image() -> QImage:
    """Grão fino e fibras do papel, em ladrilho reutilizável."""
    global _grain
    if _grain is None:
        rnd = random.Random(0xA9E7)
        n = 256
        raw = rnd.randbytes(n * n)
        fine = bytes(237 + (b * 19 >> 8) for b in raw)
        img = QImage(fine, n, n, n, QImage.Format_Grayscale8).copy()
        out = img.convertToFormat(QImage.Format_RGB32)
        qp = QPainter(out)
        qp.setRenderHint(QPainter.Antialiasing, True)
        # Variação da polpa em duas escalas. A margem repetida evita emendas
        # quando a interpolação busca o pixel vizinho na borda do ladrilho.
        qp.setRenderHint(QPainter.SmoothPixmapTransform, True)
        for size, opacity in ((16, 0.022), (64, 0.038)):
            noise = QImage(rnd.randbytes(size * size), size, size, size,
                           QImage.Format_Grayscale8).copy()
            tile = QImage(size + 2, size + 2, QImage.Format_RGB32)
            brush = QBrush(noise)
            brush.setTransform(QTransform.fromTranslate(1, 1))
            pad = QPainter(tile)
            pad.fillRect(tile.rect(), brush)
            pad.end()
            qp.setOpacity(opacity)
            qp.drawImage(QRectF(0, 0, n, n), tile, QRectF(1, 1, size, size))
        qp.setOpacity(1)
        for _ in range(420):  # fibras curtas, desenhadas com repetição nas bordas
            x, y = rnd.uniform(0, n), rnd.uniform(0, n)
            a = rnd.uniform(0, math.pi)
            ln = rnd.uniform(2, 10)
            v = rnd.choice((0, 0, 255))
            c = QColor(v, v, v, rnd.randint(7, 23))
            qp.setPen(QPen(c, rnd.uniform(0.4, 0.9)))
            dx, dy = ln * math.cos(a), ln * math.sin(a)
            # Só repetir a fibra se ela alcançar a borda do ladrilho.
            for ox in (-n, 0, n):
                if not -ln - 1 < x + ox < n + ln + 1:
                    continue
                for oy in (-n, 0, n):
                    if -ln - 1 < y + oy < n + ln + 1:
                        qp.drawLine(QPointF(x + ox, y + oy), QPointF(x + ox + dx, y + oy + dy))
        qp.end()
        _grain = out
    return _grain


def apply_grain(p: QPainter, clip: QPainterPath | None, rect: QRectF, t) -> None:
    opacity = float(t.section("grain").get("opacity", 0.5))
    if opacity <= 0:
        return
    p.save()
    if clip is not None:
        p.setClipPath(clip)
    p.setCompositionMode(QPainter.CompositionMode_Multiply)
    p.setOpacity(opacity)
    brush = QBrush(grain_image())
    m = p.worldTransform()
    sx = math.hypot(m.m11(), m.m12()) or 1.0
    brush.setTransform(QTransform.fromScale(1 / sx, 1 / sx))  # grão fixo em pixels físicos
    p.fillRect(rect, brush)
    p.restore()


@lru_cache(maxsize=8)
def _shadow_tile(rgba, dx, dy, spread, opacity, steps, fold):
    """Sombra pequena, em unidades lógicas, compartilhada entre tamanhos e escalas."""
    pad = math.ceil(spread + max(abs(dx), abs(dy))) + 1
    # Preservar o chanfro inteiro e um trecho reto em cada lado.
    inset = math.ceil(spread + fold) + 1
    side = 2 * inset + 1
    tile = QImage(side + 2 * pad, side + 2 * pad, QImage.Format_ARGB32_Premultiplied)
    tile.fill(Qt.transparent)
    path = QPainterPath(QPointF(pad, pad))
    end = pad + side
    path.lineTo(end, pad)
    path.lineTo(end, end - fold)
    if fold:
        path.lineTo(end - fold, end)
    path.lineTo(pad, end)
    path.closeSubpath()
    c = QColor.fromRgba(rgba)
    with QPainter(tile) as brush:
        brush.setRenderHint(QPainter.Antialiasing)
        for i in range(1, steps + 1):
            radius = i / steps
            sp = path.translated(dx * radius, dy * radius)
            # Manter a intensidade do tema original (16 camadas, peso 1/6).
            c.setAlphaF(min(1, opacity * (1.05 - radius) * 16 / (6 * steps)))
            brush.strokePath(sp, QPen(c, spread * 2 * radius,
                                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    return tile, pad, inset


def soft_shadow(p: QPainter, bounds: QRectF, fold: float, t, shadow=None) -> None:
    """Cantos em tamanho natural, laterais esticadas e centro sem pintura."""
    sh = shadow or t.section("shadow")
    dx, dy = float(sh.get("dx", 3)), float(sh.get("dy", 6))
    spread, opacity = float(sh.get("spread", 16)), float(sh.get("opacity", 0.3))
    if opacity <= 0:
        return
    if spread <= 0:
        path = sheet_outline(*bounds.getRect(), 0, 0, fold=fold)
        p.fillPath(path.translated(dx, dy), t.color("shadow", opacity))
        return
    steps = max(1, int(sh.get("steps", 16)))
    tile, pad, inset = _shadow_tile(t.color("shadow").rgba(), dx, dy, spread, opacity, steps, fold)
    # Uma margem menor em cartões pequenos evita sobrepor os cantos.
    d = min(inset, bounds.width() / 2, bounds.height() / 2)
    span = pad + d
    size = tile.width()
    src = (0, span, size - span, size)
    xs = (bounds.left() - pad, bounds.left() + d, bounds.right() - d, bounds.right() + pad)
    ys = (bounds.top() - pad, bounds.top() + d, bounds.bottom() - d, bounds.bottom() + pad)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    for i in range(3):
        for j in range(3):
            if i == j == 1:
                continue
            target = QRectF(xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j])
            source = QRectF(src[i], src[j], src[i + 1] - src[i], src[j + 1] - src[j])
            p.drawImage(target, tile, source)
    p.restore()


def fill_ink(p: QPainter, pts, width, seed, color, **kw) -> None:
    p.fillPath(ink_path(pts, width, seed, **kw), color)


# ---------------------------------------------------------------- folhas

@QmlElement
class PaperSheet(InkItem):
    """Folha de papel: sombra, folhas de trás, textura, contorno e canto dobrado."""
    bleedChanged = Signal()
    stackChanged = Signal()
    foldChanged = Signal()
    shadowChanged = Signal()

    bleed = Property(float, **_prop("_bleed", "bleedChanged", 24.0), notify=bleedChanged)
    stack = Property(int, **_prop("_stack", "stackChanged", 0), notify=stackChanged)
    fold = Property(float, **_prop("_fold", "foldChanged", 0.0), notify=foldChanged)
    shadow = Property("QVariantMap", **_prop("_shadow", "shadowChanged", {}), notify=shadowChanged)

    def paths(self, t):
        """Contorno da folha e das folhas de trás (o véu usa a mesma geometria)."""
        b = self.bleed
        x, y, w, h = b, b, self.width() - 2 * b, self.height() - 2 * b
        if w <= 0 or h <= 0:
            return None
        amp = t.stroke("edgeRoughness", 0.6)
        main = sheet_outline(x, y, w, h, self.seed("edge"), amp, fold=self.fold)
        backs = []
        paper = t.section("paper")
        step_x = float(paper.get("stackDx", 3.2))
        step_y = float(paper.get("stackDy", 2.8))
        rng = Rng(self.seed("stack"))
        for k in range(self.stack, 0, -1):
            dx = step_x * k + rng.uniform(-0.6, 0.6)
            dy = step_y * k + rng.uniform(-0.4, 0.8)
            backs.append(QRectF(x + dx, y + dy, w, h))
        return (x, y, w, h), main, backs

    def draw(self, p, t):
        geo = self.paths(t)
        if geo is None:
            return
        (x, y, w, h), main, backs = geo

        bounds = QRectF(x, y, w, h)
        for rect in backs:
            bounds = bounds.united(rect)
        soft_shadow(p, bounds, self.fold, t, self.shadow)

        edge_w = t.stroke("sheet", 1.1)
        paper = t.section("paper")
        depth = float(paper.get("stackBand", 4))
        for k, rect in enumerate(backs):
            # Só as bordas direita e inferior ficam expostas. Pintar os filetes
            # juntos em faixas estreitas evita contornar a folha inteira.
            drift = float(paper.get("stackDrift", 0.6)) * (-1 if k % 2 else 1)
            right, base = rect.right(), rect.bottom()
            side = QLinearGradient(right, rect.top(), right - depth, rect.top() + drift * depth / h)
            bottom = QLinearGradient(rect.left(), base, rect.left() - drift * depth / w, base - depth)
            for gradient in (side, bottom):
                gradient.setColorAt(0, t.color("inkMuted"))
                gradient.setColorAt(.24, t.color("paper"))
                gradient.setColorAt(.52, t.color("inkFaint"))
                gradient.setColorAt(.76, t.color("paperBack"))
            p.fillRect(QRectF(x + w - depth, rect.top(), right - x - w + depth, rect.height()), side)
            # Emendar os dois gradientes na diagonal do canto.
            band_top = y + h - depth
            band = QPainterPath(rect.bottomLeft())
            band.lineTo(rect.left(), band_top)
            band.lineTo(right - (base - band_top), band_top)
            band.lineTo(rect.bottomRight())
            p.fillPath(band, bottom)

        grad = QLinearGradient(x, y, x + w, y + h)
        grad.setColorAt(0.0, t.color("paper").lighter(101))
        grad.setColorAt(0.42, t.color("paper"))
        grad.setColorAt(0.9, t.color("paperShade"))
        grad.setColorAt(1.0, t.color("paperShade").darker(104))
        p.save()
        p.setClipPath(main)
        surface = main.boundingRect()
        p.fillRect(surface, grad)
        apply_grain(p, None, surface, t)
        if backs:
            # Leve curvatura na margem presa pela espiral.
            gutter_w = float(paper.get("gutterWidth", 54))
            gutter = QLinearGradient(x, y, x + gutter_w, y)
            gutter.setColorAt(0, t.color("shadow", 0.24))
            gutter.setColorAt(0.04, t.color("shadow", 0.09))
            gutter.setColorAt(0.17, t.color("shadow", 0.03))
            gutter.setColorAt(0.38, t.color("shadow", 0.085))
            gutter.setColorAt(0.72, t.color("paper", 0.25))
            gutter.setColorAt(1, t.color("shadow", 0))
            p.fillRect(QRectF(surface.left(), surface.top(), gutter_w, surface.height()), gutter)
        # A superfície recebe luz pela esquerda e escurece junto ao corte.
        shade_w = float(paper.get("edgeWidth", 26))
        edge = QLinearGradient(x + w - shade_w, y, x + w, y)
        edge.setColorAt(0, t.color("shadow", 0))
        edge.setColorAt(.85, t.color("shadow", .035))
        edge.setColorAt(1, t.color("shadow", .11))
        p.fillRect(QRectF(surface.right() - shade_w, surface.top(), shade_w, surface.height()), edge)
        p.restore()
        p.strokePath(main, QPen(t.color("inkMuted", 0.85), edge_w))

        if self.fold > 0:
            f, r, btm = self.fold, x + w, y + h
            flap = QPainterPath(QPointF(r, btm - f))
            flap.quadTo(r - f * .6, btm - f * .89, r - f * .97, btm - f * .97)
            flap.quadTo(r - f * .9, btm - f * .55, r - f, btm)
            flap.closeSubpath()
            for offset in range(1, 7):
                p.fillPath(flap.translated(-offset, -offset * .7), t.color("shadow", 0.055))
            curl = QLinearGradient(r - f, btm - f, r - f / 2, btm - f / 2)
            curl.setColorAt(0, t.color("paperBack").darker(124))
            curl.setColorAt(0.65, t.color("paper").lighter(110))
            curl.setColorAt(1, t.color("paperBack").darker(115))
            p.fillPath(flap, curl)
            apply_grain(p, flap, flap.boundingRect(), t)
            p.strokePath(flap, QPen(t.color("inkMuted", 0.8), edge_w))


@QmlElement
class SheetVeil(PaperSheet):
    """Véu branco no formato exato de uma folha (mesmos bleed, stack, fold e
    seedKey da PaperSheet), por cima do conteúdo dela: "esmaece" a folha sem
    deixá-la transparente. A intensidade vem do tema (zoom.veilOpacity); para
    animar, use a opacidade do item."""

    def draw(self, p, t):
        geo = self.paths(t)
        if geo is None:
            return
        _, main, backs = geo
        sil = QPainterPath(main)
        sil.setFillRule(Qt.WindingFill)
        for rect in backs:
            sil.addRect(rect)
        p.fillPath(sil, veil_color(t, float(t.section("zoom").get("veilOpacity", 0.5))))


class VeiledDecoration(InkItem):
    """Guarda só a última pintura da peça, antes de InkItem aplicar o véu."""
    _image_key = None

    def draw_cached(self, p, t, *geometry):
        # O QQuickPaintedItem inclui na escala tanto o zoom como o DPI da tela.
        transform = p.deviceTransform()
        w, h = self.width(), self.height()
        pw = max(1, round(w * math.hypot(transform.m11(), transform.m12())))
        ph = max(1, round(h * math.hypot(transform.m21(), transform.m22())))
        key = (t, self.seedKey, w, h, pw, ph, geometry)
        if key != self._image_key:
            image = QImage(pw, ph, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            with QPainter(image) as painter:
                painter.scale(pw / w, ph / h)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                self.draw_base(painter, t)
            self._image = image
            self._image_key = key
        p.drawImage(QRectF(0, 0, w, h), self._image)


@QmlElement
class SpiralBinding(VeiledDecoration):
    """Espiral: furos no papel e anéis que passam da borda esquerda."""
    ringPitchChanged = Signal()
    edgeXChanged = Signal()
    holeXChanged = Signal()

    ringPitch = Property(float, **_prop("_ring_pitch", "ringPitchChanged", 36.0), notify=ringPitchChanged)
    edgeX = Property(float, **_prop("_edge_x", "edgeXChanged", 40.0), notify=edgeXChanged)
    holeX = Property(float, **_prop("_hole_x", "holeXChanged", 58.0), notify=holeXChanged)

    @staticmethod
    def _slot(p, t, hx, y, view, width, height):
        """Recorte da folha e degraus das folhas visíveis dentro dele."""
        slot = QPainterPath()
        slot.addRoundedRect(QRectF(hx - width / 2, y - height / 2, width, height), 0.85, 0.85)
        p.strokePath(slot.translated(0, 0.5), QPen(t.color("paper").lighter(112), 2))
        p.strokePath(slot, QPen(t.color("inkMuted", 0.68), 1.1))
        p.fillPath(slot, t.color("hole").darker(150))
        p.save()
        p.setClipPath(slot)
        # A borda visível do bloco de papel muda de lado com a perspectiva.
        for dx, shade in ((3.8, 168), (2.8, 115), (1.2, 140)):
            edge = slot.translated(dx, -view * dx * 0.65)
            p.fillPath(slot.subtracted(edge), t.color("paperBack").darker(shade))
        shade = QLinearGradient(hx, y - height / 2, hx, y + height / 2)
        shade.setColorAt(0, t.color("shadow", 0.55))
        shade.setColorAt(.55, t.color("shadow", 0.04))
        shade.setColorAt(1, t.color("paperBack", 0.14))
        p.fillPath(slot, shade)
        p.restore()

    @staticmethod
    def _wire(out, ex, hx, view):
        """Perfil projetado de uma volta, com origem na altura do furo.

        No meio do caderno vemos o arame de perfil. Nas extremidades a
        frente e o retorno se afastam em sentidos opostos. A tangente comum
        na curva externa mantém as duas partes unidas ao inverter o arco.
        """
        bend = QPointF(out, -1.6 * view)
        back = QPainterPath(bend)
        back.cubicTo(out, -7 * view, ex - 20, -12 * view, ex + 2, -13 * view)
        front = QPainterPath(bend)
        front.cubicTo(out, 6 * view, hx - 17, 10 * view, hx + 3.3, 0)
        return back, front

    def draw(self, p, t):
        self.draw_cached(p, t, self.ringPitch, self.edgeX, self.holeX)

    def draw_base(self, p, t):
        cfg = t.section("binding")
        gap = float(cfg.get("wireSpacing", 7.7)) / 2
        slot_w = float(cfg.get("slotWidth", 10.4))
        slot_h = float(cfg.get("slotHeight", 14))
        pitch = max(12.0, self.ringPitch)
        hx, ex = self.holeX, self.edgeX
        n = int((self.height() - pitch * 0.5) // pitch) + 1
        top = (self.height() - (n - 1) * pitch) / 2
        dark, light = t.color("spiral"), t.color("spiralLight")

        def metal(width, stops):
            gradient = QLinearGradient(7, 0, hx + 4, 0)
            for pos, color in stops:
                gradient.setColorAt(pos, color)
            return QPen(QBrush(gradient), width, Qt.SolidLine, Qt.RoundCap)

        rim = QPen(dark.darker(145), t.stroke("wire", 3.5), Qt.SolidLine, Qt.RoundCap)
        body = metal(t.stroke("wireBody", 2.65), [(0, dark.lighter(165)), (.18, light), (.37, light.darker(128)),
                            (.6, light), (.85, light.darker(119)), (1, dark)])
        glint = metal(t.stroke("wireGlint", 1.0), [(0, dark.lighter(190)), (.13, light.lighter(128)), (.34, light),
                           (.58, light.lighter(133)), (.7, light.lighter(115)), (1, dark.lighter(180))])
        back_rim = QPen(dark.darker(135), t.stroke("wireBack", 3.05), Qt.SolidLine, Qt.RoundCap)
        underside = metal(t.stroke("wireBackBody", 2), [(0, light.darker(130)), (.28, light.darker(158)),
                               (.5, dark.lighter(136)), (.63, dark.darker(125))])
        for i in range(n):
            rng = Rng(self.seed("ring", i))
            y = top + i * pitch + rng.uniform(-0.35, 0.35)
            view = 2 * i / (n - 1) - 1 if n > 1 else 0
            self._slot(p, t, hx, y, view, slot_w, slot_h)
            back, front = self._wire(7 + rng.uniform(-0.55, 0.55), ex, hx, view)
            # O mesmo perfil deslocado mantém os dois fios paralelos.
            backs = [back.translated(0, y + dy) for dy in (-gap, gap)]
            fronts = [front.translated(0, y + dy) for dy in (-gap, gap)]
            p.save()
            p.setClipRect(QRectF(0, 0, ex, self.height()))
            for path in backs:
                for width, alpha in ((7, .045), (4, .095)):
                    p.strokePath(path.translated(2, 3), QPen(t.color("shadow", alpha), width,
                                                           Qt.SolidLine, Qt.RoundCap))
                p.strokePath(path, back_rim)
                p.strokePath(path.translated(0, -0.25), underside)
            p.restore()

            p.save()
            p.setClipRect(QRectF(ex, 0, hx - ex + 5, self.height()))
            for path in fronts:
                for width, dy, alpha in ((8, 3.5, 0.08), (5, 3, 0.13), (3, 2.5, 0.20)):
                    p.strokePath(path.translated(1, dy), QPen(t.color("shadow", alpha), width))
            p.restore()
            for path in fronts:
                p.strokePath(path, rim)
                p.strokePath(path.translated(0, -0.12), body)
                p.strokePath(path.translated(0, -0.68), glint)


@QmlElement
class Tape(VeiledDecoration):
    """Fita adesiva semitransparente com pontas serrilhadas."""
    angleChanged = Signal()
    angle = Property(float, **_prop("_angle", "angleChanged", 0.0), notify=angleChanged)

    def draw(self, p, t):
        self.draw_cached(p, t, self.angle)

    def draw_base(self, p, t):
        W, H = self.width(), self.height()
        w, h = W * 0.9, H * 0.6
        rng = Rng(self.seed("tape"))
        p.translate(W / 2, H / 2)
        p.rotate(self.angle)
        x0, y0, x1, y1 = -w / 2, -h / 2, w / 2, h / 2
        poly = QPainterPath()
        top = wobble_line(x0, y0, x1, y0, self.seed("t"), 0.5, 40, step=6)
        poly.moveTo(QPointF(*top[0]))
        for q in top[1:]:
            poly.lineTo(QPointF(*q))
        k = 0
        yy = y0
        while yy < y1:
            yy = min(y1, yy + 3.6)
            k += 1
            poly.lineTo(QPointF(x1 + (2.4 if k % 2 else -1.2) + rng.uniform(-0.6, 0.6), yy))
        bot = wobble_line(x1, y1, x0, y1, self.seed("b"), 0.5, 40, step=6)
        for q in bot:
            poly.lineTo(QPointF(*q))
        yy = y1
        while yy > y0:
            yy = max(y0, yy - 3.6)
            k += 1
            poly.lineTo(QPointF(x0 + (-2.4 if k % 2 else 1.2) + rng.uniform(-0.6, 0.6), yy))
        poly.closeSubpath()
        p.fillPath(poly.translated(1, 2), t.color("shadow", 0.08))
        p.fillPath(poly.translated(0.4, 0.8), t.color("shadow", 0.18))
        adhesive = QLinearGradient(0, y0, 0, y1)
        for pos, opacity in t.section("tape").get("opacityStops", ((0, .78), (1, .78))):
            adhesive.setColorAt(pos, t.color("tape", opacity))
        p.fillPath(poly, adhesive)
        p.save()
        p.setClipPath(poly)
        # Pequenas rugas no adesivo refletem a luz perto das pontas rasgadas.
        for side in (-1, 1):
            cx = side * w * rng.uniform(.31, .44)
            ripple = QLinearGradient(cx - 8, -3, cx + 8, 3)
            ripple.setColorAt(0, t.color("tapeEdge", 0))
            ripple.setColorAt(.43, t.color("tapeEdge", .27))
            ripple.setColorAt(.53, t.color("paper", .42))
            ripple.setColorAt(1, t.color("paper", 0))
            p.fillPath(poly, ripple)
        sheen = QRadialGradient(0, y0, w * .45)
        sheen.setColorAt(0, t.color("paper", .28))
        sheen.setColorAt(1, t.color("paper", 0))
        p.fillPath(poly, sheen)
        # Fibras longitudinais sem opacificar a parte suspensa da fita.
        for i in range(32):
            fx = rng.uniform(x0, x1)
            fy = rng.uniform(y0, y1)
            c = t.color("tapeEdge" if i % 2 else "paper", 0.18)
            p.setPen(QPen(c, rng.uniform(0.35, 0.8)))
            p.drawLine(QPointF(fx, fy), QPointF(fx + rng.uniform(6, 48), fy + rng.uniform(-0.6, 0.6)))
        for i in range(7):
            fy = rng.uniform(y0, y1)
            p.setPen(QPen(t.color("tapeEdge", 0.10), rng.uniform(0.5, 1.2)))
            p.drawLine(QPointF(x0, fy), QPointF(x1, fy + rng.uniform(-2, 2)))
        p.restore()
        p.strokePath(poly, QPen(t.color("tapeEdge", 0.45), 0.8))


# ---------------------------------------------------------------- linhas

@QmlElement
class StickyFlag(InkItem):
    """Marcador adesivo de página (post-it estreito), saindo pela borda de cima:
    a ponta colorida fica para fora; o corpo, translúcido, colado no papel.
    Cor e transparências em theme "pending"."""
    angleChanged = Signal()
    angle = Property(float, **_prop("_angle", "angleChanged", 0.0), notify=angleChanged)

    def draw(self, p, t):
        cfg = t.section("pending")
        W, H = self.width(), self.height()
        base = QColor(cfg.get("flagColor", "#D9453B"))
        tip_h = H * float(cfg.get("tipFraction", 0.62))
        p.translate(W / 2, H / 2)
        p.rotate(self.angle)
        w, h = W * 0.92, H * 0.92
        x0, y0, x1, y1 = -w / 2, -h / 2, w / 2, h / 2
        ym = y0 + tip_h * 0.92

        def side(ax, ay, bx, by, key):
            return wobble_line(ax, ay, bx, by, self.seed(key), 0.45, 30, step=4)

        def poly(points):
            path = QPainterPath()
            path.moveTo(QPointF(*points[0]))
            for q in points[1:]:
                path.lineTo(QPointF(*q))
            path.closeSubpath()
            return path

        top = side(x0, y0, x1, y0, "t")
        right_tip = side(x1, y0, x1, ym, "rt")
        cut = side(x1, ym, x0, ym, "m")
        left_tip = side(x0, ym, x0, y0, "lt")
        right_body = side(x1, ym, x1, y1, "rb")
        bottom = side(x1, y1, x0, y1, "b")
        left_body = side(x0, y1, x0, ym, "lb")
        tip = poly(top + right_tip[1:] + cut[1:] + left_tip[1:])
        body = poly(list(reversed(cut)) + right_body[1:] + bottom[1:] + left_body[1:])
        whole = poly(top + right_tip[1:] + right_body[1:] + bottom[1:] + left_body[1:] + left_tip[1:])

        sh = t.color("shadow", float(cfg.get("shadowOpacity", 0.2)))
        p.fillPath(whole.translated(1.2, 2.0), sh)
        c = QColor(base)
        c.setAlphaF(float(cfg.get("bodyOpacity", 0.32)))
        p.fillPath(body, c)
        c = QColor(base)
        c.setAlphaF(float(cfg.get("tipOpacity", 0.94)))
        p.fillPath(tip, c)
        apply_grain(p, tip, tip.boundingRect(), t)
        edge = QColor(base.darker(135))
        edge.setAlphaF(0.55)
        p.strokePath(whole, QPen(edge, 0.8))


@QmlElement
class StickyNote(InkItem):
    """Post-it pequeno colado na folha (eventos de dia inteiro): papel na cor dada,
    clareada para parecer papel e não marca-texto, faixa de cola no alto um pouco mais
    escura, sombra e canto de baixo levemente descolado. Tokens em theme "sticker"."""
    angleChanged = Signal()
    colorChanged = Signal()
    angle = Property(float, **_prop("_angle", "angleChanged", 0.0), notify=angleChanged)
    color = Property(str, **_prop("_color", "colorChanged", ""), notify=colorChanged)

    def draw(self, p, t):
        cfg = t.section("sticker")
        W, H = self.width(), self.height()
        base = QColor(self.color or cfg.get("fallback", "#F3D86B"))
        paper = t.color("paper")
        mix = float(cfg.get("tint", 0.42))           # quanto da cor entra no papel
        fill = QColor.fromRgbF(paper.redF() + (base.redF() - paper.redF()) * mix,
                               paper.greenF() + (base.greenF() - paper.greenF()) * mix,
                               paper.blueF() + (base.blueF() - paper.blueF()) * mix)
        p.translate(W / 2, H / 2)
        p.rotate(self.angle)
        w, h = W * 0.94, H * 0.92
        x0, y0, x1, y1 = -w / 2, -h / 2, w / 2, h / 2
        curl = h * float(cfg.get("curl", 0.16))       # canto de baixo à direita, descolado

        def side(ax, ay, bx, by, key):
            return wobble_line(ax, ay, bx, by, self.seed(key), 0.4, 30, step=4)

        pts = (side(x0, y0, x1, y0, "t") + side(x1, y0, x1, y1 - curl, "r")[1:]
               + side(x1, y1 - curl, x1 - curl * 1.3, y1, "c")[1:] + side(x1 - curl * 1.3, y1, x0, y1, "b")[1:]
               + side(x0, y1, x0, y0, "l")[1:])
        path = QPainterPath()
        path.moveTo(QPointF(*pts[0]))
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
        path.closeSubpath()

        sh = t.color("shadow", float(cfg.get("shadowOpacity", 0.18)))
        p.fillPath(path.translated(1.0, 1.8), sh)
        p.fillPath(path, fill)
        # faixa de cola: a parte de cima, um tom mais escuro
        band = QPainterPath()
        band.addRect(QRectF(x0, y0, w, h * float(cfg.get("glueFraction", 0.2))))
        glue = QColor(fill.darker(int(cfg.get("glueDarker", 106))))
        p.fillPath(path.intersected(band), glue)
        apply_grain(p, path, path.boundingRect(), t)
        # o canto descolado faz sombra embaixo dele
        lift = QPainterPath()
        lift.moveTo(QPointF(x1, y1 - curl))
        lift.lineTo(QPointF(x1 - curl * 1.3, y1))
        lift.lineTo(QPointF(x1 - curl * 0.2, y1 - curl * 0.1))
        lift.closeSubpath()
        p.fillPath(lift, QColor(fill.darker(118)))
        edge = QColor(base.darker(150))
        edge.setAlphaF(float(cfg.get("edgeOpacity", 0.45)))
        p.strokePath(path, QPen(edge, 0.8))


@QmlElement
class RuledLines(InkItem):
    """Pauta: count+1 linhas horizontais, a primeira em y = PAD.

    Com majorEvery > 1, só a cada majorEvery linhas o traço é inteiro (divisa da
    hora); as linhas de dentro começam em minorInset, depois da coluna das horas,
    com o tom e a espessura de "ruleMinor". Se majors (índices) for dado, ele
    manda no lugar de majorEvery: serve para divisas irregulares, como os dias."""
    DEFAULT_TONE = "rule"
    countChanged = Signal()
    pitchChanged = Signal()
    majorEveryChanged = Signal()
    minorInsetChanged = Signal()
    majorsChanged = Signal()

    count = Property(int, **_prop("_count", "countChanged", 10), notify=countChanged)
    pitch = Property(float, **_prop("_pitch", "pitchChanged", 36.0), notify=pitchChanged)
    majorEvery = Property(int, **_prop("_major_every", "majorEveryChanged", 1), notify=majorEveryChanged)
    minorInset = Property(float, **_prop("_minor_inset", "minorInsetChanged", 0.0), notify=minorInsetChanged)
    majors = Property("QVariantList", **_prop("_majors", "majorsChanged", []), notify=majorsChanged)

    def draw(self, p, t):
        W = self.width()
        major_c, minor_c = t.color(self.tone), t.color("ruleMinor")
        major_w = t.stroke("rule", 1.0)
        minor_w = t.stroke("ruleMinor", major_w)
        amp = t.stroke("lineRoughness", 0.55)
        jit = t.stroke("ruleJitter", 1.0)
        every = max(1, self.majorEvery)
        explicit = {int(m) for m in (self.majors or [])}
        for i in range(self.count + 1):
            y = PAD + i * self.pitch
            major = (i in explicit) if explicit else (i % every == 0)
            x0 = 2 if major else max(2.0, self.minorInset)
            # traçado à mão: cada linha começa/termina um pouco diferente e
            # tem uma inclinação mínima; tudo vem do seed, nada de random()
            r = Rng(self.seed("hand", i))
            x0 += r.uniform(0, 4) * jit
            x1 = W - 2 - r.uniform(0, 6) * jit
            tilt = r.uniform(-0.7, 0.7) * jit
            # passo 12: onda de 110 px e ±0,55 px de amplitude; com passo 6 a diferença
            # era < 10/255 por pixel e custava ~25% a mais da pauta
            pts = wobble_line(x0, y - tilt / 2, x1, y + tilt / 2, self.seed("line", i), amp, 110, step=12)
            fill_ink(p, pts, major_w if major else minor_w, self.seed("w", i),
                     major_c if major else minor_c, taper=10, min_ratio=0.55, var=0.12)


@QmlElement
class RoughGrid(InkItem):
    rowsChanged = Signal()
    colsChanged = Signal()

    rows = Property(int, **_prop("_rows", "rowsChanged", 5), notify=rowsChanged)
    cols = Property(int, **_prop("_cols", "colsChanged", 7), notify=colsChanged)

    def draw(self, p, t):
        x0, y0 = PAD, PAD
        gw, gh = self.width() - 2 * PAD, self.height() - 2 * PAD
        color = t.color(self.tone)
        base = t.stroke("ink", 1.5) * 0.85
        amp = t.stroke("lineRoughness", 0.55) * 0.9
        for c in range(self.cols + 1):
            x = x0 + gw * c / self.cols
            w = base * (1.25 if c in (0, self.cols) else 1.0)
            pts = wobble_line(x, y0 - 1.5, x, y0 + gh + 1.5, self.seed("c", c), amp, 60, step=5)
            fill_ink(p, pts, w, self.seed("cw", c), color, taper=4, min_ratio=0.6, var=0.12)
        for r in range(self.rows + 1):
            y = y0 + gh * r / self.rows
            w = base * (1.25 if r in (0, self.rows) else 1.0)
            pts = wobble_line(x0 - 1.5, y, x0 + gw + 1.5, y, self.seed("r", r), amp, 60, step=5)
            fill_ink(p, pts, w, self.seed("rw", r), color, taper=4, min_ratio=0.6, var=0.12)


@QmlElement
class InkStrike(InkItem):
    DEFAULT_TONE = "inkMuted"

    def draw(self, p, t):
        W, H = self.width(), self.height()
        pts = wobble_line(1, H * 0.62, W - 1, H * 0.38, self.seed("s"), 0.8, 30, step=3)
        fill_ink(p, pts, t.stroke("ink", 1.5) * 1.05, self.seed("sw"), t.color(self.tone),
                 taper=8, min_ratio=0.4)


# ---------------------------------------------------------------- marcas

@QmlElement
class InkBox(InkItem):
    """Caixa de seleção feita à mão; o "check" passa da borda, como numa caneta."""
    checkedChanged = Signal()
    checked = Property(bool, **_prop("_checked", "checkedChanged", False), notify=checkedChanged)

    def draw(self, p, t):
        s = min(self.width(), self.height())
        bx, by, bs = s * 0.12, s * 0.26, s * 0.62
        w = t.stroke("ink", 1.5) * 0.9
        ink = t.color(self.tone)
        for k, st in enumerate(rough_rect(bx, by, bs, bs, self.seed("box"),
                                          amp=t.stroke("boxRoughness", 0.45), overshoot=1.4)):
            fill_ink(p, st, w, self.seed("bw", k), ink, taper=2.5, min_ratio=0.6, var=0.1)
        if self.checked:
            a = (bx + bs * 0.16, by + bs * 0.48)
            b = (bx + bs * 0.45, by + bs * 0.9)
            c = (bx + bs * 1.15, by - bs * 0.34)
            pts = wobble_line(*a, *b, self.seed("c1"), 0.3, 12, step=1.2)
            pts += wobble_line(*b, *c, self.seed("c2"), 0.5, 18, step=1.2)[1:]
            fill_ink(p, pts, w * 1.7, self.seed("cw"), t.color("check"), taper=4, min_ratio=0.35)


@QmlElement
class InkStar(InkItem):
    """Marca de 'importante': asterisco feito à mão. hot = mouse em cima: acende na cor
    do destaque (mais clara), como prévia do clique."""
    activeChanged = Signal()
    active = Property(bool, **_prop("_active", "activeChanged", False), notify=activeChanged)
    hotChanged = Signal()
    hot = Property(bool, **_prop("_hot", "hotChanged", False), notify=hotChanged)

    def draw(self, p, t):
        W, H = self.width(), self.height()
        cx, cy, r = W / 2, H / 2, min(W, H) * 0.36
        rng = Rng(self.seed("star"))
        if self.active:
            color = t.color("important")
            if self.hot:                    # já destacada: escurece um pouco (vai tirar)
                color = color.darker(125)
        elif self.hot:
            color = t.color("important", float(t.section("tip").get("starHotAlpha", 0.7)))
        else:
            color = t.color("inkFaint")
        w = t.stroke("ink", 1.5) * (1.35 if self.active else 1.0)
        base = rng.uniform(-0.15, 0.15)
        for k in range(3):
            a = base + math.pi / 2 + k * math.pi / 3 + rng.uniform(-0.1, 0.1)
            rr = r * rng.uniform(0.9, 1.08)
            x0, y0 = cx - rr * math.cos(a), cy - rr * math.sin(a)
            x1, y1 = cx + rr * math.cos(a), cy + rr * math.sin(a)
            pts = wobble_line(x0, y0, x1, y1, self.seed("s", k), 0.3, 10, step=1.2)
            fill_ink(p, pts, w, self.seed("sw", k), color, taper=2.5, min_ratio=0.45)


@QmlElement
class InkCorners(InkItem):
    """Quatro cantinhos à caneta em volta do que está selecionado (tokens `select`)."""
    DEFAULT_TONE = "check"

    def draw(self, p, t):
        cfg = t.section("select")
        W, H = self.width(), self.height()
        m = 2.0
        size = min(float(cfg.get("corner", 8)), (W - 2 * m) * 0.3, (H - 2 * m) * 0.36)
        w = float(cfg.get("stroke", 1.6))
        ink = t.color(self.tone)
        corners = [(m, m, 1, 1), (W - m, m, -1, 1), (W - m, H - m, -1, -1), (m, H - m, 1, -1)]
        for k, (x, y, dx, dy) in enumerate(corners):
            # um traço só: entra por um lado, vira no canto e sai pelo outro
            pts = wobble_line(x + dx * size, y, x, y, self.seed("h", k), 0.35, 12, step=1.2)
            pts += wobble_line(x, y, x, y + dy * size, self.seed("v", k), 0.35, 12, step=1.2)[1:]
            fill_ink(p, pts, w, self.seed("cw", k), ink, taper=4, min_ratio=0.45)


@QmlElement
class HandCircle(InkItem):
    """Círculo à mão (dia atual no calendário)."""
    DEFAULT_TONE = "accent"

    def draw(self, p, t):
        W, H = self.width(), self.height()
        pts = hand_ellipse(W / 2, H / 2, W / 2 - 4, H / 2 - 4, self.seed("o"))
        fill_ink(p, pts, t.stroke("ink", 1.5) * 1.45, self.seed("ow"), t.color(self.tone),
                 taper=10, min_ratio=0.35)


@QmlElement
class Highlight(InkItem):
    """Marca-texto (dia selecionado)."""
    DEFAULT_TONE = "highlight"

    def draw(self, p, t):
        W, H = self.width(), self.height()
        path = sheet_outline(3, 3, W - 6, H - 6, self.seed("hl"), 1.3, wavelength=14)
        p.fillPath(path, t.color(self.tone, 0.45))


@QmlElement
class RubberStamp(InkItem):
    """Carimbo de borracha: borda dupla feita à mão, texto na fonte de títulos e tinta
    falhada (pontinhos sem tinta, manchas mais claras e um lado mais fraco, como quem
    apertou torto). Tudo vem do seed. Tokens em theme "stamp"."""
    textChanged = Signal()
    angleChanged = Signal()
    fontSizeChanged = Signal()
    text = Property(str, **_prop("_text", "textChanged", ""), notify=textChanged)
    angle = Property(float, **_prop("_angle", "angleChanged", 0.0), notify=angleChanged)
    fontSize = Property(float, **_prop("_font_size", "fontSizeChanged", 20.0), notify=fontSizeChanged)

    def draw(self, p, t):
        cfg = t.section("stamp")
        W, H = self.width(), self.height()
        ink = QColor(cfg.get("color", "#B5403A"))
        ink.setAlphaF(float(cfg.get("opacity", 0.86)))
        font = QFont(t.fonts.get("display", ""))
        font.setPixelSize(max(1, round(self.fontSize)))
        font.setBold(True)
        font.setLetterSpacing(QFont.AbsoluteSpacing, float(cfg.get("letterSpacing", 2.0)))
        text = QPainterPath()
        text.addText(0, 0, font, self.text)
        tb = text.boundingRect()
        text.translate(-tb.center().x(), -tb.center().y())
        tb = text.boundingRect()
        px, py = float(cfg.get("padX", 10)), float(cfg.get("padY", 7))
        gap = float(cfg.get("borderGap", 3.0))
        outer = tb.adjusted(-px, -py, px, py)
        inner = outer.adjusted(gap, gap, -gap, -gap)

        p.translate(W / 2, H / 2)
        p.rotate(self.angle)
        p.fillPath(text, ink)
        bw = t.stroke("ink", 1.5) * float(cfg.get("borderScale", 1.5))
        amp = float(cfg.get("roughness", 0.5))
        for k, st in enumerate(rough_rect(outer.x(), outer.y(), outer.width(), outer.height(),
                                          self.seed("o"), amp=amp, overshoot=0.6, step=3)):
            fill_ink(p, st, bw, self.seed("ow", k), ink, taper=1.5, min_ratio=0.75, var=0.15)
        for k, st in enumerate(rough_rect(inner.x(), inner.y(), inner.width(), inner.height(),
                                          self.seed("i"), amp=amp * 0.7, overshoot=0.3, step=3)):
            fill_ink(p, st, bw * 0.45, self.seed("iw", k), ink, taper=1.5, min_ratio=0.7, var=0.15)

        # tinta falhada: tira tinta do que já foi pintado (só dentro deste item)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        r = Rng(self.seed("speck"))
        area = outer.width() * outer.height()
        x0, y0, ow, oh = outer.x() - 2, outer.y() - 2, outer.width() + 4, outer.height() + 4
        for _ in range(int(area * float(cfg.get("speckDensity", 0.02)))):
            x, y = x0 + r.uniform(0, ow), y0 + r.uniform(0, oh)
            rad = r.uniform(0.3, 1.3)
            p.setBrush(QColor(0, 0, 0, int(255 * r.uniform(0.45, 1.0))))
            p.drawEllipse(QPointF(x, y), rad, rad * r.uniform(0.6, 1.0))
        for _ in range(int(cfg.get("patches", 7))):
            x, y = x0 + r.uniform(0, ow), y0 + r.uniform(0, oh)
            rad = r.uniform(5, 13)
            g = QRadialGradient(QPointF(x, y), rad)
            g.setColorAt(0, QColor(0, 0, 0, int(255 * r.uniform(0.18, 0.4))))
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(x, y), rad, rad)
        fade = QLinearGradient(outer.left(), 0, outer.right(), 0)   # apertou mais de um lado
        weak = float(cfg.get("weakSide", 0.3))
        fade.setColorAt(0, QColor(0, 0, 0, 0))
        fade.setColorAt(1, QColor(0, 0, 0, int(255 * weak)))
        p.fillRect(outer.adjusted(-4, -4, 4, 4), QBrush(fade))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)


@QmlElement
class FolderTabs(InkItem):
    """Pasta de arquivo com abas (preferências): as abas no alto, o corpo da pasta embaixo.

    tabs: [[x, largura], …] das abas, em unidades do item; current: a aba da frente,
    que fica aberta para o corpo (sem traço embaixo dela). As de trás ganham um tom de
    sombra, como se estivessem atrás da folha. O texto das abas fica no QML.
    Tokens em theme "folder"."""
    tabsChanged = Signal()
    currentChanged = Signal()
    tabs = Property("QVariantList", **_prop("_tabs", "tabsChanged", []), notify=tabsChanged)
    current = Property(int, **_prop("_current", "currentChanged", 0), notify=currentChanged)

    def draw(self, p, t):
        cfg = t.section("folder")
        W, H = self.width(), self.height()
        th = float(cfg.get("tabHeight", 36))
        slant = float(cfg.get("slant", 9))
        amp = t.stroke("lineRoughness", 0.55)
        w = t.stroke("ink", 1.5) * float(cfg.get("strokeScale", 0.8))
        top, base, bottom = PAD, PAD + th, H - PAD
        left, right = PAD, W - PAD
        front = t.color(cfg.get("tone", "ink"))
        back = t.color(cfg.get("backTone", "inkMuted"))
        shade = t.color("shadow", float(cfg.get("backShade", 0.07)))

        def stroke(ax, ay, bx, by, key, color, bow=0.0):
            pts = wobble_line(ax, ay, bx, by, self.seed(key), amp, 60, step=4, bow=bow)
            fill_ink(p, pts, w, self.seed(key, "w"), color, taper=5, min_ratio=0.55, var=0.12)

        tabs = []
        for k, tab in enumerate(self.tabs or []):
            x, tw = float(tab[0]), float(tab[1])
            tabs.append((k, x, tw))
        # as de trás primeiro (a da frente passa por cima delas, se encostar)
        order = [tb for tb in tabs if tb[0] != self.current] + [tb for tb in tabs if tb[0] == self.current]
        for k, x, tw in order:
            on = k == self.current
            a, b = x + PAD, x + PAD + tw
            if not on:
                shape = QPainterPath()
                shape.moveTo(a, base)
                shape.lineTo(a + slant, top)
                shape.lineTo(b - slant, top)
                shape.lineTo(b, base)
                shape.closeSubpath()
                p.fillPath(shape, shade)
            color = front if on else back
            stroke(a - 1, base + 1, a + slant, top, ("tl", k), color)
            stroke(a + slant - 1.5, top, b - slant + 1.5, top, ("tt", k), color, bow=-0.15)
            stroke(b - slant, top, b + 1, base + 1, ("tr", k), color)

        # corpo da pasta: em cima, aberto só debaixo da aba da frente
        gap = next(((x + PAD, x + PAD + tw) for k, x, tw in tabs if k == self.current), None)
        if gap is None:
            stroke(left, base, right, base, "top", front)
        else:
            if gap[0] - left > 2:
                stroke(left, base, gap[0], base, "topL", front)
            if right - gap[1] > 2:
                stroke(gap[1], base, right, base, "topR", front)
        stroke(left, base - 1, left, bottom, "left", front)
        stroke(right, base - 1, right, bottom, "right", front)
        stroke(left - 1, bottom, right + 1, bottom, "bottom", front)


@QmlElement
class Scribble(InkItem):
    """Rabisco feito às pressas preenchendo o item: vaivém em diagonal, contínuo, com
    as voltas sem chegar certinho na borda (às vezes passa um pouco, às vezes falta)
    e, em parte dos casos, uma 2ª passada mais curta em outro ângulo, que carrega a cor
    onde cruza. Cor, opacidade, traço e espaçamento em theme "calendar" (weekend*)."""

    def draw(self, p, t):
        cfg = t.section("calendar")
        W, H = self.width(), self.height()
        rng = Rng(self.seed("scr"))
        base = QColor(cfg.get("weekendColor", "#2E9E92"))
        alpha = float(cfg.get("weekendOpacity", 0.42))
        width = float(cfg.get("weekendStroke", 1.5))
        gap = float(cfg.get("weekendGap", 3.4))
        inset = float(cfg.get("weekendInset", 4.5))
        rect = (inset + rng.uniform(-1.5, 1.5), inset + rng.uniform(-1.5, 1.5),
                W - inset + rng.uniform(-1.5, 1.5), H - inset + rng.uniform(-1.5, 1.5))
        self._pass(p, rect, rng.uniform(-68, -52), gap, width, base, alpha, "a", 1.0, rng)
        if rng.uniform(0, 1) < 0.65:          # 2ª passada, parcial, noutro ângulo
            x0, y0, x1, y1 = rect
            cut = rng.uniform(0.35, 0.7)
            sub = (x0, y0, x1, y0 + (y1 - y0) * cut) if rng.uniform(0, 1) < 0.5 else (x0, y1 - (y1 - y0) * cut, x1, y1)
            self._pass(p, sub, rng.uniform(-35, -20), gap * 1.5, width * 0.9, base, alpha * 0.7, "b", 0.9, rng)

    def _pass(self, p, rect, angle_deg, gap, width, base, alpha, key, reach, rng):
        x0, y0, x1, y1 = rect
        if x1 - x0 < 4 or y1 - y0 < 4:
            return
        a = math.radians(angle_deg)
        dx, dy = math.cos(a), math.sin(a)          # direção do traço
        nx, ny = -dy, dx                           # avanço entre traços
        corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
        proj = [cx * nx + cy * ny for cx, cy in corners]
        s, smax = min(proj) + gap * 0.6, max(proj) - gap * 0.4
        pts = []
        flip = False
        while s < smax:
            # cada traço sai um pouco torto (a mão não volta no mesmo ângulo)
            ta = a + math.radians(rng.uniform(-7, 7))
            dx, dy = math.cos(ta), math.sin(ta)
            # reta {s*n + u*d}: recorta no retângulo
            lo, hi = -1e9, 1e9
            for (c, dc, mn, mx) in ((s * nx, dx, x0, x1), (s * ny, dy, y0, y1)):
                if abs(dc) < 1e-6:
                    if not (mn <= c <= mx):
                        lo, hi = 1, 0
                    continue
                u0, u1 = (mn - c) / dc, (mx - c) / dc
                lo, hi = max(lo, min(u0, u1)), min(hi, max(u0, u1))
            if hi - lo > 1.5:
                # voltas imprecisas: às vezes passa da borda, às vezes não chega
                lo += rng.uniform(-1.6, 3.0)
                hi -= rng.uniform(-1.6, 3.0)
                hi = lo + (hi - lo) * reach * rng.uniform(0.82, 1.0)
                ends = [(s * nx + lo * dx, s * ny + lo * dy), (s * nx + hi * dx, s * ny + hi * dy)]
                if flip:
                    ends.reverse()
                pts.extend(ends)
                flip = not flip
            s += gap * rng.uniform(0.65, 1.5)
        if len(pts) < 2:
            return
        path = QPainterPath()
        for k in range(len(pts) - 1):
            seg = wobble_line(*pts[k], *pts[k + 1], self.seed(key, k), 0.7, 11, step=1.8)
            if k == 0:
                path.moveTo(QPointF(*seg[0]))
            for q in seg[1:]:
                path.lineTo(QPointF(*q))
        c = QColor(base)
        c.setAlphaF(alpha)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.setPen(Qt.NoPen)


@QmlElement
class InkMarker(InkItem):
    """Passada de marca-texto sobre uma linha de texto: faixa com bordas
    levemente irregulares, pontas chanfradas (ponta de feltro) e as pontas um
    pouco mais carregadas, onde a caneta para."""
    DEFAULT_TONE = "marker"
    customColorChanged = Signal()
    # cor escolhida nas preferências ("#RRGGBB"); vazia = a do tema
    customColor = Property(str, **_prop("_custom", "customColorChanged", ""), notify=customColorChanged)

    def draw(self, p, t):
        W, H = self.width(), self.height()
        if W < 4 or H < 4:
            return
        base = QColor(self.customColor) if self.customColor else t.color(self.tone)
        cfg = t.section("marker")
        alpha = float(cfg.get("opacity", 0.5))
        amp = float(cfg.get("edgeRoughness", 0.7))
        rng = Rng(self.seed("m"))
        slant = min(H * 0.35, W * 0.2)
        e = 1.0
        top = wobble_line(e + slant, H * rng.uniform(0.06, 0.14), W - e, H * rng.uniform(0.04, 0.12),
                          self.seed("top"), amp, 36, step=4)
        bot = wobble_line(W - e - slant, H * rng.uniform(0.88, 0.96), e, H * rng.uniform(0.86, 0.94),
                          self.seed("bot"), amp, 36, step=4)
        path = QPainterPath(QPointF(*top[0]))
        for q in top[1:] + bot:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        fill = QColor(base); fill.setAlphaF(alpha)
        p.fillPath(path, fill)
        # pontas mais carregadas: a tinta acumula onde a caneta pousa e levanta
        cap = QColor(base); cap.setAlphaF(alpha * float(cfg.get("capBoost", 0.35)))
        for x0 in (e, W - e - slant - H * 0.25):
            p.save()
            p.setClipPath(path)
            p.fillRect(QRectF(x0, 0, slant + H * 0.25, H), cap)
            p.restore()


@QmlElement
class NowStroke(InkItem):
    """A hora atual: uma pincelada de aguada (tinta bem diluída) de ponta a ponta, que fica
    entre o papel e a pauta. Uma passada só (pedido do usuário). É pintada uma vez só: com o tempo, quem anda é o item.
    Tokens em theme "now"."""

    def draw(self, p, t):
        W, H = self.width(), self.height()
        if W < 20 or H < 3:
            return
        cfg = t.section("now")
        color = QColor(cfg.get("color", "#C23B33"))
        amp = float(cfg.get("roughness", 0.7))
        mid = H / 2
        r = Rng(self.seed("end"))
        half = H * 0.43
        x0, x1 = r.uniform(1, 5), W - r.uniform(1, 9)
        top = wobble_line(x0, mid - half * 0.8, x1, mid - half * 0.7, self.seed("top"), amp, 90, step=8)
        bot = wobble_line(x1 - half * 0.6, mid + half * 0.7, x0 + half * 0.4, mid + half * 0.85,
                          self.seed("bot"), amp, 90, step=8)
        path = QPainterPath(QPointF(*top[0]))
        for q in top[1:] + bot:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        color.setAlphaF(float(cfg.get("opacity", 0.36)))
        p.fillPath(path, color)


@QmlElement
class MarkerScrub(InkItem):
    """Duas passadas de marca-texto, de quem tentou pintar a palavra (opção escolhida no
    bilhete "Próximas tarefas", 1.1.0, pedido do usuário: destacar mais que uma linha só).
    Uma faixa mais alta, da esquerda para a direita, e outra mais baixa, voltando; cada
    uma torta, começando e terminando num ponto diferente, às vezes passando da palavra.
    Onde as duas se cruzam a tinta fica mais carregada. Tokens em theme "scrub"; o item
    já inclui a sobra para as pontas."""
    DEFAULT_TONE = "marker"
    customColorChanged = Signal()
    customColor = Property(str, **_prop("_custom", "customColorChanged", ""), notify=customColorChanged)

    @staticmethod
    def _band(xa, ya, xb, yb, h, seed_a, seed_b, amp) -> QPainterPath:
        """Faixa de (xa, ya) a (xb, yb), altura h, pontas chanfradas como a do InkMarker."""
        if xb < xa:
            xa, ya, xb, yb = xb, yb, xa, ya
        slant = min(h * 0.35, (xb - xa) * 0.2)
        top = wobble_line(xa + slant, ya - h / 2, xb, yb - h / 2, seed_a, amp, 30, step=4)
        bot = wobble_line(xb - slant, yb + h / 2, xa, ya + h / 2, seed_b, amp, 30, step=4)
        path = QPainterPath(QPointF(*top[0]))
        for q in top[1:] + bot:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        return path

    def draw(self, p, t):
        W, H = self.width(), self.height()
        if W < 8 or H < 6:
            return
        cfg = t.section("scrub")
        base = QColor(self.customColor) if self.customColor else t.color(self.tone)
        fill = QColor(base)
        fill.setAlphaF(float(cfg.get("opacity", 0.55)))
        band = float(cfg.get("band", 0.62)) * H * 0.5     # cada passada cobre ~metade
        tilt = float(cfg.get("tilt", 0.09)) * H
        over = float(cfg.get("overshoot", 0.16))           # fração da largura que sobra nas pontas
        amp = float(cfg.get("edgeRoughness", 1.4))
        rng = Rng(self.seed("scrub"))
        m = over * W / (1 + 2 * over)                     # onde a palavra começa dentro do item
        # 1ª passada: mais alta, da esquerda para a direita, subindo ou descendo um pouco
        xa = rng.uniform(0, m * 1.4)
        xb = W - rng.uniform(0, m * 1.2)
        ya = H * rng.uniform(0.34, 0.42)
        yb = ya + rng.uniform(-tilt, tilt)
        h = band * rng.uniform(1.15, 1.35)
        p.fillPath(self._band(xa, ya, xb, yb, h, self.seed("a1"), self.seed("a2"), amp), fill)
        # 2ª passada: mais baixa, voltando (começa à direita), nunca do mesmo tamanho
        xa = W - rng.uniform(0, m * 0.8)
        xb = rng.uniform(m * 0.3, m * 1.8)
        ya = H * rng.uniform(0.60, 0.68)
        yb = ya + rng.uniform(-tilt, tilt)
        h = band * rng.uniform(1.0, 1.25)
        p.fillPath(self._band(xa, ya, xb, yb, h, self.seed("b1"), self.seed("b2"), amp), fill)


@QmlElement
class InkBlock(InkItem):
    """Bloco de evento longo: aguada translúcida (a pauta aparece por baixo) e
    contorno à caneta, com cantos que passam um pouco, como feito à mão.

    markerColor (importante): quatro passadas de marca-texto por dentro do
    contorno, uma por lado. A borda da passada oscila devagar em torno da linha
    de tinta: ora encosta, ora vaza um pouco por cima, ora deixa uma falha fina
    de papel. As passadas começam e terminam em pontos diferentes perto dos
    cantos e se cruzam ali, onde a tinta fica mais carregada.
    customColor tinge a aguada; vazio = papel."""
    DEFAULT_TONE = "ink"
    customColorChanged = Signal()
    markerColorChanged = Signal()
    customColor = Property(str, **_prop("_custom", "customColorChanged", ""), notify=customColorChanged)
    markerColor = Property(str, **_prop("_marker", "markerColorChanged", ""), notify=markerColorChanged)

    def draw(self, p, t):
        W, H = self.width(), self.height()
        if W < 6 or H < 6:
            return
        cfg = t.section("block")
        m = 2.5        # folga para a sobra dos cantos não ser cortada
        if self.customColor:
            wash = QColor(self.customColor)
            wash.setAlphaF(float(cfg.get("importantWashOpacity", 0.45)))
        else:
            wash = t.color("paperShade", float(cfg.get("washOpacity", 0.55)))
        p.fillPath(sheet_outline(m + 0.5, m + 0.5, W - 2 * m - 1, H - 2 * m - 1,
                                 self.seed("wash"), 0.6, wavelength=30), wash)
        w = t.stroke("ink", 1.5) * float(cfg.get("outline", 0.95))
        ink = t.color(self.tone)
        for k, st in enumerate(rough_rect(m, m, W - 2 * m, H - 2 * m, self.seed("edge"),
                                          amp=float(cfg.get("roughness", 0.5)), overshoot=2.0,
                                          jitter=0.5, wavelength=40.0, step=5)):
            fill_ink(p, st, w, self.seed("ew", k), ink, taper=6, min_ratio=0.5, var=0.12)
        if self.markerColor:
            self._marker_band(p, cfg, m, W, H)

    def _marker_band(self, p, cfg, m, W, H):
        """As quatro passadas (também no MarkerFrame, em volta da ficha)."""
        band = min(float(cfg.get("markerBand", 5.5)), (H - 2 * m) * 0.22, (W - 2 * m) * 0.22)
        leak = float(cfg.get("markerLeak", 1.1))      # quanto a borda oscila
        bias = float(cfg.get("markerInset", 0.5))     # > 0: tende para dentro
        color = QColor(self.markerColor)
        color.setAlphaF(float(cfg.get("markerOpacity", 0.6)))
        x0, y0, x1, y1 = m, m, W - m, H - m
        # (início, direção, normal para dentro) de cada lado, no sentido horário
        sides = [((x0, y0), (1, 0), (0, 1)), ((x1, y0), (0, 1), (-1, 0)),
                 ((x1, y1), (-1, 0), (0, -1)), ((x0, y1), (0, -1), (1, 0))]
        for k, ((ax, ay), (dx, dy), (nx, ny)) in enumerate(sides):
            L = (x1 - x0) if dx else (y1 - y0)
            rng = Rng(self.seed("band", k))
            s0 = -rng.uniform(-0.3, 0.9) * band          # passa do canto ou para antes
            s1 = L + rng.uniform(-0.3, 0.9) * band
            tip = band * rng.uniform(0.35, 0.6)          # ponta chanfrada do feltro
            so, sw = self.seed("off", k), self.seed("wid", k)
            outer, inner = [], []
            n = max(2, int((s1 - s0) / 3))
            for i in range(n + 1):
                sp = s0 + (s1 - s0) * i / n
                # oscilação lenta (mão firme): a borda vaza ou falha ao longo de
                # dezenas de pixels, sem ondinhas
                o = bias + leak * fbm1(so, sp / 110.0)
                wd = band * (1 + 0.08 * noise1(sw, sp / 90.0))
                bx, by = ax + dx * sp, ay + dy * sp
                outer.append((bx + nx * o, by + ny * o))
                si = min(max(sp, s0 + tip), s1 - tip)    # lado de dentro mais curto nas pontas
                ix, iy = ax + dx * si, ay + dy * si
                inner.append((ix + nx * (o + wd), iy + ny * (o + wd)))
            path = QPainterPath(QPointF(*outer[0]))
            for q in outer[1:] + inner[::-1]:
                path.lineTo(QPointF(*q))
            path.closeSubpath()
            p.fillPath(path, color)


@QmlElement
class MarkerFrame(InkBlock):
    """Só a moldura de marca-texto do bloco importante, em volta de um post-it (a ficha da
    tarefa destacada). Mais larga, na proporção do papel (tokens card.marker*)."""

    def draw(self, p, t):
        if self.width() < 6 or self.height() < 6 or not self.customColor:
            return
        card = t.section("card")
        self._marker = self.customColor
        cfg = dict(t.section("block"), markerBand=card.get("markerBand", 10),
                   markerInset=card.get("markerInset", 1.5))
        self._marker_band(p, cfg, 2.5, self.width(), self.height())


@QmlElement
class Ribbon(InkItem):
    """Faixa da data, com pontas dobradas.

    O corpo tem posição fixa (o texto fica sempre centrado), mas as pontas, o
    entalhe, as dobras e o contorno variam com o seedKey: trocar a data troca
    ligeiramente o desenho, como se a faixa fosse redesenhada à mão."""
    DEFAULT_TONE = "paper"

    def draw(self, p, t):
        W, H = self.width(), self.height()
        rng = Rng(self.seed("shape"))
        amp = t.stroke("edgeRoughness", 0.6)
        tail = min(46.0, W * 0.16)
        line = QPen(t.color("inkMuted"), t.stroke("sheet", 1.1))
        line.setJoinStyle(Qt.RoundJoin)
        top, bot = H * 0.04, H * 0.78

        def wobbly(points, key):
            """Polígono fechado com cada lado levemente irregular."""
            pts = []
            for k, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
                seg = wobble_line(*a, *b, self.seed(key, k), amp * 0.8, 40, step=5)
                pts.extend(seg[:-1])
            path = QPainterPath(QPointF(*pts[0]))
            for q in pts[1:]:
                path.lineTo(QPointF(*q))
            path.closeSubpath()
            return path

        def tail_shape(side):
            # side = -1 (esquerda) ou 1 (direita); x medido a partir da borda
            fold = rng.uniform(6.5, 10.0)
            outer = rng.uniform(1.5, 6.0)                 # quanto a ponta recua
            notch = tail * rng.uniform(0.30, 0.52)        # profundidade do entalhe
            notch_y = H * rng.uniform(0.56, 0.68)
            y0 = H * 0.26 + rng.uniform(-2.0, 2.0)
            y1 = H * 0.98 - rng.uniform(0.0, 2.5)
            X = (lambda x: x) if side < 0 else (lambda x: W - x)
            body = wobbly([(X(tail + fold), y0), (X(outer), y0 + rng.uniform(-1.5, 1.5)),
                           (X(notch), notch_y), (X(outer + rng.uniform(-1, 1.5)), y1),
                           (X(tail + fold), y1)], f"tail{side}")
            crease = wobbly([(X(tail), bot), (X(tail + fold), y1), (X(tail + fold), bot)],
                            f"fold{side}")
            return body, crease

        shapes = [tail_shape(-1), tail_shape(1)]
        for body, crease in shapes:
            # A ponta fica por trás da faixa e escurece junto à dobra.
            rect = body.boundingRect()
            inside = crease.boundingRect().center().x()
            shade = QLinearGradient(rect.center().x(), 0, inside, 0)
            shade.setColorAt(0, t.color("paperShade"))
            shade.setColorAt(.72, t.color("paperBack").darker(111))
            shade.setColorAt(1, t.color("paperBack").darker(136))
            p.fillPath(body, shade)
            apply_grain(p, body, body.boundingRect(), t)
            p.strokePath(body, line)
        for _, crease in shapes:
            p.fillPath(crease, t.color("paperBack").darker(152))
            p.strokePath(crease, line)
        body = sheet_outline(tail, top, W - 2 * tail, bot - top, self.seed("body"), amp * 1.3,
                             wavelength=40)
        for offset in (1, 2, 3, 4):
            p.fillPath(body.translated(offset * .45, offset), t.color("shadow", .055))
        face = QLinearGradient(tail, 0, W - tail, 0)
        for pos, factor in ((0, 111), (.07, 100), (.38, 99), (.87, 100), (1, 113)):
            face.setColorAt(pos, t.color(self.tone).darker(factor))
        p.fillPath(body, face)
        apply_grain(p, body, body.boundingRect(), t)
        p.strokePath(body, line)


@QmlElement
class InkGlyph(InkItem):
    """Ícones de controle desenhados à mão: 'close' (×), 'minimize' (–), 'gear',
    'plus', 'minus',
    'loupe' (lupa: abrir o texto inteiro), 'clock' (relógio: reagendar) e 'repeat'
    (↻: a tarefa se repete / abrir o post-it "Repetir"), 'dot' (ponto cheio feito à
    mão: evento do Google, na cor da agenda dele, no lugar da caixa de seleção) e
    'eraser' (borracha: apagar a tarefa; ponta com aguada na cor de theme "erase"),
    'pencil' (lápis: editar o texto) e 'calendar' (folhinha: mudar a data), com aguada
    nas cores de theme "glyph"."""
    DEFAULT_TONE = "inkMuted"
    glyphChanged = Signal()
    glyph = Property(str, **_prop("_glyph", "glyphChanged", "close"), notify=glyphChanged)
    customColorChanged = Signal()
    # "#RRGGBB" no lugar do tom do tema (a cor da agenda do Google); vazia = tone
    customColor = Property(str, **_prop("_custom", "customColorChanged", ""), notify=customColorChanged)

    def draw(self, p, t):
        W, H = self.width(), self.height()
        m = min(W, H) * 0.3
        color = QColor(self.customColor) if self.customColor else t.color(self.tone)
        w = t.stroke("ink", 1.5) * 1.35
        if self.glyph == "dot":
            self._draw_dot(p, t, color)
            return
        if self.glyph == "gear":
            self._draw_gear(p, t, color, w)
            return
        if self.glyph == "loupe":
            self._draw_loupe(p, color, w * 0.8)
            return
        if self.glyph == "clock":
            self._draw_clock(p, color, w * 0.8)
            return
        if self.glyph == "repeat":
            self._draw_repeat(p, color, w * 0.8)
            return
        if self.glyph == "eraser":
            self._draw_eraser(p, t, color, w * 0.75)
            return
        if self.glyph == "pencil":
            self._draw_pencil(p, t, color, w * 0.75)
            return
        if self.glyph == "calendar":
            self._draw_calendar(p, t, color, w * 0.75)
            return
        if self.glyph == "minimize":
            strokes = [((m, H * 0.6), (W - m, H * 0.56))]
        elif self.glyph in ("plus", "minus"):
            # do tamanho da caixa de seleção, que ele espelha
            q = min(W, H) * 0.2
            c = W / 2 + 0.3
            strokes = [((q, H * 0.52), (W - q, H * 0.48))]
            if self.glyph == "plus":
                strokes.append(((c, q), (c - 0.4, H - q)))
            w *= 0.85
        else:
            strokes = [((m, m), (W - m, H - m)), ((W - m, m * 1.05), (m * 1.05, H - m))]
        for k, (a, b) in enumerate(strokes):
            pts = wobble_line(*a, *b, self.seed("g", k), 0.35, 10, step=1.2)
            fill_ink(p, pts, w, self.seed("gw", k), color, taper=3, min_ratio=0.4)

    def _draw_dot(self, p, t, color):
        """Ponto cheio, levemente torto, com contorno de tinta mais escura."""
        W, H = self.width(), self.height()
        r = min(W, H) * 0.42
        pts = hand_ellipse(W / 2, H / 2, r, r * 0.93, self.seed("dot"))
        path = QPainterPath(QPointF(*pts[0]))
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        p.fillPath(path, color)
        fill_ink(p, pts, t.stroke("ink", 1.5) * 0.55, self.seed("dw"), color.darker(150),
                 taper=3, min_ratio=0.5)

    def _draw_loupe(self, p, color, w):
        """Lupa: lente redonda à mão e o cabo em diagonal."""
        W, H = self.width(), self.height()
        r = min(W, H) * 0.3
        cx, cy = W * 0.42, H * 0.42
        lens = hand_ellipse(cx, cy, r, r * 0.96, self.seed("lens"))
        fill_ink(p, lens, w, self.seed("lw"), color, taper=4, min_ratio=0.5)
        a = r * 0.72
        pts = wobble_line(cx + a, cy + a, W * 0.9, H * 0.9, self.seed("h"), 0.25, 8, step=1.0)
        fill_ink(p, pts, w * 1.35, self.seed("hw"), color, taper=1.5, min_ratio=0.6)

    def _draw_repeat(self, p, color, w):
        """↻: uma volta quase inteira, à mão, terminando numa ponta de seta."""
        W, H = self.width(), self.height()
        cx, cy, r = W / 2, H / 2 + 0.3, min(W, H) * 0.34
        a0, a1 = -1.15, -1.15 + 2 * math.pi * 0.76       # começa perto das 2h, sentido horário
        n = 28
        pts = []
        for k in range(n + 1):
            a = a0 + (a1 - a0) * k / n
            rr = r * (1 + 0.05 * fbm1(self.seed("arc"), k * 0.35))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        fill_ink(p, pts, w, self.seed("aw"), color, taper=3, min_ratio=0.5)
        # ponta cheia, seguindo o traço: com dois risquinhos ela sumia no arco (parecia uma
        # ferradura), e no menu o símbolo tem de se explicar sozinho
        ex, ey = pts[-1]
        a = a1 + 0.22                                     # a ponta acompanha a curva
        tx, ty = -math.sin(a), math.cos(a)
        L, B = r * 0.78, r * 0.56
        head = [(ex + tx * L, ey + ty * L), (ex - ty * B, ey + tx * B), (ex + ty * B, ey - tx * B)]
        path = QPainterPath(QPointF(*head[0]))
        for q in head[1:]:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        p.fillPath(path, color)

    def _draw_eraser(self, p, t, color, w):
        """Borracha deitada na diagonal: corpo à mão, a ponta (que encosta no papel) com
        aguada colorida, a divisa da cinta e dois farelos embaixo da ponta."""
        cfg = t.section("erase")
        W, H = self.width(), self.height()
        L, T = W * 0.8, H * 0.38
        tip = float(cfg.get("tipFraction", 0.38))
        p.save()
        p.translate(W * 0.53, H * 0.44)
        p.rotate(float(cfg.get("iconAngle", -35)))
        x0, y0 = -L / 2, -T / 2
        wash = QPainterPath()
        wash.addRoundedRect(QRectF(x0 + 0.4, y0 + 0.4, L * tip, T - 0.8), 1.2, 1.2)
        tc = QColor(cfg.get("tipColor", "#E58C86"))
        tc.setAlphaF(float(cfg.get("tipOpacity", 0.6)))
        p.fillPath(wash, tc)
        for k, st in enumerate(rough_rect(x0, y0, L, T, self.seed("body"), amp=0.25,
                                          overshoot=0.5, jitter=0.3, step=1.5)):
            fill_ink(p, st, w, self.seed("bw", k), color, taper=1.5, min_ratio=0.6, var=0.1)
        xd = x0 + L * tip
        pts = wobble_line(xd, y0 + 0.3, xd + 0.3, y0 + T - 0.3, self.seed("band"), 0.12, 5, step=0.8)
        fill_ink(p, pts, w * 0.85, self.seed("bandw"), color, taper=1, min_ratio=0.6)
        p.restore()
        # farelos: dois tracinhos curtos embaixo da ponta
        for k, (ax, ay, bx, by) in enumerate(((0.16, 0.86, 0.3, 0.84), (0.38, 0.92, 0.47, 0.91))):
            pts = wobble_line(W * ax, H * ay, W * bx, H * by, self.seed("crumb", k), 0.1, 4, step=0.7)
            fill_ink(p, pts, w * 0.8, self.seed("cw", k), color, taper=1, min_ratio=0.5)

    @staticmethod
    def _wash(p, t, name, pts):
        """Aguada (theme "glyph": <name>Color, <name>Opacity) dentro do polígono."""
        cfg = t.section("glyph")
        c = QColor(cfg.get(name + "Color", "#E3B23C"))
        c.setAlphaF(float(cfg.get(name + "Opacity", 0.6)))
        path = QPainterPath(QPointF(*pts[0]))
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
        path.closeSubpath()
        p.fillPath(path, c)

    def _draw_pencil(self, p, t, color, w):
        """Lápis na diagonal, escrevendo para baixo e para a esquerda: corpo com aguada,
        ponta afiada com o grafite e a divisa da borrachinha."""
        s = min(self.width(), self.height())
        L, T = s * 0.98, s * 0.27
        p.save()
        p.translate(self.width() * 0.52, self.height() * 0.48)
        p.rotate(-45)
        x0, x1, h = -L / 2, L / 2, T / 2
        cone = x0 + L * 0.26
        self._wash(p, t, "pencil", [(cone, -h), (x1, -h), (x1, h), (cone, h)])
        lines = [(x0, 0, cone, -h), (cone, -h, x1, -h), (x1, -h, x1, h), (x1, h, cone, h),
                 (cone, h, x0, 0), (cone, -h, cone, h), (x1 - L * 0.17, -h, x1 - L * 0.17, h)]
        for k, seg in enumerate(lines):
            pts = wobble_line(*seg, self.seed("pencil", k), 0.2, 8, step=1.0)
            fill_ink(p, pts, w, self.seed("pw", k), color, taper=1, min_ratio=0.65, var=0.1)
        lead = wobble_line(x0, 0, x0 + L * 0.1, 0, self.seed("lead"), 0.05, 4, step=0.7)
        fill_ink(p, lead, w * 1.9, self.seed("lw"), color, taper=1, min_ratio=0.7)
        p.restore()

    def _draw_calendar(self, p, t, color, w):
        """Folhinha de parede: cabeçalho com aguada, duas argolas e os dias."""
        W, H = self.width(), self.height()
        s = min(W, H)
        bw, bh = s * 0.76, s * 0.7
        x0, y0 = (W - bw) / 2, (H - bh) / 2 + s * 0.06
        yh = y0 + bh * 0.3
        self._wash(p, t, "calendar", [(x0, y0), (x0 + bw, y0), (x0 + bw, yh), (x0, yh)])
        for k, st in enumerate(rough_rect(x0, y0, bw, bh, self.seed("page"), amp=0.25,
                                          overshoot=0.5, jitter=0.3)):
            fill_ink(p, st, w, self.seed("cw", k), color, taper=1.5, min_ratio=0.6, var=0.1)
        lines = [(x0, yh, x0 + bw, yh)]
        lines += [(x0 + bw * f, y0 - s * 0.1, x0 + bw * f, y0 + s * 0.07) for f in (0.28, 0.72)]
        for k, seg in enumerate(lines):
            pts = wobble_line(*seg, self.seed("cl", k), 0.15, 8, step=1.0)
            fill_ink(p, pts, w * (0.85 if k == 0 else 1.2), self.seed("clw", k), color, taper=1, min_ratio=0.65)
        r = s * 0.04
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        for fy in (0.5, 0.77):
            for fx in (0.23, 0.5, 0.77):
                p.drawEllipse(QPointF(x0 + bw * fx, y0 + bh * fy), r, r)

    def _draw_clock(self, p, color, w):
        """Relógio: mostrador à mão e dois ponteiros."""
        W, H = self.width(), self.height()
        cx, cy, r = W / 2, H / 2, min(W, H) * 0.38
        face = hand_ellipse(cx, cy, r, r * 0.97, self.seed("face"))
        fill_ink(p, face, w, self.seed("fw"), color, taper=4, min_ratio=0.5)
        for k, (dx, dy) in enumerate(((0.0, -0.62), (0.5, 0.12))):
            pts = wobble_line(cx, cy, cx + dx * r, cy + dy * r, self.seed("hand", k), 0.15, 6, step=0.8)
            fill_ink(p, pts, w * 1.1, self.seed("hw", k), color, taper=1.5, min_ratio=0.6)

    def _draw_gear(self, p, t, color, w):
        """Engrenagem à mão: anel, dentes curtos e o furo do meio."""
        W, H = self.width(), self.height()
        cx, cy, R = W / 2, H / 2, min(W, H) * 0.34
        rng = Rng(self.seed("gear"))
        ring = hand_ellipse(cx, cy, R * 0.68, R * 0.66, self.seed("ring"), overlap=0.35)
        fill_ink(p, ring, w * 0.9, self.seed("rw"), color, taper=6, min_ratio=0.5)
        hub = hand_ellipse(cx, cy, R * 0.26, R * 0.25, self.seed("hub"), overlap=0.25)
        fill_ink(p, hub, w * 0.8, self.seed("hw"), color, taper=4, min_ratio=0.5)
        base = rng.uniform(0, math.pi / 8)
        for k in range(8):
            a = base + k * math.pi / 4 + rng.uniform(-0.06, 0.06)
            r0, r1 = R * 0.7, R * rng.uniform(1.02, 1.12)
            pts = wobble_line(cx + r0 * math.cos(a), cy + r0 * math.sin(a),
                              cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                              self.seed("t", k), 0.2, 6, step=1.0)
            fill_ink(p, pts, w * 1.5, self.seed("tw", k), color, taper=1.5, min_ratio=0.7)


@QmlElement
class InkArrow(InkItem):
    """Seta de navegação (‹ ›)."""
    DEFAULT_TONE = "inkMuted"
    directionChanged = Signal()
    direction = Property(int, **_prop("_direction", "directionChanged", 1), notify=directionChanged)

    def draw(self, p, t):
        W, H = self.width(), self.height()
        d = 1 if self.direction >= 0 else -1
        cx = W / 2
        a = (cx - d * W * 0.16, H * 0.24)
        b = (cx + d * W * 0.18, H * 0.5)
        c = (cx - d * W * 0.16, H * 0.76)
        pts = wobble_line(*a, *b, self.seed("a"), 0.3, 10, step=1.2)
        pts += wobble_line(*b, *c, self.seed("b"), 0.3, 10, step=1.2)[1:]
        fill_ink(p, pts, t.stroke("ink", 1.5) * 1.4, self.seed("w"), t.color(self.tone),
                 taper=3, min_ratio=0.4)


# ---------------------------------------------------------------- texto

class _LinkPainter(QSyntaxHighlighter):
    """Pinta os links de um documento, sem mudar o texto."""

    def __init__(self, doc, color):
        super().__init__(doc)
        self.ink = QColor(color)

    def highlightBlock(self, text):
        for link in find_links(text):
            f = QTextCharFormat()
            f.setForeground(self.ink)
            f.setFontUnderline(True)
            self.setFormat(link["start"], link["end"] - link["start"], f)


@QmlElement
class LinkInk(QObject):
    """Links na cor da tinta de link num TextEdit: LinkInk { document: campo.textDocument }."""
    documentChanged = Signal()
    colorChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._doc, self._color, self._painter = None, "#1F62B0", None

    def _set_document(self, doc):
        self._doc = doc
        self._painter = _LinkPainter(doc.textDocument(), self._color) if doc else None
        self.documentChanged.emit()

    def _set_color(self, color):
        if color == self._color:
            return
        self._color = color
        if self._painter:
            self._painter.ink = QColor(color)
            self._painter.rehighlight()
        self.colorChanged.emit()

    document = Property(QQuickTextDocument, lambda self: self._doc, _set_document, notify=documentChanged)
    color = Property(str, lambda self: self._color, _set_color, notify=colorChanged)
