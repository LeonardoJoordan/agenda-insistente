"""Google Agenda (agenda/gcal.py): eventos da API, lugar na página, sincronização,
login e renovação — tudo com http falso, sem rede.

    python3 -m unittest tests.test_gcal
"""
import json
import urllib.parse
import os
# sem o cliente OAuth embutido (agenda/google_client.json): o teste decide se há cliente
os.environ["AGENDA_GOOGLE_CLIENT"] = ""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agenda import gcal                                   # noqa: E402
from agenda.data import Repository                         # noqa: E402


def ev(id, start, end, **kw):
    k = "date" if len(start) == 10 else "dateTime"
    return {"id": id, "status": "confirmed", "summary": kw.pop("summary", id),
            "start": {k: start}, "end": {k: end}, **kw}


class NormalizeTest(unittest.TestCase):
    def test_timezone_to_brasilia(self):
        r = gcal.normalize_event(ev("a", "2026-12-14T13:00:00Z", "2026-12-14T14:30:00Z"), "c")
        self.assertEqual((r["start"], r["end"], r["all_day"]), ("2026-12-14T10:00", "2026-12-14T11:30", False))
        r = gcal.normalize_event(ev("b", "2026-12-14T10:00:00-05:00", "2026-12-14T11:00:00-05:00"), "c")
        self.assertEqual(r["start"], "2026-12-14T12:00")
        self.assertEqual(r["uid"], "c/b")

    def test_skips(self):
        self.assertIsNone(gcal.normalize_event(ev("x", "2026-12-14", "2026-12-15", status="cancelled"), "c"))
        self.assertIsNone(gcal.normalize_event(ev("x", "2026-12-14", "2026-12-15", eventType="workingLocation"), "c"))
        declined = ev("x", "2026-12-14T10:00:00-03:00", "2026-12-14T11:00:00-03:00",
                      attendees=[{"self": True, "responseStatus": "declined"}])
        self.assertIsNone(gcal.normalize_event(declined, "c"))
        self.assertEqual(gcal.normalize_event(ev("x", "2026-12-14", "2026-12-15"), "c")["summary"], "x")


class PlaceTest(unittest.TestCase):
    def place(self, start, end, iso, all_day=False):
        return gcal.place_on_page({"start": start, "end": end, "all_day": all_day}, iso)

    def test_normal_and_line(self):
        self.assertEqual(self.place("2026-12-14T10:00", "2026-12-14T11:30", "2026-12-14"),
                         {"kind": "timed", "start": 600, "end": 690, "label": "10:00–11:30", "off": False})
        self.assertEqual(self.place("2026-12-14T10:15", "2026-12-14T10:30", "2026-12-14")["label"], "10:15")
        self.assertIsNone(self.place("2026-12-14T10:00", "2026-12-14T11:00", "2026-12-15"))

    def test_madrugada_is_in_its_own_day(self):
        # a página é o dia do calendário; a faixa visível (layout) cuida do que fica fora
        p = self.place("2026-12-14T03:00", "2026-12-14T04:00", "2026-12-14")
        self.assertEqual(p, {"kind": "timed", "start": 180, "end": 240, "label": "03:00–04:00", "off": False})
        p = self.place("2026-12-15T00:30", "2026-12-15T00:45", "2026-12-15")      # curto: uma linha
        self.assertEqual((p["start"], p["end"], p["label"], p["off"]), (30, 60, "00:30", False))
        self.assertIsNone(self.place("2026-12-15T00:30", "2026-12-15T00:45", "2026-12-14"))

    def test_crossing_midnight_splits_marked(self):
        p = self.place("2026-12-14T23:00", "2026-12-15T02:00", "2026-12-14")
        self.assertEqual((p["start"], p["end"], p["label"], p["off"]), (1380, 1440, "23:00–02:00", True))
        p = self.place("2026-12-14T23:00", "2026-12-15T02:00", "2026-12-15")
        self.assertEqual((p["start"], p["end"], p["label"], p["off"]), (0, 120, "23:00–02:00", True))
        self.assertEqual(self.place("2026-12-14T22:00", "2026-12-15T00:00", "2026-12-14")["off"], False)
        self.assertIsNone(self.place("2026-12-14T22:00", "2026-12-15T00:00", "2026-12-15"))
        self.assertEqual(gcal.pages_of({"start": "2026-12-14T23:00", "end": "2026-12-15T02:00",
                                        "all_day": False}), [date(2026, 12, 14), date(2026, 12, 15)])

    def test_all_day_and_multi_day(self):
        self.assertEqual(self.place("2026-12-14", "2026-12-16", "2026-12-15", True), {"kind": "allday", "note": ""})
        self.assertIsNone(self.place("2026-12-14", "2026-12-16", "2026-12-16", True))   # fim exclusivo
        notes = [self.place("2026-12-18T18:00", "2026-12-20T14:00", d)
                 for d in ("2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21")]
        self.assertEqual([n and n["note"] for n in notes], [None, "desde 18:00", "", "até 14:00", None])


