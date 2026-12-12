"""Regras de repetição (agenda/recurrence.py).

    python3 -m unittest tests.test_recurrence
"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agenda.recurrence import (count_before, describe, last_day, normalize,  # noqa: E402
                               occurrences, occurs_on)

D = date


def rule(start, **kw):
    return normalize(kw, start)


class OccurrencesTest(unittest.TestCase):
    def test_daily_and_every_n(self):
        r = rule(D(2026, 12, 12), freq="daily")
        self.assertEqual(occurrences(r, D(2026, 12, 10), D(2026, 12, 14)),
                         [D(2026, 12, 12), D(2026, 12, 13), D(2026, 12, 14)])
        r = rule(D(2026, 12, 1), freq="daily", interval=15)
        self.assertEqual(occurrences(r, D(2026, 12, 1), D(2027, 1, 31)),
                         [D(2026, 12, 1), D(2026, 12, 16), D(2026, 12, 31), D(2027, 1, 15), D(2027, 1, 30)])
        # salto direto começando no meio
        self.assertEqual(occurrences(r, D(2027, 1, 14), D(2027, 1, 16)), [D(2027, 1, 15)])

    def test_weekly(self):
        r = rule(D(2026, 12, 12), freq="weekly", weekdays=[0, 2, 4])   # sábado; seg, qua, sex
        self.assertEqual(occurrences(r, D(2026, 12, 12), D(2026, 12, 20)),
                         [D(2026, 12, 14), D(2026, 12, 16), D(2026, 12, 18)])
        # sem dias: o dia da semana do início
        self.assertEqual(rule(D(2026, 12, 12), freq="weekly")["weekdays"], [5])

    def test_monthly_clamps_short_months(self):
        r = rule(D(2027, 1, 31), freq="monthly")
        self.assertEqual(occurrences(r, D(2027, 1, 1), D(2027, 4, 30)),
                         [D(2027, 1, 31), D(2027, 2, 28), D(2027, 3, 31), D(2027, 4, 30)])
        r = rule(D(2026, 12, 12), freq="monthly", month_day=10)    # dia 10, começando no dia 12
        self.assertEqual(occurrences(r, D(2026, 12, 1), D(2027, 2, 28)), [D(2027, 1, 10), D(2027, 2, 10)])

    def test_yearly_leap(self):
        r = rule(D(2028, 2, 29), freq="yearly")
        self.assertEqual(occurrences(r, D(2028, 1, 1), D(2030, 12, 31)),
                         [D(2028, 2, 29), D(2029, 2, 28), D(2030, 2, 28)])

    def test_until_and_count(self):
        r = rule(D(2026, 12, 12), freq="daily", until=D(2026, 12, 14))
        self.assertEqual(len(occurrences(r, D(2026, 1, 1), D(2027, 1, 1))), 3)
        self.assertEqual(last_day(r), D(2026, 12, 14))
        r = rule(D(2026, 12, 12), freq="daily", interval=2, count=3)
        self.assertEqual(occurrences(r, D(2026, 1, 1), D(2027, 1, 1)),
                         [D(2026, 12, 12), D(2026, 12, 14), D(2026, 12, 16)])
        self.assertEqual(last_day(r), D(2026, 12, 16))
        self.assertEqual(count_before(r, D(2026, 12, 15)), 2)
        self.assertFalse(occurs_on(r, D(2026, 12, 18)))

    def test_errors(self):
        for kw in ({"freq": "hourly"}, {"freq": "daily", "interval": 0},
                   {"freq": "weekly", "weekdays": [7]}, {"freq": "monthly", "month_day": 32},
                   {"freq": "daily", "count": 3, "until": D(2027, 1, 1)},
                   {"freq": "daily", "until": D(2026, 1, 1)}):
            with self.assertRaises(ValueError):
                rule(D(2026, 12, 12), **kw)

    def test_describe(self):
        s = D(2026, 12, 12)
        self.assertEqual(describe(rule(s, freq="daily")), "todo dia")
        self.assertEqual(describe(rule(s, freq="daily", interval=15)), "a cada 15 dias")
        self.assertEqual(describe(rule(s, freq="weekly", weekdays=[0, 1, 2, 3, 4])), "de segunda a sexta")
        self.assertEqual(describe(rule(s, freq="weekly", weekdays=[0, 2, 4])), "toda seg, qua e sex")
        self.assertEqual(describe(rule(s, freq="weekly", weekdays=[5])), "todo sábado")
        self.assertEqual(describe(rule(s, freq="monthly", month_day=10, count=6)), "todo dia 10, 6 vezes")
        self.assertEqual(describe(rule(s, freq="yearly", until=D(2030, 1, 1))),
                         "todo ano em 12/12, até 01/01/2030")


if __name__ == "__main__":
    unittest.main()
