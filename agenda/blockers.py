"""Situações em que a agenda NÃO deve pular na tela.

- Um app em tela cheia (apresentação, vídeo, jogo).
- Um programa escolhido pelo usuário aberto (lista em agenda/apps.py).

Tudo aqui falha para o lado de "não bloqueado": se não der para saber, a
agenda aparece. Sem dependências novas: /proc e xprop no Linux, tasklist e
shell32 no Windows.
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import subprocess
import sys
from pathlib import Path


def clean_name(name: str) -> str:
    name = name.strip().lower()
    return name[:-4] if name.endswith(".exe") else name


# ---- programas em execução -------------------------------------------------

def running_process_names() -> set[str]:
    if sys.platform.startswith("linux"):
        return _linux_processes()
    if sys.platform == "win32":
        return _windows_processes()
    return set()


def _linux_processes() -> set[str]:
    names: set[str] = set()
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            names.add(clean_name((d / "comm").read_text()))
            argv = (d / "cmdline").read_bytes().split(b"\0")
            argv0 = os.path.basename(argv[0].decode(errors="ignore"))
            if argv0:
                names.add(clean_name(argv0))
            # interpretadores (python3 app.py): o nome útil é o do script
            if clean_name(argv0).startswith(("python", "java", "node", "electron")) and len(argv) > 1:
                script = os.path.basename(argv[1].decode(errors="ignore"))
                names.add(clean_name(script.rsplit(".", 1)[0] if script.endswith(".py") else script))
        except OSError:
            continue                     # processo terminou no meio da leitura
    names.discard("")
    return names


def _windows_processes() -> set[str]:
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             timeout=3, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {clean_name(line.split('","')[0].strip('"')) for line in out.splitlines() if line}


def blocking_apps(apps: list[dict], running: set[str] | None = None) -> list[str]:
    """Nomes dos programas escolhidos que estão abertos. Cada programa tem
    "keys" (nomes de processo); chaves com * funcionam como curinga."""
    if not apps:
        return []
    running = running_process_names() if running is None else running
    hits = []
    for app in apps:
        for key in (clean_name(k) for k in app.get("keys", [])):
            if (key in running) if "*" not in key else any(fnmatch.fnmatchcase(n, key) for n in running):
                hits.append(app.get("name") or key)
                break
    return hits


# ---- tela cheia --------------------------------------------------------------

def fullscreen_active() -> bool:
    if sys.platform == "win32":
        return _windows_busy()
    if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE", "x11") == "x11":
        return _x11_fullscreen()
    return False


def _x11_fullscreen() -> bool:
    xprop = shutil.which("xprop")
    if not xprop:
        return False
    try:
        active = subprocess.run([xprop, "-root", "_NET_ACTIVE_WINDOW"], capture_output=True,
                                text=True, timeout=1).stdout
        wid = active.strip().split()[-1]
        if not wid.startswith("0x") or int(wid, 16) == 0:
            return False
        state = subprocess.run([xprop, "-id", wid, "_NET_WM_STATE"], capture_output=True,
                               text=True, timeout=1).stdout
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return False
    return "_NET_WM_STATE_FULLSCREEN" in state


def _windows_busy() -> bool:
    """SHQueryUserNotificationState: 2 = app em tela cheia, 3 = Direct3D em tela
    cheia, 4 = modo apresentação. (Não verificado em Windows real ainda.)"""
    try:
        import ctypes
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return False
        return state.value in (2, 3, 4)
    except (OSError, AttributeError):
        return False


def why_blocked(block_fullscreen: bool, apps: list[dict]) -> str:
    """Motivo do bloqueio ('' se pode aparecer)."""
    if block_fullscreen and fullscreen_active():
        return "tela cheia"
    apps = blocking_apps(apps)
    return ("aberto: " + ", ".join(apps)) if apps else ""
