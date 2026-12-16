"""python -m unittest tests.test_layout"""
import math
import unittest

from agenda.layout import (LINE_COUNT, is_block, layout_day, lines_per_hour, page_minute,
                           parse_time_prefix, time_range_label)


def task(i, start, end=None, title="t", created=None):
    return {"id": str(i), "start_time": start, "end_time": end, "title": title,
            "important": 0, "done": 0, "created_at": created or f"2026-12-11T00:00:{i:02d}"}


class PageMinute(unittest.TestCase):
    def test_mapping(self):
        # a página é o dia do calendário: minutos desde as 00:00; "00:00" como fim = 24:00
        self.assertEqual(page_minute("06:00"), 360)
        self.assertEqual(page_minute("07:15"), 435)
        self.assertEqual(page_minute("00:30"), 30)
        self.assertEqual(page_minute("03:00"), 180)
        self.assertEqual(page_minute("00:00"), 0)
        self.assertEqual(page_minute("00:00", as_end=True), 1440)
        self.assertIsNone(page_minute("24:00"))
        self.assertIsNone(page_minute("25:00", as_end=True))
        self.assertEqual(LINE_COUNT, 36)                     # 06:00–24:00, meia hora por linha


class Layout(unittest.TestCase):
    @staticmethod
    def cols(entries):
        return [(e["item"]["id"], e["col"]) for e in entries]

    def test_user_example_stacks_without_overlap(self):
        lines, blocks = layout_day([task(1, "07:15", "08:45"), task(2, "08:45", "11:00")])
        self.assertEqual([(b["start"], b["end"], b["column"], b["ncols"]) for b in blocks],
                         [(435, 525, 0, 1), (525, 660, 0, 1)])
        self.assertEqual(blocks[0]["timeLabel"], "07:15–08:45")
        # linhas 07:00 (2) até 10:30 (9) ficam sob blocos; 06:30 (1) e 11:00 (10) livres
        self.assertEqual([i for i, l in enumerate(lines) if l["covered"]], list(range(2, 10)))
        self.assertEqual((lines[10]["freeCol"], lines[10]["ncols"]), (0, 1))

    def test_short_task_time_prefix(self):
        lines, blocks = layout_day([task(1, "07:15"), task(2, "08:00"), task(3, "08:30", "09:00")])
        self.assertEqual(blocks, [])
        self.assertEqual(lines[2]["entries"][0]["timeLabel"], "07:15")
        self.assertEqual(lines[4]["entries"][0]["timeLabel"], "08:00")   # hora cheia também
        self.assertEqual(lines[5]["entries"][0]["item"]["id"], "3")
        self.assertEqual(lines[0]["entries"], [])
        self.assertEqual(lines[2]["freeCol"], -1)                       # linha cheia

    def test_same_half_hour_splits_in_columns(self):
        lines, _ = layout_day([task(1, "09:00"), task(2, "09:10"), task(3, "09:20")])
        self.assertEqual(self.cols(lines[6]["entries"]), [("1", 0), ("2", 1), ("3", 2)])
        self.assertEqual(lines[6]["ncols"], 3)
        self.assertEqual([e["extra"] for e in lines[6]["entries"]], [0, 0, 0])

    def test_limit_four_then_plus_n(self):
        lines, _ = layout_day([task(k, f"09:{k:02d}") for k in range(1, 7)])
        self.assertEqual(self.cols(lines[6]["entries"]), [("1", 0), ("2", 1), ("3", 2), ("4", 3)])
        self.assertEqual(lines[6]["entries"][3]["extra"], 2)

    def test_block_with_line_task_goes_right(self):
        lines, blocks = layout_day([task(1, "13:00", "14:30"), task(2, "13:30")])
        b = blocks[0]
        self.assertEqual((b["column"], b["ncols"]), (1, 2))
        self.assertEqual(self.cols(lines[15]["entries"]), [("2", 0)])
        # nas outras linhas do bloco, a 1ª coluna fica livre para escrever
        self.assertTrue(all(lines[i]["freeCol"] == 0 and not lines[i]["covered"] for i in (14, 16)))

    def test_block_and_two_line_tasks_three_columns(self):
        lines, blocks = layout_day([task(1, "10:00", "12:00"), task(2, "11:00"), task(3, "11:10")])
        self.assertEqual(self.cols(lines[10]["entries"]), [("2", 0), ("3", 1)])
        self.assertEqual((blocks[0]["column"], blocks[0]["ncols"]), (2, 3))
        self.assertEqual((lines[8]["freeCol"], lines[8]["ncols"]), (0, 3))

    def test_order_by_time_not_creation(self):
        # criada depois, mas mais cedo: fica à esquerda
        lines, _ = layout_day([task(1, "09:20", created="2026-01-01"), task(2, "09:00", created="2026-01-02"),
                               task(3, "09:10", created="2026-01-03")])
        self.assertEqual(self.cols(lines[6]["entries"]), [("2", 0), ("3", 1), ("1", 2)])

    def test_plus_offered_only_when_full_and_room(self):
        lines, _ = layout_day([task(1, "09:00")])
        self.assertTrue(lines[6]["canAdd"])
        self.assertFalse(lines[7]["canAdd"])                            # sem tarefa
        lines, _ = layout_day([task(k, f"09:{k:02d}") for k in range(1, 5)])
        self.assertFalse(lines[6]["canAdd"])                            # já tem 4
        lines, _ = layout_day([task(1, "13:00", "14:30"), task(2, "14:00")])
        self.assertTrue(lines[16]["canAdd"])                            # tarefa + bloco: cabe a 3ª

    def test_open_line_adds_empty_column(self):
        lines, _ = layout_day([task(1, "09:00"), task(2, "09:15")], open_line=6)
        self.assertEqual((lines[6]["ncols"], lines[6]["freeCol"], lines[6]["canAdd"]), (3, 2, False))
        self.assertEqual(self.cols(lines[6]["entries"]), [("1", 0), ("2", 1)])
        self.assertEqual((lines[7]["ncols"], lines[7]["freeCol"]), (1, 0))   # vizinha intacta

    def test_open_line_pushes_crossing_block(self):
        lines, blocks = layout_day([task(1, "13:00", "14:30"), task(2, "13:30")], open_line=15)
        self.assertEqual((blocks[0]["column"], blocks[0]["ncols"]), (2, 3))
        self.assertEqual((lines[15]["freeCol"], lines[15]["ncols"]), (1, 3))
        self.assertEqual(self.cols(lines[15]["entries"]), [("2", 0)])

    def test_open_line_at_limit_is_ignored(self):
        lines, _ = layout_day([task(k, f"09:{k:02d}") for k in range(1, 5)], open_line=6)
        self.assertEqual((lines[6]["ncols"], lines[6]["freeCol"]), (4, -1))
        self.assertEqual([e["extra"] for e in lines[6]["entries"]], [0, 0, 0, 0])

    def test_blocks_side_by_side(self):
        _, blocks = layout_day([task(1, "10:00", "12:00"), task(2, "11:00", "13:00"),
                                task(3, "11:30", "12:30")])
        self.assertEqual([(b["item"]["id"], b["column"], b["ncols"]) for b in blocks],
                         [("1", 0, 3), ("2", 1, 3), ("3", 2, 3)])

    def test_split_frees_left_lines(self):
        lines, blocks = layout_day([task(1, "10:00", "12:00")], split={"1"})
        self.assertEqual((blocks[0]["column"], blocks[0]["ncols"]), (1, 2))
        self.assertTrue(all(lines[i]["freeCol"] == 0 and not lines[i]["covered"] for i in (8, 9, 10, 11)))
        lines, _ = layout_day([task(1, "10:00", "12:00")])
        self.assertTrue(all(lines[i]["covered"] for i in (8, 9, 10, 11)))

    def test_block_until_midnight(self):
        lines, blocks = layout_day([task(1, "23:00", "00:00")])
        self.assertEqual((blocks[0]["start"], blocks[0]["end"]), (1380, 1440))
        self.assertEqual(blocks[0]["timeLabel"], "23:00–00:00")
        self.assertEqual(len(lines), 36)
        # passar da meia-noite não existe: fim antes do início = meia hora
        lines, blocks = layout_day([task(2, "23:30", "01:00")])
        self.assertEqual(blocks, [])
        self.assertEqual(lines[35]["entries"][0]["end"], 1440)

    def test_outside_view_goes_to_edges_marked(self):
        lines, blocks = layout_day([task(1, "03:00"), task(2, "05:00", "07:00"), task(3, "10:00", "09:00")])
        first = lines[0]["entries"]
        self.assertEqual([(e["item"]["id"], e["off"], e["timeLabel"]) for e in first],
                         [("1", True, "03:00")])
        b = blocks[0]                        # cortado à faixa, ainda com mais de meia hora
        self.assertEqual((b["item"]["id"], b["start"], b["end"], b["off"], b["timeLabel"]),
                         ("2", 360, 420, True, "05:00–07:00"))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(lines[8]["entries"][0]["item"]["id"], "3")   # fim inválido = 30 min
        self.assertFalse(lines[8]["entries"][0]["off"])
        # faixa 08–20: antes vai para a 1ª linha, depois para a última; bloco cortado
        lines, blocks = layout_day([task(1, "07:00"), task(2, "21:00"), task(3, "19:00", "22:00")],
                                   view=(480, 1200))
        self.assertEqual(len(lines), 24)
        self.assertEqual(lines[0]["entries"][0]["item"]["id"], "1")
        self.assertEqual(lines[23]["entries"][0]["item"]["id"], "2")
        self.assertEqual((blocks[0]["start"], blocks[0]["end"], blocks[0]["off"]), (1140, 1200, True))
        self.assertEqual(blocks[0]["timeLabel"], "19:00–22:00")
        self.assertTrue(is_block("10:00", "11:00"))
        self.assertFalse(is_block("10:00", "10:30"))
        self.assertEqual(time_range_label("10:00", "10:30"), "10:00")