class FakeHttp:
    """Responde como o Google: token, lista de agendas e eventos."""

    def __init__(self):
        self.calls = []
        self.expired = False
        self.events = {"primary@x": [ev("e1", "2026-12-14T13:00:00Z", "2026-12-14T14:00:00Z", summary="Dentista")],
                       "fam@x": [ev("e2", "2026-12-15", "2026-12-16", summary="Aniversário")]}

    def __call__(self, method, url, data=None, headers=None, timeout=30):
        self.calls.append((method, url.split("?")[0], data, headers))
        if url.startswith(gcal.REVOKE_URL):
            return 200, {}
        if url.startswith(gcal.TOKEN_URL):
            if data.get("grant_type") == "refresh_token" and self.expired:
                return 400, {"error": "invalid_grant"}
            return 200, {"access_token": "AT2", "expires_in": 3600}
        if headers and headers.get("Authorization") == "Bearer OLD":
            return 401, {"error": {"message": "expired"}}
        if "/calendarList" in url:
            return 200, {"items": [{"id": "primary@x", "summary": "Eu", "primary": True, "backgroundColor": "#123"},
                                   {"id": "fam@x", "summary": "Família"}]}
        cal = url.split("/calendars/")[1].split("/")[0].replace("%40", "@")
        return 200, {"items": self.events.get(cal, [])}


