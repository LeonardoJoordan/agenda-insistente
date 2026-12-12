"""Aba "Sobre" das preferências: versão, licenças, componentes de terceiros e os
registros de erro (agenda/logs.py), para o testador mandar quando algo der errado."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import APP_NAME, AUTHOR, COPYRIGHT_YEAR, HOMEPAGE, __version__, logs
from .paths import ROOT

# (nome, licença, arquivo do texto relativo a ROOT ou "", endereço)
THIRD_PARTY = [
    ("Qt 6 e Qt for Python (PySide6)", "GNU LGPL v3", "licenses/LGPL-3.0-only.txt",
     "https://doc.qt.io/qtforpython-6/licenses.html"),
    ("Python", "PSF License", "licenses/PYTHON-3.13.11-LICENSE.txt", "https://docs.python.org/3/license.html"),
    ("Fredericka the Great (fonte)", "SIL Open Font License 1.1", "fonts/OFL-FrederickatheGreat.txt",
     "https://fonts.google.com/specimen/Fredericka+the+Great"),
    ("Kalam (fonte)", "SIL Open Font License 1.1", "fonts/OFL-Kalam.txt",
     "https://fonts.google.com/specimen/Kalam"),
    ("Patrick Hand (fonte)", "SIL Open Font License 1.1", "fonts/OFL-PatrickHand.txt",
     "https://fonts.google.com/specimen/Patrick+Hand"),
    ("tzdata (fuso horário, só no Windows)", "Apache 2.0", "", "https://github.com/python/tzdata"),
]


class About(QObject):
    reportsChanged = Signal()

    @Property(str, constant=True)
    def appName(self) -> str:
        return APP_NAME

    @Property(str, constant=True)
    def version(self) -> str:
        return __version__

    @Property(bool, constant=True)
    def prerelease(self) -> bool:
        return "-" in __version__

    @Property(str, constant=True)
    def homepage(self) -> str:
        return HOMEPAGE

    @Property(str, constant=True)
    def copyright(self) -> str:
        return f"© {COPYRIGHT_YEAR} {AUTHOR}"

    @Property("QVariantList", constant=True)
    def thirdParty(self) -> list:
        return [{"name": n, "license": lic, "file": f, "url": u} for n, lic, f, u in THIRD_PARTY]

    @Property(str, constant=True)
    def systemInfo(self) -> str:
        return logs.info_text()

    @Property(int, notify=reportsChanged)
    def reportCount(self) -> int:
        try:
            return len(logs.reports())
        except OSError:
            return 0

    @Slot()
    def refresh(self) -> None:
        self.reportsChanged.emit()

    @Slot()
    def openLogs(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs.log_dir())))

    @Slot(str)
    def openLicense(self, rel: str) -> None:
        """Texto de uma licença que vai junto com o programa (LICENSE, licenses/…)."""
        path = (ROOT / rel).resolve()
        if path.is_file() and ROOT.resolve() in path.parents:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @Slot(str)
    def openUrl(self, url: str) -> None:
        if url.startswith("https://"):            # só endereços da própria aba
            QDesktopServices.openUrl(QUrl(url))

    @Slot(result=str)
    def copyInfo(self) -> str:
        """Versão, sistema e o último relatório de erro (se houver), para colar num
        e-mail ou numa issue. Devolve o que foi copiado (resumo para a tela)."""
        parts = [f"{APP_NAME} {__version__}", logs.info_text()]
        reps = logs.reports()
        if reps:
            try:
                parts.append("\n--- último relatório de erro (" + reps[0].name + ") ---\n"
                             + Path(reps[0]).read_text(encoding="utf-8", errors="replace")[:20000])
            except OSError:
                pass
        QGuiApplication.clipboard().setText("\n".join(parts))
        return "informações copiadas" + (" (com o último relatório de erro)" if reps else "")
