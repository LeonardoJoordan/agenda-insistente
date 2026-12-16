"""Mão dupla com o Google Agenda: dois computadores e um "celular" sobre o mesmo
Google falso (tests/fakegoogle.py). O que um faz, o outro precisa ver igual.

    python3 -m unittest tests.test_gtwoway
"""
import os
# sem o cliente OAuth embutido (agenda/google_client.json): o teste decide se há cliente
os.environ["AGENDA_GOOGLE_CLIENT"] = ""
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agenda import gtwoway                                # noqa: E402
from agenda.data import Repository                        # noqa: E402
from agenda.service import AgendaError, AgendaService, virtual_id  # noqa: E402
from tests.fakegoogle import FakeGoogle                    # noqa: E402

TODAY = date(2026, 12, 12)          # sábado


class PC:
    def __init__(self, g: FakeGoogle, folder: str, name: str):
        self.repo = Repository(os.path.join(folder, f"{name}.db"))
        self.svc = AgendaService(self.repo, today=lambda: TODAY)
        self.tw = gtwoway.TwoWay(self.repo, g.api(), TODAY)

    def start(self, choice=None):
        return self.tw.start(choice)

    def sync(self):
        r = self.tw.sync()
        assert not r["errors"], r["errors"]
        return r

    def add(self, iso, text, **kw):
        return self.svc.add(iso, text, **kw)

    def day(self, iso):
        return [(it["start_time"], it["end_time"], it["title"], int(it["important"]), int(it["done"]))
                for it in self.svc.day_items(iso, google=False)]

    def days(self, first: date, n: int):
        return {(first + timedelta(days=i)).isoformat(): self.day((first + timedelta(days=i)).isoformat())
                for i in range(n)}

    def find(self, iso, title):
        return next(it for it in self.svc.day_items(iso, google=False) if it["title"] == title)


def dt(iso_local: str) -> dict:
    return {"dateTime": iso_local, "timeZone": "America/Sao_Paulo"}


class TwoWayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.g = FakeGoogle()
        self.a = PC(self.g, self.tmp.name, "a")
        self.b = PC(self.g, self.tmp.name, "b")

    def tearDown(self):
        for pc in (self.a, self.b):
            pc.repo.cx.close()
        self.tmp.cleanup()

    def own_events(self):
        return {e["summary"]: e for e in self.g.live(self.g.own_id()) if not e.get("recurringEventId")}

    def connect_both(self):
        self.a.start(); self.a.sync()
        self.b.start(); self.b.sync()

    def converge(self, first=TODAY - timedelta(days=3), n=40):
        self.a.sync(); self.b.sync(); self.a.sync()
        da, db = self.a.days(first, n), self.b.days(first, n)
        self.assertEqual(da, db)
        self.assertEqual(self.a.repo.g_dirty_count(), 0)
        self.assertEqual(self.b.repo.g_dirty_count(), 0)
        return da

    # ---- primeira conexão ------------------------------------------------
    def test_first_connect_uploads_today_on_and_pending(self):
        a = self.a
        a.add("2026-12-12", "07:00 Café")
        a.add("2026-12-14", "13:00-14:30 Reunião", important=True)
        old_done = a.add("2026-12-01", "08:00 Antiga feita")
        a.svc.set_done(old_done, True)
        a.add("2026-12-02", "09:00 Antiga pendente")
        gone = a.add("2026-12-13", "10:00 Apagada")
        a.svc.delete(gone)
        self.assertEqual(a.start(), {"first": True, "created": True})
        a.sync()
        cal = self.g.own_id()
        self.assertIn(gtwoway.OWN_MARK, self.g.cals[cal]["description"])
        evs = self.own_events()
        self.assertEqual(set(evs), {"Café", "Reunião", "Antiga pendente"})
        self.assertEqual(evs["Reunião"]["colorId"], gtwoway.IMPORTANT_COLOR)
        self.assertNotIn("colorId", evs["Café"])
        self.assertEqual(evs["Reunião"]["start"]["dateTime"], "2026-12-14T13:00:00-03:00")
        self.assertEqual(evs["Reunião"]["end"]["dateTime"], "2026-12-14T14:30:00-03:00")
        self.assertEqual(evs["Café"]["end"]["dateTime"], "2026-12-12T07:30:00-03:00")
        cafe = a.find("2026-12-12", "Café")
        self.assertEqual(evs["Café"]["id"], cafe["id"].replace("-", ""))
        self.assertEqual(a.repo.g_dirty_count(), 0)
        # 2º ciclo: nada a enviar, e o eco do que foi não regrava nada aqui
        revs = {r["id"]: r["g_rev"] for r in map(dict, a.repo.cx.execute("SELECT id, g_rev FROM items"))}
        before = len(self.g.calls)
        a.sync()
        writes = [c for c in self.g.calls[before:] if c[0] in ("insert", "patch", "update", "delete")]
        self.assertEqual(writes, [])
        self.assertEqual(revs, {r["id"]: r["g_rev"] for r in
                                map(dict, a.repo.cx.execute("SELECT id, g_rev FROM items"))})

    def test_second_pc_gets_everything(self):
        self.a.add("2026-12-12", "07:00 Café")
        self.a.add("2026-12-12", "00:30 Dormir")                  # a página é o dia: real dia 12
        self.a.add("2026-12-15", "18:00-19:00 Academia", important=True)
        self.connect_both()
        ev = self.own_events()["Dormir"]
        self.assertEqual(ev["start"]["dateTime"], "2026-12-12T00:30:00-03:00")
        self.assertEqual(self.b.start(), {"first": False})
        d = self.converge()
        self.assertEqual(d["2026-12-12"], [("07:00", None, "Café", 0, 0), ("00:30", None, "Dormir", 0, 0)])
        self.assertEqual(d["2026-12-15"], [("18:00", "19:00", "Academia", 1, 0)])

    # ---- edições nos dois sentidos ---------------------------------------
    def test_edits_both_ways(self):
        tid = self.a.add("2026-12-14", "10:00 Dentista")
        self.connect_both()
        bid = self.b.find("2026-12-14", "Dentista")["id"]
        self.b.svc.update(bid, title="Dentista (levar raio-x)", start="11:00", end="12:30")
        self.b.svc.set_important(bid, True)
        d = self.converge()
        self.assertEqual(d["2026-12-14"], [("11:00", "12:30", "Dentista (levar raio-x)", 1, 0)])
        self.a.svc.set_done(tid, True)
        self.a.svc.set_important(tid, False)
        self.a.svc.move(tid, "2026-12-16")
        d = self.converge()
        self.assertEqual(d["2026-12-14"], [])
        self.assertEqual(d["2026-12-16"], [("11:00", "12:30", "Dentista (levar raio-x)", 0, 1)])
        ev = self.own_events()["Dentista (levar raio-x)"]
        self.assertNotIn("colorId", ev)                              # tirou o amarelo de verdade
        self.assertEqual(ev["extendedProperties"]["private"][gtwoway.DONE_KEY], "1")
        self.a.svc.delete(tid)
        d = self.converge()
        self.assertEqual(d["2026-12-16"], [])
        self.assertEqual(self.own_events(), {})

    def test_phone_creates_and_edits(self):
        self.connect_both()
        cal = self.g.own_id()
        api = self.g.api()
        ev = api.insert_event(cal, {"summary": "Cortar cabelo", "start": dt("2026-12-17T14:00:00"),
                                    "end": dt("2026-12-17T15:30:00"), "colorId": "5"})
        api.insert_event(cal, {"summary": "Viagem", "start": {"date": "2026-12-20"},
                               "end": {"date": "2026-12-22"}})             # dia inteiro: não é tarefa
        api.insert_event(cal, {"summary": "Virada", "start": dt("2026-12-18T23:30:00"),
                               "end": dt("2026-12-19T00:30:00")})          # passa da meia-noite
        api.insert_event(cal, {"summary": "Madrugada", "start": dt("2026-12-18T03:00:00"),
                               "end": dt("2026-12-18T04:00:00")})          # a página é o dia inteiro
        d = self.converge()
        self.assertEqual(d["2026-12-17"], [("14:00", "15:30", "Cortar cabelo", 1, 0)])
        self.assertEqual(d["2026-12-18"], [("03:00", "04:00", "Madrugada", 0, 0)])
        self.assertEqual(d["2026-12-19"], [])
        self.assertEqual(d["2026-12-20"], [])
        # o celular faz passar da meia-noite: deixa de ser tarefa (aparece pela leitura)
        api.patch_event(cal, ev["id"], {"start": dt("2026-12-17T23:00:00"), "end": dt("2026-12-18T01:00:00")})
        d = self.converge()
        self.assertEqual(d["2026-12-17"], [])
        # e volta
        api.patch_event(cal, ev["id"], {"start": dt("2026-12-17T16:00:00"), "end": dt("2026-12-17T16:30:00"),
                                        "colorId": "11"})
        d = self.converge()
        self.assertEqual(d["2026-12-17"], [("16:00", None, "Cortar cabelo", 0, 0)])
        api.delete_event(cal, ev["id"])
        d = self.converge()
        self.assertEqual(d["2026-12-17"], [])

    def test_conflict_latest_wins(self):
        tid = self.a.add("2026-12-14", "10:00 Original")
        self.connect_both()
        cal, gid = self.g.own_id(), tid.replace("-", "")
        # aqui mudou antes; no celular, depois: vale o celular
        self.a.svc.update(tid, title="Mudado aqui")
        self.g.now = datetime(2030, 1, 1, tzinfo=timezone.utc)
        self.g.api().patch_event(cal, gid, {"summary": "Mudado no celular"})
        d = self.converge()
        self.assertEqual(d["2026-12-14"], [("10:00", None, "Mudado no celular", 0, 0)])
        # o celular mudou antes (relógio no passado); aqui, depois: vale o daqui
        self.g.now = datetime(2020, 1, 1, tzinfo=timezone.utc)
        self.g.api().patch_event(cal, gid, {"summary": "Celular de novo"})
        self.a.svc.update(tid, title="Daqui por último")
        d = self.converge()
        self.assertEqual(d["2026-12-14"], [("10:00", None, "Daqui por último", 0, 0)])
        self.assertEqual(self.own_events()["Daqui por último"]["id"], gid)

    # ---- repetição -------------------------------------------------------
    def test_series_roundtrip(self):
        tid = self.a.add("2026-12-14", "07:00 Remédio")
        self.a.svc.set_repeat(tid, {"freq": "weekly", "weekdays": [0, 2, 4]})
        nid = self.a.add("2026-12-12", "00:30 Diário")
        self.a.svc.set_repeat(nid, {"freq": "daily", "interval": 2, "count": 6})
        self.connect_both()
        master = self.own_events()["Remédio"]
        self.assertEqual(master["recurrence"], ["RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;WKST=MO"])
        diario = self.own_events()["Diário"]
        self.assertEqual(diario["recurrence"], ["RRULE:FREQ=DAILY;INTERVAL=2;COUNT=6"])
        d = self.converge(TODAY, 30)
        self.assertEqual(d["2026-12-17"], [])
        self.assertEqual(d["2026-12-16"][0], ("07:00", None, "Remédio", 0, 0))
        self.assertEqual(d["2026-12-14"][-1], ("00:30", None, "Diário", 0, 0))
        self.assertEqual([k for k, v in d.items() if ("00:30", None, "Diário", 0, 0) in v],
                         ["2026-12-12", "2026-12-14", "2026-12-16", "2026-12-18", "2026-12-20", "2026-12-22"])
        sb = self.b.repo.g_series_by_gid(master["id"])
        self.assertEqual((sb["freq"], sb["weekdays"]), ("weekly", "0,2,4"))

    def test_series_single_days(self):
        tid = self.a.add("2026-12-14", "07:00 Remédio")
        sid = self.a.svc.set_repeat(tid, {"freq": "daily"})
        self.connect_both()
        a = self.a.svc
        a.update(virtual_id(sid, "2026-12-15"), title="Remédio (dobrado)", start="08:00")
        a.delete(virtual_id(sid, "2026-12-16"))
        a.set_done(virtual_id(sid, "2026-12-17"), True)
        a.set_important(virtual_id(sid, "2026-12-18"), True)
        d = self.converge(TODAY, 20)
        self.assertEqual(d["2026-12-14"], [("07:00", None, "Remédio", 0, 0)])
        self.assertEqual(d["2026-12-15"], [("08:00", None, "Remédio (dobrado)", 0, 0)])
        self.assertEqual(d["2026-12-16"], [])
        self.assertEqual(d["2026-12-17"], [("07:00", None, "Remédio", 0, 1)])
        self.assertEqual(d["2026-12-18"], [("07:00", None, "Remédio", 1, 0)])
        self.assertEqual(d["2026-12-19"], [("07:00", None, "Remédio", 0, 0)])
        # o outro computador mexe num dia já mexido, e num novo
        bsid = self.b.repo.g_series_by_gid(sid.replace("-", ""))["id"]
        b15 = self.b.find("2026-12-15", "Remédio (dobrado)")["id"]
        self.b.svc.set_done(b15, True)
        self.b.svc.update(virtual_id(bsid, "2026-12-20"), title="Remédio + água")
        d = self.converge(TODAY, 20)
        self.assertEqual(d["2026-12-15"], [("08:00", None, "Remédio (dobrado)", 0, 1)])
        self.assertEqual(d["2026-12-20"], [("07:00", None, "Remédio + água", 0, 0)])
        # o celular apaga um dia
        cal = self.g.own_id()
        inst = [i for i in self.g.api().instances(cal, sid.replace("-", ""),
                                                  datetime(2026, 12, 21, tzinfo=timezone.utc),
                                                  datetime(2026, 12, 22, 12, tzinfo=timezone.utc))]
        self.g.api().delete_event(cal, inst[0]["id"])
        d = self.converge(TODAY, 20)
        self.assertEqual(d["2026-12-21"], [])
        self.assertEqual(d["2026-12-22"], [("07:00", None, "Remédio", 0, 0)])

    def test_series_following_and_stop(self):
        tid = self.a.add("2026-12-14", "07:00 Remédio")
        sid = self.a.svc.set_repeat(tid, {"freq": "daily"})
        self.connect_both()
        self.a.svc.set_done(virtual_id(sid, "2026-12-14"), True)
        self.a.svc.update(virtual_id(sid, "2026-12-18"), title="Remédio novo", scope="following")
        d = self.converge(TODAY, 20)
        self.assertEqual(d["2026-12-14"], [("07:00", None, "Remédio", 0, 1)])
        self.assertEqual(d["2026-12-17"], [("07:00", None, "Remédio", 0, 0)])
        self.assertEqual(d["2026-12-18"], [("07:00", None, "Remédio novo", 0, 0)])
        self.assertEqual(d["2026-12-30"], [("07:00", None, "Remédio novo", 0, 0)])
        # "não repetir mais" a partir do dia 22, no outro computador
        it = self.b.find("2026-12-22", "Remédio novo")
        self.b.svc.set_repeat(it["id"], None)
        d = self.converge(TODAY, 20)
        self.assertEqual(d["2026-12-21"], [("07:00", None, "Remédio novo", 0, 0)])
        self.assertEqual(d["2026-12-22"], [("07:00", None, "Remédio novo", 0, 0)])
        self.assertEqual(d["2026-12-23"], [])
        self.assertIsNone(self.a.find("2026-12-22", "Remédio novo")["series_id"])
        # apagar a série inteira (do 1º dia em diante)
        self.a.svc.delete(virtual_id(sid, "2026-12-15"), scope="following")
        self.a.svc.delete(self.a.find("2026-12-14", "Remédio")["id"], scope="following")
        d = self.converge(TODAY, 20)
        self.assertEqual([k for k, v in d.items() if v], ["2026-12-18", "2026-12-19", "2026-12-20",
                                                        "2026-12-21", "2026-12-22"])

    def test_phone_series(self):
        self.connect_both()
        cal = self.g.own_id()
        api = self.g.api()
        # regra que a agenda entende
        api.insert_event(cal, {"summary": "Inglês", "start": dt("2026-12-15T19:00:00"),
                               "end": dt("2026-12-15T20:00:00"),
                               "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU,TH;COUNT=4"]})
        # e uma que não: 2ª segunda do mês
        foreign = api.insert_event(cal, {"summary": "Condomínio", "start": dt("2026-12-14T20:00:00"),
                                         "end": dt("2026-12-14T21:00:00"),
                                         "recurrence": ["RRULE:FREQ=MONTHLY;BYDAY=MO;BYMONTHDAY=8,9,10,11,12,13,14"]})
        d = self.converge(TODAY, 70)
        self.assertEqual([k for k, v in d.items() if v and v[0][2] == "Inglês"],
                         ["2026-12-15", "2026-12-17", "2026-12-22", "2026-12-24"])
        self.assertEqual([k for k, v in d.items() if any(x[2] == "Condomínio" for x in v)],
                         ["2026-12-14", "2027-01-11", "2027-02-08"])
        s = self.a.repo.g_series_by_gid(foreign["id"])
        self.assertEqual(s["freq"], "dates")
        # aqui não dá para mudar a regra, mas dá para mexer num dia
        with self.assertRaises(AgendaError):
            self.a.svc.set_repeat(virtual_id(s["id"], "2027-01-11"), {"freq": "daily"})
        self.a.svc.update(virtual_id(s["id"], "2027-01-11"), title="Condomínio (assembleia)")
        d = self.converge(TODAY, 70)
        self.assertEqual(d["2027-01-11"], [("20:00", "21:00", "Condomínio (assembleia)", 0, 0)])
        exc = [e for e in self.g.live(cal) if e.get("recurringEventId") == foreign["id"]]
        self.assertEqual([e["summary"] for e in exc], ["Condomínio (assembleia)"])
        # o celular apaga a série inteira
        api.delete_event(cal, foreign["id"])
        d = self.converge(TODAY, 70)
        self.assertFalse(any(x[2].startswith("Condomínio") for v in d.values() for x in v))

    def test_phone_exdate(self):
        self.connect_both()
        cal = self.g.own_id()
        self.g.api().insert_event(cal, {
            "summary": "Caminhar", "start": dt("2026-12-14T06:30:00"), "end": dt("2026-12-14T07:00:00"),
            "recurrence": ["RRULE:FREQ=DAILY;COUNT=5", "EXDATE;TZID=America/Sao_Paulo:20261216T063000"]})
        d = self.converge(TODAY, 10)
        self.assertEqual([k for k, v in d.items() if v],
                         ["2026-12-14", "2026-12-15", "2026-12-17", "2026-12-18"])
        self.converge(TODAY, 10)          # de novo: o dia tirado não se multiplica
        n = self.a.repo.cx.execute("SELECT COUNT(*) FROM items WHERE series_date = '2026-12-16'").fetchone()[0]
        self.assertEqual(n, 1)

    # ---- segundo computador com tarefas próprias -------------------------
    def test_second_pc_with_local_tasks_asks(self):
        self.a.add("2026-12-14", "10:00 Do A")
        self.a.start(); self.a.sync()
        self.b.add("2026-12-15", "11:00 Do B")
        self.b.add("2026-12-01", "08:00 Velha do B")
        with self.assertRaises(gtwoway.NeedsChoice) as cm:
            self.b.start()
        self.assertEqual(cm.exception.count, 2)
        self.b.start("merge")
        d = self.converge()
        self.assertEqual(d["2026-12-14"], [("10:00", None, "Do A", 0, 0)])
        self.assertEqual(d["2026-12-15"], [("11:00", None, "Do B", 0, 0)])

    def test_second_pc_discard(self):
        self.a.add("2026-12-14", "10:00 Do A")
        self.a.start(); self.a.sync()
        self.b.add("2026-12-15", "11:00 Do B")
        bt = self.b.add("2026-12-16", "12:00 Série do B")
        self.b.svc.set_repeat(bt, {"freq": "daily"})
        self.b.start("discard")
        d = self.converge()
        self.assertEqual([v for v in d.values() if v], [[("10:00", None, "Do A", 0, 0)]])

    # ---- casos de recuperação --------------------------------------------
    def test_full_resync_after_410(self):
        t1 = self.a.add("2026-12-14", "10:00 Fica")
        t2 = self.a.add("2026-12-15", "10:00 Some")
        self.connect_both()
        cal = self.g.own_id()
        # some do Google sem deixar rastro (como um apagado antigo) e o token vence
        del self.g.events[cal][t2.replace("-", "")]
        self.g.expired_tokens.add(self.a.repo.g_meta("sync_token"))
        self.a.sync()
        self.assertEqual(self.a.day("2026-12-15"), [])
        self.assertEqual(self.a.day("2026-12-14"), [("10:00", None, "Fica", 0, 0)])
        self.assertIsNotNone(t1)

    def test_calendar_recreated_keeps_local_tasks(self):
        self.a.add("2026-12-14", "10:00 Minha")
        self.a.start(); self.a.sync()
        old = self.g.own_id()
        del self.g.cals[old]                         # o usuário apagou a agenda no Google
        del self.g.events[old]
        self.a.repo.g_set_meta("own_calendar", None)  # desconectou e conectou de novo
        self.a.repo.g_set_meta("sync_token", None)
        self.assertEqual(self.a.start(), {"first": True, "created": True})
        self.a.sync()
        self.assertEqual(self.a.day("2026-12-14"), [("10:00", None, "Minha", 0, 0)])
        self.assertEqual(set(self.own_events()), {"Minha"})
        self.assertNotEqual(self.g.own_id(), old)

    def test_move_series_day(self):
        tid = self.a.add("2026-12-14", "07:00 Remédio")
        sid = self.a.svc.set_repeat(tid, {"freq": "daily", "count": 5})
        self.connect_both()
        self.a.svc.move(virtual_id(sid, "2026-12-16"), "2026-12-19", 9 * 60, 10 * 60)  # 09:00–10:00
        d = self.converge(TODAY, 10)
        self.assertEqual(d["2026-12-16"], [])
        self.assertEqual(d["2026-12-19"], [("09:00", "10:00", "Remédio", 0, 0)])
        self.assertEqual(d["2026-12-18"], [("07:00", None, "Remédio", 0, 0)])
        bi = self.b.find("2026-12-19", "Remédio")
        self.assertEqual(bi["series_date"], "2026-12-16")    # continua sendo aquele dia da série

    def test_cycle(self):
        class Auth:
            write = False
            def configured(self): return True
            def client_source(self): return "own"
            def connected(self): return True
            def can_write(self): return self.write
        auth = Auth()
        from agenda import gcal
        a = self.a
        a.add("2026-12-14", "10:00 Minha")
        r = gtwoway.cycle(a.repo, auth, self.g.api(), TODAY, "2026-12-12T10:00:00")
        self.assertEqual(r["two_way"], "reconnect")
        self.assertEqual(gcal.status(a.repo, auth)["two_way"], "reconnect")
        self.assertEqual(len(self.g.cals), 1)                 # não criou nada sem permissão
        auth.write = True
        self.assertEqual(gcal.status(a.repo, auth)["two_way"], "starting")
        r = gtwoway.cycle(a.repo, auth, self.g.api(), TODAY, "2026-12-12T10:01:00")
        self.assertEqual((r["two_way"], r["pushed"]), ("on", 1))
        backups = [f for f in os.listdir(self.tmp.name) if "antes-do-google" in f]
        self.assertEqual(len(backups), 1)
        st = gcal.status(a.repo, auth)
        self.assertEqual((st["two_way"], st["own_calendar"], st["to_send"]), ("on", gtwoway.OWN_NAME, 0))
        self.assertNotIn(gtwoway.OWN_NAME, [c["summary"] for c in st["calendars"]])
        # dia inteiro na agenda própria: não é tarefa, aparece pela leitura (faixa)
        self.g.api().insert_event(self.g.own_id(), {"summary": "Viagem", "start": {"date": "2026-12-20"},
                                                     "end": {"date": "2026-12-21"}})
        gtwoway.cycle(a.repo, auth, self.g.api(), TODAY, "2026-12-12T10:02:00")
        tasks, band = a.svc.page("2026-12-20")
        self.assertEqual([b["title"] for b in band], ["Viagem"])
        self.assertEqual(a.day("2026-12-20"), [])
        tasks, band = a.svc.page("2026-12-14")
        self.assertEqual([t["title"] for t in tasks], ["Minha"])   # sem cópia "do Google"
        # o 2º computador com tarefa própria: espera a escolha
        self.b.add("2026-12-15", "11:00 Do B")
        r = gtwoway.cycle(self.b.repo, auth, self.g.api(), TODAY, "2026-12-12T10:03:00")
        self.assertEqual((r["two_way"], r["needs_choice"]), ("choice", 1))
        self.assertEqual(gcal.status(self.b.repo, auth)["two_way"], "choice")
        r = gtwoway.cycle(self.b.repo, auth, self.g.api(), TODAY, "2026-12-12T10:04:00", choice="merge")
        self.assertEqual(r["two_way"], "on")
        self.assertEqual(gcal.status(self.b.repo, auth)["two_way"], "on")
        self.assertEqual(self.b.day("2026-12-14"), [("10:00", None, "Minha", 0, 0)])
        # desconectar para a mão dupla e guarda o vínculo
        self.b.repo.gcal_clear()
        self.assertEqual(gcal.status(self.b.repo, auth)["two_way"], "starting")
        self.assertIsNotNone(self.b.repo.g_meta("last_own"))

    def test_needs_start(self):
        with self.assertRaises(gtwoway.NotStarted):
            self.a.tw.sync()


