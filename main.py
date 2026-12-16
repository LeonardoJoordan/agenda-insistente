"""Agenda Insistente: agenda pessoal flutuante (PySide6 + Qt Quick).

Uso:
  python main.py                 # usa o banco em ~/.local/share/...
  python main.py --demo          # banco separado, com dados de exemplo
  python main.py --bench         # mostra tempo até o 1º quadro e memória
  python main.py --no-mask       # desliga a máscara de cliques (comparação)
  python main.py --software      # renderiza sem GPU (compare memória e nitidez)
  python main.py --snapshot x.png [--scale 1.0]   # renderiza sem tela e sai

Linha de comando e MCP (as mesmas ações, sem a tela): ./agendactl -h
No pacote compilado, o próprio executável: AgendaInsistente ctl -h (e "ctl mcp").
"""
import time

T0 = time.perf_counter()

import argparse  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402
from datetime import date  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parent


def parse_args():
    from agenda import __version__
    ap = argparse.ArgumentParser(description="Agenda Insistente: agenda pessoal flutuante")
    ap.add_argument("--version", action="version", version=f"Agenda Insistente {__version__}")
    ap.add_argument("--verbose", action="store_true", help="mais detalhes no terminal (inclui títulos)")
    ap.add_argument("--sair", action="store_true",
                    help="fechar a agenda aberta e sair (o instalador usa antes de atualizar)")
    ap.add_argument("--db", help="caminho do banco SQLite")
    ap.add_argument("--demo", action="store_true", help="usa um banco de demonstração com dados de exemplo")
    ap.add_argument("--theme", default="default", help="nome do tema em theme/")
    ap.add_argument("--scale", type=float, help="escala inicial (ex.: 0.8)")
    ap.add_argument("--no-mask", action="store_true", help="não aplicar a máscara de cliques")
    ap.add_argument("--bench", action="store_true", help="medir inicialização e memória")
    ap.add_argument("--software", action="store_true", help="renderizar sem GPU (Qt Quick software)")
    ap.add_argument("--snapshot", help="renderizar fora da tela para este PNG e sair")
    ap.add_argument("--show-mask", action="store_true", help="no snapshot, desenhar a máscara em vermelho")
    ap.add_argument("--date", help="abrir neste dia (AAAA-MM-DD), útil com --snapshot")
    ap.add_argument("--font-size", type=int, choices=range(12, 25), metavar="12-24",
                    help="tamanho da letra das tarefas (útil com --snapshot, que não lê as preferências)")
    ap.add_argument("--settings", nargs="?", const="main",
                    choices=["main", "aparencia", "agenda", "lembretes", "sincronizacao", "sobre", "apps",
                             "google"],
                    help="abrir nas preferências, numa aba (main = a 1ª; google = sincronização; "
                         "apps = lista de programas)")
    ap.add_argument("--note", choices=["cutucada", "nunca", "desligar", "ficha", "menu"],
                    help="só com --snapshot: abrir a cutucada ou o post-it de \"nunca aparecer\" "
                         "(nunca = escolheu \"nunca\"; desligar = desmarcou os lembretes)")
    ap.add_argument("--clock", metavar="HH:MM", help="só com --snapshot: fingir que são estas horas")
    return ap.parse_args()


def rss_mb() -> float | None:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except OSError:
        pass
    try:
        import psutil  # opcional (Windows)
        return psutil.Process().memory_info().rss / 2**20
    except Exception:
        return None


