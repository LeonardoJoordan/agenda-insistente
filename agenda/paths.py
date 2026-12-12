"""Onde ficam o banco e as preferências: o mesmo para o app, a linha de comando e o MCP."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QStandardPaths

ROOT = Path(__file__).resolve().parent.parent
ORG, APP = "AgendaPrototipo", "Agenda"


def setup_identity() -> None:
    """Nome da organização e do app: definem as pastas do QStandardPaths e do QSettings."""
    QCoreApplication.setOrganizationName(ORG)
    QCoreApplication.setApplicationName(APP)


def default_db_path(demo: bool = False) -> str:
    setup_identity()
    data_dir = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    data_dir.mkdir(parents=True, exist_ok=True)
    return str(data_dir / ("agenda-demo.db" if demo else "agenda.db"))


def config_dir() -> Path:
    """Pasta de configuração do app (credenciais do Google). Segue XDG_CONFIG_HOME no
    Linux; no Windows fica em AppData (o QSettings de lá grava no registro)."""
    setup_identity()
    d = Path(QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation))
    d.mkdir(parents=True, exist_ok=True)
    return d
