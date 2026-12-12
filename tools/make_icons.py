"""Gera os ícones do pacote a partir do logo (PNG quadrado com fundo transparente).

    python tools/make_icons.py [ORIGEM.png]

Saída em assets/icons/: agenda-insistente.png (512, Linux e janela),
agenda-insistente-256.png e agenda-insistente.ico (Windows: 16 a 256 px, cada tamanho
como PNG dentro do .ico, formato aceito desde o Windows Vista). Sem ORIGEM, usa
assets/icons/agenda-insistente-fonte.png.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icons"
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def scaled(img: QImage, size: int) -> QImage:
    return img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def write_ico(img: QImage, path: Path) -> None:
    pngs = [png_bytes(scaled(img, s)) for s in ICO_SIZES]
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(head) + 16 * len(pngs)
    entries, blobs = b"", b""
    for s, data in zip(ICO_SIZES, pngs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    path.write_bytes(head + entries + blobs)


def main() -> int:
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 (o QImage precisa de uma instância)
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "agenda-insistente-fonte.png"
    img = QImage(str(src))
    if img.isNull() or img.width() != img.height():
        print(f"logo inválido (precisa ser PNG quadrado): {src}", file=sys.stderr)
        return 1
    img = img.convertToFormat(QImage.Format_ARGB32)
    OUT.mkdir(parents=True, exist_ok=True)
    if src.resolve() != (OUT / "agenda-insistente-fonte.png").resolve():
        scaled(img, 1024).save(str(OUT / "agenda-insistente-fonte.png"))
    scaled(img, 512).save(str(OUT / "agenda-insistente.png"))
    scaled(img, 256).save(str(OUT / "agenda-insistente-256.png"))
    write_ico(img, OUT / "agenda-insistente.ico")
    for f in sorted(OUT.iterdir()):
        print(f"{f.relative_to(ROOT)}  {f.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
