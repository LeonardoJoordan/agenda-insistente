"""No app aberto: percebe mudanças feitas por fora (linha de comando, MCP) e recarrega.

A linha de comando avisa na hora pelo canal local ("refresh"); este vigia cobre o
resto (ex.: o aviso falhou, ou outro programa gravou no banco). A cada poucos
segundos compara o PRAGMA data_version do SQLite (só muda quando OUTRA conexão
grava) e a data de modificação do arquivo de preferências. Custa uma consulta
trivial por tique.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QTimer

INTERVAL_MS = 3000


class ExternalWatch(QObject):
    def __init__(self, repo, controller, prefs, parent=None):
        super().__init__(parent)
        self._repo, self._controller, self._prefs = repo, controller, prefs
        self._version = repo.data_version()
        self._settings_file = prefs.settings_file()
        self._mtime = self._stat()
        self._timer = QTimer(self)
        self._timer.setInterval(INTERVAL_MS)
        self._timer.timeout.connect(self.check)

    def start(self) -> None:
        self._timer.start()

    def _stat(self) -> float:
        try:
            return os.stat(self._settings_file).st_mtime
        except OSError:
            return 0.0

    def check(self) -> None:
        v = self._repo.data_version()
        if v != self._version:
            self._version = v
            self._controller.refreshExternal()
        m = self._stat()
        if m != self._mtime:
            self._mtime = m
            self._prefs.reload()
