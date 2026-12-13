"""Linha de comando da agenda: os mesmos comandos do MCP (agenda/commands.py).

  agendactl dia amanhã
  agendactl nova "13:00-14:30 Reunião" --data sexta --importante
  agendactl concluir 3f2a9c1b
  agendactl pendentes
  agendactl mostrar 25/12
  agendactl --json proximas          # saída em JSON (para scripts)
  agendactl mcp                      # servidor MCP (stdio), para uma IA usar

Opções gerais: --db CAMINHO (outro banco), --demo (banco de demonstração), --json.
Sem a agenda aberta, tudo o que é de dados funciona; a tela é avisada se estiver aberta.
"""
from __future__ import annotations

import argparse
import json
import sys

from .commands import COMMANDS, Context
from .service import AgendaError


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="agendactl", description="Agenda Insistente pela linha de comando (as mesmas ações do MCP).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Use \"agendactl COMANDO -h\" para os detalhes de cada um.\n"
               "Servidor MCP para IAs: agendactl mcp")
    from . import __version__
    ap.add_argument("--version", action="version", version=f"agendactl (Agenda Insistente) {__version__}")
    ap.add_argument("--db", help="caminho do banco SQLite (padrão: o da agenda)")
    ap.add_argument("--demo", action="store_true", help="usar o banco de demonstração")
    ap.add_argument("--json", action="store_true", help="saída em JSON")
    sub = ap.add_subparsers(dest="command", metavar="COMANDO")
    for c in COMMANDS:
        sp = sub.add_parser(c.cli, aliases=c.aliases, help=c.title, description=c.desc)
        sp.set_defaults(_cmd=c)
        for p in c.params:
            kw: dict = {"help": p.desc}
            if p.positional:
                if p.type == "array":
                    kw["nargs"] = "+" if p.required else "*"
                elif not p.required:
                    kw["nargs"] = "?"
                sp.add_argument(p.name, metavar=p.name.upper(), **kw)
            else:
                flag = p.cli or "--" + p.name.replace("_", "-")
                if p.flag:
                    sp.add_argument(flag, dest=p.name, action="store_true", default=None, **kw)
                else:
                    if p.type == "integer":
                        kw["type"] = int
                    if p.enum:
                        kw["choices"] = p.enum
                    sp.add_argument(flag, dest=p.name, metavar="VALOR", **kw)
    mcp = sub.add_parser("mcp", help="servidor MCP (stdio) para uma IA usar a agenda")
    mcp.set_defaults(_cmd="mcp")
    return ap


def _utf8_stdio() -> None:
    """Entrada e saída sempre em UTF-8. No Windows, em pipe, o Python usa a página de
    código local (cp1252): o MCP (UTF-8 por definição) caía ao escrever "✱" e gravava
    "Remédio" como "RemÃ©dio". No console e no Linux já é UTF-8: não muda nada.
    newline="\\n": o MCP separa mensagens por "\\n" (sem isso o Windows manda "\\r\\n")."""
    for name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            if name == "stdin":
                stream.reconfigure(encoding="utf-8")
            else:
                stream.reconfigure(encoding="utf-8", newline="\n")
        except (ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()
    ap = _parser()
    ns = ap.parse_args(argv)
    if not getattr(ns, "_cmd", None):
        ap.print_help()
        return 0
    from . import logs
    # só no arquivo: a saída do comando (e o stdout do MCP) não se mistura com o registro
    logs.setup("agendactl", console=False)
    if ns._cmd == "mcp":
        from .mcp_server import serve
        return serve(db=ns.db, demo=ns.demo)
    cmd = ns._cmd
    args = {p.name: getattr(ns, p.name) for p in cmd.params if getattr(ns, p.name, None) is not None}
    ctx = Context(db=ns.db, demo=ns.demo)
    try:
        result = cmd.execute(ctx, args)
    except AgendaError as e:
        if ns.json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            print(f"erro: {e}", file=sys.stderr)
        return 1
    if ns.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(cmd.fmt(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
