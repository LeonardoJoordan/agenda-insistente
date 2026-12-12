"""Registro (log) e captura de erros (1.0.0-beta.1).

Para o testador que não vê terminal: tudo o que antes só saía no terminal vai também
para um arquivo, e um erro não tratado deixa um relatório com a versão, o sistema e o
rastro do erro. Pasta: logs/ dentro dos dados locais do app
(Linux ~/.local/share/AgendaInsistente/Agenda/logs; Windows
%LOCALAPPDATA%/AgendaInsistente/Agenda/logs).

- agenda.log (o app) e agendactl.log (linha de comando e MCP), arquivos separados
  para dois processos não girarem o mesmo arquivo; até 1 MB, mais 3 antigos.
- erro-AAAAMMDD-HHMMSS.txt: relatório de cada erro não tratado em Python (thread
  principal, slots do Qt, threads), com as últimas linhas do registro. Ficam os 10
  mais novos.
- queda-nativa-<programa>.log: faulthandler, para quedas fora do Python (Qt, driver de vídeo).
  Na abertura seguinte, se tiver conteúdo, vira um relatório erro-…-nativo.txt.
- Mensagens do Qt e do QML (qWarning, erros de QML) entram no registro.

Privacidade: o registro não leva títulos de tarefas, tokens nem e-mail. Quem chama
usa log.debug para o que tem dado pessoal (só aparece no terminal com --verbose).
"""
from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import platform
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from . import __version__

log = logging.getLogger("agenda")

MAX_BYTES = 1_000_000
BACKUPS = 3
KEEP_REPORTS = 10
TAIL_LINES = 150

_state: dict = {}


def log_dir() -> Path:
    from .paths import setup_identity
    setup_identity()
    from .paths import private_dir
    return private_dir(Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "logs")


def system_info() -> dict:
    """Versão e ambiente: vai no topo de cada relatório e na aba "Sobre"."""
    import PySide6
    from PySide6.QtCore import qVersion
    info = {
        "versao": __version__,
        "sistema": platform.platform(),
        "python": platform.python_version(),
        "qt": qVersion(),
        "pyside": PySide6.__version__,
        "empacotado": bool(getattr(sys, "frozen", False) or "__compiled__" in globals()),
    }
    try:
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is not None:
            info["plataforma"] = QGuiApplication.platformName()
            scr = QGuiApplication.primaryScreen()
            if scr is not None:
                g = scr.geometry()
                info["tela"] = f"{g.width()}x{g.height()} @ {scr.devicePixelRatio():g}"
    except Exception:            # o relatório não pode falhar por causa disto
        pass
    if _state.get("renderer"):
        info["desenho"] = _state["renderer"]
    return info


def info_text() -> str:
    return "\n".join(f"{k}: {v}" for k, v in system_info().items())


def set_renderer(name: str) -> None:
    _state["renderer"] = name


def setup(kind: str = "agenda", verbose: bool = False, console: bool = True) -> Path:
    """Liga o registro em arquivo e a captura de erros. kind: "agenda" (o app) ou
    "agendactl". console=False: nada no stderr (o MCP fala pelo stdout/stdin)."""
    if _state.get("kind"):
        return _state["file"]
    d = log_dir()
    path = d / f"{kind}.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS,
                                              encoding="utf-8")
    fh.setFormatter(fmt)
    fh.setLevel(logging.INFO)
    log.setLevel(logging.DEBUG)
    log.propagate = False
    log.addHandler(fh)
    # no Windows, um app sem console tem sys.stderr = None
    if console and sys.stderr is not None:
        ch = logging.StreamHandler(sys.stderr)
        ch.setFormatter(logging.Formatter("[%(name)s] %(message)s"))
        ch.setLevel(logging.DEBUG if verbose else logging.INFO)
        log.addHandler(ch)
    _state.update(kind=kind, file=path, dir=d)

    native = d / f"queda-nativa-{kind}.log"     # um por programa: o app e a CLI rodam juntos
    _collect_native_crash(native)
    try:
        _state["fault_file"] = open(native, "w", encoding="utf-8")
        faulthandler.enable(file=_state["fault_file"], all_threads=True)
    except OSError:
        pass
    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook
    log.info("início: %s %s | %s | Python %s", kind, __version__, platform.platform(),
             platform.python_version())
    return path


def install_qt_handler() -> None:
    """Mensagens do Qt e do QML (avisos, erros de binding) também no registro."""
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    qt = logging.getLogger("agenda.qt")
    levels = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
              QtMsgType.QtWarningMsg: logging.WARNING, QtMsgType.QtCriticalMsg: logging.ERROR,
              QtMsgType.QtFatalMsg: logging.CRITICAL}
    quiet = ("does not support setting window masks",)     # tela virtual, testes

    def handler(mode, context, message):
        level = levels.get(mode, logging.WARNING)
        if any(q in message for q in quiet):
            level = logging.DEBUG
        qt.log(level, message)

    qInstallMessageHandler(handler)


# ---------------------------------------------------------------- relatórios

def _tail(path: Path, n: int = TAIL_LINES) -> str:
    try:
        return "".join(path.read_text(encoding="utf-8", errors="replace").splitlines(True)[-n:])
    except OSError:
        return ""


def write_report(title: str, details: str, suffix: str = "") -> Path | None:
    d = _state.get("dir")
    if d is None:
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = d / f"erro-{stamp}{suffix}.txt"
    n = 2
    while path.exists():                    # vários erros no mesmo segundo
        path = d / f"erro-{stamp}-{n}{suffix}.txt"
        n += 1
    body = (f"Agenda Insistente: relatório de erro\n{title}\n\n{info_text()}\n"
            f"hora: {datetime.now().isoformat(timespec='seconds')}\n\n{details}\n"
            f"\n--- últimas linhas do registro ---\n{_tail(_state['file'])}")
    try:
        path.write_text(body, encoding="utf-8")
    except OSError:
        return None
    reports = sorted(d.glob("erro-*.txt"))
    for old in reports[:-KEEP_REPORTS]:
        old.unlink(missing_ok=True)
    return path


def _excepthook(etype, value, tb) -> None:
    if issubclass(etype, KeyboardInterrupt):
        sys.__excepthook__(etype, value, tb)
        return
    text = "".join(traceback.format_exception(etype, value, tb))
    log.critical("erro não tratado: %s: %s\n%s", etype.__name__, value, text)
    path = write_report(f"{etype.__name__}: {value}", text)
    if path is not None:
        log.critical("relatório: %s", path)


def _thread_hook(args) -> None:
    if args.exc_type is SystemExit:
        return
    name = getattr(args.thread, "name", "?")
    text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    log.critical("erro não tratado na thread %s: %s\n%s", name, args.exc_value, text)
    write_report(f"thread {name}: {args.exc_type.__name__}: {args.exc_value}", text)


def _collect_native_crash(f: Path) -> None:
    """A abertura anterior caiu fora do Python? O faulthandler deixou o rastro."""
    try:
        text = f.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return
    if text:
        log.error("a execução anterior caiu (falha nativa); rastro no relatório")
        write_report("A execução anterior caiu fora do Python (Qt, driver de vídeo…)", text, "-nativo")


def reports() -> list[Path]:
    d = _state.get("dir") or log_dir()
    return sorted(d.glob("erro-*.txt"), reverse=True)