def main() -> int:
    args = parse_args()
    if args.snapshot:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import Qt, QTimer, QUrl
    from PySide6.QtGui import QColor, QImage, QPainter, QPen
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtWidgets import QApplication

    from agenda import ipc, logs
    from agenda.controller import AgendaController
    from agenda.gsync import GoogleSync
    from agenda.paths import (config_dir, default_db_path, legacy_server_names, migrate_legacy,
                              migration_pending, setup_identity)
    from agenda.watch import ExternalWatch
    from agenda.data import Repository, seed_demo
    from agenda.apps import AppCatalog, AppIconProvider
    from agenda.prefs import Preferences
    from agenda.quotes import DailyQuotes
    from agenda.reminders import Reminders
    from agenda.paperkit import items  # registra os tipos do "import PaperKit"
    from agenda.paperkit.theme import load_theme
    from agenda.shell import WindowShell

    if args.sair:
        return quit_running(args)

    if args.software:
        from PySide6.QtQuick import QSGRendererInterface
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
    QQuickWindow.setDefaultAlphaBuffer(True)   # janela com canal alfa (fundo transparente)
    app = QApplication(sys.argv)
    setup_identity()        # mesmas pastas de dados e preferências da linha de comando
    app.setApplicationDisplayName("Agenda Insistente")
    app.setDesktopFileName("agenda-insistente")      # liga a janela ao .desktop (Linux)
    icon_path = ROOT / "assets" / "icons" / "agenda-insistente.png"
    if icon_path.is_file():
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(icon_path)))
    logs.setup("agenda", verbose=args.verbose)
    logs.install_qt_handler()
    logs.set_renderer("software" if args.software else "gpu")
    log = logs.log
    app.setQuitOnLastWindowClosed(bool(args.snapshot))

    # 1.0.0-beta.1: as pastas passaram de AgendaPrototipo para AgendaInsistente. A versão
    # antiga aberta é fechada antes de copiar, senão o que ela gravasse depois se perderia.
    if not args.db and migration_pending():
        if args.snapshot:
            log.info("migração das pastas antigas fica para a próxima abertura normal")
        else:
            for name in legacy_server_names():
                if ipc.call(name, "quit", timeout_ms=1500):
                    log.info("pedi para a versão antiga da agenda fechar")
                    for _ in range(50):          # até 5 s
                        time.sleep(0.1)
                        if ipc.call(name, "status", timeout_ms=300) is None:
                            break
            try:
                migrate_legacy(log.info)
            except Exception:
                log.exception("não consegui copiar os dados das pastas antigas")

    theme = load_theme(ROOT / "theme" / f"{args.theme}.json", ROOT / "fonts")

    db_path = os.path.abspath(args.db) if args.db else default_db_path(args.demo)
    ipc_name = ipc.server_name(db_path)
    if not args.snapshot:
        # uma instância por banco: se já estiver aberta, ela vem para a frente e esta sai
        r = ipc.call(ipc_name, "show", {"date": args.date} if args.date else {}, timeout_ms=1500)
        if r and r.get("ok"):
            log.info("a agenda já está aberta: trazendo para a frente")
            return 0
    repo = Repository(db_path)
    if args.demo:
        seed_demo(repo, date.today())

    prefs = Preferences(persist=not args.snapshot)
    controller = AgendaController(repo, DailyQuotes(ROOT / "data" / "frases.json"), prefs)
    if args.date:
        controller.selectDate(args.date)
    layout = theme.data["layout"]
    shell = WindowShell(controller, layout["canvasW"], layout["canvasH"], scale=args.scale,
                        use_mask=not args.no_mask, use_tray=not args.snapshot,
                        persist=not args.snapshot)
    items.set_render_context(shell)

    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    if args.font_size:                          # fotos de teste (o --snapshot não lê as preferências)
        prefs.fontSize = args.font_size
    # tamanho da letra (Preferências → Aparência): o tema reescala os tamanhos da pauta e
    # as ligações do QML se refazem ao trocar o mapa (só nessa hora: é uma troca cara)
    ctx.setContextProperty("theme", theme.to_qml(prefs.fontSize))
    prefs.fontSizeChanged.connect(lambda: ctx.setContextProperty("theme", theme.to_qml(prefs.fontSize)))
    ctx.setContextProperty("agenda", controller)
    ctx.setContextProperty("shell", shell)
    ctx.setContextProperty("prefs", prefs)
    app_catalog = AppCatalog(prefs)
    ctx.setContextProperty("appCatalog", app_catalog)
    engine.addImageProvider("appicon", AppIconProvider())
    # cutucadas: a frase muda a cada vez; o contador fica nas preferências (não na foto)
    from agenda.nudges import Nudges
    from PySide6.QtCore import QSettings
    reminders = Reminders(repo, prefs, nudges=Nudges(ROOT / "data" / "cutucadas.json"),
                          store=None if args.snapshot else QSettings())
    ctx.setContextProperty("reminders", reminders)
    from agenda.nudges import Sulks           # birras do "Ei! Espera aí." (NeverAsk.qml)
    sulks = Sulks(ROOT / "data" / "birras.json", store=None if args.snapshot else QSettings())
    ctx.setContextProperty("sulks", sulks)
    # desinstalar pelo post-it "nunca aparecer": não na demonstração, --db nem foto
    from agenda.uninstall import Uninstaller
    # (na foto do post-it, finge o desinstalador do Windows para a opção aparecer)
    uninstaller = Uninstaller(available=not (args.demo or args.db or args.snapshot), quit_app=shell.quitApp,
                              preview="windows" if args.snapshot and args.note in ("nunca", "desligar") else "")
    ctx.setContextProperty("uninstaller", uninstaller)
    # Google Agenda: mão única, só leitura (agenda/gcal.py); sincroniza a cada 15 min
    google = GoogleSync(repo, db_path, config_dir(args.demo and not args.db), on_change=controller.refreshExternal)
    controller.externalRefreshed.connect(google.reload)
    controller.externalRefreshed.connect(google.externalChanged)
    controller.localChanged.connect(google.localChanged)
    ctx.setContextProperty("google", google)
    from agenda.about import About
    about = About()
    ctx.setContextProperty("about", about)
    # início com o sistema: na demonstração e nas fotos não mexe no sistema de verdade
    from agenda import autostart as autostart_mod
    autostart = autostart_mod.Autostart(available=not (args.demo or args.db or args.snapshot))
    ctx.setContextProperty("autostart", autostart)
    if autostart.available:
        autostart_mod.refresh_path()
    engine.load(QUrl.fromLocalFile(str(ROOT / "qml" / "Main.qml")))
    if not engine.rootObjects():
        log.critical("falha ao carregar o QML")
        return 1
    win = engine.rootObjects()[0]
    shell.attach(win)
    if args.snapshot and args.clock:
        from PySide6.QtCore import QMetaObject, QObject
        h, m = args.clock.split(":")
        page = win.findChild(QObject, "agendaPage")
        page.setProperty("fakeMinute", int(h) * 60 + int(m))
        for fn in ("tickNow", "scrollToNow"):
            QMetaObject.invokeMethod(page, fn)
    if args.settings:
        from PySide6.QtCore import QObject
        win.findChild(QObject, "agendaPage").setProperty("settingsOpen", True)
        settings_page = win.findChild(QObject, "settingsPage")
        tabs = {"aparencia": 0, "agenda": 1, "lembretes": 2, "apps": 2, "sincronizacao": 3, "google": 3,
                "sobre": 4}
        settings_page.setProperty("tab", tabs.get(args.settings, 0))
        if args.settings == "apps":
            app_catalog.refresh()
            settings_page.setProperty("pickerOpen", True)
    if args.snapshot and args.note:             # depois do 1º quadro: o véu das folhas é animado
        from PySide6.QtCore import QObject, QMetaObject, Q_ARG

        def open_note():
            if args.note == "cutucada":
                QMetaObject.invokeMethod(win.findChild(QObject, "nudge"), "open",
                                         Q_ARG("QVariant", reminders._nudges.pick(0)))
            elif args.note in ("ficha", "menu"):       # da 1ª tarefa do dia com detalhes (ou da 1ª)
                page = win.findChild(QObject, "agendaPage")
                items_ = controller._svc.page(controller.selectedDate)[0]
                it = next((i for i in items_ if i.get("details")), items_[0] if items_ else None)
                if it is None:
                    return
                QMetaObject.invokeMethod(page, "selectTask", Q_ARG("QVariant", it["id"]))
                if args.note == "menu":
                    QMetaObject.invokeMethod(win.findChild(QObject, "taskMenu"), "open",
                                             Q_ARG("QVariant", it["id"]), Q_ARG("QVariant", page),
                                             Q_ARG("QVariant", 320.0), Q_ARG("QVariant", 330.0))
            else:
                QMetaObject.invokeMethod(win.findChild(QObject, "neverAsk"), "ask",
                                         Q_ARG("QVariant", args.note == "nunca"))
        QTimer.singleShot(150, open_note)
    if not args.snapshot:                       # o diferencial: a agenda aparece sozinha
        reminders.popRequested.connect(shell.popUp)
        shell.userSawWindow.connect(reminders.noteSeen)
        controller.localChanged.connect(reminders.noteSeen)     # gravou algo na tela = usou
        reminders.start()
        google.start()

        # linha de comando / MCP: o vigia recarrega o que mudou por fora e o canal
        # local atende as ações de tela (agenda/commands.py)
        watcher = ExternalWatch(repo, controller, prefs)
        watcher.start()

        def on_ipc(cmd: str, a: dict) -> dict:
            if cmd == "status":
                minimized = bool(win.windowStates() & Qt.WindowMinimized)
                return {"ok": True, "visible": win.isVisible() and not minimized,
                        "minimized": win.isVisible() and minimized, "date": controller.selectedDate,
                        "scale": round(shell.scale, 2), "always_on_top": shell.alwaysOnTop,
                        "pid": os.getpid(), **controller.shown_counts()}
            if cmd == "refresh":
                watcher.check()
                return {"ok": True}
            if cmd == "show":
                if a.get("date"):
                    controller.selectDate(a["date"])
                shell.popUp("pedido da linha de comando")
                return {"ok": True}
            if cmd == "hide":
                shell.hideToTray()
                return {"ok": True, "tray": win.isVisible() is False}
            if cmd == "quit":
                QTimer.singleShot(150, shell.quitApp)      # responde antes de sair
                return {"ok": True}
            if cmd == "window":
                if "scale" in a:
                    shell.scale = float(a["scale"])
                if "always_on_top" in a:
                    shell.alwaysOnTop = bool(a["always_on_top"])
                return {"ok": True, "scale": round(shell.scale, 2), "always_on_top": shell.alwaysOnTop}
            return {"ok": False, "error": f"pedido desconhecido: {cmd}"}

        ipc_server = ipc.IpcServer(ipc_name, on_ipc)
        if not ipc_server.listen():
            log.warning("canal local indisponível: a linha de comando não controla a janela")
    log.info("banco: %s | escala: %s", db_path, shell.scale)

    if args.bench:
        state = {"first": True}

        def on_frame():
            if state["first"]:
                state["first"] = False
                print(f"[bench] primeiro quadro: {(time.perf_counter() - T0) * 1000:.0f} ms")

        win.frameSwapped.connect(on_frame)
        QTimer.singleShot(4000, lambda: print(f"[bench] memória (RSS) após 4 s: {rss_mb() or 0:.0f} MB"))

    if args.snapshot:
        def grab():
            img = win.grabWindow()
            out = Path(args.snapshot)
            img.save(str(out.with_name(out.stem + "-alpha.png")))
            bg = QImage(img.size(), QImage.Format_ARGB32)
            bg.fill(QColor("#6B7A86"))
            p = QPainter(bg)
            p.drawImage(0, 0, img)
            region = shell.mask_region()
            if args.show_mask and region is not None:
                p.setPen(QPen(QColor(255, 0, 0, 200), 2))
                for r in region:
                    p.drawRect(r.adjusted(1, 1, -1, -1))
            p.end()
            bg.save(str(out))
            print(f"[snapshot] {out} ({img.width()}x{img.height()})")
            app.quit()

        QTimer.singleShot(900, grab)

    return app.exec()


def quit_running(args) -> int:
    """--sair: pede para a agenda aberta (banco real, de demonstração ou --db) fechar e
    espera até 10 s. Sai com 0 se não havia nenhuma aberta ou se ela fechou."""
    from PySide6.QtCore import QCoreApplication
    from agenda import ipc
    from agenda.paths import default_db_path, legacy_server_names
    QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    db_path = os.path.abspath(args.db) if args.db else default_db_path(args.demo)
    names = [ipc.server_name(db_path)] + ([] if args.db else legacy_server_names())
    for name in names:
        if ipc.call(name, "quit", timeout_ms=1500):
            for _ in range(100):
                time.sleep(0.1)
                if ipc.call(name, "status", timeout_ms=300) is None:
                    break
            else:
                return 1
    return 0


def run() -> int:
    # No pacote compilado não há o lançador agendactl: "AgendaInsistente ctl …" é a linha
    # de comando (e "ctl mcp", o servidor MCP), com o mesmo catálogo de comandos.
    if len(sys.argv) > 1 and sys.argv[1] in ("ctl", "agendactl"):
        from agenda.cli import main as cli_main
        return cli_main(sys.argv[2:])
    return main()


if __name__ == "__main__":
    sys.exit(run())
