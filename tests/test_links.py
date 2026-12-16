"""Links nos textos (agenda/links.py): o que vira link e o que pode ser aberto."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agenda.links import find_links, safe_url  # noqa: E402
from agenda.service import plain_details  # noqa: E402


class Links(unittest.TestCase):
    def urls(self, text):
        return [x["url"] for x in find_links(text)]

    def test_found(self):
        for text, want in [
            ("Reunião https://meet.google.com/abc-defg-hij", ["https://meet.google.com/abc-defg-hij"]),
            ("veja (https://x.com/a_(b)).", ["https://x.com/a_(b)"]),
            ("https://x.com/a?b=1&c=2#d, e http://y.org!", ["https://x.com/a?b=1&c=2#d", "http://y.org"]),
            ("www.agu.gov.br e google.com/maps", ["https://www.agu.gov.br", "https://google.com/maps"]),
            ("loja.com.br.", ["https://loja.com.br"]),
            ("http://localhost:8080/x", ["http://localhost:8080/x"]),
        ]:
            self.assertEqual(self.urls(text), want, text)

    def test_not_links(self):
        for text in ["", "às 12.30", "main.py", "ana@empresa.com", "ana.com@x", "ana.silva@loja.com.br",
                     "foo.comida", "file:///C:/Windows", "javascript:alert(1)", "ms-settings:x", "https://", "R$ 1.200,00"]:
            self.assertEqual(self.urls(text), [], text)

    def test_offsets_like_qml(self):
        t = "📌 á https://x.com fim"
        x = find_links(t)[0]
        raw = t.encode("utf-16-le")
        self.assertEqual(raw[x["start"] * 2:x["end"] * 2].decode("utf-16-le"), "https://x.com")

    def test_only_web(self):
        for bad in ["file:///etc/passwd", "ms-settings:", "C:\\x.exe", "https:///x", "http://a\nb", "", None,
                    "javascript:alert(1)", "http://[x"]:
            self.assertEqual(safe_url(bad), "", bad)
        self.assertEqual(safe_url("HTTPS://x.com/a"), "HTTPS://x.com/a")
        # o site de verdade é o que vem depois do @: é ele que a dica mostra
        self.assertEqual(find_links("https://google.com@mau.com/x")[0]["host"], "mau.com")

    def test_google_anchor(self):
        self.assertEqual(plain_details('Entre <a href="https://x.com/a?b=1&amp;c=2">aqui</a><br>já'),
                         "Entre aqui (https://x.com/a?b=1&c=2)\njá")
        self.assertEqual(plain_details('<a href="https://x.com/a"><u>https://x.com/a</u></a>'), "https://x.com/a")
        self.assertEqual(plain_details('<a href="javascript:x()">aqui</a>'), "aqui")


if __name__ == "__main__":
    unittest.main()
