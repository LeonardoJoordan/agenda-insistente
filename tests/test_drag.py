"""Arrastar tarefas na folha e até o calendário (drag_check.py, num processo próprio: a
janela precisa de um QApplication, e os outros testes usam só o QCoreApplication)."""
import subprocess
import sys
import unittest
from pathlib import Path


class DragTest(unittest.TestCase):
    def test_mouse(self):
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("drag_check.py"))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Internal error", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
