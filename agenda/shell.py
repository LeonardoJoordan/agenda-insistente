"""Comportamento de "app flutuante": escala, posição, máscara de cliques,
menu (botão direito e bandeja), "sempre no topo" e o "pular na tela" dos lembretes."""
from __future__ import annotations

import logging

log = logging.getLogger("agenda.shell")

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSettings, Qt, QTimer, Property, Signal, Slot
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

MIN_SCALE, MAX_SCALE = 0.5, 1.8
SCALE_PRESETS = [0.7, 0.85, 1.0, 1.15, 1.3]


class WindowShell(QObject):
    scaleChanged = Signal()
    renderScaleChanged = Signal()
    alwaysOnTopChanged = Signal()
    popupActiveChanged = Signal()
    userSawWindow = Signal()          # o usuário ativou a janela (clicou, abriu)
    # todo clique na janela, antes de chegar a qualquer item (coordenadas da cena):
    # serve para "clicou fora" (fechar post-it, recolher um bloco aberto)
    windowPressed = Signal(float, float)

    def __init__(self, controller, canvas_w: float, canvas_h: float, *, scale: float | None = None,
                 use_mask: bool = True, use_tray: bool = True, persist: bool = True, parent=None):
        super().__init__(parent)
        self._controller = controller
        self._canvas = (canvas_w, canvas_h)
        self._use_mask = use_mask
        self._use_tray = use_tray
        self._persist = persist
        self._settings = QSettings()
        self._win = None
        self._region: QRegion | None = None
        self._tray: QSystemTrayIcon | None = None
        self._popup = False

        saved = float(self._settings.value("scale", 0) or 0) if persist else 0.0
        s = scale or saved or self._default_scale()
        self._scale = self._clamp(s)
        self._render_scale = self._scale
        self._top = bool(self._settings.value("alwaysOnTop", False, type=bool)) if persist else False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save_position)

    # ---- propriedades -------------------------------------------------
    @staticmethod
    def _clamp(s: float) -> float:
        return round(max(MIN_SCALE, min(MAX_SCALE, float(s))), 3)

    def _default_scale(self) -> float:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return 1.0
        geo = screen.availableGeometry()
        return min(1.0, 0.92 * geo.height() / self._canvas[1], 0.92 * geo.width() / self._canvas[0])

    def _get_scale(self):
        return self._scale

    def _set_scale(self, s):
        s = self._clamp(s)
        if s != self._scale:
            self._scale = s
            self.scaleChanged.emit()
            if self._persist:
                self._settings.setValue("scale", s)

    def _get_render_scale(self):
        return self._render_scale

    def _set_render_scale(self, s):
        if s != self._render_scale:
            self._render_scale = s
            self.renderScaleChanged.emit()

    def _get_top(self):
        return self._top

    def _set_top(self, on):
        on = bool(on)
        if on != self._top:
            self._top = on
            self.alwaysOnTopChanged.emit()
            if self._persist:
                self._settings.setValue("alwaysOnTop", on)
            if hasattr(self, "_act_top"):
                self._act_top.setChecked(on)

    def _get_popup(self):
        return self._popup

    def _set_popup(self, on: bool) -> None:
        if on != self._popup:
            self._popup = on
            self.popupActiveChanged.emit()

    scale = Property(float, _get_scale, _set_scale, notify=scaleChanged)
    # Enquanto True, a janela fica por cima de tudo (lembrete). Cai assim que o
    # usuário interage com ela ou minimiza.
    popupActive = Property(bool, _get_popup, notify=popupActiveChanged)
    renderScale = Property(float, _get_render_scale, _set_render_scale, notify=renderScaleChanged)
    alwaysOnTop = Property(bool, _get_top, _set_top, notify=alwaysOnTopChanged)

    # ---- janela -------------------------------------------------------
    def attach(self, window) -> None:
        self._win = window
        self._restore_position()
        window.activeChanged.connect(self._on_active_changed)
        window.installEventFilter(self)
        window.xChanged.connect(self._save_timer.start)
        window.yChanged.connect(self._save_timer.start)
        QApplication.instance().aboutToQuit.connect(self._save_position)
        if self._region is not None:
            window.setMask(self._region)
        self._build_menu()
        if self._use_tray:
            self._build_tray()
        window.show()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._win and event.type() == QEvent.MouseButtonPress:
            pos = event.position()
            self.windowPressed.emit(pos.x(), pos.y())
        return False     # só observa: o clique segue normalmente

    def _restore_position(self) -> None:
        w = self._win
        x = self._settings.value("x", None) if self._persist else None
        y = self._settings.value("y", None) if self._persist else None
        if x is not None and y is not None:
            x, y = int(x), int(y)
            for screen in QGuiApplication.screens():
                if screen.availableGeometry().adjusted(-50, -50, 50, 50).contains(x + 60, y + 60):
                    w.setPosition(x, y)
                    return
        geo = QGuiApplication.primaryScreen().availableGeometry()
        w.setPosition(geo.x() + (geo.width() - w.width()) // 2,
                      geo.y() + max(0, (geo.height() - w.height()) // 2))

    def _save_position(self) -> None:
        if self._persist and self._win is not None:
            self._settings.setValue("x", self._win.x())
            self._settings.setValue("y", self._win.y())

    @Slot("QVariantList")
    def setMask(self, rects) -> None:
        region = QRegion()
        for r in rects:
            rr = r.toAlignedRect() if isinstance(r, QRectF) else QRect(r)
            region = region.united(QRegion(rr))
        self._region = region
        if self._use_mask and self._win is not None:
            self._win.setMask(region)

    def mask_region(self) -> QRegion | None:
        return self._region

    # ---- menu e bandeja -----------------------------------------------
    def _build_menu(self) -> None:
        m = QMenu()
        m.addAction("Ir para hoje", self._controller.goToday)
        m.addSeparator()
        self._act_top = QAction("Sempre no topo", m, checkable=True)
        self._act_top.setChecked(self._top)
        self._act_top.toggled.connect(self._set_top)
        m.addAction(self._act_top)
        sizes = m.addMenu("Tamanho")
        group = QActionGroup(sizes)
        for s in SCALE_PRESETS:
            a = QAction(f"{round(s * 100)}%", sizes, checkable=True)
            a.triggered.connect(lambda _=False, v=s: self._set_scale(v))
            group.addAction(a)
            sizes.addAction(a)
        sizes.aboutToShow.connect(lambda: [a.setChecked(abs(SCALE_PRESETS[i] - self._scale) < 0.01)
                                           for i, a in enumerate(group.actions())])
        m.addSeparator()
        if self._use_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._act_vis = m.addAction("Ocultar", self.toggleVisible)
            m.aboutToShow.connect(lambda: self._act_vis.setText(
                "Ocultar" if self._win.isVisible() else "Mostrar"))
        else:
            m.addAction("Minimizar", lambda: self._win.showMinimized())
        m.addAction("Encerrar a agenda", self.quitApp)
        self._menu = m

    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(_tray_icon(), self)
        tray.setToolTip("Agenda")
        tray.setContextMenu(self._menu)
        tray.activated.connect(lambda reason: self.toggleVisible()
                               if reason == QSystemTrayIcon.Trigger else None)
        tray.show()
        self._tray = tray

    @Slot()
    def quitApp(self) -> None:
        self._save_position()
        QApplication.quit()

    @Slot()
    def hideToTray(self) -> None:
        """O × da folha: a agenda some da tela e fica na bandeja, ainda rodando
        (os lembretes continuam). Encerrar de verdade é pelo menu da bandeja.
        Sem bandeja no sistema, minimiza (esconder deixaria o app inalcançável)."""
        self._set_popup(False)
        if self._tray is None:
            self._win.showMinimized()
            return
        self._win.hide()
        if self._persist and not self._settings.value("trayHintShown", False, type=bool):
            self._settings.setValue("trayHintShown", True)
            self._tray.showMessage("A agenda continua aqui",
                                   "Ela segue na bandeja e volta sozinha quando houver tarefas. "
                                   "Para encerrar, use o menu deste ícone.",
                                   QSystemTrayIcon.Information, 6000)

    @Slot()
    def minimizeApp(self) -> None:
        self._set_popup(False)
        self._win.showMinimized()   # volta pela barra de tarefas (ou pelo ícone da bandeja)

    @Slot(str)
    def popUp(self, why: str = "") -> None:
        """Pula na tela: restaura se estiver minimizada/oculta, fica por cima e
        pede o foco. Gerenciadores de janela podem negar o foco (prevenção de
        roubo de foco); o "por cima" garante que ela seja vista mesmo assim."""
        w = self._win
        if w is None:
            return
        # o motivo pode ter o título da tarefa: no arquivo vai só que apareceu
        log.info("lembrete: a agenda apareceu")
        log.debug("lembrete: %s", why)
        self._set_popup(True)
        if not w.isVisible() or w.visibility() == w.Visibility.Minimized:
            w.showNormal()
        w.raise_()
        w.requestActivate()
        if w.isActive():                 # já estava em foco: nada a esperar
            QTimer.singleShot(1500, lambda: self._set_popup(False))

    def _on_active_changed(self) -> None:
        if self._win.isActive():
            self._set_popup(False)
            self.userSawWindow.emit()

    @Slot()
    def showMenu(self) -> None:
        self._menu.popup(QCursor.pos())

    @Slot()
    def toggleVisible(self) -> None:
        if self._win.isVisible():
            self._win.hide()
        else:
            self._win.show()
            self._win.raise_()
            self._win.requestActivate()


def _tray_icon() -> QIcon:
    from .paths import ROOT
    d = ROOT / "assets" / "icons"
    icon = QIcon()
    for name in ("agenda-insistente-256.png", "agenda-insistente.png"):
        if (d / name).exists():
            icon.addFile(str(d / name))
    if not icon.isNull():
        return icon
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#55514C"), 3))
    p.setBrush(QColor("#FBF6EA"))
    p.drawRoundedRect(14, 6, 42, 52, 3, 3)
    p.setPen(QPen(QColor("#A39A8B"), 2))
    for y in range(20, 52, 8):
        p.drawLine(22, y, 50, y)
    p.setPen(QPen(QColor("#55514C"), 3))
    for y in range(12, 56, 9):
        p.drawArc(6, y - 3, 14, 7, 0, 180 * 16)
    p.end()
    return QIcon(pm)
