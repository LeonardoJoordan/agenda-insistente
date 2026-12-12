"""Catálogo de programas para a lista "programas com prioridade sobre a agenda".

Linux: lê os atalhos .desktop (sistema, usuário, Flatpak, Snap), como o menu do
Cinnamon. Cada programa guarda "chaves": os nomes de processo que o identificam
quando está aberto (binário do Exec, --command do Flatpak, StartupWMClass...).
Windows (não verificado): lista os programas com janela aberta agora.

A seleção fica em Preferences.blockedApps, como JSON: [{id, name, icon, keys}].
"""
from __future__ import annotations

import configparser
import json
import os
import shlex
import sys
import unicodedata
from pathlib import Path

from PySide6.QtCore import Property, QObject, QSize, Signal, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtQuick import QQuickImageProvider

from . import blockers
from .prefs import Preferences

# Programas que só "embrulham" outro: a chave útil é o argumento seguinte.
WRAPPERS = {"env", "sh", "bash", "dash", "python", "python3", "java", "electron", "node",
            "wine", "mono", "perl", "ruby", "gjs", "xdg-open", "sudo", "pkexec", "nohup"}
# Programas cujo processo em execução tem outro nome que o do atalho.
# (Impress, Calc e Writer são o mesmo processo: marcar um bloqueia com qualquer um.)
PROCESS_ALIASES = {"libreoffice": ["soffice.bin"], "soffice": ["soffice.bin"]}
DESKTOP_DIRS = [
    Path.home() / ".local/share/applications",
    Path.home() / ".local/share/flatpak/exports/share/applications",
    Path("/var/lib/flatpak/exports/share/applications"),
    Path("/var/lib/snapd/desktop/applications"),
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
]


def _sort_key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain.casefold()


# ---- Linux: atalhos .desktop ----------------------------------------------

def _exec_keys(exec_line: str) -> list[str]:
    try:
        toks = shlex.split(exec_line)
    except ValueError:
        toks = exec_line.split()
    toks = [t for t in toks if not t.startswith("%") and t not in ("@@", "@@u")]
    keys: list[str] = []
    i = 0
    while i < len(toks) and (toks[i] == "env" or ("=" in toks[i] and not toks[i].startswith("-"))):
        i += 1                                   # env VAR=valor ...
    if i >= len(toks):
        return keys
    head = os.path.basename(toks[i])
    if head == "flatpak":
        cmd = [t.split("=", 1)[1] for t in toks if t.startswith("--command=")]
        if cmd:
            keys.append(os.path.basename(cmd[0]))
        else:
            ids = [t for t in toks[i + 1:] if t != "run" and not t.startswith("-")]
            if ids:
                keys.append(ids[0].rsplit(".", 1)[-1])
    elif head in WRAPPERS:
        rest = [t for t in toks[i + 1:] if not t.startswith("-") and "=" not in t]
        if rest:
            keys.append(os.path.basename(rest[0]))
    else:
        keys.append(head)
    return keys


def _desktop_entry(path: Path, desktops: set[str]) -> dict | None:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
        e = cp["Desktop Entry"]
    except (configparser.Error, KeyError, UnicodeDecodeError, OSError):
        return None
    if e.get("Type", "Application") != "Application":
        return None
    if e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
        return None
    only = {d for d in e.get("OnlyShowIn", "").split(";") if d}
    never = {d for d in e.get("NotShowIn", "").split(";") if d}
    if (only and not (only & desktops)) or (never & desktops):
        return None
    name = e.get("Name[pt_BR]") or e.get("Name[pt]") or e.get("Name")
    if not name:
        return None
    keys = _exec_keys(e.get("Exec", ""))
    for extra in (e.get("TryExec"), e.get("StartupWMClass")):
        if extra:
            keys.append(os.path.basename(extra))
    keys = {blockers.clean_name(k) for k in keys if k} - {""} - WRAPPERS
    for k in list(keys):
        base = k.split("-", 1)[0]
        keys.update(PROCESS_ALIASES.get(k, []) + PROCESS_ALIASES.get(base, []))
    keys = sorted(keys)
    if not keys:
        return None
    return {"id": path.stem, "name": name.strip(), "icon": e.get("Icon", "").strip(), "keys": keys}


def _linux_apps() -> list[dict]:
    desktops = {d for d in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if d}
    found: dict[str, dict] = {}
    for d in DESKTOP_DIRS:                       # o primeiro diretório tem prioridade
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.desktop")):
            if f.stem in found:
                continue
            entry = _desktop_entry(f, desktops)
            if entry:
                found[f.stem] = entry
    return list(found.values())


# ---- Windows: programas com janela aberta (não verificado) ----------------

def _windows_apps() -> list[dict]:
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        exes: set[str] = set()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def on_window(hwnd, _):
            if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                h = kernel32.OpenProcess(0x1000, False, pid.value)
                if h:
                    buf = ctypes.create_unicode_buffer(520)
                    size = wintypes.DWORD(520)
                    if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                        exes.add(buf.value)
                    kernel32.CloseHandle(h)
            return True

        user32.EnumWindows(on_window, 0)
    except (OSError, AttributeError):
        return []
    out = []
    for exe in sorted(exes):
        key = blockers.clean_name(os.path.basename(exe))
        out.append({"id": "win:" + key, "name": key.capitalize(), "icon": exe, "keys": [key]})
    return out


