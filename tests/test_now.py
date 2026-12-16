"""A linha da hora atual e as linhas por hora (now_check.py, num processo próprio)."""
import subprocess
import sys
import unittest
from pathlib import Path


class NowTest(unittest.TestCase):
    def test_window(self):
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("now_check.py"))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        for bad in ("Internal error", "TypeError", "ReferenceError", "Binding loop"):
            self.assertNotIn(bad, out)


if __name__ == "__main__":
    unittest.main()