class OneLinePerHour(unittest.TestCase):
    def test_hour_lines(self):
        # 1 linha por hora: tarefa de até 60 min é de linha; 07:30 fica na linha das 7h
        lines, blocks = layout_day([task(1, "07:30", "08:15"), task(2, "09:00", "10:30")], mpl=60)
        self.assertEqual(len(lines), 18)
        e = lines[1]["entries"][0]
        self.assertEqual((e["item"]["id"], e["timeLabel"], e["start"], e["end"]), ("1", "07:30", 450, 495))
        self.assertEqual((blocks[0]["start"], blocks[0]["end"]), (540, 630))
        self.assertEqual(time_range_label("07:30", "08:15", 60), "07:30")
        self.assertFalse(is_block("07:30", "08:15", 60))

    def test_lines_per_hour_choice(self):
        # desde a 1.1.0 a pauta rola: o antigo "automático" (0) vale 2
        self.assertEqual(lines_per_hour(0), 2)
        self.assertEqual(lines_per_hour(2), 2)
        self.assertEqual([lines_per_hour(n) for n in (1, 3, 4, 5)], [1, 3, 4, 2])

    def test_three_and_four_lines(self):
        # a linha (20 ou 15 min) é menor que a meia hora: até 30 min segue sendo tarefa de linha
        day = [task(1, "07:00"), task(2, "07:15"), task(3, "07:45", "08:15"), task(4, "09:00", "09:45")]
        for mpl, at in ((20, [3, 3, 5]), (15, [4, 5, 7])):
            lines, blocks = layout_day(day, mpl=mpl)
            self.assertEqual(len(lines), 18 * 60 // mpl)
            where = [i for i, ln in enumerate(lines) for _ in ln["entries"]]
            self.assertEqual(where, at, mpl)
            self.assertEqual([(b["item"]["id"], b["start"], b["end"]) for b in blocks], [("4", 540, 585)])
        self.assertEqual([ln["ncols"] for ln in lines[4:8]], [1, 1, 1, 1])     # uma linha cada: sem dividir
        self.assertEqual(time_range_label("07:00", "07:30", 15), "07:00")


class ThemeFontSize(unittest.TestCase):
    """Preferência "letra das tarefas": o tema reescala só os tokens de type.scaled."""

    def setUp(self):
        import json
        from pathlib import Path
        from agenda.paperkit.theme import Theme
        data = json.loads((Path(__file__).resolve().parent.parent / "theme" / "default.json")
                          .read_text(encoding="utf-8"))
        self.theme = Theme(data, {"title": "x", "display": "x", "body": "x"})

    def test_base_size_changes_nothing(self):
        base = self.theme.base_font_size()
        self.assertEqual(self.theme.to_qml(base), self.theme.to_qml())

    def test_scaled_keys_follow_the_font(self):
        base, big = self.theme.to_qml(), self.theme.to_qml(21)        # 21/14 = 1,5
        self.assertEqual(big["layout"]["bodySize"], 21)
        self.assertEqual(big["layout"]["hourColumn"], 93)            # inteiro continua inteiro
        self.assertAlmostEqual(big["layout"]["linePitch"], base["layout"]["linePitch"] * 1.5)
        self.assertEqual(big["erase"]["iconSize"], round(base["erase"]["iconSize"] * 1.5))
        # o resto da folha não muda: cabeçalho, calendário, preferências
        self.assertEqual(big["layout"]["firstLineY"], base["layout"]["firstLineY"])
        self.assertEqual(big["layout"]["calendarDaySize"], base["layout"]["calendarDaySize"])
        self.assertEqual(big["layout"]["settingsTextSize"], base["layout"]["settingsTextSize"])

    def test_scaled_keys_exist(self):
        q = self.theme.to_qml()
        for section, keys in self.theme.section("type")["scaled"].items():
            for k in keys:
                self.assertIn(k, q[section], f"{section}.{k} não existe no tema")


class Parse(unittest.TestCase):
    def test_accepts(self):
        self.assertEqual(parse_time_prefix("13:00-14:30 Reunião"), ("13:00", "14:30", "Reunião"))
        self.assertEqual(parse_time_prefix("13:00 – 14:30 Reunião"), ("13:00", "14:30", "Reunião"))
        self.assertEqual(parse_time_prefix("7:15 Remédio"), ("07:15", None, "Remédio"))
        self.assertEqual(parse_time_prefix("7h Café"), ("07:00", None, "Café"))
        self.assertEqual(parse_time_prefix("7h30 Café"), ("07:30", None, "Café"))
        self.assertEqual(parse_time_prefix("13-14 Almoço"), ("13:00", "14:00", "Almoço"))
        self.assertEqual(parse_time_prefix("23-24 Filme"), ("23:00", "00:00", "Filme"))
        self.assertEqual(parse_time_prefix("23:00-00:00 Filme"), ("23:00", "00:00", "Filme"))
        self.assertEqual(parse_time_prefix("3:00 madrugada"), ("03:00", None, "madrugada"))
        self.assertEqual(parse_time_prefix("0:30 x"), ("00:30", None, "x"))

    def test_rejects(self):
        for text in ["2 pães", "Reunião 13:00", "13:00", "23:30-01:00 Filme", "14-13 x",
                     "25:00 x", "24:00 x", "7:75 x", "13:00-"]:
            self.assertIsNone(parse_time_prefix(text), text)


if __name__ == "__main__":
    unittest.main()


class ScaleAround(unittest.TestCase):
    """O tamanho muda em volta do mouse (1.1.0): o ponto sob ele não anda."""

    def test_point_under_mouse_stays(self):
        from agenda.shell import anchored_geometry
        canvas = (1240, 1025)
        x, y, s = 100, 100, 0.5
        ax, ay = 400, 300                       # o mouse no ‹ › do tamanho
        p = ((ax - x) / s, (ay - y) / s)        # ponto do desenho sob o mouse
        for s1 in (0.55, 0.6, 0.65, 1.0, 1.8, 1.2, 0.5):
            x, y, w, h = anchored_geometry(x, y, s, s1, ax, ay, canvas)
            s = s1
            self.assertAlmostEqual(x + p[0] * s, ax, delta=1.0)
            self.assertAlmostEqual(y + p[1] * s, ay, delta=1.0)
            self.assertEqual((w, h), (math.ceil(1240 * s), math.ceil(1025 * s)))
        self.assertLessEqual(abs(x - 100) + abs(y - 100), 2)   # volta ao lugar, sem deriva
