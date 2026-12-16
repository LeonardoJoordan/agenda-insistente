"""Regras do AgendaService (sem Qt): o que a tela, a linha de comando e o MCP usam.

    python3 -m unittest tests.test_service
"""
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agenda.data import Repository                      # noqa: E402
from agenda.service import AgendaError, AgendaService, parse_clock, parse_date, plain_details  # noqa: E402

TODAY = date(2026, 12, 12)          # um sábado


class ParseTest(unittest.TestCase):
    def test_dates(self):
        p = lambda t: parse_date(t, TODAY)
        self.assertEqual(p(None), "2026-12-12")
        self.assertEqual(p("amanhã"), "2026-12-13")
        self.assertEqual(p("AMANHA"), "2026-12-13")
        self.assertEqual(p("anteontem"), "2026-12-10")
        self.assertEqual(p("+7"), "2026-12-19")
        self.assertEqual(p("25/12"), "2026-12-25")
        self.assertEqual(p("3/1/27"), "2027-01-03")
        self.assertEqual(p("2027-02-01"), "2027-02-01")
        self.assertEqual(p("sábado"), "2026-12-12")      # hoje é sábado
        self.assertEqual(p("segunda-feira"), "2026-12-14")
        self.assertEqual(p("sex"), "2026-12-18")
        for bad in ("31/02", "semana que vem", "2026-13-01"):
            with self.assertRaises(AgendaError):
                p(bad)

    def test_clock(self):
        self.assertEqual(parse_clock("7"), "07:00")
        self.assertEqual(parse_clock("7h15"), "07:15")
        self.assertEqual(parse_clock("00:30"), "00:30")
        self.assertEqual(parse_clock("04:00"), "04:00")              # a página é o dia inteiro
        self.assertEqual(parse_clock("24", as_end=True), "00:00")    # meia-noite do fim do dia
        for bad in ("24:00", "25:00", "7:75", "sete"):
            with self.assertRaises(AgendaError):
                parse_clock(bad)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "t.db"))
        self.svc = AgendaService(self.repo, today=lambda: TODAY)

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def add(self, text, iso="2026-12-12", **kw):
        return self.svc.task(self.svc.add(iso, text, **kw))

    def test_add_from_text_prefix(self):
        t = self.add("13:00-14:30 Reunião")
        self.assertEqual((t["start_time"], t["end_time"], t["title"]), ("13:00", "14:30", "Reunião"))
        t = self.add("7h15 Remédio")
        self.assertEqual((t["start_time"], t["end_time"]), ("07:15", None))

    def test_add_errors(self):
        with self.assertRaises(AgendaError):
            self.add("Sem horário")
        with self.assertRaises(AgendaError):
            self.add("x", start="10:00", end="09:00")
        with self.assertRaises(AgendaError):
            self.add("x" * 501, start="10:00")
        self.assertEqual(self.add("02:00 madrugada")["start_time"], "02:00")
        with self.assertRaisesRegex(AgendaError, "meia-noite"):
            self.add("23:30-01:00 Filme")                # não passa da meia-noite

    def test_add_default_start(self):
        t = self.svc.task(self.svc.add("2026-12-12", "Café", default_start="08:30"))
        self.assertEqual(t["start_time"], "08:30")

    def test_set_title_moves_and_keeps_duration(self):
        t = self.add("Bloco", start="09:00", end="10:30")
        self.svc.set_title(t["id"], "14:00 Bloco movido")
        t = self.svc.task(t["id"])
        self.assertEqual((t["start_time"], t["end_time"], t["title"]), ("14:00", "15:30", "Bloco movido"))
        self.svc.set_title(t["id"], "   ")
        with self.assertRaises(AgendaError):
            self.svc.task(t["id"])                        # texto vazio apaga

    def test_update(self):
        t = self.add("Aula", start="09:00", end="10:00")
        self.svc.update(t["id"], start="11:00")           # só o início: mantém 1 h
        self.assertEqual(self.svc.task(t["id"])["end_time"], "12:00")
        self.svc.update(t["id"], end="")                  # volta a meia hora
        self.assertIsNone(self.svc.task(t["id"])["end_time"])
        self.svc.update(t["id"], end="13:00", important=True, done=True)
        t2 = self.svc.task(t["id"])
        self.assertEqual((t2["end_time"], t2["important"], t2["done"]), ("13:00", 1, 1))
        self.assertIsNotNone(t2["completed_at"])
        with self.assertRaises(AgendaError):
            self.svc.update(t["id"], end="10:00")         # antes do início
        with self.assertRaises(AgendaError):
            self.svc.update(t["id"], title=" ")
        late = self.add("Tarde", start="22:00", end="24:00")
        self.assertEqual(self.svc.task(late["id"])["end_time"], "00:00")
        with self.assertRaisesRegex(AgendaError, "meia-noite"):
            self.svc.update(late["id"], start="23:00")    # 2 h passariam da meia-noite

    def test_set_times_pm_clamps(self):
        t = self.add("x", start="09:00")
        self.svc.set_times_pm(t["id"], 1430, 1500)        # além da página
        t = self.svc.task(t["id"])
        self.assertEqual((t["start_time"], t["end_time"]), ("23:50", "00:00"))

    def test_delete_restore(self):
        t = self.add("x", start="09:00")
        self.svc.delete(t["id"])
        self.assertEqual(self.svc.day("2026-12-12"), [])
        self.svc.restore(t["id"])
        self.assertEqual(len(self.svc.day("2026-12-12")), 1)
        with self.assertRaises(AgendaError):
            self.svc.restore("00000000-0000-0000-0000-000000000000")

    def test_pending_includes_blocks_not_today(self):
        self.add("Ontem curta", iso="2026-12-11", start="09:00")
        self.add("Ontem longa", iso="2026-12-10", start="09:00", end="11:00")
        done = self.add("Ontem feita", iso="2026-12-11", start="10:00")
        self.svc.set_done(done["id"], True)
        self.add("Hoje cedo", start="06:00")             # passou da hora, mas é de hoje
        pend = self.svc.pending()
        self.assertEqual([p["title"] for p in pend], ["Ontem longa", "Ontem curta"])
        self.assertEqual(pend[0]["kind"], "block")
        self.assertEqual(self.svc.bring_pending_today(), 2)
        today = {t["title"]: t for t in self.svc.day("2026-12-12")}
        self.assertEqual((today["Ontem longa"]["start"], today["Ontem longa"]["end"]), ("09:00", "11:00"))
        self.assertEqual(self.svc.pending(), [])

    def test_complete_all_pending(self):
        self.add("a", iso="2026-12-01", start="09:00")
        self.add("b", iso="2026-12-02", start="09:00")
        self.assertEqual(self.svc.complete_all_pending(), 2)
        self.assertEqual(self.svc.pending(), [])

    def test_move_keeps_or_sets_duration(self):
        t = self.add("Bloco", start="09:00", end="10:30")
        self.svc.move(t["id"], "2026-12-20")
        t2 = self.svc.task(t["id"])
        self.assertEqual((t2["date"], t2["start_time"], t2["end_time"]), ("2026-12-20", "09:00", "10:30"))
        self.svc.move(t["id"], "2026-12-21", 14 * 60, 15 * 60)   # 14:00–15:00 em minutos da página
        t2 = self.svc.task(t["id"])
        self.assertEqual((t2["start_time"], t2["end_time"]), ("14:00", "15:00"))

    def test_search_ignores_accents_and_case(self):
        self.add("Consulta no médico", start="09:00")
        self.add("Feita", start="10:00", )
        self.assertEqual([t["title"] for t in self.svc.search("MEDICO")], ["Consulta no médico"])
        self.assertEqual(self.svc.search("50%"), [])     # curinga do LIKE escapado

    def test_upcoming_from_tomorrow(self):
        self.add("hoje", start="09:00")
        self.add("amanhã", iso="2026-12-13", start="09:00")
        self.add("depois", iso="2026-12-14", start="09:00", important=True)
        self.assertEqual([t["title"] for t in self.svc.upcoming()], ["amanhã", "depois"])
        self.assertEqual([t["title"] for t in self.svc.upcoming(important_only=True)], ["depois"])


