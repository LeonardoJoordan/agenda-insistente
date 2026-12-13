"""Linha de comando e servidor MCP como processos de verdade, com banco e
preferências temporários (nada toca a agenda real).

    python3 -m unittest tests.test_cli_mcp
"""
import json
import os
# sem o cliente OAuth embutido (agenda/google_client.json): o teste decide se há cliente
os.environ["AGENDA_GOOGLE_CLIENT"] = ""
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db")
        # AGENDA_HOME: tudo (preferências inclusive) numa pasta temporária, também no
        # Windows, onde XDG_* não vale e o QSettings iria para o registro de verdade
        self.home = os.path.join(self.tmp.name, "home")
        self.env = dict(os.environ, XDG_CONFIG_HOME=os.path.join(self.tmp.name, "cfg"),
                        XDG_DATA_HOME=os.path.join(self.tmp.name, "data"), AGENDA_HOME=self.home,
                        QT_QPA_PLATFORM="offscreen", PYTHONPATH=ROOT)

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, ok=True):
        p = subprocess.run([sys.executable, "-m", "agenda.cli", "--db", self.db, "--json", *args],
                           capture_output=True, text=True, encoding="utf-8",
                           env=self.env, cwd=self.tmp.name, timeout=60)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        self.assertEqual(p.returncode, 1)
        return json.loads(p.stdout)["error"]           # com --json, o erro também é JSON


class CliTest(Base):
    def test_task_lifecycle(self):
        t = self.cli("nova", "13:00-14:30 Reunião com o médico", "--data", "amanha")["task"]
        self.assertEqual((t["start"], t["end"], t["kind"]), ("13:00", "14:30", "block"))
        short = t["id"][:8]                               # prefixo do id basta
        self.cli("editar", short, "--inicio", "15:00")
        self.assertEqual(self.cli("ver", short)["end"], "16:30")
        self.assertEqual([x["id"] for x in self.cli("buscar", "MEDICO")], [t["id"]])
        self.cli("concluir", short)
        self.assertTrue(self.cli("ver", short)["done"])
        self.cli("apagar", short)
        self.assertEqual(self.cli("dia", "amanha")["tasks"], [])
        self.cli("restaurar", t["id"])
        self.assertEqual(len(self.cli("dia", "amanha")["tasks"]), 1)

    def test_errors_exit_1(self):
        self.assertIn("depois do início", self.cli("nova", "texto", "--inicio", "10:00", "--fim", "09:00",
                                                   ok=False))
        self.assertIn("não encontrada", self.cli("ver", "abcdef12", ok=False).lower())
        self.assertIn("não está aberta", self.cli("esconder", ok=False))

    def test_prefs_validated_and_isolated(self):
        self.cli("pref", "upcomingMode", "all")
        self.assertEqual(self.cli("prefs")["upcomingMode"]["value"], "all")
        self.cli("pref", "nagIntervalMin", "45", ok=False)
        conf = os.path.join(self.home, "config", "AgendaInsistente", "Agenda.ini")
        self.assertTrue(os.path.exists(conf))           # e não no registro nem em ~/.config

    def test_repeat_and_scope(self):
        t = self.cli("nova", "08:00 Remédio", "--data", "2030-03-04")["task"]       # segunda
        r = self.cli("repetir", t["id"][:8], "semanal", "--dias", "seg,qua", "--vezes", "4")
        self.assertEqual(r["repeat_rule"]["text"], "toda seg e qua, 4 vezes")
        day = self.cli("dia", "2030-03-06")["tasks"]
        self.assertEqual([(x["title"], x["repeat"]) for x in day], [("Remédio", "toda seg e qua, 4 vezes")])
        vid = day[0]["id"]
        self.assertTrue(vid.startswith("r:"))
        short = vid.split(":")[1][:8] + "@06/03/2030"                         # forma curta da CLI
        self.cli("editar", short, "--inicio", "09:00", "--escopo", "proximos")
        self.assertEqual([self.cli("dia", d)["tasks"][0]["start"] for d in ("2030-03-04", "2030-03-06", "2030-03-11")],
                         ["08:00", "09:00", "09:00"])
        self.assertEqual(len(self.cli("dia", "2030-03-13")["tasks"]), 1)        # 04, 06, 11, 13: a 4ª
        self.assertEqual(self.cli("dia", "2030-03-18")["tasks"], [])           # não há 5ª
        v11 = self.cli("dia", "2030-03-11")["tasks"][0]["id"]
        self.assertIn("só para um dia", self.cli("editar", v11, "--data", "+1", "--escopo", "following", ok=False))
        self.cli("apagar", v11, "--escopo", "following")
        self.assertEqual(self.cli("dia", "2030-03-11")["tasks"], [])
        self.assertEqual(len(self.cli("dia", "2030-03-06")["tasks"]), 1)
        self.assertIn("freq", self.cli("repetir", t["id"], "toda-hora", ok=False))

    def test_status_closed(self):
        self.assertFalse(self.cli("status")["running"])


