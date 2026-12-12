"""Canal local entre o app aberto e a linha de comando/MCP (QLocalServer).

Os dados não passam por aqui: a linha de comando grava direto no banco, e o app
percebe (pedido "refresh", ou sozinho em alguns segundos). O canal serve para o que
só o app aberto faz: mostrar a janela num dia, esconder, encerrar, escala.
Também garante uma instância só por banco: abrir de novo traz a primeira para frente.

Protocolo: uma linha JSON {"cmd": ..., "args": {...}} e uma linha JSON de resposta.
O nome do canal depende do usuário e do caminho do banco (--demo é outro app).
"""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import sys

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def server_name(db_path: str, prefix: str = "agenda-insistente") -> str:
    """Nome do canal. No Linux fica em XDG_RUNTIME_DIR (pasta só do usuário, 0700): no
    /tmp, que é de todos, outro usuário da máquina poderia ocupar o nome antes e
    responder no lugar do app. No Windows é um pipe nomeado (UserAccessOption).
    prefix "agenda-prototipo" = o canal das versões antigas (sempre no /tmp)."""
    key = os.path.abspath(db_path).encode()
    user = "".join(c for c in getpass.getuser() if c.isalnum())[:16]
    name = f"{prefix}-{user}-{hashlib.sha1(key).hexdigest()[:10]}"
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if prefix == "agenda-insistente" and sys.platform.startswith("linux") and runtime and os.path.isdir(runtime):
        return os.path.join(runtime, name)
    return name


class IpcServer(QObject):
    """No app: recebe pedidos e responde com handler(cmd, args) -> dict."""

    def __init__(self, name: str, handler, parent=None):
        super().__init__(parent)
        self._name = name
        self._handler = handler
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)   # só o próprio usuário
        self._server.newConnection.connect(self._on_new)
        self._buffers: dict[QLocalSocket, bytes] = {}

    def listen(self) -> bool:
        QLocalServer.removeServer(self._name)       # canal velho de um app que caiu
        return self._server.listen(self._name)

    def _on_new(self) -> None:
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            self._buffers[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._on_read(s))
            sock.disconnected.connect(lambda s=sock: self._drop(s))

    def _drop(self, sock) -> None:
        self._buffers.pop(sock, None)
        sock.deleteLater()

    def _on_read(self, sock) -> None:
        self._buffers[sock] = self._buffers.get(sock, b"") + bytes(sock.readAll())
        if b"\n" not in self._buffers[sock]:
            return
        line, _, _ = self._buffers[sock].partition(b"\n")
        try:
            req = json.loads(line.decode("utf-8"))
            reply = self._handler(req.get("cmd", ""), req.get("args") or {})
        except Exception as e:                     # o app não pode cair por um pedido ruim
            reply = {"ok": False, "error": str(e)}
        sock.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
        sock.flush()
        sock.disconnectFromServer()


def call(name: str, cmd: str, args: dict | None = None, timeout_ms: int = 3000) -> dict | None:
    """Na linha de comando: manda um pedido ao app. None = o app não está aberto."""
    if QCoreApplication.instance() is None:
        call._app = QCoreApplication([])            # QLocalSocket precisa de uma instância
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(timeout_ms):
        return None
    sock.write((json.dumps({"cmd": cmd, "args": args or {}}, ensure_ascii=False) + "\n").encode("utf-8"))
    sock.waitForBytesWritten(timeout_ms)
    data = b""
    while b"\n" not in data:
        if not sock.waitForReadyRead(timeout_ms):
            break
        data += bytes(sock.readAll())
    sock.disconnectFromServer()
    if b"\n" not in data:
        return {"ok": False, "error": "o app não respondeu"}
    return json.loads(data.partition(b"\n")[0].decode("utf-8"))
