"""Início automático com o sistema (Linux: arquivo .desktop no autostart do XDG)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agenda import autostart


@unittest.skipUnless(sys.platform.startswith("linux"), "regra do Linux")
class LinuxAutostartTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name})
        self.env.start()
        os.environ.pop("APPIMAGE", None)
        self.file = Path(self.tmp.name) / "autostart" / autostart.DESKTOP_NAME

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_toggle(self):
        self.assertFalse(autostart.is_enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.is_enabled())
        text = self.file.read_text()
        self.assertIn("Exec=", text)
        self.assertIn("main.py", text)                 # rodando do código: python + main.py
        autostart.set_enabled(False)
        self.assertFalse(self.file.exists())
        self.assertFalse(autostart.is_enabled())

    def test_disabled_by_system_panel(self):
        autostart.set_enabled(True)
        self.file.write_text(self.file.read_text() + "Hidden=true\n")
        self.assertFalse(autostart.is_enabled())

    def test_appimage_command_and_refresh(self):
        with mock.patch.dict(os.environ, {"APPIMAGE": "/opt/Meus Apps/Agenda.AppImage"}):
            self.assertEqual(autostart.app_command(), ["/opt/Meus Apps/Agenda.AppImage"])
            autostart.set_enabled(True)
            self.assertIn('Exec="/opt/Meus Apps/Agenda.AppImage"', self.file.read_text())
        with mock.patch.dict(os.environ, {"APPIMAGE": "/home/x/Agenda.AppImage"}):
            autostart.refresh_path()                   # o AppImage mudou de pasta
            self.assertIn("Exec=/home/x/Agenda.AppImage\n", self.file.read_text())

    def test_refresh_from_source_does_not_touch(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text("[Desktop Entry]\nExec=/opt/AgendaInsistente\n")
        autostart.refresh_path()
        self.assertIn("Exec=/opt/AgendaInsistente", self.file.read_text())

    def test_desktop_quote(self):
        q = autostart._desktop_quote
        self.assertEqual(q("/usr/bin/x"), "/usr/bin/x")
        self.assertEqual(q("/a b/x"), '"/a b/x"')
        self.assertEqual(q('/a$b"c'), '"/a\\$b\\"c"')
        self.assertEqual(q("50%"), "50%%")

    def test_unavailable_object_does_nothing(self):
        obj = autostart.Autostart(available=False)
        obj.setEnabled(True)
        self.assertFalse(self.file.exists())
        self.assertFalse(obj.enabled)


if __name__ == "__main__":
    unittest.main()
