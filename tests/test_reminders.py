"""Cutucadas (1.1.0): quando a agenda aparece "do nada" e qual frase ela diz."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QCoreApplication

from agenda import blockers
from agenda.data import Repository
from agenda.nudges import Nudges, Sulks
from agenda.service import AgendaService
from agenda.prefs import DEFAULTS
from agenda.reminders import NUDGE_COUNT_KEY, Reminders

ROOT = Path(__file__).resolve().parent.parent
APP = QCoreApplication.instance() or QCoreApplication([])


class FakePrefs:
    def __init__(self, **over):
        self.values = dict(DEFAULTS, **over)

    def get(self, key):
        return self.values[key]


class FakeStore:
    def __init__(self):
        self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


class NudgeFile(unittest.TestCase):
    def test_bundled_file(self):
        n = Nudges(ROOT / "data" / "cutucadas.json")
        self.assertGreaterEqual(len(n), 40)
        # todas aparecem antes de repetir, e duas seguidas são diferentes
        picks = [n.pick(i) for i in range(len(n))]
        self.assertEqual(len(set(picks)), len(n))
        self.assertTrue(all(len(p) <= 90 for p in picks), "frases curtas")

    def test_missing_file(self):
        n = Nudges(ROOT / "data" / "nao-existe.json")
        self.assertEqual(len(n), 0)
        self.assertEqual(n.pick(3), "")

    def test_stride_coprime(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            p.write_text(json.dumps({"cutucadas": [str(i) for i in range(34)]}), encoding="utf-8")
            n = Nudges(p)              # 17 divide 34: o passo precisa mudar
            self.assertEqual(len({n.pick(i) for i in range(34)}), 34)


class _Clocked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "a.db"))
        self.clock = Clock(datetime(2026, 12, 14, 8, 0))     # segunda, 8:00, sem tarefas
        self.prefs = FakePrefs(dayStart=6, dayEnd=22, nagIntervalMin=120)
        self.store = FakeStore()
        self.blocked = ""
        self.rem = Reminders(self.repo, self.prefs, clock=self.clock,
                             why_blocked=lambda: self.blocked,
                             nudges=Nudges(ROOT / "data" / "cutucadas.json"), store=self.store)
        self.said, self.pops = [], []
        self.rem.nudgeRequested.connect(self.said.append)
        self.rem.popRequested.connect(self.pops.append)

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def run_for(self, hours, step_min=20):
        for _ in range(round(hours * 60 / step_min)):
            self.clock.advance(minutes=step_min)
            self.rem.tick()


class NudgeRule(_Clocked):
    def test_first_after_4h_then_6h_and_two_per_day(self):
        self.run_for(11 / 3)
        self.assertEqual(self.said, [])
        self.run_for(1 / 3)                       # 12:00
        self.assertEqual(len(self.said), 1)
        self.assertEqual(self.pops, ["cutucada"])
        self.run_for(17 / 3)                       # ainda sem uso: só 6 h depois
        self.assertEqual(len(self.said), 1)
        self.run_for(1 / 3)                       # 18:00
        self.assertEqual(len(self.said), 2)
        self.assertNotEqual(self.said[0], self.said[1])
        self.run_for(11 / 3)                       # 2 por dia: não vem a 3ª
        self.assertEqual(len(self.said), 2)
        self.assertEqual(self.store.data[NUDGE_COUNT_KEY], 2)

    def test_use_restarts_the_count(self):
        self.run_for(3)
        self.rem.noteSeen()                     # abriu a agenda às 11:00
        self.run_for(11 / 3)
        self.assertEqual(self.said, [])
        self.run_for(1 / 3)
        self.assertEqual(len(self.said), 1)

    def test_only_inside_day_range(self):
        self.clock.now = datetime(2026, 12, 14, 19, 0)
        self.rem.noteSeen()
        self.run_for(4.5)                       # 23:30, depois das 22:00
        self.assertEqual(self.said, [])

    def test_never_and_disabled(self):
        self.prefs.values["nagIntervalMin"] = 0
        self.run_for(5)
        self.assertEqual(self.said, [])
        self.prefs.values.update(nagIntervalMin=120, nagEnabled=False)
        self.run_for(5)
        self.assertEqual(self.said, [])

    def test_blocked_waits(self):
        self.blocked = "tela cheia"
        self.run_for(4.5)
        self.assertEqual(self.said, [])
        self.blocked = ""
        self.run_for(1 / 3)
        self.assertEqual(len(self.said), 1)

    def test_counter_survives_restart(self):
        self.store.data[NUDGE_COUNT_KEY] = 5
        rem = Reminders(self.repo, self.prefs, clock=self.clock, why_blocked=lambda: "",
                        nudges=Nudges(ROOT / "data" / "cutucadas.json"), store=self.store)
        said = []
        rem.nudgeRequested.connect(said.append)
        for _ in range(13):
            self.clock.advance(minutes=20)
            rem.tick()
        self.assertEqual(said, [Nudges(ROOT / "data" / "cutucadas.json").pick(5)])


class NeverAndBlocked(_Clocked):
    """ "nunca" (1.1.0, revisto): sem aparecer a cada X horas e sem cutucadas, mas o
    aviso antes de cada tarefa continua. E o aviso segurado por bloqueio."""

    def add_task(self, start, title="Dentista"):
        AgendaService(self.repo, today=lambda: self.clock().date()).add(
            self.clock().date().isoformat(), title, start=start)

    def test_never_keeps_task_warning(self):
        self.prefs.values.update(nagIntervalMin=0, reminderLeadMin=5)
        self.add_task("10:00")
        self.add_task("07:00", "Já passou")          # pendente: com "nunca", não puxa
        self.run_for(1.5)                            # 9:30
        self.assertEqual(self.pops, [])
        self.run_for(1 / 3)                          # 9:50 → 9:55 está na janela
        self.run_for(1 / 3)
        self.assertEqual(len(self.pops), 1)
        self.assertIn("tarefa 10:00", self.pops[0])
        self.run_for(5)
        self.assertEqual(len(self.pops), 1)
        self.assertEqual(self.said, [])

    def test_interval_pulls_pending(self):
        self.add_task("07:00", "Já passou")
        self.run_for(2)                              # 10:00: 2 h desde que abriu
        self.assertTrue(any("pendente" in p for p in self.pops))

    def test_deferred_shows_when_block_ends(self):
        self.prefs.values.update(reminderLeadMin=0)
        self.add_task("08:20")
        self.blocked = "em uso: Chrome"
        self.run_for(1 / 3)                          # 8:20: segurado
        self.assertEqual(self.pops, [])
        self.assertTrue(self.rem._watch.isActive())
        self.blocked = ""                            # trocou de janela
        self.rem.check_deferred()                    # o vigia de 3 s, sem esperar o tique
        self.assertEqual(len(self.pops), 1)
        self.assertIn("depois do bloqueio", self.pops[0])
        self.assertFalse(self.rem._watch.isActive())

    def test_deferred_dropped_without_show_after(self):
        self.prefs.values.update(reminderLeadMin=0, showAfterBlocked=False)
        self.add_task("08:20")
        self.blocked = "tela cheia"
        self.run_for(1 / 3)
        self.blocked = ""
        self.rem.check_deferred()
        self.assertEqual(self.pops, [])
        self.assertFalse(self.rem._watch.isActive())


class ForegroundRule(unittest.TestCase):
    APPS = [{"name": "Chrome", "keys": ["chrome"]}]

    def test_in_use_blocks(self):
        self.assertEqual(blockers.why_blocked(False, self.APPS, foreground=lambda: {"chrome"}),
                         "em uso: Chrome")

    def test_other_window_frees(self):
        self.assertEqual(blockers.why_blocked(False, self.APPS, foreground=lambda: {"spotify"}), "")
        self.assertEqual(blockers.why_blocked(False, self.APPS, foreground=lambda: set()), "")

    def test_unknown_foreground_falls_back_to_running(self):
        apps = [{"name": "Nada", "keys": ["programa-que-nao-existe-123"]}]
        self.assertEqual(blockers.why_blocked(False, apps, foreground=lambda: None), "")

    def test_no_apps(self):
        self.assertEqual(blockers.why_blocked(False, [], foreground=lambda: {"chrome"}), "")


class SulkFile(unittest.TestCase):
    def test_bundled_file(self):
        s = Sulks(ROOT / "data" / "birras.json")
        self.assertGreaterEqual(len(s), 10)
        with_u = [s.pick(i, True) for i in range(len(s))]
        self.assertEqual(len({b["text"] for b in with_u}), len(s))
        self.assertTrue(any(b["uninstall"] for b in with_u))
        self.assertTrue(any(not b["uninstall"] for b in with_u))
        without = {s.pick(i, False)["text"] for i in range(30)}
        self.assertTrue(all(not b["uninstall"] for b in with_u if b["text"] in without))
        self.assertTrue(all(len(b["text"]) <= 110 for b in with_u))

    def test_next_rotates_and_persists(self):
        store = FakeStore()
        s = Sulks(ROOT / "data" / "birras.json", store=store)
        a, b = s.next(True), s.next(True)
        self.assertNotEqual(a["text"], b["text"])
        self.assertEqual(store.data["never/count"], 2)
        self.assertEqual(Sulks(ROOT / "data" / "birras.json", store=store).next(True)["text"],
                         s.pick(2, True)["text"])


if __name__ == "__main__":
    unittest.main()
