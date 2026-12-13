"""Situações em que a agenda NÃO deve pular na tela.

- Um app em tela cheia (apresentação, vídeo, jogo).
- Um programa escolhido pelo usuário **em uso**: a janela ativa é dele (lista em
  agenda/apps.py). Desde a 1.1.0 (pedido do usuário), minimizar ou trocar de janela já
  libera: a pessoa parou a videoaula para abrir outro programa, a agenda aparece.
  Se não der para saber qual é a janela ativa (Wayland, sem xprop), vale a regra
  antiga: o programa estar aberto.

Tudo o mais falha para o lado de "não bloqueado": se não der para saber, a agenda
aparece. Sem dependências novas: /proc e xprop no Linux, tasklist, user32 e shell32
no Windows.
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


def _linux_names_of(d: Path) -> set[str]:
    """Nomes de um processo (/proc/<pid>): comm, argv[0] e, nos interpretadores, o script."""
    names: set[str] = set()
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
        pass                             # processo terminou no meio da leitura
    names.discard("")
    return names


def _linux_processes() -> set[str]:
    names: set[str] = set()
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            names |= _linux_names_of(d)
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


# ---- janela em uso ------------------------------------------------------------

def foreground_names() -> set[str] | None:
    """Nomes do programa dono da janela ativa (processo e, no X11, a classe da janela).
    Conjunto vazio = nenhuma janela ativa; None = não deu para saber."""
    if sys.platform == "win32":
        return _windows_foreground()
    if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE", "x11") == "x11":
        return _x11_foreground()
    return None


def _x11_active_window(xprop: str) -> str | None:
    out = subprocess.run([xprop, "-root", "_NET_ACTIVE_WINDOW"], capture_output=True,
                         text=True, timeout=1).stdout
    wid = out.strip().split()[-1]
    if not wid.startswith("0x"):
        return None
    return wid if int(wid, 16) != 0 else ""


def _x11_foreground() -> set[str] | None:
    xprop = shutil.which("xprop")
    if not xprop:
        return None
    try:
        wid = _x11_active_window(xprop)
        if wid is None:
            return None
        if wid == "":
            return set()
        out = subprocess.run([xprop, "-id", wid, "_NET_WM_PID", "WM_CLASS"], capture_output=True,
                             text=True, timeout=1).stdout
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None
    names: set[str] = set()
    for line in out.splitlines():
        if line.startswith("_NET_WM_PID") and "=" in line:
            pid = line.split("=", 1)[1].strip()
            if pid.isdigit():
                names |= _linux_names_of(Path("/proc") / pid)
        elif line.startswith("WM_CLASS") and "=" in line:     # "Navigator", "firefox"
            names |= {clean_name(c.strip().strip('"')) for c in line.split("=", 1)[1].split(",")}
    names.discard("")
    return names


def _windows_foreground() -> set[str] | None:
    try:
        import ctypes
        from ctypes import wintypes
        # instâncias próprias: os tipos abaixo não vazam para o ctypes.windll de outros módulos
        user32 = ctypes.WinDLL("user32")
        kernel32 = ctypes.WinDLL("kernel32")
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                        ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return set()
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        handle = kernel32.OpenProcess(0x1000, False, pid.value)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return None
        finally:
            kernel32.CloseHandle(handle)
        return {clean_name(os.path.basename(buf.value))}
    except (OSError, AttributeError):
        return None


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


def why_blocked(block_fullscreen: bool, apps: list[dict], foreground=foreground_names) -> str:
    """Motivo do bloqueio ('' se pode aparecer)."""
    if block_fullscreen and fullscreen_active():
        return "tela cheia"
    if not apps:
        return ""
    names = foreground()
    if names is None:                    # sem saber a janela ativa: vale estar aberto
        hits = blocking_apps(apps)
        return ("aberto: " + ", ".join(hits)) if hits else ""
    hits = blocking_apps(apps, names)
    return ("em uso: " + ", ".join(hits)) if hits else ""