def installed_apps() -> list[dict]:
    if sys.platform.startswith("linux"):
        return _linux_apps()
    if sys.platform == "win32":
        return _windows_apps()
    return []


# ---- seleção salva --------------------------------------------------------

def parse_selection(raw: str) -> list[dict]:
    """JSON da seleção; aceita o formato antigo (nomes separados por vírgula)."""
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict) and d.get("keys")]
    except ValueError:
        pass
    return [{"id": "nome:" + n.strip(), "name": n.strip(), "icon": "", "keys": [n.strip()]}
            for n in raw.split(",") if n.strip()]


class AppCatalog(QObject):
    appsChanged = Signal()
    selectionChanged = Signal()

    def __init__(self, prefs: Preferences, parent=None):
        super().__init__(parent)
        self._prefs = prefs
        self._apps: list[dict] = []
        prefs.blockedAppsChanged.connect(self.selectionChanged)

    def _selection(self) -> list[dict]:
        return parse_selection(self._prefs.get("blockedApps"))

    @Slot()
    def refresh(self) -> None:
        """Relê os programas e marca os abertos agora (chamado ao abrir a lista)."""
        running = blockers.running_process_names()
        chosen = {a["id"]: a for a in self._selection()}
        apps = installed_apps()
        known = {a["id"] for a in apps}
        apps += [a for a in chosen.values() if a["id"] not in known]   # escolhidos que sumiram
        for a in apps:
            a["open"] = any(k in running for k in a["keys"])
            a["checked"] = a["id"] in chosen
            a["group"] = "Abertos agora" if a["open"] else "Todos os programas"
        apps.sort(key=lambda a: (not a["open"], _sort_key(a["name"])))
        self._apps = apps
        self.appsChanged.emit()

    @Slot(str, bool)
    def setChecked(self, app_id: str, on: bool) -> None:
        sel = [a for a in self._selection() if a["id"] != app_id]
        if on:
            app = next((a for a in self._apps if a["id"] == app_id), None)
            if app:
                sel.append({k: app[k] for k in ("id", "name", "icon", "keys")})
        # Não reemite appsChanged: recriar a lista faria a rolagem voltar ao topo.
        # O QML lê o estado das caixas em checkedIds (via selectionChanged).
        self._prefs.set("blockedApps", json.dumps(sel, ensure_ascii=False))

    def _get_apps(self):
        return self._apps

    def _summary(self):
        names = [a["name"] for a in self._selection()]
        return ", ".join(names)

    def _checked_ids(self):
        return [a["id"] for a in self._selection()]

    apps = Property("QVariantList", _get_apps, notify=appsChanged)
    checkedIds = Property("QVariantList", _checked_ids, notify=selectionChanged)
    summary = Property(str, _summary, notify=selectionChanged)


def _desktop_icon_theme() -> str:
    """Tema de ícones do Cinnamon/GNOME, se o Qt não o descobriu sozinho."""
    import subprocess
    for schema in ("org.cinnamon.desktop.interface", "org.gnome.desktop.interface"):
        try:
            out = subprocess.run(["gsettings", "get", schema, "icon-theme"], capture_output=True,
                                 text=True, timeout=2).stdout.strip().strip("'")
        except (OSError, subprocess.SubprocessError):
            continue
        if out:
            return out
    return ""


class AppIconProvider(QQuickImageProvider):
    """image://appicon/<nome do tema ou caminho> → ícone do programa."""

    def __init__(self):
        # Pixmap: atendido na thread da interface (QIcon/QPixmap não são seguros fora dela).
        super().__init__(QQuickImageProvider.ImageType.Pixmap)
        if not QIcon.themeName():      # ex.: plataforma offscreen (snapshots)
            dirs = [Path.home() / ".local/share/icons", Path.home() / ".icons",
                    Path.home() / ".local/share/flatpak/exports/share/icons",
                    Path("/var/lib/flatpak/exports/share/icons"),
                    Path("/usr/local/share/icons"), Path("/usr/share/icons")]
            QIcon.setThemeSearchPaths(QIcon.themeSearchPaths() + [str(d) for d in dirs if d.is_dir()])
            QIcon.setFallbackSearchPaths(QIcon.fallbackSearchPaths() + ["/usr/share/pixmaps"])
            QIcon.setThemeName(_desktop_icon_theme() or "hicolor")
            QIcon.setFallbackThemeName("hicolor")

    def requestPixmap(self, icon_id: str, size: QSize, requested: QSize) -> QPixmap:
        side = max(requested.width(), requested.height(), 32)
        icon = QIcon(icon_id) if os.path.isabs(icon_id) else QIcon.fromTheme(icon_id)
        if icon.isNull():
            icon = QIcon.fromTheme("application-x-executable")
        return icon.pixmap(side, side)
