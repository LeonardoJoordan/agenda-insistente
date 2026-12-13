"""Desinstalar a agenda de dentro dela (post-it "Ei! Espera aí", NeverAsk.qml).

Oferecido quando a pessoa pede para a agenda nunca aparecer (1.1.0, pedido do usuário):
o diferencial dela é aparecer; se não é isso que a pessoa quer, ela pode sair.

- Windows (instalado pelo Inno Setup): abre o desinstalador do próprio instalador, que
  pergunta de novo, oferece apagar os dados e fecha a agenda com --sair. Se a pessoa
  desistir lá, a agenda segue aberta.
- Linux (AppImage): desliga o início automático, apaga o arquivo .AppImage e encerra.
  Os dados (banco, preferências) ficam. A confirmação é o 2º clique no post-it.
- Rodando do código (ou --demo, --db, foto): não há o que desinstalar; a opção some.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from . import autostart

log = logging.getLogger("agenda.uninstall")

# o mesmo AppId de packaging/windows/agenda-insistente.iss (não muda entre versões)
WIN_APP_ID = "{39775DF0-6C81-4C8B-BCB6-489198C043EE}"
WIN_UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{WIN_APP_ID}_is1"


def _windows_uninstaller() -> Path | None:
    if sys.platform != "win32" or not autostart.compiled():
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_UNINSTALL_KEY) as k:
            raw, _ = winreg.QueryValueEx(k, "UninstallString")
        p = Path(str(raw).strip().strip('"'))
        if p.is_file():
            return p
    except OSError:
        pass
    p = Path(autostart.compiled_executable()).parent / "unins000.exe"
    return p if p.is_file() else None


def _appimage() -> Path | None:
    v = os.environ.get("APPIMAGE")
    if not (sys.platform.startswith("linux") and v):
        return None
    p = Path(v)
    return p if p.is_file() else None


def kind() -> str:
    if _windows_uninstaller():
        return "windows"
    if _appimage():
        return "appimage"
    return ""


class Uninstaller(QObject):
    """Objeto `uninstaller` do QML."""

    changed = Signal()

    def __init__(self, available: bool = True, quit_app=None, preview: str = "", parent=None):
        """preview: só nas fotos (--snapshot --note), finge um tipo para mostrar a opção."""
        super().__init__(parent)
        self._kind = preview or (kind() if available else "")
        self._preview = bool(preview)
        self._quit = quit_app

    @Property(bool, notify=changed)
    def available(self):
        return self._kind != ""

    @Property(str, notify=changed)
    def kind(self):
        return self._kind

    @Slot(result=str)
    def run(self) -> str:
        """Devolve "" ou a mensagem de erro."""
        if self._preview:
            return "Foto de teste: nada foi desinstalado."
        try:
            if self._kind == "windows":
                exe = _windows_uninstaller()
                if exe is None:
                    return "Não achei o desinstalador. Use \"Adicionar ou remover programas\" do Windows."
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                subprocess.Popen([str(exe)], close_fds=True, creationflags=flags)
                log.info("desinstalar: desinstalador do Windows aberto")
                return ""
            if self._kind == "appimage":
                img = _appimage()
                if img is None:
                    return "Não achei o arquivo da agenda."
                try:
                    autostart.set_enabled(False)
                except OSError as e:
                    log.warning("desinstalar: início automático: %s", e)
                img.unlink()
                log.info("desinstalar: AppImage apagado")
                if self._quit:
                    self._quit()
                return ""
        except OSError as e:
            log.warning("desinstalar: %s", e)
            return f"Não consegui desinstalar: {e}"
        return "Esta agenda está rodando a partir do código: não há o que desinstalar."
