"""Compila a Agenda Insistente com o Nuitka e monta o pacote do sistema atual.

    python build.py                 # Windows: build/main.dist + instalador (se o Inno Setup existir)
                                    # Linux: build/main.dist + AppImage (se o appimagetool existir)
    python build.py --sem-pacote    # só a pasta compilada
    python build.py --sem-google    # sem o cliente OAuth embutido (o Google pede um cliente próprio)

Use um ambiente virtual limpo, só com requirements-build.txt (PySide6-Essentials, sem o
PySide6 completo nem os Addons). O passo a passo está em docs/COMPILAR.md.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = BUILD / "main.dist"
EXE_NAME = "AgendaInsistente"
CLIENT = ROOT / "agenda" / "google_client.json"

DATA_DIRS = ("qml", "theme", "fonts", "data", "licenses")
DATA_FILES = ("LICENSE", "NOTICE", "AUTHORS.md", "TRADEMARKS.md", "SECURITY.md", "CHANGELOG.md",
              "docs/THIRD_PARTY_LICENSES.md", "docs/PRIVACIDADE.md",
              "assets/icons/agenda-insistente.png", "assets/icons/agenda-insistente-256.png",
              "assets/icons/agenda-insistente.ico")


def version() -> str:
    text = (ROOT / "agenda" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def numeric_version(v: str) -> str:
    """1.0.0-beta.1 → 1.0.0.0 (o Windows só aceita números na versão do arquivo)."""
    nums = re.match(r"(\d+)\.(\d+)\.(\d+)", v).groups()
    return ".".join(nums) + ".0"


def fail(msg: str) -> None:
    print(f"\nERRO: {msg}", file=sys.stderr)
    sys.exit(1)


def check_env(with_google: bool) -> None:
    from importlib.metadata import PackageNotFoundError, distribution
    if sys.version_info[:2] != (3, 13):
        print(f"aviso: Python {platform.python_version()}; o projeto é testado no 3.13")
    for unwanted in ("PySide6", "PySide6_Addons"):
        try:
            distribution(unwanted)
        except PackageNotFoundError:
            continue
        fail(f"o ambiente tem {unwanted}: use um venv limpo com "
             "'pip install -r requirements-build.txt' (só PySide6-Essentials)")
    for needed in ("PySide6_Essentials", "Nuitka"):
        try:
            distribution(needed)
        except PackageNotFoundError:
            fail(f"falta {needed}: pip install -r requirements-build.txt")
    if sys.platform == "win32":
        try:
            distribution("tzdata")
        except PackageNotFoundError:
            fail("falta tzdata (fusos horários no Windows): pip install -r requirements-build.txt")
    if with_google:
        if not CLIENT.is_file():
            fail(f"falta {CLIENT.relative_to(ROOT)} (cliente OAuth do projeto, fora do git).\n"
                 "Copie o JSON baixado do Google Cloud para lá ou rode com --sem-google.")
        try:
            data = json.loads(CLIENT.read_text(encoding="utf-8"))
            if "installed" not in data:
                fail("o google_client.json não é de um cliente 'App para computador' (falta 'installed')")
        except ValueError:
            fail("o google_client.json não é um JSON válido")


def drop_static_qml_module() -> None:
    """O PySide6 6.11 (Linux) traz o módulo QML Qt.labs.assetdownloader só como biblioteca
    estática (.a, .prl, .o), sem .so. O Nuitka trata a pasta como plugin, passa esses
    arquivos pelo readelf/patchelf e para com erro. A agenda não usa o módulo: ele sai do
    venv de compilação (é dedicado; reinstalar o PySide6 o traz de volta)."""
    import PySide6
    d = Path(PySide6.__file__).parent / "Qt" / "qml" / "Qt" / "labs" / "assetdownloader"
    if d.is_dir() and not any(d.glob("*.so")) and not any(d.glob("*.dll")):
        shutil.rmtree(d)
        print(f"removido do venv de compilação (módulo QML só estático): {d}")


def nuitka_cmd(with_google: bool) -> list[str]:
    system = platform.system()
    plugins = ["qml", "imageformats", "platforms"]
    if system == "Linux":
        # métodos de entrada (compose/IBus): sem eles, ´ + a não vira á
        plugins += ["platforminputcontexts", "xcbglintegrations"]
    jobs = max(1, int(os.environ.get("AGENDA_BUILD_JOBS", min(4, os.cpu_count() or 1))))
    cmd = [
        sys.executable, "-m", "nuitka",
        "--standalone",
        f"--output-dir={BUILD}",
        f"--output-filename={EXE_NAME}",
        f"--report={BUILD / 'compilation-report.xml'}",
        "--enable-plugin=pyside6",
        f"--include-qt-plugins={','.join(plugins)}",
        "--include-package=agenda",
        "--include-module=sqlite3",
        "--nofollow-import-to=tests,unittest.mock,tkinter,pytest",
        "--lto=no",
        f"--jobs={jobs}",
        "--assume-yes-for-downloads",
    ]
    cmd += [f"--include-data-dir={ROOT / d}={d}" for d in DATA_DIRS]
    cmd += [f"--include-data-files={ROOT / f}={f}" for f in DATA_FILES]
    if with_google:
        cmd.append(f"--include-data-files={CLIENT}=agenda/google_client.json")
    if system == "Windows":
        v = version()
        cmd += [
            "--windows-console-mode=attach",       # sem console; "ctl" escreve no terminal que chamou
            f"--windows-icon-from-ico={ROOT / 'assets' / 'icons' / 'agenda-insistente.ico'}",
            "--product-name=Agenda Insistente",
            "--company-name=Leonardo Joordan",
            "--file-description=Agenda Insistente",
            f"--product-version={numeric_version(v)}",
            f"--file-version={numeric_version(v)}",
            "--copyright=GPL-3.0-only",
            "--include-package=tzdata",
            "--include-package-data=tzdata",
            # linha de comando: o .exe é de janela; o .cmd espera e mostra a saída no terminal
            f"--include-data-files={ROOT / 'packaging' / 'windows' / 'agendactl.cmd'}=agendactl.cmd",
        ]
    elif system == "Linux":
        cmd.append(f"--linux-icon={ROOT / 'assets' / 'icons' / 'agenda-insistente.png'}")
    cmd.append(str(ROOT / "main.py"))
    return cmd


def prune(dist: Path) -> None:
    """Plugins dos Essentials que dependem de bibliotecas dos Addons: não entregar quebrados."""
    plugins = dist / "PySide6" / "qt-plugins"
    for rel in ("platforminputcontexts/libqtvirtualkeyboardplugin.so",
                "platforminputcontexts/qtvirtualkeyboardplugin.dll",
                "imageformats/libqpdf.so", "imageformats/qpdf.dll"):
        p = plugins / rel
        if p.is_file():
            p.unlink()
            print(f"removido: {p.relative_to(dist)}")
    # Módulos QML que vêm nos Essentials, mas cujas bibliotecas estão nos Addons
    # (conferido com ldd no Linux). A agenda só importa QtQuick e QtQuick.Dialogs.
    qml = dist / "PySide6" / "qml"
    for rel in ("QtQml/StateMachine", "QtQuick/Pdf", "QtQuick/Scene2D", "QtQuick/Scene3D",
                "QtQuick/Shapes/DesignHelpers", "QtQuick/VirtualKeyboard", "QtWayland/Compositor"):
        d = qml / rel
        if d.is_dir():
            shutil.rmtree(d)
            print(f"removido: {d.relative_to(dist)}")


def check_dist(dist: Path, with_google: bool) -> None:
    exe = dist / (EXE_NAME + (".exe" if sys.platform == "win32" else ""))
    must = [exe, dist / "qml" / "Main.qml", dist / "theme" / "default.json",
            dist / "data" / "frases.json", dist / "LICENSE",
            dist / "assets" / "icons" / "agenda-insistente.png"]
    if with_google:
        must.append(dist / "agenda" / "google_client.json")
    missing = [str(p.relative_to(dist)) for p in must if not p.exists()]
    if missing:
        fail("faltam no pacote: " + ", ".join(missing))
    out = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=60)
    print(f"executável: {out.stdout.strip() or out.stderr.strip()}")


def find_iscc() -> str | None:
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.environ.get("LOCALAPPDATA") and str(Path(os.environ["LOCALAPPDATA"]) / "Programs")):
        if base:
            p = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if p.is_file():
                return str(p)
    return None


def package_windows() -> None:
    iscc = find_iscc()
    if not iscc:
        print("\nInno Setup 6 não encontrado: a pasta build/main.dist está pronta, mas o instalador "
              "não foi gerado. Instale o Inno Setup 6 e rode de novo (ou use --sem-pacote).")
        return
    v = version()
    subprocess.run([iscc, f"/DAppVersion={v}", f"/DAppNumVersion={numeric_version(v)}",
                    f"/DDistDir={DIST}", f"/DOutputDir={BUILD}",
                    str(ROOT / "packaging" / "windows" / "agenda-insistente.iss")], check=True)
    print(f"\ninstalador: {BUILD / f'AgendaInsistente-{v}-instalador.exe'}")


def package_linux() -> None:
    script = ROOT / "packaging" / "linux" / "build_appimage.sh"
    subprocess.run(["bash", str(script), str(DIST), version()], check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sem-google", action="store_true", help="não embutir o cliente OAuth do Google")
    ap.add_argument("--sem-pacote", action="store_true", help="não gerar instalador/AppImage")
    ap.add_argument("--so-pacote", action="store_true", help="só gerar o pacote a partir de build/main.dist")
    a = ap.parse_args()
    with_google = not a.sem_google

    if not a.so_pacote:
        check_env(with_google)
        BUILD.mkdir(exist_ok=True)
        if DIST.exists():
            shutil.rmtree(DIST)
        drop_static_qml_module()
        cmd = nuitka_cmd(with_google)
        print("Nuitka:", " ".join(cmd[3:]), "\n", flush=True)
        subprocess.run(cmd, check=True, cwd=ROOT)
        prune(DIST)
    check_dist(DIST, with_google)

    if not a.sem_pacote:
        if sys.platform == "win32":
            package_windows()
        elif sys.platform.startswith("linux"):
            package_linux()
    print("\npronto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
