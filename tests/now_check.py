"""A linha da hora atual e as linhas por hora (1 a 4), na janela de verdade (offscreen). Num
processo próprio (test_now.py), como o drag_check.py. NOW_SHOTS=<pasta> grava fotos."""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ.update(AGENDA_HOME=tmp.name, AGENDA_GOOGLE_CLIENT="", QT_QPA_PLATFORM="offscreen")

from PySide6.QtCore import QMetaObject, QObject, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import qmlContext  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda.data import Repository  # noqa: E402
from agenda.paperkit import items as kit  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
DAY = date.today().isoformat()
fails = []
painted = []
_draw = kit.NowStroke.draw
kit.NowStroke.draw = lambda self, p, t: (painted.append(1), _draw(self, p, t))[1]


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)


svc = AgendaService(Repository(DB))
ids = {"cafe": svc.add(DAY, "Café", "07:00"), "remedio": svc.add(DAY, "Remédio", "07:15"),
       "aula": svc.add(DAY, "Aula", "09:00", "09:45"), "reuniao": svc.add(DAY, "Reunião", "10:00", "12:00")}


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Agenda")
    wait = lambda ms=80: QTest.qWait(ms)  # noqa: E731
    wait(300)
    page = win.findChild(QQuickItem, "agendaPage")
    now, timer = win.findChild(QQuickItem, "nowStroke"), win.findChild(QObject, "nowTimer")
    ctx, found = qmlContext(win), {}
    while ctx:
        for n in ("agenda", "prefs", "shell"):
            found.setdefault(n, None)
            found[n] = found[n] or ctx.contextProperty(n)
        ctx = ctx.parentContext()
    agenda, prefs, shell = found["agenda"], found["prefs"], found["shell"]

    def at(minute):
        page.setProperty("fakeMinute", minute)
        QMetaObject.invokeMethod(page, "tickNow"); wait(30)

    def walk(it):
        yield it
        for c in it.childItems():
            yield from walk(c)

    def shot(name):
        if os.environ.get("NOW_SHOTS"):
            wait(200)
            win.grabWindow().save(str(Path(os.environ["NOW_SHOTS"]) / name))

    def mid():
        return now.y() + now.height() / 2

    ppm = lambda: page.property("pitch") / agenda.property("minutesPerLine")  # noqa: E731
    first = page.property("firstLineY")
    unit = 1 / (shell.property("scale") * win.devicePixelRatio())

    # 1. no lugar, por baixo de tudo
    at(11 * 60 + 20)
    check("no lugar da hora (até meio pixel)", abs(mid() - (first + 320 * ppm())) <= unit / 2 + 0.01)
    check("é a primeira coisa na pauta: fica sob as linhas e o texto", now.parentItem().childItems()[0] == now)
    # 2. anda de pixel em pixel, sem pintar de novo
    win.grabWindow(); n = len(painted)
    check("um passo do relógio por pixel", abs(timer.property("interval") - min(60000, 60000 * unit / ppm())) < 2)
    ys = []
    for k in range(90):
        at(680 + k); ys.append(now.y())
        if k % 30 == 0:
            win.grabWindow()
    steps = {round((b - a) / unit, 2) for a, b in zip(ys, ys[1:])}
    check("nunca pula mais de 1 pixel por minuto", steps <= {0.0, 1.0})
    check("andar não repinta", len(painted), n)
    # 3. fora da faixa, em outro dia e nas preferências: some ou para
    at(5 * 60)
    check("antes do horário do dia: não aparece", now.isVisible(), False)
    at(680)
    check("de volta", now.isVisible())
    agenda.shiftDay(1); wait()
    check("outro dia: some e para", (now.isVisible(), timer.property("running")), (False, False))
    agenda.goToday(); wait()
    check("hoje: volta", (now.isVisible(), timer.property("running")), (True, True))
    page.setProperty("settingsOpen", True); wait()
    check("nas preferências: para", timer.property("running"), False)
    page.setProperty("settingsOpen", False); wait()
    win.hide(); wait()
    check("janela escondida: para", timer.property("running"), False)
    win.show(); wait(200)
    check("janela de volta: anda", timer.property("running"))
    # 4. de 1 a 4 linhas por hora
    for n, mpl in ((1, 60), (3, 20), (4, 15), (2, 30)):
        prefs.setProperty("linesPerHour", n); wait(200)
        at(680)
        check(f"{n} por hora: linhas e minutos", (agenda.property("lineCount"), agenda.property("minutesPerLine")), (18 * n, mpl))
        check(f"{n} por hora: a linha da hora acompanha", abs(mid() - (first + 320 * ppm())) <= unit / 2 + 0.01)
        check(f"{n} por hora: blocos", sorted(b["title"] for b in agenda.property("blocks")),
              ["Reunião"] if n == 1 else ["Aula", "Reunião"])
        page.setProperty("scrollY", 0); shot(f"lph{n}.png")
    # 4b. ao abrir a janela, a linha fica a 25% do topo (75% de altura), no dia de hoje
    def where():                                  # 0 = topo do que se vê, 1 = pé
        return (mid() - first - page.property("scrollY")) / page.property("room")

    def reopen(minute, how="hide"):
        page.setProperty("scrollY", 0)
        win.hide() if how == "hide" else win.showMinimized()
        wait()
        page.setProperty("fakeMinute", minute)
        win.show() if how == "hide" else win.showNormal()
        wait(150)
    prefs.setProperty("linesPerHour", 4); wait(200)
    line = page.property("pitch") / page.property("room")
    for how in ("hide", "minimize"):
        for minute in (11 * 60, 14 * 60 + 37):
            reopen(minute, how)
            check(f"abrir ({how}) às {minute // 60} h: a 25% do topo", abs(where() - 0.25) <= line / 2 + 0.001)
    reopen(6 * 60 + 30)
    check("começo do dia: fica onde der, no topo", (page.property("scrollY"), where() < 0.25), (0, True))
    reopen(23 * 60 + 30)
    check("fim do dia: rola até o fim", (round(page.property("scrollY")), 0.25 < where() <= 1),
          (round(page.property("maxScroll")), True))
    agenda.shiftDay(3); wait()
    reopen(11 * 60)
    check("fechada em outro dia: abre em hoje", (agenda.property("isToday"), now.isVisible(), abs(where() - 0.25) <= line / 2 + 0.001),
          (True, True, True))
    agenda.shiftDay(1); wait()
    blank = next(i for i in walk(page) if i.property("cursorPosition") is not None and i.isVisible() and i.isEnabled())
    blank.forceActiveFocus(); QTest.keyClick(win, "a"); wait()
    reopen(11 * 60)
    check("com texto pela metade: não troca de dia", agenda.property("isToday"), False)
    QTest.keyClick(win, Qt.Key_Escape); wait(); page.forceActiveFocus(); agenda.goToday(); wait()

    # 5. com 4: escrever e arrastar valem 15 min
    prefs.setProperty("linesPerHour", 4); wait(200)
    page.setProperty("scrollY", 0)
    agenda.setSlotTitle(6, "Nova"); wait()                  # 06:00 + 6 × 15
    check("escrever na linha das 07:30", [i["start_time"] for i in svc.day_items(DAY) if i["title"] == "Nova"], ["07:30"])
    body = next(i for i in walk(win.contentItem()) if i.objectName() == "bodyArea" and i.isVisible()
                and i.parentItem().property("title") == "Nova")
    a = body.mapToScene(QPointF(12, body.height() / 2)).toPoint()
    step = round(page.property("pitch") * shell.property("scale"))
    QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, a); wait(20)
    for k in range(1, 9):
        QTest.mouseMove(win, a + QPoint(0, step * k // 8)); wait(8)
    QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, a + QPoint(0, step)); wait()
    check("arrastar uma linha = 15 min", [i["start_time"] for i in svc.day_items(DAY) if i["title"] == "Nova"], ["07:45"])


def fake_exec(*_):
    try:
        script()
    except Exception:
        import traceback
        traceback.print_exc()
        fails.append("exceção")
    return 1 if fails else 0


QApplication.exec = fake_exec
import main  # noqa: E402

sys.argv = ["main.py", "--db", DB, "--scale", os.environ.get("NOW_SCALE", "1.0"), "--software"]
code = main.main()
sys.stdout.flush(); sys.stderr.flush()
os._exit(1 if fails or code else 0)