class InfoTest(unittest.TestCase):
    """Local e detalhes (a ficha da tarefa)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "t.db"))
        self.svc = AgendaService(self.repo, today=lambda: TODAY)

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def info(self, iso):
        v = self.svc.day(iso)[0]
        return v["location"], v["details"]

    def test_write_and_clear(self):
        i = self.svc.add("2026-12-12", "07:00 Café", location="  Sala\n 3 ", details="um\r\ndois\n")
        self.assertEqual(self.info("2026-12-12"), ("Sala 3", "um\ndois"))
        self.svc.update(i, details="")
        self.assertEqual(self.info("2026-12-12"), ("Sala 3", None))
        with self.assertRaises(AgendaError):
            self.svc.update(i, location="x" * 301)
        with self.assertRaises(AgendaError):
            self.svc.update(i, details="x" * 8001)

    def test_series_scope(self):
        i = self.svc.add("2026-12-12", "07:00 Café", location="Casa")
        self.svc.set_repeat(i, {"freq": "daily"})
        day = lambda iso: self.svc.day(iso)[0]["id"]  # noqa: E731
        self.assertEqual(self.info("2026-12-20"), ("Casa", None))            # a série leva o local
        self.svc.update(day("2026-12-13"), details="só hoje")
        self.svc.update(day("2026-12-14"), location="Padaria", scope="following")
        self.assertEqual(self.info("2026-12-13"), ("Casa", "só hoje"))
        self.assertEqual(self.info("2026-12-14"), ("Padaria", None))
        self.assertEqual(self.info("2026-12-20"), ("Padaria", None))
        # um dia ajustado à mão mantém o que é dele
        self.svc.update(day("2026-12-16"), details="meu")
        self.svc.update(day("2026-12-15"), details="todos", scope="following")
        self.assertEqual([self.info(f"2026-12-{d}")[1] for d in (14, 15, 16, 17)], [None, "todos", "meu", "todos"])

    def test_google_html(self):
        raw = "<p>Olá&nbsp;<b>mundo</b></p><ul><li>a</li><li>b &amp; c</li></ul>"
        self.assertEqual(plain_details(raw), "Olá mundo\n\n- a\n- b & c")
        self.assertEqual(plain_details("2 < 3 e x<y>z"), "2 < 3 e x<y>z")     # texto comum fica como é
        i = self.svc.add("2026-12-12", "07:00 Café")
        self.repo.update(i, details=raw)
        rev = self.repo.get(i)["g_rev"]
        self.svc.update(i, details=plain_details(raw))                        # sem mudança: não grava
        self.assertEqual((self.repo.get(i)["details"], self.repo.get(i)["g_rev"]), (raw, rev))


if __name__ == "__main__":
    unittest.main()


class SeriesTest(unittest.TestCase):
    """Repetição: dias calculados, materializados ao mexer, divisão em "este e os próximos"."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "t.db"))
        self.today = TODAY
        self.svc = AgendaService(self.repo, today=lambda: self.today)

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def daily(self, title="Remédio", iso="2026-12-12", start="08:00", end=None, **rule):
        tid = self.svc.add(iso, title, start=start, end=end)
        self.svc.set_repeat(tid, {"freq": "daily", **rule})
        return tid

    def titles(self, iso):
        return [(t["start"], t["title"]) for t in self.svc.day(iso)]

    def test_virtual_days_and_materialize(self):
        tid = self.daily()
        self.assertEqual(self.titles("2026-12-20"), [("08:00", "Remédio")])
        v = self.svc.day("2026-12-20")[0]
        self.assertTrue(v["id"].startswith("r:"))
        self.assertEqual(v["repeat"], "todo dia")
        self.assertEqual(self.svc.day("2026-12-12")[0]["id"], tid)      # a original faz parte
        self.svc.set_done(v["id"], True)                                 # vira item
        real = self.svc.renamed[v["id"]]
        self.assertTrue(self.svc.task(real)["done"])
        self.assertEqual(self.svc.day("2026-12-20")[0]["id"], real)     # sem duplicar
        self.assertEqual(self.svc.task(v["id"])["id"], real)            # o id virtual ainda acha
        self.assertEqual(self.titles("2026-12-11"), [])                  # antes do começo, nada

    def test_edit_only_this_day(self):
        self.daily()
        v = self.svc.day("2026-12-15")[0]["id"]
        self.svc.set_title(v, "10:00 Remédio forte", "day")
        self.assertEqual(self.titles("2026-12-15"), [("10:00", "Remédio forte")])
        self.assertEqual(self.titles("2026-12-16"), [("08:00", "Remédio")])
        self.svc.delete(self.svc.day("2026-12-17")[0]["id"])
        self.assertEqual(self.titles("2026-12-17"), [])
        self.assertEqual(self.titles("2026-12-18"), [("08:00", "Remédio")])

    def test_edit_following_splits(self):
        tid = self.daily()
        custom = self.svc.day("2026-12-20")[0]["id"]
        self.svc.set_times_pm(custom, 12 * 60, 12 * 60 + 30)             # 20/12 às 12:00, à mão
        v = self.svc.day("2026-12-15")[0]["id"]
        self.svc.set_title(v, "09:00 Remédio novo", "following")
        self.assertEqual(self.titles("2026-12-14"), [("08:00", "Remédio")])        # antes: igual
        self.assertEqual(self.titles("2026-12-15"), [("09:00", "Remédio novo")])
        self.assertEqual(self.titles("2026-12-30"), [("09:00", "Remédio novo")])
        # o dia ajustado à mão mantém o horário dele, mas pega o texto novo
        self.assertEqual(self.titles("2026-12-20"), [("12:00", "Remédio novo")])
        self.assertEqual(self.svc.task(tid)["title"], "Remédio")
        self.assertIn(v, self.svc.renamed)                               # o virtual mudou de série
        self.assertEqual(self.svc.task(self.svc.renamed[v])["title"], "Remédio novo")

    def test_delete_following(self):
        self.daily()
        self.svc.delete(self.svc.day("2026-12-15")[0]["id"], "following")
        self.assertEqual(self.titles("2026-12-14"), [("08:00", "Remédio")])
        self.assertEqual(self.titles("2026-12-15"), [])
        self.assertEqual(self.titles("2027-01-15"), [])
        # apagar desde o primeiro dia apaga a série toda
        self.svc.delete(self.svc.day("2026-12-12")[0]["id"], "following")
        self.assertEqual(self.titles("2026-12-13"), [])

    def test_empty_text_following_deletes_following(self):
        self.daily()
        self.svc.set_title(self.svc.day("2026-12-20")[0]["id"], "", "following")
        self.assertEqual(self.titles("2026-12-19"), [("08:00", "Remédio")])
        self.assertEqual(self.titles("2026-12-21"), [])

    def test_change_rule_from_a_day_and_stop(self):
        self.daily()
        v = self.svc.day("2026-12-16")[0]["id"]                          # quarta
        self.svc.set_repeat(v, {"freq": "weekly", "weekdays": [0]})       # só segunda, daqui em diante
        self.assertEqual(self.titles("2026-12-15"), [("08:00", "Remédio")])        # antes: todo dia
        self.assertEqual(self.titles("2026-12-16"), [("08:00", "Remédio")])        # o dia clicado fica
        self.assertEqual(self.titles("2026-12-17"), [])
        self.assertEqual(self.titles("2026-12-21"), [("08:00", "Remédio")])
        self.assertEqual(self.svc.repeat_info(self.svc.day("2026-12-21")[0]["id"])["text"], "toda segunda")
        # parar de repetir: este dia fica avulso, os seguintes somem
        mon = self.svc.day("2026-12-21")[0]["id"]
        self.svc.set_repeat(mon, None)
        kept = self.svc.day("2026-12-21")
        self.assertEqual([t["repeat"] for t in kept], [None])
        self.assertEqual(self.titles("2026-12-28"), [])
        self.assertEqual(self.titles("2026-12-14"), [("08:00", "Remédio")])

    def test_count_survives_split(self):
        tid = self.daily(count=5)                                        # 12 a 16/12
        self.svc.set_title(self.svc.day("2026-12-14")[0]["id"], "Outro", "following")
        days = [self.titles(f"2026-12-{d}") for d in range(12, 19)]
        self.assertEqual([len(x) for x in days], [1, 1, 1, 1, 1, 0, 0])
        self.assertEqual(days[2], [("08:00", "Outro")])
        self.assertEqual(self.svc.repeat_info(tid)["count"], 2)

    def test_pending_lists_every_missed_day(self):
        self.daily(iso="2026-12-08")
        self.svc.set_done(self.svc.day("2026-12-10")[0]["id"], True)
        pend = self.svc.pending()
        self.assertEqual([p["date"] for p in pend], ["2026-12-08", "2026-12-09", "2026-12-11"])
        self.assertEqual(self.svc.bring_pending_today(), 3)
        self.assertEqual(self.svc.pending(), [])
        self.assertEqual(len(self.svc.day("2026-12-12")), 4)             # 3 trazidas + a de hoje

    def test_upcoming_only_next_of_each_series(self):
        self.daily()
        self.svc.add("2026-12-14", "Avulsa", start="09:00")
        up = [(t["date"], t["title"]) for t in self.svc.upcoming()]
        self.assertEqual(up, [("2026-12-13", "Remédio"), ("2026-12-14", "Avulsa")])
        self.svc.set_done(self.svc.day("2026-12-13")[0]["id"], True)
        self.assertEqual(self.svc.upcoming()[0]["date"], "2026-12-14")

    def test_calendar_and_search_and_reminders(self):
        self.daily(start="10:00", freq="monthly", month_day=10)
        flags = self.svc.month_flags("2027-01-01", "2027-01-31")
        self.assertEqual([k for k, v in flags.items() if v[0]], ["2027-01-10"])
        self.assertEqual([t["date"] for t in self.svc.search("remedio")], ["2026-12-12", "2027-01-10"])
        self.assertEqual(len(self.svc.open_tasks(["2027-01-10"])), 1)

    def test_bad_rule_and_scope(self):
        tid = self.svc.add("2026-12-12", "x", start="08:00")
        with self.assertRaises(AgendaError):
            self.svc.set_repeat(tid, {"freq": "hourly"})
        with self.assertRaises(AgendaError):
            self.svc.set_title(tid, "y", "tudo")
        with self.assertRaises(AgendaError):
            self.svc.task("r:00000000-0000-0000-0000-000000000000:2026-12-12")


