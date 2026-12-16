"""Ficha da tarefa (TaskCard.qml) e menu do botão direito (TaskMenu.qml) com mouse e teclado
simulados, na janela de verdade (offscreen). Num processo próprio (test_card.py), como o
drag_check.py. Com CARD_SHOTS=<pasta>, grava fotos."""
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
from PySide6.QtQml import qmlContext  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda import controller as controller_mod  # noqa: E402
from agenda.data import Repository  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
today = date.today()
DAY = today.isoformat()
NEXT = (today + timedelta(days=1)).isoformat()
fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)


def seed():
    repo = Repository(DB)
    svc = AgendaService(repo)
    ids = {"cafe": svc.add(DAY, "Café", "07:00"),
           "remedio": svc.add(DAY, "Remédio", "08:15", details="depois de comer"),
           "reuniao": svc.add(DAY, "Reunião", "10:00", "12:00"),
           "serie": svc.add(DAY, "Diária", "14:00")}
    svc.set_repeat(ids["serie"], {"freq": "daily"})
    repo.gcal_store_calendars([{"id": "t@x", "summary": "Trabalho", "color": "#4285f4", "primary": True}])
    repo.gcal_replace_window("t@x", "2000-01-01", "2100-01-01", [
        {"uid": "t@x/e1", "event_id": "e1", "summary": "Do Google", "all_day": False,
         "start": DAY + "T16:00", "end": DAY + "T16:30", "location": "Auditório",
         "details": "<b>Pauta</b><br>item 1 &amp; 2"}], DAY)
    return ids


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Agenda")
    svc = AgendaService(Repository(DB))
    obj = lambda n: win.findChild(QObject, n)  # noqa: E731
    wait = lambda ms=60: QTest.qWait(ms)  # noqa: E731
    wait(300)
    page, card = win.findChild(QQuickItem, "agendaPage"), obj("taskCard")
    ctx = qmlContext(win)
    agenda = None
    while ctx and agenda is None:
        agenda, ctx = ctx.contextProperty("agenda"), ctx.parentContext()

    def walk(it):
        yield it
        for c in it.childItems():
            yield from walk(c)

    def areas(name):
        return [i for i in walk(win.contentItem()) if i.objectName() == name and i.isVisible()]

    def at(item, fx=0.5, fy=0.5, dx=None):
        return item.mapToScene(QPointF(dx if dx is not None else item.width() * fx,
                                       item.height() * fy)).toPoint()

    def line(title, name="bodyArea"):
        return next(a for a in areas(name) if (a.parentItem().property("title") or "") == title)

    def click(p, button=Qt.LeftButton, hold=0):
        QTest.mousePress(win, button, Qt.NoModifier, p); wait(20 + hold)
        QTest.mouseRelease(win, button, Qt.NoModifier, p); wait(100)

    def apart():                       # não emenda dois cliques num duplo
        wait(QGuiApplication.styleHints().mouseDoubleClickInterval() + 80)

    def dbl(p):
        apart()
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseDClick(win, Qt.LeftButton, Qt.NoModifier, p)
        wait(100)

    def key(k, mod=Qt.NoModifier):
        QTest.keyClick(win, k, mod); wait(80)

    def write(text):
        # QTest só digita ASCII com segurança
        for ch in text:
            if ch == "\n":
                QTest.keyClick(win, Qt.Key_Return)
            else:
                QTest.keyClick(win, ch)
        wait(40)

    def shot(name):
        if os.environ.get("CARD_SHOTS"):
            wait(250)
            win.grabWindow().save(str(Path(os.environ["CARD_SHOTS"]) / name))

    def text_at(name):                 # um ponto do campo, no começo do texto
        return at(areas(name)[0], dx=4)

    T = lambda k: svc.task(ids[k])  # noqa: E731
    shown = lambda: card.property("shown")  # noqa: E731
    sel = lambda: page.property("selectedId")  # noqa: E731
    title = lambda: obj("cardTitle").property("text")  # noqa: E731
    blank = at(win.findChild(QQuickItem, "pautaView"), 0.5, 0.97)     # pauta vazia, embaixo
    outside = QPoint(at(page).x(), page.mapToScene(QPointF(0, page.height() - 12)).toPoint().y())
    flips = []
    card.shownChanged.connect(lambda: flips.append(shown()))

    # 1. linhas limpas
    names = {i.objectName() for i in walk(win.contentItem())}
    check("sem borracha, lupa nem ↻ clicável nas linhas",
          names & {"eraser", "eraseArea", "loupe", "repeatArea"}, set())
    stars = [i for i in walk(page) if i.metaObject().className().startswith("InkStar") and i.isVisible()]
    check("sem ✱ nem alça na folha", (stars, names & {"gripArea"}), ([], set()))
    check("a ficha começa escondida", shown(), False)

    # 2. um clique abre a ficha; em outra tarefa, ela troca de dono sem piscar
    click(at(line("Café"), dx=12))
    check("clique abre a ficha", (shown(), title(), sel()), (True, "Café", ids["cafe"]))
    check("o bilhete de baixo continua lá", bool(areas("upcoming.all")))
    apart()
    click(at(line("Remédio"), dx=12), hold=350)          # clique demorado
    wait(300)
    check("outra tarefa: troca sem fechar", (flips, title()), ([True], "Remédio"))
    check("detalhes lidos", obj("cardDetails").property("text"), "depois de comer")
    click(at(areas("titleArea")[0], dx=10))
    check("bloco: início e fim", (title(), obj("cardRangeEnd").property("visible")), ("Reunião", True))

    # 3. escrever nos campos
    apart()
    click(text_at("cardPlace"))
    write("Sala 3")
    key(Qt.Key_Delete); key(Qt.Key_D, Qt.ControlModifier)
    check("teclas são do campo, não da tarefa",
          (obj("eraseAsk").property("shown"), bool(T("reuniao")["done"])), (False, False))
    key(Qt.Key_Tab)
    write("linha um\nlinha dois")
    check("local gravado ao sair", T("reuniao")["location"], "Sala 3")
    check("continua selecionada depois de gravar", sel(), ids["reuniao"])
    key(Qt.Key_Escape)
    check("Esc desfaz os detalhes e não fecha",
          (obj("cardDetails").property("text"), T("reuniao")["details"], shown()), ("", "", True))
    click(text_at("cardDetails"))
    write("linha um\nlinha dois")
    click(at(card.property("note"), 0.5, 0.17))              # papel vazio da ficha
    check("detalhes gravados", T("reuniao")["details"], "linha um\nlinha dois")
    apart()
    click(text_at("cardTitle"))
    key(Qt.Key_A, Qt.ControlModifier); key(Qt.Key_Backspace); key(Qt.Key_Return)
    check("texto vazio não apaga a tarefa", (title(), T("reuniao")["title"]), ("Reunião", "Reunião"))
    click(text_at("cardTitle"))
    key(Qt.Key_End); write(" geral"); key(Qt.Key_Return)
    check("texto mudado", T("reuniao")["title"], "Reunião geral")
    shot("ficha.png")

    # 4. horário, pela ficha
    click(at([i for i in walk(obj("cardRangeStart")) if i.objectName() == "part0"][0]))
    key(Qt.Key_Down); key(Qt.Key_Return)
    check("horário: uma hora mais tarde", (T("reuniao")["start_time"], T("reuniao")["end_time"]), ("11:00", "13:00"))
    click(at([i for i in walk(obj("cardRangeStart")) if i.objectName() == "part0"][0]))
    key(Qt.Key_Down); key(Qt.Key_Escape)
    check("Esc desfaz o horário", (T("reuniao")["start_time"], shown()), ("11:00", True))

    # 5. ações
    click(at(areas("cardStar")[0]))
    check("destacar, com a moldura na ficha", (bool(T("reuniao")["important"]), len(areas("cardFrame"))), (True, 1))
    click(at(areas("cardBox")[0]))
    check("concluir pela caixa", bool(T("reuniao")["done"]))
    apart()
    click(at(areas("cardBox")[0]))
    click(at(areas("cardRepeat")[0]))
    check("repetir abre o post-it", (obj("repeatNote").property("shown"), shown()), (True, True))
    shot("repetir.png")
    key(Qt.Key_Escape)
    check("Esc fecha só o de cima", (obj("repeatNote").property("shown"), shown()), (False, True))
    click(at(areas("cardErase")[0]))
    check("apagar pergunta", obj("eraseAsk").property("shown"))
    shot("apagar.png")
    key(Qt.Key_Escape)
    check("desistiu", (T("reuniao")["title"], shown()), ("Reunião geral", True))

    # 6. data: o mês no lugar do texto; a ficha continua na tarefa que foi embora
    click(at(areas("cardDateArea")[0]))
    check("abre o mês", (card.property("picking"), bool(areas("cardMonth"))), (True, True))
    shot("data.png")
    click(at(areas("quick.amanhã")[0]))
    check("mudou de dia, com tudo", (T("reuniao")["date"], T("reuniao")["location"], T("reuniao")["start_time"]),
          (NEXT, "Sala 3", "11:00"))
    check("a ficha continua, a seleção sai", (shown(), title(), sel()), (True, "Reunião geral", ""))
    click(at(areas("cardDateArea")[0]))
    click(at(areas("quick.hoje")[0]))
    check("e volta", T("reuniao")["date"], DAY)

    # 7. fechar: Esc, clique fora, ×, tempo
    key(Qt.Key_Escape); check("Esc fecha", shown(), False)
    click(at(line("Café"), dx=12)); apart()
    click(text_at("cardPlace")); write("Cozinha")
    click(outside); wait(350)
    check("clicar fora fecha e grava", (shown(), sel(), T("cafe")["location"]), (False, "", "Cozinha"))
    click(at(line("Café"), dx=12)); apart()
    click(at(areas("cardClose")[0]))
    check("× fecha", (shown(), sel()), (False, ""))
    click(at(line("Café"), dx=12)); apart()
    click(text_at("cardDetails")); write("coado")
    idle = obj("cardIdle"); normal = idle.property("interval")
    pr = None; c2 = qmlContext(win)
    while c2 and pr is None:
        pr, c2 = c2.contextProperty("prefs"), c2.parentContext()
    check("some sozinha em 2 min, por padrão", normal, 120000)
    pr.setProperty("cardIdleSec", 30)
    check("a preferência vale na hora", idle.property("interval"), 30000)
    pr.setProperty("cardIdleSec", 120)
    check("prazo entre 1 e 2 min", 60_000 <= normal <= 120_000)
    idle.setProperty("interval", 300); wait(250); write("!"); wait(200)
    check("escrever renova o prazo", shown())
    wait(350)
    check("sem uso, some sozinha e grava", (shown(), sel(), T("cafe")["details"]), (False, "", "coado!"))
    idle.setProperty("interval", normal)

    # 8. dois cliques editam na linha, e a ficha fica; o Esc é da edição
    dbl(at(line("Café"), dx=12))
    f = win.activeFocusItem()
    check("dois cliques editam na linha", (f.property("text"), shown()), ("Café", True))
    key(Qt.Key_Escape)
    check("Esc sai da edição, a ficha fica", shown())
    key(Qt.Key_Escape)
    check("outro Esc fecha", shown(), False)

    # 9. arrastar outra tarefa com texto por gravar na ficha
    apart(); click(at(line("Café"), dx=12)); apart()
    click(text_at("cardPlace")); key(Qt.Key_End); write(" nova")
    a = at(line("Remédio"), dx=12)
    pitch = page.mapToScene(QPointF(0, page.property("pitch"))).y() - page.mapToScene(QPointF(0, 0)).y()
    QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, a); wait(400)
    for i in range(1, 9):
        QTest.mouseMove(win, a + QPoint(0, round(pitch * 2 * i / 8))); wait(10)
    QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, a + QPoint(0, round(pitch * 2))); wait(500)
    check("arrasto e gravação, os dois", (T("remedio")["start_time"], T("cafe")["location"], shown()),
          ("09:15", "Cozinha nova", False))

    # 10. série: a escolha no alto vale para tudo
    day = lambda iso: next(i for i in svc.day_items(iso) if i["series_id"])  # noqa: E731
    apart(); click(at(line("Diária"), dx=12)); apart()
    check("série: sem pergunta, só este dia", (obj("scopeAsk").property("shown"), card.property("scope")), (False, "day"))
    click(text_at("cardPlace")); write("Casa"); key(Qt.Key_Return)
    check("só este dia", (day(DAY)["location"], day(NEXT)["location"] or ""), ("Casa", ""))
    click(at(areas("cardScope.following")[0]))
    click(text_at("cardDetails")); write("todo dia")
    shot("serie.png")
    key(Qt.Key_Tab)                    # Tab nos detalhes é do texto
    click(at(card.property("note"), 0.5, 0.17))
    check("este e os próximos", (day(DAY)["details"], day(NEXT)["details"]), ("todo dia", "todo dia"))
    check("a ficha segue a série dividida", (shown(), title()), (True, "Diária"))
    key(Qt.Key_Escape)

    # 10b. links: clicar abre o navegador, sem editar nem arrastar
    opened = []
    real_open = controller_mod.QDesktopServices
    controller_mod.QDesktopServices = type("Fake", (), {"openUrl": staticmethod(lambda u: opened.append(u.toString()) or True)})
    svc.update(ids["cafe"], title="Ver https://x.com/a hoje", details="ler antes:\n📌 www.y.org/doc e mais")
    svc.update(ids["reuniao"], title="Sala https://meet.x.com/abc")
    agenda.refreshExternal(); wait(150)
    ltext = lambda t: next(i for i in walk(page) if i.isVisible() and i.property("links") is not None  # noqa: E731
                           and i.property("fullW") is not None and i.property("text") == t)
    def seg(t, piece):
        return next(i for i in walk(ltext(t)) if i.property("text") == piece)
    cafe = "Ver https://x.com/a hoje"
    link = at(seg(cafe, "https://x.com/a"))
    QTest.mouseMove(win, link - QPoint(2, 0)); wait(); QTest.mouseMove(win, link); wait()
    check("link na linha: dedo", win.cursor().shape(), Qt.PointingHandCursor)
    wait(900)
    check("link: a dica diz o site", (obj("hoverTipCard").isVisible(), obj("hoverTip").property("text")),
          (True, "Abrir no navegador: x.com"))
    shot("link_linha.png")
    page.setProperty("selectedId", ""); apart(); click(link)
    check("link na linha: abre, sem selecionar", (opened, sel()), (["https://x.com/a"], ""))
    apart(); click(at(seg(cafe, "Ver ")))
    check("fora do link: abre a ficha", (len(opened), shown(), title()), (1, True, cafe))
    apart(); opened.clear()
    click(at(next(i for i in walk(page) if i.isVisible() and i.property("text") == "https://meet.x.com/abc")))
    check("link no bloco", opened, ["https://meet.x.com/abc"])
    apart(); click(at(seg(cafe, "Ver "))); opened.clear()
    d = areas("cardDetails")[0]
    r = d.positionToRectangle(d.property("text").index("www") + 1 + 4)     # +1: o emoji conta 2
    p = d.mapToScene(QPointF(r.x(), r.y() + r.height() / 2)).toPoint()
    shot("link_ficha.png")
    click(p)
    check("link nos detalhes: abre, sem editar", (opened, d.hasActiveFocus()), (["https://www.y.org/doc"], False))
    apart(); click(at(d, dx=4, fy=0.2))
    check("fora do link, edita", (len(opened), d.hasActiveFocus()), (1, True))
    apart(); click(p)
    check("em edição, o clique no link é do cursor", (len(opened), d.hasActiveFocus()), (1, True))
    QTest.mouseMove(win, p + QPoint(1, 0)); wait()
    QTest.mouseClick(win, Qt.LeftButton, Qt.ControlModifier, p); wait()
    check("em edição, Ctrl+clique abre", len(opened), 2)
    key(Qt.Key_Escape); key(Qt.Key_Escape)
    check("nada mudou", svc.task(ids["cafe"])["details"], "ler antes:\n📌 www.y.org/doc e mais")
    check("openLink só abre a web", (agenda.openLink("file:///C:/Windows"), len(opened)), (False, 2))
    controller_mod.QDesktopServices = real_open
    svc.update(ids["cafe"], title="Café"); agenda.refreshExternal(); wait(150)

    # 11. botão direito
    menu = obj("taskMenu")
    apart(); click(at(line("Café"), dx=30), Qt.RightButton)
    check("botão direito: menu e ficha", (menu.property("shown"), shown(), sel()), (True, True, ids["cafe"]))
    icons = [i for i in walk(win.contentItem()) if i.objectName().startswith("menu.icon.") and i.isVisible()]
    check("menu: um símbolo por ação", [sum(c.isVisible() for c in i.childItems()) for i in icons], [1] * 7)
    shot("menu.png")
    key(Qt.Key_Escape)
    check("Esc fecha só o menu", (menu.property("shown"), shown()), (False, True))
    click(at(line("Café"), dx=30), Qt.RightButton)
    click(at(areas("menu.icon.important")[0]))      # o símbolo também é clicável
    check("menu: destacar", bool(T("cafe")["important"]))
    click(at(line("Café"), dx=30), Qt.RightButton)
    click(at(areas("menu.time")[0]))
    check("menu: horário já em ajuste", (menu.property("shown"), obj("cardRange").property("activeTime")), (False, 1))
    key(Qt.Key_Escape)
    click(at(line("Café"), dx=30), Qt.RightButton)
    click(at(areas("menu.date")[0]))
    check("menu: data", card.property("picking"))
    click(at(line("Café"), dx=30), Qt.RightButton)
    click(at(areas("menu.edit")[0]))
    check("menu: editar", win.activeFocusItem().property("text"), "Café")
    key(Qt.Key_Escape)
    click(at(line("Café"), dx=30), Qt.RightButton)
    click(at(areas("menu.erase")[0]))
    check("menu: apagar pergunta", obj("eraseAsk").property("shown"))
    click(at(areas("erase.day")[0]))
    check("apagada: a ficha some", (shown(), [i["title"] for i in svc.day_items(DAY) if i["title"] == "Café"]), (False, []))

    # 12. Google: só leitura
    apart(); click(at(line("Do Google", "lockGuard")))
    check("Google: ficha", (shown(), title(), obj("cardPlace").property("text"), obj("cardDetails").property("text")),
          (True, "Do Google", "Auditório", "Pauta\nitem 1 & 2"))
    check("Google: sem ações", areas("cardErase") + areas("cardStar") + areas("cardBox"), [])
    shot("google.png")
    click(text_at("cardTitle")); write("x")
    check("Google: não escreve", title(), "Do Google")
    click(at(line("Do Google", "lockGuard")), Qt.RightButton)
    check("Google: sem menu", menu.property("shown"), False)
    agenda.shiftDay(1); wait()
    check("trocar de dia fecha", shown(), False)
    click(blank); wait(50)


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

sys.argv = ["main.py", "--db", DB, "--scale", os.environ.get("CARD_SCALE", "1.0"), "--software"]
code = main.main()
sys.stdout.flush(); sys.stderr.flush()
os._exit(1 if fails or code else 0)