class BundledClientTest(unittest.TestCase):
    """O cliente do pacote vale quando o usuário não instalou um próprio; o próprio vence."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bundled = self.dir / "pacote.json"
        self.bundled.write_text(json.dumps({"installed": {"client_id": "PACOTE", "client_secret": "S"}}))
        self.cfg = self.dir / "cfg"
        self.cfg.mkdir()

    def tearDown(self):
        os.environ["AGENDA_GOOGLE_CLIENT"] = ""
        self.tmp.cleanup()

    def test_sources(self):
        auth = gcal.GoogleAuth(self.cfg)
        self.assertEqual((auth.configured(), auth.client_source()), (False, ""))
        os.environ["AGENDA_GOOGLE_CLIENT"] = str(self.bundled)
        self.assertEqual((auth.configured(), auth.client_source()), (True, "bundled"))
        self.assertEqual(auth.client()["client_id"], "PACOTE")
        (self.cfg / gcal.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "MEU", "client_secret": "S"}}))
        self.assertEqual((auth.client_source(), auth.client()["client_id"]), ("own", "MEU"))
        os.environ["AGENDA_GOOGLE_CLIENT"] = str(self.dir / "nao-existe.json")
        self.assertEqual(auth.client_source(), "own")
        (self.cfg / gcal.CLIENT_FILE).unlink()
        self.assertEqual((auth.configured(), auth.client_source()), (False, ""))


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / gcal.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "ID", "client_secret": "S"}}))
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "access_token": "OLD",
                                                         "expires_at": 9e12})
        self.http = FakeHttp()
        self.auth = gcal.GoogleAuth(self.dir, http=self.http)
        self.api = gcal.GoogleCalendarApi(self.auth, http=self.http)
        self.repo = Repository(str(self.dir / "t.db"))

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def test_sync_primary_then_choose_more(self):
        r = gcal.sync(self.repo, self.api, date(2026, 12, 12), "agora")
        self.assertEqual(r, {"events": 1, "errors": []})
        self.assertEqual([c["selected"] for c in self.repo.gcal_calendars()], [1, 0])   # só a principal
        got = self.repo.gcal_events_between("2026-12-01", "2027-01-01")
        self.assertEqual([(e["summary"], e["start"], e["calendar"]) for e in got],
                         [("Dentista", "2026-12-14T10:00", "Eu")])
        # 401 com o token velho: renovou e repetiu
        self.assertIn(("POST", gcal.TOKEN_URL), [(m, u) for m, u, *_ in self.http.calls])
        self.assertEqual(self.auth.token()["access_token"], "AT2")
        self.repo.gcal_select("fam@x", True)
        gcal.sync(self.repo, self.api, date(2026, 12, 12), "agora")
        self.assertEqual(len(self.repo.gcal_events_between("2026-12-01", "2027-01-01")), 2)
        # evento apagado no Google some na próxima sincronização
        self.http.events["primary@x"] = []
        gcal.sync(self.repo, self.api, date(2026, 12, 12), "agora")
        self.assertEqual([e["summary"] for e in self.repo.gcal_events_between("2026-12-01", "2027-01-01")],
                         ["Aniversário"])
        self.repo.gcal_select("fam@x", False)
        self.assertEqual(self.repo.gcal_events_between("2026-12-01", "2027-01-01"), [])

    def test_expired_grant_says_reconnect(self):
        self.http.expired = True
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "expires_at": 0})
        with self.assertRaises(gcal.NotConnected) as cm:
            gcal.sync(self.repo, self.api, date(2026, 12, 12), "agora")
        self.assertIn("7 dias", str(cm.exception))

    @unittest.skipIf(sys.platform == "win32", "permissão POSIX (no Windows o AppData já é do usuário)")
    def test_token_file_is_private(self):
        mode = os.stat(self.dir / gcal.TOKEN_FILE).st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_client_file_validation(self):
        bad = self.dir / "web.json"
        bad.write_text(json.dumps({"web": {"client_id": "a", "client_secret": "b"}}))
        with self.assertRaises(gcal.GoogleError):
            self.auth.set_client(bad)

    def test_authorize_loopback(self):
        """O navegador "volta" para o servidor local com o code; troca pelo token."""
        import threading
        import urllib.parse
        import urllib.request
        gcal.os.remove(self.dir / gcal.TOKEN_FILE)

        def browser(url):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(q["code_challenge_method"], ["S256"])
            self.assertEqual(q["scope"], [gcal.SCOPE])
            back = q["redirect_uri"][0] + "/?" + urllib.parse.urlencode({"code": "C", "state": q["state"][0]})
            threading.Thread(target=lambda: urllib.request.urlopen(back, timeout=5).read()).start()
            return True
        self.http_refresh = None

        def http(method, url, data=None, headers=None, timeout=30):
            self.assertEqual((data["code"], data["grant_type"]), ("C", "authorization_code"))
            self.assertIn("code_verifier", data)
            return 200, {"access_token": "A", "refresh_token": "R2", "expires_in": 3600}
        auth = gcal.GoogleAuth(self.dir, http=http)
        auth.authorize(open_browser=browser, timeout=10)
        self.assertTrue(auth.connected())
        self.assertEqual(auth.token()["refresh_token"], "R2")


if __name__ == "__main__":
    unittest.main()


class ApiWriteTest(unittest.TestCase):
    """A camada HTTP dos métodos da mão dupla (o Google falso de test_gtwoway a substitui)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / gcal.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "ID", "client_secret": "S"}}))
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "access_token": "AT",
                                                         "expires_at": 9e12, "scope": gcal.SCOPE})
        self.calls, self.replies = [], []
        self.auth = gcal.GoogleAuth(self.dir, http=self.http)
        self.api = gcal.GoogleCalendarApi(self.auth, http=self.http)

    def tearDown(self):
        self.tmp.cleanup()

    def http(self, method, url, data=None, headers=None, timeout=30):
        if url.startswith(gcal.TOKEN_URL):
            return 200, {"access_token": "AT2", "expires_in": 3600}
        path, _, query = url.partition("?")
        self.calls.append((method, path[len(gcal.API):], dict(urllib.parse.parse_qsl(query)), data,
                           dict(headers or {})))
        return self.replies.pop(0)

    def test_write_calls(self):
        self.assertTrue(self.auth.can_write())
        self.replies = [(200, {"id": "abc12"}), (200, {"id": "abc12"}), (200, {"id": "abc12"}),
                        (204, {}), (410, {}), (404, {})]
        self.api.insert_event("own@x", {"id": "abc12", "summary": "T"})
        self.api.patch_event("own@x", "abc12", {"summary": "U"})
        self.api.update_event("own@x", "abc12", {"summary": "V"})
        for _ in range(3):
            self.api.delete_event("own@x", "abc12")
        methods = [(c[0], c[1]) for c in self.calls]
        self.assertEqual(methods, [("POST", "/calendars/own%40x/events"),
                                   ("PATCH", "/calendars/own%40x/events/abc12"),
                                   ("PUT", "/calendars/own%40x/events/abc12")]
                         + [("DELETE", "/calendars/own%40x/events/abc12")] * 3)
        self.assertEqual(self.calls[0][3], {"id": "abc12", "summary": "T"})
        self.assertEqual(self.calls[0][4]["Content-Type"], "application/json")
        self.assertNotIn("Content-Type", self.calls[3][4])

    def test_errors_keep_status(self):
        self.replies = [(409, {"error": {"message": "duplicate"}}), (500, {})]
        with self.assertRaises(gcal.ApiError) as cm:
            self.api.insert_event("own@x", {"id": "abc12"})
        self.assertEqual(cm.exception.status, 409)
        with self.assertRaises(gcal.ApiError):
            self.api.delete_event("own@x", "abc12")

    def test_401_refreshes_once(self):
        self.replies = [(401, {}), (200, {"id": "x"})]
        self.api.get_event("own@x", "abc12")
        self.assertEqual([c[4]["Authorization"] for c in self.calls], ["Bearer AT", "Bearer AT2"])

    def test_changes_pages_and_token(self):
        self.replies = [(200, {"items": [{"id": "a"}], "nextPageToken": "P2"}),
                        (200, {"items": [{"id": "b"}], "nextSyncToken": "S2"})]
        evs, tok = self.api.changes("own@x", "S1")
        self.assertEqual(([e["id"] for e in evs], tok), (["a", "b"], "S2"))
        q = self.calls[0][2]
        self.assertEqual((q["syncToken"], q["singleEvents"], q["showDeleted"]), ("S1", "false", "true"))
        self.assertNotIn("timeMin", q)
        self.assertEqual(self.calls[1][2]["pageToken"], "P2")
        self.replies = [(410, {"error": {"message": "gone"}})]
        with self.assertRaises(gcal.FullSyncRequired):
            self.api.changes("own@x", "S2")

    def test_lock_is_exclusive(self):
        with gcal.sync_lock(self.dir):
            with self.assertRaises(gcal.Busy):
                with gcal.sync_lock(self.dir, wait=0.3):
                    pass
        with gcal.sync_lock(self.dir):      # soltou
            pass

    def test_old_token_is_read_only(self):
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "scope": gcal.READ_SCOPE})
        self.assertFalse(self.auth.can_write())


