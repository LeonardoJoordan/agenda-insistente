"""Abrir a agenda quando o computador liga (preferência "Abrir com o sistema").

Windows: valor "Agenda Insistente" em HKCU\\...\\CurrentVersion\\Run (o instalador grava o
mesmo valor, então a caixa nas preferências e a do instalador são a mesma coisa).
Linux: ~/.config/autostart/agenda-insistente.desktop (padrão XDG, lido pelo Cinnamon,
GNOME, KDE, XFCE...).

O comando é o do programa que está rodando agora: o .exe/binário compilado, o AppImage
(variável APPIMAGE) ou, rodando do código, o Python + main.py.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from .paths import ROOT

log = logging.getLogger("agenda.autostart")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "Agenda Insistente"
DESKTOP_NAME = "agenda-insistente.desktop"


def compiled() -> bool:
    """Rodando de um executável (Nuitka define __compiled__ em cada módulo compilado)."""
    return "__compiled__" in globals() or bool(getattr(sys, "frozen", False))


def compiled_executable() -> str:
    """O executável compilado. No Nuitka, sys.executable aponta para um "python" ao lado dele,
    que não existe: vale /proc/self/exe no Linux e o argv[0] (resolvido) no Windows."""
    if sys.platform.startswith("linux"):
        try:
            return os.path.realpath("/proc/self/exe")
        except OSError:
            pass
    argv0 = sys.argv[0] if sys.argv and sys.argv[0] else ""
    if argv0:
        p = Path(argv0)
        if not p.is_absolute() and not p.exists():
            import shutil
            found = shutil.which(argv0)
            if found:
                p = Path(found)
        if sys.platform == "win32" and not p.suffix:
            p = p.with_suffix(".exe")
        if p.exists():
            return str(p.resolve())
    return sys.executable


def app_command() -> list[str]:
    """Como abrir este mesmo programa de fora (lembrete, `agendactl mostrar`, início com o sistema)."""
    appimage = os.environ.get("APPIMAGE")
    if sys.platform.startswith("linux") and appimage:
        return [appimage]
    if compiled():
        return [compiled_executable()]
    exe = sys.executable
    if sys.platform == "win32":                      # sem janela de console
        w = Path(exe).with_name("pythonw.exe")
        if w.exists():
            exe = str(w)
    return [exe, str(ROOT / "main.py")]


# ---------------------------------------------------------------- Linux (XDG)
def _autostart_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart"


def _desktop_quote(arg: str) -> str:
    """Um argumento do Exec= da especificação Desktop Entry."""
    arg = arg.replace("%", "%%")
    if not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`'):
        return arg
    for c in ('\\', '"', '`', '$'):
        arg = arg.replace(c, "\\" + c)
    return f'"{arg}"'


def desktop_entry(cmd: list[str]) -> str:
    from . import APP_NAME
    exec_line = " ".join(_desktop_quote(a) for a in cmd)
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Agenda pessoal que aparece sozinha na tela\n"
        f"Exec={exec_line}\n"
        "Icon=agenda-insistente\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=10\n"
    )


def _linux_enabled() -> bool:
    f = _autostart_dir() / DESKTOP_NAME
    if not f.exists():
        return False
    try:
        text = f.read_text(encoding="utf-8")
    except OSError:
        return False
    # Hidden=true ou X-GNOME-Autostart-enabled=false = desligado pelo painel do sistema
    low = text.lower().replace(" ", "")
    return "hidden=true" not in low and "x-gnome-autostart-enabled=false" not in low


def _linux_set(on: bool) -> None:
    f = _autostart_dir() / DESKTOP_NAME
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(desktop_entry(app_command()), encoding="utf-8")
    else:
        f.unlink(missing_ok=True)


# ---------------------------------------------------------------- Windows
def _win_command(cmd: list[str]) -> str:
    return " ".join(f'"{a}"' for a in cmd)


def _win_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_VALUE)
            return True
    except OSError:
        return False


def _win_set(on: bool) -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, _win_command(app_command()))
        else:
            try:
                winreg.DeleteValue(k, RUN_VALUE)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- comum
def supported() -> bool:
    return sys.platform == "win32" or sys.platform.startswith("linux")


def is_enabled() -> bool:
    if sys.platform == "win32":
        return _win_enabled()
    if sys.platform.startswith("linux"):
        return _linux_enabled()
    return False


def set_enabled(on: bool) -> None:
    if sys.platform == "win32":
        _win_set(on)
    elif sys.platform.startswith("linux"):
        _linux_set(on)


def refresh_path() -> None:
    """O AppImage pode mudar de pasta: se o início automático está ligado, aponta para o atual.
    Só no AppImage: rodando do código não mexe (não sequestra o atalho da versão instalada)."""
    if sys.platform.startswith("linux") and os.environ.get("APPIMAGE") and _linux_enabled():
        f = _autostart_dir() / DESKTOP_NAME
        want = desktop_entry(app_command())
        try:
            if f.read_text(encoding="utf-8") != want:
                f.write_text(want, encoding="utf-8")
                log.info("início automático: caminho do AppImage atualizado")
        except OSError as e:
            log.warning("início automático: %s", e)


class Autostart(QObject):
    """Objeto `autostart` do QML (aba Lembretes)."""

    changed = Signal()

    def __init__(self, available: bool = True, parent=None):
        super().__init__(parent)
        self._available = available and supported()
        self._error = ""

    @Property(bool, notify=changed)
    def available(self):
        return self._available

    @Property(bool, notify=changed)
    def enabled(self):
        return self._available and is_enabled()

    @Property(str, notify=changed)
    def error(self):
        return self._error

    @Slot(bool)
    def setEnabled(self, on: bool) -> None:
        if not self._available:
            return
        try:
            set_enabled(on)
            self._error = ""
            log.info("início automático: %s", "ligado" if on else "desligado")
        except OSError as e:
            self._error = "Não consegui mudar: " + str(e)
            log.warning("início automático: %s", e)
        self.changed.emit()