class GoogleInServiceTest(unittest.TestCase):
    """Eventos do Google (cópia local) no dia, nas próximas, no calendário; só leitura."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "t.db"))
        self.svc = AgendaService(self.repo, today=lambda: TODAY)
        self.repo.gcal_store_calendars([{"id": "c", "summary": "Eu", "primary": True, "color": "#123"}])
        rows = [("a", "Dentista", False, "2026-12-14T10:00", "2026-12-14T11:30", None),
                ("b", "Voo", False, "2026-12-14T03:00", "2026-12-14T05:00", None),
                ("c", "Aniversário", True, "2026-12-14", "2026-12-15", None),
                ("d", "Viagem", False, "2026-12-18T18:00", "2026-12-20T14:00", None),
                ("e1", "Aula", False, "2026-12-15T19:00", "2026-12-15T20:00", "R"),
                ("e2", "Aula", False, "2026-12-22T19:00", "2026-12-22T20:00", "R")]
        self.repo.gcal_replace_window("c", "2026-10-01", "2028-01-01", [
            {"uid": "c/" + u, "event_id": u, "summary": t, "all_day": ad, "start": s, "end": e,
             "recurring_id": r} for u, t, ad, s, e, r in rows], "agora")

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def test_day_with_timed_off_page_and_all_day(self):
        day = {t["title"]: t for t in self.svc.day_items("2026-12-14")}
        self.assertEqual((day["Dentista"]["start_time"], day["Dentista"]["end_time"]), ("10:00", "11:30"))
        # a madrugada fica no horário real; a faixa visível (layout) a leva para a 1ª linha
        self.assertEqual((day["Voo"]["start_time"], day["Voo"]["off"], day["Voo"]["label"]),
                         ("03:00", False, "03:00–05:00"))
        self.assertEqual([t["title"] for t in self.svc.all_day_items("2026-12-14")], ["Aniversário"])
        self.assertEqual([(t["title"], t["note"]) for t in self.svc.all_day_items("2026-12-19")], [("Viagem", "")])
        views = self.svc.day("2026-12-14")
        self.assertEqual(views[0]["kind"], "all_day")
        self.assertEqual(next(v for v in views if v["title"] == "Voo")["start"], "03:00")   # o real

    def test_read_only(self):
        gid = "g:c/a"
        self.assertEqual(self.svc.view(gid)["calendar"], "Eu")
        for fn in (lambda: self.svc.set_title(gid, "x"), lambda: self.svc.delete(gid),
                   lambda: self.svc.set_done(gid, True), lambda: self.svc.update(gid, title="x"),
                   lambda: self.svc.set_repeat(gid, {"freq": "daily"}),
                   lambda: self.svc.set_times_pm(gid, 0, 60)):
            with self.assertRaisesRegex(AgendaError, "só leitura"):
                fn()

    def test_not_pending_but_upcoming_and_calendar(self):
        self.assertEqual(self.svc.pending(), [])
        up = [(t["date"], t["title"]) for t in self.svc.upcoming()]
        self.assertEqual(up, [("2026-12-14", "Aniversário"), ("2026-12-14", "Voo"), ("2026-12-14", "Dentista"),
                              ("2026-12-15", "Aula"), ("2026-12-18", "Viagem")])   # Aula: só a próxima vez
        self.assertEqual(self.svc.upcoming(important_only=True), [])
        flags = self.svc.month_flags("2026-12-01", "2026-12-31")
        self.assertTrue(all(flags[d][0] for d in ("2026-12-14", "2026-12-18", "2026-12-19", "2026-12-20")))
        self.assertEqual([t["title"] for t in self.svc.search("dentis")], ["Dentista"])

    def test_holidays_and_upcoming_limits(self):
        from agenda import gcal
        H = "pt-br.brazilian#holiday@group.v.calendar.google.com"
        self.assertEqual(gcal.holiday_kind({"description": "Feriado"}, H), 1)
        self.assertEqual(gcal.holiday_kind({"description": "Data comemorativa\nPara ocultar…"}, H), 2)
        self.assertEqual(gcal.holiday_kind({"description": "Feriado"}, "c"), 0)
        self.repo.gcal_store_calendars([{"id": "c", "summary": "Eu", "primary": True, "color": "#123"},
                                        {"id": H, "summary": "Feriados no Brasil"}])
        self.repo.gcal_select(H, True)
        self.repo.gcal_replace_window(H, "2026-10-01", "2028-01-01", [
            {"uid": H + "/n", "event_id": "n", "summary": "Natal", "all_day": True,
             "start": "2026-12-25", "end": "2026-12-26", "holiday": 1},
            {"uid": H + "/v", "event_id": "v", "summary": "Véspera de Natal", "all_day": True,
             "start": "2026-12-24", "end": "2026-12-25", "holiday": 2},
            {"uid": H + "/t", "event_id": "t", "summary": "Tiradentes", "all_day": True,
             "start": "2027-04-21", "end": "2027-04-22", "holiday": 1}], "agora")
        self.assertEqual(self.repo.gcal_holidays("2026-12-01", "2026-12-31"), {"2026-12-25"})
        self.add_task = self.svc.add("2027-03-01", "09:00 Renovar passaporte")
        titles = lambda **kw: [t["title"] for t in self.svc.upcoming(**kw)]
        everything = titles()
        self.assertIn("Natal", everything)
        self.assertIn("Tiradentes", everything)
        self.assertNotIn("Véspera de Natal", everything)              # data comemorativa: nunca
        self.assertIn("Renovar passaporte", everything)
        in30 = titles(days=30)                                        # até 11/01/2027
        self.assertIn("Natal", in30)
        self.assertNotIn("Tiradentes", in30)
        self.assertNotIn("Renovar passaporte", in30)                  # o prazo vale para tudo
        self.repo.gcal_set_upcoming(H, False)
        self.assertNotIn("Natal", titles(days=30))
        self.assertIn("Natal", [t["title"] for t in self.svc.all_day_items("2026-12-25")])  # no dia, continua
        # no dia: feriado primeiro, data comemorativa por último
        self.repo.gcal_replace_window("c", "2026-12-24", "2026-12-25", [
            {"uid": "c/z", "event_id": "z", "summary": "Amigo secreto", "all_day": True,
             "start": "2026-12-24", "end": "2026-12-25"}], "agora")
        self.repo.gcal_replace_window(H, "2026-12-25", "2026-12-26", [
            {"uid": H + "/n", "event_id": "n", "summary": "Natal", "all_day": True,
             "start": "2026-12-24", "end": "2026-12-26", "holiday": 1}], "agora")
        self.assertEqual([t["title"] for t in self.svc.all_day_items("2026-12-24")],
                         ["Natal", "Amigo secreto", "Véspera de Natal"])

    def test_reminder_moment_is_real_time(self):
        voo = next(t for t in self.svc.open_tasks(["2026-12-14"]) if t["title"] == "Voo")
        self.assertEqual(voo["moment"].strftime("%Y-%m-%d %H:%M"), "2026-12-14 03:00")
        self.assertNotIn("Aniversário", [t["title"] for t in self.svc.open_tasks(["2026-12-14"])])