class InfoSyncTest(unittest.TestCase):
    """Local e detalhes: location e description no Google."""
    setUp, tearDown = TwoWayTest.setUp, TwoWayTest.tearDown
    own_events, connect_both, converge = TwoWayTest.own_events, TwoWayTest.connect_both, TwoWayTest.converge

    def info(self, pc, iso, title):
        it = pc.find(iso, title)
        return it["location"] or "", it["details"] or ""

    def test_place_and_details_travel(self):
        i = self.a.add("2026-12-14", "13:00 Reunião", location="Sala 3", details="um\ndois")
        self.connect_both()
        ev = self.own_events()["Reunião"]
        self.assertEqual((ev["location"], ev["description"]), ("Sala 3", "um\ndois"))
        self.assertEqual(self.info(self.b, "2026-12-14", "Reunião"), ("Sala 3", "um\ndois"))
        # o outro computador apaga o local; o celular muda os detalhes
        self.b.svc.update(self.b.find("2026-12-14", "Reunião")["id"], location="")
        self.converge()
        self.assertEqual(self.own_events()["Reunião"]["location"], "")
        self.g.api().patch_event(self.g.own_id(), i.replace("-", ""), {"description": "do <b>celular</b>"})
        self.converge()
        self.assertEqual(self.info(self.a, "2026-12-14", "Reunião"), ("", "do <b>celular</b>"))
        self.assertEqual(self.a.svc.view(i)["details"], "do celular")

    def test_series_and_one_day(self):
        i = self.a.add("2026-12-14", "07:00 Café", location="Casa")
        self.a.svc.set_repeat(i, {"freq": "daily"})
        self.connect_both()
        self.a.svc.update(self.a.find("2026-12-16", "Café")["id"], details="só hoje")
        self.converge()
        self.assertEqual(self.info(self.b, "2026-12-16", "Café"), ("Casa", "só hoje"))
        self.assertEqual(self.info(self.b, "2026-12-17", "Café"), ("Casa", ""))

    def upgraded(self):
        """Como fica o banco de quem já sincronizava na 1.2.0 (migração 10)."""
        with self.a.repo.cx as cx:
            cx.execute("UPDATE items SET location = NULL, details = NULL, g_etag = NULL")
            cx.execute("UPDATE series SET location = NULL, details = NULL, g_etag = NULL")
        self.a.repo.g_set_meta("sync_token", None)

    def test_upgrade_reads_what_the_phone_wrote(self):
        i = self.a.add("2026-12-14", "13:00 Reunião")
        self.connect_both()
        self.g.api().patch_event(self.g.own_id(), i.replace("-", ""), {"location": "Rua A"})
        self.a.sync()
        self.upgraded()
        self.a.sync()
        self.assertEqual(self.info(self.a, "2026-12-14", "Reunião"), ("Rua A", ""))

    def test_upgrade_never_erases_what_was_not_read(self):
        i = self.a.add("2026-12-14", "13:00 Reunião")
        self.connect_both()
        self.g.api().patch_event(self.g.own_id(), i.replace("-", ""), {"location": "Rua A", "description": "x"})
        self.a.sync()
        self.upgraded()
        self.a.svc.set_title(i, "Reunião geral")         # mudança daqui, mais nova que a do celular
        with self.a.repo.cx as cx:
            cx.execute("UPDATE items SET updated_at = '2027-01-01T00:00:00+00:00'")
        self.a.sync()
        ev = self.own_events()["Reunião geral"]
        self.assertEqual((ev["location"], ev["description"]), ("Rua A", "x"))
        self.assertEqual(self.info(self.a, "2026-12-14", "Reunião geral"), ("Rua A", "x"))   # e agora conhece


if __name__ == "__main__":
    unittest.main()