class McpTest(Base):
    def rpc(self, *msgs):
        p = subprocess.run([sys.executable, "-m", "agenda.cli", "--db", self.db, "mcp"],
                           # UTF-8 de verdade, como um cliente MCP (não "é")
                           input="".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs),
                           capture_output=True, text=True, encoding="utf-8",
                           env=self.env, cwd=self.tmp.name, timeout=60)
        self.assertEqual(p.stderr, "")
        return {r["id"]: r for r in map(json.loads, p.stdout.splitlines())}

    def call(self, i, name, **args):
        return {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                "params": {"name": name, "arguments": args}}

    def test_session(self):
        r = self.rpc(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "teste", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            self.call(3, "add_task", text="16:00-17:30 Dentista", date="amanhã"),
            self.call(4, "list_day", date="amanhã"),
            self.call(5, "add_task", text="x", start="10:00", end="09:00"),
            self.call(6, "nao_existe"),
            {"jsonrpc": "2.0", "id": 7, "method": "bogus"},
            self.call(8, "list_day", foo=1),
            self.call(9, "add_task", text="07:00 Yoga", date="2030-01-01"),
        )
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("instructions", r[1]["result"])
        tools = {t["name"]: t for t in r[2]["result"]["tools"]}
        self.assertGreaterEqual(len(tools), 22)
        self.assertTrue(tools["list_day"]["annotations"]["readOnlyHint"])
        self.assertTrue(tools["delete_task"]["annotations"]["destructiveHint"])
        for t in tools.values():
            self.assertEqual(t["inputSchema"]["type"], "object")
        self.assertFalse(r[3]["result"].get("isError"))
        day = json.loads(r[4]["result"]["content"][0]["text"])
        self.assertEqual([t["title"] for t in day["tasks"]], ["Dentista"])
        self.assertTrue(r[5]["result"]["isError"])
        self.assertTrue(r[6]["result"]["isError"])
        self.assertEqual(r[7]["error"]["code"], -32601)
        self.assertTrue(r[8]["result"]["isError"])
        self.assertIn("set_repeat", tools)
        self.assertIn("scope", tools["update_task"]["inputSchema"]["properties"])
        yid = json.loads(r[9]["result"]["content"][0]["text"])["task"]["id"]
        r2 = self.rpc(self.call(1, "set_repeat", id=yid, freq="daily", interval=15),
                      self.call(2, "list_day", date="2030-01-16"))
        self.assertFalse(r2[1]["result"].get("isError"), r2[1])
        day = json.loads(r2[2]["result"]["content"][0]["text"])
        self.assertEqual([(t["title"], t["repeat"]) for t in day["tasks"]], [("Yoga", "a cada 15 dias")])


class GoogleCliTest(Base):
    """Eventos do Google já sincronizados (sem rede): leitura, recusa de escrita e escolha."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, ROOT)
        from agenda.data import Repository
        repo = Repository(self.db)
        repo.gcal_store_calendars([{"id": "eu@x", "summary": "Pessoal", "primary": True},
                                   {"id": "trab@x", "summary": "Trabalho"}])
        repo.gcal_select("trab@x", True)
        ev = lambda uid, t, a, b, ad=False: {"uid": uid, "event_id": uid, "summary": t, "all_day": ad,
                                            "start": a, "end": b}
        repo.gcal_replace_window("eu@x", "2030-01-01", "2030-02-01",
                                 [ev("eu@x/1", "Aniversário", "2030-01-10", "2030-01-11", True)], "agora")
        repo.gcal_replace_window("trab@x", "2030-01-01", "2030-02-01",
                                 [ev("trab@x/2", "Reunião", "2030-01-10T09:00", "2030-01-10T10:30")], "agora")
        repo.cx.close()

    def test_read_only_and_select(self):
        day = self.cli("dia", "2030-01-10")["tasks"]
        self.assertEqual([(t["title"], t["kind"], t["source"]) for t in day],
                         [("Aniversário", "all_day", "google"), ("Reunião", "google", "google")])
        gid = day[1]["id"]
        self.assertEqual(self.cli("ver", gid)["calendar"], "Trabalho")
        self.assertIn("só leitura", self.cli("concluir", gid, ok=False))
        self.assertIn("só leitura", self.cli("apagar", gid, ok=False))
        st = self.cli("google")
        self.assertEqual((st["configured"], st["connected"], st["account"]), (False, False, "eu@x"))
        self.cli("google-escolher", "trab", "--modo", "remove")
        self.assertEqual([t["title"] for t in self.cli("dia", "2030-01-10")["tasks"]], ["Aniversário"])
        self.assertIn("não encontrada", self.cli("google-escolher", "Inexistente", ok=False))
        self.assertIn("não está conectado", self.cli("google-sincronizar", ok=False))
        self.assertIn("No such file", self.cli("google-cliente", "/nao/existe.json", ok=False))

    def test_mcp_hides_cli_only(self):
        r = McpTest.rpc(self, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": "google_connect", "arguments": {}}})
        names = {t["name"] for t in r[1]["result"]["tools"]}
        self.assertTrue({"google_status", "google_select_calendars", "google_sync"} <= names)
        self.assertFalse({"google_connect", "google_disconnect", "google_set_client"} & names)
        self.assertTrue(r[2]["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
