"""Arrastar tarefas com mouse simulado, na janela de verdade (offscreen). Roda num processo
próprio (test_drag.py): abre o main.py com um banco temporário e troca o laço de eventos
pelo roteiro. Com DRAG_SHOTS=<pasta>, grava fotos no meio dos arrastos."""
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ.update(AGENDA_HOME=tmp.name, AGENDA_GOOGLE_CLIENT="", QT_QPA_PLATFORM="offscreen")

from PySide6.QtCore import QObject, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda.data import Repository  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows: → não existe no cp1252
today = date.today()
DAY = today.isoformat()
fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)


def seed():
    svc = AgendaService(Repository(DB))
    ids = {"cafe": svc.add(DAY, "Café", "07:00"),
           "remedio": svc.add(DAY, "Remédio", "08:15"),
           "reuniao": svc.add(DAY, "Reunião", "10:00", "12:00"),
           "serie": svc.add(DAY, "Diária", "14:00")}
    ids = {k: (v["id"] if isinstance(v, dict) else v) for k, v in ids.items()}
    svc.set_repeat(ids["serie"], {"freq": "daily"})
    return ids


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.objectName() or w.title() == "Agenda")
    svc = AgendaService(Repository(DB))
    td = win.findChild(QObject, "taskDrag")
    ask = win.findChild(QObject, "scopeAsk")
    wait = lambda ms=60: QTest.qWait(ms)  # noqa: E731
    wait(300)
    page = win.findChild(QQuickItem, "agendaPage")

    def walk(it):
        yield it
        for c in it.childItems():
            yield from walk(c)

    def areas(name):
        return [i for i in walk(win.contentItem()) if i.objectName() == name and i.isVisible()]

    def at(item, fx=0.5, fy=0.5, dx=None):
        x = dx if dx is not None else item.width() * fx
        return item.mapToScene(QPointF(x, item.height() * fy)).toPoint()

    def editor_of(title, name="bodyArea"):
        for a in areas(name):
            p = a.parentItem()
            if (p.property("title") or "") == title:
                return a
        raise LookupError(title)

    def block_area(name):
        return areas(name)[0]

    def press(p):
        QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
        wait(20)

    def glide(a, b, steps=8):
        for i in range(1, steps + 1):
            QTest.mouseMove(win, QPoint(a.x() + (b.x() - a.x()) * i // steps,
                                        a.y() + (b.y() - a.y()) * i // steps))
            wait(8)

    def drop(p):
        QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
        wait(80)

    def drag(a, b, before_drop=None):
        press(a); glide(a, b)
        if before_drop:
            before_drop()
        drop(b)

    def shot(name):
        if os.environ.get("DRAG_SHOTS"):
            wait(80)
            win.grabWindow().save(str(Path(os.environ["DRAG_SHOTS"]) / name))

    cal = td.property("calendar")

    def cell(iso):
        """Centro da célula do dia, na janela (o mês dele precisa estar à vista)."""
        d = date.fromisoformat(iso)
        offset = (d.replace(day=1).weekday() + 1) % 7
        i = offset + d.day - 1
        g = lambda n: cal.property(n)  # noqa: E731
        return cal.mapToScene(QPointF(g("gridX") + (i % 7 + .5) * g("cellW"),
                                      g("gridY") + (i // 7 + .5) * g("cellH"))).toPoint()

    T = lambda k: svc.task(ids[k])  # noqa: E731

    def refresh():
        qml_object(win, "agenda").refreshExternal()
        wait(100)

    gap2 = lambda: wait(QGuiApplication.styleHints().mouseDoubleClickInterval() + 80)  # noqa: E731
    scale = td.width() and page.mapToScene(QPointF(1, 0)).x() - page.mapToScene(QPointF(0, 0)).x()
    pitch = page.property("pitch") * scale

    # 0. o cursor avisa o que dá para fazer: mão aberta = mover, ↕ = esticar
    def cursor(p=None):
        if p is not None:
            QTest.mouseMove(win, p - QPoint(2, 0)); wait(20)
            QTest.mouseMove(win, p); wait(30)
        return win.cursor().shape()

    HAND, FIST, VER, POINT = (Qt.OpenHandCursor, Qt.ClosedHandCursor, Qt.SizeVerCursor, Qt.PointingHandCursor)
    for t in ("Café", "Diária"):
        e = editor_of(t)
        check(f"cursor na linha {t}: ↕, mão, ↕",
              [cursor(at(e, dx=30, fy=f)) for f in (.06, .5, .95)], [VER, HAND, VER])
    check("cursor no horário da linha", cursor(at(areas("timeArea")[0])), POINT)
    check("cursor no bloco: ↕, mão, horário, ↕",
          [cursor(at(block_area("resizeTop"))), cursor(at(block_area("titleArea"))),
           cursor(at(areas("blockTime")[0])), cursor(at(block_area("resizeBottom")))], [VER, HAND, POINT, VER])
    a = at(editor_of("Café"), dx=30, fy=.95)
    press(a); glide(a, a + QPoint(0, round(2 * pitch)))
    check("cursor esticando a linha", cursor(), VER)
    glide(a + QPoint(0, round(2 * pitch)), a); drop(a)
    a = at(block_area("resizeBottom"))
    press(a); glide(a, a + QPoint(0, round(2 * pitch)))
    check("cursor esticando o bloco", cursor(), VER)
    glide(a + QPoint(0, round(2 * pitch)), a); drop(a)
    for e in (editor_of("Café"), block_area("titleArea"), areas("blockTime")[0]):
        a = at(e, dx=10)
        press(a); glide(a, a + QPoint(0, round(3 * pitch)))
        check("cursor movendo: mão fechada", cursor(), FIST)
        glide(a + QPoint(0, round(3 * pitch)), a); drop(a)
    check("ir e voltar não muda nada", (T("cafe")["start_time"], T("reuniao")["start_time"], T("reuniao")["end_time"]),
          ("07:00", "10:00", "12:00"))
    page.setProperty("selectedId", ""); gap2()

    # 1. linha: duas linhas abaixo = 1 h
    a = at(editor_of("Café"), dx=12)
    drag(a, a + QPoint(0, round(2 * pitch)), lambda: shot("linha.png"))
    check("linha: 07:00 → 08:00", T("cafe")["start_time"], "08:00")
    check("linha: mesmo dia", T("cafe")["date"], DAY)

    # 2. guarda os minutos; puxando pelo horário
    t = next(x for x in areas("timeArea") if x.parentItem().property("text") == "08:15")
    a = at(t)
    drag(a, a + QPoint(0, round(pitch)))
    check("linha pelo horário: 08:15 → 08:45", T("remedio")["start_time"], "08:45")
    check("arrastar pelo horário não abre o ajuste",
          win.findChild(QObject, "timeEdit").property("shown"), False)

    # 3. um clique seleciona, sem editar nem mover; dois editam
    sel = lambda: page.property("selectedId")  # noqa: E731

    def click(p):
        press(p); drop(p)

    def dbl(p):
        gap2()                       # não emenda com o clique anterior
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseDClick(win, Qt.LeftButton, Qt.NoModifier, p)
        wait(80)

    def editing():
        f = win.activeFocusItem()
        return (f.property("text") if f and f.property("cursorPosition") is not None else None) or None

    gap2()
    a = at(editor_of("Remédio"), dx=12)
    click(a)
    check("um clique: não edita", editing(), None)
    check("um clique: seleciona", sel(), ids["remedio"])
    shot("selecionada.png")
    QTest.keyClick(win, Qt.Key_Z); wait()
    check("selecionada: digitar não escreve", T("remedio")["title"], "Remédio")
    QTest.keyClick(win, Qt.Key_D, Qt.ControlModifier); wait(100)
    check("selecionada: Ctrl+D conclui", bool(T("remedio")["done"]), True)
    check("selecionada: continua depois de gravar", sel(), ids["remedio"])
    QTest.keyClick(win, Qt.Key_D, Qt.ControlModifier); wait(100)
    QTest.keyClick(win, Qt.Key_Delete); wait(100)
    erase = win.findChild(QObject, "eraseAsk")
    check("selecionada: Delete pergunta", erase.property("shown"), True)
    QTest.keyClick(win, Qt.Key_Escape); wait(250)
    check("desistir de apagar", (erase.property("shown"), T("remedio")["title"], sel()),
          (False, "Remédio", ids["remedio"]))
    QTest.keyClick(win, Qt.Key_Escape); wait()
    check("Esc solta", sel(), "")
    click(a); gap2()
    QTest.keyClick(win, Qt.Key_Return); wait()
    check("Enter edita", (editing(), sel()), ("Remédio", ""))
    b = at(block_area("titleArea"), dx=10)
    click(b)
    check("clicar no bloco seleciona e sai da edição", (editing(), sel()), (None, ids["reuniao"]))
    shot("bloco_selecionado.png")
    dbl(b)
    check("bloco: dois cliques editam", (editing(), sel()), ("Reunião", ""))
    # no corpo do bloco, fora do título
    body = b + QPoint(round(150 * scale), round(pitch * 2))
    click(body)
    check("corpo do bloco: um clique seleciona", (editing(), sel()), (None, ids["reuniao"]))
    dbl(body)
    check("corpo do bloco: dois cliques editam", editing(), "Reunião")
    # dois cliques com outra tarefa em edição e mudada (gravar recria as linhas no meio)
    QTest.keyClick(win, Qt.Key_End); QTest.keyClick(win, Qt.Key_Y)
    dbl(a)
    check("a edição anterior foi gravada", T("reuniao")["title"], "Reuniãoy")
    check("dois cliques editam", editing(), "Remédio")
    svc.update(ids["reuniao"], title="Reunião")
    qml_object(win, "agenda").refreshExternal(); wait(100)
    if editing() != "Remédio":
        dbl(a)
    QTest.keyClick(win, Qt.Key_End)
    QTest.keyClick(win, Qt.Key_X)
    QTest.keyClick(win, Qt.Key_Return)
    wait(80)
    check("edição gravada", T("remedio")["title"], "Remédiox")
    check("clique não move", T("remedio")["start_time"], "08:45")

    # em edição, arrastar seleciona texto e não move
    page.forceActiveFocus(); wait()
    a = at(editor_of("Café"), dx=3)
    dbl(a); gap2()
    glide(a, a + QPoint(30, 0)); press(a); glide(a, a + QPoint(round(40 * scale), round(pitch)))
    check("em edição não arrasta", td.property("phase"), "")
    drop(a + QPoint(30, 0))
    check("em edição seleciona", bool(win.activeFocusItem().property("selectedText")), True)
    page.forceActiveFocus(); wait()

    # 4. calendário: outro dia do mês (ou do próximo, pela seta)
    target = today + timedelta(days=1)
    if target.month != today.month:
        target = None
    if target:
        a = at(editor_of("Café"), dx=12)
        drag(a, cell(target.isoformat()), lambda: (shot("calendario.png"), check("cursor sobre o dia: mão fechada", cursor(), FIST)))
        check("linha → calendário: dia", T("cafe")["date"], target.isoformat())
        check("linha → calendário: horário fica", T("cafe")["start_time"], "08:00")
        a = at(block_area("titleArea"), dx=10)
        drag(a, cell(target.isoformat()), lambda: shot("bloco.png"))
        check("bloco → calendário: dia", T("reuniao")["date"], target.isoformat())
        check("bloco → calendário: horário",
              (T("reuniao")["start_time"], T("reuniao")["end_time"]), ("10:00", "12:00"))
        svc.move(ids["reuniao"], DAY)
        qml_object(win, "agenda").refreshExternal()
        wait(100)

    # clicar fora solta a seleção; série: dois cliques perguntam antes de editar
    gap2()
    click(at(editor_of("Remédiox"), dx=12))
    had = sel()
    click(at(cal, 0.5, 0.06))
    check("clicar fora solta", (bool(had), sel()), (True, ""))
    s = at(editor_of("Diária"), dx=12)
    click(s)
    check("série: um clique não pergunta", (ask.property("shown"), bool(sel())), (False, True))
    QTest.keyClick(win, Qt.Key_D, Qt.ControlModifier); wait(100)
    check("série: gravar muda o id e a seleção acompanha", (bool(sel()), sel().startswith("r:")), (True, False))
    QTest.keyClick(win, Qt.Key_D, Qt.ControlModifier); wait(100)
    dbl(s)
    check("série: dois cliques perguntam", ask.property("shown"), True)
    QTest.keyClick(win, Qt.Key_1); wait(100)
    check("série: respondeu, edita", editing(), "Diária")
    page.forceActiveFocus(); wait()

    # coluna estreita: selecionar não encolhe o texto, e a ponta também edita
    extra = svc.add(DAY, "Curta", "08:45"); extra = extra["id"] if isinstance(extra, dict) else extra
    refresh()
    gap2()
    c = editor_of("Curta")
    w0 = c.width()
    click(at(c, 0.95)); gap2()
    check("coluna estreita: o texto não encolhe", c.width(), w0)
    shot("coluna.png")
    page.setProperty("selectedId", ""); wait()
    dbl(at(c, 0.95))
    check("coluna estreita: dois cliques na ponta editam", editing(), "Curta")
    page.forceActiveFocus()
    svc.delete(extra)
    refresh()

    # 5. soltar no vão, num dia que passou ou no mesmo dia: nada muda
    a = at(editor_of("Remédiox"), dx=12)
    gap = td.mapToScene(QPointF(1000, 405)).toPoint()
    drag(a, gap, lambda: (shot("vao.png"), check("cursor no vão: proibido", cursor(), Qt.ForbiddenCursor)))
    check("vão: nada muda", (T("remedio")["date"], T("remedio")["start_time"]), (DAY, "08:45"))
    drag(a, cell(DAY))
    check("mesmo dia: nada muda", (T("remedio")["date"], T("remedio")["start_time"]), (DAY, "08:45"))
    if today.day > 1:
        drag(a, cell(today.replace(day=1).isoformat()))
        check("dia que passou: recusado", T("remedio")["date"], DAY)

    # 6. Esc no meio desiste, e soltar depois não faz nada
    press(a); glide(a, a + QPoint(0, round(3 * pitch)))
    QTest.keyClick(win, Qt.Key_Escape); wait()
    check("Esc: fase", td.property("phase"), "aborted")
    drop(a + QPoint(0, round(3 * pitch)))
    check("Esc: nada muda", (T("remedio")["start_time"], td.property("phase")), ("08:45", ""))

    # 7. bloco pelo título, na folha: de 5 em 5 min
    t = block_area("titleArea")
    a = at(t, dx=10)
    drag(a, a + QPoint(0, round(2 * pitch)), lambda: shot("bloco_folha.png"))
    check("bloco pelo título: +1 h", (T("reuniao")["start_time"], T("reuniao")["end_time"]), ("11:00", "13:00"))

    # 7b. pelas bordas: o bloco muda só aquele lado; sem puxar é um clique; de lado, move
    R = lambda k: (T(k)["start_time"], T(k)["end_time"])  # noqa: E731
    up, down = lambda p, n: p - QPoint(0, round(n * pitch)), lambda p, n: p + QPoint(0, round(n * pitch))  # noqa: E731
    a = at(block_area("resizeBottom"))
    drag(a, down(a, 1), lambda: check("esticando: página avisada", page.property("resizing") is not None))
    check("bloco, borda de baixo: só o fim", R("reuniao"), ("11:00", "13:30"))
    check("esticou: página livre", page.property("resizing"), None)
    a = at(block_area("resizeTop"))
    drag(a, up(a, 1))
    check("bloco, borda de cima: só o início", R("reuniao"), ("10:30", "13:30"))
    gap2(); page.setProperty("selectedId", ""); wait()
    a = at(block_area("resizeTop"))
    click(a)
    check("clique na borda do bloco seleciona", (sel(), R("reuniao")), (ids["reuniao"], ("10:30", "13:30")))
    dbl(a)
    check("dois cliques na borda editam", editing(), "Reunião")
    page.forceActiveFocus(); wait()
    if target:
        a = at(block_area("resizeBottom"))
        drag(a, cell(target.isoformat()) if abs(cell(target.isoformat()).x() - a.x()) > 60 else a)
        check("bloco pela borda, de lado: move", (T("reuniao")["date"], R("reuniao")),
              (target.isoformat(), ("10:30", "13:30")))
    svc.update(ids["reuniao"], iso=DAY, start="11:00", end="13:00")

    # 7c. a linha também: borda de baixo = fim, de cima = início, e ela vira bloco
    lin = svc.add(DAY, "Linha", "17:00")
    lin = ids["linha"] = lin["id"] if isinstance(lin, dict) else lin
    refresh(); gap2()
    low = lambda t, n="bodyArea": at(editor_of(t, n), dx=12, fy=0.95)  # noqa: E731
    a = low("Linha")
    click(a)
    check("clique na borda da linha seleciona", (sel(), R("linha")[0]), (lin, "17:00"))
    drag(a, down(a, 2), lambda: shot("esticar.png"))
    check("linha, borda de baixo: vira bloco", R("linha"), ("17:00", "18:30"))
    svc.update(lin, start="17:00", end=""); refresh()
    a = at(editor_of("Linha"), dx=12, fy=0.06)
    drag(a, up(a, 1))
    check("linha, borda de cima: começa antes", R("linha"), ("16:30", "17:30"))
    svc.update(lin, start="17:00", end=""); refresh()
    if target:
        drag(low("Linha"), cell(target.isoformat()))
        check("linha pela borda, de lado: move", (T("linha")["date"], R("linha")[0]), (target.isoformat(), "17:00"))
    svc.delete(lin); refresh()

    # 8. tarefa que repete: no horário pergunta; no calendário move só aquele dia
    nxt = (today + timedelta(days=1)).isoformat()
    a = at(editor_of("Diária"), dx=12)
    drag(a, a + QPoint(0, round(2 * pitch)))
    check("série: pergunta o escopo", ask.property("shown"), True)
    shot("serie.png")
    QTest.keyClick(win, Qt.Key_Escape); wait()
    check("série: desistir desfaz", [i["start_time"] for i in svc.day_items(DAY) if i["title"] == "Diária"], ["14:00"])
    check("série: fase limpa", td.property("phase"), "")
    drag(a, a + QPoint(0, round(2 * pitch)))
    QTest.keyClick(win, Qt.Key_1); wait(100)
    day = lambda iso: sorted(i["start_time"] for i in svc.day_items(iso) if i["title"] == "Diária")  # noqa: E731
    check("série: só este dia, 15:00", (day(DAY), day(nxt)), (["15:00"], ["14:00"]))
    if target:
        a = at(editor_of("Diária"), dx=12)
        drag(a, cell(nxt))
        check("série → calendário: sem pergunta", ask.property("shown"), False)
        check("série → calendário: só aquela vez", (day(DAY), day(nxt)), ([], ["14:00", "15:00"]))

    # 9. parado na seta, o mês vira
    nm = (today.replace(day=28) + timedelta(days=7)).replace(day=15)
    a = at(editor_of("Remédiox"), dx=12)
    arrow = cal.mapToScene(QPointF(cal.width() - 38, 46)).toPoint()
    press(a); glide(a, arrow); wait(750)
    QTest.mouseMove(win, cell(nm.isoformat())); wait(40)
    QTest.mouseMove(win, cell(nm.isoformat()) + QPoint(1, 0)); wait(40)
    drop(cell(nm.isoformat()))
    check("seta: próximo mês", T("remedio")["date"], nm.isoformat())

    # 10. letra grande: a pauta não cabe; segurar perto do pé rola, e a tarefa vai junto
    svc.add(DAY, "Cedo", "06:00")
    qml_object(win, "prefs").setProperty("fontSize", 24)
    qml_object(win, "agenda").refreshExternal()
    wait(300)
    page.setProperty("scrollY", 0); wait(80)
    check("letra 24: rola", page.property("maxScroll") > 0, True)
    a = at(editor_of("Cedo"), dx=12)
    foot = QPoint(a.x(), page.mapToScene(QPointF(0, page.property("linesBottom") - 8)).toPoint().y())
    press(a); glide(a, foot); wait(3500)
    check("segurar no pé rola até o fim", round(page.property("scrollY")), round(page.property("maxScroll")))
    shot("rolagem.png")
    shown = win.findChild(QObject, "dragTime").property("text")
    drop(foot)
    got = next(i["start_time"] for i in svc.day_items(DAY) if i["title"] == "Cedo")
    check("solta no horário mostrado", got, shown)
    check("foi para o fim do dia", got >= "22:00", True)
    check("nenhum arrasto preso", (td.property("phase"), td.property("source")), ("", None))


def qml_object(win, name):
    from PySide6.QtQml import qmlContext
    ctx = qmlContext(win)
    while ctx:
        v = ctx.contextProperty(name)
        if v is not None:
            return v
        ctx = ctx.parentContext()


ids = seed()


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

sys.argv = ["main.py", "--db", DB, "--scale", os.environ.get("DRAG_SCALE", "1.0"), "--software"]
code = main.main()
sys.stdout.flush(); sys.stderr.flush()
os._exit(1 if fails or code else 0)