class GoogleSyncTest(unittest.TestCase):
    """O QObject da tela (agenda/gsync.py): sincroniza numa thread e avisa a tela."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        from agenda.gsync import GoogleSync
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / gcal.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "ID", "client_secret": "S"}}))
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "access_token": "AT",
                                                         "expires_at": 9e12})
        self.http = FakeHttp()
        self.auth = gcal.GoogleAuth(self.dir, http=self.http)
        self.db = str(self.dir / "t.db")
        self.repo = Repository(self.db)
        self.changes = 0
        self.gs = GoogleSync(self.repo, self.db, self.dir, on_change=self._changed, auth=self.auth)

    def _changed(self):
        self.changes += 1

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def wait(self):
        import time
        for _ in range(500):
            self.app.processEvents()
            if self.gs.busy == "":
                return
            time.sleep(0.01)
        self.fail("a sincronização não terminou")

    def test_sync_in_thread_then_state(self):
        self.assertTrue(self.gs.connected)
        self.gs.syncNow()
        self.assertEqual(self.gs.busy, "sync")
        self.gs.syncNow()                        # já sincronizando: ignora
        self.wait()
        self.assertEqual(self.gs.error, "")
        self.assertEqual(self.gs.account, "primary@x")
        self.assertTrue(self.gs.lastSync.startswith("hoje às"))
        self.assertEqual([(c["summary"], c["selected"]) for c in self.gs.calendars],
                         [("Eu", True), ("Família", False)])
        self.assertEqual(self.changes, 1)
        self.assertEqual(len(self.repo.gcal_events_between("2026-12-01", "2027-01-01")), 1)
        # escolher outra agenda sincroniza; desmarcar tira os eventos na hora
        self.gs.setCalendarSelected("fam@x", True)
        self.wait()
        self.assertEqual(len(self.repo.gcal_events_between("2026-12-01", "2027-01-01")), 2)
        self.gs.setCalendarSelected("fam@x", False)
        self.assertEqual(len(self.repo.gcal_events_between("2026-12-01", "2027-01-01")), 1)
        # desconectar revoga, apaga o token e os eventos
        self.gs.disconnectAccount()
        self.assertFalse(self.gs.connected)
        self.assertIn(("POST", gcal.REVOKE_URL), [(m, u) for m, u, *_ in self.http.calls])
        self.assertEqual(self.repo.gcal_events_between("2026-12-01", "2027-01-01"), [])
        self.assertEqual(self.gs.calendars, [])

    def test_expired_grant_drops_token(self):
        self.http.expired = True
        gcal._write_private(self.dir / gcal.TOKEN_FILE, {"refresh_token": "R", "expires_at": 0})
        self.gs.syncNow()
        self.wait()
        self.assertIn("conecte de novo", self.gs.error)
        self.assertFalse(self.gs.connected)
        self.assertFalse((self.dir / gcal.TOKEN_FILE).exists())

    def test_client_file(self):
        bad = self.dir / "web.json"
        bad.write_text(json.dumps({"web": {"client_id": "A", "client_secret": "B"}}))
        self.assertIn("Não consegui", self.gs.setClientFile(str(bad)))
        good = self.dir / "desk.json"
        good.write_text(json.dumps({"installed": {"client_id": "N", "client_secret": "S2"}}))
        self.assertEqual(self.gs.setClientFile(good.as_uri()), "")     # file:///C:/… no Windows
        self.assertEqual(self.auth.client()["client_id"], "N")
