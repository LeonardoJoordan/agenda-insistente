"""Servidor MCP (Model Context Protocol) da agenda, por stdio.

As ferramentas são os comandos de agenda/commands.py, os mesmos da linha de comando.
Implementação mínima do protocolo (JSON-RPC 2.0, uma mensagem por linha), sem o
pacote oficial: só initialize, ping, tools/list e tools/call, que é o que a agenda
usa, e sem as dependências pesadas dele (bom para empacotar o app).

Uso (ex.: Claude Code):  claude mcp add agenda -- /caminho/agendactl mcp
Nada além das mensagens vai para a saída padrão; avisos vão para stderr.
"""
from __future__ import annotations

import json
import sys
import traceback

from . import __version__ as VERSION
from .commands import BY_NAME, COMMANDS, INSTRUCTIONS, Context
from .service import AgendaError

SUPPORTED = ["2025-06-18", "2025-03-26", "2024-11-05"]


def _tool(c) -> dict:
    return {
        "name": c.name,
        "title": c.title,
        "description": c.desc,
        "inputSchema": c.input_schema(),
        "annotations": {"title": c.title, "readOnlyHint": c.read_only,
                        "destructiveHint": c.destructive, "idempotentHint": c.read_only,
                        "openWorldHint": c.open_world},
    }


class Server:
    def __init__(self, ctx: Context):
        self.ctx = ctx

    def handle(self, msg: dict) -> dict | None:
        """Uma mensagem → resposta (None para notificações)."""
        method = msg.get("method")
        mid = msg.get("id")
        is_request = "id" in msg
        params = msg.get("params") or {}
        try:
            if method == "initialize":
                asked = params.get("protocolVersion")
                result = {
                    "protocolVersion": asked if asked in SUPPORTED else SUPPORTED[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "agenda", "title": "Agenda Insistente", "version": VERSION},
                    "instructions": INSTRUCTIONS,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [_tool(c) for c in COMMANDS if c.mcp]}
            elif method == "tools/call":
                result = self.call(params.get("name"), params.get("arguments") or {})
            elif not is_request:
                return None                       # notificações (initialized, cancelled…)
            else:
                return {"jsonrpc": "2.0", "id": mid,
                        "error": {"code": -32601, "message": f"Método desconhecido: {method}"}}
        except Exception as e:                    # erro do servidor, não da ferramenta
            traceback.print_exc(file=sys.stderr)
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result} if is_request else None

    def call(self, name: str, args: dict) -> dict:
        cmd = BY_NAME.get(name)
        if cmd is None or not cmd.mcp:
            return {"isError": True, "content": [{"type": "text", "text": f"Ferramenta desconhecida: {name}"}]}
        try:
            result = cmd.execute(self.ctx, args)
        except AgendaError as e:                  # pedido inválido: a IA lê e corrige
            return {"isError": True, "content": [{"type": "text", "text": str(e)}]}
        text = json.dumps(result, ensure_ascii=False, indent=1)
        return {"content": [{"type": "text", "text": text}]}


def serve(db: str | None = None, demo: bool = False, stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    server = Server(Context(db=db, demo=demo))
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON inválido"}}
        else:
            if isinstance(msg, list):             # lote (versões antigas do protocolo)
                replies = [r for r in (server.handle(m) for m in msg) if r is not None]
                reply = replies or None
            else:
                reply = server.handle(msg)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(serve())
