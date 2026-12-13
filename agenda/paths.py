"""Onde ficam o banco e as preferências: o mesmo para o app, a linha de comando e o MCP."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths

ROOT = Path(__file__).resolve().parent.parent
ORG, APP = "AgendaInsistente", "Agenda"
# Até a 1.0.0-beta.1 as pastas se chamavam AgendaPrototipo (migrate_legacy copia de lá).
LEGACY_ORG = "AgendaPrototipo"

# Tudo numa pasta só: dados, configuração, registros e preferências (em .ini, nunca no
# registro do Windows). Para os testes: no Windows o QStandardPaths ignora XDG_* e o
# QSettings grava no registro, e os testes chegaram a mexer nas preferências e a ler a
# autorização do Google de verdade (2026-12-12).
HOME_ENV = "AGENDA_HOME"


def _home() -> Path | None:
    v = os.environ.get(HOME_ENV, "").strip()
    return Path(v) if v else None


def setup_identity() -> None:
    """Nome da organização e do app: definem as pastas do QStandardPaths e do QSettings.
    Com AGENDA_HOME, o QSettings passa a ser um arquivo dentro dela. Chame antes de
    criar qualquer QSettings."""
    from . import __version__
    QCoreApplication.setOrganizationName(ORG)
    QCoreApplication.setApplicationName(APP)
    QCoreApplication.setApplicationVersion(__version__)
    home = _home()
    if home is not None:
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(home / "config"))


def location(kind: QStandardPaths.StandardLocation) -> Path:
    """QStandardPaths.writableLocation (AppData, AppLocalData, AppConfig), ou a pasta
    equivalente dentro de AGENDA_HOME."""
    setup_identity()
    home = _home()
    if home is None:
        return Path(QStandardPaths.writableLocation(kind))
    sub = {QStandardPaths.AppDataLocation: "data", QStandardPaths.AppLocalDataLocation: "local",
           QStandardPaths.AppConfigLocation: "config"}[kind]
    return home / sub / ORG / APP


def _legacy(p: Path) -> Path:
    """A mesma pasta com o nome antigo: .../AgendaInsistente/Agenda → .../AgendaPrototipo/Agenda."""
    return p.parent.parent / LEGACY_ORG / p.name


def legacy_db_path() -> Path:
    return _legacy(location(QStandardPaths.AppDataLocation)) / "agenda.db"


MIGRATED_MARK = "migrado-de-AgendaPrototipo.txt"


def _empty_db(path: Path) -> bool:
    """Banco que não existe, ou que nasceu agora sem nenhuma tarefa nem série."""
    import sqlite3
    if not path.exists():
        return True
    try:
        cx = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            n = 0
            for table in ("items", "series"):
                try:
                    n += cx.execute(f"select count(*) from {table}").fetchone()[0]
                except sqlite3.Error:
                    pass
            return n == 0
        finally:
            cx.close()
    except sqlite3.Error:
        return False


def _dirs() -> tuple[Path, Path]:
    return location(QStandardPaths.AppDataLocation), location(QStandardPaths.AppConfigLocation)


def migration_pending() -> bool:
    """Há dados nas pastas antigas e eles ainda não vieram. Um banco novo vazio (criado
    por uma foto de teste ou pela linha de comando antes da migração) não impede."""
    data, _ = _dirs()
    if (data / MIGRATED_MARK).exists() or not (_legacy(data) / "agenda.db").exists():
        return False
    return _empty_db(data / "agenda.db")      # só o banco real decide (o de demonstração se recria)


def migrate_legacy(log=lambda msg: None) -> bool:
    """Copia banco, credenciais do Google e preferências das pastas AgendaPrototipo
    para as novas, uma vez (migration_pending). Copia, não move: as pastas antigas
    ficam como cópia de segurança. Os bancos vão pela API de backup do SQLite (inclui o
    que está no -wal) e substituem um banco novo vazio. Quem chama garante que a versão
    antiga do app está fechada (main.py pede para ela fechar; a linha de comando se
    recusa). No Windows as preferências do protótipo ficavam no registro e não são
    copiadas (o protótipo não chegou a ser usado lá). Devolve True se copiou."""
    import shutil
    import sqlite3

    if not migration_pending():
        return False
    data, conf = _dirs()
    old_data, old_conf = _legacy(data), _legacy(conf)
    private_dir(data)
    private_dir(conf)
    for f in sorted(old_data.iterdir()):
        if f.is_dir() or f.name.endswith(("-wal", "-shm", "-journal")):
            continue
        dst = data / f.name
        if f.suffix == ".db" and dst.exists() and _empty_db(dst):
            for extra in (dst, dst.with_name(dst.name + "-wal"), dst.with_name(dst.name + "-shm")):
                extra.unlink(missing_ok=True)
        if dst.exists():
            continue
        if f.suffix == ".db":
            src = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
            out = sqlite3.connect(dst)
            try:
                src.backup(out)
            finally:
                out.close()
                src.close()
        else:
            shutil.copy2(f, dst)
    if old_conf.is_dir():
        for f in old_conf.rglob("*"):
            dst = conf / f.relative_to(old_conf)
            if f.is_dir() or dst.exists() or f.suffix == ".lock":
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)               # copy2 mantém a permissão 0600 do token
    old_ini = old_conf.parent / (APP + ".conf")     # QSettings no Linux: ~/.config/<org>/<app>.conf
    new_ini = conf.parent / (APP + ".conf")
    if old_ini.is_file() and not new_ini.exists():
        new_ini.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old_ini, new_ini)
    (data / MIGRATED_MARK).write_text(
        f"Dados copiados de {old_data} e {old_conf}.\nAs pastas antigas ficaram como cópia de segurança "
        "e podem ser apagadas depois de conferir que está tudo aqui.\n", encoding="utf-8")
    log(f"dados copiados de {old_data.parent} para {data.parent} (a pasta antiga ficou como cópia)")
    return True


def legacy_server_names() -> list[str]:
    """Canais locais da versão antiga (banco real e demonstração), para pedir que feche."""
    from . import ipc
    data, _ = _dirs()
    old = _legacy(data)
    return [ipc.server_name(str(old / n), "agenda-prototipo") for n in ("agenda.db", "agenda-demo.db")]


def private_dir(d: Path) -> Path:
    """Cria a pasta só para o usuário (0700 no Linux): tarefas, token e registros não
    ficam legíveis por outros usuários da máquina. No Windows o AppData já é do usuário."""
    d.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    return d


def default_db_path(demo: bool = False) -> str:
    data_dir = private_dir(location(QStandardPaths.AppDataLocation))
    return str(data_dir / ("agenda-demo.db" if demo else "agenda.db"))


def config_dir(demo: bool = False) -> Path:
    """Pasta de configuração do app (credenciais do Google). Segue XDG_CONFIG_HOME no
    Linux; no Windows fica em AppData (o QSettings de lá grava no registro).
    A demonstração tem a sua (subpasta "demo"): sem isso o banco de exemplo usaria a
    autorização da conta de verdade e a mão dupla misturaria os dois."""
    d = location(QStandardPaths.AppConfigLocation)
    private_dir(d)
    if demo:
        d = private_dir(d / "demo")
    return d
