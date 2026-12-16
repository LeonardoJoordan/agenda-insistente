"""python -m unittest tests.test_migration — migração 9: a página vira o dia do calendário."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from agenda import data
from agenda.data import Repository


class CalendarDayMigration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "a.db")
        cx = sqlite3.connect(self.path)
        for target, script in data.MIGRATIONS:          # banco como estava antes (versão 8)
            if target > 8:
                break
            cx.executescript(script)
            cx.execute(f"PRAGMA user_version = {target}")
        now = "2026-12-01T00:00:00+00:00"
        rows = [("a", "2026-12-12", "00:30", None, None, None),       # fim da página do dia 12
                ("b", "2026-12-12", "07:00", None, None, None),
                ("c", "2026-12-12", "23:30", "01:00", None, None),    # passava da meia-noite
                ("d", "2026-12-12", "22:00", "00:00", None, None),    # até a meia-noite: fica
                ("e", "2026-12-16", "00:15", None, "s1", "2026-12-15")]
        for i, day, st, en, sid, sdate in rows:
            cx.execute("INSERT INTO items (id, kind, date, start_time, end_time, title, created_at,"
                       " updated_at, series_id, series_date, g_rev, g_pushed)"
                       " VALUES (?, 'task', ?, ?, ?, ?, ?, ?, ?, ?, 3, 3)",
                       (i, day, st, en, i, now, now, sid, sdate))
        # já no Google e passava da meia-noite: o fim muda, então precisa ir de novo
        cx.execute("INSERT INTO items (id, kind, date, start_time, end_time, title, created_at,"
                   " updated_at, g_id, g_rev, g_pushed)"
                   " VALUES ('f', 'task', '2026-12-12', '23:00', '02:00', 'f', ?, ?, 'ev1', 3, 3)",
                   (now, now))
        cx.execute("INSERT INTO series (id, title, start_time, freq, interval, weekdays, start_date,"
                   " until_date, created_at, updated_at, g_rev, g_pushed)"
                   " VALUES ('s1', 'Dormir', '00:15', 'weekly', 1, '0,6', '2026-12-14', '2026-12-31',"
                   " ?, ?, 2, 2)", (now, now))
        cx.execute("INSERT INTO series (id, title, start_time, freq, interval, month_day, start_date,"
                   " created_at, updated_at) VALUES ('s2', 'Conta', '09:00', 'monthly', 1, 10,"
                   " '2026-12-10', ?, ?)", (now, now))
        cx.commit()
        cx.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_moves_early_hours_to_the_real_day(self):
        repo = Repository(self.path)
        self.assertEqual(repo.cx.execute("PRAGMA user_version").fetchone()[0], len(data.MIGRATIONS))
        got = {r["id"]: dict(r) for r in repo.cx.execute("SELECT * FROM items")}
        self.assertEqual((got["a"]["date"], got["a"]["start_time"]), ("2026-12-13", "00:30"))
        self.assertEqual(got["b"]["date"], "2026-12-12")
        self.assertEqual((got["c"]["date"], got["c"]["end_time"]), ("2026-12-12", "00:00"))
        self.assertEqual((got["d"]["date"], got["d"]["end_time"]), ("2026-12-12", "00:00"))
        self.assertEqual((got["e"]["date"], got["e"]["series_date"]), ("2026-12-17", "2026-12-16"))
        # o horário real não mudou: nada a reenviar ao Google…
        self.assertEqual({r["g_rev"] - r["g_pushed"] for k, r in got.items() if k != "f"}, {0})
        # …menos o fim cortado de um evento que já está lá (e vence o conflito)
        self.assertEqual((got["f"]["end_time"], got["f"]["g_rev"] - got["f"]["g_pushed"]), ("00:00", 1))
        self.assertGreater(got["f"]["updated_at"], "2026-12-01T00:00:00+00:00")
        s1 = dict(repo.cx.execute("SELECT * FROM series WHERE id = 's1'").fetchone())
        self.assertEqual((s1["weekdays"], s1["start_date"], s1["until_date"], s1["g_rev"]),
                         ("1,0", "2026-12-15", "2027-01-01", 2))    # segunda e domingo → terça e segunda
        s2 = dict(repo.cx.execute("SELECT * FROM series WHERE id = 's2'").fetchone())
        self.assertEqual((s2["month_day"], s2["start_date"]), (10, "2026-12-10"))
        repo.cx.close()
        Repository(self.path).cx.close()                # abrir de novo não migra outra vez
        cx = sqlite3.connect(self.path)
        self.assertEqual(cx.execute("SELECT date FROM items WHERE id = 'a'").fetchone()[0], "2026-12-13")
        cx.close()


class DetailsMigration(unittest.TestCase):
    """Migração 10: local e detalhes. O que já está no Google é lido de novo por inteiro."""

    def test_forces_a_full_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "a.db")
            cx = sqlite3.connect(path)
            for target, script in data.MIGRATIONS:
                if target <= 9 and not script.startswith("_m"):
                    cx.executescript(script)
            cx.execute("PRAGMA user_version = 9")
            now = "2026-12-15T00:00:00+00:00"
            cx.execute("INSERT INTO items (id, kind, date, start_time, title, created_at, updated_at, g_id,"
                       " g_etag, g_rev, g_pushed) VALUES ('a', 'task', '2026-12-16', '07:00', 'a', ?, ?,"
                       " 'ev1', '\"1\"', 3, 3)", (now, now))
            cx.execute("INSERT INTO gsync_meta VALUES ('sync_token', 't'), ('own_calendar', 'c')")
            cx.commit(); cx.close()
            repo = Repository(path)
            a = repo.get("a")
            # NULL (nunca lido), não '': um NULL não é enviado, e não apaga o que há no Google
            self.assertEqual((a["location"], a["details"], a["g_etag"], a["g_rev"], a["g_pushed"]),
                             (None, None, None, 3, 3))
            self.assertEqual((repo.g_meta("sync_token"), repo.g_meta("own_calendar")), (None, "c"))
            repo.cx.close()


if __name__ == "__main__":
    unittest.main()
