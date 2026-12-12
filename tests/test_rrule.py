"""Regra da agenda ↔ RRULE do Google: os dias têm de bater.

A agenda calcula os dias com agenda/recurrence.py; o "Google" (tests/fakegoogle.expand,
código independente, pela RFC 5545) expande a RRULE que agenda/rrule.py escreveu. Os
dois, convertidos para dias de página, precisam ser iguais, também para tarefas das
00:00–00:59 (página da véspera: os dias reais andam um).

    python3 -m unittest tests.test_rrule
"""
import os
import sys
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agenda import gcal, rrule                     # noqa: E402
from agenda.gtwoway import real_start             # noqa: E402
from agenda.recurrence import normalize, occurrences  # noqa: E402
from tests.fakegoogle import TZ, expand           # noqa: E402

YEARS = 3


def rules():
    starts = [date(2026, 12, 14), date(2026, 1, 31), date(2027, 2, 28), date(2028, 2, 29),
              date(2026, 12, 13), date(2026, 3, 30)]
    for st in starts:
        yield {"freq": "daily"}, st
        yield {"freq": "daily", "interval": 3}, st
        yield {"freq": "daily", "count": 10}, st
        yield {"freq": "daily", "until": st + timedelta(days=40)}, st
        yield {"freq": "weekly", "weekdays": [st.weekday()]}, st
        yield {"freq": "weekly", "weekdays": sorted({st.weekday(), 5, 6})}, st
        yield {"freq": "weekly", "interval": 2, "weekdays": sorted({st.weekday(), 0, 6})}, st
        yield {"freq": "weekly", "interval": 3, "weekdays": sorted({st.weekday(), 2}), "count": 9}, st
        yield {"freq": "monthly", "month_day": st.day}, st
        yield {"freq": "monthly", "interval": 2, "month_day": st.day, "count": 8}, st
        yield {"freq": "yearly"}, st
        yield {"freq": "yearly", "until": st + timedelta(days=800)}, st
    for md in (28, 29, 30, 31):
        st = date(2027, 1, md)
        yield {"freq": "monthly", "month_day": md}, st


def known_gap(rule, shift):
    """Aproximações documentadas em rrule.py: 00:xx todo mês nos dias 28–30 e todo
    ano em 28/02 (em ano bissexto o Google cai na página de 29/02)."""
    if not shift:
        return False
    if rule["freq"] == "monthly":
        return 28 <= rule["month_day"] <= 30
    return rule["freq"] == "yearly" and (rule["start"].month, rule["start"].day) == (2, 28)


class RoundTripTest(unittest.TestCase):
    def test_days_match_google(self):
        n = 0
        for raw, st in rules():
            rule = normalize(raw, st)
            for hhmm in ("07:00", "00:30"):
                shift = 0          # a página é o dia do calendário: 00:30 é do próprio dia
                if known_gap(rule, shift):
                    continue
                with self.subTest(rule=raw, start=st, time=hhmm):
                    last = st + timedelta(days=365 * YEARS)
                    mine = occurrences(rule, st, last)
                    line = rrule.to_rrule(rule, shift, TZ)
                    dt0 = real_start(st.isoformat(), hhmm).replace(tzinfo=TZ)
                    limit = datetime.combine(last + timedelta(days=1), datetime.min.time(), TZ) \
                        + timedelta(hours=rrule.PAGE_BOUNDARY_H)
                    google = [gcal.page_day(t.replace(tzinfo=None)) for t in expand([line], dt0, limit)]
                    self.assertEqual(google, mine, line)
                    back = rrule.from_rrule([line], dt0.replace(tzinfo=None), TZ)
                    self.assertIsNotNone(back, line)
                    self.assertEqual(normalize(back, back["start"]), rule, line)
                    n += 1
        self.assertGreater(n, 130)

    def test_until_is_inclusive_for_late_tasks(self):
        rule = normalize({"freq": "daily", "until": date(2026, 12, 20)}, date(2026, 12, 14))
        line = rrule.to_rrule(rule, 0, TZ)
        dt0 = real_start("2026-12-14", "23:45").replace(tzinfo=TZ)
        got = expand([line], dt0, dt0 + timedelta(days=30))
        self.assertEqual(gcal.page_day(got[-1].replace(tzinfo=None)), date(2026, 12, 20))
        self.assertEqual(len(got), 7)


class PhoneRulesTest(unittest.TestCase):
    """Regras escritas pelo celular: as que a agenda entende e as que não."""

    def parse(self, line, when="2026-12-14T09:00:00"):
        return rrule.from_rrule([line], datetime.fromisoformat(when), TZ)

    def test_understood(self):
        r = self.parse("RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR")
        self.assertEqual((r["freq"], r["weekdays"]), ("weekly", [0, 2, 4]))
        r = self.parse("RRULE:FREQ=WEEKLY;WKST=SU;BYDAY=TU")   # intervalo 1: WKST não importa
        self.assertEqual(r["weekdays"], [1])
        r = self.parse("RRULE:FREQ=MONTHLY;BYMONTHDAY=14")
        self.assertEqual(r["month_day"], 14)
        r = self.parse("RRULE:FREQ=MONTHLY")
        self.assertEqual(r["month_day"], 14)
        r = self.parse("RRULE:FREQ=DAILY;UNTIL=20261231T025959Z")
        self.assertEqual(r["until"], date(2026, 12, 30))
        r = self.parse("RRULE:FREQ=DAILY;UNTIL=20261231")
        self.assertEqual(r["until"], date(2026, 12, 31))

    def test_not_understood(self):
        for line in ("RRULE:FREQ=MONTHLY;BYDAY=2MO",            # 2ª segunda do mês
                     "RRULE:FREQ=MONTHLY;BYDAY=-1FR",           # última sexta
                     "RRULE:FREQ=WEEKLY;INTERVAL=2;WKST=SU;BYDAY=MO,SU",
                     "RRULE:FREQ=HOURLY",
                     "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=1SU"):
            self.assertIsNone(self.parse(line), line)
        self.assertIsNone(self.parse("RRULE:FREQ=MONTHLY", "2027-01-31T09:00:00"))  # Google pula meses
        self.assertIsNone(rrule.from_rrule(["RRULE:FREQ=DAILY", "RDATE:20261225T090000"],
                                           datetime(2026, 12, 14, 9), TZ))

    def test_exdates(self):
        got = rrule.parse_exdates(["EXDATE;TZID=America/Sao_Paulo:20261216T090000,20261218T090000",
                                   "EXDATE:20261220T033000Z"], TZ)
        # 03:30Z = 00:30 em Brasília, já no próprio dia 20
        self.assertEqual(got, [date(2026, 12, 16), date(2026, 12, 18), date(2026, 12, 20)])


if __name__ == "__main__":
    unittest.main()
